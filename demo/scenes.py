"""Self-contained Playwright scenes, direct jumps, and actions for ClarityChart."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import re
import json
from pathlib import Path
import time
import urllib.error
import urllib.request
from typing import Any

from playwright.async_api import Locator, Page

from demo import config

CLICK_OVERLAY_SCRIPT = """
(() => {
  const install = () => {
    if (document.getElementById('__demo-cursor-dot')) return;
    const style = document.createElement('style');
    style.id = '__demo-cursor-style';
    style.textContent = `
      #__demo-cursor-dot {
        position: fixed;
        width: 14px;
        height: 14px;
        margin-left: -7px;
        margin-top: -7px;
        border-radius: 9999px;
        background: rgba(0, 130, 145, 0.78);
        border: 2px solid #ffffff;
        box-shadow: 0 1px 6px rgba(0, 0, 0, 0.35);
        pointer-events: none;
        z-index: 2147483647;
        transition: left 0.06s linear, top 0.06s linear;
        left: -40px;
        top: -40px;
      }
      .__demo-ripple {
        position: fixed;
        width: 24px;
        height: 24px;
        margin-left: -12px;
        margin-top: -12px;
        border-radius: 9999px;
        border: 2px solid rgba(0, 130, 145, 0.9);
        background: rgba(0, 130, 145, 0.18);
        pointer-events: none;
        z-index: 2147483646;
        animation: __demoRippleOut 0.45s ease-out forwards;
      }
      @keyframes __demoRippleOut {
        from { transform: scale(0.5); opacity: 0.95; }
        to { transform: scale(2.2); opacity: 0; }
      }
    `;
    (document.head || document.documentElement).appendChild(style);

    const dot = document.createElement('div');
    dot.id = '__demo-cursor-dot';
    document.body.appendChild(dot);

    const move = (e) => {
      dot.style.left = e.clientX + 'px';
      dot.style.top = e.clientY + 'px';
    };
    const down = (e) => {
      move(e);
      const ripple = document.createElement('div');
      ripple.className = '__demo-ripple';
      ripple.style.left = e.clientX + 'px';
      ripple.style.top = e.clientY + 'px';
      document.body.appendChild(ripple);
      setTimeout(() => ripple.remove(), 480);
    };
    window.addEventListener('mousemove', move, { passive: true });
    window.addEventListener('mousedown', down, { passive: true });
  };

  if (document.readyState === 'loading') {
    window.addEventListener('DOMContentLoaded', install, { once: true });
  } else {
    install();
  }
})();
"""

SCENES_META: list[dict[str, Any]] = [
    {"num": 1, "name": "Doctor login, patient list & create demo patient", "short": "Login & Patient"},
    {"num": 2, "name": "Upload clean lab PDF & noisy lab PNG", "short": "Upload Labs"},
    {"num": 3, "name": "Timeline filter & Lab trends chart", "short": "Timeline & Trends"},
    {"num": 4, "name": "Out-of-range lab alerts & timeline jump", "short": "Alerts & Jump"},
    {"num": 5, "name": "Review queue bbox, edit & Edit history", "short": "Review & History"},
    {"num": 6, "name": "Admin: Audit log diff, Hospitals & Users", "short": "Admin & Users"},
    {"num": 7, "name": "Patient login: read-only portal", "short": "Patient View"},
    {"num": 8, "name": "Cross-hospital access requests", "short": "Access Requests"},
]


@dataclass
class DemoState:
    """Mutable session state shared between Playwright and FastAPI control endpoints."""

    patient_id: str | None = None
    patient_hospital_id: str | None = None
    patient_name: str | None = None
    patient_dob: str = "1984-06-12"
    patient_sex: str = "female"
    patient_ext_id: str | None = None

    patient_portal_user: str | None = None
    patient_portal_pass: str | None = None

    edited_item_id: str | None = None
    edited_patient_id: str | None = None

    current_scene: int = 1
    current_scene_completed: bool = False
    running: bool = False
    running_label: str = ""
    paused: bool = False
    run_all_active: bool = False
    last_result: str = "Ready. Tap Next or Replay current to start."
    last_error: str | None = None

    capabilities: dict[str, bool] = field(
        default_factory=lambda: {"access_requests": False, "second_hospital": False}
    )
    unpaused_event: asyncio.Event = field(default_factory=asyncio.Event)

    def __post_init__(self) -> None:
        self.unpaused_event.set()
        if not self.patient_name:
            self._assign_fresh_identity()

    def _assign_fresh_identity(self) -> None:
        tick = int(time.time() * 10)
        first = config.FIRST_NAMES[tick % len(config.FIRST_NAMES)]
        last = config.LAST_NAMES[(tick // len(config.FIRST_NAMES)) % len(config.LAST_NAMES)]
        mid_idx = (tick // (len(config.FIRST_NAMES) * len(config.LAST_NAMES))) % len(
            config.MIDDLE_INITIALS
        )
        mid = config.MIDDLE_INITIALS[mid_idx]
        suffix = str(int(time.time()))[-4:]
        self.patient_name = f"{first} {mid}. {last}"
        self.patient_ext_id = f"MRN-{int(time.time()) % 1000000:06d}"
        self.patient_portal_user = None
        self.patient_portal_pass = None
        self.edited_item_id = None
        self.edited_patient_id = None
        self._pending_portal_user = f"{first.lower()}.{last.lower()}.{suffix}"
        self._pending_portal_pass = config.CREDENTIALS["patient"]["password"]

    def reset_for_new_patient(self) -> None:
        self.patient_id = None
        self.patient_hospital_id = None
        self._assign_fresh_identity()
        self.current_scene = 1
        self.current_scene_completed = False
        self.last_error = None


def detect_capabilities() -> dict[str, bool]:
    """Probe the running backend and seed data for multi-hospital / access-request support."""
    has_access = False
    has_hospitals = False
    try:
        req = urllib.request.Request(f"{config.API_BASE_URL}/openapi.json", method="GET")
        with urllib.request.urlopen(req, timeout=3) as resp:
            spec = json.loads(resp.read().decode("utf-8"))
            paths = spec.get("paths", {})
            has_access = any("access-requests" in p for p in paths)
            has_hospitals = any("/hospitals" in p for p in paths)
    except Exception:
        try:
            req = urllib.request.Request(f"{config.API_BASE_URL}/access-requests/mine", method="GET")
            with urllib.request.urlopen(req, timeout=2) as resp:
                has_access = resp.status != 404
        except urllib.error.HTTPError as err:
            has_access = err.code != 404
        except Exception:
            has_access = False

    seed_path = config.REPO_ROOT / "backend" / "seed.py"
    has_second_hospital = False
    if seed_path.is_file():
        seed_text = seed_path.read_text(encoding="utf-8").lower()
        has_second_hospital = any(
            marker in seed_text
            for marker in ("hospital_b", "hospital b", "hosp_b", "city heart institute", "dr_sen")
        )

    return {
        "access_requests": has_access,
        "second_hospital": has_second_hospital and (has_hospitals or has_access),
    }


def _api_call_sync(
    method: str,
    path: str,
    token: str | None = None,
    payload: dict[str, Any] | None = None,
) -> tuple[int, Any]:
    """Perform a lightweight synchronous HTTP JSON call against the backend API."""
    url = f"{config.API_BASE_URL}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers: dict[str, str] = {}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw) if raw else {}
        except Exception:
            parsed = {"detail": raw}
        return err.code, parsed


async def _api_login(role: str) -> str:
    """Obtain an API bearer token for one of the seeded accounts."""
    cred = config.CREDENTIALS[role]
    status, data = await asyncio.to_thread(
        _api_call_sync,
        "POST",
        "/auth/login",
        None,
        {"username": cred["username"], "password": cred["password"]},
    )
    if status != 200 or "access_token" not in data:
        raise RuntimeError(f"API login for {role} failed ({status}): {data}")
    return data["access_token"]


async def pause_gate(state: DemoState) -> None:
    """Block cleanly while paused; allow asyncio cancellation immediately."""
    if not state.unpaused_event.is_set():
        await state.unpaused_event.wait()


async def read_pause(page: Page, state: DemoState, ms: int = config.READ_PAUSE_MS) -> None:
    """Wait briefly (700-1450 ms max) for audience readability while honoring pause/stop."""
    clamped = min(config.MAX_PAUSE_MS, max(500, ms))
    remaining = clamped
    while remaining > 0:
        await pause_gate(state)
        chunk = min(200, remaining)
        await page.wait_for_timeout(chunk)
        remaining -= chunk


async def smooth_scroll_to(
    page: Page,
    state: DemoState,
    locator: Locator,
    pause_ms: int = 750,
) -> None:
    """Smoothly center a target element in the viewport and pause briefly."""
    await pause_gate(state)
    await locator.evaluate("(el) => el.scrollIntoView({ behavior: 'smooth', block: 'center' })")
    await read_pause(page, state, pause_ms)


async def type_into(state: DemoState, locator: Locator, text: str) -> None:
    """Clear and type naturally into an input with pause awareness."""
    await pause_gate(state)
    await locator.click()
    await locator.fill("")
    if text:
        await locator.press_sequentially(text, delay=config.TYPE_DELAY_MS)


async def _get_browser_auth(page: Page) -> dict[str, Any] | None:
    """Read current AuthContext user from sessionStorage."""
    if page.url == "about:blank" or not page.url.startswith(config.FRONTEND_URL):
        return None
    return await page.evaluate(
        """() => {
          const tok = sessionStorage.getItem('access_token');
          const raw = sessionStorage.getItem('user_info');
          if (!tok || !raw) return null;
          try { return { token: tok, user: JSON.parse(raw) }; }
          catch { return null; }
        }"""
    )


async def logout_to_home(page: Page, state: DemoState) -> None:
    """Sign out if signed in and ensure the browser is at /login."""
    await pause_gate(state)
    sign_out_btn = page.get_by_role("button", name="Sign out")
    if page.url.startswith(config.FRONTEND_URL) and await sign_out_btn.count() > 0:
        try:
            if await sign_out_btn.first.is_visible():
                await sign_out_btn.first.click()
                await page.locator("#login-username").wait_for(state="visible", timeout=10000)
                return
        except Exception:
            pass
    await page.evaluate("() => { try { sessionStorage.clear(); } catch {} }")
    await page.goto(f"{config.FRONTEND_URL}/login", wait_until="domcontentloaded")
    await page.locator("#login-username").wait_for(state="visible", timeout=10000)


async def ensure_logged_in(
    page: Page,
    state: DemoState,
    role: str,
    username: str | None = None,
    password: str | None = None,
) -> None:
    """Ensure the browser is logged into the requested role (and optional username)."""
    await pause_gate(state)
    cred = config.CREDENTIALS[role]
    expected_role = cred["role"]
    target_user = username or cred["username"]
    target_pass = password or cred["password"]

    auth = await _get_browser_auth(page)
    if auth:
        u = auth.get("user") or {}
        if u.get("role") == expected_role and u.get("username") == target_user and "/login" not in page.url:
            return
        # Different user currently signed in -> sign out cleanly
        await logout_to_home(page, state)
    else:
        if "/login" not in page.url or not page.url.startswith(config.FRONTEND_URL):
            await page.goto(f"{config.FRONTEND_URL}/login", wait_until="domcontentloaded")
        await page.locator("#login-username").wait_for(state="visible", timeout=10000)

    await type_into(state, page.locator("#login-username"), target_user)
    await type_into(state, page.locator("#login-password"), target_pass)
    await page.get_by_role("button", name="Sign in").click()

    if expected_role == "patient":
        await page.get_by_text("Read-only patient view").wait_for(state="visible", timeout=15000)
    else:
        await page.get_by_role("heading", name="Patients").wait_for(
            state="visible", timeout=15000
        )


async def _fetch_patient_record(patient_id: str, role: str = "doctor") -> dict[str, Any] | None:
    """Fetch patient metadata JSON from the backend API, or None if unavailable."""
    token = await _api_login(role)
    status, data = await asyncio.to_thread(_api_call_sync, "GET", f"/patients/{patient_id}", token)
    if status == 200 and isinstance(data, dict):
        return data
    return None


async def _patient_exists_in_db(patient_id: str) -> bool:
    """Verify the session demo patient still exists in the backend database."""
    return (await _fetch_patient_record(patient_id)) is not None


async def _create_patient_via_ui(page: Page, state: DemoState) -> None:
    """Register the session demo patient via the PatientList form."""
    if "/patients" not in page.url or page.url.rstrip("/").split("/")[-1] != "patients":
        await page.goto(f"{config.FRONTEND_URL}/patients", wait_until="domcontentloaded")
    await page.get_by_role("heading", name="Patients").wait_for(state="visible", timeout=10000)

    form_section = page.locator('[aria-label="New patient form"]')
    if await form_section.count() == 0:
        await page.get_by_role("button", name=re.compile(r'New patient', re.I)).click()
        await form_section.wait_for(state="visible", timeout=5000)

    await type_into(
        state,
        form_section.get_by_placeholder("e.g. Arthur Pendelton"),
        state.patient_name or "Ananya M. Sharma",
    )
    await form_section.locator('input[type="date"]').fill(state.patient_dob)
    await form_section.locator("select").select_option(state.patient_sex)
    await type_into(
        state,
        form_section.get_by_placeholder("e.g. EXT-10492"),
        state.patient_ext_id or f"MRN-{int(time.time()) % 1000000:06d}",
    )

    await form_section.get_by_role("button", name="Register Patient").click()
    await page.get_by_role("heading", name=state.patient_name).wait_for(
        state="visible", timeout=10000
    )
    state.patient_id = page.url.rstrip("/").split("/")[-1]
    rec = await _fetch_patient_record(state.patient_id)
    if rec:
        state.patient_hospital_id = rec.get("hospital_id")


async def ensure_demo_patient(page: Page, state: DemoState) -> str:
    """Guarantee a single session demo patient exists in the backend and store its ID."""
    await ensure_logged_in(page, state, "doctor")
    if state.patient_id:
        rec = await _fetch_patient_record(state.patient_id)
        if rec is not None:
            state.patient_hospital_id = rec.get("hospital_id")
            return state.patient_id
        state.patient_id = None
        state.patient_hospital_id = None
        state.patient_portal_user = None

    await _create_patient_via_ui(page, state)
    assert state.patient_id is not None
    return state.patient_id


async def ensure_on_patient_page(
    page: Page,
    state: DemoState,
    tab: str | None = None,
) -> None:
    """Ensure doctor is viewing the session demo patient's page and optional tab."""
    patient_id = await ensure_demo_patient(page, state)
    target_path = f"/patients/{patient_id}"
    if target_path not in page.url:
        await page.goto(f"{config.FRONTEND_URL}{target_path}", wait_until="domcontentloaded")
    await page.get_by_role("heading", name=state.patient_name).wait_for(
        state="visible", timeout=10000
    )

    if tab:
        tab_btn = page.get_by_role("tab", name=tab)
        await tab_btn.wait_for(state="visible", timeout=5000)
        selected = await tab_btn.get_attribute("aria-selected")
        if selected != "true":
            await tab_btn.click()


