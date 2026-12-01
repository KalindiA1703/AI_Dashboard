"""Deterministic Dataset Complexity Analyzer (Standard vs. Advanced Level Mode).

Evaluates uploaded datasets on structural, numeric, temporal, and scale signals
so simple HR/tabular sheets stay in fast Standard Mode while vast or complex
datasets (Economy, Sales/Marketing, multi-sheet/non-standard CSVs) automatically
activate Advanced Level Mode with transparent reasons.
"""

import re
from typing import Any, Dict, List, Optional

import pandas as pd

# Regexes for advanced numeric/currency/unit patterns
EXTENDED_CURRENCY_RE = re.compile(
    r"^(?:₹|INR|Rs\.?|USD|EUR|GBP|AUD|CAD|JPY|[\$€£¥])\s*-?[\d,]+(?:\.\d+)?%?$",
    re.IGNORECASE,
)
INDIAN_COMMA_RE = re.compile(r"^-?\d{1,2}(?:,\d{2})+(?:,\d{3})(?:\.\d+)?$")
EURO_DECIMAL_RE = re.compile(r"^-?\d{1,3}(?:\.\d{3})+,\d+$")
ACCOUNTING_NEG_RE = re.compile(r"^\(\s*(?:₹|INR|Rs\.?|USD|[\$€£¥])?\s*[\d,]+(?:\.\d+)?\s*\)$", re.IGNORECASE)
UNIT_SUFFIX_RE = re.compile(
    r"^-?[\d,]+(?:\.\d+)?\s*(?:k|m|b|t|cr|crore|crores|l|lac|lakh|lakhs|bps)$",
    re.IGNORECASE,
)
FISCAL_PERIOD_RE = re.compile(
    r"^(?:FY\s*\d{2,4}(?:-\d{2,4})?|\d{4}\s*[-/]?\s*Q[1-4]|Q[1-4]\s*[-/]?\s*\d{2,4}|\d{4}M\d{2})$",
    re.IGNORECASE,
)
YEAR_HEADER_RE = re.compile(r"^(?:19|20)\d{2}$")
MONTH_HEADER_RE = re.compile(
    r"^(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)(?:[-_\s]\d{2,4})?$",
    re.IGNORECASE,
)


def _sample_non_null_strings(series: pd.Series, limit: int = 200) -> List[str]:
    non_null = series.dropna()
    if non_null.empty:
        return []
    return [str(v).strip() for v in non_null.head(limit).tolist() if str(v).strip() != ""]


