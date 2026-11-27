import csv
from datetime import date, timedelta
import json
import os
from pathlib import Path
import random
import cv2
import numpy as np
import pymupdf
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from schemas import Diagnosis, DocType, ExtractionResult, LabResult, Medication

# Reproducibility
RANDOM_SEED = 42
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SYNTHETIC_DIR = DATA_DIR / "synthetic"
REFERENCE_DIR = DATA_DIR / "reference"

PATIENT_NAMES = [
    ("Alice Smith", "1984-06-12", "female"),
    ("Robert Johnson", "1972-03-24", "male"),
    ("Maria Garcia", "1990-11-05", "female"),
    ("David Kim", "1988-08-19", "male"),
    ("Emma Watson", "1995-04-15", "female"),
    ("James Miller", "1965-09-30", "male"),
    ("Patricia Brown", "1980-01-22", "female"),
    ("Michael Davis", "1978-07-14", "male"),
    ("Linda Wilson", "1983-12-03", "female"),
    ("William Martinez", "1992-05-28", "male"),
    ("Elizabeth Taylor", "1970-10-11", "female"),
    ("Richard Anderson", "1968-02-17", "male"),
    ("Jennifer Thomas", "1986-09-08", "female"),
    ("Charles Jackson", "1975-04-02", "male"),
    ("Susan White", "1989-08-25", "female"),
    ("Joseph Harris", "1962-11-19", "male"),
    ("Margaret Martin", "1977-03-07", "female"),
    ("Thomas Thompson", "1985-12-14", "male"),
    ("Dorothy Robinson", "1993-07-09", "female"),
    ("Christopher Clark", "1981-10-29", "male"),
]

# Fixed list of 12 tests with LOINC, spellings, units, reference intervals, typical values
TEST_SPECS = [
    {
        "canonical": "Hemoglobin",
        "loinc": "718-7",
        "spellings": ["Hemoglobin", "HGB", "Hb", "Haemoglobin"],
        "units": ["g/dL", "g/dl", "gm/dl"],
        "ref_low": 12.0,
        "ref_high": 15.5,
        "min_val": 10.5,
        "max_val": 17.0,
        "decimals": 1,
    },
    {
        "canonical": "Leukocytes",
        "loinc": "6690-2",
        "spellings": ["WBC", "White Blood Cell Count", "Leukocytes", "White Blood Cells"],
        "units": ["10*3/uL", "K/uL", "10^3/uL"],
        "ref_low": 4.5,
        "ref_high": 11.0,
        "min_val": 3.2,
        "max_val": 14.5,
        "decimals": 1,
    },
    {
        "canonical": "Platelets",
        "loinc": "777-3",
        "spellings": ["Platelets", "Platelet Count", "PLT"],
        "units": ["10*3/uL", "K/uL", "10^3/uL"],
        "ref_low": 150.0,
        "ref_high": 450.0,
        "min_val": 120.0,
        "max_val": 520.0,
        "decimals": 0,
    },
    {
        "canonical": "Glucose",
        "loinc": "2345-7",
        "spellings": ["Glucose", "Fasting Glucose", "Blood Sugar", "GLU"],
        "units": ["mg/dL", "mg/dl"],
        "ref_low": 70.0,
        "ref_high": 99.0,
        "min_val": 65.0,
        "max_val": 155.0,
        "decimals": 0,
    },
    {
        "canonical": "Creatinine",
        "loinc": "2160-0",
        "spellings": ["Creatinine", "Serum Creatinine", "CREAT"],
        "units": ["mg/dL", "mg/dl"],
        "ref_low": 0.6,
        "ref_high": 1.2,
        "min_val": 0.5,
        "max_val": 2.2,
        "decimals": 2,
    },
    {
        "canonical": "Cholesterol",
        "loinc": "2093-3",
        "spellings": ["Total Cholesterol", "Cholesterol", "CHOL"],
        "units": ["mg/dL", "mg/dl"],
        "ref_low": 125.0,
        "ref_high": 200.0,
        "min_val": 130.0,
        "max_val": 270.0,
        "decimals": 0,
    },
    {
        "canonical": "Alanine aminotransferase",
        "loinc": "1742-6",
        "spellings": ["ALT", "SGPT", "Alanine Aminotransferase"],
        "units": ["U/L", "u/l", "IU/L"],
        "ref_low": 7.0,
        "ref_high": 56.0,
        "min_val": 8.0,
        "max_val": 85.0,
        "decimals": 0,
    },
    {
        "canonical": "Aspartate aminotransferase",
        "loinc": "1920-8",
        "spellings": ["AST", "SGOT", "Aspartate Aminotransferase"],
        "units": ["U/L", "u/l", "IU/L"],
        "ref_low": 10.0,
        "ref_high": 40.0,
        "min_val": 12.0,
        "max_val": 65.0,
        "decimals": 0,
    },
    {
        "canonical": "Thyrotropin",
        "loinc": "3016-3",
        "spellings": ["TSH", "Thyrotropin", "Thyroid Stimulating Hormone"],
        "units": ["uIU/mL", "uIU/ml", "mIU/L"],
        "ref_low": 0.4,
        "ref_high": 4.0,
        "min_val": 0.2,
        "max_val": 6.8,
        "decimals": 2,
    },
    {
        "canonical": "Potassium",
        "loinc": "2823-3",
        "spellings": ["Potassium", "K", "Potassium (Serum)"],
        "units": ["mmol/L", "mEq/L"],
        "ref_low": 3.5,
        "ref_high": 5.0,
        "min_val": 3.1,
        "max_val": 5.8,
        "decimals": 1,
    },
    {
        "canonical": "Sodium",
        "loinc": "2951-2",
        "spellings": ["Sodium", "Na", "Sodium (Serum)"],
        "units": ["mmol/L", "mEq/L"],
        "ref_low": 135.0,
        "ref_high": 145.0,
        "min_val": 128.0,
        "max_val": 152.0,
        "decimals": 0,
    },
    {
        "canonical": "Calcium",
        "loinc": "17861-6",
        "spellings": ["Calcium", "Total Calcium", "Ca"],
        "units": ["mg/dL", "mg/dl"],
        "ref_low": 8.5,
        "ref_high": 10.5,
        "min_val": 7.9,
        "max_val": 11.6,
        "decimals": 1,
    },
]