async def list_patient_documents(patient_id: str) -> dict[str, dict[str, Any]]:
    """Return existing documents for a patient keyed by filename."""
    token = await _api_login("doctor")
    status, data = await asyncio.to_thread(
        _api_call_sync, "GET", f"/patients/{patient_id}/documents?limit=50", token
    )
    if status != 200:
        return {}
    return {item["filename"]: item for item in data.get("items", [])}


async def upload_lab_if_missing(page: Page, state: DemoState, filename: str) -> bool:
    """Upload a synthetic lab file to the demo patient if it is not already present.

    Returns True if a new upload was performed, False if skipped because it already existed.
    """
    await ensure_on_patient_page(page, state, tab="Documents")
    await page.get_by_role("heading", name="Upload medical document").wait_for(
        state="visible", timeout=5000
    )

    existing = await list_patient_documents(state.patient_id)  # type: ignore[arg-type]
    if filename in existing:
        existing_status = existing[filename].get("status")
        print(f"[Demo] Skipping duplicate upload of {filename} (already {existing_status} for patient)")
        row = page.locator("tbody tr", has_text=filename).first
        if await row.count() > 0:
            await smooth_scroll_to(page, state, row, 750)
        return False

    file_path = config.SYNTHETIC_DIR / filename
    if not file_path.is_file():
        raise FileNotFoundError(f"Synthetic file not found: {file_path}")

    file_input = page.locator('input[type="file"]')
    await file_input.wait_for(state="attached", timeout=10000)
    await file_input.set_input_files(str(file_path))

    # PatientPage refreshes Stored Documents only after background extraction completes,
    # so OCR on noisy PNGs can take >15s before the row becomes visible.
    row = page.locator("tbody tr", has_text=filename).first
    await row.wait_for(state="visible", timeout=60000)

    await page.wait_for_function(
        """(fname) => {
          const rows = Array.from(document.querySelectorAll('tbody tr'));
          const target = rows.find((r) => r.textContent && r.textContent.includes(fname));
          if (!target) return false;
          const text = target.textContent.toLowerCase();
          if (text.includes('failed')) {
            throw new Error(`Document processing failed for ${fname}: ${target.textContent}`);
          }
          return text.includes('done');
        }""",
        arg=filename,
        timeout=60000,
        polling=500,
    )
    await smooth_scroll_to(page, state, row, 750)
    return True


