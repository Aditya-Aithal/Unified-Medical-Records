from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
from typing import Literal
import uuid

import fitz
from PIL import Image
from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.access_requests import router as access_requests_router
from backend.alerts import router as alerts_router
from backend.audit import _format_utc, audit_row_to_dict, create_audit_router, log_audit
from backend.auth import APIError, require_roles, router as auth_router
from backend.plans import router as plans_router
from backend.record_chat import router as record_chat_router
from backend.summary import router as summary_router
from backend.config import settings
from backend.crypto import decrypt_bytes, encrypt_bytes
from backend.db import SessionLocal, get_db, init_db
from backend.models import (
    AuditLog,
    DiagnosisRecord,
    Document,
    Hospital,
    LabResultRecord,
    MedicationRecord,
    Patient,
    User,
)
from pipeline.extract import extract
from schemas import Diagnosis, ExtractionError, LabResult, Medication

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}

STATUS_TO_CODE = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    409: "conflict",
    413: "file_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    500: "internal_error",
}


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="Unified Medical Records API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(auth_router)
app.include_router(access_requests_router)
app.include_router(alerts_router)
app.include_router(summary_router)
app.include_router(plans_router)
app.include_router(record_chat_router)
app.include_router(
    create_audit_router(require_roles("admin", "hospital_admin", resource_type="audit_log"))
)


@app.exception_handler(APIError)
async def api_error_handler(_: Request, exc: APIError) -> JSONResponse:
    body: dict = {"error": {"code": exc.code, "message": exc.message}}
    body.update(exc.extra)
    return JSONResponse(status_code=exc.status_code, content=body)


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    code = STATUS_TO_CODE.get(exc.status_code, "bad_request")
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": code, "message": str(exc.detail)}},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "validation_error", "message": str(exc.errors())}},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "internal_error", "message": "Internal server error."}},
    )


class PatientCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str
    date_of_birth: date
    sex: Literal["female", "male", "other", "unknown"]
    external_id: str | None = None
    hospital_id: str | None = None


def _patient_to_dict(patient: Patient) -> dict:
    return {
        "patient_id": patient.id,
        "hospital_id": patient.hospital_id,
        "full_name": patient.full_name,
        "date_of_birth": patient.date_of_birth.isoformat(),
        "sex": patient.sex,
        "external_id": patient.external_id,
    }


def _format_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _document_to_dict(doc: Document) -> dict:
    return {
        "document_id": doc.id,
        "patient_id": doc.patient_id,
        "filename": doc.filename,
        "status": doc.status,
        "doc_type": doc.doc_type,
        "page_count": doc.page_count,
        "error": doc.error,
        "uploaded_at": _format_utc(doc.uploaded_at),
    }


