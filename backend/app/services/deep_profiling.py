"""Deep data quality detection rules for Advanced Level Mode (Phase 3)."""

import difflib
import re
from typing import Any, Dict, List, Optional

import pandas as pd

CONTROL_OR_NBSP_RE = re.compile(r"[\u00a0\u200b-\u200d\ufeff\x00-\x1f\x7f]")
MULTI_SPACE_RE = re.compile(r"\s{2,}")

BOOLEAN_TRUE_TOKENS = {"true", "yes", "y", "1", "t"}
BOOLEAN_FALSE_TOKENS = {"false", "no", "n", "0", "f"}
REGION_CODES = {"eu", "apac", "emea", "latam", "us", "usa", "uk", "anz", "mea"}


def is_region_code_column(series: pd.Series) -> bool:
    """Return True if text column contains standard geographic region codes (protects 'NA' from false flagging)."""
    vals = {str(v).strip().lower() for v in series.dropna().unique()[:500]}
    return len(vals.intersection(REGION_CODES)) >= 1


DATE_LIKE_VAL_RE = re.compile(r"^\d{1,4}[-/:.]\d{1,2}(?:[-/:.]\d{1,4})?(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?$")
DATE_COL_NAME_WORDS = ("date", "time", "day", "month", "year", "timestamp", "created", "updated")


