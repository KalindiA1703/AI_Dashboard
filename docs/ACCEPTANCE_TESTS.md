# ACCEPTANCE TESTS
# AI-Guided Analytics Platform (dashboard_automation)

**Document version:** 1.0.0  
**Created:** 2026-10-14  
**Phase:** 1 — Project Foundation

> This document maps every functional requirement to one or more acceptance test cases.
> A phase may only be marked LOCKED after all its acceptance tests have passed and been reviewed by the project owner.

---

## Phase 1 — Project Foundation

### AT-P1-001: Workspace inspection documented

**Requirement:** Project owner instruction (Section A).  
**Test:** Review IMPLEMENTATION_STATUS.md and confirm that environment inventory is complete and accurate.  
**Pass criteria:**
- Node.js version recorded.
- Python status (not installed) recorded.
- Docker status (not installed) recorded.
- Ollama directory found but CLI not on PATH — recorded.
- Existing projects identified and documented.
**Status:** PENDING REVIEW

### AT-P1-002: Documentation files created

**Requirement:** Project owner instruction (Section F).  
**Test:** Verify existence and completeness of all six documents.  
**Pass criteria:**
- `docs/PRODUCT_REQUIREMENTS.md` exists and contains all required sections.
- `docs/ARCHITECTURE.md` exists and labels all proposals as unapproved.
- `docs/DECISION_LOG.md` exists and contains all Phase 1 decisions.
- `docs/IMPLEMENTATION_STATUS.md` exists and lists current blockers.
- `docs/ACCEPTANCE_TESTS.md` exists (this file).
- `docs/CHANGELOG.md` exists.
**Status:** PENDING REVIEW

### AT-P1-003: No application code created

**Requirement:** Project owner instruction (Section I).  
**Test:** Verify that no frontend, backend, or application source files exist.  
**Pass criteria:** Only the `docs/` directory exists under `dashboard_automation/`. No `frontend/`, `backend/`, `package.json`, or other application files exist.  
**Status:** PENDING REVIEW

### AT-P1-004: Roadmap documented for all 9 phases

**Requirement:** Project owner instruction (Section G).  
**Test:** Review ARCHITECTURE.md for the 9-phase roadmap section.  
**Pass criteria:** Each phase has: scope, dependencies, affected files/components, acceptance criteria, test types, risks, and demonstration criteria.  
**Status:** PENDING REVIEW

---

## Phase 2 — File Upload and Data Inspection

### AT-P2-001: File upload — Excel and CSV accepted

**Requirement:** FR-001  
**Test:** Upload a valid `.xlsx` file and a valid `.csv` file.  
**Pass criteria:** Both files are accepted without error. A success confirmation is displayed.

### AT-P2-002: Original file preserved

**Requirement:** FR-002  
**Test:** Upload a file, perform any subsequent action, then verify the original file is byte-identical to the uploaded file.  
**Pass criteria:** `hash(original) == hash(uploaded)` at all times.

### AT-P2-003: Data inspection displayed

**Requirement:** FR-003  
**Test:** Upload a CSV with known content. Verify the inspection panel shows correct column names, types, row count, missing values per column, duplicate row count, and a data sample.  
**Pass criteria:** All displayed values match known ground truth in the test file.

### AT-P2-004: Data quality issues flagged

**Requirement:** FR-004  
**Test:** Upload a CSV with intentional quality issues (missing values, duplicates, type mismatches).  
**Pass criteria:** Each issue is identified and displayed with a plain-language explanation and a suggested corrective action.

### AT-P2-005: Suggestions presented individually

**Requirement:** FR-005  
**Test:** With quality issues flagged, verify that each suggestion is presented as a separate, independently approvable item.  
**Pass criteria:** User can approve or reject each suggestion without affecting others.

---

## Phase 3 — Approval-Based Data Cleaning

### AT-P3-001: No transformation without approval

**Requirement:** FR-006  
**Test:** Verify that the working dataset is unchanged until at least one transformation is explicitly approved.  
**Pass criteria:** The working dataset is byte-identical to the original until the first approval action is recorded.

### AT-P3-002: Audit log entry created on approval

**Requirement:** FR-007  
**Test:** Approve a transformation and query the audit log.  
**Pass criteria:** A log entry exists containing: action type, affected column(s), transformation applied, timestamp, and status=APPROVED.

### AT-P3-003: Audit log visible to user

**Requirement:** FR-008  
**Test:** Navigate to the audit log view.  
**Pass criteria:** All transformation entries are displayed in chronological order.

### AT-P3-004: Undo approved transformation

**Requirement:** FR-009  
**Test:** Approve a transformation, then undo it.  
**Pass criteria:** The working dataset reverts to its pre-transformation state. The audit log records the undo action.

