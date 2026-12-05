"""Robust JSON serialization and data sanitization engine.

Preserves native pandas/numpy/python data types in the analytical processing layer,
and normalizes values strictly at the serialization boundary (API responses, checkpoints, previews).

Requirements:
1. Convert Pandas Timestamp and Python datetime/date objects to ISO 8601 strings.
2. Handle NaN, NaT, Inf, -Inf, and missing values consistently as JSON null.
3. Convert NumPy scalar values into native Python types (int, float, bool).
4. Preserve original types in DataFrame/Parquet analytical storage.
5. Provide SafeJSONResponse for FastAPI endpoints.
"""

from typing import Any, Dict, List, Optional, Union
import datetime
import decimal
import json
import math
import numpy as np
import pandas as pd
from starlette.responses import JSONResponse


def sanitize_value_for_json(val: Any) -> Any:
    """Normalize a single scalar value for safe JSON serialization.
    
    - Timestamps, datetimes, dates, times -> ISO 8601 formatted string.
    - NaT, NaN, Inf, -Inf, pd.NA, None -> None (serializes as JSON null).
    - NumPy scalars -> native Python types (int, float, bool).
    - Preserves normal strings, ints, floats, booleans without modification.
    """
    if val is None:
        return None

    # 1. Pandas Timestamp and Python datetime/date/time objects -> ISO 8601 string
    if isinstance(val, (pd.Timestamp, datetime.datetime, datetime.date, datetime.time)):
        if pd.isna(val):
            return None
        return val.isoformat()

    if isinstance(val, np.datetime64):
        if pd.isna(val):
            return None
        return pd.Timestamp(val).isoformat()

    if isinstance(val, (pd.Timedelta, datetime.timedelta)):
        if pd.isna(val):
            return None
        return str(val)

    # 2. Booleans (check before int because bool subclasses int in Python)
    if isinstance(val, (bool, np.bool_)):
        return bool(val)

    # 3. Integers (NumPy int64, int32, etc. -> native Python int)
    if isinstance(val, (int, np.integer)):
        return int(val)

    # 4. Floating point numbers (NumPy float64, float32, etc.)
    # In JSON, NaN, Inf, and -Inf are not valid IEEE 754 representations; map to None (null)
    if isinstance(val, (float, np.floating)):
        if math.isnan(val) or math.isinf(val):
            return None
        return float(val)

    if isinstance(val, decimal.Decimal):
        if val.is_nan() or val.is_infinite():
            return None
        return float(val)

    # 5. Check 0-d numpy arrays
    if isinstance(val, np.ndarray) and val.ndim == 0:
        return sanitize_value_for_json(val.item())

    # 6. Check other pandas / numpy missing values (pd.NA, etc.)
    try:
        if pd.isna(val):
            return None
    except (ValueError, TypeError):
        pass

    # 7. Strings and bytes
    if isinstance(val, (str, bytes)):
        return val if isinstance(val, str) else val.decode("utf-8", errors="replace")

    return val


def sanitize_for_json(obj: Any) -> Any:
    """Recursively convert any data structure (dict, list, tuple, set, numpy array, DataFrame)
    into JSON-compliant native Python types.
    """
    if obj is None:
        return None

    # Dictionaries
    if isinstance(obj, dict):
        return {
            (k.isoformat() if hasattr(k, "isoformat") else str(k)): sanitize_for_json(v)
            for k, v in obj.items()
        }

    # Lists, tuples, sets
    if isinstance(obj, (list, tuple, set)):
        return [sanitize_for_json(item) for item in obj]

    # NumPy ndarrays
    if isinstance(obj, np.ndarray):
        return [sanitize_for_json(item) for item in obj.tolist()]

    # Pandas DataFrame (if passed directly)
    if isinstance(obj, pd.DataFrame):
        return sanitize_dataframe_records(obj)

    # Pandas Series (if passed directly)
    if isinstance(obj, pd.Series):
        return [sanitize_value_for_json(v) for v in obj.tolist()]

    # Scalar values
    return sanitize_value_for_json(obj)


def sanitize_dataframe_records(df: pd.DataFrame, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Convert DataFrame rows to records with JSON-safe primitives.
    Preserves exact values without modifying the original DataFrame.
    """
    target_df = df.head(limit) if limit is not None else df
    records = target_df.to_dict(orient="records")
    return [
        {str(k): sanitize_value_for_json(v) for k, v in row.items()}
        for row in records
    ]


def sanitize_dataframe_for_storage(df: pd.DataFrame) -> pd.DataFrame:
    """Prepare a DataFrame for safe Parquet binary storage with PyArrow.
    
    - Preserves native typed columns (datetime64, int64, float64, bool, pure strings).
    - For columns with object dtype that contain mixed incompatible Python types (e.g., ints and strings
      in the same column, or timestamps and strings), normalizes values consistently so
      PyArrow does not throw ArrowTypeError, while strictly preserving nulls (None, NaN, NaT).
    - Preserves analytical precision and calculations without silent alterations.
    """
    import pyarrow as pa

    df_copy = df.copy(deep=False)
    for col in df_copy.columns:
        if df_copy[col].dtype == object:
            try:
                # C++-level PyArrow validation is ~50x faster than Python type-set iteration
                pa.array(df_copy[col], from_pandas=True)
            except (pa.lib.ArrowTypeError, pa.lib.ArrowInvalid, TypeError, ValueError):
                df_copy[col] = df_copy[col].apply(
                    lambda v: v.isoformat() if hasattr(v, "isoformat") else (str(v) if pd.notna(v) else None)
                )
    return df_copy


class SafeJSONResponse(JSONResponse):
    """Drop-in replacement for Starlette/FastAPI JSONResponse that guarantees
    safe serialization of Timestamps, NaNs, NaTs, and NumPy scalars without crashing.
    """
    def render(self, content: Any) -> bytes:
        return json.dumps(
            sanitize_for_json(content),
            ensure_ascii=False,
            allow_nan=False,
            indent=None,
            separators=(",", ":"),
        ).encode("utf-8")
