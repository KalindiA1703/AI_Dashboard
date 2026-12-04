"""Multi-user SaaS authentication, PostgreSQL DDL/adapter, and workspace isolation tests."""

import io
from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.services.db import HybridRow, _translate_qmark_to_percent, get_schema_statements
from app.services.storage import StorageEngine, compute_file_sha256


def _signup(client: TestClient, email: str, username: str, password: str = "StrongPass123!", full_name: str = ""):
    return client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "username": username,
            "password": password,
            "full_name": full_name,
        },
    )


def test_unauthenticated_requests_rejected():
    """Protected workspace, dataset, project, and feedback routes must reject unauthenticated requests."""
    anon = TestClient(app)
    assert anon.get("/api/auth/me").status_code == 401
    assert anon.get("/api/projects/recent").status_code == 401
    assert anon.get("/api/feedback").status_code == 401
    assert anon.post(
        "/api/datasets/upload",
        files={"file": ("test.csv", io.BytesIO(b"a,b\n1,2\n"), "text/csv")},
    ).status_code == 401


def test_signup_login_by_email_and_username_and_validation(tmp_path: Path, monkeypatch):
    """Verify signup validation, duplicate checks, login by email or username, and logout."""
    from app.core.config import settings
    monkeypatch.setattr(settings, "DATABASE_URL", "")
    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "auth_test.db")
    monkeypatch.setattr(settings, "WORKSPACES_PATH", tmp_path / "workspaces")

    c1 = TestClient(app)
    # Invalid password
    bad_pw = _signup(c1, "alice@example.com", "alice_user", password="123")
    assert bad_pw.status_code in (400, 422)

    # Valid signup
    ok = _signup(c1, "Alice@Example.com", "Alice_User", password="Password123!", full_name="Alice")
    assert ok.status_code == 201, ok.text
    payload = ok.json()
    assert payload["user"]["email"] == "alice@example.com"
    assert payload["user"]["username"] == "alice_user"
    assert payload["workspace"]["id"]
    assert payload["access_token"]

    # Duplicate email or username rejected with 409
    dup_email = _signup(TestClient(app), "alice@example.com", "other_user")
    assert dup_email.status_code == 409
    dup_user = _signup(TestClient(app), "other@example.com", "alice_user")
    assert dup_user.status_code == 409

    # Login by email
    c_email = TestClient(app)
    login_email = c_email.post("/api/auth/login", json={"identifier": "alice@example.com", "password": "Password123!"})
    assert login_email.status_code == 200
    assert login_email.json()["workspace"]["id"] == payload["workspace"]["id"]

    # Login by username
    c_user = TestClient(app)
    login_user = c_user.post("/api/auth/login", json={"identifier": "alice_user", "password": "Password123!"})
    assert login_user.status_code == 200
    assert c_user.get("/api/auth/me").status_code == 200

    # Wrong password
    bad_login = TestClient(app).post("/api/auth/login", json={"identifier": "alice_user", "password": "WrongPassword!"})
    assert bad_login.status_code == 401

    # Logout clears cookie
    assert c_user.post("/api/auth/logout").status_code == 200
    assert c_user.get("/api/auth/me").status_code == 401