async def ensure_lab_docs_uploaded(page: Page, state: DemoState) -> None:
    """Precondition helper: ensure both lab_01.pdf and lab_02_noisy.png exist on demo patient."""
    await ensure_demo_patient(page, state)
    existing = await list_patient_documents(state.patient_id)  # type: ignore[arg-type]
    if "lab_01.pdf" not in existing:
        await upload_lab_if_missing(page, state, "lab_01.pdf")
    if "lab_02_noisy.png" not in existing:
        await upload_lab_if_missing(page, state, "lab_02_noisy.png")


async def _ensure_unreviewed_item_exists(page: Page, state: DemoState) -> list[dict[str, Any]]:
    """Ensure the review queue has at least one unreviewed item below threshold 0.8."""
    token = await _api_login("doctor")
    status, data = await asyncio.to_thread(
        _api_call_sync, "GET", "/review-queue?threshold=0.8&limit=50", token
    )
    items = data.get("items", []) if status == 200 else []
    if items:
        return items

    await ensure_lab_docs_uploaded(page, state)
    status, data = await asyncio.to_thread(
        _api_call_sync, "GET", "/review-queue?threshold=0.8&limit=50", token
    )
    items = data.get("items", []) if status == 200 else []
    if items:
        return items

    # If prior runs consumed all items in lab_02_noisy.png, upload another noisy lab PNG cleanly.
    existing = await list_patient_documents(state.patient_id)  # type: ignore[arg-type]
    for idx in range(3, 11):
        candidate = f"lab_{idx:02d}_noisy.png"
        if candidate not in existing and (config.SYNTHETIC_DIR / candidate).is_file():
            await upload_lab_if_missing(page, state, candidate)
            status, data = await asyncio.to_thread(
                _api_call_sync, "GET", "/review-queue?threshold=0.8&limit=50", token
            )
            items = data.get("items", []) if status == 200 else []
            if items:
                return items
    return items


