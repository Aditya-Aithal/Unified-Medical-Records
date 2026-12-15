#  AI-Powered Unified Medical Record Management & Analysis System

Unified medical record management and clinical analysis system designed as a local prototype to assist healthcare professionals by ingesting, extracting, standardizing, and visualizing clinical records from PDFs, scans, and photos.

---

## Key Capabilities

- **Multimodal Document Ingestion:** Processes digital PDFs with text layers, scanned PDFs via PyMuPDF at 300 DPI, and noisy/rotated raster images (PNG/JPG) using OpenCV preprocessing (grayscale, deskew, median denoise) and Tesseract OCR.
- **Medical Concept Normalisation:** Fuzzy matches raw test names to canonical LOINC codes with Rapidfuzz (threshold $\ge 90$) and standardizes measurement units via reference mapping without altering numeric values.
- **Clinical Platform & API (FastAPI):**
  - **At-Rest Encryption:** Uploaded documents are encrypted using Fernet symmetric encryption and decrypted strictly in memory.
  - **RBAC, Multi-Hospital Tenancy & Authentication:** Role-based access control (`admin`, `hospital_admin`, `doctor`, `patient`) powered by PyJWT authentication and bcrypt password hashing, enforcing per-hospital patient isolation.
  - **Cross-Hospital Access Requests:** Doctors from another hospital can submit read-only access requests with optional encrypted proof (`rapidfuzz` + advisory AI check), approved by the patient or owning hospital admin with configurable expiration.
  - **Unified Timeline:** Aggregates labs, medications, and diagnoses in descending chronological order with pagination and date filters.
  - **Automated Alerts:** Flags out-of-range lab results against reference bounds.
  - **Audit Logging:** Tamper-evident append-only logging of all resource access, review diffs, and cross-hospital reads.
  - **Human-in-the-Loop Review Queue:** Surfaces low-confidence extractions ($< 0.8$) with page crop visualizer, real bounding boxes, and edit history; in-queue edits immediately update patient records.
  - **Grounded AI Summaries:** Generates concise patient summaries with verifiable citations, automatically dropping uncited or hallucinated statements.
- **ClarityChart Web UI (React + Vite + Tailwind CSS + SVG Trends):** Editorial clinical web interface featuring longitudinal SVG lab trend charts with reference bands, review queue management, document uploads, hospital directory, and cross-hospital access request workflows.

---

## System Architecture

```mermaid
flowchart LR
    UI["ClarityChart Frontend (React + Vite + Tailwind + SVG)"] -->|REST + Bearer JWT| API["FastAPI Backend (backend/)"]
    API -->|Encrypt / Decrypt| ENC["Fernet File Store (uploads/*.enc)"]
    API -->|SQLAlchemy 2.x| DB["SQLite Database (10 tables)"]
    API -->|BackgroundTasks| BG["process_document Worker"]
    BG -->|Temp plaintext file| PIPE["pipeline.extract()"]
    PIPE -->|Digital PDFs| PDF["pdfplumber + Regex"]
    PIPE -->|Scans / Images| OCR["PyMuPDF 300 DPI + OpenCV + Tesseract"]
    PIPE -->|Prescriptions / Discharge| LLM["Hosted LLM API (OpenAI / Gemini)"]
    PDF --> NORM["LOINC & Unit Normalisation (RapidFuzz)"]
    OCR --> NORM
    NORM --> DB
    LLM --> DB
    API -->|Summaries & Advisory Notes| LLM
```

## Extraction & Clinical Flowchart

