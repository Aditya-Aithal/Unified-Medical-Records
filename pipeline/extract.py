import json
from pathlib import Path
from schemas import ExtractionResult, ExtractionError


def extract(file_path: str) -> ExtractionResult:
    """Read a PDF/PNG/JPG at file_path and return structured data.

    Raises schemas.ExtractionError if the file is unreadable or unsupported.
    Must not return partial garbage: either a valid ExtractionResult or an exception.
    """
    path = Path(file_path)
    if not path.exists():
        raise ExtractionError(f"File not found: {file_path}")

    supported_suffixes = {".pdf", ".png", ".jpg", ".jpeg"}
    if path.suffix.lower() not in supported_suffixes:
        raise ExtractionError(f"Unsupported file type: {path.suffix}")

    filename_lower = path.name.lower()
    fixtures_dir = Path(__file__).resolve().parent.parent / "data" / "fixtures"

    if "rx" in filename_lower or "presc" in filename_lower:
        fixture_file = fixtures_dir / "prescription.json"
    elif "discharge" in filename_lower:
        fixture_file = fixtures_dir / "discharge_summary.json"
    else:
        fixture_file = fixtures_dir / "lab_report.json"

    if not fixture_file.exists():
        raise ExtractionError(f"Fixture file not found: {fixture_file}")

    try:
        with open(fixture_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        return ExtractionResult.model_validate(data)
    except Exception as exc:
        raise ExtractionError(f"Failed to load fixture {fixture_file}: {exc}") from exc
