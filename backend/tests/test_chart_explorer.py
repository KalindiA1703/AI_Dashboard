"""Unit and integration tests for Interactive 3D Chart Explorer, Chart Story & Universal Hidden Insights Engine."""

import pytest
import pandas as pd
import numpy as np
from fastapi.testclient import TestClient

from app.main import app
from tests.auth_helpers import make_authenticated_client
from app.services.chart_explorer_service import (
    generate_chart_story,
    evaluate_and_build_3d_model,
    discover_universal_hidden_insights,
    explore_chart_comprehensive
)

client = make_authenticated_client(app, "chart_explorer")


# -----------------------------------------------------------------------------
# FIXTURES ACROSS MULTIPLE DOMAINS (Sales, Finance, HR, Operations)
# -----------------------------------------------------------------------------

@pytest.fixture
def sales_ecommerce_df() -> pd.DataFrame:
    """Multi-dimensional E-commerce Sales dataset."""
    np.random.seed(101)
    n = 250
    regions = np.random.choice(["North", "South", "East", "West"], n)
    categories = np.random.choice(["Electronics", "Furniture", "Apparel", "Office Supplies"], n)
    segments = np.random.choice(["Corporate", "Consumer", "Small Business"], n)
    
    # Synthetic correlated measures
    sales = np.random.exponential(400, n) + 50.0
    profit = sales * 0.28 + np.random.normal(15, 10, n)
    discount = np.random.uniform(0.0, 0.3, n)
    returned = np.random.choice(["Yes", "No"], n, p=[0.12, 0.88])
    dates = pd.date_range("2023-01-01", periods=n, freq="D")

    return pd.DataFrame({
        "Order_ID": [f"ORD-{i+1000}" for i in range(n)],
        "Region": regions,
        "Category": categories,
        "Segment": segments,
        "Sales": sales,
        "Profit": profit,
        "Discount": discount,
        "Returned": returned,
        "Order_Date": dates
    })


@pytest.fixture
def financial_budget_df() -> pd.DataFrame:
    """Corporate Financial & Expense dataset."""
    np.random.seed(202)
    n = 180
    cost_centers = np.random.choice(["Operations", "Marketing", "Technology", "Executive", "Customer Support"], n)
    expense_types = np.random.choice(["Travel", "Software", "Equipment", "Contractors", "Facilities"], n)
    quarters = np.random.choice(["2023-Q1", "2023-Q2", "2023-Q3", "2023-Q4"], n)
    
    budget = np.random.uniform(5000, 50000, n)
    actual_spend = budget * np.random.uniform(0.85, 1.25, n)
    audit_flag = np.random.choice(["Flagged", "Approved"], n, p=[0.18, 0.82])

    return pd.DataFrame({
        "Transaction_ID": [f"TX-{i+500}" for i in range(n)],
        "Cost_Center": cost_centers,
        "Expense_Type": expense_types,
        "Quarter": quarters,
        "Budget_Allocated": budget,
        "Actual_Spend": actual_spend,
        "Audit_Status": audit_flag
    })


# -----------------------------------------------------------------------------
# 1. CHART STORY TESTS
# -----------------------------------------------------------------------------

def test_chart_story_extremes_and_distribution(sales_ecommerce_df):
    """Verify Chart Story correctly extracts highest, lowest, spread, and concentration."""
    chart = {
        "id": "c1",
        "title": "Sales by Region",
        "chosen_type": "column",
        "selected_fields": ["Region", "Sales"],
        "field_mappings": {"x_axis": "Region", "y_axis": "Sales", "aggregation": "sum"}
    }

    story = generate_chart_story(sales_ecommerce_df, chart, total_unfiltered_rows=len(sales_ecommerce_df))
    assert story["metric_label"] == "Total Sales"
    assert story["dimension_label"] == "Region"
    assert len(story["highlights"]) == 4
    assert len(story["narrative_paragraphs"]) >= 3
    assert len(story["group_comparisons"]) == 4

    # High vs Low verification
    grp = sales_ecommerce_df.groupby("Region")["Sales"].sum().sort_values(ascending=False)
    assert story["group_comparisons"][0]["category"] == grp.index[0]
    assert story["group_comparisons"][-1]["category"] == grp.index[-1]
    assert story["group_comparisons"][0]["value"] == pytest.approx(grp.iloc[0], rel=1e-2)


