# ClarityChart Automated Playwright Demo

Hands-free Playwright script (`demo/run.js`) that drives the live React frontend and FastAPI backend through the full clinical walkthrough and saves a `1440×900` `.webm` video recording on every run.

---

## Prerequisites

1. **Seed the database** (only needed once):
   ```powershell
   python -m backend.seed
   ```
2. **Start the FastAPI backend** (port `8000`):
   ```powershell
   uvicorn backend.main:app --port 8000
   ```
3. **Start the Vite React frontend** (port `5173`):
   ```powershell
   cd frontend
   npm run dev
   ```
4. **Install Playwright dependencies** (isolated inside `demo/`):
   ```powershell
   cd demo
   npm install
   npx playwright install chromium
   ```

---

## Running the Demo

- **Headed (default, visible browser window for live demo):**
  ```powershell
  node demo/run.js
  ```
- **Headless (for automated verification / CI):**
  ```powershell
  node demo/run.js --headless
  ```

Each run automatically creates a brand-new patient with a realistic full name (e.g. `Ananya R. Sharma`), uploads files from `data/synthetic/`, renders a subtle cursor dot + click ripple on every click, and saves the video recording to `demo/output/`.

### Optional Environment Overrides
Configured in `demo/config.js` (reads `.env` at the repository root if present):
- `FRONTEND_URL` (default `http://localhost:5173`)
- `API_BASE_URL` (default `http://localhost:8000`)
- `LLM_API_KEY`: when unset or placeholder, Steps 5 (AI summary) and 6 (prescription & discharge summary upload) are skipped cleanly with console messages.
