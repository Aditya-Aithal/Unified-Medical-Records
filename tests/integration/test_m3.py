import asyncio
from io import BytesIO
import json
from pathlib import Path
import time

from cryptography.fernet import Fernet
import httpx
from PIL import Image
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config import settings
from backend.db import Base, get_db
from backend.main import app
from backend.seed import seed
import pipeline.parse_text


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

    def patch(self, url: str, **kwargs):
        return self._request("PATCH", url, **kwargs)


@pytest.fixture()
def client_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Set up isolated test database, seed users and patients, and configure test client."""
    db_path = tmp_path / "test_m3.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    fernet_key = Fernet.generate_key().decode("utf-8")
    jwt_secret = "test-jwt-secret-m3-secure-key-32-bytes-long!!"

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


def test_m3_prescription_and_discharge_summary_integration(client_env):
    """M3 integration test:

    1. Uploads a synthetic prescription and a discharge summary for one patient.
    2. Verifies both documents transition to status 'done'.
    3. Verifies extracted medications and diagnoses appear on the patient's timeline.
    4. Verifies the review queue lists low-confidence items with real bounding boxes
       that line up with the decrypted page image.
    5. Verifies that editing items in the review queue updates the timeline records.
    """
    client, monkeypatch = client_env

    # Step 0: Doctor authentication
    login_resp = client.post(
        "/auth/login",
        json={"username": "dr_rao", "password": "doctor123"},
    )
    assert login_resp.status_code == 200, f"Doctor login failed: {login_resp.text}"
    token = login_resp.json()["access_token"]
    client._headers["Authorization"] = f"Bearer {token}"

    # Select seeded patient 'Test Patient 01'
    patients_resp = client.get("/patients?q=Test Patient 01")
    assert patients_resp.status_code == 200
    patients = patients_resp.json()["items"]
    assert len(patients) >= 1
    patient_id = patients[0]["patient_id"]

    # -------------------------------------------------------------------------
    # 1. Mock LLM extraction client for prescription and discharge summary
    # -------------------------------------------------------------------------
    def mock_generate_text(prompt: str) -> str:
        prompt_lower = prompt.lower()
        if "discharge" in prompt_lower and "valley family" not in prompt_lower and "acute pharyngitis" not in prompt_lower:
            return json.dumps({
                "doc_type": "discharge_summary",
                "medications": [
                    {
                        "name": "Levofloxacin",
                        "dose": "500 mg",
                        "frequency": "once daily",
                        "duration": "7 days",
                        "prescribed_on": "2026-01-18",
                    },
                    {
                        "name": "Lisinopril",
                        "dose": "10 mg",
                        "frequency": "once daily",
                        "duration": "30 days",
                        "prescribed_on": "2026-01-18",
                    },
                ],
                "diagnoses": [
                    {
                        "text": "Community-acquired pneumonia",
                        "icd10_code": "J18.9",
                        "recorded_on": "2026-01-18",
                    },
                    {
                        "text": "Essential Hypertension",  # Non-verbatim in doc -> conf 0.5
                        "icd10_code": "I10",
                        "recorded_on": "2026-01-18",
                    },
                ],
            })
        else:
            return json.dumps({
                "doc_type": "prescription",
                "medications": [
                    {
                        "name": "Amoxicillin",
                        "dose": "500 mg",
                        "frequency": "three times daily",
                        "duration": "7 days",
                        "prescribed_on": "2026-02-01",
                    },
                    {
                        "name": "Acetaminophen Tablet",  # Non-verbatim in doc -> conf 0.5
                        "dose": "650 mg",
                        "frequency": "every 6 hours as needed for fever",
                        "duration": "5 days",
                        "prescribed_on": "2026-02-01",
                    },
                ],
                "diagnoses": [
                    {
                        "text": "Acute Pharyngitis",
                        "icd10_code": "J02.9",
                        "recorded_on": "2026-02-01",
                    },
                ],
            })

    monkeypatch.setattr("pipeline.parse_text.generate_text", mock_generate_text)

    # -------------------------------------------------------------------------
    # 2. Upload prescription and discharge summary
    # -------------------------------------------------------------------------
    synthetic_dir = Path("data/synthetic")
    docs_to_upload = [
        ("prescription_01.pdf", "prescription"),
        ("discharge_summary_01.pdf", "discharge_summary"),
    ]
    uploaded_docs: dict[str, str] = {}

    for fname, expected_doc_type in docs_to_upload:
        pdf_path = synthetic_dir / fname
        assert pdf_path.exists(), f"Missing synthetic file: {pdf_path}"
        pdf_bytes = pdf_path.read_bytes()

        upload_resp = client.post(
            f"/patients/{patient_id}/documents",
            files={"file": (fname, pdf_bytes, "application/pdf")},
        )
        assert upload_resp.status_code == 202, f"Upload error {fname}: {upload_resp.text}"
        doc_id = upload_resp.json()["document_id"]
        uploaded_docs[fname] = doc_id

        # Poll status until done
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
        assert doc_data["doc_type"] == expected_doc_type
        assert doc_data["error"] is None

    # -------------------------------------------------------------------------
    # 3. Verify medications and diagnoses appear on the patient's timeline
    # -------------------------------------------------------------------------
    timeline_resp = client.get(f"/patients/{patient_id}/timeline?limit=100")
    assert timeline_resp.status_code == 200
    timeline_data = timeline_resp.json()
    items = timeline_data["items"]

    med_items = [it for it in items if it["item_type"] == "medication"]
    diag_items = [it for it in items if it["item_type"] == "diagnosis"]

    assert len(med_items) == 4, f"Expected 4 medications on timeline, found {len(med_items)}"
    assert len(diag_items) == 3, f"Expected 3 diagnoses on timeline, found {len(diag_items)}"

    med_names = {it["data"]["name"] for it in med_items}
    diag_texts = {it["data"]["text"] for it in diag_items}

    # Verify expected items from prescription
    assert "Amoxicillin" in med_names
    assert "Acetaminophen Tablet" in med_names
    assert "Acute Pharyngitis" in diag_texts

    # Verify expected items from discharge summary
    assert "Levofloxacin" in med_names
    assert "Lisinopril" in med_names
    assert "Community-acquired pneumonia" in diag_texts
    assert "Essential Hypertension" in diag_texts

    # Verify dates are present
    assert any(it["date"] == "2026-02-01" for it in med_items)
    assert any(it["date"] == "2026-01-18" for it in med_items)
    assert any(it["date"] == "2026-02-01" for it in diag_items)
    assert any(it["date"] == "2026-01-18" for it in diag_items)

    # -------------------------------------------------------------------------
    # 4. Verify review queue lists low-confidence items with real bboxes
    #    that line up with the page image
    # -------------------------------------------------------------------------
    rq_resp = client.get(f"/review-queue?patient_id={patient_id}&threshold=0.8")
    assert rq_resp.status_code == 200
    rq_items = rq_resp.json()["items"]

    assert len(rq_items) >= 2, f"Expected at least 2 low-confidence items in review queue, got {len(rq_items)}"

    # Low-confidence items must have confidence < 0.8 and unreviewed status
    for item in rq_items:
        assert item["confidence"] < 0.8
        assert item["review_status"] == "unreviewed"
        d = item["data"]
        bbox = d.get("bbox")
        assert bbox is not None, f"Item {item['item_id']} missing bbox: {d}"
        assert len(bbox) == 4
        x0, y0, x1, y1 = bbox
        assert 0.0 <= x0 < x1 <= 1.0, f"Invalid x bounds in bbox: {bbox}"
        assert 0.0 <= y0 < y1 <= 1.0, f"Invalid y bounds in bbox: {bbox}"

        # Fetch decrypted page image and assert bbox aligns within pixel dimensions
        doc_id = item["document_id"]
        source_page = d.get("source_page", 1)
        img_resp = client.get(f"/documents/{doc_id}/pages/{source_page}/image")
        assert img_resp.status_code == 200, f"Failed to retrieve page image: {img_resp.text}"
        assert "image/png" in img_resp.headers.get("content-type", "")

        img = Image.open(BytesIO(img_resp.content))
        width, height = img.size
        assert width > 0 and height > 0

        pixel_x0 = int(x0 * width)
        pixel_y0 = int(y0 * height)
        pixel_x1 = int(x1 * width)
        pixel_y1 = int(y1 * height)

        assert 0 <= pixel_x0 < pixel_x1 <= width, f"Pixel x coordinates outside image: ({pixel_x0}, {pixel_x1}) vs {width}"
        assert 0 <= pixel_y0 < pixel_y1 <= height, f"Pixel y coordinates outside image: ({pixel_y0}, {pixel_y1}) vs {height}"

        # Verify crop area is non-empty
        crop = img.crop((pixel_x0, pixel_y0, pixel_x1, pixel_y1))
        assert crop.width > 0 and crop.height > 0

    # -------------------------------------------------------------------------
    # 5. Verify editing an item in the review queue updates the timeline
    # -------------------------------------------------------------------------
    # Find low-confidence medication item
    med_to_edit = next(it for it in rq_items if it["item_type"] == "medication")
    med_id = med_to_edit["item_id"]

    edit_payload = {
        "action": "edit",
        "data": {
            "name": "Acetaminophen Extra Strength",
            "dose": "500 mg",
        },
    }
    patch_resp = client.patch(f"/items/{med_id}/review", json=edit_payload)
    assert patch_resp.status_code == 200, f"Edit failed: {patch_resp.text}"
    patched_body = patch_resp.json()
    assert patched_body["review_status"] == "edited"
    assert patched_body["data"]["name"] == "Acetaminophen Extra Strength"
    assert patched_body["data"]["dose"] == "500 mg"

    # Verify timeline reflects the updated values
    tl_updated_resp = client.get(f"/patients/{patient_id}/timeline?limit=100")
    assert tl_updated_resp.status_code == 200
    updated_items = tl_updated_resp.json()["items"]

    edited_tl_item = next(it for it in updated_items if it["item_id"] == med_id)
    assert edited_tl_item["data"]["name"] == "Acetaminophen Extra Strength"
    assert edited_tl_item["data"]["dose"] == "500 mg"
    assert edited_tl_item["review_status"] == "edited"

    # Also verify that the edited item is no longer in the unreviewed review queue
    rq_after_resp = client.get(f"/review-queue?patient_id={patient_id}&threshold=0.8")
    assert rq_after_resp.status_code == 200
    rq_after_ids = {it["item_id"] for it in rq_after_resp.json()["items"]}
    assert med_id not in rq_after_ids

    # Find low-confidence diagnosis item and verify edit
    diag_to_edit = next(it for it in rq_items if it["item_type"] == "diagnosis")
    diag_id = diag_to_edit["item_id"]

    diag_edit_payload = {
        "action": "edit",
        "data": {
            "text": "Primary Essential Hypertension",
        },
    }
    patch_diag_resp = client.patch(f"/items/{diag_id}/review", json=diag_edit_payload)
    assert patch_diag_resp.status_code == 200
    assert patch_diag_resp.json()["review_status"] == "edited"

    tl_final_resp = client.get(f"/patients/{patient_id}/timeline?limit=100")
    edited_diag_tl = next(it for it in tl_final_resp.json()["items"] if it["item_id"] == diag_id)
    assert edited_diag_tl["data"]["text"] == "Primary Essential Hypertension"
    assert edited_diag_tl["review_status"] == "edited"
