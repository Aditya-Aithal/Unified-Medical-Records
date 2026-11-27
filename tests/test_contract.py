import json
import tempfile
from pathlib import Path
import pytest
from schemas import ExtractionResult, ExtractionError
from pipeline.extract import extract

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "data" / "fixtures"


def test_fixtures_exist():
    """Verify required fixture files exist in data/fixtures/."""
    expected_files = ["lab_report.json", "prescription.json", "discharge_summary.json"]
    for filename in expected_files:
        path = FIXTURES_DIR / filename
        assert path.exists(), f"Missing required fixture: {filename}"


def test_fixtures_validate_against_extraction_result():
    """Validate every JSON file in data/fixtures/ against ExtractionResult model."""
    fixture_files = list(FIXTURES_DIR.glob("*.json"))
    assert len(fixture_files) > 0, "No fixture files found in data/fixtures/"

    for path in fixture_files:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        result = ExtractionResult.model_validate(data)
        assert isinstance(result, ExtractionResult)


def test_fixtures_bbox_validation():
    """Check bbox values (when present) are 4 floats within 0..1 with x0 < x1, y0 < y1."""
    fixture_files = list(FIXTURES_DIR.glob("*.json"))

    for path in fixture_files:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        result = ExtractionResult.model_validate(data)

        items = result.labs + result.medications + result.diagnoses
        for item in items:
            if item.bbox is not None:
                assert len(item.bbox) == 4, f"bbox must have length 4 in {path.name}: {item.bbox}"
                x0, y0, x1, y1 = item.bbox
                assert all(isinstance(c, (float, int)) for c in item.bbox)
                assert 0.0 <= x0 <= 1.0, f"x0 out of bounds in {path.name}: {x0}"
                assert 0.0 <= y0 <= 1.0, f"y0 out of bounds in {path.name}: {y0}"
                assert 0.0 <= x1 <= 1.0, f"x1 out of bounds in {path.name}: {x1}"
                assert 0.0 <= y1 <= 1.0, f"y1 out of bounds in {path.name}: {y1}"
                assert x0 < x1, f"x0 must be < x1 in {path.name}: {x0} >= {x1}"
                assert y0 < y1, f"y0 must be < y1 in {path.name}: {y0} >= {y1}"


def test_fixtures_confidence_and_out_of_range_requirements():
    """Verify section 1.4: each fixture has an item with confidence < 0.8 and bbox, and lab has out-of-range value."""
    # Check lab_report.json
    lab_path = FIXTURES_DIR / "lab_report.json"
    with open(lab_path, "r", encoding="utf-8") as f:
        lab_result = ExtractionResult.model_validate(json.load(f))

    has_low_conf_lab = any(lab.confidence < 0.8 and lab.bbox is not None for lab in lab_result.labs)
    assert has_low_conf_lab, "lab_report.json must include at least one item with confidence < 0.8 and non-null bbox"

    has_out_of_range = any(
        (lab.ref_low is not None and lab.value < lab.ref_low) or
        (lab.ref_high is not None and lab.value > lab.ref_high)
        for lab in lab_result.labs
    )
    assert has_out_of_range, "lab_report.json must include at least one lab value outside its reference range"

    # Check prescription.json
    rx_path = FIXTURES_DIR / "prescription.json"
    with open(rx_path, "r", encoding="utf-8") as f:
        rx_result = ExtractionResult.model_validate(json.load(f))
    rx_items = rx_result.labs + rx_result.medications + rx_result.diagnoses
    has_low_conf_rx = any(item.confidence < 0.8 and item.bbox is not None for item in rx_items)
    assert has_low_conf_rx, "prescription.json must include at least one item with confidence < 0.8 and non-null bbox"

    # Check discharge_summary.json
    discharge_path = FIXTURES_DIR / "discharge_summary.json"
    with open(discharge_path, "r", encoding="utf-8") as f:
        discharge_result = ExtractionResult.model_validate(json.load(f))
    discharge_items = discharge_result.labs + discharge_result.medications + discharge_result.diagnoses
    has_low_conf_discharge = any(item.confidence < 0.8 and item.bbox is not None for item in discharge_items)
    assert has_low_conf_discharge, "discharge_summary.json must include at least one item with confidence < 0.8 and non-null bbox"


def test_stub_extract_valid_files():
    """Verify stub extract() returns valid ExtractionResult matching filename pattern."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # 1. Default -> lab_report
        generic_file = tmp_path / "blood_test.pdf"
        generic_file.touch()
        res_default = extract(str(generic_file))
        assert isinstance(res_default, ExtractionResult)
        assert res_default.doc_type == "lab_report"

        # 2. "rx" or "presc" -> prescription
        rx_file = tmp_path / "patient_presc.pdf"
        rx_file.touch()
        res_rx = extract(str(rx_file))
        assert isinstance(res_rx, ExtractionResult)
        assert res_rx.doc_type == "prescription"

        # 3. "discharge" -> discharge_summary
        discharge_file = tmp_path / "patient_discharge.pdf"
        discharge_file.touch()
        res_discharge = extract(str(discharge_file))
        assert isinstance(res_discharge, ExtractionResult)
        assert res_discharge.doc_type == "discharge_summary"


def test_stub_extract_errors():
    """Verify stub extract() raises ExtractionError on missing file or unsupported type."""
    with pytest.raises(ExtractionError):
        extract("non_existent_file.pdf")

    with tempfile.TemporaryDirectory() as tmp_dir:
        txt_file = Path(tmp_dir) / "notes.txt"
        txt_file.touch()
        with pytest.raises(ExtractionError):
            extract(str(txt_file))
