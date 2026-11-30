"""Application configuration with strict defaults for local-only analytics platform."""

from pathlib import Path
from pydantic import BaseModel, Field

import os
from dotenv import load_dotenv

# Workspace base directory
BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")
DATA_DIR = Path(os.getenv("DATA_PATH", str(BASE_DIR / "data")))

class Settings(BaseModel):
    # Network boundaries (DL-010)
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
    
    # Ingestion limits (DL-015, NFR-001)
    MAX_UPLOAD_BYTES: int = 50 * 1024 * 1024  # 50 MiB strict streaming limit
    MAX_ROWS: int = 50_000                    # Provisional default row limit
    MAX_COLUMNS: int = 100                    # Provisional default column limit
    
    # Checkpoint and storage limits (DL-013)
    CHECKPOINT_QUOTA_BYTES: int = 250 * 1024 * 1024  # 250 MiB logical quota for active branch
    OS_SAFETY_BUFFER_BYTES: int = 50 * 1024 * 1024   # 50 MiB physical disk buffer
    
    # Storage paths
    DATA_PATH: Path = DATA_DIR
    ORIGINAL_PATH: Path = DATA_DIR / "original"
    CHECKPOINTS_PATH: Path = DATA_DIR / "checkpoints"
    QUARANTINE_PATH: Path = DATA_DIR / "checkpoints" / "quarantine"
    PRESERVED_PATH: Path = DATA_DIR / "checkpoints" / "unresolved"
    DB_PATH: Path = DATA_DIR / "metadata.db"
    FRONTEND_DIST_PATH: Path = Path(
        os.getenv("FRONTEND_DIST_PATH", str(BASE_DIR.parent / "frontend" / "dist"))
    )

    def ensure_directories(self) -> None:
        """Create storage directories with secure local permissions."""
        for path in [
            self.DATA_PATH,
            self.ORIGINAL_PATH,
            self.CHECKPOINTS_PATH,
            self.QUARANTINE_PATH,
            self.PRESERVED_PATH,
        ]:
            path.mkdir(parents=True, exist_ok=True)

settings = Settings()
