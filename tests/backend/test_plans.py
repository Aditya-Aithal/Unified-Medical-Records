import asyncio
from datetime import date
from io import BytesIO
import json
from pathlib import Path

from cryptography.fernet import Fernet
import httpx
from PIL import Image
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.auth import create_access_token, hash_password
from backend.config import settings
from backend.db import Base, get_db
from backend.main import app
from backend.models import AuditLog, Hospital, Patient, User

ANN = [{"id": "a1", "type": "rect", "x1": 0.1, "y1": 0.2, "x2": 0.5, "y2": 0.6, "label": "Left kidney stone"}]


def _png() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (8, 8), "gray").save(buf, format="PNG")
    return buf.getvalue()


class Client:
    def __init__(self, token: str):
        self.headers = {"Authorization": f"Bearer {token}"}

    def req(self, method: str, url: str, **kw):
        async def run():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as ac:
                return await ac.request(method, url, headers=self.headers, **kw)

        return asyncio.run(run())

    def create(self, pid: str, publish: bool = False, **over):
        data = {"procedure_name": "Pyelolithotomy", "description": "We remove the stone.",
                "annotations": json.dumps(ANN), "publish": str(publish).lower(), **over}
        return self.req("POST", f"/patients/{pid}/plans", data=data,
                        files={"file": ("kidney.png", _png(), "image/png")})


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "JWT_SECRET", "test-jwt-secret-plans-32-bytes-long!")
    monkeypatch.setattr(settings, "FERNET_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path / "up")
    engine = create_engine(f"sqlite:///{tmp_path/'t.db'}", connect_args={"check_same_thread": False})
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    with Session() as db:
        ha, hb = Hospital(name="A"), Hospital(name="B")
        db.add_all([ha, hb])
        db.flush()
        p1 = Patient(hospital_id=ha.id, full_name="P One", date_of_birth=date(1980, 1, 1), sex="male")
        p2 = Patient(hospital_id=ha.id, full_name="P Two", date_of_birth=date(1981, 1, 1), sex="male")
        db.add_all([p1, p2])
        db.flush()
        users = {
            "doc_a": User(username="doc_a", password_hash=hash_password("x"), role="doctor", hospital_id=ha.id),
            "doc_b": User(username="doc_b", password_hash=hash_password("x"), role="doctor", hospital_id=hb.id),
            "pat1": User(username="pat1", password_hash=hash_password("x"), role="patient", hospital_id=ha.id, patient_id=p1.id),
            "pat2": User(username="pat2", password_hash=hash_password("x"), role="patient", hospital_id=ha.id, patient_id=p2.id),
        }
        db.add_all(users.values())
        db.commit()
        clients = {k: Client(create_access_token(u)) for k, u in users.items()}
        ids = {"p1": p1.id, "p2": p2.id}
    yield clients, ids, Session
    app.dependency_overrides.clear()


def test_draft_hidden_from_patient_until_published(env):
    c, ids, _ = env
    r = c["doc_a"].create(ids["p1"])
    assert r.status_code == 201, r.text
    plan = r.json()
    assert plan["status"] == "draft" and plan["annotations"][0]["label"] == "Left kidney stone"

    assert c["pat1"].req("GET", f"/patients/{ids['p1']}/plans").json()["total"] == 0
    assert c["pat1"].req("GET", f"/plans/{plan['plan_id']}").status_code == 404
    assert c["pat1"].req("GET", f"/plans/{plan['plan_id']}/image").status_code == 404
    assert c["doc_a"].req("GET", f"/patients/{ids['p1']}/plans").json()["total"] == 1

    r = c["doc_a"].req("PUT", f"/plans/{plan['plan_id']}", json={"status": "published"})
    assert r.status_code == 200 and r.json()["status"] == "published"
    assert c["pat1"].req("GET", f"/patients/{ids['p1']}/plans").json()["total"] == 1
    img = c["pat1"].req("GET", f"/plans/{plan['plan_id']}/image")
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"
    assert img.content == _png()


def test_scan_stored_encrypted(env):
    c, ids, _ = env
    c["doc_a"].create(ids["p1"])
    files = list(settings.UPLOAD_DIR.glob("plan_*.enc"))
    assert len(files) == 1 and files[0].read_bytes() != _png()


def test_other_patient_and_other_hospital_blocked(env):
    c, ids, _ = env
    plan = c["doc_a"].create(ids["p1"], publish=True).json()
    pid = plan["plan_id"]
    assert c["pat2"].req("GET", f"/plans/{pid}").status_code == 404
    assert c["pat2"].req("POST", f"/plans/{pid}/ask", json={"question": "hi"}).status_code == 404
    assert c["doc_b"].req("GET", f"/plans/{pid}").status_code == 404
    assert c["doc_b"].req("GET", f"/patients/{ids['p1']}/plans").status_code == 404


def test_patient_cannot_write(env):
    c, ids, _ = env
    assert c["pat1"].create(ids["p1"]).status_code == 403
    plan = c["doc_a"].create(ids["p1"], publish=True).json()
    assert c["pat1"].req("PUT", f"/plans/{plan['plan_id']}", json={"status": "draft"}).status_code == 403


def test_validation(env):
    c, ids, _ = env
    bad = [{**ANN[0], "x2": 1.5}]
    assert c["doc_a"].create(ids["p1"], annotations=json.dumps(bad)).status_code == 422
    assert c["doc_a"].create(ids["p1"], annotations="not json").status_code == 422
    assert c["doc_a"].create(ids["p1"], procedure_name="   ").status_code == 422
    r = c["doc_a"].req("POST", f"/patients/{ids['p1']}/plans",
                       data={"procedure_name": "x"}, files={"file": ("a.png", b"not an image", "image/png")})
    assert r.status_code == 422
    r = c["doc_a"].req("POST", f"/patients/{ids['p1']}/plans",
                       data={"procedure_name": "x"}, files={"file": ("a.pdf", b"%PDF", "application/pdf")})
    assert r.status_code == 415


def test_ask_is_grounded_and_audited(env, monkeypatch: pytest.MonkeyPatch):
    c, ids, Session = env
    plan = c["doc_a"].create(ids["p1"], publish=True).json()
    seen = {}

    def fake(prompt: str, temperature: float = 0.1) -> str:
        seen["prompt"] = prompt
        return json.dumps({"answer": "They remove the stone."})

    monkeypatch.setattr("backend.plans.generate_json", fake)
    r = c["pat1"].req("POST", f"/plans/{plan['plan_id']}/ask",
                      json={"question": "What happens?", "history": [{"role": "user", "text": "hello"}]})
    assert r.status_code == 200 and r.json()["answer"] == "They remove the stone."
    assert "Pyelolithotomy" in seen["prompt"] and "Left kidney stone" in seen["prompt"]
    assert "general medical knowledge" in seen["prompt"]
    with Session() as db:
        rows = db.query(AuditLog).filter(AuditLog.action == "ask").all()
        assert len(rows) == 1 and "What happens" not in (rows[0].detail or "")


def test_ask_llm_failure_is_503_and_input_limits(env, monkeypatch: pytest.MonkeyPatch):
    c, ids, _ = env
    pid = c["doc_a"].create(ids["p1"], publish=True).json()["plan_id"]

    def boom(prompt: str, temperature: float = 0.1) -> str:
        raise RuntimeError("down")

    monkeypatch.setattr("backend.plans.generate_json", boom)
    assert c["pat1"].req("POST", f"/plans/{pid}/ask", json={"question": "q"}).status_code == 503
    assert c["pat1"].req("POST", f"/plans/{pid}/ask", json={"question": "x" * 501}).status_code == 422
    assert c["pat1"].req("POST", f"/plans/{pid}/ask", json={"question": ""}).status_code == 422
