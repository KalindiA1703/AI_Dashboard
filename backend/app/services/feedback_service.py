"""Dashboard User Feedback Persistence Service.

Stores user feedback submitted from the generated dashboard view into SQLite
so feedback is durably logged locally in addition to email notifications.
"""

from typing import Dict, Any, List, Optional
import datetime
import json
import uuid

from app.services.storage import StorageEngine


def init_feedback_storage() -> None:
    """Ensure feedback_submissions table exists in SQLite database."""
    storage = StorageEngine()
    with storage._get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback_submissions (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                designation TEXT NOT NULL,
                place TEXT NOT NULL,
                field TEXT NOT NULL,
                overall_experience TEXT NOT NULL,
                ease_of_use TEXT NOT NULL,
                features_tried TEXT NOT NULL,
                ai_performed_as_expected TEXT NOT NULL,
                errors_or_difficulties TEXT DEFAULT '',
                improvements_suggested TEXT DEFAULT '',
                would_use_again TEXT NOT NULL,
                dashboard_title TEXT,
                dataset_id TEXT,
                created_at TEXT NOT NULL
            );
            """
        )


def save_feedback_submission(
    name: str,
    designation: str,
    place: str,
    field: str,
    overall_experience: str,
    ease_of_use: str,
    features_tried: List[str],
    ai_performed_as_expected: str,
    would_use_again: str,
    errors_or_difficulties: Optional[str] = "",
    improvements_suggested: Optional[str] = "",
    dashboard_title: Optional[str] = None,
    dataset_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Persist a user feedback submission to SQLite."""
    init_feedback_storage()
    feedback_id = str(uuid.uuid4())
    created_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    features_json = json.dumps(features_tried or [])

    storage = StorageEngine()
    with storage._get_connection() as conn:
        conn.execute(
            """
            INSERT INTO feedback_submissions (
                id, name, designation, place, field,
                overall_experience, ease_of_use, features_tried,
                ai_performed_as_expected, errors_or_difficulties,
                improvements_suggested, would_use_again,
                dashboard_title, dataset_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                feedback_id,
                name.strip(),
                designation.strip(),
                place.strip(),
                field.strip(),
                overall_experience,
                ease_of_use,
                features_json,
                ai_performed_as_expected,
                (errors_or_difficulties or "").strip(),
                (improvements_suggested or "").strip(),
                would_use_again,
                dashboard_title,
                dataset_id,
                created_at,
            ),
        )

    return {
        "status": "success",
        "feedback_id": feedback_id,
        "created_at": created_at,
    }


def list_feedback_submissions(limit: int = 50) -> List[Dict[str, Any]]:
    """List recent feedback submissions ordered newest first."""
    init_feedback_storage()
    storage = StorageEngine()
    with storage._get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM feedback_submissions
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    results: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        try:
            item["features_tried"] = json.loads(item.get("features_tried") or "[]")
        except Exception:
            item["features_tried"] = []
        results.append(item)
    return results
