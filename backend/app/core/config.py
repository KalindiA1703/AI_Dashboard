"""Application configuration for multi-user SaaS analytics platform."""

from pathlib import Path
from pydantic import BaseModel

import os
import secrets
from dotenv import load_dotenv

# Workspace base directory
BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")
DATA_DIR = Path(os.getenv("DATA_PATH", str(BASE_DIR / "data")))


def _load_or_create_dev_secret() -> str:
    env_secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if env_secret:
        return env_secret
    secret_file = DATA_DIR / ".jwt_secret"
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if secret_file.is_file():
            stored = secret_file.read_text(encoding="utf-8").strip()
            if stored:
                return stored
        generated = secrets.token_urlsafe(48)
        secret_file.write_text(generated, encoding="utf-8")
        return generated
    except OSError:
        return secrets.token_urlsafe(48)


class Settings(BaseModel):
    # Network boundaries
    HOST: str = os.getenv("HOST", "127.0.0.1")
    PORT: int = int(os.getenv("PORT", "8002"))
    CORS_ORIGINS: list[str] = (
        [o.strip() for o in os.getenv("CORS_ORIGINS").split(",") if o.strip()]
        if os.getenv("CORS_ORIGINS")
        else [
            "http://127.0.0.1:5175",
            "http://localhost:5175",
            "http://127.0.0.1:8002",
            "http://localhost:8002",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:3000",
            "http://localhost:3000",
        ]
    )

    # Database configuration (PostgreSQL primary, SQLite fallback for local tests)
    DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()

    # Authentication & session settings
    JWT_SECRET_KEY: str = _load_or_create_dev_secret()
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", str(60 * 24 * 7)))
    AUTH_COOKIE_NAME: str = os.getenv("AUTH_COOKIE_NAME", "analytics_session")
    AUTH_COOKIE_SECURE: bool = os.getenv("AUTH_COOKIE_SECURE", "false").lower() in ("1", "true", "yes")
    AUTH_COOKIE_SAMESITE: str = os.getenv("AUTH_COOKIE_SAMESITE", "lax")
    ADMIN_EMAILS: str = os.getenv("ADMIN_EMAILS", "kalindisaxena173@gmail.com")
    ADMIN_SEED_EMAIL: str = os.getenv("ADMIN_SEED_EMAIL", "")
    ADMIN_SEED_USERNAME: str = os.getenv("ADMIN_SEED_USERNAME", "kalindi.admin")
    ADMIN_SEED_PASSWORD: str = os.getenv("ADMIN_SEED_PASSWORD", "")

    # Ingestion limits (DL-015, NFR-001)
    MAX_UPLOAD_BYTES: int = int(os.getenv("MAX_UPLOAD_BYTES", str(50 * 1024 * 1024)))  # 50 MiB strict streaming limit
    MAX_ROWS: int = int(os.getenv("MAX_ROWS", "250000"))                               # Up to 250,000 rows supported efficiently
    MAX_COLUMNS: int = int(os.getenv("MAX_COLUMNS", "150"))                            # Up to 150 columns

    # Checkpoint and storage limits (DL-013)
    CHECKPOINT_QUOTA_BYTES: int = 250 * 1024 * 1024  # 250 MiB logical quota for active branch
    OS_SAFETY_BUFFER_BYTES: int = 50 * 1024 * 1024   # 50 MiB physical disk buffer

    # Storage paths
    DATA_PATH: Path = DATA_DIR
    WORKSPACES_PATH: Path = DATA_DIR / "workspaces"
    ORIGINAL_PATH: Path = DATA_DIR / "original"
    CHECKPOINTS_PATH: Path = DATA_DIR / "checkpoints"
    QUARANTINE_PATH: Path = DATA_DIR / "checkpoints" / "quarantine"
    PRESERVED_PATH: Path = DATA_DIR / "checkpoints" / "unresolved"
    DB_PATH: Path = DATA_DIR / "metadata.db"
    FRONTEND_DIST_PATH: Path = Path(
        os.getenv("FRONTEND_DIST_PATH", str(BASE_DIR.parent / "frontend" / "dist"))
    )

    @property
    def is_postgres(self) -> bool:
        url = (self.DATABASE_URL or "").lower()
        return url.startswith("postgresql://") or url.startswith("postgres://")

    @property
    def admin_email_set(self) -> set[str]:
        return {
            item.strip().lower()
            for item in (self.ADMIN_EMAILS or "").split(",")
            if item.strip()
        }

    def workspace_dir(self, workspace_id: str) -> Path:
        return self.WORKSPACES_PATH / workspace_id

    def dataset_dir(self, workspace_id: str, dataset_id: str) -> Path:
        return self.WORKSPACES_PATH / workspace_id / "datasets" / dataset_id

    def dataset_original_dir(self, workspace_id: str, dataset_id: str) -> Path:
        return self.dataset_dir(workspace_id, dataset_id) / "original"

    def dataset_working_file(self, workspace_id: str, dataset_id: str) -> Path:
        return self.dataset_dir(workspace_id, dataset_id) / "working.parquet"

    def dataset_checkpoints_dir(self, workspace_id: str, dataset_id: str) -> Path:
        return self.dataset_dir(workspace_id, dataset_id) / "checkpoints"

    def dataset_quarantine_dir(self, workspace_id: str, dataset_id: str) -> Path:
        return self.dataset_checkpoints_dir(workspace_id, dataset_id) / "quarantine"

    def ensure_directories(self) -> None:
        """Create storage directories with secure local permissions."""
        for path in [
            self.DATA_PATH,
            self.WORKSPACES_PATH,
            self.ORIGINAL_PATH,
            self.CHECKPOINTS_PATH,
            self.QUARANTINE_PATH,
            self.PRESERVED_PATH,
        ]:
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()