### AT-P3-005: Cleaned dataset stored separately

**Requirement:** FR-010  
**Test:** After cleaning, verify file storage.  
**Pass criteria:** `originals/` contains the untouched original. `working/` contains the cleaned version. The original is unmodified.

---

## Phase 4 — AI-Guided KPI Engine

### AT-P4-001: Natural language KPI request accepted

**Requirement:** FR-011  
**Test:** Type "What is the average employee tenure by department?" and submit.  
**Pass criteria:** The system responds with a proposed calculation definition without error.

### AT-P4-002: AI asks only necessary clarifying questions

**Requirement:** FR-012  
**Test:** Submit an unambiguous KPI request and verify no clarifying questions are asked.  
**Pass criteria:** For an unambiguous request, the system proceeds directly to proposing a definition without asking questions.

### AT-P4-003: Proposed definition presented for approval

**Requirement:** FR-013  
**Test:** Submit a KPI request and verify the proposed definition is displayed for review before execution.  
**Pass criteria:** The definition is shown with column mappings and formula logic. Execution does not begin until the user approves.

### AT-P4-004: KPI definition stored and reusable

**Requirement:** FR-014  
**Test:** Approve a KPI definition, then reload the application and verify the definition is still available.  
**Pass criteria:** Definition persists across sessions.

### AT-P4-005: Deterministic engine executes formula

**Requirement:** FR-015  
**Test:** Run the same approved KPI formula on the same dataset twice.  
**Pass criteria:** Both results are identical. The formula is executed by the Python calculation engine, not an AI model.

---

## Phase 5 — Calculation Validation and Reconciliation

### AT-P5-001: Validation runs before display

**Requirement:** FR-016  
**Test:** Calculate a KPI and intercept the API response to verify validation occurs before the result is returned.  
**Pass criteria:** API response includes a `validation_status` field with value PASS before the value is displayed.

### AT-P5-002: Validation status visible alongside KPI

**Requirement:** FR-017  
**Test:** Display a calculated KPI.  
**Pass criteria:** A clear validation indicator (PASS / WARNING / FAIL) is shown next to the KPI value in the UI.

### AT-P5-003: Failed validation halts display

**Requirement:** FR-018  
**Test:** Inject an invalid KPI result (e.g., NaN, negative tenure) and verify display behaviour.  
**Pass criteria:** The KPI value is NOT displayed. An explanation of the validation failure is shown. A resolution path is offered.

---

## Phase 6 — Adaptive Interactive Dashboard

### AT-P6-001: Component selection drives layout

**Requirement:** FR-019, FR-020  
**Test:** Select 2 KPI cards only. Then add 2 charts. Verify layout adapts in both cases.  
**Pass criteria:** No large blank areas. All selected components are visible and balanced.

### AT-P6-002: Charts are interactive

**Requirement:** FR-021  
**Test:** Hover over a data point in a chart.  
**Pass criteria:** A tooltip appears with the correct value. Zoom works where applicable.

### AT-P6-003: Filters apply consistently

**Requirement:** FR-022, FR-025  
**Test:** Apply a department filter. Verify all visible KPIs and charts update to reflect the filter.  
**Pass criteria:** Every displayed value reflects the same filtered dataset. No component shows unfiltered data.

### AT-P6-004: Cross-filtering works

**Requirement:** FR-023  
**Test:** Click a bar in a bar chart. Verify other charts update to show only data for the selected value.  
**Pass criteria:** All affected charts are updated correctly and promptly.

### AT-P6-005: UI states are handled

**Requirement:** FR-026  
**Test:** (a) Load a dashboard — verify loading state is shown. (b) Apply a filter with no matching data — verify empty state. (c) Simulate an API error — verify error state.  
**Pass criteria:** Each state displays a clear, appropriately styled message.

---

## Phase 7 — Evidence-Based Narrative Insights

### AT-P7-001: Narratives only from validated data

**Requirement:** FR-028, FR-029  
**Test:** Generate a narrative for a dashboard. Verify each claim in the narrative references a specific validated KPI.  
**Pass criteria:** Every claim in the narrative has a traceable validated KPI source. No claim is invented.

### AT-P7-002: Narrative panel hidden when empty

**Requirement:** FR-030  
**Test:** Display a dashboard with no validated KPIs.  
**Pass criteria:** The narrative panel is not shown.

---

## Phase 8 — Saved Configurations and Safe Reuse

### AT-P8-001: Configuration saved completely

**Requirement:** FR-032  
**Test:** Save a dashboard configuration. Inspect the saved record.  
**Pass criteria:** Saved record contains KPI definitions, chart types, layout, filters, and narrative settings.

### AT-P8-002: Compatible reuse works correctly

