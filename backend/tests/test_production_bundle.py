"""Tests for serving the built frontend/dist SPA bundle from FastAPI."""

from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import app, _configure_frontend_bundle


def test_production_bundle_serves_spa_and_preserves_api_404(tmp_path: Path):
    """Verify static assets, SPA fallback, and strict /api 404 separation."""
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>SPA Root</body></html>", encoding="utf-8")
    (dist_dir / "favicon.svg").write_text("<svg></svg>", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('ok');", encoding="utf-8")

    test_app = FastAPI()

    @test_app.get("/api/health")
    def health():
        return {"status": "healthy"}

    _configure_frontend_bundle(test_app, dist_dir)
    client = TestClient(test_app)

    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "SPA Root" in root_resp.text

    asset_resp = client.get("/assets/app.js")
    assert asset_resp.status_code == 200
    assert "console.log('ok');" in asset_resp.text

    favicon_resp = client.get("/favicon.svg")
    assert favicon_resp.status_code == 200
    assert "<svg>" in favicon_resp.text

    spa_route_resp = client.get("/dashboard/123")
    assert spa_route_resp.status_code == 200
    assert "SPA Root" in spa_route_resp.text

    api_ok = client.get("/api/health")
    assert api_ok.status_code == 200
    assert api_ok.json() == {"status": "healthy"}

    api_missing = client.get("/api/does-not-exist")
    assert api_missing.status_code == 404
    assert api_missing.json() == {"detail": "Not Found"}


def test_real_app_serves_built_frontend_when_present():
    """Verify the main app serves index.html at / when frontend/dist is built."""
    client = TestClient(app)
    health_resp = client.get("/api/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "healthy"

    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert '<div id="root"></div>' in root_resp.text
