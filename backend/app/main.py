"""FastAPI backend application (Multi-User SaaS Architecture with PostgreSQL & Workspace Isolation)."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional
from fastapi import Depends, FastAPI, UploadFile, File, Form, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
import io
import re
import uuid
from pathlib import Path
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.security import SecurityValidationError
from app.core.auth import (
    assert_dataset_access,
    assert_project_access,
    clear_auth_cookie,
    get_current_user,
    require_admin,
    set_auth_cookie,
)
from app.services.admin_service import get_admin_aggregate_metrics
from app.services.auth_service import (
    AuthError,
    AuthenticatedUser,
    authenticate_user,
    change_user_password,
    create_access_token,
    ensure_seed_admin_user,
    register_user,
    update_user_profile,
)
from app.services.ingestion import IngestionService, IngestionLimitExceededError, DataFormatError
from app.services.decimal_check import ExcessDecimalPrecisionError
from app.services.storage import StorageEngine
from app.services.serialization import (
    SafeJSONResponse,
    sanitize_for_json,
    sanitize_dataframe_records,
    sanitize_value_for_json,
    sanitize_dataframe_for_storage,
)

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup initialization and reconciliation."""
    settings.ensure_directories()
    StorageEngine()
    ensure_seed_admin_user()
    yield

app = FastAPI(
    title="AI-Guided Analytics Platform API",
    version="4.0.0",
    lifespan=lifespan,
    default_response_class=SafeJSONResponse
)

# Restrict CORS to configured origins and deployed frontend environments
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:[0-9]+)?$|^https://.*\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["*"],
)

ingestion_service = IngestionService()


class SignUpRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    username: str = Field(..., min_length=3, max_length=32)
    password: str = Field(..., min_length=8, max_length=256)
    full_name: str = Field(default="", max_length=120)
    plan_tier: str = Field(default="free", max_length=64)


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=254)
    password: str = Field(..., min_length=1, max_length=256)


class UpdateProfileRequest(BaseModel):
    full_name: str = Field(default="", max_length=120)
    username: str = Field(..., min_length=3, max_length=32)
    email: Optional[str] = Field(default=None, min_length=3, max_length=254)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=256)


def _auth_payload(user: AuthenticatedUser, token: str) -> dict:
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.user_id,
            "email": user.email,
            "username": user.username,
            "full_name": user.full_name,
            "plan_tier": user.plan_tier,
            "role": user.role,
        },
        "workspace": {
            "id": user.workspace_id,
            "name": user.workspace_name,
        },
    }


@app.get("/api/health")
def health_check():
    """Health check endpoint reporting server status and active database engine."""
    return {
        "status": "healthy",
        "host": settings.HOST,
        "port": settings.PORT,
        "database": "postgresql" if settings.is_postgres else "sqlite",
        "max_upload_mb": settings.MAX_UPLOAD_BYTES // (1024 * 1024),
    }


@app.post("/api/auth/signup", status_code=status.HTTP_201_CREATED)
def signup_endpoint(req: SignUpRequest, response: Response):
    """Create a new user account and isolated personal workspace."""
    try:
        user = register_user(
            email=req.email,
            username=req.username,
            password=req.password,
            full_name=req.full_name,
            plan_tier=req.plan_tier,
        )
    except AuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)

    token = create_access_token(user.user_id, user.workspace_id)
    set_auth_cookie(response, token)
    return _auth_payload(user, token)


@app.post("/api/auth/login")
def login_endpoint(req: LoginRequest, response: Response):
    """Authenticate an existing user by email or username and password."""
    try:
        user = authenticate_user(identifier=req.identifier, password=req.password)
    except AuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)

    token = create_access_token(user.user_id, user.workspace_id)
    set_auth_cookie(response, token)
    return _auth_payload(user, token)


@app.post("/api/auth/logout")
def logout_endpoint(response: Response):
    """Clear the authenticated session cookie."""
    clear_auth_cookie(response)
    return {"status": "logged_out"}


@app.get("/api/auth/me")
def auth_me_endpoint(current_user: AuthenticatedUser = Depends(get_current_user)):
    """Return the authenticated user's profile and active workspace."""
    return {
        "user": {
            "id": current_user.user_id,
            "email": current_user.email,
            "username": current_user.username,
            "full_name": current_user.full_name,
            "plan_tier": current_user.plan_tier,
            "role": current_user.role,
        },
        "workspace": {
            "id": current_user.workspace_id,
            "name": current_user.workspace_name,
        },
    }


@app.post("/api/auth/profile")
@app.patch("/api/auth/profile")
@app.put("/api/auth/profile")
def update_profile_endpoint(
    req: UpdateProfileRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Update the authenticated user's profile (display name and username)."""
    try:
        updated = update_user_profile(
            user_id=current_user.user_id,
            full_name=req.full_name,
            username=req.username,
            email=req.email,
        )
    except AuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)

    return {
        "user": {
            "id": updated.user_id,
            "email": updated.email,
            "username": updated.username,
            "full_name": updated.full_name,
            "plan_tier": updated.plan_tier,
            "role": updated.role,
        },
        "workspace": {
            "id": updated.workspace_id,
            "name": updated.workspace_name,
        },
    }


@app.post("/api/auth/change-password")
def change_password_endpoint(
    req: ChangePasswordRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Change the authenticated user's password after verifying the current password."""
    try:
        change_user_password(
            user_id=current_user.user_id,
            current_password=req.current_password,
            new_password=req.new_password,
        )
    except AuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)

    return {"status": "password_updated", "message": "Password updated successfully."}


@app.get("/api/admin/metrics")
def admin_metrics_endpoint(current_user: AuthenticatedUser = Depends(require_admin)):
    """Return privacy-preserving aggregate counts for the Admin Analytics Dashboard."""
    return get_admin_aggregate_metrics()


