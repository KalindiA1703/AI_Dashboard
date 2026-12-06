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
    role: str = "user"


def _resolve_role(email: str, stored_role: Optional[str] = None) -> str:
    """Resolve user role with configured admin emails always elevated."""
    if (email or "").strip().lower() in settings.admin_email_set:
        return "admin"
    if (stored_role or "").strip().lower() == "admin":
        return "admin"
    return "user"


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
    role = _resolve_role(norm_email)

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
            INSERT INTO users (id, email, username, full_name, password_hash, plan_tier, role, is_active, login_count, created_at, last_login_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
            """,
            (user_id, norm_email, norm_username, clean_name, pw_hash, clean_plan, role, now_str, now_str),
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
        role=role,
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

        role = _resolve_role(user_row["email"], user_row.get("role"))
        conn.execute(
            "UPDATE users SET last_login_at = ?, login_count = COALESCE(login_count, 0) + 1, role = ? WHERE id = ?",
            (now_str, role, user_row["id"]),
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
        role=role,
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
            role=_resolve_role(user_row["email"], user_row.get("role")),
        )


def update_user_profile(
    user_id: str,
    full_name: str,
    username: str,
    email: Optional[str] = None,
) -> AuthenticatedUser:
    """Update a user's display name, unique username, optional email, and workspace label."""
    clean_name = (full_name or "").strip()[:120]
    norm_username = (username or "").strip().lower()
    if not USERNAME_RE.match(norm_username):
        raise AuthError(
            "Username must be 3-32 characters using letters, numbers, '.', '_' or '-' (no spaces).",
            status.HTTP_400_BAD_REQUEST,
        )

    norm_email: Optional[str] = None
    if email is not None:
        norm_email = email.strip().lower()
        if not EMAIL_RE.match(norm_email):
            raise AuthError("Please enter a valid email address.", status.HTTP_400_BAD_REQUEST)

    storage = StorageEngine()
    with storage._get_connection() as conn:
        current_row = conn.execute(
            "SELECT email, role FROM users WHERE id = ? AND is_active = 1",
            (user_id,),
        ).fetchone()
        if not current_row:
            raise AuthError("User account not found.", status.HTTP_404_NOT_FOUND)

        dup_user = conn.execute(
            "SELECT id FROM users WHERE username = ? AND id != ?",
            (norm_username, user_id),
        ).fetchone()
        if dup_user:
            raise AuthError("This username is already taken.", status.HTTP_409_CONFLICT)

        effective_email = norm_email if norm_email is not None else current_row["email"]
        if norm_email is not None and norm_email != current_row["email"]:
            dup_email = conn.execute(
                "SELECT id FROM users WHERE email = ? AND id != ?",
                (norm_email, user_id),
            ).fetchone()
            if dup_email:
                raise AuthError("An account with this email already exists.", status.HTTP_409_CONFLICT)

        preserved_role = _resolve_role(effective_email, current_row.get("role"))
        conn.execute(
            "UPDATE users SET full_name = ?, username = ?, email = ?, role = ? WHERE id = ?",
            (clean_name, norm_username, effective_email, preserved_role, user_id),
        )

        # Keep workspace label synchronized with the updated display name / username
        display_label = clean_name or norm_username
        new_workspace_name = f"{display_label}'s Workspace"
        ws_row = conn.execute(
            "SELECT id FROM workspaces WHERE owner_user_id = ? ORDER BY created_at ASC LIMIT 1",
            (user_id,),
        ).fetchone()
        if ws_row:
            ws_id = ws_row["id"]
            conn.execute(
                "UPDATE workspaces SET name = ? WHERE id = ?",
                (new_workspace_name, ws_id),
            )
        else:
            ws_id = str(uuid.uuid4())
            now_str = datetime.now(timezone.utc).isoformat()
            conn.execute(
                "INSERT INTO workspaces (id, owner_user_id, name, created_at) VALUES (?, ?, ?, ?)",
                (ws_id, user_id, new_workspace_name, now_str),
            )

        plan_tier_row = conn.execute(
            "SELECT plan_tier FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        plan_tier = (plan_tier_row["plan_tier"] if plan_tier_row else None) or "free"

    return AuthenticatedUser(
        user_id=user_id,
        email=effective_email,
        username=norm_username,
        full_name=clean_name,
        plan_tier=plan_tier,
        workspace_id=ws_id,
        workspace_name=new_workspace_name,
        role=preserved_role,
    )


def change_user_password(
    user_id: str,
    current_password: str,
    new_password: str,
) -> None:
    """Verify current password and update the user's password hash."""
    if not current_password:
        raise AuthError("Current password is required.", status.HTTP_400_BAD_REQUEST)
    if not new_password or len(new_password) < 8:
        raise AuthError(
            "New password must be at least 8 characters long.",
            status.HTTP_400_BAD_REQUEST,
        )

    storage = StorageEngine()
    with storage._get_connection() as conn:
        row = conn.execute(
            "SELECT password_hash FROM users WHERE id = ? AND is_active = 1",
            (user_id,),
        ).fetchone()
        if not row:
            raise AuthError("User account not found.", status.HTTP_404_NOT_FOUND)
        if not verify_password(current_password, row["password_hash"]):
            raise AuthError("Current password is incorrect.", status.HTTP_400_BAD_REQUEST)

        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(new_password), user_id),
        )


