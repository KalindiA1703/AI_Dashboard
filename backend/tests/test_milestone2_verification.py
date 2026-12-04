"""Milestone 2 Verification Test Suite: End-to-end ingestion and inspection validation.

Verifies:
1. Valid CSV upload flow and inspection structure.
2. Valid Excel (.xlsx) upload flow and inspection structure.
3. Invalid disguised binary/executable upload rejection.
4. Empty file upload rejection.
5. Oversized file (> 50 MiB) upload rejection with HTTP 413.
6. Data quality warnings and sample row serialization integrity.
"""

import io
from pathlib import Path
import pytest
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "milestone2")

def test_1_valid_csv_upload_flow():
    """Verify valid CSV upload returns full inspection schema."""
    csv_bytes = (
        "employee_id,department,salary,bonus_pct,is_active\n"
        "101,Engineering,95000,10.5,true\n"
        "102,Product,88000,,true\n"
        "103,Marketing,72000,5.0,false\n"
        "101,Engineering,95000,10.5,true\n"  # Exact duplicate row
        "105,Design,,7.5,true\n"
    ).encode("utf-8")

    files = {"file": ("staff_records.csv", io.BytesIO(csv_bytes), "text/csv")}
    resp = client.post("/api/datasets/upload", files=files, data={"dataset_name": "Staff Records"})

    assert resp.status_code == 201, f"Failed with {resp.text}"
    data = resp.json()

    assert data["dataset_name"] == "Staff Records"
    assert data["row_count"] == 5
    assert data["column_count"] == 5
    assert data["duplicate_rows_count"] == 1
    assert len(data["logical_fingerprint"]) == 64
    assert len(data["sample_rows"]) == 5
    
    # Check column metrics
    cols = {c["name"]: c for c in data["columns"]}
    assert "department" in cols
    assert "salary" in cols
    assert cols["salary"]["null_count"] == 1
    assert cols["bonus_pct"]["null_count"] == 1

    # Check quality warnings
    warnings = data["quality_warnings"]
    assert any(w["category"] == "duplicate_rows" for w in warnings)

def test_2_valid_excel_upload_flow():
    """Verify valid Excel (.xlsx) workbook upload returns full inspection schema."""
    buf = io.BytesIO()
    df = pd.DataFrame({
        "Quarter": ["Q1", "Q2", "Q3", "Q4"],
        "Revenue": [150000.0, 185000.5, 210000.0, 195000.0],
        "Target_Met": [True, True, True, False]
    })
    df.to_excel(buf, index=False, engine="openpyxl")
    buf.seek(0)

    files = {"file": ("fiscal_report.xlsx", buf, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    resp = client.post("/api/datasets/upload", files=files, data={"dataset_name": "Fiscal 2026"})

    assert resp.status_code == 201, f"Failed with {resp.text}"
    data = resp.json()

    assert data["dataset_name"] == "Fiscal 2026"
    assert data["row_count"] == 4
    assert data["column_count"] == 3
    assert data["duplicate_rows_count"] == 0
    assert len(data["sample_rows"]) == 4

def test_3_invalid_file_rejected():
    """Verify spoofed executable disguised as CSV is rejected with HTTP 400."""
    fake_exe = b"MZ\x90\x00\x03\x00\x00\x00THIS_IS_A_BINARY_PAYLOAD"
    files = {"file": ("dangerous.csv", io.BytesIO(fake_exe), "text/csv")}
    resp = client.post("/api/datasets/upload", files=files)

    assert resp.status_code == 400
    assert "executable" in resp.json()["detail"].lower()

def test_4_empty_file_rejected():
    """Verify completely empty file is rejected with HTTP 400."""
    files = {"file": ("blank.csv", io.BytesIO(b""), "text/csv")}
    resp = client.post("/api/datasets/upload", files=files)

    assert resp.status_code == 400
    assert "empty" in resp.json()["detail"].lower()

def test_5_oversized_file_rejected(monkeypatch):
    """Verify payload exceeding streaming threshold is rejected with HTTP 413."""
    # Temporarily set max upload to 512 bytes for testing
    monkeypatch.setattr(settings, "MAX_UPLOAD_BYTES", 512)

    oversized_data = b"x" * 1024
    files = {"file": ("huge_dataset.csv", io.BytesIO(oversized_data), "text/csv")}
    resp = client.post("/api/datasets/upload", files=files)

    assert resp.status_code == 413
    assert "limit" in resp.json()["detail"].lower()
