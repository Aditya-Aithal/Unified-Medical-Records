import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import jiwer
import pdfplumber

from pipeline.extract import extract
from pipeline.normalize import match_loinc_code, standardize_unit
from schemas import ExtractionError, ExtractionResult

ROOT_DIR = Path(__file__).resolve().parent.parent
SYNTHETIC_DIR = ROOT_DIR / "data" / "synthetic"
LOINC_CSV = ROOT_DIR / "data" / "reference" / "loinc_subset.csv"
RESULTS_MD = Path(__file__).resolve().parent / "results.md"

DOC_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
LLM_DOC_TYPES = {"prescription", "discharge_summary"}


def _clean_str(s: str | None) -> str:
    """Normalize string by removing punctuation, lowercasing, and stripping whitespace."""
    if not s:
        return ""
    return re.sub(r"[^\w\s]", "", s).lower().strip()


def _normalize_ocr_text(text: str | None) -> str:
    """Normalize text for OCR CER/WER by collapsing whitespace and lowercasing."""
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip().lower()


def _get_ocr_reference_text(file_path: Path, gt_obj: ExtractionResult) -> tuple[str, str]:
    """Return (normalized_reference_text, source_label) from matching clean PDF or fallback JSON."""
    if "_noisy" in file_path.name:
        pdf_candidate = SYNTHETIC_DIR / f"{file_path.name.split('_noisy')[0]}.pdf"
    else:
        pdf_candidate = file_path.with_suffix(".pdf")

    if pdf_candidate.exists():
        with pdfplumber.open(pdf_candidate) as pdf:
            raw_pdf_text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        if raw_pdf_text.strip():
            return _normalize_ocr_text(raw_pdf_text), "clean_pdf"

    return _normalize_ocr_text(gt_obj.raw_text), "ground_truth_json"


def _has_real_llm_key() -> bool:
    """Return True if a non-placeholder LLM_API_KEY is configured in the environment."""
    key = os.environ.get("LLM_API_KEY", "").strip()
    if not key:
        return False
    lowered = key.lower()
    if lowered.startswith(("placeholder", "your_", "your-", "changeme", "sk-placeholder")):
        return False
    return True


