from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
from typing import Literal
import uuid

import fitz
from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field
from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.auth import APIError, _ensure_utc, require_roles
from backend.config import settings
from backend.crypto import decrypt_bytes, encrypt_bytes
from backend.db import get_db
from backend.llm_client import generate_json
from backend.models import AccessRequest, Hospital, Patient, User
from pipeline.extract import extract
from schemas import ExtractionError

MAX_PROOF_BYTES = 20 * 1024 * 1024
ALLOWED_PROOF_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}

router = APIRouter()


def _format_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _norm_text(text: str) -> str:
    return " ".join(text.strip().lower().split())


def _dob_candidates(dob: date) -> list[str]:
    return [
        dob.isoformat(),
        dob.strftime("%d/%m/%Y"),
        dob.strftime("%d-%m-%Y"),
        dob.strftime("%m/%d/%Y"),
        dob.strftime("%Y/%m/%d"),
        dob.strftime("%d %b %Y").lstrip("0").lower(),
        dob.strftime("%b %d, %Y").replace(" 0", " ").lower(),
    ]


def _plain_notes(name_match: bool, dob_match: bool, id_match: bool | None, score: float) -> str:
    matched: list[str] = []
    mismatched: list[str] = []
    (matched if name_match else mismatched).append("patient name")
    (matched if dob_match else mismatched).append("date of birth")
    if id_match is True:
        matched.append("external ID")
    elif id_match is False:
        mismatched.append("external ID")

    if not mismatched:
        return f"Document comparison matched {', '.join(matched)} (score {score:.2f}). Advisory signal only."
    if not matched:
        return f"Document comparison did not match {', '.join(mismatched)} (score {score:.2f}). Advisory signal only."
    return (
        f"Document comparison matched {', '.join(matched)} but did not match {', '.join(mismatched)} "
        f"(score {score:.2f}). Advisory signal only."
    )


def _llm_advisory_notes(
    name_match: bool,
    dob_match: bool,
    id_match: bool | None,
    score: float,
) -> str:
    """Optionally summarise field comparison results (no raw text or PHI) via backend/llm_client."""
    comparison_payload = {
        "name_match": name_match,
        "dob_match": dob_match,
        "id_match": id_match,
        "score": score,
    }
    prompt = (
        "Write one or two neutral advisory sentences explaining these document comparison booleans "
        "for a hospital approver reviewing a cross-hospital access request. Do not use the words "
        "'verified' or 'authentic'. Return JSON {\"notes\": \"...\"}.\n"
        f"Comparisons: {json.dumps(comparison_payload)}"
    )
    try:
        raw = generate_json(prompt, temperature=0.1)
        parsed = json.loads(raw)
        notes = parsed.get("notes") if isinstance(parsed, dict) else None
        if isinstance(notes, str) and notes.strip():
            cleaned = notes.strip()
            for forbidden in ("verified", "Verified", "authentic", "Authentic"):
                cleaned = cleaned.replace(forbidden, "matched")
            return cleaned[:400]
    except Exception:
        pass
    return _plain_notes(name_match, dob_match, id_match, score)


def _run_ai_check(encrypted_bytes: bytes, ext: str, patient: Patient) -> dict:
    """Decrypt proof bytes to a temporary file, extract text, compare patient fields, and clean up."""
    fd, tmp_path = tempfile.mkstemp(prefix="ar_proof_", suffix=ext)
    try:
        plaintext = decrypt_bytes(encrypted_bytes)
        with os.fdopen(fd, "wb") as handle:
            handle.write(plaintext)
        result = extract(tmp_path)
    except ExtractionError:
        return {
            "name_match": False,
            "dob_match": False,
            "id_match": None,
            "score": 0.0,
            "notes": "The proof document could not be read.",
        }
    except Exception:
        return {
            "name_match": False,
            "dob_match": False,
            "id_match": None,
            "score": 0.0,
            "notes": "The proof document could not be read.",
        }
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)

    norm_raw = _norm_text(result.raw_text or "")
    lines = [_norm_text(line) for line in (result.raw_text or "").splitlines() if line.strip()]

    target_name = _norm_text(patient.full_name)
    if norm_raw and target_name:
        line_best = max((fuzz.partial_ratio(target_name, ln) for ln in lines), default=0.0)
        name_sim = max(fuzz.partial_ratio(target_name, norm_raw), line_best)
    else:
        name_sim = 0.0
    name_match = name_sim >= 85.0

    dob_sim = 0.0
    if norm_raw:
        dob_sim = max(
            (fuzz.partial_ratio(fmt, norm_raw) for fmt in _dob_candidates(patient.date_of_birth)),
            default=0.0,
        )
    dob_match = dob_sim >= 95.0

    id_match: bool | None = None
    id_sim: float | None = None
    if patient.external_id and patient.external_id.strip():
        target_id = patient.external_id.strip().lower()
        id_sim = fuzz.partial_ratio(target_id, norm_raw) if norm_raw else 0.0
        id_match = id_sim >= 90.0

    components = [
        1.0 if name_match else (name_sim / 100.0) * 0.5,
        1.0 if dob_match else 0.0,
    ]
    if id_match is not None and id_sim is not None:
        components.append(1.0 if id_match else (id_sim / 100.0) * 0.5)

    score = round(min(1.0, max(0.0, sum(components) / len(components))), 2)
    notes = _llm_advisory_notes(name_match, dob_match, id_match, score)
    return {
        "name_match": name_match,
        "dob_match": dob_match,
        "id_match": id_match,
        "score": score,
        "notes": notes,
    }


