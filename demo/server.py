"""FastAPI control server running in the same process as Playwright."""

from __future__ import annotations

import argparse
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
import hmac
from pathlib import Path
import time
import traceback
from typing import Awaitable, Callable

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright
import uvicorn

from demo import config
from demo.scenes import (
    CLICK_OVERLAY_SCRIPT,
    SCENE_RUNNERS,
    SCENES_META,
    DemoState,
    detect_capabilities,
    ensure_demo_patient,
    ensure_logged_in,
    goto_target,
    logout_to_home,
    pause_gate,
    read_pause,
    run_action,
)
from demo.ui import render_control_page


class DemoController:
    """Owns the live Playwright browser, background scene task, and control state."""

    def __init__(self, record_video: bool = False, fullscreen: bool = False) -> None:
        self.record_video = record_video or config.DEMO_RECORD_VIDEO
        self.fullscreen = fullscreen
        self.state = DemoState()
        self.playwright: Playwright | None = None
        self.browser: Browser | None = None
        self.context: BrowserContext | None = None
        self.page: Page | None = None
        self.current_task: asyncio.Task[None] | None = None
        self.last_screenshot: bytes | None = None
        self._screenshot_lock = asyncio.Lock()

    async def start(self) -> None:
        """Start Playwright Chromium and initialize capabilities."""
        self.state.capabilities = detect_capabilities()
        config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        launch_arg = "--start-fullscreen" if self.fullscreen else "--start-maximized"
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=False,
            slow_mo=config.SLOW_MO_MS,
            args=[launch_arg],
        )

        context_kwargs: dict = {
            "no_viewport": True,
        }
        if self.record_video:
            context_kwargs["record_video_dir"] = str(config.OUTPUT_DIR)
            context_kwargs["record_video_size"] = config.VIEWPORT

        self.context = await self.browser.new_context(**context_kwargs)
        await self.context.add_init_script(CLICK_OVERLAY_SCRIPT)
        self.page = await self.context.new_page()

        try:
            await self.page.goto(f"{config.FRONTEND_URL}/login", wait_until="domcontentloaded")
        except Exception as exc:
            self.state.last_error = f"Frontend not reachable at {config.FRONTEND_URL}: {exc}"
            print(f"[Demo] Warning: {self.state.last_error}")

    async def stop(self) -> None:
        """Cancel any active scene task and close browser/recording cleanly."""
        if self.current_task and not self.current_task.done():
            self.current_task.cancel()
            try:
                await self.current_task
            except BaseException:
                pass

        video_obj = self.page.video if self.page else None
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

        if video_obj and self.record_video:
            try:
                raw_path = Path(await video_obj.path())
                if raw_path.is_file():
                    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
                    dest = config.OUTPUT_DIR / f"demo_{stamp}.webm"
                    raw_path.rename(dest)
                    print(f"[Demo] Saved video recording: {dest}")
            except Exception as exc:
                print(f"[Demo] Video rename failed: {exc}")

    async def capture_screenshot(self) -> bytes:
        """Capture a live PNG screenshot of the browser viewport."""
        if not self.page:
            raise HTTPException(status_code=503, detail="Browser page not ready.")
        async with self._screenshot_lock:
            try:
                png = await self.page.screenshot(type="png", timeout=3000)
                self.last_screenshot = png
                return png
            except Exception:
                if self.last_screenshot is not None:
                    return self.last_screenshot
                raise HTTPException(status_code=503, detail="Screenshot temporarily unavailable.")

    def status_payload(self) -> dict:
        """Serialize current scene, state, and metadata for /status."""
        meta = next(
            (m for m in SCENES_META if m["num"] == self.state.current_scene),
            SCENES_META[0],
        )
        scenes_with_avail = []
        for s in SCENES_META:
            avail = True if s["num"] != 8 else bool(self.state.capabilities.get("access_requests"))
            scenes_with_avail.append({**s, "available": avail})
        return {
            "current_scene": self.state.current_scene,
            "current_scene_name": meta["name"],
            "total_scenes": len(SCENES_META),
            "scenes": scenes_with_avail,
            "running": self.state.running,
            "running_label": self.state.running_label,
            "paused": self.state.paused,
            "run_all_active": self.state.run_all_active,
            "patient_id": self.state.patient_id,
            "patient_name": self.state.patient_name,
            "patient_portal_user": self.state.patient_portal_user,
            "last_result": self.state.last_result,
            "last_error": self.state.last_error,
            "capabilities": self.state.capabilities,
            "record_video": self.record_video,
        }

    def start_background(
        self,
        label: str,
        coro_factory: Callable[[], Awaitable[str]],
    ) -> JSONResponse:
        """Schedule a single browser task; ignore extra clicks while one is running."""
        if self.state.running and self.current_task and not self.current_task.done():
            msg = f"Ignored click: '{self.state.running_label}' is currently running. Wait or tap Stop."
            return JSONResponse(
                status_code=409,
                content={"ok": False, "ignored": True, "message": msg},
            )

        self.state.running = True
        self.state.paused = False
        self.state.unpaused_event.set()
        self.state.running_label = label
        self.state.last_error = None

        async def _runner() -> None:
            t0 = time.monotonic()
            try:
                result_msg = await coro_factory()
                elapsed = time.monotonic() - t0
                self.state.last_result = f"{result_msg} ({elapsed:.1f}s)"
                print(f"[Demo] OK: {self.state.last_result}")
            except asyncio.CancelledError:
                self.state.last_result = f"Stopped: {label}"
                print(f"[Demo] Stopped: {label}")
            except Exception as exc:
                import traceback
                traceback.print_exc()
                self.state.last_error = f"{label} failed: {exc}"
                print(f"[Demo] ERROR: {self.state.last_error}")
            finally:
                self.state.running = False
                self.state.running_label = ""
                self.state.run_all_active = False
                self.state.paused = False
                self.state.unpaused_event.set()

        self.current_task = asyncio.create_task(_runner())
        return JSONResponse(
            status_code=202,
            content={"ok": True, "ignored": False, "message": f"Started: {label}"},
        )