def process_document(document_id: str, session_factory=None) -> None:
    """Decrypt a stored document to a temp file, run extract(), and persist items."""
    db = (session_factory or SessionLocal)()
    temp_path: str | None = None
    try:
        doc = db.get(Document, document_id)
        if doc is None:
            return

        encrypted_bytes = Path(doc.stored_path).read_bytes()
        plaintext_bytes = decrypt_bytes(encrypted_bytes)

        suffix = Path(doc.filename).suffix.lower() or ".pdf"
        stem = Path(doc.filename).stem or "doc"
        fd, temp_path = tempfile.mkstemp(prefix=f"{stem}_", suffix=suffix)
        with os.fdopen(fd, "wb") as tmp_file:
            tmp_file.write(plaintext_bytes)

        result = extract(temp_path)

        pages = (
            [item.source_page for item in result.labs]
            + [item.source_page for item in result.medications]
            + [item.source_page for item in result.diagnoses]
        )
        page_count = max(pages) if pages else 1

        for lab in result.labs:
            db.add(
                LabResultRecord(
                    patient_id=doc.patient_id,
                    document_id=doc.id,
                    test_name=lab.test_name,
                    loinc_code=lab.loinc_code,
                    value=lab.value,
                    unit=lab.unit,
                    ref_low=lab.ref_low,
                    ref_high=lab.ref_high,
                    collected_on=lab.collected_on,
                    confidence=lab.confidence,
                    source_page=lab.source_page,
                    bbox=lab.bbox,
                    review_status="unreviewed",
                )
            )

        for med in result.medications:
            db.add(
                MedicationRecord(
                    patient_id=doc.patient_id,
                    document_id=doc.id,
                    name=med.name,
                    dose=med.dose,
                    frequency=med.frequency,
                    duration=med.duration,
                    prescribed_on=med.prescribed_on,
                    confidence=med.confidence,
                    source_page=med.source_page,
                    bbox=med.bbox,
                    review_status="unreviewed",
                )
            )

        for diag in result.diagnoses:
            db.add(
                DiagnosisRecord(
                    patient_id=doc.patient_id,
                    document_id=doc.id,
                    text=diag.text,
                    icd10_code=diag.icd10_code,
                    recorded_on=diag.recorded_on,
                    confidence=diag.confidence,
                    source_page=diag.source_page,
                    bbox=diag.bbox,
                    review_status="unreviewed",
                )
            )

        doc.doc_type = result.doc_type
        doc.page_count = page_count
        doc.status = "done"
        doc.error = None
        db.commit()
    except ExtractionError as exc:
        db.rollback()
        doc = db.get(Document, document_id)
        if doc is not None:
            doc.status = "failed"
            doc.error = str(exc)[:200]
            db.commit()
    except Exception:
        db.rollback()
        doc = db.get(Document, document_id)
        if doc is not None:
            doc.status = "failed"
            doc.error = "Extraction failed."
            db.commit()
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
        db.close()


@app.get("/health")
def health() -> dict:
    """Health check endpoint."""
    return {"status": "ok"}


@app.post("/patients", status_code=201)
def create_patient(
    payload: PatientCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "hospital_admin", "doctor")),
) -> dict:
    """Create a new patient record scoped to a hospital."""
    if user.role == "admin":
        if not payload.hospital_id:
            raise APIError(422, "validation_error", "hospital_id is required when caller is admin.")
        if db.get(Hospital, payload.hospital_id) is None:
            raise APIError(422, "validation_error", "Hospital not found.")
        target_hospital_id = payload.hospital_id
    else:
        if payload.hospital_id is not None and payload.hospital_id != user.hospital_id:
            log_audit(
                db,
                action="denied",
                resource_type="patient",
                user_id=user.id,
                detail=f"hospital_id={payload.hospital_id}",
                hospital_id=user.hospital_id,
            )
            raise APIError(403, "forbidden", "Cannot create patient in another hospital.")
        target_hospital_id = user.hospital_id  # type: ignore[assignment]

    patient = Patient(
        hospital_id=target_hospital_id,
        full_name=payload.full_name,
        date_of_birth=payload.date_of_birth,
        sex=payload.sex,
        external_id=payload.external_id,
    )
    db.add(patient)
    db.commit()
    db.refresh(patient)
    log_audit(db, action="create", resource_type="patient", user_id=user.id, resource_id=patient.id)
    return _patient_to_dict(patient)


@app.get("/patients")
def list_patients(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    q: str | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "hospital_admin", "doctor")),
) -> dict:
    """List patients in the caller's hospital (all for admin) with optional name substring filter."""
    query = db.query(Patient)
    if user.role != "admin":
        query = query.filter(Patient.hospital_id == user.hospital_id)
    if q:
        query = query.filter(Patient.full_name.ilike(f"%{q}%"))
    total = query.with_entities(func.count(Patient.id)).scalar() or 0
    items = query.order_by(Patient.created_at.desc()).offset(offset).limit(limit).all()
    log_audit(db, action="read", resource_type="patient", user_id=user.id)
    return {"items": [_patient_to_dict(p) for p in items], "total": total}


