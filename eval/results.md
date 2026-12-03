# Evaluation Results

**Run Date:** 2026-12-03 05:47:17 UTC  
**Dataset Directory:** `data/synthetic/` (40 total files discovered)  
**LLM_API_KEY Configured:** Yes  

> **Reproducibility Note:** Non-LLM evaluation results (lab reports, OCR CER/WER, LOINC mapping accuracy, and confidence distributions) are deterministic across identical runs. LLM-dependent rows (`prescription` and `discharge_summary`) call an external LLM and can vary slightly between runs.

## File Counts by Category

| Category | Total Files | Evaluated | Failed (`ExtractionError`/Error) | Skipped (No `LLM_API_KEY`) |
|---|---|---|---|---|
| `lab_report` (Clean PDFs) | 20 | 20 | 0 | 0 |
| `lab_report` (Noisy PNGs) | 10 | 10 | 0 | 0 |
| `prescription` (Clean PDFs) | 5 | 5 | 5 | 0 |
| `discharge_summary` (Clean PDFs) | 5 | 5 | 5 | 0 |
| **Total** | **40** | **40** | **10** | **0** |

---

## 1. OCR Quality (Noisy Image Set)

Evaluated on 10 noisy raster images using `jiwer` against the **matching clean PDF text layer** extracted with `pdfplumber` (whitespace collapsed and lowercased). Using the clean PDF text layer avoids penalising OCR for synthetic hospital headers, column order, or punctuation differences present in the simplified JSON `raw_text` summary strings.

| File | Character Error Rate (CER) | Word Error Rate (WER) | Reference Source |
|---|---|---|---|
| `lab_01_noisy.png` | 0.0049 | 0.0303 | `clean_pdf` |
| `lab_02_noisy.png` | 0.0223 | 0.1311 | `clean_pdf` |
| `lab_03_noisy.png` | 0.0161 | 0.0968 | `clean_pdf` |
| `lab_04_noisy.png` | 0.0128 | 0.0690 | `clean_pdf` |
| `lab_05_noisy.png` | 0.0180 | 0.0825 | `clean_pdf` |
| `lab_06_noisy.png` | 0.0213 | 0.1068 | `clean_pdf` |
| `lab_07_noisy.png` | 0.0066 | 0.0600 | `clean_pdf` |
| `lab_08_noisy.png` | 0.0121 | 0.0769 | `clean_pdf` |
| `lab_09_noisy.png` | 0.0452 | 0.1500 | `clean_pdf` |
| `lab_10_noisy.png` | 0.0203 | 0.1176 | `clean_pdf` |
| **Average** | **0.0180** | **0.0921** | - |

---

## 2. Extraction Quality by Document Type

Matching criteria:  
- **Lab Result:** Normalised test name (or matching LOINC code), numeric value (tolerance `0.05`), and standardized unit match.  
- **Medication:** Normalised name and normalised dose match.  
- **Diagnosis:** Normalised text match.  

| Document Type | Category | Ground Truth | Extracted | True Positives (TP) | Precision | Recall | F1 Score |
|---|---|---|---|---|---|---|---|
| `lab_report` (All) | Labs | 291 | 286 | 284 | 0.993 | 0.976 | 0.984 |
| `prescription` | Medications | 10 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| `prescription` | Diagnoses | 5 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| `discharge_summary` | Medications | 10 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| `discharge_summary` | Diagnoses | 7 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| `discharge_summary` | Labs | 8 | 0 | 0 | 0.000 | 0.000 | 0.000 |

---

## 3. Clean Digital PDFs vs Noisy Scanned Images

| Input Modality | Category | Ground Truth | Extracted | TP | Precision | Recall | F1 Score |
|---|---|---|---|---|---|---|---|
| Clean Digital PDFs | Labs | 205 | 197 | 197 | 1.000 | 0.961 | 0.980 |
| Clean Digital PDFs | Medications | 20 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| Clean Digital PDFs | Diagnoses | 12 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| Noisy Rasterized Images | Labs | 94 | 89 | 87 | 0.978 | 0.926 | 0.951 |

---

## 4. Overall Performance Summary (Evaluated Files)

| Category | Ground Truth Items | Extracted Items | True Positives | Precision | Recall | F1 Score |
|---|---|---|---|---|---|---|
| **Labs** | 299 | 286 | 284 | 0.993 | 0.950 | 0.971 |
| **Medications** | 20 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| **Diagnoses** | 12 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| **Combined Overall (Evaluated)** | **331** | **286** | **284** | **0.993** | **0.858** | **0.921** |

---

## 5. LOINC Mapping Accuracy & Low-Confidence Lab Share

- **LOINC Mapping Accuracy (Matched Labs):** Share of matched labs whose test is in `data/reference/loinc_subset.csv` that received the exact `loinc_code`.  
- **LOINC Mapping Accuracy (All GT in CSV):** End-to-end share of all ground-truth labs in `loinc_subset.csv` recovered with the exact `loinc_code`.  
- **Flagged Below 0.8 Confidence:** Share of extracted labs with `confidence < 0.8` (routed to the clinical review queue).  

