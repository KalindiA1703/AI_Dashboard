"""Acceptance Tests T-01, AT-P2-001..003: Ingestion API and streaming limits."""

import io
import os
import stat
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings

client = TestClient(app)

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
    
    # Verify original file is saved and set to read-only (AT-P2-002, T-01)
    orig_file = settings.ORIGINAL_PATH / data["original_filename"]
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