async def _ensure_portal_user_via_api(page: Page, state: DemoState) -> None:
    """Create a portal user for the session demo patient if missing (used when Scene 7/8 runs alone)."""
    await ensure_lab_docs_uploaded(page, state)
    if state.patient_portal_user:
        return
    if not state.patient_hospital_id and state.patient_id:
        rec = await _fetch_patient_record(state.patient_id)
        if rec:
            state.patient_hospital_id = rec.get("hospital_id")

    token = await _api_login("admin")
    username = getattr(state, "_pending_portal_user", f"patient.{int(time.time()) % 10000}")
    password = getattr(state, "_pending_portal_pass", config.CREDENTIALS["patient"]["password"])
    payload: dict[str, Any] = {
        "username": username,
        "password": password,
        "role": "patient",
        "patient_id": state.patient_id,
    }
    if state.patient_hospital_id:
        payload["hospital_id"] = state.patient_hospital_id

    status, data = await asyncio.to_thread(
        _api_call_sync,
        "POST",
        "/users",
        token,
        payload,
    )
    if status in (200, 201):
        state.patient_portal_user = username
        state.patient_portal_pass = password
    elif status == 409:
        # Retry with fresh suffix once
        username = f"{username}.{int(time.time()) % 1000}"
        payload["username"] = username
        status2, _ = await asyncio.to_thread(
            _api_call_sync,
            "POST",
            "/users",
            token,
            payload,
        )
        if status2 in (200, 201):
            state.patient_portal_user = username
            state.patient_portal_pass = password
    else:
        raise RuntimeError(f"Failed to create portal user for demo patient ({status}): {data}")


# ---------------------------------------------------------------------------
# Numbered Scenes (1..8)
# ---------------------------------------------------------------------------

async def scene_1(page: Page, state: DemoState) -> str:
    """1. Login as doctor, patient list and search, create (or open) demo patient."""
    await ensure_logged_in(page, state, "doctor")
    if not state.patient_id or not await _patient_exists_in_db(state.patient_id):
        state.patient_id = None
        await _create_patient_via_ui(page, state)
        await read_pause(page, state, 800)

    # Demonstrate Patient list + search for our session patient and open them
    await page.get_by_role("link", name="Patients", exact=True).click()
    await page.get_by_role("heading", name="Patients").wait_for(state="visible", timeout=10000)

    search_input = page.get_by_placeholder("Search patients by name...")
    await type_into(state, search_input, state.patient_name or "")
    await page.get_by_role("button", name="Search").click()
    matched_row = page.locator("tbody tr", has_text=state.patient_name or "").first
    await matched_row.wait_for(state="visible", timeout=10000)
    await smooth_scroll_to(page, state, matched_row, 850)
    await matched_row.get_by_role("button", name="Open").click()
    await page.get_by_role("heading", name=state.patient_name).wait_for(
        state="visible", timeout=10000
    )
    await read_pause(page, state, 750)
    return f"Scene 1 complete: Patient {state.patient_name} ready."


async def scene_2(page: Page, state: DemoState) -> str:
    """2. Upload a clean lab PDF and a noisy lab PNG, waiting for status done."""
    uploaded_pdf = await upload_lab_if_missing(page, state, "lab_01.pdf")
    uploaded_png = await upload_lab_if_missing(page, state, "lab_02_noisy.png")
    await read_pause(page, state, 850)
    if not uploaded_pdf and not uploaded_png:
        return "Scene 2 complete: lab_01.pdf and lab_02_noisy.png already present (skipped duplicates)."
    return "Scene 2 complete: lab_01.pdf and lab_02_noisy.png uploaded and processed."


