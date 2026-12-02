import asyncio
import json
from pathlib import Path
from cryptography.fernet import Fernet
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from datetime import date
from backend.auth import create_access_token, hash_password
from backend.config import settings
from backend.db import Base, get_db
from backend.main import app
from backend.models import Hospital, LabResultRecord, User
from schemas import ExtractionError, ExtractionResult


class SyncASGIClient:
    """Minimal synchronous wrapper around httpx.AsyncClient + ASGITransport."""

    def __init__(self, asgi_app, headers: dict[str, str] | None = None):
        self._app = asgi_app
        self._headers = headers or {}

    def _request(self, method: str, url: str, **kwargs):
        merged_headers = {**self._headers, **kwargs.pop("headers", {})}

        async def _run():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self._app),
                base_url="http://test",
            ) as ac:
                return await ac.request(method, url, headers=merged_headers, **kwargs)

        return asyncio.run(_run())

    def get(self, url: str, **kwargs):
        return self._request("GET", url, **kwargs)

    def post(self, url: str, **kwargs):
        return self._request("POST", url, **kwargs)


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test.db"
    upload_dir = tmp_path / "uploads"
    fernet_key = Fernet.generate_key().decode("utf-8")

    monkeypatch.setattr(settings, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(settings, "FERNET_KEY", fernet_key)
    monkeypatch.setattr(settings, "JWT_SECRET", "test-secret-key-for-b1")

    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    upload_dir.mkdir(parents=True, exist_ok=True)
    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr("backend.main.SessionLocal", TestingSessionLocal)

    with TestingSessionLocal() as db:
        hosp = Hospital(name="Test Hospital A")
        db.add(hosp)
        db.flush()
        doc_user = User(
            username="b1_doctor",
            password_hash=hash_password("pass"),
            role="doctor",
            hospital_id=hosp.id,
            patient_id=None,
        )
        db.add(doc_user)
        db.commit()
        db.refresh(doc_user)
        token = create_access_token(doc_user)

    yield SyncASGIClient(app, headers={"Authorization": f"Bearer {token}"}), TestingSessionLocal, upload_dir

    app.dependency_overrides.clear()


def test_health(client):
    test_client, _, _ = client
    resp = test_client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_patients_crud_and_validation(client):
    test_client, _, _ = client

    resp = test_client.post(
        "/patients",
        json={
            "full_name": "Test Patient 01",
            "date_of_birth": "1985-03-12",
            "sex": "female",
            "external_id": None,
        },
    )
    assert resp.status_code == 201
    patient = resp.json()
    assert patient["full_name"] == "Test Patient 01"
    patient_id = patient["patient_id"]

    list_resp = test_client.get("/patients?q=Test")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    get_resp = test_client.get(f"/patients/{patient_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["patient_id"] == patient_id

    bad_resp = test_client.post(
        "/patients",
        json={
            "full_name": "Test Patient 02",
            "date_of_birth": "1985-03-12",
            "sex": "female",
            "unknown_field": "nope",
        },
    )
    assert bad_resp.status_code == 422
    assert bad_resp.json()["error"]["code"] == "validation_error"

    missing_resp = test_client.get("/patients/00000000-0000-0000-0000-000000000000")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "not_found"


def test_document_upload_encrypt_extract_and_duplicate(client, monkeypatch: pytest.MonkeyPatch):
    test_client, session_factory, upload_dir = client

    fixture_path = (
        Path(__file__).resolve().parent.parent.parent
        / "data"
        / "fixtures"
        / "lab_report.json"
    )
    with open(fixture_path, "r", encoding="utf-8") as f:
        fixture_data = json.load(f)
    mock_result = ExtractionResult.model_validate(fixture_data)
    monkeypatch.setattr("backend.main.extract", lambda _: mock_result)

    p_resp = test_client.post(
        "/patients",
        json={
            "full_name": "Test Patient 01",
            "date_of_birth": "1985-03-12",
            "sex": "female",
        },
    )
    patient_id = p_resp.json()["patient_id"]

    raw_pdf = b"%PDF-1.4 synthetic test content"
    upload_resp = test_client.post(
        f"/patients/{patient_id}/documents",
        files={"file": ("cbc_2026-01-10.pdf", raw_pdf, "application/pdf")},
    )
    assert upload_resp.status_code == 202
    body = upload_resp.json()
    doc_id = body["document_id"]
    assert body["status"] == "processing"

    # TestClient runs BackgroundTasks before returning, so status should be done.
    doc_resp = test_client.get(f"/documents/{doc_id}")
    assert doc_resp.status_code == 200
    doc_data = doc_resp.json()
    assert doc_data["status"] == "done"
    assert doc_data["doc_type"] == "lab_report"
    assert doc_data["error"] is None

    # Verify items are in the database with review_status == "unreviewed".
    with session_factory() as db:
        labs = db.query(LabResultRecord).filter(LabResultRecord.document_id == doc_id).all()
        assert len(labs) > 0
        assert all(lab.review_status == "unreviewed" for lab in labs)

    # Verify encrypted file on disk and no plaintext file.
    files_on_disk = list(upload_dir.iterdir())
    assert len(files_on_disk) == 1
    assert files_on_disk[0].name == f"{doc_id}.enc"
    assert files_on_disk[0].read_bytes() != raw_pdf

    # Duplicate upload returns 409 with existing_document_id.
    dup_resp = test_client.post(
        f"/patients/{patient_id}/documents",
        files={"file": ("cbc_2026-01-10.pdf", raw_pdf, "application/pdf")},
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error"]["code"] == "conflict"
    assert dup_resp.json()["existing_document_id"] == doc_id

    # Unsupported media type returns 415.
    bad_type = test_client.post(
        f"/patients/{patient_id}/documents",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_type.status_code == 415
    assert bad_type.json()["error"]["code"] == "unsupported_media_type"

    # List patient documents.
    list_resp = test_client.get(f"/patients/{patient_id}/documents")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1


def test_extraction_error_marks_document_failed(client, monkeypatch: pytest.MonkeyPatch):
    test_client, session_factory, _ = client

    p_resp = test_client.post(
        "/patients",
        json={
            "full_name": "Test Patient 02",
            "date_of_birth": "1990-01-01",
            "sex": "male",
        },
    )
    patient_id = p_resp.json()["patient_id"]

    def failing_extract(_: str):
        raise ExtractionError("Corrupted PDF")

    monkeypatch.setattr("backend.main.extract", failing_extract)

    upload_resp = test_client.post(
        f"/patients/{patient_id}/documents",
        files={"file": ("bad.pdf", b"%PDF-corrupt", "application/pdf")},
    )
    assert upload_resp.status_code == 202
    doc_id = upload_resp.json()["document_id"]

    doc_resp = test_client.get(f"/documents/{doc_id}")
    assert doc_resp.status_code == 200
    assert doc_resp.json()["status"] == "failed"
    assert doc_resp.json()["error"] == "Corrupted PDF"
