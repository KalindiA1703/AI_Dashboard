"""Comprehensive data quality profiling and approval-based cleaning engine (Milestone 3).

Guarantees:
- Transparent, explainable detection rules for data quality issues.
- Separation of confirmed issues vs. potential anomalies.
- Plain language explanations and downstream KPI impact context.
- Pure-function transformation logic shared between preview and execution.
- No silent or automated destructive mutations without explicit user approval.
- Disclose checks performed, checks not performed, and analytical limitations.
"""

from typing import Dict, Any, List, Tuple, Optional
import re
import pandas as pd
import numpy as np

from app.services.advanced_parsers import (
    parse_advanced_numeric,
    looks_like_advanced_numeric,
    parse_numeric_series,
    parse_advanced_datetime,
    parse_datetime_series,
    detect_date_column_profile,
)
from app.services.deep_profiling import (
    CONTROL_OR_NBSP_RE,
    MULTI_SPACE_RE,
    is_region_code_column,
    run_advanced_quality_checks,
)
from app.services.transformations import (
    TransformationValidationError,
    execute_structural_transformation,
)

class CleaningValidationError(Exception):
    """Raised when a cleaning operation or parameter fails validation."""
    pass

def profile_data_quality(
    df: pd.DataFrame,
    key_column: Optional[str] = None,
    mode: str = "standard",
    precomputed_dup_count: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Detect and report comprehensive data quality issues with explainable rules, examples, and recommendations."""
    issues: List[Dict[str, Any]] = []
    total_rows = len(df)
    if total_rows == 0:
        return issues

    # 0. User-Specified Unique Identifier Duplicates (Confirmed Issue)
    key_dups = 0
    if key_column and key_column in df.columns:
        key_dups = int(df.duplicated(subset=[key_column]).sum())
        if key_dups > 0:
            dup_keys = df[df.duplicated(subset=[key_column], keep=False)][key_column].dropna().unique()[:3]
            sample_evidence = [f"{key_column} = '{k}' ({int((df[key_column] == k).sum())} rows)" for k in dup_keys]

            issues.append({
                "id": f"issue_duplicate_key_{key_column}",
                "category": "duplicate_key",
                "title": f"Duplicate Entries for Unique Identifier '{key_column}'",
                "severity": "confirmed_issue",
                "affected_column": key_column,
                "affected_count": key_dups,
                "detection_rule": f"Records sharing the same Unique Identifier '{key_column}' (df.duplicated(subset=['{key_column}'])).",
                "limitations": f"Evaluated exclusively against unique identifier column '{key_column}'.",
                "description": f"Found {key_dups} duplicate records sharing the same unique identifier '{key_column}'.",
                "why_it_matters": f"Since '{key_column}' is designated as the unique identifier for this sheet, repeated values represent duplicate or conflicting entries that corrupt aggregations, primary key joins, and KPI counts.",
                "examples": sample_evidence,
                "recommended_actions": [
                    {
                        "action": "remove_duplicates",
                        "label": f"Remove Duplicate Entries (Keep First Occurrence)",
                        "params": {"subset": [key_column], "keep": "first"},
                        "is_destructive": True,
                        "impact_explanation": f"Keeps the initial entry for each '{key_column}' and deletes {key_dups} redundant records."
                    },
                    {
                        "action": "remove_duplicates",
                        "label": f"Remove Duplicate Entries (Keep Latest / Last Occurrence)",
                        "params": {"subset": [key_column], "keep": "last"},
                        "is_destructive": True,
                        "impact_explanation": f"Keeps the most recent entry for each '{key_column}' and deletes {key_dups} earlier records."
                    },
                    {
                        "action": "keep_as_is",
                        "label": f"Keep All Duplicate Entries (Allow Repeating '{key_column}')",
                        "params": {},
                        "is_destructive": False,
                        "impact_explanation": "Retains all duplicate entries without modifying the sheet."
                    }
                ]
            })

    # 1. Exact Duplicate Rows (Confirmed issue - evaluated if no unique identifier duplicates found)
    dup_count = precomputed_dup_count if precomputed_dup_count is not None else int(df.duplicated().sum())
    if dup_count > 0 and key_dups == 0:
        dup_mask = df.duplicated(keep="first")
        sample_dups = df[dup_mask].head(3).to_dict(orient="records")
        example_str = [", ".join(f"{k}={v}" for k, v in row.items() if not pd.isna(v)) for row in sample_dups]

        issues.append({
            "id": "issue_duplicate_rows",
            "category": "duplicate_rows",
            "title": "Exact Duplicate Rows",
            "severity": "confirmed_issue",
            "affected_column": None,
            "affected_count": dup_count,
            "detection_rule": "Rows with identical values across all columns (pandas.DataFrame.duplicated).",
            "limitations": "Only detects full-row matches. Key collisions are reported separately.",
            "description": f"Found {dup_count} exact duplicate rows ({round(dup_count / total_rows * 100, 1)}% of dataset).",
            "why_it_matters": "Duplicate rows artificially inflate record counts, sums, and revenue metrics in downstream dashboards.",
            "examples": example_str,
            "recommended_actions": [
                {
                    "action": "remove_duplicates",
                    "label": "Remove Exact Duplicate Rows",
                    "params": {},
                    "is_destructive": True,
                    "impact_explanation": f"Deletes {dup_count} redundant rows, keeping the first occurrence intact."
                },
                {
                    "action": "keep_as_is",
                    "label": "Keep All Duplicates (Retain As-Is)",
                    "params": {},
                    "is_destructive": False,
                    "impact_explanation": "Leaves duplicate rows in the dataset without making any modifications."
                }
            ]
        })

    # 2. Repeated Key / Identifier Collisions (Potential anomaly)
    id_cols = [c for c in df.columns if any(c.lower().endswith(suffix) for suffix in ["id", "_id", "code", "key", "number"])]
    for col in id_cols:
        if key_column and col == key_column:
            continue
        non_null_s = df[col].dropna()
        if not non_null_s.empty:
            repeats = int(non_null_s.duplicated().sum())
            # Only flag if not completely explained by full duplicate rows
            if repeats > 0 and repeats != dup_count:
                rep_samples = non_null_s[non_null_s.duplicated()].head(3).tolist()
                issues.append({
                    "id": f"issue_repeated_key_{col}",
                    "category": "repeated_identifier",
                    "title": f"Repeated Identifiers in Key Column '{col}'",
                    "severity": "potential_anomaly",
                    "affected_column": col,
                    "affected_count": repeats,
                    "detection_rule": f"Duplicate values within column identified as unique key heuristic ('{col}').",
                    "limitations": "Business domain may legitimately use non-unique transaction lines for an order.",
                    "description": f"Column '{col}' has {repeats} repeating identifier entries.",
                    "why_it_matters": "Identifier columns are typically primary keys; unexpected collisions break joins and distinct counts.",
                    "examples": [f"{s}" for s in rep_samples],
                    "recommended_actions": [
                        {
                            "action": "keep_as_is",
                            "label": f"Retain Repeating '{col}' Keys (Valid Event Log)",
                            "params": {},
                            "is_destructive": False,
                            "impact_explanation": "Preserves repeating identifiers as legitimate business event records."
                        }
                    ]
                })

    # Precompute string representations & value counts once per text column (major speedup for 50k+ rows)
    text_col_cache: Dict[str, Dict[str, Any]] = {}
    for col in df.columns:
        if df[col].dtype == object or str(df[col].dtype) == "string":
            non_null = df[col].dropna()
            if non_null.empty:
                text_col_cache[col] = {"empty": True}
            else:
                str_raw = non_null.astype(str)
                str_stripped = str_raw.str.strip()
                non_empty_stripped = str_stripped[str_stripped != ""]
                text_col_cache[col] = {
                    "empty": False,
                    "non_null": non_null,
                    "str_raw": str_raw,
                    "str_stripped": str_stripped,
                    "non_empty": non_empty_stripped,
                    "vc": non_empty_stripped.value_counts(),
                }

    # 3. Missing and Blank Values by Column (Confirmed issue)
    for col in df.columns:
        null_mask = df[col].isna()
        if col in text_col_cache:
            if not text_col_cache[col]["empty"]:
                blank_idx = text_col_cache[col]["str_stripped"] == ""
                if blank_idx.any():
                    null_mask = null_mask.copy()
                    null_mask.loc[blank_idx[blank_idx].index] = True
        null_count = int(null_mask.sum())
        if null_count > 0:
            null_pct = round(null_count / total_rows * 100, 1)
            is_numeric = pd.api.types.is_numeric_dtype(df[col])
            
            null_sample = df[null_mask].head(2).to_dict(orient="records")
            example_str = [f"Row with blank '{col}': {', '.join(f'{k}={v}' for k, v in r.items() if k != col and not pd.isna(v) and str(v).strip() != '')}" for r in null_sample]

            actions = [
                {
                    "action": "fill_null",
                    "label": "Fill Missing Values with Custom Constant",
                    "params": {"column": col, "method": "constant", "value": "" if not is_numeric else 0},
                    "is_destructive": False,
                    "impact_explanation": f"Replaces missing values in '{col}' with a specific user-defined value."
                },
                {
                    "action": "drop_rows_with_null",
                    "label": f"Drop Rows where '{col}' is Null",
                    "params": {"column": col},
                    "is_destructive": True,
                    "impact_explanation": f"Permanently removes {null_count} rows from the working dataset."
                }
            ]

            if is_numeric:
                mean_val = float(df[col].mean()) if not df[col].dropna().empty else 0.0
                median_val = float(df[col].median()) if not df[col].dropna().empty else 0.0
                actions.insert(0, {
                    "action": "fill_null",
                    "label": f"Fill with Column Mean ({mean_val:.2f})",
                    "params": {"column": col, "method": "mean"},
                    "is_destructive": False,
                    "impact_explanation": f"Imputes {null_count} nulls using the arithmetic average ({mean_val:.2f})."
                })
                actions.insert(1, {
                    "action": "fill_null",
                    "label": f"Fill with Column Median ({median_val:.2f})",
                    "params": {"column": col, "method": "median"},
                    "is_destructive": False,
                    "impact_explanation": f"Imputes {null_count} nulls using the robust median value ({median_val:.2f})."
                })
            else:
                if col in text_col_cache:
                    vc = text_col_cache[col].get("vc")
                    if vc is not None and not vc.empty:
                        mode_val = str(vc.index[0])
                        actions.insert(0, {
                            "action": "fill_null",
                            "label": f"Fill with Most Frequent Mode ('{mode_val}')",
                            "params": {"column": col, "method": "mode"},
                            "is_destructive": False,
                            "impact_explanation": f"Imputes {null_count} nulls using the most frequent category ('{mode_val}')."
                        })
                else:
                    non_blank_series = df[col][~null_mask]
                    mode_series = non_blank_series.mode()
                    if not mode_series.empty:
                        mode_val = str(mode_series.iloc[0])
                        actions.insert(0, {
                            "action": "fill_null",
                            "label": f"Fill with Most Frequent Mode ('{mode_val}')",
                            "params": {"column": col, "method": "mode"},
                            "is_destructive": False,
                            "impact_explanation": f"Imputes {null_count} nulls using the most frequent category ('{mode_val}')."
                        })

            actions.append({
                "action": "keep_as_is",
                "label": f"Leave '{col}' Missing Values Unchanged",
                "params": {},
                "is_destructive": False,
                "impact_explanation": "Retains nulls; downstream analysis will handle nulls according to chart aggregation rules."
            })

            issues.append({
                "id": f"issue_missing_{col}",
                "category": "missing_values",
                "title": f"Missing Values in '{col}'",
                "severity": "confirmed_issue",
                "affected_column": col,
                "affected_count": null_count,
                "detection_rule": f"Count of NaN/None or whitespace-only entries in column '{col}'.",
                "limitations": "Does not detect textual sentinel placeholders (e.g. 'Unknown' or 'N/A') which are reported under sentinel check.",
                "description": f"Column '{col}' has {null_count} missing values ({null_pct}% of total rows).",
                "why_it_matters": f"Missing values in '{col}' can skew aggregates, cause divide-by-zero errors, or exclude records from breakdown charts.",
                "examples": example_str or [f"Null value in {null_count} cells"],
                "recommended_actions": actions
            })

    # 4. Sentinel Placeholder Values in Text Columns (Potential anomaly)
    sentinel_patterns = ["n/a", "na", "null", "none", "-", "--", "unknown", "tbd", "undefined", "9999", "999"]
    sentinel_set = set(sentinel_patterns)
    sentinel_set_no_na = sentinel_set - {"na"}
    for col in df.columns:
        if df[col].dtype == object:
            cache = text_col_cache.get(col)
            if not cache or cache["empty"]:
                continue
            vc = cache["vc"]
            if vc.empty:
                continue
            col_set = (
                sentinel_set_no_na
                if is_region_code_column(vc.index.to_series())
                else sentinel_set
            )
            matched_keys = [k for k in vc.index if str(k).lower() in col_set]
            if matched_keys:
                sentinel_count = int(vc.loc[matched_keys].sum())
                samples = [str(k) for k in matched_keys[:3]]
                issues.append({
                    "id": f"issue_placeholders_{col}",
                    "category": "placeholder_values",
                    "title": f"Sentinel Placeholders in '{col}'",
                    "severity": "potential_anomaly",
                    "affected_column": col,
                    "affected_count": sentinel_count,
                    "detection_rule": "Values matching common sentinel tokens (e.g. 'N/A', 'Unknown', '-', 'null').",
                    "limitations": "Some codes like 'NA' might represent a legitimate geographic region (North America).",
                    "description": f"Column '{col}' contains {sentinel_count} cells with potential sentinel placeholder text.",
                    "why_it_matters": "Placeholders treated as valid categories create spurious groups in bar charts and distribution tables.",
                    "examples": [f'"{s}"' for s in samples],
                    "recommended_actions": [
                        {
                            "action": "replace_placeholders",
                            "label": f"Convert Placeholders in '{col}' to Null",
                            "params": {"column": col, "placeholders": list(set(samples))},
                            "is_destructive": False,
                            "impact_explanation": f"Replaces sentinel strings with null for accurate missing-value handling."
                        },
                        {
                            "action": "keep_as_is",
                            "label": "Keep Placeholders As-Is",
                            "params": {},
                            "is_destructive": False,
                            "impact_explanation": "Retains values as distinct category tokens."
                        }
                    ]
                })

    # 5. Spreadsheet Formula Errors (Confirmed issue)
    formula_errors = ["#ref!", "#value!", "#n/a", "#div/0!", "#name?", "#num!", "#null!"]
    formula_errors_set = set(formula_errors)
    for col in df.columns:
        if df[col].dtype == object:
            cache = text_col_cache.get(col)
            if not cache or cache["empty"]:
                continue
            vc = cache["vc"]
            if vc.empty:
                continue
            matched_keys = [k for k in vc.index if str(k).lower() in formula_errors_set]
            if matched_keys:
                err_count = int(vc.loc[matched_keys].sum())
                err_samples = [str(k) for k in matched_keys[:3]]
                issues.append({
                    "id": f"issue_formula_error_{col}",
                    "category": "formula_errors",
                    "title": f"Spreadsheet Formula Errors in '{col}'",
                    "severity": "confirmed_issue",
                    "affected_column": col,
                    "affected_count": err_count,
                    "detection_rule": "Cells containing standard spreadsheet calculation error tokens (#REF!, #DIV/0!).",
                    "limitations": "Detects exported string literals of errors. Raw cell formula logic is not executed.",
                    "description": f"Column '{col}' has {err_count} spreadsheet formula calculation error cells.",
                    "why_it_matters": "Calculation errors indicate broken formula links or unhandled division in the source spreadsheet.",
                    "examples": err_samples,
                    "recommended_actions": [
                        {
                            "action": "replace_placeholders",
                            "label": f"Convert Formula Errors in '{col}' to Null",
                            "params": {"column": col, "placeholders": formula_errors},
                            "is_destructive": False,
                            "impact_explanation": "Treats broken calculation cells as standard missing values."
                        }
                    ]
                })

    # 6. Numbers Stored as Text / Formatted Currency (Confirmed issue)
    currency_regex = re.compile(r"^[\$€£¥]?\s*-?\d{1,3}(,\d{3})*(\.\d+)?%?$")
    is_advanced = (mode or "standard").lower() == "advanced"
    for col in df.columns:
        col_low = col.lower()
        if any(col_low.endswith(sfx) for sfx in ("id", "_id", "code", "key", "number", "num")):
            continue
        cache = text_col_cache.get(col)
        if cache and not cache["empty"]:
            non_null_vals = cache["non_empty"]
            total_non_empty = len(non_null_vals)
            if total_non_empty >= 3:
                # Skip columns containing >15 digit pure numbers (high-precision IDs preserved as text)
                if non_null_vals.head(20).apply(lambda v: v.isdigit() and len(v.lstrip("0")) > 15).any():
                    continue
                vc = cache["vc"]
                matcher_fn = looks_like_advanced_numeric if is_advanced else (lambda x: bool(currency_regex.match(x)))
                threshold_ratio = 0.6 if is_advanced else 0.8

                # Fast pre-gate on large high-cardinality columns: if sample has <20% numeric hits, skip full scan
                if len(vc) > 500:
                    sample_vals = non_null_vals.head(200)
                    sample_hits = sum(1 for v in sample_vals if matcher_fn(v))
                    if sample_hits < int(len(sample_vals) * 0.2):
                        continue

                unique_vals_idx = vc.index.tolist()
                unique_matches = [bool(matcher_fn(str(v))) for v in unique_vals_idx]
                match_count = int(vc[unique_matches].sum()) if any(unique_matches) else 0
                unparseable_count = int(total_non_empty - match_count)
                if match_count >= int(total_non_empty * threshold_ratio) and match_count > 0:
                    samples = [str(v) for v, m in zip(unique_vals_idx, unique_matches) if m][:3]
                    actions: List[Dict[str, Any]] = []
                    if is_advanced and unparseable_count > 0:
                        actions.append({
                            "action": "convert_type",
                            "label": f"Sanitize & Convert '{col}' to Numeric (Nullify {unparseable_count} Invalid)",
                            "params": {"column": col, "target_type": "numeric", "on_error": "coerce"},
                            "is_destructive": False,
                            "impact_explanation": (
                                f"Parses currency, Indian/European commas, accounting negatives, and unit suffixes "
                                f"(K/M/B/L/Cr); sets {unparseable_count} unparseable text value(s) to null."
                            ),
                        })
                        actions.append({
                            "action": "convert_type",
                            "label": f"Convert '{col}' & Drop {unparseable_count} Unparseable Rows",
                            "params": {"column": col, "target_type": "numeric", "on_error": "drop"},
                            "is_destructive": True,
                            "impact_explanation": f"Parses {match_count} numeric entries and drops {unparseable_count} unparseable rows.",
                        })
                    else:
                        actions.append({
                            "action": "convert_type",
                            "label": f"Sanitize & Convert '{col}' to Numeric",
                            "params": {"column": col, "target_type": "numeric", "on_error": "coerce" if is_advanced else "raise"},
                            "is_destructive": False,
                            "impact_explanation": (
                                f"Strips currency symbols, commas, accounting brackets, and unit suffixes, parsing {match_count} cells to numeric."
                            ),
                        })
                    actions.append({
                        "action": "keep_as_is",
                        "label": "Retain as Text",
                        "params": {},
                        "is_destructive": False,
                        "impact_explanation": "Leaves column representation as string.",
                    })
                    issues.append({
                        "id": f"issue_number_as_text_{col}",
                        "category": "data_type_inconsistency",
                        "title": f"Numbers Stored as Text in '{col}'",
                        "severity": "confirmed_issue",
                        "affected_column": col,
                        "affected_count": match_count,
                        "detection_rule": (
                            "Values matching extended currency, Indian/European comma, accounting, or unit-suffix formats."
                            if is_advanced
                            else "Values matching formatted numeric/currency regex in text/object column."
                        ),
                        "limitations": "Mixed currency FX conversion is not performed automatically; numeric values are extracted in source units.",
                        "description": f"Column '{col}' contains {match_count} numeric values formatted as text"
                        + (f" ({unparseable_count} unparseable entries)." if unparseable_count > 0 else "."),
                        "why_it_matters": "Numeric data stored as text cannot be summed, averaged, or plotted on continuous axes.",
                        "examples": samples,
                        "recommended_actions": actions,
                    })

    # 7. Leading/Trailing Whitespace in Text (Potential anomaly)
    for col in df.columns:
        if df[col].dtype == object:
            cache = text_col_cache.get(col)
            if not cache or cache["empty"]:
                continue
            str_series = cache["str_raw"]
            whitespace_mask = cache["str_stripped"] != str_series
            ws_count = int(whitespace_mask.sum())
            if ws_count > 0:
                ws_samples = str_series[whitespace_mask].head(3).tolist()
                issues.append({
                    "id": f"issue_whitespace_{col}",
                    "category": "text_whitespace",
                    "title": f"Leading/Trailing Whitespace in '{col}'",
                    "severity": "potential_anomaly",
                    "affected_column": col,
                    "affected_count": ws_count,
                    "detection_rule": "Values where str.strip() differs from original string representation.",
                    "limitations": "Only trims outside whitespace; internal spacing is preserved.",
                    "description": f"Column '{col}' has {ws_count} cells with unstandardized leading or trailing whitespace.",
                    "why_it_matters": "Hidden whitespace causes exact-match filters, lookups, and category groupings to fail or split unexpectedly.",
                    "examples": [f'"{s}"' for s in ws_samples],
                    "recommended_actions": [
                        {
                            "action": "trim_whitespace",
                            "label": f"Trim Whitespace in '{col}'",
                            "params": {"column": col},
                            "is_destructive": False,
                            "impact_explanation": f"Strips extraneous outer spaces from {ws_count} cells in '{col}'."
                        },
                        {
                            "action": "keep_as_is",
                            "label": "Keep Whitespace As-Is",
                            "params": {},
                            "is_destructive": False,
                            "impact_explanation": "Leaves text values unaltered."
                        }
                    ]
                })

    # 8. Inconsistent Text Casing / Categorical variations (Potential anomaly)
    for col in df.columns:
        if df[col].dtype == object:
            cache = text_col_cache.get(col)
            if not cache or cache["empty"]:
                continue
            vc = cache["vc"]
            if not vc.empty:
                unique_vals = vc.index.tolist()
                lower_map: Dict[str, List[str]] = {}
                for val in unique_vals:
                    key = str(val).lower()
                    lower_map.setdefault(key, []).append(str(val))
                
                case_inconsistencies = [vals for vals in lower_map.values() if len(vals) > 1]
                if case_inconsistencies:
                    affected_count = sum(len(vals) for vals in case_inconsistencies)
                    example_pairs = [f"{'/'.join(vals)}" for vals in case_inconsistencies[:3]]

                    issues.append({
                        "id": f"issue_casing_{col}",
                        "category": "text_inconsistency",
                        "title": f"Inconsistent Text Casing in '{col}'",
                        "severity": "potential_anomaly",
                        "affected_column": col,
                        "affected_count": affected_count,
                        "detection_rule": "Unique values in text column that differ only in uppercase/lowercase casing.",
                        "limitations": "Assumes case differences are variations of the same category. May not apply to case-sensitive acronyms.",
                        "description": f"Column '{col}' contains {len(case_inconsistencies)} categories with mixed casing.",
                        "why_it_matters": "Inconsistent casing splits identical categories (e.g., 'West' vs 'west') into separate slices or bars in charts.",
                        "examples": example_pairs,
                        "recommended_actions": [
                            {
                                "action": "standardize_text",
                                "label": f"Standardize '{col}' to Title Case",
                                "params": {"column": col, "casing": "title"},
                                "is_destructive": False,
                                "impact_explanation": "Capitalizes the first letter of each word (e.g., 'sales' -> 'Sales')."
                            },
                            {
                                "action": "standardize_text",
                                "label": f"Convert '{col}' to Lowercase",
                                "params": {"column": col, "casing": "lower"},
                                "is_destructive": False,
                                "impact_explanation": "Converts all entries in column to lowercase."
                            },
                            {
                                "action": "keep_as_is",
                                "label": "Retain Mixed Casing As-Is",
                                "params": {},
                                "is_destructive": False,
                                "impact_explanation": "Keeps existing case distinctions intact."
                            }
                        ]
                    })

    # 9. Potentially Invalid Negative Values (Potential anomaly)
    non_negative_keywords = ["salary", "revenue", "amount", "price", "units", "quantity", "count", "age"]
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            col_lower = col.lower()
            if any(k in col_lower for k in non_negative_keywords):
                neg_count = int((df[col] < 0).sum())
                if neg_count > 0:
                    neg_samples = df[df[col] < 0][col].head(3).tolist()
                    issues.append({
                        "id": f"issue_negative_{col}",
                        "category": "negative_values",
                        "title": f"Negative Values in '{col}'",
                        "severity": "potential_anomaly",
                        "affected_column": col,
                        "affected_count": neg_count,
                        "detection_rule": f"Numeric values < 0 in column matching keyword heuristic ('{col}').",
                        "limitations": "Business domain may legitimately use negative values for returns, discounts, or adjustments.",
                        "description": f"Column '{col}' contains {neg_count} negative entries.",
                        "why_it_matters": f"Negative values in fields like '{col}' can distort totals, yield negative averages, or violate business logic.",
                        "examples": [f"{v}" for v in neg_samples],
                        "recommended_actions": [
                            {
                                "action": "filter_negative",
                                "label": f"Remove Rows with Negative '{col}'",
                                "params": {"column": col},
                                "is_destructive": True,
                                "impact_explanation": f"Removes {neg_count} rows with negative values from analysis."
                            },
                            {
                                "action": "keep_as_is",
                                "label": "Keep Negative Values (Valid Business Adjustments)",
                                "params": {},
                                "is_destructive": False,
                                "impact_explanation": "Preserves negative entries as legitimate financial/operational adjustments."
                            }
                        ]
                    })

    # 10. Numeric Outliers / Extreme Values (Potential anomaly)
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]) and len(df[col].dropna()) >= 10:
            series = df[col].dropna()
            q1 = series.quantile(0.25)
            q3 = series.quantile(0.75)
            iqr = q3 - q1
            if iqr > 0:
                lower_bound = q1 - 3 * iqr
                upper_bound = q3 + 3 * iqr
                outliers = series[(series < lower_bound) | (series > upper_bound)]
                outlier_count = len(outliers)
                if outlier_count > 0:
                    samples = outliers.head(3).tolist()
                    outlier_actions = []
                    if is_advanced:
                        outlier_actions.extend([
                            {
                                "action": "winsorize_outliers",
                                "label": f"Cap Extreme Outliers in '{col}' (Winsorize 3x IQR)",
                                "params": {"column": col, "method": "iqr", "iqr_factor": 3.0},
                                "is_destructive": False,
                                "impact_explanation": f"Clamps {outlier_count} extreme value(s) to [{lower_bound:.1f}, {upper_bound:.1f}] without deleting rows.",
                            },
                            {
                                "action": "remove_outliers",
                                "label": f"Remove {outlier_count} Extreme Outlier Rows in '{col}'",
                                "params": {"column": col, "iqr_factor": 3.0},
                                "is_destructive": True,
                                "impact_explanation": f"Deletes {outlier_count} extreme outlier row(s) outside 3x IQR bounds.",
                            },
                        ])
                    outlier_actions.append({
                        "action": "keep_as_is",
                        "label": "Retain Outliers (Confirm Legitimate Values)",
                        "params": {},
                        "is_destructive": False,
                        "impact_explanation": "Preserves extreme values without modification."
                    })
                    issues.append({
                        "id": f"issue_outliers_{col}",
                        "category": "numeric_outliers",
                        "title": f"Suspicious Extreme Outliers in '{col}'",
                        "severity": "potential_anomaly",
                        "affected_column": col,
                        "affected_count": outlier_count,
                        "detection_rule": f"Values beyond 3x IQR range (< {lower_bound:.1f} or > {upper_bound:.1f}).",
                        "limitations": "Statistical outliers may represent genuine high-value transactions rather than errors.",
                        "description": f"Found {outlier_count} extreme numeric outliers in column '{col}'.",
                        "why_it_matters": "Extreme outliers heavily skew averages and standard deviations. Inspect to confirm legitimacy.",
                        "examples": [f"{s}" for s in samples],
                        "recommended_actions": outlier_actions,
                    })

    # 11. Cross-Column Date Logic Contradiction (Confirmed issue)
    date_cols = [c for c in df.columns if any(k in c.lower() for k in ["date", "time", "day"])]
    # Look for start/end or hire/exit pairs
    for c_start in date_cols:
        for c_end in date_cols:
            if c_start != c_end:
                s_low = c_start.lower()
                e_low = c_end.lower()
                if (("start" in s_low or "hire" in s_low or "begin" in s_low) and
                    ("end" in e_low or "exit" in e_low or "term" in e_low)):
                    try:
                        s_dt = pd.to_datetime(df[c_start], errors="coerce")
                        e_dt = pd.to_datetime(df[c_end], errors="coerce")
                        both_valid = s_dt.notna() & e_dt.notna()
                        conflict_mask = both_valid & (e_dt < s_dt)
                        conflict_count = int(conflict_mask.sum())
                        if conflict_count > 0:
                            samples = [
                                f"{r[c_start]} -> {r[c_end]}"
                                for r in df[conflict_mask][[c_start, c_end]].head(2).to_dict(orient="records")
                            ]
                            issues.append({
                                "id": f"issue_cross_date_{c_start}_{c_end}",
                                "category": "cross_column_conflict",
                                "title": f"Logical Date Conflict: '{c_end}' precedes '{c_start}'",
                                "severity": "confirmed_issue",
                                "affected_column": f"{c_start}, {c_end}",
                                "affected_count": conflict_count,
                                "detection_rule": f"Records where '{c_end}' date is strictly earlier than '{c_start}'.",
                                "limitations": "Relies on standard date parsing. Does not assume custom corporate fiscal year adjustments.",
                                "description": f"Found {conflict_count} records where end date precedes start date.",
                                "why_it_matters": "Impossible date ordering invalidates tenure, duration, and time-to-event metrics.",
                                "examples": samples,
                                "recommended_actions": [
                                    {
                                        "action": "keep_as_is",
                                        "label": "Review & Retain for Domain Investigation",
                                        "params": {},
                                        "is_destructive": False,
                                        "impact_explanation": "Preserves contradictory records for domain specialist review."
                                    }
                                ]
                            })
                    except Exception:
                        pass

    # 12. Advanced Mode: Unstandardized Dates, Excel Serials & Fiscal Periods
    if (mode or "standard").lower() == "advanced":
        for col in df.columns:
            date_info = detect_date_column_profile(df[col], col)
            if not date_info:
                continue
            date_actions: List[Dict[str, Any]] = []
            if date_info["has_ambiguous_slash"]:
                date_actions.append({
                    "action": "convert_type",
                    "label": f"Standardize '{col}' Dates (Day-First DD/MM/YYYY)",
                    "params": {"column": col, "target_type": "datetime", "dayfirst": True, "on_error": "coerce"},
                    "is_destructive": False,
                    "impact_explanation": f"Parses {date_info['matched_count']} entries using DD/MM/YYYY priority into standard datetime.",
                })
                date_actions.append({
                    "action": "convert_type",
                    "label": f"Standardize '{col}' Dates (Month-First MM/DD/YYYY)",
                    "params": {"column": col, "target_type": "datetime", "dayfirst": False, "on_error": "coerce"},
                    "is_destructive": False,
                    "impact_explanation": f"Parses {date_info['matched_count']} entries using MM/DD/YYYY priority into standard datetime.",
                })
            else:
                label = (
                    f"Standardize '{col}' Fiscal Periods to Period Start Date"
                    if date_info["has_fiscal"]
                    else f"Standardize '{col}' to Datetime"
                )
                date_actions.append({
                    "action": "convert_type",
                    "label": label,
                    "params": {"column": col, "target_type": "datetime", "dayfirst": False, "on_error": "coerce"},
                    "is_destructive": False,
                    "impact_explanation": f"Parses {date_info['matched_count']} date/period entries into uniform datetime format.",
                })
            date_actions.append({
                "action": "keep_as_is",
                "label": "Retain As-Is",
                "params": {},
                "is_destructive": False,
                "impact_explanation": "Leaves column formatting unchanged.",
            })
            issues.append({
                "id": f"issue_unparsed_date_{col}",
                "category": "date_standardization",
                "title": f"Unstandardized Date / Period Format in '{col}'",
                "severity": "confirmed_issue",
                "affected_column": col,
                "affected_count": date_info["matched_count"],
                "detection_rule": "Non-datetime column matching date strings, Excel serial numbers, or fiscal periods (Q1/FY/M).",
                "limitations": "Ambiguous DD/MM vs MM/DD dates require selecting the regional order.",
                "description": f"Column '{col}' contains {date_info['matched_count']} unstandardized date or fiscal period values.",
                "why_it_matters": "Text dates and mixed formats prevent chronological sorting, time-series charts, and date slicing.",
                "examples": date_info["samples"],
                "recommended_actions": date_actions,
            })

        issues.extend(run_advanced_quality_checks(df, text_col_cache=text_col_cache))

    return issues

def get_profiling_report(
    df: pd.DataFrame,
    key_column: Optional[str] = None,
    mode: str = "standard",
    precomputed_issues: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Return comprehensive data quality report including issues, checks performed, and limitations."""
    issues = precomputed_issues if precomputed_issues is not None else profile_data_quality(df, key_column=key_column, mode=mode)

    candidate_key_columns = [
        c for c in df.columns
        if any(c.lower().endswith(suffix) for suffix in ["id", "_id", "code", "key", "number", "num"])
    ]
    all_columns = candidate_key_columns + [c for c in df.columns if c not in candidate_key_columns]

    checks_performed = [
        "Dataset Structure & Dimensionality",
        f"Unique Identifier Duplicate Check ({f'Column: {key_column}' if key_column else 'Full Row Match'})",
        "Missing & Blank Cell Analysis",
        "Sentinel Placeholder Detection (N/A, Unknown, dash, 9999)",
        "Exact Duplicate Row Detection",
        "Repeated Key / Identifier Collision Check",
        "Numbers Stored as Text & Currency Formatting",
        "Leading / Trailing / Multiple Whitespace Inspection",
        "Categorical Casing Consistency & Variant Mapping",
        "Spreadsheet Formula Error Scanning (#REF!, #DIV/0!)",
        "Encoding Artifact & Control Character Detection",
        "Cross-Column Date / Status Logical Consistency",
        "Statistical Numeric Outlier Detection (3x IQR Rule)",
        "Negative Value Business Domain Heuristics",
        "Date Validity & Implausible Timeline Boundaries"
    ]
    checks_not_performed = [
        "Multi-Table Referential Integrity (Single dataset uploaded; external foreign keys not provided)",
        "Time-Series Stationarity & Autocorrelation (No temporal frequency index configured)"
    ]
    limitations = [
        "Domain-specific business rules (such as valid negative revenue returns or legitimate extreme transactions) require user confirmation.",
        "Categorical variant detection is heuristic and does not infer semantic synonyms without user verification.",
        "Zero values are evaluated contextually and not flagged as missing unless sentinel patterns apply."
    ]
    return {
        "issues": issues,
        "candidate_key_columns": all_columns,
        "selected_key_column": key_column,
        "checks_performed": checks_performed,
        "checks_not_performed": checks_not_performed,
        "limitations": limitations
    }

def execute_cleaning_action(
    df: pd.DataFrame,
    action: str,
    params: Dict[str, Any]
) -> Tuple[pd.DataFrame, int, str]:
    """Execute a cleaning transformation on a dataframe.
    
    Shared pure function used for both preview calculation and durable application.
    Returns:
        (transformed_dataframe, affected_row_count, summary_description)
    """
    if action == "keep_as_is":
        summary = "Retained dataset as-is without modification."
        return df.copy(), 0, summary

    elif action == "remove_duplicates":
        subset = params.get("subset")
        keep = params.get("keep", "first")
        if subset:
            for c in subset:
                if c not in df.columns:
                    raise CleaningValidationError(f"Key column '{c}' not found in dataset.")
            new_df = df.drop_duplicates(subset=subset, keep=keep)
            affected = len(df) - len(new_df)
            summary = f"Removed {affected} duplicate entries based on unique identifier '{', '.join(subset)}' (kept {keep} occurrence)."
        else:
            new_df = df.drop_duplicates()
            affected = len(df) - len(new_df)
            summary = f"Removed {affected} exact duplicate rows from dataset."
        return new_df, affected, summary

    elif action == "drop_rows_with_null":
        col = params.get("column")
        if col:
            if col not in df.columns:
                raise CleaningValidationError(f"Column '{col}' not found in dataset.")
            null_mask = df[col].isna()
            if df[col].dtype == object:
                null_mask = null_mask | (df[col].astype(str).str.strip() == "")
            new_df = df[~null_mask]
        else:
            combined_mask = pd.Series(False, index=df.index)
            for c in df.columns:
                m = df[c].isna()
                if df[c].dtype == object:
                    m = m | (df[c].astype(str).str.strip() == "")
                combined_mask = combined_mask | m
            new_df = df[~combined_mask]
        affected = len(df) - len(new_df)
        summary = f"Dropped {affected} rows containing missing/blank values in '{col or 'all columns'}'."
        return new_df, affected, summary

    elif action == "fill_null":
        col = params.get("column")
        method = params.get("method", "constant")
        val = params.get("value")

        if not col or col not in df.columns:
            raise CleaningValidationError(f"Invalid column '{col}' for fill_null.")

        null_mask = df[col].isna()
        if df[col].dtype == object:
            null_mask = null_mask | (df[col].astype(str).str.strip() == "")

        affected = int(null_mask.sum())
        if affected == 0:
            return df.copy(), 0, f"No missing values found in column '{col}'."

        new_df = df.copy()
        if new_df[col].dtype == object:
            new_df[col] = new_df[col].replace("", np.nan)

        if method == "constant":
            if val is None:
                raise CleaningValidationError("Fill method 'constant' requires a non-null 'value' parameter.")
            if pd.api.types.is_numeric_dtype(new_df[col]):
                try:
                    val = float(val) if "." in str(val) else int(val)
                except ValueError:
                    raise CleaningValidationError(f"Value '{val}' cannot be converted to numeric type for column '{col}'.")
            new_df[col] = new_df[col].fillna(val)
            summary = f"Filled {affected} missing values in '{col}' with constant '{val}'."

        elif method == "mean":
            if not pd.api.types.is_numeric_dtype(new_df[col]):
                raise CleaningValidationError(f"Mean imputation is only valid for numeric columns. '{col}' is {new_df[col].dtype}.")
            fill_val = new_df[col].mean()
            new_df[col] = new_df[col].fillna(fill_val)
            summary = f"Filled {affected} missing values in '{col}' with column mean ({fill_val:.2f})."

        elif method == "median":
            if not pd.api.types.is_numeric_dtype(new_df[col]):
                raise CleaningValidationError(f"Median imputation is only valid for numeric columns. '{col}' is {new_df[col].dtype}.")
            fill_val = new_df[col].median()
            new_df[col] = new_df[col].fillna(fill_val)
            summary = f"Filled {affected} missing values in '{col}' with column median ({fill_val})."

        elif method == "mode":
            mode_series = new_df[col].mode()
            if mode_series.empty:
                raise CleaningValidationError(f"Cannot calculate mode for empty column '{col}'.")
            fill_val = mode_series.iloc[0]
            new_df[col] = new_df[col].fillna(fill_val)
            summary = f"Filled {affected} missing values in '{col}' with mode ('{fill_val}')."

        else:
            raise CleaningValidationError(f"Unknown fill method '{method}'.")

        return new_df, affected, summary

    elif action == "replace_placeholders":
        col = params.get("column")
        placeholders = params.get("placeholders", [])
        if not col or col not in df.columns:
            raise CleaningValidationError(f"Column '{col}' not found.")

        new_df = df.copy()
        # Replace placeholders with NaN
        mask = new_df[col].astype(str).str.strip().str.lower().isin([str(p).lower() for p in placeholders])
        affected = int(mask.sum())
        new_df.loc[mask, col] = np.nan
        summary = f"Replaced {affected} placeholder entries in '{col}' with null."
        return new_df, affected, summary

    elif action == "trim_whitespace":
        col = params.get("column")
        collapse_internal = bool(params.get("collapse_internal", False))
        strip_control_chars = bool(params.get("strip_control_chars", False))
        if not col or col not in df.columns:
            raise CleaningValidationError(f"Column '{col}' not found.")

        new_df = df.copy()
        orig_series = new_df[col]
        uniques = orig_series.dropna().unique()

        def _clean_text(val: Any) -> Any:
            if not isinstance(val, str):
                return val
            cleaned = val
            if strip_control_chars:
                cleaned = CONTROL_OR_NBSP_RE.sub(" ", cleaned)
            cleaned = cleaned.strip()
            if collapse_internal:
                cleaned = MULTI_SPACE_RE.sub(" ", cleaned)
            return cleaned

        if len(uniques) <= 10000:
            # Unique-value memoization: fast even for 250k categorical rows
            clean_map = {v: _clean_text(v) for v in uniques}
            changed_keys = {k for k, v in clean_map.items() if k != v}
            if not changed_keys:
                return new_df, 0, f"Cleaned whitespace/formatting on 0 cells in column '{col}'."
            affected = int(orig_series.isin(changed_keys).sum())
            new_df[col] = orig_series.map(clean_map).where(orig_series.notna(), orig_series)
        else:
            # Vectorized string operations for high-cardinality text columns
            s = orig_series.astype("string")
            cleaned = s.str.replace(CONTROL_OR_NBSP_RE, " ", regex=True) if strip_control_chars else s
            cleaned = cleaned.str.strip()
            if collapse_internal:
                cleaned = cleaned.str.replace(MULTI_SPACE_RE, " ", regex=True)
            diff_mask = (cleaned != s) & s.notna()
            affected = int(diff_mask.sum())
            if orig_series.dtype == object:
                new_df[col] = cleaned.astype(object).where(cleaned.notna(), None)
            else:
                new_df[col] = cleaned
        summary = f"Cleaned whitespace/formatting on {affected} cells in column '{col}'."
        return new_df, affected, summary

    elif action == "nullify_out_of_bounds_dates":
        col = params.get("column")
        min_year = int(params.get("min_year", 1900))
        max_year = int(params.get("max_year", 2100))
        if not col or col not in df.columns:
            raise CleaningValidationError(f"Column '{col}' not found.")

        new_df = df.copy()
        dt_series = parse_datetime_series(new_df[col])
        oob_mask = dt_series.notna() & ((dt_series.dt.year < min_year) | (dt_series.dt.year > max_year))
        affected = int(oob_mask.sum())
        new_df.loc[oob_mask, col] = pd.NaT
        summary = f"Set {affected} out-of-range date(s) outside {min_year}–{max_year} in '{col}' to null."
        return new_df, affected, summary

    elif action == "standardize_text":
        col = params.get("column")
        casing = params.get("casing", "title")
        mapping = params.get("mapping")

        if not col or col not in df.columns:
            raise CleaningValidationError(f"Column '{col}' not found.")

        new_df = df.copy()
        orig_series = new_df[col]
        uniques = orig_series.dropna().unique()

        if mapping and isinstance(mapping, dict):
            def _map_val(v: Any) -> Any:
                if isinstance(v, str):
                    stripped = v.strip()
                    return mapping.get(v, mapping.get(stripped, v))
                return mapping.get(v, v)

            val_map = {v: _map_val(v) for v in uniques}
            changed_keys = {k for k, v in val_map.items() if k != v}
            affected = int(orig_series.isin(changed_keys).sum()) if changed_keys else 0
            if affected > 0:
                new_df[col] = orig_series.map(val_map).where(orig_series.notna(), orig_series)
            summary = f"Applied category/boolean standardization to {affected} cell(s) in '{col}'."
        elif casing in ("title", "lower", "upper"):
            if len(uniques) <= 10000:
                if casing == "title":
                    case_map = {v: (v.strip().title() if isinstance(v, str) else v) for v in uniques}
                elif casing == "lower":
                    case_map = {v: (v.strip().lower() if isinstance(v, str) else v) for v in uniques}
                else:
                    case_map = {v: (v.strip().upper() if isinstance(v, str) else v) for v in uniques}
                new_df[col] = orig_series.map(case_map).where(orig_series.notna(), orig_series)
            else:
                s = orig_series.astype("string").str.strip()
                s = s.str.title() if casing == "title" else (s.str.lower() if casing == "lower" else s.str.upper())
                new_df[col] = s.astype(object).where(s.notna(), None) if orig_series.dtype == object else s
            affected = len(df)
            label_map = {"title": "Title Case", "lower": "Lowercase", "upper": "Uppercase"}
            summary = f"Standardized text casing in '{col}' to {label_map[casing]}."
        else:
            raise CleaningValidationError(f"Unknown casing option '{casing}'.")

        return new_df, affected, summary

    elif action == "filter_negative":
        col = params.get("column")
        if not col or col not in df.columns:
            raise CleaningValidationError(f"Column '{col}' not found.")
        if not pd.api.types.is_numeric_dtype(df[col]):
            raise CleaningValidationError(f"Column '{col}' is not numeric.")

        new_df = df[df[col] >= 0]
        affected = len(df) - len(new_df)
        summary = f"Removed {affected} rows with negative values in '{col}'."
        return new_df, affected, summary

    elif action == "convert_type":
        col = params.get("column")
        target_type = params.get("target_type")
        on_error = params.get("on_error", "raise")
        dayfirst = bool(params.get("dayfirst", False))
        if not col or col not in df.columns:
            raise CleaningValidationError(f"Column '{col}' not found.")

        new_df = df.copy()
        try:
            if target_type == "numeric":
                if pd.api.types.is_numeric_dtype(new_df[col]):
                    new_df[col] = pd.to_numeric(new_df[col], errors="raise")
                    return new_df, len(new_df), f"Verified numeric column '{col}'."

                raw_series = new_df[col]
                orig_non_null = raw_series.notna() & (raw_series.astype(str).str.strip() != "")
                parsed_series = parse_numeric_series(raw_series)
                failed_mask = orig_non_null & parsed_series.isna()
                failed_count = int(failed_mask.sum())

                if failed_count > 0:
                    if on_error == "raise":
                        bad_samples = raw_series[failed_mask].head(3).tolist()
                        raise CleaningValidationError(
                            f"Type conversion failed for column '{col}': {failed_count} unparseable value(s) such as {bad_samples}"
                        )
                    elif on_error == "drop":
                        new_df[col] = parsed_series
                        new_df = new_df[~failed_mask].copy()
                        summary = f"Converted '{col}' to numeric and dropped {failed_count} unparseable row(s)."
                        return new_df, len(new_df), summary
                    else:  # coerce
                        new_df[col] = parsed_series
                        summary = f"Converted '{col}' to numeric ({int(orig_non_null.sum()) - failed_count} parsed, {failed_count} invalid set to null)."
                        return new_df, int(orig_non_null.sum()), summary
                else:
                    new_df[col] = parsed_series
                    summary = f"Converted column '{col}' to numeric ({int(orig_non_null.sum())} values parsed)."
                    return new_df, len(new_df), summary

            elif target_type == "datetime":
                raw_series = new_df[col]
                orig_non_null = raw_series.notna() & (raw_series.astype(str).str.strip() != "")
                parsed_series = parse_datetime_series(raw_series, dayfirst=dayfirst)
                failed_mask = orig_non_null & parsed_series.isna()
                failed_count = int(failed_mask.sum())

                if failed_count > 0:
                    if on_error == "raise":
                        bad_samples = raw_series[failed_mask].head(3).tolist()
                        raise CleaningValidationError(
                            f"Datetime conversion failed for column '{col}': {failed_count} unparseable value(s) such as {bad_samples}"
                        )
                    elif on_error == "drop":
                        new_df[col] = parsed_series
                        new_df = new_df[~failed_mask].copy()
                        summary = f"Converted '{col}' to datetime and dropped {failed_count} unparseable row(s)."
                        return new_df, len(new_df), summary
                    else:  # coerce
                        new_df[col] = parsed_series
                        summary = f"Standardized '{col}' to datetime ({int(orig_non_null.sum()) - failed_count} parsed, {failed_count} invalid set to null)."
                        return new_df, int(orig_non_null.sum()), summary
                else:
                    new_df[col] = parsed_series
                    summary = f"Standardized column '{col}' to datetime ({int(orig_non_null.sum())} values parsed)."
                    return new_df, len(new_df), summary

            elif target_type == "string":
                new_df[col] = new_df[col].astype(str)
                summary = f"Converted column '{col}' to string."
                return new_df, len(new_df), summary
            else:
                raise CleaningValidationError(f"Unsupported target type '{target_type}'.")
        except CleaningValidationError:
            raise
        except Exception as e:
            raise CleaningValidationError(f"Type conversion failed for column '{col}': {e}")

    elif action in (
        "rename_column",
        "drop_columns",
        "split_column",
        "merge_columns",
        "unpivot_melt",
        "winsorize_outliers",
        "remove_outliers",
        "derive_column",
    ):
        try:
            return execute_structural_transformation(df, action, params)
        except TransformationValidationError as e:
            raise CleaningValidationError(str(e))

    else:
        raise CleaningValidationError(f"Unknown cleaning action '{action}'.")