async def scene_3(page: Page, state: DemoState) -> str:
    """3. Timeline with type filter & Lab trends with reference band and red out-of-range point."""
    await ensure_lab_docs_uploaded(page, state)
    await ensure_on_patient_page(page, state, tab="Timeline")

    cards = page.locator('article[id^="item-"]')
    await cards.first.wait_for(state="visible", timeout=10000)

    await page.get_by_role("button", name="lab", exact=True).click()
    await read_pause(page, state, 800)
    if await cards.count() > 2:
        await smooth_scroll_to(page, state, cards.nth(2), 750)
        await smooth_scroll_to(page, state, page.get_by_role("tab", name="Timeline"), 650)

    await page.get_by_role("button", name="all", exact=True).click()
    await read_pause(page, state, 700)

    await page.get_by_role("tab", name="Lab trends").click()
    test_select = page.get_by_label("Select Lab Test", exact=False)
    await test_select.wait_for(state="visible", timeout=10000)

    option_val = await test_select.evaluate(
        """(sel) => {
          const opts = Array.from(sel.options);
          const match = opts.find((o) => o.value === '2823-3')
            || opts.find((o) => o.value === '2093-3')
            || opts[0];
          return match ? match.value : '';
        }"""
    )
    if option_val:
        await test_select.select_option(option_val)

    plot_el = page.locator(".js-plotly-plot")
    await plot_el.wait_for(state="visible", timeout=10000)
    await smooth_scroll_to(page, state, plot_el, 1000)
    return "Scene 3 complete: Timeline filtered and Lab trends chart shown."


async def scene_4(page: Page, state: DemoState) -> str:
    """4. Out-of-range lab alerts, including the jump to the timeline item."""
    await ensure_lab_docs_uploaded(page, state)
    await ensure_on_patient_page(page, state)

    alerts_section = page.locator("section", has=page.get_by_role("heading", name="Lab Alerts"))
    first_alert = alerts_section.locator("button").first
    await first_alert.wait_for(state="visible", timeout=10000)
    await smooth_scroll_to(page, state, first_alert, 750)
    await first_alert.click()

    highlighted = page.locator('article[id^="item-"].ring-2').first
    await highlighted.wait_for(state="visible", timeout=10000)
    await smooth_scroll_to(page, state, highlighted, 950)
    return "Scene 4 complete: Clicked alert and jumped to timeline item."


async def _edit_current_queue_item(page: Page, state: DemoState) -> tuple[str, str]:
    """Edit the selected ReviewQueue item value, save it, and return (item_id, patient_id)."""
    value_input = page.get_by_label("Value", exact=True)
    if await value_input.count() > 0:
        old_val = await value_input.input_value()
        try:
            new_val = f"{float(old_val) + 0.1:.2f}".rstrip("0").rstrip(".")
        except ValueError:
            new_val = "14.9"
        await smooth_scroll_to(page, state, value_input, 650)
        await type_into(state, value_input, new_val)
    else:
        dose_input = page.get_by_label("Dose", exact=True)
        if await dose_input.count() > 0:
            await smooth_scroll_to(page, state, dose_input, 650)
            await type_into(state, dose_input, "500 mg (reviewed)")

    edit_btn = page.get_by_role("button", name="Edit & Save")
    await smooth_scroll_to(page, state, edit_btn, 600)

    async with page.expect_response(
        lambda r: "/items/" in r.url and r.url.endswith("/review") and r.request.method == "PATCH",
        timeout=10000,
    ) as resp_info:
        await edit_btn.click()

    resp = await resp_info.value
    if resp.status >= 400:
        raise RuntimeError(f"Review PATCH failed with HTTP {resp.status}")
    body = await resp.json()
    await page.get_by_text("Item successfully marked as edited.").wait_for(
        state="visible", timeout=10000
    )
    await read_pause(page, state, 800)
    return body["item_id"], body["patient_id"]


async def _open_review_queue_with_lab(page: Page, state: DemoState) -> None:
    """Navigate to Review queue and select a lab item (preferring demo patient's items)."""
    await ensure_logged_in(page, state, "doctor")
    await _ensure_unreviewed_item_exists(page, state)

    await page.get_by_role("link", name="Review queue", exact=False).click()
    await page.get_by_role("heading", name="Review queue").wait_for(
        state="visible", timeout=10000
    )

    queue_btns = page.locator('[aria-label="Unreviewed queue items"] button')
    await queue_btns.first.wait_for(state="visible", timeout=10000)

    lab_idx = await queue_btns.evaluate_all(
        """(btns) => {
          const idx = btns.findIndex((b) => (b.textContent || '').toLowerCase().includes('lab'));
          return idx >= 0 ? idx : 0;
        }"""
    )
    await queue_btns.nth(lab_idx).click()

    page_img = page.locator('img[alt^="Document page"]')
    await page_img.wait_for(state="visible", timeout=15000)
    await page.wait_for_function(
        """() => {
          const img = document.querySelector('img[alt^="Document page"]');
          return img && img.complete && img.naturalWidth > 0;
        }""",
        timeout=15000,
    )

    bbox_div = page.locator('img[alt^="Document page"] + div')
    if await bbox_div.count() > 0:
        await bbox_div.wait_for(state="visible", timeout=5000)
        await smooth_scroll_to(page, state, bbox_div, 900)
    else:
        await smooth_scroll_to(page, state, page_img, 900)


async def scene_5(page: Page, state: DemoState) -> str:
    """5. Review queue: open item, show bbox, edit value, save, show Edit history entry."""
    await _open_review_queue_with_lab(page, state)
    item_id, patient_id = await _edit_current_queue_item(page, state)
    state.edited_item_id = item_id
    state.edited_patient_id = patient_id

    await page.goto(f"{config.FRONTEND_URL}/patients/{patient_id}", wait_until="domcontentloaded")
    card = page.locator(f"#item-{item_id}")
    await card.wait_for(state="visible", timeout=10000)
    await smooth_scroll_to(page, state, card, 750)
    await card.get_by_role("button", name="Edit history").click()
    first_entry = card.locator("ul li").first
    await first_entry.wait_for(state="visible", timeout=10000)
    await smooth_scroll_to(page, state, first_entry, 950)
    return f"Scene 5 complete: Edited item {item_id[:8]} and verified Edit history."


