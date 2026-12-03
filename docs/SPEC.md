# SPEC.md

**Project:** AI-Powered Unified Medical Record Management & Analysis System
**Type:** College project, local prototype (not hosted)
**Team:** 2 people (Person A: pipeline, Person B: platform), both using AI coding agents

This file is the source of truth for scope, stack, structure and agent behaviour.
`API_CONTRACT.md` is the source of truth for every interface. If this file and the
contract disagree, the contract wins for interfaces and this file wins for everything else.

---

## 1. Purpose

Patient records are scattered across labs, clinics and hospitals as PDFs, photos and
scans. This system lets a user upload those documents, extracts structured data (labs,
medications, diagnoses), stores it securely, and gives an authorised doctor a single
timeline with lab trends, rule-based alerts and a source-cited AI summary.

The system **supports doctors. It does not diagnose.**

## 2. Scope

### In scope
- Upload of PDF / PNG / JPG medical documents.
- Text extraction (direct PDF text layer, or OCR for scans/images).
- Extraction of labs, medications, diagnoses into a fixed schema.
- Normalisation of lab test names to LOINC and units to a standard form.
- Storage in SQLite, with uploaded files encrypted on disk.
- JWT login, role-based access control, audit log.
- Dashboard: patient list, unified timeline, lab trend charts, alerts, summary, review queue.
- Rule-based alerts (value outside the report's own reference range).
- LLM summary generated only from stored structured data, with per-sentence citations.
- Evaluation on synthetic data: OCR CER/WER, extraction precision/recall/F1.
- Multiple hospitals sharing one deployment, each seeing only its own patients unless access is granted (see access requests, added later).

### Out of scope (do NOT build)
- Hosting, cloud deployment, Docker orchestration beyond an optional single compose file.
- Real patient data of any kind.
- Diagnosis, treatment recommendations, drug-interaction engines, risk scores.
- Handwriting recognition beyond best-effort (see section 7).
- Billing, notifications, email, mobile apps.
- Vector databases, RAG over documents, fine-tuning or training models.
- Any feature not listed in section 2 "In scope". Ask before adding.

## 3. Ownership

| Area | Owner | Folder(s) |
|---|---|---|
| Pipeline: preprocessing, OCR, extraction, normalisation, evaluation | **A** | `pipeline/`, `eval/`, `data/synthetic/` |
| Platform: API, DB, auth, RBAC, audit, encryption, frontend, alerts, summary | **B** | `backend/`, `frontend/` |
| Shared contract (frozen) | Both, by agreement only | `schemas.py`, `API_CONTRACT.md`, `SPEC.md`, `data/fixtures/`, `tests/test_contract.py` |

The only runtime link between A and B is the Python function
`pipeline.extract.extract(file_path) -> ExtractionResult` defined in `API_CONTRACT.md`.
A never imports from `backend/` or `dashboard/`. B never imports from `pipeline/`
except `extract` and `schemas`.

## 4. Tech stack (locked)

Do not substitute, add or upgrade major libraries without asking the human.

| Layer | Choice |
|---|---|
| Language | Python 3.11 |
| API | FastAPI + Uvicorn |
| Validation / models | Pydantic v2 |
| Database | SQLite via SQLAlchemy 2.x (sync is fine) |
| Dashboard | React + Vite + Plotly, with Node as a requirement |
| Charts | Plotly (via Streamlit) |
| Auth | JWT (`python-jose` or `PyJWT`), passwords hashed with `passlib[bcrypt]` |
| File encryption | `cryptography` (Fernet), key from env |
| PDF text / tables | `pdfplumber` |
| PDF page rendering | `PyMuPDF` |
| Image preprocessing | `opencv-python-headless` |
| OCR | `pytesseract` (Tesseract installed on the machine) |
| Fuzzy matching | `rapidfuzz` |
| LLM | One hosted LLM API, reached only through a wrapper module (`llm_client.py`) |
| Tests | `pytest` |
| Eval | `jiwer`, `scikit-learn` |
| Synthetic data | Python script with `reportlab` to render PDFs (Synthea optional) |

PaddleOCR is **optional**: add it only if Tesseract performs badly on the synthetic set,
and only after telling the human.

### Environment variables

| Name | Purpose |
|---|---|
| `DATABASE_URL` | default `sqlite:///./app.db` |
| `UPLOAD_DIR` | default `./uploads` |
| `JWT_SECRET` | signing key |
| `FERNET_KEY` | file-encryption key |
| `LLM_API_KEY` | LLM provider key |
| `LLM_MODEL` | model name, never hardcoded in code |
| `API_BASE_URL` | dashboard to backend, default `http://localhost:8000` |

Secrets live in `.env` (gitignored). Provide `.env.example` with placeholder values only.

## 5. Repository layout

```
.
├── SPEC.md
├── API_CONTRACT.md
├── PROMPTS.md
├── README.md
├── .env.example
├── requirements.txt
├── schemas.py                  # FROZEN shared Pydantic models
├── data/
│   ├── fixtures/               # FROZEN sample ExtractionResult JSONs
│   ├── reference/              # loinc_subset.csv, unit_map.csv
│   └── synthetic/              # generated test documents + ground truth (A)
├── pipeline/                   # PERSON A
│   ├── extract.py              # entry point: extract(file_path)
│   ├── preprocess.py
│   ├── ocr.py
│   ├── parse_labs.py
│   ├── parse_text.py           # meds + diagnoses (LLM)
│   ├── normalize.py
│   └── llm_client.py
├── eval/                       # PERSON A
│   ├── make_synthetic.py
│   └── run_eval.py
├── backend/                    # PERSON B
│   ├── main.py
│   ├── config.py
│   ├── db.py
│   ├── models.py               # SQLAlchemy tables
│   ├── auth.py
│   ├── crypto.py
│   ├── audit.py
│   ├── alerts.py
│   ├── summary.py
│   ├── llm_client.py           # separate from pipeline's, duplication is intentional
│   ├── routes/
│   └── seed.py
├── frontend/                   # PERSON B
└── tests/
    ├── test_contract.py        # FROZEN
    ├── pipeline/               # A
    └── backend/                # B
```

## 6. Data model (SQLite)

All ids are UUID4 strings. Dates are ISO `YYYY-MM-DD`. Timestamps are UTC.

| Table | Columns |
|---|---|
| `hospitals` | id, name (unique), created_at |
| `users` | id, username (unique), password_hash, role (`admin`/`hospital_admin`/`doctor`/`patient`), hospital_id (nullable only for role `admin`), patient_id (nullable, required for role `patient`) |
| `patients` | id, hospital_id (required), full_name, date_of_birth, sex, external_id (nullable), created_at |
| `documents` | id, patient_id, filename, stored_path, sha256, page_count, doc_type (nullable until done), status (`processing`/`done`/`failed`), error (nullable), uploaded_by, uploaded_at |
| `lab_results` | id, patient_id, document_id, plus every field of `LabResult`, review_status |
| `medications` | id, patient_id, document_id, plus every field of `Medication`, review_status |
| `diagnoses` | id, patient_id, document_id, plus every field of `Diagnosis`, review_status |
| `summaries` | id, patient_id, generated_at, model, sentences (JSON) |
| `access_requests` | id, requesting_hospital_id, requested_by, patient_id (nullable until matched), full_name, date_of_birth, external_id (nullable), reason, proof_path (nullable, encrypted), ai_check (JSON nullable), status (`pending`/`approved`/`denied`/`expired`), decided_by (nullable), decided_at (nullable), expires_at (nullable), created_at |
| `audit_log` | id, timestamp, user_id (nullable), hospital_id (nullable), action, resource_type, resource_id (nullable), detail (nullable) |

`review_status` is one of `unreviewed`, `confirmed`, `edited`, `rejected`.
Rejected items are excluded from timeline, trends, alerts and summaries.

## 7. Behavioural requirements

### Pipeline (A)
- Digital PDFs: use the text layer first. Do not OCR pages that already have text.
- Scans and images: deskew, denoise, then OCR. Keep word-level confidence.
- Every extracted item carries `confidence` (0 to 1), `source_page` (1-indexed) and `bbox`
  (normalised 0 to 1, `[x0, y0, x1, y1]`, origin top-left, or `null` if unknown).
- **If a field is not present in the document, it is `null`. Never infer, guess or
  fill in a plausible value.** This applies to code and LLM paths alike.
- Lab names map to LOINC from `data/reference/loinc_subset.csv` using fuzzy matching with a
  minimum score. Below the threshold, `loinc_code` is `null`. Never invent a code.
- Handwriting is best-effort. Low-quality input should give low confidence, not
  confident wrong answers.
- Unreadable or unsupported input raises `ExtractionError` with a clear message.

### Platform (B)
- Uploads are stored encrypted. Plaintext files are never written to `UPLOAD_DIR`.
- Extraction runs in the background. Upload returns immediately with `status: processing`.
- Every read of patient-scoped data writes an `audit_log` row.
- RBAC is enforced in the backend. The dashboard hiding a button is not access control.
- Alerts are computed from `ref_low` / `ref_high` in the report. No other thresholds.
- Review queue lists unreviewed items with confidence below the threshold (default 0.8).

### LLM summary (B)
- The prompt contains **only** the patient's stored, non-rejected structured items, each
  tagged with its `item_id`. Never raw OCR text.
- The model must return JSON: a list of sentences, each with `cites` (list of `item_id`s).
- The backend drops any sentence with no cites or with a cite that is not a real item id
  of that patient. Do not show unsupported sentences.
- The dashboard always shows the disclaimer: AI-generated, verify before acting.
- Temperature low (0 to 0.2). The summary must not contain diagnoses, advice or
  predictions that are not in the data.

## 8. Security requirements

- Passwords hashed with bcrypt. Never stored or logged in plaintext.
- JWT with expiry. Role is read from the token and re-checked against the DB for sensitive routes.
- Fernet encryption for stored files. Key from env, never committed.
- Role matrix is in `API_CONTRACT.md` and is enforced by one shared dependency, not ad hoc checks.
- Audit log is append-only: no update or delete endpoints.
- Only synthetic or de-identified data in the repo, in tests, in prompts to an LLM, and in demos.
- No PHI in logs.

## 9. Milestones and done-tests

| Id | Needs | Done when |
|---|---|---|
| M1 | A0, A1, B1, B2, B3 | Upload a synthetic lab PDF via the dashboard; see the values on the timeline with a trend chart |
| M2 | A2, A3, B4, B5 | Scanned reports from two dates give one trend line per test; alerts and cited summary work on real extracted data |
| M3 | A4, B6 | Prescription and discharge summary show meds and diagnoses; review queue highlights real bboxes |
| M4 | A5 and all | Feature freeze, eval run, demo data cached, backup demo video recorded |

Each person's own steps are tested alone using fixtures and the stub (see `PROMPTS.md`).

## 10. Evaluation

- Synthetic set: at least 20 lab-report PDFs with known ground truth, plus noisy/rotated
  variants, plus a smaller set of prescriptions and discharge summaries.
- Metrics: CER and WER on OCR text; precision, recall, F1 on extracted items (match on
  normalised test name + value + unit); manual faithfulness check of summaries
  (share of sentences fully supported by their cited items).
- Results are written to `eval/results.md` by `run_eval.py`.

## 11. Limitations to state in the report

- Not a diagnostic tool; summaries can be wrong and must be verified by a doctor.
- Handwritten or poor-quality scans reduce accuracy.
- Tested on synthetic data only.
- Local prototype: no production hosting, key management or compliance certification.

---

## 12. AGENT INSTRUCTIONS (read before every task)

You are an AI coding assistant working on one half of this project. Follow these rules
exactly. They exist to stop invented APIs, drifting designs and broken merges.

### 12.1 Ground truth
1. Read `SPEC.md`, `API_CONTRACT.md` and `schemas.py` before writing code.
2. If something is not specified in those files, **do not invent it.** Say what is missing,
   propose one concrete option, and wait for the human to decide.
3. Never invent endpoints, request/response fields, table columns, enum values, env vars,
   config keys or file paths that are not in the spec or contract.
4. Never invent library functions or parameters. If unsure how a library works, check the
   installed version (`pip show`, `help()`, read the source) or say you are unsure. Do not
   write code from vague memory and present it as working.
5. Do not claim something works unless you ran it. State what you ran and what happened.

### 12.2 Stay in your lane
6. Edit only files in your owner folders (section 3). Person A agents never edit
   `backend/` or `dashboard/`. Person B agents never edit `pipeline/` or `eval/`.
7. **Frozen files** (`schemas.py`, `API_CONTRACT.md`, `SPEC.md`, `data/fixtures/`,
   `tests/test_contract.py`) must not be edited. If a change is needed, stop and tell the
   human exactly what change and why. Do not make it yourself.
8. Do not add dependencies, frameworks, services or tools outside the locked stack.
   If you believe one is needed, ask first and give the reason.
9. Do not refactor, rename or reformat code you were not asked to touch.
10. Do not add features, endpoints, flags, abstractions or "nice to haves" beyond the task.

### 12.3 Data and safety
11. **Never fabricate medical data.** Missing value means `null`. An extractor that is
    unsure lowers `confidence`. It does not guess.
12. Never use real patient data. Only synthetic fixtures and generated documents.
13. Never put secrets in code, tests, logs or prompts. Use env vars.
14. Never log document contents or patient identifiers.
15. LLM calls must go through `llm_client.py`, use `LLM_MODEL` from env, request
    JSON-schema-conformant output, validate it with Pydantic, and retry at most once.
    On second failure, return an error or an empty result with low confidence. Do not
    fabricate output.

### 12.4 How to work
16. Do one task at a time. Produce the smallest change that satisfies the task's
    done-condition.
17. Write or update tests for what you build. Run them. Fix failures before reporting.
18. Run `pytest tests/test_contract.py` before finishing. It must pass.
19. Keep functions small, typed and documented with one-line docstrings. No dead code,
    no commented-out blocks, no placeholder `TODO` that leaves behaviour unimplemented.
20. When finished, report: files changed, commands run with results, anything you were
    unsure about, and anything the spec did not cover that you left alone.

### 12.5 When blocked or uncertain
21. Prefer asking one precise question over guessing.
22. If a task conflicts with the spec or contract, stop and flag the conflict.
23. If a test fails because of the other person's side, do not "fix" their code.
    Report it. A's output failing the contract test is A's bug. B crashing on valid
    fixtures is B's bug.

### 12.6 Definition of done for any task
- Matches the contract exactly.
- Runs locally from a clean checkout following the README.
- Tests pass, including the contract test.
- No files outside your owner folders changed.
- No new dependencies unless approved.
- Report written per rule 20.
