"""Acceptance and Unit Tests for Milestone 5: AI-Guided Dashboard Configuration.

Verifies:
1. Dataset understanding & metadata profiling (facts, interpretations, grain, limitations).
2. Spelling-tolerant and case-insensitive column matching.
3. Generic formula catalogue calculations (count, distinct_count, sum, average, conditional, rate).
4. Strict approval requirement before calculation is authorized.
5. Division by zero protection and precision formatting.
6. Chart recommendations grounded in real dataset fields with aggregated preview data.
7. Candidate slicer discovery and control types.
8. Dashboard configuration persistence in SQLite and cross-component integrity validation.
"""

import io
import pytest
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.services.metadata_profile import fuzzy_match_column, generate_metadata_profile
from app.services.formula_engine import interpret_kpi_request, execute_kpi_calculation, FormulaExecutionError
from app.services.chart_engine import recommend_chart_configuration
from app.services.slicer_engine import discover_candidate_slicers
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "milestone5")

@pytest.fixture
def hr_sales_dataset():
    """Upload a rich multi-field test dataset containing employees, status, departments, and sales."""
    csv_bytes = (
        "Employee_ID,Name,Department,Employment_Status,Salary,Sales_Revenue,Hire_Date\n"
        "EMP-001,Alice Smith,Engineering,Active,95000,120000.50,2022-01-15\n"
        "EMP-002,Bob Jones,Sales,Active,72000,240000.00,2021-06-01\n"
        "EMP-003,Charlie Brown,Sales,Exited,68000,85000.00,2023-03-10\n"
        "EMP-004,Diana Prince,Engineering,Active,110000,150000.00,2020-11-20\n"
        "EMP-005,Edward Norton,Marketing,Active,80000,95000.00,2022-09-01\n"
        "EMP-006,Fiona Apple,Marketing,Exited,82000,110000.00,2021-04-12\n"
    ).encode("utf-8")

    files = {"file": ("enterprise_analytics.csv", io.BytesIO(csv_bytes), "text/csv")}
    resp = client.post("/api/datasets/upload", files=files, data={"dataset_name": "Enterprise Analytics"})
    assert resp.status_code == 201
    return resp.json()

def test_1_metadata_profiling(hr_sales_dataset):
    """Verify metadata profile correctly categorizes observed facts and candidate interpretations."""
    dataset_id = hr_sales_dataset["dataset_id"]
    resp = client.get(f"/api/datasets/{dataset_id}/metadata-profile")
    assert resp.status_code == 200
    data = resp.json()

    assert data["row_count"] == 6
    assert data["column_count"] == 7
    
    # Candidate keys
    cand_keys = [k["column"] for k in data["candidate_interpretations"]["entity_keys"]]
    assert "Employee_ID" in cand_keys
    assert data["candidate_interpretations"]["entity_keys"][0]["is_unique"] is True

    # Candidate status
    cand_status = [s["column"] for s in data["candidate_interpretations"]["status_fields"]]
    assert "Employment_Status" in cand_status

    # Candidate measures
    cand_measures = [m["column"] for m in data["candidate_interpretations"]["measures"]]
    assert "Salary" in cand_measures
    assert "Sales_Revenue" in cand_measures

def test_2_spelling_tolerant_fuzzy_matching():
    """Verify case-insensitive and spelling-tolerant fuzzy column matching."""
    columns = ["Employee_ID", "Department", "Employment_Status", "Salary", "Sales_Revenue"]

    col, score, _ = fuzzy_match_column("employe id", columns)
    assert col == "Employee_ID"
    assert score >= 0.70

    col, score, _ = fuzzy_match_column("SALARY", columns)
    assert col == "Salary"
    assert score == 1.0

    col, score, _ = fuzzy_match_column("dept", columns)
    assert col == "Department"

    col, score, _ = fuzzy_match_column("nonexistent_random_xyz", columns)
    assert col is None

def test_3_kpi_interpretation_workflow(hr_sales_dataset):
    """Verify natural language KPI interpretation and proposal generation."""
    dataset_id = hr_sales_dataset["dataset_id"]

    # 1. Total Employees
    resp = client.post(f"/api/datasets/{dataset_id}/kpis/interpret", json={"query": "Total Employees"})
    assert resp.status_code == 200
    p1 = resp.json()
    assert p1["recommended_formula"] in ["distinct_count", "count"]
    assert p1["field_mappings"]["entity_column"] == "Employee_ID"

    # 2. Average Salary
    resp = client.post(f"/api/datasets/{dataset_id}/kpis/interpret", json={"query": "Average Salary"})
    assert resp.status_code == 200
    p2 = resp.json()
    assert p2["recommended_formula"] == "average"
    assert p2["field_mappings"]["measure_column"] == "Salary"
    assert p2["units"] == "currency"

    # 3. Active Headcount
    resp = client.post(f"/api/datasets/{dataset_id}/kpis/interpret", json={"query": "Active Employees"})
    assert resp.status_code == 200
    p3 = resp.json()
    assert p3["recommended_formula"] == "conditional_count"
    assert p3["field_mappings"]["filter_column"] == "Employment_Status"

    # 4. Attrition Rate
    resp = client.post(f"/api/datasets/{dataset_id}/kpis/interpret", json={"query": "Attrition Rate"})
    assert resp.status_code == 200
    p4 = resp.json()
    assert p4["recommended_formula"] == "rate_frequency"
    assert "candidate_denominators" in p4