def render_lab_template_1(pdf_path: Path, patient: tuple, doc_date: str, table_rows: list[list[str]]):
    """Template 1: Modern Hospital Lab - Navy primary color, clean top banner, zebra table."""
    doc = SimpleDocTemplate(str(pdf_path), pagesize=letter, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()

    elements = []
    title_style = ParagraphStyle("T1Title", parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#1A365D"), spaceAfter=4)
    sub_style = ParagraphStyle("T1Sub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#4A5568"))
    label_style = ParagraphStyle("T1Label", parent=styles["Normal"], fontSize=9, leading=12)

    elements.append(Paragraph("<b>METROPOLITAN CENTRAL HOSPITAL</b>", title_style))
    elements.append(Paragraph("Department of Pathology and Laboratory Medicine | 100 Medical Plaza, Metro City", sub_style))
    elements.append(Spacer(1, 10))
    elements.append(HRFlowable(width="100%", thickness=2, color=colors.HexColor("#1A365D"), spaceBefore=0, spaceAfter=12))

    patient_data = [
        [Paragraph(f"<b>Patient Name:</b> {patient[0]}", label_style), Paragraph(f"<b>Collection Date:</b> {doc_date}", label_style)],
        [Paragraph(f"<b>DOB:</b> {patient[1]}", label_style), Paragraph(f"<b>Report Status:</b> Final", label_style)],
        [Paragraph(f"<b>Sex:</b> {patient[2].capitalize()}", label_style), Paragraph(f"<b>Ordering Physician:</b> Dr. Robert Vance, MD", label_style)],
    ]
    p_table = Table(patient_data, colWidths=[270, 270])
    p_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
    ]))
    elements.append(p_table)
    elements.append(Spacer(1, 14))

    # Lab Table
    data = [["Test", "Result", "Unit", "Reference Range"]] + table_rows
    t = Table(data, colWidths=[200, 100, 100, 140])
    t_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1A365D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("ALIGN", (2, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
    ]
    for r in range(1, len(data)):
        if r % 2 == 0:
            t_style.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#F7FAFC")))
    t.setStyle(TableStyle(t_style))
    elements.append(t)

    elements.append(Spacer(1, 20))
    elements.append(Paragraph("<i>Electronically verified and signed by Metropolitan Central Lab Services.</i>", sub_style))

    doc.build(elements)


def render_lab_template_2(pdf_path: Path, patient: tuple, doc_date: str, table_rows: list[list[str]]):
    """Template 2: Diagnostic Care Center - Dark green header, boxed patient card, classic borders."""
    doc = SimpleDocTemplate(str(pdf_path), pagesize=letter, leftMargin=40, rightMargin=40, topMargin=40, bottomMargin=40)
    styles = getSampleStyleSheet()

    elements = []
    title_style = ParagraphStyle("T2Title", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#22543D"), spaceAfter=3)
    sub_style = ParagraphStyle("T2Sub", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#718096"))
    body_style = ParagraphStyle("T2Body", parent=styles["Normal"], fontSize=9, leading=13)

    elements.append(Paragraph("<b>ST. JUDE DIAGNOSTIC CLINICAL LABS</b>", title_style))
    elements.append(Paragraph("Clinical Biochemistry & Hematology Division | ISO 15189 Certified", sub_style))
    elements.append(Spacer(1, 8))

    box_data = [
        [Paragraph(f"<b>PATIENT:</b> {patient[0].upper()}", body_style), Paragraph(f"<b>SPECIMEN DATE:</b> {doc_date}", body_style)],
        [Paragraph(f"<b>DOB / SEX:</b> {patient[1]} / {patient[2].upper()}", body_style), Paragraph(f"<b>LAB REF NO:</b> SJ-{random.randint(100000, 999999)}", body_style)],
    ]
    box_table = Table(box_data, colWidths=[265, 265])
    box_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#22543D")),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F0FFF4")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements.append(box_table)
    elements.append(Spacer(1, 14))

    data = [["Test", "Result", "Unit", "Reference Range"]] + table_rows
    t = Table(data, colWidths=[190, 100, 110, 130])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("LINEBELOW", (0, 0), (-1, 0), 1.5, colors.HexColor("#22543D")),
        ("LINEBELOW", (0, 1), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("ALIGN", (2, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(t)

    elements.append(Spacer(1, 24))
    elements.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#A0AEC0"), spaceBefore=0, spaceAfter=8))
    elements.append(Paragraph("<b>Note:</b> Results relate only to the items tested. Direct clinical correlation recommended.", sub_style))

    doc.build(elements)


def render_lab_template_3(pdf_path: Path, patient: tuple, doc_date: str, table_rows: list[list[str]]):
    """Template 3: Apex Pathology Labs - Slate gray minimal layout with full boxed grid."""
    doc = SimpleDocTemplate(str(pdf_path), pagesize=letter, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()

    elements = []
    title_style = ParagraphStyle("T3Title", parent=styles["Heading2"], fontSize=15, textColor=colors.HexColor("#2D3748"), spaceAfter=2)
    meta_style = ParagraphStyle("T3Meta", parent=styles["Normal"], fontSize=9, leading=12)
    footer_style = ParagraphStyle("T3Foot", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#718096"))

    elements.append(Paragraph("<b>APEX CLINICAL PATHOLOGY LABORATORIES</b>", title_style))
    elements.append(Paragraph("Comprehensive Outpatient Diagnostic Services", footer_style))
    elements.append(Spacer(1, 8))

    meta_data = [
        [Paragraph(f"Patient: {patient[0]}", meta_style), Paragraph(f"Date Collected: {doc_date}", meta_style)],
        [Paragraph(f"Birth Date: {patient[1]} ({patient[2]})", meta_style), Paragraph(f"Accession: APX-{random.randint(10000, 99999)}", meta_style)],
    ]
    m_table = Table(meta_data, colWidths=[270, 270])
    m_table.setStyle(TableStyle([
        ("LINEBELOW", (0, -1), (-1, -1), 1, colors.HexColor("#4A5568")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
    ]))
    elements.append(m_table)
    elements.append(Spacer(1, 12))

    data = [["Test", "Result", "Unit", "Reference Range"]] + table_rows
    t = Table(data, colWidths=[180, 110, 110, 140])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4A5568")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("ALIGN", (2, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(t)

    elements.append(Spacer(1, 16))
    elements.append(Paragraph("Confidential Medical Test Document - End of Report", footer_style))

    doc.build(elements)


def generate_synthetic_labs():
    """Generate 20 synthetic lab report PDFs and matching ExtractionResult JSON files."""
    base_date = date(2026, 1, 10)

    for i in range(20):
        doc_id = f"lab_{i+1:02d}"
        pdf_path = SYNTHETIC_DIR / f"{doc_id}.pdf"
        json_path = SYNTHETIC_DIR / f"{doc_id}.json"

        patient = PATIENT_NAMES[i % len(PATIENT_NAMES)]
        doc_date = (base_date + timedelta(days=i * 2)).isoformat()
        template_idx = i % 3

        # Select 8 to 12 tests
        num_tests = random.randint(8, 12)
        chosen_specs = random.sample(TEST_SPECS, num_tests)

        labs_results: list[LabResult] = []
        table_rows: list[list[str]] = []
        raw_text_lines = [
            f"LABORATORY REPORT - {doc_id.upper()}",
            f"Patient: {patient[0]} | DOB: {patient[1]} | Sex: {patient[2]}",
            f"Collection Date: {doc_date}",
            "Test Name | Result | Unit | Reference Range",
            "-----------------------------------------------",
        ]

        for spec in chosen_specs:
            spelling = random.choice(spec["spellings"])
            unit = random.choice(spec["units"])
            decimals = spec["decimals"]

            # Decide normal vs out-of-range
            is_abnormal = random.random() < 0.35
            if is_abnormal:
                if random.choice([True, False]):
                    val = round(random.uniform(spec["min_val"], spec["ref_low"] - 0.1), decimals)
                else:
                    val = round(random.uniform(spec["ref_high"] + 0.1, spec["max_val"]), decimals)
            else:
                val = round(random.uniform(spec["ref_low"], spec["ref_high"]), decimals)

            if decimals == 0:
                val_float = float(int(val))
                val_str = str(int(val))
                ref_low_str = str(int(spec["ref_low"]))
                ref_high_str = str(int(spec["ref_high"]))
            else:
                val_float = float(val)
                val_str = f"{val:.{decimals}f}"
                ref_low_str = f"{spec['ref_low']:.{decimals}f}"
                ref_high_str = f"{spec['ref_high']:.{decimals}f}"

            ref_range_str = f"{ref_low_str} - {ref_high_str}"
            table_rows.append([spelling, val_str, unit, ref_range_str])
            raw_text_lines.append(f"{spelling} : {val_str} {unit} (Ref: {ref_range_str})")

            labs_results.append(
                LabResult(
                    test_name=spelling,
                    loinc_code=spec["loinc"],
                    value=val_float,
                    unit=unit,
                    ref_low=spec["ref_low"],
                    ref_high=spec["ref_high"],
                    collected_on=date.fromisoformat(doc_date),
                    confidence=1.0,
                    source_page=1,
                    bbox=None,
                )
            )

        # Render PDF according to selected template
        if template_idx == 0:
            render_lab_template_1(pdf_path, patient, doc_date, table_rows)
        elif template_idx == 1:
            render_lab_template_2(pdf_path, patient, doc_date, table_rows)
        else:
            render_lab_template_3(pdf_path, patient, doc_date, table_rows)

        # Ground-truth ExtractionResult JSON
        extraction = ExtractionResult(
            doc_type="lab_report",
            labs=labs_results,
            medications=[],
            diagnoses=[],
            raw_text="\n".join(raw_text_lines) + "\n",
        )

        with open(json_path, "w", encoding="utf-8") as f:
            f.write(extraction.model_dump_json(indent=2))


def generate_noisy_images():
    """Generate noisy rasterized PNG images for the first 10 lab report PDFs."""
    for i in range(1, 11):
        doc_id = f"lab_{i:02d}"
        pdf_path = SYNTHETIC_DIR / f"{doc_id}.pdf"
        png_path = SYNTHETIC_DIR / f"{doc_id}_noisy.png"
        noisy_json_path = SYNTHETIC_DIR / f"{doc_id}_noisy.json"

        # 1. Rasterize PDF with PyMuPDF at 300 DPI
        doc = pymupdf.open(str(pdf_path))
        page = doc[0]
        pix = page.get_pixmap(dpi=300)

        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape((pix.h, pix.w, pix.n))
        if pix.n == 4:
            img = cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)
        elif pix.n == 3:
            img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)

        # 2. Rotation of +/- 3 degrees
        angle = random.choice([-3.0, -2.5, -1.8, 1.8, 2.5, 3.0])
        h, w = img.shape[:2]
        center = (w // 2, h // 2)
        rot_mat = cv2.getRotationMatrix2D(center, angle, 1.0)
        rotated = cv2.warpAffine(img, rot_mat, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))

        # 3. Gaussian noise
        noise = np.random.normal(0, 10, rotated.shape).astype(np.float32)
        noisy = np.clip(rotated.astype(np.float32) + noise, 0, 255).astype(np.uint8)

        # 4. Slight blur
        blurred = cv2.GaussianBlur(noisy, (3, 3), 0.6)

        # Save PNG
        cv2.imwrite(str(png_path), blurred)

        # Save matching ground truth JSON
        orig_json_path = SYNTHETIC_DIR / f"{doc_id}.json"
        with open(orig_json_path, "r", encoding="utf-8") as f_in, open(noisy_json_path, "w", encoding="utf-8") as f_out:
            f_out.write(f_in.read())


def generate_prescriptions():
    """Generate 5 prescription PDFs and matching ExtractionResult JSON files."""
    styles = getSampleStyleSheet()

    rx_scenarios = [
        {
            "patient": ("Alice Smith", "1984-06-12", "female"),
            "date": "2026-02-01",
            "diagnosis": ("Acute Pharyngitis", "J02.9"),
            "meds": [
                ("Amoxicillin", "500 mg", "three times daily", "7 days"),
                ("Acetaminophen", "650 mg", "every 6 hours as needed for fever", "5 days"),
            ],
        },
        {
            "patient": ("Robert Johnson", "1972-03-24", "male"),
            "date": "2026-02-03",
            "diagnosis": ("Essential Hypertension", "I10"),
            "meds": [
                ("Amlodipine", "5 mg", "once daily in the morning", "30 days"),
                ("Hydrochlorothiazide", "12.5 mg", "once daily", "30 days"),
            ],
        },
        {
            "patient": ("Maria Garcia", "1990-11-05", "female"),
            "date": "2026-02-05",
            "diagnosis": ("Acute Bronchitis", "J20.9"),
            "meds": [
                ("Azithromycin", "250 mg", "two tablets day 1 then one daily", "5 days"),
                ("Benzonatate", "100 mg", "three times daily as needed for cough", "7 days"),
            ],
        },
        {
            "patient": ("David Kim", "1988-08-19", "male"),
            "date": "2026-02-08",
            "diagnosis": ("Type 2 Diabetes Mellitus", "E11.9"),
            "meds": [
                ("Metformin", "850 mg", "twice daily with meals", "30 days"),
                ("Glipizide", "5 mg", "once daily with breakfast", "30 days"),
            ],
        },
        {
            "patient": ("Emma Watson", "1995-04-15", "female"),
            "date": "2026-02-10",
            "diagnosis": ("Allergic Rhinitis", "J30.9"),
            "meds": [
                ("Cetirizine", "10 mg", "once daily at bedtime", "30 days"),
                ("Fluticasone propionate", "50 mcg", "two sprays per nostril daily", "30 days"),
            ],
        },
    ]

    for idx, sc in enumerate(rx_scenarios):
        doc_id = f"prescription_{idx+1:02d}"
        pdf_path = SYNTHETIC_DIR / f"{doc_id}.pdf"
        json_path = SYNTHETIC_DIR / f"{doc_id}.json"

        p_name, p_dob, p_sex = sc["patient"]
        doc_date = sc["date"]
        diag_text, icd10 = sc["diagnosis"]

        doc = SimpleDocTemplate(str(pdf_path), pagesize=letter, leftMargin=40, rightMargin=40, topMargin=40, bottomMargin=40)
        elements = []

        header_style = ParagraphStyle("RxHeader", parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#2B6CB0"))
        sub_style = ParagraphStyle("RxSub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#4A5568"))
        body_style = ParagraphStyle("RxBody", parent=styles["Normal"], fontSize=10, leading=14)

        elements.append(Paragraph("<b>VALLEY FAMILY MEDICAL CLINIC</b>", header_style))
        elements.append(Paragraph("450 Health Parkway, Suite 200 | Phone: (555) 234-5678", sub_style))
        elements.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#2B6CB0"), spaceBefore=4, spaceAfter=12))

        elements.append(Paragraph(f"<b>Patient:</b> {p_name} &nbsp;&nbsp;&nbsp;&nbsp; <b>DOB:</b> {p_dob} &nbsp;&nbsp;&nbsp;&nbsp; <b>Date:</b> {doc_date}", body_style))
        elements.append(Paragraph(f"<b>Diagnosis:</b> {diag_text} ({icd10})", body_style))
        elements.append(Spacer(1, 14))

        elements.append(Paragraph("<b>PRESCRIPTION / Rx</b>", ParagraphStyle("RxBold", parent=styles["Heading3"], fontSize=13, textColor=colors.HexColor("#2D3748"))))
        elements.append(Spacer(1, 8))

        med_items = []
        raw_text_lines = [
            "VALLEY FAMILY MEDICAL CLINIC",
            f"Patient: {p_name} | DOB: {p_dob} | Date: {doc_date}",
            f"Diagnosis: {diag_text} (ICD-10: {icd10})",
            "Prescriptions:",
        ]

        table_data = [["#", "Medication", "Dose", "Frequency", "Duration"]]
        for m_idx, (m_name, dose, freq, dur) in enumerate(sc["meds"]):
            table_data.append([str(m_idx + 1), m_name, dose, freq, dur])
            raw_text_lines.append(f"{m_idx+1}. {m_name} {dose}, {freq}, duration: {dur}")
            med_items.append(
                Medication(
                    name=m_name,
                    dose=dose,
                    frequency=freq,
                    duration=dur,
                    prescribed_on=date.fromisoformat(doc_date),
                    confidence=1.0,
                    source_page=1,
                    bbox=None,
                )
            )

        rx_table = Table(table_data, colWidths=[25, 160, 100, 160, 85])
        rx_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDF2F7")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        elements.append(rx_table)

        elements.append(Spacer(1, 30))
        elements.append(Paragraph("Prescribing Physician: Dr. Elena Rostova, MD (Lic #MD-99214)", body_style))
        doc.build(elements)

        # Ground truth
        diag_item = Diagnosis(
            text=diag_text,
            icd10_code=icd10,
            recorded_on=date.fromisoformat(doc_date),
            confidence=1.0,
            source_page=1,
            bbox=None,
        )

        extraction = ExtractionResult(
            doc_type="prescription",
            labs=[],
            medications=med_items,
            diagnoses=[diag_item],
            raw_text="\n".join(raw_text_lines) + "\n",
        )

        with open(json_path, "w", encoding="utf-8") as f:
            f.write(extraction.model_dump_json(indent=2))


def generate_discharge_summaries():
    """Generate 5 discharge summary PDFs and matching ExtractionResult JSON files."""
    styles = getSampleStyleSheet()

    discharge_scenarios = [
        {
            "patient": ("James Miller", "1965-09-30", "male"),
            "admission": "2026-01-14",
            "discharge": "2026-01-18",
            "diagnoses": [("Community-acquired pneumonia", "J18.9"), ("Hypertension", "I10")],
            "meds": [
                ("Levofloxacin", "500 mg", "once daily", "7 days"),
                ("Lisinopril", "10 mg", "once daily", "30 days"),
            ],
            "labs": [
                ("Leukocytes", "6690-2", 8.4, "10*3/uL", 4.5, 11.0),
                ("Creatinine", "2160-0", 1.0, "mg/dL", 0.6, 1.2),
            ],
        },
        {
            "patient": ("Patricia Brown", "1980-01-22", "female"),
            "admission": "2026-01-20",
            "discharge": "2026-01-23",
            "diagnoses": [("Acute Pyelonephritis", "N10")],
            "meds": [
                ("Ciprofloxacin", "500 mg", "twice daily", "10 days"),
                ("Phenazopyridine", "100 mg", "three times daily with meals", "2 days"),
            ],
            "labs": [
                ("WBC", "6690-2", 7.1, "10*3/uL", 4.5, 11.0),
            ],
        },
        {
            "patient": ("Michael Davis", "1978-07-14", "male"),
            "admission": "2026-01-25",
            "discharge": "2026-01-28",
            "diagnoses": [("Gastroenteritis and colitis", "A09"), ("Dehydration", "E86.0")],
            "meds": [
                ("Ondansetron", "4 mg", "every 8 hours as needed for nausea", "3 days"),
                ("Oral rehydration solution", "200 mL", "after each loose stool", "5 days"),
            ],
            "labs": [
                ("Potassium", "2823-3", 4.1, "mmol/L", 3.5, 5.0),
                ("Sodium", "2951-2", 139.0, "mmol/L", 135.0, 145.0),
            ],
        },
        {
            "patient": ("Linda Wilson", "1983-12-03", "female"),
            "admission": "2026-02-02",
            "discharge": "2026-02-05",
            "diagnoses": [("Acute Exacerbation of Asthma", "J45.901")],
            "meds": [
                ("Prednisone", "40 mg", "once daily in morning", "5 days"),
                ("Albuterol HFA", "90 mcg", "two puffs every 4 to 6 hours as needed", "14 days"),
            ],
            "labs": [
                ("Hemoglobin", "718-7", 13.5, "g/dL", 12.0, 15.5),
            ],
        },
        {
            "patient": ("William Martinez", "1992-05-28", "male"),
            "admission": "2026-02-07",
            "discharge": "2026-02-11",
            "diagnoses": [("Cellulitis of left lower limb", "L03.116")],
            "meds": [
                ("Cephalexin", "500 mg", "four times daily", "10 days"),
                ("Acetaminophen", "500 mg", "every 6 hours as needed for pain", "5 days"),
            ],
            "labs": [
                ("Leukocytes", "6690-2", 6.8, "10*3/uL", 4.5, 11.0),
                ("Glucose", "2345-7", 92.0, "mg/dL", 70.0, 99.0),
            ],
        },
    ]

    for idx, sc in enumerate(discharge_scenarios):
        doc_id = f"discharge_summary_{idx+1:02d}"
        pdf_path = SYNTHETIC_DIR / f"{doc_id}.pdf"
        json_path = SYNTHETIC_DIR / f"{doc_id}.json"

        p_name, p_dob, p_sex = sc["patient"]
        adm_date = sc["admission"]
        dis_date = sc["discharge"]

        doc = SimpleDocTemplate(str(pdf_path), pagesize=letter, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
        elements = []

        header_style = ParagraphStyle("DisHeader", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#742A2A"))
        sub_style = ParagraphStyle("DisSub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#4A5568"))
        sec_style = ParagraphStyle("DisSec", parent=styles["Heading3"], fontSize=11, textColor=colors.HexColor("#2D3748"), spaceBefore=8, spaceAfter=4)
        body_style = ParagraphStyle("DisBody", parent=styles["Normal"], fontSize=9, leading=13)

        elements.append(Paragraph("<b>CITY MEDICAL CENTER - HOSPITAL DISCHARGE SUMMARY</b>", header_style))
        elements.append(Paragraph("Inpatient General Medicine Service | Confidential Medical Summary", sub_style))
        elements.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#742A2A"), spaceBefore=4, spaceAfter=10))

        patient_info = [
            [Paragraph(f"<b>Patient:</b> {p_name}", body_style), Paragraph(f"<b>Admission Date:</b> {adm_date}", body_style)],
            [Paragraph(f"<b>DOB / Sex:</b> {p_dob} ({p_sex})", body_style), Paragraph(f"<b>Discharge Date:</b> {dis_date}", body_style)],
        ]
        info_table = Table(patient_info, colWidths=[270, 270])
        info_table.setStyle(TableStyle([("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        elements.append(info_table)
        elements.append(Spacer(1, 10))

        # Diagnoses
        elements.append(Paragraph("<b>Discharge Diagnoses:</b>", sec_style))
        diag_items = []
        raw_text_lines = [
            "CITY MEDICAL CENTER - HOSPITAL DISCHARGE SUMMARY",
            f"Patient: {p_name} | DOB: {p_dob} | Sex: {p_sex}",
            f"Admission: {adm_date} | Discharge: {dis_date}",
            "Discharge Diagnoses:",
        ]

        for d_text, icd in sc["diagnoses"]:
            elements.append(Paragraph(f"• {d_text} (ICD-10: {icd})", body_style))
            raw_text_lines.append(f"- {d_text} (ICD-10: {icd})")
            diag_items.append(
                Diagnosis(
                    text=d_text,
                    icd10_code=icd,
                    recorded_on=date.fromisoformat(dis_date),
                    confidence=1.0,
                    source_page=1,
                    bbox=None,
                )
            )

        elements.append(Spacer(1, 10))

        # Medications
        elements.append(Paragraph("<b>Discharge Medications:</b>", sec_style))
        med_items = []
        raw_text_lines.append("Discharge Medications:")

        med_table_data = [["Medication", "Dose", "Frequency", "Duration"]]
        for m_name, dose, freq, dur in sc["meds"]:
            med_table_data.append([m_name, dose, freq, dur])
            raw_text_lines.append(f"- {m_name} {dose}, {freq}, for {dur}")
            med_items.append(
                Medication(
                    name=m_name,
                    dose=dose,
                    frequency=freq,
                    duration=dur,
                    prescribed_on=date.fromisoformat(dis_date),
                    confidence=1.0,
                    source_page=1,
                    bbox=None,
                )
            )

        m_table = Table(med_table_data, colWidths=[150, 90, 190, 110])
        m_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F7FAFC")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(m_table)
        elements.append(Spacer(1, 10))

        # Discharge Labs
        elements.append(Paragraph("<b>Discharge Laboratory Results:</b>", sec_style))
        lab_items = []
        raw_text_lines.append("Discharge Labs:")

        lab_table_data = [["Test", "Result", "Unit", "Reference Range"]]
        for t_name, loinc, val, unit, r_low, r_high in sc["labs"]:
            lab_table_data.append([t_name, str(val), unit, f"{r_low} - {r_high}"])
            raw_text_lines.append(f"- {t_name}: {val} {unit} (Ref: {r_low} - {r_high})")
            lab_items.append(
                LabResult(
                    test_name=t_name,
                    loinc_code=loinc,
                    value=float(val),
                    unit=unit,
                    ref_low=r_low,
                    ref_high=r_high,
                    collected_on=date.fromisoformat(dis_date),
                    confidence=1.0,
                    source_page=1,
                    bbox=None,
                )
            )

        l_table = Table(lab_table_data, colWidths=[150, 90, 110, 190])
        l_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F7FAFC")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(l_table)

        elements.append(Spacer(1, 20))
        elements.append(Paragraph("Attending Physician: Dr. Marcus Sterling, MD | Discharged in stable condition.", sub_style))

        doc.build(elements)

        # Ground truth
        extraction = ExtractionResult(
            doc_type="discharge_summary",
            labs=lab_items,
            medications=med_items,
            diagnoses=diag_items,
            raw_text="\n".join(raw_text_lines) + "\n",
        )

        with open(json_path, "w", encoding="utf-8") as f:
            f.write(extraction.model_dump_json(indent=2))


def validate_all_ground_truths():
    """Verify that every generated ground-truth JSON validates against ExtractionResult."""
    json_files = list(SYNTHETIC_DIR.glob("*.json"))
    assert len(json_files) >= 30, f"Expected at least 30 synthetic JSON files, found {len(json_files)}"

    for json_file in json_files:
        with open(json_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        result = ExtractionResult.model_validate(data)
        assert isinstance(result, ExtractionResult), f"Validation failed for {json_file.name}"

    print(f"Successfully validated {len(json_files)} ground-truth JSON files against ExtractionResult.")


def main():
    SYNTHETIC_DIR.mkdir(parents=True, exist_ok=True)
    REFERENCE_DIR.mkdir(parents=True, exist_ok=True)

    print("Generating 20 synthetic lab report PDFs...")
    generate_synthetic_labs()

    print("Generating 10 noisy PNG versions of lab reports...")
    generate_noisy_images()

    print("Generating 5 synthetic prescription PDFs...")
    generate_prescriptions()

    print("Generating 5 synthetic discharge summary PDFs...")
    generate_discharge_summaries()

    print("Validating all generated ground-truth JSON files...")
    validate_all_ground_truths()

    print("Synthetic data generation complete.")


if __name__ == "__main__":
    main()
