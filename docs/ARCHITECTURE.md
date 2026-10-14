# ARCHITECTURE — Version 1
# AI-Guided Analytics Platform (dashboard_automation)

**Status:** DRAFT — UNAPPROVED PROPOSALS  
**Document version:** 1.0.0  
**Created:** 2026-10-14  
**Phase:** 1 — Project Foundation

> All architecture choices listed here are **PROPOSALS**. Nothing is approved or locked.
> Each decision that materially affects cost, privacy, or maintenance is annotated with trade-offs.

---

## 1. Environment Findings (Inspected 2026-10-14)

| Item | Finding |
|------|---------|
| Python | **Not installed** at system level. Windows Store stub detected. Python must be installed for a FastAPI back-end. |
| Node.js | **v24.14.1** — current LTS, fully available. |
| npm | **11.11.0** — available. |
| Git | **2.54.0.windows.1** — available. |
| Docker | **Not installed**. |
| Ollama | **Directory present** (`~/.ollama`), but the CLI is not on PATH. Models directory exists but is empty — no local models are currently downloaded. Ollama must be installed and a suitable model pulled before the local AI layer can function. |
| pip / venv | Not available (Python not installed). |
| Existing project | **None** for `dashboard_automation`. The `personal-ai-job-radar` project in the scratch directory is an unrelated Node.js job-radar app and must not be modified. |

---

## 2. Proposed System Architecture

### 2.1 High-Level Layers

```
[Browser]
    |
    |  HTTP/REST + WebSocket (progress events)
    v
[Frontend — React + TypeScript + Vite]
    |
    |  HTTP/REST API calls
    v
[Backend API — Python + FastAPI]
    |
    +---> [Data Processing — Pandas]
    |
    +---> [KPI Calculation Engine — deterministic Python]
    |
    +---> [Audit Log — SQLite]
    |
    +---> [Saved Configs Store — SQLite]
    |
    +---> [AI Layer — pluggable]
                |
                +-- Local: Ollama (HTTP, localhost)
                +-- Opt-in: External LLM API (future)
    |
    +---> [File Store — local filesystem]
                |
                +-- originals/    (read-only copies)
                +-- working/      (mutable working copies)
                +-- exports/      (future)
```

### 2.2 Frontend (PROPOSAL)

| Decision | Proposed choice | Rationale |
|----------|----------------|-----------|
| Framework | **React 18 + TypeScript** | Largest ecosystem, strong typing reduces bugs in complex state (data inspection, KPI definition review, dashboard layout), widely maintained. |
| Build tool | **Vite** | Fast hot-reload; no extra server process; produces a static bundle served by FastAPI in production. |
| Charting | **Recharts** (primary) with Plotly.js for advanced interactive charts | Recharts is lightweight and React-native; Plotly.js adds drill-down and cross-filter power. Can be unified to Plotly.js alone if the dual-library overhead is not justified. |
| State management | **React Context + useReducer** for V1; Zustand if complexity grows | Keeps the dependency surface minimal for V1. |
| UI components | Custom design-system components (no third-party component library) | Ensures full control over the corporate design system (navy/white/teal). |
| HTTP client | **axios** | Consistent error handling and interceptor support. |

**Alternatives considered:**
- Next.js: Adds SSR complexity unnecessary for a private single-user application.
- Vue/Svelte: React is preferred for long-term maintainability and team familiarity.
- Recharts vs Plotly: Plotly.js supports more chart types and native cross-filtering; may replace Recharts entirely in Phase 6.

### 2.3 Backend (PROPOSAL)

