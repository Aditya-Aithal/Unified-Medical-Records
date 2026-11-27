from datetime import datetime, timedelta, timezone
from typing import Literal

import bcrypt
from fastapi import APIRouter, Depends, Request
import jwt
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.config import settings
from backend.db import get_db
from backend.models import User

TOKEN_EXPIRE_SECONDS = 3600
JWT_ALGORITHM = "HS256"


class APIError(Exception):
    """Structured API error matching API_CONTRACT.md."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        extra: dict | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.extra = extra or {}
        super().__init__(message)


def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def create_access_token(user: User) -> str:
    """Create a signed JWT with 1-hour expiry."""
    if not settings.JWT_SECRET:
        raise RuntimeError("JWT_SECRET is not configured")
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "role": user.role,
        "patient_id": user.patient_id,
        "exp": now + timedelta(seconds=TOKEN_EXPIRE_SECONDS),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=JWT_ALGORITHM)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Decode Bearer JWT and re-verify user and role against the database."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise APIError(401, "unauthorized", "Missing or invalid authorization header.")

    token = auth_header[len("Bearer ") :].strip()
    if not token:
        raise APIError(401, "unauthorized", "Missing token.")

    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise APIError(401, "unauthorized", "Token expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise APIError(401, "unauthorized", "Invalid token.") from exc

    user_id = payload.get("sub")
    if not user_id:
        raise APIError(401, "unauthorized", "Invalid token payload.")

    user = db.get(User, user_id)
    if user is None:
        raise APIError(401, "unauthorized", "User not found.")
    return user


def require_roles(
    *allowed_roles: str,
    check_patient_ownership: bool = False,
    resource_type: str = "patient",
):
    """Reusable RBAC + patient-ownership dependency."""

    def _dependency(
        request: Request,
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if user.role not in allowed_roles:
            log_audit(
                db,
                action="denied",
                resource_type=resource_type,
                user_id=user.id,
                resource_id=request.path_params.get("patient_id"),
                detail=f"role={user.role}",
            )
            raise APIError(
                403,
                "forbidden",
                f"Role '{user.role}' cannot access this resource.",
            )

        if check_patient_ownership and user.role == "patient":
            target_patient_id = request.path_params.get("patient_id")
            if target_patient_id and target_patient_id != user.patient_id:
                log_audit(
                    db,
                    action="denied",
                    resource_type="patient",
                    user_id=user.id,
                    resource_id=target_patient_id,
                )
                raise APIError(404, "not_found", "Patient not found.")

        return user

    return _dependency


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str
    password: str


class UserCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str
    password: str
    role: Literal["admin", "doctor", "patient"]
    patient_id: str | None = None


router = APIRouter()


@router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> dict:
    """Authenticate a user and return a JWT."""
    user = db.query(User).filter(User.username == payload.username).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        log_audit(
            db,
            action="login_failed",
            resource_type="auth",
            user_id=user.id if user else None,
            detail=payload.username,
        )
        raise APIError(401, "unauthorized", "Invalid username or password.")

    token = create_access_token(user)
    log_audit(db, action="login", resource_type="auth", user_id=user.id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": TOKEN_EXPIRE_SECONDS,
        "role": user.role,
        "user_id": user.id,
        "patient_id": user.patient_id,
    }


@router.get("/auth/me")
def me(user: User = Depends(get_current_user)) -> dict:
    """Return the authenticated user's profile."""
    return {
        "user_id": user.id,
        "username": user.username,
        "role": user.role,
        "patient_id": user.patient_id,
    }


@router.post("/users", status_code=201)
def create_user(
    payload: UserCreateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", resource_type="user")),
) -> dict:
    """Create a new user (admin only)."""
    if payload.role == "patient" and not payload.patient_id:
        raise APIError(
            422,
            "validation_error",
            "patient_id is required when role is 'patient'.",
        )
    if payload.role != "patient" and payload.patient_id is not None:
        raise APIError(
            422,
            "validation_error",
            "patient_id must be null unless role is 'patient'.",
        )

    existing = db.query(User).filter(User.username == payload.username).first()
    if existing is not None:
        raise APIError(409, "conflict", "Username already exists.")

    new_user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=payload.role,
        patient_id=payload.patient_id,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    log_audit(
        db,
        action="create",
        resource_type="user",
        user_id=admin.id,
        resource_id=new_user.id,
    )
    return {
        "user_id": new_user.id,
        "username": new_user.username,
        "role": new_user.role,
        "patient_id": new_user.patient_id,
    }
