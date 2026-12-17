"""Interactive demo launcher.

    python -m demo.menu            (from the repository root; any Python works, it only uses the stdlib)

Press 1-3 to start a demo, C to stop the running demo (no Enter, no Ctrl+C), Q to quit.
Each demo runs in its own process, so stopping it also closes its browser window.
Backend (:8000) and frontend (:5173) must already be running.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

try:
    import msvcrt  # Windows: single-key input without Enter
except ImportError:  # pragma: no cover - other platforms fall back to line input
    msvcrt = None

REPO_ROOT = Path(__file__).resolve().parent.parent
VENV_PYTHON = REPO_ROOT / "demo" / "venv" / "Scripts" / "python.exe"
PYTHON = str(VENV_PYTHON) if VENV_PYTHON.is_file() else sys.executable  # the venv has Playwright

DEMOS = {
    "1": ("Lab results: blood-sugar test, doctor to patient, AI Q&A", "demo.lab_results_demo"),
    "2": ("Surgical plan: annotated scan, doctor to patient, AI chat", "demo.surgical_plan_demo"),
    "3": ("Cross-hospital access: request, patient approval, audit log", "demo.cross_hospital_demo"),
}


def _up(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=3):
            return True
    except Exception:
        return False


def _read_key(timeout: float | None = None) -> str | None:
    """Return one lowercase key, or None if `timeout` seconds pass first (timeout=None waits forever)."""
    if msvcrt is None:
        return (input("> ").strip().lower()[:1] or None) if timeout is None else None
    deadline = None if timeout is None else time.monotonic() + timeout
    while deadline is None or time.monotonic() < deadline:
        if msvcrt.kbhit():
            return msvcrt.getwch().lower()
        time.sleep(0.05)
    return None


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill the demo and its children (Playwright driver, Chromium)."""
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.kill()
    proc.wait()


def run_demo(module: str, extra_args: list[str]) -> str:
    """Run one demo until it finishes or the user presses C. Returns 'finished' or 'stopped'."""
    proc = subprocess.Popen([PYTHON, "-m", module, *extra_args], cwd=REPO_ROOT)
    try:
        while proc.poll() is None:
            if _read_key(timeout=0.2) == "c":
                print("\n[menu] C pressed: stopping demo...", flush=True)
                _kill_tree(proc)
                return "stopped"
    except KeyboardInterrupt:
        _kill_tree(proc)
        return "stopped"
    return "finished"


def main() -> None:
    ap = argparse.ArgumentParser(description="Interactive demo launcher.")
    ap.add_argument("--gap", default="3", help="Seconds to pause between demo steps (default 3).")
    ap.add_argument("--fullscreen", action="store_true", help="Launch demo browsers fullscreen.")
    args = ap.parse_args()
    extra = ["--gap", args.gap] + (["--fullscreen"] if args.fullscreen else [])

    while True:
        print("\n=== ClarityChart demos ===")
        for key, (title, _) in DEMOS.items():
            print(f"  [{key}] {title}")
        print("  [Q] Quit")
        print("While a demo runs, press C to stop it.")
        if not _up("http://localhost:8000/health") or not _up("http://localhost:5173"):
            print("  !! Backend (:8000) or frontend (:5173) is not reachable: start them first.")
        print("Choose: ", end="", flush=True)
        key = _read_key()
        print(key or "", flush=True)
        if key in ("q", None):
            return
        if key not in DEMOS:
            print("Unknown choice.")
            continue
        title, module = DEMOS[key]
        print(f"\n--- Running: {title} (press C to stop) ---", flush=True)
        outcome = run_demo(module, extra)
        print(f"\n--- Demo {outcome}. Back to the menu. ---", flush=True)


if __name__ == "__main__":
    main()
