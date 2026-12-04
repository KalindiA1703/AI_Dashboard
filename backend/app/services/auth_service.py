"""Multi-user authentication, password hashing, JWT tokens, and personal workspace provisioning."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import re
from typing import Any, Dict, Optional
import uuid

import bcrypt
import jwt
from fastapi import HTTPException, status

from app.core.config import settings
from app.services.storage import StorageEngine

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")


class AuthError(Exception):
    """Domain error raised on invalid auth input or credentials."""

    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass
class AuthenticatedUser:
    user_id: str
    email: str
    username: str
    full_name: str
    plan_tier: str
    workspace_id: str
    workspace_name: str


def _password_digest(password: str) -> bytes:
    """Pre-hash UTF-8 password with SHA-256 hex digest so bcrypt supports arbitrary lengths."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest().encode("ascii")


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    hashed = bcrypt.hashpw(_password_digest(password), bcrypt.gensalt(rounds=12))
    return hashed.decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(_password_digest(password), password_hash.encode("ascii"))
    except Exception:
        return False


def create_access_token(user_id: str, workspace_id: str) -> str:
    """Issue a signed JWT carrying user_id and workspace_id."""
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": user_id,
        "ws": workspace_id,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    """Decode and validate a JWT access token."""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        if not payload.get("sub"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token.",
            )
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials.",
        )


def register_user(
    email: str,
    username: str,
    password: str,
    full_name: str = "",
    plan_tier: str = "free",
) -> AuthenticatedUser:
    """Register a new user and provision their isolated personal workspace."""
    norm_email = (email or "").strip().lower()
    norm_username = (username or "").strip().lower()
    clean_name = (full_name or "").strip()

    if not EMAIL_RE.match(norm_email):
        raise AuthError("Please enter a valid email address.", status.HTTP_400_BAD_REQUEST)
    if not USERNAME_RE.match(norm_username):
        raise AuthError(
            "Username must be 3-32 characters using letters, numbers, '.', '_' or '-'.",
            status.HTTP_400_BAD_REQUEST,
        )
    if not password or len(password) < 8:
        raise AuthError(
            "Password must be at least 8 characters long.",
            status.HTTP_400_BAD_REQUEST,
        )

    user_id = str(uuid.uuid4())
    workspace_id = str(uuid.uuid4())
    now_str = datetime.now(timezone.utc).isoformat()
    display_label = clean_name or norm_username
    workspace_name = f"{display_label}'s Workspace"
    pw_hash = hash_password(password)
    clean_plan = (plan_tier or "free").strip()[:64] or "free"

    storage = StorageEngine()
    with storage._get_connection() as conn:
        existing_email = conn.execute(
            "SELECT id FROM users WHERE email = ?", (norm_email,)
        ).fetchone()
        if existing_email:
            raise AuthError(
                "An account with this email already exists.",
                status.HTTP_409_CONFLICT,
            )

        existing_username = conn.execute(
            "SELECT id FROM users WHERE username = ?", (norm_username,)
        ).fetchone()
        if existing_username:
            raise AuthError(
                "This username is already taken.",
                status.HTTP_409_CONFLICT,
            )

        conn.execute(
            """
            INSERT INTO users (id, email, username, full_name, password_hash, plan_tier, is_active, created_at, last_login_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (user_id, norm_email, norm_username, clean_name, pw_hash, clean_plan, now_str, now_str),
        )
        conn.execute(
            """
            INSERT INTO workspaces (id, owner_user_id, name, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (workspace_id, user_id, workspace_name, now_str),
        )

    settings.workspace_dir(workspace_id).mkdir(parents=True, exist_ok=True)

    return AuthenticatedUser(
        user_id=user_id,
        email=norm_email,
        username=norm_username,
        full_name=clean_name,
        plan_tier=clean_plan,
        workspace_id=workspace_id,
        workspace_name=workspace_name,
    )


def authenticate_user(identifier: str, password: str) -> AuthenticatedUser:
    """Authenticate an existing user by email or username plus password."""
    clean_id = (identifier or "").strip().lower()
    if not clean_id or not password:
        raise AuthError(
            "Email/username and password are required.",
            status.HTTP_400_BAD_REQUEST,
        )

    storage = StorageEngine()
    with storage._get_connection() as conn:
        user_row = conn.execute(
            "SELECT * FROM users WHERE email = ? OR username = ?",
            (clean_id, clean_id),
        ).fetchone()

        if not user_row or not verify_password(password, user_row["password_hash"]):
            raise AuthError(
                "Invalid email/username or password.",
                status.HTTP_401_UNAUTHORIZED,
            )

        if not user_row["is_active"]:
            raise AuthError(
                "This account has been deactivated.",
                status.HTTP_403_FORBIDDEN,
            )

        ws_row = conn.execute(
            "SELECT id, name FROM workspaces WHERE owner_user_id = ? ORDER BY created_at ASC LIMIT 1",
            (user_row["id"],),
        ).fetchone()

        now_str = datetime.now(timezone.utc).isoformat()
        if not ws_row:
            ws_id = str(uuid.uuid4())
            ws_name = f"{user_row['full_name'] or user_row['username']}'s Workspace"
            conn.execute(
                "INSERT INTO workspaces (id, owner_user_id, name, created_at) VALUES (?, ?, ?, ?)",
                (ws_id, user_row["id"], ws_name, now_str),
            )
        else:
            ws_id = ws_row["id"]
            ws_name = ws_row["name"]

        conn.execute(
            "UPDATE users SET last_login_at = ? WHERE id = ?",
            (now_str, user_row["id"]),
        )

    settings.workspace_dir(ws_id).mkdir(parents=True, exist_ok=True)

    return AuthenticatedUser(
        user_id=user_row["id"],
        email=user_row["email"],
        username=user_row["username"],
        full_name=user_row["full_name"] or "",
        plan_tier=user_row["plan_tier"] or "free",
        workspace_id=ws_id,
        workspace_name=ws_name,
    )


def get_user_session(user_id: str, workspace_id: Optional[str] = None) -> Optional[AuthenticatedUser]:
    """Load an active user and their workspace by ID."""
    storage = StorageEngine()
    with storage._get_connection() as conn:
        user_row = conn.execute(
            "SELECT * FROM users WHERE id = ? AND is_active = 1",
            (user_id,),
        ).fetchone()
        if not user_row:
            return None

        if workspace_id:
            ws_row = conn.execute(
                "SELECT id, name FROM workspaces WHERE id = ? AND owner_user_id = ?",
                (workspace_id, user_id),
            ).fetchone()
        else:
            ws_row = None

        if not ws_row:
            ws_row = conn.execute(
                "SELECT id, name FROM workspaces WHERE owner_user_id = ? ORDER BY created_at ASC LIMIT 1",
                (user_id,),
            ).fetchone()

        if not ws_row:
            return None

        return AuthenticatedUser(
            user_id=user_row["id"],
            email=user_row["email"],
            username=user_row["username"],
            full_name=user_row["full_name"] or "",
            plan_tier=user_row["plan_tier"] or "free",
            workspace_id=ws_row["id"],
            workspace_name=ws_row["name"],
        )
