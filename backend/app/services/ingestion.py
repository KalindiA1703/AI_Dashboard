"""Dataset ingestion pipeline with streaming safeguards, magic-byte validation, and inspection (FR-001..004, DL-015)."""

import csv
import json
import os
import uuid
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple, Set

import openpyxl
import pandas as pd

from app.core.config import settings
from app.core.security import validate_magic_bytes, set_file_readonly, SecurityValidationError
from app.services.complexity import analyze_dataset_complexity
from app.services.decimal_check import validate_numeric_token, ExcessDecimalPrecisionError
from app.services.normalization import disambiguate_headers
from app.services.fingerprint import compute_dataframe_fingerprint
from app.services.storage import StorageEngine, compute_file_sha256, flush_file
from app.services.serialization import sanitize_dataframe_records, sanitize_for_json, sanitize_dataframe_for_storage


class IngestionLimitExceededError(Exception):
    """Raised when uploaded file exceeds streaming size limit."""
    pass


class DataFormatError(Exception):
    """Raised when CSV/Excel parsing fails data integrity rules."""
    pass


def _detect_csv_encoding(file_path: Path) -> str:
    """Detect CSV file text encoding safely across UTF-8 BOM, UTF-8, CP1252, and Latin-1."""
    with open(file_path, "rb") as f:
        raw_sample = f.read(65536)

    if raw_sample.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"

    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            raw_sample.decode(enc)
            return enc
        except UnicodeDecodeError:
            continue
    return "utf-8"


def _detect_csv_delimiter(sample_text: str) -> str:
    """Detect CSV delimiter among ',', ';', '\\t', '|' ignoring leading preamble lines."""
    lines = [ln for ln in sample_text.splitlines() if ln.strip()][:20]
    if not lines:
        return ","

    candidates = (",", ";", "\t", "|")
    best_delim = ","
    best_score = (-1.0, 0)

    for delim in candidates:
        counts = [ln.count(delim) for ln in lines]
        # Skip leading preamble lines that have 0 occurrences of this delimiter
        body_counts = counts
        for idx, c in enumerate(counts):
            if c > 0:
                body_counts = counts[idx:]
                break
        if not body_counts or body_counts[0] == 0:
            continue

        # Count how many body lines match the header's delimiter count (or >= 1)
        header_cnt = body_counts[0]
        exact_matches = sum(1 for c in body_counts if c == header_cnt)
        consistency = exact_matches / len(body_counts)
        score = (consistency, header_cnt)
        if score > best_score:
            best_score = score
            best_delim = delim

    if best_score[0] >= 0.6:
        return best_delim

    try:
        dialect = csv.Sniffer().sniff("\n".join(lines), delimiters=",;\t|")
        if dialect.delimiter in candidates:
            return dialect.delimiter
    except csv.Error:
        pass

    return best_delim


def _detect_header_row(preview_rows: List[List[Any]], explicit_header_row: Optional[int] = None) -> int:
    """Detect the 0-based row index of the table header, skipping report title/blank preamble rows."""
    if explicit_header_row is not None and explicit_header_row >= 0:
        return explicit_header_row

    if not preview_rows:
        return 0

    def non_empty_count(row: List[Any]) -> int:
        return sum(1 for cell in row if cell is not None and str(cell).strip() != "")

    row0_count = non_empty_count(preview_rows[0])
    # Fast path: normal tabular data where row 0 already has >= 2 header columns
    if row0_count >= 2:
        return 0

    # Look ahead up to 10 rows for a multi-column header row when row 0 is blank or a single-cell title
    for idx in range(1, min(10, len(preview_rows))):
        cnt = non_empty_count(preview_rows[idx])
        if cnt >= 2:
            # Verify following row (if present) also has multi-column data
            if idx + 1 >= len(preview_rows) or non_empty_count(preview_rows[idx + 1]) >= 2:
                return idx

    return 0


