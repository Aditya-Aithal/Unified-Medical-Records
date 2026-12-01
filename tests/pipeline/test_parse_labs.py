from datetime import date
from pipeline.parse_labs import parse_lab_lines_from_ocr_words
from pipeline.normalize import normalize_lab_result


def _make_words(line: str, top_px: float = 100.0, conf: float = 0.92) -> list[dict]:
    """Build synthetic OCR word dicts from a single space-separated line."""
    words = []
    left = 10.0
    for token in line.split():
        width = max(10.0, len(token) * 8.0)
        words.append({
            "text": token,
            "confidence": conf,
            "bbox": [left / 1000.0, top_px / 1000.0, (left + width) / 1000.0, (top_px + 20.0) / 1000.0],
            "top_px": top_px,
            "left_px": left,
        })
        left += width + 8.0
    return words


def test_tolerant_ocr_row_parsing_diagnosis_cases():
    """Verify diagnosed OCR lines with missing/unparseable ranges or | / degree units are kept cleanly."""
    cases = [
        ("SGPT 42 IU/L", "SGPT", 42.0, "IU/L", None, None, 0.92),
        ("Hemoglobin 14.8 g/dL 12:0;-15:5", "Hemoglobin", 14.8, "g/dL", None, None, 0.92),
        ("Hb 14.0 g/dL 120 15:0)", "Hb", 14.0, "g/dL", None, None, 0.92),
        ("ALT 56 u/| 7-56", "ALT", 56.0, "u/|", 7.0, 56.0, 0.92),
        ("SGOT 14 u/|", "SGOT", 14.0, "u/|", None, None, 0.92),
        ("Leukocytes 4.0 10°3/uL 4.5-11.0", "Leukocytes", 4.0, "10°3/uL", 4.5, 11.0, 0.92),
        ("K 9:1 mmol/L 3.5 - 5.0", "K", 9.1, "mmol/L", 3.5, 5.0, 0.7),
    ]
    for line, exp_name, exp_val, exp_unit, exp_low, exp_high, exp_max_conf in cases:
        labs, _ = parse_lab_lines_from_ocr_words(_make_words(line), 1, date(2026, 1, 10))
        assert len(labs) == 1, f"Expected 1 lab for {line!r}, got {len(labs)}"
        lab = labs[0]
        assert lab.test_name == exp_name
        assert lab.value == exp_val
        assert lab.unit == exp_unit
        assert lab.ref_low == exp_low
        assert lab.ref_high == exp_high
        assert lab.confidence <= exp_max_conf


def test_non_numeric_and_missing_unit_rows_dropped():
    """Verify rows with missing units or non-numeric values are still dropped."""
    bad_lines = [
        "Glucose Th mg/dL 70-99",
        "HGB HON g/dl 12.0 - 15.5",
        "White Blood Cell Count SHS 10*3/uL 4.5-11.0",
        "Hemoglobin 14.8",
        "Sodium 141",
    ]
    for line in bad_lines:
        labs, _ = parse_lab_lines_from_ocr_words(_make_words(line), 1, None)
        assert labs == [], f"Expected 0 labs for {line!r}, got {labs}"


def test_ordinary_non_lab_lines_ignored():
    """Verify headers, hospital names, patient names, and dates are not parsed as labs."""
    non_lab_lines = [
        "METROPOLITAN CENTRAL HOSPITAL",
        "Clinical Biochemistry & Hematology Division | ISO 15189 Certified",
        "Department of Pathology and Laboratory Medicine | 100 Medical Plaza, Metro City",
        "Patient Name: Alice Smith Collection Date: 2026-01-10",
        "DOB / SEX: 1972-03-24 / MALE LAB REF NO: SJ-654816",
        "Birth Date: 1983-12-03 (female) Accession: APX-10726",
        "Test Result | Unit Reference Range",
        "Note: Results relate only to the items tested. Direct clinical correlation recommended.",
        "Page 1 of 2",
    ]
    for line in non_lab_lines:
        labs, _ = parse_lab_lines_from_ocr_words(_make_words(line), 1, None)
        assert labs == [], f"Non-lab line falsely parsed: {line!r} -> {labs}"


def test_ocr_unknown_unit_confidence_capped():
    """Verify unknown OCR units are capped at 0.7 while clean PDF normalization stays untouched."""
    labs, _ = parse_lab_lines_from_ocr_words(_make_words("TestMarker 12.5 foo/bar 10 - 20"), 1, None)
    assert len(labs) == 1
    norm_ocr = normalize_lab_result(labs[0], ocr_path=True)
    assert norm_ocr.unit == "foo/bar"
    assert norm_ocr.confidence <= 0.7

    clean_lab = labs[0].model_copy(update={"confidence": 1.0, "unit": "g/dL", "test_name": "Hemoglobin"})
    norm_clean = normalize_lab_result(clean_lab, ocr_path=False)
    assert norm_clean.confidence == 1.0


def test_conservative_ocr_unit_repair_and_cap():
    """Verify explicit OCR unit repairs fix the unit without changing value and cap confidence at 0.7."""
    repair_cases = [
        ("Thyrotropin 3.83 ulU/mL 0.40 - 4.00", 3.83, "uIU/mL"),
        ("Thyrotropin 2.71 ulU/ml 0.40 - 4.00", 2.71, "uIU/mL"),
        ("Platelet Count 464 1043/uL 150 - 450", 464.0, "10*3/uL"),
        ("Platelet Count 172 103/uL 150 - 450", 172.0, "10*3/uL"),
        ("Leukocytes 4.0 10°3/uL 4.5-11.0", 4.0, "10*3/uL"),
        ("ALT 56 u/| 7-56", 56.0, "U/L"),
    ]
    for line, exp_val, exp_unit in repair_cases:
        labs, _ = parse_lab_lines_from_ocr_words(_make_words(line, conf=0.94), 1, None)
        assert len(labs) == 1
        norm = normalize_lab_result(labs[0], ocr_path=True)
        assert norm.unit == exp_unit
        assert norm.value == exp_val
        assert norm.confidence <= 0.7
