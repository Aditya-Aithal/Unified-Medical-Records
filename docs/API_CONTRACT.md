# API_CONTRACT.md

All interfaces in the system. **Frozen.** Changes require both team members to agree, then
one small commit that also updates `schemas.py`, `data/fixtures/` and `tests/test_contract.py`.

There are two contracts:

1. **Pipeline contract**: the Python function B calls and A implements.
2. **HTTP API contract**: what the backend exposes and the dashboard consumes.

---

## Part 1. Pipeline contract (A implements, B calls)

### 1.1 Function

```python
# pipeline/extract.py
from schemas import ExtractionResult

def extract(file_path: str) -> ExtractionResult:
    """Read a PDF/PNG/JPG at file_path and return structured data.

    Raises schemas.ExtractionError if the file is unreadable or unsupported.
    Must not return partial garbage: either a valid ExtractionResult or an exception.
    """
```

Rules:
- `file_path` points to a **plaintext** temporary file. B decrypts before calling and deletes after.
- Supported types: `.pdf`, `.png`, `.jpg`, `.jpeg`.
- Fields not present in the document are `None`. Never guessed.
- `source_page` is 1-indexed. `bbox` is normalised `[x0, y0, x1, y1]` in 0 to 1,
  origin top-left, or `None` if unknown.
- `confidence` is 0 to 1. Digital-text extraction may use 1.0 when the text layer is exact.
- Stub until A delivers: returns a fixture from `data/fixtures/` based on the file name or a default.

### 1.2 Shared models (`schemas.py`)

```python
from datetime import date
from typing import Literal
from pydantic import BaseModel, Field

DocType = Literal["lab_report", "prescription", "discharge_summary", "other"]


class ExtractionError(Exception):
    """Raised by extract() when a document cannot be processed."""


class LabResult(BaseModel):
    test_name: str                      # as printed, e.g. "HGB"
    loinc_code: str | None = None       # from reference CSV, else None
    value: float
    unit: str                           # standardised where known, else as printed
    ref_low: float | None = None
    ref_high: float | None = None
    collected_on: date | None = None
    confidence: float = Field(ge=0, le=1)
    source_page: int = Field(ge=1)
    bbox: list[float] | None = None     # [x0, y0, x1, y1], normalised 0..1


class Medication(BaseModel):
    name: str
    dose: str | None = None             # e.g. "500 mg"
    frequency: str | None = None        # e.g. "twice daily"
    duration: str | None = None         # e.g. "5 days"
    prescribed_on: date | None = None
    confidence: float = Field(ge=0, le=1)
    source_page: int = Field(ge=1)
    bbox: list[float] | None = None


class Diagnosis(BaseModel):
    text: str
    icd10_code: str | None = None
    recorded_on: date | None = None
    confidence: float = Field(ge=0, le=1)
    source_page: int = Field(ge=1)
    bbox: list[float] | None = None


class ExtractionResult(BaseModel):
    doc_type: DocType
    labs: list[LabResult] = []
    medications: list[Medication] = []
    diagnoses: list[Diagnosis] = []
    raw_text: str
```

### 1.3 Contract test

`tests/test_contract.py` must:
- Validate every JSON in `data/fixtures/` against `ExtractionResult`.
- Check `bbox` values (when present) are 4 floats within 0..1 with `x0 < x1`, `y0 < y1`.
- Check the stub `extract()` returns a valid `ExtractionResult`.
- Be re-run against real `extract()` output on the synthetic set at M1.

### 1.4 Required fixtures

`data/fixtures/lab_report.json`, `prescription.json`, `discharge_summary.json`. Each includes at least one
low-confidence item (below 0.8) with a non-null bbox, and the lab fixture includes one value outside its
reference range.

---

## Part 2. HTTP API contract (B implements, dashboard consumes)

Base URL: `http://localhost:8000`

### 2.1 Conventions

| Topic | Rule |
|---|---|
| Format | JSON, UTF-8, `snake_case` keys |
| IDs | UUID4 strings |
| Dates | `YYYY-MM-DD` |
| Timestamps | ISO 8601 UTC, e.g. `2026-11-27T10:15:00Z` |
| Auth | `Authorization: Bearer <token>` on everything except `/health` and `/auth/login` |
| Pagination | `limit` (default 50, max 200) and `offset` (default 0) where noted |
| Unknown fields | Rejected with 422 on request bodies |

**Error body (all non-2xx):**

```json
{ "error": { "code": "forbidden", "message": "Role 'patient' cannot access this resource." } }
```

