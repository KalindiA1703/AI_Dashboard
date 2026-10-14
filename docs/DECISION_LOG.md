# DECISION LOG
# AI-Guided Analytics Platform (dashboard_automation)

**Document version:** 1.0.0  
**Created:** 2026-10-14  
**Phase:** 1 — Project Foundation

> This log records all important decisions, their rationale, current status, and approval history.
> Status values: PROPOSED | APPROVED | REJECTED | SUPERSEDED | DEFERRED

---

## Decision Format

Each entry records:
- **ID** — unique identifier
- **Date** — when the decision was proposed
- **Decision** — what was decided or proposed
- **Rationale** — why this option was chosen over alternatives
- **Alternatives considered** — other options evaluated
- **Status** — PROPOSED / APPROVED / REJECTED / SUPERSEDED / DEFERRED
- **Approved by / Rejected by** — identity and date, if applicable
- **Notes** — any conditions or future review triggers

---

## DL-001: Project Scope — Single-User Private Analytics Platform

**Date:** 2026-10-14  
**Decision:** Build a single-user, privately-deployed analytics web application (not a multi-tenant SaaS product).  
**Rationale:** The stated requirement is a private environment. Multi-tenancy adds authentication, isolation, and database complexity that is not justified for V1.  
**Alternatives considered:** SaaS multi-tenant architecture — deferred to OE-001.  
**Status:** PROPOSED — PENDING APPROVAL  
**Notes:** This decision excludes user authentication and multi-user features from V1.

---

## DL-002: Frontend — React + TypeScript + Vite

**Date:** 2026-10-14  
**Decision:** Use React 18 with TypeScript and Vite for the frontend.  
**Rationale:** React provides the richest ecosystem for interactive dashboard components. TypeScript reduces runtime errors in complex state (KPI definitions, data inspection). Vite provides fast development server without unnecessary complexity.  
**Alternatives considered:**
- Next.js: SSR unnecessary for a private local app. Adds deployment complexity.
- Vue 3: Viable but lower familiarity; smaller ecosystem for advanced data visualisation components.
- Plain HTML/JS: Insufficient for the required state complexity and component reuse.
**Status:** PROPOSED — PENDING APPROVAL

---

## DL-003: Backend — Python + FastAPI

**Date:** 2026-10-14  
**Decision:** Use Python 3.12 with FastAPI for the backend API.  
**Rationale:** Pandas, openpyxl, and the scientific Python ecosystem are mandatory for Excel/CSV processing and KPI calculations. FastAPI provides async endpoints, automatic OpenAPI documentation, type safety via Pydantic, and WebSocket support for progress events.  
**Alternatives considered:**
- Node.js/Express: No adequate data-processing equivalent of Pandas in Node.
- Django/Flask: FastAPI is faster and more modern; Django adds ORM complexity not needed for V1.
**Status:** PROPOSED — PENDING APPROVAL  
**Prerequisite:** Python 3.12 must be installed on the development machine before Phase 2.

---

## DL-004: Data Processing — Pandas

**Date:** 2026-10-14  
**Decision:** Use Pandas (with openpyxl for Excel) for all tabular data processing.  
**Rationale:** Industry standard. Handles the required file types. Well-tested. Inspectable results.  
**Alternatives considered:**
- Polars: Faster but less mature ecosystem for Excel parsing and less familiar to most developers.
- DuckDB: Powerful for analytical queries; could be introduced in a later enhancement phase.
**Status:** PROPOSED — PENDING APPROVAL

---

## DL-005: Persistence — SQLite for V1

**Date:** 2026-10-14  
**Decision:** Use SQLite for the audit log, saved KPI definitions, and saved dashboard configurations in V1.  
**Rationale:** Zero configuration, single-file, no service process, sufficient for single-user V1. Upgrade path to PostgreSQL is documented as OE-002.  
**Alternatives considered:**
- PostgreSQL: Justified if concurrent users or network access is required — not the case in V1.
- JSON files: Simpler but lacks transactional integrity required for the audit log.
**Status:** PROPOSED — PENDING APPROVAL

---

## DL-006: File Storage — Local Filesystem

**Date:** 2026-10-14  
**Decision:** Store original and working dataset files on the local filesystem under `backend/data/`.  
**Rationale:** Satisfies the privacy requirement (data never leaves the machine). No cloud storage dependency. No recurring cost.  
**Alternatives considered:** S3-compatible object storage — unnecessary cost and complexity for a private local app.  
**Status:** PROPOSED — PENDING APPROVAL

---

## DL-007: AI Provider — Ollama as Default (Local, Privacy-Preserving)

