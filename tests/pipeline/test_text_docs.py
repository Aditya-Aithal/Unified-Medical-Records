import json
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from pipeline.extract import extract
from pipeline.parse_text import parse_text_document
from schemas import ExtractionError, ExtractionResult

SYNTHETIC_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "synthetic"


def test_synthetic_prescriptions_with_mocked_llm():
    """Verify synthetic prescription PDFs extract correct medications and diagnoses using mocked LLM."""
    for i in range(1, 6):
        doc_id = f"prescription_{i:02d}"
        pdf_path = SYNTHETIC_DIR / f"{doc_id}.pdf"
        json_path = SYNTHETIC_DIR / f"{doc_id}.json"

        assert pdf_path.exists(), f"Missing {pdf_path}"
        with open(json_path, "r", encoding="utf-8") as f:
            gt_data = json.load(f)

        # Mock LLM response matching the ground truth
        llm_response = {
            "doc_type": "prescription",
            "medications": [
                {
                    "name": m["name"],
                    "dose": m["dose"],
                    "frequency": m["frequency"],
                    "duration": m["duration"],
                    "prescribed_on": m["prescribed_on"],
                }
                for m in gt_data["medications"]
            ],
            "diagnoses": [
                {
                    "text": d["text"],
                    "icd10_code": d["icd10_code"],
                    "recorded_on": d["recorded_on"],
                }
                for d in gt_data["diagnoses"]
            ],
        }

        with patch("pipeline.parse_text.generate_text", return_value=json.dumps(llm_response)):
            result = extract(str(pdf_path))

        assert isinstance(result, ExtractionResult)
        assert result.doc_type == "prescription"
        assert len(result.medications) == len(gt_data["medications"])
        assert len(result.diagnoses) == len(gt_data["diagnoses"])

        for ext_m, gt_m in zip(result.medications, gt_data["medications"]):
            assert ext_m.name == gt_m["name"]
            assert ext_m.dose == gt_m["dose"]
            assert ext_m.confidence == 0.9  # Verbatim name present in text

        for ext_d, gt_d in zip(result.diagnoses, gt_data["diagnoses"]):
            assert ext_d.text == gt_d["text"]
            assert ext_d.icd10_code == gt_d["icd10_code"]
            assert ext_d.confidence == 0.9


def test_synthetic_discharge_summaries_with_mocked_llm():
    """Verify synthetic discharge summary PDFs extract correct medications and diagnoses using mocked LLM."""
    for i in range(1, 6):
        doc_id = f"discharge_summary_{i:02d}"
        pdf_path = SYNTHETIC_DIR / f"{doc_id}.pdf"
        json_path = SYNTHETIC_DIR / f"{doc_id}.json"

        assert pdf_path.exists(), f"Missing {pdf_path}"
        with open(json_path, "r", encoding="utf-8") as f:
            gt_data = json.load(f)

        llm_response = {
            "doc_type": "discharge_summary",
            "medications": [
                {
                    "name": m["name"],
                    "dose": m["dose"],
                    "frequency": m["frequency"],
                    "duration": m["duration"],
                    "prescribed_on": m["prescribed_on"],
                }
                for m in gt_data["medications"]
            ],
            "diagnoses": [
                {
                    "text": d["text"],
                    "icd10_code": d["icd10_code"],
                    "recorded_on": d["recorded_on"],
                }
                for d in gt_data["diagnoses"]
            ],
        }

        with patch("pipeline.parse_text.generate_text", return_value=json.dumps(llm_response)):
            result = extract(str(pdf_path))

        assert isinstance(result, ExtractionResult)
        assert result.doc_type == "discharge_summary"
        assert len(result.medications) == len(gt_data["medications"])
        assert len(result.diagnoses) == len(gt_data["diagnoses"])


def test_llm_retry_on_initial_validation_failure():
    """Verify that when first LLM output is invalid JSON, it retries once and succeeds if second is valid."""
    invalid_first = "I cannot output JSON directly, but here is the info..."
    valid_second = json.dumps({
        "doc_type": "prescription",
        "medications": [{"name": "Amoxicillin", "dose": "500 mg"}],
        "diagnoses": [{"text": "Bronchitis"}],
    })

    with patch("pipeline.parse_text.generate_text", side_effect=[invalid_first, valid_second]) as mock_gen:
        doc_type, meds, diags = parse_text_document("Amoxicillin 500 mg for Bronchitis")
        assert mock_gen.call_count == 2
        assert doc_type == "prescription"
        assert len(meds) == 1
        assert meds[0].name == "Amoxicillin"


def test_llm_double_failure_raises_extraction_error():
    """Verify that when both initial and retry attempts fail, ExtractionError is raised."""
    invalid_output = "Invalid JSON on both attempts"

    with patch("pipeline.parse_text.generate_text", side_effect=[invalid_output, invalid_output]):
        with pytest.raises(ExtractionError, match="LLM extraction failed validation after retry"):
            parse_text_document("Clinical notes text")


def test_confidence_verbatim_vs_non_verbatim():
    """Verify confidence is 0.9 for verbatim key strings and 0.5 otherwise."""
    doc_text = "Patient was prescribed Amoxicillin 500 mg for a bacterial infection."
    llm_output = json.dumps({
        "doc_type": "prescription",
        "medications": [
            {"name": "Amoxicillin", "dose": "500 mg"},
            {"name": "Ibuprofen", "dose": "200 mg"},  # not in doc_text
        ],
        "diagnoses": [
            {"text": "Bacterial infection"},  # in doc_text
            {"text": "Hypertension"},         # not in doc_text
        ],
    })

    with patch("pipeline.parse_text.generate_text", return_value=llm_output):
        _, meds, diags = parse_text_document(doc_text)
        assert meds[0].confidence == 0.9
        assert meds[1].confidence == 0.5
        assert diags[0].confidence == 0.9
        assert diags[1].confidence == 0.5


def test_lab_reports_bypass_llm():
    """Verify that lab report documents use the rule-based path and never invoke generate_text."""
    lab_pdf = SYNTHETIC_DIR / "lab_01.pdf"
    assert lab_pdf.exists()

    with patch("pipeline.parse_text.generate_text") as mock_gen:
        result = extract(str(lab_pdf))
        mock_gen.assert_not_called()
        assert result.doc_type == "lab_report"
        assert len(result.labs) > 0
