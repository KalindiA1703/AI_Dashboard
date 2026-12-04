"""Dashboard Identity, Naming Suggestions, and Logo Management Engine (Milestone 5).

Provides:
1. Dynamic, dataset-grounded dashboard title suggestions.
2. Professional KPI display name suggestions based on business definitions.
3. Chart title suggestions tailored to selected dimensions and measures.
4. Local-first, air-gapped logo upload, validation, and storage.
"""

from typing import List, Dict, Any, Optional
import os
import re
from pathlib import Path
import pandas as pd
from fastapi import UploadFile, HTTPException

from app.core.config import settings

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".svg", ".webp"}
ALLOWED_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/svg+xml",
    "image/webp",
}
MAX_LOGO_SIZE_BYTES = 5 * 1024 * 1024  # 5MB limit

def validate_image_magic_bytes(content: bytes, ext: str) -> bool:
    """Verify magic bytes of uploaded logo to prevent executable spoofing."""
    if len(content) < 4:
        return False
    ext = ext.lower()
    if ext == ".png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in [".jpg", ".jpeg"]:
        return content.startswith(b"\xff\xd8\xff")
    if ext == ".webp":
        return content.startswith(b"RIFF") and b"WEBP" in content[:16]
    if ext == ".svg":
        # Text/XML based check
        sample = content[:256].decode("utf-8", errors="ignore").lower()
        return "<svg" in sample or "<?xml" in sample
    return False

def suggest_dashboard_titles(df: pd.DataFrame, dataset_name: str = "") -> List[str]:
    """Generate 2-3 relevant title options grounded in actual dataset columns and grain."""
    cols_lower = [c.lower() for c in df.columns]
    
    # 1. HR / Talent / Headcount dataset
    is_hr = any(any(k in c for k in ["employee", "staff", "headcount", "salary", "hire", "attrition", "department", "job", "worker"]) for c in cols_lower)
    # 2. Sales / Commercial dataset
    is_sales = any(any(k in c for k in ["sales", "revenue", "order", "deal", "invoice", "price", "quota", "client"]) for c in cols_lower)
    # 3. Customer / Marketing dataset
    is_customer = any(any(k in c for k in ["customer", "churn", "campaign", "lead", "visitor", "user", "retention"]) for c in cols_lower)
    # 4. Financial / Operations dataset
    is_finance = any(any(k in c for k in ["profit", "cost", "margin", "expense", "budget", "ebitda", "spend"]) for c in cols_lower)

    clean_name = re.sub(r'[\._\-\d]', ' ', dataset_name).strip().title() if dataset_name else ""
    
    if is_hr:
        return [
            f"{clean_name or 'Enterprise'} Workforce & Headcount Analytics",
            "Human Resources & Talent Dynamics Dashboard",
            "Executive Workforce Demographics & Attrition Overview"
        ]
    elif is_sales:
        return [
            f"{clean_name or 'Commercial'} Revenue & Sales Performance Dashboard",
            "Executive Commercial Operations Overview",
            "Sales Growth & Market Performance Cockpit"
        ]
    elif is_customer:
        return [
            f"{clean_name or 'Customer'} Growth & Retention Dynamics",
            "Customer Engagement & Lifecycle Analytics",
            "Client Portfolio & Churn Overview"
        ]
    elif is_finance:
        return [
            f"{clean_name or 'Enterprise'} Financial Performance Dashboard",
            "Executive Operations & Financial Health Overview",
            "Commercial Profitability & Spend Cockpit"
        ]
    else:
        prefix = clean_name if clean_name and len(clean_name) > 3 else "Enterprise"
        return [
            f"{prefix} Operational Intelligence Dashboard",
            f"{prefix} Executive Performance Insights",
            f"{prefix} Metrics & Strategic KPI Overview"
        ]