def test_4_kpi_calculation_approval_enforcement(hr_sales_dataset):
    """Verify calculation is strictly rejected without explicit user approval."""
    dataset_id = hr_sales_dataset["dataset_id"]

    formula_spec = {
        "formula": "average",
        "field_mappings": {"measure_column": "Salary"},
        "units": "currency",
        "precision": 2
    }

    # Attempt execution without approval -> MUST FAIL
    unapproved_resp = client.post(
        f"/api/datasets/{dataset_id}/kpis/calculate",
        json={"formula_spec": formula_spec, "approved": False}
    )
    assert unapproved_resp.status_code == 400
    assert "approval" in unapproved_resp.json()["detail"].lower()

    # Attempt execution with approval -> SUCCESS
    approved_resp = client.post(
        f"/api/datasets/{dataset_id}/kpis/calculate",
        json={"formula_spec": formula_spec, "approved": True}
    )
    assert approved_resp.status_code == 200
    res = approved_resp.json()
    assert res["status"] == "validated"
    assert res["raw_value"] == pytest.approx(84500.0, 0.1)
    assert "$84,500.00" in res["formatted_display"]

def test_5_division_by_zero_and_precision():
    """Verify division by zero handling in rates and ratios."""
    df_empty = pd.DataFrame({"id": [], "status": []})
    spec = {
        "formula": "ratio_percentage",
        "field_mappings": {"denominator_type": "total_records"},
        "filters": [],
        "units": "percentage",
        "precision": 1
    }
    res = execute_kpi_calculation(df_empty, spec, approved=True)
    assert res["raw_value"] == 0.0
    assert "0.0%" in res["formatted_display"]
    assert any("zero" in w.lower() for w in res["warnings"])

def test_6_chart_recommendation_and_preview(hr_sales_dataset):
    """Verify chart engine recommends optimal visualization and returns aggregated preview points."""
    dataset_id = hr_sales_dataset["dataset_id"]

    # Categorical + Numerical -> Bar Chart
    resp = client.post(
        f"/api/datasets/{dataset_id}/charts/recommend",
        json={"selected_fields": ["Department", "Sales_Revenue"]}
    )
    assert resp.status_code == 200
    c1 = resp.json()
    assert c1["recommended_type"] in ["bar", "column"]
    assert len(c1["preview_data"]) > 0
    depts = [p["category"] for p in c1["preview_data"]]
    assert "Sales" in depts or "Engineering" in depts

    # Date + Numerical -> Line Chart
    resp2 = client.post(
        f"/api/datasets/{dataset_id}/charts/recommend",
        json={"selected_fields": ["Hire_Date", "Sales_Revenue"]}
    )
    assert resp2.status_code == 200
    c2 = resp2.json()
    assert c2["recommended_type"] in ["line", "area"]

def test_7_slicer_candidates_discovery(hr_sales_dataset):
    """Verify discovery of candidate slicer fields with distinct values."""
    dataset_id = hr_sales_dataset["dataset_id"]
    resp = client.get(f"/api/datasets/{dataset_id}/slicers/candidates")
    assert resp.status_code == 200
    slicers = {s["column"]: s for s in resp.json()["candidates"]}

    assert "Department" in slicers
    assert slicers["Department"]["field_type"] == "categorical"
    assert len(slicers["Department"]["options"]) == 3  # Engineering, Sales, Marketing

    assert "Hire_Date" in slicers
    assert slicers["Hire_Date"]["field_type"] == "date"

def test_8_dashboard_configuration_persistence_and_validation(hr_sales_dataset):
    """Verify saving dashboard configuration to SQLite, loading it, and cross-component validation."""
    dataset_id = hr_sales_dataset["dataset_id"]

    valid_config = {
        "theme_id": "midnight-executive",
        "kpi_slots": [
            {
                "kpi_name": "Average Salary",
                "status": "validated",
                "approved": True,
                "field_mappings": {"measure_column": "Salary"},
                "validated_result": {"formatted_display": "$84,500.00"}
            }
        ],
        "chart_slots": [
            {
                "title": "Revenue by Department",
                "selected_fields": ["Department", "Sales_Revenue"],
                "chosen_type": "bar"
            }
        ],
        "selected_slicers": ["Department", "Employment_Status"]
    }

    # Save
    save_resp = client.post(f"/api/datasets/{dataset_id}/config", json=valid_config)
    assert save_resp.status_code == 200
    sdata = save_resp.json()
    assert sdata["validation"]["status"] == "ready"
    assert sdata["validation"]["is_ready_for_generation"] is True

    # Load back
    load_resp = client.get(f"/api/datasets/{dataset_id}/config")
    assert load_resp.status_code == 200
    ldata = load_resp.json()
    assert ldata["status"] == "loaded"
    assert ldata["config"]["theme_id"] == "midnight-executive"
    assert len(ldata["config"]["kpi_slots"]) == 1

