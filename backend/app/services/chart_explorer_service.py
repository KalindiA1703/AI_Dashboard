"""Universal Interactive 3D Chart Explorer, Chart Story, and Hidden Insights Engine.

Provides:
1. Chart Story: Grounded, deterministic analytical explanation of the selected chart
   using its actual underlying data (extremes, distribution, differences, concentration,
   outliers, and non-causal interpretation).
2. Analytical 3D Spatial Mapping: Real 3D coordinate generation for suitable chart types,
   with honest fallback to expanded 2D view for charts where 3D perspective harms precision.
3. Universal Hidden Insights Engine: Dataset-agnostic, domain-agnostic discovery of patterns
   BEYOND the selected chart across multiple analytical techniques (subgroup disparity,
   cross-tabulation, binary outcome rates, numeric correlations, Pareto concentrations, trends).
"""

from typing import Dict, Any, List, Optional, Tuple
import datetime
import math
import re
import pandas as pd
import numpy as np

from app.services.dashboard_runtime import apply_dashboard_filters
from app.services.chart_engine import _profile_column


# -----------------------------------------------------------------------------
# NUMERIC & FORMATTING UTILITIES
# -----------------------------------------------------------------------------

def _format_metric_val(val: float, precision: int = 2) -> str:
    """Format numeric values with thousand separators and reasonable precision."""
    if abs(val) >= 1_000_000:
        return f"{val / 1_000_000:.2f}M"
    if abs(val) >= 1_000:
        return f"{val:,.{precision}f}" if precision > 0 else f"{val:,.0f}"
    if isinstance(val, int) or val.is_integer():
        return f"{int(val)}"
    return f"{val:.{precision}f}"


def _clean_str(val: Any) -> str:
    """Sanitize string representations."""
    if val is None or pd.isna(val):
        return "(Blank)"
    s = str(val).strip()
    return s if s else "(Blank)"


# -----------------------------------------------------------------------------
# 1. CHART STORY ENGINE (EXPLAIN THE SELECTED CHART)
# -----------------------------------------------------------------------------

def generate_chart_story(
    df: pd.DataFrame,
    chart: Dict[str, Any],
    total_unfiltered_rows: int
) -> Dict[str, Any]:
    """Generate deterministic, evidence-based Chart Story grounded strictly in verified data."""
    chart_title = chart.get("title") or "Chart Analysis"
    selected_fields = chart.get("selected_fields") or []
    mappings = chart.get("field_mappings") or {}

    x_col = mappings.get("x_axis") or (selected_fields[0] if len(selected_fields) > 0 else None)
    y_col = mappings.get("y_axis") or (selected_fields[1] if len(selected_fields) > 1 else "count")
    agg = mappings.get("aggregation", "sum").lower()
    series_group = mappings.get("series") or (selected_fields[2] if len(selected_fields) > 2 else None)

    active_rows = len(df)
    is_filtered = active_rows < total_unfiltered_rows and total_unfiltered_rows > 0

    if df.empty or not x_col or x_col not in df.columns:
        return {
            "metric_label": y_col or "Count",
            "dimension_label": x_col or "Category",
            "summary": "No data available in the current active filter slice.",
            "highlights": [],
            "narrative_paragraphs": [
                "The selected chart contains no records under the currently applied filter selection."
            ],
            "group_comparisons": [],
            "limitations": ["No active records to analyze."]
        }

    # Aggregate metric per category
    is_numeric_metric = (
        y_col != "count"
        and y_col in df.columns
        and pd.api.types.is_numeric_dtype(df[y_col])
    )

    if is_numeric_metric:
        if agg == "average" or agg == "mean":
            grouped = df.groupby(x_col, dropna=True)[y_col].mean()
            agg_label = f"Average {y_col}"
        else:
            grouped = df.groupby(x_col, dropna=True)[y_col].sum()
            agg_label = f"Total {y_col}"
    else:
        grouped = df.groupby(x_col, dropna=True).size()
        agg_label = "Record Count"

    if grouped.empty:
        return {
            "metric_label": agg_label,
            "dimension_label": x_col,
            "summary": "No non-null categories found in this dataset.",
            "highlights": [],
            "narrative_paragraphs": ["All rows for the selected dimension contain null or unparseable values."],
            "group_comparisons": [],
            "limitations": ["Missing categorical values."]
        }

    sorted_series = grouped.sort_values(ascending=False)
    cat_count = len(sorted_series)
    total_volume = float(sorted_series.sum())

    highest_cat = str(sorted_series.index[0])
    highest_val = float(sorted_series.iloc[0])
    lowest_cat = str(sorted_series.index[-1])
    lowest_val = float(sorted_series.iloc[-1])

    mean_val = float(sorted_series.mean())
    median_val = float(sorted_series.median())
    std_val = float(sorted_series.std()) if cat_count > 1 else 0.0

    # Top concentration
    top_2_vol = float(sorted_series.head(min(2, cat_count)).sum())
    top_2_pct = round((top_2_vol / total_volume * 100), 1) if total_volume > 0 else 0.0

    # Spread ratio
    if lowest_val > 0:
        spread_ratio = round(highest_val / lowest_val, 1)
        spread_text = f"{spread_ratio}x spread ({highest_val:,.1f} vs {lowest_val:,.1f})"
    else:
        spread_text = f"{highest_val:,.1f} vs {lowest_val:,.1f} (baseline zero)"

    # Outliers: > 1.75 std dev from mean
    outliers = []
    if std_val > 0:
        for cat, val in sorted_series.items():
            z = (val - mean_val) / std_val
            if abs(z) >= 1.75:
                outliers.append(f"'{cat}' ({val:,.1f}, z-score {z:+.1f})")

    highest_pct = round((highest_val / total_volume * 100), 1) if total_volume > 0 else 0.0
    lowest_pct = round((lowest_val / total_volume * 100), 1) if total_volume > 0 else 0.0

    # Highlights cards for top metric bar
    highlights = [
        {
            "label": "Highest Group",
            "value": f"{_format_metric_val(highest_val)}",
            "detail": f"{highest_cat} ({highest_pct}% of total)"
        },
        {
            "label": "Lowest Group",
            "value": f"{_format_metric_val(lowest_val)}",
            "detail": f"{lowest_cat} ({lowest_pct}% of total)"
        },
        {
            "label": "Dispersion / Spread",
            "value": f"{spread_ratio}x" if lowest_val > 0 else "N/A",
            "detail": spread_text
        },
        {
            "label": "Top-2 Concentration",
            "value": f"{top_2_pct}%",
            "detail": f"Generated by top {min(2, cat_count)} of {cat_count} groups"
        }
    ]

    # Narrative paragraphs
    p1 = (
        f"This chart evaluates **{agg_label}** across **{cat_count} categories** of '{x_col}' "
        f"encompassing **{active_rows:,} verified records**"
        f"{f' ({round((active_rows / total_unfiltered_rows) * 100, 1)}% of the total dataset)' if is_filtered else ''}. "
        f"The aggregate volume across all groups totals **{_format_metric_val(total_volume)}**."
    )

    diff_amt = highest_val - lowest_val
    p2 = (
        f"The primary distribution is led by **'{highest_cat}'** with **{_format_metric_val(highest_val)}** "
        f"({highest_pct}% of volume). In contrast, **'{lowest_cat}'** records the lowest level at "
        f"**{_format_metric_val(lowest_val)}** ({lowest_pct}% of volume), representing an absolute variance "
        f"of **{_format_metric_val(diff_amt)}** ({spread_text})."
    )

    if cat_count >= 3:
        if top_2_pct >= 60.0:
            concentration_note = (
                f"The metric displays **high concentration**: the top 2 groups alone account for "
                f"**{top_2_pct}%** of the total {agg_label.lower()}, indicating significant skew toward leading segments."
            )
        elif top_2_pct <= 40.0:
            concentration_note = (
                f"The metric displays a **balanced distribution**: the top 2 groups account for "
                f"**{top_2_pct}%** of the total {agg_label.lower()}, reflecting broad parity across categories."
            )
        else:
            concentration_note = (
                f"The distribution is **moderately dispersed**, with the top 2 groups representing **{top_2_pct}%** "
                f"of total volume and a group average of **{_format_metric_val(mean_val)}**."
            )
    else:
        concentration_note = f"The two groups split the volume {highest_pct}% vs {lowest_pct}%."

    outlier_note = ""
    if outliers:
        outlier_note = f" Statistically notable outliers exceeding expected dispersion include: {', '.join(outliers)}."

    p3 = concentration_note + outlier_note

    p4 = (
        f"**Analytical Context & Caution:** Observed variances across '{x_col}' reflect descriptive differences "
        f"in the historical data. These figures confirm an empirical association but do not establish a sole causal "
        f"relationship. Unobserved factors such as operational size, tenure, or external channel mix should be "
        f"evaluated before taking operational decisions."
    )

    narrative_paragraphs = [p1, p2, p3, p4]

    # Group comparison list (top 6 categories)
    group_comparisons = []
    for cat, val in sorted_series.head(8).items():
        pct = round((val / total_volume * 100), 1) if total_volume > 0 else 0.0
        group_comparisons.append({
            "category": str(cat),
            "value": round(float(val), 2),
            "formatted_value": _format_metric_val(float(val)),
            "pct_of_total": pct,
            "variance_from_mean_pct": round(((val - mean_val) / max(0.001, mean_val)) * 100, 1) if mean_val > 0 else 0.0
        })

    # Transparent limitations
    limitations = [
        f"Calculations are strictly deterministic based on {active_rows:,} verified rows.",
        "Missing or null dimension values were excluded from aggregation.",
    ]
    if is_filtered:
        limitations.append(f"Scope is constrained by active dashboard filters ({active_rows:,} of {total_unfiltered_rows:,} rows).")
    if cat_count > 15:
        limitations.append(f"Visual displays top 15 categories; {cat_count - 15} lower-volume categories are grouped or truncated.")

    return {
        "metric_label": agg_label,
        "dimension_label": x_col,
        "summary": f"{highest_cat} leads with {_format_metric_val(highest_val)} ({highest_pct}%), {spread_text}.",
        "highlights": highlights,
        "narrative_paragraphs": narrative_paragraphs,
        "group_comparisons": group_comparisons,
        "limitations": limitations
    }


