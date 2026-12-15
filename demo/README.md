# ClarityChart Phone-Controlled Playwright Demo

Python Playwright automation hosted alongside a mobile-first FastAPI remote control server (`0.0.0.0:8765`), allowing you to drive every demo scene live from your phone without external frameworks or internet access.

---

## 1. Setup (Isolated Demo Environment)

Create a virtual environment inside `demo/venv/` and install the demo-only dependencies:

```powershell
python -m venv demo/venv
demo\venv\Scripts\pip install -r demo/requirements.txt
demo\venv\Scripts\playwright install chromium
```

> Playwright and Uvicorn/FastAPI for the remote stay strictly inside `demo/venv/` and `demo/requirements.txt` (never added to the root `requirements.txt` or `frontend/package.json`).

---

## 2. Seed & Start the Application

From the repository root:

1. **Seed the demo database** (if not seeded yet):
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

---

## 3. Set `DEMO_TOKEN` and Start the Demo Server

Every HTTP request to the control server—including opening `/`—requires `DEMO_TOKEN` (sent once via `?token=...`, then saved in an `HttpOnly` cookie).

In a new PowerShell window at the repository root:

```powershell
$env:DEMO_TOKEN = "choose-a-strong-secret-token"
demo\venv\Scripts\python -m demo
```

### Options
- `--port 8765` (or set `DEMO_PORT` env var) — change listen port (default `8765`).
- `--record` (or set `DEMO_RECORD_VIDEO=1`) — save `.webm` recording of the Playwright browser session to `demo/output/` when the server shuts down.
- `--fullscreen` — open Chromium in borderless F11 fullscreen instead of maximized window mode.
- `DEMO_TOKEN` can also be placed in `.env` at the repository root instead of exporting it every shell session.

> **Windows Firewall prompt:** The first time Python binds to `0.0.0.0:8765`, Windows Defender Firewall may pop up a prompt. Allow access on **Private networks** so your phone can reach port `8765`.

---

## 4. Connect From Your Phone (No Internet Required)

1. On your Windows laptop, open **Settings → Network & internet → Mobile hotspot** and turn **Mobile hotspot** on.
2. On your phone, join the laptop's hotspot Wi-Fi network (no internet access is needed).
3. On the laptop, run `ipconfig` in PowerShell and note the adapter IPv4 address for the hotspot (typically `192.168.137.1` under *Local Area Connection\**).
4. On your phone browser, open:
   ```text
   http://192.168.137.1:8765/?token=<DEMO_TOKEN>
   ```
   (Replace `192.168.137.1` with your `ipconfig` address if different, and `<DEMO_TOKEN>` with your chosen token.)

### Optional: Connecting Across Other Networks with Tailscale
If your laptop and phone are on different Wi-Fi/cellular networks instead of a local hotspot, install **Tailscale** on both devices, sign into the same tailnet, find your laptop's `100.x.y.z` Tailscale IP (`tailscale ip -4`), and open `http://<tailscale-ip>:8765/?token=<DEMO_TOKEN>` on your phone.

---

## 5. Self-Contained Scenes

Every scene checks and repairs its own preconditions (doctor/admin/patient login, demo patient creation, missing lab uploads without triggering `409` duplicates), so you can jump to any scene in any order or replay it:

1. **Doctor login, patient list & search, create demo patient** (`dr_rao` / `doctor123`)
2. **Upload clean lab PDF (`lab_01.pdf`) & noisy lab PNG (`lab_02_noisy.png`)**
3. **Timeline type filter & Lab trends chart** (Potassium `2823-3` reference band & red out-of-range point)
4. **Out-of-range Lab Alerts & jump to timeline item**
5. **Review queue bounding box, edit value, save & Edit history**
6. **Admin (`admin` / `admin123`): Audit log readable diffs, Hospitals & Users page** (with hospital assignment)
7. **Patient login: read-only portal (no upload, no review queue)**
8. **Cross-hospital access requests (`dr_sen` / `doctor123` at City Heart Institute):** Hospital B doctor blocked from Hospital A's patient, submits access request with proof file (`lab_01.pdf`), patient views AI advisory check + decrypted proof PNG and approves, then Hospital B doctor opens read-only record (automatically skipped if hospitals / access-requests are absent)

---

## 6. Standalone Cross-Hospital Access Demo

To run just the end-to-end cross-hospital doctor access request walkthrough with a 3-second pause between steps (no phone controller needed):

```powershell
demo\venv\Scripts\python -m demo.cross_hospital_demo --gap 3
```

Optional flags: `--fullscreen`, `--no-audit`, `--headless`.
