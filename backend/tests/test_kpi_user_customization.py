import pytest
import pandas as pd
from fastapi.testclient import TestClient
from app.main import app
from app.services.formula_engine import execute_kpi_calculation
from app.core.config import settings
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "kpi_custom")

def test_kpi_user_customization_journey():
    # 1. Upload executive workforce fixture
    from pathlib import Path
    fixture_path = Path(__file__).parent / "fixtures" / "executive_workforce.csv"
    with open(fixture_path, "rb") as f:
        resp = client.post("/api/datasets/upload", files={"file": ("executive_workforce.csv", f, "text/csv")})
    assert resp.status_code in [200, 201]
    dataset_id = resp.json()["dataset_id"]

    # 2. Test column unique values endpoint for Attrition
    val_resp = client.get(f"/api/datasets/{dataset_id}/columns/Attrition/values")
    assert val_resp.status_code == 200
    val_data = val_resp.json()
    assert val_data["column"] == "Attrition"
    assert "No" in val_data["unique_values"]
    assert "Yes" in val_data["unique_values"]

    # 3. Test column unique values for Department
    dept_resp = client.get(f"/api/datasets/{dataset_id}/columns/Department/values")
    assert dept_resp.status_code == 200
    assert "Sales" in dept_resp.json()["unique_values"]
    assert "Engineering" in dept_resp.json()["unique_values"]

    # 4. Test KPI 1: Total Employees (Distinct Employee_ID)
    kpi1_spec = {
        "formula": "distinct_count",
        "field_mappings": {"entity_column": "Employee_ID"},
        "filters": [],
        "units": "count",
        "precision": 0
    }
    kpi1_res = client.post(f"/api/datasets/{dataset_id}/kpis/calculate", json={"formula_spec": kpi1_spec, "approved": True})
    assert kpi1_res.status_code == 200
    assert kpi1_res.json()["raw_value"] == 16
    assert kpi1_res.json()["formatted_display"] == "16"

    # 5. Test KPI 2: Active Employees (Distinct Employee_ID where Attrition == 'No')
    kpi2_spec = {
        "formula": "distinct_count",
        "field_mappings": {"entity_column": "Employee_ID"},
        "filters": [{"column": "Attrition", "operator": "equals", "value": "No"}],
        "units": "count",
        "precision": 0
    }
    kpi2_res = client.post(f"/api/datasets/{dataset_id}/kpis/calculate", json={"formula_spec": kpi2_spec, "approved": True})
    assert kpi2_res.status_code == 200
    assert kpi2_res.json()["raw_value"] == 12
    assert kpi2_res.json()["formatted_display"] == "12"

    # 6. Test KPI 3: Left Employees (Distinct Employee_ID where Attrition == 'Yes')
    kpi3_spec = {
        "formula": "distinct_count",
        "field_mappings": {"entity_column": "Employee_ID"},
        "filters": [{"column": "Attrition", "operator": "equals", "value": "Yes"}],
        "units": "count",
        "precision": 0
    }
    kpi3_res = client.post(f"/api/datasets/{dataset_id}/kpis/calculate", json={"formula_spec": kpi3_spec, "approved": True})
    assert kpi3_res.status_code == 200
    assert kpi3_res.json()["raw_value"] == 4
    assert kpi3_res.json()["formatted_display"] == "4"

    # 7. Test KPI 4: Attrition Rate (4 / 16 * 100 = 25.0%)
    kpi4_spec = {
        "formula": "ratio_percentage",
        "field_mappings": {
            "entity_column": "Employee_ID",
            "denominator_type": "total_records",
            "multiplier": 100
        },
        "filters": [{"column": "Attrition", "operator": "equals", "value": "Yes"}],
        "units": "percentage",
        "precision": 1
    }
    kpi4_res = client.post(f"/api/datasets/{dataset_id}/kpis/calculate", json={"formula_spec": kpi4_spec, "approved": True})
    assert kpi4_res.status_code == 200
    assert kpi4_res.json()["raw_value"] == 25.0
    assert kpi4_res.json()["formatted_display"] == "25.0%"