@app.post("/api/datasets/upload")
async def upload_dataset(
    file: UploadFile = File(...),
    dataset_name: str = Form(None),
    sheet_name: str = Form(None),
    header_row: Optional[int] = Form(None),
    analysis_mode: str = Form("auto"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Upload dataset with strict streaming limit, magic bytes check, and workspace isolation."""
    display_name = dataset_name or file.filename or "Untitled Dataset"
    preset_dataset_id = str(uuid.uuid4())

    # 1. Stream and save to workspace-isolated original/
    try:
        chunks = []
        while chunk := await file.read(1024 * 1024):
            chunks.append(chunk)

        original_path, original_hash, bytes_written = ingestion_service.stream_and_save_upload(
            stream_chunks=chunks,
            filename=file.filename or "upload.csv",
            content_length=file.size,
            workspace_id=current_user.workspace_id,
            dataset_id=preset_dataset_id,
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
        inspection = ingestion_service.parse_and_inspect_dataset(
            file_path=original_path,
            dataset_name=display_name,
            sheet_name=sheet_name,
            header_row=header_row,
            requested_mode=analysis_mode,
            workspace_id=current_user.workspace_id,
            owner_user_id=current_user.user_id,
            preset_dataset_id=preset_dataset_id,
        )
        return SafeJSONResponse(status_code=status.HTTP_201_CREATED, content=sanitize_for_json(inspection))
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
        import logging
        logging.getLogger(__name__).exception("Dataset processing failure: %s", e)
        error_msg = str(e)
        if "JSON serializable" in error_msg or "Timestamp" in error_msg:
            user_detail = "Dataset serialization encountered an unsupported data format. Please verify date and numeric columns."
        elif "openpyxl" in error_msg.lower() or "badzipfile" in error_msg.lower():
            user_detail = "The uploaded Excel workbook appears corrupted or unreadable. Please save as a standard .xlsx or .csv and try again."
        else:
            user_detail = f"Dataset processing failed: {error_msg}. Please check that the file is not corrupted and contains valid tabular data."
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=user_detail
        )

from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
import json
import pandas as pd
import uuid
from app.services.cleaning import profile_data_quality, get_profiling_report, execute_cleaning_action, CleaningValidationError
from app.services.storage import compute_file_sha256, flush_file
from app.services.fingerprint import compute_logical_fingerprint, compute_dataframe_fingerprint

class CleaningPreviewRequest(BaseModel):
    action: str
    params: Dict[str, Any] = Field(default_factory=dict)

class CleaningApplyRequest(BaseModel):
    action: str
    params: Dict[str, Any] = Field(default_factory=dict)
    approved: bool = False
    key_column: Optional[str] = None

class CleaningBatchApplyRequest(BaseModel):
    actions: List[CleaningPreviewRequest]
    approved: bool = False
    key_column: Optional[str] = None

def _require_dataset_workspace_paths(
    dataset_id: str,
    current_user: AuthenticatedUser,
) -> tuple[Dict[str, Any], Dict[str, Path]]:
    """Verify dataset ownership and return (dataset_row, isolated_paths)."""
    ds_row = assert_dataset_access(dataset_id, current_user)
    storage = StorageEngine()
    ds_paths = storage.get_dataset_paths(dataset_id, workspace_id=current_user.workspace_id)
    if not storage.restore_working_blob_if_missing(dataset_id, ds_paths["working_file"]):
        raise HTTPException(
            status_code=404,
            detail="Dataset working file was cleared during a server restart. Please re-upload your file once — newly uploaded files are now preserved automatically across restarts.",
        )
    return ds_row, ds_paths


def get_dataset_inspection_dict(
    dataset_id: str,
    workspace_id: Optional[str] = None,
    preloaded_df: Optional[pd.DataFrame] = None,
    preloaded_ds_row: Optional[Dict[str, Any]] = None,
    preloaded_state: Optional[tuple[int, int]] = None,
    preloaded_working_hash: Optional[str] = None,
    key_column: Optional[str] = None,
    include_profile: bool = False,
) -> Dict[str, Any]:
    """Helper to compute inspection dictionary for current working dataset."""
    storage = StorageEngine()
    ds_row = preloaded_ds_row or storage.get_dataset_record(dataset_id)
    if not ds_row:
        raise HTTPException(status_code=404, detail="Dataset metadata not found.")

    ds_paths = storage.get_dataset_paths(dataset_id, workspace_id=workspace_id or ds_row.get("workspace_id"))
    working_file = ds_paths["working_file"]
    if preloaded_df is None:
        if not storage.restore_working_blob_if_missing(dataset_id, working_file):
            raise HTTPException(
                status_code=404,
                detail="Dataset working file was cleared during a server restart. Please re-upload your file once — newly uploaded files are now preserved automatically across restarts.",
            )
        df = pd.read_parquet(working_file)
    else:
        df = preloaded_df

    row_count = len(df)
    cols = df.columns.tolist()

    column_metrics = []
    for col in cols:
        null_count = int(df[col].isna().sum())
        dtype_str = str(df[col].dtype)
        null_pct = round((null_count / row_count * 100), 2) if row_count > 0 else 0.0
        column_metrics.append({
            "name": col,
            "type": dtype_str,
            "null_count": null_count,
            "null_percentage": null_pct,
        })

    duplicate_rows_count = int(df.duplicated().sum())
    if preloaded_state is not None:
        state_index, epoch_index = preloaded_state
    else:
        state_index, epoch_index = storage.get_dataset_active_state(dataset_id)
    logical_fp = compute_dataframe_fingerprint(df)
    working_hash = preloaded_working_hash or compute_file_sha256(working_file)

    sample_rows = sanitize_dataframe_records(df, limit=10)

    # Restore persisted analysis_mode & ingestion_meta
    ds_keys = ds_row.keys() if hasattr(ds_row, "keys") else []
    saved_mode = ds_row["analysis_mode"] if "analysis_mode" in ds_keys and ds_row["analysis_mode"] else "standard"
    raw_meta = ds_row["ingestion_meta"] if "ingestion_meta" in ds_keys else None

    # Generate quality issues using active mode (reuse duplicate count to avoid scanning twice)
    issues = profile_data_quality(
        df,
        key_column=key_column,
        mode=saved_mode,
        precomputed_dup_count=duplicate_rows_count,
    )
    parsed_meta: Dict[str, Any] = {}
    if raw_meta:
        try:
            parsed_meta = json.loads(raw_meta)
        except Exception:
            parsed_meta = {}

    from app.services.complexity import analyze_dataset_complexity
    complexity_profile = parsed_meta.get("complexity_profile") or analyze_dataset_complexity(
        df, ingestion_meta=parsed_meta, requested_mode=saved_mode
    )
    complexity_profile["active_mode"] = saved_mode

    payload: Dict[str, Any] = {
        "dataset_id": dataset_id,
        "dataset_name": ds_row["name"],
        "original_filename": ds_row["original_filename"],
        "original_hash": ds_row["original_hash"],
        "working_hash": working_hash,
        "logical_fingerprint": logical_fp,
        "state_index": state_index,
        "epoch_index": epoch_index,
        "row_count": row_count,
        "column_count": len(cols),
        "columns": column_metrics,
        "duplicate_rows_count": duplicate_rows_count,
        "header_metadata": [],
        "quality_warnings": [
            {
                "level": "warning" if i["severity"] == "confirmed_issue" else "info",
                "category": i["category"],
                "message": i["description"],
                "suggested_action": i["recommended_actions"][0]["label"] if i.get("recommended_actions") else "Review"
            }
            for i in issues
        ],
        "sample_rows": sample_rows,
        "analysis_mode": saved_mode,
        "complexity_profile": complexity_profile,
        "available_sheets": parsed_meta.get("available_sheets", []),
        "selected_sheet": parsed_meta.get("selected_sheet"),
        "ingestion_meta": parsed_meta,
    }
    if include_profile:
        report = get_profiling_report(
            df,
            key_column=key_column,
            mode=saved_mode,
            precomputed_issues=issues,
        )
        payload["quality_profile"] = {"dataset_id": dataset_id, "analysis_mode": saved_mode, **report}

    return sanitize_for_json(payload)

class DatasetModeRequest(BaseModel):
    mode: str  # "standard" | "advanced"

class DatasetReparseRequest(BaseModel):
    sheet_name: Optional[str] = None
    header_row: Optional[int] = None
    analysis_mode: str = "auto"

@app.post("/api/datasets/{dataset_id}/mode")
def set_dataset_analysis_mode(
    dataset_id: str,
    req: DatasetModeRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Switch active analysis mode between 'standard' and 'advanced'."""
    assert_dataset_access(dataset_id, current_user)
    mode = req.mode.strip().lower()
    if mode not in ("standard", "advanced"):
        raise HTTPException(status_code=400, detail="Mode must be 'standard' or 'advanced'.")
    storage = StorageEngine()
    storage.update_dataset_mode(dataset_id, mode)
    return SafeJSONResponse(
        content=get_dataset_inspection_dict(dataset_id, workspace_id=current_user.workspace_id)
    )

@app.post("/api/datasets/{dataset_id}/reparse")
def reparse_dataset(
    dataset_id: str,
    req: DatasetReparseRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Re-parse original source file with a different sheet or header row."""
    assert_dataset_access(dataset_id, current_user)
    try:
        inspection = ingestion_service.reparse_existing_dataset(
            dataset_id=dataset_id,
            sheet_name=req.sheet_name,
            header_row=req.header_row,
            requested_mode=req.analysis_mode,
        )
        return SafeJSONResponse(content=sanitize_for_json(inspection))
    except DataFormatError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except IngestionLimitExceededError as e:
        raise HTTPException(status_code=413, detail=str(e))

@app.get("/api/datasets/{dataset_id}")
def get_dataset(
    dataset_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Retrieve full inspection metadata for a dataset."""
    assert_dataset_access(dataset_id, current_user)
    return SafeJSONResponse(
        content=get_dataset_inspection_dict(dataset_id, workspace_id=current_user.workspace_id)
    )

@app.get("/api/datasets/{dataset_id}/profile")
def get_dataset_quality_profile(
    dataset_id: str,
    key_column: Optional[str] = None,
    mode: Optional[str] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Compute and return data quality issues, checks performed, and actionable recommendations."""
    ds_row, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    working_file = ds_paths["working_file"]

    active_mode = mode or ds_row.get("analysis_mode") or "standard"

    df = pd.read_parquet(working_file)
    report = get_profiling_report(df, key_column=key_column, mode=active_mode)
    return {"dataset_id": dataset_id, "analysis_mode": active_mode, **report}

@app.get("/api/datasets/{dataset_id}/transform-suggestions")
def get_dataset_transform_suggestions(
    dataset_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Return concise, dataset-aware structural transformation suggestions with Before/After examples."""
    _, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)

    from app.services.transform_suggestions import generate_transform_suggestions

    df = pd.read_parquet(ds_paths["working_file"])
    suggestions = generate_transform_suggestions(df)
    return SafeJSONResponse(content={"dataset_id": dataset_id, "suggestions": suggestions})

@app.post("/api/datasets/{dataset_id}/clean/preview")
def preview_cleaning_operation(
    dataset_id: str,
    req: CleaningPreviewRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Preview a cleaning transformation without mutating the dataset."""
    _, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)

    df = pd.read_parquet(ds_paths["working_file"])
    try:
        new_df, affected_count, summary = execute_cleaning_action(df, req.action, req.params)
    except CleaningValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Preview calculation failed: {e}")

    sample_before = sanitize_dataframe_records(df, limit=5)
    sample_after = sanitize_dataframe_records(new_df, limit=5)

    return sanitize_for_json({
        "action": req.action,
        "affected_row_count": affected_count,
        "rows_unchanged": max(0, len(new_df) - affected_count if req.action != "remove_duplicates" else len(new_df)),
        "summary": summary,
        "rows_before": len(df),
        "rows_after": len(new_df),
        "preview_before": sample_before,
        "preview_after": sample_after
    })

@app.post("/api/datasets/{dataset_id}/clean/apply")
def apply_cleaning_operation(
    dataset_id: str,
    req: CleaningApplyRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Apply a cleaning transformation with explicit user approval and durable checkpointing."""
    if not req.approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit user approval is strictly required to apply a transformation."
        )

    ds_row, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    working_file = ds_paths["working_file"]
    storage = StorageEngine()

    if ds_row.get("status") == "RECOVERY_REQUIRED":
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Dataset is locked in RECOVERY_REQUIRED status. No modifications permitted."
        )

    df = pd.read_parquet(working_file)
    curr_state, curr_epoch = storage.get_dataset_active_state(dataset_id)
    next_state = curr_state + 1
    h_before = compute_file_sha256(working_file)

    # 1. Stage 1: Commit intent to DB with action and parameters
    op_id = f"op_clean_{uuid.uuid4().hex[:8]}"
    storage.stage_operation_stage_1(
        op_id=op_id,
        dataset_id=dataset_id,
        state_from=curr_state,
        state_to=next_state,
        before_hash=h_before,
        action=req.action,
        parameters=json.dumps(req.params)
    )

    # 2. In-memory transformation
    try:
        new_df, affected_count, summary = execute_cleaning_action(df, req.action, req.params)
    except CleaningValidationError as e:
        with storage._get_connection() as conn:
            conn.execute("UPDATE operations SET status = 'ABORTED' WHERE op_id = ?", (op_id,))
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        with storage._get_connection() as conn:
            conn.execute("UPDATE operations SET status = 'ABORTED' WHERE op_id = ?", (op_id,))
        raise HTTPException(status_code=500, detail=f"Transformation execution failed: {e}")

    # 3. Stage 2: Write temporary parquet and compute H_AFTER
    tmp_working = working_file.with_suffix(".tmp")
    storage_new_df = sanitize_dataframe_for_storage(new_df)
    storage_new_df.to_parquet(tmp_working, index=False, engine="pyarrow")
    flush_file(tmp_working)
    h_after = compute_file_sha256(tmp_working)

    storage.stage_operation_stage_2(op_id, expected_after_hash=h_after)

    # 4. Atomic replace
    import os
    os.replace(str(tmp_working), str(working_file))
    flush_file(working_file)

    # 5. Create durable checkpoint snapshot and persist active working blob in DB
    storage.create_checkpoint(
        dataset_id=dataset_id,
        state_index=next_state,
        epoch_index=curr_epoch,
        source_path=working_file,
        checkpoints_dir=ds_paths["checkpoints_dir"],
    )
    storage.save_working_blob(dataset_id, working_file)

    # 6. Mark operation APPLIED with affected row count and summary
    with storage._get_connection() as conn:
        conn.execute(
            "UPDATE operations SET status = 'APPLIED', affected_rows = ?, summary = ? WHERE op_id = ?",
            (affected_count, summary, op_id)
        )

    # Return updated dataset inspection (reuse in-memory DataFrame & hashes to skip redundant disk/DB I/O)
    updated_inspection = get_dataset_inspection_dict(
        dataset_id,
        workspace_id=current_user.workspace_id,
        preloaded_df=storage_new_df,
        preloaded_ds_row=ds_row,
        preloaded_state=(next_state, curr_epoch),
        preloaded_working_hash=h_after,
        key_column=req.key_column,
        include_profile=True,
    )
    updated_inspection["operation_summary"] = summary
    updated_inspection["affected_row_count"] = affected_count

    return SafeJSONResponse(status_code=status.HTTP_200_OK, content=updated_inspection)


@app.post("/api/datasets/{dataset_id}/clean/apply-batch")
def apply_cleaning_batch(
    dataset_id: str,
    req: CleaningBatchApplyRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Apply multiple approved cleaning transformations in one atomic pass and single checkpoint."""
    if not req.approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit user approval is strictly required to apply transformations.",
        )
    if not req.actions:
        raise HTTPException(status_code=400, detail="No cleaning actions provided.")

    ds_row, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    working_file = ds_paths["working_file"]
    storage = StorageEngine()

    if ds_row.get("status") == "RECOVERY_REQUIRED":
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Dataset is locked in RECOVERY_REQUIRED status. No modifications permitted.",
        )

    df = pd.read_parquet(working_file)
    curr_state, curr_epoch = storage.get_dataset_active_state(dataset_id)
    next_state = curr_state + 1
    h_before = compute_file_sha256(working_file)

    op_id = f"op_batch_{uuid.uuid4().hex[:8]}"
    storage.stage_operation_stage_1(
        op_id=op_id,
        dataset_id=dataset_id,
        state_from=curr_state,
        state_to=next_state,
        before_hash=h_before,
        action="batch_clean",
        parameters=json.dumps([{"action": a.action, "params": a.params} for a in req.actions]),
    )

    working_df = df
    total_affected = 0
    summaries: List[str] = []
    try:
        for item in req.actions:
            working_df, aff, summ = execute_cleaning_action(working_df, item.action, item.params)
            total_affected += aff
            summaries.append(summ)
    except CleaningValidationError as e:
        with storage._get_connection() as conn:
            conn.execute("UPDATE operations SET status = 'ABORTED' WHERE op_id = ?", (op_id,))
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        with storage._get_connection() as conn:
            conn.execute("UPDATE operations SET status = 'ABORTED' WHERE op_id = ?", (op_id,))
        raise HTTPException(status_code=500, detail=f"Batch transformation failed: {e}")

    tmp_working = working_file.with_suffix(".tmp")
    storage_new_df = sanitize_dataframe_for_storage(working_df)
    storage_new_df.to_parquet(tmp_working, index=False, engine="pyarrow")
    flush_file(tmp_working)
    h_after = compute_file_sha256(tmp_working)

    storage.stage_operation_stage_2(op_id, expected_after_hash=h_after)

    import os
    os.replace(str(tmp_working), str(working_file))
    flush_file(working_file)

    storage.create_checkpoint(
        dataset_id=dataset_id,
        state_index=next_state,
        epoch_index=curr_epoch,
        source_path=working_file,
        checkpoints_dir=ds_paths["checkpoints_dir"],
    )
    storage.save_working_blob(dataset_id, working_file)

    combined_summary = f"Applied {len(req.actions)} formatting fixes: " + "; ".join(summaries[:3])
    if len(summaries) > 3:
        combined_summary += f" (+{len(summaries) - 3} more)"

    with storage._get_connection() as conn:
        conn.execute(
            "UPDATE operations SET status = 'APPLIED', affected_rows = ?, summary = ? WHERE op_id = ?",
            (total_affected, combined_summary, op_id),
        )

    updated_inspection = get_dataset_inspection_dict(
        dataset_id,
        workspace_id=current_user.workspace_id,
        preloaded_df=storage_new_df,
        preloaded_ds_row=ds_row,
        preloaded_state=(next_state, curr_epoch),
        preloaded_working_hash=h_after,
        key_column=req.key_column,
        include_profile=True,
    )
    updated_inspection["operation_summary"] = combined_summary
    updated_inspection["affected_row_count"] = total_affected
    updated_inspection["batch_applied_count"] = len(req.actions)

    return SafeJSONResponse(status_code=status.HTTP_200_OK, content=updated_inspection)

@app.post("/api/datasets/{dataset_id}/undo")
def undo_dataset_operation(
    dataset_id: str,
    key_column: Optional[str] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Revert the working dataset to the previous verified checkpoint."""
    _, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    working_file = ds_paths["working_file"]

    storage = StorageEngine()
    try:
        undo_res = storage.undo_last_operation(
            dataset_id,
            working_file,
            checkpoints_dir=ds_paths["checkpoints_dir"],
        )
        storage.save_working_blob(dataset_id, working_file)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))

    updated_inspection = get_dataset_inspection_dict(
        dataset_id,
        workspace_id=current_user.workspace_id,
        key_column=key_column,
        include_profile=True,
    )
    updated_inspection["undo_info"] = undo_res
    return SafeJSONResponse(status_code=status.HTTP_200_OK, content=updated_inspection)

@app.get("/api/datasets/{dataset_id}/history")
def get_dataset_history(
    dataset_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Retrieve full audit trail of transformations for a dataset."""
    assert_dataset_access(dataset_id, current_user)
    storage = StorageEngine()
    history = storage.get_operation_history(dataset_id)
    return {"dataset_id": dataset_id, "history": history}

@app.get("/api/datasets/{dataset_id}/export")
def export_dataset(
    dataset_id: str,
    format: str = "xlsx",
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Export the cleaned working dataset as an Excel (.xlsx) or CSV file."""
    ds_row, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    storage = StorageEngine()

    df = pd.read_parquet(ds_paths["working_file"])
    state_index, _ = storage.get_dataset_active_state(dataset_id)

    orig_name = Path(ds_row["original_filename"]).stem
    clean_stem = re.sub(r'[^a-zA-Z0-9_\-]', '_', orig_name)

    fmt = format.lower().strip()
    if fmt in ["xlsx", "excel"]:
        import openpyxl

        buf = io.BytesIO()
        wb = openpyxl.Workbook(write_only=True)
        ws = wb.create_sheet(title="Cleaned Data")
        ws.append([str(c) for c in df.columns])

        col_lists = []
        for col in df.columns:
            s = df[col]
            if isinstance(s.dtype, pd.DatetimeTZDtype):
                s = s.dt.tz_localize(None)
            if pd.api.types.is_datetime64_any_dtype(s):
                col_lists.append([None if pd.isna(v) else v.to_pydatetime() for v in s])
            else:
                # Convert NaN/pd.NA to None for clean Excel empty cells
                col_lists.append(s.astype(object).where(s.notna(), None).tolist())

        for row in zip(*col_lists):
            ws.append(list(row))

        wb.save(buf)
        buf.seek(0)
        filename = f"cleaned_{clean_stem}_state{state_index}.xlsx"
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif fmt == "csv":
        buf = io.BytesIO()
        df.to_csv(buf, index=False, encoding="utf-8-sig")
        buf.seek(0)
        filename = f"cleaned_{clean_stem}_state{state_index}.csv"
        media_type = "text/csv; charset=utf-8"
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported format '{format}'. Supported formats: 'xlsx', 'csv'.")

    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Access-Control-Expose-Headers": "Content-Disposition"
    }
    return StreamingResponse(buf, media_type=media_type, headers=headers)

from app.services.metadata_profile import generate_metadata_profile
from app.services.formula_engine import interpret_kpi_request, execute_kpi_calculation, FormulaExecutionError
from app.services.chart_engine import recommend_chart_configuration
from app.services.slicer_engine import discover_candidate_slicers
from app.services.dashboard_config import (
    save_dashboard_configuration,
    load_dashboard_configuration,
    validate_dashboard_configuration
)
from app.services.identity_service import (
    suggest_dashboard_titles,
    suggest_kpi_display_names,
    suggest_chart_titles,
    save_uploaded_logo,
    get_logo_file,
    delete_logo_file
)

class KpiInterpretRequest(BaseModel):
    query: str

class KpiCalculateRequest(BaseModel):
    formula_spec: Dict[str, Any]
    approved: bool = False
    preview: bool = False

class ChartRecommendRequest(BaseModel):
    selected_fields: List[str]

class KpiTitleSuggestRequest(BaseModel):
    kpi_query: str
    definition_type: Optional[str] = None

class ChartTitleSuggestRequest(BaseModel):
    selected_fields: List[str]
    recommended_type: Optional[str] = "bar"

class DashboardConfigSaveRequest(BaseModel):
    theme_id: str
    dashboard_title: Optional[str] = None
    logo: Optional[Dict[str, Any]] = None
    kpi_slots: List[Dict[str, Any]] = Field(default_factory=list)
    chart_slots: List[Dict[str, Any]] = Field(default_factory=list)
    selected_slicers: List[Any] = Field(default_factory=list)
    shared_filter_policy: Optional[Dict[str, Any]] = None

class ProjectSaveRequest(BaseModel):
    project_id: Optional[str] = None
    name: str
    dataset_id: str
    stage: str
    status: str = "draft"
    config_substep: Optional[str] = "identity"
    theme_id: Optional[str] = "midnight-executive"
    row_count: int = 0
    column_count: int = 0
    original_filename: Optional[str] = ""
    inspection_data: Optional[Dict[str, Any]] = None
    dashboard_config: Optional[Dict[str, Any]] = None

from app.services.project_service import (
    save_project_state,
    list_recent_projects,
    get_project_state,
    delete_project_state
)

@app.get("/api/datasets/{dataset_id}/metadata-profile")
def get_metadata_profile_endpoint(
    dataset_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Retrieve verified metadata profile separating facts, candidate interpretations, and limitations."""
    _, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    df = pd.read_parquet(ds_paths["working_file"])
    profile = generate_metadata_profile(df, dataset_id=dataset_id)
    return profile

@app.post("/api/datasets/{dataset_id}/kpis/interpret")
def interpret_kpi_endpoint(
    dataset_id: str,
    req: KpiInterpretRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Interpret natural language KPI request with spelling tolerance, grain checks, and mode awareness."""
    ds_row, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    active_mode = ds_row.get("analysis_mode") or "standard"

    df = pd.read_parquet(ds_paths["working_file"])
    proposal = interpret_kpi_request(req.query, df, mode=active_mode)
    return proposal

@app.post("/api/datasets/{dataset_id}/kpis/calculate")
def calculate_kpi_endpoint(
    dataset_id: str,
    req: KpiCalculateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Execute approved formula specification deterministically, or return preview if preview=True."""
    _, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    df = pd.read_parquet(ds_paths["working_file"])
    try:
        result = execute_kpi_calculation(df, req.formula_spec, approved=req.approved, preview=req.preview)
        return result
    except FormulaExecutionError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Calculation failed: {e}")

@app.post("/api/datasets/{dataset_id}/charts/recommend")
def recommend_chart_endpoint(
    dataset_id: str,
    req: ChartRecommendRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Recommend best chart type based on selected fields with aggregated preview data."""
    _, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    df = pd.read_parquet(ds_paths["working_file"])
    recommendation = recommend_chart_configuration(df, req.selected_fields)
    return recommendation

@app.get("/api/datasets/{dataset_id}/slicers/candidates")
def get_slicers_endpoint(
    dataset_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Retrieve candidate slicer fields with distinct values and control types."""
    _, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    df = pd.read_parquet(ds_paths["working_file"])
    slicers = discover_candidate_slicers(df)
    return {"dataset_id": dataset_id, "candidates": slicers}

@app.get("/api/datasets/{dataset_id}/columns/{column_name}/values")
def get_column_values_endpoint(
    dataset_id: str,
    column_name: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Retrieve distinct unique values for a column to populate filter selectors."""
    _, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    df = pd.read_parquet(ds_paths["working_file"])
    if column_name not in df.columns:
        raise HTTPException(status_code=404, detail=f"Column '{column_name}' not found.")
    unique_vals = [str(x) for x in df[column_name].dropna().unique().tolist()]
    unique_vals = sorted(unique_vals)[:100]
    return {
        "dataset_id": dataset_id,
        "column": column_name,
        "unique_values": unique_vals,
        "total_unique": len(unique_vals)
    }


@app.get("/api/datasets/{dataset_id}/config")
def get_dashboard_config_endpoint(
    dataset_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Load persisted dashboard configuration with validation report."""
    _, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    saved = load_dashboard_configuration(dataset_id)
    if not saved:
        return {"status": "none", "config": None}
    df = pd.read_parquet(ds_paths["working_file"])
    val_report = validate_dashboard_configuration(df, saved)
    return {"status": "loaded", "config": saved, "validation": val_report}

@app.post("/api/datasets/{dataset_id}/config")
def save_dashboard_config_endpoint(
    dataset_id: str,
    req: DashboardConfigSaveRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Persist and validate dashboard configuration."""
    _, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    df = pd.read_parquet(ds_paths["working_file"])
    storage = StorageEngine()
    state_index, _ = storage.get_dataset_active_state(dataset_id)

    config_dict = {
        "dashboard_title": req.dashboard_title,
        "logo": req.logo,
        "kpi_slots": req.kpi_slots,
        "chart_slots": req.chart_slots,
        "selected_slicers": req.selected_slicers,
        "shared_filter_policy": req.shared_filter_policy,
        "theme_id": req.theme_id
    }
    val_report = validate_dashboard_configuration(df, config_dict)
    save_res = save_dashboard_configuration(
        dataset_id,
        state_index,
        req.theme_id,
        config_dict,
        workspace_id=current_user.workspace_id,
        owner_user_id=current_user.user_id,
    )
    return {"save_status": save_res, "validation": val_report}

@app.get("/api/datasets/{dataset_id}/titles/suggestions")
def get_dashboard_title_suggestions_endpoint(
    dataset_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Suggest 2-3 relevant dashboard titles grounded in dataset metadata."""
    ds_row, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    df = pd.read_parquet(ds_paths["working_file"])
    dataset_name = ds_row.get("name") or ""
    suggestions = suggest_dashboard_titles(df, dataset_name=dataset_name)
    return {"dataset_id": dataset_id, "suggestions": suggestions}

@app.post("/api/datasets/{dataset_id}/kpis/titles")
def get_kpi_title_suggestions_endpoint(
    dataset_id: str,
    req: KpiTitleSuggestRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Suggest professional display names for a requested KPI."""
    assert_dataset_access(dataset_id, current_user)
    suggestions = suggest_kpi_display_names(req.kpi_query, req.definition_type or "")
    return {"kpi_query": req.kpi_query, "suggestions": suggestions}

@app.post("/api/datasets/{dataset_id}/charts/titles")
def get_chart_title_suggestions_endpoint(
    dataset_id: str,
    req: ChartTitleSuggestRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Suggest relevant chart titles tailored to selected dimensions and measures."""
    assert_dataset_access(dataset_id, current_user)
    suggestions = suggest_chart_titles(req.selected_fields, req.recommended_type or "bar")
    return {"selected_fields": req.selected_fields, "suggestions": suggestions}

@app.post("/api/datasets/{dataset_id}/logo")
async def upload_logo_endpoint(
    dataset_id: str,
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Upload and validate company logo for dashboard."""
    assert_dataset_access(dataset_id, current_user)
    content = await file.read()
    res = save_uploaded_logo(
        dataset_id=dataset_id,
        file_bytes=content,
        filename=file.filename or "logo.png",
        content_type=file.content_type or "image/png",
        workspace_id=current_user.workspace_id,
    )
    return res

@app.get("/api/datasets/{dataset_id}/logo")
def get_logo_endpoint(
    dataset_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Serve company logo from isolated workspace storage."""
    assert_dataset_access(dataset_id, current_user)
    logo_path = get_logo_file(dataset_id, workspace_id=current_user.workspace_id)
    if not logo_path or not logo_path.exists():
        raise HTTPException(status_code=404, detail="Logo not found.")
    return FileResponse(path=logo_path)

@app.delete("/api/datasets/{dataset_id}/logo")
def delete_logo_endpoint(
    dataset_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Remove company logo from isolated workspace storage."""
    assert_dataset_access(dataset_id, current_user)
    deleted = delete_logo_file(dataset_id, workspace_id=current_user.workspace_id)
    return {"status": "deleted" if deleted else "not_found", "dataset_id": dataset_id}

# Final Milestone Runtime Models & Endpoints
from app.services.dashboard_runtime import execute_dashboard_cross_filter
from app.services.report_generator import generate_analysis_report
from app.services.ai_editor import interpret_editor_prompt

class DashboardCrossFilterRequest(BaseModel):
    filters: List[Dict[str, Any]] = Field(default_factory=list)
    kpi_slots: List[Dict[str, Any]] = Field(default_factory=list)
    chart_slots: List[Dict[str, Any]] = Field(default_factory=list)

class ReportGenerateRequest(BaseModel):
    scope: str = "filtered"
    filters: List[Dict[str, Any]] = Field(default_factory=list)
    kpi_slots: List[Dict[str, Any]] = Field(default_factory=list)
    chart_slots: List[Dict[str, Any]] = Field(default_factory=list)
    dashboard_title: str = "Analytics Dashboard"
    theme_name: str = "Midnight Executive"

class EditorInterpretRequest(BaseModel):
    prompt: str = ""
    current_config: Dict[str, Any]
    image_data: Optional[str] = None

@app.post("/api/datasets/{dataset_id}/dashboard/filter")
def cross_filter_dashboard_endpoint(
    dataset_id: str,
    req: DashboardCrossFilterRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Execute authoritative cross-filtering and metric reconciliation across all visuals."""
    _, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    df = pd.read_parquet(ds_paths["working_file"])
    result = execute_dashboard_cross_filter(
        df=df,
        active_filters=req.filters,
        kpi_slots=req.kpi_slots,
        chart_slots=req.chart_slots
    )
    return result

@app.post("/api/datasets/{dataset_id}/report/generate")
def generate_report_endpoint(
    dataset_id: str,
    req: ReportGenerateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Generate deterministic, evidence-based executive analysis story and presentation report."""
    _, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    df = pd.read_parquet(ds_paths["working_file"])

    total_unfiltered_rows = len(df)
    kpi_slots_to_use = req.kpi_slots
    chart_slots_to_use = req.chart_slots
    filter_summaries = []

    if req.scope == "filtered" and req.filters:
        from app.services.dashboard_runtime import apply_dashboard_filters, execute_dashboard_cross_filter
        runtime_res = execute_dashboard_cross_filter(df, req.filters, req.kpi_slots, req.chart_slots)
        kpi_slots_to_use = runtime_res.get("kpi_slots", req.kpi_slots)
        chart_slots_to_use = runtime_res.get("chart_slots", req.chart_slots)
        filter_summaries = runtime_res.get("filter_summaries", [])
        df, _ = apply_dashboard_filters(df, req.filters)

    report = generate_analysis_report(
        df=df,
        dashboard_title=req.dashboard_title,
        scope=req.scope,
        active_filters=req.filters,
        kpi_slots=kpi_slots_to_use,
        chart_slots=chart_slots_to_use,
        theme_name=req.theme_name,
        total_unfiltered_rows=total_unfiltered_rows,
        filter_summaries=filter_summaries
    )
    return report

@app.post("/api/datasets/{dataset_id}/editor/interpret")
def interpret_editor_prompt_endpoint(
    dataset_id: str,
    req: EditorInterpretRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Parse natural language presentation request and generate proposed layout changes with diff."""
    assert_dataset_access(dataset_id, current_user)
    result = interpret_editor_prompt(
        prompt=req.prompt,
        current_config=req.current_config,
        image_data=req.image_data
    )
    return result

@app.post("/api/projects/save")
def save_project_endpoint(
    req: ProjectSaveRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Save or update a project draft or completed dashboard inside the authenticated workspace."""
    assert_dataset_access(req.dataset_id, current_user)
    project_id = req.project_id or req.dataset_id
    try:
        res = save_project_state(
            project_id=project_id,
            name=req.name,
            dataset_id=req.dataset_id,
            stage=req.stage,
            status=req.status,
            config_substep=req.config_substep,
            theme_id=req.theme_id,
            row_count=req.row_count,
            column_count=req.column_count,
            original_filename=req.original_filename,
            project_data={
                "inspection_data": req.inspection_data,
                "dashboard_config": req.dashboard_config
            },
            workspace_id=current_user.workspace_id,
            owner_user_id=current_user.user_id,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    return res

@app.get("/api/projects/recent")
def list_recent_projects_endpoint(
    limit: int = 20,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Retrieve recent projects scoped strictly to the authenticated user's workspace."""
    projects = list_recent_projects(limit=limit, workspace_id=current_user.workspace_id)
    return {"projects": projects, "total": len(projects)}

@app.get("/api/projects/{project_id}")
def get_project_endpoint(
    project_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Retrieve full project state for resuming work."""
    assert_project_access(project_id, current_user)
    project = get_project_state(project_id, workspace_id=current_user.workspace_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project

@app.delete("/api/projects/{project_id}")
def delete_project_endpoint(
    project_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Delete a project draft owned by the authenticated user."""
    assert_project_access(project_id, current_user)
    deleted = delete_project_state(project_id, workspace_id=current_user.workspace_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"status": "success", "deleted_project_id": project_id}

# Interactive 3D Chart Explorer, Chart Story & Universal Hidden Insights Engine
from app.services.chart_explorer_service import explore_chart_comprehensive

class ChartExploreRequest(BaseModel):
    chart: Dict[str, Any]
    active_filters: List[Dict[str, Any]] = Field(default_factory=list)
    theme_colors: Optional[List[str]] = None

@app.post("/api/datasets/{dataset_id}/charts/explore")
def explore_chart_endpoint(
    dataset_id: str,
    req: ChartExploreRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Execute 3D spatial mapping, chart story generation, and universal hidden insights discovery."""
    _, ds_paths = _require_dataset_workspace_paths(dataset_id, current_user)
    df = pd.read_parquet(ds_paths["working_file"])
    try:
        result = explore_chart_comprehensive(
            df=df,
            chart=req.chart,
            active_filters=req.active_filters,
            theme_colors=req.theme_colors
        )
        return result
    except Exception as e:
        import logging
        logging.getLogger(__name__).exception("Chart exploration failed: %s", e)
        raise HTTPException(status_code=500, detail=f"Chart exploration failed: {e}")


from app.services.feedback_service import (
    save_feedback_submission,
    list_feedback_submissions,
)


class FeedbackSubmitRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    designation: str = Field(..., min_length=1, max_length=120)
    place: str = Field(..., min_length=1, max_length=120)
    field: str = Field(..., min_length=1, max_length=120)
    overall_experience: str = Field(..., min_length=1)
    ease_of_use: str = Field(..., min_length=1)
    features_tried: List[str] = Field(default_factory=list)
    ai_performed_as_expected: str = Field(..., min_length=1)
    errors_or_difficulties: Optional[str] = ""
    improvements_suggested: Optional[str] = ""
    would_use_again: str = Field(..., min_length=1)
    dashboard_title: Optional[str] = None
    dataset_id: Optional[str] = None


@app.post("/api/feedback", status_code=status.HTTP_201_CREATED)
def submit_feedback_endpoint(
    req: FeedbackSubmitRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Store user feedback submitted from the generated dashboard."""
    return save_feedback_submission(
        name=req.name,
        designation=req.designation,
        place=req.place,
        field=req.field,
        overall_experience=req.overall_experience,
        ease_of_use=req.ease_of_use,
        features_tried=req.features_tried,
        ai_performed_as_expected=req.ai_performed_as_expected,
        errors_or_difficulties=req.errors_or_difficulties,
        improvements_suggested=req.improvements_suggested,
        would_use_again=req.would_use_again,
        dashboard_title=req.dashboard_title,
        dataset_id=req.dataset_id,
        workspace_id=current_user.workspace_id,
        owner_user_id=current_user.user_id,
    )


@app.get("/api/feedback")
def list_feedback_endpoint(
    limit: int = 50,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Retrieve stored user feedback submissions for the authenticated user."""
    items = list_feedback_submissions(limit=limit, owner_user_id=current_user.user_id)
    return {"feedback": items, "total": len(items)}


def _configure_frontend_bundle(application: FastAPI, dist_dir: Path) -> None:
    """Serve the built React/Vite production bundle from FastAPI when available."""
    if not dist_dir.is_dir():
        return
    index_file = dist_dir / "index.html"
    if not index_file.is_file():
        return

    from fastapi.staticfiles import StaticFiles

    dist_root = dist_dir.resolve()
    assets_dir = dist_root / "assets"
    if assets_dir.is_dir():
        application.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @application.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend_spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")

        if full_path:
            candidate = (dist_root / full_path).resolve()
            if candidate.is_relative_to(dist_root) and candidate.is_file():
                return FileResponse(candidate)

        return FileResponse(index_file)


_configure_frontend_bundle(app, settings.FRONTEND_DIST_PATH)


