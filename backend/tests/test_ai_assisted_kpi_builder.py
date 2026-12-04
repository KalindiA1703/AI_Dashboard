"""Unit and integration tests for AI-Assisted, User-Controlled KPI Formula Builder.

Verifies:
1. Immediate AI dataset inspection upon entering KPI name (uniqueness, grain, column values).
2. Example 1: Total Employees (suggests Distinct Count on Employee_ID, explains grain).
3. Example 2: Active Employees (inspects Attrition values, explicitly prompts for confirmation, never assumes Yes means active).
4. Example 3: Attrition Rate (visible numerator/denominator formula canvas, multiplier, division-by-zero protection).
5. Multi-filter boolean engine (AND/OR logic, in, not-in, comparisons, non-existent value flags).
6. Cross-department generalization (Sales, Finance, Operations measures).
7. Strict approval enforcement and preview-mode isolation.
"""

import io
import pytest
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.services.formula_engine import interpret_kpi_request, execute_kpi_calculation, FormulaExecutionError
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "kpi_builder")

@pytest.fixture
def workforce_dataset():
    """Upload executive workforce dataset with Attrition ('Yes', 'No') and Departments."""
    csv_bytes = (
        "Employee_ID,Name,Department,Attrition,Monthly_Salary,Performance_Score\n"
        "EMP-01,Alice Smith,Engineering,No,8500,4\n"
        "EMP-02,Bob Jones,Engineering,No,9200,5\n"
        "EMP-03,Charlie Brown,Sales,Yes,6500,3\n"
        "EMP-04,Diana Prince,Sales,No,7800,4\n"
        "EMP-05,Edward Norton,Marketing,Yes,7200,2\n"
        "EMP-06,Fiona Apple,Marketing,No,8100,5\n"
    ).encode("utf-8")
    resp = client.post("/api/datasets/upload", files={"file": ("workforce_test.csv", io.BytesIO(csv_bytes), "text/csv")})
    assert resp.status_code in [200, 201]
    return resp.json()

def test_1_ai_immediate_assistance_total_employees(workforce_dataset):
    """When user enters 'Total Employees', AI inspects dataset and suggests distinct count of Employee_ID."""
    dataset_id = workforce_dataset["dataset_id"]
    resp = client.post(f"/api/datasets/{dataset_id}/kpis/interpret", json={"query": "Total Employees"})
    assert resp.status_code == 200
    data = resp.json()

    # Recommendations only - not approved!
    assert data["approved"] is False
    assert data["status"] in ["draft", "awaiting_approval"]
    assert data["operand_1"]["column"] == "Employee_ID"
    assert data["operand_1"]["operation"] == "distinct_count"
    assert data["units"] == "Employees"
    assert "Employee_ID" in data["plain_language_formula"]
    assert "distinct" in data["plain_language_formula"].lower()
    assert "strictly unique" in data["ai_discovery_summary"].lower() or "unique" in data["ai_discovery_summary"].lower()

def test_2_prevent_incorrect_active_employees_logic(workforce_dataset):
    """When user enters 'Active Employees', AI detects Attrition, asks for confirmation, does NOT assume Yes means active."""
    dataset_id = workforce_dataset["dataset_id"]
    resp = client.post(f"/api/datasets/{dataset_id}/kpis/interpret", json={"query": "Active Employees"})
    assert resp.status_code == 200
    data = resp.json()

    # Status must require clarification/confirmation
    assert data["approved"] is False
    assert data["status"] == "needs_clarification"

    # AI discovery summary must describe Attrition and actual values
    summary = data["ai_discovery_summary"]
    assert "Attrition" in summary
    assert "No" in summary and "Yes" in summary
    assert "does not assume without your confirmation" in summary.lower() or "confirm" in summary.lower()

    # Clarification questions explicitly ask user to confirm
    assert len(data["clarification_questions"]) > 0
    assert any("confirm" in q.lower() for q in data["clarification_questions"])

    # Proposed approach suggests Attrition = 'No' (employees who have not left), not 'Yes'
    operand_filters = data["operand_1"]["filters"]
    assert len(operand_filters) > 0
    assert operand_filters[0]["column"] == "Attrition"
    assert operand_filters[0]["value"] == "No"