def analyze_dataset_complexity(
    df: pd.DataFrame,
    ingestion_meta: Optional[Dict[str, Any]] = None,
    requested_mode: str = "auto",
) -> Dict[str, Any]:
    """Classify a dataset as 'standard' or 'advanced' with explainable reasons."""
    meta = ingestion_meta or {}
    row_count = int(len(df))
    col_count = int(len(df.columns))

    reasons: List[str] = []
    signals: Dict[str, Any] = {
        "large_scale": False,
        "non_standard_csv": False,
        "multi_sheet_excel": False,
        "preamble_skipped": False,
        "high_precision_text_cols": list(meta.get("high_precision_text_cols", [])),
        "advanced_numeric_cols": [],
        "fiscal_or_mixed_date_cols": [],
        "wide_period_columns": [],
    }
    score = 0

    # 1. Scale signals (vast dataset)
    if row_count >= 1000 or col_count >= 15:
        signals["large_scale"] = True
        score += 35
        if row_count >= 1000 and col_count >= 15:
            reasons.append(f"Large dataset ({row_count:,} rows × {col_count} columns)")
        elif row_count >= 1000:
            reasons.append(f"Large dataset ({row_count:,} rows)")
        else:
            reasons.append(f"Wide schema ({col_count} columns)")

    # 2. Ingestion structure signals
    delimiter = meta.get("delimiter")
    encoding = (meta.get("encoding") or "").lower()
    if delimiter and delimiter != ",":
        signals["non_standard_csv"] = True
        score += 25
        delim_label = {";": "semicolon ';'", "\t": "tab '\\t'", "|": "pipe '|'"}.get(delimiter, repr(delimiter))
        reasons.append(f"Non-comma CSV delimiter detected ({delim_label})")

    if encoding and encoding not in ("utf-8", "utf-8-sig", "ascii"):
        signals["non_standard_csv"] = True
        score += 15
        reasons.append(f"Legacy file encoding detected ({encoding})")

    available_sheets = meta.get("available_sheets") or []
    if len(available_sheets) > 1:
        signals["multi_sheet_excel"] = True
        score += 25
        reasons.append(f"Multi-sheet Excel workbook ({len(available_sheets)} sheets)")

    skipped_preamble = int(meta.get("skipped_preamble_rows") or 0)
    if skipped_preamble > 0:
        signals["preamble_skipped"] = True
        score += 20
        reasons.append(f"Report title/preamble rows above table header ({skipped_preamble} row(s) skipped)")

    if signals["high_precision_text_cols"]:
        score += 20
        cols_preview = ", ".join(signals["high_precision_text_cols"][:3])
        reasons.append(f"15+ digit high-precision numeric tokens preserved safely ({cols_preview})")

    # 3. Wide matrix period headers (common in economy / macro / sales forecasts)
    wide_cols = [
        str(c) for c in df.columns
        if YEAR_HEADER_RE.match(str(c).strip()) or MONTH_HEADER_RE.match(str(c).strip())
    ]
    if len(wide_cols) >= 3:
        signals["wide_period_columns"] = wide_cols
        score += 30
        reasons.append(f"Wide time-period matrix headers ({len(wide_cols)} period columns)")

    # 4. Content-level advanced numeric & date patterns (sampled for O(1) speed)
    adv_num_cols: List[str] = []
    adv_date_cols: List[str] = []

    for col in df.columns:
        if df[col].dtype != object and str(df[col].dtype) != "string":
            continue
        samples = _sample_non_null_strings(df[col], limit=150)
        if len(samples) < 2:
            continue

        adv_num_hits = 0
        fiscal_hits = 0
        slash_dmy = 0
        slash_mdy = 0

        for val in samples:
            if (
                INDIAN_COMMA_RE.match(val)
                or EURO_DECIMAL_RE.match(val)
                or ACCOUNTING_NEG_RE.match(val)
                or UNIT_SUFFIX_RE.match(val)
                or (EXTENDED_CURRENCY_RE.match(val) and not re.match(r"^\$[\d,]+(?:\.\d+)?%?$", val))
            ):
                adv_num_hits += 1

            if FISCAL_PERIOD_RE.match(val):
                fiscal_hits += 1

            m_slash = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})$", val)
            if m_slash:
                p1, p2 = int(m_slash.group(1)), int(m_slash.group(2))
                if p1 > 12 and p2 <= 12:
                    slash_dmy += 1
                elif p2 > 12 and p1 <= 12:
                    slash_mdy += 1

        if adv_num_hits >= max(2, int(len(samples) * 0.1)):
            adv_num_cols.append(str(col))
        if fiscal_hits >= max(2, int(len(samples) * 0.15)) or (slash_dmy > 0 and slash_mdy > 0):
            adv_date_cols.append(str(col))

    if adv_num_cols:
        signals["advanced_numeric_cols"] = adv_num_cols
        score += 30
        reasons.append(f"Advanced currency/unit/accounting formats in {', '.join(adv_num_cols[:3])}")

    if adv_date_cols:
        signals["fiscal_or_mixed_date_cols"] = adv_date_cols
        score += 25
        reasons.append(f"Fiscal period or mixed date formats in {', '.join(adv_date_cols[:3])}")

    score = min(100, score)
    recommended_mode = "advanced" if (score >= 25 or len(reasons) > 0) else "standard"

    req = (requested_mode or "auto").strip().lower()
    if req in ("standard", "advanced"):
        active_mode = req
    else:
        active_mode = recommended_mode

    return {
        "recommended_mode": recommended_mode,
        "active_mode": active_mode,
        "mode_source": "manual" if req in ("standard", "advanced") else "auto",
        "score": score,
        "reasons": reasons,
        "signals": signals,
    }
