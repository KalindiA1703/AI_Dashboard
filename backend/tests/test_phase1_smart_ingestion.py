"""Phase 1 Tests: Smart CSV/Excel ingestion, complexity detection, and mode switching."""

import io
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "phase1")


def test_standard_hr_csv_stays_in_standard_mode():
    """Simple clean HR CSV stays in fast Standard Mode."""
    csv_content = (
        "employee_id,department,salary\n"
        "E01,Engineering,95000\n"
        "E02,Sales,72000\n"
        "E03,HR,68000\n"
    ).encode("utf-8")
    resp = client.post(
        "/api/datasets/upload",
        files={"file": ("hr_simple.csv", io.BytesIO(csv_content), "text/csv")},
        data={"dataset_name": "HR Simple", "analysis_mode": "auto"},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["analysis_mode"] == "standard"
    assert data["complexity_profile"]["recommended_mode"] == "standard"
    assert data["row_count"] == 3


def test_medium_hr_1500_rows_37_cols_stays_in_standard_mode():
    """Standard 1,500-row x 37-col HR spreadsheet without advanced signals stays in Standard Mode."""
    cols = ["employee_id", "department", "salary", "attrition"] + [f"attr_{i}" for i in range(33)]
    header = ",".join(cols)
    rows = [header]
    for i in range(1500):
        extra = ",".join(str((i + j) % 5) for j in range(33))
        rows.append(f"E{i:04d},HR,{50000 + (i % 1000)},{'Yes' if i % 10 == 0 else 'No'},{extra}")
    csv_bytes = "\n".join(rows).encode("utf-8")

    resp = client.post(
        "/api/datasets/upload",
        files={"file": ("hr_1500x37.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"dataset_name": "HR 1500x37", "analysis_mode": "auto"},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["row_count"] == 1500
    assert data["column_count"] == 37
    assert data["analysis_mode"] == "standard"
    assert data["complexity_profile"]["recommended_mode"] == "standard"
    assert data["complexity_profile"]["score"] == 0


def test_semicolon_cp1252_csv_auto_parsed_and_triggers_advanced_mode():
    """Semicolon-delimited CP1252 CSV with preamble and 16-digit IDs uploads cleanly in Advanced Mode."""
    lines = [
        "Quarterly Economic Report - Confidential",
        "",
        "Account_ID;Region;Revenue_INR;Fiscal_Period",
        "123456789012345678;Müller Region;₹12,34,567.89;2025-Q1",
        "987654321098765432;São Paulo;₹4,50,000.00;2025-Q2",
        "111122223333444455;Delhi;₹8,20,000.50;2025-Q3",
    ]
    csv_bytes = "\n".join(lines).encode("cp1252", errors="replace")
    resp = client.post(
        "/api/datasets/upload",
        files={"file": ("macro_semi.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"dataset_name": "Macro Report", "analysis_mode": "auto"},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["row_count"] == 3
    assert data["column_count"] == 4
    assert data["analysis_mode"] == "advanced"
    assert any("delimiter" in r.lower() or "preamble" in r.lower() for r in data["complexity_profile"]["reasons"])
    # High-precision 18-digit Account_ID must be preserved intact as string
    assert data["sample_rows"][0]["Account_ID"] == "123456789012345678"


def test_large_3000_row_dataset_triggers_advanced_mode():
    """3,000-row dataset triggers Advanced Level Mode automatically."""
    rows = ["order_id,region,amount"]
    for i in range(3000):
        rows.append(f"ORD-{i},{['North', 'South', 'East'][i % 3]},{100 + (i % 50)}")
    csv_bytes = "\n".join(rows).encode("utf-8")

    resp = client.post(
        "/api/datasets/upload",
        files={"file": ("sales_3k.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"analysis_mode": "auto"},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["row_count"] == 3000
    assert data["analysis_mode"] == "advanced"
    assert any("3,000 rows" in r for r in data["complexity_profile"]["reasons"])


def test_multisheet_excel_and_reparse_sheet_switch():
    """Multi-sheet Excel exposes available_sheets and supports /reparse to switch sheets."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame({"Dept": ["HR", "Ops"], "Headcount": [12, 30]}).to_excel(
            writer, sheet_name="Summary", index=False
        )
        pd.DataFrame({"Country": ["IN", "US", "DE"], "GDP_Growth": [6.8, 2.4, 1.1]}).to_excel(
            writer, sheet_name="Macro_Data", index=False
        )
    buf.seek(0)

    resp = client.post(
        "/api/datasets/upload",
        files={
            "file": (
                "multi_sheet.xlsx",
                buf,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"analysis_mode": "auto"},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["available_sheets"] == ["Summary", "Macro_Data"]
    assert data["selected_sheet"] == "Summary"
    assert data["analysis_mode"] == "advanced"

    # Switch to Macro_Data sheet
    ds_id = data["dataset_id"]
    rep = client.post(f"/api/datasets/{ds_id}/reparse", json={"sheet_name": "Macro_Data"})
    assert rep.status_code == 200, rep.text
    rep_data = rep.json()
    assert rep_data["selected_sheet"] == "Macro_Data"
    assert rep_data["row_count"] == 3
    assert [c["name"] for c in rep_data["columns"]] == ["Country", "GDP_Growth"]


def test_manual_mode_toggle_persists():
    """User can toggle between Standard Mode and Advanced Mode anytime."""
    csv_content = "a,b\n1,x\n2,y\n".encode("utf-8")
    resp = client.post(
        "/api/datasets/upload",
        files={"file": ("tiny.csv", io.BytesIO(csv_content), "text/csv")},
        data={"analysis_mode": "auto"},
    )
    assert resp.status_code == 201
    ds_id = resp.json()["dataset_id"]
    assert resp.json()["analysis_mode"] == "standard"

    toggle = client.post(f"/api/datasets/{ds_id}/mode", json={"mode": "advanced"})
    assert toggle.status_code == 200
    assert toggle.json()["analysis_mode"] == "advanced"

    toggle_back = client.post(f"/api/datasets/{ds_id}/mode", json={"mode": "standard"})
    assert toggle_back.status_code == 200
    assert toggle_back.json()["analysis_mode"] == "standard"
