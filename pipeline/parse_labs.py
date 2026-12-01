from datetime import date
from pathlib import Path
import re
import pdfplumber
from schemas import DocType, ExtractionError, ExtractionResult, LabResult

# Pattern to extract individual lab rows from text lines
# Handles formats like: "Hemoglobin 12.1 gm/dl 12.0 - 15.5", "Glucose 95 mg/dL 70 - 99 (H)"
LAB_ROW_PATTERN = re.compile(
    r"^(?P<test_name>.+?)\s+"
    r"(?P<value>-?\d+(?:[\.:]\d+)?)\s+"
    r"(?P<unit>[a-zA-Z0-9\*\^\/\|°%]+)\s+"
    r"(?P<ref_range>(?:<|>|-?\d+(?:\.\d+)?\s*-\s*-?\d+(?:\.\d+)?|<=\s*-?\d+(?:\.\d+)?|>=\s*-?\d+(?:\.\d+)?))"
    r"(?:\s*\(?[LH]\)?)?$",
    re.IGNORECASE,
)

# Fallback OCR row pattern when reference range is missing or unparseable
TOLERANT_LAB_ROW_PATTERN = re.compile(
    r"^(?P<test_name>.+?)\s+"
    r"(?P<value>-?\d+(?:[\.:]\d+)?)\s+"
    r"(?P<unit>[a-zA-Z0-9\*\^\/\|°%]+)"
    r"(?:\s+(?P<tail>.+))?$",
    re.IGNORECASE,
)

_SHORT_UNITS = {
    "u", "iu", "l", "ml", "dl", "ul", "fl", "pg", "ng", "mg", "g", "kg",
    "mmol", "meq", "umol", "nmol", "pmol", "sec", "s", "min", "hr", "bpm", "mmhg",
}
_HEADER_MARKERS = (
    "|", "patient", "dob", "birth date", "accession", "lab ref",
    "hospital", "department", "laboratory", "ordering physician",
    "report status", "collection date", "specimen date", "date collected",
)


def _looks_like_unit(unit_str: str) -> bool:
    """Return True if token resembles a lab unit rather than ordinary prose."""
    if any(ch in unit_str for ch in ("/", "*", "^", "|", "°", "%")):
        return True
    return unit_str.lower() in _SHORT_UNITS


def _parse_ocr_lab_line(line_text: str) -> tuple[str, str, float, str, float | None, float | None] | None:
    """Parse an OCR line into (test_name, raw_val_str, val_float, unit_str, ref_low, ref_high)."""
    match = LAB_ROW_PATTERN.match(line_text)
    if match:
        raw_val_str = match.group("value")
        try:
            val_float = float(raw_val_str.replace(":", "."))
        except ValueError:
            return None
        ref_low, ref_high = parse_reference_range(match.group("ref_range"))
        return (
            match.group("test_name").strip(),
            raw_val_str,
            val_float,
            match.group("unit").strip(),
            ref_low,
            ref_high,
        )

    fallback = TOLERANT_LAB_ROW_PATTERN.match(line_text)
    if not fallback:
        return None

    test_name = fallback.group("test_name").strip()
    test_lower = test_name.lower()
    if any(marker in test_lower for marker in _HEADER_MARKERS):
        return None

    unit_str = fallback.group("unit").strip()
    if not _looks_like_unit(unit_str):
        return None

    tail = (fallback.group("tail") or "").strip()
    if tail and not re.match(r"^(?:[\d<>\(\-]|ref\b)", tail, re.IGNORECASE):
        return None

    raw_val_str = fallback.group("value")
    try:
        val_float = float(raw_val_str.replace(":", "."))
    except ValueError:
        return None

    ref_low, ref_high = parse_reference_range(tail) if tail else (None, None)
    return test_name, raw_val_str, val_float, unit_str, ref_low, ref_high

DATE_PATTERN = re.compile(
    r"(?:Collection Date|SPECIMEN DATE|Date Collected|Collection|Specimen|Collected)[:\s]*"
    r"(\d{4}-\d{2}-\d{2})",
    re.IGNORECASE,
)


