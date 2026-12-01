import csv
from pathlib import Path
import re
from rapidfuzz import fuzz, process
from schemas import ExtractionResult, LabResult

REFERENCE_DIR = Path(__file__).resolve().parent.parent / "data" / "reference"
LOINC_CSV = REFERENCE_DIR / "loinc_subset.csv"
UNIT_CSV = REFERENCE_DIR / "unit_map.csv"

# Global module caches loaded once
_LOINC_TARGET_MAP: dict[str, str] = {}
_LOINC_CHOICES: list[str] = []
_UNIT_MAP: dict[str, str] = {}
_INITIALIZED: bool = False


def _clean_text(s: str) -> str:
    """Strip punctuation and lowercase for fuzzy matching."""
    return re.sub(r"[^\w\s]", "", s).lower().strip()


def _load_reference_data():
    """Load reference CSVs once into memory."""
    global _LOINC_TARGET_MAP, _LOINC_CHOICES, _UNIT_MAP, _INITIALIZED
    if _INITIALIZED:
        return

    # 1. Load LOINC subset
    if LOINC_CSV.exists():
        with open(LOINC_CSV, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                code = row["loinc_code"].strip()
                canonical = row["canonical_name"].strip()
                aliases = [a.strip() for a in row.get("aliases", "").split("|") if a.strip()]

                for target in [canonical] + aliases:
                    cleaned = _clean_text(target)
                    if cleaned:
                        _LOINC_TARGET_MAP[cleaned] = code

        _LOINC_CHOICES = list(_LOINC_TARGET_MAP.keys())

    # 2. Load Unit Map
    if UNIT_CSV.exists():
        with open(UNIT_CSV, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                raw_u = row["raw_unit"].strip()
                std_u = row["standard_unit"].strip()
                _UNIT_MAP[raw_u] = std_u
                _UNIT_MAP[raw_u.lower()] = std_u

    _INITIALIZED = True


# Initialize immediately upon module import
_load_reference_data()


def match_loinc_code(test_name: str, min_score: float = 90.0) -> str | None:
    """Match a lab test name to a LOINC code using rapidfuzz against canonical names and aliases.

    Uses a minimum score of 90. Below the threshold, returns None. Never invents a code.
    """
    _load_reference_data()
    cleaned = _clean_text(test_name)
    if not cleaned or not _LOINC_CHOICES:
        return None

    # Exact match check first
    if cleaned in _LOINC_TARGET_MAP:
        return _LOINC_TARGET_MAP[cleaned]

    # Fuzzy matching using ratio and token_sort_ratio
    match_ratio = process.extractOne(cleaned, _LOINC_CHOICES, scorer=fuzz.ratio)
    match_sort = process.extractOne(cleaned, _LOINC_CHOICES, scorer=fuzz.token_sort_ratio)

    score_ratio = match_ratio[1] if match_ratio else 0.0
    score_sort = match_sort[1] if match_sort else 0.0

    best_match = match_ratio if score_ratio >= score_sort else match_sort
    if best_match and best_match[1] >= min_score:
        return _LOINC_TARGET_MAP[best_match[0]]

    return None


def standardize_unit(raw_unit: str) -> str:
    """Standardize unit string using unit_map.csv.

    Leaves unmapped units unchanged. Does not alter numeric values.
    """
    _load_reference_data()
    trimmed = raw_unit.strip()
    if trimmed in _UNIT_MAP:
        return _UNIT_MAP[trimmed]
    if trimmed.lower() in _UNIT_MAP:
        return _UNIT_MAP[trimmed.lower()]
    return raw_unit


# Explicit conservative table of observed OCR single-character unit confusions.
# Repaired units always trigger the <= 0.7 confidence cap on the OCR path.
_OCR_UNIT_REPAIRS: dict[str, str] = {
    "ulU/mL": "uIU/mL",
    "ulU/ml": "uIU/mL",
    "1043/uL": "10*3/uL",
    "103/uL": "10*3/uL",
    "10°3/uL": "10*3/uL",
    "u/|": "U/L",
}


def is_known_unit(unit: str) -> bool:
    """Return True if unit matches an entry in data/reference/unit_map.csv."""
    _load_reference_data()
    trimmed = unit.strip()
    return trimmed in _UNIT_MAP or trimmed.lower() in _UNIT_MAP


def normalize_lab_result(lab: LabResult, ocr_path: bool = False) -> LabResult:
    """Normalize a single LabResult's loinc_code and unit."""
    matched_loinc = match_loinc_code(lab.test_name)
    raw_unit = lab.unit.strip()
    unit_repaired = False

    if ocr_path and raw_unit in _OCR_UNIT_REPAIRS:
        std_unit = standardize_unit(_OCR_UNIT_REPAIRS[raw_unit])
        unit_repaired = True
    else:
        std_unit = standardize_unit(lab.unit)

    conf = lab.confidence

    # Confidence honesty rule: OCR-path labs whose unit was OCR-repaired or
    # is not in unit_map.csv after normalisation are capped at 0.7.
    if ocr_path and (unit_repaired or not is_known_unit(std_unit)):
        conf = min(conf, 0.7)

    return lab.model_copy(update={
        "loinc_code": matched_loinc,
        "unit": std_unit,
        "confidence": conf,
    })


def normalize_extraction_result(result: ExtractionResult, ocr_path: bool = False) -> ExtractionResult:
    """Normalize all lab results inside an ExtractionResult."""
    if not result.labs:
        return result

    normalized_labs = [normalize_lab_result(lab, ocr_path=ocr_path) for lab in result.labs]
    return result.model_copy(update={"labs": normalized_labs})