def suggest_kpi_display_names(kpi_query: str, definition_type: str = "") -> List[str]:
    """Suggest clearer, professional display name alternatives based on KPI concept."""
    q_lower = kpi_query.lower().strip()
    title_case = kpi_query.strip().title()

    # Preserve specific qualifiers (e.g. Female Employees, Sales Revenue) instead of generic headcount names
    specific_qualifiers = [
        "female", "male", "sales", "hr", "r&d", "research", "overtime",
        "married", "single", "divorced", "department", "role", "senior", "junior"
    ]
    has_qualifier = any(q in q_lower for q in specific_qualifiers)

    if "active" in q_lower and not has_qualifier:
        return [
            "Active Workforce",
            "Current Employed Headcount",
            "Net Active Personnel"
        ]
    elif ("total" in q_lower or "headcount" in q_lower or "employee" in q_lower) and not has_qualifier:
        return [
            "Total Headcount",
            "Overall Employee Census",
            "Total Registered Staff"
        ]
    elif ("attrition" in q_lower or "churn" in q_lower or "turnover" in q_lower) and not has_qualifier:
        return [
            "Annualized Attrition Rate",
            "Workforce Turnover Percentage",
            "Voluntary Separation Frequency"
        ]
    elif ("salary" in q_lower or "compensation" in q_lower or "pay" in q_lower) and not has_qualifier:
        return [
            "Mean Base Compensation",
            "Average Salary per Employee",
            "Workforce Average Pay"
        ]
    elif ("revenue" in q_lower or "sales" in q_lower) and not has_qualifier:
        return [
            "Gross Commercial Revenue",
            "Total Realized Sales",
            "Aggregate Commercial Volume"
        ]
    elif "employee" in q_lower and has_qualifier:
        return [
            title_case,
            f"{title_case} Count",
            f"{title_case} Share (%)"
        ]
    else:
        return [
            title_case,
            f"{title_case} Count" if "rate" not in q_lower and "%" not in q_lower else title_case,
            f"{title_case} Share (%)"
        ]

def suggest_chart_titles(
    selected_fields: List[str],
    recommended_type: str = "bar"
) -> List[str]:
    """Suggest 2-3 relevant chart titles using actual selected fields and analytical intent."""
    if not selected_fields:
        return ["Analysis Chart", "Metric Breakdown", "Comparative Distribution"]

    fields_clean = [f.replace("_", " ").title() for f in selected_fields]

    if len(selected_fields) == 1:
        dim = fields_clean[0]
        if recommended_type == "histogram":
            return [
                f"{dim} Distribution & Spread",
                f"Frequency Histogram of {dim}",
                f"{dim} Variance Overview"
            ]
        return [
            f"Distribution by {dim}",
            f"{dim} Breakdown",
            f"Proportional Share across {dim}"
        ]

    if len(selected_fields) >= 3:
        f1, f2, f3 = fields_clean[0], fields_clean[1], fields_clean[2]
        if any("attrition" in f.lower() for f in [f1, f2, f3]):
            return [
                f"Attrition Analysis by {f1} and {f2}",
                f"Cross-Segment Turnover: {f1} vs {f2}",
                f"{f1} & {f2} Attrition Risk Matrix"
            ]
        if recommended_type == "heatmap":
            return [
                f"{f3} Intensity Matrix by {f1} & {f2}",
                f"Cross-Tabulation of {f1} across {f2}",
                f"{f1} by {f2} Heatmap"
            ]
        return [
            f"{f3} Comparison across {f1} and {f2}",
            f"Multi-Level {f1} & {f2} Breakdown",
            f"{f1} Performance segmented by {f2}"
        ]

    # Two fields
    f1 = fields_clean[0]
    f2 = fields_clean[1]

    # Check which is likely measure vs dimension
    if any(k in f2.lower() for k in ["salary", "revenue", "sales", "cost", "rate", "count", "amount", "price"]):
        measure = f2
        dim = f1
    else:
        measure = f1
        dim = f2

    if "attrition" in measure.lower() or "attrition" in dim.lower():
        if "100" in recommended_type or "stacked" in recommended_type:
            return [
                f"Attrition Composition by {dim} (100% Normalized)",
                f"{dim}-wise Attrition Proportion",
                f"Turnover Share across {dim}s"
            ]
        return [
            f"Attrition by {dim}",
            f"{dim}-wise Attrition Analysis",
            f"Attrition Rate Across {dim}s"
        ]

    if recommended_type == "scatter":
        return [
            f"Correlation: {f1} vs {f2}",
            f"{f1} vs {f2} Dispersion & Regression",
            f"Bivariate Analysis of {f1} and {f2}"
        ]

    if recommended_type == "pareto":
        return [
            f"Pareto 80/20 Analysis of {measure} by {dim}",
            f"Cumulative {measure} Contribution by {dim}",
            f"Vital Few Categories: {measure} by {dim}"
        ]

    if recommended_type in ["line", "area"]:
        return [
            f"{measure} Trajectory Over Time",
            f"Historical Trend of {measure} by {dim}",
            f"Chronological {measure} Progression"
        ]

    if "100" in recommended_type:
        return [
            f"100% Stacked Composition of {measure} by {dim}",
            f"Relative Percentage Share of {dim}",
            f"Proportional Breakdown across {dim}s"
        ]

    return [
        f"{measure} by {dim}",
        f"{dim}-wise {measure} Distribution",
        f"Comparative {measure} Across {dim}s"
    ]

