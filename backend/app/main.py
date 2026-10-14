"""FastAPI backend application (FR-001..005, DL-003, DL-010).

Bound strictly to localhost (127.0.0.1) with CORS restricted to local frontend.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.security import SecurityValidationError
from app.services.ingestion import IngestionService, IngestionLimitExceededError, DataFormatError
from app.services.decimal_check import ExcessDecimalPrecisionError
from app.services.storage import StorageEngine

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup initialization and reconciliation."""
    settings.ensure_directories()
    StorageEngine()
    yield

app = FastAPI(
    title="AI-Guided Analytics Platform API",
    version="1.0.0",
    lifespan=lifespan
)

# DL-010: Restrict CORS to localhost only
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://localhost:3000"
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

ingestion_service = IngestionService()

@app.get("/api/health")
def health_check():
    """Health check endpoint confirming localhost server operation."""
    return {
        "status": "healthy",
        "host": settings.HOST,
        "port": settings.PORT,
        "max_upload_mb": settings.MAX_UPLOAD_BYTES // (1024 * 1024)
    }

@app.post("/api/datasets/upload")
async def upload_dataset(
    file: UploadFile = File(...),
    dataset_name: str = Form(None)
):
    """Upload dataset with strict streaming limit, magic bytes check, and inspection."""
    display_name = dataset_name or file.filename or "Untitled Dataset"
    
    # Generator for streaming chunks
    async def chunk_generator():
        while chunk := await file.read(65536):
            yield chunk

    # 1. Stream and save to original/
    try:
        chunks = []
        while chunk := await file.read(65536):
            chunks.append(chunk)

        original_path, original_hash, bytes_written = ingestion_service.stream_and_save_upload(
            stream_chunks=chunks,
            filename=file.filename or "upload.csv",
            content_length=file.size
        )
    except IngestionLimitExceededError as e:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(e)
        )
    except SecurityValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Security Validation Error: {e}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Streaming upload failed: {e}"
        )

    # 2. Parse and inspect
    try:
        inspection = ingestion_service.parse_and_inspect_csv(
            file_path=original_path,
            dataset_name=display_name
        )
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=inspection)
    except ExcessDecimalPrecisionError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except DataFormatError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Format Error: {e}"
        )
    except IngestionLimitExceededError as e:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Dataset processing failed: {e}"
        )
