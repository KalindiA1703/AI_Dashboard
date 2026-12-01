"""Generic, Extensible Formula Catalogue and Deterministic Calculation Engine (Milestone 5 & Enhanced KPI Builder).

Guarantees:
- AI recommends, user decides, deterministic code executes.
- Generic calculation primitives independent of any one business department.
- Strict approval requirement before calculation is authorized (with separate preview mode).
- Safe arithmetic: division-by-zero protection, null exclusions, explicit precision & rounding.
- Provenance tracking (dataset_id, formula spec, mappings, timestamps, preview vs approved status).
- Changing an approved definition invalidates prior results.
"""

from typing import Dict, Any, List, Optional, Tuple, Union
import datetime
import uuid
import re
import pandas as pd
import numpy as np

from app.services.metadata_profile import fuzzy_match_column, generate_metadata_profile
from app.services.advanced_kpi_interpreter import interpret_advanced_kpi_request, detect_currency_symbol
from app.services.advanced_parsers import parse_advanced_datetime

class FormulaExecutionError(Exception):
    """Raised when an approved calculation cannot be executed safely."""
    pass

# Standard Reusable Formula Catalogue Primitives
FORMULA_CATALOGUE = {
    "count": {
        "id": "count",
        "name": "Row / Record Count",
        "description": "Total count of records or valid non-null entries.",
        "primitive": "count",
        "requires_measure": False
    },
    "distinct_count": {
        "id": "distinct_count",
        "name": "Distinct Entity Count",
        "description": "Count of unique entity values, deduplicating multiple event rows per entity.",
        "primitive": "distinct_count",
        "requires_measure": False
    },
    "sum": {
        "id": "sum",
        "name": "Total Sum",
        "description": "Sum of all numerical values in the selected column.",
        "primitive": "sum",
        "requires_measure": True
    },
    "average": {
        "id": "average",
        "name": "Arithmetic Mean",
        "description": "Average of all numerical values in the selected column.",
        "primitive": "average",
        "requires_measure": True
    },
    "min": {
        "id": "min",
        "name": "Minimum Value",
        "description": "Smallest observed value in the column.",
        "primitive": "min",
        "requires_measure": True
    },
    "max": {
        "id": "max",
        "name": "Maximum Value",
        "description": "Largest observed value in the column.",
        "primitive": "max",
        "requires_measure": True
    },
    "conditional_count": {
        "id": "conditional_count",
        "name": "Filtered / Conditional Count",
        "description": "Count of records matching specific filter criteria (e.g. Status == 'Active').",
        "primitive": "conditional_count",
        "requires_measure": False
    },
    "conditional_sum": {
        "id": "conditional_sum",
        "name": "Filtered / Conditional Sum",
        "description": "Sum of numerical values for rows matching specific filter criteria.",
        "primitive": "conditional_sum",
        "requires_measure": True
    },
    "ratio_percentage": {
        "id": "ratio_percentage",
        "name": "Ratio / Percentage",
        "description": "Calculates (Numerator / Denominator) * 100 with division-by-zero protection.",
        "primitive": "ratio_percentage",
        "requires_measure": False
    },
    "rate_frequency": {
        "id": "rate_frequency",
        "name": "Event Rate / Frequency",
        "description": "Calculates rate of events over headcount/population with candidate denominator options.",
        "primitive": "rate_frequency",
        "requires_measure": False
    }
}

def build_plain_language_formula(
    formula_structure: str,
    op1_col: str,
    op1_operation: str,
    op1_filters: List[Dict[str, Any]],
    op2_col: Optional[str] = None,
    op2_operation: Optional[str] = None,
    op2_filters: Optional[List[Dict[str, Any]]] = None,
    multiplier: float = 100.0,
    units: str = "count"
) -> str:
    """Generate human-readable representation of a KPI formula."""
    def format_op_desc(col: str, op: str, filters: List[Dict[str, Any]]) -> str:
        op_labels = {
            "distinct_count": f"Distinct count of '{col}'",
            "count": f"Count of '{col}'" if col else "Total row count",
            "sum": f"Sum of '{col}'",
            "average": f"Average of '{col}'",
            "min": f"Minimum of '{col}'",
            "max": f"Maximum of '{col}'",
            "median": f"Median of '{col}'",
            "p90": f"90th percentile of '{col}'",
            "p95": f"95th percentile of '{col}'",
            "stddev": f"Std Dev of '{col}'",
        }
        base = op_labels.get(op, f"{op.title()} of '{col}'")
        if filters:
            cond_strs = []
            for f in filters:
                c = f.get("column", "")
                o = f.get("operator", "equals")
                v = f.get("value", "")
                vals = f.get("values", [])
                if o == "equals":
                    cond_strs.append(f"{c} = '{v}'")
                elif o == "not_equals":
                    cond_strs.append(f"{c} ≠ '{v}'")
                elif o == "in":
                    cond_strs.append(f"{c} in [{', '.join([repr(x) for x in vals]) if vals else repr(v)}]")
                elif o == "not_in":
                    cond_strs.append(f"{c} not in [{', '.join([repr(x) for x in vals]) if vals else repr(v)}]")
                elif o == "greater_than":
                    cond_strs.append(f"{c} > {v}")
                elif o == "less_than":
                    cond_strs.append(f"{c} < {v}")
                elif o == "greater_than_or_equal":
                    cond_strs.append(f"{c} ≥ {v}")
                elif o == "less_than_or_equal":
                    cond_strs.append(f"{c} ≤ {v}")
                elif o == "is_null":
                    cond_strs.append(f"{c} is blank")
                elif o == "is_not_null":
                    cond_strs.append(f"{c} is not blank")
                else:
                    cond_strs.append(f"{c} {o} '{v}'")
            base += f" where ({' and '.join(cond_strs)})"
        return base

    if formula_structure == "margin_percentage":
        num_str = format_op_desc(op1_col, op1_operation, op1_filters)
        sub_str = format_op_desc(op2_col or op1_col, op2_operation or "sum", op2_filters or [])
        return f"(({num_str} − {sub_str}) ÷ {num_str}) × 100%"
    elif formula_structure == "roi_percentage":
        num_str = format_op_desc(op1_col, op1_operation, op1_filters)
        cost_str = format_op_desc(op2_col or op1_col, op2_operation or "sum", op2_filters or [])
        return f"(({num_str} − {cost_str}) ÷ {cost_str}) × 100%"
    elif formula_structure == "derived_difference":
        a_str = format_op_desc(op1_col, op1_operation, op1_filters)
        b_str = format_op_desc(op2_col or op1_col, op2_operation or "sum", op2_filters or [])
        return f"{a_str} − {b_str}"
    elif formula_structure == "derived_product":
        return f"Sum of ('{op1_col}' × '{op2_col}')"
    elif formula_structure == "period_growth":
        return f"Period-over-Period Growth % of {format_op_desc(op1_col, op1_operation, op1_filters)} by '{op2_col}'"
    elif formula_structure == "ratio_percentage" or (op2_col and op2_operation):
        num_str = format_op_desc(op1_col, op1_operation, op1_filters)
        denom_str = format_op_desc(op2_col or op1_col, op2_operation or "distinct_count", op2_filters or [])
        mult_str = f" × {int(multiplier) if multiplier == int(multiplier) else multiplier}%" if multiplier != 1.0 else ""
        return f"({num_str} ÷ {denom_str}){mult_str}"
    else:
        return format_op_desc(op1_col, op1_operation, op1_filters)