def _logo_dir_for_dataset(dataset_id: str, workspace_id: Optional[str] = None) -> Path:
    from app.services.storage import StorageEngine
    storage = StorageEngine()
    return storage.get_dataset_paths(dataset_id, workspace_id=workspace_id)["dataset_dir"]


def save_uploaded_logo(
    dataset_id: str,
    file_bytes: bytes,
    filename: str,
    content_type: str,
    workspace_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate and persist company logo to isolated dataset storage."""
    if len(file_bytes) > MAX_LOGO_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Logo file size ({len(file_bytes)} bytes) exceeds 5MB limit."
        )

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image extension '{ext}'. Allowed: {', '.join(ALLOWED_IMAGE_EXTENSIONS)}"
        )

    if not validate_image_magic_bytes(file_bytes, ext):
        raise HTTPException(
            status_code=400,
            detail="File content does not match verified image magic bytes."
        )

    data_dir = _logo_dir_for_dataset(dataset_id, workspace_id=workspace_id)
    data_dir.mkdir(parents=True, exist_ok=True)

    # Remove any existing logo for this dataset
    for existing in data_dir.glob(f"logo_{dataset_id}.*"):
        try:
            existing.unlink()
        except OSError:
            pass

    saved_path = data_dir / f"logo_{dataset_id}{ext}"
    with open(saved_path, "wb") as f:
        f.write(file_bytes)

    return {
        "status": "uploaded",
        "dataset_id": dataset_id,
        "filename": filename,
        "extension": ext,
        "size_bytes": len(file_bytes),
        "local_path": str(saved_path),
        "logo_url": f"/api/datasets/{dataset_id}/logo"
    }

def get_logo_file(dataset_id: str, workspace_id: Optional[str] = None) -> Optional[Path]:
    """Retrieve Path to stored company logo if exists."""
    data_dir = _logo_dir_for_dataset(dataset_id, workspace_id=workspace_id)
    for path in data_dir.glob(f"logo_{dataset_id}.*"):
        if path.is_file():
            return path
    return None

def delete_logo_file(dataset_id: str, workspace_id: Optional[str] = None) -> bool:
    """Delete stored logo from local storage."""
    deleted = False
    data_dir = _logo_dir_for_dataset(dataset_id, workspace_id=workspace_id)
    for path in data_dir.glob(f"logo_{dataset_id}.*"):
        if path.is_file():
            try:
                path.unlink()
                deleted = True
            except OSError:
                pass
    return deleted