@app.get("/patients/{patient_id}")
def get_patient(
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
        )
    ),
) -> dict:
    """Fetch a single patient by ID."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise APIError(404, "not_found", "Patient not found.")
    log_audit(db, action="read", resource_type="patient", user_id=user.id, resource_id=patient_id)
    return _patient_to_dict(patient)


@app.post("/patients/{patient_id}/documents", status_code=202)
async def upload_document(
    patient_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles(
            "admin",
            "hospital_admin",
            "doctor",
            check_patient_ownership=True,
            resource_type="document",
        )
    ),
) -> dict:
    """Upload a medical document, encrypt it, and schedule background extraction."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise APIError(404, "not_found", "Patient not found.")

    filename = Path(file.filename or "upload").name
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise APIError(
            415,
            "unsupported_media_type",
            "Only PDF, PNG, JPG, and JPEG files are supported.",
        )

    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise APIError(413, "file_too_large", "File exceeds 20 MB limit.")

    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
    existing = (
        db.query(Document)
        .filter(Document.patient_id == patient_id, Document.sha256 == sha256_hex)
        .first()
    )
    if existing is not None:
        raise APIError(
            409,
            "conflict",
            "Duplicate document for this patient.",
            extra={"existing_document_id": existing.id},
        )

    doc_id = str(uuid.uuid4())
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored_path = settings.UPLOAD_DIR / f"{doc_id}.enc"
    stored_path.write_bytes(encrypt_bytes(raw_bytes))

    doc = Document(
        id=doc_id,
        patient_id=patient_id,
        filename=filename,
        stored_path=str(stored_path),
        sha256=sha256_hex,
        status="processing",
        uploaded_by=user.id,
    )
    db.add(doc)
    db.commit()
    log_audit(db, action="create", resource_type="document", user_id=user.id, resource_id=doc_id)

    background_tasks.add_task(process_document, doc_id)
    return {"document_id": doc_id, "status": "processing"}


@app.get("/documents/{document_id}")
def get_document(
    document_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles(
            "admin",
            "hospital_admin",
            "doctor",
            "patient",
            check_patient_ownership=True,
            read_only_grant_allowed=True,
            resource_type="document",
        )
    ),
) -> dict:
    """Fetch document metadata and extraction status."""
    doc = db.get(Document, document_id)
    if doc is None:
        raise APIError(404, "not_found", "Document not found.")
    log_audit(db, action="read", resource_type="document", user_id=user.id, resource_id=document_id)
    return _document_to_dict(doc)


