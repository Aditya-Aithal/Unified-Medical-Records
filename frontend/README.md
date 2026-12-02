# ClarityChart — React Frontend

Modern, clinical-grade React web application for the **Unified Medical Record Management & Analysis System**, built from the Stitch UI designs in `design/` conforming strictly to `API_CONTRACT.md`.

---

## 🛠️ Tech Stack

- **Framework:** React 19 + Vite
- **Routing:** React Router DOM (v7)
- **Charts:** Plotly (`plotly.js-dist-min` + `react-plotly.js`)
- **Styling:** Tailwind CSS (v3.4) with custom clinical theme tokens, Google Fonts (`Libre Franklin`, `Source Sans 3`, `Source Code Pro`), and Material Symbols Outlined
- **Networking:** Native `fetch` API only with standard Bearer JWT authorization and automatic 401 redirection
- **Environment:** Node.js v18+ / v24+

---

## 🚀 Setup & Running

### 1. Environment Configuration

Copy the example environment file:
```bash
cp .env.example .env
```
Ensure `VITE_API_BASE_URL` points to the running backend (default `http://localhost:8000`):
```env
VITE_API_BASE_URL=http://localhost:8000
```

### 2. Install Dependencies
```bash
npm install
```

### 3. Development Server
```bash
npm run dev
```
Accessible at `http://localhost:5173/`.

### 4. Production Build
```bash
npm run build
npm run preview
```

---

## 📋 Implementation & Status Table

| Screen / Component | Route | Roles | Status | Verified Capabilities |
|---|---|---|---|---|
| **Login** | `/login` | Public | ✅ Verified | Empty initial inputs with autofill mitigation (decoy inputs, `autoComplete="off"` / `new-password`), state cleared on mount and sign-out, JWT auth via `POST /auth/login` returning `hospital_id`, `hospital_name`, and `role`, role-aware redirection, on-click demo quick-fill buttons. |
| **Patient Directory** | `/patients` | Doctor, Hospital Admin, Admin | ✅ Verified | Substring search (`GET /patients?q=...`) scoped to caller's hospital (all hospitals for system `admin`), pagination (`limit`, `offset`), empty/loading states, open patient button. |
| **Register Patient** | `/patients` | Doctor, Hospital Admin, Admin | ✅ Verified | Modal form calling `POST /patients` (`full_name`, `date_of_birth`, `sex`, `external_id`, plus `hospital_id` selector for system `admin`), client validation, instant redirection to new chart. |
| **Patient EHR Hub** | `/patients/:id` | Doctor, Hospital Admin, Admin | ✅ Verified | Demographic header, active out-of-range lab alerts (`HIGH`/`LOW`), direct jump-to-item anchors, sidebar hospital name badge. |
| **AI Summary** | `/patients/:id` | Doctor, Hospital Admin, Admin, Patient | ✅ Verified | Displays model name, timestamp, sentences with clickable citation pills (`[cite]`), jump-and-highlight on timeline cards, mandatory disclaimer text (*"AI-generated from stored records. Verify before clinical use."*), `POST /patients/:id/summary` generation button. |
| **Unified Timeline** | `/patients/:id` (Tab 1) | Doctor, Hospital Admin, Admin, Patient | ✅ Verified | Chronological feed, category filter buttons (`all`, `lab`, `medication`, `diagnosis`), `from` and `to` date pickers, confidence chips, review status tags, deep-link anchor IDs (`#item-{id}`), expandable "Edit history" (`GET /items/{id}/history`) for doctor/hospital_admin/admin. |
| **Lab Trends** | `/patients/:id` (Tab 2) | Doctor, Hospital Admin, Admin, Patient | ✅ Verified | Test series selector from `GET /patients/{id}/labs/tests`, interactive Plotly chart from `GET /patients/{id}/labs/trend?key=...`, green translucent normal reference band (`ref_low` to `ref_high`), out-of-range red markers. |
| **Document Ingestion** | `/patients/:id` (Tab 3) | Doctor, Hospital Admin, Admin | ✅ Verified | Multipart upload (`POST /patients/{id}/documents`), polling `GET /documents/{id}` until done or failed, 409 conflict handling with `existing_document_id`, stored document history table. |
| **Review Queue** | `/review-queue` | Doctor, Hospital Admin, Admin | ✅ Verified | Confidence threshold slider (default 0.80), hospital-scoped unreviewed item cards, side-by-side verification: page image fetched with Bearer auth (`GET /documents/{id}/pages/{page}/image`), normalized bounding box overlay (`bbox: [x0, y0, x1, y1]`), decision actions (`Confirm`, `Edit and save`, `Reject`) via `PATCH /items/{id}/review`, and expandable "Edit history". |
| **My Record (Patient Portal)** | `/my-record` | Patient | ✅ Verified | Read-only view for patient user (`patient_id` from `/auth/me`), restricted sidebar navigation (displays hospital name badge; no upload dropzone, no review queue, no patient list, no summary generation, no edit history controls). |
| **Hospitals** | `/hospitals` | Admin | ✅ Verified | List participating hospitals (`GET /hospitals`) and create new hospitals (`POST /hospitals`). |
| **User Management** | `/users` | Admin, Hospital Admin | ✅ Verified | Create accounts via `POST /users` with hospital selector (`admin`) or locked to own hospital (`hospital_admin`, `doctor`/`patient` roles only), dynamic hospital-scoped patient association when role is `patient`, duplicate username error handling. |
| **Audit Log** | `/audit-log` | Admin, Hospital Admin | ✅ Verified | Read-only tamper-evident audit viewer via `GET /audit-log` (all hospitals for `admin`; own hospital actors for `hospital_admin`), filters by `user_id` and `resource_type`, pagination, timestamp formatting, readable diff rendering for update details instead of raw JSON. |

---

## 🔍 Contract vs Design Clarifications

1. **User Listing (`/users`):**
   - *Design reference (`design/Users.html`):* Shows a static table of sample user accounts on the right side of the screen.
   - *API Contract:* `API_CONTRACT.md` section 2.3 defines only `POST /users` (and purposefully does not expose a `GET /users` endpoint).
   - *Resolution:* The frontend implements the full user creation form with hospital selector/lock and dynamic patient association dropdown, plus role permission guidelines, complying with the contract.

2. **Prototype State Switchers:**
   - *Design reference:* The Stitch HTML exports include mock preview buttons (`Normal`, `Empty`, `Loading`, `Error`) and prototype role selectors.
   - *Resolution:* In the production React app, state transitions (loading skeletons, empty placeholders, error banners, and role permissions) are driven dynamically by live backend HTTP responses and JWT auth state.
