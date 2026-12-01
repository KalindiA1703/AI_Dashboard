"""Advanced Business, Marketing, Financial & Economic KPI Interpreter (Advanced Mode Only).

Triggered exclusively when dataset analysis_mode == 'advanced', leaving Standard Mode
KPI interpretation 100% untouched. Maps natural-language advanced KPI requests
(Profit Margin %, ROAS, ROI %, AOV, CAC, CTR, Net Profit, YoY/QoQ/MoM Growth,
Median/Percentile/StdDev) into verified, user-editable formula specs with step-by-step guidance.
"""

from typing import Any, Dict, List, Optional

import pandas as pd

from app.services.metadata_profile import fuzzy_match_column


def detect_currency_symbol(cols: List[str]) -> str:
    """Detect ₹ vs € vs £ vs $ from dataset column names."""
    joined = " ".join(c.lower() for c in cols)
    if any(k in joined for k in ("_inr", "inr_", " inr", "rupee", "rs_", "_rs", "₹")):
        return "₹"
    if any(k in joined for k in ("_eur", "eur_", "€")):
        return "€"
    if any(k in joined for k in ("_gbp", "gbp_", "£")):
        return "£"
    return "$"


def _find_col(candidates: List[str], keywords: List[str], exclude: Optional[List[str]] = None) -> Optional[str]:
    excl = tuple(exclude or [])
    for c in candidates:
        low = c.lower()
        if any(e in low for e in excl):
            continue
        if any(k in low for k in keywords):
            return c
    return None