def _expire_stale_requests(db: Session, rows: list[AccessRequest]) -> None:
    now = datetime.now(timezone.utc)
    dirty = False
    for row in rows:
        if row.status == "approved" and row.expires_at is not None:
            if _ensure_utc(row.expires_at) <= now:
                row.status = "expired"
                dirty = True
    if dirty:
        db.commit()


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "deny"]
    duration_hours: int = Field(default=24, ge=1, le=168)


@router.post("/access-requests", status_code=202)
async def create_access_request(
    full_name: str = Form(...),
    date_of_birth: date = Form(...),
    external_id: str | None = Form(None),
    reason: str = Form(...),
    file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    caller: User = Depends(require_roles("doctor", resource_type="access_request")),
) -> dict:
    """Create a cross-hospital access request; always returns 202 pending to prevent probing."""
    clean_name = full_name.strip()
    clean_reason = reason.strip()
    if not clean_name or not clean_reason:
        raise APIError(422, "validation_error", "full_name and reason are required.")

    norm_query_name = _norm_text(clean_name)
    candidates = (
        db.query(Patient)
        .filter(
            Patient.hospital_id != caller.hospital_id,
            Patient.date_of_birth == date_of_birth,
        )
        .all()
    )
    matches = [p for p in candidates if _norm_text(p.full_name) == norm_query_name]
    matched_patient = matches[0] if len(matches) == 1 else None

    req_id = str(uuid.uuid4())
    proof_path: str | None = None
    ai_check: dict | None = None

    if file is not None and file.filename:
        ext = Path(file.filename).suffix.lower()
        if ext not in ALLOWED_PROOF_EXTENSIONS:
            raise APIError(
                415,
                "unsupported_media_type",
                "Proof file must be PDF, PNG, JPG, or JPEG.",
            )
        raw_bytes = await file.read()
        if len(raw_bytes) > MAX_PROOF_BYTES:
            raise APIError(413, "file_too_large", "Proof file exceeds 20 MB limit.")

        settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        enc_path = settings.UPLOAD_DIR / f"access_{req_id}{ext}.enc"
        encrypted_bytes = encrypt_bytes(raw_bytes)
        enc_path.write_bytes(encrypted_bytes)
        proof_path = str(enc_path)

        if matched_patient is not None:
            ai_check = _run_ai_check(encrypted_bytes, ext, matched_patient)

    ar = AccessRequest(
        id=req_id,
        requesting_hospital_id=caller.hospital_id,  # type: ignore[arg-type]
        requested_by=caller.id,
        patient_id=matched_patient.id if matched_patient else None,
        full_name=clean_name,
        date_of_birth=date_of_birth,
        external_id=external_id.strip() if external_id and external_id.strip() else None,
        reason=clean_reason,
        proof_path=proof_path,
        ai_check=ai_check,
        status="pending",
    )
    db.add(ar)
    db.commit()

    log_audit(
        db,
        action="create",
        resource_type="access_request",
        user_id=caller.id,
        resource_id=ar.id,
        hospital_id=caller.hospital_id,
    )
    return {"request_id": ar.id, "status": "pending"}


@router.get("/access-requests/incoming")
def list_incoming_access_requests(
    db: Session = Depends(get_db),
    caller: User = Depends(
        require_roles("patient", "hospital_admin", "admin", resource_type="access_request")
    ),
) -> dict:
    """List matched incoming access requests for patient, hospital_admin, or system admin."""
    query = db.query(AccessRequest).filter(AccessRequest.patient_id.isnot(None))
    if caller.role == "patient":
        query = query.filter(AccessRequest.patient_id == caller.patient_id)
    elif caller.role == "hospital_admin":
        query = query.join(Patient, AccessRequest.patient_id == Patient.id).filter(
            Patient.hospital_id == caller.hospital_id
        )

    rows = query.order_by(AccessRequest.created_at.desc()).all()
    _expire_stale_requests(db, rows)

    items: list[dict] = []
    for row in rows:
        req_hosp = db.get(Hospital, row.requesting_hospital_id)
        req_user = db.get(User, row.requested_by)
        patient = db.get(Patient, row.patient_id) if row.patient_id else None
        items.append(
            {
                "request_id": row.id,
                "requesting_hospital": req_hosp.name if req_hosp else row.requesting_hospital_id,
                "requested_by": req_user.username if req_user else row.requested_by,
                "reason": row.reason,
                "created_at": _format_utc(row.created_at),
                "status": row.status,
                "ai_check": row.ai_check,
                "expires_at": _format_utc(row.expires_at),
                "has_proof": bool(row.proof_path),
                "patient_id": row.patient_id,
                "patient_name": patient.full_name if patient else None,
            }
        )
    return {"items": items, "total": len(items)}