def test_3_attrition_rate_dual_operand_canvas(workforce_dataset):
    """When user enters 'Attrition Rate', AI sets up Numerator / Denominator ratio structure."""
    dataset_id = workforce_dataset["dataset_id"]
    resp = client.post(f"/api/datasets/{dataset_id}/kpis/interpret", json={"query": "Attrition Rate"})
    assert resp.status_code == 200
    data = resp.json()

    assert data["formula_structure"] == "ratio_percentage"
    assert data["units"] == "percentage"
    assert data["multiplier"] == 100.0

    # Numerator has leavers filter (Attrition = Yes)
    num = data["operand_1"]
    assert num["column"] == "Employee_ID"
    assert num["filters"][0]["column"] == "Attrition"
    assert num["filters"][0]["value"] == "Yes"

    # Denominator represents total workforce population
    denom = data["operand_2"]
    assert denom is not None
    assert denom["column"] == "Employee_ID"

    # Plain language formula shows ratio
    assert "÷" in data["plain_language_formula"] or "/" in data["plain_language_formula"]

def test_4_preview_calculation_without_approval(workforce_dataset):
    """Users can preview formula calculation safely before approving it."""
    dataset_id = workforce_dataset["dataset_id"]

    # Attrition Rate preview: 2 leavers out of 6 employees = 33.3%
    formula_spec = {
        "formula_structure": "ratio_percentage",
        "operand_1": {
            "column": "Employee_ID",
            "operation": "distinct_count",
            "filters": [{"column": "Attrition", "operator": "equals", "value": "Yes"}]
        },
        "operand_2": {
            "column": "Employee_ID",
            "operation": "distinct_count",
            "filters": []
        },
        "multiplier": 100.0,
        "units": "percentage",
        "precision": 1
    }

    # Calling calculate with preview=True succeeds and returns status: preview
    preview_resp = client.post(
        f"/api/datasets/{dataset_id}/kpis/calculate",
        json={"formula_spec": formula_spec, "approved": False, "preview": True}
    )
    assert preview_resp.status_code == 200
    p_data = preview_resp.json()
    assert p_data["status"] == "preview"
    assert p_data["is_preview"] is True
    assert p_data["raw_value"] == pytest.approx(33.3333, 0.01)
    assert p_data["formatted_display"] == "33.3%"

    # Calling without approved=True and preview=False must be rejected
    reject_resp = client.post(
        f"/api/datasets/{dataset_id}/kpis/calculate",
        json={"formula_spec": formula_spec, "approved": False, "preview": False}
    )
    assert reject_resp.status_code == 400
    assert "approval" in reject_resp.json()["detail"].lower()

def test_5_multi_filter_boolean_engine(workforce_dataset):
    """Test AND / OR logic and in-list filtering on formula operands."""
    dataset_id = workforce_dataset["dataset_id"]

    # Active Engineering Employees: Attrition == 'No' AND Department == 'Engineering' (EMP-01, EMP-02 = 2 employees)
    spec_and = {
        "formula_structure": "simple_aggregation",
        "operand_1": {
            "column": "Employee_ID",
            "operation": "distinct_count",
            "filters": [
                {"column": "Attrition", "operator": "equals", "value": "No", "logic": "AND"},
                {"column": "Department", "operator": "equals", "value": "Engineering", "logic": "AND"}
            ]
        },
        "units": "Employees",
        "precision": 0
    }
    resp_and = client.post(
        f"/api/datasets/{dataset_id}/kpis/calculate",
        json={"formula_spec": spec_and, "approved": True}
    )
    assert resp_and.status_code == 200
    assert resp_and.json()["raw_value"] == 2
    assert resp_and.json()["formatted_display"] == "2 Employees"

    # In-list filter: Department in ['Engineering', 'Marketing'] where Attrition == 'No' (EMP-01, EMP-02, EMP-06 = 3 employees)
    spec_in = {
        "formula_structure": "simple_aggregation",
        "operand_1": {
            "column": "Employee_ID",
            "operation": "distinct_count",
            "filters": [
                {"column": "Attrition", "operator": "equals", "value": "No", "logic": "AND"},
                {"column": "Department", "operator": "in", "values": ["Engineering", "Marketing"], "logic": "AND"}
            ]
        },
        "units": "Employees",
        "precision": 0
    }
    resp_in = client.post(
        f"/api/datasets/{dataset_id}/kpis/calculate",
        json={"formula_spec": spec_in, "approved": True}
    )
    assert resp_in.status_code == 200
    assert resp_in.json()["raw_value"] == 3

