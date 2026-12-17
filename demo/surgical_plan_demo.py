"""Standalone Playwright demo for the surgical plan feature.

Walks through:
  1. Provisioning a fresh Hospital A patient + portal login (via API).
  2. Doctor (dr_rao) opens the patient, uploads a real kidney-stone X-ray (demo/assets, CC BY 2.0),
     draws annotations, labels them, names the procedure, explains it, and publishes.
  3. Signs out, signs in as the patient and opens the plan.
  4. Patient asks the AI chatbot questions about the plan (answers come from the live LLM).

Run from the repository root while backend (:8000) and frontend (:5173) are running:
    demo\\venv\\Scripts\\python -m demo.surgical_plan_demo --gap 3
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
import sys
import urllib.request
import uuid

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from playwright.async_api import Page, async_playwright

from demo import config
from demo.scenes import (
    CLICK_OVERLAY_SCRIPT,
    DemoState,
    _api_call_sync,
    ensure_logged_in,
    logout_to_home,
    pause_gate,
    smooth_scroll_to,
    type_into,
)

SCAN = config.DEMO_DIR / "assets" / "kidney_stones_kub.jpg"
SCAN_W, SCAN_H = 636, 675  # native pixels, used to place marks by eye

PROCEDURE = "Ureteroscopic laser lithotripsy (right)"
EXPLANATION = (
    "Your X-ray shows two stones. The one on the right side is blocking your kidney and is the one we will treat. "
    "Under general anaesthesia I pass a thin camera up through your bladder, break the stone with a laser and remove the pieces. "
    "There are no cuts. A small stent stays in for about two weeks. Most people go home the same or next day."
)

# (tool, (x1, y1), (x2, y2), label) in native image pixels
MARKS = [
    ("ellipse", (170, 182), (225, 232), "Stone on the right side: the one we will treat"),
    ("ellipse", (430, 135), (470, 175), "Smaller stone on the left: we will keep an eye on it"),
    ("arrow", (300, 545), (215, 240), "Route of the camera, up from the bladder"),
]
TOOL_BUTTON = {"rect": "Rectangle", "ellipse": "Circle", "arrow": "Arrow"}

QUESTIONS = [
    "What do the marked areas on my scan mean?",
    "Will I need to stay in hospital overnight, and are there any cuts?",
    "Will it hurt afterwards, and can I drive home?",
]


def _health_ok() -> bool:
    try:
        with urllib.request.urlopen(f"{config.API_BASE_URL}/health", timeout=5) as r:
            return r.status == 200
    except Exception:
        return False


def _provision_patient(
    base_name: str = "Rohan Mehra",
    dob: str = "1976-02-09",
    sex: str = "male",
    portal_prefix: str = "rohan",
    suffix_name: bool = True,
) -> dict[str, str]:
    """Create a fresh Hospital A patient and portal login so the demo never collides with old data."""
    doc = config.CREDENTIALS["doctor"]
    st, auth = _api_call_sync("POST", "/auth/login", None, {"username": doc["username"], "password": doc["password"]})
    if st != 200:
        raise RuntimeError(f"Doctor login failed: {auth}")
    doc_token = auth["access_token"]
    st, me = _api_call_sync("GET", "/auth/me", doc_token)
    hospital_id = me["hospital_id"]

    suffix = uuid.uuid4().hex[:4].upper()
    name = f"{base_name} {suffix}" if suffix_name else base_name
    st, patient = _api_call_sync(
        "POST", "/patients", doc_token,
        {"full_name": name, "date_of_birth": dob, "sex": sex, "external_id": f"DEMO-{suffix}"},
    )
    if st not in (200, 201):
        raise RuntimeError(f"Could not create patient: {patient}")

    ha = config.CREDENTIALS["hospital_admin_a"]
    st, hauth = _api_call_sync("POST", "/auth/login", None, {"username": ha["username"], "password": ha["password"]})
    if st != 200:
        raise RuntimeError(f"Hospital admin login failed: {hauth}")
    portal_user = f"{portal_prefix}_{suffix.lower()}"
    portal_pass = config.CREDENTIALS["patient"]["password"]
    st, cu = _api_call_sync(
        "POST", "/users", hauth["access_token"],
        {"username": portal_user, "password": portal_pass, "role": "patient",
         "hospital_id": hospital_id, "patient_id": patient["patient_id"]},
    )
    if st not in (200, 201):
        raise RuntimeError(f"Could not create portal user: {cu}")
    return {"name": name, "portal_user": portal_user, "portal_pass": portal_pass}


async def pause(page: Page, seconds: float, label: str = "") -> None:
    if label:
        print(f"  [pause {seconds:.1f}s] {label}", flush=True)
    await page.wait_for_timeout(int(max(0.5, seconds) * 1000))


async def draw_mark(page: Page, state: DemoState, index: int, mark: tuple) -> None:
    tool, (x1, y1), (x2, y2), label = mark
    await page.get_by_role("button", name=TOOL_BUTTON[tool], exact=True).click()
    img = page.locator('img[alt="Medical scan"]')
    await smooth_scroll_to(page, state, img, 500)
    box = await img.bounding_box()
    assert box, "scan image not visible"

    def at(px: float, py: float) -> tuple[float, float]:
        return box["x"] + px / SCAN_W * box["width"], box["y"] + py / SCAN_H * box["height"]

    sx, sy = at(x1, y1)
    ex, ey = at(x2, y2)
    await page.mouse.move(sx, sy)
    await page.mouse.down()
    await page.mouse.move(ex, ey, steps=10)
    await page.mouse.up()

    label_input = page.get_by_label(f"Label for mark {index}")
    await label_input.wait_for(state="visible", timeout=5000)
    await type_into(state, label_input, label)


async def ask(
    page: Page, state: DemoState, question: str, gap: float, label: str = "Ask about this plan"
) -> None:
    chat = page.locator(f'section[aria-label="{label}"]')
    replies = chat.locator("span.bg-paper-3")
    before = await replies.count()
    box = chat.get_by_label("Your question")
    await smooth_scroll_to(page, state, box, 500)
    await type_into(state, box, question)
    await box.press("Enter")
    await page.wait_for_function(
        """([sel, n]) => document.querySelectorAll(sel).length > n""",
        arg=[f'section[aria-label="{label}"] span.bg-paper-3', before],
        timeout=45000,
    )
    await smooth_scroll_to(page, state, replies.last, 600)
    print(f"    Q: {question}\n    A: {(await replies.last.inner_text()).strip()}", flush=True)
    await pause(page, gap, "Reading the AI answer")


async def run(gap: float, fullscreen: bool, headless: bool) -> None:
    if not _health_ok():
        sys.exit(f"Backend not reachable at {config.API_BASE_URL}. Start it first (uvicorn backend.main:app --port 8000).")
    if not SCAN.is_file():
        sys.exit(f"Missing demo scan: {SCAN}")

    print("Demo image: 'Kidney stones abdominal X-ray' by Bill Rhodes, CC BY 2.0 (see demo/assets/ATTRIBUTION.md)", flush=True)
    print("[Step 0] Creating a fresh Hospital A patient + portal login...", flush=True)
    info = await asyncio.to_thread(_provision_patient)
    print(f"  Patient: {info['name']} (portal login: {info['portal_user']})", flush=True)

    state = DemoState()
    launch_args = ["--start-fullscreen"] if fullscreen else ["--start-maximized"]

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless, slow_mo=220, args=launch_args)
        ctx_kwargs = {"viewport": config.VIEWPORT} if headless else {"no_viewport": True}
        context = await browser.new_context(**ctx_kwargs)
        await context.add_init_script(CLICK_OVERLAY_SCRIPT)
        page = await context.new_page()
        try:
            # --- Doctor: open the patient ---------------------------------
            print("[Step 1] Doctor signs in and opens the patient...", flush=True)
            await ensure_logged_in(page, state, "doctor")
            await type_into(state, page.get_by_placeholder("Search patients by name..."), info["name"])
            await page.get_by_role("button", name="Search", exact=True).click()
            await page.get_by_role("button", name=info["name"]).click()
            await page.get_by_role("heading", name=info["name"]).wait_for(state="visible", timeout=10000)
            await pause(page, gap, "Patient record open")

            # --- Doctor: build the plan -----------------------------------
            print("[Step 2] Doctor creates a surgical plan from the scan...", flush=True)
            tab = page.get_by_role("tab", name="Surgical plans")
            await smooth_scroll_to(page, state, tab, 500)
            await tab.click()
            await page.get_by_role("button", name="New surgical plan").click()
            await page.locator('input[type="file"]').set_input_files(str(SCAN))
            await page.locator('img[alt="Medical scan"]').wait_for(state="visible", timeout=10000)
            await page.wait_for_function(
                "() => { const i = document.querySelector('img[alt=\"Medical scan\"]'); return i && i.complete && i.naturalWidth > 0; }",
                timeout=10000,
            )
            await pause(page, gap, "Scan uploaded into the editor")

            print("[Step 3] Annotating the scan...", flush=True)
            for i, mark in enumerate(MARKS, start=1):
                await draw_mark(page, state, i, mark)
                await pause(page, gap * 0.5, f"Mark {i} drawn and labelled")

            await type_into(state, page.get_by_placeholder("e.g. Laparoscopic pyelolithotomy"), PROCEDURE)
            # The long explanation is pasted (not typed) to save time; every other field is typed.
            await pause_gate(state)
            await page.get_by_placeholder("What will be done, why, and what the patient can expect.").fill(EXPLANATION)
            await pause(page, 2.5, "Explanation pasted; short gap before publishing")

            publish = page.get_by_role("button", name="Save & publish")
            await smooth_scroll_to(page, state, publish, 500)
            await publish.click()
            await page.get_by_role("heading", name=PROCEDURE).wait_for(state="visible", timeout=15000)
            await page.get_by_text("published", exact=True).first.wait_for(state="visible", timeout=5000)
            await pause(page, gap, "Plan published: the patient can now see it")

            # --- Patient ---------------------------------------------------
            print("[Step 4] Switching to the patient account...", flush=True)
            await logout_to_home(page, state)
            await pause(page, gap * 0.6, "Signed out of the doctor account")
            await ensure_logged_in(page, state, "patient", username=info["portal_user"], password=info["portal_pass"])
            ptab = page.get_by_role("tab", name="Surgical plans")
            await smooth_scroll_to(page, state, ptab, 500)
            await ptab.click()
            await page.get_by_role("heading", name=PROCEDURE).wait_for(state="visible", timeout=10000)
            await page.wait_for_function(
                "() => { const i = document.querySelector('img[alt=\"Medical scan\"]'); return i && i.complete && i.naturalWidth > 0; }",
                timeout=10000,
            )
            if await page.get_by_role("button", name="New surgical plan").count() != 0:
                raise AssertionError("Patient must not see the New surgical plan button.")
            await smooth_scroll_to(page, state, page.locator('img[alt="Medical scan"]'), 600)
            await pause(page, gap, "Patient sees the annotated scan and explanation (read-only)")

            first_mark = page.get_by_role("button", name=MARKS[0][3])
            await first_mark.click()
            await pause(page, gap * 0.6, "Clicking a mark in the list highlights it on the scan")

            print("[Step 5] Patient asks the AI chatbot about the plan...", flush=True)
            for q in QUESTIONS:
                await ask(page, state, q, gap)

            print("[Done] Surgical plan demo completed successfully.", flush=True)
            if not headless:
                print("Browser left open. Close the window (or press Ctrl+C here) when you are finished.", flush=True)
                closed = asyncio.Event()
                browser.on("disconnected", lambda _: closed.set())
                await closed.wait()
        finally:
            try:
                await browser.close()
            except Exception:
                pass  # already closed by the user


def main() -> None:
    ap = argparse.ArgumentParser(description="Playwright demo for the surgical plan feature.")
    ap.add_argument("--gap", type=float, default=3.0, help="Seconds to pause between steps (default: 3.0).")
    ap.add_argument("--fullscreen", action="store_true", help="Launch browser in borderless fullscreen.")
    ap.add_argument("--headless", action="store_true", help="Run Chromium headless.")
    args = ap.parse_args()
    asyncio.run(run(args.gap, args.fullscreen, args.headless))


if __name__ == "__main__":
    main()
