from datetime import datetime, timezone
import json
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import AuditLog, User


def _format_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def audit_row_to_dict(row: AuditLog) -> dict:
    """Serialize an AuditLog ORM row to API shape."""
    return {
        "id": row.id,
        "timestamp": _format_utc(row.timestamp),
        "user_id": row.user_id,
        "hospital_id": row.hospital_id,
        "action": row.action,
        "resource_type": row.resource_type,
        "resource_id": row.resource_id,
        "detail": row.detail,
    }


def log_audit(
    db: Session,
    action: str,
    resource_type: str,
    user_id: str | None = None,
    resource_id: str | None = None,
    detail: str | None = None,
    hospital_id: str | None = None,
) -> None:
    """Append an audit log row and commit it."""
    resolved_hospital_id = hospital_id
    if resolved_hospital_id is None and user_id is not None:
        actor = db.get(User, user_id)
        if actor is not None:
            resolved_hospital_id = actor.hospital_id

    resolved_detail = detail
    active_grant_id = db.info.get("active_access_request_id")
    if resolved_detail is None and action == "read" and active_grant_id:
        resolved_detail = json.dumps({"access_request_id": active_grant_id})

    entry = AuditLog(
        user_id=user_id,
        hospital_id=resolved_hospital_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        detail=resolved_detail,
    )
    db.add(entry)
    db.commit()


def create_audit_router(require_audit_dep) -> APIRouter:
    """Create the read-only audit log router."""
    router = APIRouter()

    @router.get("/audit-log")
    def list_audit_log(
        user_id: str | None = Query(None),
        resource_type: str | None = Query(None),
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
        db: Session = Depends(get_db),
        caller: User = Depends(require_audit_dep),
    ) -> dict:
        """List audit log entries (all for admin; own hospital actors for hospital_admin)."""
        query = db.query(AuditLog)
        if caller.role == "hospital_admin":
            actor_ids = db.query(User.id).filter(User.hospital_id == caller.hospital_id)
            query = query.filter(AuditLog.user_id.in_(actor_ids))
        if user_id is not None:
            query = query.filter(AuditLog.user_id == user_id)
        if resource_type is not None:
            query = query.filter(AuditLog.resource_type == resource_type)
        total = query.with_entities(func.count(AuditLog.id)).scalar() or 0
        items = (
            query.order_by(AuditLog.timestamp.desc()).offset(offset).limit(limit).all()
        )
        return {
            "items": [audit_row_to_dict(row) for row in items],
            "total": total,
        }

    return router