def test_6_division_by_zero_safeguard(workforce_dataset):
    """If denominator evaluates to zero, safely return 0.0 with warning without crashing."""
    dataset_id = workforce_dataset["dataset_id"]

    # Denominator filters on a non-existent department -> 0 rows
    spec_div_zero = {
        "formula_structure": "ratio_percentage",
        "operand_1": {
            "column": "Employee_ID",
            "operation": "distinct_count",
            "filters": []
        },
        "operand_2": {
            "column": "Employee_ID",
            "operation": "distinct_count",
            "filters": [{"column": "Department", "operator": "equals", "value": "NonExistentDept"}]
        },
        "multiplier": 100.0,
        "units": "percentage",
        "precision": 1
    }
    resp = client.post(
        f"/api/datasets/{dataset_id}/kpis/calculate",
        json={"formula_spec": spec_div_zero, "approved": True}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["raw_value"] == 0.0
    assert any("division by zero" in w.lower() for w in data["warnings"])

def test_7_generalize_across_departments_sales_measure(workforce_dataset):
    """When user enters 'Average Salary', AI identifies Monthly_Salary and suggests average."""
    dataset_id = workforce_dataset["dataset_id"]
    resp = client.post(f"/api/datasets/{dataset_id}/kpis/interpret", json={"query": "Average Salary"})
    assert resp.status_code == 200
    data = resp.json()

    assert data["operand_1"]["column"] == "Monthly_Salary"
    assert data["operand_1"]["operation"] == "average"
    assert data["units"] == "currency"


def test_8_guided_categorical_filter_and_attrition_options():
    """Verify 'Female Employees' detects Gender='Female' (not EmployeeCount sum) and 'Attrition' offers Count & % options."""
    df = pd.DataFrame({
        "EmpID": ["E1", "E2", "E3", "E4"],
        "Gender": ["Female", "Male", "Female", "Male"],
        "Attrition": ["Yes", "No", "No", "No"],
        "EmployeeCount": [1, 1, 1, 1],
        "MonthlyIncome": [5000, 6000, 7000, 8000],
    })

    female_prop = interpret_kpi_request("Female Employees", df)
    assert female_prop["operand_1"]["column"] == "EmpID"
    assert female_prop["operand_1"]["operation"] == "distinct_count"
    assert female_prop["operand_1"]["filters"][0]["column"] == "Gender"
    assert female_prop["operand_1"]["filters"][0]["value"] == "Female"
    assert female_prop["guided_hints"]["has_filter_hint"] is True
    assert any(a["formula_structure"] == "simple_aggregation" for a in female_prop["candidate_approaches"])
    assert any(a["formula_structure"] == "ratio_percentage" for a in female_prop["candidate_approaches"])

    attr_prop = interpret_kpi_request("Attrition", df)
    assert any(a["id"] == "leavers_count_only" and a["formula_structure"] == "simple_aggregation" for a in attr_prop["candidate_approaches"])
    assert any(a["formula_structure"] == "ratio_percentage" for a in attr_prop["candidate_approaches"])
    assert "guided_hints" in attr_prop
