"""AI-Guided Chart Recommendation and Aggregation Engine.

Behaves like an experienced Power BI data analyst:
1. Profiles actual dataset columns: data types, unique values, cardinality, nulls,
   binary statuses (e.g. Attrition Yes/No), time dimensions, and continuous measures.
2. Infers analytical intent: comparison, trend analysis, composition, distribution,
   correlation, ranking, funnel conversion, multi-segment matrix cross-tabulation.
3. Ranks and selects the optimal visualization type from a rich catalogue:
   - Bar: horizontal bar, clustered bar, stacked bar, 100% stacked bar
   - Column: vertical column, clustered column, stacked column, 100% stacked column
   - Line & Area: continuous trend lines, area charts
   - Donut & Pie: proportional composition
   - Scatter: correlation and cluster analysis
   - Histogram: binned frequency distributions
   - Heatmap: 2D matrix cross-tabulation with intensity shading
   - Funnel: sequential stage drop-off and conversion
   - Pareto: frequency bars + cumulative percentage line (80/20 rule)
   - Table: formatted analytical matrix with metric values
4. Computes deterministic, live aggregated preview data from actual parquet rows for
   both the primary recommendation and 2-3 genuine alternative visualizations.
5. Surfaces plain-language rationale, business assumptions, and data limitations.
"""

from typing import Dict, Any, List, Optional, Tuple
import pandas as pd
import numpy as np
import re


# -----------------------------------------------------------------------------
# COLUMN PROFILING & ROLE DISCOVERY
# -----------------------------------------------------------------------------

def _profile_column(df: pd.DataFrame, col: str) -> Dict[str, Any]:
    """Inspect actual values and distribution of a column to discover analytical semantics."""
    series = df[col]
    total_len = len(series)
    non_null_series = series.dropna()
    null_count = total_len - len(non_null_series)
    unique_vals = non_null_series.unique().tolist()
    distinct_count = len(unique_vals)

    is_numeric = bool(pd.api.types.is_numeric_dtype(series))
    is_bool = bool(pd.api.types.is_bool_dtype(series))
    is_datetime = bool(pd.api.types.is_datetime64_any_dtype(series))

    col_lower = col.lower().strip()

    # Check calendar Year integers (e.g. 2019..2025) as temporal dimensions
    if not is_datetime and is_numeric and distinct_count >= 3 and re.search(r"(^|_|\b)(year|yr)($|_|\b)", col_lower):
        try:
            num_vals = pd.to_numeric(non_null_series, errors="coerce").dropna()
            if not num_vals.empty and float(num_vals.min()) >= 1900 and float(num_vals.max()) <= 2100:
                is_datetime = True
        except Exception:
            pass

    # Check for date strings if not native datetime
    if not is_datetime and not is_numeric and distinct_count > 0:
        sample_str = [str(v).strip() for v in unique_vals[:20]]
        date_patterns = [
            r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}", # YYYY-MM-DD
            r"^\d{1,2}[-/]\d{1,2}[-/]\d{4}", # DD-MM-YYYY or MM-DD-YYYY
            r"^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)",
            r"^\d{4}\s*q[1-4]", # 2023 Q1
        ]
        matches = sum(
            any(re.search(pat, s, re.IGNORECASE) for pat in date_patterns)
            for s in sample_str
        )
        if matches >= len(sample_str) * 0.7 or any(k in col_lower for k in ["date", "hire", "exit", "join", "month", "year", "quarter"]):
            is_datetime = True

    # Check for binary status (e.g. Yes/No, Exited/Active, True/False, 1/0)
    is_binary_status = False
    positive_val: Optional[str] = None
    negative_val: Optional[str] = None

    str_uniques = [str(v).strip().lower() for v in unique_vals]
    if distinct_count == 2:
        is_binary_status = True
        # Identify positive/event outcome (e.g. attrition, churn, leaver, true, yes, 1)
        pos_candidates = {"yes", "y", "true", "t", "1", "exited", "left", "churn", "attrited", "terminated", "inactive"}
        neg_candidates = {"no", "n", "false", "f", "0", "active", "stayed", "retained", "current"}

        orig_map = {str(v).strip().lower(): str(v) for v in unique_vals}
        for u in str_uniques:
            if u in pos_candidates:
                positive_val = orig_map[u]
            elif u in neg_candidates:
                negative_val = orig_map[u]

        if not positive_val and not negative_val:
            positive_val = str(unique_vals[0])
            negative_val = str(unique_vals[1])
        elif positive_val and not negative_val:
            neg_candidates_found = [orig_map[u] for u in str_uniques if orig_map[u] != positive_val]
            negative_val = neg_candidates_found[0] if neg_candidates_found else None
        elif negative_val and not positive_val:
            pos_candidates_found = [orig_map[u] for u in str_uniques if orig_map[u] != negative_val]
            positive_val = pos_candidates_found[0] if pos_candidates_found else None

    # Check for Attrition / Turnover semantics
    is_attrition = any(k in col_lower for k in ["attrition", "turnover", "churn", "left", "exited", "separated"])

    # Check for Funnel / Pipeline stages
    is_stage = any(k in col_lower for k in ["stage", "phase", "funnel", "pipeline", "step", "status"])

    return {
        "column": col,
        "is_numeric": is_numeric,
        "is_datetime": is_datetime,
        "is_bool": is_bool,
        "is_binary_status": is_binary_status,
        "is_attrition": is_attrition,
        "is_stage": is_stage,
        "positive_val": positive_val,
        "negative_val": negative_val,
        "distinct_count": distinct_count,
        "null_count": null_count,
        "null_pct": round((null_count / total_len * 100), 1) if total_len > 0 else 0,
        "unique_vals": unique_vals[:15],
    }