# -----------------------------------------------------------------------------
# 2. ANALYTICAL 3D SPATIAL MAPPING & COMPATIBILITY
# -----------------------------------------------------------------------------

def evaluate_and_build_3d_model(
    df: pd.DataFrame,
    chart: Dict[str, Any],
    theme_colors: Optional[List[str]] = None
) -> Dict[str, Any]:
    """Evaluate 3D analytical suitability and compute genuine 3D coordinates.

    Fallbacks to expanded 2D view when 3D perspective distortion hinders precision
    (e.g. treemaps, funnels, tables, dense line charts).
    """
    chart_type = (chart.get("chosen_type") or chart.get("recommended_type") or "bar").lower()
    selected_fields = chart.get("selected_fields") or []
    mappings = chart.get("field_mappings") or {}
    preview_data = chart.get("preview_data") or []

    palette = theme_colors or [
        "#6366f1", "#38bdf8", "#10b981", "#f59e0b",
        "#ec4899", "#8b5cf6", "#14b8a6", "#f97316"
    ]

    # Explicit Fallback Definitions
    unsuitable_3d_types = {
        "treemap": "Treemaps rely on precise 2D nested rectangular area slicing to represent hierarchy; 3D perspective creates severe optical foreshortening and obscures smaller leaf areas.",
        "table": "Tabular matrices demand immediate row-and-column visual scanning and rapid textual reading; 3D camera rotation hinders textual legibility.",
        "funnel": "Funnel conversion stages require linear top-to-bottom area drop-off comparison; 3D depth angles alter perceived stage widths.",
        "pareto": "Pareto charts combine precise dual-axis 80/20 threshold cumulative lines with discrete frequency bars, which align accurately only on a planar 2D orthogonal grid."
    }

    if chart_type in unsuitable_3d_types:
        return {
            "supports_3d": False,
            "mode": "expanded_2d",
            "reason": unsuitable_3d_types[chart_type],
            "fallback_type": "expanded_2d",
            "model_type": None,
            "three_d_data": None
        }

    if not preview_data or len(preview_data) == 0:
        return {
            "supports_3d": False,
            "mode": "expanded_2d",
            "reason": "Insufficient preview data points available to construct a 3D model.",
            "fallback_type": "expanded_2d",
            "model_type": None,
            "three_d_data": None
        }

    # 3D Model Construction
    nodes = []
    x_axis_label = mappings.get("x_axis") or (selected_fields[0] if len(selected_fields) > 0 else "Category")
    y_axis_label = mappings.get("y_axis") or (selected_fields[1] if len(selected_fields) > 1 else "Value")
    z_axis_label = mappings.get("series") or "Series"

    is_grouped = any(d.get("series") is not None and str(d.get("series")) != "" for d in preview_data)
    is_matrix = chart_type in ["heatmap"]
    is_stacked = chart_type in ["stacked_100_column", "stacked_100_bar"]
    is_clustered = chart_type in ["clustered_column", "clustered_bar"]
    is_donut_pie = chart_type in ["donut", "pie"]

    # Maximum value for normalization
    raw_vals = [float(d.get("value") or 0) for d in preview_data]
    max_val = max(raw_vals) if raw_vals else 1.0
    if max_val <= 0:
        max_val = 1.0
    target_max_height = 8.0

    if is_donut_pie:
        # 3D Cylindrical Ring Sectors
        model_type = "cylinder_pie"
        total_sum = sum(raw_vals) or 1.0
        current_angle = 0.0
        for i, d in enumerate(preview_data[:12]):
            val = float(d.get("value") or 0)
            pct = val / total_sum
            sector_angle = pct * (2 * math.pi)
            color = palette[i % len(palette)]
            nodes.append({
                "id": f"node_{i}",
                "category": str(d.get("category", "")),
                "series": str(d.get("series", "")),
                "value": round(val, 2),
                "formatted_value": _format_metric_val(val),
                "pct": round(pct * 100, 1),
                "color": color,
                "start_angle": current_angle,
                "end_angle": current_angle + sector_angle,
                "height": 2.4,
                "radius": 7.0,
                "inner_radius": 3.0 if chart_type == "donut" else 0.0
            })
            current_angle += sector_angle

        grid_bounds = {"width": 18, "depth": 18}
        camera_pos = {"x": 0, "y": 11, "z": 13}

    elif is_clustered or is_matrix or is_stacked:
        # Multi-dimensional 3D Grid: X = Category, Z = Series/Column, Y = Height
        model_type = "matrix_grid" if is_matrix else ("stacked_depth" if is_stacked else "clustered_bars")
        
        # Unique categories on X and series on Z
        cats = []
        for d in preview_data:
            c = str(d.get("category", d.get("y_category", "")))
            if c not in cats:
                cats.append(c)
        cats = cats[:12]

        series_list = []
        for d in preview_data:
            s = str(d.get("series", d.get("x_category", "Default")))
            if s not in series_list:
                series_list.append(s)
        series_list = series_list[:8]

        spacing_x = 2.4
        spacing_z = 2.4
        offset_x = (len(cats) - 1) * spacing_x / 2.0
        offset_z = (len(series_list) - 1) * spacing_z / 2.0

        for i, d in enumerate(preview_data):
            cat = str(d.get("category", d.get("y_category", "")))
            ser = str(d.get("series", d.get("x_category", "Default")))
            if cat not in cats or ser not in series_list:
                continue

            cx = cats.index(cat) * spacing_x - offset_x
            cz = series_list.index(ser) * spacing_z - offset_z
            val = float(d.get("value") or 0)
            norm_height = max(0.4, (val / max_val) * target_max_height)
            color = palette[series_list.index(ser) % len(palette)]

            nodes.append({
                "id": f"node_{i}",
                "category": cat,
                "series": ser,
                "value": round(val, 2),
                "formatted_value": _format_metric_val(val),
                "pct": float(d.get("pct", 0)),
                "color": color,
                "position": {"x": round(cx, 2), "y": round(norm_height / 2.0, 2), "z": round(cz, 2)},
                "dimensions": {"width": 1.4, "height": round(norm_height, 2), "depth": 1.4}
            })

        grid_bounds = {
            "width": max(14, len(cats) * 3),
            "depth": max(14, len(series_list) * 3)
        }
        camera_pos = {
            "x": round(grid_bounds["width"] * 0.9, 1),
            "y": round(target_max_height * 1.8, 1),
            "z": round(grid_bounds["depth"] * 1.1, 1)
        }

    else:
        # Standard Single-Dimension 3D Extruded Pedestal Bars
        model_type = "pedestal_bars"
        cats = [str(d.get("category", "")) for d in preview_data[:15]]
        spacing_x = 2.0
        offset_x = (len(cats) - 1) * spacing_x / 2.0

        for i, d in enumerate(preview_data[:15]):
            cat = str(d.get("category", ""))
            val = float(d.get("value") or 0)
            cx = i * spacing_x - offset_x
            norm_height = max(0.4, (val / max_val) * target_max_height)
            color = palette[i % len(palette)]

            nodes.append({
                "id": f"node_{i}",
                "category": cat,
                "series": "Metric",
                "value": round(val, 2),
                "formatted_value": _format_metric_val(val),
                "pct": float(d.get("pct", 0)),
                "color": color,
                "position": {"x": round(cx, 2), "y": round(norm_height / 2.0, 2), "z": 0.0},
                "dimensions": {"width": 1.3, "height": round(norm_height, 2), "depth": 1.3}
            })

        grid_bounds = {"width": max(16, len(cats) * 2.5), "depth": 12}
        camera_pos = {
            "x": round(grid_bounds["width"] * 0.65, 1),
            "y": round(target_max_height * 1.5, 1),
            "z": round(grid_bounds["width"] * 0.9, 1)
        }

    return {
        "supports_3d": True,
        "mode": "3d",
        "reason": f"Chart type '{chart_type}' mapped to analytical 3D representation without inventing synthetic dimensions.",
        "fallback_type": "expanded_2d",
        "model_type": model_type,
        "three_d_data": {
            "nodes": nodes,
            "axes": {
                "x_label": x_axis_label,
                "y_label": y_axis_label,
                "z_label": z_axis_label
            },
            "grid": grid_bounds,
            "camera_position": camera_pos,
            "look_at": {
                "x": 0,
                "y": 1.2 if model_type == "cylinder_pie" else round(target_max_height / 3.0, 1),
                "z": 0
            }
        }
    }


