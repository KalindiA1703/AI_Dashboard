"""Acceptance Tests T-08, T-10, T-13: Storage Engine and Crash Recovery."""

import shutil
from pathlib import Path
import pytest

from app.core.config import settings
from app.services.storage import StorageEngine, compute_file_sha256

@pytest.fixture
def clean_storage_env(tmp_path: Path):
    """Create isolated temporary storage environment for testing crash recovery."""
    db_file = tmp_path / "test_metadata.db"
    engine = StorageEngine(db_path=db_file)
    
    # Override settings directories temporarily
    orig_checkpoints = settings.CHECKPOINTS_PATH
    orig_quarantine = settings.QUARANTINE_PATH
    settings.CHECKPOINTS_PATH = tmp_path / "checkpoints"
    settings.QUARANTINE_PATH = tmp_path / "checkpoints" / "quarantine"
    settings.CHECKPOINTS_PATH.mkdir(parents=True, exist_ok=True)
    settings.QUARANTINE_PATH.mkdir(parents=True, exist_ok=True)
    
    yield engine, tmp_path
    
    settings.CHECKPOINTS_PATH = orig_checkpoints
    settings.QUARANTINE_PATH = orig_quarantine

def test_t08_redundant_orphan_quarantined(clean_storage_env):
    """T-08: If an unreferenced checkpoint matches the active working file, it is safely quarantined."""
    engine, tmp_path = clean_storage_env
    dataset_id = "ds_test_01"
    
    # 1. Create working file
    working_file = tmp_path / "working.parquet"
    working_file.write_bytes(b"DATASET_STATE_1_BYTES")
    working_hash = compute_file_sha256(working_file)
    
    # 2. Simulate redundant orphan checkpoint left on disk
    orphan_cp = settings.CHECKPOINTS_PATH / "cp_s01_e01_001.parquet"
    orphan_cp.write_bytes(b"DATASET_STATE_1_BYTES")
    
    # 3. Run reconciliation
    res = engine.reconcile_startup(dataset_id=dataset_id, working_path=working_file)
    
    assert res["status"] == "IDLE"
    assert not orphan_cp.exists()
    
    # Check that it was moved to quarantine
    quarantined_files = list(settings.QUARANTINE_PATH.glob("*cp_s01_e01_001.parquet"))
    assert len(quarantined_files) == 1

def test_t08_unique_orphan_preserved_in_place(clean_storage_env):
    """T-08: If an unreferenced checkpoint contains unique data, it MUST NOT be deleted or quarantined."""
    engine, tmp_path = clean_storage_env
    dataset_id = "ds_test_02"
    
    # 1. Create working file
    working_file = tmp_path / "working.parquet"
    working_file.write_bytes(b"ACTIVE_DATASET_STATE")
    
    # 2. Simulate unique unreferenced checkpoint
    unique_orphan = settings.CHECKPOINTS_PATH / "cp_s02_e01_002.parquet"
    unique_orphan.write_bytes(b"DIFFERENT_UNIQUE_DATASET_STATE")
    
    # 3. Run reconciliation
    res = engine.reconcile_startup(dataset_id=dataset_id, working_path=working_file)
    
    # Pass criteria: Status must be RECOVERY_REQUIRED, file remains untouched in checkpoints
    assert res["status"] == "RECOVERY_REQUIRED"
    assert any("WARN_UNREFERENCED_UNIQUE_CHECKPOINT" in w for w in res["warnings"])
    assert unique_orphan.exists()
    assert len(list(settings.QUARANTINE_PATH.glob("*"))) == 0

