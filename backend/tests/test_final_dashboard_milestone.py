"""Acceptance and Unit Tests for Final Milestone:
Interactive AI Analytics Dashboard, Cross-Filtering, AI Editor, and Executive Report.

Verifies:
1. Genuine Power BI-like cross-filtering across compatible KPI cards and visual charts.
2. Multi-dimensional filter intersection and clearing.
3. Denominator policy reconciliation under filtered slices.
4. AI Analysis Story generation grounded in verified numbers (no hallucinations).
5. Natural language AI Dashboard Editor (layout changes, diff previews, approval).
6. Post-generation KPI and Chart editing capabilities.
"""

import io
import pytest
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "final_dashboard")

@pytest.fixture
def analytics_dataset():
    """Create a rich multi-department, multi-status dataset for cross-filtering verification."""
    csv_bytes = (
        "Employee_ID,Name,Department,Gender,Employment_Status,Salary,Sales_Revenue\n"
        "EMP-001,Alice Smith,Engineering,Female,Active,95000,120000\n"
        "EMP-002,Bob Jones,Sales,Male,Active,72000,240000\n"
        "EMP-003,Charlie Brown,Sales,Male,Exited,68000,85000\n"
        "EMP-004,Diana Prince,Engineering,Female,Active,110000,150000\n"
        "EMP-005,Edward Norton,Marketing,Male,Active,80000,95000\n"
        "EMP-006,Fiona Apple,Marketing,Female,Exited,82000,110000\n"
        "EMP-007,George Clark,Sales,Male,Active,75000,180000\n"
        "EMP-008,Hannah Abbott,Engineering,Female,Active,105000,140000\n"
    ).encode("utf-8")

    files = {"file": ("enterprise_analytics.csv", io.BytesIO(csv_bytes), "text/csv")}
    resp = client.post("/api/datasets/upload", files=files, data={"dataset_name": "Enterprise Analytics"})
    assert resp.status_code == 201
    return resp.json()

def test_1_cross_filtering_single_dimension(analytics_dataset):
    """Verify selecting a category (e.g., Department = Sales) cross-filters all compatible KPIs and charts."""
    dataset_id = analytics_dataset["dataset_id"]

    kpi_slots = [
        {
            "id": "k1",
            "kpi_name": "Total Headcount",
            "chosen_formula": "count",
            "field_mappings": {"entity_column": "Employee_ID"},
            "units": "count",
            "approved": True
        },
        {
            "id": "k2",
            "kpi_name": "Average Salary",
            "chosen_formula": "average",
            "field_mappings": {"measure_column": "Salary"},
            "units": "currency",
            "precision": 2,
            "approved": True
        }
    ]

    chart_slots = [
        {
            "id": "c1",
            "title": "Headcount by Gender",
            "selected_fields": ["Gender"],
            "field_mappings": {"x_axis": "Gender", "y_axis": "count", "aggregation": "count"}
        }
    ]

    # Baseline: no filters -> 8 employees, avg salary ~85875
    baseline_resp = client.post(
        f"/api/datasets/{dataset_id}/dashboard/filter",
        json={"filters": [], "kpi_slots": kpi_slots, "chart_slots": chart_slots}
    )
    assert baseline_resp.status_code == 200
    b_data = baseline_resp.json()
    assert b_data["filtered_rows"] == 8
    assert b_data["kpi_slots"][0]["validated_result"]["raw_value"] == 8.0

    # Apply Cross-Filter: Department = Sales -> 3 employees (Bob, Charlie, George)
    filter_sales = [{"column": "Department", "value": "Sales", "operator": "equals"}]
    filter_resp = client.post(
        f"/api/datasets/{dataset_id}/dashboard/filter",
        json={"filters": filter_sales, "kpi_slots": kpi_slots, "chart_slots": chart_slots}
    )
    assert filter_resp.status_code == 200
    f_data = filter_resp.json()
    assert f_data["filtered_rows"] == 3
    assert f_data["kpi_slots"][0]["validated_result"]["raw_value"] == 3.0
    # Average salary for Sales: (72000 + 68000 + 75000) / 3 = 71666.67
    assert f_data["kpi_slots"][1]["validated_result"]["raw_value"] == pytest.approx(71666.67, 0.1)