**Requirement:** FR-033  
**Test:** Apply a saved configuration to a new dataset with the same column structure.  
**Pass criteria:** Dashboard loads correctly. All KPIs calculate correctly on the new dataset.

### AT-P8-003: Incompatible reuse is rejected with explanation

**Requirement:** FR-034  
**Test:** Apply a saved configuration to a dataset with different column names.  
**Pass criteria:** The system identifies the specific mismatches and offers resolution options. It does not silently produce wrong results.

---

## Phase 9 — Security, Regression Testing, and Deployment

### AT-P9-001: Application binds to localhost only

**Requirement:** DL-010 (privacy and security)  
**Test:** Verify the backend server listens only on 127.0.0.1.  
**Pass criteria:** No external network interface is bound.

### AT-P9-002: Full regression suite passes

**Requirement:** P8 (Maintainability)  
**Test:** Run the complete pytest suite and frontend test suite.  
**Pass criteria:** All tests pass with zero failures or skips.

### AT-P9-003: Docker deployment works

**Requirement:** NFR-006  
**Test:** Run `docker-compose up` from a clean environment.  
**Pass criteria:** Both frontend and backend start without errors. All Phase 1–8 acceptance tests pass in the Docker environment.

---

## Architectural & Non-Negotiable Risk Prevention Tests (T-01 through T-13)

### T-01: Ingestion Safety, File Locking, and Quota Bounds
**Requirement:** FR-001, FR-002, NFR-001  
**Scope:** Raw file ingestion via streaming pipeline.  
**Pass Criteria:**
- Enforces strict streaming limit (50 MiB default); requests exceeding limit are rejected with HTTP 413 before disk saturation.
- Magic-byte verification rejects spoofed file extensions.
- Original file is stored with OS-level read-only file permissions (`S_IREAD` / Win32 `FILE_ATTRIBUTE_READONLY`) and exclusive shared-read lock.
- SHA-256 of original file matches uploaded payload hash exactly.
**Status:** NOT RUN (Awaiting backend implementation)

### T-02: Baseline Reconstruction and Deterministic Logical Fingerprint
**Requirement:** FR-002, DL-014  
**Scope:** Canonical data fingerprinting across restarts.  
**Pass Criteria:**
- Reconstructed dataframe matches original ingestion logical fingerprint byte-for-byte.
- Length-prefixed binary TLV encoding deterministically serializes schema and cell values.
- IEEE 754 quiet NaN (`0x7FF8000000000000`) is preserved as distinct from NULL (`0x00`).
**Status:** NOT RUN (Awaiting backend implementation)

### T-03: Single Checkpoint Naming Convention and Quota Allocation
**Requirement:** DL-012, DL-013  
**Scope:** Snapshot creation and physical vs. logical quota tracking.  
**Pass Criteria:**
- All checkpoint files adhere to `cp_s<SS>_e<EE>_<NNN>.parquet` where `<NNN>` strictly equals the State Index.
- Logical quota accounts for exact on-disk bytes of active branch snapshots (250 MiB default).
- Physical disk space reserves `working.parquet` + `working.parquet.tmp` + 50 MiB OS safety buffer before initiating transformation.
**Status:** NOT RUN (Awaiting backend implementation)

### T-04: Non-Destructive Branch Commit and Verification Pruning
**Requirement:** DL-013  
**Scope:** Checkpoint branching from historical undo state.  
**Pass Criteria:**
- When a new transformation is applied from an earlier state, a new epoch root is written and verified before old abandoned checkpoints are pruned.
- If staging fails or validation errors occur, old branch checkpoints remain intact and available for undo.
**Status:** NOT RUN (Awaiting backend implementation)

### T-05: Scoped Kernel Network Isolation Audit (Approved Loopback vs. Non-Loopback)
**Requirement:** FR-036, DL-010, DL-016  
**Scope:** ETW monitoring of `Microsoft-Windows-Kernel-Network` (`{7DD42A49-5329-4832-8DFD-43D979153A88}`) on the application process tree enclosed in a Windows Job Object.  
**Pass Criteria:**
- Approved Loopback: Event IDs `10`, `12`, `26`, `28`, `42`, `58` destined strictly to IPv4 `127.0.0.0/8` or IPv6 `::1/128` (e.g. 127.0.0.1 for local UI/backend/local Ollama API communication) are permitted and logged.
- Zero Non-Loopback Traffic: Exactly 0 outbound connect attempts or send events to any non-loopback address (external internet, LAN, broadcast, multicast).
- Trace Integrity: `EventsLost == 0` and `BuffersLost == 0`.
- Process Attribution: 100% of pipeline child processes confirmed assigned to Job Object prior to execution. Any untracked PID or ambiguous attribution fails the test.
**Fail Criteria:**
- Any connect attempt (Event 12/28) or send (Event 10/26/42/58) to a non-loopback destination.
- Any event loss or buffer loss (`TRACE_INCONCLUSIVE`).
**Status:** NOT RUN (Awaiting backend implementation & test harness)