# -----------------------------------------------------------------------------
# DETERMINISTIC PREVIEW DATA GENERATION
# -----------------------------------------------------------------------------

def generate_preview_data(
    df: pd.DataFrame,
    x_axis: str,
    y_axis: str = "count",
    aggregation: str = "sum",
    series_group: Optional[str] = None,
    sort_by_x: bool = False
) -> List[Dict[str, Any]]:
    """Compute aggregated chart preview data points deterministically (Backwards-compatible)."""
    if df.empty or not x_axis or x_axis not in df.columns:
        return []

    preview_points: List[Dict[str, Any]] = []
    try:
        if series_group and series_group in df.columns:
            grouped = df.groupby([x_axis, series_group], dropna=True)
            if y_axis != "count" and y_axis in df.columns and pd.api.types.is_numeric_dtype(df[y_axis]):
                if aggregation == "average":
                    agg_df = grouped[y_axis].mean().reset_index()
                else:
                    agg_df = grouped[y_axis].sum().reset_index()
                agg_val_col = y_axis
            else:
                agg_df = grouped.size().reset_index(name="count")
                agg_val_col = "count"

            for _, row in agg_df.head(20).iterrows():
                preview_points.append({
                    "category": str(row[x_axis]),
                    "series": str(row[series_group]),
                    "value": round(float(row[agg_val_col]), 2)
                })
        elif x_axis in df.columns:
            grouped = df.groupby(x_axis, dropna=True)
            if y_axis != "count" and y_axis in df.columns and pd.api.types.is_numeric_dtype(df[y_axis]):
                if aggregation == "average":
                    agg_df = grouped[y_axis].mean().reset_index()
                else:
                    agg_df = grouped[y_axis].sum().reset_index()
                agg_val_col = y_axis
            else:
                agg_df = grouped.size().reset_index(name="count")
                agg_val_col = "count"

            if sort_by_x:
                agg_df = agg_df.sort_values(by=x_axis, ascending=True).head(24)
            else:
                agg_df = agg_df.sort_values(by=agg_val_col, ascending=False).head(15)
            for cat_raw, val_raw in zip(agg_df[x_axis].tolist(), agg_df[agg_val_col].tolist()):
                cat_str = str(int(cat_raw)) if isinstance(cat_raw, (int, float)) and not isinstance(cat_raw, bool) and float(cat_raw).is_integer() else str(cat_raw)
                preview_points.append({
                    "category": cat_str,
                    "value": round(float(val_raw), 2)
                })
    except Exception:
        preview_points = []
    return preview_points


