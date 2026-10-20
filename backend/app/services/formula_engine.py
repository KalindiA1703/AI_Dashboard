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
            "max": f"Maximum of '{col}'"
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

    if formula_structure == "ratio_percentage" or (op2_col and op2_operation):
        num_str = format_op_desc(op1_col, op1_operation, op1_filters)
        denom_str = format_op_desc(op2_col or op1_col, op2_operation or "distinct_count", op2_filters or [])
        mult_str = f" × {int(multiplier) if multiplier == int(multiplier) else multiplier}%" if multiplier != 1.0 else ""
        return f"({num_str} ÷ {denom_str}){mult_str}"
    else:
        return format_op_desc(op1_col, op1_operation, op1_filters)


def interpret_kpi_request(
    query: str,
    df: pd.DataFrame,
    metadata_profile: Optional[Dict[str, Any]] = None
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
        return proposal

    # =========================================================================
    # Pattern 2: Total Entities (Total Employees, Total Customers, Headcount, Total Orders)
    # =========================================================================
    if any(k in q_lower for k in ["total", "count", "headcount", "number of", "volume"]) and not any(k in q_lower for k in ["sales", "revenue", "salary", "rate", "cost", "price", "avg", "average"]):
        discovery = (
            f"I inspected the dataset ({row_count} rows). Located identifier '{primary_key_col}' ({key_distinct_count} distinct). "
            f"{grain_explanation}"
        )
        
        unit_label = "Employees" if any(k in q_lower for k in ["emp", "headcount", "staff"]) else "count"
        
        proposal.update({
            "status": "draft",
            "interpretation": f"Count unique entities identified by '{primary_key_col}'.",
            "ai_discovery_summary": discovery,
            "formula_structure": "simple_aggregation",
            "recommended_formula": "distinct_count" if is_key_unique or key_distinct_count > 0 else "count",
            "formula_options": ["distinct_count", "count"],
            "field_mappings": {"entity_column": primary_key_col},
            "filters": [],
            "operand_1": {
                "source_table": "active_dataset",
                "column": primary_key_col,
                "operation": "distinct_count",
                "filters": []
            },
            "units": unit_label,
            "precision": 0,
            "candidate_approaches": [
                {
                    "id": "distinct_entities",
                    "title": f"Distinct Count of '{primary_key_col}'",
                    "description": f"Deduplicates multiple records and counts unique entities ({key_distinct_count} unique).",
                    "formula_structure": "simple_aggregation",
                    "operand_1": {"source_table": "active_dataset", "column": primary_key_col, "operation": "distinct_count", "filters": []},
                    "units": unit_label,
                    "precision": 0
                },
                {
                    "id": "row_count",
                    "title": "Total Record / Row Count",
                    "description": f"Counts all raw event rows ({row_count} rows total).",
                    "formula_structure": "simple_aggregation",
                    "operand_1": {"source_table": "active_dataset", "column": primary_key_col, "operation": "count", "filters": []},
                    "units": "records",
                    "precision": 0
                }
            ],
            "clarification_questions": [] if is_key_unique else [
                f"Column '{primary_key_col}' has duplicate rows ({key_distinct_count} distinct vs {row_count} total). Confirm if you wish to count unique entities or raw rows."
            ],
            "plain_language_formula": build_plain_language_formula("simple_aggregation", primary_key_col, "distinct_count", [])
        })
        return proposal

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
                "title": f"Leavers ({status_col} = '{leaver_val}') ÷ Total Distinct Entities × 100",
                "description": f"Calculates rate of departed entities over the total distinct entities observed in the dataset ({key_distinct_count} distinct).",
                "formula_structure": "ratio_percentage",
                "operand_1": {
                    "source_table": "active_dataset",
                    "column": primary_key_col,
                    "operation": "distinct_count",
                    "filters": [{"column": status_col, "operator": "equals", "value": leaver_val, "logic": "AND"}] if status_col else []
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
            },
            {
                "id": "leavers_over_total_records",
                "title": f"Leavers ({status_col} = '{leaver_val}') ÷ Total Dataset Rows × 100",
                "description": f"Calculates departed event rows over total raw records ({row_count} rows).",
                "formula_structure": "ratio_percentage",
                "operand_1": {
                    "source_table": "active_dataset",
                    "column": primary_key_col,
                    "operation": "count",
                    "filters": [{"column": status_col, "operator": "equals", "value": leaver_val, "logic": "AND"}] if status_col else []
                },
                "operand_2": {
                    "source_table": "active_dataset",
                    "column": primary_key_col,
                    "operation": "count",
                    "filters": []
                },
                "multiplier": 100.0,
                "units": "percentage",
                "precision": 1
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
            "filters": [{"column": status_col, "operator": "equals", "value": leaver_val}] if status_col else [],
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
                "Select your preferred denominator: Distinct total entities vs. Total raw rows."
            ],
            "plain_language_formula": build_plain_language_formula(
                "ratio_percentage",
                primary_key_col,
                "distinct_count",
                [{"column": status_col, "operator": "equals", "value": leaver_val}] if status_col else [],
                primary_key_col,
                "distinct_count",
                [],
                multiplier=100.0
            )
        })
        return proposal

    # =========================================================================
    # Pattern 4: Averages, Sums, Financial & Operational Measures (Sales, Revenue, Salary, etc.)
    # =========================================================================
    is_avg = any(k in q_lower for k in ["avg", "average", "mean"])
    is_sum = any(k in q_lower for k in ["sum", "total", "sales", "revenue", "salary", "spend", "cost", "amount", "profit"])
    is_min = "min" in q_lower or "lowest" in q_lower
    is_max = "max" in q_lower or "highest" in q_lower

    matched_measure, conf, candidates = fuzzy_match_column(q_lower, [m["column"] for m in cand_measures])
    if not matched_measure and cand_measures:
        matched_measure = cand_measures[0]["column"]

    if matched_measure:
        op = "average" if is_avg else ("min" if is_min else ("max" if is_max else "sum"))
        unit_type = "currency" if any(k in matched_measure.lower() for k in ["salary", "sales", "revenue", "price", "cost", "amount", "bonus", "spend"]) else "number"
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
            "field_mappings": {"measure_column": matched_measure},
            "filters": [],
            "operand_1": {
                "source_table": "active_dataset",
                "column": matched_measure,
                "operation": op,
                "filters": []
            },
            "units": unit_type,
            "precision": 2 if unit_type == "currency" else 1,
            "candidate_approaches": [
                {
                    "id": f"{op}_{matched_measure}",
                    "title": f"{op.upper()} of '{matched_measure}'",
                    "description": f"Calculates {op} across all valid numerical values in '{matched_measure}'.",
                    "formula_structure": "simple_aggregation",
                    "operand_1": {"source_table": "active_dataset", "column": matched_measure, "operation": op, "filters": []},
                    "units": unit_type,
                    "precision": 2 if unit_type == "currency" else 1
                }
            ],
            "clarification_questions": [] if conf >= 0.8 else [
                f"Matched to numerical column '{matched_measure}' (confidence {int(conf*100)}%). Confirm if this is the correct field."
            ],
            "plain_language_formula": build_plain_language_formula("simple_aggregation", matched_measure, op, [])
        })
        return proposal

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
                "operand_1": {"source_table": "active_dataset", "column": primary_key_col, "operation": "distinct_count", "filters": []},
                "units": "count",
                "precision": 0
            }
        ]
    })
    return proposal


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

    if formula_structure == "ratio_percentage":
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

        if num_op == "distinct_count":
            num_val = float(filtered_num_df[num_col].dropna().nunique()) if num_col and num_col in filtered_num_df.columns else float(len(filtered_num_df))
        elif num_op == "count":
            num_val = float(filtered_num_df[num_col].dropna().count()) if num_col and num_col in filtered_num_df.columns else float(len(filtered_num_df))
        elif num_op in ["sum", "average"]:
            s_num = pd.to_numeric(filtered_num_df[num_col], errors="coerce").dropna()
            num_val = float(s_num.sum() if num_op == "sum" else (s_num.mean() if not s_num.empty else 0.0))
        else:
            num_val = float(len(filtered_num_df))

        # 2. Evaluate Denominator
        if op2_spec:
            denom_col = op2_spec.get("column", mappings.get("entity_column"))
            denom_op = op2_spec.get("operation", "distinct_count")
            denom_filters = op2_spec.get("filters", [])
            filtered_denom_df, denom_warns = filter_dataframe_safely(df, denom_filters)
            warnings.extend(denom_warns)
            denominator_rows = len(filtered_denom_df)
            
            if denom_op == "distinct_count":
                denom_val = float(filtered_denom_df[denom_col].dropna().nunique()) if denom_col and denom_col in filtered_denom_df.columns else float(len(filtered_denom_df))
            elif denom_op == "count":
                denom_val = float(filtered_denom_df[denom_col].dropna().count()) if denom_col and denom_col in filtered_denom_df.columns else float(len(filtered_denom_df))
            elif denom_op in ["sum", "average"]:
                s_denom = pd.to_numeric(filtered_denom_df[denom_col], errors="coerce").dropna()
                denom_val = float(s_denom.sum() if denom_op == "sum" else (s_denom.mean() if not s_denom.empty else 0.0))
            else:
                denom_val = float(len(filtered_denom_df))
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
        # Simple Aggregation (Count, Distinct Count, Sum, Average, Min, Max)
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

        elif target_op in ["sum", "average", "min", "max"]:
            if not target_col or target_col not in df.columns:
                raise FormulaExecutionError(f"Missing required numerical measure column for '{target_op}': '{target_col}'.")
            series = pd.to_numeric(filtered_df[target_col], errors="coerce").dropna()
            if series.empty:
                raw_value = 0.0
                warnings.append(f"No valid numeric entries found in '{target_col}' matching criteria.")
            else:
                if target_op == "sum":
                    raw_value = float(series.sum())
                elif target_op == "average":
                    raw_value = float(series.mean())
                elif target_op == "min":
                    raw_value = float(series.min())
                elif target_op == "max":
                    raw_value = float(series.max())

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
    if units == "currency":
        formatted_display = f"${rounded_val:,.{precision}f}"
    elif units == "percentage":
        formatted_display = f"{rounded_val:.{precision}f}%"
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