### T-06: Calculation Determinism and Formula Audit Trail
**Requirement:** FR-015, FR-016, DL-008  
**Scope:** Metric and KPI formula execution.  
**Pass Criteria:**
- Formulas are executed solely by deterministic Python/Pandas logic, never generated or computed ad-hoc by LLM output.
- All formula steps, intermediate states, and exact cell calculations are auditable and reproducible across repeated runs.
**Status:** NOT RUN (Awaiting backend implementation)

### T-07: Ingestion Settings Recording and Baseline Verification
**Requirement:** DL-014  
**Scope:** Parser metadata recording.  
**Pass Criteria:**
- Ingestion metadata stores exact encoding, delimiter, header row index, quote characters, and parser version.
- Re-parsing with recorded metadata produces identical row/column count and logical fingerprint.
**Status:** NOT RUN (Awaiting backend implementation)

### T-08: Orphan Checkpoint Redundancy Verification and Preservation
**Requirement:** DL-017  
**Scope:** Startup reconciliation when unreferenced checkpoint files are found on disk.  
**Pass Criteria:**
- Redundant Checkpoint: If `sha256(orphan)` matches `working.parquet` or a registered checkpoint, file is moved to `checkpoints/quarantine/` and excluded from quota pruning.
- Unique Checkpoint: If `sha256(orphan)` does not match any known snapshot, the reconciler preserves the file, halts automatic startup, sets dataset status to `RECOVERY_REQUIRED`, and raises `WARN_UNREFERENCED_UNIQUE_CHECKPOINT`. Zero files are deleted.
**Status:** NOT RUN (Awaiting backend implementation)

### T-09: Crash Injection During Checkpoint Pruning
**Requirement:** DL-017  
**Scope:** Two-phase mark-and-sweep pruning crash resilience.  
**Pass Criteria:**
- If process crashes after SQLite marks a record `TOMBSTONED` but before physical deletion, reconciler on restart completes file removal and purges metadata cleanly.
- Active state and valid checkpoints remain untouched.
**Status:** NOT RUN (Awaiting backend implementation)

### T-10: Working File Hash Ambiguity Fail-Stop
**Requirement:** DL-018  
**Scope:** Corrupted or unverified working file detection.  
**Pass Criteria:**
- If `sha256(working.parquet)` matches neither `H_BEFORE` nor `H_AFTER`, reconciler refuses to overwrite with any checkpoint, locks dataset, and transitions to `RECOVERY_REQUIRED`.
**Status:** NOT RUN (Awaiting backend implementation)

### T-11: Canonical Unicode Header Disambiguation Test
**Requirement:** DL-020  
**Scope:** Input schema normalization and collision-free column renaming.  
**Pass Criteria:**
- Uses Unicode NFC + casefold (accent-preserving).
- Input `["Role", "role", "rôle", "role__dup1", "ROLE"]` resolves deterministically to `["Role", "role__dup2", "rôle", "role__dup1", "role__dup3"]`.
- Original display names preserved in metadata; canonical identifiers collision-free.
**Status:** NOT RUN (Awaiting backend implementation)

### T-12: Raw CSV High-Precision Decimal Ingestion Test
**Requirement:** DL-021  
**Scope:** Preventing silent float truncation on high-precision numeric tokens in CSV text.  
**Pass Criteria:**
- Tokens with >15 significant digits that cannot round-trip through IEEE 754 `Float64` without precision loss trigger `ERR_UNSUPPORTED_DECIMAL_PRECISION`.
- Ingestion halts before converting to float or writing corrupted data.
**Status:** NOT RUN (Awaiting backend implementation)

### T-13: Deterministic STAGED Recovery with Missing/Corrupted Staging File
**Requirement:** DL-018  
**Scope:** Crash recovery from `STAGED` operation state.  
**Pass Criteria:**
- If `working.parquet` matches `H_AFTER`: roll forward to `APPLIED`.
- If `working.parquet` matches `H_BEFORE` and `working.parquet.tmp` matches `H_AFTER`: roll forward via `os.replace` to `APPLIED`.
- If `working.parquet` matches `H_BEFORE` and `working.parquet.tmp` is missing or corrupt: abort safely, delete tmp, mark `ABORTED`, preserving `H_BEFORE`.
- If a crash occurs during recovery itself, the reconciler repeats the exact same evaluation without state divergence.
**Status:** NOT RUN (Awaiting backend implementation)