@app.get("/patients/{patient_id}/documents")
def list_patient_documents(
    patient_id: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles(
            "admin",
            "hospital_admin",
            "doctor",
            "patient",
            check_patient_ownership=True,
            read_only_grant_allowed=True,
            resource_type="document",
        )
    ),
) -> dict:
    """List documents for a patient."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise APIError(404, "not_found", "Patient not found.")

    query = db.query(Document).filter(Document.patient_id == patient_id)
    total = query.with_entities(func.count(Document.id)).scalar() or 0
    items = query.order_by(Document.uploaded_at.desc()).offset(offset).limit(limit).all()
    log_audit(db, action="read", resource_type="document", user_id=user.id, resource_id=patient_id)
    return {"items": [_document_to_dict(d) for d in items], "total": total}


def _lab_to_item(lab: LabResultRecord) -> dict:
    return {
        "item_id": lab.id,
        "item_type": "lab",
        "patient_id": lab.patient_id,
        "document_id": lab.document_id,
        "date": lab.collected_on.isoformat() if lab.collected_on else None,
        "confidence": lab.confidence,
        "review_status": lab.review_status,
        "data": {
            "test_name": lab.test_name,
            "loinc_code": lab.loinc_code,
            "value": lab.value,
            "unit": lab.unit,
            "ref_low": lab.ref_low,
            "ref_high": lab.ref_high,
            "collected_on": lab.collected_on.isoformat() if lab.collected_on else None,
            "source_page": lab.source_page,
            "bbox": lab.bbox,
        },
    }


def _med_to_item(med: MedicationRecord) -> dict:
    return {
        "item_id": med.id,
        "item_type": "medication",
        "patient_id": med.patient_id,
        "document_id": med.document_id,
        "date": med.prescribed_on.isoformat() if med.prescribed_on else None,
        "confidence": med.confidence,
        "review_status": med.review_status,
        "data": {
            "name": med.name,
            "dose": med.dose,
            "frequency": med.frequency,
            "duration": med.duration,
            "prescribed_on": med.prescribed_on.isoformat() if med.prescribed_on else None,
            "source_page": med.source_page,
            "bbox": med.bbox,
        },
    }


def _diag_to_item(diag: DiagnosisRecord) -> dict:
    return {
        "item_id": diag.id,
        "item_type": "diagnosis",
        "patient_id": diag.patient_id,
        "document_id": diag.document_id,
        "date": diag.recorded_on.isoformat() if diag.recorded_on else None,
        "confidence": diag.confidence,
        "review_status": diag.review_status,
        "data": {
            "text": diag.text,
            "icd10_code": diag.icd10_code,
            "recorded_on": diag.recorded_on.isoformat() if diag.recorded_on else None,
            "source_page": diag.source_page,
            "bbox": diag.bbox,
        },
    }


@app.get("/patients/{patient_id}/timeline")
def get_timeline(
    patient_id: str,
    item_type: Literal["lab", "medication", "diagnosis"] | None = Query(None),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles(
            "admin",
            "hospital_admin",
            "doctor",
            "patient",
            check_patient_ownership=True,
            read_only_grant_allowed=True,
            resource_type="timeline",
        )
    ),
) -> dict:
    """Return unified patient timeline (newest first, null dates last, excluding rejected)."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise APIError(404, "not_found", "Patient not found.")

    items: list[dict] = []
    if item_type in (None, "lab"):
        labs = (
            db.query(LabResultRecord)
            .filter(
                LabResultRecord.patient_id == patient_id,
                LabResultRecord.review_status != "rejected",
            )
            .all()
        )
        items.extend(_lab_to_item(lab) for lab in labs)
    if item_type in (None, "medication"):
        meds = (
            db.query(MedicationRecord)
            .filter(
                MedicationRecord.patient_id == patient_id,
                MedicationRecord.review_status != "rejected",
            )
            .all()
        )
        items.extend(_med_to_item(med) for med in meds)
    if item_type in (None, "diagnosis"):
        diags = (
            db.query(DiagnosisRecord)
            .filter(
                DiagnosisRecord.patient_id == patient_id,
                DiagnosisRecord.review_status != "rejected",
            )
            .all()
        )
        items.extend(_diag_to_item(diag) for diag in diags)

    if from_date is not None:
        from_iso = from_date.isoformat()
        items = [it for it in items if it["date"] is not None and it["date"] >= from_iso]
    if to_date is not None:
        to_iso = to_date.isoformat()
        items = [it for it in items if it["date"] is not None and it["date"] <= to_iso]

    dated = sorted(
        [it for it in items if it["date"] is not None],
        key=lambda x: x["date"],
        reverse=True,
    )
    undated = [it for it in items if it["date"] is None]
    ordered = dated + undated
    total = len(ordered)
    log_audit(db, action="read", resource_type="timeline", user_id=user.id, resource_id=patient_id)
    return {"items": ordered[offset : offset + limit], "total": total}


@app.get("/patients/{patient_id}/labs/tests")
def list_lab_tests(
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
            resource_type="lab",
        )
    ),
) -> dict:
    """List distinct lab tests for a patient."""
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
    groups: dict[str, dict] = {}
    for lab in labs:
        key = lab.loinc_code if lab.loinc_code else lab.test_name.lower()
        if key not in groups:
            groups[key] = {
                "key": key,
                "test_name": lab.test_name,
                "loinc_code": lab.loinc_code,
                "count": 0,
            }
        groups[key]["count"] += 1

    log_audit(db, action="read", resource_type="lab", user_id=user.id, resource_id=patient_id)
    return {"items": list(groups.values())}