def test_strict_workspace_isolation_and_checkpoint_separation(tmp_path: Path, monkeypatch):
    """User A and User B must have completely isolated projects, datasets, logos, checkpoints, and feedback."""
    from app.core.config import settings
    monkeypatch.setattr(settings, "DATABASE_URL", "")
    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "isolation_test.db")
    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    monkeypatch.setattr(settings, "WORKSPACES_PATH", tmp_path / "workspaces")

    client_a = TestClient(app)
    res_a = _signup(client_a, "usera@example.com", "user_alpha", full_name="User Alpha")
    assert res_a.status_code == 201
    ws_a = res_a.json()["workspace"]["id"]

    client_b = TestClient(app)
    res_b = _signup(client_b, "userb@example.com", "user_beta", full_name="User Beta")
    assert res_b.status_code == 201
    ws_b = res_b.json()["workspace"]["id"]
    assert ws_a != ws_b

    # User A uploads dataset A and cleans duplicates (creating State 1 checkpoint)
    csv_a = b"id,dept,salary\n1,Engineering,100000\n1,Engineering,100000\n2,Sales,80000\n"
    up_a = client_a.post(
        "/api/datasets/upload",
        files={"file": ("alpha.csv", io.BytesIO(csv_a), "text/csv")},
        data={"dataset_name": "Alpha Confidential"},
    )
    assert up_a.status_code == 201
    ds_a = up_a.json()["dataset_id"]

    clean_a = client_a.post(
        f"/api/datasets/{ds_a}/clean/apply",
        json={"action": "remove_duplicates", "params": {}, "approved": True},
    )
    assert clean_a.status_code == 200

    # User A saves project draft and submits feedback
    save_a = client_a.post(
        "/api/projects/save",
        json={
            "project_id": ds_a,
            "name": "Alpha Confidential Project",
            "dataset_id": ds_a,
            "stage": "inspection",
            "status": "draft",
            "row_count": 2,
            "column_count": 3,
            "original_filename": "alpha.csv",
            "inspection_data": up_a.json(),
        },
    )
    assert save_a.status_code == 200

    fb_a = client_a.post(
        "/api/feedback",
        json={
            "name": "Alpha User",
            "designation": "Lead",
            "place": "Mumbai",
            "field": "SaaS",
            "overall_experience": "Excellent",
            "ease_of_use": "Easy",
            "features_tried": ["Upload"],
            "ai_performed_as_expected": "Yes",
            "would_use_again": "Yes",
            "dataset_id": ds_a,
        },
    )
    assert fb_a.status_code == 201

    # User B must NOT see User A's projects or feedback
    recent_b = client_b.get("/api/projects/recent")
    assert recent_b.status_code == 200
    assert recent_b.json()["projects"] == []

    fb_list_b = client_b.get("/api/feedback")
    assert fb_list_b.status_code == 200
    assert fb_list_b.json()["feedback"] == []

    # User B must get 403 Forbidden on every resource owned by User A
    assert client_b.get(f"/api/projects/{ds_a}").status_code == 403
    assert client_b.delete(f"/api/projects/{ds_a}").status_code == 403
    assert client_b.get(f"/api/datasets/{ds_a}").status_code == 403
    assert client_b.get(f"/api/datasets/{ds_a}/export?format=csv").status_code == 403
    assert client_b.get(f"/api/datasets/{ds_a}/logo").status_code == 403
    assert client_b.post(
        f"/api/datasets/{ds_a}/clean/apply",
        json={"action": "remove_duplicates", "params": {}, "approved": True},
    ).status_code == 403
    assert client_b.post(
        "/api/projects/save",
        json={
            "project_id": ds_a,
            "name": "Hijack Attempt",
            "dataset_id": ds_a,
            "stage": "inspection",
        },
    ).status_code == 403

    # User B uploads their own dataset B and creates State 1 checkpoint (must NOT collide with User A's cp_s01_e01_001.parquet)
    csv_b = b"item,price\nBook,500\nBook,500\nPen,50\n"
    up_b = client_b.post(
        "/api/datasets/upload",
        files={"file": ("beta.csv", io.BytesIO(csv_b), "text/csv")},
        data={"dataset_name": "Beta Workspace"},
    )
    assert up_b.status_code == 201
    ds_b = up_b.json()["dataset_id"]

    clean_b = client_b.post(
        f"/api/datasets/{ds_b}/clean/apply",
        json={"action": "remove_duplicates", "params": {}, "approved": True},
    )
    assert clean_b.status_code == 200

    storage = StorageEngine()
    paths_a = storage.get_dataset_paths(ds_a)
    paths_b = storage.get_dataset_paths(ds_b)
    cp_a = paths_a["checkpoints_dir"] / "cp_s01_e01_001.parquet"
    cp_b = paths_b["checkpoints_dir"] / "cp_s01_e01_001.parquet"
    assert cp_a.exists() and cp_b.exists()
    assert cp_a != cp_b
    assert compute_file_sha256(cp_a) != compute_file_sha256(cp_b)

    # User A still sees only their own project
    recent_a = client_a.get("/api/projects/recent").json()["projects"]
    assert len(recent_a) == 1
    assert recent_a[0]["project_id"] == ds_a


def test_postgres_sql_translation_and_schema_ddl():
    """Verify PostgreSQL placeholder translation, DDL compatibility, and HybridRow indexing."""
    sql = "SELECT * FROM users WHERE email = ? AND label = 'ok?yes%' AND rate = 100%"
    translated = _translate_qmark_to_percent(sql)
    assert "%s" in translated
    assert "'ok?yes%'" in translated
    assert "100%%" in translated

    pg_ddl = get_schema_statements(is_postgres=True)
    assert any("CREATE TABLE IF NOT EXISTS users" in s for s in pg_ddl)
    assert any("CREATE TABLE IF NOT EXISTS workspaces" in s for s in pg_ddl)
    assert any("BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY" in s for s in pg_ddl)

    row = HybridRow({"id": "u1", "email": "test@example.com"})
    assert row["id"] == "u1"
    assert row[0] == "u1"
    assert row[1] == "test@example.com"
