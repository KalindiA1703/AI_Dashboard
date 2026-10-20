"""Slicers, Filters, and Shared Filter-State Model Engine (Milestone 5).

Discovers appropriate candidate slicer fields from the actual dataset,
validates filter types, and defines a shared filter-state model for cross-component consistency.
"""

from typing import Dict, Any, List
import pandas as pd

def discover_candidate_slicers(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Inspect dataset and return list of candidate fields suitable for dashboard slicers."""
    slicers: List[Dict[str, Any]] = []

    for col in df.columns:
        series = df[col]
        # Ignore high-cardinality unique IDs
        if col.lower().endswith("id") or col.lower() == "id":
            continue

        distinct_vals = series.dropna().unique()
        distinct_count = len(distinct_vals)

        # Dates are prime candidates for date ranges (must not be numeric)
        is_date = pd.api.types.is_datetime64_any_dtype(series) or (
            not pd.api.types.is_numeric_dtype(series)
            and any(k in col.lower() for k in ["date", "time", "day", "year", "month"])
        )
        if is_date:
            valid_dates = pd.to_datetime(series, errors="coerce").dropna()
            if not valid_dates.empty and valid_dates.min().year > 1900:
                slicers.append({
                    "column": col,
                    "display_name": col.replace("_", " ").title(),
                    "field_type": "date",
                    "recommended_control": "date_range",
                    "cardinality": distinct_count,
                    "is_recommended": True,
                    "date_range": {
                        "min": str(valid_dates.min().strftime("%Y-%m-%d")),
                        "max": str(valid_dates.max().strftime("%Y-%m-%d"))
                    },
                    "default_behavior": "All Dates (Full Dataset Timeline)",
                    "applies_globally": True
                })
                continue

        # Categoricals with reasonable cardinality (2 to 40 categories)
        if not pd.api.types.is_numeric_dtype(series) or distinct_count <= 10:
            if 2 <= distinct_count <= 40:
                val_counts = series.value_counts(dropna=False).head(15).to_dict()
                options = [
                    {"value": str(k), "count": int(v), "label": f"{k} ({v})"}
                    for k, v in val_counts.items()
                ]

                # Recommend top dimensions with 2 to 12 categories, excluding attrition/churn
                is_target = any(t in col.lower() for t in ["attrition", "churn", "target", "label"])
                is_recommended = not is_target and (2 <= distinct_count <= 12)

                control = "chips" if distinct_count <= 4 else "multi_select"
                slicers.append({
                    "column": col,
                    "display_name": col.replace("_", " ").title(),
                    "field_type": "categorical",
                    "recommended_control": control,
                    "cardinality": distinct_count,
                    "is_recommended": is_recommended,
                    "options": options,
                    "default_behavior": "Select All (Unfiltered)",
                    "applies_globally": True
                })

    return slicers
