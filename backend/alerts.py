from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.auth import APIError, require_roles
from backend.db import get_db
from backend.models import LabResultRecord, Patient, User

router = APIRouter()


def compute_lab_alerts(labs: list[LabResultRecord]) -> list[dict]:
    """Return out-of-range alerts for non-rejected lab results."""
    alerts: list[dict] = []
    for lab in labs:
        if lab.review_status == "rejected":
            continue
        direction: str | None = None
        if lab.ref_low is not None and lab.value < lab.ref_low:
            direction = "low"
        elif lab.ref_high is not None and lab.value > lab.ref_high:
            direction = "high"
        if direction is None:
            continue
        alerts.append(
            {
                "item_id": lab.id,
                "test_name": lab.test_name,
                "value": lab.value,
                "unit": lab.unit,
                "ref_low": lab.ref_low,
                "ref_high": lab.ref_high,
                "direction": direction,
                "collected_on": lab.collected_on.isoformat() if lab.collected_on else None,
            }
        )
    return alerts


@router.get("/patients/{patient_id}/alerts")
def get_patient_alerts(
    patient_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles(
            "admin",
            "hospital_admin",
            "doctor",
            "patient",
            check_patient_ownership=True,
            read_only_grant_allowed=True,
            resource_type="alerts",
        )
    ),
) -> dict:
    """List out-of-range lab alerts for a patient."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise APIError(404, "not_found", "Patient not found.")

    labs = (
        db.query(LabResultRecord)
        .filter(
            LabResultRecord.patient_id == patient_id,
            LabResultRecord.review_status != "rejected",
        )
        .all()
    )
    items = compute_lab_alerts(labs)
    log_audit(
        db,
        action="read",
        resource_type="alerts",
        user_id=user.id,
        resource_id=patient_id,
    )
    return {"items": items}
