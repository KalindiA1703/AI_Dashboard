"""Project Draft & Lifecycle Persistence Service (Workspace-Isolated).

Allows users to:
1. Save project drafts at ANY stage (Inspection, Theme Selection, KPI/Chart Configuration, Live Dashboard).
2. Automatically track recent activity and stages scoped strictly to their own workspace.
3. List recent projects with rich metadata (name, stage, status, records, columns, updated_at).
4. Resume or delete their own projects seamlessly.
"""

from typing import Dict, Any, List, Optional
import datetime
import json
import shutil

from app.core.config import settings
from app.services.storage import StorageEngine


def init_project_storage():
    """Ensure projects table exists in configured database."""
    StorageEngine()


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
    project_data: Optional[Dict[str, Any]] = None,
    workspace_id: Optional[str] = None,
    owner_user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Persist or update project state (draft or completed) inside the user's workspace."""
    init_project_storage()
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    data_json = json.dumps(project_data or {})

    storage = StorageEngine()
    with storage._get_connection() as conn:
        cur = conn.execute(
            "SELECT created_at, workspace_id, owner_user_id FROM projects WHERE project_id = ?",
            (project_id,),
        )
        existing = cur.fetchone()
        if existing and existing.get("workspace_id") and workspace_id and existing["workspace_id"] != workspace_id:
            raise PermissionError("Cannot overwrite a project belonging to another workspace.")

        created_at = existing["created_at"] if existing else now_str
        resolved_ws = workspace_id or (existing["workspace_id"] if existing else None)
        resolved_owner = owner_user_id or (existing["owner_user_id"] if existing else None)

        conn.execute(
            """
            INSERT INTO projects (
                project_id, workspace_id, owner_user_id, name, dataset_id, original_filename,
                stage, config_substep, status, theme_id,
                row_count, column_count, project_data, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(project_id) DO UPDATE SET
                workspace_id = COALESCE(excluded.workspace_id, projects.workspace_id),
                owner_user_id = COALESCE(excluded.owner_user_id, projects.owner_user_id),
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
            """,
            (
                project_id,
                resolved_ws,
                resolved_owner,
                name,
                dataset_id,
                original_filename or "",
                stage,
                config_substep or "identity",
                status,
                theme_id or "midnight-executive",
                row_count,
                column_count,
                data_json,
                created_at,
                now_str,
            ),
        )

    return {
        "status": "success",
        "project_id": project_id,
        "name": name,
        "stage": stage,
        "project_status": status,
        "updated_at": now_str,
    }


def list_recent_projects(
    limit: int = 20,
    workspace_id: Optional[str] = None,
    owner_user_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Retrieve recent projects ordered by most recently updated, filtered by workspace."""
    init_project_storage()
    storage = StorageEngine()
    with storage._get_connection() as conn:
        if workspace_id:
            cur = conn.execute(
                """
                SELECT project_id, name, dataset_id, original_filename,
                       stage, config_substep, status, theme_id,
                       row_count, column_count, created_at, updated_at
                FROM projects
                WHERE workspace_id = ?
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (workspace_id, limit),
            )
        elif owner_user_id:
            cur = conn.execute(
                """
                SELECT project_id, name, dataset_id, original_filename,
                       stage, config_substep, status, theme_id,
                       row_count, column_count, created_at, updated_at
                FROM projects
                WHERE owner_user_id = ?
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (owner_user_id, limit),
            )
        else:
            cur = conn.execute(
                """
                SELECT project_id, name, dataset_id, original_filename,
                       stage, config_substep, status, theme_id,
                       row_count, column_count, created_at, updated_at
                FROM projects
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (limit,),
            )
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
                "updated_at": r["updated_at"],
            })
        return projects


def get_project_state(
    project_id: str,
    workspace_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Retrieve full project state including stored inspection and configuration data."""
    init_project_storage()
    storage = StorageEngine()
    with storage._get_connection() as conn:
        if workspace_id:
            cur = conn.execute(
                """
                SELECT project_id, workspace_id, owner_user_id, name, dataset_id, original_filename,
                       stage, config_substep, status, theme_id,
                       row_count, column_count, project_data, created_at, updated_at
                FROM projects
                WHERE project_id = ? AND workspace_id = ?
                """,
                (project_id, workspace_id),
            )
        else:
            cur = conn.execute(
                """
                SELECT project_id, workspace_id, owner_user_id, name, dataset_id, original_filename,
                       stage, config_substep, status, theme_id,
                       row_count, column_count, project_data, created_at, updated_at
                FROM projects
                WHERE project_id = ?
                """,
                (project_id,),
            )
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
            "updated_at": row["updated_at"],
        }


def delete_project_state(
    project_id: str,
    workspace_id: Optional[str] = None,
) -> bool:
    """Delete a project draft and clean up its isolated dataset artifacts if no longer referenced."""
    init_project_storage()
    storage = StorageEngine()
    dataset_id: Optional[str] = None
    resolved_ws = workspace_id
    with storage._get_connection() as conn:
        if workspace_id:
            row = conn.execute(
                "SELECT dataset_id, workspace_id FROM projects WHERE project_id = ? AND workspace_id = ?",
                (project_id, workspace_id),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT dataset_id, workspace_id FROM projects WHERE project_id = ?",
                (project_id,),
            ).fetchone()
        if not row:
            return False

        dataset_id = row["dataset_id"]
        resolved_ws = row["workspace_id"]

        cur = conn.execute("DELETE FROM projects WHERE project_id = ?", (project_id,))
        deleted = cur.rowcount > 0
        if deleted and dataset_id:
            remaining = conn.execute(
                "SELECT 1 FROM projects WHERE dataset_id = ? LIMIT 1",
                (dataset_id,),
            ).fetchone()
            if not remaining and resolved_ws:
                conn.execute("DELETE FROM dashboard_configurations WHERE dataset_id = ?", (dataset_id,))
                conn.execute("DELETE FROM checkpoints WHERE dataset_id = ?", (dataset_id,))
                conn.execute("DELETE FROM operations WHERE dataset_id = ?", (dataset_id,))
                conn.execute("DELETE FROM datasets WHERE id = ?", (dataset_id,))

    if deleted and dataset_id and resolved_ws:
        ds_dir = settings.dataset_dir(resolved_ws, dataset_id)
        if ds_dir.exists():
            shutil.rmtree(ds_dir, ignore_errors=True)
    return deleted
