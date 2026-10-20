# CHANGELOG
# AI-Guided Analytics Platform (dashboard_automation)

> Format: Each entry records the phase, the date, the type of change, and a description.
> Change types: ADDED | CHANGED | FIXED | REMOVED | DEPRECATED | SECURITY

---

## [Phase 1] — 2026-10-14 — Project Foundation, Architecture, and Change Control

### ADDED
- `docs/PRODUCT_REQUIREMENTS.md` — Version 1 requirements (draft, pending approval).
- `docs/ARCHITECTURE.md` — Proposed system architecture with environment findings (all proposals pending approval).
- `docs/DECISION_LOG.md` — Decisions DL-001 through DL-011 recorded (all pending approval except DL-011 change-control policy, enacted).
- `docs/IMPLEMENTATION_STATUS.md` — Current phase status, blockers, and environment inventory.
- `docs/ACCEPTANCE_TESTS.md` — Acceptance test cases for all 9 phases.
- `docs/CHANGELOG.md` — This file.

### Notes
- No application code created in Phase 1.
- No dependencies installed.
- No existing application code was modified.
- Phase 1 was formally reviewed, accepted, and LOCKED on 2026-10-14.

---

## [Phase 2] — 2026-10-14 — Milestone 1: Ingestion & Safety Core Implementation

### ADDED
- `backend/requirements.txt` — FastAPI, Pandas, PyArrow, OpenPyXL, Pytest, HTTPX dependencies.
- `backend/app/core/config.py` — Centralized application settings with strict localhost binding and storage paths.
- `backend/app/core/security.py` — Magic-byte validation (`.csv`, `.xlsx`), executable rejection (`MZ`, `\x7fELF`), and OS-level read-only file protection.
- `backend/app/services/normalization.py` — Unicode NFC + casefold header normalization with collision-free `__dupK` disambiguation (T-11).
- `backend/app/services/decimal_check.py` — Raw text CSV numeric token inspector rejecting >15 significant digit tokens exceeding Float64 precision (T-12).
- `backend/app/services/fingerprint.py` — Deterministic binary TLV logical data fingerprinting with IEEE 754 quiet NaN distinct from NULL (T-02).
- `backend/app/services/storage.py` — Crash-safe SQLite WAL storage engine with Two-Stage Intent protocol, deterministic STAGED crash recovery, physical headroom checks, and unreferenced checkpoint preservation (T-08, T-10, T-13).
- `backend/app/services/ingestion.py` — Streaming file upload pipeline with 50 MiB limit enforcement and automated inspection metadata generation (T-01, AT-P2-001..003).
- `backend/app/main.py` — FastAPI application entry point bound to `127.0.0.1` with CORS restricted to local origins.
- `backend/tests/` — Automated test suite with 16 comprehensive unit and acceptance tests (16/16 PASSED).

### CHANGELOG Additions for Milestones 2 & 3
- `docs/ACCEPTANCE_TESTS.md` — Appended architectural risk prevention tests T-01 through T-13, with T-05 pass criterion updated to permit approved loopback (`127.0.0.1:0/8` and `::1/128`).
- `docs/DECISION_LOG.md` — Updated DL-001 through DL-010 to APPROVED and recorded approved decisions DL-012 through DL-021.
- `docs/IMPLEMENTATION_STATUS.md` — Updated Phase 1 to LOCKED, resolved blockers B-001 and B-002, recorded Phase 2 Milestone 1 completion and test results.

---

## [Phase 2] — 2026-10-14 — Milestone 2: Frontend Data Ingestion & Inspection UI

### ADDED
- `frontend/` — Vite + React 18 + TypeScript local-first frontend (`http://127.0.0.1:5173`).
- `frontend/src/components/UploadZone.tsx` — Resilient drag-and-drop upload with client-side file size and magic-byte pre-validation.
- `frontend/src/components/InspectionView.tsx` — Multi-tab inspection view (Quality & Cleaning, Schema Explorer, Audit Trail & Recovery).
- `backend/tests/test_milestone2_verification.py` — Automated verification tests for upload limits, magic-byte validation, and inspection responses.

---

