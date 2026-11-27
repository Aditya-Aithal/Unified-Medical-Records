import json
from pathlib import Path
import pytest
from pipeline.normalize import (
    match_loinc_code,
    standardize_unit,
    normalize_lab_result,
    normalize_extraction_result,
)
from schemas import LabResult, ExtractionResult

SYNTHETIC_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "synthetic"


def test_hemoglobin_variants_map_to_same_loinc():
    """Verify HGB, Hb, Haemoglobin, and Hemoglobin all map to the exact same loinc_code (718-7)."""
    expected_code = "718-7"
    variants = ["HGB", "Hb", "Haemoglobin", "Hemoglobin", "hgb", "hb", "HEMOGLOBIN"]
    for variant in variants:
        code = match_loinc_code(variant)
        assert code == expected_code, f"Failed for {variant}: expected {expected_code}, got {code}"


def test_nonsense_name_maps_to_none():
    """Verify nonsense, unmapped, or low-scoring names map to None."""
    nonsense_names = ["xyz_nonsense", "completely_random_marker", "12345", "Unknown Marker"]
    for name in nonsense_names:
        code = match_loinc_code(name)
        assert code is None, f"Expected None for {name}, got {code}"


def test_score_threshold_below_90_maps_to_none():
    """Verify that matches below the minimum score threshold of 90 return None."""
    low_score_name = "Hemo"  # Partial substring, ratio score is well below 90
    code = match_loinc_code(low_score_name, min_score=90.0)
    assert code is None, f"Expected None for {low_score_name}, got {code}"


def test_unit_standardization():
    """Verify standardisation of raw unit strings via unit_map.csv."""
    assert standardize_unit("gm/dl") == "g/dL"
    assert standardize_unit("gm/dL") == "g/dL"
    assert standardize_unit("g/dl") == "g/dL"
    assert standardize_unit("g/dL") == "g/dL"

    assert standardize_unit("K/uL") == "10*3/uL"
    assert standardize_unit("10^3/uL") == "10*3/uL"
    assert standardize_unit("k/uL") == "10*3/uL"

    assert standardize_unit("mIU/L") == "uIU/mL"
    assert standardize_unit("uIU/ml") == "uIU/mL"
    assert standardize_unit("mEq/L") == "mmol/L"

    # Unmapped units remain unchanged
    assert standardize_unit("unmapped_unit") == "unmapped_unit"
    assert standardize_unit("custom_unit/xyz") == "custom_unit/xyz"


def test_values_are_not_converted_between_units():
    """Verify numeric values are never changed or converted during normalisation."""
    lab = LabResult(
        test_name="Hemoglobin",
        value=13.5,
        unit="gm/dl",
        confidence=1.0,
        source_page=1,
    )
    normalized = normalize_lab_result(lab)
    assert normalized.value == 13.5
    assert normalized.unit == "g/dL"
    assert normalized.loinc_code == "718-7"


def test_all_synthetic_labs_get_correct_loinc_codes():
    """Verify every lab in the synthetic set whose test is in the CSV gets the correct loinc_code."""
    json_files = sorted([p for p in SYNTHETIC_DIR.glob("lab_*.json") if "noisy" not in p.name])
    assert len(json_files) == 20, f"Expected 20 synthetic lab JSON files, found {len(json_files)}"

    total_tested = 0
    for json_path in json_files:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for expected_lab in data["labs"]:
            total_tested += 1
            code = match_loinc_code(expected_lab["test_name"])
            assert code == expected_lab["loinc_code"], (
                f"Mismatch in {json_path.name} for {expected_lab['test_name']}: "
                f"got {code}, expected {expected_lab['loinc_code']}"
            )

    assert total_tested > 150, f"Expected at least 150 labs tested, got {total_tested}"
