"""Phase 5 Tests: Advanced KPI AI Interpreter, calculations, INR formatting, and runtime cross-filtering."""

import io
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.services.formula_engine import interpret_kpi_request, execute_kpi_calculation
from app.services.dashboard_runtime import execute_dashboard_cross_filter
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "phase5")


def _sample_advanced_df() -> pd.DataFrame:
    return pd.DataFrame({
        "Order_ID": ["O1", "O2", "O3", "O4"],
        "Channel": ["Facebook Ads", "Facebook Ads", "Google Ads", "Google Ads"],
        "Revenue_INR": [60000.0, 40000.0, 80000.0, 70000.0],
        "Marketing_Spend_INR": [15000.0, 10000.0, 15000.0, 10000.0],
        "Fiscal_Period": pd.to_datetime(["2025-01-01", "2025-01-01", "2025-04-01", "2025-04-01"]),
    })


def test_advanced_kpi_interpret_and_execute_all_patterns():
    df = _sample_advanced_df()

    # 1. Profit Margin % = (250000 - 50000) / 250000 * 100 = 80.0%
    p_margin = interpret_kpi_request("Profit Margin %", df, mode="advanced")
    assert p_margin["formula_structure"] == "margin_percentage"
    r_margin = execute_kpi_calculation(df, p_margin, approved=True)
    assert abs(r_margin["raw_value"] - 80.0) < 1e-6
    assert r_margin["formatted_display"] == "80.0%"

    # 2. ROAS = 250000 / 50000 = 5.00x
    p_roas = interpret_kpi_request("ROAS", df, mode="advanced")
    assert p_roas["units"] == "x"
    r_roas = execute_kpi_calculation(df, p_roas, approved=True)
    assert abs(r_roas["raw_value"] - 5.0) < 1e-6
    assert r_roas["formatted_display"] == "5.00x"

    # 3. ROI % = (250000 - 50000) / 50000 * 100 = 400.0%
    p_roi = interpret_kpi_request("ROI %", df, mode="advanced")
    r_roi = execute_kpi_calculation(df, p_roi, approved=True)
    assert abs(r_roi["raw_value"] - 400.0) < 1e-6
    assert r_roi["formatted_display"] == "400.0%"

    # 4. AOV = 250000 / 4 = ₹62,500.00
    p_aov = interpret_kpi_request("AOV", df, mode="advanced")
    r_aov = execute_kpi_calculation(df, p_aov, approved=True)
    assert abs(r_aov["raw_value"] - 62500.0) < 1e-6
    assert r_aov["formatted_display"] == "₹62,500.00"

    # 5. CAC = 50000 / 4 = ₹12,500.00
    p_cac = interpret_kpi_request("CAC", df, mode="advanced")
    r_cac = execute_kpi_calculation(df, p_cac, approved=True)
    assert abs(r_cac["raw_value"] - 12500.0) < 1e-6
    assert r_cac["formatted_display"] == "₹12,500.00"

    # 6. Net Profit = 250000 - 50000 = ₹200,000.00
    p_profit = interpret_kpi_request("Net Profit", df, mode="advanced")
    r_profit = execute_kpi_calculation(df, p_profit, approved=True)
    assert abs(r_profit["raw_value"] - 200000.0) < 1e-6
    assert r_profit["formatted_display"] == "₹200,000.00"

    # 7. QoQ Growth %: Q1 (100000) -> Q2 (150000) = +50.0%
    p_growth = interpret_kpi_request("QoQ Revenue Growth", df, mode="advanced")
    assert p_growth["formula_structure"] == "period_growth"
    r_growth = execute_kpi_calculation(df, p_growth, approved=True)
    assert abs(r_growth["raw_value"] - 50.0) < 1e-6
    assert r_growth["formatted_display"] == "50.0%"

    # 8. Median Revenue_INR: sorted [40k, 60k, 70k, 80k] -> median 65000.0
    p_med = interpret_kpi_request("Median Revenue_INR", df, mode="advanced")
    r_med = execute_kpi_calculation(df, p_med, approved=True)
    assert abs(r_med["raw_value"] - 65000.0) < 1e-6
    assert r_med["formatted_display"] == "₹65,000.00"


def test_standard_mode_kpi_interpretation_untouched():
    df = _sample_advanced_df()
    # In Standard Mode, ROAS does not invoke advanced interpreter
    p_std = interpret_kpi_request("ROAS", df, mode="standard")
    assert p_std["formula_structure"] == "simple_aggregation"


def test_cross_filter_preserves_roas_and_roi_over_100():
    df = _sample_advanced_df()
    p_roas = interpret_kpi_request("ROAS", df, mode="advanced")
    p_roi = interpret_kpi_request("ROI %", df, mode="advanced")
    p_roas["approved"] = True
    p_roi["approved"] = True

    res = execute_dashboard_cross_filter(
        df=df,
        active_filters=[{"column": "Channel", "operator": "equals", "value": "Google Ads"}],
        kpi_slots=[p_roas, p_roi],
        chart_slots=[],
    )
    kpis = res["kpi_slots"]
    # Google Ads: Rev = 150000, Spend = 25000 -> ROAS = 6.00x, ROI = 500.0%
    assert abs(kpis[0]["validated_result"]["raw_value"] - 6.0) < 1e-6
    assert kpis[0]["validated_result"]["formatted_display"] == "6.00x"
    assert abs(kpis[1]["validated_result"]["raw_value"] - 500.0) < 1e-6
    assert kpis[1]["validated_result"]["formatted_display"] == "500.0%"


def test_api_interpret_respects_dataset_analysis_mode():
    rows = ["Order_ID,Revenue_INR,Marketing_Spend_INR"]
    for i in range(3000):
        rows.append(f"ORD-{i},10000,2000")
    csv_bytes = "\n".join(rows).encode("utf-8")

    up = client.post(
        "/api/datasets/upload",
        files={"file": ("kpi_adv_1k.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"analysis_mode": "auto"},
    )
    assert up.status_code == 201
    ds = up.json()
    assert ds["analysis_mode"] == "advanced"

    interp = client.post(f"/api/datasets/{ds['dataset_id']}/kpis/interpret", json={"query": "ROAS"})
    assert interp.status_code == 200
    prop = interp.json()
    assert prop["units"] == "x"

    calc = client.post(
        f"/api/datasets/{ds['dataset_id']}/kpis/calculate",
        json={"formula_spec": prop, "approved": True, "preview": False},
    )
    assert calc.status_code == 200
    assert calc.json()["formatted_display"] == "5.00x"
