# PRODUCT REQUIREMENTS — Version 1
# AI-Guided Analytics Platform (dashboard_automation)

**Status:** DRAFT — PENDING APPROVAL  
**Document version:** 1.0.0  
**Created:** 2026-10-14  
**Last updated:** 2026-10-14  
**Phase:** 1 — Project Foundation

---

## 1. Purpose

This document is the authoritative source of Version 1 requirements for the AI-Guided Analytics Platform. It must remain in sync with the implementation. Changes require explicit written approval before implementation begins.

---

## 2. Product Vision

A private analytics web application that allows a **non-technical user** to upload business data files (Excel and CSV), inspect and clean the data with full auditability, define KPIs in natural language, and produce interactive dashboards with evidence-based narrative insights — entirely within a private environment, without sending uploaded data to external AI services by default.

The first validated use case is **HR analytics**. The architecture must support other business domains without requiring a complete redesign.

---

## 3. Core Design Principles (Non-negotiable)

| # | Principle | Implication |
|---|-----------|-------------|
| P1 | **Data integrity** | The original uploaded file must always be preserved unchanged. All operations occur on a working copy. |
| P2 | **Full auditability** | Every approved data-cleaning transformation must be logged with its approval status. No silent changes. |
| P3 | **Accuracy over decoration** | No invented numbers, fabricated findings, or hallucinated business definitions in production output. |
| P4 | **Privacy by default** | Uploaded business data must not leave the private environment unless the user explicitly enables an external AI service. |
| P5 | **Deterministic calculations** | KPI formulas are executed by a deterministic calculation engine, not by AI inference. AI assists with interpretation only. |
| P6 | **Transparency** | When data is insufficient or contradictory, the system explains the problem and requests clarification. It never fabricates a result. |
| P7 | **Usability** | A non-technical user must be able to complete core workflows without reading documentation. |
| P8 | **Maintainability** | Every phase must be testable, and tests must pass before the phase is approved and locked. |

---

## 4. Mandatory Requirements — Version 1

### 4.1 File Upload and Data Inspection (Phase 2)

- **FR-001** The application must accept Excel (.xlsx, .xls) and CSV (.csv) file uploads.
- **FR-002** The application must preserve the original file in private storage; all subsequent processing uses a separate working copy.
- **FR-003** On upload, the system must automatically inspect and display: column names, inferred data types, row counts, missing-value counts per column, duplicate row counts, and a sample of the first rows.
- **FR-004** The system must identify and flag data-quality issues (missing values, type mismatches, duplicate rows, outliers, inconsistent formatting) and suggest corrective actions with plain-language explanations.
- **FR-005** The system must present each suggested action individually for the user to approve or reject before any transformation is applied.

### 4.2 Approval-Based Data Cleaning (Phase 3)

- **FR-006** No data-cleaning transformation may be applied without explicit user approval of that specific action.
- **FR-007** Every approved transformation must be recorded in a persistent audit log.
- **FR-008** The user must be able to view the full audit log at any time.
- **FR-009** The user must be able to undo any approved transformation before finalising the cleaned dataset.
- **FR-010** The cleaned dataset must be stored separately and never overwrite the original.

### 4.3 AI-Guided KPI Engine (Phase 4)

- **FR-011** The user must be able to request KPIs in plain natural language.
- **FR-012** The AI layer must propose a calculation definition and ask only necessary clarifying questions.
- **FR-013** The system must present the proposed definition for user approval before executing.
- **FR-014** Approved KPI definitions must be stored and reusable.
- **FR-015** A deterministic calculation engine executes the approved formula.

### 4.4 Calculation Validation and Reconciliation (Phase 5)

- **FR-016** Every KPI calculation must be validated before display.
- **FR-017** The validation result must be visible alongside the KPI value.
- **FR-018** If validation fails, the system must explain and halt display of that KPI.

### 4.5 Adaptive Interactive Dashboard (Phase 6)