```mermaid
flowchart TD
    UP["Upload PDF / PNG / JPG"] --> DUP{"SHA-256 Duplicate?"}
    DUP -->|Yes| E409["409 Conflict"]
    DUP -->|No| ENC["Encrypt with Fernet & Queue Background Task"]
    ENC --> EXT{"Has PDF Text Layer?"}
    EXT -->|Yes & Lab| DIG["pdfplumber Text Extraction (conf = 1.0)"]
    EXT -->|No / Image| IMG["PyMuPDF 300 DPI -> OpenCV Deskew & Denoise -> Tesseract OCR"]
    EXT -->|Non-Lab Text Doc| TXT["LLM JSON Extraction + Pydantic Retry"]
    DIG --> NORM["LOINC Fuzzy Match (>= 90) & Unit Normalisation"]
    IMG --> NORM
    NORM --> CONF{"Confidence < 0.8?"}
    TXT --> CONF
    CONF -->|Yes| RQ["Review Queue (Page Image + BBox + Edit History)"]
    CONF -->|No| CLI["Unified Timeline, SVG Lab Trends & Rule-Based Alerts"]
    RQ --> CLI
    CLI --> SUM["Citation-Verified AI Summary & Cross-Hospital Access Grants"]
```

---

## Tech Stack

| Component | Technologies |
|---|---|
| **Backend & API** | Python 3.12, FastAPI, SQLAlchemy 2.0, Pydantic v2, PyJWT, Cryptography (Fernet), SQLite |
| **Frontend & UI** | React 19, Vite, Tailwind CSS, React Router v7, Custom SVG Trend Charts |
| **Pipeline & OCR** | OpenCV (`opencv-python-headless`), Tesseract OCR (`pytesseract`), PyMuPDF, `pdfplumber` |
| **Normalisation & Eval** | Rapidfuzz, `jiwer`, scikit-learn, ReportLab |
| **Testing** | pytest, HTTPX (ASGITransport) |

---

## Quickstart

### Prerequisites
- **Python 3.12+**
- **Node.js 18+ & npm** (for the React frontend)
- **Tesseract OCR** installed on system PATH:
  - **Windows:** Download from [UB-Mannheim/tesseract](https://github.com/UB-Mannheim/tesseract/wiki).
  - **Linux:** `sudo apt-get install tesseract-ocr`
  - **macOS:** `brew install tesseract`

### Setup Instructions

1. **Clone the repository and set up a virtual environment:**
   ```bash
   python -m venv venv
   # Windows:
   .\venv\Scripts\Activate.ps1
   # Linux/macOS:
   source venv/bin/activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**
   Create a `.env` file (saved in UTF-8):
   ```env
   DATABASE_URL=sqlite:///./app.db
   UPLOAD_DIR=./uploads
   FERNET_KEY=your_fernet_key_base64_here=
   JWT_SECRET=your_32_byte_jwt_secret_here
   API_BASE_URL=http://localhost:8000
   LLM_API_KEY=your_openai_api_key_optional
   LLM_MODEL=gpt-4o-mini
   ```

4. **Seed the database:**
   ```bash
   python -m backend.seed
   ```
   *Pre-seeded demo accounts:*
   - **System Admin:** `admin` / `admin123` (all hospitals)
   - **Metro General Hospital (Hospital A):** `h_admin_a` / `hadmin123` (hospital admin), `dr_rao` / `doctor123` (doctor), `patient_01` / `patient123` (patient)
   - **City Heart Institute (Hospital B):** `h_admin_b` / `hadmin123` (hospital admin), `dr_sen` / `doctor123` (doctor)

---

## Running the Application

1. **Start the Backend API:**
   ```bash
   uvicorn backend.main:app --reload --port 8000
   ```
   Interactive API docs: `http://localhost:8000/docs`.

2. **Start the React Frontend (Vite):**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Clinical interface: `http://localhost:5173`.

3. **Optional — Run Automated Playwright Demos:**
   ```powershell
   demo\venv\Scripts\python -m demo.cross_hospital_demo --gap 3
   ```
   See `demo/README.md` for the phone-controlled full 8-scene demo runner.

---

## Testing & Evaluation

- **Run complete test suite (58 tests):**
  ```bash
  pytest tests/ -v
  ```
- **Run contract and integration tests only:**
  ```bash
  pytest tests/test_contract.py tests/integration/ -v
  ```
- **Run synthetic benchmark evaluation:**
  ```bash
  python -m eval.run_eval
  ```
  Evaluates CER/WER on noisy scans and extraction Precision/Recall/F1 across 40 synthetic files, outputting tables to `eval/results.md`.