def interpret_advanced_kpi_request(
    query: str,
    df: pd.DataFrame,
    metadata_profile: Dict[str, Any],
    primary_key_col: str,
    detected_filters: List[Dict[str, Any]],
    grain_explanation: str,
) -> Optional[Dict[str, Any]]:
    """Return an advanced KPI proposal if the query matches an advanced business/economic KPI."""
    q_lower = query.lower().strip()
    if not q_lower or df.empty:
        return None

    cols = df.columns.tolist()
    obs_cols = metadata_profile["observed_facts"]["columns"]
    numeric_cols = [c["name"] for c in obs_cols if c.get("is_numeric")]
    date_cols = [
        c["name"] for c in obs_cols
        if c.get("is_datetime") or any(k in c["name"].lower() for k in ("date", "period", "quarter", "month", "year", "time"))
    ]
    currency_sym = detect_currency_symbol(cols)

    rev_col = _find_col(numeric_cols, ["revenue", "sales", "income", "turnover", "gmv", "export"], exclude=["margin", "growth", "pct", "ratio"])
    profit_col = _find_col(numeric_cols, ["profit", "ebitda", "net_income", "gross_margin_amt"], exclude=["margin", "pct", "ratio"])
    cost_col = _find_col(numeric_cols, ["spend", "cost", "expense", "budget", "import", "cogs"], exclude=["per_"])
    clicks_col = _find_col(numeric_cols, ["click"])
    impr_col = _find_col(numeric_cols, ["impression", "views", "reach"])
    conv_col = _find_col(numeric_cols, ["conversion", "lead", "order", "purchase"])

    def _base(
        structure: str,
        op1_col: str,
        op1_op: str,
        op2_col: Optional[str],
        op2_op: Optional[str],
        multiplier: float,
        units: str,
        precision: int,
        plain_formula: str,
        discovery: str,
        step1_hint: str,
        step2_hint: str,
        step3_hint: str,
        approaches: List[Dict[str, Any]],
        clarifications: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        op1 = {
            "source_table": "active_dataset",
            "column": op1_col,
            "operation": op1_op,
            "filters": detected_filters,
        }
        op2 = (
            {
                "source_table": "active_dataset",
                "column": op2_col,
                "operation": op2_op or "sum",
                "filters": [],
            }
            if op2_col
            else None
        )
        return {
            "kpi_name": query.strip().title(),
            "query": query,
            "status": "draft",
            "approved": False,
            "formula_structure": structure,
            "recommended_formula": op1_op,
            "chosen_formula": structure if structure != "simple_aggregation" else op1_op,
            "formula_options": [structure, op1_op, "sum", "average", "median"],
            "field_mappings": {
                "entity_column": primary_key_col,
                "measure_column": op1_col,
                "currency_symbol": currency_sym,
            },
            "filters": detected_filters,
            "operand_1": op1,
            "operand_2": op2,
            "multiplier": multiplier,
            "units": units,
            "precision": precision,
            "plain_language_formula": plain_formula,
            "ai_discovery_summary": discovery,
            "candidate_approaches": approaches,
            "clarification_questions": clarifications or [],
            "known_limitations": [],
            "grain_context": grain_explanation,
            "guided_hints": {
                "step1_type": step1_hint,
                "step2_measure": step2_hint,
                "step3_filter": step3_hint,
                "suggested_column": op1_col,
                "suggested_operation": op1_op,
                "suggested_filters": detected_filters,
                "recommended_is_ratio": structure in ("ratio_percentage", "margin_percentage", "roi_percentage", "period_growth"),
                "has_filter_hint": len(detected_filters) > 0,
            },
        }

    # 1. Profit Margin % / Gross Margin % / Net Margin %
    if any(k in q_lower for k in ("margin", "profitability")) and rev_col and (profit_col or cost_col):
        if profit_col:
            plain = f"(Sum of '{profit_col}' ÷ Sum of '{rev_col}') × 100%"
            return _base(
                structure="ratio_percentage",
                op1_col=profit_col,
                op1_op="sum",
                op2_col=rev_col,
                op2_op="sum",
                multiplier=100.0,
                units="percentage",
                precision=1,
                plain_formula=plain,
                discovery=f"Detected Profit Margin %: dividing total '{profit_col}' by total '{rev_col}' × 100.",
                step1_hint="Percentage / Rate (%) selected automatically because Profit Margin compares Profit against Revenue.",
                step2_hint=f"Numerator uses Sum of '{profit_col}', divided by Sum of '{rev_col}'.",
                step3_hint="Add optional filters (like Region or Channel) to compute margin for a specific segment.",
                approaches=[{
                    "id": "margin_from_profit",
                    "title": f"Profit Margin %: Sum({profit_col}) ÷ Sum({rev_col}) × 100",
                    "description": "Standard net/gross margin percentage.",
                    "formula_structure": "ratio_percentage",
                    "operand_1": {"source_table": "active_dataset", "column": profit_col, "operation": "sum", "filters": detected_filters},
                    "operand_2": {"source_table": "active_dataset", "column": rev_col, "operation": "sum", "filters": []},
                    "multiplier": 100.0,
                    "units": "percentage",
                    "precision": 1,
                }],
            )
        plain = f"((Sum of '{rev_col}' − Sum of '{cost_col}') ÷ Sum of '{rev_col}') × 100%"
        return _base(
            structure="margin_percentage",
            op1_col=rev_col,
            op1_op="sum",
            op2_col=cost_col,
            op2_op="sum",
            multiplier=100.0,
            units="percentage",
            precision=1,
            plain_formula=plain,
            discovery=f"Detected Profit Margin % using '{rev_col}' and '{cost_col}': ((Revenue − Cost) ÷ Revenue) × 100.",
            step1_hint="Margin Percentage (%) formula selected: calculates (Revenue − Spend) ÷ Revenue × 100.",
            step2_hint=f"Revenue column is '{rev_col}' and Cost/Spend column is '{cost_col}'.",
            step3_hint="Leave filters blank for overall margin, or filter by Region/Channel.",
            approaches=[{
                "id": "margin_rev_minus_cost",
                "title": f"Margin %: (Sum({rev_col}) − Sum({cost_col})) ÷ Sum({rev_col}) × 100",
                "description": "Computes profit margin without needing a separate Profit column.",
                "formula_structure": "margin_percentage",
                "operand_1": {"source_table": "active_dataset", "column": rev_col, "operation": "sum", "filters": detected_filters},
                "operand_2": {"source_table": "active_dataset", "column": cost_col, "operation": "sum", "filters": []},
                "multiplier": 100.0,
                "units": "percentage",
                "precision": 1,
            }],
        )

    # 2. ROAS (Return on Ad Spend)
    if any(k in q_lower for k in ("roas", "return on ad spend", "ad return")) and rev_col and cost_col:
        plain = f"Sum of '{rev_col}' ÷ Sum of '{cost_col}'"
        return _base(
            structure="ratio_percentage",
            op1_col=rev_col,
            op1_op="sum",
            op2_col=cost_col,
            op2_op="sum",
            multiplier=1.0,
            units="x",
            precision=2,
            plain_formula=plain,
            discovery=f"Detected ROAS (Return on Ad Spend): dividing total '{rev_col}' by total '{cost_col}' as a multiple (e.g. 4.50x).",
            step1_hint="Ratio Multiple (x) selected for ROAS: shows how many times revenue exceeds ad spend.",
            step2_hint=f"Numerator = Sum of '{rev_col}'; Denominator = Sum of '{cost_col}'.",
            step3_hint="Filter by Channel (e.g. Facebook Ads) or Region to compare campaign efficiency.",
            approaches=[{
                "id": "roas_ratio",
                "title": f"ROAS: Sum({rev_col}) ÷ Sum({cost_col})",
                "description": "Revenue generated per 1 unit of marketing spend.",
                "formula_structure": "ratio_percentage",
                "operand_1": {"source_table": "active_dataset", "column": rev_col, "operation": "sum", "filters": detected_filters},
                "operand_2": {"source_table": "active_dataset", "column": cost_col, "operation": "sum", "filters": []},
                "multiplier": 1.0,
                "units": "x",
                "precision": 2,
            }],
        )

    # 3. ROI % (Return on Investment)
    if any(k in q_lower for k in ("roi", "return on investment")) and rev_col and cost_col:
        plain = f"((Sum of '{rev_col}' − Sum of '{cost_col}') ÷ Sum of '{cost_col}') × 100%"
        return _base(
            structure="roi_percentage",
            op1_col=rev_col,
            op1_op="sum",
            op2_col=cost_col,
            op2_op="sum",
            multiplier=100.0,
            units="percentage",
            precision=1,
            plain_formula=plain,
            discovery=f"Detected ROI %: ((Sum('{rev_col}') − Sum('{cost_col}')) ÷ Sum('{cost_col}')) × 100.",
            step1_hint="ROI Percentage (%) selected: measures net return relative to total spend/investment.",
            step2_hint=f"Uses '{rev_col}' as Return and '{cost_col}' as Investment/Spend.",
            step3_hint="Add optional filters to inspect ROI for a specific segment.",
            approaches=[{
                "id": "roi_pct",
                "title": f"ROI %: (Sum({rev_col}) − Sum({cost_col})) ÷ Sum({cost_col}) × 100",
                "description": "Standard Return on Investment percentage.",
                "formula_structure": "roi_percentage",
                "operand_1": {"source_table": "active_dataset", "column": rev_col, "operation": "sum", "filters": detected_filters},
                "operand_2": {"source_table": "active_dataset", "column": cost_col, "operation": "sum", "filters": []},
                "multiplier": 100.0,
                "units": "percentage",
                "precision": 1,
            }],
        )

    # 4. AOV / ARPU / Revenue Per Order or Customer
    if any(k in q_lower for k in ("aov", "average order value", "arpu", "revenue per")) and rev_col and primary_key_col:
        plain = f"Sum of '{rev_col}' ÷ Distinct count of '{primary_key_col}'"
        return _base(
            structure="ratio_percentage",
            op1_col=rev_col,
            op1_op="sum",
            op2_col=primary_key_col,
            op2_op="distinct_count",
            multiplier=1.0,
            units="currency",
            precision=2,
            plain_formula=plain,
            discovery=f"Detected per-entity revenue metric: Total '{rev_col}' divided by unique '{primary_key_col}'.",
            step1_hint="Per-Unit Currency Ratio selected: divides total revenue by unique orders/customers.",
            step2_hint=f"Numerator = Sum of '{rev_col}'; Denominator = Unique '{primary_key_col}'.",
            step3_hint="Optionally filter by Channel, City, or Verified status.",
            approaches=[{
                "id": "aov_ratio",
                "title": f"AOV / ARPU: Sum({rev_col}) ÷ Unique({primary_key_col})",
                "description": "Average revenue per unique order/transaction/customer.",
                "formula_structure": "ratio_percentage",
                "operand_1": {"source_table": "active_dataset", "column": rev_col, "operation": "sum", "filters": detected_filters},
                "operand_2": {"source_table": "active_dataset", "column": primary_key_col, "operation": "distinct_count", "filters": []},
                "multiplier": 1.0,
                "units": "currency",
                "precision": 2,
            }],
        )

    # 5. CAC / CPA / Cost Per Order or Customer
    if any(k in q_lower for k in ("cac", "cpa", "acquisition cost", "cost per order", "cost per customer", "cost per transaction")) and cost_col and primary_key_col:
        plain = f"Sum of '{cost_col}' ÷ Distinct count of '{primary_key_col}'"
        return _base(
            structure="ratio_percentage",
            op1_col=cost_col,
            op1_op="sum",
            op2_col=primary_key_col,
            op2_op="distinct_count",
            multiplier=1.0,
            units="currency",
            precision=2,
            plain_formula=plain,
            discovery=f"Detected unit cost metric (CAC/CPA): Total '{cost_col}' divided by unique '{primary_key_col}'.",
            step1_hint="Unit Cost Ratio selected: divides total spend by unique customers/orders.",
            step2_hint=f"Numerator = Sum of '{cost_col}'; Denominator = Unique '{primary_key_col}'.",
            step3_hint="Filter by Channel to compare acquisition cost across channels.",
            approaches=[{
                "id": "cac_ratio",
                "title": f"CAC / Cost per Unit: Sum({cost_col}) ÷ Unique({primary_key_col})",
                "description": "Average acquisition or spend cost per unique entity.",
                "formula_structure": "ratio_percentage",
                "operand_1": {"source_table": "active_dataset", "column": cost_col, "operation": "sum", "filters": detected_filters},
                "operand_2": {"source_table": "active_dataset", "column": primary_key_col, "operation": "distinct_count", "filters": []},
                "multiplier": 1.0,
                "units": "currency",
                "precision": 2,
            }],
        )

    # 6. CTR % or CPC (Digital Marketing)
    if ("ctr" in q_lower or "click through" in q_lower) and clicks_col and impr_col:
        plain = f"(Sum of '{clicks_col}' ÷ Sum of '{impr_col}') × 100%"
        return _base(
            structure="ratio_percentage",
            op1_col=clicks_col,
            op1_op="sum",
            op2_col=impr_col,
            op2_op="sum",
            multiplier=100.0,
            units="percentage",
            precision=2,
            plain_formula=plain,
            discovery=f"Detected CTR %: dividing total '{clicks_col}' by total '{impr_col}' × 100.",
            step1_hint="Percentage (%) selected for Click-Through Rate.",
            step2_hint=f"Uses Sum of '{clicks_col}' ÷ Sum of '{impr_col}'.",
            step3_hint="Optionally filter by Channel or Campaign.",
            approaches=[{
                "id": "ctr_pct",
                "title": f"CTR %: Sum({clicks_col}) ÷ Sum({impr_col}) × 100",
                "description": "Click-through rate percentage.",
                "formula_structure": "ratio_percentage",
                "operand_1": {"source_table": "active_dataset", "column": clicks_col, "operation": "sum", "filters": detected_filters},
                "operand_2": {"source_table": "active_dataset", "column": impr_col, "operation": "sum", "filters": []},
                "multiplier": 100.0,
                "units": "percentage",
                "precision": 2,
            }],
        )

    if ("cpc" in q_lower or "cost per click" in q_lower) and cost_col and clicks_col:
        plain = f"Sum of '{cost_col}' ÷ Sum of '{clicks_col}'"
        return _base(
            structure="ratio_percentage",
            op1_col=cost_col,
            op1_op="sum",
            op2_col=clicks_col,
            op2_op="sum",
            multiplier=1.0,
            units="currency",
            precision=2,
            plain_formula=plain,
            discovery=f"Detected CPC: dividing total '{cost_col}' by total '{clicks_col}'.",
            step1_hint="Currency per click selected.",
            step2_hint=f"Uses Sum of '{cost_col}' ÷ Sum of '{clicks_col}'.",
            step3_hint="Filter by Channel if desired.",
            approaches=[{
                "id": "cpc_ratio",
                "title": f"CPC: Sum({cost_col}) ÷ Sum({clicks_col})",
                "description": "Average cost per click.",
                "formula_structure": "ratio_percentage",
                "operand_1": {"source_table": "active_dataset", "column": cost_col, "operation": "sum", "filters": detected_filters},
                "operand_2": {"source_table": "active_dataset", "column": clicks_col, "operation": "sum", "filters": []},
                "multiplier": 1.0,
                "units": "currency",
                "precision": 2,
            }],
        )

    # 7. Net Profit / Gross Profit / Trade Balance (when no direct Profit column exists)
    if any(k in q_lower for k in ("net profit", "gross profit", "profit", "trade balance", "net income")) and not profit_col and rev_col and cost_col:
        plain = f"Sum of '{rev_col}' − Sum of '{cost_col}'"
        return _base(
            structure="derived_difference",
            op1_col=rev_col,
            op1_op="sum",
            op2_col=cost_col,
            op2_op="sum",
            multiplier=1.0,
            units="currency",
            precision=2,
            plain_formula=plain,
            discovery=f"No pre-built Profit column found; calculating dynamically as Sum('{rev_col}') − Sum('{cost_col}').",
            step1_hint="Difference Formula (A − B) selected automatically: subtracts total spend/cost from total revenue.",
            step2_hint=f"Inflow/Revenue column = '{rev_col}', Cost/Spend column = '{cost_col}'.",
            step3_hint="Filter by Region, Channel, or Period to inspect segment profit.",
            approaches=[{
                "id": "derived_net_profit",
                "title": f"Net Profit: Sum({rev_col}) − Sum({cost_col})",
                "description": "Calculates profit dynamically across filtered rows.",
                "formula_structure": "derived_difference",
                "operand_1": {"source_table": "active_dataset", "column": rev_col, "operation": "sum", "filters": detected_filters},
                "operand_2": {"source_table": "active_dataset", "column": cost_col, "operation": "sum", "filters": []},
                "multiplier": 1.0,
                "units": "currency",
                "precision": 2,
            }],
        )

    # 8. Period-over-Period Growth % (YoY, MoM, QoQ, Growth)
    if any(k in q_lower for k in ("yoy", "mom", "qoq", "growth", "period change", "period-over-period")) and date_cols and numeric_cols:
        target_measure, _, _ = fuzzy_match_column(q_lower, numeric_cols)
        if not target_measure:
            target_measure = rev_col or numeric_cols[0]
        date_col = date_cols[0]
        plain = f"Period Growth % of '{target_measure}' across '{date_col}' (Latest vs Previous Period)"
        return _base(
            structure="period_growth",
            op1_col=target_measure,
            op1_op="sum",
            op2_col=date_col,
            op2_op="period",
            multiplier=100.0,
            units="percentage",
            precision=1,
            plain_formula=plain,
            discovery=f"Detected Period-over-Period Growth %: compares latest '{date_col}' period vs prior period for '{target_measure}'.",
            step1_hint="Period Growth (%) selected: automatically sorts periods chronologically and computes % change.",
            step2_hint=f"Measure = '{target_measure}', Time/Period Column = '{date_col}'.",
            step3_hint="Optionally filter by a Region or Channel to inspect segment growth.",
            approaches=[{
                "id": "period_growth_pct",
                "title": f"Growth % of Sum({target_measure}) by {date_col}",
                "description": "((Latest Period − Previous Period) ÷ |Previous Period|) × 100.",
                "formula_structure": "period_growth",
                "operand_1": {"source_table": "active_dataset", "column": target_measure, "operation": "sum", "filters": detected_filters},
                "operand_2": {"source_table": "active_dataset", "column": date_col, "operation": "period", "filters": []},
                "multiplier": 100.0,
                "units": "percentage",
                "precision": 1,
            }],
        )

    # 9. Statistical KPIs (Median, P90, P95, StdDev / Volatility)
    if any(k in q_lower for k in ("median", "p90", "90th", "p95", "95th", "percentile", "stddev", "std dev", "volatility")) and numeric_cols:
        stat_op = "median"
        stat_label = "Median"
        if "p95" in q_lower or "95th" in q_lower:
            stat_op, stat_label = "p95", "95th Percentile"
        elif "p90" in q_lower or "90th" in q_lower or "percentile" in q_lower:
            stat_op, stat_label = "p90", "90th Percentile"
        elif "std" in q_lower or "volatility" in q_lower:
            stat_op, stat_label = "stddev", "Standard Deviation"

        target_measure, _, _ = fuzzy_match_column(q_lower, numeric_cols)
        if not target_measure:
            target_measure = rev_col or numeric_cols[0]
        is_curr = any(k in target_measure.lower() for k in ("salary", "sales", "revenue", "price", "cost", "amount", "spend", "income", "profit"))
        units = "currency" if is_curr else "number"
        plain = f"{stat_label} of '{target_measure}'"
        return _base(
            structure="simple_aggregation",
            op1_col=target_measure,
            op1_op=stat_op,
            op2_col=None,
            op2_op=None,
            multiplier=1.0,
            units=units,
            precision=2 if is_curr else 1,
            plain_formula=plain,
            discovery=f"Detected statistical KPI ({stat_label}) on numerical column '{target_measure}'.",
            step1_hint="Single Number (Statistical) selected — robust against extreme skew compared to arithmetic average.",
            step2_hint=f"Column '{target_measure}' with operation '{stat_label}'.",
            step3_hint="Leave filters blank or narrow down by Region/Channel.",
            approaches=[{
                "id": f"{stat_op}_{target_measure}",
                "title": f"{stat_label} of '{target_measure}'",
                "description": f"Computes {stat_label.lower()} across valid values in '{target_measure}'.",
                "formula_structure": "simple_aggregation",
                "operand_1": {"source_table": "active_dataset", "column": target_measure, "operation": stat_op, "filters": detected_filters},
                "units": units,
                "precision": 2 if is_curr else 1,
            }],
        )

    # 10. Measure-based Conversion Rate if Clicks & Conversions exist
    if "conversion" in q_lower and conv_col and clicks_col and conv_col != clicks_col:
        plain = f"(Sum of '{conv_col}' ÷ Sum of '{clicks_col}') × 100%"
        return _base(
            structure="ratio_percentage",
            op1_col=conv_col,
            op1_op="sum",
            op2_col=clicks_col,
            op2_op="sum",
            multiplier=100.0,
            units="percentage",
            precision=2,
            plain_formula=plain,
            discovery=f"Detected Conversion Rate % from '{conv_col}' ÷ '{clicks_col}'.",
            step1_hint="Percentage (%) selected for Conversion Rate.",
            step2_hint=f"Uses Sum of '{conv_col}' ÷ Sum of '{clicks_col}'.",
            step3_hint="Add optional Channel/Region filters.",
            approaches=[{
                "id": "conv_rate_measures",
                "title": f"Conversion Rate %: Sum({conv_col}) ÷ Sum({clicks_col}) × 100",
                "description": "Conversions divided by clicks.",
                "formula_structure": "ratio_percentage",
                "operand_1": {"source_table": "active_dataset", "column": conv_col, "operation": "sum", "filters": detected_filters},
                "operand_2": {"source_table": "active_dataset", "column": clicks_col, "operation": "sum", "filters": []},
                "multiplier": 100.0,
                "units": "percentage",
                "precision": 2,
            }],
        )

    return None