def parse_collection_date(text: str) -> date | None:
    """Extract specimen collection date in ISO format YYYY-MM-DD from document text."""
    match = DATE_PATTERN.search(text)
    if match:
        try:
            return date.fromisoformat(match.group(1))
        except ValueError:
            pass

    # Fallback: find any ISO date string that appears before DOB
    all_dates = re.findall(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    if all_dates:
        try:
            return date.fromisoformat(all_dates[0])
        except ValueError:
            pass

    return None


def parse_reference_range(ref_str: str) -> tuple[float | None, float | None]:
    """Parse lower and upper bounds from a reference interval string."""
    ref_str = ref_str.strip()
    range_match = re.search(r"(-?\d+(?:\.\d+)?)\s*-\s*(-?\d+(?:\.\d+)?)", ref_str)
    if range_match:
        try:
            return float(range_match.group(1)), float(range_match.group(2))
        except ValueError:
            return None, None

    less_match = re.search(r"<\s*=?\s*(-?\d+(?:\.\d+)?)", ref_str)
    if less_match:
        try:
            return None, float(less_match.group(1))
        except ValueError:
            return None, None

    greater_match = re.search(r">\s*=?\s*(-?\d+(?:\.\d+)?)", ref_str)
    if greater_match:
        try:
            return float(greater_match.group(1)), None
        except ValueError:
            return None, None

    return None, None


def parse_lab_lines_from_page(page, page_number: int, collected_on: date | None) -> list[LabResult]:
    """Parse LabResult items from text lines on a pdfplumber page."""
    labs: list[LabResult] = []
    width = float(page.width)
    height = float(page.height)

    lines = page.extract_text_lines()
    for line in lines:
        line_text = line.get("text", "").strip()
        match = LAB_ROW_PATTERN.match(line_text)
        if not match:
            continue

        test_name = match.group("test_name").strip()
        val_str = match.group("value").replace(":", ".")
        unit_str = match.group("unit").strip()
        ref_str = match.group("ref_range")

        try:
            val_float = float(val_str)
        except ValueError:
            continue

        ref_low, ref_high = parse_reference_range(ref_str)

        # Calculate normalized bounding box [x0, y0, x1, y1] within 0..1
        x0 = max(0.0, min(1.0, round(float(line.get("x0", 0.0)) / width, 4)))
        y0 = max(0.0, min(1.0, round(float(line.get("top", 0.0)) / height, 4)))
        x1 = max(0.0, min(1.0, round(float(line.get("x1", width)) / width, 4)))
        y1 = max(0.0, min(1.0, round(float(line.get("bottom", height)) / height, 4)))
        bbox = [x0, y0, x1, y1] if (x0 < x1 and y0 < y1) else None

        labs.append(
            LabResult(
                test_name=test_name,
                loinc_code=None,
                value=val_float,
                unit=unit_str,
                ref_low=ref_low,
                ref_high=ref_high,
                collected_on=collected_on,
                confidence=1.0,
                source_page=page_number,
                bbox=bbox,
            )
        )

    return labs


def parse_lab_lines_from_ocr_words(
    words: list[dict], page_number: int, collected_on: date | None
) -> tuple[list[LabResult], str]:
    """Parse LabResult items from OCR words grouped by visual line."""
    if not words:
        return [], ""

    # Sort words by vertical position then horizontal position
    sorted_words = sorted(words, key=lambda w: (w.get("top_px", w["bbox"][1]), w.get("left_px", w["bbox"][0])))

    # Group words into visual lines using y-proximity
    lines: list[dict] = []
    for word in sorted_words:
        w_top = word.get("top_px", word["bbox"][1] * 1000.0)
        placed = False
        for line in lines:
            if abs(line["top"] - w_top) <= 25.0:
                line["words"].append(word)
                line["top"] = sum(w.get("top_px", w["bbox"][1] * 1000.0) for w in line["words"]) / len(line["words"])
                placed = True
                break
        if not placed:
            lines.append({"top": w_top, "words": [word]})

    page_line_texts: list[str] = []
    labs: list[LabResult] = []

    for line in lines:
        # Sort words in each line from left to right
        line_words = sorted(line["words"], key=lambda w: w.get("left_px", w["bbox"][0]))
        line_text = " ".join(w["text"] for w in line_words).strip()
        page_line_texts.append(line_text)

        parsed = _parse_ocr_lab_line(line_text)
        if not parsed:
            continue

        test_name, raw_val_str, val_float, unit_str, ref_low, ref_high = parsed
        val_str = raw_val_str.replace(":", ".")
        value_repaired = val_str != raw_val_str

        # Union bounding box of the row words
        union_x0 = max(0.0, min(1.0, min(w["bbox"][0] for w in line_words)))
        union_y0 = max(0.0, min(1.0, min(w["bbox"][1] for w in line_words)))
        union_x1 = max(0.0, min(1.0, max(w["bbox"][2] for w in line_words)))
        union_y1 = max(0.0, min(1.0, max(w["bbox"][3] for w in line_words)))
        bbox = [union_x0, union_y0, union_x1, union_y1] if (union_x0 < union_x1 and union_y0 < union_y1) else None

        # Mean OCR confidence of row words; cap at 0.7 if value characters were repaired
        mean_conf = round(sum(w["confidence"] for w in line_words) / len(line_words), 4)
        if value_repaired:
            mean_conf = min(mean_conf, 0.7)

        labs.append(
            LabResult(
                test_name=test_name,
                loinc_code=None,
                value=val_float,
                unit=unit_str,
                ref_low=ref_low,
                ref_high=ref_high,
                collected_on=collected_on,
                confidence=mean_conf,
                source_page=page_number,
                bbox=bbox,
            )
        )

    return labs, "\n".join(page_line_texts)


def is_lab_report(text: str, labs: list[LabResult]) -> bool:
    """Determine whether document is a lab report."""
    if len(labs) > 0:
        return True
    text_lower = text.lower()
    indicators = ["laboratory", "pathology", "lab report", "test name", "reference range", "result"]
    return sum(1 for ind in indicators if ind in text_lower) >= 2


def parse_digital_pdf(file_path: str) -> ExtractionResult:
    """Read a digital PDF file using pdfplumber and extract structured lab results."""
    path = Path(file_path)
    if not path.exists():
        raise ExtractionError(f"File not found: {file_path}")

    try:
        with pdfplumber.open(path) as pdf:
            pages = pdf.pages
            if not pages:
                raise ExtractionError("PDF has no pages")

            full_text_parts: list[str] = []
            has_text = False
            for p in pages:
                t = p.extract_text() or ""
                full_text_parts.append(t)
                if t.strip():
                    has_text = True

            if not has_text:
                raise ExtractionError("scanned document, OCR not yet supported")

            raw_text = "\n".join(full_text_parts)
            collected_on = parse_collection_date(raw_text)

            all_labs: list[LabResult] = []
            for p_idx, page in enumerate(pages, start=1):
                page_labs = parse_lab_lines_from_page(page, p_idx, collected_on)
                all_labs.extend(page_labs)

            doc_type: DocType = "lab_report" if is_lab_report(raw_text, all_labs) else "other"

            return ExtractionResult(
                doc_type=doc_type,
                labs=all_labs,
                medications=[],
                diagnoses=[],
                raw_text=raw_text,
            )
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError(f"Failed to parse PDF {file_path}: {exc}") from exc
