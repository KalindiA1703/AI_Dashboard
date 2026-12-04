"""Comprehensive Unit & Integration Tests for AI Chart Recommendation Engine.

Validates:
1. HR Analytics: Department + Attrition (Yes/No) -> 100% Stacked visual with leavers and census calculations.
2. Temporal Trends: Month/Date + Attrition / Metrics -> Line / Area charts with time sequence.
3. Multi-Factor Categorical: Department + Gender + Attrition -> Matrix Heatmap with cell intensities.
4. Continuous Correlation: Age + Salary -> Scatter Plot with (x, y) coordinates.
5. Numerical Distribution: Salary -> Binned Histogram intervals.
6. Categorical Composition: Compact Dimension -> Donut Chart with percentage shares.
7. High Cardinality Categorical: Horizontal Bar Chart avoiding label crowding.
8. Pareto Analysis: Frequency bars + cumulative percentage line.
9. Pre-computed preview data for recommended visual and valid alternatives.
"""

import io
import pytest
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.services.chart_engine import recommend_chart_configuration
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "chart_rec")

@pytest.fixture
def enterprise_hr_dataset():
    """Create a rich enterprise HR dataset mirroring real-world organizational data."""
    data = {
        "Employee_ID": [f"EMP-{i:03d}" for i in range(1, 25)],
        "Department": [
            "Sales", "Sales", "Sales", "Sales", "Sales", "Sales", "Sales", "Sales",
            "Engineering", "Engineering", "Engineering", "Engineering", "Engineering", "Engineering",
            "Marketing", "Marketing", "Marketing", "Marketing",
            "HR", "HR", "HR",
            "Finance", "Finance", "Finance"
        ],
        "Gender": [
            "Female", "Male", "Male", "Female", "Male", "Female", "Male", "Female",
            "Male", "Male", "Female", "Male", "Female", "Male",
            "Female", "Female", "Male", "Male",
            "Female", "Male", "Female",
            "Male", "Female", "Male"
        ],
        "Attrition": [
            "Yes", "No", "No", "Yes", "No", "No", "Yes", "No",
            "No", "Yes", "No", "No", "No", "No",
            "Yes", "No", "No", "Yes",
            "No", "No", "Yes",
            "No", "No", "No"
        ],
        "Performance_Rating": [
            "High", "Medium", "High", "Low", "Medium", "High", "Low", "Medium",
            "High", "Low", "High", "High", "Medium", "Medium",
            "Low", "Medium", "High", "Low",
            "Medium", "High", "Low",
            "High", "Medium", "High"
        ],
        "Salary": [
            65000, 72000, 80000, 58000, 75000, 90000, 62000, 71000,
            110000, 105000, 125000, 98000, 115000, 130000,
            70000, 74000, 82000, 68000,
            60000, 64000, 59000,
            85000, 92000, 88000
        ],
        "Age": [
            28, 34, 41, 26, 38, 45, 29, 36,
            31, 29, 35, 42, 33, 48,
            27, 32, 39, 25,
            30, 44, 28,
            37, 43, 35
        ],
        "Exit_Month": [
            "2023-01", "2023-02", "2023-03", "2023-04", "2023-05", "2023-06",
            "2023-07", "2023-08", "2023-09", "2023-10", "2023-11", "2023-12",
            "2023-01", "2023-02", "2023-03", "2023-04", "2023-05", "2023-06",
            "2023-07", "2023-08", "2023-09", "2023-10", "2023-11", "2023-12"
        ]
    }
    return pd.DataFrame(data)


def test_hr_attrition_by_department(enterprise_hr_dataset):
    """Case 1: User selects Attrition and Department.
    
    AI must inspect actual Yes/No values, recognize binary status, and recommend
    a 100% Stacked Bar/Column chart comparing relative attrition composition.
    """
    res = recommend_chart_configuration(enterprise_hr_dataset, ["Department", "Attrition"])
    assert res["status"] == "success"
    assert res["recommended_type"] in ["stacked_100_column", "stacked_100_bar"]
    assert "clustered_column" in res["alternative_types"] or "clustered_bar" in res["alternative_types"]
    assert "bar" in res["alternative_types"]
    assert len(res["preview_data"]) > 0

    # Verify preview points include percentages and categories
    first_pt = res["preview_data"][0]
    assert "category" in first_pt
    assert "series" in first_pt
    assert "pct" in first_pt
    assert "value" in first_pt

    # Verify pre-computed alternatives exist
    assert "clustered_column" in res["previews_by_type"] or "clustered_bar" in res["previews_by_type"]
    assert "bar" in res["previews_by_type"]


