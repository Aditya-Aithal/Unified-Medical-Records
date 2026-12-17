"""Writes two synthetic blood-sugar lab reports used by demo/lab_results_demo.py.

Run once with the main Python (needs reportlab):  python scripts/make_sugar_pdfs.py
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eval.make_synthetic import render_lab_template_1  # noqa: E402

OUT = ROOT / "demo" / "assets"
PATIENT = ("Meera Iyer", "1981-05-23", "female")
REPORTS = {
    "sugar_test_sep.pdf": ("2026-09-14", "164", "212"),
    "sugar_test_dec.pdf": ("2026-12-10", "138", "198"),
}

for fname, (day, glucose, chol) in REPORTS.items():
    rows = [
        ["Fasting Glucose", glucose, "mg/dL", "70 - 99"],
        ["Total Cholesterol", chol, "mg/dL", "125 - 200"],
        ["Creatinine", "0.82", "mg/dL", "0.60 - 1.20"],
        ["Hemoglobin", "13.6", "g/dL", "12.0 - 15.5"],
        ["Potassium", "4.2", "mmol/L", "3.5 - 5.0"],
    ]
    render_lab_template_1(OUT / fname, PATIENT, day, rows)
    print("wrote", OUT / fname)
