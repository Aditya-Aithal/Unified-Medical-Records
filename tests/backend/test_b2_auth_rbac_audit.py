import asyncio
from datetime import date
from pathlib import Path

from cryptography.fernet import Fernet
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.auth import hash_password
from backend.config import settings
from backend.db import Base, get_db
from backend.main import app
from backend.models import AuditLog, Hospital, Patient, User


class SyncASGIClient:
    """Minimal synchronous wrapper around httpx.AsyncClient + ASGITransport."""

    def __init__(self, asgi_app):
        self._app = asgi_app

    def _request(self, method: str, url: str, **kwargs):
        async def _run():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self._app),
                base_url="http://test",
            ) as ac:
                return await ac.request(method, url, **kwargs)

        return asyncio.run(_run())

    def get(self, url: str, **kwargs):
        return self._request("GET", url, **kwargs)

    def post(self, url: str, **kwargs):
        return self._request("POST", url, **kwargs)


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_b2.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    fernet_key = Fernet.generate_key().decode("utf-8")

    monkeypatch.setattr(settings, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(settings, "FERNET_KEY", fernet_key)
    monkeypatch.setattr(settings, "JWT_SECRET", "test-jwt-secret-b2")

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
    monkeypatch.setattr("backend.main.SessionLocal", TestingSessionLocal)

    with TestingSessionLocal() as db:
        hosp = Hospital(name="Hospital B2")
        db.add(hosp)
        db.flush()
        p1 = Patient(
            hospital_id=hosp.id,
            full_name="Patient One",
            date_of_birth=date(1985, 1, 1),
            sex="female",
        )
        p2 = Patient(
            hospital_id=hosp.id,
            full_name="Patient Two",
            date_of_birth=date(1990, 2, 2),
            sex="male",
        )
        db.add_all([p1, p2])
        db.flush()

        admin = User(
            username="admin_u",
            password_hash=hash_password("admin_pw"),
            role="admin",
            hospital_id=None,
            patient_id=None,
        )
        doctor = User(
            username="doctor_u",
            password_hash=hash_password("doctor_pw"),
            role="doctor",
            hospital_id=hosp.id,
            patient_id=None,
        )
        patient_user = User(
            username="patient_u",
            password_hash=hash_password("patient_pw"),
            role="patient",
            hospital_id=hosp.id,
            patient_id=p1.id,
        )
        db.add_all([admin, doctor, patient_user])
        db.commit()
        ids = {"p1": p1.id, "p2": p2.id, "hospital_id": hosp.id}

    yield SyncASGIClient(app), TestingSessionLocal, ids
    app.dependency_overrides.clear()


def _login(client: SyncASGIClient, username: str, password: str) -> str:
    resp = client.post("/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_login_success_and_failure_audit(env):
    client, session_factory, _ = env

    bad = client.post("/auth/login", json={"username": "doctor_u", "password": "wrong"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "unauthorized"

    token = _login(client, "doctor_u", "doctor_pw")
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["username"] == "doctor_u"
    assert me.json()["role"] == "doctor"

    with session_factory() as db:
        actions = [row.action for row in db.query(AuditLog).all()]
        assert "login_failed" in actions
        assert "login" in actions


def test_patient_role_blocked_from_doctor_routes_and_other_patients(env):
    client, session_factory, ids = env
    patient_token = _login(client, "patient_u", "patient_pw")
    headers = {"Authorization": f"Bearer {patient_token}"}

    # Blocked from doctor routes (403)
    assert client.get("/patients", headers=headers).status_code == 403
    assert (
        client.post(
            "/patients",
            headers=headers,
            json={"full_name": "X", "date_of_birth": "2000-01-01", "sex": "other"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/patients/{ids['p1']}/documents",
            headers=headers,
            files={"file": ("a.pdf", b"%PDF-1.4", "application/pdf")},
        ).status_code
        == 403
    )

    # Blocked from other patient (404 per contract)
    assert client.get(f"/patients/{ids['p2']}", headers=headers).status_code == 404
    assert (
        client.get(f"/patients/{ids['p2']}/documents", headers=headers).status_code == 404
    )

    # Allowed on own patient
    own = client.get(f"/patients/{ids['p1']}", headers=headers)
    assert own.status_code == 200
    assert own.json()["patient_id"] == ids["p1"]

    with session_factory() as db:
        denied_count = db.query(AuditLog).filter(AuditLog.action == "denied").count()
        assert denied_count >= 5


def test_doctor_upload_read_and_admin_audit_log(env):
    client, session_factory, ids = env
    doc_token = _login(client, "doctor_u", "doctor_pw")
    doc_headers = {"Authorization": f"Bearer {doc_token}"}

    up = client.post(
        f"/patients/{ids['p1']}/documents",
        headers=doc_headers,
        files={"file": ("lab.pdf", b"%PDF-1.4 test", "application/pdf")},
    )
    assert up.status_code == 202
    doc_id = up.json()["document_id"]

    # Doctor reads document
    assert client.get(f"/documents/{doc_id}", headers=doc_headers).status_code == 200

    # Doctor cannot access /audit-log or /users
    assert client.get("/audit-log", headers=doc_headers).status_code == 403
    assert (
        client.post(
            "/users",
            headers=doc_headers,
            json={"username": "x", "password": "p", "role": "doctor", "patient_id": None},
        ).status_code
        == 403
    )

    # Admin can read /audit-log and create users
    admin_token = _login(client, "admin_u", "admin_pw")
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    audit_resp = client.get("/audit-log", headers=admin_headers)
    assert audit_resp.status_code == 200
    assert audit_resp.json()["total"] > 0

    new_user = client.post(
        "/users",
        headers=admin_headers,
        json={
            "username": "new_doc",
            "password": "pw",
            "role": "doctor",
            "hospital_id": ids["hospital_id"],
            "patient_id": None,
        },
    )
    assert new_user.status_code == 201
    assert new_user.json()["username"] == "new_doc"
