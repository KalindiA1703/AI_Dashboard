"""Tests for Admin Analytics Dashboard, role guards, profile edit, and password change."""

import io
from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.services.auth_service import ensure_seed_admin_user


def _configure_temp_env(tmp_path: Path, monkeypatch) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "DATABASE_URL", "")
    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "admin_test.db")
    monkeypatch.setattr(settings, "WORKSPACES_PATH", tmp_path / "workspaces")
    monkeypatch.setattr(settings, "ADMIN_EMAILS", "admin.owner@example.com")
    monkeypatch.setattr(settings, "ADMIN_SEED_EMAIL", "admin.owner@example.com")
    monkeypatch.setattr(settings, "ADMIN_SEED_USERNAME", "owner.admin")
    monkeypatch.setattr(settings, "ADMIN_SEED_PASSWORD", "OwnerPass123!")


def test_admin_access_guard_and_aggregate_metrics(tmp_path: Path, monkeypatch):
    """Only admin accounts can read /api/admin/metrics, and metrics contain aggregate counts only."""
    _configure_temp_env(tmp_path, monkeypatch)
    ensure_seed_admin_user()

    # Unauthenticated request rejected
    anon = TestClient(app)
    assert anon.get("/api/admin/metrics").status_code == 401

    # Normal user signup + upload + cleaning + draft/completed project
    user_client = TestClient(app)
    signup_res = user_client.post(
        "/api/auth/signup",
        json={
            "email": "regular.user@example.com",
            "username": "regular_user",
            "password": "UserPass123!",
            "full_name": "Regular User",
        },
    )
    assert signup_res.status_code == 201, signup_res.text
    assert signup_res.json()["user"]["role"] == "user"

    # Normal user must be forbidden from admin metrics
    assert user_client.get("/api/admin/metrics").status_code == 403

    # Upload CSV dataset
    csv_bytes = b"Region,Sales\nNorth,100\nNorth,100\nSouth,250\n"
    up_res = user_client.post(
        "/api/datasets/upload",
        files={"file": ("sales_demo.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"dataset_name": "Sales Demo"},
    )
    assert up_res.status_code == 201, up_res.text
    ds_id = up_res.json()["dataset_id"]

    # Apply a cleaning operation
    clean_res = user_client.post(
        f"/api/datasets/{ds_id}/clean/apply",
        json={"action": "remove_duplicates", "params": {}, "approved": True},
    )
    assert clean_res.status_code == 200, clean_res.text

    # Save a completed dashboard project
    proj_res = user_client.post(
        "/api/projects/save",
        json={
            "project_id": f"proj_{ds_id}",
            "name": "Sales Dashboard",
            "dataset_id": ds_id,
            "original_filename": "sales_demo.csv",
            "stage": "dashboard_runtime",
            "config_substep": "review",
            "status": "completed",
            "theme_id": "midnight-executive",
            "row_count": 2,
            "column_count": 2,
            "inspection_data": up_res.json(),
            "dashboard_config": {"dashboard_title": "Sales Dashboard"},
        },
    )
    assert proj_res.status_code in (200, 201), proj_res.text

    # Login as seeded admin
    admin_client = TestClient(app)
    login_res = admin_client.post(
        "/api/auth/login",
        json={"identifier": "admin.owner@example.com", "password": "OwnerPass123!"},
    )
    assert login_res.status_code == 200, login_res.text
    assert login_res.json()["user"]["role"] == "admin"

    metrics_res = admin_client.get("/api/admin/metrics")
    assert metrics_res.status_code == 200, metrics_res.text
    body = metrics_res.json()
    summary = body["summary"]

    assert summary["total_accounts"] == 2
    assert summary["active_accounts"] == 2
    assert summary["logged_in_users"] == 2
    assert summary["total_logins"] >= 2
    assert summary["users_who_uploaded"] == 1
    assert summary["total_datasets_uploaded"] == 1
    assert summary["csv_uploads"] == 1
    assert summary["users_who_cleaned"] == 1
    assert summary["total_cleaning_operations"] == 1
    assert summary["users_with_dashboards"] == 1
    assert summary["total_completed_dashboards"] == 1
    assert len(body["daily_trend"]) == 14

    # Privacy check: no user PII or filenames leaked in payload
    serialized = metrics_res.text
    assert "regular.user@example.com" not in serialized
    assert "sales_demo.csv" not in serialized


def test_profile_edit_and_password_change_for_users_and_admin(tmp_path: Path, monkeypatch):
    """Both regular users and admins can edit profile and change password safely."""
    _configure_temp_env(tmp_path, monkeypatch)
    ensure_seed_admin_user()

    c1 = TestClient(app)
    assert c1.post(
        "/api/auth/signup",
        json={
            "email": "member@example.com",
            "username": "member_one",
            "password": "OldPassword123!",
            "full_name": "Member One",
        },
    ).status_code == 201

    # Edit profile succeeds via POST as well as PATCH (updates full_name, username, email, and workspace name)
    prof_res = c1.post(
        "/api/auth/profile",
        json={
            "full_name": "Member Updated",
            "username": "member_updated",
            "email": "member.updated@example.com",
        },
    )
    assert prof_res.status_code == 200, prof_res.text
    assert prof_res.json()["user"]["full_name"] == "Member Updated"
    assert prof_res.json()["user"]["username"] == "member_updated"
    assert prof_res.json()["user"]["email"] == "member.updated@example.com"
    assert prof_res.json()["workspace"]["name"] == "Member Updated's Workspace"

    # /api/auth/me reflects updated profile & workspace across requests
    me_res = c1.get("/api/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["user"]["email"] == "member.updated@example.com"
    assert me_res.json()["workspace"]["name"] == "Member Updated's Workspace"

    # Cannot take existing admin username or email
    dup_res = c1.patch(
        "/api/auth/profile",
        json={"full_name": "Collision", "username": "owner.admin", "email": "member.updated@example.com"},
    )
    assert dup_res.status_code == 409

    dup_email = c1.patch(
        "/api/auth/profile",
        json={"full_name": "Collision", "username": "member_updated", "email": "admin.owner@example.com"},
    )
    assert dup_email.status_code == 409

    # Wrong current password rejected
    bad_pw = c1.post(
        "/api/auth/change-password",
        json={"current_password": "WrongPassword!", "new_password": "NewPassword123!"},
    )
    assert bad_pw.status_code == 400

    # Valid password change succeeds and authenticates with new email & password
    ok_pw = c1.post(
        "/api/auth/change-password",
        json={"current_password": "OldPassword123!", "new_password": "NewPassword123!"},
    )
    assert ok_pw.status_code == 200

    c2 = TestClient(app)
    assert c2.post(
        "/api/auth/login",
        json={"identifier": "member.updated@example.com", "password": "OldPassword123!"},
    ).status_code == 401
    assert c2.post(
        "/api/auth/login",
        json={"identifier": "member.updated@example.com", "password": "NewPassword123!"},
    ).status_code == 200


def test_existing_admin_password_syncs_once_from_seed_env(tmp_path: Path, monkeypatch):
    """If the admin email already existed with a forgotten password, seed env syncs it once without reverting later UI changes."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "DATABASE_URL", "")
    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "seed_sync_test.db")
    monkeypatch.setattr(settings, "WORKSPACES_PATH", tmp_path / "workspaces")
    monkeypatch.setattr(settings, "ADMIN_EMAILS", "admin.owner@example.com")
    monkeypatch.setattr(settings, "ADMIN_SEED_EMAIL", "")
    monkeypatch.setattr(settings, "ADMIN_SEED_PASSWORD", "")

    # Pre-existing account with forgotten password
    pre = TestClient(app)
    assert pre.post(
        "/api/auth/signup",
        json={
            "email": "admin.owner@example.com",
            "username": "existing_owner",
            "password": "ForgottenOldPassword1!",
            "full_name": "Existing Owner",
        },
    ).status_code == 201

    # Now configure seed env and run startup sync
    monkeypatch.setattr(settings, "ADMIN_SEED_EMAIL", "admin.owner@example.com")
    monkeypatch.setattr(settings, "ADMIN_SEED_PASSWORD", "NewSeedPass123!")
    ensure_seed_admin_user()

    # Can now log in with seed password and gets admin role
    admin_client = TestClient(app)
    res = admin_client.post(
        "/api/auth/login",
        json={"identifier": "admin.owner@example.com", "password": "NewSeedPass123!"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["user"]["role"] == "admin"

    # Change password in UI
    assert admin_client.post(
        "/api/auth/change-password",
        json={"current_password": "NewSeedPass123!", "new_password": "CustomUiPass456!"},
    ).status_code == 200

    # Subsequent server restarts with same env do NOT overwrite the UI password
    ensure_seed_admin_user()
    assert TestClient(app).post(
        "/api/auth/login",
        json={"identifier": "admin.owner@example.com", "password": "CustomUiPass456!"},
    ).status_code == 200


def test_admin_metrics_queries_compatible_with_psycopg_postgres(tmp_path: Path, monkeypatch):
    """Ensure every SQL statement in get_admin_aggregate_metrics translates cleanly for psycopg PostgreSQL."""
    from psycopg.adapt import Transformer
    from psycopg._queries import PostgresQuery
    from app.services.admin_service import get_admin_aggregate_metrics
    from app.services.db import DBConnectionWrapper, _translate_qmark_to_percent

    _configure_temp_env(tmp_path, monkeypatch)
    ensure_seed_admin_user()

    seen_queries: list[tuple[str, tuple]] = []
    original_execute = DBConnectionWrapper.execute

    def spy_execute(self, sql: str, params=None):
        pg_sql = _translate_qmark_to_percent(sql)
        pg_params = tuple(params) if params is not None else ()
        PostgresQuery(Transformer()).convert(pg_sql, pg_params)
        seen_queries.append((pg_sql, pg_params))
        return original_execute(self, sql, params)

    monkeypatch.setattr(DBConnectionWrapper, "execute", spy_execute)
    metrics = get_admin_aggregate_metrics()
    assert metrics["summary"]["total_accounts"] >= 1
    assert len(seen_queries) >= 15
