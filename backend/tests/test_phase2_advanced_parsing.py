"""Phase 2 Tests: Advanced currency/unit parsing, mixed/fiscal dates, partial coerce/drop, and undo."""

import io
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.services.advanced_parsers import parse_advanced_numeric, parse_advanced_datetime
from app.services.cleaning import profile_data_quality, execute_cleaning_action
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "phase2")


def test_advanced_numeric_parser_handles_indian_euro_accounting_and_units():
    assert parse_advanced_numeric("₹12,34,567.89") == 1234567.89
    assert parse_advanced_numeric("INR 45,000") == 45000.0
    assert parse_advanced_numeric("(1,250.00)") == -1250.0
    assert parse_advanced_numeric("1.234,56") == 1234.56
    assert parse_advanced_numeric("2.5M") == 2_500_000.0
    assert parse_advanced_numeric("3.2 Cr") == 32_000_000.0
    assert parse_advanced_numeric("4.5L") == 450_000.0
    assert abs(parse_advanced_numeric("50 bps") - 0.005) < 1e-9
    assert parse_advanced_numeric("TBD") is None


def test_advanced_datetime_parser_handles_excel_serial_and_fiscal_periods():
    assert parse_advanced_datetime("2025-Q2") == pd.Timestamp("2025-04-01")
    assert parse_advanced_datetime("Q4 2024") == pd.Timestamp("2024-10-01")
    assert parse_advanced_datetime("FY24-25") == pd.Timestamp("2024-04-01")
    assert parse_advanced_datetime("2024M03") == pd.Timestamp("2024-03-01")
    assert parse_advanced_datetime(45321) == pd.Timestamp("2024-01-30")
    assert parse_advanced_datetime("25/01/2025", dayfirst=True) == pd.Timestamp("2025-01-25")


def test_partial_numeric_coerce_and_drop_with_undo():
    csv_bytes = (
        "Region,Revenue_INR,Fiscal_Period\n"
        "North,₹12,34,567.89,2025-Q1\n"
        "South,(1,250.00),2025-Q2\n"
        "East,2.5M,2025-Q3\n"
        "West,TBD,2025-Q4\n"
    ).encode("utf-8")

    #Wait: note unquoted Indian comma inside CSV would split columns if not quoted! Let's quote Revenue_INR properly.
    csv_bytes = (
        'Region,Revenue_INR,Fiscal_Period\n'
        'North,"₹12,34,567.89",2025-Q1\n'
        'South,"(1,250.00)",2025-Q2\n'
        'East,2.5M,2025-Q3\n'
        'West,TBD,2025-Q4\n'
    ).encode("utf-8")

    up = client.post(
        "/api/datasets/upload",
        files={"file": ("adv_sales.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"analysis_mode": "auto"},
    )
    assert up.status_code == 201, up.text
    ds = up.json()
    assert ds["analysis_mode"] == "advanced"
    ds_id = ds["dataset_id"]

    prof = client.get(f"/api/datasets/{ds_id}/profile").json()
    issue_ids = {i["id"] for i in prof["issues"]}
    assert "issue_number_as_text_Revenue_INR" in issue_ids
    assert "issue_unparsed_date_Fiscal_Period" in issue_ids

    # Apply coerce conversion on Revenue_INR
    res_num = client.post(
        f"/api/datasets/{ds_id}/clean/apply",
        json={
            "action": "convert_type",
            "params": {"column": "Revenue_INR", "target_type": "numeric", "on_error": "coerce"},
            "approved": True,
        },
    )
    assert res_num.status_code == 200, res_num.text
    after_num = res_num.json()
    assert after_num["state_index"] == 1
    assert after_num["sample_rows"][0]["Revenue_INR"] == 1234567.89
    assert after_num["sample_rows"][1]["Revenue_INR"] == -1250.0
    assert after_num["sample_rows"][2]["Revenue_INR"] == 2500000.0
    assert after_num["sample_rows"][3]["Revenue_INR"] is None

    # Apply fiscal period standardization
    res_dt = client.post(
        f"/api/datasets/{ds_id}/clean/apply",
        json={
            "action": "convert_type",
            "params": {"column": "Fiscal_Period", "target_type": "datetime", "on_error": "coerce"},
            "approved": True,
        },
    )
    assert res_dt.status_code == 200, res_dt.text
    after_dt = res_dt.json()
    assert after_dt["state_index"] == 2
    assert after_dt["sample_rows"][0]["Fiscal_Period"].startswith("2025-01-01")
    assert after_dt["sample_rows"][1]["Fiscal_Period"].startswith("2025-04-01")

    # Undo step 2 -> Fiscal_Period reverts to "2025-Q1" while Revenue_INR stays converted
    undo1 = client.post(f"/api/datasets/{ds_id}/undo")
    assert undo1.status_code == 200
    assert undo1.json()["state_index"] == 1
    assert undo1.json()["sample_rows"][0]["Fiscal_Period"] == "2025-Q1"
    assert undo1.json()["sample_rows"][0]["Revenue_INR"] == 1234567.89


def test_standard_mode_does_not_emit_advanced_date_cards_on_simple_hr():
    df = pd.DataFrame({
        "Employee_ID": ["E1", "E2", "E3", "E4"],
        "Hire_Date": ["2023-01-10", "2023-02-15", "2023-03-20", "2023-04-25"],
        "Salary": [90000, 80000, 75000, 95000],
    })
    std_issues = profile_data_quality(df, mode="standard")
    assert not any(i["category"] == "date_standardization" for i in std_issues)
    adv_issues = profile_data_quality(df, mode="advanced")
    assert any(i["category"] == "date_standardization" for i in adv_issues)