async def scene_6(page: Page, state: DemoState) -> str:
    """6. Admin: audit log (readable edit diff), hospitals list, and users page."""
    await ensure_demo_patient(page, state)
    await ensure_logged_in(page, state, "admin")

    await page.get_by_role("link", name="Audit log", exact=True).click()
    await page.get_by_role("heading", name="Audit Log").wait_for(
        state="visible", timeout=10000
    )
    rows = page.locator("tbody tr")
    await rows.first.wait_for(state="visible", timeout=10000)
    await read_pause(page, state, 900)

    count = await rows.count()
    if count > 4:
        await smooth_scroll_to(page, state, rows.nth(min(count - 1, 7)), 750)
        await smooth_scroll_to(page, state, rows.first, 750)

    hospitals_link = page.get_by_role("link", name="Hospitals", exact=True)
    if await hospitals_link.count() > 0:
        await hospitals_link.click()
        await page.get_by_role("heading", name="Hospitals", exact=True).wait_for(
            state="visible", timeout=10000
        )
        hosp_rows = page.locator("tbody tr")
        if await hosp_rows.count() > 0:
            await smooth_scroll_to(page, state, hosp_rows.first, 800)

    await page.get_by_role("link", name="Users", exact=True).click()
    await page.get_by_role("heading", name="User Management").wait_for(
        state="visible", timeout=10000
    )

    if state.patient_id and not state.patient_portal_user:
        username = getattr(state, "_pending_portal_user", f"patient.{int(time.time()) % 10000}")
        password = getattr(state, "_pending_portal_pass", config.CREDENTIALS["patient"]["password"])

        await type_into(state, page.get_by_label("Username", exact=False), username)
        await type_into(state, page.get_by_label("Password", exact=False), password)
        await page.get_by_label("Role", exact=False).first.select_option("patient")

        hosp_sel = page.locator("select").filter(
            has=page.locator('option[value=""]', has_text="Select a hospital...")
        )
        if await hosp_sel.count() > 0:
            target_hosp = state.patient_hospital_id
            if not target_hosp:
                rec = await _fetch_patient_record(state.patient_id)
                target_hosp = rec.get("hospital_id") if rec else None
                state.patient_hospital_id = target_hosp
            if target_hosp:
                await hosp_sel.locator(f'option[value="{target_hosp}"]').wait_for(
                    state="attached", timeout=10000
                )
                await hosp_sel.select_option(target_hosp)

        assoc_sel = page.get_by_label("Associated Patient", exact=False)
        await assoc_sel.wait_for(state="visible", timeout=10000)
        await assoc_sel.locator(f'option[value="{state.patient_id}"]').wait_for(
            state="attached", timeout=10000
        )
        await assoc_sel.select_option(state.patient_id)

        create_btn = page.get_by_role("button", name="Create User")
        await smooth_scroll_to(page, state, create_btn, 600)
        await create_btn.click()

        success_banner = page.locator(".bg-success-container")
        await success_banner.wait_for(state="visible", timeout=10000)
        banner_text = (await success_banner.inner_text()).strip()
        if "created successfully" in banner_text.lower():
            state.patient_portal_user = username
            state.patient_portal_pass = password
        await read_pause(page, state, 900)
    else:
        await smooth_scroll_to(page, state, page.get_by_role("button", name="Create User"), 850)

    return "Scene 6 complete: Inspected Audit log diffs, Hospitals, and Users management."


async def scene_7(page: Page, state: DemoState) -> str:
    """7. Patient login: read-only view with no upload and no review."""
    await _ensure_portal_user_via_api(page, state)

    target_user = state.patient_portal_user or config.CREDENTIALS["patient"]["username"]
    target_pass = state.patient_portal_pass or config.CREDENTIALS["patient"]["password"]

    await ensure_logged_in(page, state, "patient", username=target_user, password=target_pass)
    await page.get_by_text("Read-only patient view").wait_for(state="visible", timeout=10000)

    if await page.get_by_role("link", name="Review queue", exact=False).count() != 0:
        raise AssertionError("Patient role should not see Review queue navigation link.")

    first_card = page.locator('article[id^="item-"]').first
    if await first_card.count() > 0:
        await smooth_scroll_to(page, state, first_card, 850)

    docs_tab = page.get_by_role("tab", name="Documents")
    await smooth_scroll_to(page, state, docs_tab, 600)
    await docs_tab.click()

    if await page.get_by_role("heading", name="Upload medical document").count() != 0:
        raise AssertionError("Patient role should not see Upload medical document control.")

    doc_rows = page.locator("tbody tr")
    if await doc_rows.count() > 0:
        await doc_rows.first.wait_for(state="visible", timeout=10000)
        await smooth_scroll_to(page, state, doc_rows.last, 900)
    else:
        await read_pause(page, state, 850)
    return f"Scene 7 complete: Verified read-only portal for {target_user}."


async def _doctor_b_has_access(patient_id: str | None) -> bool:
    """Return True if Hospital B doctor currently has active API access to patient_id."""
    if not patient_id:
        return False
    return (await _fetch_patient_record(patient_id, role="doctor_b")) is not None


async def _submit_access_request_ui(page: Page, state: DemoState) -> None:
    """As Hospital B doctor, submit a cross-hospital request with a synthetic proof PDF."""
    await ensure_logged_in(page, state, "doctor_b")
    await page.get_by_role("link", name="Request access", exact=True).click()
    await page.get_by_role("heading", name="Request access", exact=True).wait_for(
        state="visible", timeout=10000
    )

    await type_into(
        state,
        page.get_by_placeholder("e.g. Test Patient 01"),
        state.patient_name or "",
    )
    await page.locator('input[type="date"]').fill(state.patient_dob)
    if state.patient_ext_id:
        await type_into(
            state,
            page.get_by_placeholder("e.g. SYN-001"),
            state.patient_ext_id,
        )
    await type_into(
        state,
        page.get_by_placeholder("State clinical reason for consult or referral"),
        "Cross-hospital cardiology & lab consult",
    )

    proof_path = config.SYNTHETIC_DIR / "lab_01.pdf"
    if proof_path.is_file():
        await page.locator('input[type="file"]').set_input_files(str(proof_path))

    submit_btn = page.get_by_role("button", name="Submit Access Request")
    await smooth_scroll_to(page, state, submit_btn, 600)
    await submit_btn.click()

    await page.locator(".bg-success-container").filter(has_text="Request submitted").wait_for(
        state="visible", timeout=15000
    )
    outgoing_heading = page.get_by_role("heading", name="Outgoing requests")
    await smooth_scroll_to(page, state, outgoing_heading, 900)


