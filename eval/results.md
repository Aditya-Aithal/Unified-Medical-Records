# Evaluation Results

**Run Date:** 2026-11-27 15:11:20 UTC  
**Dataset:** Synthetic Documents in `data/synthetic/` (40 total files evaluated)  

---

## 1. OCR Quality (Noisy Image Set)

Evaluated on 10 rasterized noisy PNG images (rotated $\pm 3^\circ$, Gaussian noise, slight blur) versus ground-truth text using `jiwer`.

| File | Character Error Rate (CER) | Word Error Rate (WER) |
|---|---|---|
| `lab_01_noisy.png` | 0.6837 | 0.7875 |
| `lab_02_noisy.png` | 0.5918 | 0.7706 |
| `lab_03_noisy.png` | 0.5515 | 0.6630 |
| `lab_04_noisy.png` | 0.6047 | 0.7576 |
| `lab_05_noisy.png` | 0.7036 | 0.8625 |
| `lab_06_noisy.png` | 0.5218 | 0.6505 |
| `lab_07_noisy.png` | 0.6990 | 0.8395 |
| `lab_08_noisy.png` | 0.6766 | 0.8295 |
| `lab_09_noisy.png` | 0.5065 | 0.6061 |
| `lab_10_noisy.png` | 0.7291 | 0.8072 |
| **Average** | **0.6268** | **0.7574** |

---

## 2. Extraction Quality by Document Type

Matching criteria:  
- **Lab Result:** Normalised test name (or matching LOINC code), value (within 0.05), and standardized unit match.  
- **Medication:** Normalised name and dose match.  
- **Diagnosis:** Normalised text match.  

| Document Type | Category | Ground Truth | Extracted | True Positives (TP) | Precision | Recall | F1 Score |
|---|---|---|---|---|---|---|---|
| Lab Reports (All) | Labs | 299 | 278 | 266 | 0.957 | 0.890 | 0.922 |
| Prescriptions | Medications | 10 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| Prescriptions | Diagnoses | 5 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| Discharge Summaries | Medications | 10 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| Discharge Summaries | Diagnoses | 7 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| Discharge Summaries | Labs | 8 | 0 | 0 | 0.000 | 0.000 | 0.000 |

---

## 3. Clean Digital PDFs vs Noisy Scanned Images

Comparison of extraction performance on clean digital lab reports versus degraded noisy scans:

| Input Modality | Category | Ground Truth | Extracted | TP | Precision | Recall | F1 Score |
|---|---|---|---|---|---|---|---|
| Clean Digital PDFs | Labs | 205 | 197 | 197 | 1.000 | 0.961 | 0.980 |
| Noisy Rasterized Images | Labs | 94 | 81 | 69 | 0.852 | 0.734 | 0.789 |

---

## 4. Overall Performance Summary

| Category | Ground Truth Items | Extracted Items | True Positives | Precision | Recall | F1 Score |
|---|---|---|---|---|---|---|
| **Labs** | 299 | 278 | 266 | 0.957 | 0.890 | 0.922 |
| **Medications** | 20 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| **Diagnoses** | 12 | 0 | 0 | 0.000 | 0.000 | 0.000 |
| **Combined Overall** | **331** | **278** | **266** | **0.957** | **0.804** | **0.874** |
