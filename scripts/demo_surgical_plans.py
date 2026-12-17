"""Demo data for the surgical plan feature: generates synthetic scans and creates plans via the API.

Needs the backend running (uvicorn backend.main:app --port 8000) and the seeded demo users.

    python scripts/demo_surgical_plans.py                 # create 3 plans for Test Patient 01
    python scripts/demo_surgical_plans.py --save-only     # just write the PNGs to scripts/demo_scans/

Scans are SYNTHETIC drawings (stamped as such), not real medical images.
Re-running is safe: plans whose procedure name already exists are skipped.
"""

import argparse
from pathlib import Path
import sys

import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 800, 600
OUT = Path(__file__).parent / "demo_scans"


def _finish(layer: Image.Image, blur: float, noise: float, caption: str) -> Image.Image:
    img = layer.filter(ImageFilter.GaussianBlur(blur))
    arr = np.asarray(img, dtype=np.float32)
    rng = np.random.default_rng(7)
    arr = np.clip(arr + rng.normal(0, noise, arr.shape), 0, 255).astype(np.uint8)
    out = Image.fromarray(arr).convert("RGB")
    ImageDraw.Draw(out).text((12, H - 22), f"SYNTHETIC DEMO IMAGE - {caption} - NOT A REAL SCAN", fill=(200, 200, 200), font=ImageFont.load_default())
    return out


def abdominal_ct() -> Image.Image:
    im = Image.new("L", (W, H), 8)
    d = ImageDraw.Draw(im)
    d.ellipse((110, 70, 690, 540), fill=70)  # body wall
    d.ellipse((135, 95, 665, 515), fill=55)  # abdominal cavity
    d.ellipse((350, 400, 450, 500), fill=215)  # spine
    d.ellipse((375, 425, 425, 475), fill=20)  # canal
    d.ellipse((300, 180, 500, 330), fill=85)  # bowel / liver mass
    for cx in (235, 565):  # kidneys
        d.ellipse((cx - 65, 290, cx + 65, 430), fill=135)
        d.ellipse((cx - 22 + (14 if cx < 400 else -14), 330, cx + 6 + (14 if cx < 400 else -14), 392), fill=60)  # renal pelvis
    d.ellipse((248, 350, 278, 378), fill=250)  # stone in left kidney
    return _finish(im, 3.0, 5.0, "ABDOMINAL CT")


def knee_xray() -> Image.Image:
    im = Image.new("L", (W, H), 12)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((300, 0, 500, 270), 50, fill=170)  # femur
    d.ellipse((280, 220, 520, 320), fill=185)  # femoral condyles
    d.rounded_rectangle((290, 340, 510, 380), 18, fill=190)  # tibial plateau
    d.rounded_rectangle((330, 370, 470, 600), 30, fill=165)  # tibia shaft
    d.ellipse((235, 230, 300, 330), fill=150)  # patella
    d.line((330, 345, 440, 395), fill=25, width=4)  # fracture line
    return _finish(im, 2.2, 6.0, "KNEE X-RAY")


def chest_xray() -> Image.Image:
    im = Image.new("L", (W, H), 90)
    d = ImageDraw.Draw(im)
    d.ellipse((120, 60, 380, 500), fill=30)  # right lung (image left)
    d.ellipse((420, 60, 680, 500), fill=30)  # left lung
    d.ellipse((330, 260, 520, 470), fill=135)  # heart shadow
    d.rectangle((385, 40, 415, 560), fill=150)  # spine / mediastinum
    for i in range(7):  # ribs
        y = 90 + i * 55
        d.arc((90, y, 400, y + 110), 200, 340, fill=125, width=5)
        d.arc((400, y, 710, y + 110), 200, 340, fill=125, width=5)
    d.ellipse((205, 170, 245, 210), fill=170)  # nodule in right upper lobe
    return _finish(im, 2.5, 6.0, "CHEST X-RAY")


def a(i: str, t: str, x1: float, y1: float, x2: float, y2: float, label: str) -> dict:
    return {"id": i, "type": t, "x1": x1 / W, "y1": y1 / H, "x2": x2 / W, "y2": y2 / H, "label": label}


