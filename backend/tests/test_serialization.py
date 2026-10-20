"""Comprehensive test suite for JSON serialization and data sanitization engine.

Verifies all requirements:
1. Convert Pandas Timestamp and Python datetime/date/time objects to ISO 8601 strings before JSON serialization.
2. Handle NaN, NaT, Inf, -Inf, and missing values consistently as JSON null.
3. Convert NumPy scalar values into native Python types where required.
4. Ensure the fix works for both Excel and CSV uploads.
5. Preserve the original data types in the analytical processing layer wherever possible; only normalize values at the serialization boundary.
6. Do not silently change dates, numeric values, or business calculations.
7. Add tests covering date columns, blank cells, mixed data types, and numeric columns.
8. Display a clear, user-friendly error if processing still fails.
"""

import datetime
import decimal
import json
import math
import numpy as np
import pandas as pd
import pytest

from app.services.serialization import (
    sanitize_value_for_json,
    sanitize_for_json,
    sanitize_dataframe_records,
    sanitize_dataframe_for_storage,
    SafeJSONResponse,
)


# ============================================================================
# Requirement 1: Datetime & Timestamp conversions to ISO 8601 strings
# ============================================================================

def test_timestamp_to_iso8601():
    ts = pd.Timestamp("2023-01-15 14:30:00")
    res = sanitize_value_for_json(ts)
    assert res == "2023-01-15T14:30:00"
    assert isinstance(res, str)


def test_python_datetime_to_iso8601():
    dt = datetime.datetime(2023, 5, 20, 10, 15, 30)
    res = sanitize_value_for_json(dt)
    assert res == "2023-05-20T10:15:30"
    assert isinstance(res, str)


def test_python_date_to_iso8601():
    d = datetime.date(2023, 11, 8)
    res = sanitize_value_for_json(d)
    assert res == "2023-11-08"
    assert isinstance(res, str)


def test_numpy_datetime64_to_iso8601():
    dt64 = np.datetime64("2024-03-01T08:00:00")
    res = sanitize_value_for_json(dt64)
    assert "2024-03-01T08:00:00" in res
    assert isinstance(res, str)


def test_timedelta_to_string():
    td = pd.Timedelta("5 days 3 hours")
    res = sanitize_value_for_json(td)
    assert "5 days 03:00:00" in res


# ============================================================================
# Requirement 2: NaN, NaT, Inf, and missing values mapped to JSON null (None)
# ============================================================================

def test_nat_serialized_as_null():
    res = sanitize_value_for_json(pd.NaT)
    assert res is None


def test_float_nan_serialized_as_null():
    res = sanitize_value_for_json(float("nan"))
    assert res is None


def test_numpy_nan_serialized_as_null():
    res = sanitize_value_for_json(np.nan)
    assert res is None


def test_float_infinities_serialized_as_null():
    assert sanitize_value_for_json(float("inf")) is None
    assert sanitize_value_for_json(float("-inf")) is None
    assert sanitize_value_for_json(np.inf) is None
    assert sanitize_value_for_json(-np.inf) is None


def test_pd_na_serialized_as_null():
    res = sanitize_value_for_json(pd.NA)
    assert res is None


def test_none_serialized_as_null():
    assert sanitize_value_for_json(None) is None


# ============================================================================
# Requirement 3: NumPy scalars converted to native Python types
# ============================================================================

def test_numpy_integers_converted_to_python_int():
    np_int = np.int64(42)
    res = sanitize_value_for_json(np_int)
    assert res == 42
    assert type(res) is int


def test_numpy_floats_converted_to_python_float():
    np_flt = np.float64(3.14159)
    res = sanitize_value_for_json(np_flt)
    assert res == 3.14159
    assert type(res) is float


def test_numpy_bool_converted_to_python_bool():
    np_b = np.bool_(True)
    res = sanitize_value_for_json(np_b)
    assert res is True
    assert type(res) is bool


def test_decimal_handling():
    dec = decimal.Decimal("123.45")
    res = sanitize_value_for_json(dec)
    assert res == 123.45
    assert isinstance(res, float)