| Decision | Proposed choice | Rationale |
|----------|----------------|-----------|
| Runtime | **Python 3.12** | Required for pandas, openpyxl, and scientific libraries. Must be installed. |
| Framework | **FastAPI** | Async, type-safe, automatic OpenAPI docs, WebSocket support for progress events. Lightweight. |
| Data processing | **Pandas** | Industry standard for tabular data; openpyxl for Excel. |
| KPI engine | **Deterministic Python functions** | Not AI-generated formulas. Each KPI is expressed as a pure function, independently testable. |
| Database | **SQLite** | Zero-configuration, single-file, sufficient for single-user V1 (audit log, saved configurations, KPI definitions). Upgrade path to PostgreSQL is the OE-002 enhancement. |
| File store | **Local filesystem** | Private, no external dependency, no recurring cost. |
| AI layer | **Pluggable abstract interface** | Concrete implementations: OllamaProvider (local, default) and a stub ExternalLLMProvider (opt-in). |
| Package manager | **pip + venv** | Standard; avoids Poetry complexity for V1. |
| Testing | **pytest** | Unit tests for the calculation engine, data-cleaning functions, and API endpoints. |

**Alternatives considered:**
- Node.js/Express backend: Pandas, openpyxl, and scientific Python are not available in Node; switching would require reimplementing the entire data-processing layer.
- DuckDB instead of SQLite: More powerful analytics queries, but more complex; deferred to a future enhancement.
- PostgreSQL from V1: Adds Docker/service dependency unnecessarily for a single-user desktop application.

### 2.4 AI Layer Design (PROPOSAL)

```
AbstractAIProvider (interface)
    |
    +-- OllamaProvider
    |       - Sends requests to localhost:11434 (Ollama default)
    |       - No uploaded data leaves the machine
    |       - Returns: column mapping suggestions, KPI definition proposals,
    |                  clarifying questions, narrative drafts
    |
    +-- ExternalLLMProvider  [OPT-IN ONLY — not built in Phase 4]
            - Requires explicit user consent
            - Clearly labelled in UI
            - Uploaded data must never be sent without consent
```

**Privacy implication:** The Ollama provider satisfies the privacy-by-default principle. The external provider is an opt-in enhancement, not a default. In V1, if Ollama is not running, the AI-assisted features degrade gracefully: the user can still define KPIs manually using column selectors and formula builders.

**Hardware note:** Running a capable local LLM (e.g., Llama 3 8B via Ollama) requires at least 8 GB RAM (preferably 16 GB) and benefits significantly from a GPU. The current environment has Ollama installed but no models downloaded. The user must pull a model before the AI layer can function. This is a setup prerequisite, not a blocker for Phase 1.

### 2.5 Data Storage Layout (PROPOSAL)

```
dashboard_automation/
  backend/
    data/
      originals/      # Read-only; original uploaded files, never modified
      working/        # Working copies; cleaned and transformed datasets
      exports/        # Future: exported reports
    dashboard_automation.db   # SQLite database
```

### 2.6 Deployment (PROPOSAL)

- **Development:** `uvicorn` (backend) + `vite dev` (frontend, proxied).
- **Local production:** `docker-compose up` with two services (frontend static via nginx, backend via uvicorn).
- **Docker is not yet installed** on this machine. It is not required for Phase 2–5 development; it becomes relevant in Phase 9.

---

## 3. Directory Structure (Proposed)

```
dashboard_automation/
  docs/                         # Project documentation (this directory)
  frontend/                     # React + TypeScript + Vite
    src/
      components/               # Reusable UI components
      pages/                    # Route-level page components
      hooks/                    # Custom React hooks
      store/                    # State management
      services/                 # API client functions
      design-system/            # Tokens, typography, palette
  backend/                      # Python + FastAPI
    app/
      api/                      # Route handlers
      core/                     # Config, dependencies
      models/                   # Pydantic schemas
      services/                 # Business logic
        data_inspector.py       # File parsing and quality checks
        data_cleaner.py         # Transformation engine
        kpi_engine.py           # Deterministic KPI calculations
        kpi_validator.py        # Validation layer
        ai_provider.py          # Abstract AI interface
        ollama_provider.py      # Ollama concrete implementation
        audit_log.py            # Persistent audit trail
      db/                       # SQLite models and migrations
      data/                     # File storage (originals, working)
    tests/                      # pytest test suite
  docker/                       # Docker and docker-compose files (Phase 9)
```

---

## 4. Key Risks and Open Questions

