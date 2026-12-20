# ClauseRadar

**100% Offline, Privacy-First Indian Insurance Policy Risk Auditor & Clause Comparator**

ClauseRadar audits Indian health and life insurance policy PDFs locally on your machine to uncover hidden clauses, financial caps, zonal co-pay traps, and IRDAI claim rejection risks—with **zero cloud LLM or external API dependencies**.

---

## Features

- **Structural, Financial & Geographic Extraction (`modules/extractor.py`)**
  - Extracts full and page-level text from policy PDFs using `PyMuPDF` (`fitz`).
  - Auto-detects the insurer from page 1 and maps Sum Insured to IRDAI claim-amount slabs (`< ₹1L`, `₹1L–₹10L`, `₹10L–₹1Cr`, `> ₹1Cr`).
  - Extracts room rent caps, ICU limits, mandatory co-pay %, PED waiting periods, pre/post-hospitalization days, and geographic Zone (`Zone A / B / C`) + out-of-zone co-pay penalties.
- **TF-IDF Clause & Precedent Engine (`modules/risk_classifier.py`)**
  - Scans every sentence against **18 high-risk Indian insurance clause categories** (Proportionate Deduction, Room Rent Capping, Consumables Exclusion, Zonal Co-Pay Trap, Disease-Wise Sub-Limits, Non-Disclosure, etc.).
  - Attaches estimated past dispute cases, typical outcomes, landmark NCDRC / Ombudsman / Supreme Court citations, and actionable recommendations.
- **Health Scoring & Semantic Comparator (`modules/comparator.py`)**
  - Computes a deterministic **0–100 Policy Health Score** (Grades `A`, `B`, `C`, `F`) with a transparent penalty breakdown.
  - Compares single policies against consumer-friendly benchmarks (`data/ideal_benchmark.json`) and performs dual-policy head-to-head comparisons using local `all-MiniLM-L6-v2` embeddings (with automatic TF-IDF fallback).
- **2-Page PDF Audit Report (`modules/report_generator.py`)**
  - Generates a downloadable 2-page executive PDF summary via `fpdf2`.

---

## Project Structure

```text
ClauseRadar/
├── .streamlit/
│   └── config.toml
├── app.py
├── requirements.txt
├── modules/
│   ├── __init__.py
│   ├── extractor.py
│   ├── risk_classifier.py
│   ├── comparator.py
│   └── report_generator.py
└── data/
    ├── irdai_stats.json
    ├── risk_categories.json
    ├── city_zones.json
    └── ideal_benchmark.json
```

---

## Quick Start

```powershell
cd ClauseRadar
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

---

## Privacy Guarantee

All PDF parsing, TF-IDF vectorization, `all-MiniLM-L6-v2` semantic similarity (`local_files_only=True`), and IRDAI/precedent lookups execute **100% locally from disk**. No policy document ever leaves your computer.
