import asyncio
from datetime import date
from io import BytesIO
import json
from pathlib import Path

from cryptography.fernet import Fernet
import fitz
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.auth import create_access_token, hash_password
from backend.config import settings
from backend.crypto import encrypt_bytes
from backend.db import Base, get_db
from backend.main import app
from backend.models import (
    AuditLog,
    Document,
    Hospital,
    LabResultRecord,
    Patient,
    Summary,
    User,
)
from backend.seed import seed


class SyncASGIClient:
    """Minimal synchronous wrapper around httpx.AsyncClient + ASGITransport."""

    def __init__(self, asgi_app):
        self._app = asgi_app

    def _req(self, method: str, url: str, **kwargs):
        async def _run():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self._app),
                base_url="http://test",
            ) as ac:
                return await ac.request(method, url, **kwargs)

        return asyncio.run(_run())

    def get(self, url: str, **kwargs):
        return self._req("GET", url, **kwargs)

    def post(self, url: str, **kwargs):
        return self._req("POST", url, **kwargs)

    def patch(self, url: str, **kwargs):
        return self._req("PATCH", url, **kwargs)


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def tenancy_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Set up two isolated hospitals, each with hospital_admin, doctor, patients, documents, items, and summary."""
    db_path = tmp_path / "test_tenancy.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    fernet_key = Fernet.generate_key().decode("utf-8")

    monkeypatch.setattr(settings, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(settings, "FERNET_KEY", fernet_key)
    monkeypatch.setattr(settings, "JWT_SECRET", "test-jwt-tenancy-secret-32-bytes!!")
    monkeypatch.setattr(settings, "LLM_MODEL", "mock-llm")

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

    pdf_doc = fitz.open()
    page = pdf_doc.new_page()
    page.insert_text((72, 72), "Hemoglobin 11.2 g/dL")
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    doc_a_enc = upload_dir / "doc_a.enc"
    doc_a_enc.write_bytes(encrypt_bytes(pdf_bytes))
    doc_b_enc = upload_dir / "doc_b.enc"
    doc_b_enc.write_bytes(encrypt_bytes(pdf_bytes))

    with TestingSessionLocal() as db:
        hosp_a = Hospital(name="Hospital Alpha")
        hosp_b = Hospital(name="Hospital Beta")
        db.add_all([hosp_a, hosp_b])
        db.flush()

        pat_a1 = Patient(
            hospital_id=hosp_a.id,
            full_name="Alpha Patient One",
            date_of_birth=date(1985, 3, 12),
            sex="female",
        )
        pat_a2 = Patient(
            hospital_id=hosp_a.id,
            full_name="Alpha Patient Two",
            date_of_birth=date(1988, 6, 10),
            sex="male",
        )
        pat_b1 = Patient(
            hospital_id=hosp_b.id,
            full_name="Beta Patient One",
            date_of_birth=date(1979, 9, 1),
            sex="male",
        )
        db.add_all([pat_a1, pat_a2, pat_b1])
        db.flush()

        doc_a = Document(
            patient_id=pat_a1.id,
            filename="alpha.pdf",
            stored_path=str(doc_a_enc),
            sha256="sha-alpha",
            page_count=1,
            doc_type="lab_report",
            status="done",
        )
        doc_b = Document(
            patient_id=pat_b1.id,
            filename="beta.pdf",
            stored_path=str(doc_b_enc),
            sha256="sha-beta",
            page_count=1,
            doc_type="lab_report",
            status="done",
        )
        db.add_all([doc_a, doc_b])
        db.flush()

        lab_a = LabResultRecord(
            patient_id=pat_a1.id,
            document_id=doc_a.id,
            test_name="Hemoglobin",
            loinc_code="718-7",
            value=11.0,
            unit="g/dL",
            ref_low=12.0,
            ref_high=15.5,
            collected_on=date(2026, 1, 10),
            confidence=0.65,
            source_page=1,
            review_status="unreviewed",
        )
        lab_b = LabResultRecord(
            patient_id=pat_b1.id,
            document_id=doc_b.id,
            test_name="Hemoglobin",
            loinc_code="718-7",
            value=10.5,
            unit="g/dL",
            ref_low=12.0,
            ref_high=15.5,
            collected_on=date(2026, 1, 12),
            confidence=0.60,
            source_page=1,
            review_status="unreviewed",
        )
        db.add_all([lab_a, lab_b])
        db.flush()

        sum_a = Summary(
            patient_id=pat_a1.id,
            model="mock-llm",
            sentences=[{"text": "Alpha lab summary.", "cites": [lab_a.id]}],
        )
        sum_b = Summary(
            patient_id=pat_b1.id,
            model="mock-llm",
            sentences=[{"text": "Beta lab summary.", "cites": [lab_b.id]}],
        )
        db.add_all([sum_a, sum_b])

        sys_admin = User(
            username="sys_admin",
            password_hash=hash_password("pw"),
            role="admin",
            hospital_id=None,
            patient_id=None,
        )
        hadmin_a = User(
            username="hadmin_a",
            password_hash=hash_password("pw"),
            role="hospital_admin",
            hospital_id=hosp_a.id,
            patient_id=None,
        )
        hadmin_b = User(
            username="hadmin_b",
            password_hash=hash_password("pw"),
            role="hospital_admin",
            hospital_id=hosp_b.id,
            patient_id=None,
        )
        doc_user_a = User(
            username="doc_a",
            password_hash=hash_password("pw"),
            role="doctor",
            hospital_id=hosp_a.id,
            patient_id=None,
        )
        doc_user_b = User(
            username="doc_b",
            password_hash=hash_password("pw"),
            role="doctor",
            hospital_id=hosp_b.id,
            patient_id=None,
        )
        pat_user_a = User(
            username="pat_a",
            password_hash=hash_password("pw"),
            role="patient",
            hospital_id=hosp_a.id,
            patient_id=pat_a1.id,
        )
        db.add_all([sys_admin, hadmin_a, hadmin_b, doc_user_a, doc_user_b, pat_user_a])
        db.commit()
        for u in (sys_admin, hadmin_a, hadmin_b, doc_user_a, doc_user_b, pat_user_a):
            db.refresh(u)

        ctx = {
            "hosp_a_id": hosp_a.id,
            "hosp_a_name": hosp_a.name,
            "hosp_b_id": hosp_b.id,
            "hosp_b_name": hosp_b.name,
            "pat_a1_id": pat_a1.id,
            "pat_a2_id": pat_a2.id,
            "pat_b1_id": pat_b1.id,
            "doc_a_id": doc_a.id,
            "doc_b_id": doc_b.id,
            "lab_a_id": lab_a.id,
            "lab_b_id": lab_b.id,
            "tokens": {
                "admin": create_access_token(sys_admin),
                "hadmin_a": create_access_token(hadmin_a),
                "hadmin_b": create_access_token(hadmin_b),
                "doc_a": create_access_token(doc_user_a),
                "doc_b": create_access_token(doc_user_b),
                "pat_a": create_access_token(pat_user_a),
            },
            "user_ids": {
                "admin": sys_admin.id,
                "hadmin_a": hadmin_a.id,
                "hadmin_b": hadmin_b.id,
                "doc_a": doc_user_a.id,
                "doc_b": doc_user_b.id,
                "pat_a": pat_user_a.id,
            },
        }

    yield SyncASGIClient(app), TestingSessionLocal, ctx
    app.dependency_overrides.clear()


def test_hospitals_endpoints_admin_only(tenancy_env):
    client, _, ctx = tenancy_env
    tok = ctx["tokens"]

    # Non-admin roles get 403 on GET and POST /hospitals
    for role_key in ("hadmin_a", "doc_a", "pat_a"):
        assert client.get("/hospitals", headers=_hdr(tok[role_key])).status_code == 403
        assert (
            client.post(
                "/hospitals",
                headers=_hdr(tok[role_key]),
                json={"name": f"Blocked Hospital {role_key}"},
            ).status_code
            == 403
        )

    # Admin can list and create hospitals
    list_resp = client.get("/hospitals", headers=_hdr(tok["admin"]))
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 2
    assert {h["name"] for h in list_resp.json()["items"]} == {
        "Hospital Alpha",
        "Hospital Beta",
    }

    create_resp = client.post(
        "/hospitals",
        headers=_hdr(tok["admin"]),
        json={"name": "Hospital Gamma"},
    )
    assert create_resp.status_code == 201
    assert create_resp.json()["name"] == "Hospital Gamma"
    assert "hospital_id" in create_resp.json()

    # Duplicate name returns 409
    dup_resp = client.post(
        "/hospitals",
        headers=_hdr(tok["admin"]),
        json={"name": "Hospital Gamma"},
    )
    assert dup_resp.status_code == 409


def test_auth_login_and_me_include_hospital_fields(tenancy_env):
    client, _, ctx = tenancy_env

    for username, expected_role, expected_hosp_id, expected_hosp_name in (
        ("sys_admin", "admin", None, None),
        ("hadmin_a", "hospital_admin", ctx["hosp_a_id"], ctx["hosp_a_name"]),
        ("doc_a", "doctor", ctx["hosp_a_id"], ctx["hosp_a_name"]),
        ("pat_a", "patient", ctx["hosp_a_id"], ctx["hosp_a_name"]),
    ):
        login_resp = client.post(
            "/auth/login", json={"username": username, "password": "pw"}
        )
        assert login_resp.status_code == 200
        ldata = login_resp.json()
        assert ldata["role"] == expected_role
        assert ldata["hospital_id"] == expected_hosp_id
        assert ldata["hospital_name"] == expected_hosp_name

        me_resp = client.get("/auth/me", headers=_hdr(ldata["access_token"]))
        assert me_resp.status_code == 200
        mdata = me_resp.json()
        assert mdata["role"] == expected_role
        assert mdata["hospital_id"] == expected_hosp_id
        assert mdata["hospital_name"] == expected_hosp_name


def test_doctor_a_cannot_access_hospital_b_patient_across_all_endpoints(
    tenancy_env, monkeypatch: pytest.MonkeyPatch
):
    client, session_factory, ctx = tenancy_env
    doc_a_hdr = _hdr(ctx["tokens"]["doc_a"])
    pat_b = ctx["pat_b1_id"]
    doc_b = ctx["doc_b_id"]
    lab_b = ctx["lab_b_id"]

    monkeypatch.setattr("backend.summary.generate_json", lambda *a, **kw: '{"sentences": []}')

    # Every patient/document/item-scoped endpoint on Hospital B's patient must return 404
    blocked_calls = [
        client.get(f"/patients/{pat_b}", headers=doc_a_hdr),
        client.get(f"/patients/{pat_b}/documents", headers=doc_a_hdr),
        client.post(
            f"/patients/{pat_b}/documents",
            headers=doc_a_hdr,
            files={"file": ("blocked.pdf", b"%PDF-1.4 content", "application/pdf")},
        ),
        client.get(f"/documents/{doc_b}", headers=doc_a_hdr),
        client.get(f"/documents/{doc_b}/pages/1/image", headers=doc_a_hdr),
        client.get(f"/patients/{pat_b}/timeline", headers=doc_a_hdr),
        client.get(f"/patients/{pat_b}/labs/tests", headers=doc_a_hdr),
        client.get(f"/patients/{pat_b}/labs/trend?key=718-7", headers=doc_a_hdr),
        client.get(f"/patients/{pat_b}/alerts", headers=doc_a_hdr),
        client.post(f"/patients/{pat_b}/summary", headers=doc_a_hdr),
        client.get(f"/patients/{pat_b}/summary", headers=doc_a_hdr),
        client.get(f"/review-queue?patient_id={pat_b}", headers=doc_a_hdr),
        client.patch(
            f"/items/{lab_b}/review",
            headers=doc_a_hdr,
            json={"action": "confirm"},
        ),
        client.get(f"/items/{lab_b}/history", headers=doc_a_hdr),
    ]
    for resp in blocked_calls:
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text}"

    # Unfiltered GET /review-queue returns only Hospital A items (never Hospital B's item)
    rq = client.get("/review-queue", headers=doc_a_hdr)
    assert rq.status_code == 200
    rq_item_ids = [it["item_id"] for it in rq.json()["items"]]
    assert ctx["lab_a_id"] in rq_item_ids
    assert lab_b not in rq_item_ids

    # hospital_admin of A is likewise blocked from Hospital B's patient with 404
    hadmin_a_hdr = _hdr(ctx["tokens"]["hadmin_a"])
    assert client.get(f"/patients/{pat_b}", headers=hadmin_a_hdr).status_code == 404
    assert client.get(f"/patients/{pat_b}/timeline", headers=hadmin_a_hdr).status_code == 404

    # Denied audit rows were written for Doctor A with Hospital A's hospital_id
    with session_factory() as db:
        denied_rows = (
            db.query(AuditLog)
            .filter(AuditLog.user_id == ctx["user_ids"]["doc_a"], AuditLog.action == "denied")
            .all()
        )
        assert len(denied_rows) >= len(blocked_calls)
        assert all(row.hospital_id == ctx["hosp_a_id"] for row in denied_rows)


def test_list_and_create_patients_scoping(tenancy_env):
    client, _, ctx = tenancy_env
    tok = ctx["tokens"]

    # GET /patients for Hospital A doctor never lists Hospital B patients
    list_a = client.get("/patients", headers=_hdr(tok["doc_a"]))
    assert list_a.status_code == 200
    ids_a = {p["patient_id"] for p in list_a.json()["items"]}
    assert ids_a == {ctx["pat_a1_id"], ctx["pat_a2_id"]}
    assert ctx["pat_b1_id"] not in ids_a

    # GET /patients for Hospital B doctor never lists Hospital A patients
    list_b = client.get("/patients", headers=_hdr(tok["doc_b"]))
    assert list_b.status_code == 200
    ids_b = {p["patient_id"] for p in list_b.json()["items"]}
    assert ids_b == {ctx["pat_b1_id"]}

    # GET /patients for admin lists both hospitals
    list_admin = client.get("/patients", headers=_hdr(tok["admin"]))
    assert list_admin.status_code == 200
    assert {p["patient_id"] for p in list_admin.json()["items"]} == {
        ctx["pat_a1_id"],
        ctx["pat_a2_id"],
        ctx["pat_b1_id"],
    }

    # POST /patients as doctor sets hospital_id from caller's hospital
    doc_create = client.post(
        "/patients",
        headers=_hdr(tok["doc_a"]),
        json={"full_name": "Created By Doc A", "date_of_birth": "1992-01-01", "sex": "other"},
    )
    assert doc_create.status_code == 201
    assert doc_create.json()["hospital_id"] == ctx["hosp_a_id"]

    # Doctor cannot pass another hospital's id
    cross_create = client.post(
        "/patients",
        headers=_hdr(tok["doc_a"]),
        json={
            "full_name": "Cross",
            "date_of_birth": "1992-01-01",
            "sex": "other",
            "hospital_id": ctx["hosp_b_id"],
        },
    )
    assert cross_create.status_code == 403

    # Admin must pass hospital_id on POST /patients
    admin_missing = client.post(
        "/patients",
        headers=_hdr(tok["admin"]),
        json={"full_name": "Missing Hosp", "date_of_birth": "1992-01-01", "sex": "other"},
    )
    assert admin_missing.status_code == 422

    admin_ok = client.post(
        "/patients",
        headers=_hdr(tok["admin"]),
        json={
            "full_name": "Admin Created B",
            "date_of_birth": "1992-01-01",
            "sex": "other",
            "hospital_id": ctx["hosp_b_id"],
        },
    )
    assert admin_ok.status_code == 201
    assert admin_ok.json()["hospital_id"] == ctx["hosp_b_id"]


def test_hospital_admin_audit_log_sees_only_own_hospital_actors(tenancy_env):
    client, _, ctx = tenancy_env
    tok = ctx["tokens"]

    # Produce audit activity in A, in B, by system admin, and unknown-user login failure
    assert client.get(f"/patients/{ctx['pat_a1_id']}", headers=_hdr(tok["doc_a"])).status_code == 200
    assert client.get(f"/patients/{ctx['pat_b1_id']}", headers=_hdr(tok["doc_b"])).status_code == 200
    assert client.get("/hospitals", headers=_hdr(tok["admin"])).status_code == 200
    assert client.get(f"/patients/{ctx['pat_a1_id']}", headers=_hdr(tok["admin"])).status_code == 200
    assert (
        client.post("/auth/login", json={"username": "nonexistent_user", "password": "bad"}).status_code
        == 401
    )

    # hospital_admin of A sees only rows where actor belongs to Hospital A
    audit_a = client.get("/audit-log?limit=200", headers=_hdr(tok["hadmin_a"]))
    assert audit_a.status_code == 200
    rows_a = audit_a.json()["items"]
    assert len(rows_a) > 0
    hosp_a_actors = {ctx["user_ids"]["hadmin_a"], ctx["user_ids"]["doc_a"], ctx["user_ids"]["pat_a"]}
    for row in rows_a:
        assert "hospital_id" in row
        assert row["hospital_id"] == ctx["hosp_a_id"]
        assert row["user_id"] in hosp_a_actors

    # admin sees rows across A, B, and system actions
    audit_admin = client.get("/audit-log?limit=200", headers=_hdr(tok["admin"]))
    assert audit_admin.status_code == 200
    seen_users = {row["user_id"] for row in audit_admin.json()["items"]}
    assert ctx["user_ids"]["doc_a"] in seen_users
    assert ctx["user_ids"]["doc_b"] in seen_users
    assert None in seen_users


def test_user_creation_rbac_and_hospital_validation(tenancy_env):
    client, _, ctx = tenancy_env
    tok = ctx["tokens"]

    # GET /users must not exist
    assert client.get("/users", headers=_hdr(tok["admin"])).status_code in (404, 405)

    # hospital_admin of A can create doctor and patient in A
    ok_doc = client.post(
        "/users",
        headers=_hdr(tok["hadmin_a"]),
        json={
            "username": "new_doc_a",
            "password": "pw",
            "role": "doctor",
            "hospital_id": ctx["hosp_a_id"],
            "patient_id": None,
        },
    )
    assert ok_doc.status_code == 201
    assert ok_doc.json()["hospital_id"] == ctx["hosp_a_id"]

    ok_pat = client.post(
        "/users",
        headers=_hdr(tok["hadmin_a"]),
        json={
            "username": "new_pat_a",
            "password": "pw",
            "role": "patient",
            "hospital_id": ctx["hosp_a_id"],
            "patient_id": ctx["pat_a2_id"],
        },
    )
    assert ok_pat.status_code == 201
    assert ok_pat.json()["patient_id"] == ctx["pat_a2_id"]

    # hospital_admin of A CANNOT create user in B
    cross_user = client.post(
        "/users",
        headers=_hdr(tok["hadmin_a"]),
        json={
            "username": "bad_doc_b",
            "password": "pw",
            "role": "doctor",
            "hospital_id": ctx["hosp_b_id"],
            "patient_id": None,
        },
    )
    assert cross_user.status_code == 403

    # hospital_admin of A CANNOT create admin or hospital_admin
    for forbidden_role, hid in (("admin", None), ("hospital_admin", ctx["hosp_a_id"])):
        r = client.post(
            "/users",
            headers=_hdr(tok["hadmin_a"]),
            json={
                "username": f"bad_{forbidden_role}",
                "password": "pw",
                "role": forbidden_role,
                "hospital_id": hid,
                "patient_id": None,
            },
        )
        assert r.status_code == 403

    # Admin can create any role; validation enforces hospital_id rules
    bad_admin = client.post(
        "/users",
        headers=_hdr(tok["admin"]),
        json={
            "username": "admin_with_hosp",
            "password": "pw",
            "role": "admin",
            "hospital_id": ctx["hosp_a_id"],
            "patient_id": None,
        },
    )
    assert bad_admin.status_code == 422

    missing_hosp = client.post(
        "/users",
        headers=_hdr(tok["admin"]),
        json={
            "username": "doc_no_hosp",
            "password": "pw",
            "role": "doctor",
            "hospital_id": None,
            "patient_id": None,
        },
    )
    assert missing_hosp.status_code == 422

    cross_pat_link = client.post(
        "/users",
        headers=_hdr(tok["admin"]),
        json={
            "username": "mismatch_pat",
            "password": "pw",
            "role": "patient",
            "hospital_id": ctx["hosp_a_id"],
            "patient_id": ctx["pat_b1_id"],
        },
    )
    assert cross_pat_link.status_code == 422

    good_hadmin = client.post(
        "/users",
        headers=_hdr(tok["admin"]),
        json={
            "username": "hadmin_b2",
            "password": "pw",
            "role": "hospital_admin",
            "hospital_id": ctx["hosp_b_id"],
            "patient_id": None,
        },
    )
    assert good_hadmin.status_code == 201
    assert good_hadmin.json()["role"] == "hospital_admin"


def test_patient_role_and_system_admin_cross_hospital_reads(tenancy_env):
    client, _, ctx = tenancy_env
    tok = ctx["tokens"]

    # Patient A reads own patient, timeline, alerts, summary -> 200
    assert client.get(f"/patients/{ctx['pat_a1_id']}", headers=_hdr(tok["pat_a"])).status_code == 200
    assert (
        client.get(f"/patients/{ctx['pat_a1_id']}/timeline", headers=_hdr(tok["pat_a"])).status_code
        == 200
    )

    # Patient A cannot read other patient in same hospital OR patient in Hospital B -> 404
    assert client.get(f"/patients/{ctx['pat_a2_id']}", headers=_hdr(tok["pat_a"])).status_code == 404
    assert client.get(f"/patients/{ctx['pat_b1_id']}", headers=_hdr(tok["pat_a"])).status_code == 404
    assert (
        client.get(f"/patients/{ctx['pat_b1_id']}/timeline", headers=_hdr(tok["pat_a"])).status_code
        == 404
    )
    assert client.get(f"/documents/{ctx['doc_b_id']}", headers=_hdr(tok["pat_a"])).status_code == 404

    # System admin can read BOTH Hospital A and Hospital B records
    for pid, did in ((ctx["pat_a1_id"], ctx["doc_a_id"]), (ctx["pat_b1_id"], ctx["doc_b_id"])):
        assert client.get(f"/patients/{pid}", headers=_hdr(tok["admin"])).status_code == 200
        assert client.get(f"/patients/{pid}/timeline", headers=_hdr(tok["admin"])).status_code == 200
        assert client.get(f"/patients/{pid}/alerts", headers=_hdr(tok["admin"])).status_code == 200
        assert (
            client.get(f"/patients/{pid}/labs/trend?key=718-7", headers=_hdr(tok["admin"])).status_code
            == 200
        )
        assert client.get(f"/patients/{pid}/summary", headers=_hdr(tok["admin"])).status_code == 200
        assert (
            client.get(f"/documents/{did}/pages/1/image", headers=_hdr(tok["admin"])).status_code == 200
        )


def test_seed_creates_two_hospitals_and_all_roles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
):
    db_path = tmp_path / "seed_test.db"
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr("backend.db.engine", engine)
    monkeypatch.setattr("backend.db.SessionLocal", TestingSessionLocal)
    monkeypatch.setattr("backend.seed.SessionLocal", TestingSessionLocal)

    seed()
    out = capsys.readouterr().out
    assert "Metro General Hospital" in out
    assert "City Heart Institute" in out

    with TestingSessionLocal() as db:
        hospitals = db.query(Hospital).all()
        assert len(hospitals) == 2

        for hosp in hospitals:
            assert (
                db.query(User)
                .filter(User.hospital_id == hosp.id, User.role == "hospital_admin")
                .count()
                == 1
            )
            assert (
                db.query(User)
                .filter(User.hospital_id == hosp.id, User.role == "doctor")
                .count()
                == 1
            )
            assert db.query(Patient).filter(Patient.hospital_id == hosp.id).count() >= 2

        sys_admins = db.query(User).filter(User.role == "admin").all()
        assert len(sys_admins) == 1
        assert sys_admins[0].hospital_id is None

        pat_users = db.query(User).filter(User.role == "patient").all()
        assert len(pat_users) == 1
        assert pat_users[0].patient_id is not None
        assert pat_users[0].hospital_id is not None
