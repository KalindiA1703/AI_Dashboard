"""Dashboard Runtime, Cross-Filtering Engine, and Interactive Execution (Final Milestone).

Provides:
1. Authority filter-state model executing multi-dimensional cross-filtering deterministically.
2. Filter-aware KPI recalculation reconciling with filtered source subsets.
3. Filter-aware chart aggregation and segment distribution recalculation.
4. Safe handling of empty filter slices, null values, and incompatible dimensions.
"""

from typing import Dict, Any, List, Optional, Tuple
import datetime
import pandas as pd
import numpy as np

from app.services.formula_engine import execute_kpi_calculation, FormulaExecutionError
from app.services.chart_engine import generate_preview_data

def apply_dashboard_filters(
    df: pd.DataFrame,
    active_filters: List[Dict[str, Any]]
) -> Tuple[pd.DataFrame, List[str]]:
    """Apply list of active dashboard filters deterministically to DataFrame.
    
    Each filter object has:
      column: str
      value: Any (single value or list of values)
      operator: 'equals' | 'in' | 'between' | 'not_equals'
    Returns:
      (filtered_df, applied_summary_messages)
    """
    if not active_filters or df.empty:
        return df.copy(), []

    filtered = df.copy()
    applied_summaries: List[str] = []

    for f in active_filters:
        col = f.get("column")
        if not col or col not in filtered.columns:
            continue

        val = f.get("value")
        op = f.get("operator", "equals")

        if val is None or val == "" or val == "all":
            continue

        # Handle blank / null filter
        if val == "(Blank)" or val == "__null__":
            filtered = filtered[filtered[col].isna()]
            applied_summaries.append(f"{col} is (Blank)")
            continue

        if op == "equals" or (not isinstance(val, (list, tuple)) and op != "between"):
            # Case-insensitive string match if object/string column
            if filtered[col].dtype == object:
                filtered = filtered[filtered[col].astype(str).str.lower() == str(val).lower()]
            else:
                filtered = filtered[filtered[col] == val]
            applied_summaries.append(f"{col} = {val}")

        elif op in ["in", "multi_select"] or isinstance(val, (list, tuple)):
            val_list = [str(v).lower() for v in val]
            if filtered[col].dtype == object:
                filtered = filtered[filtered[col].astype(str).str.lower().isin(val_list)]
            else:
                filtered = filtered[filtered[col].isin(val)]
            applied_summaries.append(f"{col} in [{', '.join(str(v) for v in val)}]")

        elif op == "between" and isinstance(val, (list, tuple)) and len(val) == 2:
            start, end = val
            if start:
                filtered = filtered[filtered[col] >= start]
            if end:
                filtered = filtered[filtered[col] <= end]
            applied_summaries.append(f"{col} between {start} and {end}")

    return filtered, applied_summaries

def execute_dashboard_cross_filter(
    df: pd.DataFrame,
    active_filters: List[Dict[str, Any]],
    kpi_slots: List[Dict[str, Any]],
    chart_slots: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """Execute cross-filtering across all compatible KPI cards and visual charts."""
    filtered_df, filter_summaries = apply_dashboard_filters(df, active_filters)
    total_rows = len(df)
    filtered_rows = len(filtered_df)
    is_empty_slice = filtered_rows == 0

    recalculated_kpis: List[Dict[str, Any]] = []
    for kpi in kpi_slots:
        kpi_copy = dict(kpi)
        formula = kpi.get("chosen_formula", kpi.get("recommended_formula", "count"))
        mappings = kpi.get("field_mappings", {})
        units = kpi.get("units", "count")
        precision = kpi.get("precision", 0)
        approved = kpi.get("approved", True)
        kpi_name = (kpi.get("kpi_name") or "").lower()

        # Sanitize units: if it's a headcount/count metric, it must NEVER be percentage
        is_count_metric = any(w in kpi_name for w in ["employee", "headcount", "count", "active", "total", "women", "men"])
        is_rate_metric = (
            units == "percentage"
            and kpi.get("formula_structure") not in ("roi_percentage", "period_growth")
        ) or (
            any(w in kpi_name for w in ["attrition", "churn", "turnover"]) and units == "percentage"
        )
        if is_count_metric and not is_rate_metric and units == "percentage":
            units = "Employees" if "employee" in kpi_name else "count"
            precision = 0

        formula_spec = {
            "formula": formula,
            "formula_structure": kpi.get("formula_structure"),
            "operand_1": kpi.get("operand_1"),
            "operand_2": kpi.get("operand_2"),
            "multiplier": kpi.get("multiplier", 100.0),
            "field_mappings": mappings,
            "filters": kpi.get("filters", []),
            "units": units,
            "precision": precision
        }

        try:
            # Reconcile rate denominator policy: if denominator is 'total_records', use original df total
            if mappings.get("denominator_type") == "total_records":
                result = execute_kpi_calculation(filtered_df, formula_spec, approved=True)
                if formula == "rate_frequency" and total_rows > 0:
                    raw_val = round((len(filtered_df) / total_rows) * 100, max(1, precision))
                    result["raw_value"] = raw_val
                    result["formatted_display"] = f"{raw_val:.{max(1, precision)}f}%"
                    result["warnings"].append(f"Denominator fixed to total dataset volume ({total_rows} rows).")
            else:
                result = execute_kpi_calculation(filtered_df, formula_spec, approved=True)

            # Safeguard: if a Rate metric resulted in raw count (e.g. 235 leavers formatted as 235.0%),
            # convert to actual percentage against total dataset volume
            if is_rate_metric and result.get("raw_value", 0) > 100 and total_rows > 0:
                raw_count = float(result["raw_value"])
                calculated_rate = round((raw_count / total_rows) * 100, 1)
                result["raw_value"] = calculated_rate
                result["formatted_display"] = f"{calculated_rate:.1f}%"
                result["units"] = "percentage"
                result.setdefault("warnings", []).append(f"Rate normalized against total baseline ({raw_count:.0f} of {total_rows} records = {calculated_rate:.1f}%).")

            kpi_copy["validated_result"] = result
            kpi_copy["status"] = "validated"
        except Exception as e:
            kpi_copy["status"] = "blocked"
            kpi_copy["calculation_error"] = str(e)

        recalculated_kpis.append(kpi_copy)

    # Recalculate Chart Previews
    recalculated_charts: List[Dict[str, Any]] = []
    for chart in chart_slots:
        chart_copy = dict(chart)
        selected_fields = chart.get("selected_fields", [])
        field_mappings = chart.get("field_mappings", {})
        
        if selected_fields:
            x_axis = field_mappings.get("x_axis", selected_fields[0])
            y_axis = field_mappings.get("y_axis", (selected_fields[1] if len(selected_fields) > 1 else "count"))
            agg = field_mappings.get("aggregation", "sum")
            
            if not is_empty_slice:
                preview = generate_preview_data(filtered_df, x_axis, y_axis, agg)
            else:
                preview = []
            chart_copy["preview_data"] = preview

        recalculated_charts.append(chart_copy)

    return {
        "status": "success",
        "total_rows": total_rows,
        "filtered_rows": filtered_rows,
        "filter_percentage": round((filtered_rows / max(1, total_rows)) * 100, 1),
        "is_empty_slice": is_empty_slice,
        "applied_filters": active_filters,
        "filter_summaries": filter_summaries,
        "kpi_slots": recalculated_kpis,
        "chart_slots": recalculated_charts,
        "reconciled_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }
