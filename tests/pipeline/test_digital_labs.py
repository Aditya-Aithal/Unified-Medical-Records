import json
from pathlib import Path
import tempfile
import pymupdf
import pytest
from pipeline.extract import extract
from pipeline.normalize import standardize_unit
from schemas import ExtractionError, ExtractionResult

SYNTHETIC_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "synthetic"


def test_clean_synthetic_lab_pdfs():
    """Verify all 20 clean synthetic lab PDFs extract with 100% matching values to ground truth."""
    pdf_files = sorted([p for p in SYNTHETIC_DIR.glob("lab_*.pdf") if "noisy" not in p.name])
    assert len(pdf_files) == 20, f"Expected 20 clean lab PDFs, found {len(pdf_files)}"

    for pdf_path in pdf_files:
        json_path = pdf_path.with_suffix(".json")
        assert json_path.exists(), f"Ground-truth JSON missing for {pdf_path.name}"

        with open(json_path, "r", encoding="utf-8") as f:
            gt_data = json.load(f)
        gt_result = ExtractionResult.model_validate(gt_data)

        # Run extract
        res = extract(str(pdf_path))
        assert isinstance(res, ExtractionResult)
        assert res.doc_type == "lab_report"
        assert len(res.raw_text.strip()) > 0
        assert len(res.labs) == len(gt_result.labs), f"Lab count mismatch in {pdf_path.name}: {len(res.labs)} != {len(gt_result.labs)}"

        for ext_lab, gt_lab in zip(res.labs, gt_result.labs):
            # Verify required match fields: test_name, value, unit, ref_low, ref_high
            assert ext_lab.test_name == gt_lab.test_name, f"test_name mismatch in {pdf_path.name}: {ext_lab.test_name} != {gt_lab.test_name}"
            assert abs(ext_lab.value - gt_lab.value) < 1e-4, f"value mismatch in {pdf_path.name}: {ext_lab.value} != {gt_lab.value}"
            assert ext_lab.unit == standardize_unit(gt_lab.unit), f"unit mismatch in {pdf_path.name}: {ext_lab.unit} != {standardize_unit(gt_lab.unit)}"
            assert ext_lab.loinc_code == gt_lab.loinc_code, f"loinc_code mismatch in {pdf_path.name}: {ext_lab.loinc_code} != {gt_lab.loinc_code}"

            if gt_lab.ref_low is not None:
                assert ext_lab.ref_low is not None
                assert abs(ext_lab.ref_low - gt_lab.ref_low) < 1e-4
            else:
                assert ext_lab.ref_low is None

            if gt_lab.ref_high is not None:
                assert ext_lab.ref_high is not None
                assert abs(ext_lab.ref_high - gt_lab.ref_high) < 1e-4
            else:
                assert ext_lab.ref_high is None

            # Verify extraction metadata
            assert ext_lab.confidence == 1.0
            assert ext_lab.source_page >= 1
            if ext_lab.bbox is not None:
                assert len(ext_lab.bbox) == 4
                x0, y0, x1, y1 = ext_lab.bbox
                assert 0.0 <= x0 < x1 <= 1.0
                assert 0.0 <= y0 < y1 <= 1.0



