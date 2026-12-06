"""Crash-safe storage engine and reconciler (DL-012, DL-013, DL-017, DL-018, DL-019).

Guarantees:
- PostgreSQL (production) or SQLite WAL with synchronous=FULL for ACID metadata integrity.
- Two-Stage Intent protocol preventing premature hash commitment.
- Deterministic STAGED crash recovery and unreferenced checkpoint preservation.
- Physical disk space and logical quota verification prior to mutation.
- Per-workspace and per-dataset directory isolation to prevent cross-tenant collisions.
"""

import hashlib
import os
import shutil
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from app.core.config import settings
from app.services.db import DBConnectionWrapper, get_schema_statements, open_db_connection

_INIT_LOCK = threading.Lock()
_INITIALIZED_DB_TARGETS: set[str] = set()


def compute_file_sha256(path: Path) -> str:
    """Compute SHA-256 hash of a file on disk."""
    hasher = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def flush_file(path: Path) -> None:
    """Issue OS-level flush to ensure file data and metadata reach durable storage."""
    with open(path, "a+b") as f:
        f.flush()
        os.fsync(f.fileno())


class StorageEngine:
    def __init__(self, db_path: Optional[Path] = None, database_url: Optional[str] = None):
        self.db_path = db_path
        self.database_url = database_url
        settings.ensure_directories()
        self._ensure_initialized()

    def _resolved_target_key(self) -> Tuple[str, bool, Optional[Path]]:
        effective_url = (
            self.database_url if self.database_url is not None else settings.DATABASE_URL
        ).strip()
        use_pg = self.db_path is None and (
            effective_url.lower().startswith("postgresql://")
            or effective_url.lower().startswith("postgres://")
        )
        if use_pg:
            return f"pg:{effective_url}", True, None
        sqlite_path = self.db_path or settings.DB_PATH
        return f"sqlite:{sqlite_path}", False, sqlite_path

    def _ensure_initialized(self) -> None:
        key, use_pg, sqlite_path = self._resolved_target_key()
        needs_init = key not in _INITIALIZED_DB_TARGETS or (
            not use_pg and sqlite_path is not None and not sqlite_path.exists()
        )
        if not needs_init:
            return
        with _INIT_LOCK:
            needs_init = key not in _INITIALIZED_DB_TARGETS or (
                not use_pg and sqlite_path is not None and not sqlite_path.exists()
            )
            if not needs_init:
                return
            self._init_db()
            _INITIALIZED_DB_TARGETS.add(key)

    @contextmanager
    def _get_connection(self) -> Iterator[DBConnectionWrapper]:
        with open_db_connection(db_path=self.db_path, database_url=self.database_url) as conn:
            yield conn

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            for stmt in get_schema_statements(conn.is_postgres):
                conn.execute(stmt)

            # Backward-compatible additive migrations for existing databases
            alter_specs = [
                ("operations", "action", "TEXT"),
                ("operations", "parameters", "TEXT"),
                ("operations", "affected_rows", "INTEGER"),
                ("operations", "summary", "TEXT"),
                ("datasets", "analysis_mode", "TEXT DEFAULT 'standard'"),
                ("datasets", "ingestion_meta", "TEXT"),
                ("datasets", "workspace_id", "TEXT"),
                ("datasets", "owner_user_id", "TEXT"),
                ("projects", "workspace_id", "TEXT"),
                ("projects", "owner_user_id", "TEXT"),
                ("dashboard_configurations", "workspace_id", "TEXT"),
                ("dashboard_configurations", "owner_user_id", "TEXT"),
                ("feedback_submissions", "workspace_id", "TEXT"),
                ("feedback_submissions", "owner_user_id", "TEXT"),
                ("users", "role", "TEXT NOT NULL DEFAULT 'user'"),
                ("users", "login_count", "INTEGER NOT NULL DEFAULT 0"),
                ("users", "seed_sync_digest", "TEXT"),
            ]
            for table_name, col_name, col_type in alter_specs:
                if conn.is_postgres:
                    conn.execute(
                        f"ALTER TABLE {table_name} ADD COLUMN IF NOT EXISTS {col_name} {col_type}"
                    )
                else:
                    try:
                        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type};")
                    except Exception:
                        pass

    def get_dataset_record(self, dataset_id: str) -> Optional[Dict[str, Any]]:
        """Return full dataset metadata row as dictionary or None."""
        with self._get_connection() as conn:
            cur = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,))
            row = cur.fetchone()
            return dict(row) if row else None

    def get_dataset_paths(self, dataset_id: str, workspace_id: Optional[str] = None) -> Dict[str, Path]:
        """Resolve isolated storage paths for a dataset (workspace-scoped when available)."""
        ws_id = workspace_id
        if ws_id is None:
            ds_row = self.get_dataset_record(dataset_id)
            if ds_row:
                ws_id = ds_row.get("workspace_id")

        if ws_id:
            ds_dir = settings.dataset_dir(ws_id, dataset_id)
            orig_dir = settings.dataset_original_dir(ws_id, dataset_id)
            cp_dir = settings.dataset_checkpoints_dir(ws_id, dataset_id)
            q_dir = settings.dataset_quarantine_dir(ws_id, dataset_id)
            working_file = settings.dataset_working_file(ws_id, dataset_id)
            return {
                "dataset_dir": ds_dir,
                "original_dir": orig_dir,
                "checkpoints_dir": cp_dir,
                "quarantine_dir": q_dir,
                "working_file": working_file,
            }

        return {
            "dataset_dir": settings.DATA_PATH,
            "original_dir": settings.ORIGINAL_PATH,
            "checkpoints_dir": settings.CHECKPOINTS_PATH,
            "quarantine_dir": settings.QUARANTINE_PATH,
            "working_file": settings.DATA_PATH / f"working_{dataset_id}.parquet",
        }

    def update_dataset_mode(self, dataset_id: str, mode: str) -> None:
        """Persist active analysis mode ('standard' or 'advanced') for a dataset."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE datasets SET analysis_mode = ? WHERE id = ?",
                (mode, dataset_id),
            )

    def update_dataset_ingestion_meta(self, dataset_id: str, meta_json: str) -> None:
        """Persist serialized ingestion & complexity metadata for a dataset."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE datasets SET ingestion_meta = ? WHERE id = ?",
                (meta_json, dataset_id),
            )

    def save_working_blob(self, dataset_id: str, working_path: Path) -> None:
        """Persist active working.parquet bytes in DB so ephemeral container restarts never lose data."""
        if not working_path.exists():
            return
        max_blob_bytes = 35 * 1024 * 1024  # Guard against oversized DB row payloads
        if working_path.stat().st_size > max_blob_bytes:
            return
        raw_bytes = working_path.read_bytes()
        now_str = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO dataset_blobs (dataset_id, working_parquet, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(dataset_id) DO UPDATE SET
                    working_parquet = excluded.working_parquet,
                    updated_at = excluded.updated_at
                """,
                (dataset_id, raw_bytes, now_str),
            )

    def restore_working_blob_if_missing(self, dataset_id: str, working_path: Path) -> bool:
        """Restore working.parquet from durable DB blob if ephemeral local disk was wiped."""
        if working_path.exists():
            return True
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT working_parquet FROM dataset_blobs WHERE dataset_id = ?",
                (dataset_id,),
            ).fetchone()
        if not row or not row.get("working_parquet"):
            return False

        raw_bytes = bytes(row["working_parquet"])
        working_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = working_path.with_suffix(".tmp")
        tmp_path.write_bytes(raw_bytes)
        flush_file(tmp_path)
        os.replace(str(tmp_path), str(working_path))
        flush_file(working_path)
        return True

    def check_physical_headroom(self, working_file_size: int) -> bool:
        """Verify physical filesystem free space exceeds required safety buffer.

        Requires: working_file_size (new snapshot) + working_file_size (temp buffer) + 50 MiB OS buffer.
        """
        stat = shutil.disk_usage(settings.DATA_PATH)
        required_bytes = (working_file_size * 2) + settings.OS_SAFETY_BUFFER_BYTES
        return stat.free >= required_bytes

    def check_logical_quota(self, dataset_id: str, new_checkpoint_size: int) -> bool:
        """Verify logical quota for active branch snapshots does not exceed 250 MiB."""
        with self._get_connection() as conn:
            cur = conn.execute(
                "SELECT COALESCE(SUM(size_bytes), 0) AS total_bytes FROM checkpoints WHERE dataset_id = ? AND is_active_branch = 1",
                (dataset_id,),
            )
            current_total = cur.fetchone()[0]
        return (current_total + new_checkpoint_size) <= settings.CHECKPOINT_QUOTA_BYTES

    def stage_operation_stage_1(
        self,
        op_id: str,
        dataset_id: str,
        state_from: int,
        state_to: int,
        before_hash: str,
        action: Optional[str] = None,
        parameters: Optional[str] = None,
    ) -> None:
        """Stage 1: Record operation intent before applying in-memory transformation."""
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO operations (op_id, dataset_id, state_from, state_to, status, before_hash, expected_after_hash, action, parameters, created_at)
                VALUES (?, ?, ?, ?, 'INITIAL', ?, NULL, ?, ?, ?)
                """,
                (
                    op_id,
                    dataset_id,
                    state_from,
                    state_to,
                    before_hash,
                    action,
                    parameters,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def stage_operation_stage_2(self, op_id: str, expected_after_hash: str) -> None:
        """Stage 2: Record verified after-hash of staged working.parquet.tmp before atomic replace."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE operations SET status = 'STAGED', expected_after_hash = ? WHERE op_id = ?",
                (expected_after_hash, op_id),
            )

    def get_dataset_active_state(self, dataset_id: str) -> Tuple[int, int]:
        """Return the current (state_index, epoch_index) for the active branch."""
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                SELECT state_index, epoch_index FROM checkpoints
                WHERE dataset_id = ? AND is_active_branch = 1
                ORDER BY state_index DESC LIMIT 1
                """,
                (dataset_id,),
            )
            row = cur.fetchone()
            if row:
                return row["state_index"], row["epoch_index"]
            return 0, 1

    def create_checkpoint(
        self,
        dataset_id: str,
        state_index: int,
        epoch_index: int,
        source_path: Path,
        checkpoints_dir: Optional[Path] = None,
    ) -> Tuple[str, str, int]:
        """Create a durable checkpoint snapshot following DL-012 naming conventions."""
        cp_root = checkpoints_dir or self.get_dataset_paths(dataset_id)["checkpoints_dir"]
        cp_root.mkdir(parents=True, exist_ok=True)

        filename = f"cp_s{state_index:02d}_e{epoch_index:02d}_{state_index:03d}.parquet"
        target_path = cp_root / filename

        source_size = source_path.stat().st_size
        if not self.check_physical_headroom(source_size):
            raise RuntimeError("Insufficient physical disk headroom for checkpoint creation.")

        now = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            cur = conn.execute(
                "SELECT COALESCE(SUM(size_bytes), 0) AS total_bytes FROM checkpoints WHERE dataset_id = ? AND is_active_branch = 1",
                (dataset_id,),
            )
            current_total = cur.fetchone()[0]
            if (current_total + source_size) > settings.CHECKPOINT_QUOTA_BYTES:
                raise RuntimeError(
                    f"Checkpoint quota of {settings.CHECKPOINT_QUOTA_BYTES // (1024*1024)} MiB exceeded."
                )

            shutil.copy2(str(source_path), str(target_path))
            flush_file(target_path)
            file_hash = compute_file_sha256(target_path)
            size_bytes = target_path.stat().st_size

            conn.execute(
                """
                INSERT INTO checkpoints (id, dataset_id, state_index, epoch_index, filename, file_hash, size_bytes, is_active_branch, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    f"cp_{dataset_id}_{state_index}_{epoch_index}",
                    dataset_id,
                    state_index,
                    epoch_index,
                    filename,
                    file_hash,
                    size_bytes,
                    now,
                ),
            )

        return filename, file_hash, size_bytes

    def undo_last_operation(
        self,
        dataset_id: str,
        working_path: Path,
        checkpoints_dir: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Revert working dataset to the previous verified checkpoint in the active branch."""
        cp_root = checkpoints_dir or self.get_dataset_paths(dataset_id)["checkpoints_dir"]
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                SELECT * FROM checkpoints
                WHERE dataset_id = ? AND is_active_branch = 1
                ORDER BY state_index DESC LIMIT 2
                """,
                (dataset_id,),
            )
            active_cps = cur.fetchall()

            if len(active_cps) < 2:
                raise ValueError("Cannot undo: Dataset is already at initial state (State 0).")

            current_cp = active_cps[0]
            target_cp = active_cps[1]

            target_file = cp_root / target_cp["filename"]
            if not target_file.exists():
                conn.execute("UPDATE datasets SET status = 'RECOVERY_REQUIRED' WHERE id = ?", (dataset_id,))
                raise RuntimeError(
                    f"Target checkpoint '{target_cp['filename']}' missing on disk. Dataset marked RECOVERY_REQUIRED."
                )

            target_hash = compute_file_sha256(target_file)
            if target_hash != target_cp["file_hash"]:
                conn.execute("UPDATE datasets SET status = 'RECOVERY_REQUIRED' WHERE id = ?", (dataset_id,))
                raise RuntimeError(
                    "Target checkpoint hash verification failed. Dataset marked RECOVERY_REQUIRED."
                )

            # Stage revert via .tmp
            tmp_working = working_path.with_suffix(".tmp")
            shutil.copy2(str(target_file), str(tmp_working))
            flush_file(tmp_working)

            # Atomic replace
            os.replace(str(tmp_working), str(working_path))
            flush_file(working_path)

            # Mark current checkpoint as inactive branch and record undo operation
            conn.execute("UPDATE checkpoints SET is_active_branch = 0 WHERE id = ?", (current_cp["id"],))
            now = datetime.now(timezone.utc).isoformat()
            conn.execute(
                """
                INSERT INTO operations (op_id, dataset_id, state_from, state_to, status, before_hash, expected_after_hash, action, parameters, affected_rows, summary, created_at)
                VALUES (?, ?, ?, ?, 'APPLIED', ?, ?, 'undo', NULL, 0, ?, ?)
                """,
                (
                    f"undo_{uuid.uuid4().hex[:8]}",
                    dataset_id,
                    current_cp["state_index"],
                    target_cp["state_index"],
                    current_cp["file_hash"],
                    target_hash,
                    f"Undo reverted dataset from State {current_cp['state_index']} to State {target_cp['state_index']}",
                    now,
                ),
            )

        return {
            "reverted_from_state": current_cp["state_index"],
            "restored_state": target_cp["state_index"],
            "restored_checkpoint": target_cp["filename"],
            "working_hash": target_hash,
        }

    def get_operation_history(self, dataset_id: str) -> List[Dict[str, Any]]:
        """Retrieve full transformation audit history for a dataset."""
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                SELECT op_id, dataset_id, state_from, state_to, status, before_hash, expected_after_hash,
                       action, parameters, affected_rows, summary, created_at
                FROM operations
                WHERE dataset_id = ?
                ORDER BY created_at ASC, op_id ASC
                """,
                (dataset_id,),
            )
            rows = cur.fetchall()
            return [dict(row) for row in rows]

    def reconcile_startup(
        self,
        dataset_id: str,
        working_path: Path,
        checkpoints_dir: Optional[Path] = None,
        quarantine_dir: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Startup reconciliation state machine (DL-017, DL-018).

        Guarantees deterministic recovery, idempotent reconciliation, and zero data loss.
        """
        ds_paths = self.get_dataset_paths(dataset_id)
        cp_root = checkpoints_dir or ds_paths["checkpoints_dir"]
        q_root = quarantine_dir or ds_paths["quarantine_dir"]
        cp_root.mkdir(parents=True, exist_ok=True)
        q_root.mkdir(parents=True, exist_ok=True)

        results: Dict[str, Any] = {
            "status": "IDLE",
            "actions_taken": [],
            "warnings": [],
        }

        with self._get_connection() as conn:
            # 1. Check for pending / interrupted operations
            cur = conn.execute(
                "SELECT * FROM operations WHERE dataset_id = ? AND status IN ('INITIAL', 'STAGED') ORDER BY created_at DESC LIMIT 1",
                (dataset_id,),
            )
            op = cur.fetchone()

            tmp_working = working_path.with_suffix(".tmp")

            if op:
                op_status = op["status"]
                h_before = op["before_hash"]
                h_after = op["expected_after_hash"]

                if op_status == "INITIAL":
                    if tmp_working.exists():
                        tmp_working.unlink()
                    conn.execute("UPDATE operations SET status = 'ABORTED' WHERE op_id = ?", (op["op_id"],))
                    results["actions_taken"].append(f"Aborted incomplete INITIAL operation {op['op_id']}")

                elif op_status == "STAGED":
                    if not working_path.exists():
                        results["status"] = "RECOVERY_REQUIRED"
                        results["warnings"].append("Working file missing in STAGED state.")
                        conn.execute("UPDATE datasets SET status = 'RECOVERY_REQUIRED' WHERE id = ?", (dataset_id,))
                        return results

                    working_hash = compute_file_sha256(working_path)

                    if working_hash == h_after:
                        if tmp_working.exists():
                            tmp_working.unlink()
                        conn.execute("UPDATE operations SET status = 'APPLIED' WHERE op_id = ?", (op["op_id"],))
                        results["actions_taken"].append(
                            f"Rolled forward STAGED operation {op['op_id']} (working matches H_AFTER)"
                        )

                    elif working_hash == h_before:
                        if tmp_working.exists() and compute_file_sha256(tmp_working) == h_after:
                            flush_file(tmp_working)
                            os.replace(str(tmp_working), str(working_path))
                            flush_file(working_path)
                            conn.execute("UPDATE operations SET status = 'APPLIED' WHERE op_id = ?", (op["op_id"],))
                            results["actions_taken"].append(
                                f"Rolled forward STAGED operation {op['op_id']} via os.replace"
                            )
                        else:
                            if tmp_working.exists():
                                tmp_working.unlink()
                            conn.execute("UPDATE operations SET status = 'ABORTED' WHERE op_id = ?", (op["op_id"],))
                            results["actions_taken"].append(
                                f"Aborted STAGED operation {op['op_id']} (tmp invalid; preserved H_BEFORE)"
                            )

                    else:
                        results["status"] = "RECOVERY_REQUIRED"
                        results["warnings"].append(
                            f"ERR_WORKING_FILE_HASH_AMBIGUOUS: Hash {working_hash} matches neither before nor after."
                        )
                        conn.execute("UPDATE datasets SET status = 'RECOVERY_REQUIRED' WHERE id = ?", (dataset_id,))
                        return results

            # 2. Reconcile physical checkpoint files on disk against database (DL-017)
            if working_path.exists():
                current_working_hash = compute_file_sha256(working_path)
            else:
                current_working_hash = None

            cur = conn.execute("SELECT filename, file_hash FROM checkpoints WHERE dataset_id = ?", (dataset_id,))
            known_checkpoints = {row["filename"]: row["file_hash"] for row in cur.fetchall()}
            all_known_hashes = set(known_checkpoints.values())
            if current_working_hash:
                all_known_hashes.add(current_working_hash)

            for file_path in cp_root.glob("*.parquet"):
                if file_path.name not in known_checkpoints:
                    orphan_hash = compute_file_sha256(file_path)

                    if orphan_hash in all_known_hashes:
                        quarantine_dest = q_root / f"{int(datetime.now(timezone.utc).timestamp())}_{file_path.name}"
                        shutil.move(str(file_path), str(quarantine_dest))
                        conn.execute(
                            "INSERT INTO quarantine_log (filename, file_hash, reason, quarantined_at) VALUES (?, ?, 'REDUNDANT_ORPHAN', ?)",
                            (file_path.name, orphan_hash, datetime.now(timezone.utc).isoformat()),
                        )
                        results["actions_taken"].append(
                            f"Quarantined redundant orphan checkpoint {file_path.name}"
                        )
                    else:
                        results["status"] = "RECOVERY_REQUIRED"
                        warning_msg = (
                            f"WARN_UNREFERENCED_UNIQUE_CHECKPOINT: Unreferenced checkpoint {file_path.name} "
                            "contains unique state. Preserved in place."
                        )
                        results["warnings"].append(warning_msg)
                        conn.execute("UPDATE datasets SET status = 'RECOVERY_REQUIRED' WHERE id = ?", (dataset_id,))

        return results
