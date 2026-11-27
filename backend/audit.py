from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import AuditLog


def _format_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log_audit(
    db: Session,
    action: str,
    resource_type: str,
    user_id: str | None = None,
    resource_id: str | None = None,
    detail: str | None = None,
) -> None:
    """Append an audit log row and commit it."""
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        detail=detail,
    )
    db.add(entry)
    db.commit()


def create_audit_router(require_admin_dep) -> APIRouter:
    """Create the read-only audit log router."""
    router = APIRouter()

    @router.get("/audit-log")
    def list_audit_log(
        user_id: str | None = Query(None),
        resource_type: str | None = Query(None),
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
        db: Session = Depends(get_db),
        _=Depends(require_admin_dep),
    ) -> dict:
        """List audit log entries (admin only)."""
        query = db.query(AuditLog)
        if user_id is not None:
            query = query.filter(AuditLog.user_id == user_id)
        if resource_type is not None:
            query = query.filter(AuditLog.resource_type == resource_type)
        total = query.with_entities(func.count(AuditLog.id)).scalar() or 0
        items = (
            query.order_by(AuditLog.timestamp.desc()).offset(offset).limit(limit).all()
        )
        return {
            "items": [
                {
                    "id": row.id,
                    "timestamp": _format_utc(row.timestamp),
                    "user_id": row.user_id,
                    "action": row.action,
                    "resource_type": row.resource_type,
                    "resource_id": row.resource_id,
                    "detail": row.detail,
                }
                for row in items
            ],
            "total": total,
        }

    return router
