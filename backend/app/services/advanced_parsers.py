"""Advanced deterministic parsers for currencies, units, accounting numbers, and mixed/fiscal dates."""

import math
import re
from typing import Any, Dict, Optional

import pandas as pd

CURRENCY_PREFIX_RE = re.compile(
    r"^\s*(?:₹|INR|Rs\.?|USD|EUR|GBP|AUD|CAD|JPY|[\$€£¥])\s*",
    re.IGNORECASE,
)
CURRENCY_SUFFIX_RE = re.compile(
    r"\s*(?:INR|USD|EUR|GBP|AUD|CAD|JPY|Rs\.?|₹|[\$€£¥])\s*$",
    re.IGNORECASE,
)
UNIT_MULTIPLIERS = {
    "k": 1_000.0,
    "m": 1_000_000.0,
    "b": 1_000_000_000.0,
    "t": 1_000_000_000_000.0,
    "l": 100_000.0,
    "lac": 100_000.0,
    "lakh": 100_000.0,
    "lakhs": 100_000.0,
    "cr": 10_000_000.0,
    "crore": 10_000_000.0,
    "crores": 10_000_000.0,
    "bps": 0.0001,
}
UNIT_TOKEN_RE = re.compile(
    r"^([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(k|m|b|t|cr|crores?|l|lac|lakhs?|bps)$",
    re.IGNORECASE,
)
EURO_DOT_THOUSANDS_RE = re.compile(r"^[+-]?\d{1,3}(?:\.\d{3})+,\d+$")
EURO_SIMPLE_COMMA_DECIMAL_RE = re.compile(r"^[+-]?\d+,\d{1,2}$")
FISCAL_QUARTER_RE = re.compile(
    r"^(?:(\d{4})\s*[-/]?\s*Q([1-4])|Q([1-4])\s*[-/]?\s*(\d{2,4}))$",
    re.IGNORECASE,
)
FISCAL_MONTH_RE = re.compile(r"^(\d{4})\s*M(\d{1,2})$", re.IGNORECASE)
FISCAL_YEAR_RE = re.compile(r"^FY\s*(\d{2,4})(?:\s*[-/]\s*(\d{2,4}))?$", re.IGNORECASE)

DATE_COLUMN_KEYWORDS = (
    "date",
    "time",
    "day",
    "hire",
    "exit",
    "birth",
    "period",
    "month",
    "quarter",
    "year",
    "created",
    "updated",
)


def parse_advanced_numeric(val: Any) -> Optional[float]:
    """Parse formatted currency, Indian/European numbers, accounting negatives, and unit suffixes."""
    if val is None:
        return None
    if isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
            return None
        return float(val)

    s = str(val).strip()
    if not s or s.lower() in ("nan", "none", "null", "na", "n/a", "-", "--"):
        return None

    is_negative = False
    if s.startswith("(") and s.endswith(")"):
        is_negative = True
        s = s[1:-1].strip()

    # Strip currencies and trailing percent
    s = CURRENCY_PREFIX_RE.sub("", s)
    s = CURRENCY_SUFFIX_RE.sub("", s)
    s = s.rstrip("%").strip()

    if not s:
        return None

    if s.startswith("-"):
        is_negative = not is_negative
        s = s[1:].strip()
    elif s.startswith("+"):
        s = s[1:].strip()

    # Handle European thousands/decimal (e.g. 1.234,56 or 12,50)
    if EURO_DOT_THOUSANDS_RE.match(s):
        s = s.replace(".", "").replace(",", ".")
    elif EURO_SIMPLE_COMMA_DECIMAL_RE.match(s):
        s = s.replace(",", ".")
    else:
        # Remove standard/Indian commas (12,34,567.89 -> 1234567.89)
        s = s.replace(",", "")

    # Check for magnitude unit suffixes (K, M, B, L, Cr, bps)
    m_unit = UNIT_TOKEN_RE.match(s)
    multiplier = 1.0
    if m_unit:
        s = m_unit.group(1)
        multiplier = UNIT_MULTIPLIERS[m_unit.group(2).lower()]

    try:
        num = float(s) * multiplier
    except ValueError:
        return None

    if math.isnan(num) or math.isinf(num):
        return None
    return -num if is_negative else num


def looks_like_advanced_numeric(val: str) -> bool:
    """Return True if string parses cleanly as an advanced numeric/currency/unit value."""
    return parse_advanced_numeric(val) is not None


_SIMPLE_NUM_STRIP_RE = re.compile(r"[\s,$€£¥%]")