async def _approve_access_request_ui(page: Page, state: DemoState, create_if_missing: bool = False) -> None:
    """As the demo patient, review advisory AI check, view decrypted proof, and approve."""
    await _ensure_portal_user_via_api(page, state)
    target_user = state.patient_portal_user or config.CREDENTIALS["patient"]["username"]
    target_pass = state.patient_portal_pass or config.CREDENTIALS["patient"]["password"]

    await ensure_logged_in(page, state, "patient", username=target_user, password=target_pass)
    await page.get_by_role("link", name="Access requests", exact=True).click()
    await page.get_by_role("heading", name="Access requests", exact=True).wait_for(
        state="visible", timeout=10000
    )

    pending_card = page.locator("article", has=page.get_by_role("button", name="Approve")).first
    if create_if_missing and await pending_card.count() == 0:
        await _submit_access_request_ui(page, state)
        await ensure_logged_in(page, state, "patient", username=target_user, password=target_pass)
        await page.get_by_role("link", name="Access requests", exact=True).click()
        await page.get_by_role("heading", name="Access requests").wait_for(
            state="visible", timeout=10000
        )

    await pending_card.wait_for(state="visible", timeout=10000)
    await smooth_scroll_to(page, state, pending_card, 800)

    advisory_heading = pending_card.get_by_text("AI document check: advisory, not proof")
    if await advisory_heading.count() > 0:
        await smooth_scroll_to(page, state, advisory_heading, 900)

    view_proof_btn = pending_card.get_by_role("button", name="View proof")
    if await view_proof_btn.count() > 0:
        await smooth_scroll_to(page, state, view_proof_btn, 600)
        await view_proof_btn.click()
        proof_img = pending_card.locator('img[alt="Supporting proof page 1"]')
        await proof_img.wait_for(state="visible", timeout=15000)
        await page.wait_for_function(
            """() => {
              const img = document.querySelector('img[alt="Supporting proof page 1"]');
              return img && img.complete && img.naturalWidth > 0;
            }""",
            timeout=15000,
        )
        await smooth_scroll_to(page, state, proof_img, 1000)

    approve_btn = pending_card.get_by_role("button", name="Approve")
    await smooth_scroll_to(page, state, approve_btn, 600)
    await approve_btn.click()
    await page.get_by_text("Request approved.").wait_for(state="visible", timeout=10000)
    await read_pause(page, state, 900)


async def scene_8(page: Page, state: DemoState) -> str:
    """8. Cross-hospital access requests: block -> request w/ proof -> patient approves -> read-only view."""
    if not (state.capabilities.get("access_requests") and state.capabilities.get("second_hospital")):
        msg = "Scene 8 skipped: Hospitals and access-requests features are not present in this build."
        print(f"[Demo] {msg}")
        return msg

    await _ensure_portal_user_via_api(page, state)
    already_granted = await _doctor_b_has_access(state.patient_id)

    await ensure_logged_in(page, state, "doctor_b")
    await page.locator('[data-testid="sidebar-hospital-name"]').wait_for(
        state="visible", timeout=10000
    )

    if not already_granted:
        # 1. Confirm Hospital B doctor cannot list or open Hospital A's patient
        search_input = page.get_by_placeholder("Search patients by name...")
        await type_into(state, search_input, state.patient_name or "")
        await page.get_by_role("button", name="Search").click()
        await page.get_by_text("No patients found").wait_for(state="visible", timeout=10000)
        await read_pause(page, state, 800)

        await page.goto(
            f"{config.FRONTEND_URL}/patients/{state.patient_id}",
            wait_until="domcontentloaded",
        )
        await page.get_by_role("heading", name="Unable to load patient record").wait_for(
            state="visible", timeout=10000
        )
        await read_pause(page, state, 900)

        # 2. Submit cross-hospital request with proof document
        await _submit_access_request_ui(page, state)

        # 3. Patient inspects AI advisory check + proof image and approves
        await _approve_access_request_ui(page, state)

        # 4. Return as Hospital B doctor to open granted read-only record
        await ensure_logged_in(page, state, "doctor_b")

    await page.get_by_role("link", name="Request access", exact=True).click()
    await page.get_by_role("heading", name="Request access", exact=True).wait_for(
        state="visible", timeout=10000
    )

    open_link = page.locator("a", has_text="Open Record").first
    await open_link.wait_for(state="visible", timeout=10000)
    await smooth_scroll_to(page, state, open_link, 800)
    await open_link.click()

    await page.get_by_role("heading", name=state.patient_name).wait_for(
        state="visible", timeout=10000
    )
    await page.get_by_text("Cross-hospital read-only access").wait_for(
        state="visible", timeout=10000
    )
    await read_pause(page, state, 900)

    first_card = page.locator('article[id^="item-"]').first
    if await first_card.count() > 0:
        await smooth_scroll_to(page, state, first_card, 800)

    docs_tab = page.get_by_role("tab", name="Documents")
    await smooth_scroll_to(page, state, docs_tab, 600)
    await docs_tab.click()

    if await page.get_by_role("heading", name="Upload medical document").count() != 0:
        raise AssertionError("Cross-hospital read-only access should not show Upload medical document.")

    doc_rows = page.locator("tbody tr")
    if await doc_rows.count() > 0:
        await doc_rows.first.wait_for(state="visible", timeout=10000)
        await smooth_scroll_to(page, state, doc_rows.last, 900)

    if already_granted:
        return (
            f"Scene 8 complete: Demonstrated cross-hospital read-only access for dr_sen on "
            f"{state.patient_name} (tap Reset for a fresh blocked-to-approved cycle)."
        )
    return (
        f"Scene 8 complete: dr_sen blocked -> submitted proof request -> patient approved -> "
        f"cross-hospital read-only view verified for {state.patient_name}."
    )