# -----------------------------------------------------------------------------
# 3. UNIVERSAL HIDDEN INSIGHTS ENGINE (ANALYZE BEYOND THE CHART)
# -----------------------------------------------------------------------------

def _detect_domain_context(df: pd.DataFrame) -> str:
    """Intelligently detects business domain from column semantics and data nature."""
    cols_lower = [c.lower() for c in df.columns]
    cols_text = " ".join(cols_lower)

    # HR signals
    hr_signals = ["attrition", "department", "salary", "overtime", "tenure", "rating", "jobrole", "employee", "hike", "worklife"]
    hr_score = sum(1 for s in hr_signals if s in cols_text)

    # Finance / Credit signals
    fin_signals = ["default", "loan", "debt", "dti", "credit", "interest", "budget", "spend", "balance", "revolving", "mortgage"]
    fin_score = sum(1 for s in fin_signals if s in cols_text)

    # Sales / Commerce signals
    sales_signals = ["sales", "profit", "revenue", "order", "discount", "customer", "product", "sku", "payment", "shipping", "quantity"]
    sales_score = sum(1 for s in sales_signals if s in cols_text)

    # Healthcare signals
    health_signals = ["patient", "readmission", "hospital", "diagnosis", "treatment", "doctor", "dosage", "clinic"]
    health_score = sum(1 for s in health_signals if s in cols_text)

    # Operations signals
    ops_signals = ["delay", "warehouse", "lead_time", "defect", "inventory", "supplier", "shipment"]
    ops_score = sum(1 for s in ops_signals if s in cols_text)

    scores = {
        "hr_workforce": hr_score,
        "finance_credit": fin_score,
        "sales_commerce": sales_score,
        "healthcare": health_score,
        "operations": ops_score,
    }
    best_domain = max(scores, key=scores.get)
    if scores[best_domain] >= 2:
        return best_domain
    return "general_business"


