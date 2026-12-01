"""Structural ETL & Data Transformation actions integrated with checkpoint/undo (Phase 4)."""

from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd


class TransformationValidationError(Exception):
    """Raised when a structural transformation fails parameter or schema checks."""
    pass


def _unique_column_name(existing: List[str], desired: str) -> str:
    name = desired.strip()
    if not name:
        raise TransformationValidationError("New column name cannot be empty.")
    if name not in existing:
        return name
    k = 1
    while f"{name}_{k}" in existing:
        k += 1
    return f"{name}_{k}"


def execute_structural_transformation(
    df: pd.DataFrame,
    action: str,
    params: Dict[str, Any],
) -> Tuple[pd.DataFrame, int, str]:
    """Execute a structural DataFrame transformation deterministically."""
    if action == "rename_column":
        col = params.get("column")
        new_name = (params.get("new_name") or "").strip()
        if not col or col not in df.columns:
            raise TransformationValidationError(f"Column '{col}' not found.")
        if not new_name:
            raise TransformationValidationError("New column name cannot be empty.")
        if new_name != col and new_name in df.columns:
            raise TransformationValidationError(f"Column '{new_name}' already exists.")
        new_df = df.rename(columns={col: new_name})
        return new_df, len(new_df), f"Renamed column '{col}' to '{new_name}'."

    elif action == "drop_columns":
        cols = params.get("columns") or ([params["column"]] if params.get("column") else [])
        if not cols:
            raise TransformationValidationError("Select at least one column to drop.")
        missing = [c for c in cols if c not in df.columns]
        if missing:
            raise TransformationValidationError(f"Column(s) not found: {', '.join(missing)}")
        remaining = [c for c in df.columns if c not in cols]
        if not remaining:
            raise TransformationValidationError("Cannot drop all columns from dataset.")
        new_df = df[remaining].copy()
        return new_df, len(new_df), f"Dropped {len(cols)} column(s): {', '.join(cols)}."

    elif action == "split_column":
        col = params.get("column")
        delimiter = params.get("delimiter", ",")
        new_cols = params.get("new_columns") or []
        if not col or col not in df.columns:
            raise TransformationValidationError(f"Column '{col}' not found.")
        if delimiter == "":
            raise TransformationValidationError("Delimiter cannot be empty.")

        new_df = df.copy()
        split_df = new_df[col].fillna("").astype(str).str.split(delimiter, n=max(1, len(new_cols) - 1) if new_cols else 1, expand=True)
        num_parts = split_df.shape[1]
        assigned_names: List[str] = []
        existing_cols = list(new_df.columns)
        for idx in range(num_parts):
            desired = new_cols[idx].strip() if idx < len(new_cols) and str(new_cols[idx]).strip() else f"{col}_part{idx + 1}"
            unique_name = _unique_column_name(existing_cols, desired)
            existing_cols.append(unique_name)
            assigned_names.append(unique_name)
            new_df[unique_name] = split_df[idx].astype(str).str.strip().replace("", np.nan)

        return new_df, len(new_df), f"Split '{col}' by '{delimiter}' into {', '.join(assigned_names)}."

    elif action == "merge_columns":
        cols = params.get("columns") or []
        separator = params.get("separator", " ")
        new_col_raw = (params.get("new_column") or "").strip()
        if len(cols) < 2:
            raise TransformationValidationError("Select at least 2 columns to merge.")
        missing = [c for c in cols if c not in df.columns]
        if missing:
            raise TransformationValidationError(f"Column(s) not found: {', '.join(missing)}")
        new_col = _unique_column_name(list(df.columns), new_col_raw or "_".join(cols[:2]))

        new_df = df.copy()
        parts = [new_df[c].fillna("").astype(str).str.strip() for c in cols]
        merged = parts[0]
        for p in parts[1:]:
            merged = merged + separator + p
        new_df[new_col] = merged.str.strip(separator if separator else None).replace("", np.nan)
        return new_df, len(new_df), f"Merged {', '.join(cols)} into new column '{new_col}'."

    elif action == "unpivot_melt":
        id_vars = params.get("id_vars") or []
        value_vars = params.get("value_vars") or []
        var_name = (params.get("var_name") or "Period").strip() or "Period"
        value_name = (params.get("value_name") or "Value").strip() or "Value"
        if not value_vars:
            raise TransformationValidationError("Select at least one value column to unpivot.")
        for c in id_vars + value_vars:
            if c not in df.columns:
                raise TransformationValidationError(f"Column '{c}' not found.")
        if var_name in id_vars or value_name in id_vars or var_name == value_name:
            raise TransformationValidationError("Variable/Value names must be distinct from identifier columns.")

        new_df = df.melt(
            id_vars=id_vars,
            value_vars=value_vars,
            var_name=var_name,
            value_name=value_name,
        )
        return (
            new_df,
            len(new_df),
            f"Unpivoted {len(value_vars)} column(s) into long format ({len(df)} → {len(new_df)} rows).",
        )

    elif action == "winsorize_outliers":
        col = params.get("column")
        method = params.get("method", "iqr")
        if not col or col not in df.columns:
            raise TransformationValidationError(f"Column '{col}' not found.")
        if not pd.api.types.is_numeric_dtype(df[col]):
            raise TransformationValidationError(f"Column '{col}' must be numeric to cap outliers.")

        new_df = df.copy()
        series = new_df[col].dropna()
        if series.empty:
            return new_df, 0, f"Column '{col}' has no numeric values."

        if method == "percentile":
            lq = float(params.get("lower_q", 0.01))
            uq = float(params.get("upper_q", 0.99))
            lower_bound = float(series.quantile(lq))
            upper_bound = float(series.quantile(uq))
        else:
            q1 = float(series.quantile(0.25))
            q3 = float(series.quantile(0.75))
            iqr = q3 - q1
            factor = float(params.get("iqr_factor", 3.0))
            lower_bound = q1 - factor * iqr
            upper_bound = q3 + factor * iqr

        outlier_mask = new_df[col].notna() & ((new_df[col] < lower_bound) | (new_df[col] > upper_bound))
        affected = int(outlier_mask.sum())
        new_df[col] = new_df[col].clip(lower=lower_bound, upper=upper_bound)
        return (
            new_df,
            affected,
            f"Capped {affected} extreme outlier(s) in '{col}' to [{lower_bound:.2f}, {upper_bound:.2f}].",
        )

    elif action == "remove_outliers":
        col = params.get("column")
        factor = float(params.get("iqr_factor", 3.0))
        if not col or col not in df.columns:
            raise TransformationValidationError(f"Column '{col}' not found.")
        if not pd.api.types.is_numeric_dtype(df[col]):
            raise TransformationValidationError(f"Column '{col}' must be numeric.")

        series = df[col].dropna()
        if series.empty:
            return df.copy(), 0, f"Column '{col}' has no numeric values."
        q1 = float(series.quantile(0.25))
        q3 = float(series.quantile(0.75))
        iqr = q3 - q1
        lower_bound = q1 - factor * iqr
        upper_bound = q3 + factor * iqr
        keep_mask = df[col].isna() | ((df[col] >= lower_bound) & (df[col] <= upper_bound))
        new_df = df[keep_mask].copy()
        affected = len(df) - len(new_df)
        return new_df, affected, f"Removed {affected} outlier row(s) in '{col}'."

    elif action == "derive_column":
        new_col_raw = (params.get("new_column") or "").strip()
        op = params.get("operation", "subtract")
        col_a = params.get("col_a")
        col_b = params.get("col_b")
        const_val = params.get("constant")

        if not col_a or col_a not in df.columns:
            raise TransformationValidationError(f"Source column '{col_a}' not found.")
        if not pd.api.types.is_numeric_dtype(df[col_a]):
            raise TransformationValidationError(f"Column '{col_a}' must be numeric.")

        new_col = _unique_column_name(list(df.columns), new_col_raw)
        new_df = df.copy()
        a = pd.to_numeric(new_df[col_a], errors="coerce")

        if col_b:
            if col_b not in df.columns:
                raise TransformationValidationError(f"Second column '{col_b}' not found.")
            if not pd.api.types.is_numeric_dtype(df[col_b]):
                raise TransformationValidationError(f"Column '{col_b}' must be numeric.")
            b = pd.to_numeric(new_df[col_b], errors="coerce")
        elif const_val is not None and str(const_val).strip() != "":
            try:
                b = float(const_val)
            except ValueError:
                raise TransformationValidationError(f"Invalid numeric constant '{const_val}'.")
        else:
            raise TransformationValidationError("Provide either a second column or a numeric constant.")

        if op == "add":
            new_df[new_col] = a + b
        elif op == "subtract":
            new_df[new_col] = a - b
        elif op == "multiply":
            new_df[new_col] = a * b
        elif op == "divide":
            new_df[new_col] = np.where(b == 0, np.nan, a / b)
        elif op == "pct_ratio":
            new_df[new_col] = np.where(b == 0, np.nan, (a / b) * 100.0)
        else:
            raise TransformationValidationError(f"Unsupported arithmetic operation '{op}'.")

        return new_df, len(new_df), f"Created calculated column '{new_col}' ({col_a} {op} {col_b or const_val})."

    raise TransformationValidationError(f"Unknown transformation action '{action}'.")
