"""Unit tests for Project Drafts and Recent Projects persistence."""

import io
import pytest
from fastapi.testclient import TestClient
from app.main import app
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "project_drafts")

def test_project_draft_lifecycle():
    """Verify saving a draft project, listing recent projects, and retrieving it."""
    # 1. Upload a dataset
    csv_bytes = (
        "EmpID,Department,Attrition,Salary\n"
        "E1,Engineering,No,90000\n"
        "E2,Sales,Yes,75000\n"
        "E3,Marketing,No,68000\n"
    ).encode("utf-8")
    files = {"file": ("test_draft.csv", io.BytesIO(csv_bytes), "text/csv")}
    upload_resp = client.post("/api/datasets/upload", files=files, data={"dataset_name": "Workforce Draft Test"})
    assert upload_resp.status_code == 201
    dataset = upload_resp.json()
    dataset_id = dataset["dataset_id"]

    # 2. Save Draft at 'dashboard_config' stage with KPI & Chart in progress
    draft_payload = {
        "project_id": dataset_id,
        "name": "Workforce Draft Test",
        "dataset_id": dataset_id,
        "stage": "dashboard_config",
        "status": "draft",
        "config_substep": "kpis",
        "theme_id": "midnight-executive",
        "row_count": 3,
        "column_count": 4,
        "original_filename": "test_draft.csv",
        "inspection_data": dataset,
        "dashboard_config": {
            "dashboard_title": "Executive Workforce Draft",
            "kpi_slots": [{"id": "kpi-1", "kpi_name": "Active Workforce", "status": "draft"}],
            "chart_slots": [],
            "selected_slicers": []
        }
    }
    save_resp = client.post("/api/projects/save", json=draft_payload)
    assert save_resp.status_code == 200
    save_data = save_resp.json()
    assert save_data["status"] == "success"
    assert save_data["project_status"] == "draft"

    # 3. List Recent Projects
    list_resp = client.get("/api/projects/recent")
    assert list_resp.status_code == 200
    recent = list_resp.json()["projects"]
    assert len(recent) > 0
    found = next((p for p in recent if p["project_id"] == dataset_id), None)
    assert found is not None
    assert found["name"] == "Workforce Draft Test"
    assert found["stage"] == "dashboard_config"
    assert found["status"] == "draft"

    # 4. Retrieve Full Project to Resume
    get_resp = client.get(f"/api/projects/{dataset_id}")
    assert get_resp.status_code == 200
    proj = get_resp.json()
    assert proj["dataset_id"] == dataset_id
    assert proj["dashboard_config"]["dashboard_title"] == "Executive Workforce Draft"

    # 5. Delete Draft
    del_resp = client.delete(f"/api/projects/{dataset_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "success"