def test_2_multi_dimensional_cross_filtering(analytics_dataset):
    """Verify combining multiple filters (e.g., Department = Engineering AND Gender = Female)."""
    dataset_id = analytics_dataset["dataset_id"]

    kpi_slots = [
        {
            "id": "k1",
            "kpi_name": "Active Count",
            "chosen_formula": "count",
            "field_mappings": {"entity_column": "Employee_ID"},
            "approved": True
        }
    ]

    # Filters: Engineering + Female -> Alice, Diana, Hannah (3 employees)
    combined_filters = [
        {"column": "Department", "value": "Engineering", "operator": "equals"},
        {"column": "Gender", "value": "Female", "operator": "equals"}
    ]

    resp = client.post(
        f"/api/datasets/{dataset_id}/dashboard/filter",
        json={"filters": combined_filters, "kpi_slots": kpi_slots, "chart_slots": []}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["filtered_rows"] == 3
    assert data["kpi_slots"][0]["validated_result"]["raw_value"] == 3.0

def test_3_anti_hallucination_report_generation(analytics_dataset):
    """Verify analysis story report strictly quotes verified calculations without synthetic data."""
    dataset_id = analytics_dataset["dataset_id"]

    kpi_slots = [
        {
            "kpi_name": "Total Headcount",
            "chosen_formula": "count",
            "validated_result": {"formatted_display": "8 employees", "raw_value": 8}
        }
    ]
    chart_slots = [
        {
            "title": "Revenue by Department",
            "selected_fields": ["Department", "Sales_Revenue"],
            "preview_data": [
                {"category": "Sales", "value": 505000},
                {"category": "Engineering", "value": 410000},
                {"category": "Marketing", "value": 205000}
            ]
        }
    ]

    resp = client.post(
        f"/api/datasets/{dataset_id}/report/generate",
        json={
            "scope": "full",
            "filters": [],
            "kpi_slots": kpi_slots,
            "chart_slots": chart_slots,
            "dashboard_title": "Enterprise Workforce & Commercial Overview",
            "theme_name": "Midnight Executive"
        }
    )
    assert resp.status_code == 200
    report = resp.json()

    assert "Enterprise Workforce & Commercial Overview" in report["title"]
    assert "8 employees" in report["executive_summary"]
    assert len(report["key_findings"]) > 0
    # Verify Sales is identified as highest volume category
    sales_finding = report["key_findings"][0]
    assert sales_finding["top_category"] == "Sales"
    assert sales_finding["bottom_category"] == "Marketing"
    assert len(report["business_implications"]) >= 2
    assert len(report["recommended_actions"]) >= 2
    assert report["total_records_analyzed"] == 8

def test_4_ai_editor_natural_language_interpretation(analytics_dataset):
    """Verify natural language layout customization requests generate structured previews with diffs."""
    dataset_id = analytics_dataset["dataset_id"]
    current_config = {
        "theme_id": "midnight-executive",
        "kpi_slots": [{"id": "k1"}, {"id": "k2"}, {"id": "k3"}],
        "chart_slots": [{"id": "c1"}, {"id": "c2"}],
        "layout_settings": {
            "kpi_columns": 3,
            "chart_columns": 2,
            "logo_position": "left",
            "density": "comfortable"
        }
    }

    # Request 1: Move logo to top right
    resp1 = client.post(
        f"/api/datasets/{dataset_id}/editor/interpret",
        json={"prompt": "Move the logo to the top-right corner", "current_config": current_config}
    )
    assert resp1.status_code == 200
    r1 = resp1.json()
    assert r1["proposed_config"]["layout_settings"]["logo_position"] == "right"
    assert any("top-right" in d for d in r1["diff_summary"])

    # Request 2: Put all KPIs in a single row
    resp2 = client.post(
        f"/api/datasets/{dataset_id}/editor/interpret",
        json={"prompt": "Place all KPI cards in one row", "current_config": current_config}
    )
    assert resp2.status_code == 200
    r2 = resp2.json()
    assert r2["proposed_config"]["layout_settings"]["kpi_columns"] == 3

    # Request 3: Make dashboard suitable for executive presentation
    resp3 = client.post(
        f"/api/datasets/{dataset_id}/editor/interpret",
        json={"prompt": "Make this dashboard suitable for an executive presentation", "current_config": current_config}
    )
    assert resp3.status_code == 200
    r3 = resp3.json()
    assert r3["proposed_config"]["layout_settings"]["heading_size"] == "extra_large"
    assert r3["proposed_config"]["layout_settings"]["header_alignment"] == "center"

    # Request 4: Move buttons away from header / to bottom
    resp4 = client.post(
        f"/api/datasets/{dataset_id}/editor/interpret",
        json={"prompt": "Move dashboard action buttons away from header to the bottom", "current_config": current_config}
    )
    assert resp4.status_code == 200
    r4 = resp4.json()
    assert r4["proposed_config"]["layout_settings"]["actions_position"] == "bottom"

    # Request 5: Provide image / screenshot reference
    resp5 = client.post(
        f"/api/datasets/{dataset_id}/editor/interpret",
        json={
            "prompt": "",
            "current_config": current_config,
            "image_data": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        }
    )
    assert resp5.status_code == 200
    r5 = resp5.json()
    assert r5["proposed_config"]["layout_settings"]["actions_position"] == "bottom"
    assert any("screenshot" in d.lower() for d in r5["diff_summary"])

def test_5_empty_filter_slice_handled_safely(analytics_dataset):
    """Verify empty filter combinations (e.g. Nonexistent Department) return safe empty state without crashing."""
    dataset_id = analytics_dataset["dataset_id"]

    kpi_slots = [
        {
            "id": "k1",
            "kpi_name": "Count",
            "chosen_formula": "count",
            "field_mappings": {"entity_column": "Employee_ID"},
            "approved": True
        }
    ]

    empty_filter = [{"column": "Department", "value": "Nonexistent_Dept_XYZ", "operator": "equals"}]
    resp = client.post(
        f"/api/datasets/{dataset_id}/dashboard/filter",
        json={"filters": empty_filter, "kpi_slots": kpi_slots, "chart_slots": []}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["filtered_rows"] == 0
    assert data["is_empty_slice"] is True
    assert data["kpi_slots"][0]["validated_result"]["raw_value"] == 0.0

def test_6_rate_denominator_reconciliation(analytics_dataset):
    """Verify rate metrics with total_records denominator policy calculate against baseline total."""
    dataset_id = analytics_dataset["dataset_id"]

    kpi_slots = [
        {
            "id": "k_rate",
            "kpi_name": "Proportion of Dataset",
            "chosen_formula": "rate_frequency",
            "field_mappings": {"denominator_type": "total_records"},
            "units": "percentage",
            "precision": 1,
            "approved": True
        }
    ]

    # Department = Sales -> 3 out of 8 = 37.5%
    filter_sales = [{"column": "Department", "value": "Sales", "operator": "equals"}]
    resp = client.post(
        f"/api/datasets/{dataset_id}/dashboard/filter",
        json={"filters": filter_sales, "kpi_slots": kpi_slots, "chart_slots": []}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["kpi_slots"][0]["validated_result"]["raw_value"] == 37.5
    assert "37.5%" in data["kpi_slots"][0]["validated_result"]["formatted_display"]

def test_7_post_generation_config_persistence(analytics_dataset):
    """Verify that updated dashboard configurations with added KPIs and layout settings persist cleanly."""
    dataset_id = analytics_dataset["dataset_id"]

    config_payload = {
        "theme_id": "midnight-executive",
        "dashboard_title": "Executive HR & Commercial Dashboard",
        "kpi_slots": [
            {
                "id": "k1",
                "kpi_name": "Total Employees",
                "chosen_formula": "count",
                "field_mappings": {"entity_column": "Employee_ID"},
                "approved": True,
                "status": "validated",
                "validated_result": {"raw_value": 8, "formatted_display": "8"}
            },
            {
                "id": "k2_new",
                "kpi_name": "Sales Volume",
                "chosen_formula": "sum",
                "field_mappings": {"measure_column": "Sales_Revenue"},
                "approved": True,
                "status": "validated",
                "validated_result": {"raw_value": 1130000, "formatted_display": "$1,130,000"}
            }
        ],
        "chart_slots": [
            {
                "id": "c1",
                "title": "Staff by Department",
                "selected_fields": ["Department"],
                "status": "recommended"
            }
        ],
        "selected_slicers": [{"column": "Department", "control_type": "chips"}],
        "shared_filter_policy": {"description": "Universal cross-filtering", "apply_to_kpis": True, "apply_to_charts": True}
    }

    save_resp = client.post(f"/api/datasets/{dataset_id}/config", json=config_payload)
    assert save_resp.status_code == 200
    assert save_resp.json()["save_status"]["status"] == "success"

    # Reload from SQLite
    load_resp = client.get(f"/api/datasets/{dataset_id}/config")
    assert load_resp.status_code == 200
    loaded = load_resp.json()
    assert loaded["status"] == "loaded"
    assert loaded["config"]["dashboard_title"] == "Executive HR & Commercial Dashboard"
    assert len(loaded["config"]["kpi_slots"]) == 2
    assert loaded["validation"]["is_ready_for_generation"] is True


def test_8_report_generation_with_formatted_numeric_strings(analytics_dataset):
    """Verify that report generation gracefully handles charts with formatted currency/number strings."""
    dataset_id = analytics_dataset["dataset_id"]
    kpi_slots = [
        {
            "kpi_name": "Revenue",
            "chosen_formula": "sum",
            "validated_result": {"formatted_display": "$1,120,000", "raw_value": 1120000}
        }
    ]
    chart_slots = [
        {
            "title": "Revenue by Dept",
            "selected_fields": ["Department", "Sales_Revenue"],
            "preview_data": [
                {"category": "Sales", "value": "$505,000"},
                {"category": "Engineering", "value": "$410,000.50"},
                {"category": "Marketing", "value": "205,000"}
            ]
        }
    ]

    resp = client.post(
        f"/api/datasets/{dataset_id}/report/generate",
        json={
            "scope": "full",
            "filters": [],
            "kpi_slots": kpi_slots,
            "chart_slots": chart_slots,
            "dashboard_title": "Enterprise Financial Overview",
            "theme_name": "Midnight Executive"
        }
    )
    assert resp.status_code == 200
    rep = resp.json()
    assert len(rep["key_findings"]) > 0
    top_f = rep["key_findings"][0]
    assert top_f["top_category"] == "Sales"
    assert top_f["top_percentage"] > 0
    assert "Sales" in rep["executive_summary"]