def test_temporal_attrition_trend(enterprise_hr_dataset):
    """Case 2: User selects Exit_Month and Attrition.
    
    AI must detect date/month time dimension and recommend a Line or Area chart.
    """
    res = recommend_chart_configuration(enterprise_hr_dataset, ["Exit_Month", "Attrition"])
    assert res["status"] == "success"
    assert res["recommended_type"] == "line"
    assert "area" in res["alternative_types"]
    assert len(res["preview_data"]) > 0
    assert "line" in res["previews_by_type"]
    assert "area" in res["previews_by_type"]


def test_three_fields_department_gender_attrition(enterprise_hr_dataset):
    """Case 3: User selects Department, Gender and Attrition.
    
    AI must determine roles (2 categorical dimensions + 1 binary status)
    and recommend a Matrix Heatmap or Clustered Visual.
    """
    res = recommend_chart_configuration(enterprise_hr_dataset, ["Department", "Gender", "Attrition"])
    assert res["status"] == "success"
    assert res["recommended_type"] in ["heatmap", "clustered_column"]
    assert len(res["preview_data"]) > 0
    if res["recommended_type"] == "heatmap":
        pt = res["preview_data"][0]
        assert "x_category" in pt
        assert "y_category" in pt
        assert "value" in pt


def test_numeric_correlation_age_salary(enterprise_hr_dataset):
    """Case 4: User selects Age and Salary (2 continuous numeric variables).
    
    AI must recommend a Scatter Plot to inspect correlation and clustering.
    """
    res = recommend_chart_configuration(enterprise_hr_dataset, ["Age", "Salary"])
    assert res["status"] == "success"
    assert res["recommended_type"] == "scatter"
    assert "histogram" in res["alternative_types"]
    assert len(res["preview_data"]) > 0
    pt = res["preview_data"][0]
    assert "x" in pt
    assert "y" in pt


def test_single_numeric_salary_distribution(enterprise_hr_dataset):
    """Case 5: User selects Salary alone.
    
    AI must recommend a Histogram displaying binned numeric distribution.
    """
    res = recommend_chart_configuration(enterprise_hr_dataset, ["Salary"])
    assert res["status"] == "success"
    assert res["recommended_type"] == "histogram"
    assert len(res["preview_data"]) > 0
    pt = res["preview_data"][0]
    assert "category" in pt
    assert "value" in pt
    assert "bin_low" in pt


def test_single_categorical_donut_shares(enterprise_hr_dataset):
    """Case 6: User selects Department alone (compact cardinality = 5).
    
    AI must recommend a Donut Chart displaying clean proportional shares.
    """
    res = recommend_chart_configuration(enterprise_hr_dataset, ["Department"])
    assert res["status"] == "success"
    assert res["recommended_type"] == "donut"
    assert "column" in res["alternative_types"] or "bar" in res["alternative_types"]
    assert len(res["preview_data"]) == 5  # 5 distinct departments


def test_categorical_numeric_comparison(enterprise_hr_dataset):
    """Case 7: User selects Department and Salary.
    
    AI must recommend Column/Bar chart and include Pareto or Table in alternatives.
    """
    res = recommend_chart_configuration(enterprise_hr_dataset, ["Department", "Salary"])
    assert res["status"] == "success"
    assert res["recommended_type"] in ["column", "bar"]
    assert len(res["preview_data"]) > 0
    assert "pareto" in res["previews_by_type"] or "table" in res["previews_by_type"]


