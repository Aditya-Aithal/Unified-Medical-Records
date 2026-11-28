from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import jiwer

from pipeline.extract import extract
from pipeline.normalize import match_loinc_code, standardize_unit
from schemas import ExtractionError, ExtractionResult

SYNTHETIC_DIR = Path(__file__).resolve().parent.parent / "data" / "synthetic"
RESULTS_MD = Path(__file__).resolve().parent / "results.md"


def _clean_str(s: str | None) -> str:
    """Normalize string by removing punctuation, lowercasing, and stripping whitespace."""
    if not s:
        return ""
    return re.sub(r"[^\w\s]", "", s).lower().strip()


def _is_lab_match(ext_lab, gt_lab) -> bool:
    """Check if extracted lab matches ground-truth lab on normalized name/LOINC, value, and unit."""
    # 1. Name or LOINC match
    name_matched = False
    if ext_lab.loinc_code and gt_lab.loinc_code:
        if ext_lab.loinc_code == gt_lab.loinc_code:
            name_matched = True

    if not name_matched:
        ext_clean = _clean_str(ext_lab.test_name)
        gt_clean = _clean_str(gt_lab.test_name)
        if ext_clean == gt_clean:
            name_matched = True
        elif ext_lab.test_name and gt_lab.test_name:
            code_ext = match_loinc_code(ext_lab.test_name)
            code_gt = match_loinc_code(gt_lab.test_name)
            if code_ext and code_gt and code_ext == code_gt:
                name_matched = True

    if not name_matched:
        return False

    # 2. Value match (within tolerance)
    if abs(ext_lab.value - gt_lab.value) > 0.05:
        return False

    # 3. Unit match (standardized)
    std_ext_unit = standardize_unit(ext_lab.unit).lower()
    std_gt_unit = standardize_unit(gt_lab.unit).lower()
    return std_ext_unit == std_gt_unit


def _is_med_match(ext_med, gt_med) -> bool:
    """Check if extracted medication matches ground-truth medication on normalized name and dose."""
    name_ext = _clean_str(ext_med.name)
    name_gt = _clean_str(gt_med.name)
    if name_ext != name_gt:
        return False

    dose_ext = _clean_str(ext_med.dose)
    dose_gt = _clean_str(gt_med.dose)
    return dose_ext == dose_gt


def _is_diag_match(ext_diag, gt_diag) -> bool:
    """Check if extracted diagnosis matches ground-truth diagnosis on normalized text."""
    text_ext = _clean_str(ext_diag.text)
    text_gt = _clean_str(gt_diag.text)
    return text_ext == text_gt


