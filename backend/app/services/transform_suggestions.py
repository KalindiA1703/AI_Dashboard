"""Dataset-aware, plain-language transformation suggestions with real Before -> After examples."""

import re
from typing import Any, Dict, List

import pandas as pd

from app.services.complexity import YEAR_HEADER_RE, MONTH_HEADER_RE
from app.services.serialization import sanitize_for_json


def _fmt_num(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        return f"{int(round(val)):,}"
    return f"{val:,.2f}"


def generate_transform_suggestions(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Inspect dataset schema & values and return concise, high-value transformation suggestions."""
    suggestions: List[Dict[str, Any]] = []
    if df.empty or len(df.columns) == 0:
        return suggestions

    cols = list(df.columns)
    lower_cols = {c.lower(): c for c in cols}
    numeric_cols = [c for c in cols if pd.api.types.is_numeric_dtype(df[c])]

    # 1. Wide Year/Month Columns -> Reshape into Rows (only if >= 3 wide period columns exist)
    wide_cols = [
        c for c in cols
        if YEAR_HEADER_RE.match(str(c).strip()) or MONTH_HEADER_RE.match(str(c).strip())
    ]
    if len(wide_cols) >= 3:
        id_cols = [c for c in cols if c not in wide_cols]
        first_row = df.iloc[0]
        id_preview = str(first_row[id_cols[0]]) if id_cols else "Row 1"
        c0, c1 = wide_cols[0], wide_cols[1]
        v0, v1 = first_row[c0], first_row[c1]
        suggestions.append({
            "id": "suggest_unpivot_wide_periods",
            "title": f"Turn {len(wide_cols)} period columns ({c0}, {c1}...) into rows?",
            "why": "Right now each period is a separate column, so line charts cannot plot a continuous trend.",
            "before_example": f"{id_preview} | {c0}: {v0} | {c1}: {v1}",
            "after_example": f"{id_preview} | Period: {c0} | Value: {v0}  (and {c1} on next row)",
            "action": "unpivot_melt",
            "action_label": "Reshape into Rows",
            "params": {
                "id_vars": id_cols,
                "value_vars": wide_cols,
                "var_name": "Period",
                "value_name": "Value",
            },
        })

    # 2. Calculate Profit (only when both revenue-like and cost/spend-like numeric columns exist & Profit doesn't)
    rev_col = next(
        (c for c in numeric_cols if any(k in c.lower() for k in ("revenue", "sales", "income")) and "profit" not in c.lower()),
        None,
    )
    cost_col = next(
        (c for c in numeric_cols if any(k in c.lower() for k in ("cost", "spend", "expense")) and c != rev_col),
        None,
    )
    if rev_col and cost_col and "profit" not in lower_cols:
        valid_pairs = df[[rev_col, cost_col]].dropna()
        if not valid_pairs.empty:
            r_val = float(valid_pairs.iloc[0][rev_col])
            c_val = float(valid_pairs.iloc[0][cost_col])
            p_val = r_val - c_val
            suggestions.append({
                "id": "suggest_derive_profit",
                "title": "Create a 'Profit' column?",
                "why": f"Your sheet has {rev_col} and {cost_col}. Having Profit ready makes KPI cards and profit charts effortless.",
                "before_example": f"{rev_col}: {_fmt_num(r_val)}  |  {cost_col}: {_fmt_num(c_val)}",
                "after_example": f"Profit = {_fmt_num(p_val)}",
                "action": "derive_column",
                "action_label": "Create Profit Column",
                "params": {
                    "new_column": "Profit",
                    "operation": "subtract",
                    "col_a": rev_col,
                    "col_b": cost_col,
                },
            })

    # 3. Split Combined Text Column (e.g. "Mumbai, MH" -> 2 columns)
    for col in cols:
        if df[col].dtype != object and str(df[col].dtype) != "string":
            continue
        if any(k in col.lower() for k in ("id", "url", "email", "date", "period", "channel")):
            continue
        samples = df[col].dropna().astype(str).str.strip()
        samples = samples[samples != ""]
        if len(samples) < 3:
            continue
        head_vals = samples.head(100)
        for sep, new_names in ((", ", [f"{col}_Part1", f"{col}_Part2"]), (" - ", [f"{col}_Part1", f"{col}_Part2"])):
            matches = head_vals[head_vals.apply(lambda s: s.count(sep) == 1 and len(s) <= 45)]
            if len(matches) >= int(len(head_vals) * 0.7):
                sample_val = matches.iloc[0]
                p1, p2 = [x.strip() for x in sample_val.split(sep, 1)]
                if p1 and p2:
                    suggestions.append({
                        "id": f"suggest_split_{col}",
                        "title": f"Split '{col}' into 2 separate columns?",
                        "why": f"Values in '{col}' combine two pieces of info, so splitting makes filtering and grouping cleaner.",
                        "before_example": f'"{sample_val}"',
                        "after_example": f'"{p1}"  |  "{p2}"',
                        "action": "split_column",
                        "action_label": f"Split '{col}'",
                        "params": {
                            "column": col,
                            "delimiter": sep,
                            "new_columns": new_names,
                        },
                    })
                    break

    # 4. Cap Extreme Numeric Spikes (Winsorize 3x IQR)
    for col in numeric_cols:
        if any(col.lower().endswith(sfx) for sfx in ("id", "_id", "code", "key", "number", "num")):
            continue
        series = df[col].dropna()
        if len(series) < 10:
            continue
        q1 = float(series.quantile(0.25))
        q3 = float(series.quantile(0.75))
        iqr = q3 - q1
        if iqr <= 0:
            continue
        lower = q1 - 3.0 * iqr
        upper = q3 + 3.0 * iqr
        outliers = series[(series < lower) | (series > upper)]
        if not outliers.empty:
            extreme_val = float(outliers.iloc[0])
            capped_val = upper if extreme_val > upper else lower
            suggestions.append({
                "id": f"suggest_winsorize_{col}",
                "title": f"Smooth {len(outliers)} extreme spike(s) in '{col}'?",
                "why": f"Extreme spikes distort chart scales and averages. Capping keeps the row intact within normal range.",
                "before_example": f"{col}: {_fmt_num(extreme_val)}",
                "after_example": f"{col}: {_fmt_num(capped_val)} (capped safely)",
                "action": "winsorize_outliers",
                "action_label": f"Smooth '{col}' Spikes",
                "params": {"column": col, "method": "iqr", "iqr_factor": 3.0},
            })

    return sanitize_for_json(suggestions[:4])
