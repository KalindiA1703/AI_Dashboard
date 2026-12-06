"""FastAPI authentication dependencies, cookie helpers, and tenant ownership guards."""

from typing import Any, Dict, Optional

from fastapi import Depends, HTTPException, Request, Response, status

from app.core.config import settings
from app.services.auth_service import (
    AuthenticatedUser,
    decode_access_token,
    get_user_session,
)
from app.services.storage import StorageEngine


def set_auth_cookie(response: Response, token: str) -> None:
    """Attach HttpOnly session cookie to response for seamless browser downloads/assets."""
    response.set_cookie(
        key=settings.AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        max_age=settings.JWT_EXPIRE_MINUTES * 60,
        path="/",
    )


def clear_auth_cookie(response: Response) -> None:
    """Remove session cookie on logout."""
    response.delete_cookie(
        key=settings.AUTH_COOKIE_NAME,
        path="/",
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
    )


def _extract_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(settings.AUTH_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


def get_current_user(request: Request) -> AuthenticatedUser:
    """Resolve and verify the currently authenticated user and active workspace."""
    token = _extract_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in to access your workspace.",
        )

    payload = decode_access_token(token)
    user = get_user_session(payload["sub"], payload.get("ws"))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User session is no longer valid. Please sign in again.",
        )
    return user


def require_admin(current_user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    """Ensure the authenticated user has admin privileges."""
    if getattr(current_user, "role", "user") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required.",
        )
    return current_user


def assert_dataset_access(dataset_id: str, current_user: AuthenticatedUser) -> Dict[str, Any]:
    """Ensure the requested dataset exists and belongs to the authenticated user's workspace."""
    storage = StorageEngine()
    ds_row = storage.get_dataset_record(dataset_id)
    if not ds_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")

    if ds_row.get("workspace_id") != current_user.workspace_id or (
        ds_row.get("owner_user_id") and ds_row.get("owner_user_id") != current_user.user_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this dataset.",
        )
    return ds_row


def assert_project_access(project_id: str, current_user: AuthenticatedUser) -> Dict[str, Any]:
    """Ensure the requested project exists and belongs to the authenticated user's workspace."""
    storage = StorageEngine()
    with storage._get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM projects WHERE project_id = ?",
            (project_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    if row.get("workspace_id") != current_user.workspace_id or (
        row.get("owner_user_id") and row.get("owner_user_id") != current_user.user_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this project.",
        )
    return dict(row)