| Risk | Severity | Mitigation |
|------|----------|-----------|
| Python not installed | HIGH | Must be installed before Phase 2 begins. User must approve the Python installation step. |
| Ollama CLI not on PATH | MEDIUM | Ollama app may need to be re-installed or PATH configured. Not blocking for Phase 1. |
| No local LLM model downloaded | MEDIUM | A suitable model (e.g., `llama3.2:3b` or `mistral:7b`) must be pulled before Phase 4. Hardware assessment needed. |
| Docker not installed | LOW (for V1 dev) | Not needed until Phase 9. |
| SQLite concurrency | LOW | Not a concern for single-user V1. |
| Pandas memory for large files | MEDIUM | Files up to 50,000 rows / 100 cols are manageable; chunked reading if needed. |

---

## 5. Approval Status

| Decision | Status |
|----------|--------|
| React + TypeScript + Vite frontend | PROPOSED — PENDING APPROVAL |
| Python + FastAPI backend | PROPOSED — PENDING APPROVAL |
| Pandas for data processing | PROPOSED — PENDING APPROVAL |
| SQLite for persistence | PROPOSED — PENDING APPROVAL |
| Local filesystem for file store | PROPOSED — PENDING APPROVAL |
| Ollama as default AI provider | PROPOSED — PENDING APPROVAL |
| Plotly.js / Recharts for charts | PROPOSED — PENDING APPROVAL |
| Docker for deployment | PROPOSED — PENDING APPROVAL (Phase 9) |

> No architecture decision is locked until the project owner has reviewed and approved it in writing.

---

## 6. Full 9-Phase Implementation Roadmap

---

### Phase 1 — Project Foundation, Architecture, and Change Control

**Scope:** Workspace inspection, documentation, change-control policy, roadmap.  
**Dependencies:** None.  
**Files/components affected:** `docs/` directory only.  
**Acceptance criteria:** All six documentation files created; environment fully inventoried; architecture proposals documented with trade-offs; change-control policy in effect.  
**Tests:** AT-P1-001 through AT-P1-004 (documentation review).  
**Risks:** Architecture proposals may be revised during approval.  
**Demonstration before lock:** Project owner reviews and approves all documentation and proposes any needed corrections.

---

### Phase 2 — File Upload and Data Inspection

**Scope:** Backend file upload endpoint, file storage (originals/working), data inspection service (Pandas), frontend upload UI, and inspection panel.  
**Dependencies:** Phase 1 locked; Python 3.12 installed; architecture approved (DL-002, DL-003, DL-004, DL-006).  
**Files/components likely affected:**
- `backend/app/api/upload.py`
- `backend/app/services/data_inspector.py`
- `backend/app/services/file_store.py`
- `backend/app/models/dataset.py`
- `frontend/src/pages/UploadPage.tsx`
- `frontend/src/components/DataInspectionPanel.tsx`
**Acceptance criteria:** FR-001 through FR-005 pass. AT-P2-001 through AT-P2-005 pass.  
**Automated tests:** pytest for `data_inspector.py` with test files (CSV/Excel with known content, missing values, duplicates, type mismatches).  
**Regression tests:** Original file hash unchanged after any operation.  
**Major risks:** Python not installed (B-001 must be resolved first). Large file memory usage.  
**Demonstration before lock:** Upload a real CSV and Excel file, show inspection panel with correct values, show that the original is preserved unchanged, show each suggestion presented individually.

---

### Phase 3 — Approval-Based Data Cleaning

**Scope:** Transformation execution engine, approval UI, audit log (SQLite), undo mechanism, working-copy management.  
**Dependencies:** Phase 2 locked.  
**Files/components likely affected:**
- `backend/app/services/data_cleaner.py`
- `backend/app/services/audit_log.py`
- `backend/app/db/models.py` (AuditEntry)
- `backend/app/api/cleaning.py`
- `frontend/src/components/CleaningApprovalPanel.tsx`
- `frontend/src/components/AuditLogViewer.tsx`
**Acceptance criteria:** FR-006 through FR-010 pass. AT-P3-001 through AT-P3-005 pass.  
**Automated tests:** pytest for each transformation type; test that no transformation is applied without an approval record; test undo for each transformation.  
**Regression tests:** Phase 2 tests still pass; original file unchanged.  
**Major risks:** Undo mechanism complexity for chained transformations. Audit log integrity.  
**Demonstration before lock:** Approve two transformations, verify audit log, undo one, verify reversion, verify original is unchanged throughout.