**Date:** 2026-10-14  
**Decision:** Use a pluggable AI provider interface. The default and preferred provider is Ollama (runs locally). External AI APIs are opt-in only and clearly labelled.  
**Rationale:** Satisfies FR-036 (data must not leave the private environment by default). Ollama is already partially set up on this machine (directory present, CLI not yet on PATH). External providers can be added later without changing the interface.  
**Alternatives considered:**
- OpenAI API default: Violates the privacy-by-default requirement.
- No AI at all: Significantly reduces usability for the KPI natural-language feature.
**Status:** PROPOSED — PENDING APPROVAL  
**Open question:** Which local model should be used? Candidates: `llama3.2:3b` (fast, low resource), `mistral:7b` (better reasoning, higher RAM requirement). Hardware assessment required before Phase 4.

---

## DL-008: KPI Calculation — Deterministic Python Engine (Not AI-Executed)

**Date:** 2026-10-14  
**Decision:** KPI formulas are executed by deterministic Python code, not by the AI model. The AI assists only with natural-language interpretation and column mapping.  
**Rationale:** Satisfies P5 (deterministic calculations). AI-executed arithmetic is unreliable and untestable. Every KPI formula must produce a provably correct, auditable result.  
**Status:** PROPOSED — PENDING APPROVAL

---

## DL-009: Charting Library — Plotly.js (Primary)

**Date:** 2026-10-14  
**Decision:** Use Plotly.js as the primary charting library, with Recharts as a lightweight alternative for simpler KPI card charts if needed.  
**Rationale:** Plotly.js supports all required chart types, interactive features (zoom, hover, cross-filter events), and drill-down. It is MIT-licensed and has no recurring cost.  
**Alternatives considered:**
- D3.js: Maximum control but very high development effort.
- Chart.js: Lacks some advanced interactive features needed for cross-filtering.
- ECharts: Strong alternative; may be evaluated again in Phase 6.
**Status:** PROPOSED — PENDING APPROVAL

---

## DL-010: No Authentication in Version 1

**Date:** 2026-10-14  
**Decision:** V1 does not implement user authentication, login, or session management.  
**Rationale:** Single-user private deployment. Authentication adds significant complexity and is documented as an explicit V1 exclusion.  
**Status:** PROPOSED — PENDING APPROVAL  
**Risk:** If the application is inadvertently exposed on a network interface, there is no access control. The application should bind only to localhost in V1.

---

## DL-011: Change-Control Policy

**Date:** 2026-10-14  
**Decision:** All implementation tasks must define permitted scope, expected file changes, preserved behaviour, acceptance criteria, and required tests before work begins. No locked decision may be changed without explicit approval.  
**Rationale:** Protects the accuracy and integrity of the system as it grows in complexity.  
**Status:** ACTIVE — IN EFFECT FROM PHASE 1

---

## Approval History

| Decision | Proposed | Status | Approved/Rejected Date | Notes |
|----------|----------|--------|----------------------|-------|
| DL-001 | 2026-10-14 | APPROVED | 2026-10-14 | Single-user private deployment |
| DL-002 | 2026-10-14 | APPROVED | 2026-10-14 | React + TypeScript + Vite |
| DL-003 | 2026-10-14 | APPROVED | 2026-10-14 | Python 3.12 + FastAPI |
| DL-004 | 2026-10-14 | APPROVED | 2026-10-14 | Pandas + openpyxl |
| DL-005 | 2026-10-14 | APPROVED | 2026-10-14 | SQLite for audit log and metadata |
| DL-006 | 2026-10-14 | APPROVED | 2026-10-14 | Local filesystem data storage |
| DL-007 | 2026-10-14 | APPROVED | 2026-10-14 | Ollama local default; opt-in external AI |
| DL-008 | 2026-10-14 | APPROVED | 2026-10-14 | Deterministic calculation engine |
| DL-009 | 2026-10-14 | APPROVED | 2026-10-14 | Plotly.js charting |
| DL-010 | 2026-10-14 | APPROVED | 2026-10-14 | Bind to localhost only (127.0.0.1) |
| DL-011 | 2026-10-14 | ACTIVE | 2026-10-14 | Enacted with Phase 1 |
| DL-012 | 2026-10-14 | APPROVED | 2026-10-14 | Single checkpoint naming convention |
| DL-013 | 2026-10-14 | APPROVED | 2026-10-14 | Logical quota & physical space reservation |
| DL-014 | 2026-10-14 | APPROVED | 2026-10-14 | Deterministic binary logical fingerprint |
| DL-015 | 2026-10-14 | APPROVED | 2026-10-14 | Ingestion boundaries & file locking |
| DL-016 | 2026-10-14 | APPROVED | 2026-10-14 | Scoped ETW network isolation audit |
| DL-017 | 2026-10-14 | APPROVED | 2026-10-14 | Orphan checkpoint redundancy & preservation |
| DL-018 | 2026-10-14 | APPROVED | 2026-10-14 | Two-stage intent & deterministic STAGED recovery |
| DL-019 | 2026-10-14 | APPROVED | 2026-10-14 | Durability contract (WAL synchronous FULL) |
| DL-020 | 2026-10-14 | APPROVED | 2026-10-14 | Unicode NFC + casefold header disambiguation |
| DL-021 | 2026-10-14 | APPROVED | 2026-10-14 | Raw CSV high-precision decimal rejection |

