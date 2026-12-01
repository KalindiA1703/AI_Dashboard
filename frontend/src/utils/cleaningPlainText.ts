import type { CleaningAction, IssueStatus, QualityIssue } from "../types";

/**
 * Plain-language presentation and simplification helpers for non-technical users.
 * Backend API contracts, action keys, and severities remain unchanged.
 */

const PROBABLE_KEY_SUFFIXES = ["id", "_id", "code", "number", "key"];

export function isProbableKeyColumn(colName: string): boolean {
  const lower = colName.toLowerCase();
  return PROBABLE_KEY_SUFFIXES.some((suffix) => lower.endsWith(suffix));
}

export function isActionableIssue(issue: QualityIssue): boolean {
  return Boolean(issue.recommended_actions?.some((act) => act.action !== "keep_as_is"));
}

/**
 * Returns 2-3 primary clickable solutions (excluding 'keep_as_is' and separating custom constant fill)
 * so users are never overwhelmed by 5+ choices.
 */
export function getPrimarySolutions(issue: QualityIssue): CleaningAction[] {
  const realActions = (issue.recommended_actions || []).filter((act) => act.action !== "keep_as_is");
  if (issue.category === "missing_values") {
    const nonCustom = realActions.filter(
      (act) => !(act.action === "fill_null" && act.params?.method === "constant")
    );
    // Prefer typical middle value (median) first, then average (mean) / mode, then remove rows
    const ordered = [...nonCustom].sort((a, b) => {
      const rank = (act: CleaningAction) => {
        if (act.params?.method === "median" || act.params?.method === "mode") return 0;
        if (act.params?.method === "mean") return 1;
        if (act.action === "drop_rows_with_null") return 2;
        return 3;
      };
      return rank(a) - rank(b);
    });
    return ordered.slice(0, 3);
  }
  return realActions.slice(0, 3);
}

export function getCustomConstantAction(issue: QualityIssue): CleaningAction | null {
  return (
    issue.recommended_actions?.find(
      (act) => act.action === "fill_null" && act.params?.method === "constant"
    ) || null
  );
}

export function formatSeverityLabel(severity: QualityIssue["severity"] | string): string {
  return severity === "confirmed_issue" ? "Needs Fixing" : "Worth Checking";
}

export function formatStatusLabel(status: IssueStatus): string {
  switch (status) {
    case "resolved":
      return "Fixed";
    case "skipped":
    case "rejected":
      return "Left As-Is";
    default:
      return "To Review";
  }
}

export function formatActionLabel(act: CleaningAction): string {
  const label = act.label || "";
  if (act.action === "remove_duplicates") {
    if (act.params?.keep === "last") {
      return "Keep latest row & remove duplicates";
    }
    return "Keep first row & remove duplicates";
  }
  if (act.action === "fill_null") {
    const method = act.params?.method;
    if (method === "mean") {
      return label.replace("Fill with Column Mean", "Fill with average");
    }
    if (method === "median") {
      return label.replace("Fill with Column Median", "Fill with middle value");
    }
    if (method === "mode") {
      return label.replace("Fill with Most Frequent Mode", "Fill with most common value");
    }
    if (method === "constant") {
      if (label.toLowerCase().includes("formula errors")) {
        return label.replace("to Null", "to blank");
      }
      return "Fill with a custom value";
    }
  }
  if (act.action === "drop_rows_with_null") {
    const col = act.params?.column;
    return col ? `Remove rows missing '${col}'` : label;
  }
  if (act.action === "replace_placeholders") {
    const col = act.params?.column;
    if (label.toLowerCase().includes("formula errors")) {
      return col ? `Clear broken formula cells in '${col}'` : label;
    }
    return col ? `Clear placeholder text in '${col}'` : label;
  }
  if (act.action === "convert_type") {
    const col = act.params?.column;
    const tType = act.params?.target_type;
    if (tType === "datetime") {
      if (label.includes("Day-First")) return col ? `Standardize '${col}' dates (DD/MM/YYYY)` : label;
      if (label.includes("Month-First")) return col ? `Standardize '${col}' dates (MM/DD/YYYY)` : label;
      return col ? `Standardize '${col}' to dates` : label;
    }
    if (act.params?.on_error === "drop") {
      return col ? `Convert '${col}' to numbers & drop invalid rows` : label;
    }
    return col ? `Convert '${col}' to numbers` : label;
  }
  if (act.action === "trim_whitespace") {
    const col = act.params?.column;
    if (act.params?.strip_control_chars || act.params?.collapse_internal) {
      return col ? `Clean hidden chars & extra spaces in '${col}'` : label;
    }
    return col ? `Remove extra spaces in '${col}'` : label;
  }
  if (act.action === "nullify_out_of_bounds_dates") {
    const col = act.params?.column;
    return col ? `Clear implausible dates in '${col}'` : label;
  }
  if (act.action === "standardize_text") {
    const col = act.params?.column;
    if (act.params?.mapping) {
      return label || (col ? `Standardize categories in '${col}'` : label);
    }
    return col ? `Match capitalization in '${col}'` : label;
  }
  if (act.action === "filter_negative") {
    const col = act.params?.column;
    return col ? `Remove rows with negative '${col}'` : label;
  }
  if (act.action === "keep_as_is") {
    return "Leave as-is";
  }
  return label;
}

