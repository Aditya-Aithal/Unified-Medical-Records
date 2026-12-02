import asyncio
from datetime import date
from io import BytesIO
from pathlib import Path

from cryptography.fernet import Fernet
import fitz
import httpx
from PIL import Image
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.auth import create_access_token, hash_password
from backend.config import settings
from backend.crypto import encrypt_bytes
from backend.db import Base, get_db
from backend.main import app
from backend.models import AuditLog, Document, Hospital, LabResultRecord, Patient, User


class SyncASGIClient:
    """Minimal synchronous wrapper around httpx.AsyncClient + ASGITransport."""

    def __init__(self, asgi_app, headers: dict[str, str]):
        self._app = asgi_app
        self._headers = headers

    def _req(self, method: str, url: str, **kwargs):
        headers = {**self._headers, **kwargs.pop("headers", {})}

        async def _run():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self._app),
                base_url="http://test",
            ) as ac:
                return await ac.request(method, url, headers=headers, **kwargs)

        return asyncio.run(_run())

    def get(self, url: str, **kwargs):
        return self._req("GET", url, **kwargs)

    def patch(self, url: str, **kwargs):
        return self._req("PATCH", url, **kwargs)


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_b6.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    fernet_key = Fernet.generate_key().decode("utf-8")

    monkeypatch.setattr(settings, "JWT_SECRET", "test-jwt-secret-b6-32-bytes-long!!")
    monkeypatch.setattr(settings, "FERNET_KEY", fernet_key)
    monkeypatch.setattr(settings, "UPLOAD_DIR", upload_dir)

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

    app.dependency_overrides[get_db] = override_get_db

    # Create a real 1-page PDF in memory and encrypt it
    pdf_doc = fitz.open()
    page = pdf_doc.new_page()
    page.insert_text((72, 72), "Hemoglobin 11.2 g/dL")
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    pdf_enc_path = upload_dir / "doc1.enc"
    pdf_enc_path.write_bytes(encrypt_bytes(pdf_bytes))

    # Create a real PNG in memory and encrypt it
    img_buf = BytesIO()
    Image.new("RGB", (40, 40), color="white").save(img_buf, format="PNG")
    png_enc_path = upload_dir / "doc2.enc"
    png_enc_path.write_bytes(encrypt_bytes(img_buf.getvalue()))

    with TestingSessionLocal() as db:
        hosp = Hospital(name="Hospital B6")
        db.add(hosp)
        db.flush()
        p = Patient(
            hospital_id=hosp.id,
            full_name="Review Patient",
            date_of_birth=date(1985, 1, 1),
            sex="female",
        )
        db.add(p)
        db.flush()

        d1 = Document(
            patient_id=p.id,
            filename="lab.pdf",
            stored_path=str(pdf_enc_path),
            sha256="sha1",
            status="done",
            page_count=1,
        )
        d2 = Document(
            patient_id=p.id,
            filename="scan.png",
            stored_path=str(png_enc_path),
            sha256="sha2",
            status="done",
            page_count=1,
        )
        db.add_all([d1, d2])
        db.flush()

        low_lab = LabResultRecord(
            patient_id=p.id,
            document_id=d1.id,
            test_name="Hemoglobin",
            loinc_code="718-7",
            value=11.2,
            unit="g/dL",
            ref_low=12.0,
            ref_high=15.5,
            collected_on=date(2026, 1, 10),
            confidence=0.65,
            source_page=1,
            bbox=[0.1, 0.2, 0.5, 0.3],
            review_status="unreviewed",
        )
        high_conf_lab = LabResultRecord(
            patient_id=p.id,
            document_id=d1.id,
            test_name="WBC",
            value=7.0,
            unit="10^9/L",
            collected_on=date(2026, 1, 10),
            confidence=0.95,
            source_page=1,
            review_status="unreviewed",
        )
        db.add_all([low_lab, high_conf_lab])

        doc_user = User(
            username="doc_b6",
            password_hash=hash_password("pw"),
            role="doctor",
            hospital_id=hosp.id,
            patient_id=None,
        )
        db.add(doc_user)
        db.commit()
        db.refresh(doc_user)
        token = create_access_token(doc_user)
        ids = {
            "patient_id": p.id,
            "pdf_doc_id": d1.id,
            "png_doc_id": d2.id,
            "low_lab_id": low_lab.id,
        }

    yield SyncASGIClient(app, headers={"Authorization": f"Bearer {token}"}), TestingSessionLocal, ids
    app.dependency_overrides.clear()


def test_review_queue_and_edit_reflects_in_timeline_and_trend(env):
    client, session_factory, ids = env

    q_resp = client.get("/review-queue?threshold=0.8")
    assert q_resp.status_code == 200
    assert q_resp.json()["total"] == 1
    assert q_resp.json()["items"][0]["item_id"] == ids["low_lab_id"]

    # Unknown field rejected with 422
    bad_edit = client.patch(
        f"/items/{ids['low_lab_id']}/review",
        json={"action": "edit", "data": {"nonexistent": 1}},
    )
    assert bad_edit.status_code == 422

    # Valid edit
    edit_resp = client.patch(
        f"/items/{ids['low_lab_id']}/review",
        json={"action": "edit", "data": {"value": 11.8}},
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["review_status"] == "edited"
    assert edit_resp.json()["data"]["value"] == 11.8

    # Queue is now empty
    assert client.get("/review-queue?threshold=0.8").json()["total"] == 0

    # Reflected in timeline and trend
    tl = client.get(f"/patients/{ids['patient_id']}/timeline").json()["items"]
    edited_tl = [x for x in tl if x["item_id"] == ids["low_lab_id"]][0]
    assert edited_tl["data"]["value"] == 11.8

    trend = client.get(f"/patients/{ids['patient_id']}/labs/trend?key=718-7").json()
    assert trend["points"][0]["value"] == 11.8

    with session_factory() as db:
        upd = db.query(AuditLog).filter(AuditLog.action == "update", AuditLog.resource_id == ids["low_lab_id"]).first()
        assert upd is not None


def test_page_image_pdf_and_png(env):
    client, _, ids = env

    pdf_img = client.get(f"/documents/{ids['pdf_doc_id']}/pages/1/image")
    assert pdf_img.status_code == 200
    assert pdf_img.headers["content-type"] == "image/png"
    assert pdf_img.content.startswith(b"\x89PNG")

    assert client.get(f"/documents/{ids['pdf_doc_id']}/pages/2/image").status_code == 404

    png_img = client.get(f"/documents/{ids['png_doc_id']}/pages/1/image")
    assert png_img.status_code == 200
    assert png_img.headers["content-type"] == "image/png"