def test_chart_story_empty_and_filter_slice():
    """Verify safe handling of empty filter slices."""
    empty_df = pd.DataFrame(columns=["Region", "Sales"])
    chart = {
        "id": "c1",
        "title": "Sales by Region",
        "selected_fields": ["Region", "Sales"],
        "field_mappings": {"x_axis": "Region", "y_axis": "Sales"}
    }
    story = generate_chart_story(empty_df, chart, total_unfiltered_rows=100)
    assert "No data available" in story["summary"]


# -----------------------------------------------------------------------------
# 2. 3D SPATIAL MODEL & FALLBACK TESTS
# -----------------------------------------------------------------------------

def test_3d_model_supported_column_chart():
    """Verify column chart generates valid 3D pedestal bar coordinates without synthetic variables."""
    chart = {
        "chosen_type": "column",
        "selected_fields": ["Region", "Sales"],
        "field_mappings": {"x_axis": "Region", "y_axis": "Sales"},
        "preview_data": [
            {"category": "North", "value": 25000},
            {"category": "South", "value": 18000},
            {"category": "East", "value": 31000}
        ]
    }
    res = evaluate_and_build_3d_model(pd.DataFrame(), chart)
    assert res["supports_3d"] is True
    assert res["model_type"] == "pedestal_bars"
    assert len(res["three_d_data"]["nodes"]) == 3
    for node in res["three_d_data"]["nodes"]:
        assert "position" in node
        assert "dimensions" in node
        assert node["position"]["y"] > 0
        assert node["dimensions"]["height"] > 0


def test_3d_model_clustered_and_heatmap_matrix():
    """Verify clustered and heatmap charts produce a genuine 3D X/Z grid."""
    chart = {
        "chosen_type": "clustered_column",
        "selected_fields": ["Region", "Category", "Sales"],
        "field_mappings": {"x_axis": "Region", "series": "Category", "y_axis": "Sales"},
        "preview_data": [
            {"category": "North", "series": "Electronics", "value": 15000},
            {"category": "North", "series": "Furniture", "value": 10000},
            {"category": "South", "series": "Electronics", "value": 12000},
            {"category": "South", "series": "Furniture", "value": 8000}
        ]
    }
    res = evaluate_and_build_3d_model(pd.DataFrame(), chart)
    assert res["supports_3d"] is True
    assert res["model_type"] == "clustered_bars"
    assert len(res["three_d_data"]["nodes"]) == 4
    # Ensure both X and Z vary across nodes
    x_positions = {n["position"]["x"] for n in res["three_d_data"]["nodes"]}
    z_positions = {n["position"]["z"] for n in res["three_d_data"]["nodes"]}
    assert len(x_positions) == 2
    assert len(z_positions) == 2


def test_3d_unsupported_charts_honest_fallback():
    """Verify treemap, funnel, table, and pareto charts fall back with clear explanations."""
    for unsupported_type in ["treemap", "funnel", "table", "pareto"]:
        chart = {
            "chosen_type": unsupported_type,
            "selected_fields": ["Category", "Sales"],
            "preview_data": [{"category": "A", "value": 100}]
        }
        res = evaluate_and_build_3d_model(pd.DataFrame(), chart)
        assert res["supports_3d"] is False
        assert res["mode"] == "expanded_2d"
        assert res["fallback_type"] == "expanded_2d"
        assert len(res["reason"]) > 20


# -----------------------------------------------------------------------------
# 3. UNIVERSAL HIDDEN INSIGHTS ENGINE (SALES, FINANCE, HR)
# -----------------------------------------------------------------------------

def test_universal_insights_sales_domain(sales_ecommerce_df):
    """Verify engine discovers correlation and subgroup disparities on a pure Sales dataset."""
    chart = {
        "id": "c_sales",
        "title": "Sales by Region",
        "chosen_type": "column",
        "selected_fields": ["Region", "Sales"],
        "field_mappings": {"x_axis": "Region", "y_axis": "Sales", "aggregation": "sum"}
    }
    insights = discover_universal_hidden_insights(sales_ecommerce_df, chart, len(sales_ecommerce_df))
    assert len(insights) >= 1

    # Verify at least one technique was discovered (Correlation, Disparity, or Rate)
    techniques = [i["technique"] for i in insights]
    assert any(t in ["Correlation Scan", "Subgroup Disparity", "Rate Multiplier"] for t in techniques)

    # Check evidence format
    for ins in insights:
        assert "headline" in ins
        assert "evidence" in ins
        assert "interpretation" in ins
        assert "limitations" in ins
        assert "exploration_data" in ins
        assert ins["exploration_data"]["items"] is not None