def test_api_chart_recommend_endpoint():
    """Case 8: Verify HTTP API endpoint integrates seamlessly with new engine."""
    csv_bytes = (
        "Department,Attrition,Salary,Join_Date\n"
        "Sales,Yes,65000,2022-01-01\n"
        "Sales,No,72000,2022-02-01\n"
        "Engineering,No,110000,2022-03-01\n"
        "Engineering,Yes,95000,2022-04-01\n"
        "Marketing,No,80000,2022-05-01\n"
    ).encode("utf-8")

    files = {"file": ("test_chart_data.csv", io.BytesIO(csv_bytes), "text/csv")}
    upload_resp = client.post("/api/datasets/upload", files=files, data={"dataset_name": "Test Chart Data"})
    assert upload_resp.status_code == 201
    dataset_id = upload_resp.json()["dataset_id"]

    rec_resp = client.post(
        f"/api/datasets/{dataset_id}/charts/recommend",
        json={"selected_fields": ["Department", "Attrition"]}
    )
    assert rec_resp.status_code == 200
    rec = rec_resp.json()
    assert rec["recommended_type"] in ["stacked_100_column", "stacked_100_bar"]
    assert "previews_by_type" in rec
    assert len(rec["preview_data"]) > 0
    assert len(rec["assumptions_limitations"]) > 0


def test_comprehensive_catalogue_with_treemap_and_pie(enterprise_hr_dataset):
    """Verify that comprehensive chart options (Pie, Donut, Treemap, Clustered, Stacked) are generated."""
    res = recommend_chart_configuration(enterprise_hr_dataset, ["Department", "Attrition"])
    assert res["status"] == "success"
    # Verify catalogue contains at least 6 valid alternatives
    assert len(res["alternative_types"]) >= 6
    assert "treemap" in res["previews_by_type"]
    assert "pie" in res["previews_by_type"]
    assert "donut" in res["previews_by_type"]
    assert "stacked_100_column" in res["previews_by_type"]
    assert "heatmap" in res["previews_by_type"]
    
    # Verify treemap data structure
    treemap_data = res["previews_by_type"]["treemap"]
    assert len(treemap_data) > 0
    assert "category" in treemap_data[0]
    assert "value" in treemap_data[0]
    assert "pct" in treemap_data[0]


def test_two_categorical_gender_and_attrition(enterprise_hr_dataset):
    """Test specifically Gender vs Attrition: compact 2-group split should recommend Pie Chart (not stacked)."""
    res = recommend_chart_configuration(enterprise_hr_dataset, ["Gender", "Attrition"])
    assert res["status"] == "success"
    assert res["recommended_type"] == "pie"
    # Verify stacked, donut, treemap and clustered alternatives remain ready
    for expected_type in ["pie", "donut", "treemap", "clustered_column", "stacked_100_column", "bar"]:
        assert expected_type in res["previews_by_type"], f"Expected {expected_type} in previews_by_type"
        assert len(res["previews_by_type"][expected_type]) > 0


def test_diverse_chart_recommendations_across_domains():
    """Verify distinct datasets recommend the most fitting visuals instead of stacked-only."""
    # 1. Economy Time-Series (integer Year + GDP -> Line Chart sorted chronologically)
    econ_df = pd.DataFrame({
        "Year": [2022, 2020, 2023, 2021],
        "GDP": [3.4, 2.7, 3.7, 3.1],
    })
    res_econ = recommend_chart_configuration(econ_df, ["Year", "GDP"])
    assert res_econ["recommended_type"] == "line"
    assert [p["category"] for p in res_econ["preview_data"]] == ["2020", "2021", "2022", "2023"]

    # 2. High-skew Sales Categories -> Pareto Chart
    sales_df = pd.DataFrame({
        "Product": ["A", "B", "C", "D", "E", "F", "G", "H"],
        "Sales": [50000, 30000, 10000, 2000, 1500, 1000, 500, 300],
    })
    res_sales = recommend_chart_configuration(sales_df, ["Product", "Sales"])
    assert res_sales["recommended_type"] == "pareto"

    # 3. Single Binary Demographic -> Pie Chart
    demo_df = pd.DataFrame({"Gender": ["Female", "Male", "Female", "Female"]})
    res_demo = recommend_chart_configuration(demo_df, ["Gender"])
    assert res_demo["recommended_type"] == "pie"

    # 4. 8 JobRoles + Attrition -> Clustered Bar (not stacked bar)
    roles_df = pd.DataFrame({
        "JobRole": [f"Role_{i}" for i in range(1, 9)] * 2,
        "Attrition": ["Yes", "No"] * 8,
    })
    res_roles = recommend_chart_configuration(roles_df, ["JobRole", "Attrition"])
    assert res_roles["recommended_type"] == "clustered_bar"