def test_t10_working_file_hash_ambiguous(clean_storage_env):
    """T-10: If working file matches neither H_BEFORE nor H_AFTER, fail-stop to RECOVERY_REQUIRED."""
    engine, tmp_path = clean_storage_env
    dataset_id = "ds_test_03"
    
    with engine._get_connection() as conn:
        conn.execute("INSERT INTO datasets (id, name, original_filename, original_hash, logical_fingerprint, created_at) VALUES (?, 'Test', 'test.csv', 'hash', 'fp', datetime('now'))", (dataset_id,))
    
    # Stage operation with H_BEFORE = hash(BEFORE) and H_AFTER = hash(AFTER)
    h_before = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    h_after = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    engine.stage_operation_stage_1("op_1", dataset_id, 0, 1, h_before)
    engine.stage_operation_stage_2("op_1", h_after)
    
    # Working file has torn or corrupted bytes matching neither
    working_file = tmp_path / "working.parquet"
    working_file.write_bytes(b"TORN_CORRUPTED_BYTES")
    
    res = engine.reconcile_startup(dataset_id=dataset_id, working_path=working_file)
    
    assert res["status"] == "RECOVERY_REQUIRED"
    assert any("ERR_WORKING_FILE_HASH_AMBIGUOUS" in w for w in res["warnings"])
    assert working_file.exists()  # Never automatically overwrite

def test_t13_staged_recovery_missing_tmp_aborts_safely(clean_storage_env):
    """T-13: In STAGED state, if working file matches H_BEFORE and tmp is missing, abort safely."""
    engine, tmp_path = clean_storage_env
    dataset_id = "ds_test_04"
    
    with engine._get_connection() as conn:
        conn.execute("INSERT INTO datasets (id, name, original_filename, original_hash, logical_fingerprint, created_at) VALUES (?, 'Test', 'test.csv', 'hash', 'fp', datetime('now'))", (dataset_id,))
    
    working_file = tmp_path / "working.parquet"
    working_file.write_bytes(b"INITIAL_VALID_STATE")
    h_before = compute_file_sha256(working_file)
    h_after = "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
    
    engine.stage_operation_stage_1("op_staged_1", dataset_id, 0, 1, h_before)
    engine.stage_operation_stage_2("op_staged_1", h_after)
    
    # Ensure working.parquet.tmp does NOT exist
    tmp_working = working_file.with_suffix(".tmp")
    tmp_working.unlink(missing_ok=True)
    
    res = engine.reconcile_startup(dataset_id=dataset_id, working_path=working_file)
    
    assert res["status"] == "IDLE"
    assert any("Aborted STAGED operation" in a for a in res["actions_taken"])
    assert working_file.read_bytes() == b"INITIAL_VALID_STATE"

def test_t13_staged_recovery_valid_tmp_rolls_forward(clean_storage_env):
    """T-13: In STAGED state, if working file matches H_BEFORE and tmp matches H_AFTER, roll forward."""
    engine, tmp_path = clean_storage_env
    dataset_id = "ds_test_05"
    
    with engine._get_connection() as conn:
        conn.execute("INSERT INTO datasets (id, name, original_filename, original_hash, logical_fingerprint, created_at) VALUES (?, 'Test', 'test.csv', 'hash', 'fp', datetime('now'))", (dataset_id,))
    
    working_file = tmp_path / "working.parquet"
    working_file.write_bytes(b"INITIAL_VALID_STATE")
    h_before = compute_file_sha256(working_file)
    
    tmp_working = working_file.with_suffix(".tmp")
    tmp_working.write_bytes(b"TRANSFORMED_NEW_STATE")
    h_after = compute_file_sha256(tmp_working)
    
    engine.stage_operation_stage_1("op_staged_2", dataset_id, 0, 1, h_before)
    engine.stage_operation_stage_2("op_staged_2", h_after)
    
    res = engine.reconcile_startup(dataset_id=dataset_id, working_path=working_file)
    
    assert res["status"] == "IDLE"
    assert any("Rolled forward" in a for a in res["actions_taken"])
    # Working file has been replaced with the transformed state
    assert working_file.read_bytes() == b"TRANSFORMED_NEW_STATE"
    assert not tmp_working.exists()