def test_universal_insights_financial_domain(financial_budget_df):
    """Verify engine adapts to Financial & Budget datasets without any domain code."""
    chart = {
        "id": "c_finance",
        "title": "Budget by Cost Center",
        "chosen_type": "bar",
        "selected_fields": ["Cost_Center", "Actual_Spend"],
        "field_mappings": {"x_axis": "Cost_Center", "y_axis": "Actual_Spend", "aggregation": "sum"}
    }
    insights = discover_universal_hidden_insights(financial_budget_df, chart, len(financial_budget_df))
    assert len(insights) >= 1
    # Check that it did NOT assume HR columns
    headlines_text = " ".join(i["headline"] for i in insights)
    assert "attrition" not in headlines_text.lower()
    assert "jobrole" not in headlines_text.lower()


def test_universal_insights_sample_size_guardrails():
    """Verify low sample sizes correctly yield empty findings rather than fabricated patterns."""
    tiny_df = pd.DataFrame({
        "Category": ["A", "B", "C"],
        "Metric": [10.0, 20.0, 30.0]
    })
    chart = {
        "id": "c_tiny",
        "selected_fields": ["Category", "Metric"],
        "field_mappings": {"x_axis": "Category", "y_axis": "Metric"}
    }
    insights = discover_universal_hidden_insights(tiny_df, chart, len(tiny_df))
    assert len(insights) == 0


def test_universal_insights_mitigation_strategy(sales_ecommerce_df):
    """Verify that discovered insights include actionable, domain-tailored mitigation strategies."""
    chart = {
        "id": "c_sales_mitigation",
        "title": "Sales by Payment Method",
        "chosen_type": "column",
        "selected_fields": ["Payment_Method", "Sales"],
        "field_mappings": {"x_axis": "Payment_Method", "y_axis": "Sales", "aggregation": "sum"}
    }
    insights = discover_universal_hidden_insights(sales_ecommerce_df, chart, len(sales_ecommerce_df))
    assert len(insights) >= 1
    for ins in insights:
        assert "mitigation_strategy" in ins
        strat = ins["mitigation_strategy"]
        assert "recommended_action" in strat and len(strat["recommended_action"]) > 10
        assert "action_steps" in strat and len(strat["action_steps"]) >= 2
        assert "potential_benefit" in strat and len(strat["potential_benefit"]) > 10


# -----------------------------------------------------------------------------
# 4. API INTEGRATION TEST
# -----------------------------------------------------------------------------