@app.get("/patients/{patient_id}/labs/trend")
def get_lab_trend(
    patient_id: str,
    key: str = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles(
            "admin",
            "hospital_admin",
            "doctor",
            "patient",
            check_patient_ownership=True,
            read_only_grant_allowed=True,
            resource_type="lab",
        )
    ),
) -> dict:
    """Return time-ordered lab points for a given test key."""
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
    matched = [
        lab
        for lab in labs
        if (lab.loinc_code if lab.loinc_code else lab.test_name.lower()) == key
    ]
    if not matched:
        raise APIError(404, "not_found", "Lab test not found.")

    dated = sorted(
        [lab for lab in matched if lab.collected_on is not None],
        key=lambda x: x.collected_on,
    )
    log_audit(db, action="read", resource_type="lab", user_id=user.id, resource_id=patient_id)
    return {
        "key": key,
        "test_name": matched[0].test_name,
        "unit": matched[0].unit,
        "points": [
            {
                "item_id": lab.id,
                "date": lab.collected_on.isoformat(),
                "value": lab.value,
                "ref_low": lab.ref_low,
                "ref_high": lab.ref_high,
            }
            for lab in dated
        ],
    }


@app.get("/documents/{document_id}/pages/{page}/image")
def get_document_page_image(
    document_id: str,
    page: int,
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles(
            "admin",
            "hospital_admin",
            "doctor",
            check_patient_ownership=True,
            read_only_grant_allowed=True,
            resource_type="document",
        )
    ),
) -> Response:
    """Decrypt document in memory and return the 1-indexed page as image/png."""
    if page < 1:
        raise APIError(404, "not_found", "Page out of range.")

    doc = db.get(Document, document_id)
    if doc is None:
        raise APIError(404, "not_found", "Document not found.")

    plaintext = decrypt_bytes(Path(doc.stored_path).read_bytes())
    ext = Path(doc.filename).suffix.lower()

    if ext == ".pdf":
        with fitz.open(stream=plaintext, filetype="pdf") as pdf_doc:
            if page > len(pdf_doc):
                raise APIError(404, "not_found", "Page out of range.")
            png_bytes = pdf_doc[page - 1].get_pixmap(dpi=150).tobytes("png")
        log_audit(db, action="read", resource_type="document", user_id=user.id, resource_id=document_id)
        return Response(content=png_bytes, media_type="image/png")

    if page != 1:
        raise APIError(404, "not_found", "Page out of range.")

    if ext == ".png":
        log_audit(db, action="read", resource_type="document", user_id=user.id, resource_id=document_id)
        return Response(content=plaintext, media_type="image/png")

    with Image.open(BytesIO(plaintext)) as img:
        buf = BytesIO()
        img.save(buf, format="PNG")
        log_audit(db, action="read", resource_type="document", user_id=user.id, resource_id=document_id)
        return Response(content=buf.getvalue(), media_type="image/png")


@app.get("/review-queue")
def get_review_queue(
    threshold: float = Query(0.8, ge=0.0, le=1.0),
    patient_id: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles(
            "admin",
            "hospital_admin",
            "doctor",
            check_patient_ownership=True,
            resource_type="review_queue",
        )
    ),
) -> dict:
    """List unreviewed items with confidence below threshold (scoped by hospital unless admin)."""
    items: list[dict] = []

    lab_q = db.query(LabResultRecord).filter(
        LabResultRecord.review_status == "unreviewed",
        LabResultRecord.confidence < threshold,
    )
    med_q = db.query(MedicationRecord).filter(
        MedicationRecord.review_status == "unreviewed",
        MedicationRecord.confidence < threshold,
    )
    diag_q = db.query(DiagnosisRecord).filter(
        DiagnosisRecord.review_status == "unreviewed",
        DiagnosisRecord.confidence < threshold,
    )
    if user.role != "admin":
        lab_q = lab_q.join(Patient, LabResultRecord.patient_id == Patient.id).filter(
            Patient.hospital_id == user.hospital_id
        )
        med_q = med_q.join(Patient, MedicationRecord.patient_id == Patient.id).filter(
            Patient.hospital_id == user.hospital_id
        )
        diag_q = diag_q.join(Patient, DiagnosisRecord.patient_id == Patient.id).filter(
            Patient.hospital_id == user.hospital_id
        )
    if patient_id is not None:
        lab_q = lab_q.filter(LabResultRecord.patient_id == patient_id)
        med_q = med_q.filter(MedicationRecord.patient_id == patient_id)
        diag_q = diag_q.filter(DiagnosisRecord.patient_id == patient_id)

    items.extend(_lab_to_item(x) for x in lab_q.all())
    items.extend(_med_to_item(x) for x in med_q.all())
    items.extend(_diag_to_item(x) for x in diag_q.all())

    total = len(items)
    return {"items": items[offset : offset + limit], "total": total}


class ReviewActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["confirm", "edit", "reject"]
    data: dict | None = None


@app.patch("/items/{item_id}/review")
def review_item(
    item_id: str,
    payload: ReviewActionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles(
            "admin",
            "hospital_admin",
            "doctor",
            check_patient_ownership=True,
            resource_type="review",
        )
    ),
) -> dict:
    """Confirm, edit, or reject an extracted item."""
    if payload.action == "edit" and payload.data is None:
        raise APIError(422, "validation_error", "'data' is required for edit.")
    if payload.action != "edit" and payload.data is not None:
        raise APIError(422, "validation_error", "'data' is forbidden unless action is edit.")

    record = db.get(LabResultRecord, item_id)
    item_type = "lab"
    schema_cls = LabResult
    serializer = _lab_to_item
    if record is None:
        record = db.get(MedicationRecord, item_id)
        item_type = "medication"
        schema_cls = Medication
        serializer = _med_to_item
    if record is None:
        record = db.get(DiagnosisRecord, item_id)
        item_type = "diagnosis"
        schema_cls = Diagnosis
        serializer = _diag_to_item
    if record is None:
        raise APIError(404, "not_found", "Item not found.")

    old_status = record.review_status
    changes: dict[str, dict] = {}

    if payload.action == "confirm":
        record.review_status = "confirmed"
        changes["review_status"] = {"old": old_status, "new": record.review_status}
    elif payload.action == "reject":
        record.review_status = "rejected"
        changes["review_status"] = {"old": old_status, "new": record.review_status}
    else:
        allowed_fields = set(schema_cls.model_fields.keys())
        unknown = set(payload.data.keys()) - allowed_fields
        if unknown:
            raise APIError(
                422,
                "validation_error",
                f"Unknown fields for {item_type}: {sorted(unknown)}",
            )
        current_item = serializer(record)
        candidate = {**current_item["data"], "confidence": record.confidence, **payload.data}
        try:
            validated = schema_cls.model_validate(candidate)
        except Exception as exc:
            raise APIError(422, "validation_error", str(exc)) from exc

        for field_name in payload.data.keys():
            setattr(record, field_name, getattr(validated, field_name))
        record.review_status = "edited"

        updated_item = serializer(record)
        for field_name in payload.data.keys():
            old_val = (
                current_item["confidence"]
                if field_name == "confidence"
                else current_item["data"].get(field_name)
            )
            new_val = (
                updated_item["confidence"]
                if field_name == "confidence"
                else updated_item["data"].get(field_name)
            )
            if old_val != new_val:
                changes[field_name] = {"old": old_val, "new": new_val}
        if old_status != record.review_status:
            changes["review_status"] = {"old": old_status, "new": record.review_status}

    db.commit()
    db.refresh(record)
    log_audit(
        db,
        action="update",
        resource_type=item_type,
        user_id=user.id,
        resource_id=item_id,
        detail=json.dumps(changes),
    )
    return serializer(record)


@app.get("/items/{item_id}/history")
def get_item_history(
    item_id: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(
        require_roles(
            "admin",
            "hospital_admin",
            "doctor",
            check_patient_ownership=True,
            resource_type="review",
        )
    ),
) -> dict:
    """Return update audit rows for a specific extracted item, newest first."""
    query = db.query(AuditLog).filter(
        AuditLog.resource_id == item_id,
        AuditLog.action == "update",
        AuditLog.resource_type.in_(("lab", "medication", "diagnosis")),
    )
    total = query.with_entities(func.count(AuditLog.id)).scalar() or 0
    rows = query.order_by(AuditLog.timestamp.desc()).offset(offset).limit(limit).all()
    return {
        "items": [audit_row_to_dict(row) for row in rows],
        "total": total,
    }
