"""Unit tests for the dashboard user feedback submission and retrieval API."""

from pathlib import Path

from app.core.config import settings
from app.main import app
from tests.auth_helpers import make_authenticated_client


def test_submit_and_list_feedback(tmp_path: Path, monkeypatch):
    """Verify POST /api/feedback validates, stores, and returns feedback records."""
    temp_db = tmp_path / "test_feedback.db"
    monkeypatch.setattr(settings, "DATABASE_URL", "")
    monkeypatch.setattr(settings, "DB_PATH", temp_db)

    client = make_authenticated_client(app, "feedback_submit")

    payload = {
        "name": "Aarav Mehta",
        "designation": "Senior Data Analyst",
        "place": "Bengaluru",
        "field": "FinTech",
        "overall_experience": "Excellent",
        "ease_of_use": "Very easy",
        "features_tried": ["Data Inspection", "Data Cleaning", "Dashboard Generation"],
        "ai_performed_as_expected": "Yes",
        "errors_or_difficulties": "None",
        "improvements_suggested": "Add scheduled email exports for executives.",
        "would_use_again": "Definitely",
        "dashboard_title": "Q4 Revenue & Attrition",
        "dataset_id": "ds-123",
    }

    post_resp = client.post("/api/feedback", json=payload)
    assert post_resp.status_code == 201
    post_data = post_resp.json()
    assert post_data["status"] == "success"
    assert post_data["feedback_id"]

    list_resp = client.get("/api/feedback")
    assert list_resp.status_code == 200
    items = list_resp.json()["feedback"]
    assert len(items) == 1
    saved = items[0]
    assert saved["name"] == "Aarav Mehta"
    assert saved["designation"] == "Senior Data Analyst"
    assert saved["place"] == "Bengaluru"
    assert saved["field"] == "FinTech"
    assert saved["features_tried"] == ["Data Inspection", "Data Cleaning", "Dashboard Generation"]
    assert saved["would_use_again"] == "Definitely"


def test_feedback_rejects_missing_required_fields(tmp_path: Path, monkeypatch):
    """Verify missing required fields return HTTP 422 validation error."""
    temp_db = tmp_path / "test_feedback_invalid.db"
    monkeypatch.setattr(settings, "DATABASE_URL", "")
    monkeypatch.setattr(settings, "DB_PATH", temp_db)

    client = make_authenticated_client(app, "feedback_invalid")
    resp = client.post("/api/feedback", json={"name": ""})
    assert resp.status_code == 422