def test_api_chart_explore_endpoint():
    """Test full integration with FastAPI endpoint /api/datasets/{dataset_id}/charts/explore."""
    import io
    csv_bytes = (
        "Department,Revenue,Headcount\n"
        "Engineering,420000,14\n"
        "Sales,680000,22\n"
        "Marketing,210000,8\n"
        "Finance,310000,6\n"
    ).encode("utf-8")
    up = client.post(
        "/api/datasets/upload",
        files={"file": ("explore_test.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"dataset_name": "Chart Explorer Test"},
    )
    assert up.status_code == 201, up.text
    dataset_id = up.json()["dataset_id"]
    first_col = "Department"
    second_col = "Revenue"

    payload = {
        "chart": {
            "id": "test_chart",
            "title": f"Test Visual for {first_col}",
            "chosen_type": "column",
            "selected_fields": [first_col, second_col],
            "field_mappings": {"x_axis": first_col, "y_axis": second_col},
            "preview_data": [
                {"category": "Sample 1", "value": 100},
                {"category": "Sample 2", "value": 200}
            ]
        },
        "active_filters": []
    }

    resp = client.post(f"/api/datasets/{dataset_id}/charts/explore", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    assert "chart_story" in data
    assert "three_d_capability" in data
    assert "hidden_insights" in data
    assert "total_dataset_rows" in data


# -----------------------------------------------------------------------------
# 5. ANCHOR-CENTRIC DRILL-DOWN SPECIFIC TESTS
# -----------------------------------------------------------------------------

def test_anchor_centric_insights_payment_mode_drill():
    """Verify that a Payment Mode vs Revenue chart identifies Payment_Mode as anchor
    and correctly cross-drills into Region and Returned risk.
    """
    df = pd.DataFrame({
        "Payment_Mode": ["UPI"] * 50 + ["Cash"] * 50 + ["Card"] * 50,
        "Revenue": [100.0] * 50 + [80.0] * 50 + [120.0] * 50,
        "Region": (["North"] * 40 + ["South"] * 10) + (["North"] * 10 + ["South"] * 40) + (["East"] * 50),
        "Returned": (["No"] * 48 + ["Yes"] * 2) + (["Yes"] * 30 + ["No"] * 20) + (["No"] * 45 + ["Yes"] * 5)
    })
    chart = {
        "id": "c_pay",
        "title": "Revenue by Payment Mode",
        "chosen_type": "pie",
        "selected_fields": ["Payment_Mode", "Revenue"],
        "field_mappings": {"x_axis": "Payment_Mode", "y_axis": "Revenue"}
    }
    insights = discover_universal_hidden_insights(df, chart, len(df))
    assert len(insights) >= 1

    # Check that insights directly reference Payment_Mode
    combined_headlines = " ".join(i["headline"] for i in insights)
    assert "Payment_Mode" in combined_headlines or any("Payment_Mode" in i["evidence"] for i in insights)

    # Check that Rate Multiplier caught the massive Cash Return disparity (60% vs 4%)
    rate_insights = [i for i in insights if i["technique"] == "Rate Multiplier"]
    assert len(rate_insights) >= 1
    assert "Returned" in rate_insights[0]["headline"] or "Returned" in rate_insights[0]["evidence"]


def test_anchor_centric_insights_department_attrition_drill():
    """Verify that an HR Department chart anchors on Department and detects Attrition risk and overwork."""
    df = pd.DataFrame({
        "Department": ["Sales"] * 60 + ["R&D"] * 60 + ["HR"] * 60,
        "Headcount": [1] * 180,
        "Attrition": (["Yes"] * 35 + ["No"] * 25) + (["Yes"] * 5 + ["No"] * 55) + (["Yes"] * 8 + ["No"] * 52),
        "OverTime": (["Yes"] * 45 + ["No"] * 15) + (["No"] * 50 + ["Yes"] * 10) + (["No"] * 45 + ["Yes"] * 15)
    })
    chart = {
        "id": "c_hr",
        "title": "Headcount by Department",
        "chosen_type": "column",
        "selected_fields": ["Department", "Headcount"],
        "field_mappings": {"x_axis": "Department", "y_axis": "Headcount"}
    }
    insights = discover_universal_hidden_insights(df, chart, len(df))
    assert len(insights) >= 1

    # Should detect Attrition rate disparity across Department
    rate_insights = [i for i in insights if i["technique"] == "Rate Multiplier"]
    assert len(rate_insights) >= 1
    assert "Attrition" in rate_insights[0]["headline"]
    assert "Sales" in rate_insights[0]["headline"]


def test_anchor_centric_insights_gender_attrition_drill():
    """Verify that a Gender by Attrition chart anchors on Gender and detects Attrition rate disparity in Gender."""
    df = pd.DataFrame({
        "Gender": ["Male"] * 60 + ["Female"] * 40,
        "Attrition": (["Yes"] * 25 + ["No"] * 35) + (["Yes"] * 5 + ["No"] * 35),
        "Age": [30] * 100,
        "Department": ["Sales"] * 50 + ["R&D"] * 50
    })
    chart = {
        "id": "c_gender_att",
        "title": "Attrition by Gender",
        "chosen_type": "bar",
        "selected_fields": ["Gender", "Attrition"],
        "field_mappings": {"x_axis": "Gender", "y_axis": "Attrition"}
    }
    insights = discover_universal_hidden_insights(df, chart, len(df))
    assert len(insights) >= 1

    rate_insights = [i for i in insights if i["technique"] == "Rate Multiplier"]
    assert len(rate_insights) >= 1
    assert "Gender" in rate_insights[0]["headline"]
    assert "Male" in rate_insights[0]["headline"]
    assert "Attrition" in rate_insights[0]["headline"]


