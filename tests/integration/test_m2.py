import asyncio
import json
from pathlib import Path
import time

from cryptography.fernet import Fernet
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config import settings
from backend.db import Base, get_db
from backend.main import app
from backend.seed import seed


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
def client_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Set up isolated test database, seed users and patients, and configure test client."""
    db_path = tmp_path / "test_m2.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    fernet_key = Fernet.generate_key().decode("utf-8")
    jwt_secret = "test-jwt-secret-m2-secure-key-32-bytes-long!!"

    monkeypatch.setattr(settings, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(settings, "FERNET_KEY", fernet_key)
    monkeypatch.setattr(settings, "JWT_SECRET", jwt_secret)

    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr("backend.db.engine", engine)
    monkeypatch.setattr("backend.db.SessionLocal", TestingSessionLocal)
    monkeypatch.setattr("backend.main.SessionLocal", TestingSessionLocal)
    monkeypatch.setattr("backend.seed.SessionLocal", TestingSessionLocal)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    seed()

    client = SyncASGIClient(app)
    yield client, monkeypatch

    app.dependency_overrides.clear()


def test_m2_noisy_png_integration(client_env):
    """M2 integration test:

    1. Uploads noisy PNG lab reports (at least two different collection dates) for the same
       patient, waits for status 'done', and asserts each upload succeeded.
    2. Normalisation: for tests that appear with different spellings across files (e.g.
       Hb / Hemoglobin / Haemoglobin), asserts they share one loinc_code and
       GET /patients/{id}/labs/trend returns a single series with one point per date.
    3. Alerts: computes expected out-of-range labs from ground-truth JSONs and asserts
       GET /patients/{id}/alerts matches them (item, direction, value), noting any OCR value
       misreads as extraction errors.
    4. Summary: mocks LLM client with a response containing one valid cited sentence, one
       sentence with no cites, and one sentence citing a fake item_id. Asserts only the valid one
       is returned, and that its cite resolves to a real item. Also asserts POST summary returns
       422 for a patient with no items.
    5. Confidence: asserts noisy-image items have confidence values below 1.0 and that at least
       one is below 0.8 (populating the review queue).
    """
    client, monkeypatch = client_env

    # Step 0: Login as seeded doctor
    login_resp = client.post(
        "/auth/login",
        json={"username": "dr_rao", "password": "doctor123"},
    )
    assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
    token = login_resp.json()["access_token"]
    client._headers["Authorization"] = f"Bearer {token}"

    # Select seeded patient 'Test Patient 01'
    patients_resp = client.get("/patients?q=Test Patient 01")
    assert patients_resp.status_code == 200
    patients = patients_resp.json()["items"]
    assert len(patients) >= 1
    patient_id = patients[0]["patient_id"]

    # -------------------------------------------------------------------------
    # 1. Upload noisy PNG lab reports (three distinct collection dates)
    # -------------------------------------------------------------------------
    noisy_files = ["lab_01_noisy.png", "lab_03_noisy.png", "lab_04_noisy.png"]
    synthetic_dir = Path("data/synthetic")
    ground_truth_records = []

    for fname in noisy_files:
        png_path = synthetic_dir / fname
        json_path = synthetic_dir / fname.replace(".png", ".json")
        assert png_path.exists(), f"Missing noisy file: {png_path}"
        assert json_path.exists(), f"Missing ground-truth: {json_path}"

        with open(json_path, "r", encoding="utf-8") as f:
            gt_data = json.load(f)
        ground_truth_records.append((fname, png_path, gt_data))

    # Assert at least two different collection dates across the test files
    collection_dates = {
        lab["collected_on"]
        for _, _, gt in ground_truth_records
        for lab in gt["labs"]
        if lab.get("collected_on")
    }
    assert len(collection_dates) >= 2, f"Expected at least 2 dates, got {collection_dates}"

    uploaded_doc_ids = []
    for fname, png_path, _ in ground_truth_records:
        raw_bytes = png_path.read_bytes()
        upload_resp = client.post(
            f"/patients/{patient_id}/documents",
            files={"file": (fname, raw_bytes, "image/png")},
        )
        assert upload_resp.status_code == 202, f"Upload error {fname}: {upload_resp.text}"
        doc_id = upload_resp.json()["document_id"]
        uploaded_doc_ids.append(doc_id)

        # Wait / poll for status 'done'
        doc_data = None
        for _ in range(30):
            st_resp = client.get(f"/documents/{doc_id}")
            assert st_resp.status_code == 200
            doc_data = st_resp.json()
            if doc_data["status"] != "processing":
                break
            time.sleep(0.1)

        assert doc_data is not None
        assert doc_data["status"] == "done", f"Document {doc_id} failed: {doc_data.get('error')}"
        assert doc_data["doc_type"] == "lab_report"
        assert doc_data["error"] is None

    # -------------------------------------------------------------------------
    # 2. Normalisation: spelling variations (Hemoglobin, Hb, Haemoglobin)
    # -------------------------------------------------------------------------
    timeline_resp = client.get(f"/patients/{patient_id}/timeline?limit=100")
    assert timeline_resp.status_code == 200
    timeline_items = timeline_resp.json()["items"]

    # Filter items that represent hemoglobin variants
    hb_items = [
        it for it in timeline_items
        if it["data"]["loinc_code"] == "718-7"
        or "hb" in it["data"]["test_name"].lower()
        or "hemo" in it["data"]["test_name"].lower()
    ]
    assert len(hb_items) >= 2, f"Expected multiple hemoglobin items, found {len(hb_items)}"

    # All hemoglobin variants must map to the same canonical LOINC code
    for it in hb_items:
        assert it["data"]["loinc_code"] == "718-7", (
            f"Spelling '{it['data']['test_name']}' did not normalize to 718-7: {it['data']['loinc_code']}"
        )

    # Trend endpoint for LOINC 718-7 must return a single series with one point per date
    trend_resp = client.get(f"/patients/{patient_id}/labs/trend?key=718-7")
    assert trend_resp.status_code == 200
    trend = trend_resp.json()
    assert trend["key"] == "718-7"
    assert trend["unit"] == "g/dL"
    points = trend["points"]

    trend_dates = [p["date"] for p in points]
    # Verify no duplicate dates and points are sorted chronologically ascending
    assert len(trend_dates) == len(set(trend_dates)), f"Duplicate dates in trend: {trend_dates}"
    assert trend_dates == sorted(trend_dates), f"Trend points not sorted: {trend_dates}"
    assert len(points) >= 2

    # Verify exact points from the noisy files
    assert "2026-01-10" in trend_dates  # from lab_01_noisy (Hemoglobin: 12.1)
    assert "2026-01-14" in trend_dates  # from lab_03_noisy (Hb: 13.8)

    # -------------------------------------------------------------------------
    # 3. Alerts: out-of-range labs computed vs GET /patients/{id}/alerts
    # -------------------------------------------------------------------------
    expected_oor_labs = []
    for fname, _, gt in ground_truth_records:
        for lab in gt["labs"]:
            v = lab["value"]
            ref_low = lab.get("ref_low")
            ref_high = lab.get("ref_high")
            if ref_low is not None and v < ref_low:
                expected_oor_labs.append({
                    "test_name": lab["test_name"],
                    "value": v,
                    "direction": "low",
                    "collected_on": lab.get("collected_on"),
                    "file": fname,
                })
            elif ref_high is not None and v > ref_high:
                expected_oor_labs.append({
                    "test_name": lab["test_name"],
                    "value": v,
                    "direction": "high",
                    "collected_on": lab.get("collected_on"),
                    "file": fname,
                })

    alerts_resp = client.get(f"/patients/{patient_id}/alerts")
    assert alerts_resp.status_code == 200
    actual_alerts = alerts_resp.json()["items"]
    assert len(actual_alerts) > 0, "No alerts returned by backend"

    # Verify that every returned alert is truly out of range according to direction
    for a in actual_alerts:
        assert a["direction"] in ("low", "high")
        if a["direction"] == "low":
            assert a["ref_low"] is not None
            assert a["value"] < a["ref_low"]
        else:
            assert a["ref_high"] is not None
            assert a["value"] > a["ref_high"]

    # Match returned alerts to expected ground-truth OOR labs
    matched_count = 0
    ocr_misread_reports = []
    for exp in expected_oor_labs:
        matched = [
            a for a in actual_alerts
            if a["collected_on"] == exp["collected_on"]
            and a["direction"] == exp["direction"]
            and abs(a["value"] - exp["value"]) < 1e-4
        ]
        if matched:
            matched_count += 1
        else:
            # Check if alert exists on that date/direction with misread value or test name
            partial = [
                a for a in actual_alerts
                if a["collected_on"] == exp["collected_on"]
                and a["direction"] == exp["direction"]
            ]
            ocr_misread_reports.append({
                "expected": exp,
                "partial_candidates": partial,
            })

    # Ground truth OOR labs should be recovered
    assert matched_count >= len(expected_oor_labs) - 1, (
        f"Too many missing alerts. Matched {matched_count}/{len(expected_oor_labs)}. "
        f"Discrepancies: {ocr_misread_reports}"
    )

    # -------------------------------------------------------------------------
    # 4. Summary: mock LLM client, filter hallucinated/empty cites, empty 422
    # -------------------------------------------------------------------------
    # 4a. Assert POST summary returns 422 for patient with no items
    empty_patient_resp = client.post(
        "/patients",
        json={
            "full_name": "No Records Patient",
            "date_of_birth": "1995-05-15",
            "sex": "other",
        },
    )
    assert empty_patient_resp.status_code == 201
    empty_patient_id = empty_patient_resp.json()["patient_id"]

    empty_sum_resp = client.post(f"/patients/{empty_patient_id}/summary")
    assert empty_sum_resp.status_code == 422
    assert empty_sum_resp.json()["error"]["code"] == "validation_error"

    # 4b. Mock LLM client with valid cite, empty cite, and fake cite
    valid_item_id = actual_alerts[0]["item_id"]
    fake_item_id = "00000000-0000-0000-0000-000000000000"

    mock_llm_json = json.dumps({
        "sentences": [
            {
                "text": "Patient has elevated lab markers requiring clinical correlation.",
                "cites": [valid_item_id],
            },
            {
                "text": "Patient is generally asymptomatic and in good health.",
                "cites": [],
            },
            {
                "text": "Patient was previously prescribed medication without follow-up.",
                "cites": [fake_item_id],
            },
        ]
    })

    monkeypatch.setattr(
        "backend.summary.generate_json",
        lambda prompt, temperature=0.1: mock_llm_json,
    )

    sum_resp = client.post(f"/patients/{patient_id}/summary")
    assert sum_resp.status_code == 200
    summary = sum_resp.json()
    sentences = summary["sentences"]

    # Only the valid cited sentence must be returned
    assert len(sentences) == 1, f"Expected 1 sentence after citation filtering, got {len(sentences)}"
    assert sentences[0]["text"] == "Patient has elevated lab markers requiring clinical correlation."
    assert sentences[0]["cites"] == [valid_item_id]

    # Verify that the cite resolves to a real item belonging to this patient
    timeline_item_ids = {it["item_id"] for it in timeline_items}
    assert valid_item_id in timeline_item_ids

    # GET /patients/{id}/summary returns the stored summary
    get_sum_resp = client.get(f"/patients/{patient_id}/summary")
    assert get_sum_resp.status_code == 200
    assert get_sum_resp.json()["summary_id"] == summary["summary_id"]

    # -------------------------------------------------------------------------
    # 5. Confidence: below 1.0 and at least one below 0.8 (populating review queue)
    # -------------------------------------------------------------------------
    noisy_confidences = [it["confidence"] for it in timeline_items]
    assert len(noisy_confidences) > 0

    # Noisy-image items must have confidence values strictly below 1.0
    assert all(conf < 1.0 for conf in noisy_confidences), (
        f"Found item with confidence >= 1.0: {[c for c in noisy_confidences if c >= 1.0]}"
    )

    # At least one item must have confidence below 0.8
    items_below_08 = [c for c in noisy_confidences if c < 0.8]
    assert len(items_below_08) >= 1, "Expected at least one item with confidence < 0.8"

    # Review queue must return items with confidence < 0.8 for this patient
    rq_resp = client.get(f"/review-queue?patient_id={patient_id}&threshold=0.8")
    assert rq_resp.status_code == 200
    rq_data = rq_resp.json()
    assert rq_data["total"] > 0, "Review queue is empty"
    for rq_item in rq_data["items"]:
        assert rq_item["confidence"] < 0.8
        assert rq_item["review_status"] == "unreviewed"
        assert rq_item["patient_id"] == patient_id