## [Phase 2] — 2026-10-14 — Milestone 3: Data Quality, Approval-Based Cleaning, Theme Selection & Cleaned Export

### ADDED
- `backend/app/services/cleaning.py` — Deterministic data profiling engine detecting duplicate keys, duplicate rows, missing values, placeholders, text casing anomalies, formula errors, numbers stored as text, and negative values.
- `backend/app/main.py` (`/export`) — Dataset export endpoint delivering cleaned, updated reports in Excel (`.xlsx`) via openpyxl and CSV (`.csv`) with UTF-8 BOM.
- `frontend/src/components/ThemeSelectionView.tsx` — Curated dashboard theme gallery with 5 calibrated themes (Midnight Executive, Emerald Nebula, Solar Horizon, Prism Cyberpunk, Titanium Minimalist Light), live preview metric card, and theme confirmation.
- `backend/tests/test_milestone3_cleaning.py` — 16 acceptance tests verifying profiling, preview calculation without mutation, approved transformations, undo checkpoint restoration, unique identifier duplicate detection, and Excel/CSV export (39/39 tests passing).

### CHANGED
- `frontend/src/components/InspectionView.tsx` — Added Unique Identifier configuration card asking the user which column is their unique key, connected the existing **Confirm Readiness** button to the Theme Selection screen, and added Download Cleaned Report (.xlsx / .csv) options in both the header and Final Readiness Review.
- `frontend/src/App.tsx` — Multi-stage state management preserving all dataset invariants and checkpoints across Data Inspection, Theme Selection, and Milestone completion screens.

---

## [Version 3.0.0] — 2026-10-20 — Full End-to-End Enterprise Analytics Platform (LOCKED)

### ADDED
- **KPI Engine & Custom Builder (`backend/app/services/formula_engine.py`, `ai_editor.py`)**:
  - Safe formula parsing and evaluation supporting standard math, safe aggregation, and user-defined metrics.
  - Interactive KPI card customization, custom KPI addition, and auto-computed summary metrics.
- **Chart Recommendation & Configuration (`backend/app/services/chart_engine.py`, `dashboard_config.py`)**:
  - Domain-aware intelligent chart recommendations (Bar, Column, Line, Area, Pie, Donut, Scatter, Radar).
  - Drag-and-drop dashboard configuration view with visual slot customization and real-time previews.
- **Interactive Dashboard Runtime & Slicers (`backend/app/services/dashboard_runtime.py`, `slicer_engine.py`)**:
  - Fast client/server slicer filtering preserving full reactivity across all charts and KPI cards simultaneously.
  - Executive summary reporting and automated business interpretation export.
- **Universal Hidden Insights & Chart Explorer (`backend/app/services/chart_explorer_service.py`)**:
  - Drill-down exploration modal supporting interactive 2D comparisons and WebGL 3D Canvas visualizations (`ThreeDChartCanvas.tsx`).
  - **Technique 1: Multi-Candidate Interaction Effect** — Discovers and ranks the **Top 3 Powerhouse Combinations** across categorical cross-drills with skew ratios and data-backed volume shares.
  - **Technique 2: Rate Multiplier Disparity** — Uncovers binary event risk multipliers (e.g., Attrition, Churn, Return rates) by anchor attributes.
  - **Technique 3: Subgroup Performance Disparity** — Detects substantial disparities on secondary continuous metrics (e.g., Salary, Appraisals, Tenure).
  - **Technique 4: Volume & Concentration Risks** — Detects Pareto 80/20 skews and single-point concentration vulnerabilities.
  - **Domain-Tailored Actionable Mitigation Strategies** — Generates concrete 3-step action roadmaps and quantified benefits for HR, Sales, Finance, and Operations.
- **Project Persistence & State Management (`backend/app/services/project_service.py`)**:
  - Full local-first workspace draft autosave, session resume, and audit logging.
- **Automated Test Suite**:
  - 113 backend acceptance tests passing with 100% pass rate (`pytest`).
  - Production TypeScript and Vite frontend builds verified with 0 errors.

### STATUS
- **LOCKED & VERIFIED**: Version 3.0.0 milestone completed, tested, and archived for production use.