def _extract_token(request: Request) -> str:
    """Extract token from query param, headers, or session cookie."""
    q_tok = request.query_params.get("token")
    if q_tok:
        return q_tok.strip()
    hdr_tok = request.headers.get("X-Demo-Token")
    if hdr_tok:
        return hdr_tok.strip()
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    cookie_tok = request.cookies.get("demo_token")
    if cookie_tok:
        return cookie_tok.strip()
    return ""


def create_app(record_video: bool = False, fullscreen: bool = False) -> FastAPI:
    """Build the FastAPI control app bound to a single DemoController."""
    if not config.DEMO_TOKEN:
        raise RuntimeError(
            "DEMO_TOKEN env var is not set. Export DEMO_TOKEN (or add it to .env) before starting the demo server."
        )

    controller = DemoController(record_video=record_video, fullscreen=fullscreen)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await controller.start()
        try:
            yield
        finally:
            await controller.stop()

    app = FastAPI(title="ClarityChart Demo Control Server", lifespan=lifespan)

    @app.middleware("http")
    async def require_demo_token(request: Request, call_next):
        supplied = _extract_token(request)
        if not supplied or not hmac.compare_digest(supplied, config.DEMO_TOKEN):
            return JSONResponse(
                status_code=401,
                content={"detail": "Unauthorized: missing or invalid DEMO_TOKEN."},
            )

        response = await call_next(request)
        if request.query_params.get("token"):
            response.set_cookie(
                key="demo_token",
                value=config.DEMO_TOKEN,
                httponly=True,
                samesite="lax",
                path="/",
            )
        return response

    @app.get("/", response_class=HTMLResponse)
    async def index() -> HTMLResponse:
        scenes_with_avail = []
        for s in SCENES_META:
            avail = True if s["num"] != 8 else bool(controller.state.capabilities.get("access_requests"))
            scenes_with_avail.append({**s, "available": avail})
        html_body = render_control_page(scenes_with_avail, controller.state.capabilities)
        return HTMLResponse(content=html_body)

    @app.get("/status")
    async def get_status() -> dict:
        return controller.status_payload()

    @app.get("/screenshot")
    async def get_screenshot() -> Response:
        png = await controller.capture_screenshot()
        return Response(
            content=png,
            media_type="image/png",
            headers={"Cache-Control": "no-store"},
        )

    def _run_single_scene(scene_num: int) -> JSONResponse:
        if scene_num not in SCENE_RUNNERS:
            raise HTTPException(status_code=404, detail=f"Unknown scene: {scene_num}")
        meta = next(m for m in SCENES_META if m["num"] == scene_num)
        label = f"Scene {scene_num}: {meta['name']}"

        async def _job() -> str:
            assert controller.page is not None
            controller.state.current_scene = scene_num
            res = await SCENE_RUNNERS[scene_num](controller.page, controller.state)
            controller.state.current_scene_completed = True
            return res

        return controller.start_background(label, _job)

    @app.post("/scenes/{scene_num}")
    async def post_scene(scene_num: int) -> JSONResponse:
        return _run_single_scene(scene_num)

    @app.post("/control/prev")
    async def control_prev() -> JSONResponse:
        target = max(1, controller.state.current_scene - 1)
        return _run_single_scene(target)

    @app.post("/control/next")
    async def control_next() -> JSONResponse:
        if not controller.state.current_scene_completed and controller.state.current_scene == 1:
            # Allow advancing to scene 2 once started, or start scene 1 if untouched?
            # Start scene 1 on first Next so audience starts from beginning seamlessly,
            # or if scene 1 already ran, advance to 2. Wait: standard Next moves current -> current + 1
            # if current already ran; let's check both clearly:
            target = 1 if not controller.state.patient_id else min(len(SCENES_META), controller.state.current_scene + 1)
        else:
            target = min(len(SCENES_META), controller.state.current_scene + 1)
        return _run_single_scene(target)

    @app.post("/control/replay")
    async def control_replay() -> JSONResponse:
        return _run_single_scene(controller.state.current_scene)

    @app.post("/control/home")
    async def control_home() -> JSONResponse:
        async def _job() -> str:
            assert controller.page is not None
            await logout_to_home(controller.page, controller.state)
            return "Signed out and returned to /login."

        return controller.start_background("Home (sign out to login)", _job)

    @app.post("/control/reset")
    async def control_reset() -> JSONResponse:
        async def _job() -> str:
            assert controller.page is not None
            controller.state.reset_for_new_patient()
            await ensure_demo_patient(controller.page, controller.state)
            return f"Reset to Scene 1 with fresh patient: {controller.state.patient_name}."

        return controller.start_background("Reset demo session", _job)

    @app.post("/control/pause")
    async def control_pause() -> JSONResponse:
        if not controller.state.running:
            return JSONResponse(
                content={"ok": True, "paused": False, "message": "Nothing is currently running."}
            )
        if controller.state.paused:
            controller.state.paused = False
            controller.state.unpaused_event.set()
            return JSONResponse(
                content={"ok": True, "paused": False, "message": "Resumed current scene."}
            )
        controller.state.paused = True
        controller.state.unpaused_event.clear()
        return JSONResponse(
            content={"ok": True, "paused": True, "message": "Paused current scene."}
        )

    @app.post("/control/stop")
    async def control_stop() -> JSONResponse:
        if controller.current_task and not controller.current_task.done():
            controller.state.paused = False
            controller.state.unpaused_event.set()
            controller.current_task.cancel()
            return JSONResponse(content={"ok": True, "message": "Stop signal sent."})
        return JSONResponse(content={"ok": True, "message": "Demo is already idle."})

    @app.post("/control/run-all")
    async def control_run_all() -> JSONResponse:
        async def _job() -> str:
            assert controller.page is not None
            controller.state.run_all_active = True
            start_idx = (
                controller.state.current_scene + 1
                if controller.state.current_scene_completed
                and controller.state.current_scene < len(SCENES_META)
                else controller.state.current_scene
            )
            if controller.state.current_scene >= len(SCENES_META) and controller.state.current_scene_completed:
                start_idx = 1

            ran: list[int] = []
            skipped: list[int] = []
            for num in range(start_idx, len(SCENES_META) + 1):
                await pause_gate(controller.state)
                meta = next(m for m in SCENES_META if m["num"] == num)
                controller.state.current_scene = num
                controller.state.running_label = f"Run all → Scene {num}: {meta['name']}"
                msg = await SCENE_RUNNERS[num](controller.page, controller.state)
                controller.state.current_scene_completed = True
                if "skipped" in msg.lower():
                    skipped.append(num)
                else:
                    ran.append(num)
                await read_pause(controller.page, controller.state, 700)

            return f"Run all finished. Executed: {ran}; Skipped: {skipped}."

        return controller.start_background("Run all scenes", _job)

    @app.post("/login/{role}")
    async def post_login(role: str) -> JSONResponse:
        if role == "hospital-b":
            if not controller.state.capabilities.get("second_hospital"):
                raise HTTPException(
                    status_code=404,
                    detail="Hospital B doctor login is not available (no second hospital in seed.py).",
                )
            target_key = "doctor_b"
        elif role in ("doctor", "admin", "patient", "doctor_b"):
            target_key = role
        else:
            raise HTTPException(status_code=404, detail=f"Unknown role: {role}")

        async def _job() -> str:
            assert controller.page is not None
            if target_key == "patient" and controller.state.patient_portal_user:
                await ensure_logged_in(
                    controller.page,
                    controller.state,
                    "patient",
                    username=controller.state.patient_portal_user,
                    password=controller.state.patient_portal_pass,
                )
                return f"Logged in as {controller.state.patient_portal_user} (patient)."
            await ensure_logged_in(controller.page, controller.state, target_key)
            cred = config.CREDENTIALS[target_key]
            return f"Logged in as {cred['username']} ({cred['role']})."

        return controller.start_background(f"Login as {role}", _job)

    @app.post("/goto/{target}")
    async def post_goto(target: str) -> JSONResponse:
        if target == "access-requests" and not controller.state.capabilities.get("access_requests"):
            raise HTTPException(
                status_code=404,
                detail="Access requests feature is not present in this build.",
            )
        valid = {
            "patient-list",
            "patient-page",
            "timeline",
            "lab-trends",
            "documents",
            "alerts",
            "review-queue",
            "audit-log",
            "users",
            "access-requests",
        }
        if target not in valid:
            raise HTTPException(status_code=404, detail=f"Unknown jump target: {target}")

        async def _job() -> str:
            assert controller.page is not None
            return await goto_target(controller.page, controller.state, target)

        return controller.start_background(f"Go to {target}", _job)

    @app.post("/action/{name}")
    async def post_action(name: str) -> JSONResponse:
        if name in ("send-access-request", "approve-access-request") and not controller.state.capabilities.get(
            "access_requests"
        ):
            raise HTTPException(
                status_code=404,
                detail="Access requests feature is not present in this build.",
            )
        valid = {
            "upload-clean-pdf",
            "upload-noisy-png",
            "edit-review-value",
            "confirm-item",
            "send-access-request",
            "approve-access-request",
        }
        if name not in valid:
            raise HTTPException(status_code=404, detail=f"Unknown action: {name}")

        async def _job() -> str:
            assert controller.page is not None
            return await run_action(controller.page, controller.state, name)

        return controller.start_background(f"Action: {name}", _job)

    return app


def main(argv: list[str] | None = None) -> None:
    """CLI entrypoint for launching Playwright + the phone control FastAPI server."""
    parser = argparse.ArgumentParser(description="ClarityChart Playwright Phone-Controlled Demo")
    parser.add_argument("--host", default=config.DEMO_HOST, help="Bind host (default 0.0.0.0)")
    parser.add_argument("--port", type=int, default=config.DEMO_PORT, help="Control server port (default 8765)")
    parser.add_argument(
        "--record",
        action="store_true",
        default=config.DEMO_RECORD_VIDEO,
        help="Record browser video to demo/output/",
    )
    parser.add_argument(
        "--fullscreen",
        action="store_true",
        default=False,
        help="Launch Chromium in borderless F11 fullscreen instead of maximized window",
    )
    args = parser.parse_args(argv)

    app = create_app(record_video=args.record, fullscreen=args.fullscreen)
    print(f"[Demo] Control UI: http://127.0.0.1:{args.port}/?token=<DEMO_TOKEN>")
    print(f"[Demo] Phone URL:  http://<laptop-ip>:{args.port}/?token=<DEMO_TOKEN>")
    uvicorn.run(app, host=args.host, port=args.port, loop="asyncio", log_level="warning")


if __name__ == "__main__":
    main()
