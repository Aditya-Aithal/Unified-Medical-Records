from datetime import date
from typing import Literal
from pydantic import BaseModel, Field

DocType = Literal["lab_report", "prescription", "discharge_summary", "other"]


class ExtractionError(Exception):
    """Raised by extract() when a document cannot be processed."""


class LabResult(BaseModel):
    test_name: str                      # as printed, e.g. "HGB"
    loinc_code: str | None = None       # from reference CSV, else None
    value: float
    unit: str                           # standardised where known, else as printed
    ref_low: float | None = None
    ref_high: float | None = None
    collected_on: date | None = None
    confidence: float = Field(ge=0, le=1)
    source_page: int = Field(ge=1)
    bbox: list[float] | None = None     # [x0, y0, x1, y1], normalised 0..1


class Medication(BaseModel):
    name: str
    dose: str | None = None             # e.g. "500 mg"
    frequency: str | None = None        # e.g. "twice daily"
    duration: str | None = None         # e.g. "5 days"
    prescribed_on: date | None = None
    confidence: float = Field(ge=0, le=1)
    source_page: int = Field(ge=1)
    bbox: list[float] | None = None


class Diagnosis(BaseModel):
    text: str
    icd10_code: str | None = None
    recorded_on: date | None = None
    confidence: float = Field(ge=0, le=1)
    source_page: int = Field(ge=1)
    bbox: list[float] | None = None


class ExtractionResult(BaseModel):
    doc_type: DocType
    labs: list[LabResult] = []
    medications: list[Medication] = []
    diagnoses: list[Diagnosis] = []
    raw_text: str
