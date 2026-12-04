"""Acceptance Tests T-01, AT-P2-001..003: Ingestion API and streaming limits."""

import io
import os
import stat
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.services.storage import StorageEngine
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "ingestion_api")

def test_health_check_localhost_boundary():
    """Verify application binds and reports localhost 127.0.0.1 (DL-010)."""
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["host"] == "127.0.0.1"
    assert data["status"] == "healthy"

def test_t01_at_p2_001_csv_upload_and_inspection():
    """T-01, AT-P2-001, AT-P2-003: Upload valid CSV, verify inspection metrics and original hash."""
    csv_content = (
        "department,salary,active\n"
        "Engineering,95000,true\n"
        "Sales,75000,true\n"
        "Marketing,,false\n"
        "Engineering,95000,true\n"  # Duplicate row
    ).encode("utf-8")
    
    files = {"file": ("test_employees.csv", io.BytesIO(csv_content), "text/csv")}
    resp = client.post("/api/datasets/upload", files=files, data={"dataset_name": "Employee Dataset"})
    
    assert resp.status_code == 201
    data = resp.json()
    
    assert data["dataset_name"] == "Employee Dataset"
    assert data["row_count"] == 4
    assert data["column_count"] == 3
    assert data["duplicate_rows_count"] == 1
    
    # Check null count for Marketing salary
    salary_col = next(c for c in data["columns"] if c["name"] == "salary")
    assert salary_col["null_count"] == 1
    
    # Verify original file is saved in isolated workspace dir and set to read-only (AT-P2-002, T-01)
    ds_paths = StorageEngine().get_dataset_paths(data["dataset_id"])
    orig_file = ds_paths["original_dir"] / data["original_filename"]
    assert orig_file.exists()
    mode = os.stat(orig_file).st_mode
    # Check write bit is unset
    assert not (mode & stat.S_IWUSR)

def test_t01_spoofed_executable_rejected():
    """T-01: Upload of PE executable disguised as .csv must be rejected immediately."""
    fake_csv_payload = b"MZ\x90\x00\x03\x00\x00\x00FAKE_EXECUTABLE_CONTENT"
    files = {"file": ("malware.csv", io.BytesIO(fake_csv_payload), "text/csv")}
    
    resp = client.post("/api/datasets/upload", files=files)
    assert resp.status_code == 400
    assert "Executable binary content is strictly prohibited" in resp.json()["detail"]

def test_t01_streaming_limit_enforced(monkeypatch):
    """T-01: Payload exceeding 50 MiB limit is rejected with HTTP 413 without disk exhaustion."""
    # Temporarily set max upload to 1 KiB for fast testing
    monkeypatch.setattr(settings, "MAX_UPLOAD_BYTES", 1024)
    
    large_payload = b"a" * 2048
    files = {"file": ("large_file.csv", io.BytesIO(large_payload), "text/csv")}
    
    resp = client.post("/api/datasets/upload", files=files)
    assert resp.status_code == 413
    assert "limit" in resp.json()["detail"].lower()