class IngestionService:
    def __init__(self, storage_engine: Optional[StorageEngine] = None):
        self._storage = storage_engine
        settings.ensure_directories()

    @property
    def storage(self) -> StorageEngine:
        if self._storage is None:
            self._storage = StorageEngine()
        return self._storage

    def stream_and_save_upload(
        self,
        stream_chunks: Any,
        filename: str,
        content_length: Optional[int] = None,
        workspace_id: Optional[str] = None,
        dataset_id: Optional[str] = None,
    ) -> Tuple[Path, str, int]:
        """Stream uploaded file to disk with strict 50 MiB limit enforcement (FR-001, DL-015, T-01).

        Rejects payload immediately if content_length or actual streamed bytes exceed limit.
        """
        if content_length and content_length > settings.MAX_UPLOAD_BYTES:
            raise IngestionLimitExceededError(
                f"File size {content_length} bytes exceeds streaming limit of {settings.MAX_UPLOAD_BYTES} bytes."
            )

        unique_id = uuid.uuid4().hex[:12]
        safe_name = f"{unique_id}_{Path(filename).name}"
        if workspace_id and dataset_id:
            orig_dir = settings.dataset_original_dir(workspace_id, dataset_id)
            orig_dir.mkdir(parents=True, exist_ok=True)
            target_path = orig_dir / safe_name
        else:
            target_path = settings.ORIGINAL_PATH / safe_name

        bytes_written = 0
        with open(target_path, "wb") as f:
            for chunk in stream_chunks:
                bytes_written += len(chunk)
                if bytes_written > settings.MAX_UPLOAD_BYTES:
                    f.close()
                    target_path.unlink(missing_ok=True)
                    raise IngestionLimitExceededError(
                        f"Streamed file exceeded limit of {settings.MAX_UPLOAD_BYTES} bytes. Ingestion aborted."
                    )
                f.write(chunk)
            f.flush()
            os.fsync(f.fileno())

        # Validate magic bytes
        try:
            validate_magic_bytes(target_path, filename)
        except SecurityValidationError:
            target_path.unlink(missing_ok=True)
            raise

        # Apply OS-level read-only protection
        set_file_readonly(target_path)

        file_hash = compute_file_sha256(target_path)
        return target_path, file_hash, bytes_written

    def _finalize_inspection(
        self,
        df: pd.DataFrame,
        file_path: Path,
        dataset_name: str,
        header_metadata: List[Dict[str, Any]],
        ingestion_meta: Dict[str, Any],
        extra_warnings: Optional[List[Dict[str, Any]]] = None,
        requested_mode: str = "auto",
        existing_dataset_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        owner_user_id: Optional[str] = None,
        preset_dataset_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Persist working Parquet, register/update DB metadata, and compute inspection payload."""
        from datetime import datetime, timezone

        canonical_headers = df.columns.tolist()
        logical_fingerprint = compute_dataframe_fingerprint(df)

        dataset_id = existing_dataset_id or preset_dataset_id or str(uuid.uuid4())
        if existing_dataset_id and workspace_id is None:
            existing_rec = self.storage.get_dataset_record(existing_dataset_id)
            if existing_rec:
                workspace_id = existing_rec.get("workspace_id")
                owner_user_id = existing_rec.get("owner_user_id")

        ds_paths = self.storage.get_dataset_paths(dataset_id, workspace_id=workspace_id)
        ds_paths["dataset_dir"].mkdir(parents=True, exist_ok=True)
        ds_paths["checkpoints_dir"].mkdir(parents=True, exist_ok=True)
        working_file = ds_paths["working_file"]

        storage_df = sanitize_dataframe_for_storage(df)
        storage_df.to_parquet(working_file, index=False, engine="pyarrow")
        flush_file(working_file)
        working_hash = compute_file_sha256(working_file)

        complexity_profile = analyze_dataset_complexity(
            df,
            ingestion_meta=ingestion_meta,
            requested_mode=requested_mode,
        )
        active_mode = complexity_profile["active_mode"]
        persisted_meta = {
            **ingestion_meta,
            "complexity_profile": complexity_profile,
        }

        original_hash = compute_file_sha256(file_path)
        now_str = datetime.now(timezone.utc).isoformat()
        with self.storage._get_connection() as conn:
            if existing_dataset_id:
                # Reset checkpoints/operations on re-parse of original file
                conn.execute("DELETE FROM operations WHERE dataset_id = ?", (dataset_id,))
                conn.execute("DELETE FROM checkpoints WHERE dataset_id = ?", (dataset_id,))
                conn.execute(
                    """
                    UPDATE datasets
                    SET name = ?, logical_fingerprint = ?, status = 'IDLE', analysis_mode = ?, ingestion_meta = ?
                    WHERE id = ?
                    """,
                    (dataset_name, logical_fingerprint, active_mode, json.dumps(persisted_meta), dataset_id),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO datasets (id, workspace_id, owner_user_id, name, original_filename, original_hash, logical_fingerprint, status, analysis_mode, ingestion_meta, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'IDLE', ?, ?, ?)
                    """,
                    (
                        dataset_id,
                        workspace_id,
                        owner_user_id,
                        dataset_name,
                        file_path.name,
                        original_hash,
                        logical_fingerprint,
                        active_mode,
                        json.dumps(persisted_meta),
                        now_str,
                    ),
                )

        # Create Initial State 0 Checkpoint (DL-012) & durable DB blob backup
        self.storage.create_checkpoint(
            dataset_id,
            state_index=0,
            epoch_index=1,
            source_path=working_file,
            checkpoints_dir=ds_paths["checkpoints_dir"],
        )
        self.storage.save_working_blob(dataset_id, working_file)

        row_count = len(df)
        column_metrics = []
        quality_warnings: List[Dict[str, Any]] = list(extra_warnings or [])

        for h in header_metadata:
            if h["was_renamed"]:
                quality_warnings.append({
                    "level": "warning",
                    "category": "duplicate_header",
                    "message": f"Column '{h['original_name']}' collided with another column and was disambiguated to '{h['canonical_name']}'.",
                    "suggested_action": "Review column name in schema.",
                })

        for col in canonical_headers:
            null_count = int(df[col].isna().sum())
            dtype_str = str(df[col].dtype)
            null_pct = round((null_count / row_count * 100), 2) if row_count > 0 else 0.0
            column_metrics.append({
                "name": col,
                "type": dtype_str,
                "null_count": null_count,
                "null_percentage": null_pct,
            })

            if null_count == row_count and row_count > 0:
                quality_warnings.append({
                    "level": "warning",
                    "category": "empty_column",
                    "message": f"Column '{col}' is completely empty (100% missing values).",
                    "suggested_action": "Consider dropping or confirming expected empty field.",
                })
            elif null_pct > 30.0:
                quality_warnings.append({
                    "level": "warning",
                    "category": "high_nulls",
                    "message": f"Column '{col}' has {null_pct}% missing values ({null_count}/{row_count} rows).",
                    "suggested_action": "Verify missing value imputation or filtering.",
                })

        duplicate_rows_count = int(df.duplicated().sum())
        if duplicate_rows_count > 0:
            quality_warnings.append({
                "level": "warning",
                "category": "duplicate_rows",
                "message": f"Detected {duplicate_rows_count} duplicate rows in dataset.",
                "suggested_action": "Review duplicate rows before analysis.",
            })

        sample_rows = sanitize_dataframe_records(df, limit=10)

        return sanitize_for_json({
            "dataset_id": dataset_id,
            "dataset_name": dataset_name,
            "original_filename": file_path.name,
            "original_hash": original_hash,
            "working_hash": working_hash,
            "logical_fingerprint": logical_fingerprint,
            "state_index": 0,
            "epoch_index": 1,
            "row_count": row_count,
            "column_count": len(canonical_headers),
            "columns": column_metrics,
            "duplicate_rows_count": duplicate_rows_count,
            "header_metadata": header_metadata,
            "quality_warnings": quality_warnings,
            "sample_rows": sample_rows,
            "analysis_mode": active_mode,
            "complexity_profile": complexity_profile,
            "available_sheets": ingestion_meta.get("available_sheets", []),
            "selected_sheet": ingestion_meta.get("selected_sheet"),
            "ingestion_meta": persisted_meta,
        })

    def parse_and_inspect_csv(
        self,
        file_path: Path,
        dataset_name: str,
        header_row: Optional[int] = None,
        requested_mode: str = "auto",
        existing_dataset_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        owner_user_id: Optional[str] = None,
        preset_dataset_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Parse raw CSV with encoding/delimiter/preamble detection and safe precision preservation."""
        encoding = _detect_csv_encoding(file_path)
        with open(file_path, "r", encoding=encoding, errors="replace", newline="") as f:
            sample_text = f.read(65536)

        if not sample_text.strip():
            raise DataFormatError("Uploaded CSV file is completely empty.")

        delimiter = _detect_csv_delimiter(sample_text)

        raw_rows: List[List[str]] = []
        with open(file_path, "r", encoding=encoding, errors="replace", newline="") as f:
            reader = csv.reader(f, delimiter=delimiter)
            for idx, row in enumerate(reader):
                if idx > settings.MAX_ROWS + 15:
                    raise IngestionLimitExceededError(
                        f"Dataset row count exceeds maximum limit of {settings.MAX_ROWS} rows."
                    )
                raw_rows.append(row)

        if not raw_rows:
            raise DataFormatError("Uploaded CSV file is completely empty.")

        detected_header_idx = _detect_header_row(raw_rows[:15], explicit_header_row=header_row)
        if detected_header_idx >= len(raw_rows):
            raise DataFormatError(f"Requested header row {detected_header_idx + 1} is outside file length.")

        raw_headers = [str(c).strip() for c in raw_rows[detected_header_idx]]
        if not raw_headers or all(h == "" for h in raw_headers):
            raise DataFormatError("Uploaded CSV header row is completely empty.")

        if len(raw_headers) > settings.MAX_COLUMNS:
            raise IngestionLimitExceededError(
                f"Column count ({len(raw_headers)}) exceeds maximum allowed ({settings.MAX_COLUMNS})."
            )

        data_rows = raw_rows[detected_header_idx + 1 :]
        if len(data_rows) > settings.MAX_ROWS:
            raise IngestionLimitExceededError(
                f"Dataset row count exceeds maximum limit of {settings.MAX_ROWS} rows."
            )

        # Check for >15 digit precision tokens per column: preserve such columns as string rather than failing
        high_precision_col_indices: Set[int] = set()
        normalized_rows: List[List[Any]] = []
        expected_width = len(raw_headers)

        for row_idx, row in enumerate(data_rows, start=1):
            if len(row) < expected_width:
                row = row + [""] * (expected_width - len(row))
            elif len(row) > expected_width:
                row = row[:expected_width]

            for col_idx, cell_val in enumerate(row):
                if col_idx in high_precision_col_indices or len(cell_val) <= 15:
                    continue
                col_name = raw_headers[col_idx]
                try:
                    validate_numeric_token(cell_val, row_idx=row_idx, col_name=col_name)
                except ExcessDecimalPrecisionError:
                    high_precision_col_indices.add(col_idx)

            normalized_rows.append(row)

        canonical_headers, header_metadata = disambiguate_headers(raw_headers)
        high_precision_text_cols = [
            canonical_headers[idx] for idx in sorted(high_precision_col_indices) if idx < len(canonical_headers)
        ]

        df = pd.DataFrame(normalized_rows, columns=canonical_headers)

        # Conservative numeric inference (skip columns marked high_precision_text_cols to prevent precision loss)
        for col in canonical_headers:
            if col in high_precision_text_cols:
                continue
            # Fast gate: if first 50 non-empty values fail numeric conversion, the whole column will too
            sample_vals = df[col].head(50)
            try:
                pd.to_numeric(sample_vals)
            except (ValueError, TypeError):
                continue
            try:
                df[col] = pd.to_numeric(df[col])
            except (ValueError, TypeError):
                pass

        extra_warnings: List[Dict[str, Any]] = []
        if high_precision_text_cols:
            extra_warnings.append({
                "level": "info",
                "category": "high_precision_preserved",
                "message": (
                    f"Column(s) {', '.join(high_precision_text_cols)} contain 15+ digit numbers and were "
                    f"safely preserved as text to prevent floating-point rounding."
                ),
                "suggested_action": "Keep as text identifiers or explicitly cast if rounding is acceptable.",
            })

        ingestion_meta = {
            "file_type": "csv",
            "delimiter": delimiter,
            "encoding": encoding,
            "header_row": detected_header_idx,
            "skipped_preamble_rows": detected_header_idx,
            "high_precision_text_cols": high_precision_text_cols,
            "available_sheets": [],
            "selected_sheet": None,
        }

        return self._finalize_inspection(
            df=df,
            file_path=file_path,
            dataset_name=dataset_name,
            header_metadata=header_metadata,
            ingestion_meta=ingestion_meta,
            extra_warnings=extra_warnings,
            requested_mode=requested_mode,
            existing_dataset_id=existing_dataset_id,
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            preset_dataset_id=preset_dataset_id,
        )

    def parse_and_inspect_excel(
        self,
        file_path: Path,
        dataset_name: str,
        sheet_name: Optional[str] = None,
        header_row: Optional[int] = None,
        requested_mode: str = "auto",
        existing_dataset_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        owner_user_id: Optional[str] = None,
        preset_dataset_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Parse Excel (.xlsx) workbook with sheet selection, preamble detection, and inspection."""
        try:
            wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
            available_sheets = list(wb.sheetnames)
            if not available_sheets:
                wb.close()
                raise DataFormatError("Uploaded Excel workbook contains no sheets.")

            selected_sheet = sheet_name if sheet_name else available_sheets[0]
            if selected_sheet not in available_sheets:
                wb.close()
                raise DataFormatError(
                    f"Sheet '{selected_sheet}' not found. Available sheets: {', '.join(available_sheets)}"
                )

            ws = wb[selected_sheet]
            preview_rows: List[List[Any]] = []
            for idx, row in enumerate(ws.iter_rows(values_only=True)):
                if idx >= 15:
                    break
                preview_rows.append(list(row))
            wb.close()
        except DataFormatError:
            raise
        except Exception as e:
            raise DataFormatError(f"Failed to parse Excel workbook: {e}")

        detected_header_idx = _detect_header_row(preview_rows, explicit_header_row=header_row)

        try:
            df_raw = pd.read_excel(
                file_path,
                sheet_name=selected_sheet,
                header=detected_header_idx,
                engine="openpyxl",
            )
        except Exception as e:
            raise DataFormatError(f"Failed to parse Excel sheet '{selected_sheet}': {e}")

        if df_raw.empty or len(df_raw.columns) == 0:
            raise DataFormatError("Uploaded Excel sheet is completely empty.")

        if len(df_raw) > settings.MAX_ROWS:
            raise IngestionLimitExceededError(
                f"Dataset row count ({len(df_raw)}) exceeds limit of {settings.MAX_ROWS} rows."
            )

        if len(df_raw.columns) > settings.MAX_COLUMNS:
            raise IngestionLimitExceededError(
                f"Column count ({len(df_raw.columns)}) exceeds maximum allowed ({settings.MAX_COLUMNS})."
            )

        raw_headers = [str(c) for c in df_raw.columns]
        canonical_headers, header_metadata = disambiguate_headers(raw_headers)
        df_raw.columns = canonical_headers

        ingestion_meta = {
            "file_type": "xlsx",
            "delimiter": None,
            "encoding": None,
            "header_row": detected_header_idx,
            "skipped_preamble_rows": detected_header_idx,
            "high_precision_text_cols": [],
            "available_sheets": available_sheets,
            "selected_sheet": selected_sheet,
        }

        return self._finalize_inspection(
            df=df_raw,
            file_path=file_path,
            dataset_name=dataset_name,
            header_metadata=header_metadata,
            ingestion_meta=ingestion_meta,
            requested_mode=requested_mode,
            existing_dataset_id=existing_dataset_id,
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            preset_dataset_id=preset_dataset_id,
        )

    def parse_and_inspect_dataset(
        self,
        file_path: Path,
        dataset_name: str,
        sheet_name: Optional[str] = None,
        header_row: Optional[int] = None,
        requested_mode: str = "auto",
        existing_dataset_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        owner_user_id: Optional[str] = None,
        preset_dataset_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Dispatch parsing based on file extension."""
        ext = file_path.suffix.lower()
        if ext == ".xlsx":
            return self.parse_and_inspect_excel(
                file_path,
                dataset_name,
                sheet_name=sheet_name,
                header_row=header_row,
                requested_mode=requested_mode,
                existing_dataset_id=existing_dataset_id,
                workspace_id=workspace_id,
                owner_user_id=owner_user_id,
                preset_dataset_id=preset_dataset_id,
            )
        elif ext == ".csv":
            return self.parse_and_inspect_csv(
                file_path,
                dataset_name,
                header_row=header_row,
                requested_mode=requested_mode,
                existing_dataset_id=existing_dataset_id,
                workspace_id=workspace_id,
                owner_user_id=owner_user_id,
                preset_dataset_id=preset_dataset_id,
            )
        else:
            raise DataFormatError(f"Unsupported file extension: {ext}")

    def reparse_existing_dataset(
        self,
        dataset_id: str,
        sheet_name: Optional[str] = None,
        header_row: Optional[int] = None,
        requested_mode: str = "auto",
    ) -> Dict[str, Any]:
        """Re-parse an existing dataset's immutable original file with new sheet/header options."""
        with self.storage._get_connection() as conn:
            cur = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,))
            ds_row = cur.fetchone()
            if not ds_row:
                raise DataFormatError("Dataset record not found.")

        ds_paths = self.storage.get_dataset_paths(dataset_id, workspace_id=ds_row.get("workspace_id"))
        original_path = ds_paths["original_dir"] / ds_row["original_filename"]
        if not original_path.exists():
            raise DataFormatError("Original source file is missing from local storage.")

        return self.parse_and_inspect_dataset(
            file_path=original_path,
            dataset_name=ds_row["name"],
            sheet_name=sheet_name,
            header_row=header_row,
            requested_mode=requested_mode,
            existing_dataset_id=dataset_id,
            workspace_id=ds_row.get("workspace_id"),
            owner_user_id=ds_row.get("owner_user_id"),
        )