def ensure_seed_admin_user() -> None:
    """Ensure configured admin emails have admin role and optionally seed admin account from env."""
    storage = StorageEngine()
    admin_emails = settings.admin_email_set
    seed_email = (settings.ADMIN_SEED_EMAIL or "").strip().lower()
    seed_username = (settings.ADMIN_SEED_USERNAME or "kalindi.admin").strip().lower()
    seed_password = settings.ADMIN_SEED_PASSWORD or ""

    if not USERNAME_RE.match(seed_username):
        seed_username = "kalindi.admin"

    with storage._get_connection() as conn:
        for email in admin_emails:
            conn.execute(
                "UPDATE users SET role = 'admin' WHERE email = ? AND role != 'admin'",
                (email,),
            )

        if seed_email and EMAIL_RE.match(seed_email):
            seed_digest = (
                hashlib.sha256(f"admin-seed-v1:{seed_email}:{seed_password}".encode("utf-8")).hexdigest()
                if len(seed_password) >= 8
                else None
            )
            existing = conn.execute(
                "SELECT id, role, seed_sync_digest FROM users WHERE email = ?",
                (seed_email,),
            ).fetchone()
            if existing:
                if seed_digest and existing.get("seed_sync_digest") != seed_digest:
                    conn.execute(
                        "UPDATE users SET password_hash = ?, role = 'admin', is_active = 1, seed_sync_digest = ? WHERE id = ?",
                        (hash_password(seed_password), seed_digest, existing["id"]),
                    )
                elif existing.get("role") != "admin":
                    conn.execute(
                        "UPDATE users SET role = 'admin' WHERE id = ?",
                        (existing["id"],),
                    )
            elif len(seed_password) >= 8:
                # Avoid username collision if another user already took seed_username
                candidate_username = seed_username
                taken = conn.execute(
                    "SELECT id FROM users WHERE username = ?",
                    (candidate_username,),
                ).fetchone()
                if taken:
                    candidate_username = f"{seed_username[:24]}.{uuid.uuid4().hex[:6]}"

                user_id = str(uuid.uuid4())
                workspace_id = str(uuid.uuid4())
                now_str = datetime.now(timezone.utc).isoformat()
                conn.execute(
                    """
                    INSERT INTO users (id, email, username, full_name, password_hash, plan_tier, role, is_active, login_count, seed_sync_digest, created_at, last_login_at)
                    VALUES (?, ?, ?, ?, ?, 'admin', 'admin', 1, 0, ?, ?, NULL)
                    """,
                    (user_id, seed_email, candidate_username, "Admin", hash_password(seed_password), seed_digest, now_str),
                )
                conn.execute(
                    """
                    INSERT INTO workspaces (id, owner_user_id, name, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (workspace_id, user_id, "Admin Workspace", now_str),
                )
                settings.workspace_dir(workspace_id).mkdir(parents=True, exist_ok=True)
