"""Standalone Playwright demo for cross-hospital doctor access requests.

Walks step by step through:
  1. Provisioning a Hospital A patient with a processed lab PDF & portal account.
  2. Logging in as Hospital B doctor (dr_sen) and confirming Hospital A's patient is blocked.
  3. Submitting a cross-hospital access request with a proof PDF.
  4. Logging in as the Hospital A patient, inspecting the advisory AI document check + decrypted proof image, and approving.
  5. Logging back in as Hospital B doctor (dr_sen) and opening the granted read-only patient record.
  6. Logging in as admin to show the append-only audit log entries.

Run from the repository root while backend (:8000) and frontend (:5173) are running:
    demo\\venv\\Scripts\\python -m demo.cross_hospital_demo --gap 3
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
import uuid

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from playwright.async_api import async_playwright

from demo import config
from demo.scenes import (
    CLICK_OVERLAY_SCRIPT,
    DemoState,
    _api_call_sync,
    _api_login,
    ensure_logged_in,
    logout_to_home,
    smooth_scroll_to,
    type_into,
)


def _upload_multipart_sync(
    path: str,
    token: str,
    file_path: Path,
    content_type: str = "application/pdf",
) -> tuple[int, dict]:
    """Upload a file via multipart/form-data using Python stdlib only."""
    boundary = f"----ClarityChartDemo{uuid.uuid4().hex}"
    file_bytes = file_path.read_bytes()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    req = urllib.request.Request(
        f"{config.API_BASE_URL}{path}",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        return err.code, {"detail": raw}


def _prepare_hospital_a_patient() -> dict[str, str]:
    """Create a fresh Hospital A patient with a processed lab PDF and linked patient user."""
    # Login as Hospital A doctor to create patient & upload lab PDF
    doc_cred = config.CREDENTIALS["doctor"]
    status, doc_auth = _api_call_sync(
        "POST",
        "/auth/login",
        None,
        {"username": doc_cred["username"], "password": doc_cred["password"]},
    )
    if status != 200:
        raise RuntimeError(f"Could not log in as Hospital A doctor: {doc_auth}")
    doc_token = doc_auth["access_token"]

    me_status, me_data = _api_call_sync("GET", "/auth/me", doc_token)
    if me_status != 200 or not me_data.get("hospital_id"):
        raise RuntimeError(f"Could not resolve Hospital A ID: {me_data}")
    hospital_a_id = me_data["hospital_id"]

    stamp = datetime.now(timezone.utc).strftime("%H%M%S")
    suffix = uuid.uuid4().hex[:4].upper()
    full_name = f"Ananya Sharma {suffix}"
    dob = "1989-06-15"
    external_id = f"HOSP-A-{stamp}"

    p_status, patient = _api_call_sync(
        "POST",
        "/patients",
        doc_token,
        {
            "full_name": full_name,
            "date_of_birth": dob,
            "sex": "female",
            "external_id": external_id,
        },
    )
    if p_status not in (200, 201):
        raise RuntimeError(f"Failed to create Hospital A patient ({p_status}): {patient}")
    patient_id = patient["patient_id"]

    lab_pdf = config.SYNTHETIC_DIR / "lab_01.pdf"
    if not lab_pdf.is_file():
        raise FileNotFoundError(f"Missing sample lab PDF: {lab_pdf}")

    u_status, u_data = _upload_multipart_sync(
        f"/patients/{patient_id}/documents", doc_token, lab_pdf, "application/pdf"
    )
    if u_status not in (200, 201, 202):
        raise RuntimeError(f"Failed to upload lab_01.pdf ({u_status}): {u_data}")
    doc_id = u_data["document_id"]

    deadline = time.monotonic() + 30.0
    while time.monotonic() < deadline:
        d_status, d_data = _api_call_sync("GET", f"/documents/{doc_id}", doc_token)
        if d_status == 200 and d_data.get("status") == "done":
            break
        if d_status == 200 and d_data.get("status") == "failed":
            raise RuntimeError(f"Background extraction failed: {d_data}")
        time.sleep(0.5)

    # Create patient portal login via Hospital A admin
    h_cred = config.CREDENTIALS["hospital_admin_a"]
    h_status, h_auth = _api_call_sync(
        "POST",
        "/auth/login",
        None,
        {"username": h_cred["username"], "password": h_cred["password"]},
    )
    if h_status != 200:
        raise RuntimeError(f"Could not log in as Hospital A admin: {h_auth}")
    h_token = h_auth["access_token"]

    portal_user = f"ananya_{suffix.lower()}"
    portal_pass = config.CREDENTIALS["patient"]["password"]
    cu_status, cu_data = _api_call_sync(
        "POST",
        "/users",
        h_token,
        {
            "username": portal_user,
            "password": portal_pass,
            "role": "patient",
            "hospital_id": hospital_a_id,
            "patient_id": patient_id,
        },
    )
    if cu_status not in (200, 201):
        raise RuntimeError(f"Failed to create portal user ({cu_status}): {cu_data}")

    return {
        "patient_id": patient_id,
        "full_name": full_name,
        "date_of_birth": dob,
        "external_id": external_id,
        "portal_user": portal_user,
        "portal_pass": portal_pass,
    }


async def step_pause(page, gap_seconds: float, label: str = "") -> None:
    """Wait between steps so every transition settles and stays readable."""
    if label:
        print(f"  [pause {gap_seconds:.1f}s] {label}", flush=True)
    await page.wait_for_timeout(int(max(0.5, gap_seconds) * 1000))


async def run_cross_hospital_demo(
    gap_seconds: float = 3.0,
    fullscreen: bool = False,
    headless: bool = False,
    show_audit: bool = True,
) -> None:
    print("[Step 0] Seeding Hospital A demo patient + lab PDF + portal user...", flush=True)
    patient_info = await asyncio.to_thread(_prepare_hospital_a_patient)
    print(
        f"  Created Hospital A patient: {patient_info['full_name']} "
        f"(portal login: {patient_info['portal_user']})",
        flush=True,
    )

    state = DemoState()
    state.patient_id = patient_info["patient_id"]
    state.patient_name = patient_info["full_name"]
    state.patient_dob = patient_info["date_of_birth"]
    state.patient_ext_id = patient_info["external_id"]
    state.patient_portal_user = patient_info["portal_user"]
    state.patient_portal_pass = patient_info["portal_pass"]

    launch_args = ["--start-fullscreen"] if fullscreen else ["--start-maximized"]

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=headless,
            slow_mo=320,
            args=launch_args,
        )
        context_kwargs = (
            {"viewport": config.VIEWPORT} if headless else {"no_viewport": True}
        )
        context = await browser.new_context(**context_kwargs)
        await context.add_init_script(CLICK_OVERLAY_SCRIPT)
        page = await context.new_page()

        try:
            # ---------------------------------------------------------------
            # Step 1: Log in as Hospital B Doctor (City Heart Institute)
            # ---------------------------------------------------------------
            print("[Step 1] Logging in as Hospital B doctor (dr_sen)...", flush=True)
            await ensure_logged_in(page, state, "doctor_b")
            await page.locator('[data-testid="sidebar-hospital-name"]').wait_for(
                state="visible", timeout=10000
            )
            await step_pause(page, gap_seconds, "Doctor B signed into City Heart Institute")

            # ---------------------------------------------------------------
            # Step 2: Confirm Hospital A's patient is blocked from search & URL
            # ---------------------------------------------------------------
            print("[Step 2] Verifying Hospital B cannot search or open Hospital A patient...", flush=True)
            search_input = page.get_by_placeholder("Search patients by name...")
            await type_into(state, search_input, state.patient_name)
            await page.get_by_role("button", name="Search", exact=True).click()
            await page.get_by_text("No patients found").wait_for(
                state="visible", timeout=10000
            )
            await step_pause(page, gap_seconds, "Hospital A patient hidden from search results")

            await page.goto(
                f"{config.FRONTEND_URL}/patients/{state.patient_id}",
                wait_until="domcontentloaded",
            )
            await page.get_by_role("heading", name="Unable to load patient record").wait_for(
                state="visible", timeout=10000
            )
            await step_pause(page, gap_seconds, "Direct patient URL blocked (404 / denied logged)")

            # ---------------------------------------------------------------
            # Step 3: Submit cross-hospital access request with proof PDF
            # ---------------------------------------------------------------
            print("[Step 3] Submitting cross-hospital access request with proof PDF...", flush=True)
            await page.get_by_role("link", name="Request access", exact=True).click()
            await page.get_by_role("heading", name="Request access", exact=True).wait_for(
                state="visible", timeout=10000
            )
            await step_pause(page, gap_seconds * 0.6, "Opened Request access page")

            await type_into(
                state, page.get_by_placeholder("e.g. Test Patient 01"), state.patient_name
            )
            await page.locator('input[type="date"]').fill(state.patient_dob)
            await type_into(
                state, page.get_by_placeholder("e.g. SYN-001"), state.patient_ext_id
            )
            await type_into(
                state,
                page.get_by_placeholder("State clinical reason for consult or referral"),
                "Cross-hospital cardiology & lab consult",
            )

            proof_pdf = config.SYNTHETIC_DIR / "lab_01.pdf"
            await page.locator('input[type="file"]').set_input_files(str(proof_pdf))
            await step_pause(page, gap_seconds, "Filled request form and attached proof PDF")

            submit_btn = page.get_by_role("button", name="Submit Access Request")
            await smooth_scroll_to(page, state, submit_btn, 700)
            await submit_btn.click()

            await page.locator(".bg-success-container").filter(
                has_text="Request submitted"
            ).wait_for(state="visible", timeout=20000)
            outgoing_heading = page.get_by_role("heading", name="Outgoing requests")
            await smooth_scroll_to(page, state, outgoing_heading, 750)
            await step_pause(page, gap_seconds, "Request submitted and queued as pending")

            # ---------------------------------------------------------------
            # Step 4: Patient reviews AI document check & decrypted proof PNG
            # ---------------------------------------------------------------
            print("[Step 4] Switching to Hospital A patient to inspect AI check & proof...", flush=True)
            await logout_to_home(page, state)
            await step_pause(page, gap_seconds * 0.6, "Signed out of Doctor B")

            await ensure_logged_in(
                page,
                state,
                "patient",
                username=state.patient_portal_user,
                password=state.patient_portal_pass,
            )
            await step_pause(page, gap_seconds * 0.7, "Logged in as Hospital A patient")

            await page.get_by_role("link", name="Access requests", exact=True).click()
            await page.get_by_role("heading", name="Access requests", exact=True).wait_for(
                state="visible", timeout=10000
            )

            pending_card = page.locator(
                "article", has=page.get_by_role("button", name="Approve")
            ).first
            await pending_card.wait_for(state="visible", timeout=10000)
            await smooth_scroll_to(page, state, pending_card, 800)

            advisory = pending_card.get_by_text("AI document check: advisory, not proof")
            await smooth_scroll_to(page, state, advisory, 750)
            await step_pause(page, gap_seconds, "Reviewing advisory AI document check")

            view_proof_btn = pending_card.get_by_role("button", name="View proof")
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
            await smooth_scroll_to(page, state, proof_img, 800)
            await step_pause(page, gap_seconds, "Decrypted proof rendered in-memory as PNG")

            # ---------------------------------------------------------------
            # Step 5: Patient approves access request
            # ---------------------------------------------------------------
            print("[Step 5] Approving access request as patient...", flush=True)
            approve_btn = pending_card.get_by_role("button", name="Approve")
            await smooth_scroll_to(page, state, approve_btn, 600)
            await approve_btn.click()
            await page.get_by_text("Request approved.").wait_for(
                state="visible", timeout=10000
            )
            await step_pause(page, gap_seconds, "Access request approved (24h read-only grant active)")

            # ---------------------------------------------------------------
            # Step 6: Hospital B Doctor opens the granted read-only record
            # ---------------------------------------------------------------
            print("[Step 6] Returning as Doctor B to open the approved read-only record...", flush=True)
            await logout_to_home(page, state)
            await step_pause(page, gap_seconds * 0.6, "Signed out of patient account")

            await ensure_logged_in(page, state, "doctor_b")
            await page.get_by_role("link", name="Request access", exact=True).click()
            await page.get_by_role("heading", name="Request access", exact=True).wait_for(
                state="visible", timeout=10000
            )
            await step_pause(page, gap_seconds * 0.7, "Approved request now shows Open Record button")

            open_link = page.locator("a", has_text="Open Record").first
            await open_link.wait_for(state="visible", timeout=10000)
            await smooth_scroll_to(page, state, open_link, 600)
            await open_link.click()

            await page.get_by_role("heading", name=state.patient_name).wait_for(
                state="visible", timeout=10000
            )
            await page.get_by_text("Cross-hospital read-only access").wait_for(
                state="visible", timeout=10000
            )
            await step_pause(page, gap_seconds, "Read-only cross-hospital record opened")

            first_card = page.locator('article[id^="item-"]').first
            if await first_card.count() > 0:
                await smooth_scroll_to(page, state, first_card, 750)
                await step_pause(page, gap_seconds, "Inspecting extracted timeline data")

            docs_tab = page.get_by_role("tab", name="Documents")
            await smooth_scroll_to(page, state, docs_tab, 600)
            await docs_tab.click()
            doc_rows = page.locator("tbody tr")
            await doc_rows.first.wait_for(state="visible", timeout=10000)
            await smooth_scroll_to(page, state, doc_rows.first, 750)
            if await page.get_by_role("heading", name="Upload medical document").count() != 0:
                raise AssertionError("Upload box should remain hidden on read-only grant.")
            await step_pause(page, gap_seconds, "Documents visible; upload disabled on read-only grant")

            # ---------------------------------------------------------------
            # Step 7 (optional): Admin verifies audit log rows
            # ---------------------------------------------------------------
            if show_audit:
                print("[Step 7] Checking append-only Audit Log as admin...", flush=True)
                await logout_to_home(page, state)
                await ensure_logged_in(page, state, "admin")
                await page.get_by_role("link", name="Audit log", exact=True).click()
                await page.get_by_role("heading", name="Audit Log", exact=True).wait_for(
                    state="visible", timeout=10000
                )
                await page.locator("tbody tr").first.wait_for(state="visible", timeout=10000)
                await step_pause(
                    page,
                    gap_seconds,
                    "Audit log shows denied, access_request, and cross-hospital read events",
                )

            print("[Done] Cross-hospital access request demo completed successfully.", flush=True)
        finally:
            await context.close()
            await browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run standalone Playwright demo for cross-hospital doctor access requests."
    )
    parser.add_argument(
        "--gap",
        type=float,
        default=3.0,
        help="Seconds to pause between steps (default: 3.0).",
    )
    parser.add_argument(
        "--fullscreen",
        action="store_true",
        help="Launch browser in borderless fullscreen.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run Chromium headless.",
    )
    parser.add_argument(
        "--no-audit",
        action="store_true",
        help="Skip the final admin Audit Log verification step.",
    )
    args = parser.parse_args()
    asyncio.run(
        run_cross_hospital_demo(
            gap_seconds=args.gap,
            fullscreen=args.fullscreen,
            headless=args.headless,
            show_audit=not args.no_audit,
        )
    )


if __name__ == "__main__":
    main()