| Slice | LOINC Accuracy (Matched in CSV) | LOINC Accuracy (All GT in CSV) | Labs Flagged `< 0.8` Confidence |
|---|---|---|---|
| Clean Digital PDFs (`lab_report`) | 100.0% (197/197) | 100.0% (197/197) | 0.0% (0/197) |
| Noisy Rasterized Images (`lab_report`) | 100.0% (87/87) | 92.6% (87/94) | 27.0% (24/89) |
| **Overall Evaluated** | **100.0% (284/284)** | **95.0% (284/299)** | **8.4% (24/286)** |

---

## 6. Confidence Calibration (Noisy Images)

Across 10 noisy image files (`94` ground-truth labs): `89` labs were extracted (`87` correct, `2` wrong) and **`5` ground-truth labs were not extracted at all** (`7` unmatched ground-truth labs total when including rows extracted with wrong fields).

| Extracted Lab Group | Count | Below `0.8` Confidence | Share `< 0.8` | Mean Confidence |
|---|---|---|---|---|
| **Correct (TP)** | 87 | 22 | 25.3% (22/87) | 0.8576 |
| **Wrong (FP)** | 2 | 2 | 100.0% (2/2) | 0.7000 |
| **All Extracted** | **89** | **24** | **27.0% (24/89)** | **0.8540** |

---

## 7. Extraction Failures

| File | Document Type | Error |
|---|---|---|
| `discharge_summary_01.pdf` | `discharge_summary` | ConnectionError: HTTPSConnectionPool(host='api.openai.com', port=443): Max retries exceeded with url: /v1/chat/completions (Caused by NameResolutionError("HTTPSConnection(host='api.openai.com', port=443): Failed to resolve 'api.openai.com' ([Errno 11001] getaddrinfo failed)")) |
| `discharge_summary_02.pdf` | `discharge_summary` | ConnectionError: HTTPSConnectionPool(host='api.openai.com', port=443): Max retries exceeded with url: /v1/chat/completions (Caused by NameResolutionError("HTTPSConnection(host='api.openai.com', port=443): Failed to resolve 'api.openai.com' ([Errno 11001] getaddrinfo failed)")) |
| `discharge_summary_03.pdf` | `discharge_summary` | ConnectionError: HTTPSConnectionPool(host='api.openai.com', port=443): Max retries exceeded with url: /v1/chat/completions (Caused by NameResolutionError("HTTPSConnection(host='api.openai.com', port=443): Failed to resolve 'api.openai.com' ([Errno 11001] getaddrinfo failed)")) |
| `discharge_summary_04.pdf` | `discharge_summary` | ConnectionError: HTTPSConnectionPool(host='api.openai.com', port=443): Max retries exceeded with url: /v1/chat/completions (Caused by NameResolutionError("HTTPSConnection(host='api.openai.com', port=443): Failed to resolve 'api.openai.com' ([Errno 11001] getaddrinfo failed)")) |
| `discharge_summary_05.pdf` | `discharge_summary` | ConnectionError: HTTPSConnectionPool(host='api.openai.com', port=443): Max retries exceeded with url: /v1/chat/completions (Caused by NameResolutionError("HTTPSConnection(host='api.openai.com', port=443): Failed to resolve 'api.openai.com' ([Errno 11001] getaddrinfo failed)")) |
| `prescription_01.pdf` | `prescription` | ConnectionError: HTTPSConnectionPool(host='api.openai.com', port=443): Max retries exceeded with url: /v1/chat/completions (Caused by NameResolutionError("HTTPSConnection(host='api.openai.com', port=443): Failed to resolve 'api.openai.com' ([Errno 11001] getaddrinfo failed)")) |
| `prescription_02.pdf` | `prescription` | ConnectionError: HTTPSConnectionPool(host='api.openai.com', port=443): Max retries exceeded with url: /v1/chat/completions (Caused by NameResolutionError("HTTPSConnection(host='api.openai.com', port=443): Failed to resolve 'api.openai.com' ([Errno 11001] getaddrinfo failed)")) |
| `prescription_03.pdf` | `prescription` | ConnectionError: HTTPSConnectionPool(host='api.openai.com', port=443): Max retries exceeded with url: /v1/chat/completions (Caused by NameResolutionError("HTTPSConnection(host='api.openai.com', port=443): Failed to resolve 'api.openai.com' ([Errno 11001] getaddrinfo failed)")) |
| `prescription_04.pdf` | `prescription` | ConnectionError: HTTPSConnectionPool(host='api.openai.com', port=443): Max retries exceeded with url: /v1/chat/completions (Caused by NameResolutionError("HTTPSConnection(host='api.openai.com', port=443): Failed to resolve 'api.openai.com' ([Errno 11001] getaddrinfo failed)")) |
| `prescription_05.pdf` | `prescription` | ConnectionError: HTTPSConnectionPool(host='api.openai.com', port=443): Max retries exceeded with url: /v1/chat/completions (Caused by NameResolutionError("HTTPSConnection(host='api.openai.com', port=443): Failed to resolve 'api.openai.com' ([Errno 11001] getaddrinfo failed)")) |

---

## 8. Skipped Files

None (`0` files skipped).
