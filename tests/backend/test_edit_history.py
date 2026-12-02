import asyncio
from datetime import date
import json
from pathlib import Path
import time

from cryptography.fernet import Fernet
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.auth import create_access_token, hash_password
from backend.config import settings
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
def history_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_history.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    fernet_key = Fernet.generate_key().decode("utf-8")

    monkeypatch.setattr(settings, "JWT_SECRET", "test-jwt-secret-history-32bytes!!")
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

    with TestingSessionLocal() as db:
        hosp = Hospital(name="Hospital Hist")
        db.add(hosp)
        db.flush()
        p = Patient(
            hospital_id=hosp.id,
            full_name="History Patient",
            date_of_birth=date(1980, 5, 20),
            sex="male",
        )
        db.add(p)
        db.flush()

        doc = Document(
            patient_id=p.id,
            filename="lab_hist.pdf",
            stored_path=str(upload_dir / "unused.enc"),
            sha256="hist-sha",
            status="done",
            page_count=1,
        )
        db.add(doc)
        db.flush()

        lab1 = LabResultRecord(
            patient_id=p.id,
            document_id=doc.id,
            test_name="Hemoglobin",
            loinc_code="718-7",
            value=11.2,
            unit="g/dL",
            ref_low=12.0,
            ref_high=15.5,
            collected_on=date(2026, 1, 10),
            confidence=0.65,
            source_page=1,
            review_status="unreviewed",
        )
        lab2 = LabResultRecord(
            patient_id=p.id,
            document_id=doc.id,
            test_name="Potassium",
            loinc_code="2823-3",
            value=4.1,
            unit="mmol/L",
            ref_low=3.5,
            ref_high=5.1,
            collected_on=date(2026, 1, 10),
            confidence=0.72,
            source_page=1,
            review_status="unreviewed",
        )
        lab3 = LabResultRecord(
            patient_id=p.id,
            document_id=doc.id,
            test_name="Sodium",
            loinc_code="2951-2",
            value=140.0,
            unit="mmol/L",
            ref_low=135.0,
            ref_high=145.0,
            collected_on=date(2026, 1, 10),
            confidence=0.95,
            source_page=1,
            review_status="unreviewed",
        )
        db.add_all([lab1, lab2, lab3])

        doctor = User(
            username="doc_hist",
            password_hash=hash_password("pw"),
            role="doctor",
            hospital_id=hosp.id,
            patient_id=None,
        )
        patient_user = User(
            username="pat_hist",
            password_hash=hash_password("pw"),
            role="patient",
            hospital_id=hosp.id,
            patient_id=p.id,
        )
        db.add_all([doctor, patient_user])
        db.commit()
        db.refresh(doctor)
        db.refresh(patient_user)

        doc_token = create_access_token(doctor)
        pat_token = create_access_token(patient_user)

        ids = {
            "lab1_id": lab1.id,
            "lab2_id": lab2.id,
            "lab3_id": lab3.id,
            "doctor_id": doctor.id,
        }

    yield (
        SyncASGIClient(app, headers={"Authorization": f"Bearer {doc_token}"}),
        SyncASGIClient(app, headers={"Authorization": f"Bearer {pat_token}"}),
        TestingSessionLocal,
        ids,
    )
    app.dependency_overrides.clear()


def test_edit_writes_audit_detail_and_history_endpoint(history_env):
    doc_client, pat_client, session_factory, ids = history_env

    # 1. Edit lab1 value
    resp1 = doc_client.patch(
        f"/items/{ids['lab1_id']}/review",
        json={"action": "edit", "data": {"value": 11.8}},
    )
    assert resp1.status_code == 200

    with session_factory() as db:
        rows = (
            db.query(AuditLog)
            .filter(AuditLog.resource_id == ids["lab1_id"], AuditLog.action == "update")
            .all()
        )
        assert len(rows) == 1
        detail = json.loads(rows[0].detail)
        assert detail["value"] == {"old": 11.2, "new": 11.8}
        assert detail["review_status"] == {"old": "unreviewed", "new": "edited"}

    # Second edit after short delay so timestamp ordering is deterministic
    time.sleep(0.02)
    resp2 = doc_client.patch(
        f"/items/{ids['lab1_id']}/review",
        json={"action": "edit", "data": {"value": 12.1}},
    )
    assert resp2.status_code == 200

    # 2. Doctor can read history (newest first)
    hist_resp = doc_client.get(f"/items/{ids['lab1_id']}/history")
    assert hist_resp.status_code == 200
    hist_data = hist_resp.json()
    assert hist_data["total"] == 2
    assert len(hist_data["items"]) == 2
    assert hist_data["items"][0]["user_id"] == ids["doctor_id"]
    assert hist_data["items"][0]["action"] == "update"
    assert hist_data["items"][0]["resource_type"] == "lab"
    assert hist_data["items"][0]["resource_id"] == ids["lab1_id"]

    newest_detail = json.loads(hist_data["items"][0]["detail"])
    oldest_detail = json.loads(hist_data["items"][1]["detail"])
    assert newest_detail == {"value": {"old": 11.8, "new": 12.1}}
    assert oldest_detail == {
        "value": {"old": 11.2, "new": 11.8},
        "review_status": {"old": "unreviewed", "new": "edited"},
    }

    # 3. History returns nothing for other items
    other_resp = doc_client.get(f"/items/{ids['lab3_id']}/history")
    assert other_resp.status_code == 200
    assert other_resp.json() == {"items": [], "total": 0}

    # 4. Patient-role token gets 403 on /items/{id}/history
    pat_resp = pat_client.get(f"/items/{ids['lab1_id']}/history")
    assert pat_resp.status_code == 403


def test_confirm_and_reject_write_status_changes(history_env):
    doc_client, _, _, ids = history_env

    conf_resp = doc_client.patch(
        f"/items/{ids['lab1_id']}/review",
        json={"action": "confirm"},
    )
    assert conf_resp.status_code == 200

    rej_resp = doc_client.patch(
        f"/items/{ids['lab2_id']}/review",
        json={"action": "reject"},
    )
    assert rej_resp.status_code == 200

    h1 = doc_client.get(f"/items/{ids['lab1_id']}/history").json()
    assert h1["total"] == 1
    assert json.loads(h1["items"][0]["detail"]) == {
        "review_status": {"old": "unreviewed", "new": "confirmed"}
    }

    h2 = doc_client.get(f"/items/{ids['lab2_id']}/history").json()
    assert h2["total"] == 1
    assert json.loads(h2["items"][0]["detail"]) == {
        "review_status": {"old": "unreviewed", "new": "rejected"}
    }
