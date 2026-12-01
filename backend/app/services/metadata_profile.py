"""Dataset Metadata Profiling and Fuzzy Entity Matching Engine (Milestone 5).

Generates a verified dataset metadata profile that separates:
1. Observed Facts (columns, data types, null counts, distinct counts, sample values, numerical statistics, dates, grain).
2. Candidate Interpretations (entity keys, status/event fields, measures, dimensions, temporal fields).
3. User-Confirmed Business Definitions.
4. Known Data Limitations (nulls, duplicates, outliers, contradictions).

Includes case-insensitive and spelling-tolerant fuzzy column matching.
"""

from typing import Dict, Any, List, Optional, Tuple
import difflib
import re
import pandas as pd
import numpy as np
from app.services.serialization import sanitize_value_for_json, sanitize_for_json

def fuzzy_match_column(query: str, available_columns: List[str]) -> Tuple[Optional[str], float, List[str]]:
    """Match a user-entered column name or KPI concept against available columns.
    
    Case-insensitive, punctuation-tolerant, and spelling-tolerant using SequenceMatcher.
    Returns:
        (best_column_name_or_none, confidence_score, candidate_matches)
    """
    if not query or not available_columns:
        return None, 0.0, []

    cleaned_query = re.sub(r'[^a-zA-Z0-9]', '', query.lower())
    
    # Common business abbreviations mapping
    ABBREVIATIONS = {
        "dept": "department",
        "emp": "employee",
        "sal": "salary",
        "rev": "revenue",
        "qty": "quantity",
        "pct": "percentage",
        "percent": "percentage",
        "num": "number",
        "no": "number",
        "cat": "category",
        "amt": "amount",
        "hr": "human resources",
        "id": "identifier"
    }

    # 1. Exact match (case-insensitive)
    for col in available_columns:
        if col.lower() == query.lower() or re.sub(r'[^a-zA-Z0-9]', '', col.lower()) == cleaned_query:
            return col, 1.0, [col]

    # 2. Abbreviation expansion & Prefix matching
    for col in available_columns:
        col_clean = re.sub(r'[^a-zA-Z0-9]', '', col.lower())
        if cleaned_query in ABBREVIATIONS:
            expanded = ABBREVIATIONS[cleaned_query]
            if col_clean.startswith(expanded) or expanded in col_clean:
                return col, 0.95, [col]
        if len(cleaned_query) >= 3 and col_clean.startswith(cleaned_query):
            return col, 0.90, [col]

    # 3. Token overlap & SequenceMatcher
    query_tokens = set(re.findall(r'\w+', query.lower()))
    scored_cols: List[Tuple[str, float]] = []

    for col in available_columns:
        col_clean = re.sub(r'[^a-zA-Z0-9]', '', col.lower())
        col_tokens = set(re.findall(r'\w+', col.lower()))
        
        # Substring bonus
        if cleaned_query and (cleaned_query in col_clean or col_clean in cleaned_query):
            score = 0.85
        else:
            # SequenceMatcher similarity
            seq_score = difflib.SequenceMatcher(None, cleaned_query, col_clean).ratio()
            # Token Jaccard overlap
            overlap = len(query_tokens.intersection(col_tokens)) / max(1, len(query_tokens.union(col_tokens)))
            score = max(seq_score, overlap * 0.9)
            
        scored_cols.append((col, score))

    scored_cols.sort(key=lambda x: x[1], reverse=True)
    
    # Filter candidates with reasonable confidence (> 0.55)
    candidates = [c for c, s in scored_cols if s >= 0.55]
    if candidates and scored_cols[0][1] >= 0.55:
        return scored_cols[0][0], scored_cols[0][1], candidates
    return None, scored_cols[0][1] if scored_cols else 0.0, candidates

