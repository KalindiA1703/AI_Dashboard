"""Dataset ingestion pipeline with streaming safeguards, magic-byte validation, and inspection (FR-001..004, DL-015)."""

import csv
import io
import os
import shutil
import uuid
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

import pandas as pd

from app.core.config import settings
from app.core.security import validate_magic_bytes, set_file_readonly, SecurityValidationError
from app.services.decimal_check import validate_numeric_token, ExcessDecimalPrecisionError
from app.services.normalization import disambiguate_headers
from app.services.fingerprint import compute_logical_fingerprint
from app.services.storage import StorageEngine, compute_file_sha256, flush_file

class IngestionLimitExceededError(Exception):
    """Raised when uploaded file exceeds streaming size limit."""
    pass

class DataFormatError(Exception):
    """Raised when CSV/Excel parsing fails data integrity rules."""
    pass

class IngestionService:
    def __init__(self, storage_engine: Optional[StorageEngine] = None):
        self.storage = storage_engine or StorageEngine()
        settings.ensure_directories()

    def stream_and_save_upload(
        self,
        stream_chunks: Any,
        filename: str,
        content_length: Optional[int] = None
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
        target_path = settings.ORIGINAL_PATH / safe_name
        
        bytes_written = 0
        with open(target_path, "wb") as f:
            for chunk in stream_chunks:
                bytes_written += len(chunk)
                if bytes_written > settings.MAX_UPLOAD_BYTES:
                    # Clean up partial file immediately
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

    def parse_and_inspect_csv(
        self,
        file_path: Path,
        dataset_name: str
    ) -> Dict[str, Any]:
        """Parse raw CSV, validate numeric tokens, disambiguate headers, and build initial Parquet working file."""
        # Step 1: Raw token validation for excess decimal precision (DL-021, T-12)
        # and header extraction
        raw_headers: List[str] = []
        rows_data: List[List[Any]] = []
        
        with open(file_path, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
            reader = csv.reader(f)
            try:
                raw_headers = next(reader)
            except StopIteration:
                raise DataFormatError("Uploaded CSV file is completely empty.")

            # Validate each token in each row before conversion
            for row_idx, row in enumerate(reader, start=1):
                if row_idx > settings.MAX_ROWS:
                    raise IngestionLimitExceededError(
                        f"Dataset row count exceeds maximum limit of {settings.MAX_ROWS} rows."
                    )
                
                # Check for decimal precision safety on numeric tokens
                for col_idx, cell_val in enumerate(row):
                    col_name = raw_headers[col_idx] if col_idx < len(raw_headers) else f"col_{col_idx}"
                    validate_numeric_token(cell_val, row_idx=row_idx, col_name=col_name)
                    
                rows_data.append(row)

        if len(raw_headers) > settings.MAX_COLUMNS:
            raise IngestionLimitExceededError(
                f"Column count ({len(raw_headers)}) exceeds maximum allowed ({settings.MAX_COLUMNS})."
            )

        # Step 2: Unicode header normalization & disambiguation (DL-020, T-11)
        canonical_headers, header_metadata = disambiguate_headers(raw_headers)

        # Step 3: Load into pandas for typed inspection
        # Re-read or construct DataFrame using normalized headers
        df = pd.DataFrame(rows_data, columns=canonical_headers)

        # Infer basic data types conservatively
        for col in canonical_headers:
            # Try numeric conversion (int/float)
            try:
                df[col] = pd.to_numeric(df[col])
            except (ValueError, TypeError):
                pass

        # Step 4: Compute deterministic logical fingerprint (DL-014, T-02)
        # Convert df rows into python primitives
        matrix = df.values.tolist()
        logical_fingerprint = compute_logical_fingerprint(canonical_headers, matrix)

        # Step 5: Save working dataset as Parquet (Initial State 0)
        dataset_id = str(uuid.uuid4())
        working_file = settings.DATA_PATH / f"working_{dataset_id}.parquet"
        df.to_parquet(working_file, index=False, engine="pyarrow")
        flush_file(working_file)
        working_hash = compute_file_sha256(working_file)

        # Register in SQLite
        original_hash = compute_file_sha256(file_path)
        with self.storage._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO datasets (id, name, original_filename, original_hash, logical_fingerprint, status, created_at)
                VALUES (?, ?, ?, ?, ?, 'IDLE', datetime('now'))
                """,
                (dataset_id, dataset_name, file_path.name, original_hash, logical_fingerprint)
            )

        # Step 6: Compute inspection metrics (FR-003, FR-004)
        row_count = len(df)
        column_metrics = []
        for col in canonical_headers:
            null_count = int(df[col].isna().sum())
            dtype_str = str(df[col].dtype)
            column_metrics.append({
                "name": col,
                "type": dtype_str,
                "null_count": null_count,
                "null_percentage": round((null_count / row_count * 100), 2) if row_count > 0 else 0.0,
            })

        duplicate_rows_count = int(df.duplicated().sum())
        sample_rows = [
            {k: (None if pd.isna(v) else v) for k, v in row.items()}
            for row in df.head(10).to_dict(orient="records")
        ]

        return {
            "dataset_id": dataset_id,
            "dataset_name": dataset_name,
            "original_filename": file_path.name,
            "original_hash": original_hash,
            "working_hash": working_hash,
            "logical_fingerprint": logical_fingerprint,
            "row_count": row_count,
            "column_count": len(canonical_headers),
            "columns": column_metrics,
            "duplicate_rows_count": duplicate_rows_count,
            "header_metadata": header_metadata,
            "sample_rows": sample_rows
        }
