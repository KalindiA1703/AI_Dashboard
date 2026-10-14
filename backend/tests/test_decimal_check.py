"""Acceptance Test T-12: Raw CSV High-Precision Decimal Ingestion Rejection."""

import pytest
from app.services.decimal_check import validate_numeric_token, ExcessDecimalPrecisionError, count_significant_digits

def test_t12_raw_csv_excess_precision_rejection():
    """T-12: Numbers exceeding IEEE 754 precision must be rejected to prevent silent truncation."""
    high_precision_token = "1234567890123456.7890123456789"
    
    with pytest.raises(ExcessDecimalPrecisionError) as exc_info:
        validate_numeric_token(high_precision_token, row_idx=2, col_name="account_balance")
        
    err = str(exc_info.value)
    assert "ERR_UNSUPPORTED_DECIMAL_PRECISION" in err
    assert "account_balance" in err
    assert "row 2" in err
    assert exc_info.value.significant_digits > 15

def test_standard_precision_allowed():
    """Verify normal numbers within IEEE 754 precision pass validation."""
    validate_numeric_token("100.50", row_idx=1, col_name="account_balance")
    validate_numeric_token("99.99", row_idx=3, col_name="account_balance")
    validate_numeric_token("-42.0", row_idx=4, col_name="account_balance")
    validate_numeric_token("1000000", row_idx=5, col_name="account_balance")
    validate_numeric_token("", row_idx=6, col_name="account_balance")
    validate_numeric_token("N/A", row_idx=7, col_name="account_balance")