def parse_numeric_series(series: pd.Series) -> pd.Series:
    """Fast vectorized/memoized numeric parsing for large Series (handles currencies, Indian/Euro commas, units)."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce").astype("float64")

    uniques = series.dropna().unique()
    if len(uniques) == 0:
        return pd.Series(float("nan"), index=series.index, dtype="float64")

    # Deduplicate unique values -> exact parse_advanced_numeric without repeating work on duplicate strings
    lookup = {v: parse_advanced_numeric(v) for v in uniques}
    return pd.to_numeric(series.map(lookup), errors="coerce").astype("float64")


_DT_SENTINELS = {"nan", "nat", "none", "null", "na", "n/a", "-", "--"}
_EXCEL_SERIAL_STR_RE = re.compile(r"\d{5}(?:\.\d+)?")
_HAS_DIGIT_RE = re.compile(r"\d")


def _normalize_year(yr_str: str) -> int:
    yr = int(yr_str)
    if yr < 100:
        return 2000 + yr if yr < 70 else 1900 + yr
    return yr


def parse_advanced_datetime(val: Any, dayfirst: bool = False) -> Optional[pd.Timestamp]:
    """Parse standard dates, mixed dates, Excel serial numbers, and fiscal periods (Q1/FY/M)."""
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return None
    if isinstance(val, pd.Timestamp):
        return None if pd.isna(val) else val

    # Excel serial date heuristic (approx 1954 to 2091)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        if 20000 <= float(val) <= 70000:
            try:
                return pd.Timestamp("1899-12-30") + pd.to_timedelta(float(val), unit="D")
            except Exception:
                return None
        return None

    s = str(val).strip()
    if not s or s.lower() in _DT_SENTINELS:
        return None

    # Pure numeric string matching Excel serial range
    if _EXCEL_SERIAL_STR_RE.fullmatch(s):
        num = float(s)
        if 20000 <= num <= 70000:
            return pd.Timestamp("1899-12-30") + pd.to_timedelta(num, unit="D")

    # Fiscal Quarter: 2025-Q1 or Q1 2025
    m_q = FISCAL_QUARTER_RE.match(s)
    if m_q:
        if m_q.group(1):
            year = _normalize_year(m_q.group(1))
            q = int(m_q.group(2))
        else:
            q = int(m_q.group(3))
            year = _normalize_year(m_q.group(4))
        month = (q - 1) * 3 + 1
        return pd.Timestamp(year=year, month=month, day=1)

    # Economic Month: 2024M03
    m_m = FISCAL_MONTH_RE.match(s)
    if m_m:
        year = int(m_m.group(1))
        month = int(m_m.group(2))
        if 1 <= month <= 12:
            return pd.Timestamp(year=year, month=month, day=1)

    # Fiscal Year: FY24-25 -> 2024-04-01, FY2025 -> 2025-01-01
    m_fy = FISCAL_YEAR_RE.match(s)
    if m_fy:
        y1 = _normalize_year(m_fy.group(1))
        if m_fy.group(2):
            return pd.Timestamp(year=y1, month=4, day=1)
        return pd.Timestamp(year=y1, month=1, day=1)

    parsed = pd.to_datetime(s, dayfirst=dayfirst, errors="coerce")
    if pd.isna(parsed):
        return None
    return parsed


def parse_datetime_series(series: pd.Series, dayfirst: bool = False) -> pd.Series:
    """Fast vectorized/batch datetime parsing for large Series (standard, mixed, Excel serials, fiscal)."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series

    if pd.api.types.is_numeric_dtype(series):
        num_s = pd.to_numeric(series, errors="coerce")
        valid_serial = (num_s >= 20000) & (num_s <= 70000)
        out = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
        if valid_serial.any():
            out.loc[valid_serial] = pd.Timestamp("1899-12-30") + pd.to_timedelta(
                num_s.loc[valid_serial], unit="D"
            )
        return out

    uniques = series.dropna().unique()
    if len(uniques) == 0:
        return pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

    parsed_map: Dict[Any, Any] = {}
    str_candidates: list[tuple[Any, str]] = []

    for v in uniques:
        if isinstance(v, pd.Timestamp):
            parsed_map[v] = pd.NaT if pd.isna(v) else v
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            fv = float(v)
            if not math.isnan(fv) and 20000 <= fv <= 70000:
                parsed_map[v] = pd.Timestamp("1899-12-30") + pd.to_timedelta(fv, unit="D")
            else:
                parsed_map[v] = pd.NaT
        else:
            s = str(v).strip()
            if not s or s.lower() in _DT_SENTINELS:
                parsed_map[v] = pd.NaT
            elif (
                _EXCEL_SERIAL_STR_RE.fullmatch(s)
                or FISCAL_QUARTER_RE.match(s)
                or FISCAL_MONTH_RE.match(s)
                or FISCAL_YEAR_RE.match(s)
            ):
                res = parse_advanced_datetime(v, dayfirst=dayfirst)
                parsed_map[v] = pd.NaT if res is None else res
            else:
                str_candidates.append((v, s))

    if str_candidates:
        batch_dt = pd.to_datetime(
            [s for _, s in str_candidates],
            format="mixed",
            dayfirst=dayfirst,
            errors="coerce",
        )
        for (orig_v, _), dt_val in zip(str_candidates, batch_dt):
            parsed_map[orig_v] = pd.NaT if pd.isna(dt_val) else dt_val

    return pd.to_datetime(series.map(parsed_map), errors="coerce")


