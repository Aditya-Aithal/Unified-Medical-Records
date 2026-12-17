from datetime import datetime, timedelta, timezone
import json
from typing import Literal

import bcrypt
from fastapi import APIRouter, Depends, Query, Request
import jwt
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.config import settings
from backend.db import get_db
from backend.models import (
    AccessRequest,
    DiagnosisRecord,
    Document,
    Hospital,
    LabResultRecord,
    MedicationRecord,
    Patient,
    SurgicalPlan,
    User,
)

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
        "hospital_id": user.hospital_id,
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


def _resolve_hospital_name(db: Session, hospital_id: str | None) -> str | None:
    if not hospital_id:
        return None
    hospital = db.get(Hospital, hospital_id)
    return hospital.name if hospital is not None else None


def _resolve_target_patient_id(
    request: Request,
    db: Session,
) -> tuple[str | None, str | None, str]:
    """Resolve patient_id and audit resource_id from patient, document, item, or access-request params."""
    patient_id = request.path_params.get("patient_id") or request.query_params.get("patient_id")
    if patient_id:
        return patient_id, patient_id, "Patient not found."

    document_id = request.path_params.get("document_id")
    if document_id:
        doc = db.get(Document, document_id)
        if doc is None:
            raise APIError(404, "not_found", "Document not found.")
        return doc.patient_id, document_id, "Document not found."

    item_id = request.path_params.get("item_id")
    if item_id:
        record = (
            db.get(LabResultRecord, item_id)
            or db.get(MedicationRecord, item_id)
            or db.get(DiagnosisRecord, item_id)
        )
        if record is None:
            raise APIError(404, "not_found", "Item not found.")
        return record.patient_id, item_id, "Item not found."

    plan_id = request.path_params.get("plan_id")
    if plan_id:
        plan = db.get(SurgicalPlan, plan_id)
        if plan is None:
            raise APIError(404, "not_found", "Plan not found.")
        return plan.patient_id, plan_id, "Plan not found."

    request_id = request.path_params.get("request_id")
    if request_id:
        ar = db.get(AccessRequest, request_id)
        if ar is None or ar.patient_id is None:
            raise APIError(404, "not_found", "Access request not found.")
        return ar.patient_id, ar.id, "Access request not found."

    return None, None, "Resource not found."


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _find_active_grant(
    db: Session,
    requesting_hospital_id: str | None,
    patient_id: str,
) -> AccessRequest | None:
    """Return an unexpired approved AccessRequest for this hospital/patient, expiring stale rows on read."""
    if not requesting_hospital_id:
        return None
    grants = (
        db.query(AccessRequest)
        .filter(
            AccessRequest.requesting_hospital_id == requesting_hospital_id,
            AccessRequest.patient_id == patient_id,
            AccessRequest.status == "approved",
        )
        .order_by(AccessRequest.expires_at.desc())
        .all()
    )
    now = datetime.now(timezone.utc)
    changed = False
    active: AccessRequest | None = None
    for grant in grants:
        if grant.expires_at is None or _ensure_utc(grant.expires_at) <= now:
            grant.status = "expired"
            changed = True
        elif active is None:
            active = grant
    if changed:
        db.commit()
    return active


def require_roles(
    *allowed_roles: str,
    check_patient_ownership: bool = False,
    read_only_grant_allowed: bool = False,
    resource_type: str = "patient",
):
    """Shared RBAC, patient-ownership, hospital-tenancy, and active-grant scope dependency."""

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
                resource_id=request.path_params.get("patient_id")
                or request.path_params.get("request_id"),
                detail=f"role={user.role}",
                hospital_id=user.hospital_id,
            )
            raise APIError(
                403,
                "forbidden",
                f"Role '{user.role}' cannot access this resource.",
            )

        if check_patient_ownership:
            target_patient_id, audit_res_id, not_found_msg = _resolve_target_patient_id(request, db)
            if target_patient_id is not None:
                if user.role == "patient":
                    if target_patient_id != user.patient_id:
                        log_audit(
                            db,
                            action="denied",
                            resource_type=resource_type,
                            user_id=user.id,
                            resource_id=audit_res_id,
                            hospital_id=user.hospital_id,
                        )
                        raise APIError(404, "not_found", not_found_msg)
                elif user.role in ("doctor", "hospital_admin"):
                    patient = db.get(Patient, target_patient_id)
                    if patient is None:
                        raise APIError(404, "not_found", not_found_msg)
                    if patient.hospital_id != user.hospital_id:
                        grant = (
                            _find_active_grant(db, user.hospital_id, target_patient_id)
                            if user.role == "doctor"
                            else None
                        )
                        if grant is None:
                            log_audit(
                                db,
                                action="denied",
                                resource_type=resource_type,
                                user_id=user.id,
                                resource_id=audit_res_id,
                                hospital_id=user.hospital_id,
                            )
                            raise APIError(404, "not_found", not_found_msg)
                        if not read_only_grant_allowed:
                            log_audit(
                                db,
                                action="denied",
                                resource_type=resource_type,
                                user_id=user.id,
                                resource_id=audit_res_id,
                                detail=json.dumps(
                                    {"access_request_id": grant.id, "reason": "read_only_grant"}
                                ),
                                hospital_id=user.hospital_id,
                            )
                            raise APIError(
                                403,
                                "forbidden",
                                "Cross-hospital access grant is read-only.",
                            )
                        db.info["active_access_request_id"] = grant.id

        return user

    return _dependency


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str
    password: str


class HospitalCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str


class UserCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str
    password: str
    role: Literal["admin", "hospital_admin", "doctor", "patient"]
    hospital_id: str | None = None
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
            hospital_id=user.hospital_id if user else None,
        )
        raise APIError(401, "unauthorized", "Invalid username or password.")

    token = create_access_token(user)
    log_audit(
        db,
        action="login",
        resource_type="auth",
        user_id=user.id,
        hospital_id=user.hospital_id,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": TOKEN_EXPIRE_SECONDS,
        "role": user.role,
        "user_id": user.id,
        "hospital_id": user.hospital_id,
        "hospital_name": _resolve_hospital_name(db, user.hospital_id),
        "patient_id": user.patient_id,
    }


@router.get("/auth/me")
def me(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return the authenticated user's profile."""
    return {
        "user_id": user.id,
        "username": user.username,
        "role": user.role,
        "hospital_id": user.hospital_id,
        "hospital_name": _resolve_hospital_name(db, user.hospital_id),
        "patient_id": user.patient_id,
    }


@router.post("/hospitals", status_code=201)
def create_hospital(
    payload: HospitalCreateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", resource_type="hospital")),
) -> dict:
    """Create a hospital (system admin only)."""
    clean_name = payload.name.strip()
    if not clean_name:
        raise APIError(422, "validation_error", "Hospital name cannot be empty.")

    existing = db.query(Hospital).filter(Hospital.name == clean_name).first()
    if existing is not None:
        raise APIError(409, "conflict", "Hospital name already exists.")

    hospital = Hospital(name=clean_name)
    db.add(hospital)
    db.commit()
    db.refresh(hospital)

    log_audit(
        db,
        action="create",
        resource_type="hospital",
        user_id=admin.id,
        resource_id=hospital.id,
        hospital_id=admin.hospital_id,
    )
    return {"hospital_id": hospital.id, "name": hospital.name}


@router.get("/hospitals")
def list_hospitals(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", resource_type="hospital")),
) -> dict:
    """List hospitals (system admin only)."""
    query = db.query(Hospital)
    total = query.with_entities(func.count(Hospital.id)).scalar() or 0
    items = query.order_by(Hospital.created_at.asc()).offset(offset).limit(limit).all()
    return {
        "items": [{"hospital_id": h.id, "name": h.name} for h in items],
        "total": total,
    }


@router.post("/users", status_code=201)
def create_user(
    payload: UserCreateRequest,
    db: Session = Depends(get_db),
    caller: User = Depends(require_roles("admin", "hospital_admin", resource_type="user")),
) -> dict:
    """Create a user (system admin creates any role; hospital_admin creates doctor/patient in own hospital)."""
    if caller.role == "hospital_admin":
        if payload.role not in ("doctor", "patient") or payload.hospital_id != caller.hospital_id:
            log_audit(
                db,
                action="denied",
                resource_type="user",
                user_id=caller.id,
                detail=f"role={payload.role},hospital_id={payload.hospital_id}",
                hospital_id=caller.hospital_id,
            )
            raise APIError(
                403,
                "forbidden",
                "hospital_admin may only create doctor or patient accounts inside their own hospital.",
            )

    if payload.role == "admin":
        if payload.hospital_id is not None:
            raise APIError(
                422,
                "validation_error",
                "hospital_id must be null when role is 'admin'.",
            )
    else:
        if not payload.hospital_id:
            raise APIError(
                422,
                "validation_error",
                f"hospital_id is required when role is '{payload.role}'.",
            )
        if db.get(Hospital, payload.hospital_id) is None:
            raise APIError(422, "validation_error", "Hospital not found.")

    if payload.role == "patient":
        if not payload.patient_id:
            raise APIError(
                422,
                "validation_error",
                "patient_id is required when role is 'patient'.",
            )
        patient = db.get(Patient, payload.patient_id)
        if patient is None or patient.hospital_id != payload.hospital_id:
            raise APIError(
                422,
                "validation_error",
                "Patient not found in the specified hospital.",
            )
    elif payload.patient_id is not None:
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
        hospital_id=payload.hospital_id,
        patient_id=payload.patient_id,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    log_audit(
        db,
        action="create",
        resource_type="user",
        user_id=caller.id,
        resource_id=new_user.id,
        hospital_id=caller.hospital_id,
    )
    return {
        "user_id": new_user.id,
        "username": new_user.username,
        "role": new_user.role,
        "hospital_id": new_user.hospital_id,
        "patient_id": new_user.patient_id,
    }
