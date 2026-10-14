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
        before_hash: str
    ) -> None:
        """Stage 1: Record operation intent before applying in-memory transformation."""
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO operations (op_id, dataset_id, state_from, state_to, status, before_hash, expected_after_hash, created_at)
                VALUES (?, ?, ?, ?, 'INITIAL', ?, NULL, ?)
                """,
                (op_id, dataset_id, state_from, state_to, before_hash, datetime.now(timezone.utc).isoformat())
            )

    def stage_operation_stage_2(self, op_id: str, expected_after_hash: str) -> None:
        """Stage 2: Record verified after-hash of staged working.parquet.tmp before atomic replace."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE operations SET status = 'STAGED', expected_after_hash = ? WHERE op_id = ?",
                (expected_after_hash, op_id)
            )

    def finalize_operation(
        self,
        op_id: str,
        dataset_id: str,
        state_index: int,
        epoch_index: int,
        checkpoint_filename: str,
        checkpoint_hash: str,
        checkpoint_size: int
    ) -> None:
        """Finalize operation: mark APPLIED and record official checkpoint."""
        now = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            conn.execute("UPDATE operations SET status = 'APPLIED' WHERE op_id = ?", (op_id,))
            conn.execute(
                """
                INSERT INTO checkpoints (id, dataset_id, state_index, epoch_index, filename, file_hash, size_bytes, is_active_branch, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (f"cp_{op_id}", dataset_id, state_index, epoch_index, checkpoint_filename, checkpoint_hash, checkpoint_size, now)
            )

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