| Status | `code` | When |
|---|---|---|
| 400 | `bad_request` | malformed request |
| 401 | `unauthorized` | missing/invalid/expired token or bad credentials |
| 403 | `forbidden` | role or ownership check failed |
| 404 | `not_found` | resource missing (also used when a patient asks for another patient's data) |
| 409 | `conflict` | duplicate (e.g. same file already uploaded for this patient) |
| 413 | `file_too_large` | upload over 20 MB |
| 415 | `unsupported_media_type` | not pdf/png/jpg/jpeg |
| 422 | `validation_error` | body or query fails validation |
| 500 | `internal_error` | unexpected failure (no PHI in message) |

### 2.2 Roles and access

| Role | Can do |
|---|---|
| `admin` | system admin across all hospitals: `/hospitals`, `/users` (create anyone), `/audit-log` (all rows), all patients across hospitals (`POST /patients` requires `hospital_id`) |
| `hospital_admin` | own hospital only: all patient-scoped endpoints, review, summary generation, `POST /users` inside own hospital with role `doctor` or `patient` only, `GET /audit-log` for actors in own hospital |
| `doctor` | own hospital only: all patient-scoped endpoints, review, summary generation (`POST /patients` sets `hospital_id` from caller's hospital). No `/hospitals`, `/users`, `/audit-log` |
| `patient` | **read-only** on their own patient record only (`patient_id` on their user): `GET` patient, documents, timeline, lab trend, alerts, latest summary. No upload, no review, no summary generation, no other patients |

All patient-scoped endpoints enforce hospital isolation: a `doctor` or `hospital_admin` can only access patients of their own hospital. Any access outside their hospital returns `404` (`not_found`) and writes a `denied` audit row.

Every successful or denied read of patient-scoped data writes an `audit_log` row.

### 2.3 Endpoints

#### System

`GET /health` (no auth)
```json
{ "status": "ok" }
```

#### Hospitals

`POST /hospitals` (`admin`)
```json
// request
{ "name": "Metro General Hospital" }
// 201
{ "hospital_id": "uuid", "name": "Metro General Hospital" }
```
`409` if hospital name already exists.

`GET /hospitals` (`admin`)
```json
{ "items": [ { "hospital_id": "uuid", "name": "Metro General Hospital" } ], "total": 1 }
```

#### Auth and users

`POST /auth/login` (no auth)
```json
// request
{ "username": "dr_rao", "password": "..." }
// 200
{ "access_token": "<jwt>", "token_type": "bearer", "expires_in": 3600,
  "role": "doctor", "user_id": "uuid", "hospital_id": "uuid",
  "hospital_name": "Metro General Hospital", "patient_id": null }
```
Failure: 401, and an audit row with action `login_failed`. `role` is `admin`, `hospital_admin`, `doctor` or `patient`.

`GET /auth/me`
```json
{ "user_id": "uuid", "username": "dr_rao", "role": "doctor",
  "hospital_id": "uuid", "hospital_name": "Metro General Hospital", "patient_id": null }
```

`POST /users` (`admin`, `hospital_admin`)
```json
// request
{ "username": "new_doc", "password": "...", "role": "doctor", "hospital_id": "uuid", "patient_id": null }
// 201
{ "user_id": "uuid", "username": "new_doc", "role": "doctor", "hospital_id": "uuid", "patient_id": null }
```
`hospital_id` is required for `doctor`, `hospital_admin` and `patient`, and must be `null` for `admin`. `patient_id` is required when `role` is `patient` (and must belong to `hospital_id`), and must be `null` otherwise. `hospital_admin` may create users only inside their own hospital and only with role `doctor` or `patient` (`403` otherwise). `admin` may create any role. `GET /users` is intentionally omitted. `409` if username exists.

#### Patients

`GET /patients` (`admin`, `hospital_admin`, `doctor`): query `limit`, `offset`, `q` (name substring). Scoped to caller's hospital unless caller is `admin`.
```json
{ "items": [ { "patient_id": "uuid", "hospital_id": "uuid", "full_name": "Test Patient 01",
               "date_of_birth": "1985-03-12", "sex": "female", "external_id": null } ],
  "total": 1 }
```

`POST /patients` (`admin`, `hospital_admin`, `doctor`)
```json
// request (hospital_id required for admin; derived from caller for doctor / hospital_admin)
{ "full_name": "Test Patient 01", "date_of_birth": "1985-03-12", "sex": "female", "external_id": null, "hospital_id": null }
// 201: same shape as a patient item
```
`sex` is one of `female`, `male`, `other`, `unknown`. Sets `hospital_id` from caller's hospital unless caller is `admin` (`admin` must pass `hospital_id`).

`GET /patients/{patient_id}`: same shape as a patient item.

#### Documents

`POST /patients/{patient_id}/documents` (admin, doctor): `multipart/form-data`, field `file`
```json
// 202
{ "document_id": "uuid", "status": "processing" }
```
- Accepts `.pdf`, `.png`, `.jpg`, `.jpeg`, up to 20 MB (413 / 415 otherwise).
- 409 with `{"error": {...}, "existing_document_id": "uuid"}` if the same SHA-256 already exists for this patient.
- Stores the file encrypted, then runs `extract()` in the background.

`GET /documents/{document_id}`
```json
{ "document_id": "uuid", "patient_id": "uuid", "filename": "cbc_2026-01-10.pdf",
  "status": "done", "doc_type": "lab_report", "page_count": 2,
  "error": null, "uploaded_at": "2026-11-27T10:15:00Z" }
```
`status` is `processing`, `done` or `failed`. On `failed`, `error` holds a short non-PHI message.

`GET /patients/{patient_id}/documents`: query `limit`, `offset`
```json
{ "items": [ /* document objects as above */ ], "total": 3 }
```

`GET /documents/{document_id}/pages/{page}/image` (admin, doctor)
Returns `image/png`. `page` is 1-indexed. 404 if out of range. Used by the review queue.

#### Timeline and items

Item shape used everywhere:

```json
{
  "item_id": "uuid",
  "item_type": "lab",
  "patient_id": "uuid",
  "document_id": "uuid",
  "date": "2026-01-10",
  "confidence": 0.93,
  "review_status": "unreviewed",
  "data": {
    "test_name": "Hemoglobin", "loinc_code": "718-7", "value": 11.2, "unit": "g/dL",
    "ref_low": 12.0, "ref_high": 15.5, "collected_on": "2026-01-10",
    "source_page": 1, "bbox": [0.12, 0.31, 0.58, 0.34]
  }
}
```
- `item_type` is `lab`, `medication` or `diagnosis`.
- `data` holds the item's fields exactly as in `schemas.py` (minus `confidence`, which is top-level).
- `date` is `collected_on` / `prescribed_on` / `recorded_on`, or `null`.
- `review_status` is `unreviewed`, `confirmed`, `edited` or `rejected`.

`GET /patients/{patient_id}/timeline`: query `item_type` (optional), `from`, `to` (dates, optional), `limit`, `offset`
```json
{ "items": [ /* item objects, newest first, null dates last */ ], "total": 12 }
```
Rejected items are excluded.

#### Lab trends

`GET /patients/{patient_id}/labs/tests`
```json
{ "items": [ { "key": "718-7", "test_name": "Hemoglobin", "loinc_code": "718-7", "count": 4 } ] }
```
`key` is `loinc_code` if present, else the lowercased `test_name`.

`GET /patients/{patient_id}/labs/trend?key=718-7`
```json
{ "key": "718-7", "test_name": "Hemoglobin", "unit": "g/dL",
  "points": [ { "item_id": "uuid", "date": "2026-01-10", "value": 11.2,
                "ref_low": 12.0, "ref_high": 15.5 } ] }
```
Points sorted by date ascending. Undated labs are omitted. 404 if no such key.

#### Alerts

`GET /patients/{patient_id}/alerts`
```json
{ "items": [ { "item_id": "uuid", "test_name": "Hemoglobin", "value": 11.2, "unit": "g/dL",
               "ref_low": 12.0, "ref_high": 15.5, "direction": "low",
               "collected_on": "2026-01-10" } ] }
```
`direction` is `low` if `value < ref_low`, `high` if `value > ref_high`. Labs without a reference bound on the relevant side are not alerted. No other thresholds exist.

#### Summary

`POST /patients/{patient_id}/summary` (admin, doctor): no body
```json
// 200
{ "summary_id": "uuid", "patient_id": "uuid", "generated_at": "2026-11-27T10:20:00Z",
  "model": "<LLM_MODEL>",
  "disclaimer": "AI-generated from stored records. Verify before clinical use.",
  "sentences": [ { "text": "Hemoglobin was below range on 2026-01-10.", "cites": ["uuid-of-lab-item"] } ] }
```
- Only sentences whose `cites` are non-empty and all belong to this patient are returned.
- 422 if the patient has no non-rejected items to summarise.

`GET /patients/{patient_id}/summary`: latest summary, same shape. 404 if none.

#### Review

`GET /review-queue` (admin, doctor): query `threshold` (default `0.8`), `patient_id` (optional), `limit`, `offset`
```json
{ "items": [ /* item objects with confidence < threshold and review_status "unreviewed" */ ], "total": 5 }
```

`PATCH /items/{item_id}/review` (admin, doctor)
```json
// request
{ "action": "edit", "data": { "value": 11.8 } }
// action is "confirm", "edit" or "reject"; "data" is required for edit, forbidden otherwise
// 200: the updated item object
```
- `edit` accepts a partial `data` using only that item type's fields from `schemas.py`; the result must still validate.
- `confirm` sets `review_status` to `confirmed`, `edit` to `edited`, `reject` to `rejected`.
- Writes an audit row with action `update` and `detail` set to a JSON string recording `{ "<field>": { "old": ..., "new": ... } }` per changed field (e.g. `{"review_status": {"old": "unreviewed", "new": "confirmed"}}` for confirm/reject, and each changed data field plus `review_status` for edit).

`GET /items/{item_id}/history` (admin, doctor): query `limit`, `offset`
```json
{ "items": [ /* audit rows with action "update" for this item, newest first, same item shape as GET /audit-log */ ], "total": 2 }
```

#### Audit

`GET /audit-log` (`admin`, `hospital_admin`): query `user_id`, `resource_type`, `limit`, `offset`. `admin` sees all rows; `hospital_admin` sees only rows whose actor belongs to their hospital.
```json
{ "items": [ { "id": "uuid", "timestamp": "2026-11-27T10:15:01Z", "user_id": "uuid",
               "hospital_id": "uuid", "action": "read", "resource_type": "patient",
               "resource_id": "uuid", "detail": null } ], "total": 40 }
```
`action` is one of `login`, `login_failed`, `read`, `create`, `update`, `denied`.
For action `update`, `detail` holds a JSON string mapping each changed field name to `{"old": ..., "new": ...}`.
Cross-hospital patient-scoped reads via an approved access grant include `detail` `{"access_request_id": "..."}`.
No update or delete endpoints exist for the audit log.

#### Cross-Hospital Access Requests

`POST /access-requests` (`doctor`): `multipart/form-data` with fields `full_name`, `date_of_birth`, `external_id` (optional), `reason`, and `file` (optional proof: `.pdf`, `.png`, `.jpg`/`.jpeg`, up to 20 MB, stored encrypted).
```json
// 202 (always returned whether or not a patient matched in another hospital)
{ "request_id": "uuid", "status": "pending" }
```
Matches at most one patient in another hospital by exact normalised `full_name` + `date_of_birth`. Unmatched requests remain `pending` with `patient_id: null` and are never shown to any approver. If a proof file is provided and a patient matched, runs `pipeline.extract.extract()` on a decrypted temp file and compares name, DOB and external ID with `rapidfuzz`, storing `ai_check = {"name_match": bool, "dob_match": bool, "id_match": bool|null, "score": 0..1, "notes": "..."}`. Writes `create` audit row.

`GET /access-requests/incoming` (`patient`, `hospital_admin`, `admin`): requests targeting caller's own record (`patient`), own hospital's patients (`hospital_admin`), or all matched requests (`admin`). Unexpired/expired state is evaluated at read time.
```json
{ "items": [ { "request_id": "uuid", "requesting_hospital": "City Heart Institute",
               "requested_by": "dr_sen", "reason": "Cardiology consult",
               "created_at": "2026-12-02T15:00:00Z", "status": "pending",
               "ai_check": { "name_match": true, "dob_match": true, "id_match": null, "score": 1.0, "notes": "..." },
               "expires_at": null, "has_proof": true, "patient_id": "uuid", "patient_name": "Test Patient 01" } ],
  "total": 1 }
```

`GET /access-requests/mine` (`doctor`, `hospital_admin`): own hospital's outgoing requests with `status` and `expires_at`. Matched `patient_id` is `null` until `status` is `approved`.
```json
{ "items": [ { "request_id": "uuid", "full_name": "Test Patient 01", "date_of_birth": "1985-03-12",
               "reason": "Cardiology consult", "status": "pending", "expires_at": null,
               "created_at": "2026-12-02T15:00:00Z", "patient_id": null } ],
  "total": 1 }
```

`POST /access-requests/{request_id}/decision` (`patient` for own record, or `hospital_admin` of owning hospital)
```json
// request
{ "action": "approve", "duration_hours": 24 }
// action is "approve" or "deny"; duration_hours is 1..168 (default 24, approve only)
// 200
{ "request_id": "uuid", "status": "approved", "expires_at": "2026-12-03T15:00:00Z", "decided_at": "2026-12-02T15:00:00Z" }
```
Only `pending` requests can be decided (`409` otherwise). Writes `update` audit row. While unexpired and `approved`, doctors of the requesting hospital get **read-only** access via existing `GET` patient-scoped endpoints (writes return `403`; expired/denied returns `404`).

`GET /access-requests/{request_id}/proof` (`patient` or `hospital_admin` approving it, `admin`): returns decrypted proof image or PDF page 1 rendered as `image/png` in memory (`404` otherwise, `403` for requesting doctor).

### 2.4 Endpoint summary

| Method | Path | Roles |
|---|---|---|
| GET | `/health` | none |
| POST | `/hospitals` | admin |
| GET | `/hospitals` | admin |
| POST | `/auth/login` | none |
| GET | `/auth/me` | any |
| POST | `/users` | admin, hospital_admin (own hospital, doctor/patient only) |
| GET | `/patients` | admin, hospital_admin (own), doctor (own) |
| POST | `/patients` | admin, hospital_admin (own), doctor (own) |
| GET | `/patients/{patient_id}` | admin, hospital_admin (own), doctor (own or approved grant), patient (own) |
| POST | `/patients/{patient_id}/documents` | admin, hospital_admin (own), doctor (own) |
| GET | `/patients/{patient_id}/documents` | admin, hospital_admin (own), doctor (own or approved grant), patient (own) |
| GET | `/documents/{document_id}` | admin, hospital_admin (own), doctor (own or approved grant), patient (own) |
| GET | `/documents/{document_id}/pages/{page}/image` | admin, hospital_admin (own), doctor (own or approved grant) |
| GET | `/patients/{patient_id}/timeline` | admin, hospital_admin (own), doctor (own or approved grant), patient (own) |
| GET | `/patients/{patient_id}/labs/tests` | admin, hospital_admin (own), doctor (own or approved grant), patient (own) |
| GET | `/patients/{patient_id}/labs/trend` | admin, hospital_admin (own), doctor (own or approved grant), patient (own) |
| GET | `/patients/{patient_id}/alerts` | admin, hospital_admin (own), doctor (own or approved grant), patient (own) |
| POST | `/patients/{patient_id}/summary` | admin, hospital_admin (own), doctor (own) |
| GET | `/patients/{patient_id}/summary` | admin, hospital_admin (own), doctor (own or approved grant), patient (own) |
| GET | `/review-queue` | admin, hospital_admin (own), doctor (own) |
| PATCH | `/items/{item_id}/review` | admin, hospital_admin (own), doctor (own) |
| GET | `/items/{item_id}/history` | admin, hospital_admin (own), doctor (own) |
| GET | `/audit-log` | admin (all), hospital_admin (own hospital actors) |
| POST | `/access-requests` | doctor |
| GET | `/access-requests/incoming` | patient (own), hospital_admin (own hospital), admin |
| GET | `/access-requests/mine` | doctor (own hospital), hospital_admin (own hospital) |
| POST | `/access-requests/{request_id}/decision` | patient (own), hospital_admin (owning hospital) |
| GET | `/access-requests/{request_id}/proof` | patient (own), hospital_admin (owning hospital), admin |

### 2.5 Seed users (demo only)

`python -m backend.seed` creates two hospitals, each with one `hospital_admin`, one `doctor` and synthetic patients, plus one system `admin` and one `patient` user (linked to a synthetic patient). Credentials are printed once to the console and are for local demos only.

---

## Part 3. Change log

| Date | Change | Agreed by |
|---|---|---|
| (initial) | First version | A + B |
| 2026-11-30 | Dashboard replaced by React frontend; CORS enabled on backend | A + B |
| 2026-12-01 | Extended update audit detail with old/new field values and added GET /items/{item_id}/history | A + B |
| 2026-12-02 | Added multi-hospital tenancy: `hospitals` endpoints, `hospital_admin` role, `hospital_id` scoping on users/patients/patient-scoped routes/audit-log, and `hospital_id` + `hospital_name` in auth responses | Owner |
| 2026-12-02 | Added cross-hospital `access_requests` workflow (`POST /access-requests`, `/incoming`, `/mine`, `/decision`, `/proof`), advisory proof `ai_check`, read-only time-limited grant enforcement in shared dependency, and access-request audit logging | Owner |
