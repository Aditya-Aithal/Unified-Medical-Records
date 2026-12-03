"""Configuration and seeded credentials for the ClarityChart Playwright demo."""

from __future__ import annotations

import os
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parent
REPO_ROOT = DEMO_DIR.parent


def _load_dotenv_file(env_path: Path) -> dict[str, str]:
    """Parse key=value pairs from a .env file without external packages."""
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        values[key] = val
    return values


_DOTENV = _load_dotenv_file(REPO_ROOT / ".env")


def get_env(name: str, default: str = "") -> str:
    """Return environment variable value, falling back to repo .env and default."""
    if name in os.environ and os.environ[name].strip():
        return os.environ[name].strip()
    if name in _DOTENV and _DOTENV[name].strip():
        return _DOTENV[name].strip()
    return default


FRONTEND_URL = get_env("FRONTEND_URL", "http://localhost:5173").rstrip("/")
API_BASE_URL = get_env("API_BASE_URL", "http://localhost:8000").rstrip("/")

DEMO_HOST = get_env("DEMO_HOST", "0.0.0.0")
DEMO_PORT = int(get_env("DEMO_PORT", "8765"))
DEMO_TOKEN = get_env("DEMO_TOKEN", "")
DEMO_RECORD_VIDEO = get_env("DEMO_RECORD_VIDEO", "0").lower() in ("1", "true", "yes")

OUTPUT_DIR = DEMO_DIR / "output"
SYNTHETIC_DIR = REPO_ROOT / "data" / "synthetic"

VIEWPORT = {"width": 1440, "height": 900}
SLOW_MO_MS = 220
TYPE_DELAY_MS = 35
READ_PAUSE_MS = 850
MAX_PAUSE_MS = 1450

# Exact seeded accounts from backend/seed.py (Hospital A: Metro General Hospital, Hospital B: City Heart Institute).
CREDENTIALS: dict[str, dict[str, str]] = {
    "doctor": {
        "username": get_env("DEMO_DOCTOR_USER", "dr_rao"),
        "password": get_env("DEMO_DOCTOR_PASS", "doctor123"),
        "role": "doctor",
        "label": "Doctor A (dr_rao)",
    },
    "doctor_b": {
        "username": get_env("DEMO_DOCTOR_B_USER", "dr_sen"),
        "password": get_env("DEMO_DOCTOR_B_PASS", "doctor123"),
        "role": "doctor",
        "label": "Doctor B (dr_sen)",
    },
    "hospital_admin_a": {
        "username": get_env("DEMO_HADMIN_A_USER", "h_admin_a"),
        "password": get_env("DEMO_HADMIN_A_PASS", "hadmin123"),
        "role": "hospital_admin",
        "label": "Hospital Admin A (h_admin_a)",
    },
    "hospital_admin_b": {
        "username": get_env("DEMO_HADMIN_B_USER", "h_admin_b"),
        "password": get_env("DEMO_HADMIN_B_PASS", "hadmin123"),
        "role": "hospital_admin",
        "label": "Hospital Admin B (h_admin_b)",
    },
    "admin": {
        "username": get_env("DEMO_ADMIN_USER", "admin"),
        "password": get_env("DEMO_ADMIN_PASS", "admin123"),
        "role": "admin",
        "label": "Admin (admin)",
    },
    "patient": {
        "username": get_env("DEMO_PATIENT_USER", "patient_01"),
        "password": get_env("DEMO_PATIENT_PASS", "patient123"),
        "role": "patient",
        "label": "Patient (patient_01)",
    },
}

FIRST_NAMES = ("Ananya", "Meera", "Priya", "Kavita", "Neha", "Divya", "Sneha", "Pooja")
LAST_NAMES = ("Sharma", "Nair", "Kulkarni", "Verma", "Patel", "Iyer", "Menon", "Reddy")
MIDDLE_INITIALS = "ABCDEFGHJKLMNPRSTV"
