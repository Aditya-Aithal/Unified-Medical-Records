import asyncio
from datetime import date
import json
from pathlib import Path

from cryptography.fernet import Fernet
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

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

    def post(self, url: str, **kwargs):
        return self._req("POST", url, **kwargs)


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_b5.db"
    monkeypatch.setattr(settings, "JWT_SECRET", "test-jwt-secret-b5-32-bytes-long!!")
    monkeypatch.setattr(settings, "FERNET_KEY", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setattr(settings, "LLM_MODEL", "mock-llm-v1")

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
        hosp = Hospital(name="Hospital B5")
        db.add(hosp)
        db.flush()
        empty_patient = Patient(
            hospital_id=hosp.id,
            full_name="Empty Patient",
            date_of_birth=date(1990, 1, 1),
            sex="male",
        )
        patient = Patient(
            hospital_id=hosp.id,
            full_name="Summary Patient",
            date_of_birth=date(1985, 1, 1),
            sex="female",
        )
        db.add_all([empty_patient, patient])
        db.flush()

        doc = Document(
            patient_id=patient.id,
            filename="lab.pdf",
            stored_path="x.enc",
            sha256="abc",
            status="done",
        )
        db.add(doc)
        db.flush()

        lab = LabResultRecord(
            patient_id=patient.id,
            document_id=doc.id,
            test_name="Hemoglobin",
            value=11.2,
            unit="g/dL",
            ref_low=12.0,
            ref_high=15.5,
            collected_on=date(2026, 1, 10),
            confidence=0.95,
            source_page=1,
            review_status="unreviewed",
        )
        db.add(lab)

        doc_user = User(
            username="doc_b5",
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
            "empty_patient_id": empty_patient.id,
            "patient_id": patient.id,
            "lab_id": lab.id,
        }

    yield SyncASGIClient(app, headers={"Authorization": f"Bearer {token}"}), ids
    app.dependency_overrides.clear()


def test_empty_patient_returns_422(env):
    client, ids = env
    resp = client.post(f"/patients/{ids['empty_patient_id']}/summary")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


def test_summary_drops_fake_and_empty_cites(env, monkeypatch: pytest.MonkeyPatch):
    client, ids = env

    def mock_generate_json(prompt: str, temperature: float = 0.1) -> str:
        assert ids["lab_id"] in prompt
        return json.dumps(
            {
                "sentences": [
                    {"text": "Hemoglobin was 11.2 g/dL.", "cites": [ids["lab_id"]]},
                    {"text": "Unsupported sentence.", "cites": []},
                    {"text": "Fake cite sentence.", "cites": ["00000000-0000-0000-0000-000000000000"]},
                ]
            }
        )

    monkeypatch.setattr("backend.summary.generate_json", mock_generate_json)

    resp = client.post(f"/patients/{ids['patient_id']}/summary")
    assert resp.status_code == 200
    body = resp.json()
    assert body["model"] == "mock-llm-v1"
    assert body["disclaimer"] == "AI-generated from stored records. Verify before clinical use."
    assert len(body["sentences"]) == 1
    assert body["sentences"][0]["text"] == "Hemoglobin was 11.2 g/dL."

    get_resp = client.get(f"/patients/{ids['patient_id']}/summary")
    assert get_resp.status_code == 200
    assert get_resp.json()["summary_id"] == body["summary_id"]


def test_summary_retries_once_then_500(env, monkeypatch: pytest.MonkeyPatch):
    client, ids = env
    calls = {"count": 0}

    def bad_generate_json(prompt: str, temperature: float = 0.1) -> str:
        calls["count"] += 1
        return "not valid json"

    monkeypatch.setattr("backend.summary.generate_json", bad_generate_json)

    resp = client.post(f"/patients/{ids['patient_id']}/summary")
    assert resp.status_code == 500
    assert resp.json()["error"]["code"] == "internal_error"
    assert calls["count"] == 2