def calculate_metrics(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    """Calculate Precision, Recall, and F1 given TP, FP, FN."""
    precision = tp / (tp + fp) if (tp + fp) > 0 else (1.0 if (tp + fn) == 0 else 0.0)
    recall = tp / (tp + fn) if (tp + fn) > 0 else (1.0 if (tp + fp) == 0 else 0.0)
    f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
    return precision, recall, f1


def evaluate_set(eval_items: list[dict], category: str) -> dict:
    """Evaluate extraction accuracy for a specific category (labs, medications, diagnoses)."""
    total_gt = 0
    total_ext = 0
    total_tp = 0

    for item in eval_items:
        ext_list = getattr(item["extracted"], category, [])
        gt_list = getattr(item["ground_truth"], category, [])

        total_ext += len(ext_list)
        total_gt += len(gt_list)

        matched_gt_indices = set()
        for ext_obj in ext_list:
            for idx, gt_obj in enumerate(gt_list):
                if idx in matched_gt_indices:
                    continue
                match = False
                if category == "labs":
                    match = _is_lab_match(ext_obj, gt_obj)
                elif category == "medications":
                    match = _is_med_match(ext_obj, gt_obj)
                elif category == "diagnoses":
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


def run_evaluation() -> str:
    """Run full evaluation across synthetic documents and write results.md."""
    run_date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    # Discover all synthetic evaluation input files
    pdf_files = sorted(list(SYNTHETIC_DIR.glob("*.pdf")))
    png_files = sorted(list(SYNTHETIC_DIR.glob("*.png")))
    all_files = sorted(pdf_files + png_files, key=lambda f: f.name)

    records: list[dict] = []
    ocr_metrics: list[dict] = []

    print(f"Starting evaluation on {len(all_files)} synthetic files...")

    for f_path in all_files:
        # Determine ground-truth JSON path
        base_name = f_path.name
        if "_noisy" in base_name:
            stem_clean = base_name.split("_noisy")[0]
            gt_json_path = SYNTHETIC_DIR / f"{stem_clean}.json"
        else:
            gt_json_path = f_path.with_suffix(".json")

        if not gt_json_path.exists():
            continue

        with open(gt_json_path, "r", encoding="utf-8") as f:
            gt_obj = ExtractionResult.model_validate(json.load(f))

        try:
            ext_obj = extract(str(f_path))
        except (ExtractionError, ValueError, RuntimeError) as err:
            # Handle cases where LLM key is unconfigured without aborting evaluation
            ext_obj = ExtractionResult(
                doc_type="other",
                labs=[],
                medications=[],
                diagnoses=[],
                raw_text="",
            )

        is_noisy = "_noisy" in f_path.name
        records.append({
            "path": f_path,
            "filename": f_path.name,
            "is_noisy": is_noisy,
            "doc_type": gt_obj.doc_type,
            "extracted": ext_obj,
            "ground_truth": gt_obj,
        })

        # Calculate OCR quality on noisy images
        if is_noisy:
            gt_text = gt_obj.raw_text.strip()
            ocr_text = ext_obj.raw_text.strip()
            cer_val = jiwer.cer(gt_text, ocr_text) if gt_text else 0.0
            wer_val = jiwer.wer(gt_text, ocr_text) if gt_text else 0.0
            ocr_metrics.append({
                "file": f_path.name,
                "cer": cer_val,
                "wer": wer_val,
            })

    # Breakdowns
    clean_records = [r for r in records if not r["is_noisy"]]
    noisy_records = [r for r in records if r["is_noisy"]]

    lab_records = [r for r in records if r["doc_type"] == "lab_report"]
    rx_records = [r for r in records if r["doc_type"] == "prescription"]
    dis_records = [r for r in records if r["doc_type"] == "discharge_summary"]

    # 1. OCR Metrics Summary
    avg_cer = sum(m["cer"] for m in ocr_metrics) / len(ocr_metrics) if ocr_metrics else 0.0
    avg_wer = sum(m["wer"] for m in ocr_metrics) / len(ocr_metrics) if ocr_metrics else 0.0

    # 2. Category Metrics
    clean_labs = evaluate_set(clean_records, "labs")
    noisy_labs = evaluate_set(noisy_records, "labs")
    overall_labs = evaluate_set(records, "labs")

    rx_meds = evaluate_set(rx_records, "medications")
    rx_diags = evaluate_set(rx_records, "diagnoses")

    dis_meds = evaluate_set(dis_records, "medications")
    dis_diags = evaluate_set(dis_records, "diagnoses")
    dis_labs = evaluate_set(dis_records, "labs")

    overall_meds = evaluate_set(records, "medications")
    overall_diags = evaluate_set(records, "diagnoses")

    # Overall Combined
    total_all_gt = overall_labs["gt"] + overall_meds["gt"] + overall_diags["gt"]
    total_all_tp = overall_labs["tp"] + overall_meds["tp"] + overall_diags["tp"]
    total_all_ext = overall_labs["extracted"] + overall_meds["extracted"] + overall_diags["extracted"]
    all_prec, all_rec, all_f1 = calculate_metrics(
        total_all_tp, total_all_ext - total_all_tp, total_all_gt - total_all_tp
    )

    # Build Markdown Content
    md_lines = [
        "# Evaluation Results",
        "",
        f"**Run Date:** {run_date_str}  ",
        f"**Dataset:** Synthetic Documents in `data/synthetic/` ({len(records)} total files evaluated)  ",
        "",
        "---",
        "",
        "## 1. OCR Quality (Noisy Image Set)",
        "",
        "Evaluated on 10 rasterized noisy PNG images (rotated $\\pm 3^\\circ$, Gaussian noise, slight blur) versus ground-truth text using `jiwer`.",
        "",
        "| File | Character Error Rate (CER) | Word Error Rate (WER) |",
        "|---|---|---|",
    ]

    for m in ocr_metrics:
        md_lines.append(f"| `{m['file']}` | {m['cer']:.4f} | {m['wer']:.4f} |")

    md_lines.extend([
        f"| **Average** | **{avg_cer:.4f}** | **{avg_wer:.4f}** |",
        "",
        "---",
        "",
        "## 2. Extraction Quality by Document Type",
        "",
        "Matching criteria:  ",
        "- **Lab Result:** Normalised test name (or matching LOINC code), value (within 0.05), and standardized unit match.  ",
        "- **Medication:** Normalised name and dose match.  ",
        "- **Diagnosis:** Normalised text match.  ",
        "",
        "| Document Type | Category | Ground Truth | Extracted | True Positives (TP) | Precision | Recall | F1 Score |",
        "|---|---|---|---|---|---|---|---|",
        f"| Lab Reports (All) | Labs | {overall_labs['gt']} | {overall_labs['extracted']} | {overall_labs['tp']} | {overall_labs['precision']:.3f} | {overall_labs['recall']:.3f} | {overall_labs['f1']:.3f} |",
        f"| Prescriptions | Medications | {rx_meds['gt']} | {rx_meds['extracted']} | {rx_meds['tp']} | {rx_meds['precision']:.3f} | {rx_meds['recall']:.3f} | {rx_meds['f1']:.3f} |",
        f"| Prescriptions | Diagnoses | {rx_diags['gt']} | {rx_diags['extracted']} | {rx_diags['tp']} | {rx_diags['precision']:.3f} | {rx_diags['recall']:.3f} | {rx_diags['f1']:.3f} |",
        f"| Discharge Summaries | Medications | {dis_meds['gt']} | {dis_meds['extracted']} | {dis_meds['tp']} | {dis_meds['precision']:.3f} | {dis_meds['recall']:.3f} | {dis_meds['f1']:.3f} |",
        f"| Discharge Summaries | Diagnoses | {dis_diags['gt']} | {dis_diags['extracted']} | {dis_diags['tp']} | {dis_diags['precision']:.3f} | {dis_diags['recall']:.3f} | {dis_diags['f1']:.3f} |",
        f"| Discharge Summaries | Labs | {dis_labs['gt']} | {dis_labs['extracted']} | {dis_labs['tp']} | {dis_labs['precision']:.3f} | {dis_labs['recall']:.3f} | {dis_labs['f1']:.3f} |",
        "",
        "---",
        "",
        "## 3. Clean Digital PDFs vs Noisy Scanned Images",
        "",
        "Comparison of extraction performance on clean digital lab reports versus degraded noisy scans:",
        "",
        "| Input Modality | Category | Ground Truth | Extracted | TP | Precision | Recall | F1 Score |",
        "|---|---|---|---|---|---|---|---|",
        f"| Clean Digital PDFs | Labs | {clean_labs['gt']} | {clean_labs['extracted']} | {clean_labs['tp']} | {clean_labs['precision']:.3f} | {clean_labs['recall']:.3f} | {clean_labs['f1']:.3f} |",
        f"| Noisy Rasterized Images | Labs | {noisy_labs['gt']} | {noisy_labs['extracted']} | {noisy_labs['tp']} | {noisy_labs['precision']:.3f} | {noisy_labs['recall']:.3f} | {noisy_labs['f1']:.3f} |",
        "",
        "---",
        "",
        "## 4. Overall Performance Summary",
        "",
        "| Category | Ground Truth Items | Extracted Items | True Positives | Precision | Recall | F1 Score |",
        "|---|---|---|---|---|---|---|",
        f"| **Labs** | {overall_labs['gt']} | {overall_labs['extracted']} | {overall_labs['tp']} | {overall_labs['precision']:.3f} | {overall_labs['recall']:.3f} | {overall_labs['f1']:.3f} |",
        f"| **Medications** | {overall_meds['gt']} | {overall_meds['extracted']} | {overall_meds['tp']} | {overall_meds['precision']:.3f} | {overall_meds['recall']:.3f} | {overall_meds['f1']:.3f} |",
        f"| **Diagnoses** | {overall_diags['gt']} | {overall_diags['extracted']} | {overall_diags['tp']} | {overall_diags['precision']:.3f} | {overall_diags['recall']:.3f} | {overall_diags['f1']:.3f} |",
        f"| **Combined Overall** | **{total_all_gt}** | **{total_all_ext}** | **{total_all_tp}** | **{all_prec:.3f}** | **{all_rec:.3f}** | **{all_f1:.3f}** |",
        "",
    ])

    report_content = "\n".join(md_lines)
    with open(RESULTS_MD, "w", encoding="utf-8") as f:
        f.write(report_content)

    print(f"Evaluation complete. Results written to {RESULTS_MD}.")
    return report_content


if __name__ == "__main__":
    run_evaluation()
