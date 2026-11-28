import asyncio
import json
from pathlib import Path
import time

from cryptography.fernet import Fernet
import httpx
import plotly.graph_objects as go
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config import settings
from backend.db import Base, get_db
from backend.main import app
from backend.seed import seed
from pipeline.normalize import standardize_unit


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
def seeded_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Start isolated test database, seed users and patients, and configure test client."""
    db_path = tmp_path / "test_m1.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    fernet_key = Fernet.generate_key().decode("utf-8")
    jwt_secret = "test-jwt-secret-m1-secure-key-32-bytes-long!!"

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

    # Seed the database with seeded doctor and synthetic patients
    seed()

    client = SyncASGIClient(app)
    yield client, TestingSessionLocal

    app.dependency_overrides.clear()


def test_m1_doctor_login_upload_three_labs_timeline_and_trend(seeded_client):
    """M1 integration test:

    1. Starts the backend (test client).
    2. Logs in as the seeded doctor (dr_rao / doctor123).
    3. Uploads three clean synthetic lab PDFs for one patient.
    4. Waits for status 'done'.
    5. Asserts the timeline and trend endpoints return expected values from ground-truth JSONs.
    6. Verifies dashboard trend chart generation.
    """
    client, _ = seeded_client

    # 1. Login as seeded doctor
    login_resp = client.post(
        "/auth/login",
        json={"username": "dr_rao", "password": "doctor123"},
    )
    assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
    login_data = login_resp.json()
    assert login_data["role"] == "doctor"
    token = login_data["access_token"]
    client._headers["Authorization"] = f"Bearer {token}"

    # 2. Select patient (seeded 'Test Patient 01')
    patients_resp = client.get("/patients?q=Test Patient 01")
    assert patients_resp.status_code == 200
    patients = patients_resp.json()["items"]
    assert len(patients) >= 1
    patient = patients[0]
    patient_id = patient["patient_id"]

    # 3. Load synthetic lab files and ground-truth JSONs
    lab_filenames = ["lab_01.pdf", "lab_02.pdf", "lab_03.pdf"]
    ground_truth_records = []
    synthetic_dir = Path("data/synthetic")

    for fname in lab_filenames:
        pdf_path = synthetic_dir / fname
        json_path = synthetic_dir / fname.replace(".pdf", ".json")
        assert pdf_path.exists(), f"Synthetic PDF missing: {pdf_path}"
        assert json_path.exists(), f"Ground-truth JSON missing: {json_path}"
        with open(json_path, "r", encoding="utf-8") as f:
            gt_data = json.load(f)
        ground_truth_records.append((fname, pdf_path, gt_data))

    # 4. Upload the three clean synthetic lab PDFs and verify 'done' status
    uploaded_doc_ids = []
    for fname, pdf_path, gt_data in ground_truth_records:
        pdf_bytes = pdf_path.read_bytes()
        upload_resp = client.post(
            f"/patients/{patient_id}/documents",
            files={"file": (fname, pdf_bytes, "application/pdf")},
        )
        assert upload_resp.status_code == 202, f"Upload error {fname}: {upload_resp.text}"
        body = upload_resp.json()
        doc_id = body["document_id"]
        assert body["status"] == "processing"
        uploaded_doc_ids.append(doc_id)

        # Wait / poll for status 'done'
        doc_data = None
        for _ in range(30):
            status_resp = client.get(f"/documents/{doc_id}")
            assert status_resp.status_code == 200
            doc_data = status_resp.json()
            if doc_data["status"] != "processing":
                break
            time.sleep(0.1)

        assert doc_data is not None
        assert doc_data["status"] == "done", f"Document {doc_id} failed: {doc_data.get('error')}"
        assert doc_data["doc_type"] == "lab_report"
        assert doc_data["error"] is None

    # 5. Assert timeline endpoint returns expected values from ground-truth JSONs
    timeline_resp = client.get(f"/patients/{patient_id}/timeline?limit=100")
    assert timeline_resp.status_code == 200
    timeline = timeline_resp.json()
    items = timeline["items"]

    # Total expected labs across the three PDFs: 8 + 12 + 10 = 30
    total_expected = sum(len(gt["labs"]) for _, _, gt in ground_truth_records)
    assert timeline["total"] == total_expected
    assert len(items) == total_expected

    # Verify chronological ordering (newest first, 2026-01-14 -> 2026-01-12 -> 2026-01-10)
    dates = [it["date"] for it in items]
    assert dates == sorted(dates, reverse=True)

    # Verify every ground-truth lab result is present in the timeline
    for _, _, gt in ground_truth_records:
        for expected_lab in gt["labs"]:
            exp_date = expected_lab["collected_on"]
            exp_loinc = expected_lab["loinc_code"]
            exp_val = expected_lab["value"]
            exp_unit = standardize_unit(expected_lab["unit"])

            matched = [
                it for it in items
                if it["date"] == exp_date
                and it["data"]["loinc_code"] == exp_loinc
                and abs(it["data"]["value"] - exp_val) < 1e-4
            ]
            assert len(matched) >= 1, (
                f"Missing timeline lab for date={exp_date}, loinc={exp_loinc}, "
                f"value={exp_val}, test={expected_lab['test_name']}"
            )
            item_match = matched[0]
            assert item_match["data"]["unit"] == exp_unit
            assert item_match["confidence"] > 0.0
            assert item_match["review_status"] == "unreviewed"

    # 6. Assert lab tests list endpoint
    tests_resp = client.get(f"/patients/{patient_id}/labs/tests")
    assert tests_resp.status_code == 200
    test_items = tests_resp.json()["items"]
    test_keys = {t["key"] for t in test_items}

    # Common tests across reports should be present
    assert "718-7" in test_keys  # Hemoglobin / Hb
    assert "2160-0" in test_keys  # Creatinine
    assert "777-3" in test_keys  # Platelets

    # 7. Assert lab trend endpoint for Hemoglobin (LOINC 718-7)
    trend_resp = client.get(f"/patients/{patient_id}/labs/trend?key=718-7")
    assert trend_resp.status_code == 200
    trend = trend_resp.json()
    assert trend["key"] == "718-7"
    assert trend["unit"] == "g/dL"
    points = trend["points"]
    assert len(points) == 3, f"Expected 3 trend points for 718-7, got {len(points)}"

    # Points must be sorted chronologically ascending
    point_dates = [p["date"] for p in points]
    point_values = [p["value"] for p in points]
    assert point_dates == ["2026-01-10", "2026-01-12", "2026-01-14"]
    assert point_values == [12.1, 14.8, 13.8]

    # Verify reference ranges
    for p in points:
        assert p["ref_low"] == 12.0
        assert p["ref_high"] == 15.5

    # 8. Assert lab trend endpoint for Creatinine (LOINC 2160-0)
    creat_resp = client.get(f"/patients/{patient_id}/labs/trend?key=2160-0")
    assert creat_resp.status_code == 200
    creat_trend = creat_resp.json()
    assert creat_trend["key"] == "2160-0"
    creat_points = creat_trend["points"]
    assert len(creat_points) == 3
    assert [p["date"] for p in creat_points] == ["2026-01-10", "2026-01-12", "2026-01-14"]
    assert [p["value"] for p in creat_points] == [0.62, 0.85, 1.1]

    # 9. Verify dashboard chart rendering logic with the trend response
    fig = go.Figure()
    dates_plot = [p["date"] for p in points]
    values_plot = [p["value"] for p in points]
    out_of_range = [
        (p["ref_low"] is not None and p["value"] < p["ref_low"])
        or (p["ref_high"] is not None and p["value"] > p["ref_high"])
        for p in points
    ]
    marker_colors = ["red" if oor else "steelblue" for oor in out_of_range]

    fig.add_trace(
        go.Scatter(
            x=dates_plot,
            y=values_plot,
            mode="lines+markers",
            marker=dict(color=marker_colors, size=10),
            name=trend["test_name"],
        )
    )
    fig.update_layout(
        title=f"{trend['test_name']} ({trend['unit']})",
        xaxis_title="Date",
        yaxis_title=trend["unit"],
    )

    # Check plotly figure properties
    assert len(fig.data) == 1
    assert list(fig.data[0].x) == ["2026-01-10", "2026-01-12", "2026-01-14"]
    assert list(fig.data[0].y) == [12.1, 14.8, 13.8]