def _load_loinc_reference() -> tuple[set[str], dict[str, str]]:
    """Load canonical LOINC codes and cleaned test name mappings from loinc_subset.csv."""
    codes: set[str] = set()
    name_to_code: dict[str, str] = {}
    if not LOINC_CSV.exists():
        return codes, name_to_code

    with open(LOINC_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            code = row["loinc_code"].strip()
            codes.add(code)
            canonical = row["canonical_name"].strip()
            aliases = [a.strip() for a in row.get("aliases", "").split("|") if a.strip()]
            for label in [canonical, *aliases]:
                cleaned = _clean_str(label)
                if cleaned:
                    name_to_code[cleaned] = code
    return codes, name_to_code


def _is_lab_match(ext_lab, gt_lab) -> bool:
    """Check if extracted lab matches ground-truth lab on normalized name/LOINC, value, and unit."""
    name_matched = False
    if ext_lab.loinc_code and gt_lab.loinc_code and ext_lab.loinc_code == gt_lab.loinc_code:
        name_matched = True

    if not name_matched:
        if _clean_str(ext_lab.test_name) == _clean_str(gt_lab.test_name):
            name_matched = True
        elif ext_lab.test_name and gt_lab.test_name:
            code_ext = match_loinc_code(ext_lab.test_name)
            code_gt = match_loinc_code(gt_lab.test_name)
            if code_ext and code_gt and code_ext == code_gt:
                name_matched = True

    if not name_matched:
        return False

    if abs(ext_lab.value - gt_lab.value) > 0.05:
        return False

    return standardize_unit(ext_lab.unit).lower() == standardize_unit(gt_lab.unit).lower()


def _is_med_match(ext_med, gt_med) -> bool:
    """Check if extracted medication matches ground-truth medication on normalized name and dose."""
    if _clean_str(ext_med.name) != _clean_str(gt_med.name):
        return False
    return _clean_str(ext_med.dose) == _clean_str(gt_med.dose)


def _is_diag_match(ext_diag, gt_diag) -> bool:
    """Check if extracted diagnosis matches ground-truth diagnosis on normalized text."""
    return _clean_str(ext_diag.text) == _clean_str(gt_diag.text)


def calculate_metrics(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    """Calculate Precision, Recall, and F1 given TP, FP, FN."""
    precision = tp / (tp + fp) if (tp + fp) > 0 else (1.0 if (tp + fn) == 0 else 0.0)
    recall = tp / (tp + fn) if (tp + fn) > 0 else (1.0 if (tp + fp) == 0 else 0.0)
    f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
    return precision, recall, f1


def evaluate_set(eval_items: list[dict], category: str) -> dict:
    """Evaluate extraction precision, recall, and F1 for one entity category."""
    total_gt = 0
    total_ext = 0
    total_tp = 0

    for item in eval_items:
        ext_list = getattr(item["extracted"], category, [])
        gt_list = getattr(item["ground_truth"], category, [])

        total_ext += len(ext_list)
        total_gt += len(gt_list)

        matched_gt_indices: set[int] = set()
        for ext_obj in ext_list:
            for idx, gt_obj in enumerate(gt_list):
                if idx in matched_gt_indices:
                    continue
                if category == "labs":
                    match = _is_lab_match(ext_obj, gt_obj)
                elif category == "medications":
                    match = _is_med_match(ext_obj, gt_obj)
                else:
                    match = _is_diag_match(ext_obj, gt_obj)

                if match:
                    total_tp += 1
                    matched_gt_indices.add(idx)
                    break

    fp = total_ext - total_tp
    fn = total_gt - total_tp
    prec, rec, f1 = calculate_metrics(total_tp, fp, fn)
    return {
        "gt": total_gt,
        "extracted": total_ext,
        "tp": total_tp,
        "fp": fp,
        "fn": fn,
        "precision": prec,
        "recall": rec,
        "f1": f1,
    }


def evaluate_loinc_and_confidence(
    eval_items: list[dict],
    csv_codes: set[str],
    name_to_code: dict[str, str],
) -> dict:
    """Compute LOINC mapping accuracy (for tests in loinc_subset.csv) and low-confidence lab share."""
    gt_in_csv = 0
    matched_in_csv = 0
    correct_loinc = 0
    total_ext_labs = 0
    below_threshold_labs = 0

    for item in eval_items:
        ext_labs = item["extracted"].labs
        gt_labs = item["ground_truth"].labs

        for ext_lab in ext_labs:
            total_ext_labs += 1
            if ext_lab.confidence < 0.8:
                below_threshold_labs += 1

        used_ext: set[int] = set()
        for gt_lab in gt_labs:
            expected_code = gt_lab.loinc_code
            if not expected_code:
                expected_code = name_to_code.get(_clean_str(gt_lab.test_name))
            if not expected_code or expected_code not in csv_codes:
                continue

            gt_in_csv += 1
            for idx, ext_lab in enumerate(ext_labs):
                if idx in used_ext:
                    continue
                if _is_lab_match(ext_lab, gt_lab):
                    used_ext.add(idx)
                    matched_in_csv += 1
                    if ext_lab.loinc_code == expected_code:
                        correct_loinc += 1
                    break

    matched_acc = (correct_loinc / matched_in_csv) if matched_in_csv > 0 else None
    e2e_acc = (correct_loinc / gt_in_csv) if gt_in_csv > 0 else None
    low_conf_share = (below_threshold_labs / total_ext_labs) if total_ext_labs > 0 else None

    return {
        "gt_in_csv": gt_in_csv,
        "matched_in_csv": matched_in_csv,
        "correct_loinc": correct_loinc,
        "matched_acc": matched_acc,
        "e2e_acc": e2e_acc,
        "total_ext_labs": total_ext_labs,
        "below_threshold_labs": below_threshold_labs,
        "low_conf_share": low_conf_share,
    }


def evaluate_noisy_confidence_calibration(noisy_records: list[dict]) -> dict:
    """Compute confidence calibration stats (correct vs wrong, <0.8 share, mean conf) on noisy labs."""
    correct_confs: list[float] = []
    wrong_confs: list[float] = []
    total_gt_labs = 0
    total_ext_labs = 0

    for item in noisy_records:
        ext_labs = item["extracted"].labs
        gt_labs = item["ground_truth"].labs
        total_gt_labs += len(gt_labs)
        total_ext_labs += len(ext_labs)

        matched_gt: set[int] = set()
        for ext_lab in ext_labs:
            matched = False
            for idx, gt_lab in enumerate(gt_labs):
                if idx in matched_gt:
                    continue
                if _is_lab_match(ext_lab, gt_lab):
                    matched_gt.add(idx)
                    matched = True
                    break
            if matched:
                correct_confs.append(ext_lab.confidence)
            else:
                wrong_confs.append(ext_lab.confidence)

    correct_below = sum(1 for c in correct_confs if c < 0.8)
    wrong_below = sum(1 for c in wrong_confs if c < 0.8)
    all_confs = correct_confs + wrong_confs
    all_below = correct_below + wrong_below

    return {
        "total_gt": total_gt_labs,
        "total_ext": total_ext_labs,
        "not_extracted": max(0, total_gt_labs - total_ext_labs),
        "unmatched_gt": total_gt_labs - len(correct_confs),
        "correct_count": len(correct_confs),
        "correct_below_08": correct_below,
        "correct_below_share": (correct_below / len(correct_confs)) if correct_confs else None,
        "correct_mean_conf": (sum(correct_confs) / len(correct_confs)) if correct_confs else None,
        "wrong_count": len(wrong_confs),
        "wrong_below_08": wrong_below,
        "wrong_below_share": (wrong_below / len(wrong_confs)) if wrong_confs else None,
        "wrong_mean_conf": (sum(wrong_confs) / len(wrong_confs)) if wrong_confs else None,
        "all_below_08": all_below,
        "all_below_share": (all_below / len(all_confs)) if all_confs else None,
        "all_mean_conf": (sum(all_confs) / len(all_confs)) if all_confs else None,
    }


def _resolve_gt_json(file_path: Path) -> Path | None:
    """Find matching ground-truth JSON file for a synthetic document."""
    direct = file_path.with_suffix(".json")
    if direct.exists():
        return direct
    if "_noisy" in file_path.name:
        stem_clean = file_path.name.split("_noisy")[0]
        fallback = SYNTHETIC_DIR / f"{stem_clean}.json"
        if fallback.exists():
            return fallback
    return None


def _format_metric_row(label_doc: str, label_cat: str, metrics: dict | None, skipped_msg: str = "") -> str:
    """Format a Markdown table row for extraction quality or indicate skipped state."""
    if metrics is None:
        return f"| {label_doc} | {label_cat} | {skipped_msg} | - | - | - | - | - |"
    return (
        f"| {label_doc} | {label_cat} | {metrics['gt']} | {metrics['extracted']} | "
        f"{metrics['tp']} | {metrics['precision']:.3f} | {metrics['recall']:.3f} | {metrics['f1']:.3f} |"
    )


def _format_pct(value: float | None, num: int, den: int) -> str:
    """Format a ratio as percentage with exact fraction, or N/A if denominator is 0."""
    if value is None:
        return "N/A (0 items)"
    return f"{value * 100:.1f}% ({num}/{den})"


def run_evaluation() -> str:
    """Run evaluation across all files in data/synthetic/ and write eval/results.md."""
    run_date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    has_llm_key = _has_real_llm_key()
    csv_codes, name_to_code = _load_loinc_reference()

    all_files = sorted(
        [p for p in SYNTHETIC_DIR.iterdir() if p.is_file() and p.suffix.lower() in DOC_EXTENSIONS],
        key=lambda f: f.name,
    )

    records: list[dict] = []
    ocr_metrics: list[dict] = []
    failures: list[dict] = []
    skipped: list[dict] = []

    print(f"Starting evaluation on {len(all_files)} synthetic files (LLM_API_KEY configured: {has_llm_key})...")

    for f_path in all_files:
        gt_json_path = _resolve_gt_json(f_path)
        if gt_json_path is None:
            failures.append({
                "file": f_path.name,
                "doc_type": "unknown",
                "error": "Missing ground-truth JSON file.",
            })
            continue

        with open(gt_json_path, "r", encoding="utf-8") as f:
            gt_obj = ExtractionResult.model_validate(json.load(f))

        is_noisy = f_path.suffix.lower() in {".png", ".jpg", ".jpeg"} or "_noisy" in f_path.name

        if gt_obj.doc_type in LLM_DOC_TYPES and not has_llm_key:
            skipped.append({
                "file": f_path.name,
                "doc_type": gt_obj.doc_type,
                "reason": "LLM_API_KEY is not set (or uses placeholder value).",
            })
            continue

        failed_reason: str | None = None
        try:
            ext_obj = extract(str(f_path))
        except ExtractionError as err:
            failed_reason = f"ExtractionError: {err}"
            ext_obj = ExtractionResult(
                doc_type=gt_obj.doc_type,
                labs=[],
                medications=[],
                diagnoses=[],
                raw_text="",
            )
        except Exception as err:
            failed_reason = f"{type(err).__name__}: {err}"
            ext_obj = ExtractionResult(
                doc_type=gt_obj.doc_type,
                labs=[],
                medications=[],
                diagnoses=[],
                raw_text="",
            )

        if failed_reason is not None:
            failures.append({
                "file": f_path.name,
                "doc_type": gt_obj.doc_type,
                "error": failed_reason,
            })

        records.append({
            "path": f_path,
            "filename": f_path.name,
            "is_noisy": is_noisy,
            "doc_type": gt_obj.doc_type,
            "extracted": ext_obj,
            "ground_truth": gt_obj,
            "failed": failed_reason is not None,
        })

        if is_noisy:
            ref_text, ref_source = _get_ocr_reference_text(f_path, gt_obj)
            ocr_text = _normalize_ocr_text(ext_obj.raw_text)
            cer_val = jiwer.cer(ref_text, ocr_text) if ref_text else 0.0
            wer_val = jiwer.wer(ref_text, ocr_text) if ref_text else 0.0
            ocr_metrics.append({
                "file": f_path.name,
                "cer": cer_val,
                "wer": wer_val,
                "ref_source": ref_source,
            })

    # File category slices
    clean_records = [r for r in records if not r["is_noisy"]]
    noisy_records = [r for r in records if r["is_noisy"]]

    lab_records = [r for r in records if r["doc_type"] == "lab_report"]
    rx_records = [r for r in records if r["doc_type"] == "prescription"]
    dis_records = [r for r in records if r["doc_type"] == "discharge_summary"]

    clean_lab_records = [r for r in lab_records if not r["is_noisy"]]
    noisy_lab_records = [r for r in lab_records if r["is_noisy"]]

    skipped_rx = [s for s in skipped if s["doc_type"] == "prescription"]
    skipped_dis = [s for s in skipped if s["doc_type"] == "discharge_summary"]

    # 1. OCR quality
    avg_cer = sum(m["cer"] for m in ocr_metrics) / len(ocr_metrics) if ocr_metrics else 0.0
    avg_wer = sum(m["wer"] for m in ocr_metrics) / len(ocr_metrics) if ocr_metrics else 0.0

    # 2. Extraction quality per doc_type, modality, and overall
    lab_doc_labs = evaluate_set(lab_records, "labs") if lab_records else None
    rx_meds = evaluate_set(rx_records, "medications") if rx_records else None
    rx_diags = evaluate_set(rx_records, "diagnoses") if rx_records else None
    dis_labs = evaluate_set(dis_records, "labs") if dis_records else None
    dis_meds = evaluate_set(dis_records, "medications") if dis_records else None
    dis_diags = evaluate_set(dis_records, "diagnoses") if dis_records else None

    clean_labs_m = evaluate_set(clean_records, "labs")
    clean_meds_m = evaluate_set(clean_records, "medications")
    clean_diags_m = evaluate_set(clean_records, "diagnoses")

    noisy_labs_m = evaluate_set(noisy_records, "labs")

    overall_labs = evaluate_set(records, "labs")
    overall_meds = evaluate_set(records, "medications") if (rx_records or dis_records) else None
    overall_diags = evaluate_set(records, "diagnoses") if (rx_records or dis_records) else None

    total_all_gt = overall_labs["gt"] + (overall_meds["gt"] if overall_meds else 0) + (overall_diags["gt"] if overall_diags else 0)
    total_all_tp = overall_labs["tp"] + (overall_meds["tp"] if overall_meds else 0) + (overall_diags["tp"] if overall_diags else 0)
    total_all_ext = overall_labs["extracted"] + (overall_meds["extracted"] if overall_meds else 0) + (overall_diags["extracted"] if overall_diags else 0)
    all_prec, all_rec, all_f1 = calculate_metrics(
        total_all_tp, total_all_ext - total_all_tp, total_all_gt - total_all_tp
    )

    # 3. LOINC mapping accuracy and confidence < 0.8 share
    loinc_clean = evaluate_loinc_and_confidence(clean_lab_records, csv_codes, name_to_code)
    loinc_noisy = evaluate_loinc_and_confidence(noisy_lab_records, csv_codes, name_to_code)
    loinc_overall = evaluate_loinc_and_confidence(records, csv_codes, name_to_code)
    noisy_calib = evaluate_noisy_confidence_calibration(noisy_lab_records)

    # Build Markdown report
    md_lines = [
        "# Evaluation Results",
        "",
        f"**Run Date:** {run_date_str}  ",
        f"**Dataset Directory:** `data/synthetic/` ({len(all_files)} total files discovered)  ",
        f"**LLM_API_KEY Configured:** {'Yes' if has_llm_key else 'No (prescriptions and discharge summaries skipped)'}  ",
        "",
        "> **Reproducibility Note:** Non-LLM evaluation results (lab reports, OCR CER/WER, LOINC mapping accuracy, and confidence distributions) are deterministic across identical runs. LLM-dependent rows (`prescription` and `discharge_summary`) call an external LLM and can vary slightly between runs.",
        "",
        "## File Counts by Category",
        "",
        "| Category | Total Files | Evaluated | Failed (`ExtractionError`/Error) | Skipped (No `LLM_API_KEY`) |",
        "|---|---|---|---|---|",
        f"| `lab_report` (Clean PDFs) | {len(clean_lab_records)} | {len(clean_lab_records)} | {sum(1 for r in clean_lab_records if r['failed'])} | 0 |",
        f"| `lab_report` (Noisy PNGs) | {len(noisy_lab_records)} | {len(noisy_lab_records)} | {sum(1 for r in noisy_lab_records if r['failed'])} | 0 |",
        f"| `prescription` (Clean PDFs) | {len(rx_records) + len(skipped_rx)} | {len(rx_records)} | {sum(1 for r in rx_records if r['failed'])} | {len(skipped_rx)} |",
        f"| `discharge_summary` (Clean PDFs) | {len(dis_records) + len(skipped_dis)} | {len(dis_records)} | {sum(1 for r in dis_records if r['failed'])} | {len(skipped_dis)} |",
        f"| **Total** | **{len(all_files)}** | **{len(records)}** | **{len(failures)}** | **{len(skipped)}** |",
        "",
        "---",
        "",
        "## 1. OCR Quality (Noisy Image Set)",
        "",
        f"Evaluated on {len(ocr_metrics)} noisy raster images using `jiwer` against the **matching clean PDF text layer** extracted with `pdfplumber` (whitespace collapsed and lowercased). Using the clean PDF text layer avoids penalising OCR for synthetic hospital headers, column order, or punctuation differences present in the simplified JSON `raw_text` summary strings.",
        "",
        "| File | Character Error Rate (CER) | Word Error Rate (WER) | Reference Source |",
        "|---|---|---|---|",
    ]

    for m in ocr_metrics:
        md_lines.append(f"| `{m['file']}` | {m['cer']:.4f} | {m['wer']:.4f} | `{m['ref_source']}` |")

    md_lines.extend([
        f"| **Average** | **{avg_cer:.4f}** | **{avg_wer:.4f}** | - |",
        "",
        "---",
        "",
        "## 2. Extraction Quality by Document Type",
        "",
        "Matching criteria:  ",
        "- **Lab Result:** Normalised test name (or matching LOINC code), numeric value (tolerance `0.05`), and standardized unit match.  ",
        "- **Medication:** Normalised name and normalised dose match.  ",
        "- **Diagnosis:** Normalised text match.  ",
        "",
        "| Document Type | Category | Ground Truth | Extracted | True Positives (TP) | Precision | Recall | F1 Score |",
        "|---|---|---|---|---|---|---|---|",
        _format_metric_row("`lab_report` (All)", "Labs", lab_doc_labs),
        _format_metric_row("`prescription`", "Medications", rx_meds, f"Skipped ({len(skipped_rx)} files, no `LLM_API_KEY`)"),
        _format_metric_row("`prescription`", "Diagnoses", rx_diags, f"Skipped ({len(skipped_rx)} files, no `LLM_API_KEY`)"),
        _format_metric_row("`discharge_summary`", "Medications", dis_meds, f"Skipped ({len(skipped_dis)} files, no `LLM_API_KEY`)"),
        _format_metric_row("`discharge_summary`", "Diagnoses", dis_diags, f"Skipped ({len(skipped_dis)} files, no `LLM_API_KEY`)"),
        _format_metric_row("`discharge_summary`", "Labs", dis_labs, f"Skipped ({len(skipped_dis)} files, no `LLM_API_KEY`)"),
        "",
        "---",
        "",
        "## 3. Clean Digital PDFs vs Noisy Scanned Images",
        "",
        "| Input Modality | Category | Ground Truth | Extracted | TP | Precision | Recall | F1 Score |",
        "|---|---|---|---|---|---|---|---|",
        _format_metric_row("Clean Digital PDFs", "Labs", clean_labs_m),
        _format_metric_row(
            "Clean Digital PDFs",
            "Medications",
            clean_meds_m if (rx_records or dis_records) else None,
            "Skipped (LLM files skipped)",
        ),
        _format_metric_row(
            "Clean Digital PDFs",
            "Diagnoses",
            clean_diags_m if (rx_records or dis_records) else None,
            "Skipped (LLM files skipped)",
        ),
        _format_metric_row("Noisy Rasterized Images", "Labs", noisy_labs_m),
        "",
        "---",
        "",
        "## 4. Overall Performance Summary (Evaluated Files)",
        "",
        "| Category | Ground Truth Items | Extracted Items | True Positives | Precision | Recall | F1 Score |",
        "|---|---|---|---|---|---|---|",
        _format_metric_row("**Labs**", "All evaluated", overall_labs).replace("| All evaluated ", ""),
    ])

    # Format overall table rows cleanly (7 columns)
    md_lines.pop()  # replace line above with 7-column format
    md_lines.append(
        f"| **Labs** | {overall_labs['gt']} | {overall_labs['extracted']} | {overall_labs['tp']} | "
        f"{overall_labs['precision']:.3f} | {overall_labs['recall']:.3f} | {overall_labs['f1']:.3f} |"
    )
    if overall_meds is not None:
        md_lines.append(
            f"| **Medications** | {overall_meds['gt']} | {overall_meds['extracted']} | {overall_meds['tp']} | "
            f"{overall_meds['precision']:.3f} | {overall_meds['recall']:.3f} | {overall_meds['f1']:.3f} |"
        )
    else:
        md_lines.append("| **Medications** | Skipped (`LLM_API_KEY` not set) | - | - | - | - | - |")

    if overall_diags is not None:
        md_lines.append(
            f"| **Diagnoses** | {overall_diags['gt']} | {overall_diags['extracted']} | {overall_diags['tp']} | "
            f"{overall_diags['precision']:.3f} | {overall_diags['recall']:.3f} | {overall_diags['f1']:.3f} |"
        )
    else:
        md_lines.append("| **Diagnoses** | Skipped (`LLM_API_KEY` not set) | - | - | - | - | - |")

    md_lines.extend([
        f"| **Combined Overall (Evaluated)** | **{total_all_gt}** | **{total_all_ext}** | **{total_all_tp}** | **{all_prec:.3f}** | **{all_rec:.3f}** | **{all_f1:.3f}** |",
        "",
        "---",
        "",
        "## 5. LOINC Mapping Accuracy & Low-Confidence Lab Share",
        "",
        "- **LOINC Mapping Accuracy (Matched Labs):** Share of matched labs whose test is in `data/reference/loinc_subset.csv` that received the exact `loinc_code`.  ",
        "- **LOINC Mapping Accuracy (All GT in CSV):** End-to-end share of all ground-truth labs in `loinc_subset.csv` recovered with the exact `loinc_code`.  ",
        "- **Flagged Below 0.8 Confidence:** Share of extracted labs with `confidence < 0.8` (routed to the clinical review queue).  ",
        "",
        "| Slice | LOINC Accuracy (Matched in CSV) | LOINC Accuracy (All GT in CSV) | Labs Flagged `< 0.8` Confidence |",
        "|---|---|---|---|",
        f"| Clean Digital PDFs (`lab_report`) | {_format_pct(loinc_clean['matched_acc'], loinc_clean['correct_loinc'], loinc_clean['matched_in_csv'])} | {_format_pct(loinc_clean['e2e_acc'], loinc_clean['correct_loinc'], loinc_clean['gt_in_csv'])} | {_format_pct(loinc_clean['low_conf_share'], loinc_clean['below_threshold_labs'], loinc_clean['total_ext_labs'])} |",
        f"| Noisy Rasterized Images (`lab_report`) | {_format_pct(loinc_noisy['matched_acc'], loinc_noisy['correct_loinc'], loinc_noisy['matched_in_csv'])} | {_format_pct(loinc_noisy['e2e_acc'], loinc_noisy['correct_loinc'], loinc_noisy['gt_in_csv'])} | {_format_pct(loinc_noisy['low_conf_share'], loinc_noisy['below_threshold_labs'], loinc_noisy['total_ext_labs'])} |",
        f"| **Overall Evaluated** | **{_format_pct(loinc_overall['matched_acc'], loinc_overall['correct_loinc'], loinc_overall['matched_in_csv'])}** | **{_format_pct(loinc_overall['e2e_acc'], loinc_overall['correct_loinc'], loinc_overall['gt_in_csv'])}** | **{_format_pct(loinc_overall['low_conf_share'], loinc_overall['below_threshold_labs'], loinc_overall['total_ext_labs'])}** |",
    ])

    mean_correct_str = f"{noisy_calib['correct_mean_conf']:.4f}" if noisy_calib['correct_mean_conf'] is not None else "N/A"
    mean_wrong_str = f"{noisy_calib['wrong_mean_conf']:.4f}" if noisy_calib['wrong_mean_conf'] is not None else "N/A"
    mean_all_str = f"{noisy_calib['all_mean_conf']:.4f}" if noisy_calib['all_mean_conf'] is not None else "N/A"

    md_lines.extend([
        "",
        "---",
        "",
        "## 6. Confidence Calibration (Noisy Images)",
        "",
        f"Across {len(noisy_lab_records)} noisy image files (`{noisy_calib['total_gt']}` ground-truth labs): `{noisy_calib['total_ext']}` labs were extracted (`{noisy_calib['correct_count']}` correct, `{noisy_calib['wrong_count']}` wrong) and **`{noisy_calib['not_extracted']}` ground-truth labs were not extracted at all** (`{noisy_calib['unmatched_gt']}` unmatched ground-truth labs total when including rows extracted with wrong fields).",
        "",
        "| Extracted Lab Group | Count | Below `0.8` Confidence | Share `< 0.8` | Mean Confidence |",
        "|---|---|---|---|---|",
        f"| **Correct (TP)** | {noisy_calib['correct_count']} | {noisy_calib['correct_below_08']} | {_format_pct(noisy_calib['correct_below_share'], noisy_calib['correct_below_08'], noisy_calib['correct_count'])} | {mean_correct_str} |",
        f"| **Wrong (FP)** | {noisy_calib['wrong_count']} | {noisy_calib['wrong_below_08']} | {_format_pct(noisy_calib['wrong_below_share'], noisy_calib['wrong_below_08'], noisy_calib['wrong_count'])} | {mean_wrong_str} |",
        f"| **All Extracted** | **{noisy_calib['total_ext']}** | **{noisy_calib['all_below_08']}** | **{_format_pct(noisy_calib['all_below_share'], noisy_calib['all_below_08'], noisy_calib['total_ext'])}** | **{mean_all_str}** |",
        "",
        "---",
        "",
        "## 7. Extraction Failures",
        "",
    ])

    if not failures:
        md_lines.append("None (`0` extraction failures).")
    else:
        md_lines.extend([
            "| File | Document Type | Error |",
            "|---|---|---|",
        ])
        for fail in failures:
            md_lines.append(f"| `{fail['file']}` | `{fail['doc_type']}` | {fail['error']} |")

    md_lines.extend([
        "",
        "---",
        "",
        "## 8. Skipped Files",
        "",
    ])

    if not skipped:
        md_lines.append("None (`0` files skipped).")
    else:
        md_lines.append(
            f"{len(skipped)} files (`{len(skipped_rx)}` prescriptions and `{len(skipped_dis)}` discharge summaries) "
            "were skipped because `LLM_API_KEY` is not configured with a live API key in the environment:"
        )
        md_lines.append("")
        for s in skipped:
            md_lines.append(f"- `{s['file']}` (`{s['doc_type']}`): {s['reason']}")

    md_lines.append("")

    report_content = "\n".join(md_lines)
    with open(RESULTS_MD, "w", encoding="utf-8") as f:
        f.write(report_content)

    print(f"Evaluation complete. Results written to {RESULTS_MD}.")
    return report_content


if __name__ == "__main__":
    run_evaluation()