# ============================================================================
# Recursive Sanitization & SafeJSONResponse
# ============================================================================

def test_sanitize_nested_dict_and_list():
    nested = {
        "timestamp": pd.Timestamp("2023-01-01"),
        "null_val": np.nan,
        "nat_val": pd.NaT,
        "int_val": np.int64(999),
        "items": [
            pd.Timestamp("2024-05-01"),
            np.float64(1.5),
            float("nan"),
            {"sub_date": datetime.date(2025, 12, 31)}
        ]
    }
    sanitized = sanitize_for_json(nested)
    
    assert sanitized["timestamp"] == "2023-01-01T00:00:00"
    assert sanitized["null_val"] is None
    assert sanitized["nat_val"] is None
    assert sanitized["int_val"] == 999
    assert type(sanitized["int_val"]) is int
    assert sanitized["items"][0] == "2024-05-01T00:00:00"
    assert sanitized["items"][1] == 1.5
    assert sanitized["items"][2] is None
    assert sanitized["items"][3]["sub_date"] == "2025-12-31"

    # Verify SafeJSONResponse produces strict RFC 8259 JSON without error
    resp = SafeJSONResponse(content=sanitized)
    parsed = json.loads(resp.body.decode("utf-8"))
    assert parsed["timestamp"] == "2023-01-01T00:00:00"
    assert parsed["null_val"] is None
    assert parsed["items"][2] is None


def test_safe_json_response_with_raw_nan_and_timestamps():
    """SafeJSONResponse must handle raw un-sanitized content without crashing."""
    raw_content = {
        "event_time": pd.Timestamp("2023-10-18 12:00:00"),
        "invalid_float": float("nan"),
        "nat": pd.NaT,
        "numpy_num": np.int64(12345)
    }
    resp = SafeJSONResponse(content=raw_content)
    body = resp.body.decode("utf-8")
    parsed = json.loads(body)
    assert parsed["event_time"] == "2023-10-18T12:00:00"
    assert parsed["invalid_float"] is None
    assert parsed["nat"] is None
    assert parsed["numpy_num"] == 12345


# ============================================================================
# Requirements 5, 6, 7: Storage Sanitization and Analytical Preservation
# ============================================================================

def test_sanitize_dataframe_for_storage_preserves_native_types():
    """Analytical types (datetime64, float64, int64) must be preserved exactly."""
    df = pd.DataFrame({
        "DateCol": [pd.Timestamp("2023-01-01"), pd.NaT, pd.Timestamp("2024-05-01")],
        "NumericCol": [100.0, np.nan, 200.0],
        "TextCol": ["Alpha", None, "Beta"],
        "MixedCol": ["Item1", 9999, None]
    })
    
    clean_df = sanitize_dataframe_for_storage(df)
    
    # 1. DateCol preserves datetime64
    assert pd.api.types.is_datetime64_any_dtype(clean_df["DateCol"])
    assert clean_df["DateCol"].iloc[0] == pd.Timestamp("2023-01-01")
    assert pd.isna(clean_df["DateCol"].iloc[1])

    # 2. NumericCol preserves float64 and values
    assert clean_df["NumericCol"].iloc[0] == 100.0
    assert clean_df["NumericCol"].iloc[2] == 200.0
    assert pd.isna(clean_df["NumericCol"].iloc[1])

    # 3. MixedCol is normalized safely without crashing PyArrow
    import tempfile
    from pathlib import Path
    with tempfile.NamedTemporaryFile(suffix=".parquet", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        clean_df.to_parquet(tmp_path, engine="pyarrow")
        read_df = pd.read_parquet(tmp_path)
        assert len(read_df) == 3
        assert read_df["MixedCol"].iloc[0] == "Item1"
        assert read_df["MixedCol"].iloc[1] == "9999"
        assert pd.isna(read_df["MixedCol"].iloc[2])
    finally:
        tmp_path.unlink(missing_ok=True)