- **FR-019** The user selects which KPIs and charts to include.
- **FR-020** The layout adapts intelligently to components selected.
- **FR-021** Charts must be interactive (tooltips, zoom, filter-driven updates).
- **FR-022** Filters apply consistently to all components.
- **FR-023** Cross-filtering: selecting a value in one chart updates others.
- **FR-024** Drill-down or detail views where meaningful.
- **FR-025** All components use the same calculation definitions, periods, and filters.
- **FR-026** Clear loading, no-data, error, and empty states required.
- **FR-027** Design: navy #0A2540, white, light grey #F4F6F9, teal accent #2CA4A0.

### 4.6 Evidence-Based Narrative Insights (Phase 7)

- **FR-028** Narratives generated only from validated, calculated KPI values.
- **FR-029** Every narrative claim must be traceable to a specific validated fact.
- **FR-030** Narrative panel hidden when there are no meaningful findings.
- **FR-031** System must not invent trends, causes, or recommendations.

### 4.7 Saved Configurations and Reuse (Phase 8)

- **FR-032** User can save a complete dashboard configuration.
- **FR-033** Saved configuration is reusable with compatible new datasets.
- **FR-034** Incompatibility issues identified explicitly with resolution options.
- **FR-035** Warning displayed when configuration applied to un-cleaned dataset.

### 4.8 Privacy and AI Integration

- **FR-036** Uploaded data must not leave the private environment by default.
- **FR-037** Local AI model (Ollama) preferred when available and configured.
- **FR-038** External AI services are opt-in only, clearly labelled.
- **FR-039** Pluggable AI layer supports Ollama and a defined interface for further providers.

---

## 5. Optional Enhancements (Not in Version 1 Scope)

| ID | Enhancement |
|----|-------------|
| OE-001 | Multi-user access with roles and permissions |
| OE-002 | PostgreSQL or production database back-end |
| OE-003 | Scheduled automated report generation and email delivery |
| OE-004 | External data source connectors (databases, APIs) |
| OE-005 | PDF or image export of dashboards |
| OE-006 | Collaborative annotation of insights |
| OE-007 | Version history and rollback for datasets |
| OE-008 | Mobile-optimised layout |
| OE-009 | Embeddable dashboard widget |
| OE-010 | Additional file formats (JSON, Parquet, XML) |

---

## 6. Explicit Exclusions from Version 1

- Authentication, login, or session management.
- Multi-tenancy or user isolation.
- Any payment, billing, or subscription feature.
- Any external-facing public endpoint.
- Sending uploaded data to external AI APIs without explicit user opt-in.
- Fabricated, hallucinated, or placeholder data in any displayed result.
- Real-time streaming data ingestion.
- Deployment to cloud infrastructure (Docker and local deployment only in V1).

---

## 7. Non-Functional Requirements

| ID | Category | Requirement |
|----|----------|-------------|
| NFR-001 | Performance | UI must remain responsive during file processing; long operations show progress indicators. |
| NFR-002 | Data size | V1 must handle files up to 50,000 rows and 100 columns without errors. |
| NFR-003 | Error handling | All errors caught, logged, and presented in plain language with a suggested recovery action. |
| NFR-004 | Testability | Every calculation and data transformation must have automated tests. |
| NFR-005 | Auditability | Audit log must be persistent across sessions. |
| NFR-006 | Portability | Application runs on Windows (dev) and is portable to Linux/Mac via Docker. |

---

## 8. Approval Status

| Section | Status |
|---------|--------|
| Section 3 — Core Design Principles | DRAFT — PENDING APPROVAL |
| Section 4 — Mandatory Requirements | DRAFT — PENDING APPROVAL |
| Section 5 — Optional Enhancements | DRAFT — PENDING APPROVAL |
| Section 6 — Explicit Exclusions | DRAFT — PENDING APPROVAL |
| Section 7 — Non-Functional Requirements | DRAFT — PENDING APPROVAL |

> Nothing in this document is approved or locked until explicitly reviewed and confirmed by the project owner.
