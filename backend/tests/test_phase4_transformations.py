"""Phase 4 Tests: Structural ETL transformations, 3000-row E2E pipeline, and full undo safety."""

import io
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "phase4")


def test_unpivot_derive_split_merge_rename_drop_and_undo_e2e():
    """Verify all structural transformations go through checkpointing and can be undone step-by-step."""
    csv_bytes = (
        'Country,Location,2021,2022,2023\n'
        'India,"Mumbai, MH",100,120,150\n'
        'USA,"Austin, TX",200,210,240\n'
    ).encode("utf-8")

    up = client.post(
        "/api/datasets/upload",
        files={"file": ("wide_gdp.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"analysis_mode": "auto"},
    )
    assert up.status_code == 201, up.text
    ds_id = up.json()["dataset_id"]
    assert up.json()["analysis_mode"] == "advanced"

    # 1. Split Location -> City, State
    r1 = client.post(
        f"/api/datasets/{ds_id}/clean/apply",
        json={
            "action": "split_column",
            "params": {"column": "Location", "delimiter": ", ", "new_columns": ["City", "State"]},
            "approved": True,
        },
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["state_index"] == 1
    assert r1.json()["sample_rows"][0]["City"] == "Mumbai"
    assert r1.json()["sample_rows"][0]["State"] == "MH"

    # 2. Drop original Location
    r2 = client.post(
        f"/api/datasets/{ds_id}/clean/apply",
        json={"action": "drop_columns", "params": {"columns": ["Location"]}, "approved": True},
    )
    assert r2.status_code == 200
    assert r2.json()["state_index"] == 2
    assert all(c["name"] != "Location" for c in r2.json()["columns"])

    # 3. Unpivot 2021, 2022, 2023 -> Year, GDP
    r3 = client.post(
        f"/api/datasets/{ds_id}/clean/apply",
        json={
            "action": "unpivot_melt",
            "params": {
                "id_vars": ["Country", "City", "State"],
                "value_vars": ["2021", "2022", "2023"],
                "var_name": "Year",
                "value_name": "GDP",
            },
            "approved": True,
        },
    )
    assert r3.status_code == 200, r3.text
    assert r3.json()["state_index"] == 3
    assert r3.json()["row_count"] == 6

    # 4. Derive Double_GDP = GDP * 2
    r4 = client.post(
        f"/api/datasets/{ds_id}/clean/apply",
        json={
            "action": "derive_column",
            "params": {"new_column": "Double_GDP", "operation": "multiply", "col_a": "GDP", "constant": 2},
            "approved": True,
        },
    )
    assert r4.status_code == 200, r4.text
    assert r4.json()["state_index"] == 4
    assert r4.json()["sample_rows"][0]["Double_GDP"] == 200.0

    # 5. Rename Double_GDP -> GDP_2X
    r5 = client.post(
        f"/api/datasets/{ds_id}/clean/apply",
        json={"action": "rename_column", "params": {"column": "Double_GDP", "new_name": "GDP_2X"}, "approved": True},
    )
    assert r5.status_code == 200
    assert r5.json()["state_index"] == 5
    assert any(c["name"] == "GDP_2X" for c in r5.json()["columns"])

    # Undo back step-by-step all the way to State 0
    for expected_state in (4, 3, 2, 1, 0):
        u = client.post(f"/api/datasets/{ds_id}/undo")
        assert u.status_code == 200, u.text
        assert u.json()["state_index"] == expected_state

    # At State 0, original wide 2-row schema is restored intact
    final = client.get(f"/api/datasets/{ds_id}").json()
    assert final["row_count"] == 2
    assert [c["name"] for c in final["columns"]] == ["Country", "Location", "2021", "2022", "2023"]


def test_winsorize_outliers_and_undo():
    rows = ["id,amount"] + [f"R{i},{100 + (i % 10)}" for i in range(20)] + ["R99,50000"]
    csv_bytes = "\n".join(rows).encode("utf-8")
    up = client.post(
        "/api/datasets/upload",
        files={"file": ("outliers.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"analysis_mode": "advanced"},
    )
    assert up.status_code == 201
    ds_id = up.json()["dataset_id"]

    res = client.post(
        f"/api/datasets/{ds_id}/clean/apply",
        json={"action": "winsorize_outliers", "params": {"column": "amount", "method": "iqr"}, "approved": True},
    )
    assert res.status_code == 200
    assert res.json()["state_index"] == 1
    assert res.json()["row_count"] == 21

    undo = client.post(f"/api/datasets/{ds_id}/undo")
    assert undo.status_code == 200
    assert undo.json()["state_index"] == 0


def test_3000_row_messy_sales_economy_pipeline_with_undo():
    """End-to-end 3,000-row messy Sales & Economy CSV: Advanced Mode ON, clean, transform, undo."""
    header = "Order_ID,Channel,Revenue_INR,Cost_INR,Fiscal_Period"
    rows = [header]
    channels = ["Facebook Ads", "Facebok Ads", "Google Ads", "U.S.A.", "USA"]
    for i in range(3000):
        ch = channels[i % len(channels)]
        rev = '"₹1,25,000"' if i % 4 == 0 else ("2.5M" if i % 4 == 1 else ("(500)" if i % 100 == 0 else "45000"))
        cost = "30000" if i % 2 == 0 else "25000"
        q = f"2025-Q{(i % 4) + 1}"
        rows.append(f"ORD-{100000 + i},{ch},{rev},{cost},{q}")

    csv_bytes = "\n".join(rows).encode("utf-8")
    up = client.post(
        "/api/datasets/upload",
        files={"file": ("vast_sales_3k.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"analysis_mode": "auto"},
    )
    assert up.status_code == 201, up.text
    ds = up.json()
    assert ds["row_count"] == 3000
    assert ds["analysis_mode"] == "advanced"
    ds_id = ds["dataset_id"]

    # Convert Revenue_INR -> numeric
    c1 = client.post(
        f"/api/datasets/{ds_id}/clean/apply",
        json={
            "action": "convert_type",
            "params": {"column": "Revenue_INR", "target_type": "numeric", "on_error": "coerce"},
            "approved": True,
        },
    )
    assert c1.status_code == 200, c1.text
    assert c1.json()["state_index"] == 1

    # Standardize Fiscal_Period -> datetime
    c2 = client.post(
        f"/api/datasets/{ds_id}/clean/apply",
        json={
            "action": "convert_type",
            "params": {"column": "Fiscal_Period", "target_type": "datetime", "on_error": "coerce"},
            "approved": True,
        },
    )
    assert c2.status_code == 200, c2.text
    assert c2.json()["state_index"] == 2

    # Derive Profit = Revenue_INR - Cost_INR
    c3 = client.post(
        f"/api/datasets/{ds_id}/clean/apply",
        json={
            "action": "derive_column",
            "params": {"new_column": "Profit", "operation": "subtract", "col_a": "Revenue_INR", "col_b": "Cost_INR"},
            "approved": True,
        },
    )
    assert c3.status_code == 200, c3.text
    assert c3.json()["state_index"] == 3
    assert any(c["name"] == "Profit" for c in c3.json()["columns"])

    # Undo Profit creation -> state 2
    u = client.post(f"/api/datasets/{ds_id}/undo")
    assert u.status_code == 200
    assert u.json()["state_index"] == 2
    assert all(c["name"] != "Profit" for c in u.json()["columns"])


def test_transform_suggestions_endpoint_gives_relevant_examples():
    """Smart Transform Coach suggests Profit (not Unpivot) on long sales data, and Unpivot on wide year data."""
    sales_csv = (
        "Region,Revenue_INR,Marketing_Spend_INR\n"
        "North,250000,50000\n"
        "South,180000,30000\n"
    ).encode("utf-8")
    up_sales = client.post(
        "/api/datasets/upload",
        files={"file": ("sales_sug.csv", io.BytesIO(sales_csv), "text/csv")},
    )
    assert up_sales.status_code == 201
    sug_sales = client.get(f"/api/datasets/{up_sales.json()['dataset_id']}/transform-suggestions").json()
    ids_sales = [s["id"] for s in sug_sales["suggestions"]]
    assert "suggest_derive_profit" in ids_sales
    assert "suggest_unpivot_wide_periods" not in ids_sales

    wide_csv = (
        "Country,2021,2022,2023\n"
        "India,100,120,150\n"
        "USA,200,210,240\n"
    ).encode("utf-8")
    up_wide = client.post(
        "/api/datasets/upload",
        files={"file": ("wide_sug.csv", io.BytesIO(wide_csv), "text/csv")},
    )
    assert up_wide.status_code == 201
    sug_wide = client.get(f"/api/datasets/{up_wide.json()['dataset_id']}/transform-suggestions").json()
    ids_wide = [s["id"] for s in sug_wide["suggestions"]]
    assert "suggest_unpivot_wide_periods" in ids_wide