def run_advanced_quality_checks(
    df: pd.DataFrame,
    text_col_cache: Optional[Dict[str, Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Run deep quality checks (control chars, fuzzy categories, mixed booleans, date bounds, ts gaps)."""
    issues: List[Dict[str, Any]] = []
    total_rows = len(df)
    if total_rows == 0:
        return issues

    # 1. Hidden Control Characters, NBSP, and Internal Multi-Spaces (evaluated on unique strings for O(uniques) speed)
    for col in df.columns:
        if df[col].dtype == object or str(df[col].dtype) == "string":
            cache = text_col_cache.get(col) if text_col_cache else None
            if cache is not None:
                if cache.get("empty"):
                    continue
                s = cache["str_raw"]
            else:
                s = df[col].dropna().astype(str)
                if s.empty:
                    continue
            raw_vc = s.value_counts()
            unique_s = raw_vc.index.to_series()
            bad_mask = unique_s.str.contains(CONTROL_OR_NBSP_RE, regex=True) | unique_s.str.strip().str.contains(MULTI_SPACE_RE, regex=True)
            if bad_mask.any():
                bad_keys = unique_s[bad_mask]
                bad_count = int(raw_vc.loc[bad_keys].sum())
                samples = [repr(v) for v in bad_keys.head(3).tolist()]
                issues.append({
                    "id": f"issue_control_multispace_{col}",
                    "category": "encoding_whitespace",
                    "title": f"Hidden Control Characters / Multi-Spaces in '{col}'",
                    "severity": "confirmed_issue",
                    "affected_column": col,
                    "affected_count": bad_count,
                    "detection_rule": "Detects non-breaking spaces (\\u00a0), control chars, or repeated internal spaces.",
                    "limitations": "Normalizes consecutive spaces into a single space.",
                    "description": f"Column '{col}' has {bad_count} cells containing hidden control characters or repeated internal spaces.",
                    "why_it_matters": "Hidden characters break category grouping, exact filters, and Excel lookups.",
                    "examples": samples,
                    "recommended_actions": [
                        {
                            "action": "trim_whitespace",
                            "label": f"Clean Hidden Characters & Extra Spaces in '{col}'",
                            "params": {"column": col, "collapse_internal": True, "strip_control_chars": True},
                            "is_destructive": False,
                            "impact_explanation": f"Strips invisible control/NBSP characters and collapses multi-spaces in {bad_count} cells.",
                        },
                        {
                            "action": "keep_as_is",
                            "label": "Keep As-Is",
                            "params": {},
                            "is_destructive": False,
                            "impact_explanation": "Leaves text values unaltered.",
                        },
                    ],
                })

    # 2. Mixed Boolean Formats (e.g. Yes / Y / true / 1 in same column)
    for col in df.columns:
        if df[col].dtype == object or str(df[col].dtype) == "string":
            cache = text_col_cache.get(col) if text_col_cache else None
            if cache is not None:
                if cache.get("empty"):
                    continue
                vc = cache["vc"]
                if vc.empty:
                    continue
                unique_vals = [str(v) for v in vc.index.tolist()]
                non_empty_len = int(vc.sum())
            else:
                s = df[col].dropna().astype(str).str.strip()
                s = s[s != ""]
                if s.empty:
                    continue
                unique_vals = s.unique().tolist()
                non_empty_len = int(len(s))
            if 2 <= len(unique_vals) <= 10:
                lower_vals = [v.lower() for v in unique_vals]
                all_bool = all(v in BOOLEAN_TRUE_TOKENS or v in BOOLEAN_FALSE_TOKENS for v in lower_vals)
                if all_bool:
                    true_variants = {v for v in unique_vals if v.lower() in BOOLEAN_TRUE_TOKENS}
                    false_variants = {v for v in unique_vals if v.lower() in BOOLEAN_FALSE_TOKENS}
                    # Only flag if there are multiple representations for True or False, or mixed formats (e.g. "Yes" + "0")
                    has_mixed_styles = len(true_variants) > 1 or len(false_variants) > 1 or (
                        any(v.lower() in ("yes", "no") for v in unique_vals)
                        and any(v in ("1", "0", "true", "false", "True", "False", "Y", "N") for v in unique_vals)
                    )
                    if has_mixed_styles:
                        mapping = {v: "Yes" for v in true_variants}
                        mapping.update({v: "No" for v in false_variants})
                        issues.append({
                            "id": f"issue_mixed_boolean_{col}",
                            "category": "mixed_boolean",
                            "title": f"Inconsistent Yes/No Boolean Variants in '{col}'",
                            "severity": "confirmed_issue",
                            "affected_column": col,
                            "affected_count": non_empty_len,
                            "detection_rule": "Detects mixed boolean tokens (Yes/No, Y/N, True/False, 1/0) in the same column.",
                            "limitations": "Assumes 1/0 and Y/N represent Yes/No flags.",
                            "description": f"Column '{col}' mixes multiple boolean styles ({', '.join(unique_vals[:5])}).",
                            "why_it_matters": "Mixed Yes/1/True values split KPI counts and filter dropdowns.",
                            "examples": unique_vals[:4],
                            "recommended_actions": [
                                {
                                    "action": "standardize_text",
                                    "label": f"Standardize '{col}' to Yes / No",
                                    "params": {"column": col, "mapping": mapping},
                                    "is_destructive": False,
                                    "impact_explanation": "Unifies all boolean variants into consistent 'Yes' and 'No' values.",
                                },
                                {
                                    "action": "keep_as_is",
                                    "label": "Keep Variants As-Is",
                                    "params": {},
                                    "is_destructive": False,
                                    "impact_explanation": "Leaves existing boolean strings unchanged.",
                                },
                            ],
                        })

    # 3. Fuzzy Near-Duplicate Category Clustering (only low-cardinality category columns: 2..80)
    for col in df.columns:
        if df[col].dtype == object or str(df[col].dtype) == "string":
            # Never merge date/time/ID columns as fuzzy category typos
            if any(w in col.lower() for w in DATE_COL_NAME_WORDS):
                continue
            cache = text_col_cache.get(col) if text_col_cache else None
            if cache is not None:
                if cache.get("empty"):
                    continue
                counts = cache["vc"]
                if int(counts.sum()) < 4:
                    continue
            else:
                s = df[col].dropna().astype(str).str.strip()
                s = s[s != ""]
                if len(s) < 4:
                    continue
                counts = s.value_counts()
            unique_vals = [str(v) for v in counts.index.tolist()]
            if not (2 <= len(unique_vals) <= 80):
                continue

            # Skip columns whose values are date/time/numeric strings (e.g. "13-03-2022", "15-03-2022")
            date_like_hits = sum(1 for v in unique_vals[:20] if DATE_LIKE_VAL_RE.match(v))
            if date_like_hits >= max(2, int(min(20, len(unique_vals)) * 0.5)):
                continue

            # Skip if already all boolean (handled above)
            if all(v.lower() in BOOLEAN_TRUE_TOKENS or v.lower() in BOOLEAN_FALSE_TOKENS for v in unique_vals):
                continue

            # Build clusters of punctuation/spelling near-duplicates (excluding pure case differences handled by Check #8)
            mapping: Dict[str, str] = {}
            clusters_preview: List[str] = []
            visited = set()

            for i, canonical in enumerate(unique_vals):
                if canonical in visited:
                    continue
                canon_norm = re.sub(r"[^a-z0-9]", "", canonical.lower())
                if len(canon_norm) < 3:
                    continue
                group = [canonical]
                for other in unique_vals[i + 1 :]:
                    if other in visited:
                        continue
                    if other.lower() == canonical.lower():
                        continue  # pure case difference is handled separately
                    other_norm = re.sub(r"[^a-z0-9]", "", other.lower())
                    if len(other_norm) < 3:
                        continue
                    if canon_norm == other_norm:
                        group.append(other)
                        visited.add(other)
                    else:
                        ratio = difflib.SequenceMatcher(None, canon_norm, other_norm).ratio()
                        if ratio >= 0.86 and abs(len(canon_norm) - len(other_norm)) <= 2:
                            group.append(other)
                            visited.add(other)

                if len(group) > 1:
                    visited.add(canonical)
                    for variant in group[1:]:
                        mapping[variant] = canonical
                    clusters_preview.append(f"{' / '.join(group)} -> {canonical}")

            if mapping:
                affected_rows = int(counts.loc[list(mapping.keys())].sum())
                issues.append({
                    "id": f"issue_fuzzy_categories_{col}",
                    "category": "fuzzy_category_variants",
                    "title": f"Near-Duplicate Category Variants in '{col}'",
                    "severity": "potential_anomaly",
                    "affected_column": col,
                    "affected_count": affected_rows,
                    "detection_rule": "Punctuation-normalized & fuzzy string similarity (>= 0.86) on categorical column (<= 80 unique values).",
                    "limitations": "Verify merged spellings are genuine variants rather than distinct codes.",
                    "description": f"Found {len(mapping)} near-duplicate category variant(s) in '{col}' affecting {affected_rows} row(s).",
                    "why_it_matters": "Minor typos or punctuation variants ('U.S.A.' vs 'USA') fragment bar charts and KPI totals.",
                    "examples": clusters_preview[:3],
                    "recommended_actions": [
                        {
                            "action": "standardize_text",
                            "label": f"Merge Near-Duplicate Categories in '{col}'",
                            "params": {"column": col, "mapping": mapping},
                            "is_destructive": False,
                            "impact_explanation": f"Standardizes {len(mapping)} variant(s) to their most frequent canonical spelling.",
                        },
                        {
                            "action": "keep_as_is",
                            "label": "Keep Categories Separate",
                            "params": {},
                            "is_destructive": False,
                            "impact_explanation": "Preserves all category spellings as-is.",
                        },
                    ],
                })

    # 4. Implausible Date Boundaries & Time-Series Duplicate/Gap Advisories
    for col in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[col]):
            valid_dates = df[col].dropna()
            if valid_dates.empty:
                continue
            bad_dates = valid_dates[(valid_dates.dt.year < 1900) | (valid_dates.dt.year > 2100)]
            if not bad_dates.empty:
                issues.append({
                    "id": f"issue_implausible_dates_{col}",
                    "category": "implausible_dates",
                    "title": f"Implausible Date Boundaries in '{col}'",
                    "severity": "confirmed_issue",
                    "affected_column": col,
                    "affected_count": int(len(bad_dates)),
                    "detection_rule": "Datetime entries outside plausible 1900-01-01 to 2100-12-31 range.",
                    "limitations": "Historical archives prior to 1900 may be valid if analyzing multi-century history.",
                    "description": f"Column '{col}' has {len(bad_dates)} date(s) outside 1900–2100.",
                    "why_it_matters": "Out-of-range dates stretch time-series axes and break date filters.",
                    "examples": [d.isoformat()[:10] for d in bad_dates.head(3)],
                    "recommended_actions": [
                        {
                            "action": "nullify_out_of_bounds_dates",
                            "label": f"Set Implausible Dates in '{col}' to Null",
                            "params": {"column": col, "min_year": 1900, "max_year": 2100},
                            "is_destructive": False,
                            "impact_explanation": f"Replaces {len(bad_dates)} out-of-range date(s) with null.",
                        },
                        {
                            "action": "keep_as_is",
                            "label": "Keep Dates As-Is",
                            "params": {},
                            "is_destructive": False,
                            "impact_explanation": "Preserves all dates without modification.",
                        },
                    ],
                })

            # Time-series duplicate/gap advisory (advisory only)
            if len(valid_dates) >= 6:
                sorted_dates = valid_dates.sort_values()
                diffs = sorted_dates.diff().dropna()
                non_zero_diffs = diffs[diffs > pd.Timedelta(0)]
                if not non_zero_diffs.empty:
                    median_step = pd.Timedelta(non_zero_diffs.median())
                    if median_step >= pd.Timedelta(days=1):
                        large_gaps = non_zero_diffs[non_zero_diffs > median_step * 2.5]
                        if not large_gaps.empty:
                            issues.append({
                                "id": f"issue_ts_gaps_{col}",
                                "category": "timeseries_gaps",
                                "title": f"Time-Series Cadence Gaps in '{col}'",
                                "severity": "potential_anomaly",
                                "affected_column": col,
                                "affected_count": int(len(large_gaps)),
                                "detection_rule": f"Detected {len(large_gaps)} interval(s) exceeding 2.5x median step ({median_step.days}d).",
                                "limitations": "Business holidays, weekends, or sparse event logs naturally produce uneven intervals.",
                                "description": f"Found {len(large_gaps)} noticeable time gap(s) in '{col}' relative to typical cadence.",
                                "why_it_matters": "Missing reporting periods can skew period-over-period growth trends.",
                                "examples": [f"Gap of {g.days} days" for g in large_gaps.head(3)],
                                "recommended_actions": [
                                    {
                                        "action": "keep_as_is",
                                        "label": "Acknowledge Time Gaps",
                                        "params": {},
                                        "is_destructive": False,
                                        "impact_explanation": "Retains time-series intervals without fabricating rows.",
                                    }
                                ],
                            })

    # 5. Percentage / Discount Bounds Check
    pct_keywords = ("pct", "percent", "percentage", "discount", "ctr", "margin")
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]) and any(k in col.lower() for k in pct_keywords):
            s = df[col].dropna()
            if s.empty:
                continue
            over_100 = s[s > 100.0]
            if not over_100.empty and ("discount" in col.lower() or "ctr" in col.lower()):
                issues.append({
                    "id": f"issue_pct_bounds_{col}",
                    "category": "bounds_violation",
                    "title": f"Rate / Discount Exceeds 100% in '{col}'",
                    "severity": "potential_anomaly",
                    "affected_column": col,
                    "affected_count": int(len(over_100)),
                    "detection_rule": f"Numeric values > 100 in percentage/rate column '{col}'.",
                    "limitations": "Some growth rates can legitimately exceed 100%, whereas discounts/CTR typically stay <= 100.",
                    "description": f"Column '{col}' has {len(over_100)} value(s) above 100%.",
                    "why_it_matters": "Out-of-bounds percentages distort average rates.",
                    "examples": [str(v) for v in over_100.head(3).tolist()],
                    "recommended_actions": [
                        {
                            "action": "keep_as_is",
                            "label": "Retain Values for Review",
                            "params": {},
                            "is_destructive": False,
                            "impact_explanation": "Leaves percentage values unchanged.",
                        }
                    ],
                })

    return issues