def test_at_p2_001_excel_upload_and_inspection():
    """AT-P2-001: Upload valid Excel (.xlsx) file and verify inspection response."""
    import pandas as pd
    excel_buffer = io.BytesIO()
    df = pd.DataFrame({
        "Product": ["Widget A", "Widget B", "Widget A"],
        "Revenue": [1200.5, 850.0, 1200.5],
        "Units": [10, 5, 10]
    })
    df.to_excel(excel_buffer, index=False, engine="openpyxl")
    excel_buffer.seek(0)

    files = {"file": ("sales_data.xlsx", excel_buffer, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    resp = client.post("/api/datasets/upload", files=files, data={"dataset_name": "Sales Q1"})

    assert resp.status_code == 201
    data = resp.json()
    assert data["dataset_name"] == "Sales Q1"
    assert data["row_count"] == 3
    assert data["column_count"] == 3
    assert data["duplicate_rows_count"] == 1
    assert len(data["quality_warnings"]) >= 1

def test_empty_csv_rejected():
    """Upload of an empty file must be rejected with 400 Bad Request."""
    files = {"file": ("empty.csv", io.BytesIO(b""), "text/csv")}
    resp = client.post("/api/datasets/upload", files=files)
    assert resp.status_code == 400
    assert "empty" in resp.json()["detail"].lower()


def test_excel_upload_with_dates_blank_cells_mixed_types_and_numbers():
    """End-to-end test verifying Excel upload with Timestamps, blank cells, mixed types, and numbers.
    Guarantees no 'Object of type Timestamp is not JSON serializable' error occurs.
    """
    import pandas as pd
    import numpy as np

    excel_buffer = io.BytesIO()
    df = pd.DataFrame({
        "DateCol": [pd.Timestamp("2023-01-15 09:30:00"), pd.NaT, pd.Timestamp("2024-06-20 18:00:00")],
        "NumericCol": [100, None, 250],
        "FloatCol": [12.5, 99.99, float("nan")],
        "BlankCol": [None, None, None],
        "MixedCol": ["alpha", 12345, None]
    })
    df.to_excel(excel_buffer, index=False, engine="openpyxl")
    excel_buffer.seek(0)

    files = {
        "file": (
            "complex_dataset.xlsx",
            excel_buffer,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
    }
    resp = client.post("/api/datasets/upload", files=files, data={"dataset_name": "Complex Excel Test"})

    assert resp.status_code == 201, f"Upload failed with {resp.status_code}: {resp.text}"
    data = resp.json()

    assert data["dataset_name"] == "Complex Excel Test"
    assert data["row_count"] == 3
    assert data["column_count"] == 5

    sample_rows = data["sample_rows"]
    assert len(sample_rows) == 3

    # 1. DateCol: Timestamps converted to ISO 8601 strings, NaT converted to JSON null
    assert sample_rows[0]["DateCol"] == "2023-01-15T09:30:00"
    assert sample_rows[1]["DateCol"] is None
    assert sample_rows[2]["DateCol"] == "2024-06-20T18:00:00"

    # 2. Blank and missing values serialized as JSON null
    assert sample_rows[1]["NumericCol"] is None
    assert sample_rows[2]["FloatCol"] is None
    assert sample_rows[0]["BlankCol"] is None
    assert sample_rows[1]["BlankCol"] is None
    assert sample_rows[2]["BlankCol"] is None

    # 3. Numeric values preserved
    assert sample_rows[0]["NumericCol"] == 100.0 or sample_rows[0]["NumericCol"] == 100
    assert sample_rows[2]["NumericCol"] == 250.0 or sample_rows[2]["NumericCol"] == 250
    assert sample_rows[0]["FloatCol"] == 12.5
    assert sample_rows[1]["FloatCol"] == 99.99

    # 4. Mixed types safely preserved in records
    assert sample_rows[0]["MixedCol"] == "alpha"
    assert sample_rows[1]["MixedCol"] == 12345
    assert sample_rows[2]["MixedCol"] is None

    # 5. Verify Parquet working file on disk preserves types
    dataset_id = data["dataset_id"]
    working_file = StorageEngine().get_dataset_paths(dataset_id)["working_file"]
    assert working_file.exists()
    disk_df = pd.read_parquet(working_file)
    assert len(disk_df) == 3
    assert pd.api.types.is_datetime64_any_dtype(disk_df["DateCol"])


def test_csv_upload_with_dates_blank_cells_mixed_types_and_numbers():
    """End-to-end test verifying CSV upload with dates, blank cells, mixed types, and numeric columns."""
    csv_payload = (
        "DateCol,NumericCol,FloatCol,BlankCol,MixedCol\n"
        "2023-01-15,100,12.5,,alpha\n"
        ",,99.99,,12345\n"
        "2024-06-20,250,,,None\n"
    ).encode("utf-8")

    files = {"file": ("test_types.csv", io.BytesIO(csv_payload), "text/csv")}
    resp = client.post("/api/datasets/upload", files=files, data={"dataset_name": "CSV Mixed Types"})

    assert resp.status_code == 201
    data = resp.json()
    assert data["row_count"] == 3
    assert data["column_count"] == 5

    sample_rows = data["sample_rows"]
    # Blank cells in CSV are correctly handled as null
    assert sample_rows[0]["BlankCol"] is None or sample_rows[0]["BlankCol"] == ""
    assert sample_rows[1]["NumericCol"] is None
    assert sample_rows[0]["FloatCol"] == 12.5


def test_corrupt_excel_user_friendly_error():
    """Requirement 8: Display clear, user-friendly error when upload processing fails."""
    # Corrupt zip/excel file with xlsx magic bytes but broken zip structure
    corrupt_payload = b"PK\x03\x04corrupted_payload_that_is_not_a_valid_zip_workbook"
    files = {"file": ("corrupt.xlsx", io.BytesIO(corrupt_payload), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    resp = client.post("/api/datasets/upload", files=files)
    assert resp.status_code in [400, 500]
    detail = resp.json()["detail"]
    assert "corrupted" in detail.lower() or "unreadable" in detail.lower() or "format error" in detail.lower()