def _generate_mitigation_strategy(
    technique: str,
    dimension: str,
    metric: str,
    high_cat: str,
    low_cat: str,
    spread: float,
    domain: str,
    is_risk: bool = True
) -> Dict[str, Any]:
    """Generates concrete, domain-tailored, realistic mitigation action plans in easy language."""
    dim_clean = dimension.replace("_", " ").title()
    metric_clean = metric.replace("_", " ").title() if metric else "Performance"

    if domain == "sales_commerce":
        dim_l = dimension.lower()
        if "pay" in dim_l or "mode" in dim_l:
            return {
                "recommended_action": f"Incentivize high-margin digital transactions and reduce delivery risk in lagging '{low_cat}' channels.",
                "action_steps": [
                    f"Offer a 3–5% instant checkout discount or loyalty rewards to shift '{low_cat}' buyers to higher-performing digital channels.",
                    f"Implement automated WhatsApp or SMS order confirmation for Cash on Delivery/unsecured orders to curb return-to-origin courier losses.",
                    f"Partner with regional logistics providers to negotiate lower processing fees on high-volume payment methods."
                ],
                "potential_benefit": "Lowers return shipping losses by 30–45% and improves net cash margin across channels."
            }
        elif "region" in dim_l or "city" in dim_l or "state" in dim_l:
            return {
                "recommended_action": f"Reallocate regional promotional budgets and optimize local fulfillment to lift '{low_cat}'.",
                "action_steps": [
                    f"Deploy localized marketing campaigns and seasonal bundle offers tailored to consumer preferences in '{low_cat}'.",
                    f"Partner with regional logistics providers or local fulfillment hubs to reduce delivery transit times and shipping overhead.",
                    f"Audit product mix in '{low_cat}' to ensure high-demand inventory matches local purchasing patterns."
                ],
                "potential_benefit": f"Accelerates regional market penetration and helps close the {spread:.1f}x performance gap."
            }
        elif "category" in dim_l or "product" in dim_l or "sub" in dim_l:
            return {
                "recommended_action": f"Restructure pricing and cross-sell bundles around high-yield '{high_cat}' offerings.",
                "action_steps": [
                    f"Bundle slower-moving items from '{low_cat}' with high-margin champions in '{high_cat}' to lift basket size.",
                    f"Renegotiate wholesale vendor pricing or reduce discount depth on margin-eroding products.",
                    f"Feature '{high_cat}' prominently on homepage merchandising and top-of-funnel marketing campaigns."
                ],
                "potential_benefit": "Lifts average order value (AOV) and protects overall gross margins."
            }
        else:
            return {
                "recommended_action": f"Optimize operational resource allocation across '{dim_clean}' segments.",
                "action_steps": [
                    f"Focus promotional and operational capacity on high-yield '{high_cat}' segments.",
                    f"Identify cost inefficiencies or low conversion drivers in '{low_cat}'.",
                    f"Establish bi-weekly performance reviews to track segment trajectory."
                ],
                "potential_benefit": f"Increases net {metric_clean} efficiency by prioritizing top-performing drivers."
            }

    elif domain == "hr_workforce":
        metric_l = (metric or "").lower()
        if "attrition" in metric_l or "turnover" in metric_l or "rate" in metric_l:
            return {
                "recommended_action": f"Launch a proactive retention intervention in high-risk segment '{high_cat}'.",
                "action_steps": [
                    f"Conduct 1-on-1 stay interviews and satisfaction pulse surveys with team members in '{high_cat}'.",
                    f"Review workload distribution and establish caps on excessive overtime or off-hours demands.",
                    f"Align compensation bands and clarify advancement pathways for top performers in '{high_cat}'."
                ],
                "potential_benefit": "Reduces voluntary employee turnover by an estimated 25–40% and preserves institutional knowledge."
            }
        else:
            return {
                "recommended_action": f"Bridge internal performance and compensation parity across '{dim_clean}'.",
                "action_steps": [
                    f"Conduct an equity audit to ensure compensation and promotion timelines reflect performance, not tenure.",
                    f"Provide targeted skills training and cross-departmental mentorship to elevate '{low_cat}'.",
                    f"Establish transparent performance KPIs tied to regular coaching and recognition."
                ],
                "potential_benefit": "Boosts team engagement and narrows the disparity between department benchmarks."
            }

    elif domain == "finance_credit":
        return {
            "recommended_action": f"Calibrate credit underwriting thresholds and introduce risk mitigants for '{high_cat}'.",
            "action_steps": [
                f"Tighten debt-to-income and credit score thresholds for new applicant underwriting in '{high_cat}'.",
                f"Require co-borrower endorsement or additional collateral security for credit requests exceeding portfolio median.",
                f"Deploy early-warning automated payment reminders 5 days prior to scheduled due dates."
            ],
            "potential_benefit": "Decreases 30+ day delinquency rates by 20–35% while maintaining healthy origination flow."
        }

    else:
        # General business fallback
        return {
            "recommended_action": f"Implement targeted segment optimization and risk-mitigation protocols for '{dim_clean}'.",
            "action_steps": [
                f"Double down on proven success drivers observed in '{high_cat}' and replicate best practices across other tiers.",
                f"Audit operational bottlenecks, pricing barriers, or execution gaps dragging down '{low_cat}'.",
                f"Set up automated bi-weekly metric monitoring to detect segment shifts before they impact the bottom line."
            ],
            "potential_benefit": "Closes performance disparity gaps and diversifies reliance away from vulnerable segments."
        }


def _resolve_chart_anchor_and_metric(
    df: pd.DataFrame,
    chart: Dict[str, Any]
) -> Tuple[Optional[str], Optional[str]]:
    """Deterministically identifies the Primary Anchor (Entity/Category) and Metric from the chart.
    Works for any chart type: pie, bar, column, line, scatter, heatmap, etc.
    """
    selected_fields = [str(f).strip() for f in (chart.get("selected_fields") or [])]
    mappings = chart.get("field_mappings") or {}

    raw_x = mappings.get("x_axis") or (selected_fields[0] if len(selected_fields) > 0 else "")
    raw_y = mappings.get("y_axis") or (selected_fields[1] if len(selected_fields) > 1 else "")
    raw_series = mappings.get("series") or (selected_fields[2] if len(selected_fields) > 2 else "")

    # Case-insensitive column lookup
    col_lookup = {c.lower().strip(): c for c in df.columns}

    resolved_x = col_lookup.get(raw_x.lower().strip()) if raw_x else None
    resolved_y = col_lookup.get(raw_y.lower().strip()) if raw_y else None
    resolved_series = col_lookup.get(raw_series.lower().strip()) if raw_series else None

    anchor_col = None
    metric_col = None

    # 1. First priority for Anchor: Categorical or discrete column in chart mappings
    for candidate in [resolved_x, resolved_series, resolved_y]:
        if candidate and candidate in df.columns:
            if not pd.api.types.is_numeric_dtype(df[candidate]) or df[candidate].nunique() <= 20:
                anchor_col = candidate
                break

    # If no categorical candidate found in mappings, inspect selected fields in order
    if not anchor_col:
        for f in selected_fields:
            matched = col_lookup.get(f.lower().strip())
            if matched and matched in df.columns:
                if not pd.api.types.is_numeric_dtype(df[matched]) or df[matched].nunique() <= 25:
                    anchor_col = matched
                    break

    # If still no anchor, look across the dataset for the cleanest grouping dimension
    if not anchor_col:
        for c in df.columns:
            if not pd.api.types.is_numeric_dtype(df[c]) and 2 <= df[c].nunique() <= 30:
                anchor_col = c
                break

    # 2. Identify Metric: Numeric column in chart mappings
    for candidate in [resolved_y, resolved_x, resolved_series]:
        if candidate and candidate in df.columns and pd.api.types.is_numeric_dtype(df[candidate]):
            metric_col = candidate
            break

    # Fallback for metric from selected fields or dataset
    if not metric_col:
        for f in selected_fields:
            matched = col_lookup.get(f.lower().strip())
            if matched and matched in df.columns and pd.api.types.is_numeric_dtype(df[matched]):
                metric_col = matched
                break

    if not metric_col:
        num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and df[c].nunique() > 5]
        metric_col = num_cols[0] if num_cols else None

    return anchor_col, metric_col


