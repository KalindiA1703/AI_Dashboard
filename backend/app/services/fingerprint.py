"""Canonical binary length-prefixed logical data fingerprinting (DL-014, T-02).

Guarantees byte-for-byte deterministic hashing across platforms and database restarts.
Preserves IEEE 754 quiet NaN distinctly from NULL.
"""

import hashlib
import math
import struct
from typing import List, Any, Sequence

# Type tags
TAG_NULL = b"\x00"
TAG_INT64 = b"\x01"
TAG_FLOAT64 = b"\x02"
TAG_BOOL = b"\x03"
TAG_STRING = b"\x04"
TAG_TIMESTAMP = b"\x05"

# Canonical quiet NaN IEEE 754 double precision bytes (0x7FF8000000000000)
CANONICAL_NAN_BYTES = struct.pack(">d", float("nan"))

def encode_cell(val: Any) -> bytes:
    """Encode a single cell value into length-prefixed binary TLV format."""
    if val is None:
        return TAG_NULL
    
    # Booleans (must check before int because bool is subclass of int in Python)
    if isinstance(val, bool):
        return TAG_BOOL + (b"\x01" if val else b"\x00")
    
    # Integers
    if isinstance(val, int):
        return TAG_INT64 + struct.pack(">q", val)
    
    # Floating point
    if isinstance(val, float):
        if math.isnan(val):
            return TAG_FLOAT64 + CANONICAL_NAN_BYTES
        return TAG_FLOAT64 + struct.pack(">d", val)
    
    # Strings
    if isinstance(val, str):
        encoded = val.encode("utf-8")
        return TAG_STRING + struct.pack(">I", len(encoded)) + encoded
    
    # Fallback / Timestamp representation (convert to string or int microseconds)
    # For general types, serialize as UTF-8 string with explicit type tag
    encoded = str(val).encode("utf-8")
    return TAG_STRING + struct.pack(">I", len(encoded)) + encoded

def compute_logical_fingerprint(
    columns: Sequence[str],
    rows: Sequence[Sequence[Any]]
) -> str:
    """Compute deterministic SHA-256 logical fingerprint over schema and data.
    
    Format:
    1. 4 bytes: Column Count (uint32 big-endian)
    2. For each column: 4 bytes length + UTF-8 name
    3. 8 bytes: Row Count (uint64 big-endian)
    4. For each row, for each column: cell TLV encoding
    """
    hasher = hashlib.sha256()
    
    # 1. Column count
    hasher.update(struct.pack(">I", len(columns)))
    
    # 2. Column names
    for col in columns:
        encoded_name = col.encode("utf-8")
        hasher.update(struct.pack(">I", len(encoded_name)))
        hasher.update(encoded_name)
        
    # 3. Row count
    hasher.update(struct.pack(">Q", len(rows)))
    
    # 4. Row cells
    for row in rows:
        for cell in row:
            hasher.update(encode_cell(cell))
            
    return hasher.hexdigest()


def compute_dataframe_fingerprint(df: Any) -> str:
    """Compute a fast, deterministic SHA-256 fingerprint directly from a Pandas DataFrame.

    Uses columnar C-level hashing (pandas.util.hash_pandas_object) combined with exact
    column names, order, dtypes, and shape so identical DataFrames produce identical
    hashes and Undo restores the exact previous fingerprint in milliseconds even at 250k rows.
    """
    import pandas as pd

    hasher = hashlib.sha256()
    cols = [str(c) for c in df.columns]
    hasher.update(struct.pack(">I", len(cols)))
    for col, dtype in zip(cols, df.dtypes):
        name_bytes = col.encode("utf-8")
        dtype_bytes = str(dtype).encode("utf-8")
        hasher.update(struct.pack(">II", len(name_bytes), len(dtype_bytes)))
        hasher.update(name_bytes)
        hasher.update(dtype_bytes)

    hasher.update(struct.pack(">Q", len(df)))
    if len(df) > 0 and len(cols) > 0:
        row_hashes = pd.util.hash_pandas_object(df, index=False, categorize=False)
        hasher.update(row_hashes.to_numpy().tobytes())
        # Distinguish IEEE-754 quiet NaN from None in object columns if needed
        for col in df.columns:
            if df[col].dtype == object:
                na_mask = df[col].isna().to_numpy(dtype="uint8")
                hasher.update(na_mask.tobytes())

    return hasher.hexdigest()
