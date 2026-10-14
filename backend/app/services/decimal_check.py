"""Raw CSV high-precision numeric token validator (DL-021, T-12).

Detects numeric tokens exceeding IEEE 754 Float64 representation precision
to prevent silent truncation, rounding errors, or data corruption in V1.
"""

import re
from typing import Optional, Tuple

NUMERIC_TOKEN_PATTERN = re.compile(r"^[+-]?(?:(?:\d*\.\d+)|(?:\d+\.?))(?:[eE][+-]?\d+)?$")

class ExcessDecimalPrecisionError(Exception):
    """Raised when an ingested raw CSV token has precision exceeding IEEE 754 Float64."""
    def __init__(self, token: str, row_idx: int, col_name: str, significant_digits: int):
        super().__init__(
            f"ERR_UNSUPPORTED_DECIMAL_PRECISION: Column '{col_name}' at row {row_idx} contains "
            f"high-precision numeric token '{token}' ({significant_digits} significant digits). "
            f"Converting to Float64 would cause silent precision loss. V1 requires string storage "
            f"or explicit precision configuration."
        )
        self.token = token
        self.row_idx = row_idx
        self.col_name = col_name
        self.significant_digits = significant_digits

def count_significant_digits(token: str) -> int:
    """Calculate the number of significant digits in a numeric string."""
    clean = token.strip().lstrip("+-")
    if "e" in clean or "E" in clean:
        parts = re.split(r"[eE]", clean)
        mantissa = parts[0].replace(".", "")
    else:
        mantissa = clean.replace(".", "")
    
    # Strip leading zeros
    trimmed = mantissa.lstrip("0")
    return len(trimmed) if trimmed else 1

def validate_numeric_token(token: str, row_idx: int, col_name: str) -> None:
    """Validate a raw CSV text token for precision safety.
    
    Raises:
        ExcessDecimalPrecisionError: If precision exceeds Float64 limits.
    """
    token_str = token.strip()
    if not token_str or not NUMERIC_TOKEN_PATTERN.match(token_str):
        return  # Not a numeric token or empty string
        
    sig_digits = count_significant_digits(token_str)
    
    # IEEE 754 double precision has 53 bits (~15-17 significant decimal digits)
    if sig_digits > 15:
        # Check if float conversion loses precision
        try:
            val_float = float(token_str)
            # Reconstruct representation with high precision formatting
            # If the float cannot differentiate or truncates significant digits
            float_str = f"{val_float:.17g}"
            # Compare normalized digits
            norm_orig = token_str.lstrip("0").lower()
            norm_float = float_str.lstrip("0").lower()
            if norm_orig != norm_float:
                raise ExcessDecimalPrecisionError(
                    token=token_str,
                    row_idx=row_idx,
                    col_name=col_name,
                    significant_digits=sig_digits
                )
        except ValueError:
            pass
