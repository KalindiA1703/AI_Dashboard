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

### CHANGED
- `docs/ACCEPTANCE_TESTS.md` — Appended architectural risk prevention tests T-01 through T-13, with T-05 pass criterion updated to permit approved loopback (`127.0.0.0/8` and `::1/128`).
- `docs/DECISION_LOG.md` — Updated DL-001 through DL-010 to APPROVED and recorded approved decisions DL-012 through DL-021.
- `docs/IMPLEMENTATION_STATUS.md` — Updated Phase 1 to LOCKED, resolved blockers B-001 and B-002, recorded Phase 2 Milestone 1 completion and test results.

