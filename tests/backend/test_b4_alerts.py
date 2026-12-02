import asyncio
from datetime import date
from pathlib import Path

from cryptography.fernet import Fernet
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.alerts import compute_lab_alerts
from backend.auth import create_access_token, hash_password
from backend.config import settings
from backend.db import Base, get_db
from backend.main import app
from backend.models import Document, Hospital, LabResultRecord, Patient, User


class SyncASGIClient:
    """Minimal synchronous wrapper around httpx.AsyncClient + ASGITransport."""

    def __init__(self, asgi_app, headers: dict[str, str]):
        self._app = asgi_app
        self._headers = headers

    def get(self, url: str, **kwargs):
        headers = {**self._headers, **kwargs.pop("headers", {})}

        async def _run():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self._app),
                base_url="http://test",
            ) as ac:
                return await ac.get(url, headers=headers, **kwargs)

        return asyncio.run(_run())


def test_compute_lab_alerts_rules():
    labs = [
        LabResultRecord(
            id="1",
            patient_id="p1",
            document_id="d1",
            test_name="HGB",
            value=10.5,
            unit="g/dL",
            ref_low=12.0,
            ref_high=15.5,
            collected_on=date(2026, 1, 10),
            confidence=0.95,
            source_page=1,
            review_status="unreviewed",
        ),
        LabResultRecord(
            id="2",
            patient_id="p1",
            document_id="d1",
            test_name="WBC",
            value=14.0,
            unit="10^9/L",
            ref_low=4.0,
            ref_high=11.0,
            collected_on=date(2026, 1, 10),
            confidence=0.95,
            source_page=1,
            review_status="confirmed",
        ),
        LabResultRecord(
            id="3",
            patient_id="p1",
            document_id="d1",
            test_name="PLT",
            value=250.0,
            unit="10^9/L",
            ref_low=150.0,
            ref_high=400.0,
            collected_on=date(2026, 1, 10),
            confidence=0.95,
            source_page=1,
            review_status="unreviewed",
        ),
        LabResultRecord(
            id="4",
            patient_id="p1",
            document_id="d1",
            test_name="CRP",
            value=2.0,
            unit="mg/L",
            ref_low=None,
            ref_high=5.0,
            collected_on=date(2026, 1, 10),
            confidence=0.95,
            source_page=1,
            review_status="unreviewed",
        ),
        LabResultRecord(
            id="5",
            patient_id="p1",
            document_id="d1",
            test_name="Glucose",
            value=250.0,
            unit="mg/dL",
            ref_low=70.0,
            ref_high=100.0,
            collected_on=date(2026, 1, 10),
            confidence=0.95,
            source_page=1,
            review_status="rejected",
        ),
    ]

    alerts = compute_lab_alerts(labs)
    assert len(alerts) == 2
    assert alerts[0]["item_id"] == "1"
    assert alerts[0]["direction"] == "low"
    assert alerts[1]["item_id"] == "2"
    assert alerts[1]["direction"] == "high"


def test_alerts_endpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_b4.db"
    monkeypatch.setattr(settings, "JWT_SECRET", "test-jwt-secret-b4-32-bytes-long!!")
    monkeypatch.setattr(settings, "FERNET_KEY", Fernet.generate_key().decode("utf-8"))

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
        hosp = Hospital(name="Hospital B4")
        db.add(hosp)
        db.flush()
        p = Patient(
            hospital_id=hosp.id,
            full_name="Alert Patient",
            date_of_birth=date(1985, 1, 1),
            sex="female",
        )
        db.add(p)
        db.flush()
        d = Document(
            patient_id=p.id,
            filename="lab.pdf",
            stored_path="x.enc",
            sha256="abc",
            status="done",
        )
        db.add(d)
        db.flush()
        db.add(
            LabResultRecord(
                patient_id=p.id,
                document_id=d.id,
                test_name="Hemoglobin",
                value=11.2,
                unit="g/dL",
                ref_low=12.0,
                ref_high=15.5,
                collected_on=date(2026, 1, 10),
                confidence=0.93,
                source_page=1,
                review_status="unreviewed",
            )
        )
        doc_user = User(
            username="doc_b4",
            password_hash=hash_password("pw"),
            role="doctor",
            hospital_id=hosp.id,
            patient_id=None,
        )
        db.add(doc_user)
        db.commit()
        db.refresh(doc_user)
        token = create_access_token(doc_user)
        patient_id = p.id

    client = SyncASGIClient(app, headers={"Authorization": f"Bearer {token}"})
    resp = client.get(f"/patients/{patient_id}/alerts")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 1
    assert items[0]["test_name"] == "Hemoglobin"
    assert items[0]["direction"] == "low"
