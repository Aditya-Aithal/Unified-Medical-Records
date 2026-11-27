import json
from pathlib import Path
import tempfile
import cv2
import numpy as np
import pymupdf
import pytest
from pipeline.extract import extract
from schemas import ExtractionError, ExtractionResult

SYNTHETIC_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "synthetic"


def test_noisy_png_synthetic_lab_reports():
    """Verify extract() on noisy PNG synthetic files returns valid results with confidence variation and high recall."""
    png_files = sorted(list(SYNTHETIC_DIR.glob("lab_*_noisy.png")))
    assert len(png_files) == 10, f"Expected 10 noisy PNG files, found {len(png_files)}"

    total_expected = 0
    total_recovered = 0
    all_confidences: list[float] = []

    for png_path in png_files:
        json_path = png_path.with_suffix(".json")
        assert json_path.exists(), f"Ground-truth JSON missing for {png_path.name}"

        with open(json_path, "r", encoding="utf-8") as f:
            gt_data = json.load(f)
        gt_result = ExtractionResult.model_validate(gt_data)
        total_expected += len(gt_result.labs)

        result = extract(str(png_path))
        assert isinstance(result, ExtractionResult)
        assert result.doc_type == "lab_report"
        assert len(result.raw_text.strip()) > 0

        # Check confidence variation and bbox
        for lab in result.labs:
            all_confidences.append(lab.confidence)
            assert 0.0 <= lab.confidence <= 1.0
            if lab.bbox is not None:
                assert len(lab.bbox) == 4
                x0, y0, x1, y1 = lab.bbox
                assert 0.0 <= x0 < x1 <= 1.0
                assert 0.0 <= y0 < y1 <= 1.0

        # Measure recovery against ground truth
        matched = 0
        for exp in gt_result.labs:
            for ext in result.labs:
                if ext.test_name.lower() == exp.test_name.lower() and abs(ext.value - exp.value) < 0.2:
                    matched += 1
                    break
        total_recovered += matched

    # Verify non-trivial confidence variation
    unique_confs = set(all_confidences)
    assert len(unique_confs) > 5, "Expected non-trivial confidence variation across OCR extractions"
    assert any(c < 0.95 for c in all_confidences), "Expected varying confidences below 0.95"

    recall = total_recovered / total_expected
    print(f"\nMeasured OCR recall: {total_recovered}/{total_expected} ({recall * 100:.1f}%)")
    assert recall >= 0.70, f"Expected at least 70% recall, achieved {recall * 100:.1f}%"


def test_scanned_pdf_without_text_layer():
    """Verify that a PDF without a text layer is processed via the 300 DPI PyMuPDF + OCR path."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        pdf_path = Path(tmp_dir) / "scanned_lab.pdf"
        # Convert lab_01_noisy.png into a pure image-based PDF
        img_path = SYNTHETIC_DIR / "lab_01_noisy.png"
        doc = pymupdf.open()
        img_doc = pymupdf.open(str(img_path))
        rect = img_doc[0].rect
        pdf_bytes = img_doc.convert_to_pdf()
        img_pdf = pymupdf.open("pdf", pdf_bytes)
        page = doc.new_page(width=rect.width, height=rect.height)
        page.show_pdf_page(rect, img_pdf, 0)
        doc.save(str(pdf_path))
        doc.close()

        res = extract(str(pdf_path))
        assert isinstance(res, ExtractionResult)
        assert res.doc_type == "lab_report"
        assert len(res.labs) > 0


def test_unreadable_file_raises_error():
    """Verify that an unreadable/corrupt image raises ExtractionError."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        bad_img = Path(tmp_dir) / "corrupt.png"
        bad_img.write_bytes(b"not an image content")
        with pytest.raises(ExtractionError):
            extract(str(bad_img))