def _detect_query_filter_matches(
    query: str,
    df: pd.DataFrame,
    obs_cols: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Scan categorical/status columns in df for values explicitly mentioned in the user's KPI query."""
    q_lower = query.lower().strip()
    if not q_lower or df.empty:
        return []

    stop_tokens = {
        "the", "and", "for", "with", "from", "that", "this", "all", "per",
        "total", "count", "sum", "avg", "average", "mean", "min", "max",
        "lowest", "highest", "rate", "percentage", "percent", "ratio",
        "share", "employees", "employee", "staff", "people", "worker",
        "workers", "headcount", "number", "of", "in", "by", "yes", "no",
    }

    matches: List[Dict[str, Any]] = []
    seen_cols = set()

    for col_meta in obs_cols:
        col_name = col_meta.get("name")
        if not col_name or col_name not in df.columns or col_name in seen_cols:
            continue
        # Focus on non-numeric / boolean / low-cardinality categorical columns
        if col_meta.get("is_numeric") and not col_meta.get("is_boolean"):
            continue
        distinct_cnt = int(col_meta.get("distinct_count", 0) or 0)
        if distinct_cnt < 2 or distinct_cnt > 35:
            continue

        raw_vals = [str(v).strip() for v in df[col_name].dropna().unique().tolist() if str(v).strip()]
        # Sort longest values first so "Female" checks before "Male" if ever ambiguous, though we use \b word boundaries
        for val in sorted(raw_vals, key=len, reverse=True):
            val_lower = val.lower()
            if len(val_lower) < 2 or val_lower in stop_tokens:
                continue
            # Match whole token / phrase with word boundaries so "male" does not match inside "female"
            pattern = rf"(?<![a-z0-9]){re.escape(val_lower)}(?![a-z0-9])"
            if re.search(pattern, q_lower):
                seen_cols.add(col_name)
                matches.append({
                    "column": col_name,
                    "operator": "equals",
                    "value": val,
                    "logic": "AND",
                    "all_values": raw_vals[:8],
                })
                break

    return matches


def _attach_guided_hints(proposal: Dict[str, Any], df: pd.DataFrame) -> Dict[str, Any]:
    """Attach simple, student-friendly step-by-step coaching hints derived from real dataset metadata."""
    op1 = proposal.get("operand_1") or {}
    op1_col = op1.get("column", "")
    op1_op = op1.get("operation", "distinct_count")
    op1_filters = op1.get("filters") or []
    is_ratio = proposal.get("formula_structure") == "ratio_percentage"

    op_plain = {
        "distinct_count": "Count Unique",
        "count": "Count All Rows",
        "sum": "Total (Sum)",
        "average": "Average",
        "min": "Lowest (Min)",
        "max": "Highest (Max)",
    }.get(op1_op, op1_op.title())

    if is_ratio:
        step1_hint = (
            "This sounds like a Percentage / Rate (%). Keep 'Percentage / Rate' if you want a % share, "
            "or switch to 'Single Number' if you only want the count."
        )
    elif op1_filters:
        step1_hint = (
            "Choose 'Single Number' to count/measure this group directly, or pick 'Percentage / Rate (%)' "
            "to see what % of the total they represent."
        )
    else:
        step1_hint = (
            "Choose 'Single Number' for an exact count, sum, or average. "
            "Pick 'Percentage / Rate (%)' if you want to compare one group against a total."
        )

    if op1_op == "distinct_count":
        step2_hint = (
            f"Choose column '{op1_col}' and calculation '{op_plain}' so each record/person is counted once without duplicates."
        )
    elif op1_op in ["sum", "average", "min", "max"]:
        step2_hint = (
            f"Choose numeric column '{op1_col}' and calculation '{op_plain}'."
        )
    else:
        step2_hint = f"Choose column '{op1_col}' and calculation '{op_plain}'."

    if op1_filters:
        f0 = op1_filters[0]
        f_col = f0.get("column", "")
        f_val = f0.get("value", "")
        vals_preview = []
        if f_col and f_col in df.columns:
            vals_preview = [str(x) for x in df[f_col].dropna().unique().tolist()[:5]]
        vals_note = f" (options in your data: {', '.join(vals_preview)})" if vals_preview else ""
        step3_hint = (
            f"Your data has '{f_val}' inside column '{f_col}'{vals_note}. "
            f"Check or confirm the condition '{f_col} = {f_val}' below, or add more filters."
        )
    else:
        step3_hint = (
            "Leave filters empty to include all rows, or click '+ Add Condition' to filter by a column (such as Gender, Department, or Attrition)."
        )

    proposal["guided_hints"] = {
        "step1_type": step1_hint,
        "step2_measure": step2_hint,
        "step3_filter": step3_hint,
        "suggested_column": op1_col,
        "suggested_operation": op1_op,
        "suggested_filters": op1_filters,
        "recommended_is_ratio": is_ratio,
        "has_filter_hint": len(op1_filters) > 0,
    }
    return proposal


def interpret_kpi_request(
    query: str,
    df: pd.DataFrame,
    metadata_profile: Optional[Dict[str, Any]] = None,
    mode: str = "standard",
) -> Dict[str, Any]:
    """Inspect dataset metadata and provide strictly consultative AI recommendations for KPI configuration.
    
    Guarantees:
    - Never automatically marks formulas as approved.
    - Inspects real dataset columns, types, uniqueness, and distinct values.
    - For ambiguous or critical business logic (e.g. Active Employees), explicitly asks user confirmation.
    - Explains limitations (e.g. single-snapshot data grain vs historical headcount).
    """
    if metadata_profile is None:
        metadata_profile = generate_metadata_profile(df)

    cols = df.columns.tolist()
    q_lower = query.lower().strip()
    obs_cols = metadata_profile["observed_facts"]["columns"]
    cand_keys = metadata_profile["candidate_interpretations"]["entity_keys"]
    cand_status = metadata_profile["candidate_interpretations"]["status_fields"]
    cand_measures = metadata_profile["candidate_interpretations"]["measures"]
    row_count = len(df)

    # 1. Identify primary entity key and evaluate grain & uniqueness
    primary_key_col = cand_keys[0]["column"] if cand_keys else (cols[0] if cols else "")
    primary_key_meta = next((c for c in obs_cols if c["name"] == primary_key_col), None)
    is_key_unique = primary_key_meta["is_unique"] if primary_key_meta else False
    key_distinct_count = primary_key_meta["distinct_count"] if primary_key_meta else row_count

    if is_key_unique:
        grain_explanation = f"Primary entity key '{primary_key_col}' is strictly unique ({key_distinct_count} distinct across {row_count} rows). Each row represents exactly 1 entity."
    else:
        grain_explanation = f"Column '{primary_key_col}' has repeating entries ({key_distinct_count} unique across {row_count} rows). Multiple event/transaction rows exist per entity."

    # 2. Collect all status/categorical candidate columns and their real values
    status_cols_summary = []
    for s in cand_status:
        scol = s["column"]
        vals = [str(x) for x in df[scol].dropna().unique().tolist()[:8]]
        status_cols_summary.append({
            "column": scol,
            "unique_values": vals,
            "count": len(vals)
        })

    # 2b. Scan categorical values mentioned directly in the user's query (e.g., "Female", "Sales")
    detected_filter_matches = _detect_query_filter_matches(query, df, obs_cols)
    detected_filters = [
        {"column": m["column"], "operator": m["operator"], "value": m["value"], "logic": m.get("logic", "AND")}
        for m in detected_filter_matches
    ]

    # Advanced Mode KPI Interpreter (untouched Standard Mode when mode != 'advanced')
    if (mode or "standard").lower() == "advanced":
        adv_proposal = interpret_advanced_kpi_request(
            query=query,
            df=df,
            metadata_profile=metadata_profile,
            primary_key_col=primary_key_col,
            detected_filters=detected_filters,
            grain_explanation=grain_explanation,
        )
        if adv_proposal is not None:
            return adv_proposal

    # Base proposal template
    proposal: Dict[str, Any] = {
        "kpi_name": query.strip().title(),
        "query": query,
        "status": "draft",  # Always draft - AI recommends, user decides!
        "approved": False,
        "formula_structure": "simple_aggregation",
        "recommended_formula": "distinct_count",
        "formula_options": ["distinct_count", "count", "sum", "average", "ratio_percentage"],
        "field_mappings": {"entity_column": primary_key_col},
        "filters": [],
        "operand_1": {
            "source_table": "active_dataset",
            "column": primary_key_col,
            "operation": "distinct_count",
            "filters": []
        },
        "operand_2": None,
        "multiplier": 100.0,
        "units": "count",
        "precision": 0,
        "plain_language_formula": f"Distinct count of '{primary_key_col}'",
        "ai_discovery_summary": "",
        "candidate_approaches": [],
        "clarification_questions": [],
        "known_limitations": [],
        "grain_context": grain_explanation
    }

    # =========================================================================
    # Pattern 1: Active Entities (Active Employees, Active Customers, Active Accounts)
    # =========================================================================
    if any(k in q_lower for k in ["active", "current", "employed", "headcount active"]):
        # Find all relevant status/attrition columns
        status_cols = [c for c in cols if any(k in c.lower() for k in ["status", "state", "employment"])]
        attrition_cols = [c for c in cols if any(k in c.lower() for k in ["attrition", "churn", "exit", "left"])]
        candidate_field = status_cols[0] if status_cols else (attrition_cols[0] if attrition_cols else (cand_status[0]["column"] if cand_status else None))

        discovery_parts = [f"I inspected the working dataset ({row_count} rows)."]
        if primary_key_col:
            discovery_parts.append(f"Identified entity identifier '{primary_key_col}' ({key_distinct_count} unique).")
        
        found_fields = []
        if attrition_cols:
            found_fields.extend(attrition_cols)
        if status_cols:
            found_fields.extend(status_cols)
        found_fields = list(dict.fromkeys(found_fields))  # deduplicate

        if found_fields:
            discovery_parts.append(f"Found status indicators: {', '.join([f'`{f}`' for f in found_fields])}.")

        clarifications = []
        approaches = []

        if candidate_field and candidate_field in df.columns:
            actual_vals = [str(x) for x in df[candidate_field].dropna().unique().tolist()]
            discovery_parts.append(f"In column '{candidate_field}', observed values are: {actual_vals}.")

            # If column is Attrition with Yes/No
            if "attrition" in candidate_field.lower():
                discovery_parts.append(
                    f"Notice: In '{candidate_field}', 'No' represents individuals who have NOT departed (the active workforce), whereas 'Yes' indicates departed individuals. The AI does not assume without your confirmation."
                )
                clarifications.append(
                    f"In column '{candidate_field}', please confirm whether '{actual_vals[0] if 'no' in actual_vals[0].lower() else ('No' if 'No' in actual_vals else actual_vals[0])}' represents active employees in your business."
                )

                recommended_val = "No" if "No" in actual_vals else actual_vals[0]
                
                approaches.append({
                    "id": "attrition_no",
                    "title": f"Distinct Count where {candidate_field} = '{recommended_val}'",
                    "description": f"Counts distinct '{primary_key_col}' where '{candidate_field}' equals '{recommended_val}' (current active individuals).",
                    "formula_structure": "simple_aggregation",
                    "operand_1": {
                        "source_table": "active_dataset",
                        "column": primary_key_col,
                        "operation": "distinct_count",
                        "filters": [{"column": candidate_field, "operator": "equals", "value": recommended_val, "logic": "AND"}]
                    },
                    "units": "Employees" if "emp" in primary_key_col.lower() else "count",
                    "precision": 0
                })
            else:
                # General status column (e.g. Active, Exited, Leave)
                active_match = next((v for v in actual_vals if any(a in v.lower() for a in ["active", "current", "employed", "open", "live"])), actual_vals[0])
                discovery_parts.append(
                    f"Observed categories in '{candidate_field}': {actual_vals}. Candidate active status is '{active_match}'."
                )
                clarifications.append(
                    f"Please confirm which value(s) in '{candidate_field}' represent the active population ({', '.join(actual_vals)})."
                )
                approaches.append({
                    "id": "status_active",
                    "title": f"Distinct Count where {candidate_field} = '{active_match}'",
                    "description": f"Counts distinct '{primary_key_col}' where '{candidate_field}' equals '{active_match}'.",
                    "formula_structure": "simple_aggregation",
                    "operand_1": {
                        "source_table": "active_dataset",
                        "column": primary_key_col,
                        "operation": "distinct_count",
                        "filters": [{"column": candidate_field, "operator": "equals", "value": active_match, "logic": "AND"}]
                    },
                    "units": "Employees" if "emp" in primary_key_col.lower() else "count",
                    "precision": 0
                })
        else:
            discovery_parts.append("No explicit status or attrition column was detected. Please select a filter column or calculate total records.")
            clarifications.append("Could not locate a status column. Which field designates active vs. inactive entities?")

        chosen_approach = approaches[0] if approaches else None
        filter_col = candidate_field if candidate_field else ""
        filter_val = chosen_approach["operand_1"]["filters"][0]["value"] if chosen_approach and chosen_approach["operand_1"]["filters"] else ""

        proposal.update({
            "status": "needs_clarification",
            "interpretation": f"Proposed active entity calculation filtering on {filter_col} = '{filter_val}'. User confirmation required.",
            "ai_discovery_summary": " ".join(discovery_parts),
            "formula_structure": "simple_aggregation",
            "recommended_formula": "conditional_count",
            "formula_options": ["conditional_count", "distinct_count", "count"],
            "field_mappings": {
                "entity_column": primary_key_col,
                "filter_column": filter_col,
                "filter_value": filter_val
            },
            "filters": [{"column": filter_col, "operator": "equals", "value": filter_val}] if filter_col else [],
            "operand_1": chosen_approach["operand_1"] if chosen_approach else {
                "source_table": "active_dataset",
                "column": primary_key_col,
                "operation": "distinct_count",
                "filters": []
            },
            "units": "Employees" if any(k in q_lower for k in ["emp", "worker", "staff", "headcount"]) else "count",
            "precision": 0,
            "candidate_approaches": approaches,
            "clarification_questions": clarifications,
            "plain_language_formula": build_plain_language_formula(
                "simple_aggregation",
                primary_key_col,
                "distinct_count",
                [{"column": filter_col, "operator": "equals", "value": filter_val}] if filter_col and filter_val else []
            )
        })
        return _attach_guided_hints(proposal, df)

    # =========================================================================
    # Pattern 2: Total Entities (Total Employees, Total Customers, Headcount, Total Orders)
    # =========================================================================
    if any(k in q_lower for k in ["total", "count", "headcount", "number of", "volume"]) and not any(k in q_lower for k in ["sales", "revenue", "salary", "rate", "cost", "price", "avg", "average"]):
        filter_desc = (
            f" Filtered by {', '.join([f'{f['column']} = {f['value']}' for f in detected_filters])}."
            if detected_filters else ""
        )
        discovery = (
            f"I inspected the dataset ({row_count} rows). Located identifier '{primary_key_col}' ({key_distinct_count} distinct). "
            f"{grain_explanation}{filter_desc}"
        )

        unit_label = "Employees" if any(k in q_lower for k in ["emp", "headcount", "staff"]) else "count"
        rec_formula = "conditional_count" if detected_filters else ("distinct_count" if is_key_unique or key_distinct_count > 0 else "count")

        proposal.update({
            "status": "draft",
            "interpretation": f"Count unique entities identified by '{primary_key_col}'{' matching your filter' if detected_filters else ''}.",
            "ai_discovery_summary": discovery,
            "formula_structure": "simple_aggregation",
            "recommended_formula": rec_formula,
            "formula_options": ["distinct_count", "count"],
            "field_mappings": {
                "entity_column": primary_key_col,
                **({"filter_column": detected_filters[0]["column"], "filter_value": detected_filters[0]["value"]} if detected_filters else {})
            },
            "filters": detected_filters,
            "operand_1": {
                "source_table": "active_dataset",
                "column": primary_key_col,
                "operation": "distinct_count",
                "filters": detected_filters
            },
            "units": unit_label,
            "precision": 0,
            "candidate_approaches": [
                {
                    "id": "distinct_entities",
                    "title": f"Distinct Count of '{primary_key_col}'" + (f" ({detected_filters[0]['column']} = '{detected_filters[0]['value']}')" if detected_filters else ""),
                    "description": f"Deduplicates multiple records and counts unique entities ({key_distinct_count} unique).",
                    "formula_structure": "simple_aggregation",
                    "operand_1": {"source_table": "active_dataset", "column": primary_key_col, "operation": "distinct_count", "filters": detected_filters},
                    "units": unit_label,
                    "precision": 0
                },
                {
                    "id": "row_count",
                    "title": "Total Record / Row Count",
                    "description": f"Counts all matching raw rows ({row_count} rows total).",
                    "formula_structure": "simple_aggregation",
                    "operand_1": {"source_table": "active_dataset", "column": primary_key_col, "operation": "count", "filters": detected_filters},
                    "units": "records",
                    "precision": 0
                }
            ],
            "clarification_questions": [] if is_key_unique else [
                f"Column '{primary_key_col}' has duplicate rows ({key_distinct_count} distinct vs {row_count} total). Confirm if you wish to count unique entities or raw rows."
            ],
            "plain_language_formula": build_plain_language_formula("simple_aggregation", primary_key_col, "distinct_count", detected_filters)
        })
        return _attach_guided_hints(proposal, df)

    # =========================================================================
    # Pattern 3: Ratios, Percentages, Attrition Rate, Churn Rate, Turnover Rate, Conversion Rate
    # =========================================================================
    if any(k in q_lower for k in ["attrition", "churn", "turnover", "rate", "percentage", "ratio", "conversion", "retention"]):
        # Find candidate event/status column
        status_col = None
        for s in cand_status:
            if any(k in s["column"].lower() for k in ["attrition", "churn", "exit", "status", "stage", "outcome"]):
                status_col = s["column"]
                break
        if not status_col and cand_status:
            status_col = cand_status[0]["column"]

        actual_vals = [str(x) for x in df[status_col].dropna().unique().tolist()] if status_col and status_col in df.columns else []
        leaver_val = next((v for v in actual_vals if any(l in v.lower() for l in ["yes", "exited", "terminated", "churned", "1", "left"])), actual_vals[0] if actual_vals else "Yes")

        extra_filters = [f for f in detected_filters if f["column"] != status_col]
        num_filters = ([{"column": status_col, "operator": "equals", "value": leaver_val, "logic": "AND"}] if status_col else []) + extra_filters

        discovery = (
            f"I identified '{query}' as a Ratio/Percentage KPI. Found entity identifier '{primary_key_col}' ({key_distinct_count} unique) "
            f"and status column '{status_col}' with values {actual_vals}."
        )

        known_limits = [
            "Dataset grain limitation: This dataset represents a static snapshot. Historical opening and average headcount are not recorded; formula recommends leavers divided by distinct workforce in the dataset."
        ]

        approaches = [
            {
                "id": "leavers_over_distinct_headcount",
                "title": f"Percentage: Leavers ({status_col} = '{leaver_val}') ÷ Total Distinct Entities × 100",
                "description": f"Calculates rate of departed entities over the total distinct entities observed in the dataset ({key_distinct_count} distinct).",
                "formula_structure": "ratio_percentage",
                "operand_1": {
                    "source_table": "active_dataset",
                    "column": primary_key_col,
                    "operation": "distinct_count",
                    "filters": num_filters
                },
                "operand_2": {
                    "source_table": "active_dataset",
                    "column": primary_key_col,
                    "operation": "distinct_count",
                    "filters": extra_filters
                },
                "multiplier": 100.0,
                "units": "percentage",
                "precision": 1
            },
            {
                "id": "leavers_over_total_records",
                "title": f"Percentage: Leavers ({status_col} = '{leaver_val}') ÷ Total Dataset Rows × 100",
                "description": f"Calculates departed event rows over total raw records ({row_count} rows).",
                "formula_structure": "ratio_percentage",
                "operand_1": {
                    "source_table": "active_dataset",
                    "column": primary_key_col,
                    "operation": "count",
                    "filters": num_filters
                },
                "operand_2": {
                    "source_table": "active_dataset",
                    "column": primary_key_col,
                    "operation": "count",
                    "filters": extra_filters
                },
                "multiplier": 100.0,
                "units": "percentage",
                "precision": 1
            },
            {
                "id": "leavers_count_only",
                "title": f"Count Only: {status_col} = '{leaver_val}'",
                "description": f"Counts how many unique '{primary_key_col}' have '{status_col}' = '{leaver_val}' as a plain number.",
                "formula_structure": "simple_aggregation",
                "operand_1": {
                    "source_table": "active_dataset",
                    "column": primary_key_col,
                    "operation": "distinct_count",
                    "filters": num_filters
                },
                "units": "Employees" if "emp" in primary_key_col.lower() else "count",
                "precision": 0
            }
        ]

        denom_options = [
            {"id": "distinct_headcount", "label": f"Distinct Total Entities ({key_distinct_count} entities)", "description": "Leavers divided by distinct unique entities."},
            {"id": "total_records", "label": f"Total Dataset Records ({row_count} rows)", "description": "Leavers divided by total records observed in dataset."}
        ]

        proposal.update({
            "status": "needs_clarification",
            "interpretation": f"Ratio formula: ({status_col} = '{leaver_val}' ÷ Total Headcount) × 100%.",
            "ai_discovery_summary": discovery,
            "formula_structure": "ratio_percentage",
            "recommended_formula": "rate_frequency",
            "formula_options": ["rate_frequency", "ratio_percentage", "distinct_count"],
            "field_mappings": {
                "entity_column": primary_key_col,
                "event_column": status_col,
                "event_value": leaver_val,
                "filter_column": status_col,
                "filter_value": leaver_val,
                "denominator_type": "distinct_headcount"
            },
            "filters": num_filters,
            "operand_1": approaches[0]["operand_1"],
            "operand_2": approaches[0]["operand_2"],
            "multiplier": 100.0,
            "units": "percentage",
            "precision": 1,
            "candidate_approaches": approaches,
            "candidate_denominators": denom_options,
            "known_limitations": known_limits,
            "clarification_questions": [
                f"In '{status_col}', please confirm if '{leaver_val}' represents departing entities.",
                "Choose whether you want Attrition Rate (%) or just the Count of departed employees."
            ],
            "plain_language_formula": build_plain_language_formula(
                "ratio_percentage",
                primary_key_col,
                "distinct_count",
                num_filters,
                primary_key_col,
                "distinct_count",
                extra_filters,
                multiplier=100.0
            )
        })
        return _attach_guided_hints(proposal, df)

    # =========================================================================
    # Pattern 3B: Filtered Entity / Group Count (e.g., "Female Employees", "Sales Staff")
    # =========================================================================
    is_measure_intent = any(k in q_lower for k in [
        "avg", "average", "mean", "sum", "salary", "income", "pay", "compensation",
        "revenue", "amount", "price", "cost", "spend", "profit", "bonus", "age",
        "tenure", "min", "max", "lowest", "highest"
    ])
    if detected_filters and not is_measure_intent:
        first_flt = detected_filter_matches[0]
        f_col = first_flt["column"]
        f_val = first_flt["value"]
        sample_vals = first_flt.get("all_values", [])
        unit_label = "Employees" if any(k in q_lower for k in ["emp", "staff", "worker", "people"]) or "emp" in primary_key_col.lower() else "count"

        approaches = [
            {
                "id": "filtered_entity_count",
                "title": f"Count Unique '{primary_key_col}' where {f_col} = '{f_val}'",
                "description": f"Counts unique entities in '{primary_key_col}' matching {', '.join([f'{f['column']} = {f['value']}' for f in detected_filters])}.",
                "formula_structure": "simple_aggregation",
                "operand_1": {
                    "source_table": "active_dataset",
                    "column": primary_key_col,
                    "operation": "distinct_count",
                    "filters": detected_filters
                },
                "units": unit_label,
                "precision": 0
            },
            {
                "id": "filtered_entity_share_pct",
                "title": f"Percentage (%) where {f_col} = '{f_val}' out of Total",
                "description": f"Calculates what percentage of all '{primary_key_col}' have {f_col} = '{f_val}'.",
                "formula_structure": "ratio_percentage",
                "operand_1": {
                    "source_table": "active_dataset",
                    "column": primary_key_col,
                    "operation": "distinct_count",
                    "filters": detected_filters
                },
                "operand_2": {
                    "source_table": "active_dataset",
                    "column": primary_key_col,
                    "operation": "distinct_count",
                    "filters": []
                },
                "multiplier": 100.0,
                "units": "percentage",
                "precision": 1
            }
        ]

        discovery = (
            f"Found value '{f_val}' inside column '{f_col}' (values: {sample_vals}). "
            f"Suggested count using entity ID '{primary_key_col}' with filter {f_col} = '{f_val}'."
        )

        proposal.update({
            "status": "draft",
            "interpretation": f"Count unique '{primary_key_col}' where {f_col} = '{f_val}'.",
            "ai_discovery_summary": discovery,
            "formula_structure": "simple_aggregation",
            "recommended_formula": "conditional_count",
            "formula_options": ["distinct_count", "count", "ratio_percentage"],
            "field_mappings": {
                "entity_column": primary_key_col,
                "filter_column": f_col,
                "filter_value": f_val,
            },
            "filters": detected_filters,
            "operand_1": approaches[0]["operand_1"],
            "operand_2": None,
            "units": unit_label,
            "precision": 0,
            "candidate_approaches": approaches,
            "clarification_questions": [
                f"Confirm if you want a headcount number or % share for {f_col} = '{f_val}'."
            ],
            "plain_language_formula": build_plain_language_formula(
                "simple_aggregation", primary_key_col, "distinct_count", detected_filters
            )
        })
        return _attach_guided_hints(proposal, df)

    # =========================================================================
    # Pattern 4: Averages, Sums, Financial & Operational Measures (Sales, Revenue, Salary, etc.)
    # =========================================================================
    is_avg = any(k in q_lower for k in ["avg", "average", "mean"])
    is_sum = any(k in q_lower for k in ["sum", "total", "sales", "revenue", "salary", "spend", "cost", "amount", "profit"])
    is_min = "min" in q_lower or "lowest" in q_lower
    is_max = "max" in q_lower or "highest" in q_lower

    # Exclude constant numeric columns (e.g., EmployeeCount = 1) unless explicitly requested
    usable_measures = []
    for m in cand_measures:
        m_name = m["column"]
        m_meta = next((c for c in obs_cols if c["name"] == m_name), None)
        stats = m_meta.get("stats", {}) if m_meta else {}
        is_constant = stats.get("min") is not None and stats.get("min") == stats.get("max")
        if is_constant and m_name.lower() not in q_lower:
            continue
        usable_measures.append(m_name)
    if not usable_measures:
        usable_measures = [m["column"] for m in cand_measures]

    matched_measure, conf, candidates = fuzzy_match_column(q_lower, usable_measures)
    if not matched_measure and usable_measures:
        matched_measure = usable_measures[0]

    if matched_measure:
        op = "average" if is_avg else ("min" if is_min else ("max" if is_max else "sum"))
        unit_type = "currency" if any(k in matched_measure.lower() for k in ["salary", "sales", "revenue", "price", "cost", "amount", "bonus", "spend", "income", "profit", "margin"]) else "number"
        currency_sym = detect_currency_symbol(cols) if (mode or "standard").lower() == "advanced" else "$"
        measure_meta = next((c for c in obs_cols if c["name"] == matched_measure), None)
        stats = measure_meta.get("stats", {}) if measure_meta else {}

        discovery = (
            f"I inspected the dataset and identified numerical measure '{matched_measure}' (min: {stats.get('min')}, max: {stats.get('max')}, mean: {stats.get('mean')}). "
            f"Suitable operation: {op.upper()}."
        )

        proposal.update({
            "status": "draft",
            "interpretation": f"Compute {op.upper()} of numerical column '{matched_measure}'.",
            "ai_discovery_summary": discovery,
            "formula_structure": "simple_aggregation",
            "recommended_formula": op,
            "formula_options": ["sum", "average", "min", "max"],
            "field_mappings": {"measure_column": matched_measure, "currency_symbol": currency_sym},
            "filters": detected_filters,
            "operand_1": {
                "source_table": "active_dataset",
                "column": matched_measure,
                "operation": op,
                "filters": detected_filters
            },
            "units": unit_type,
            "precision": 2 if unit_type == "currency" else 1,
            "candidate_approaches": [
                {
                    "id": f"{op}_{matched_measure}",
                    "title": f"{op.upper()} of '{matched_measure}'",
                    "description": f"Calculates {op} across valid numerical values in '{matched_measure}'.",
                    "formula_structure": "simple_aggregation",
                    "operand_1": {"source_table": "active_dataset", "column": matched_measure, "operation": op, "filters": detected_filters},
                    "units": unit_type,
                    "precision": 2 if unit_type == "currency" else 1
                }
            ],
            "clarification_questions": [] if conf >= 0.8 else [
                f"Matched to numerical column '{matched_measure}' (confidence {int(conf*100)}%). Confirm if this is the correct field."
            ],
            "plain_language_formula": build_plain_language_formula("simple_aggregation", matched_measure, op, detected_filters)
        })
        return _attach_guided_hints(proposal, df)

    # Fallback generic discovery
    proposal.update({
        "status": "draft",
        "ai_discovery_summary": f"Inspected working dataset ({row_count} rows, {len(cols)} columns). Identifier '{primary_key_col}' ({key_distinct_count} distinct). Please configure the source column, operation, and optional filters.",
        "candidate_approaches": [
            {
                "id": "distinct_count_primary",
                "title": f"Distinct Count of '{primary_key_col}'",
                "description": f"Counts unique entries in '{primary_key_col}'.",
                "formula_structure": "simple_aggregation",
                "operand_1": {"source_table": "active_dataset", "column": primary_key_col, "operation": "distinct_count", "filters": detected_filters},
                "units": "count",
                "precision": 0
            }
        ]
    })
    return _attach_guided_hints(proposal, df)


def apply_filter_condition(series: pd.Series, operator: str, value: Any, values: Optional[List[Any]] = None) -> pd.Series:
    """Evaluate a single filter condition deterministically with robust type casting."""
    op = operator.lower().strip()
    
    # Null / Not Null checks
    if op in ["is_null", "is_empty", "null", "blank"]:
        return series.isna() | (series.astype(str).str.strip() == "")
    if op in ["is_not_null", "not_null", "not_blank", "present"]:
        return series.notna() & (series.astype(str).str.strip() != "")

    # In-list / Not-in-list checks
    if op in ["in", "in_list"]:
        target_vals = values if (values is not None and len(values) > 0) else [value]
        target_vals_clean = [str(x).strip().lower() for x in target_vals]
        return series.astype(str).str.strip().str.lower().isin(target_vals_clean)

    if op in ["not_in", "not_in_list"]:
        target_vals = values if (values is not None and len(values) > 0) else [value]
        target_vals_clean = [str(x).strip().lower() for x in target_vals]
        return ~series.astype(str).str.strip().str.lower().isin(target_vals_clean)

    # Numeric comparisons
    if pd.api.types.is_numeric_dtype(series):
        try:
            num_val = float(value)
            s_num = pd.to_numeric(series, errors="coerce")
            if op in ["equals", "==", "eq"]:
                return s_num == num_val
            elif op in ["not_equals", "!=", "neq"]:
                return s_num != num_val
            elif op in ["greater_than", ">", "gt"]:
                return s_num > num_val
            elif op in ["less_than", "<", "lt"]:
                return s_num < num_val
            elif op in ["greater_than_or_equal", ">=", "gte"]:
                return s_num >= num_val
            elif op in ["less_than_or_equal", "<=", "lte"]:
                return s_num <= num_val
        except (ValueError, TypeError):
            pass

    # String equality fallback
    s_str = series.astype(str).str.strip().str.lower()
    val_str = str(value).strip().lower()

    if op in ["equals", "==", "eq"]:
        return s_str == val_str
    elif op in ["not_equals", "!=", "neq"]:
        return s_str != val_str
    elif op in ["contains", "like"]:
        return s_str.str.contains(val_str, na=False, regex=False)
    elif op in ["not_contains"]:
        return ~s_str.str.contains(val_str, na=False, regex=False)
    elif op in ["starts_with"]:
        return s_str.str.startswith(val_str, na=False)
    elif op in ["ends_with"]:
        return s_str.str.endswith(val_str, na=False)
    else:
        return s_str == val_str


def filter_dataframe_safely(df: pd.DataFrame, filters: List[Dict[str, Any]]) -> Tuple[pd.DataFrame, List[str]]:
    """Apply multiple filter conditions with AND/OR logic support and dataset value validation."""
    if not filters:
        return df, []

    warnings: List[str] = []
    current_mask: Optional[pd.Series] = None

    for idx, flt in enumerate(filters):
        col = flt.get("column")
        if not col or col not in df.columns:
            continue

        op = flt.get("operator", "equals")
        val = flt.get("value")
        vals = flt.get("values", [])
        logic = flt.get("logic", "AND").upper()

        # Validate that the filter value genuinely exists in dataset for categorical columns
        if op in ["equals", "=="] and val is not None and str(val).strip() != "":
            actual_unique = df[col].dropna().astype(str).str.strip().str.lower().unique().tolist()
            if str(val).strip().lower() not in actual_unique:
                warnings.append(f"Filter value '{val}' was not found in dataset column '{col}'. This condition matches 0 rows.")

        cond_mask = apply_filter_condition(df[col], op, val, vals)

        if current_mask is None:
            current_mask = cond_mask
        else:
            if logic == "OR":
                current_mask = current_mask | cond_mask
            else:
                current_mask = current_mask & cond_mask

    if current_mask is not None:
        filtered_df = df[current_mask]
    else:
        filtered_df = df

    return filtered_df, warnings


def execute_kpi_calculation(
    df: pd.DataFrame,
    formula_spec: Dict[str, Any],
    approved: bool = False,
    preview: bool = False
) -> Dict[str, Any]:
    """Execute KPI formula deterministically against the dataframe.
    
    Invariants:
    - Calculation for final validation is strictly blocked unless approved == True.
    - Preview mode (preview == True) calculates the result clearly flagged as unapproved preview.
    - Division by zero is safely prevented (returns 0.0 with explicit warning).
    - Full provenance tracking.
    """
    if not approved and not preview:
        raise FormulaExecutionError("Calculation authorization denied: KPI definition requires explicit user approval before final validation.")

    # Determine formula structure
    formula_structure = formula_spec.get("formula_structure")
    formula_type = formula_spec.get("formula", formula_spec.get("recommended_formula", "distinct_count"))
    if not formula_structure:
        if formula_type in ["ratio_percentage", "rate_frequency"]:
            formula_structure = "ratio_percentage"
        else:
            formula_structure = "simple_aggregation"

    mappings = formula_spec.get("field_mappings", {})
    units = formula_spec.get("units", "count")
    precision = int(formula_spec.get("precision", 2 if units == "currency" else (1 if units == "percentage" else 0)))
    warnings: List[str] = []

    # Check for new structured operands or legacy format
    op1_spec = formula_spec.get("operand_1")
    op2_spec = formula_spec.get("operand_2")

    raw_value: float = 0.0
    matched_rows: int = 0
    denominator_rows: int = len(df)

    def _eval_operand(target_df: pd.DataFrame, col: Optional[str], op: str) -> float:
        if op == "distinct_count":
            return float(target_df[col].dropna().nunique()) if col and col in target_df.columns else float(len(target_df))
        if op == "count":
            return float(target_df[col].dropna().count()) if col and col in target_df.columns else float(len(target_df))
        if op in ("sum", "average", "min", "max", "median", "p90", "p95", "stddev"):
            if not col or col not in target_df.columns:
                return 0.0
            s_num = pd.to_numeric(target_df[col], errors="coerce").dropna()
            if s_num.empty:
                return 0.0
            if op == "sum":
                return float(s_num.sum())
            if op == "average":
                return float(s_num.mean())
            if op == "min":
                return float(s_num.min())
            if op == "max":
                return float(s_num.max())
            if op == "median":
                return float(s_num.median())
            if op == "p90":
                return float(s_num.quantile(0.90))
            if op == "p95":
                return float(s_num.quantile(0.95))
            if op == "stddev":
                return float(s_num.std(ddof=1)) if len(s_num) > 1 else 0.0
        return float(len(target_df))

    if formula_structure in ("margin_percentage", "roi_percentage", "derived_difference", "derived_product"):
        multiplier = float(formula_spec.get("multiplier", mappings.get("multiplier", 100.0 if "percentage" in formula_structure else 1.0)))
        col1 = (op1_spec or {}).get("column", mappings.get("measure_column"))
        op1_op = (op1_spec or {}).get("operation", "sum")
        flts1 = (op1_spec or {}).get("filters", formula_spec.get("filters", []))
        col2 = (op2_spec or {}).get("column", col1)
        op2_op = (op2_spec or {}).get("operation", "sum")
        flts2 = (op2_spec or {}).get("filters", flts1)

        df1, w1 = filter_dataframe_safely(df, flts1)
        df2, w2 = filter_dataframe_safely(df, flts2 if flts2 else flts1)
        warnings.extend(w1 + w2)
        matched_rows = len(df1)

        if formula_structure == "derived_product":
            if not col1 or not col2 or col1 not in df1.columns or col2 not in df1.columns:
                raise FormulaExecutionError("Missing numeric columns for product KPI.")
            s1 = pd.to_numeric(df1[col1], errors="coerce")
            s2 = pd.to_numeric(df1[col2], errors="coerce")
            raw_value = float((s1 * s2).dropna().sum())
        else:
            v1 = _eval_operand(df1, col1, op1_op)
            v2 = _eval_operand(df2, col2, op2_op)
            if formula_structure == "derived_difference":
                raw_value = v1 - v2
            elif formula_structure == "margin_percentage":
                if v1 == 0:
                    raw_value = 0.0
                    warnings.append("Revenue denominator is zero; evaluated to 0.0%.")
                else:
                    raw_value = round(((v1 - v2) / abs(v1)) * multiplier, 6)
            else:  # roi_percentage
                if v2 == 0:
                    raw_value = 0.0
                    warnings.append("Investment/Spend denominator is zero; evaluated to 0.0%.")
                else:
                    raw_value = round(((v1 - v2) / abs(v2)) * multiplier, 6)

        plain_formula = build_plain_language_formula(
            formula_structure,
            col1 or "",
            op1_op,
            flts1,
            col2 or "",
            op2_op,
            flts2,
            multiplier=multiplier,
        )

    elif formula_structure == "period_growth":
        multiplier = float(formula_spec.get("multiplier", 100.0))
        measure_col = (op1_spec or {}).get("column", mappings.get("measure_column"))
        measure_op = (op1_spec or {}).get("operation", "sum")
        flts = (op1_spec or {}).get("filters", formula_spec.get("filters", []))
        date_col = (op2_spec or {}).get("column", mappings.get("date_column"))

        filtered_df, flt_warns = filter_dataframe_safely(df, flts)
        warnings.extend(flt_warns)
        matched_rows = len(filtered_df)

        if not measure_col or measure_col not in filtered_df.columns or not date_col or date_col not in filtered_df.columns:
            raw_value = 0.0
            warnings.append("Period growth requires both a numeric measure column and a date/period column.")
        else:
            work = filtered_df[[date_col, measure_col]].copy()
            if not pd.api.types.is_datetime64_any_dtype(work[date_col]):
                work["_period_dt"] = pd.to_datetime(
                    work[date_col].apply(lambda v: parse_advanced_datetime(v, dayfirst=False)),
                    errors="coerce",
                )
            else:
                work["_period_dt"] = work[date_col]
            work["_val"] = pd.to_numeric(work[measure_col], errors="coerce")
            work = work.dropna(subset=["_period_dt", "_val"])

            if work.empty:
                raw_value = 0.0
                warnings.append("No valid dated numeric rows available for growth calculation.")
            else:
                agg_func = "mean" if measure_op == "average" else ("median" if measure_op == "median" else "sum")
                grouped = work.groupby("_period_dt")["_val"].agg(agg_func).sort_index()
                if len(grouped) < 2:
                    raw_value = 0.0
                    warnings.append("At least 2 distinct periods are required to compute period-over-period growth.")
                else:
                    prev_val = float(grouped.iloc[-2])
                    curr_val = float(grouped.iloc[-1])
                    if prev_val == 0:
                        raw_value = 0.0
                        warnings.append("Previous period value is zero; evaluated growth to 0.0%.")
                    else:
                        raw_value = round(((curr_val - prev_val) / abs(prev_val)) * multiplier, 6)
                        warnings.append(
                            f"Compared {grouped.index[-2].strftime('%Y-%m-%d')} ({prev_val:,.2f}) → {grouped.index[-1].strftime('%Y-%m-%d')} ({curr_val:,.2f})."
                        )

        plain_formula = build_plain_language_formula(
            "period_growth", measure_col or "", measure_op, flts, date_col or "", "period", []
        )

    elif formula_structure == "ratio_percentage":
        multiplier = float(formula_spec.get("multiplier", mappings.get("multiplier", 100.0)))
        
        # 1. Evaluate Numerator
        if op1_spec:
            num_col = op1_spec.get("column", mappings.get("entity_column"))
            num_op = op1_spec.get("operation", "distinct_count")
            num_filters = op1_spec.get("filters", formula_spec.get("filters", []))
        else:
            num_col = mappings.get("numerator_column", mappings.get("entity_column"))
            num_op = "distinct_count" if mappings.get("numerator_distinct", True) else "count"
            num_filters = formula_spec.get("filters", [])

        filtered_num_df, num_warns = filter_dataframe_safely(df, num_filters)
        warnings.extend(num_warns)
        matched_rows = len(filtered_num_df)
        num_val = _eval_operand(filtered_num_df, num_col, num_op)

        # 2. Evaluate Denominator
        if op2_spec:
            denom_col = op2_spec.get("column", mappings.get("entity_column"))
            denom_op = op2_spec.get("operation", "distinct_count")
            denom_filters = op2_spec.get("filters", [])
            filtered_denom_df, denom_warns = filter_dataframe_safely(df, denom_filters)
            warnings.extend(denom_warns)
            denominator_rows = len(filtered_denom_df)
            denom_val = _eval_operand(filtered_denom_df, denom_col, denom_op)
        else:
            # Legacy denominator handling
            denom_type = mappings.get("denominator_type", "total_records")
            denom_col = mappings.get("denominator_column", mappings.get("entity_column"))
            if denom_type == "distinct_headcount" and denom_col and denom_col in df.columns:
                denom_val = float(df[denom_col].dropna().nunique())
            else:
                denom_val = float(len(df))
            denominator_rows = len(df)

        # Division by zero safeguard
        if denom_val <= 0:
            raw_value = 0.0
            warnings.append("Denominator is zero (0 matching records). Evaluated to 0.0% to prevent division by zero.")
        else:
            raw_value = round((float(num_val) / denom_val) * multiplier, 6)

        plain_formula = build_plain_language_formula(
            "ratio_percentage",
            num_col or "",
            num_op,
            num_filters,
            (op2_spec.get("column") if op2_spec else denom_col) or num_col or "",
            (op2_spec.get("operation") if op2_spec else "distinct_count"),
            (op2_spec.get("filters") if op2_spec else []),
            multiplier=multiplier
        )

    else:
        # Simple Aggregation (Count, Distinct Count, Sum, Average, Min, Max, Median, P90, P95, StdDev)
        if op1_spec:
            target_col = op1_spec.get("column", mappings.get("entity_column", mappings.get("measure_column")))
            target_op = op1_spec.get("operation", formula_type)
            filters = op1_spec.get("filters", formula_spec.get("filters", []))
        else:
            target_col = mappings.get("entity_column", mappings.get("measure_column"))
            target_op = formula_type
            filters = formula_spec.get("filters", [])

        filtered_df, flt_warns = filter_dataframe_safely(df, filters)
        warnings.extend(flt_warns)
        matched_rows = len(filtered_df)

        if target_op == "distinct_count":
            if not target_col or target_col not in df.columns:
                target_col = df.columns[0]
            raw_value = float(filtered_df[target_col].dropna().nunique())

        elif target_op == "count":
            if target_col and target_col in df.columns:
                raw_value = float(filtered_df[target_col].dropna().count())
            else:
                raw_value = float(len(filtered_df))

        elif target_op in ["sum", "average", "min", "max", "median", "p90", "p95", "stddev"]:
            if not target_col or target_col not in df.columns:
                raise FormulaExecutionError(f"Missing required numerical measure column for '{target_op}': '{target_col}'.")
            series = pd.to_numeric(filtered_df[target_col], errors="coerce").dropna()
            if series.empty:
                raw_value = 0.0
                warnings.append(f"No valid numeric entries found in '{target_col}' matching criteria.")
            else:
                raw_value = _eval_operand(filtered_df, target_col, target_op)

        elif target_op == "conditional_count":
            raw_value = float(len(filtered_df))

        else:
            raw_value = float(len(filtered_df))

        plain_formula = build_plain_language_formula(
            "simple_aggregation",
            target_col or "",
            target_op,
            filters
        )

    # Format result string
    rounded_val = round(raw_value, precision) if precision > 0 else int(round(raw_value))
    currency_sym = mappings.get("currency_symbol") or "$"
    if units == "currency":
        if rounded_val < 0:
            formatted_display = f"-{currency_sym}{abs(rounded_val):,.{precision}f}"
        else:
            formatted_display = f"{currency_sym}{rounded_val:,.{precision}f}"
    elif units == "percentage":
        formatted_display = f"{rounded_val:.{precision}f}%"
    elif units == "x":
        formatted_display = f"{rounded_val:,.{precision}f}x"
    elif units in ["count", "number"]:
        formatted_display = f"{rounded_val:,}"
    else:
        # Custom unit (e.g. Employees, Orders, Units)
        formatted_display = f"{rounded_val:,} {units}" if precision == 0 else f"{rounded_val:,.{precision}f} {units}"

    calc_id = f"calc_{uuid.uuid4().hex[:8]}"
    is_preview = bool(preview and not approved)

    return {
        "calculation_id": calc_id,
        "status": "preview" if is_preview else "validated",
        "is_preview": is_preview,
        "raw_value": raw_value,
        "formatted_display": formatted_display,
        "units": units,
        "precision": precision,
        "formula_type": formula_type,
        "formula_structure": formula_structure,
        "plain_language_formula": plain_formula,
        "matched_rows": matched_rows,
        "total_dataset_rows": len(df),
        "denominator_rows": denominator_rows,
        "provenance": {
            "calculation_id": calc_id,
            "calculated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "approved": approved,
            "is_preview": is_preview,
            "formula_structure": formula_structure,
            "plain_language_formula": plain_formula,
            "matched_rows": matched_rows,
            "total_dataset_rows": len(df),
            "warnings": warnings
        },
        "warnings": warnings
    }
