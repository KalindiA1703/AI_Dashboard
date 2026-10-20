"""Project Draft & Lifecycle Persistence Service.

Allows users to:
1. Save project drafts at ANY stage (Inspection, Theme Selection, KPI/Chart Configuration, Live Dashboard).
2. Automatically track recent activity and stages.
3. List recent projects with rich metadata (name, stage, status, records, columns, updated_at).
4. Resume work seamlessly from exactly where they left off.
"""

from typing import Dict, Any, List, Optional
import datetime
import json
import sqlite3

from app.core.config import settings
from app.services.storage import StorageEngine


def init_project_storage():
    """Ensure projects table exists in SQLite database."""
    storage = StorageEngine()
    with storage._get_connection() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            project_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            dataset_id TEXT NOT NULL,
            original_filename TEXT,
            stage TEXT NOT NULL DEFAULT 'inspection',
            config_substep TEXT DEFAULT 'identity',
            status TEXT NOT NULL DEFAULT 'draft',
            theme_id TEXT DEFAULT 'midnight-executive',
            row_count INTEGER DEFAULT 0,
            column_count INTEGER DEFAULT 0,
            project_data TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (dataset_id) REFERENCES datasets(id)
        );
        """)


def save_project_state(
    project_id: str,
    name: str,
    dataset_id: str,
    stage: str,
    status: str = "draft",
    config_substep: Optional[str] = "identity",
    theme_id: Optional[str] = "midnight-executive",
    row_count: int = 0,
    column_count: int = 0,
    original_filename: Optional[str] = "",
    project_data: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Persist or update project state (draft or completed)."""
    init_project_storage()
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    data_json = json.dumps(project_data or {})

    storage = StorageEngine()
    with storage._get_connection() as conn:
        cur = conn.execute("SELECT created_at FROM projects WHERE project_id = ?", (project_id,))
        existing = cur.fetchone()
        created_at = existing[0] if existing else now_str

        conn.execute("""
        INSERT INTO projects (
            project_id, name, dataset_id, original_filename,
            stage, config_substep, status, theme_id,
            row_count, column_count, project_data, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(project_id) DO UPDATE SET
            name = excluded.name,
            original_filename = excluded.original_filename,
            stage = excluded.stage,
            config_substep = excluded.config_substep,
            status = excluded.status,
            theme_id = excluded.theme_id,
            row_count = excluded.row_count,
            column_count = excluded.column_count,
            project_data = excluded.project_data,
            updated_at = excluded.updated_at
        """, (
            project_id, name, dataset_id, original_filename or "",
            stage, config_substep or "identity", status, theme_id or "midnight-executive",
            row_count, column_count, data_json, created_at, now_str
        ))

    return {
        "status": "success",
        "project_id": project_id,
        "name": name,
        "stage": stage,
        "project_status": status,
        "updated_at": now_str
    }


def list_recent_projects(limit: int = 20) -> List[Dict[str, Any]]:
    """Retrieve recent projects (drafts and completed) ordered by most recently updated."""
    init_project_storage()
    storage = StorageEngine()
    with storage._get_connection() as conn:
        cur = conn.execute("""
        SELECT project_id, name, dataset_id, original_filename,
               stage, config_substep, status, theme_id,
               row_count, column_count, created_at, updated_at
        FROM projects
        ORDER BY updated_at DESC
        LIMIT ?
        """, (limit,))
        rows = cur.fetchall()

        projects = []
        for r in rows:
            projects.append({
                "project_id": r["project_id"],
                "name": r["name"],
                "dataset_id": r["dataset_id"],
                "original_filename": r["original_filename"],
                "stage": r["stage"],
                "config_substep": r["config_substep"],
                "status": r["status"],
                "theme_id": r["theme_id"],
                "row_count": r["row_count"],
                "column_count": r["column_count"],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"]
            })
        return projects


def get_project_state(project_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve full project state including stored inspection and configuration data."""
    init_project_storage()
    storage = StorageEngine()
    with storage._get_connection() as conn:
        cur = conn.execute("""
        SELECT project_id, name, dataset_id, original_filename,
               stage, config_substep, status, theme_id,
               row_count, column_count, project_data, created_at, updated_at
        FROM projects
        WHERE project_id = ?
        """, (project_id,))
        row = cur.fetchone()
        if not row:
            return None

        data = json.loads(row["project_data"]) if row["project_data"] else {}
        return {
            "project_id": row["project_id"],
            "name": row["name"],
            "dataset_id": row["dataset_id"],
            "original_filename": row["original_filename"],
            "stage": row["stage"],
            "config_substep": row["config_substep"],
            "status": row["status"],
            "theme_id": row["theme_id"],
            "row_count": row["row_count"],
            "column_count": row["column_count"],
            "inspection_data": data.get("inspection_data"),
            "dashboard_config": data.get("dashboard_config"),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"]
        }


def delete_project_state(project_id: str) -> bool:
    """Delete a project draft from SQLite."""
    init_project_storage()
    storage = StorageEngine()
    with storage._get_connection() as conn:
        cur = conn.execute("DELETE FROM projects WHERE project_id = ?", (project_id,))
        return cur.rowcount > 0
