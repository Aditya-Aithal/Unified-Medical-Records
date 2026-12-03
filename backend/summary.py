from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.auth import APIError, require_roles
from backend.config import settings
from backend.db import get_db
from backend.llm_client import generate_json
from backend.models import (
    DiagnosisRecord,
    LabResultRecord,
    MedicationRecord,
    Patient,
    Summary,
    User,
)

DISCLAIMER = "AI-generated from stored records. Verify before clinical use."

router = APIRouter()


class SummarySentence(BaseModel):
    text: str
    cites: list[str]


class LLMSummaryResponse(BaseModel):
    sentences: list[SummarySentence]


def _format_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _summary_to_dict(summary: Summary) -> dict:
    return {
        "summary_id": summary.id,
        "patient_id": summary.patient_id,
        "generated_at": _format_utc(summary.generated_at),
        "model": summary.model,
        "disclaimer": DISCLAIMER,
        "sentences": summary.sentences,
    }


def _build_prompt(
    labs: list[LabResultRecord],
    meds: list[MedicationRecord],
    diags: list[DiagnosisRecord],
) -> tuple[str, set[str]]:
    lines: list[str] = []
    valid_ids: set[str] = set()

    for lab in labs:
        valid_ids.add(lab.id)
        lines.append(
            f"- item_id={lab.id} | type=lab | test={lab.test_name} | value={lab.value} {lab.unit} "
            f"| ref_low={lab.ref_low} | ref_high={lab.ref_high} | date={lab.collected_on}"
        )
    for med in meds:
        valid_ids.add(med.id)
        lines.append(
            f"- item_id={med.id} | type=medication | name={med.name} | dose={med.dose} "
            f"| frequency={med.frequency} | duration={med.duration} | date={med.prescribed_on}"
        )
    for diag in diags:
        valid_ids.add(diag.id)
        lines.append(
            f"- item_id={diag.id} | type=diagnosis | text={diag.text} "
            f"| icd10={diag.icd10_code} | date={diag.recorded_on}"
        )

    prompt = (
        "Write a short factual summary of the following patient records. "
        "Only state what the items support. Do not include diagnoses, advice, or predictions "
        "not explicitly present in the items. "
        'Return JSON matching {"sentences": [{"text": "...", "cites": ["<item_id>"]}]}.\n\n'
        "Items:\n" + "\n".join(lines)
    )
    return prompt, valid_ids


@router.post("/patients/{patient_id}/summary")
def create_summary(
    patient_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles(
            "admin",
            "hospital_admin",
            "doctor",
            check_patient_ownership=True,
            resource_type="summary",
        )
    ),
) -> dict:
    """Generate and store a cited summary from non-rejected structured items."""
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
    meds = (
        db.query(MedicationRecord)
        .filter(
            MedicationRecord.patient_id == patient_id,
            MedicationRecord.review_status != "rejected",
        )
        .all()
    )
    diags = (
        db.query(DiagnosisRecord)
        .filter(
            DiagnosisRecord.patient_id == patient_id,
            DiagnosisRecord.review_status != "rejected",
        )
        .all()
    )

    if not labs and not meds and not diags:
        raise APIError(
            422,
            "validation_error",
            "Patient has no non-rejected items to summarise.",
        )

    prompt, valid_ids = _build_prompt(labs, meds, diags)

    parsed: LLMSummaryResponse | None = None
    for _ in range(2):
        try:
            raw = generate_json(prompt, temperature=0.1)
            parsed = LLMSummaryResponse.model_validate_json(raw)
            break
        except Exception:
            parsed = None

    if parsed is None:
        raise APIError(500, "internal_error", "Failed to generate valid summary.")

    filtered_sentences = [
        {"text": s.text, "cites": s.cites}
        for s in parsed.sentences
        if s.cites and all(c in valid_ids for c in s.cites)
    ]

    summary = Summary(
        patient_id=patient_id,
        model=settings.LLM_MODEL or "unknown",
        sentences=filtered_sentences,
    )
    db.add(summary)
    db.commit()
    db.refresh(summary)

    log_audit(
        db,
        action="create",
        resource_type="summary",
        user_id=user.id,
        resource_id=summary.id,
    )
    return _summary_to_dict(summary)


@router.get("/patients/{patient_id}/summary")
def get_latest_summary(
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
            resource_type="summary",
        )
    ),
) -> dict:
    """Return the latest stored summary for a patient."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise APIError(404, "not_found", "Patient not found.")

    summary = (
        db.query(Summary)
        .filter(Summary.patient_id == patient_id)
        .order_by(Summary.generated_at.desc())
        .first()
    )
    if summary is None:
        raise APIError(404, "not_found", "Summary not found.")

    log_audit(
        db,
        action="read",
        resource_type="summary",
        user_id=user.id,
        resource_id=summary.id,
    )
    return _summary_to_dict(summary)