def test_9_cross_component_validation_blocks_stale_columns(hr_sales_dataset):
    """Verify validation flags and blocks configuration referencing nonexistent columns."""
    dataset_id = hr_sales_dataset["dataset_id"]

    invalid_config = {
        "theme_id": "emerald-nebula",
        "kpi_slots": [
            {
                "kpi_name": "Broken Metric",
                "status": "approved",
                "approved": True,
                "field_mappings": {"measure_column": "NONEXISTENT_FIELD_XYZ"}
            }
        ],
        "chart_slots": [],
        "selected_slicers": []
    }

    save_resp = client.post(f"/api/datasets/{dataset_id}/config", json=invalid_config)
    assert save_resp.status_code == 200
    v = save_resp.json()["validation"]
    assert v["status"] == "blocked"
    assert v["is_ready_for_generation"] is False
    assert any("NONEXISTENT_FIELD_XYZ" in issue["message"] for issue in v["validation_issues"])

def test_10_dashboard_title_suggestions(hr_sales_dataset):
    """Verify AI generates relevant dashboard title suggestions based on dataset metadata."""
    dataset_id = hr_sales_dataset["dataset_id"]
    resp = client.get(f"/api/datasets/{dataset_id}/titles/suggestions")
    assert resp.status_code == 200
    suggestions = resp.json()["suggestions"]
    assert len(suggestions) >= 2
    # Since dataset contains Employee_ID, salary, department -> workforce / HR titles
    assert any(any(k in s.lower() for k in ["workforce", "analytics", "headcount", "human resources", "talent"]) for s in suggestions)

def test_11_kpi_and_chart_title_suggestions(hr_sales_dataset):
    """Verify professional KPI display names and chart title recommendations."""
    dataset_id = hr_sales_dataset["dataset_id"]
    # KPI titles
    k_resp = client.post(
        f"/api/datasets/{dataset_id}/kpis/titles",
        json={"kpi_query": "Active Employees"}
    )
    assert k_resp.status_code == 200
    k_sug = k_resp.json()["suggestions"]
    assert "Active Workforce" in k_sug or "Current Employed Headcount" in k_sug

    # Chart titles for Department + Attrition
    c_resp = client.post(
        f"/api/datasets/{dataset_id}/charts/titles",
        json={"selected_fields": ["Department", "Attrition_Rate"], "recommended_type": "bar"}
    )
    assert c_resp.status_code == 200
    c_sug = c_resp.json()["suggestions"]
    assert any("attrition" in s.lower() and "department" in s.lower() for s in c_sug)

def test_12_logo_upload_validation_and_lifecycle(hr_sales_dataset):
    """Verify company logo upload validation, retrieval, and deletion."""
    dataset_id = hr_sales_dataset["dataset_id"]

    # 1. Invalid file format / spoofed content rejection
    bad_file = {"file": ("evil.exe", io.BytesIO(b"MZ\x90\x00executable"), "image/png")}
    bad_resp = client.post(f"/api/datasets/{dataset_id}/logo", files=bad_file)
    assert bad_resp.status_code == 400

    # 2. Valid PNG logo upload
    valid_png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"
    valid_file = {"file": ("company_logo.png", io.BytesIO(valid_png_bytes), "image/png")}
    up_resp = client.post(f"/api/datasets/{dataset_id}/logo", files=valid_file)
    assert up_resp.status_code == 200
    data = up_resp.json()
    assert data["status"] == "uploaded"
    assert "logo_url" in data

    # 3. Retrieve logo
    get_resp = client.get(f"/api/datasets/{dataset_id}/logo")
    assert get_resp.status_code == 200
    assert get_resp.content.startswith(b"\x89PNG")

    # 4. Delete logo
    del_resp = client.delete(f"/api/datasets/{dataset_id}/logo")
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "deleted"

    # 5. Retrieve after deletion -> 404
    get_del_resp = client.get(f"/api/datasets/{dataset_id}/logo")
    assert get_del_resp.status_code == 404

def test_13_dashboard_identity_persistence(hr_sales_dataset):
    """Verify dashboard title and logo metadata are persisted with configuration."""
    dataset_id = hr_sales_dataset["dataset_id"]

    config_with_identity = {
        "theme_id": "midnight-executive",
        "dashboard_title": "Enterprise Workforce Analytics Cockpit",
        "logo": {
            "has_logo": True,
            "filename": "acme_logo.png",
            "logo_url": f"/api/datasets/{dataset_id}/logo"
        },
        "kpi_slots": [],
        "chart_slots": [],
        "selected_slicers": []
    }

    save_resp = client.post(f"/api/datasets/{dataset_id}/config", json=config_with_identity)
    assert save_resp.status_code == 200

    load_resp = client.get(f"/api/datasets/{dataset_id}/config")
    assert load_resp.status_code == 200
    cfg = load_resp.json()["config"]
    assert cfg["dashboard_title"] == "Enterprise Workforce Analytics Cockpit"
    assert cfg["logo"]["has_logo"] is True