@router.get("/access-requests/mine")
def list_outgoing_access_requests(
    db: Session = Depends(get_db),
    caller: User = Depends(
        require_roles("doctor", "hospital_admin", resource_type="access_request")
    ),
) -> dict:
    """List outgoing access requests for caller's hospital (no matched patient data until approved)."""
    rows = (
        db.query(AccessRequest)
        .filter(AccessRequest.requesting_hospital_id == caller.hospital_id)
        .order_by(AccessRequest.created_at.desc())
        .all()
    )
    _expire_stale_requests(db, rows)

    items = [
        {
            "request_id": row.id,
            "full_name": row.full_name,
            "date_of_birth": row.date_of_birth.isoformat(),
            "reason": row.reason,
            "status": row.status,
            "expires_at": _format_utc(row.expires_at),
            "created_at": _format_utc(row.created_at),
            "patient_id": row.patient_id if row.status == "approved" else None,
        }
        for row in rows
    ]
    return {"items": items, "total": len(items)}


@router.post("/access-requests/{request_id}/decision")
def decide_access_request(
    request_id: str,
    payload: DecisionRequest,
    db: Session = Depends(get_db),
    caller: User = Depends(
        require_roles(
            "patient",
            "hospital_admin",
            check_patient_ownership=True,
            resource_type="access_request",
        )
    ),
) -> dict:
    """Approve or deny a matched pending access request."""
    ar = db.get(AccessRequest, request_id)
    if ar is None or ar.patient_id is None:
        raise APIError(404, "not_found", "Access request not found.")

    _expire_stale_requests(db, [ar])
    if ar.status != "pending":
        raise APIError(409, "conflict", f"Access request is already '{ar.status}'.")

    now = datetime.now(timezone.utc)
    old_status = ar.status
    if payload.action == "approve":
        ar.status = "approved"
        ar.expires_at = now + timedelta(hours=payload.duration_hours)
    else:
        ar.status = "denied"
        ar.expires_at = None

    ar.decided_by = caller.id
    ar.decided_at = now
    db.commit()
    db.refresh(ar)

    log_audit(
        db,
        action="update",
        resource_type="access_request",
        user_id=caller.id,
        resource_id=ar.id,
        detail=json.dumps({"status": {"old": old_status, "new": ar.status}}),
        hospital_id=caller.hospital_id,
    )
    return {
        "request_id": ar.id,
        "status": ar.status,
        "expires_at": _format_utc(ar.expires_at),
        "decided_at": _format_utc(ar.decided_at),
    }


@router.get("/access-requests/{request_id}/proof")
def get_access_request_proof(
    request_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(
        require_roles(
            "admin",
            "hospital_admin",
            "patient",
            check_patient_ownership=True,
            resource_type="access_request",
        )
    ),
) -> Response:
    """Decrypt proof document in memory and return PNG (or page 1 for PDF)."""
    ar = db.get(AccessRequest, request_id)
    if ar is None or ar.patient_id is None or not ar.proof_path:
        raise APIError(404, "not_found", "Proof document not found.")

    path = Path(ar.proof_path)
    if not path.is_file():
        raise APIError(404, "not_found", "Proof document not found.")

    plaintext = decrypt_bytes(path.read_bytes())
    inner_name = path.name[:-4] if path.name.endswith(".enc") else path.name
    ext = Path(inner_name).suffix.lower()

    if ext == ".pdf":
        with fitz.open(stream=plaintext, filetype="pdf") as pdf_doc:
            if len(pdf_doc) < 1:
                raise APIError(404, "not_found", "Proof PDF has no pages.")
            png_bytes = pdf_doc[0].get_pixmap(dpi=150).tobytes("png")
        return Response(content=png_bytes, media_type="image/png")

    if ext == ".png":
        return Response(content=plaintext, media_type="image/png")

    with Image.open(BytesIO(plaintext)) as img:
        buf = BytesIO()
        img.save(buf, format="PNG")
        return Response(content=buf.getvalue(), media_type="image/png")
