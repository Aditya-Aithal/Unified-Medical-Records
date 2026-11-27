from datetime import date
import json
import re
from typing import Literal
from pydantic import BaseModel, Field, ValidationError

from schemas import Diagnosis, DocType, ExtractionError, Medication
from pipeline.llm_client import generate_text


class LLMMedication(BaseModel):
    name: str
    dose: str | None = None
    frequency: str | None = None
    duration: str | None = None
    prescribed_on: str | None = None


class LLMDiagnosis(BaseModel):
    text: str
    icd10_code: str | None = None
    recorded_on: str | None = None


class LLMTextExtraction(BaseModel):
    doc_type: DocType
    medications: list[LLMMedication] = []
    diagnoses: list[LLMDiagnosis] = []


def _strip_markdown_code_fences(text: str) -> str:
    """Remove ```json and ``` markdown wrapping if present."""
    text = text.strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if match:
        return match.group(1).strip()
    return text


def build_extraction_prompt(document_text: str) -> str:
    """Construct prompt for LLM including schema instructions."""
    schema_str = json.dumps(LLMTextExtraction.model_json_schema(), indent=2)
    return (
        "You are a medical record extraction system.\n"
        "Extract structured medical information from the following clinical document text.\n\n"
        f"DOCUMENT TEXT:\n\"\"\"\n{document_text}\n\"\"\"\n\n"
        "CRITICAL INSTRUCTIONS:\n"
        "- Classify doc_type as one of: 'lab_report', 'prescription', 'discharge_summary', 'other'.\n"
        "- Extract all Medication and Diagnosis items explicitly mentioned.\n"
        "- Use null for anything not explicitly stated in the text. Do not infer. Do not add items that are not in the text.\n"
        "- Return ONLY a JSON object that strictly adheres to the following JSON schema:\n"
        f"{schema_str}\n"
    )


def _locate_bbox(query_text: str, words: list[dict] | None) -> list[float] | None:
    """Locate bounding box from OCR word tokens by matching query text tokens."""
    if not words or not query_text.strip():
        return None

    query_tokens = [t.lower() for t in re.findall(r"\w+", query_text)]
    if not query_tokens:
        return None

    matched_words = []
    for w in words:
        w_text_lower = w.get("text", "").lower()
        if any(qt == w_text_lower or qt in w_text_lower for qt in query_tokens):
            matched_words.append(w)

    if not matched_words:
        return None

    x0 = max(0.0, min(1.0, min(w["bbox"][0] for w in matched_words)))
    y0 = max(0.0, min(1.0, min(w["bbox"][1] for w in matched_words)))
    x1 = max(0.0, min(1.0, max(w["bbox"][2] for w in matched_words)))
    y1 = max(0.0, min(1.0, max(w["bbox"][3] for w in matched_words)))

    return [x0, y0, x1, y1] if (x0 < x1 and y0 < y1) else None


def _parse_iso_date(date_str: str | None) -> date | None:
    """Parse date string into datetime.date or return None."""
    if not date_str:
        return None
    match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", str(date_str))
    if match:
        try:
            return date.fromisoformat(match.group(1))
        except ValueError:
            pass
    return None


def parse_text_document(
    document_text: str,
    page_words: list[dict] | None = None,
    source_page: int = 1,
) -> tuple[DocType, list[Medication], list[Diagnosis]]:
    """Classify non-lab document and extract Medication and Diagnosis items using LLM.

    Validates output with Pydantic. Retries once on validation failure.
    Raises ExtractionError on double failure.
    """
    prompt = build_extraction_prompt(document_text)

    # First attempt
    response_text = generate_text(prompt)
    extraction_data = None
    validation_err = None

    try:
        clean_json = _strip_markdown_code_fences(response_text)
        data = json.loads(clean_json)
        extraction_data = LLMTextExtraction.model_validate(data)
    except Exception as exc:
        validation_err = str(exc)

    # Retry once on failure
    if extraction_data is None:
        retry_prompt = (
            f"{prompt}\n\n"
            f"ERROR: Your previous response failed schema validation with error: {validation_err}\n"
            "Please return ONLY a valid JSON object matching the requested schema."
        )
        try:
            retry_response = generate_text(retry_prompt)
            clean_retry = _strip_markdown_code_fences(retry_response)
            retry_data = json.loads(clean_retry)
            extraction_data = LLMTextExtraction.model_validate(retry_data)
        except Exception as retry_exc:
            raise ExtractionError(
                f"LLM extraction failed validation after retry: {retry_exc}"
            ) from retry_exc

    doc_text_lower = document_text.lower()

    # Convert LLMMedication to Medication
    medications: list[Medication] = []
    for m in extraction_data.medications:
        is_verbatim = m.name.strip().lower() in doc_text_lower
        conf = 0.9 if is_verbatim else 0.5
        bbox = _locate_bbox(m.name, page_words)
        presc_date = _parse_iso_date(m.prescribed_on)

        medications.append(
            Medication(
                name=m.name,
                dose=m.dose,
                frequency=m.frequency,
                duration=m.duration,
                prescribed_on=presc_date,
                confidence=conf,
                source_page=source_page,
                bbox=bbox,
            )
        )

    # Convert LLMDiagnosis to Diagnosis
    diagnoses: list[Diagnosis] = []
    for d in extraction_data.diagnoses:
        is_verbatim = d.text.strip().lower() in doc_text_lower
        conf = 0.9 if is_verbatim else 0.5
        bbox = _locate_bbox(d.text, page_words)
        rec_date = _parse_iso_date(d.recorded_on)

        diagnoses.append(
            Diagnosis(
                text=d.text,
                icd10_code=d.icd10_code,
                recorded_on=rec_date,
                confidence=conf,
                source_page=source_page,
                bbox=bbox,
            )
        )

    return extraction_data.doc_type, medications, diagnoses