def generate_metadata_profile(df: pd.DataFrame, dataset_id: str = "") -> Dict[str, Any]:
    """Inspect the working dataset and generate a structured metadata profile."""
    row_count = len(df)
    columns_info: List[Dict[str, Any]] = []

    candidate_entity_keys: List[Dict[str, Any]] = []
    candidate_status_fields: List[Dict[str, Any]] = []
    candidate_measures: List[Dict[str, Any]] = []
    candidate_dimensions: List[Dict[str, Any]] = []
    candidate_date_fields: List[Dict[str, Any]] = []
    known_limitations: List[str] = []

    # 1. Observed Facts per column
    for col in df.columns:
        series = df[col]
        null_count = int(series.isna().sum())
        if series.dtype == object:
            # Also count blank strings as missing
            blank_count = int((series.astype(str).str.strip() == "").sum())
            null_count = max(null_count, blank_count)

        null_pct = round((null_count / max(1, row_count)) * 100, 2)
        valid_series = series.dropna()
        if series.dtype == object:
            valid_series = valid_series[valid_series.astype(str).str.strip() != ""]

        distinct_count = int(valid_series.nunique())
        is_unique = (distinct_count == row_count) and (null_count == 0) and (row_count > 0)
        uniqueness_ratio = round(distinct_count / max(1, row_count), 4)

        is_numeric = bool(pd.api.types.is_numeric_dtype(series))
        
        # Check datetime
        is_datetime = False
        date_min = None
        date_max = None
        if pd.api.types.is_datetime64_any_dtype(series):
            is_datetime = True
            if not valid_series.empty:
                date_min = valid_series.min().isoformat() if hasattr(valid_series.min(), "isoformat") else str(valid_series.min())
                date_max = valid_series.max().isoformat() if hasattr(valid_series.max(), "isoformat") else str(valid_series.max())
        elif series.dtype == object and any(
            k in col.lower()
            for k in ["date", "time", "day", "hire", "exit", "birth", "period", "month", "quarter", "year", "created", "updated"]
        ):
            try:
                parsed_dates = pd.to_datetime(valid_series.head(20), errors="coerce")
                if parsed_dates.notna().sum() >= max(1, int(len(parsed_dates) * 0.7)):
                    is_datetime = True
            except Exception:
                pass

        sample_values = [sanitize_value_for_json(v) for v in valid_series.head(5).tolist()]

        col_meta: Dict[str, Any] = {
            "name": col,
            "dtype": str(series.dtype),
            "null_count": null_count,
            "null_percentage": null_pct,
            "distinct_count": distinct_count,
            "uniqueness_ratio": uniqueness_ratio,
            "is_unique": is_unique,
            "is_numeric": is_numeric,
            "is_datetime": is_datetime,
            "sample_values": sample_values
        }

        # Numeric stats
        if is_numeric and not valid_series.empty:
            col_meta["stats"] = {
                "min": float(valid_series.min()) if not np.isneginf(valid_series.min()) else None,
                "max": float(valid_series.max()) if not np.isposinf(valid_series.max()) else None,
                "mean": round(float(valid_series.mean()), 2),
                "median": round(float(valid_series.median()), 2)
            }
            # Record negative value warning
            if (valid_series < 0).any():
                known_limitations.append(f"Column '{col}' contains negative numbers that may distort standard sum/average KPIs.")

        if null_pct > 0:
            known_limitations.append(f"Column '{col}' has {null_count} missing values ({null_pct}%). Calculations will document exclusion or imputation rules.")

        columns_info.append(col_meta)

        # 2. Candidate Interpretations
        col_lower = col.lower()

        # A. Candidate Entity Keys
        if any(col_lower.endswith(sfx) for sfx in ["id", "_id", "code", "key", "number", "num"]) or col_lower in ["id", "employee", "customer", "order"]:
            candidate_entity_keys.append({
                "column": col,
                "is_unique": is_unique,
                "uniqueness_ratio": uniqueness_ratio,
                "distinct_count": distinct_count,
                "confidence": 0.95 if is_unique else 0.75,
                "grain_note": "Primary key grain (1 row = 1 unique entity)" if is_unique else f"Repeating key ({distinct_count} unique across {row_count} rows; entity has multiple event rows)."
            })

        # B. Candidate Status / Event Fields
        status_keywords = ["status", "state", "attrition", "churn", "active", "stage", "flag", "outcome", "exit"]
        is_key = any(col_lower.endswith(sfx) for sfx in ["id", "_id", "code", "key"]) or col_lower in ["id"]
        if not is_key and (any(k in col_lower for k in status_keywords) or (distinct_count <= 8 and series.dtype == object and distinct_count < row_count)):
            unique_vals = [str(x) for x in valid_series.unique()[:10]]
            candidate_status_fields.append({
                "column": col,
                "distinct_values": unique_vals,
                "distinct_count": distinct_count,
                "is_binary": distinct_count == 2
            })

        # C. Candidate Measures (Aggregable numerical quantities)
        if is_numeric:
            candidate_measures.append({
                "column": col,
                "suggested_aggregations": ["sum", "average", "min", "max"],
                "has_negatives": bool((valid_series < 0).any()) if not valid_series.empty else False,
                "range": [col_meta["stats"]["min"], col_meta["stats"]["max"]] if "stats" in col_meta else []
            })

        # D. Candidate Categorical Dimensions (for grouping & slicing)
        if not is_numeric and not is_datetime and distinct_count >= 1 and distinct_count <= 100:
            candidate_dimensions.append({
                "column": col,
                "cardinality": distinct_count,
                "sample_categories": [str(x) for x in valid_series.unique()[:8]]
            })

        # E. Date Fields
        if is_datetime:
            candidate_date_fields.append({
                "column": col,
                "min_date": date_min,
                "max_date": date_max
            })

    # Determine default dataset grain
    if candidate_entity_keys and candidate_entity_keys[0]["is_unique"]:
        grain_description = f"Each row represents one unique entity identified by '{candidate_entity_keys[0]['column']}'."
    elif candidate_entity_keys:
        grain_description = f"Transaction or event grain: multiple rows share the same '{candidate_entity_keys[0]['column']}'."
    else:
        grain_description = f"General record grain with {row_count} total rows."

    return sanitize_for_json({
        "dataset_id": dataset_id,
        "row_count": row_count,
        "column_count": len(df.columns),
        "grain_description": grain_description,
        "observed_facts": {
            "columns": columns_info,
            "total_rows": row_count
        },
        "candidate_interpretations": {
            "entity_keys": candidate_entity_keys,
            "status_fields": candidate_status_fields,
            "measures": candidate_measures,
            "dimensions": candidate_dimensions,
            "dates": candidate_date_fields
        },
        "user_confirmed_definitions": {},
        "known_limitations": known_limitations
    })