export function formatShortActionSummary(act: CleaningAction, affectedCount: number): string {
  const countText = affectedCount.toLocaleString();
  if (act.action === "remove_duplicates") {
    return `Removes ${countText} duplicate row${affectedCount === 1 ? "" : "s"}.`;
  }
  if (act.action === "drop_rows_with_null" || act.action === "filter_negative") {
    return `Removes ${countText} affected row${affectedCount === 1 ? "" : "s"}.`;
  }
  if (act.action === "fill_null") {
    const method = act.params?.method;
    if (method === "median") return `Fills ${countText} blank cell${affectedCount === 1 ? "" : "s"} without skewing charts.`;
    if (method === "mean") return `Fills ${countText} blank cell${affectedCount === 1 ? "" : "s"} with the column average.`;
    if (method === "mode") return `Fills ${countText} blank cell${affectedCount === 1 ? "" : "s"} with the most frequent answer.`;
    return `Replaces ${countText} cell${affectedCount === 1 ? "" : "s"} while keeping all rows.`;
  }
  if (act.action === "trim_whitespace") {
    return `Cleans hidden spaces in ${countText} cell${affectedCount === 1 ? "" : "s"} so categories match properly.`;
  }
  if (act.action === "standardize_text") {
    return `Combines mixed-case entries in ${countText} cell${affectedCount === 1 ? "" : "s"} (e.g., "north" → "North").`;
  }
  if (act.action === "convert_type") {
    if (act.params?.target_type === "datetime") {
      return `Standardizes ${countText} date/period values into uniform ISO dates.`;
    }
    if (act.params?.on_error === "drop") {
      return `Converts valid values to numbers and removes rows with unparseable text.`;
    }
    return `Converts ${countText} formatted values into usable numbers for charts & totals.`;
  }
  if (act.action === "replace_placeholders") {
    if ((act.label || "").toLowerCase().includes("formula errors")) {
      return `Clears ${countText} broken formula cell${affectedCount === 1 ? "" : "s"} into proper blanks.`;
    }
    return `Turns ${countText} text placeholders into proper blanks.`;
  }
  return act.is_destructive ? `Removes ${countText} rows.` : "Keeps all rows intact.";
}

export function formatShortProblemSummary(issue: QualityIssue): string {
  const count = issue.affected_count.toLocaleString();
  const col = issue.affected_column;
  switch (issue.category) {
    case "duplicate_key":
      return `Found ${count} duplicate row${issue.affected_count === 1 ? "" : "s"} sharing the same '${col}' value, which can double-count totals.`;
    case "duplicate_rows":
      return `Found ${count} completely identical duplicate row${issue.affected_count === 1 ? "" : "s"}, which can double-count totals.`;
    case "missing_values":
      return `Column '${col}' has ${count} blank cell${issue.affected_count === 1 ? "" : "s"} that could skew averages or leave gaps in charts.`;
    case "placeholder_values":
      return `Column '${col}' has ${count} text placeholder${issue.affected_count === 1 ? "" : "s"} (like "N/A" or "-") that may show up as fake categories.`;
    case "formula_errors":
      return `Column '${col}' contains ${count} spreadsheet formula error${issue.affected_count === 1 ? "" : "s"} (like #REF! or #DIV/0!).`;
    case "data_type_inconsistency":
      return `Column '${col}' has ${count} number${issue.affected_count === 1 ? "" : "s"} stored as text, so they can't be summed or averaged yet.`;
    case "date_standardization":
      return `Column '${col}' has ${count} unstandardized date or fiscal period value${issue.affected_count === 1 ? "" : "s"} stored as text/serials.`;
    case "encoding_whitespace":
      return `Column '${col}' has ${count} cell${issue.affected_count === 1 ? "" : "s"} with hidden control characters or repeated internal spaces.`;
    case "mixed_boolean":
      return `Column '${col}' mixes boolean styles (like Yes, Y, true, 1), which splits counts and filters.`;
    case "fuzzy_category_variants":
      return `Column '${col}' has ${count} row${issue.affected_count === 1 ? "" : "s"} with near-duplicate spellings (like "U.S.A." vs "USA").`;
    case "implausible_dates":
      return `Column '${col}' contains ${count} date${issue.affected_count === 1 ? "" : "s"} outside plausible years (1900–2100).`;
    case "text_whitespace":
      return `Column '${col}' has ${count} value${issue.affected_count === 1 ? "" : "s"} with extra spaces that can split matching categories.`;
    case "text_inconsistency":
      return `Column '${col}' mixes capitalization (e.g., uppercase vs. lowercase), which can split the same category into separate bars.`;
    case "negative_values":
      return `Column '${col}' has ${count} negative number${issue.affected_count === 1 ? "" : "s"}. Remove them if they are errors, or skip if valid returns/adjustments.`;
    default:
      return issue.description;
  }
}

export function formatCompactExample(example: string): string {
  if (example.length <= 55) return example;
  return `${example.slice(0, 52)}...`;
}

const SAFE_AUTO_FIX_ACTIONS = new Set(["trim_whitespace", "convert_type", "standardize_text"]);

export function isSafeAutoFixIssue(issue: QualityIssue): boolean {
  const firstAction = issue.recommended_actions?.[0];
  if (!firstAction || firstAction.is_destructive) {
    return false;
  }
  return SAFE_AUTO_FIX_ACTIONS.has(firstAction.action);
}