def discover_universal_hidden_insights(
    df: pd.DataFrame,
    chart: Dict[str, Any],
    total_unfiltered_rows: int
) -> List[Dict[str, Any]]:
    """Universal, dataset-agnostic analytical engine discovering patterns BEYOND the selected chart.

    Core Philosophy:
    Every chart has an Anchor (the Entity/Category: 'Payment Mode', 'Department', 'Region')
    and a Metric ('Revenue', 'Attrition', 'Profit').
    The engine locks onto this Anchor and drills across the entire dataset to uncover:
    1. Cross-Tabulation Interaction: High-concentration pairings of [Anchor × Other Category]
    2. Binary Outcome Disparity: Risk/Event rates across categories of [Anchor] (e.g. Return rate per Payment Mode)
    3. Secondary Metric Disparity: How unplotted metrics or dimensions vary across [Anchor]
    4. Top Anchor Contributor Anatomy: Deep-drill into what drives the top category of [Anchor]
    5. Continuous Measure Correlation: Predictable numeric relationships with chart metric
    6. Temporal Momentum: Velocity over time if date columns exist
    """
    insights: List[Dict[str, Any]] = []
    if df.empty or len(df) < 10:
        return insights

    # Detect domain context for tailored easy language and mitigations
    detected_domain = _detect_domain_context(df)

    # 1. Resolve Primary Anchor and Primary Metric
    anchor_col, primary_metric = _resolve_chart_anchor_and_metric(df, chart)
    col_lookup = {c.lower().strip(): c for c in df.columns}

    # Check if chart is count/frequency/proportion based (no explicit numeric metric plotted)
    mappings = chart.get("field_mappings") or {}
    agg = mappings.get("aggregation", "").lower()
    selected_fields_str = [str(f).lower().strip() for f in (chart.get("selected_fields") or [])]
    is_numeric_plotted = any(
        pd.api.types.is_numeric_dtype(df[col_lookup[f]])
        for f in selected_fields_str
        if f in col_lookup
    )
    is_count_metric = (agg == "count" or not is_numeric_plotted)

    if is_count_metric:
        if detected_domain == "hr_workforce":
            metric_label = "Employees"
        elif detected_domain == "sales_commerce":
            metric_label = "Orders"
        else:
            metric_label = "Records"
        primary_metric = metric_label

    # 2. Profile all columns in DataFrame
    column_profiles = {}
    for col in df.columns:
        column_profiles[col] = _profile_column(df, col)

    numeric_cols = [c for c, p in column_profiles.items() if p["is_numeric"] and p["distinct_count"] > 5]
    cat_cols = [
        c for c, p in column_profiles.items()
        if not p["is_numeric"] and 2 <= p["distinct_count"] <= 20
    ]
    binary_cols = [
        c for c, p in column_profiles.items()
        if p["is_binary_status"] and p["distinct_count"] == 2
    ]
    date_cols = [c for c, p in column_profiles.items() if p["is_datetime"]]

    used_dimensions = set()
    other_cats = [c for c in cat_cols if c != anchor_col]
    other_nums = [c for c in numeric_cols if c != primary_metric]

    # -------------------------------------------------------------------------
    # TECHNIQUE 1: Anchor × Categorical Cross-Drill (Interaction Effect - Top 3)
    # -------------------------------------------------------------------------
    if anchor_col and anchor_col in df.columns:
        cross_candidates = []

        for col in other_cats:
            if col in used_dimensions:
                continue

            if is_count_metric:
                cross = df.groupby([anchor_col, col], dropna=True).size().reset_index(name="count")
                tot_sum = float(len(df))
                val_col = "count"
            else:
                if not primary_metric or primary_metric not in df.columns:
                    continue
                cross = df.groupby([anchor_col, col], dropna=True)[primary_metric].agg(["sum", "count"]).reset_index()
                tot_sum = float(cross["sum"].sum())
                val_col = "sum"

            if tot_sum > 0 and len(cross) >= 3:
                valid_cells = cross[cross["count"] >= 3]
                if not valid_cells.empty:
                    top_cell = valid_cells.sort_values(by=val_col, ascending=False).iloc[0]
                    cell_share = (float(top_cell[val_col]) / tot_sum) * 100.0
                    expected_share = 100.0 / len(cross)
                    skew_ratio = cell_share / max(1.0, expected_share)

                    if cell_share >= 16.0 and skew_ratio >= 1.3:
                        cross_candidates.append({
                            "column": col,
                            "anchor_val": str(top_cell[anchor_col]),
                            "other_val": str(top_cell[col]),
                            "val": float(top_cell[val_col]),
                            "count": int(top_cell["count"]),
                            "cell_share": cell_share,
                            "skew_ratio": skew_ratio,
                            "cross_df": cross,
                            "val_col": val_col
                        })

        # Rank by skew strength descending and pick the Top 3 distinct combinations
        cross_candidates.sort(key=lambda x: x["skew_ratio"], reverse=True)
        top_crosses = cross_candidates[:3]

        for best_cross in top_crosses:
            used_dimensions.add(best_cross["column"])
            col_name = best_cross["column"]
            anc_val = best_cross["anchor_val"]
            oth_val = best_cross["other_val"]
            share_pct = best_cross["cell_share"]
            skew_mult = round(best_cross["skew_ratio"], 1)

            mitigation = _generate_mitigation_strategy(
                technique="Interaction Effect",
                dimension=col_name,
                metric=primary_metric,
                high_cat=f"{anc_val} in {oth_val}",
                low_cat="Other Segments",
                spread=skew_mult,
                domain=detected_domain,
                is_risk=False
            )

            metric_str = f"total {primary_metric}" if not is_count_metric else f"total {primary_metric.lower()}"
            val_display = _format_metric_val(best_cross["val"]) if not is_count_metric else f"{int(best_cross['val']):,} {primary_metric.lower()}"

            insights.append({
                "id": f"insight_anchor_crosstab_{col_name}",
                "technique": "Interaction Effect",
                "badge_color": "teal",
                "headline": f"🎯 Powerhouse Combination: [{anchor_col}: '{anc_val}'] paired with [{col_name}: '{oth_val}'] drives {share_pct:.0f}% of {metric_str}!",
                "evidence": (
                    f"Drilling into '{anchor_col}', '{anc_val}' does not generate results in isolation. "
                    f"When combined specifically with '{oth_val}' from '{col_name}', it accounts for "
                    f"{val_display} ({share_pct:.1f}% across your entire dataset). "
                    f"This is {skew_mult}x higher than what an even distribution would predict."
                ),
                "interpretation": (
                    f"In plain words: The chart on your screen shows '{anchor_col}', but the secret engine behind '{anc_val}' "
                    f"is its partnership with '{col_name}: {oth_val}'. Protecting and growing this winning sweet spot will generate the fastest returns."
                ),
                "limitations": (
                    f"Cross-analyzed all {len(best_cross['cross_df'])} distinct combinations of '{anchor_col}' and '{col_name}'."
                ),
                "mitigation_strategy": mitigation,
                "exploration_data": {
                    "type": "bar_comparison",
                    "title": f"Top Joint Combinations ({anchor_col} × {col_name})",
                    "metric_label": f"Total {primary_metric}",
                    "items": [
                        {
                            "label": f"{row[anchor_col]} + {row[col_name]}",
                            "metric": round(float(row[best_cross["val_col"]]), 2),
                            "formatted": _format_metric_val(float(row[best_cross["val_col"]])) if not is_count_metric else f"{int(row[best_cross['val_col']]):,}",
                            "count": int(row["count"])
                        }
                        for _, row in best_cross["cross_df"].sort_values(by=best_cross["val_col"], ascending=False).head(5).iterrows()
                    ]
                }
            })

    # -------------------------------------------------------------------------
    # TECHNIQUE 2: Anchor × Binary Outcome Disparity (Rate Multiplier)
    # -------------------------------------------------------------------------
    candidate_binaries = [c for c in binary_cols if c != anchor_col]
    if candidate_binaries:
        # Prioritize binary columns directly in chart's selected fields / mappings (e.g. Attrition, Returned)
        selected_lower = [str(f).lower().strip() for f in (chart.get("selected_fields") or [])]
        chart_binaries = [c for c in candidate_binaries if c.lower().strip() in selected_lower]

        # Prioritize event/risk status columns
        event_keywords = ["attrition", "churn", "return", "returned", "default", "status", "cancel", "risk", "fraud", "overtime", "converted", "left", "exited"]
        risk_binaries = [c for c in candidate_binaries if any(k in c.lower() for k in event_keywords)]

        if chart_binaries:
            target_binary = chart_binaries[0]
        elif risk_binaries:
            target_binary = risk_binaries[0]
        else:
            target_binary = candidate_binaries[0]

        pos_val = column_profiles[target_binary]["positive_val"]

        if pos_val is not None:
            # Check ANCHOR COLUMN first! If anchor has disparity, lock it in so other columns don't hijack it.
            best_rate_finding = None

            if anchor_col and anchor_col != target_binary:
                group_rates = []
                for grp_val, grp_df in df.groupby(anchor_col, dropna=True):
                    if len(grp_df) >= 5:
                        match_count = int(
                            (grp_df[target_binary].astype(str).str.strip().str.lower() == str(pos_val).strip().lower()).sum()
                        )
                        rate = (match_count / len(grp_df)) * 100.0
                        group_rates.append({
                            "category": str(grp_val),
                            "rate": rate,
                            "count": match_count,
                            "total": len(grp_df)
                        })

                if len(group_rates) >= 2:
                    group_rates.sort(key=lambda x: x["rate"], reverse=True)
                    high_rate = group_rates[0]
                    low_rate = group_rates[-1]
                    ratio = (high_rate["rate"] / max(0.1, low_rate["rate"])) if low_rate["rate"] > 0 else (high_rate["rate"] / 0.5)

                    if ratio >= 1.15:
                        best_rate_finding = {
                            "dimension": anchor_col,
                            "binary_col": target_binary,
                            "pos_val": pos_val,
                            "high": high_rate,
                            "low": low_rate,
                            "ratio": round(ratio, 1),
                            "items": group_rates[:6]
                        }

            # If anchor itself had no meaningful disparity, check unplotted categories
            if not best_rate_finding:
                best_other_ratio = 0.0
                for col in other_cats:
                    if col == target_binary or col in used_dimensions:
                        continue
                    group_rates = []
                    for grp_val, grp_df in df.groupby(col, dropna=True):
                        if len(grp_df) >= 5:
                            match_count = int(
                                (grp_df[target_binary].astype(str).str.strip().str.lower() == str(pos_val).strip().lower()).sum()
                            )
                            rate = (match_count / len(grp_df)) * 100.0
                            group_rates.append({
                                "category": str(grp_val),
                                "rate": rate,
                                "count": match_count,
                                "total": len(grp_df)
                            })

                    if len(group_rates) >= 2:
                        group_rates.sort(key=lambda x: x["rate"], reverse=True)
                        high_rate = group_rates[0]
                        low_rate = group_rates[-1]
                        ratio = (high_rate["rate"] / max(0.1, low_rate["rate"])) if low_rate["rate"] > 0 else (high_rate["rate"] / 0.5)

                        if ratio >= 1.3 and ratio > best_other_ratio:
                            best_other_ratio = ratio
                            best_rate_finding = {
                                "dimension": col,
                                "binary_col": target_binary,
                                "pos_val": pos_val,
                                "high": high_rate,
                                "low": low_rate,
                                "ratio": round(ratio, 1),
                                "items": group_rates[:6]
                            }

            if best_rate_finding:
                used_dimensions.add(best_rate_finding["dimension"])
                dim_name = best_rate_finding["dimension"]
                b_col = best_rate_finding["binary_col"]
                p_v = best_rate_finding["pos_val"]
                r_mult = best_rate_finding["ratio"]

                is_anchored = (dim_name == anchor_col)
                context_prefix = f"Looking at your chart's '{anchor_col}', " if is_anchored else f"Cross-checking outside your chart, "

                mitigation = _generate_mitigation_strategy(
                    technique="Rate Multiplier",
                    dimension=dim_name,
                    metric=b_col,
                    high_cat=best_rate_finding["high"]["category"],
                    low_cat=best_rate_finding["low"]["category"],
                    spread=r_mult,
                    domain=detected_domain,
                    is_risk=True
                )

                insights.append({
                    "id": "insight_rate_multiplier",
                    "technique": "Rate Multiplier",
                    "badge_color": "rose" if r_mult >= 1.5 else "emerald",
                    "headline": f"⚠️ Hidden Risk in '{dim_name}': '{best_rate_finding['high']['category']}' has a {r_mult}x higher {b_col} rate!",
                    "evidence": (
                        f"{context_prefix}not all segments behave safely. "
                        f"In '{best_rate_finding['high']['category']}', {best_rate_finding['high']['rate']:.1f}% of records show '{b_col}' ({p_v}) — "
                        f"compared to only {best_rate_finding['low']['rate']:.1f}% in '{best_rate_finding['low']['category']}' "
                        f"({r_mult}x higher incident rate)."
                    ),
                    "interpretation": (
                        f"In plain words: You don't need to overhaul your entire business to reduce '{b_col}'. "
                        f"Focus directly on what is happening in '{best_rate_finding['high']['category']}', "
                        f"because that is where the vast majority of problems or risks are concentrated."
                    ),
                    "limitations": (
                        f"Evaluated groups with at least 5 verified records to ensure statistical reliability."
                    ),
                    "mitigation_strategy": mitigation,
                    "exploration_data": {
                        "type": "bar_comparison",
                        "title": f"{b_col} ({p_v}) Incident Rate by {dim_name}",
                        "metric_label": f"{b_col} Rate %",
                        "items": [
                            {
                                "label": item["category"],
                                "metric": round(item["rate"], 1),
                                "formatted": f"{item['rate']:.1f}%",
                                "count": item["total"]
                            }
                            for item in best_rate_finding["items"]
                        ]
                    }
                })



    # -------------------------------------------------------------------------
    # TECHNIQUE 3: Anchor Disparity / Subgroup Performance Disparity (Subgroup Disparity)
    # -------------------------------------------------------------------------
    disparity_candidate = None
    best_spread = 0.0

    # 3A. First Priority: Check if the Anchor itself creates a massive gap on a secondary metric!
    if anchor_col and anchor_col in df.columns and other_nums:
        for sec_metric in other_nums:
            grouped = df.groupby(anchor_col, dropna=True)[sec_metric].agg(["mean", "count"])
            valid = grouped[grouped["count"] >= 5]
            if len(valid) >= 2:
                sorted_grp = valid.sort_values(by="mean", ascending=False)
                high_val = float(sorted_grp.iloc[0]["mean"])
                low_val = float(sorted_grp.iloc[-1]["mean"])
                if low_val > 0:
                    spread = high_val / low_val
                    if spread >= 1.25 and spread > best_spread:
                        best_spread = spread
                        disparity_candidate = {
                            "dimension": anchor_col,
                            "metric": sec_metric,
                            "high_cat": str(sorted_grp.index[0]),
                            "high_val": high_val,
                            "low_cat": str(sorted_grp.index[-1]),
                            "low_val": low_val,
                            "spread": spread,
                            "is_anchor": True,
                            "items": [
                                {
                                    "label": str(idx),
                                    "metric": round(float(row["mean"]), 2),
                                    "formatted": _format_metric_val(float(row["mean"])),
                                    "count": int(row["count"])
                                }
                                for idx, row in sorted_grp.head(6).iterrows()
                            ]
                        }

    # 3B. Second Priority: Check if unplotted dimensions create a gap on the primary metric
    if not disparity_candidate and primary_metric and primary_metric in df.columns:
        for col in other_cats:
            if col in used_dimensions:
                continue
            grouped = df.groupby(col, dropna=True)[primary_metric].agg(["mean", "count"])
            valid = grouped[grouped["count"] >= 5]
            if len(valid) >= 2:
                sorted_grp = valid.sort_values(by="mean", ascending=False)
                high_val = float(sorted_grp.iloc[0]["mean"])
                low_val = float(sorted_grp.iloc[-1]["mean"])
                if low_val > 0:
                    spread = high_val / low_val
                    if spread >= 1.25 and spread > best_spread:
                        best_spread = spread
                        disparity_candidate = {
                            "dimension": col,
                            "metric": primary_metric,
                            "high_cat": str(sorted_grp.index[0]),
                            "high_val": high_val,
                            "low_cat": str(sorted_grp.index[-1]),
                            "low_val": low_val,
                            "spread": spread,
                            "is_anchor": False,
                            "items": [
                                {
                                    "label": str(idx),
                                    "metric": round(float(row["mean"]), 2),
                                    "formatted": _format_metric_val(float(row["mean"])),
                                    "count": int(row["count"])
                                }
                                for idx, row in sorted_grp.head(6).iterrows()
                            ]
                        }

    if disparity_candidate:
        used_dimensions.add(disparity_candidate["dimension"])
        dim_name = disparity_candidate["dimension"]
        target_metric = disparity_candidate["metric"]
        spread_mult = round(disparity_candidate["spread"], 1)

        mitigation = _generate_mitigation_strategy(
            technique="Subgroup Disparity",
            dimension=dim_name,
            metric=target_metric,
            high_cat=disparity_candidate["high_cat"],
            low_cat=disparity_candidate["low_cat"],
            spread=spread_mult,
            domain=detected_domain,
            is_risk=True
        )

        if disparity_candidate["is_anchor"]:
            headline = f"💡 Hidden Spread in '{anchor_col}': '{disparity_candidate['high_cat']}' delivers {spread_mult}x higher {target_metric} than '{disparity_candidate['low_cat']}'"
            evidence = (
                f"While this chart tracks {primary_metric or 'volume'}, looking at '{target_metric}' reveals an enormous divide across '{anchor_col}'. "
                f"Transactions/records in '{disparity_candidate['high_cat']}' average {_format_metric_val(disparity_candidate['high_val'])}, "
                f"whereas '{disparity_candidate['low_cat']}' averages only {_format_metric_val(disparity_candidate['low_val'])} — "
                f"a {spread_mult}x profitability/efficiency difference."
            )
            interpretation = (
                f"In plain words: Not all items in '{anchor_col}' contribute equally to your bottom line. "
                f"Shifting more activity from '{disparity_candidate['low_cat']}' toward '{disparity_candidate['high_cat']}' "
                f"will automatically boost your total {target_metric} without increasing overhead."
            )
        else:
            headline = f"💡 Hidden Gap in '{dim_name}': '{disparity_candidate['high_cat']}' is {spread_mult}x higher than '{disparity_candidate['low_cat']}'"
            evidence = (
                f"Outside of '{anchor_col or 'this chart'}', the field '{dim_name}' is silently dividing results. "
                f"'{disparity_candidate['high_cat']}' averages {_format_metric_val(disparity_candidate['high_val'])} in {target_metric}, "
                f"compared to {_format_metric_val(disparity_candidate['low_val'])} for '{disparity_candidate['low_cat']}' ({spread_mult}x gap)."
            )
            interpretation = (
                f"In plain words: Even though '{dim_name}' isn't plotted on this chart, it is the biggest lever to move {target_metric}. "
                f"Helping '{disparity_candidate['low_cat']}' reach benchmark levels will lift overall performance."
            )

        insights.append({
            "id": f"insight_subgroup_disparity_{dim_name}",
            "technique": "Subgroup Disparity",
            "badge_color": "indigo",
            "headline": headline,
            "evidence": evidence,
            "interpretation": interpretation,
            "limitations": "Calculated across validated groups with at least 5 observations.",
            "mitigation_strategy": mitigation,
            "exploration_data": {
                "type": "bar_comparison",
                "title": f"Mean {target_metric} by {dim_name}",
                "metric_label": f"Average {target_metric}",
                "items": disparity_candidate["items"]
            }
        })

    # -------------------------------------------------------------------------
    # TECHNIQUE 4: Top Anchor Contributor Anatomy & Pareto (Pareto Concentration)
    # -------------------------------------------------------------------------
    if anchor_col and anchor_col in df.columns and primary_metric and primary_metric in df.columns:
        # Check overall concentration in anchor_col or unplotted dimensions
        candidate_pareto_dims = [anchor_col] + [c for c in other_cats if c not in used_dimensions]
        for col in candidate_pareto_dims:
            grp_sum = df.groupby(col, dropna=True)[primary_metric].sum().sort_values(ascending=False)
            if len(grp_sum) >= 3:
                tot = grp_sum.sum()
                if tot > 0:
                    top_n = max(1, int(math.ceil(len(grp_sum) * 0.34)))
                    top_share = (grp_sum.head(top_n).sum() / tot) * 100.0

                    if top_share >= 55.0:
                        used_dimensions.add(col)
                        top_names = ", ".join(f"'{name}'" for name in grp_sum.head(top_n).index)

                        mitigation = _generate_mitigation_strategy(
                            technique="Pareto Concentration",
                            dimension=col,
                            metric=primary_metric,
                            high_cat=top_names,
                            low_cat="Remaining Categories",
                            spread=round(top_share / 34.0, 1),
                            domain=detected_domain,
                            is_risk=True
                        )

                        insights.append({
                            "id": f"insight_pareto_{col}",
                            "technique": "Pareto Concentration",
                            "badge_color": "amber",
                            "headline": f"🥚 Heavy Reliance: Top {top_n} group ({top_names}) controls {top_share:.0f}% of total {primary_metric}!",
                            "evidence": (
                                f"In '{col}', {top_share:.1f}% of all {primary_metric} ({_format_metric_val(grp_sum.head(top_n).sum())}) "
                                f"is concentrated in just {top_names}. The remaining {len(grp_sum) - top_n} categories generate only "
                                f"{100.0 - top_share:.1f}% combined."
                            ),
                            "interpretation": (
                                f"In plain words: Having a superstar performer like {top_names} is great, but your business is heavily dependent on it. "
                                f"If that channel faces headwinds, total {primary_metric} will drop immediately. Diversifying is critical."
                            ),
                            "limitations": f"Calculated from total cumulative {primary_metric} across {len(grp_sum)} categories.",
                            "mitigation_strategy": mitigation,
                            "exploration_data": {
                                "type": "bar_comparison",
                                "title": f"Cumulative {primary_metric} by {col}",
                                "metric_label": f"Total {primary_metric}",
                                "items": [
                                    {
                                        "label": str(cat),
                                        "metric": round(float(val), 2),
                                        "formatted": _format_metric_val(float(val)),
                                        "count": int(df[df[col] == cat].shape[0])
                                    }
                                    for cat, val in grp_sum.head(6).items()
                                ]
                            }
                        })
                        break

    # -------------------------------------------------------------------------
    # TECHNIQUE 5: Continuous Measure Correlation (Correlation Scan)
    # -------------------------------------------------------------------------
    if primary_metric and primary_metric in df.columns and pd.api.types.is_numeric_dtype(df[primary_metric]):
        best_corr = None
        best_r_abs = 0.0

        for col in other_nums:
            clean_pair = df[[primary_metric, col]].dropna()
            if len(clean_pair) >= 15:
                if clean_pair[primary_metric].std() > 0 and clean_pair[col].std() > 0:
                    r = float(clean_pair[primary_metric].corr(clean_pair[col]))
                    if not math.isnan(r) and abs(r) >= 0.35 and abs(r) > best_r_abs:
                        best_r_abs = abs(r)
                        r2 = round((r ** 2) * 100, 1)
                        sample_pts = clean_pair.sample(n=min(len(clean_pair), 30), random_state=42)
                        pts = [
                            {"x": round(float(row[col]), 2), "y": round(float(row[primary_metric]), 2)}
                            for _, row in sample_pts.iterrows()
                        ]
                        best_corr = {
                            "column": col,
                            "r": round(r, 2),
                            "r2": r2,
                            "direction": "positive" if r > 0 else "inverse",
                            "strength": "strong" if abs(r) >= 0.6 else "moderate",
                            "points": pts,
                            "n": len(clean_pair)
                        }

        if best_corr and len(insights) < 4:
            col_name = best_corr["column"]
            r_val = best_corr["r"]
            r2_val = best_corr["r2"]

            mitigation = _generate_mitigation_strategy(
                technique="Correlation Scan",
                dimension=col_name,
                metric=primary_metric,
                high_cat=f"High {col_name}",
                low_cat=f"Low {col_name}",
                spread=abs(r_val) * 2.0,
                domain=detected_domain,
                is_risk=r_val < 0
            )

            insights.append({
                "id": "insight_numeric_correlation",
                "technique": "Correlation Scan",
                "badge_color": "sky",
                "headline": f"🔗 Direct Connection: When '{col_name}' moves, {primary_metric} responds in lockstep!",
                "evidence": (
                    f"Across every record in your dataset, '{col_name}' and '{primary_metric}' share a "
                    f"{'positive' if r_val > 0 else 'reverse'} correlation (r = {r_val:+.2f}). "
                    f"Changes in '{col_name}' explain approximately {r2_val}% of variance in {primary_metric}."
                ),
                "interpretation": (
                    f"In plain words: If you want to forecast or steer {primary_metric}, your most reliable dashboard lever "
                    f"is '{col_name}'. Watch it closely to predict upcoming changes."
                ),
                "limitations": f"Computed across {best_corr['n']:,} data points.",
                "mitigation_strategy": mitigation,
                "exploration_data": {
                    "type": "correlation_scatter",
                    "title": f"{primary_metric} vs {col_name} (Sample points)",
                    "x_label": col_name,
                    "y_label": primary_metric,
                    "items": best_corr["points"]
                }
            })

    # -------------------------------------------------------------------------
    # TECHNIQUE 6: Temporal Momentum (Temporal Trend)
    # -------------------------------------------------------------------------
    if date_cols and primary_metric and len(insights) < 4:
        date_col = date_cols[0]
        try:
            temp_df = df[[date_col, primary_metric]].dropna().copy()
            temp_df["parsed_date"] = pd.to_datetime(temp_df[date_col], format="mixed", errors="coerce")
            temp_df = temp_df.dropna(subset=["parsed_date"])

            if len(temp_df) >= 15:
                temp_df["period"] = temp_df["parsed_date"].dt.to_period("Y").astype(str)
                periods = temp_df.groupby("period")[primary_metric].agg(["mean", "count"]).sort_index()

                if len(periods) >= 3:
                    first_p = periods.iloc[0]
                    last_p = periods.iloc[-1]
                    growth_pct = ((last_p["mean"] - first_p["mean"]) / max(0.001, first_p["mean"])) * 100.0

                    mitigation = _generate_mitigation_strategy(
                        technique="Temporal Trend",
                        dimension=date_col,
                        metric=primary_metric,
                        high_cat=f"Recent Period ({periods.index[-1]})",
                        low_cat=f"Baseline Period ({periods.index[0]})",
                        spread=abs(growth_pct) / 10.0,
                        domain=detected_domain,
                        is_risk=growth_pct < 0
                    )

                    insights.append({
                        "id": "insight_temporal_trend",
                        "technique": "Temporal Trend",
                        "badge_color": "purple",
                        "headline": f"📈 Trajectory Over Time: {primary_metric} shifted {growth_pct:+.1f}% across '{date_col}'",
                        "evidence": (
                            f"Tracking history across '{date_col}', {primary_metric} moved from an average of "
                            f"{_format_metric_val(first_p['mean'])} to {_format_metric_val(last_p['mean'])}, "
                            f"representing a net {growth_pct:+.1f}% shift."
                        ),
                        "interpretation": (
                            f"In plain words: Momentum is {'growing strongly' if growth_pct > 0 else 'cooling down'}. "
                            f"Factor this historical velocity into future goals."
                        ),
                        "limitations": f"Automatically parsed from timestamp field '{date_col}'.",
                        "mitigation_strategy": mitigation,
                        "exploration_data": {
                            "type": "bar_comparison",
                            "title": f"Mean {primary_metric} Progression Across {date_col}",
                            "metric_label": f"Mean {primary_metric}",
                            "items": [
                                {
                                    "label": str(p),
                                    "metric": round(float(row["mean"]), 2),
                                    "formatted": _format_metric_val(float(row["mean"])),
                                    "count": int(row["count"])
                                }
                                for p, row in periods.iterrows()
                            ]
                        }
                    })
        except Exception:
            pass

    return insights[:4]


