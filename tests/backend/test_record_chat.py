from datetime import date
import json

import pytest

from backend.models import Document, LabResultRecord, Patient, User
from tests.backend.test_plans import Client, env  # noqa: F401  (env is a pytest fixture)


def _add_labs(Session, patient_id: str, doc_user_id: str) -> None:
    with Session() as db:
        doc = Document(patient_id=patient_id, filename="l.pdf", stored_path="x", sha256="h", status="done")
        db.add(doc)
        db.flush()
        for d, v in ((date(2026, 9, 1), 162.0), (date(2026, 12, 1), 148.0)):
            db.add(LabResultRecord(
                patient_id=patient_id, document_id=doc.id, test_name="Fasting Glucose", value=v,
                unit="mg/dL", ref_low=70.0, ref_high=99.0, collected_on=d, confidence=1.0,
                source_page=1, review_status="unreviewed",
            ))
        db.commit()


def test_answer_uses_records_and_flags_values(env, monkeypatch: pytest.MonkeyPatch):  # noqa: F811
    c, ids, Session = env
    _add_labs(Session, ids["p1"], "")
    seen = {}

    def fake(prompt: str, temperature: float = 0.1) -> str:
        seen["prompt"] = prompt
        return json.dumps({"answer": "Your sugar is high but improving."})

    monkeypatch.setattr("backend.plans.generate_json", fake)
    r = c["pat1"].req("POST", f"/patients/{ids['p1']}/ask", json={"question": "Is my sugar ok?"})
    assert r.status_code == 200 and r.json()["answer"].startswith("Your sugar")
    assert "Fasting Glucose: 148.0 mg/dL" in seen["prompt"] and "-> HIGH" in seen["prompt"]
    assert seen["prompt"].index("2026-12-01") < seen["prompt"].index("2026-09-01")  # newest first
    assert "general medical knowledge" in seen["prompt"]  # answers directly, not just "ask your care team"


def test_access_rules_and_empty(env, monkeypatch: pytest.MonkeyPatch):  # noqa: F811
    c, ids, Session = env
    monkeypatch.setattr("backend.plans.generate_json", lambda p, temperature=0.1: '{"answer": "ok"}')
    body = {"question": "hi"}
    assert c["pat1"].req("POST", f"/patients/{ids['p1']}/ask", json=body).status_code == 422  # no records yet
    _add_labs(Session, ids["p1"], "")
    assert c["pat2"].req("POST", f"/patients/{ids['p1']}/ask", json=body).status_code == 404
    assert c["doc_b"].req("POST", f"/patients/{ids['p1']}/ask", json=body).status_code == 404
    assert c["doc_a"].req("POST", f"/patients/{ids['p1']}/ask", json=body).status_code == 200


def test_llm_failure_is_503(env, monkeypatch: pytest.MonkeyPatch):  # noqa: F811
    c, ids, Session = env
    _add_labs(Session, ids["p1"], "")

    def boom(prompt: str, temperature: float = 0.1) -> str:
        raise RuntimeError("down")

    monkeypatch.setattr("backend.plans.generate_json", boom)
    assert c["pat1"].req("POST", f"/patients/{ids['p1']}/ask", json={"question": "q"}).status_code == 503
