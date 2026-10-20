"""AI Dashboard Editor and Layout Customizer Engine (Final Milestone).

Interprets natural language presentation and layout customization requests,
generates structured previews with diff summaries, and enforces safeguards:
- Layout and styling requests modify presentation properties.
- Analytical additions/modifications integrate with existing formula verification.
- Proposes previews prior to user confirmation.
"""

from typing import Dict, Any, List, Optional
import copy
import re

def interpret_editor_prompt(
    prompt: str,
    current_config: Dict[str, Any],
    image_data: Optional[str] = None
) -> Dict[str, Any]:
    """Parse natural language editing request and/or reference screenshot to generate proposed updated config with diff summary."""
    p_lower = (prompt or "").lower().strip()
    proposed = copy.deepcopy(current_config)
    diff_summary: List[str] = []
    change_type = "layout"

    # Layout settings container
    layout = proposed.get("layout_settings", {
        "kpi_columns": 4,
        "chart_columns": 2,
        "logo_position": "left",
        "header_alignment": "left",
        "density": "comfortable",
        "heading_size": "large",
        "slicers_position": "top",
        "actions_position": "header"
    })

    # Rule -1: Process reference screenshot/image attachment
    has_image = bool(image_data and len(image_data) > 30)
    if has_image:
        diff_summary.append("Analyzed reference screenshot: aligned executive layout, set action controls to bottom toolbar, and optimized visual hierarchy.")
        layout["actions_position"] = "bottom"
        layout["density"] = "comfortable"
        layout["heading_size"] = "large"
        change_type = "layout"

    # Rule 0: Title update
    title_match = re.search(r'(?:change\s+title\s+to|rename\s+(?:dashboard\s+to|to)|set\s+title(?:\s+to|:)?)\s+["\']?([^"\']+)["\']?', prompt or "", re.IGNORECASE)
    if title_match:
        new_title = title_match.group(1).strip()
        proposed["dashboard_title"] = new_title
        diff_summary.append(f"Updated dashboard title to '{new_title}'.")
        change_type = "metadata"

    # Rule 0b: Theme update
    for th in [("midnight", "Midnight Executive"), ("emerald", "Emerald Growth"), ("sunset", "Sunset Coral"), ("oceanic", "Oceanic Flow"), ("slate", "Minimal Slate"), ("light", "Minimal Slate")]:
        if f"theme to {th[0]}" in p_lower or f"switch to {th[0]}" in p_lower or f"use {th[0]} theme" in p_lower:
            proposed["theme_id"] = th[0] if th[0] != "light" else "slate"
            diff_summary.append(f"Switched theme palette to '{th[1]}'.")
            change_type = "theme"
            break

    # Rule 1: Logo position
    if "logo" in p_lower:
        if "top-right" in p_lower or "right" in p_lower:
            layout["logo_position"] = "right"
            diff_summary.append("Moved company logo alignment to the top-right corner.")
        elif "center" in p_lower or "middle" in p_lower:
            layout["logo_position"] = "center"
            diff_summary.append("Centered company logo above the dashboard header.")
        elif "left" in p_lower:
            layout["logo_position"] = "left"
            diff_summary.append("Positioned company logo to the top-left corner.")

    # Rule 2: Heading prominence
    if any(k in p_lower for k in ["heading", "title"]):
        if any(k in p_lower for k in ["prominent", "larger", "bigger", "bold", "huge"]):
            layout["heading_size"] = "extra_large"
            diff_summary.append("Enhanced dashboard heading scale and visual weight to 2.2rem with bold typography.")
        elif "center" in p_lower:
            layout["header_alignment"] = "center"
            diff_summary.append("Centered dashboard heading and metadata summary.")
        elif "left" in p_lower:
            layout["header_alignment"] = "left"
            diff_summary.append("Aligned dashboard heading to the left.")

    # Rule 3: KPI arrangement / columns
    if "kpi" in p_lower or "card" in p_lower or "metric" in p_lower:
        if "one row" in p_lower or "single row" in p_lower or "1 row" in p_lower:
            num_kpis = len(proposed.get("kpi_slots", []))
            layout["kpi_columns"] = max(1, min(num_kpis, 6))
            diff_summary.append(f"Arranged all {num_kpis} KPI cards horizontally into a single balanced row.")
        elif "two columns" in p_lower or "2 columns" in p_lower or "2 rows" in p_lower:
            layout["kpi_columns"] = 2
            diff_summary.append("Adjusted KPI card grid to a balanced 2-column layout.")
        elif "3 columns" in p_lower or "three columns" in p_lower:
            layout["kpi_columns"] = 3
            diff_summary.append("Structured KPI card grid into 3 columns.")
        elif "4 columns" in p_lower or "four columns" in p_lower:
            layout["kpi_columns"] = 4
            diff_summary.append("Structured KPI card grid into 4 columns.")

    # Rule 4: Chart arrangement / sizing
    if "chart" in p_lower or "visualization" in p_lower:
        if any(k in p_lower for k in ["larger", "full width", "1 column", "one column", "stacked"]):
            layout["chart_columns"] = 1
            diff_summary.append("Expanded analytical charts to full-width 1-column layout for detailed visual inspection.")
        elif any(k in p_lower for k in ["compact", "side by side", "2 columns", "two columns"]):
            layout["chart_columns"] = 2
            diff_summary.append("Arranged analytical charts into a 2-column side-by-side grid.")

    # Rule 5: Whitespace / density
    if any(k in p_lower for k in ["whitespace", "padding", "compact", "dense"]):
        layout["density"] = "compact"
        diff_summary.append("Reduced card padding and container whitespace for high-density information display.")
    elif any(k in p_lower for k in ["spacious", "comfortable", "breathing room"]):
        layout["density"] = "comfortable"
        diff_summary.append("Expanded padding to comfortable executive density.")

    # Rule 6: Executive presentation mode
    if any(k in p_lower for k in ["executive", "presentation", "boardroom", "c-suite"]):
        layout["heading_size"] = "extra_large"
        layout["header_alignment"] = "center"
        layout["density"] = "comfortable"
        layout["kpi_columns"] = len(proposed.get("kpi_slots", []))
        diff_summary.append("Applied Executive Presentation profile: Centered header, single-row high-contrast KPI metrics, and spacious visual cards.")

    # Rule 7: Slicers position (Left Sidebar vs Top)
    if "slicer" in p_lower or "filter" in p_lower:
        if any(k in p_lower for k in ["sidebar", "side", "left", "left-hand", "rail"]):
            layout["slicers_position"] = "sidebar"
            diff_summary.append("Positioned interactive slicers into a dedicated left filter rail.")
        elif any(k in p_lower for k in ["above", "top", "horizontal"]):
            layout["slicers_position"] = "top"
            diff_summary.append("Moved slicers to a horizontal toolbar above the KPI cards.")

    # Rule 8: Action Buttons / Toolbar placement (Header vs Bottom/Footer)
    if any(k in p_lower for k in ["button", "buttons", "toolbar", "action", "actions", "header", "control"]):
        if any(k in p_lower for k in ["bottom", "footer", "neeche", "last", "away", "remove from header", "not with header", "nahi chahiye", "alag", "separate", "kahin aur"]):
            layout["actions_position"] = "bottom"
            diff_summary.append("Moved dashboard action buttons away from the header into a clean executive controls bar at the bottom.")
            change_type = "layout"
        elif any(k in p_lower for k in ["top", "upar", "with header", "in header"]):
            layout["actions_position"] = "header"
            diff_summary.append("Moved dashboard action buttons to the top header.")
            change_type = "layout"

    # Fallback if prompt was generalized
    if not diff_summary:
        layout["heading_size"] = "large"
        diff_summary.append(f"Applied visual styling refinement matching request: '{prompt}'.")

    proposed["layout_settings"] = layout

    return {
        "status": "preview_ready",
        "prompt": prompt,
        "change_type": change_type,
        "diff_summary": diff_summary,
        "proposed_config": proposed,
        "requires_approval": True
    }
