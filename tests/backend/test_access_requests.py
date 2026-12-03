import asyncio
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
from unittest.mock import patch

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
from backend.models import (
    AccessRequest,
    AuditLog,
    Document,
    Hospital,
    LabResultRecord,
    Patient,
    Summary,
    User,
)
from schemas import ExtractionError, ExtractionResult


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


def _make_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    raw = doc.tobytes()
    doc.close()
    return raw


def _make_png_bytes() -> bytes:
    img = Image.new("RGB", (120, 60), color=(240, 244, 248))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def access_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Set up two hospitals, doctors, hospital_admins, patient users, and clinical data."""
    db_path = tmp_path / "test_access_requests.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    fernet_key = Fernet.generate_key().decode("utf-8")

    monkeypatch.setattr(settings, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(settings, "FERNET_KEY", fernet_key)
    monkeypatch.setattr(settings, "JWT_SECRET", "test-jwt-access-secret-32-bytes!!")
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

    doc_a_enc = upload_dir / "alpha_lab.enc"
    doc_a_enc.write_bytes(encrypt_bytes(_make_pdf_bytes("Hemoglobin 11.2 g/dL")))

    with TestingSessionLocal() as db:
        hosp_a = Hospital(name="St. Jude General")
        hosp_b = Hospital(name="Metro City Care")
        db.add_all([hosp_a, hosp_b])
        db.flush()

        pat_a1 = Patient(
            hospital_id=hosp_a.id,
            full_name="Meera Krishnan",
            date_of_birth=date(1985, 3, 12),
            sex="female",
            external_id="MRN-1001",
        )
        pat_a2 = Patient(
            hospital_id=hosp_a.id,
            full_name="Rohan Kapoor",
            date_of_birth=date(1978, 11, 2),
            sex="male",
            external_id="MRN-1002",
        )
        db.add_all([pat_a1, pat_a2])
        db.flush()

        doc_a = Document(
            patient_id=pat_a1.id,
            filename="meera_lab.pdf",
            stored_path=str(doc_a_enc),
            sha256="sha-meera-1",
            page_count=1,
            doc_type="lab_report",
            status="done",
        )
        db.add(doc_a)
        db.flush()

        lab_a = LabResultRecord(
            patient_id=pat_a1.id,
            document_id=doc_a.id,
            test_name="Hemoglobin",
            loinc_code="718-7",
            value=11.2,
            unit="g/dL",
            ref_low=12.0,
            ref_high=15.5,
            collected_on=date(2026, 2, 1),
            confidence=0.9,
            source_page=1,
            review_status="unreviewed",
        )
        db.add(lab_a)
        db.flush()

        sum_a = Summary(
            patient_id=pat_a1.id,
            model="mock-llm",
            sentences=[{"text": "Low hemoglobin noted.", "cites": [lab_a.id]}],
        )
        db.add(sum_a)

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
        doc_a_user = User(
            username="doc_a",
            password_hash=hash_password("pw"),
            role="doctor",
            hospital_id=hosp_a.id,
            patient_id=None,
        )
        doc_b_user = User(
            username="doc_b",
            password_hash=hash_password("pw"),
            role="doctor",
            hospital_id=hosp_b.id,
            patient_id=None,
        )
        doc_b2_user = User(
            username="doc_b2",
            password_hash=hash_password("pw"),
            role="doctor",
            hospital_id=hosp_b.id,
            patient_id=None,
        )
        pat_a1_user = User(
            username="pat_meera",
            password_hash=hash_password("pw"),
            role="patient",
            hospital_id=hosp_a.id,
            patient_id=pat_a1.id,
        )
        pat_a2_user = User(
            username="pat_rohan",
            password_hash=hash_password("pw"),
            role="patient",
            hospital_id=hosp_a.id,
            patient_id=pat_a2.id,
        )
        db.add_all(
            [
                sys_admin,
                hadmin_a,
                hadmin_b,
                doc_a_user,
                doc_b_user,
                doc_b2_user,
                pat_a1_user,
                pat_a2_user,
            ]
        )
        db.commit()
        for u in (
            sys_admin,
            hadmin_a,
            hadmin_b,
            doc_a_user,
            doc_b_user,
            doc_b2_user,
            pat_a1_user,
            pat_a2_user,
        ):
            db.refresh(u)

        ctx = {
            "client": SyncASGIClient(app),
            "SessionLocal": TestingSessionLocal,
            "hosp_a_id": hosp_a.id,
            "hosp_b_id": hosp_b.id,
            "pat_a1_id": pat_a1.id,
            "pat_a2_id": pat_a2.id,
            "doc_a_id": doc_a.id,
            "lab_a_id": lab_a.id,
            "tokens": {
                "admin": create_access_token(sys_admin),
                "hadmin_a": create_access_token(hadmin_a),
                "hadmin_b": create_access_token(hadmin_b),
                "doc_a": create_access_token(doc_a_user),
                "doc_b": create_access_token(doc_b_user),
                "doc_b2": create_access_token(doc_b2_user),
                "pat_a1": create_access_token(pat_a1_user),
                "pat_a2": create_access_token(pat_a2_user),
            },
            "user_ids": {
                "doc_b": doc_b_user.id,
                "pat_a1": pat_a1_user.id,
            },
        }

    try:
        yield ctx
    finally:
        app.dependency_overrides.clear()


def test_unmatched_request_does_not_leak_and_never_reaches_approver(access_env):
    client = access_env["client"]
    tokens = access_env["tokens"]
    SessionLocal = access_env["SessionLocal"]

    resp_unmatched = client.post(
        "/access-requests",
        headers=_hdr(tokens["doc_b"]),
        data={
            "full_name": "Unknown Person",
            "date_of_birth": "1999-01-01",
            "reason": "Emergency consult",
        },
    )
    resp_matched = client.post(
        "/access-requests",
        headers=_hdr(tokens["doc_b"]),
        data={
            "full_name": "  meera   krishnan ",
            "date_of_birth": "1985-03-12",
            "reason": "Cardiology referral",
        },
    )

    assert resp_unmatched.status_code == 202
    assert resp_matched.status_code == 202
    unmatched_body = resp_unmatched.json()
    matched_body = resp_matched.json()
    assert set(unmatched_body.keys()) == {"request_id", "status"}
    assert set(matched_body.keys()) == {"request_id", "status"}
    assert unmatched_body["status"] == "pending"
    assert matched_body["status"] == "pending"

    with SessionLocal() as db:
        unmatched_row = db.get(AccessRequest, unmatched_body["request_id"])
        matched_row = db.get(AccessRequest, matched_body["request_id"])
        assert unmatched_row is not None and unmatched_row.patient_id is None
        assert matched_row is not None and matched_row.patient_id == access_env["pat_a1_id"]

    # Unmatched request must never appear in any approver's incoming queue.
    for role_key in ("pat_a1", "hadmin_a", "hadmin_b", "admin"):
        incoming = client.get("/access-requests/incoming", headers=_hdr(tokens[role_key]))
        assert incoming.status_code == 200
        ids = {item["request_id"] for item in incoming.json()["items"]}
        assert unmatched_body["request_id"] not in ids
        if role_key in ("pat_a1", "hadmin_a", "admin"):
            assert matched_body["request_id"] in ids
        else:
            assert matched_body["request_id"] not in ids

    # Outgoing queue must never leak patient_id while pending.
    mine = client.get("/access-requests/mine", headers=_hdr(tokens["doc_b"]))
    assert mine.status_code == 200
    by_id = {item["request_id"]: item for item in mine.json()["items"]}
    assert by_id[unmatched_body["request_id"]]["patient_id"] is None
    assert by_id[matched_body["request_id"]]["patient_id"] is None

    # Hospital A doctor cannot see Hospital B outgoing requests.
    mine_a = client.get("/access-requests/mine", headers=_hdr(tokens["doc_a"]))
    assert mine_a.status_code == 200
    assert mine_a.json()["items"] == []


def test_ai_check_with_proof_and_fallback_paths(access_env):
    client = access_env["client"]
    tokens = access_env["tokens"]
    SessionLocal = access_env["SessionLocal"]

    good_extract = ExtractionResult(
        doc_type="other",
        raw_text="Referral slip for Meera Krishnan DOB 12/03/1985 ID MRN-1001",
    )
    llm_prompts: list[str] = []

    def fake_llm(prompt: str, temperature: float = 0.1) -> str:
        llm_prompts.append(prompt)
        return json.dumps(
            {"notes": "Submitted document fields align with request metadata. Advisory only."}
        )

    pdf_bytes = _make_pdf_bytes("Meera Krishnan")
    with (
        patch("backend.access_requests.extract", return_value=good_extract),
        patch("backend.access_requests.generate_json", side_effect=fake_llm),
    ):
        resp_ok = client.post(
            "/access-requests",
            headers=_hdr(tokens["doc_b"]),
            data={
                "full_name": "Meera Krishnan",
                "date_of_birth": "1985-03-12",
                "external_id": "MRN-1001",
                "reason": "Referral with proof",
            },
            files={"file": ("referral.pdf", pdf_bytes, "application/pdf")},
        )
    assert resp_ok.status_code == 202
    req_ok_id = resp_ok.json()["request_id"]

    # Ensure no raw_text or patient identifiers were passed to LLM.
    assert len(llm_prompts) == 1
    assert "Meera Krishnan" not in llm_prompts[0]
    assert "MRN-1001" not in llm_prompts[0]

    # ExtractionError must store score 0 and unreadable note.
    png_bytes = _make_png_bytes()
    with patch("backend.access_requests.extract", side_effect=ExtractionError("corrupt image")):
        resp_err = client.post(
            "/access-requests",
            headers=_hdr(tokens["doc_b"]),
            data={
                "full_name": "Meera Krishnan",
                "date_of_birth": "1985-03-12",
                "reason": "Referral with unreadable proof",
            },
            files={"file": ("blurry.png", png_bytes, "image/png")},
        )
    assert resp_err.status_code == 202
    req_err_id = resp_err.json()["request_id"]

    # LLM failure must fall back to deterministic plain notes.
    mismatch_extract = ExtractionResult(
        doc_type="other",
        raw_text="Patient Meera Krishnan without DOB or matching ID",
    )
    with (
        patch("backend.access_requests.extract", return_value=mismatch_extract),
        patch("backend.access_requests.generate_json", side_effect=RuntimeError("LLM down")),
    ):
        resp_fallback = client.post(
            "/access-requests",
            headers=_hdr(tokens["doc_b"]),
            data={
                "full_name": "Meera Krishnan",
                "date_of_birth": "1985-03-12",
                "external_id": "MRN-9999",
                "reason": "Fallback check",
            },
            files={"file": ("partial.pdf", pdf_bytes, "application/pdf")},
        )
    assert resp_fallback.status_code == 202
    req_fb_id = resp_fallback.json()["request_id"]

    incoming = client.get("/access-requests/incoming", headers=_hdr(tokens["pat_a1"]))
    assert incoming.status_code == 200
    by_id = {item["request_id"]: item for item in incoming.json()["items"]}

    ok_ai = by_id[req_ok_id]["ai_check"]
    assert ok_ai["name_match"] is True
    assert ok_ai["dob_match"] is True
    assert ok_ai["id_match"] is True
    assert ok_ai["score"] == 1.0
    assert "Advisory only" in ok_ai["notes"]

    err_ai = by_id[req_err_id]["ai_check"]
    assert err_ai["score"] == 0.0
    assert err_ai["name_match"] is False
    assert err_ai["dob_match"] is False
    assert err_ai["id_match"] is None
    assert "could not be read" in err_ai["notes"].lower()

    fb_ai = by_id[req_fb_id]["ai_check"]
    assert fb_ai["name_match"] is True
    assert fb_ai["dob_match"] is False
    assert fb_ai["id_match"] is False
    assert 0.0 < fb_ai["score"] < 1.0
    assert "advisory signal only" in fb_ai["notes"].lower()

    with SessionLocal() as db:
        row = db.get(AccessRequest, req_ok_id)
        assert row is not None and row.proof_path is not None
        # Stored proof on disk must remain encrypted, not raw PDF bytes.
        on_disk = Path(row.proof_path).read_bytes()
        assert not on_disk.startswith(b"%PDF")


def test_proof_access_authorization_and_decision_rules(access_env):
    client = access_env["client"]
    tokens = access_env["tokens"]

    png_bytes = _make_png_bytes()
    with (
        patch(
            "backend.access_requests.extract",
            return_value=ExtractionResult(doc_type="other", raw_text="Meera Krishnan 1985-03-12"),
        ),
        patch("backend.access_requests.generate_json", side_effect=RuntimeError("skip llm")),
    ):
        resp = client.post(
            "/access-requests",
            headers=_hdr(tokens["doc_b"]),
            data={
                "full_name": "Meera Krishnan",
                "date_of_birth": "1985-03-12",
                "reason": "Need lab history",
            },
            files={"file": ("proof.png", png_bytes, "image/png")},
        )
    assert resp.status_code == 202
    req_id = resp.json()["request_id"]

    # Proof endpoint access control
    assert client.get(f"/access-requests/{req_id}/proof", headers=_hdr(tokens["doc_b"])).status_code == 403
    assert client.get(f"/access-requests/{req_id}/proof", headers=_hdr(tokens["doc_a"])).status_code == 403
    assert client.get(f"/access-requests/{req_id}/proof", headers=_hdr(tokens["pat_a2"])).status_code == 404
    assert client.get(f"/access-requests/{req_id}/proof", headers=_hdr(tokens["hadmin_b"])).status_code == 404

    for approver_role in ("pat_a1", "hadmin_a", "admin"):
        proof_resp = client.get(
            f"/access-requests/{req_id}/proof",
            headers=_hdr(tokens[approver_role]),
        )
        assert proof_resp.status_code == 200
        assert proof_resp.headers["content-type"].startswith("image/png")
        assert proof_resp.content.startswith(b"\x89PNG\r\n\x1a\n")

    # Wrong roles or wrong hospital cannot decide
    assert (
        client.post(
            f"/access-requests/{req_id}/decision",
            headers=_hdr(tokens["doc_b"]),
            json={"action": "approve", "duration_hours": 24},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/access-requests/{req_id}/decision",
            headers=_hdr(tokens["admin"]),
            json={"action": "approve", "duration_hours": 24},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/access-requests/{req_id}/decision",
            headers=_hdr(tokens["pat_a2"]),
            json={"action": "approve", "duration_hours": 24},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/access-requests/{req_id}/decision",
            headers=_hdr(tokens["hadmin_b"]),
            json={"action": "approve", "duration_hours": 24},
        ).status_code
        == 404
    )

    # Owning patient approves -> 200; second decision -> 409
    approve_resp = client.post(
        f"/access-requests/{req_id}/decision",
        headers=_hdr(tokens["pat_a1"]),
        json={"action": "approve", "duration_hours": 12},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "approved"
    assert approve_resp.json()["expires_at"] is not None

    dup_resp = client.post(
        f"/access-requests/{req_id}/decision",
        headers=_hdr(tokens["hadmin_a"]),
        json={"action": "deny"},
    )
    assert dup_resp.status_code == 409


def test_cross_hospital_readonly_grant_write_blocks_audit_and_expiry(access_env):
    client = access_env["client"]
    tokens = access_env["tokens"]
    SessionLocal = access_env["SessionLocal"]
    pat_a1_id = access_env["pat_a1_id"]
    doc_a_id = access_env["doc_a_id"]
    lab_a_id = access_env["lab_a_id"]

    # 1. Before grant: cross-hospital access is 404 + audit denied.
    pre_resp = client.get(f"/patients/{pat_a1_id}", headers=_hdr(tokens["doc_b"]))
    assert pre_resp.status_code == 404

    # 2. Submit and approve via hospital A's hospital_admin fallback.
    req_resp = client.post(
        "/access-requests",
        headers=_hdr(tokens["doc_b"]),
        data={
            "full_name": "Meera Krishnan",
            "date_of_birth": "1985-03-12",
            "reason": "Cross-hospital consult",
        },
    )
    assert req_resp.status_code == 202
    req_id = req_resp.json()["request_id"]

    dec_resp = client.post(
        f"/access-requests/{req_id}/decision",
        headers=_hdr(tokens["hadmin_a"]),
        json={"action": "approve", "duration_hours": 24},
    )
    assert dec_resp.status_code == 200

    # Outgoing queue now exposes patient_id for approved grant.
    mine = client.get("/access-requests/mine", headers=_hdr(tokens["doc_b"]))
    assert mine.status_code == 200
    assert mine.json()["items"][0]["patient_id"] == pat_a1_id

    # 3. Approved grant allows all patient-scoped GET endpoints for doctors of requesting hospital.
    read_urls = [
        f"/patients/{pat_a1_id}",
        f"/patients/{pat_a1_id}/documents",
        f"/patients/{pat_a1_id}/timeline",
        f"/patients/{pat_a1_id}/labs/tests",
        f"/patients/{pat_a1_id}/labs/trend?key=718-7",
        f"/patients/{pat_a1_id}/alerts",
        f"/patients/{pat_a1_id}/summary",
        f"/documents/{doc_a_id}",
        f"/documents/{doc_a_id}/pages/1/image",
    ]
    for url in read_urls:
        r = client.get(url, headers=_hdr(tokens["doc_b"]))
        assert r.status_code == 200, f"Expected 200 on {url}, got {r.status_code}: {r.text}"

    # Peer doctor in same requesting hospital also gets read access.
    assert (
        client.get(f"/patients/{pat_a1_id}", headers=_hdr(tokens["doc_b2"])).status_code == 200
    )

    # 4. Write/mutation endpoints MUST be blocked with 403 while grant is active.
    assert (
        client.post(
            f"/patients/{pat_a1_id}/documents",
            headers=_hdr(tokens["doc_b"]),
            files={"file": ("note.pdf", _make_pdf_bytes("test"), "application/pdf")},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/items/{lab_a_id}/review",
            headers=_hdr(tokens["doc_b"]),
            json={"action": "confirm"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/patients/{pat_a1_id}/summary",
            headers=_hdr(tokens["doc_b"]),
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/items/{lab_a_id}/history",
            headers=_hdr(tokens["doc_b"]),
        ).status_code
        == 403
    )

    # 5. Audit log contains grant-annotated read rows + access_request create/update rows.
    with SessionLocal() as db:
        grant_reads = (
            db.query(AuditLog)
            .filter(
                AuditLog.user_id == access_env["user_ids"]["doc_b"],
                AuditLog.action == "read",
            )
            .all()
        )
        assert len(grant_reads) >= len(read_urls)
        for row in grant_reads:
            assert row.detail is not None
            parsed = json.loads(row.detail)
            assert parsed.get("access_request_id") == req_id

        ar_logs = (
            db.query(AuditLog)
            .filter(
                AuditLog.resource_type == "access_request",
                AuditLog.resource_id == req_id,
            )
            .all()
        )
        assert {log.action for log in ar_logs} >= {"create", "update"}

        # 6. Simulate expiration in DB -> read-time check expires grant -> 404 again.
        ar = db.get(AccessRequest, req_id)
        assert ar is not None
        ar.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()

    expired_resp = client.get(f"/patients/{pat_a1_id}", headers=_hdr(tokens["doc_b"]))
    assert expired_resp.status_code == 404

    with SessionLocal() as db:
        ar = db.get(AccessRequest, req_id)
        assert ar is not None and ar.status == "expired"
