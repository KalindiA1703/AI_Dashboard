"""Application configuration with strict defaults for local-only analytics platform."""

from pathlib import Path
from pydantic import BaseModel, Field

# Workspace base directory
BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"

class Settings(BaseModel):
    # Network boundaries (DL-010)
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    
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