---

### Phase 4 — AI-Guided KPI Engine

**Scope:** Natural-language KPI request processing, AI provider interface, Ollama integration, column mapping, KPI definition proposal, clarification dialogue, approved definition storage, deterministic calculation engine.  
**Dependencies:** Phase 3 locked; Ollama installed and on PATH; a local model pulled; DL-007 and DL-008 approved.  
**Files/components likely affected:**
- `backend/app/services/ai_provider.py` (abstract interface)
- `backend/app/services/ollama_provider.py`
- `backend/app/services/kpi_engine.py`
- `backend/app/db/models.py` (KPIDefinition)
- `backend/app/api/kpi.py`
- `frontend/src/components/KPIRequestPanel.tsx`
- `frontend/src/components/KPIDefinitionReview.tsx`
**Acceptance criteria:** FR-011 through FR-015 pass. AT-P4-001 through AT-P4-005 pass.  
**Automated tests:** pytest for the calculation engine with known inputs and expected outputs; test that AI is NOT used to execute arithmetic; test KPI persistence.  
**Regression tests:** Phase 2 and 3 tests still pass.  
**Major risks:** Ollama not available or insufficient hardware. AI proposing ambiguous definitions. Column mapping errors.  
**Demonstration before lock:** Submit a natural-language KPI request, show the proposed definition, approve it, show the deterministic engine result with a manually verified expected value.

---

### Phase 5 — Calculation Validation and Reconciliation

**Scope:** Validation layer wrapping all KPI results, range-plausibility checks, anomaly detection, validation-status display in UI.  
**Dependencies:** Phase 4 locked.  
**Files/components likely affected:**
- `backend/app/services/kpi_validator.py`
- `backend/app/api/kpi.py` (add validation step)
- `frontend/src/components/KPICard.tsx` (add validation badge)
**Acceptance criteria:** FR-016 through FR-018 pass. AT-P5-001 through AT-P5-003 pass.  
**Automated tests:** pytest for the validator with valid, warning, and fail scenarios; test that invalid results do not reach the UI.  
**Regression tests:** Phase 4 tests still pass; KPI values unchanged by validation.  
**Major risks:** Over-zealous validation blocking valid edge-case results. Under-specified plausibility thresholds.  
**Demonstration before lock:** Show a valid KPI with PASS badge; inject an invalid result and show that it is blocked with an explanation.

---

### Phase 6 — Adaptive Interactive Dashboard

**Scope:** Dashboard layout engine, component selection UI, adaptive grid, Plotly.js charts, filters, cross-filtering, drill-down, all UI states (loading, empty, error, no-data).  
**Dependencies:** Phase 5 locked; DL-009 (charting library) approved.  
**Files/components likely affected:**
- `frontend/src/pages/DashboardPage.tsx`
- `frontend/src/components/DashboardGrid.tsx`
- `frontend/src/components/ComponentSelector.tsx`
- `frontend/src/components/charts/` (BarChart, LineChart, PieChart, etc.)
- `frontend/src/components/FilterBar.tsx`
- `frontend/src/store/dashboardStore.ts`
- `frontend/src/design-system/` (tokens, typography, palette)
**Acceptance criteria:** FR-019 through FR-027 pass. AT-P6-001 through AT-P6-005 pass.  
**Automated tests:** React Testing Library for component rendering; filter consistency tests; cross-filter event propagation tests.  
**Regression tests:** All previous phase tests still pass; chart data values match validated KPI values.  
**Major risks:** Layout engine complexity. Cross-filter state management. Performance with many components.  
**Demonstration before lock:** Build a dashboard with 2 KPI cards and 2 charts; apply a filter; show cross-filtering; demonstrate all four UI states.