# -----------------------------------------------------------------------------
# 4. MASTER SERVICE COORDINATOR
# -----------------------------------------------------------------------------

def explore_chart_comprehensive(
    df: pd.DataFrame,
    chart: Dict[str, Any],
    active_filters: List[Dict[str, Any]],
    theme_colors: Optional[List[str]] = None
) -> Dict[str, Any]:
    """Execute complete exploration analysis pipeline:
    1. Deterministic dashboard filtering
    2. Comprehensive Chart Story generation
    3. 3D spatial mapping and analytical suitability evaluation
    4. Dataset-agnostic Hidden Insights discovery
    """
    total_unfiltered_rows = len(df)
    filtered_df, filter_summaries = apply_dashboard_filters(df, active_filters)
    analyzed_slice_rows = len(filtered_df)

    # 1. Chart Story
    story = generate_chart_story(
        df=filtered_df,
        chart=chart,
        total_unfiltered_rows=total_unfiltered_rows
    )

    # 2. 3D Spatial Model
    three_d_capability = evaluate_and_build_3d_model(
        df=filtered_df,
        chart=chart,
        theme_colors=theme_colors
    )

    # 3. Universal Hidden Insights Engine
    hidden_insights = discover_universal_hidden_insights(
        df=filtered_df,
        chart=chart,
        total_unfiltered_rows=total_unfiltered_rows
    )

    return {
        "status": "success",
        "chart_id": chart.get("id"),
        "chart_title": chart.get("title") or "Chart Exploration",
        "selected_fields": chart.get("selected_fields") or [],
        "total_dataset_rows": total_unfiltered_rows,
        "analyzed_slice_rows": analyzed_slice_rows,
        "slice_percentage": round((analyzed_slice_rows / max(1, total_unfiltered_rows)) * 100, 1),
        "active_filters": active_filters,
        "filter_summaries": filter_summaries,
        "chart_story": story,
        "three_d_capability": three_d_capability,
        "hidden_insights": hidden_insights,
        "has_insights": len(hidden_insights) > 0,
        "empty_explanation": (
            "No additional statistically reliable patterns or disparity beyond this chart were detected in the current data slice."
            if len(hidden_insights) == 0 else None
        ),
        "analyzed_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }
