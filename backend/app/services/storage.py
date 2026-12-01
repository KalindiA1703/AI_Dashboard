"""Crash-safe storage engine and reconciler (DL-012, DL-013, DL-017, DL-018, DL-019).

Guarantees:
- SQLite WAL with synchronous=FULL for ACID metadata integrity.
- Two-Stage Intent protocol preventing premature hash commitment.
- Deterministic STAGED crash recovery and unreferenced checkpoint preservation.
- Physical disk space and logical quota verification prior to mutation.
"""

import hashlib
import os
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

from app.core.config import settings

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
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or settings.DB_PATH
        settings.ensure_directories()
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        # DL-019: Durability contract
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = FULL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS datasets (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                original_hash TEXT NOT NULL,
                logical_fingerprint TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'IDLE',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS operations (
                op_id TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL,
                state_from INTEGER NOT NULL,
                state_to INTEGER NOT NULL,
                status TEXT NOT NULL, -- 'INITIAL', 'STAGED', 'APPLIED', 'ABORTED'
                before_hash TEXT NOT NULL,
                expected_after_hash TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id)
            );

            CREATE TABLE IF NOT EXISTS checkpoints (
                id TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL,
                state_index INTEGER NOT NULL,
                epoch_index INTEGER NOT NULL,
                filename TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                is_active_branch INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id)
            );

            CREATE TABLE IF NOT EXISTS quarantine_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                reason TEXT NOT NULL,
                quarantined_at TEXT NOT NULL
            );
            """)

            # Add optional audit columns if upgrading existing table
            for col_name, col_type in [
                ("action", "TEXT"),
                ("parameters", "TEXT"),
                ("affected_rows", "INTEGER"),
                ("summary", "TEXT")
            ]:
                try:
                    conn.execute(f"ALTER TABLE operations ADD COLUMN {col_name} {col_type};")
                except sqlite3.OperationalError:
                    pass

            for col_name, col_type in [
                ("analysis_mode", "TEXT DEFAULT 'standard'"),
                ("ingestion_meta", "TEXT"),
            ]:
                try:
                    conn.execute(f"ALTER TABLE datasets ADD COLUMN {col_name} {col_type};")
                except sqlite3.OperationalError:
                    pass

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
                "SELECT COALESCE(SUM(size_bytes), 0) FROM checkpoints WHERE dataset_id = ? AND is_active_branch = 1",
                (dataset_id,)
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
        parameters: Optional[str] = None
    ) -> None:
        """Stage 1: Record operation intent before applying in-memory transformation."""
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO operations (op_id, dataset_id, state_from, state_to, status, before_hash, expected_after_hash, action, parameters, created_at)
                VALUES (?, ?, ?, ?, 'INITIAL', ?, NULL, ?, ?, ?)
                """,
                (op_id, dataset_id, state_from, state_to, before_hash, action, parameters, datetime.now(timezone.utc).isoformat())
            )

    def stage_operation_stage_2(self, op_id: str, expected_after_hash: str) -> None:
        """Stage 2: Record verified after-hash of staged working.parquet.tmp before atomic replace."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE operations SET status = 'STAGED', expected_after_hash = ? WHERE op_id = ?",
                (expected_after_hash, op_id)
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
                (dataset_id,)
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
        source_path: Path
    ) -> Tuple[str, str, int]:
        """Create a durable checkpoint snapshot following DL-012 naming conventions."""
        filename = f"cp_s{state_index:02d}_e{epoch_index:02d}_{state_index:03d}.parquet"
        target_path = settings.CHECKPOINTS_PATH / filename

        source_size = source_path.stat().st_size
        if not self.check_physical_headroom(source_size):
            raise RuntimeError("Insufficient physical disk headroom for checkpoint creation.")
        if not self.check_logical_quota(dataset_id, source_size):
            raise RuntimeError(f"Checkpoint quota of {settings.CHECKPOINT_QUOTA_BYTES // (1024*1024)} MiB exceeded.")

        shutil.copy2(str(source_path), str(target_path))
        flush_file(target_path)
        file_hash = compute_file_sha256(target_path)
        size_bytes = target_path.stat().st_size

        now = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO checkpoints (id, dataset_id, state_index, epoch_index, filename, file_hash, size_bytes, is_active_branch, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (f"cp_{dataset_id}_{state_index}_{epoch_index}", dataset_id, state_index, epoch_index, filename, file_hash, size_bytes, now)
            )

        return filename, file_hash, size_bytes

    def undo_last_operation(self, dataset_id: str, working_path: Path) -> Dict[str, Any]:
        """Revert working dataset to the previous verified checkpoint in the active branch."""
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                SELECT * FROM checkpoints 
                WHERE dataset_id = ? AND is_active_branch = 1 
                ORDER BY state_index DESC LIMIT 2
                """,
                (dataset_id,)
            )
            active_cps = cur.fetchall()

            if len(active_cps) < 2:
                raise ValueError("Cannot undo: Dataset is already at initial state (State 0).")

            current_cp = active_cps[0]
            target_cp = active_cps[1]

            target_file = settings.CHECKPOINTS_PATH / target_cp["filename"]
            if not target_file.exists():
                conn.execute("UPDATE datasets SET status = 'RECOVERY_REQUIRED' WHERE id = ?", (dataset_id,))
                raise RuntimeError(f"Target checkpoint '{target_cp['filename']}' missing on disk. Dataset marked RECOVERY_REQUIRED.")

            target_hash = compute_file_sha256(target_file)
            if target_hash != target_cp["file_hash"]:
                conn.execute("UPDATE datasets SET status = 'RECOVERY_REQUIRED' WHERE id = ?", (dataset_id,))
                raise RuntimeError("Target checkpoint hash verification failed. Dataset marked RECOVERY_REQUIRED.")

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
                    now
                )
            )

        return {
            "reverted_from_state": current_cp["state_index"],
            "restored_state": target_cp["state_index"],
            "restored_checkpoint": target_cp["filename"],
            "working_hash": target_hash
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
                ORDER BY rowid ASC
                """,
                (dataset_id,)
            )
            rows = cur.fetchall()
            return [dict(row) for row in rows]


    def reconcile_startup(self, dataset_id: str, working_path: Path) -> Dict[str, Any]:
        """Startup reconciliation state machine (DL-017, DL-018).
        
        Guarantees deterministic recovery, idempotent reconciliation, and zero data loss.
        """
        results: Dict[str, Any] = {
            "status": "IDLE",
            "actions_taken": [],
            "warnings": []
        }

        with self._get_connection() as conn:
            # 1. Check for pending / interrupted operations
            cur = conn.execute(
                "SELECT * FROM operations WHERE dataset_id = ? AND status IN ('INITIAL', 'STAGED') ORDER BY rowid DESC LIMIT 1",
                (dataset_id,)
            )
            op = cur.fetchone()

            tmp_working = working_path.with_suffix(".tmp")
            
            if op:
                op_status = op["status"]
                h_before = op["before_hash"]
                h_after = op["expected_after_hash"]

                if op_status == "INITIAL":
                    # Stage 1 crash: transformation never committed stage 2
                    if tmp_working.exists():
                        tmp_working.unlink()
                    conn.execute("UPDATE operations SET status = 'ABORTED' WHERE op_id = ?", (op["op_id"],))
                    results["actions_taken"].append(f"Aborted incomplete INITIAL operation {op['op_id']}")

                elif op_status == "STAGED":
                    # Single deterministic policy for STAGED
                    if not working_path.exists():
                        results["status"] = "RECOVERY_REQUIRED"
                        results["warnings"].append("Working file missing in STAGED state.")
                        conn.execute("UPDATE datasets SET status = 'RECOVERY_REQUIRED' WHERE id = ?", (dataset_id,))
                        return results

                    working_hash = compute_file_sha256(working_path)

                    if working_hash == h_after:
                        # Case 1: Replace succeeded before crash
                        if tmp_working.exists():
                            tmp_working.unlink()
                        conn.execute("UPDATE operations SET status = 'APPLIED' WHERE op_id = ?", (op["op_id"],))
                        results["actions_taken"].append(f"Rolled forward STAGED operation {op['op_id']} (working matches H_AFTER)")

                    elif working_hash == h_before:
                        # Case 2 or 3: Replace not yet executed
                        if tmp_working.exists() and compute_file_sha256(tmp_working) == h_after:
                            # Valid staged output available: roll forward
                            flush_file(tmp_working)
                            os.replace(str(tmp_working), str(working_path))
                            flush_file(working_path)
                            conn.execute("UPDATE operations SET status = 'APPLIED' WHERE op_id = ?", (op["op_id"],))
                            results["actions_taken"].append(f"Rolled forward STAGED operation {op['op_id']} via os.replace")
                        else:
                            # Staged output missing or corrupt: abort safely, preserving H_BEFORE
                            if tmp_working.exists():
                                tmp_working.unlink()
                            conn.execute("UPDATE operations SET status = 'ABORTED' WHERE op_id = ?", (op["op_id"],))
                            results["actions_taken"].append(f"Aborted STAGED operation {op['op_id']} (tmp invalid; preserved H_BEFORE)")

                    else:
                        # Ambiguous working file hash: halt and require recovery
                        results["status"] = "RECOVERY_REQUIRED"
                        results["warnings"].append(f"ERR_WORKING_FILE_HASH_AMBIGUOUS: Hash {working_hash} matches neither before nor after.")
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

            # Inspect files on disk
            for file_path in settings.CHECKPOINTS_PATH.glob("*.parquet"):
                if file_path.name not in known_checkpoints:
                    orphan_hash = compute_file_sha256(file_path)
                    
                    if orphan_hash in all_known_hashes:
                        # Redundant snapshot: safe to quarantine
                        quarantine_dest = settings.QUARANTINE_PATH / f"{int(datetime.now(timezone.utc).timestamp())}_{file_path.name}"
                        shutil.move(str(file_path), str(quarantine_dest))
                        conn.execute(
                            "INSERT INTO quarantine_log (filename, file_hash, reason, quarantined_at) VALUES (?, ?, 'REDUNDANT_ORPHAN', ?)",
                            (file_path.name, orphan_hash, datetime.now(timezone.utc).isoformat())
                        )
                        results["actions_taken"].append(f"Quarantined redundant orphan checkpoint {file_path.name}")
                    else:
                        # Unique snapshot: MUST PRESERVE
                        results["status"] = "RECOVERY_REQUIRED"
                        warning_msg = f"WARN_UNREFERENCED_UNIQUE_CHECKPOINT: Unreferenced checkpoint {file_path.name} contains unique state. Preserved in place."
                        results["warnings"].append(warning_msg)
                        conn.execute("UPDATE datasets SET status = 'RECOVERY_REQUIRED' WHERE id = ?", (dataset_id,))

        return results
