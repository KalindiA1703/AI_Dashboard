"""Acceptance Test T-02: Baseline Reconstruction and Deterministic Logical Fingerprint."""

import math
from app.services.fingerprint import compute_logical_fingerprint, encode_cell, TAG_NULL, TAG_FLOAT64, CANONICAL_NAN_BYTES

def test_t02_nan_distinct_from_null():
    """T-02: Quiet NaN must have a distinct byte encoding from NULL."""
    null_bytes = encode_cell(None)
    nan_bytes = encode_cell(float("nan"))
    
    assert null_bytes == TAG_NULL
    assert nan_bytes == TAG_FLOAT64 + CANONICAL_NAN_BYTES
    assert null_bytes != nan_bytes

def test_t02_deterministic_fingerprint_across_runs():
    """T-02: Exact same schema and rows must yield byte-for-byte identical SHA-256 fingerprint."""
    columns = ["id", "amount", "is_active", "notes"]
    rows = [
        [1, 100.5, True, "Alpha"],
        [2, float("nan"), False, "Beta"],
        [3, 0.0, True, None],
    ]
    
    fp1 = compute_logical_fingerprint(columns, rows)
    fp2 = compute_logical_fingerprint(columns, rows)
    
    assert fp1 == fp2
    assert len(fp1) == 64  # Valid SHA-256 hex string

def test_t02_fingerprint_sensitivity():
    """Any minor modification to cell, order, or type changes the logical fingerprint."""
    columns = ["id", "amount"]
    rows_orig = [[1, 10.0]]
    rows_diff_val = [[1, 10.1]]
    rows_diff_type = [[1, "10.0"]]
    
    fp_orig = compute_logical_fingerprint(columns, rows_orig)
    assert fp_orig != compute_logical_fingerprint(columns, rows_diff_val)
    assert fp_orig != compute_logical_fingerprint(columns, rows_diff_type)