SCENE_RUNNERS = {
    1: scene_1,
    2: scene_2,
    3: scene_3,
    4: scene_4,
    5: scene_5,
    6: scene_6,
    7: scene_7,
    8: scene_8,
}


# ---------------------------------------------------------------------------
# Direct Jumps (Go to) & Single Actions
# ---------------------------------------------------------------------------

async def goto_target(page: Page, state: DemoState, target: str) -> str:
    """Jump directly to a named screen after fixing the required role login."""
    if target == "patient-list":
        await ensure_logged_in(page, state, "doctor")
        await page.get_by_role("link", name="Patients", exact=True).click()
        await page.get_by_role("heading", name="Patients").wait_for(
            state="visible", timeout=10000
        )
        return "Navigated to Patient list."

    if target == "patient-page":
        await ensure_on_patient_page(page, state)
        return f"Navigated to Patient page ({state.patient_name})."

    if target == "timeline":
        await ensure_on_patient_page(page, state, tab="Timeline")
        return "Navigated to Timeline tab."

    if target == "lab-trends":
        await ensure_lab_docs_uploaded(page, state)
        await ensure_on_patient_page(page, state, tab="Lab trends")
        return "Navigated to Lab trends tab."

    if target == "documents":
        await ensure_on_patient_page(page, state, tab="Documents")
        return "Navigated to Documents tab."

    if target == "alerts":
        await ensure_lab_docs_uploaded(page, state)
        await ensure_on_patient_page(page, state)
        alerts_heading = page.get_by_role("heading", name="Lab Alerts")
        await smooth_scroll_to(page, state, alerts_heading, 750)
        return "Scrolled to Lab Alerts section."

    if target == "review-queue":
        await ensure_logged_in(page, state, "doctor")
        await page.get_by_role("link", name="Review queue", exact=False).click()
        await page.get_by_role("heading", name="Review queue").wait_for(
            state="visible", timeout=10000
        )
        return "Navigated to Review queue."

    if target == "audit-log":
        await ensure_logged_in(page, state, "admin")
        await page.get_by_role("link", name="Audit log", exact=True).click()
        await page.get_by_role("heading", name="Audit Log").wait_for(
            state="visible", timeout=10000
        )
        return "Navigated to Audit log."

    if target == "users":
        await ensure_logged_in(page, state, "admin")
        await page.get_by_role("link", name="Users", exact=True).click()
        await page.get_by_role("heading", name="User Management").wait_for(
            state="visible", timeout=10000
        )
        return "Navigated to Users management."

    if target == "access-requests":
        if not state.capabilities.get("access_requests"):
            raise RuntimeError("Access requests feature is not present in this build.")
        auth = await _get_browser_auth(page)
        role_now = ((auth or {}).get("user") or {}).get("role")
        if role_now not in ("patient", "hospital_admin", "admin"):
            await _ensure_portal_user_via_api(page, state)
            await ensure_logged_in(
                page,
                state,
                "patient",
                username=state.patient_portal_user or config.CREDENTIALS["patient"]["username"],
                password=state.patient_portal_pass or config.CREDENTIALS["patient"]["password"],
            )
        await page.get_by_role("link", name="Access requests", exact=True).click()
        await page.get_by_role("heading", name="Access requests").wait_for(
            state="visible", timeout=10000
        )
        return "Navigated to Access requests."

    raise ValueError(f"Unknown navigation target: {target}")


async def run_action(page: Page, state: DemoState, action: str) -> str:
    """Execute one standalone remote action with precondition repair."""
    if action == "upload-clean-pdf":
        uploaded = await upload_lab_if_missing(page, state, "lab_01.pdf")
        return (
            "Uploaded lab_01.pdf (done)."
            if uploaded
            else "Skipped upload: lab_01.pdf already exists for demo patient."
        )

    if action == "upload-noisy-png":
        uploaded = await upload_lab_if_missing(page, state, "lab_02_noisy.png")
        return (
            "Uploaded lab_02_noisy.png (done)."
            if uploaded
            else "Skipped upload: lab_02_noisy.png already exists for demo patient."
        )

    if action == "edit-review-value":
        await _open_review_queue_with_lab(page, state)
        item_id, patient_id = await _edit_current_queue_item(page, state)
        state.edited_item_id = item_id
        state.edited_patient_id = patient_id
        return f"Edited and saved review item {item_id[:8]}."

    if action == "confirm-item":
        await _open_review_queue_with_lab(page, state)
        confirm_btn = page.get_by_role("button", name="Confirm")
        await smooth_scroll_to(page, state, confirm_btn, 600)
        async with page.expect_response(
            lambda r: "/items/" in r.url and r.url.endswith("/review") and r.request.method == "PATCH",
            timeout=10000,
        ) as resp_info:
            await confirm_btn.click()
        resp = await resp_info.value
        if resp.status >= 400:
            raise RuntimeError(f"Confirm PATCH failed with HTTP {resp.status}")
        await page.get_by_text("Item successfully marked as confirmed.").wait_for(
            state="visible", timeout=10000
        )
        await read_pause(page, state, 750)
        return "Confirmed top unreviewed queue item."

    if action == "send-access-request":
        if not state.capabilities.get("access_requests"):
            raise RuntimeError("Access requests feature is not present in this build.")
        await _ensure_portal_user_via_api(page, state)
        await _submit_access_request_ui(page, state)
        return f"Submitted cross-hospital access request for {state.patient_name} as dr_sen."

    if action == "approve-access-request":
        if not state.capabilities.get("access_requests"):
            raise RuntimeError("Access requests feature is not present in this build.")
        await _approve_access_request_ui(page, state, create_if_missing=True)
        return f"Approved incoming cross-hospital access request as {state.patient_portal_user}."

    raise ValueError(f"Unknown action: {action}")
