"""Shared authentication test helpers for API integration tests."""

import uuid
from fastapi.testclient import TestClient


def make_authenticated_client(app, label: str = "tester") -> TestClient:
    """Create a TestClient signed up as a fresh isolated user with active session cookie & header."""
    client = TestClient(app)
    suffix = uuid.uuid4().hex[:10]
    resp = client.post(
        "/api/auth/signup",
        json={
            "email": f"{label}_{suffix}@example.com",
            "username": f"{label}_{suffix}",
            "password": "TestPassword123!",
            "full_name": f"{label.title()} User",
        },
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client