def _generate_stacked_100_preview(
    df: pd.DataFrame,
    dim: str,
    status_col: str,
    positive_val: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Compute 100% normalized stacked bar/column preview data with proportions."""
    points: List[Dict[str, Any]] = []
    try:
        grouped = df.groupby([dim, status_col], dropna=True).size().unstack(fill_value=0)
        # Compute row totals
        totals = grouped.sum(axis=1)
        # Sort by total descending, keep top 10
        sorted_indices = totals.sort_values(ascending=False).head(10).index
        grouped = grouped.loc[sorted_indices]

        for category, row in grouped.iterrows():
            total = float(row.sum())
            if total == 0:
                continue
            for series_name, val in row.items():
                pct = round((float(val) / total) * 100, 1)
                points.append({
                    "category": str(category),
                    "series": str(series_name),
                    "value": int(val),
                    "pct": pct,
                    "total": int(total),
                    "is_event": bool(positive_val and str(series_name).strip().lower() == str(positive_val).strip().lower())
                })
    except Exception:
        points = []
    return points


def _generate_clustered_preview(
    df: pd.DataFrame,
    dim: str,
    series_col: str,
    metric_col: Optional[str] = None,
    agg: str = "count"
) -> List[Dict[str, Any]]:
    """Compute clustered (grouped side-by-side) preview points."""
    points: List[Dict[str, Any]] = []
    try:
        grouped = df.groupby([dim, series_col], dropna=True)
        if metric_col and metric_col in df.columns and pd.api.types.is_numeric_dtype(df[metric_col]):
            agg_series = grouped[metric_col].mean() if agg == "average" else grouped[metric_col].sum()
            agg_df = agg_series.reset_index(name="val")
        else:
            agg_df = grouped.size().reset_index(name="val")

        # Top 8 categories
        top_cats = df[dim].value_counts().head(8).index
        filtered_agg = agg_df[agg_df[dim].isin(top_cats)]

        for _, row in filtered_agg.iterrows():
            points.append({
                "category": str(row[dim]),
                "series": str(row[series_col]),
                "value": round(float(row["val"]), 2)
            })
    except Exception:
        points = []
    return points


def _generate_heatmap_preview(
    df: pd.DataFrame,
    row_dim: str,
    col_dim: str,
    status_col: Optional[str] = None,
    positive_val: Optional[str] = None,
    metric_col: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Compute 2D matrix heatmap preview data with normalized cell values."""
    points: List[Dict[str, Any]] = []
    try:
        if status_col and positive_val:
            # Heatmap of Event / Attrition Rate % (vectorized indicator mean)
            pos_lower = str(positive_val).strip().lower()
            is_pos = (df[status_col].astype(str).str.strip().str.lower() == pos_lower).astype(float) * 100.0
            cross = (
                df.assign(_pos_pct=is_pos)
                .groupby([row_dim, col_dim], dropna=True)["_pos_pct"]
                .mean()
                .round(1)
                .reset_index(name="value")
            )
        elif metric_col and pd.api.types.is_numeric_dtype(df[metric_col]):
            cross = df.groupby([row_dim, col_dim], dropna=True)[metric_col].mean().reset_index(name="value")
            cross["value"] = cross["value"].round(2)
        else:
            cross = df.groupby([row_dim, col_dim], dropna=True).size().reset_index(name="value")

        # Limit to top categories for readability
        top_rows = df[row_dim].value_counts().head(6).index
        top_cols = df[col_dim].value_counts().head(6).index
        filtered_cross = cross[cross[row_dim].isin(top_rows) & cross[col_dim].isin(top_cols)]

        max_val = filtered_cross["value"].max() if not filtered_cross.empty else 1
        for _, row in filtered_cross.iterrows():
            points.append({
                "x_category": str(row[col_dim]),
                "y_category": str(row[row_dim]),
                "value": round(float(row["value"]), 2),
                "intensity": round(float(row["value"]) / (max_val or 1), 2)
            })
    except Exception:
        points = []
    return points


def _generate_scatter_preview(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    label_col: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Compute scatter plot points from continuous numeric pairs with sample downsampling."""
    points: List[Dict[str, Any]] = []
    try:
        clean = df[[x_col, y_col] + ([label_col] if label_col and label_col in df.columns else [])].dropna()
        # Cap to 40 sample points to keep SVG lightweight while showing distribution
        sample_df = clean.sample(n=min(len(clean), 40), random_state=42) if len(clean) > 40 else clean
        for _, row in sample_df.iterrows():
            points.append({
                "x": round(float(row[x_col]), 2),
                "y": round(float(row[y_col]), 2),
                "label": str(row[label_col]) if label_col and label_col in df.columns else ""
            })
    except Exception:
        points = []
    return points


def _generate_histogram_preview(
    df: pd.DataFrame,
    num_col: str,
    bins: int = 7
) -> List[Dict[str, Any]]:
    """Compute binned numeric intervals and frequency counts for histograms."""
    points: List[Dict[str, Any]] = []
    try:
        series = df[num_col].dropna()
        if len(series) < 2:
            return []
        counts, bin_edges = np.histogram(series, bins=bins)
        for i in range(len(counts)):
            low = bin_edges[i]
            high = bin_edges[i + 1]
            if high >= 1000:
                cat_label = f"${low/1000:.0f}k - ${high/1000:.0f}k" if any(k in num_col.lower() for k in ["salary", "revenue", "sales", "cost", "price"]) else f"{low:.0f} - {high:.0f}"
            else:
                cat_label = f"{low:.1f} - {high:.1f}"
            points.append({
                "category": cat_label,
                "value": int(counts[i]),
                "bin_low": round(float(low), 2),
                "bin_high": round(float(high), 2)
            })
    except Exception:
        points = []
    return points


def _generate_pareto_preview(
    df: pd.DataFrame,
    dim: str,
    metric_col: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Compute Pareto chart frequencies and cumulative percentage line."""
    points: List[Dict[str, Any]] = []
    try:
        if metric_col and metric_col in df.columns and pd.api.types.is_numeric_dtype(df[metric_col]):
            agg = df.groupby(dim, dropna=True)[metric_col].sum().sort_values(ascending=False).head(10)
        else:
            agg = df[dim].value_counts().head(10)

        total_sum = float(agg.sum())
        cum_sum = 0.0
        for cat, val in agg.items():
            cum_sum += float(val)
            cum_pct = round((cum_sum / total_sum * 100), 1) if total_sum > 0 else 0
            points.append({
                "category": str(cat),
                "value": round(float(val), 2),
                "cumulative_pct": cum_pct
            })
    except Exception:
        points = []
    return points


def _generate_funnel_preview(
    df: pd.DataFrame,
    dim: str
) -> List[Dict[str, Any]]:
    """Compute Funnel stage volumes and conversion percentages."""
    points: List[Dict[str, Any]] = []
    try:
        counts = df[dim].value_counts().head(6)
        max_vol = float(counts.iloc[0]) if not counts.empty else 1
        for stage, vol in counts.items():
            pct = round((float(vol) / max_vol * 100), 1)
            points.append({
                "category": str(stage),
                "value": int(vol),
                "conversion_pct": pct
            })
    except Exception:
        points = []
    return points


def _generate_treemap_preview(
    df: pd.DataFrame,
    dim: str,
    metric_col: Optional[str] = None,
    agg: str = "count"
) -> List[Dict[str, Any]]:
    """Compute hierarchical/block treemap preview data with percentages."""
    points: List[Dict[str, Any]] = []
    try:
        if metric_col and metric_col in df.columns and pd.api.types.is_numeric_dtype(df[metric_col]):
            if agg == "average":
                grouped = df.groupby(dim, dropna=True)[metric_col].mean().reset_index(name="val")
            else:
                grouped = df.groupby(dim, dropna=True)[metric_col].sum().reset_index(name="val")
        else:
            grouped = df.groupby(dim, dropna=True).size().reset_index(name="val")

        grouped = grouped.sort_values(by="val", ascending=False).head(12)
        total_val = float(grouped["val"].sum()) if not grouped.empty else 1.0

        for _, row in grouped.iterrows():
            val = float(row["val"])
            pct = round((val / total_val * 100), 1) if total_val > 0 else 0
            points.append({
                "category": str(row[dim]),
                "value": round(val, 2),
                "pct": pct
            })
    except Exception:
        points = []
    return points


def _generate_table_preview(
    df: pd.DataFrame,
    selected_cols: List[str]
) -> List[Dict[str, Any]]:
    """Compute formatted table preview rows."""
    points: List[Dict[str, Any]] = []
    try:
        sub_df = df[selected_cols].dropna().head(10)
        for _, row in sub_df.iterrows():
            points.append({col: (round(row[col], 2) if isinstance(row[col], (int, float)) else str(row[col])) for col in selected_cols})
    except Exception:
        points = []
    return points


# -----------------------------------------------------------------------------
# INTELLIGENT RECOMMENDATION ENGINE
# -----------------------------------------------------------------------------

def recommend_chart_configuration(
    df: pd.DataFrame,
    selected_fields: List[str]
) -> Dict[str, Any]:
    """Inspect actual dataset values and selected columns to recommend the optimal visualization.
    
    Behaves like an experienced Power BI data analyst:
    - Inspects cardinality, data types, nulls, and relationships.
    - Generates primary recommendation + 2-3 genuine alternative visuals.
    - Generates real aggregated preview data for all candidates.
    - Returns plain-language rationale and analytical assumptions.
    """
    valid_fields = [f for f in selected_fields if f in df.columns]
    if not valid_fields:
        return {
            "status": "error",
            "message": "No valid dataset columns selected for chart configuration.",
            "recommended_type": "bar",
            "alternative_types": ["column", "donut"],
            "explanation": "Please select one or more fields from the dataset to analyze.",
            "field_mappings": {},
            "preview_data": [],
            "previews_by_type": {},
            "assumptions_limitations": []
        }

    # Profile every selected column
    profiles = [_profile_column(df, f) for f in valid_fields]
    profile_map = {p["column"]: p for p in profiles}

    # Partition by semantic role
    date_cols = [p["column"] for p in profiles if p["is_datetime"]]
    numeric_cols = [p["column"] for p in profiles if p["is_numeric"] and not p["is_datetime"]]
    binary_cols = [p["column"] for p in profiles if p["is_binary_status"]]
    categorical_cols = [p["column"] for p in profiles if not p["is_numeric"] and not p["is_datetime"]]

    # Special check: Attrition / Churn status
    attrition_cols = [p["column"] for p in profiles if p["is_attrition"] or (p["is_binary_status"] and any(k in p["column"].lower() for k in ["status", "attrition", "churn", "exited"]))]

    # Default container
    recommended_type = "bar"
    alternative_types: List[str] = ["column"]
    explanation = ""
    x_axis = valid_fields[0]
    y_axis = "count"
    aggregation = "count"
    series_group: Optional[str] = None
    analytical_intent = "comparison"
    assumptions: List[str] = []
    previews_by_type: Dict[str, List[Dict[str, Any]]] = {}

    # Null quality notice
    null_cols = [p["column"] for p in profiles if p["null_pct"] > 0]
    if null_cols:
        assumptions.append(f"Null records excluded from aggregation for: {', '.join(null_cols)}.")

    # -------------------------------------------------------------------------
    # CASE 1: HR ATTRITION & BINARY PROPORTION COMPARISON (e.g. Gender + Attrition, Dept + Attrition)
    # -------------------------------------------------------------------------
    non_attrition_cats = [c for c in categorical_cols if c not in attrition_cols]
    if not date_cols and attrition_cols and non_attrition_cats and len(valid_fields) == 2:
        status_col = attrition_cols[0]
        dim_col = non_attrition_cats[0]
        st_profile = profile_map[status_col]
        dim_profile = profile_map[dim_col]
        pos_val = st_profile["positive_val"] or "Yes"
        dim_lower = dim_col.lower().strip()

        analytical_intent = "proportion_comparison"
        x_axis = dim_col
        y_axis = "count"
        series_group = status_col
        aggregation = "count"

        cardinality = dim_profile["distinct_count"]
        is_compact_split = cardinality == 2 or (
            cardinality <= 4
            and any(k in dim_lower for k in ["gender", "sex", "marital", "segment", "channel", "tier", "device"])
        )

        if is_compact_split:
            recommended_type = "pie"
            alternative_types = ["donut", "stacked_100_column", "clustered_column", "treemap", "bar", "column", "table"]
            explanation = (
                f"A Pie Chart is recommended because '{dim_col}' has only {cardinality} compact groups, "
                f"making the proportional share of '{pos_val}' ({status_col}) immediately clear at a glance."
            )
        elif cardinality <= 6:
            recommended_type = "stacked_100_column"
            alternative_types = ["stacked_100_bar", "clustered_column", "clustered_bar", "donut", "pie", "treemap", "heatmap", "bar", "column", "table"]
            explanation = (
                f"A 100% Stacked Column Chart is recommended to compare '{status_col}' proportions "
                f"across {cardinality} {dim_col} categories. This normalizes for differing group sizes, "
                f"allowing instant visual comparison of relative rates."
            )
        elif cardinality <= 10:
            recommended_type = "clustered_bar"
            alternative_types = ["stacked_100_bar", "bar", "treemap", "heatmap", "clustered_column", "donut", "pie", "table"]
            explanation = (
                f"A Clustered Bar Chart is recommended to compare active versus '{pos_val}' counts "
                f"side-by-side across {cardinality} {dim_col} categories without label crowding."
            )
        else:
            recommended_type = "bar"
            alternative_types = ["treemap", "pareto", "clustered_bar", "stacked_100_bar", "heatmap", "table"]
            explanation = (
                f"A Horizontal Bar Chart is recommended to rank the highest '{pos_val}' volumes "
                f"across {cardinality} {dim_col} categories cleanly."
            )

        assumptions.append(f"Attrition/event defined by positive flag '{pos_val}' in '{status_col}'.")
        assumptions.append("Proportions calculated across observed records per category.")

        # Compute previews for candidates
        previews_by_type["stacked_100_column"] = _generate_stacked_100_preview(df, dim_col, status_col, pos_val)
        previews_by_type["stacked_100_bar"] = previews_by_type["stacked_100_column"]
        previews_by_type["clustered_column"] = _generate_clustered_preview(df, dim_col, status_col)
        previews_by_type["clustered_bar"] = previews_by_type["clustered_column"]
        previews_by_type["heatmap"] = _generate_heatmap_preview(df, dim_col, status_col)
        # Absolute leavers by department / dimension
        leaver_df = df[df[status_col].astype(str).str.strip().str.lower() == str(pos_val).strip().lower()]
        leaver_target_df = leaver_df if not leaver_df.empty else df
        previews_by_type["bar"] = generate_preview_data(leaver_target_df, dim_col, "count", "count")
        previews_by_type["column"] = previews_by_type["bar"]
        previews_by_type["donut"] = previews_by_type["bar"][:6]
        previews_by_type["pie"] = previews_by_type["bar"][:6]
        previews_by_type["treemap"] = _generate_treemap_preview(leaver_target_df, dim_col)
        previews_by_type["pareto"] = _generate_pareto_preview(leaver_target_df, dim_col)
        previews_by_type["table"] = _generate_table_preview(df, [dim_col, status_col])

    # -------------------------------------------------------------------------
    # CASE 2: MULTI-FACTOR CATEGORICAL / MATRIX (3 Columns: e.g. Dept + Gender + Attrition, or Dept + Role + Salary)
    # -------------------------------------------------------------------------
    elif len(valid_fields) >= 3 and len(categorical_cols) >= 2:
        dim1 = categorical_cols[0]
        dim2 = categorical_cols[1]

        if attrition_cols:
            status_col = attrition_cols[0]
            non_status = [c for c in categorical_cols if c != status_col]
            dim1 = non_status[0]
            dim2 = non_status[1] if len(non_status) > 1 else categorical_cols[1]
            pos_val = profile_map[status_col]["positive_val"] or "Yes"

            analytical_intent = "matrix_cross_tabulation"
            recommended_type = "heatmap"
            alternative_types = ["stacked_100_bar", "stacked_100_column", "clustered_column", "clustered_bar", "treemap", "table"]
            explanation = (
                f"A Matrix Heatmap is recommended to evaluate cross-segment turnover intensity "
                f"across '{dim1}' and '{dim2}'. Cell intensity visually flags high-risk workforce segments."
            )
            assumptions.append(f"Cells represent attrition percentage for '{pos_val}' records across dual dimensions.")

            previews_by_type["heatmap"] = _generate_heatmap_preview(df, dim1, dim2, status_col=status_col, positive_val=pos_val)
            previews_by_type["stacked_100_bar"] = _generate_stacked_100_preview(df, dim1, status_col, pos_val)
            previews_by_type["stacked_100_column"] = previews_by_type["stacked_100_bar"]
            previews_by_type["clustered_column"] = _generate_clustered_preview(df, dim1, dim2)
            previews_by_type["clustered_bar"] = previews_by_type["clustered_column"]
            previews_by_type["treemap"] = _generate_treemap_preview(df, dim1)
            previews_by_type["table"] = _generate_table_preview(df, valid_fields[:3])
            x_axis = dim1
            series_group = dim2
            y_axis = status_col

        elif numeric_cols:
            num_col = numeric_cols[0]
            analytical_intent = "multi_dimensional_comparison"
            recommended_type = "clustered_column"
            alternative_types = ["heatmap", "stacked_bar", "stacked_column", "clustered_bar", "treemap", "table"]
            explanation = (
                f"A Clustered Column Chart is recommended to compare '{num_col}' across '{dim1}', "
                f"sub-segmented by '{dim2}' to uncover multi-level operational variance."
            )
            x_axis = dim1
            series_group = dim2
            y_axis = num_col
            aggregation = "average"

            previews_by_type["clustered_column"] = _generate_clustered_preview(df, dim1, dim2, num_col, "average")
            previews_by_type["clustered_bar"] = previews_by_type["clustered_column"]
            previews_by_type["stacked_column"] = _generate_clustered_preview(df, dim1, dim2, num_col, "sum")
            previews_by_type["stacked_bar"] = previews_by_type["stacked_column"]
            previews_by_type["heatmap"] = _generate_heatmap_preview(df, dim1, dim2, metric_col=num_col)
            previews_by_type["treemap"] = _generate_treemap_preview(df, dim1, num_col, "sum")
            previews_by_type["table"] = _generate_table_preview(df, [dim1, dim2, num_col])

        else:
            # 3 categorical columns
            dim3 = categorical_cols[2]
            analytical_intent = "hierarchy_cross_tabulation"
            recommended_type = "clustered_column"
            alternative_types = ["heatmap", "stacked_100_bar", "treemap", "table"]
            explanation = f"A Clustered Visual is recommended to cross-tabulate distribution across '{dim1}' and '{dim2}'."
            x_axis = dim1
            series_group = dim2
            y_axis = "count"

            previews_by_type["clustered_column"] = _generate_clustered_preview(df, dim1, dim2)
            previews_by_type["clustered_bar"] = previews_by_type["clustered_column"]
            previews_by_type["heatmap"] = _generate_heatmap_preview(df, dim1, dim2)
            previews_by_type["treemap"] = _generate_treemap_preview(df, dim1)
            previews_by_type["table"] = _generate_table_preview(df, [dim1, dim2, dim3])

    # -------------------------------------------------------------------------
    # CASE 3: TEMPORAL TREND ANALYSIS (Date + Numeric or Date + Categorical/Status)
    # -------------------------------------------------------------------------
    elif date_cols:
        d_col = date_cols[0]
        analytical_intent = "trend_analysis"
        x_axis = d_col

        if numeric_cols:
            num_col = numeric_cols[0]
            y_axis = num_col
            aggregation = "sum"
            recommended_type = "line"
            alternative_types = ["area", "column", "bar", "table"]
            explanation = (
                f"A Continuous Line Chart is recommended to trace chronological progression and identify "
                f"cyclical patterns or growth trends in '{num_col}' over '{d_col}'."
            )
            assumptions.append(f"Values aggregated by sequential date points along '{d_col}'.")

            line_data = generate_preview_data(df, d_col, num_col, "sum", sort_by_x=True)
            previews_by_type["line"] = line_data
            previews_by_type["area"] = line_data
            previews_by_type["column"] = line_data
            previews_by_type["bar"] = line_data
            previews_by_type["table"] = _generate_table_preview(df, [d_col, num_col])

        elif attrition_cols or binary_cols:
            status_col = attrition_cols[0] if attrition_cols else binary_cols[0]
            pos_val = profile_map[status_col]["positive_val"] or "Yes"
            y_axis = "count"
            recommended_type = "line"
            alternative_types = ["area", "column", "bar", "table"]
            explanation = (
                f"A Time-Series Line Chart is recommended to monitor the volume of '{pos_val}' records "
                f"over '{d_col}', pinpointing turnover spikes or seasonal trends."
            )
            assumptions.append(f"Tracking positive status '{pos_val}' over time.")

            filtered = df[df[status_col].astype(str).str.strip().str.lower() == str(pos_val).strip().lower()]
            trend_df = filtered if not filtered.empty else df
            line_data = generate_preview_data(trend_df, d_col, "count", "count", sort_by_x=True)
            previews_by_type["line"] = line_data
            previews_by_type["area"] = line_data
            previews_by_type["column"] = line_data
            previews_by_type["bar"] = line_data
            previews_by_type["table"] = _generate_table_preview(df, [d_col, status_col])

        else:
            cat = categorical_cols[0] if categorical_cols else valid_fields[0]
            series_group = cat
            y_axis = "count"
            recommended_type = "line"
            alternative_types = ["area", "column", "bar", "table"]
            explanation = f"A Multi-series Line Chart is recommended to compare volume trajectory over '{d_col}' segmented by '{cat}'."

            line_data = generate_preview_data(df, d_col, "count", "count", sort_by_x=True)
            previews_by_type["line"] = line_data
            previews_by_type["area"] = line_data
            previews_by_type["column"] = line_data
            previews_by_type["bar"] = line_data
            previews_by_type["table"] = _generate_table_preview(df, [d_col, cat])

    # -------------------------------------------------------------------------
    # CASE 4: TWO CONTINUOUS NUMERICAL VARIABLES (Correlation & Dispersion)
    # -------------------------------------------------------------------------
    elif len(numeric_cols) >= 2:
        x_num = numeric_cols[0]
        y_num = numeric_cols[1]
        analytical_intent = "correlation"
        recommended_type = "scatter"
        alternative_types = ["histogram", "bar", "table"]
        explanation = (
            f"A Scatter Plot is recommended to inspect correlation, regression patterns, clustering, "
            f"and outlier distribution between '{x_num}' and '{y_num}'."
        )
        x_axis = x_num
        y_axis = y_num
        assumptions.append("Dispersion points rendered from non-null numeric pairs.")

        previews_by_type["scatter"] = _generate_scatter_preview(df, x_num, y_num)
        previews_by_type["histogram"] = _generate_histogram_preview(df, x_num)
        previews_by_type["bar"] = previews_by_type["histogram"]
        previews_by_type["table"] = _generate_table_preview(df, [x_num, y_num])

    # -------------------------------------------------------------------------
    # CASE 5: SINGLE CONTINUOUS NUMERIC VARIABLE (Statistical Distribution)
    # -------------------------------------------------------------------------
    elif len(numeric_cols) == 1 and not categorical_cols:
        num_col = numeric_cols[0]
        analytical_intent = "distribution"
        recommended_type = "histogram"
        alternative_types = ["bar", "column", "table"]
        explanation = (
            f"A Histogram is recommended to analyze the statistical frequency distribution, "
            f"central tendency, and skewness of '{num_col}' across calculated bin intervals."
        )
        x_axis = num_col
        y_axis = "frequency"
        assumptions.append(f"Bins computed dynamically across minimum to maximum values of '{num_col}'.")

        hist_data = _generate_histogram_preview(df, num_col)
        previews_by_type["histogram"] = hist_data
        previews_by_type["bar"] = hist_data
        previews_by_type["column"] = hist_data
        previews_by_type["table"] = _generate_table_preview(df, [num_col])

    # -------------------------------------------------------------------------
    # CASE 6: CATEGORICAL + NUMERIC MEASURE (Categorical Comparison / Pareto / Treemap)
    # -------------------------------------------------------------------------
    elif categorical_cols and numeric_cols:
        cat_col = categorical_cols[0]
        num_col = numeric_cols[0]
        num_lower = num_col.lower()
        cardinality = profile_map[cat_col]["distinct_count"]
        analytical_intent = "comparison"
        x_axis = cat_col
        y_axis = num_col
        is_avg_metric = any(k in num_lower for k in ["rate", "ratio", "pct", "percent", "avg", "mean", "score", "rating", "price", "salary", "income", "age", "tenure"])
        aggregation = "average" if is_avg_metric else "sum"

        bar_data = generate_preview_data(df, cat_col, num_col, aggregation)
        pareto_data = _generate_pareto_preview(df, cat_col, num_col)

        # Detect skewed 80/20 distribution for additive metrics with >= 6 categories
        is_additive = not is_avg_metric
        is_pareto_skewed = (
            is_additive
            and cardinality >= 6
            and len(pareto_data) >= 6
            and pareto_data[min(2, len(pareto_data) - 1)].get("cumulative_pct", 0) >= 65.0
        )

        if cardinality <= 5:
            recommended_type = "column"
            alternative_types = ["bar", "donut", "pie", "treemap", "pareto", "table"]
            explanation = (
                f"A Vertical Column Chart is recommended to compare {aggregation} of '{num_col}' across {cardinality} distinct "
                f"categories in '{cat_col}', providing clear height contrast."
            )
        elif is_pareto_skewed:
            recommended_type = "pareto"
            alternative_types = ["bar", "treemap", "column", "donut", "table"]
            explanation = (
                f"A Pareto (80/20) Chart is recommended because a small set of top '{cat_col}' categories "
                f"drives most of '{num_col}', combining frequency bars with a cumulative percentage curve."
            )
        elif 6 <= cardinality <= 10 and is_additive and all(p["value"] >= 0 for p in bar_data):
            recommended_type = "treemap"
            alternative_types = ["bar", "column", "pareto", "donut", "pie", "table"]
            explanation = (
                f"A Treemap is recommended to visualize how '{num_col}' is distributed across {cardinality} "
                f"'{cat_col}' segments proportionally by block area."
            )
        elif cardinality <= 15:
            recommended_type = "bar"
            alternative_types = ["column", "treemap", "pareto", "donut", "pie", "table"]
            explanation = (
                f"A Horizontal Bar Chart is recommended to compare {aggregation} of '{num_col}' across {cardinality} categories "
                f"in '{cat_col}' without label truncation or crowding."
            )
        else:
            recommended_type = "bar"
            alternative_types = ["column", "treemap", "pareto", "table"]
            explanation = (
                f"A Horizontal Bar Chart ranking the top 15 categories is recommended due to high "
                f"cardinality ({cardinality} values) in '{cat_col}'."
            )
            assumptions.append(f"Displays top categories by '{num_col}' to prevent unreadable crowding.")

        previews_by_type["bar"] = bar_data
        previews_by_type["column"] = bar_data
        previews_by_type["donut"] = bar_data[:6]
        previews_by_type["pie"] = bar_data[:6]
        previews_by_type["treemap"] = _generate_treemap_preview(df, cat_col, num_col, aggregation)
        previews_by_type["pareto"] = pareto_data
        previews_by_type["table"] = _generate_table_preview(df, [cat_col, num_col])

    # -------------------------------------------------------------------------
    # CASE 7: SINGLE CATEGORICAL FIELD (Census / Share Distribution)
    # -------------------------------------------------------------------------
    elif categorical_cols and not numeric_cols and len(categorical_cols) == 1:
        cat_col = categorical_cols[0]
        cardinality = profile_map[cat_col]["distinct_count"]
        analytical_intent = "composition"
        x_axis = cat_col
        y_axis = "count"
        aggregation = "count"

        # Check if pipeline stage
        if profile_map[cat_col]["is_stage"] and cardinality >= 3:
            recommended_type = "funnel"
            alternative_types = ["bar", "column", "donut", "pie", "treemap", "table"]
            explanation = f"A Funnel Chart is recommended to illustrate progressive stage volume and conversion drop-off across '{cat_col}'."
        elif cardinality <= 3:
            recommended_type = "pie"
            alternative_types = ["donut", "column", "bar", "treemap", "table"]
            explanation = (
                f"A Pie Chart is recommended because '{cat_col}' has {cardinality} concise categories, "
                f"making proportional share easy to read immediately."
            )
        elif cardinality <= 5:
            recommended_type = "donut"
            alternative_types = ["pie", "column", "bar", "treemap", "funnel", "table"]
            explanation = (
                f"A Donut Chart is recommended because '{cat_col}' has {cardinality} categories, "
                f"rendering clean proportional volume shares."
            )
        elif cardinality <= 10:
            recommended_type = "treemap"
            alternative_types = ["bar", "column", "pareto", "donut", "table"]
            explanation = (
                f"A Treemap is recommended to visualize record distribution across {cardinality} categories "
                f"in '{cat_col}' proportionally without cramped bars."
            )
        else:
            recommended_type = "bar"
            alternative_types = ["column", "donut", "pie", "treemap", "pareto", "table"]
            explanation = f"A Horizontal Bar Chart is recommended to compare record counts across {cardinality} categories in '{cat_col}'."

        cat_counts = generate_preview_data(df, cat_col, "count", "count")
        previews_by_type["donut"] = cat_counts
        previews_by_type["pie"] = cat_counts
        previews_by_type["treemap"] = _generate_treemap_preview(df, cat_col)
        previews_by_type["column"] = cat_counts
        previews_by_type["bar"] = cat_counts
        previews_by_type["funnel"] = _generate_funnel_preview(df, cat_col)
        previews_by_type["pareto"] = _generate_pareto_preview(df, cat_col)
        previews_by_type["table"] = _generate_table_preview(df, [cat_col])

    # -------------------------------------------------------------------------
    # CASE 8: TWO CATEGORICAL FIELDS (Cross-Tabulation)
    # -------------------------------------------------------------------------
    elif len(categorical_cols) >= 2:
        cat1 = categorical_cols[0]
        cat2 = categorical_cols[1]
        c1_card = profile_map[cat1]["distinct_count"]
        c2_card = profile_map[cat2]["distinct_count"]
        analytical_intent = "cross_tabulation"
        x_axis = cat1
        series_group = cat2
        y_axis = "count"
        aggregation = "count"

        if c1_card > 6 or c2_card > 5:
            recommended_type = "heatmap"
            alternative_types = ["clustered_bar", "clustered_column", "treemap", "stacked_bar", "table"]
            explanation = (
                f"A Matrix Heatmap is recommended because '{cat1}' ({c1_card}) and '{cat2}' ({c2_card}) "
                f"form a dense cross-tabulation grid where intensity shading highlights concentrations cleanly."
            )
        else:
            recommended_type = "clustered_column"
            alternative_types = ["clustered_bar", "stacked_column", "stacked_bar", "donut", "pie", "treemap", "heatmap", "table"]
            explanation = (
                f"A Clustered Column Chart is recommended to compare distribution frequencies across '{cat1}' "
                f"segmented by '{cat2}' side-by-side."
            )

        clustered_data = _generate_clustered_preview(df, cat1, cat2)
        previews_by_type["clustered_column"] = clustered_data
        previews_by_type["clustered_bar"] = clustered_data
        previews_by_type["stacked_column"] = clustered_data
        previews_by_type["stacked_bar"] = clustered_data
        previews_by_type["heatmap"] = _generate_heatmap_preview(df, cat1, cat2)
        previews_by_type["treemap"] = _generate_treemap_preview(df, cat1)
        cat1_counts = generate_preview_data(df, cat1, "count", "count")
        previews_by_type["donut"] = cat1_counts[:6]
        previews_by_type["pie"] = cat1_counts[:6]
        previews_by_type["table"] = _generate_table_preview(df, [cat1, cat2])

    # -------------------------------------------------------------------------
    # FALLBACK
    # -------------------------------------------------------------------------
    else:
        x_axis = valid_fields[0]
        recommended_type = "bar"
        alternative_types = ["column", "donut", "pie", "table"]
        explanation = f"A Bar Chart is recommended to visualize record counts across '{x_axis}'."
        fallback_data = generate_preview_data(df, x_axis, "count", "count")
        previews_by_type["bar"] = fallback_data
        previews_by_type["column"] = fallback_data
        previews_by_type["donut"] = fallback_data[:6]
        previews_by_type["pie"] = fallback_data[:6]
        previews_by_type["table"] = _generate_table_preview(df, valid_fields)

    # Primary preview data points
    primary_preview = previews_by_type.get(recommended_type, [])
    if not primary_preview:
        primary_preview = generate_preview_data(df, x_axis, y_axis, aggregation, series_group)
        previews_by_type[recommended_type] = primary_preview

    all_compatible = [recommended_type] + [t for t in alternative_types if t != recommended_type]

    return {
        "status": "success",
        "recommended_type": recommended_type,
        "alternative_types": alternative_types,
        "all_compatible_types": all_compatible,
        "explanation": explanation,
        "analytical_intent": analytical_intent,
        "field_mappings": {
            "x_axis": x_axis,
            "y_axis": y_axis,
            "series_group": series_group,
            "aggregation": aggregation
        },
        "preview_data": primary_preview,
        "previews_by_type": previews_by_type,
        "assumptions_limitations": assumptions
    }
