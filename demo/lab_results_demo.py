"""Standalone Playwright demo: blood-sugar test, doctor to patient, with AI Q&A.

Walks through:
  1. Provisioning a fresh Hospital A patient + portal login (via API).
  2. Doctor (dr_rao) uploads two fasting-glucose lab reports (September and December).
     Values are extracted, flagged against the reference range and trended.
  3. Doctor generates the cited AI summary.
  4. Signs out, signs in as the patient: alerts, trend chart, then the "Ask AI" chat about the results
     (answers come from the live LLM, grounded on the stored records).

Run from the repository root while backend (:8000) and frontend (:5173) are running:
    demo\\venv\\Scripts\\python -m demo.lab_results_demo --gap 3
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from playwright.async_api import async_playwright

from demo import config
from demo.scenes import (
    CLICK_OVERLAY_SCRIPT,
    DemoState,
    ensure_logged_in,
    logout_to_home,
    smooth_scroll_to,
    type_into,
)
from demo.surgical_plan_demo import _health_ok, _provision_patient, ask, pause

REPORTS = ["sugar_test_sep.pdf", "sugar_test_dec.pdf"]
CHAT = "Ask about my record"
QUESTIONS = [
    "Is my blood sugar normal?",
    "Is it getting better since September?",
    "What can I do to bring it down, and should I be worried?",
]


async def upload_report(page, state: DemoState, filename: str) -> None:
    await page.locator('input[type="file"]').set_input_files(str(config.DEMO_DIR / "assets" / filename))
    await page.get_by_text(f"Done: {filename} extracted").wait_for(state="visible", timeout=60000)


async def run(gap: float, fullscreen: bool, headless: bool) -> None:
    if not _health_ok():
        sys.exit(f"Backend not reachable at {config.API_BASE_URL}. Start it first (uvicorn backend.main:app --port 8000).")
    for f in REPORTS:
        if not (config.DEMO_DIR / "assets" / f).is_file():
            sys.exit(f"Missing {f}. Run: python scripts/make_sugar_pdfs.py")

    print("[Step 0] Creating a fresh Hospital A patient + portal login...", flush=True)
    info = await asyncio.to_thread(
        _provision_patient, "Meera Iyer", "1981-05-23", "female", "meera", False
    )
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
            # --- Doctor ----------------------------------------------------
            print("[Step 1] Doctor signs in and opens the patient...", flush=True)
            await ensure_logged_in(page, state, "doctor")
            await type_into(state, page.get_by_placeholder("Search patients by name..."), info["name"])
            await page.get_by_role("button", name="Search", exact=True).click()
            await page.get_by_role("button", name=info["name"]).first.click()  # newest match first
            await page.get_by_role("heading", name=info["name"]).wait_for(state="visible", timeout=10000)
            await pause(page, gap, "Patient record open (no data yet)")

            print("[Step 2] Doctor uploads two blood-sugar reports...", flush=True)
            docs_tab = page.get_by_role("tab", name="Documents")
            await smooth_scroll_to(page, state, docs_tab, 500)
            await docs_tab.click()
            for f in REPORTS:
                await upload_report(page, state, f)
                await pause(page, gap * 0.6, f"{f} encrypted, extracted and normalised")

            print("[Step 3] Reviewing the extracted results...", flush=True)
            await page.get_by_role("tab", name="Timeline").click()
            await smooth_scroll_to(page, state, page.get_by_role("tab", name="Timeline"), 500)
            await pause(page, gap, "Timeline: results from both reports, newest first")
            await page.get_by_role("tab", name="Lab trends").click()
            await pause(page, gap * 1.5, "Glucose trend against the reference range")

            print("[Step 4] Doctor generates the cited AI summary...", flush=True)
            gen = page.get_by_role("button", name="Generate summary")
            await smooth_scroll_to(page, state, gen, 500)
            await gen.click()
            await page.get_by_text("No summary generated yet").wait_for(state="hidden", timeout=90000)
            await pause(page, gap * 1.5, "Summary generated; every sentence cites a stored record")

            # --- Patient ---------------------------------------------------
            print("[Step 5] Switching to the patient account...", flush=True)
            await logout_to_home(page, state)
            await ensure_logged_in(page, state, "patient", username=info["portal_user"], password=info["portal_pass"])
            await pause(page, gap, "Patient sees their own record (read-only) with alerts")

            trends = page.get_by_role("tab", name="Lab trends")
            await smooth_scroll_to(page, state, trends, 500)
            await trends.click()
            await pause(page, gap * 1.5, "Patient views the glucose trend")

            print("[Step 6] Patient asks the AI about the results...", flush=True)
            ask_tab = page.get_by_role("tab", name="Ask AI")
            await ask_tab.click()
            for q in QUESTIONS:
                await ask(page, state, q, gap, label=CHAT)

            print("[Done] Lab results demo completed successfully.", flush=True)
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
    ap = argparse.ArgumentParser(description="Playwright demo: lab results from doctor to patient with AI Q&A.")
    ap.add_argument("--gap", type=float, default=3.0, help="Seconds to pause between steps (default: 3.0).")
    ap.add_argument("--fullscreen", action="store_true", help="Launch browser in borderless fullscreen.")
    ap.add_argument("--headless", action="store_true", help="Run Chromium headless.")
    args = ap.parse_args()
    asyncio.run(run(args.gap, args.fullscreen, args.headless))


if __name__ == "__main__":
    main()