PLANS = [
    {
        "name": "Laparoscopic pyelolithotomy",
        "scan": ("abdominal_ct.png", abdominal_ct),
        "publish": True,
        "description": (
            "A 12 mm stone sits in the pelvis of your left kidney and is blocking urine flow.\n\n"
            "Under general anaesthesia, I will make three small cuts in your abdomen and pass a camera and thin instruments through them. "
            "I will open the kidney pelvis, take the stone out, and close it with dissolvable stitches. "
            "A thin tube (stent) stays in for about two weeks so the kidney can drain while it heals.\n\n"
            "Surgery takes around 90 minutes. Expect about two nights in hospital."
        ),
        "annotations": [
            a("11111111-0000-4000-8000-000000000001", "ellipse", 242, 342, 284, 386, "Kidney stone, 12 mm"),
            a("11111111-0000-4000-8000-000000000002", "rect", 170, 285, 300, 435, "Left kidney: area we will open"),
            a("11111111-0000-4000-8000-000000000003", "arrow", 330, 250, 255, 335, "Instruments enter here via small cuts"),
        ],
    },
    {
        "name": "Tibial plateau fracture fixation",
        "scan": ("knee_xray.png", knee_xray),
        "publish": True,
        "description": (
            "The top of your shin bone (tibial plateau) has a crack that runs into the knee joint.\n\n"
            "I will make a cut on the outer side of the knee, line the bone back up, and hold it with a small metal plate and screws. "
            "The plate usually stays in permanently.\n\n"
            "You will use crutches without putting weight on the leg for about six weeks, with physiotherapy starting in the first week."
        ),
        "annotations": [
            a("22222222-0000-4000-8000-000000000001", "arrow", 250, 440, 340, 362, "Fracture line"),
            a("22222222-0000-4000-8000-000000000002", "rect", 285, 335, 515, 395, "Plate and screws go along this area"),
        ],
    },
    {
        "name": "VATS wedge resection (right lung)",
        "scan": ("chest_xray.png", chest_xray),
        "publish": False,  # draft: shows the publish step in the demo
        "description": (
            "A small 1 cm nodule in the upper part of your right lung needs to be removed and examined.\n\n"
            "Through three small cuts between the ribs, I will use a camera to find the nodule and remove it with a small wedge of surrounding lung. "
            "The sample goes to the laboratory.\n\n"
            "A drain tube stays in your chest for one to two days."
        ),
        "annotations": [
            a("33333333-0000-4000-8000-000000000001", "ellipse", 195, 160, 255, 220, "Nodule, about 1 cm"),
            a("33333333-0000-4000-8000-000000000002", "arrow", 110, 330, 190, 235, "Main camera port"),
        ],
    },
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--patient", default="Test Patient 01", help="patient full name (searched in the doctor's hospital)")
    ap.add_argument("--user", default="dr_rao", help="seeded demo doctor (see README)")
    ap.add_argument("--password", default="doctor123")
    ap.add_argument("--save-only", action="store_true", help="only write the PNGs, no API calls")
    args = ap.parse_args()

    OUT.mkdir(exist_ok=True)
    files = {}
    for plan in PLANS:
        fname, make = plan["scan"]
        make().save(OUT / fname)
        files[plan["name"]] = OUT / fname
    print(f"Scans written to {OUT}")
    if args.save_only:
        return 0

    try:
        r = requests.post(f"{args.base}/auth/login", json={"username": args.user, "password": args.password}, timeout=15)
        r.raise_for_status()
    except requests.RequestException as exc:
        print(f"Login failed ({type(exc).__name__}). Is the backend running on {args.base} and the DB seeded?")
        return 1
    hdr = {"Authorization": f"Bearer {r.json()['access_token']}"}

    pts = requests.get(f"{args.base}/patients", params={"q": args.patient}, headers=hdr, timeout=15).json()["items"]
    match = [p for p in pts if p["full_name"] == args.patient]
    if not match:
        print(f"Patient '{args.patient}' not found in this doctor's hospital.")
        return 1
    pid = match[0]["patient_id"]

    existing = {p["procedure_name"] for p in requests.get(f"{args.base}/patients/{pid}/plans", headers=hdr, timeout=15).json()["items"]}
    for plan in PLANS:
        if plan["name"] in existing:
            print(f"skip   {plan['name']} (already exists)")
            continue
        with open(files[plan["name"]], "rb") as fh:
            resp = requests.post(
                f"{args.base}/patients/{pid}/plans",
                headers=hdr,
                data={
                    "procedure_name": plan["name"],
                    "description": plan["description"],
                    "annotations": __import__("json").dumps(plan["annotations"]),
                    "publish": "true" if plan["publish"] else "false",
                },
                files={"file": (files[plan["name"]].name, fh, "image/png")},
                timeout=30,
            )
        status = "published" if plan["publish"] else "draft"
        print(f"{'ok    ' if resp.status_code == 201 else 'FAIL  '} {plan['name']} [{status}]" + ("" if resp.status_code == 201 else f" -> {resp.status_code} {resp.text[:150]}"))

    print(f"\nDone. Log in as {args.user} (doctor) or patient_01 / patient123 (patient) and open Surgical plans.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