---

### Phase 7 — Evidence-Based Narrative Insights

**Scope:** Narrative generation service (using validated KPI values only), narrative panel UI, traceability from narrative claim to KPI source.  
**Dependencies:** Phase 6 locked; at least one validated KPI available.  
**Files/components likely affected:**
- `backend/app/services/narrative_generator.py`
- `backend/app/api/narrative.py`
- `frontend/src/components/NarrativePanel.tsx`
**Acceptance criteria:** FR-028 through FR-031 pass. AT-P7-001 through AT-P7-002 pass.  
**Automated tests:** pytest to verify every narrative claim references a validated KPI; test that the panel is absent when no KPIs are validated.  
**Regression tests:** All previous phase tests still pass; narrative values match the underlying validated KPIs.  
**Major risks:** AI hallucinating findings not present in validated data. Narrative panel shown prematurely.  
**Demonstration before lock:** Display a narrative, trace every claim to a specific validated KPI; show that the panel is absent when the dashboard has no validated KPIs.

---

### Phase 8 — Saved Configurations and Safe Reuse

**Scope:** Save dashboard configuration to SQLite, load saved configuration, compatibility check against new dataset, column remapping UI, mismatch explanation.  
**Dependencies:** Phase 7 locked.  
**Files/components likely affected:**
- `backend/app/services/config_store.py`
- `backend/app/services/config_compatibility.py`
- `backend/app/api/config.py`
- `backend/app/db/models.py` (DashboardConfig)
- `frontend/src/components/SaveConfigModal.tsx`
- `frontend/src/components/LoadConfigPanel.tsx`
**Acceptance criteria:** FR-032 through FR-035 pass. AT-P8-001 through AT-P8-003 pass.  
**Automated tests:** pytest for save/load round-trip; compatibility check with matching and mismatching schemas; undo/reject mismatch.  
**Regression tests:** All previous phase tests still pass.  
**Major risks:** Silent compatibility failures producing incorrect KPI values with a different dataset.  
**Demonstration before lock:** Save a configuration; apply it to a compatible dataset and show correct results; apply it to an incompatible dataset and show the mismatch explanation with resolution options.

---

### Phase 9 — Security, Regression Testing, and Deployment

**Scope:** Confirm localhost-only binding, full regression test suite, Docker deployment, end-to-end testing, documentation final review.  
**Dependencies:** Phase 8 locked; Docker installed.  
**Files/components likely affected:**
- `docker/Dockerfile.frontend`
- `docker/Dockerfile.backend`
- `docker/docker-compose.yml`
- `backend/app/core/config.py` (HOST binding)
- All test files — final regression pass.
**Acceptance criteria:** AT-P9-001 through AT-P9-003 pass. All Phase 1–8 acceptance tests pass in the Docker environment.  
**Automated tests:** Full pytest suite; frontend test suite; docker-compose smoke test.  
**Regression tests:** Complete regression of all 9 phases.  
**Major risks:** Docker not yet installed on dev machine. Environment differences between dev and Docker.  
**Demonstration before lock:** Run docker-compose from a clean directory; complete full Phase 1–9 acceptance test walkthrough; confirm all tests pass.

---

## 7. Phase Dependencies Graph

```
Phase 1 (Foundation)
    |
    v
Phase 2 (Upload + Inspect)   <-- Requires: Python installed, DL-002-006 approved
    |
    v
Phase 3 (Data Cleaning)      <-- Requires: Phase 2 locked
    |
    v
Phase 4 (KPI Engine)         <-- Requires: Phase 3 locked, Ollama installed + model pulled
    |
    v
Phase 5 (Validation)         <-- Requires: Phase 4 locked
    |
    v
Phase 6 (Dashboard)          <-- Requires: Phase 5 locked
    |
    v
Phase 7 (Narrative)          <-- Requires: Phase 6 locked
    |
    v
Phase 8 (Saved Configs)      <-- Requires: Phase 7 locked
    |
    v
Phase 9 (Deploy + Regression) <-- Requires: Phase 8 locked, Docker installed
```