def detect_date_column_profile(series: pd.Series, col_name: str) -> Optional[Dict[str, Any]]:
    """Inspect a non-datetime column to see if it holds unparsed dates, Excel serials, or fiscal periods."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return None

    non_null = series.dropna()
    if len(non_null) < 3:
        return None

    col_lower = col_name.lower()
    has_date_keyword = any(k in col_lower for k in DATE_COLUMN_KEYWORDS)

    # Excel serial dates stored in numeric column (only if column name hints at date)
    if pd.api.types.is_numeric_dtype(series):
        if not has_date_keyword:
            return None
        sample = non_null.head(100)
        serial_hits = int(((sample >= 20000) & (sample <= 70000)).sum())
        if serial_hits >= max(3, int(len(sample) * 0.7)):
            return {
                "column": col_name,
                "matched_count": int(((non_null >= 20000) & (non_null <= 70000)).sum()),
                "has_fiscal": False,
                "has_ambiguous_slash": False,
                "has_excel_serial": True,
                "samples": [str(v) for v in non_null.head(3).tolist()],
            }
        return None

    if series.dtype != object and str(series.dtype) != "string":
        return None

    samples = [str(v).strip() for v in non_null.head(150).tolist() if str(v).strip() != ""]
    if len(samples) < 3:
        return None

    # Fast gate: dates/serials/fiscal periods always contain at least one digit
    digit_samples = [s for s in samples if _HAS_DIGIT_RE.search(s)]
    if len(digit_samples) < 3:
        return None

    # Guard against pure numeric text columns (e.g., "100", "200") being parsed as dates unless Excel serial
    numeric_like = sum(
        1 for s in samples
        if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", s) and not (len(s) == 5 and 20000 <= int(float(s)) <= 70000)
    )
    if numeric_like >= int(len(samples) * 0.5) and not has_date_keyword:
        return None

    parsed_hits = 0
    fiscal_hits = 0
    slash_dmy = 0
    slash_mdy = 0
    has_slash_pattern = False
    batch_candidates: list[str] = []

    for val in digit_samples:
        if FISCAL_QUARTER_RE.match(val) or FISCAL_MONTH_RE.match(val) or FISCAL_YEAR_RE.match(val):
            fiscal_hits += 1
            parsed_hits += 1
            continue
        if _EXCEL_SERIAL_STR_RE.fullmatch(val):
            num = float(val)
            if 20000 <= num <= 70000:
                parsed_hits += 1
            continue
        m_slash = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})$", val)
        if m_slash:
            has_slash_pattern = True
            p1, p2 = int(m_slash.group(1)), int(m_slash.group(2))
            if p1 > 12 and p2 <= 12:
                slash_dmy += 1
            elif p2 > 12 and p1 <= 12:
                slash_mdy += 1
        batch_candidates.append(val)

    if batch_candidates:
        dt_mdy = pd.to_datetime(batch_candidates, format="mixed", dayfirst=False, errors="coerce")
        na_mask = dt_mdy.isna()
        parsed_hits += int((~na_mask).sum())
        if na_mask.any():
            remaining = [val for val, is_na in zip(batch_candidates, na_mask) if is_na]
            dt_dmy = pd.to_datetime(remaining, format="mixed", dayfirst=True, errors="coerce")
            parsed_hits += int(dt_dmy.notna().sum())

    threshold = 0.55 if has_date_keyword else 0.75
    if parsed_hits >= max(3, int(len(samples) * threshold)):
        return {
            "column": col_name,
            "matched_count": int(len(non_null)),
            "has_fiscal": fiscal_hits > 0,
            "has_ambiguous_slash": (slash_dmy > 0 or slash_mdy > 0) or has_slash_pattern,
            "has_excel_serial": False,
            "samples": samples[:3],
        }
    return None
