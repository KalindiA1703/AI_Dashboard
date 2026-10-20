import React, { useState, useEffect } from "react";
import type {
  InspectionResponse,
  QualityIssue,
  CleaningAction,
  CleaningPreviewResponse,
  IssueStatus,
  OperationHistoryItem,
  QualityProfileResponse
} from "../types";
import { API_BASE_URL } from "../config/api";

interface InspectionViewProps {
  inspection: InspectionResponse;
  onReset: () => void;
  onUpdateInspection: (data: InspectionResponse) => void;
  onConfirmReadiness?: () => void;
  onSaveDraftAndExit?: () => void;
}

export const InspectionView: React.FC<InspectionViewProps> = ({
  inspection,
  onReset,
  onUpdateInspection,
  onConfirmReadiness,
  onSaveDraftAndExit,
}) => {
  // Navigation / View Tabs
  const [activeTab, setActiveTab] = useState<"cleaning" | "explorer" | "history">("cleaning");
  const [cleaningSubView, setCleaningSubView] = useState<"overview" | "guided" | "final">("overview");

  // Quality Issues & Review State
  const [qualityIssues, setQualityIssues] = useState<QualityIssue[]>([]);
  const [checksPerformed, setChecksPerformed] = useState<string[]>([]);
  const [checksNotPerformed, setChecksNotPerformed] = useState<string[]>([]);
  const [profilingLimitations, setProfilingLimitations] = useState<string[]>([]);
  const [isLoadingIssues, setIsLoadingIssues] = useState(false);
  const [currentIssueIndex, setCurrentIssueIndex] = useState(0);
  const [issueStatuses, setIssueStatuses] = useState<Record<string, IssueStatus>>({});

  // Selected Action & Custom Parameters
  const [selectedAction, setSelectedAction] = useState<CleaningAction | null>(null);
  const [customParamValue, setCustomParamValue] = useState<string>("");

  const [candidateKeyColumns, setCandidateKeyColumns] = useState<string[]>([]);
  const [selectedKeyColumn, setSelectedKeyColumn] = useState<string>("");

  const handleKeyColumnChange = (newKey: string) => {
    setSelectedKeyColumn(newKey);
    fetchQualityProfileWithKey(newKey);
    setCurrentIssueIndex(0);
    setPreviewData(null);
  };

  // Preview & Approval State
  const [previewData, setPreviewData] = useState<CleaningPreviewResponse | null>(null);
  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [isApplying, setIsApplying] = useState(false);
  const [isUndoing, setIsUndoing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccessMessage, setActionSuccessMessage] = useState<string | null>(null);

  // Audit History
  const [historyItems, setHistoryItems] = useState<OperationHistoryItem[]>([]);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);

  // Clipboard Fingerprint
  const [copiedFingerprint, setCopiedFingerprint] = useState(false);

  const stateIndex = inspection.state_index ?? 0;

  const copyFingerprint = () => {
    navigator.clipboard.writeText(inspection.logical_fingerprint);
    setCopiedFingerprint(true);
    setTimeout(() => setCopiedFingerprint(false), 2000);
  };

  const handleDownloadCleanedReport = (format: "xlsx" | "csv" = "xlsx") => {
    const url = `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/export?format=${format}`;
    const link = document.createElement("a");
    link.href = url;
    link.setAttribute("download", `cleaned_${inspection.original_filename.replace(/\.[^/.]+$/, "")}_state${stateIndex}.${format}`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  // Load backend-driven quality issues and recommendations
  const fetchQualityProfileWithKey = async (keyCol?: string) => {
    setIsLoadingIssues(true);
    try {
      const activeKey = keyCol !== undefined ? keyCol : selectedKeyColumn;
      const url = activeKey
        ? `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/profile?key_column=${encodeURIComponent(activeKey)}`
        : `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/profile`;

      const resp = await fetch(url);
      if (resp.ok) {
        const data: QualityProfileResponse = await resp.json();
        const issues = data.issues || [];
        setQualityIssues(issues);
        setChecksPerformed(data.checks_performed || []);
        setChecksNotPerformed(data.checks_not_performed || []);
        setProfilingLimitations(data.limitations || []);
        if (data.candidate_key_columns && data.candidate_key_columns.length > 0) {
          setCandidateKeyColumns(data.candidate_key_columns);
        } else {
          setCandidateKeyColumns(inspection.columns.map((c) => c.name));
        }

        // Initialize statuses for any new issues
        setIssueStatuses((prev) => {
          const updated = { ...prev };
          issues.forEach((issue) => {
            if (!updated[issue.id]) {
              updated[issue.id] = "pending";
            }
          });
          return updated;
        });

        // Set default selected action for current issue
        if (issues.length > 0) {
          const current = issues[currentIssueIndex] || issues[0];
          if (current.recommended_actions && current.recommended_actions.length > 0) {
            setSelectedAction(current.recommended_actions[0]);
          }
        }
      }
    } catch {
      // Retain existing state on failure
    } finally {
      setIsLoadingIssues(false);
    }
  };

  const fetchQualityProfile = () => fetchQualityProfileWithKey();

  // Load audit history
  const fetchAuditHistory = async () => {
    setIsLoadingHistory(true);
    try {
      const resp = await fetch(`${API_BASE_URL}/api/datasets/${inspection.dataset_id}/history`);
      if (resp.ok) {
        const data = await resp.json();
        setHistoryItems(data.history || []);
      }
    } catch {
      // Retain existing state
    } finally {
      setIsLoadingHistory(false);
    }
  };

  useEffect(() => {
    fetchQualityProfile();
    fetchAuditHistory();
  }, [inspection.dataset_id, inspection.working_hash]);

  const currentIssue: QualityIssue | undefined = qualityIssues[currentIssueIndex];

  useEffect(() => {
    if (currentIssue && currentIssue.recommended_actions?.length > 0) {
      setSelectedAction(currentIssue.recommended_actions[0]);
      setCustomParamValue("");
      setPreviewData(null);
      setActionError(null);
    }
  }, [currentIssueIndex, qualityIssues]);

  // Request preview without mutating dataset
  const handleRequestPreview = async (actionItem?: CleaningAction) => {
    const act = actionItem || selectedAction;
    if (!act) return;

    setActionError(null);
    setActionSuccessMessage(null);
    setIsPreviewLoading(true);

    const params = { ...act.params };
    if (act.action === "fill_null" && params.method === "constant" && customParamValue.trim() !== "") {
      params.value = customParamValue.trim();
    }

    try {
      const resp = await fetch(`${API_BASE_URL}/api/datasets/${inspection.dataset_id}/clean/preview`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: act.action,
          params: params
        })
      });

      if (resp.ok) {
        const data: CleaningPreviewResponse = await resp.json();
        setPreviewData(data);
      } else {
        const errJson = await resp.json();
        setActionError(errJson.detail || "Failed to generate preview.");
      }
    } catch (err: any) {
      setActionError(`Connection error: ${err.message}`);
    } finally {
      setIsPreviewLoading(false);
    }
  };

  // Cancel preview without changing dataset
  const handleCancelPreview = () => {
    setPreviewData(null);
    setActionError(null);
  };

  // Explicit approval to apply transformation
  const handleConfirmAndApply = async () => {
    if (!selectedAction) return;

    setIsApplying(true);
    setActionError(null);

    const params = { ...selectedAction.params };
    if (selectedAction.action === "fill_null" && params.method === "constant" && customParamValue.trim() !== "") {
      params.value = customParamValue.trim();
    }

    try {
      const resp = await fetch(`${API_BASE_URL}/api/datasets/${inspection.dataset_id}/clean/apply`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: selectedAction.action,
          params: params,
          approved: true // Explicit user approval
        })
      });

      if (resp.ok) {
        const updatedData: InspectionResponse = await resp.json();
        setActionSuccessMessage(
          `Operation successfully applied: ${updatedData.operation_summary || "Transformation completed."} (State ${updatedData.state_index})`
        );

        if (currentIssue) {
          setIssueStatuses((prev) => ({ ...prev, [currentIssue.id]: "resolved" }));
        }

        onUpdateInspection(updatedData);
        setPreviewData(null);
        fetchAuditHistory();

        // Advance to next pending issue if available
        if (currentIssueIndex < qualityIssues.length - 1) {
          setCurrentIssueIndex(currentIssueIndex + 1);
        } else {
          setCleaningSubView("final");
        }
      } else {
        const errJson = await resp.json();
        setActionError(errJson.detail || "Failed to apply transformation.");
      }
    } catch (err: any) {
      setActionError(`Connection error: ${err.message}`);
    } finally {
      setIsApplying(false);
    }
  };

  // Skip or defer current issue
  const handleSkipIssue = () => {
    if (!currentIssue) return;
    setIssueStatuses((prev) => ({ ...prev, [currentIssue.id]: "skipped" }));
    setPreviewData(null);
    if (currentIssueIndex < qualityIssues.length - 1) {
      setCurrentIssueIndex(currentIssueIndex + 1);
    } else {
      setCleaningSubView("final");
    }
  };

  // Reject / Keep As-Is
  const handleRejectIssue = () => {
    if (!currentIssue) return;
    setIssueStatuses((prev) => ({ ...prev, [currentIssue.id]: "rejected" }));
    setPreviewData(null);
    if (currentIssueIndex < qualityIssues.length - 1) {
      setCurrentIssueIndex(currentIssueIndex + 1);
    } else {
      setCleaningSubView("final");
    }
  };

  // Undo last operation
  const handleUndo = async () => {
    if (stateIndex <= 0) return;

    setIsUndoing(true);
    setActionError(null);
    setActionSuccessMessage(null);

    try {
      const resp = await fetch(`${API_BASE_URL}/api/datasets/${inspection.dataset_id}/undo`, {
        method: "POST"
      });

      if (resp.ok) {
        const restoredData: InspectionResponse = await resp.json();
        setActionSuccessMessage(
          `Undo successful: Reverted from State ${stateIndex} to State ${restoredData.state_index}. Previous logical fingerprint verified.`
        );
        onUpdateInspection(restoredData);
        fetchAuditHistory();
      } else {
        const errJson = await resp.json();
        setActionError(errJson.detail || "Undo failed.");
      }
    } catch (err: any) {
      setActionError(`Connection error: ${err.message}`);
    } finally {
      setIsUndoing(false);
    }
  };

  // Progress metrics
  const totalIssuesCount = qualityIssues.length;
  const confirmedIssues = qualityIssues.filter((i) => i.severity === "confirmed_issue");
  const potentialAnomalies = qualityIssues.filter((i) => i.severity === "potential_anomaly");

  const resolvedCount = Object.values(issueStatuses).filter((s) => s === "resolved").length;
  const skippedCount = Object.values(issueStatuses).filter((s) => s === "skipped").length;
  const rejectedCount = Object.values(issueStatuses).filter((s) => s === "rejected").length;
  const pendingCount = Math.max(0, totalIssuesCount - (resolvedCount + skippedCount + rejectedCount));
  const progressPercent = totalIssuesCount > 0 ? Math.round(((resolvedCount + skippedCount + rejectedCount) / totalIssuesCount) * 100) : 100;

  const totalCells = inspection.row_count * inspection.column_count;
  const totalMissing = inspection.columns.reduce((sum, col) => sum + col.null_count, 0);
  const totalMissingPct = totalCells > 0 ? ((totalMissing / totalCells) * 100).toFixed(1) : "0.0";

  const duplicateKeyIssue = qualityIssues.find((i) => i.category === "duplicate_key");
  const exactDuplicateIssue = qualityIssues.find((i) => i.category === "duplicate_rows");

  return (
    <div className="inspection-view">
      {/* Header bar */}
      <div className="inspection-header">
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "0.35rem" }}>
            <h2 className="dataset-title">{inspection.dataset_name}</h2>
            <span className="badge badge-secure">
              State {stateIndex} {stateIndex === 0 ? "Initial Ingestion" : "Active Working Copy"}
            </span>
            {inspection.epoch_index && (
              <span className="badge badge-phase">Epoch {inspection.epoch_index}</span>
            )}
          </div>
          <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
            <span className="meta-pill">Original: {inspection.original_filename}</span>
            <span className="meta-pill">ID: {inspection.dataset_id.slice(0, 8)}...</span>
            <span className="meta-pill">{inspection.row_count.toLocaleString()} rows × {inspection.column_count} cols</span>
          </div>
        </div>

        <div style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
          <button
            className="btn btn-secondary"
            onClick={() => handleDownloadCleanedReport("xlsx")}
            title="Download updated report as an Excel spreadsheet (.xlsx)"
            style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem" }}
          >
            <span>📥 Download Cleaned Excel</span>
          </button>
          {stateIndex > 0 && (
            <button
              className="btn btn-secondary"
              onClick={handleUndo}
              disabled={isUndoing}
              title="Revert working file to previous verified checkpoint"
            >
              {isUndoing ? "Reverting..." : "↺ Undo Last Change"}
            </button>
          )}
          {pendingCount === 0 && (
            <button
              id="header-confirm-readiness-btn"
              className="btn btn-primary"
              onClick={() => {
                if (onConfirmReadiness) onConfirmReadiness();
              }}
              style={{ background: "var(--accent-emerald)", fontWeight: 700 }}
              title="Dataset is ready. Proceed to Theme Selection."
            >
              ✓ Confirm Readiness →
            </button>
          )}
          {onSaveDraftAndExit && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={onSaveDraftAndExit}
              style={{
                borderColor: "rgba(245, 158, 11, 0.4)",
                color: "#f59e0b",
                fontWeight: 600,
              }}
              title="Save current cleaning & inspection progress as draft and return to Home"
            >
              💾 Save Draft & Exit
            </button>
          )}
          <button className="btn btn-secondary" onClick={onReset}>
            Upload Another Dataset
          </button>
        </div>
      </div>

      {/* Notifications */}
      {actionSuccessMessage && (
        <div className="alert-banner alert-success">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <polyline points="20 6 9 17 4 12" />
          </svg>
          <div>{actionSuccessMessage}</div>
        </div>
      )}

      {actionError && (
        <div className="alert-banner alert-error">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="8" x2="12" y2="12" />
            <line x1="12" y1="16" x2="12.01" y2="16" />
          </svg>
          <div>
            <strong>Error:</strong> {actionError}
          </div>
        </div>
      )}

      {/* Primary Navigation Tabs */}
      <div className="view-tabs">
        <button
          className={`view-tab ${activeTab === "cleaning" ? "active" : ""}`}
          onClick={() => setActiveTab("cleaning")}
        >
          <span>Data Quality & Cleaning</span>
          {totalIssuesCount > 0 && (
            <span className="tab-badge">
              {pendingCount > 0 ? `${pendingCount} Pending` : "Complete"}
            </span>
          )}
        </button>

        <button
          className={`view-tab ${activeTab === "explorer" ? "active" : ""}`}
          onClick={() => setActiveTab("explorer")}
        >
          <span>Data & Schema Explorer</span>
          <span className="tab-badge">{inspection.column_count} Columns</span>
        </button>

        <button
          className={`view-tab ${activeTab === "history" ? "active" : ""}`}
          onClick={() => {
            setActiveTab("history");
            fetchAuditHistory();
          }}
        >
          <span>Audit Trail & Recovery</span>
          <span className="tab-badge">{historyItems.length} Operations</span>
        </button>
      </div>

      {/* TAB 1: DATA QUALITY & CLEANING */}
      {activeTab === "cleaning" && (
        <div>
          {/* Sub-navigation inside Quality & Cleaning */}
          <div style={{ display: "flex", gap: "0.5rem", marginBottom: "1.25rem" }}>
            <button
              className={`btn ${cleaningSubView === "overview" ? "btn-primary" : "btn-secondary"}`}
              style={{ fontSize: "0.85rem", padding: "0.45rem 1rem" }}
              onClick={() => setCleaningSubView("overview")}
            >
              📊 Screen A — Quality Overview
            </button>
            <button
              className={`btn ${cleaningSubView === "guided" ? "btn-primary" : "btn-secondary"}`}
              style={{ fontSize: "0.85rem", padding: "0.45rem 1rem" }}
              onClick={() => setCleaningSubView("guided")}
            >
              ⚡ Screen B & C — Guided Issue Review {pendingCount > 0 ? `(${pendingCount} Pending)` : ""}
            </button>
            <button
              className={`btn ${cleaningSubView === "final" ? "btn-primary" : "btn-secondary"}`}
              style={{ fontSize: "0.85rem", padding: "0.45rem 1rem" }}
              onClick={() => setCleaningSubView("final")}
            >
              ★ Step 8 — Final Readiness Review
            </button>
          </div>

          {/* SCREEN A: QUALITY OVERVIEW */}
          {cleaningSubView === "overview" && (
            <div>
              {/* Unique Identifier Configuration for Accurate Duplicate Detection */}
              <div className="unique-identifier-card">
                <div className="unique-identifier-header">
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", marginBottom: "0.35rem" }}>
                      <span className="badge badge-phase" style={{ fontSize: "0.75rem" }}>
                        🔑 Step 1: Duplicate Detection Key
                      </span>
                      <h3 style={{ fontSize: "1.18rem", fontWeight: 700, margin: 0 }}>
                        Which column is the unique identifier in your sheet?
                      </h3>
                    </div>
                    <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", margin: 0 }}>
                      Specify the primary unique identifier column in this sheet. Any rows sharing the same identifier will be detected and reported as duplicate errors.
                    </p>
                  </div>

                  <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                    <label style={{ fontSize: "0.85rem", color: "var(--text-secondary)", fontWeight: 600 }}>
                      Identifier Column:
                    </label>
                    <select
                      className="input"
                      style={{ padding: "0.45rem 0.8rem", fontSize: "0.85rem", width: "auto", minWidth: "200px" }}
                      value={selectedKeyColumn}
                      onChange={(e) => handleKeyColumnChange(e.target.value)}
                    >
                      <option value="">-- None (Exact Full-Row Match) --</option>
                      {candidateKeyColumns.map((col) => (
                        <option key={col} value={col}>
                          {col} {col.toLowerCase().endsWith("id") || col.toLowerCase().endsWith("_id") || col.toLowerCase().endsWith("code") || col.toLowerCase().endsWith("number") || col.toLowerCase().endsWith("key") ? "★ (Detected Key)" : ""}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Candidate key quick-select pills */}
                {candidateKeyColumns.length > 0 && (
                  <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap", marginBottom: "1rem" }}>
                    <span style={{ fontSize: "0.78rem", color: "var(--text-muted)", textTransform: "uppercase", fontWeight: 600 }}>
                      Suggested Key Columns:
                    </span>
                    {candidateKeyColumns.slice(0, 5).map((col) => {
                      const isSelected = selectedKeyColumn === col;
                      const isProbableKey = col.toLowerCase().endsWith("id") || col.toLowerCase().endsWith("_id") || col.toLowerCase().endsWith("code") || col.toLowerCase().endsWith("number") || col.toLowerCase().endsWith("key");
                      return (
                        <button
                          key={col}
                          type="button"
                          className={`key-pill-button ${isSelected ? "active" : ""}`}
                          onClick={() => handleKeyColumnChange(isSelected ? "" : col)}
                        >
                          <span>{col}</span>
                          {isProbableKey && (
                            <span className="key-pill-tag">Detected Key</span>
                          )}
                        </button>
                      );
                    })}
                    {selectedKeyColumn && (
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ fontSize: "0.75rem", padding: "0.3rem 0.65rem" }}
                        onClick={() => handleKeyColumnChange("")}
                      >
                        ✕ Clear Key (Full Row Match)
                      </button>
                    )}
                  </div>
                )}

                {/* Live Duplicate Scan Feedback Banner */}
                {selectedKeyColumn ? (
                  duplicateKeyIssue ? (
                    <div
                      className="alert-banner alert-error"
                      style={{ margin: 0, padding: "0.85rem 1.15rem", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                          <circle cx="12" cy="12" r="10" />
                          <line x1="12" y1="8" x2="12" y2="12" />
                          <line x1="12" y1="16" x2="12.01" y2="16" />
                        </svg>
                        <div>
                          <strong>Duplicate Error Detected:</strong> Found <strong>{duplicateKeyIssue.affected_count.toLocaleString()} duplicate record(s)</strong> sharing the same Unique Identifier <code>{selectedKeyColumn}</code>.
                        </div>
                      </div>
                      <button
                        className="btn btn-primary"
                        style={{ fontSize: "0.8rem", padding: "0.4rem 0.85rem", whiteSpace: "nowrap" }}
                        onClick={() => {
                          const idx = qualityIssues.findIndex((i) => i.id === duplicateKeyIssue.id);
                          if (idx >= 0) setCurrentIssueIndex(idx);
                          setCleaningSubView("guided");
                        }}
                      >
                        Review & Deduplicate ({duplicateKeyIssue.affected_count} records) →
                      </button>
                    </div>
                  ) : (
                    <div
                      className="alert-banner alert-success"
                      style={{ margin: 0, padding: "0.85rem 1.15rem" }}
                    >
                      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                        <polyline points="20 6 9 17 4 12" />
                      </svg>
                      <div>
                        <strong>Verified Unique Key:</strong> Zero duplicate entries found for Unique Identifier <code>{selectedKeyColumn}</code> (All {inspection.row_count.toLocaleString()} rows uniquely identified).
                      </div>
                    </div>
                  )
                ) : (
                  <div
                    style={{
                      background: "rgba(148, 163, 184, 0.08)",
                      border: "1px dashed var(--border-subtle)",
                      borderRadius: "var(--radius-sm)",
                      padding: "0.85rem 1.15rem",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      flexWrap: "wrap",
                      gap: "0.75rem"
                    }}
                  >
                    <span style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>
                      💡 <em>No unique identifier designated yet. Exact duplicate rows are currently evaluated across all columns ({exactDuplicateIssue ? `${exactDuplicateIssue.affected_count} duplicate rows found` : "0 duplicate rows"}).</em>
                    </span>
                    {candidateKeyColumns.length > 0 && (
                      <button
                        className="btn btn-secondary"
                        style={{ fontSize: "0.8rem", padding: "0.35rem 0.8rem" }}
                        onClick={() => handleKeyColumnChange(candidateKeyColumns[0])}
                      >
                        Set "{candidateKeyColumns[0]}" as Unique Identifier
                      </button>
                    )}
                  </div>
                )}
              </div>

              {/* Primary Metric KPI Cards */}
              <div className="stat-grid" style={{ marginBottom: "1.5rem" }}>
                <div className="stat-card">
                  <span className="stat-label">Total Verified Rows</span>
                  <span className="stat-value">{inspection.row_count.toLocaleString()}</span>
                  <span className="stat-subtext">Working dataset records</span>
                </div>

                <div className="stat-card">
                  <span className="stat-label">Confirmed Issues</span>
                  <span className="stat-value" style={{ color: confirmedIssues.length > 0 ? "var(--accent-rose)" : "var(--accent-emerald)" }}>
                    {confirmedIssues.length}
                  </span>
                  <span className="stat-subtext">Definite errors requiring resolution</span>
                </div>

                <div className="stat-card">
                  <span className="stat-label">Potential Anomalies</span>
                  <span className="stat-value" style={{ color: potentialAnomalies.length > 0 ? "var(--accent-amber)" : "var(--accent-emerald)" }}>
                    {potentialAnomalies.length}
                  </span>
                  <span className="stat-subtext">Require domain review & confirmation</span>
                </div>

                <div className="stat-card">
                  <span className="stat-label">Missing Values</span>
                  <span className="stat-value" style={{ color: totalMissing > 0 ? "var(--accent-amber)" : "var(--accent-emerald)" }}>
                    {totalMissing.toLocaleString()}
                  </span>
                  <span className="stat-subtext">{totalMissingPct}% of total cells null/blank</span>
                </div>
              </div>

              {/* High-Impact Problems Card */}
              <div className="card" style={{ marginBottom: "1.5rem" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
                  <div>
                    <h3 style={{ fontSize: "1.2rem", fontWeight: 700 }}>
                      High-Priority Quality Findings
                    </h3>
                    <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginTop: "0.2rem" }}>
                      Issues prioritized by their potential impact on downstream aggregations, join keys, and KPI calculations.
                    </p>
                  </div>

                  {totalIssuesCount > 0 && (
                    <button
                      className="btn btn-primary"
                      onClick={() => setCleaningSubView("guided")}
                    >
                      Begin Guided Review ({pendingCount} Pending) →
                    </button>
                  )}
                </div>

                {totalIssuesCount === 0 ? (
                  <div style={{ padding: "2rem", textAlign: "center", background: "rgba(16,185,129,0.05)", borderRadius: "var(--radius-md)", border: "1px solid rgba(16,185,129,0.2)" }}>
                    <span style={{ color: "var(--accent-emerald)", fontWeight: 700, fontSize: "1.1rem" }}>✓ Zero Critical Quality Issues Detected</span>
                    <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginTop: "0.3rem" }}>
                      Dataset contains no duplicate rows, abnormal null distributions, or unformatted numeric values.
                    </p>
                    <button
                      id="zero-issues-confirm-readiness-btn"
                      className="btn btn-primary"
                      onClick={() => {
                        if (onConfirmReadiness) onConfirmReadiness();
                      }}
                      style={{ background: "var(--accent-emerald)", fontWeight: 700, marginTop: "1rem" }}
                    >
                      ✓ Confirm Readiness & Choose Theme →
                    </button>
                  </div>
                ) : (
                  <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
                    {qualityIssues.map((issue, idx) => {
                      const isConfirmed = issue.severity === "confirmed_issue";
                      const st = issueStatuses[issue.id] || "pending";
                      return (
                        <div
                          key={issue.id}
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                            background: "var(--bg-input)",
                            padding: "1rem 1.25rem",
                            borderRadius: "var(--radius-md)",
                            border: `1px solid ${isConfirmed ? "rgba(244, 63, 94, 0.3)" : "rgba(245, 158, 11, 0.3)"}`
                          }}
                        >
                          <div>
                            <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                              <span
                                className="badge"
                                style={{
                                  background: isConfirmed ? "rgba(244, 63, 94, 0.15)" : "rgba(245, 158, 11, 0.15)",
                                  color: isConfirmed ? "#fda4af" : "#fcd34d"
                                }}
                              >
                                {isConfirmed ? "Confirmed Issue" : "Potential Anomaly"}
                              </span>
                              <h4 style={{ fontSize: "0.98rem", fontWeight: 600 }}>{issue.title}</h4>
                              <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                                ({issue.affected_count.toLocaleString()} affected)
                              </span>
                            </div>
                            <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginTop: "0.25rem" }}>
                              {issue.why_it_matters || issue.description}
                            </p>
                          </div>

                          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
                            <span
                              className="badge"
                              style={{
                                background:
                                  st === "resolved" ? "rgba(16, 185, 129, 0.15)" : st === "pending" ? "rgba(245, 158, 11, 0.15)" : "rgba(148, 163, 184, 0.15)",
                                color: st === "resolved" ? "#6ee7b7" : st === "pending" ? "#fcd34d" : "#cbd5e1"
                              }}
                            >
                              {st.toUpperCase()}
                            </span>
                            <button
                              className="btn btn-secondary"
                              style={{ fontSize: "0.78rem", padding: "0.35rem 0.75rem" }}
                              onClick={() => {
                                setCurrentIssueIndex(idx);
                                setCleaningSubView("guided");
                              }}
                            >
                              Review Issue →
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Transparent Profiling Disclosures: Checks Performed vs Not Performed */}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(350px, 1fr))", gap: "1.5rem" }}>
                <div className="card">
                  <h4 style={{ fontSize: "0.95rem", fontWeight: 700, color: "var(--accent-emerald)", marginBottom: "0.75rem", display: "flex", alignItems: "center", gap: "0.5rem" }}>
                    <span>✓ Automated Validation Checks Performed</span>
                  </h4>
                  <ul style={{ listStyle: "none", display: "flex", flexDirection: "column", gap: "0.4rem" }}>
                    {checksPerformed.map((chk, cIdx) => (
                      <li key={cIdx} style={{ fontSize: "0.82rem", color: "var(--text-secondary)", display: "flex", alignItems: "center", gap: "0.5rem" }}>
                        <span style={{ color: "var(--accent-emerald)" }}>•</span>
                        <span>{chk}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="card">
                  <h4 style={{ fontSize: "0.95rem", fontWeight: 700, color: "var(--accent-amber)", marginBottom: "0.75rem", display: "flex", alignItems: "center", gap: "0.5rem" }}>
                    <span>⚠️ Checks Not Performed & Known Limitations</span>
                  </h4>
                  <div style={{ marginBottom: "0.75rem" }}>
                    <span style={{ fontSize: "0.78rem", color: "var(--text-muted)", textTransform: "uppercase", fontWeight: 600 }}>
                      Checks Not Applicable / Skipped:
                    </span>
                    <ul style={{ listStyle: "none", display: "flex", flexDirection: "column", gap: "0.4rem", marginTop: "0.3rem" }}>
                      {checksNotPerformed.map((chk, cIdx) => (
                        <li key={cIdx} style={{ fontSize: "0.82rem", color: "var(--text-secondary)", display: "flex", alignItems: "center", gap: "0.5rem" }}>
                          <span style={{ color: "var(--accent-amber)" }}>•</span>
                          <span>{chk}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div>
                    <span style={{ fontSize: "0.78rem", color: "var(--text-muted)", textTransform: "uppercase", fontWeight: 600 }}>
                      System Limitations:
                    </span>
                    <ul style={{ listStyle: "none", display: "flex", flexDirection: "column", gap: "0.4rem", marginTop: "0.3rem" }}>
                      {profilingLimitations.map((lim, lIdx) => (
                        <li key={lIdx} style={{ fontSize: "0.82rem", color: "var(--text-secondary)", display: "flex", alignItems: "center", gap: "0.5rem" }}>
                          <span style={{ color: "var(--text-muted)" }}>•</span>
                          <span>{lim}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* SCREEN B & C: GUIDED ISSUE REVIEW & CLARIFICATION */}
          {cleaningSubView === "guided" && (
            <div>
              {/* Wizard Progress Card */}
              <div className="wizard-progress-card">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
                  <div>
                    <h3 style={{ fontSize: "1.1rem", fontWeight: 700 }}>
                      Guided Issue Review & Safe Decisions
                    </h3>
                    <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginTop: "0.15rem" }}>
                      {isLoadingIssues ? "Analyzing dataset quality issues..." : "Review each issue with data-backed evidence. Every transformation requires your explicit approval."}
                    </p>
                  </div>

                  <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                    <span className="badge" style={{ background: "rgba(16, 185, 129, 0.15)", color: "#6ee7b7" }}>
                      ✓ {resolvedCount} Resolved
                    </span>
                    <span className="badge" style={{ background: "rgba(148, 163, 184, 0.15)", color: "#cbd5e1" }}>
                      ↷ {skippedCount} Skipped
                    </span>
                    <span className="badge" style={{ background: "rgba(244, 63, 94, 0.15)", color: "#fda4af" }}>
                      ✕ {rejectedCount} Kept As-Is
                    </span>
                    {pendingCount > 0 && (
                      <span className="badge" style={{ background: "rgba(245, 158, 11, 0.15)", color: "#fcd34d" }}>
                        ⏳ {pendingCount} Pending
                      </span>
                    )}
                  </div>
                </div>

                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${progressPercent}%` }} />
                </div>

                {/* Quick-Jump Issue Selector */}
                {totalIssuesCount > 0 && (
                  <div className="issue-pills-row">
                    {qualityIssues.map((issue, idx) => {
                      const status = issueStatuses[issue.id] || "pending";
                      const isCurrent = idx === currentIssueIndex;
                      return (
                        <button
                          key={issue.id}
                          className={`issue-pill-btn ${isCurrent ? "active" : ""} ${status}`}
                          onClick={() => setCurrentIssueIndex(idx)}
                        >
                          <span>
                            {status === "resolved" ? "✓" : status === "skipped" ? "↷" : status === "rejected" ? "✕" : `${idx + 1}`}
                          </span>
                          <span>{issue.title}</span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Active Issue Box */}
              {totalIssuesCount > 0 && currentIssue && (
                <div className="guided-box">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "1rem", marginBottom: "1rem" }}>
                    <div>
                      <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", marginBottom: "0.4rem" }}>
                        <span className="badge badge-phase">
                          Issue {currentIssueIndex + 1} of {totalIssuesCount}
                        </span>
                        <span
                          className="badge"
                          style={{
                            background: currentIssue.severity === "confirmed_issue" ? "rgba(244, 63, 94, 0.15)" : "rgba(245, 158, 11, 0.15)",
                            color: currentIssue.severity === "confirmed_issue" ? "#fda4af" : "#fcd34d"
                          }}
                        >
                          {currentIssue.severity === "confirmed_issue" ? "Confirmed Issue" : "Potential Anomaly"}
                        </span>
                        {issueStatuses[currentIssue.id] && issueStatuses[currentIssue.id] !== "pending" && (
                          <span className="badge" style={{ background: "rgba(16, 185, 129, 0.15)", color: "#6ee7b7" }}>
                            Decision: {issueStatuses[currentIssue.id].toUpperCase()}
                          </span>
                        )}
                      </div>
                      <h3 style={{ fontSize: "1.35rem", fontWeight: 700 }}>
                        {currentIssue.title}
                      </h3>
                    </div>

                    <div style={{ textAlign: "right" }}>
                      <span style={{ fontSize: "0.85rem", color: "var(--text-muted)", display: "block" }}>
                        Affected Records
                      </span>
                      <span style={{ fontSize: "1.3rem", fontWeight: 700, color: "var(--accent-amber)", fontFamily: "var(--font-mono)" }}>
                        {currentIssue.affected_count.toLocaleString()}
                      </span>
                    </div>
                  </div>

                  {/* Plain Language Problem Description */}
                  <p style={{ fontSize: "1rem", color: "var(--text-primary)", marginBottom: "0.75rem", lineHeight: 1.5 }}>
                    {currentIssue.description}
                  </p>

                  {/* Unique Identifier Context for Duplicate Review */}
                  {(currentIssue.category === "duplicate_key" || currentIssue.category === "duplicate_rows" || currentIssue.category === "repeated_identifier") && (
                    <div
                      style={{
                        background: "rgba(99, 102, 241, 0.08)",
                        border: "1px solid rgba(99, 102, 241, 0.22)",
                        borderRadius: "var(--radius-sm)",
                        padding: "0.85rem 1.15rem",
                        marginBottom: "1rem",
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        flexWrap: "wrap",
                        gap: "0.75rem"
                      }}
                    >
                      <div>
                        <span style={{ fontSize: "0.76rem", textTransform: "uppercase", fontWeight: 700, color: "var(--accent-primary)", display: "block" }}>
                          Unique Identifier Column:
                        </span>
                        <span style={{ fontSize: "0.95rem", fontWeight: 600, color: "var(--text-primary)" }}>
                          {selectedKeyColumn ? selectedKeyColumn : "None (Exact Full-Row Matching)"}
                        </span>
                        <span style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginLeft: "0.75rem" }}>
                          {selectedKeyColumn
                            ? "Duplicate entries are evaluated against this unique key."
                            : "Exact duplicate rows are evaluated across all columns."}
                        </span>
                      </div>

                      <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                        <label style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>Change Identifier:</label>
                        <select
                          className="input"
                          style={{ padding: "0.3rem 0.6rem", fontSize: "0.82rem", width: "auto" }}
                          value={selectedKeyColumn}
                          onChange={(e) => handleKeyColumnChange(e.target.value)}
                        >
                          <option value="">-- None (Full Row) --</option>
                          {candidateKeyColumns.map((col) => (
                            <option key={col} value={col}>
                              {col}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                  )}

                  {/* Why It Matters for Future KPIs */}
                  {currentIssue.why_it_matters && (
                    <div className="why-it-matters-box">
                      <div style={{ fontSize: "0.8rem", textTransform: "uppercase", fontWeight: 700, color: "var(--accent-primary)", marginBottom: "0.2rem" }}>
                        Why this matters for your analytics & KPIs:
                      </div>
                      <div style={{ fontSize: "0.9rem", color: "var(--text-primary)" }}>
                        {currentIssue.why_it_matters}
                      </div>
                    </div>
                  )}

                  {/* SCREEN C: Clarification Prompt where meaning is uncertain */}
                  {currentIssue.category === "text_inconsistency" && (
                    <div style={{ background: "rgba(245, 158, 11, 0.08)", borderLeft: "3px solid var(--accent-amber)", padding: "0.85rem 1.25rem", borderRadius: "0 var(--radius-sm) var(--radius-sm) 0", margin: "1rem 0" }}>
                      <div style={{ fontSize: "0.8rem", textTransform: "uppercase", fontWeight: 700, color: "var(--accent-amber)", marginBottom: "0.2rem" }}>
                        Clarification Question (Business Meaning):
                      </div>
                      <div style={{ fontSize: "0.9rem", color: "var(--text-primary)" }}>
                        Should casing variations (e.g., {currentIssue.examples?.join(", ")}) be standardized to Title Case as identical category buckets, or preserved as distinct case-sensitive identifiers?
                      </div>
                    </div>
                  )}

                  {/* Representative Examples */}
                  {currentIssue.examples && currentIssue.examples.length > 0 && (
                    <div style={{ margin: "1rem 0" }}>
                      <span style={{ fontSize: "0.8rem", color: "var(--text-secondary)", fontWeight: 600 }}>
                        Representative Data Evidence:
                      </span>
                      <div className="examples-container">
                        {currentIssue.examples.map((ex, exIdx) => (
                          <span key={exIdx} className="example-chip">
                            {ex}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Detection Rule & Limitations */}
                  <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", background: "var(--bg-input)", padding: "0.75rem 1rem", borderRadius: "var(--radius-sm)", margin: "1rem 0" }}>
                    <div><strong>Detection Rule:</strong> {currentIssue.detection_rule}</div>
                    <div style={{ marginTop: "0.25rem" }}><strong>Limitations:</strong> {currentIssue.limitations}</div>
                  </div>

                  {/* Action Choices Grid */}
                  <div style={{ marginTop: "1.5rem" }}>
                    <h4 style={{ fontSize: "0.95rem", fontWeight: 600, color: "var(--text-primary)", marginBottom: "0.75rem" }}>
                      Select Corrective Action:
                    </h4>

                    <div className="action-grid">
                      {currentIssue.recommended_actions?.map((act, actIdx) => {
                        const isSelected = selectedAction?.action === act.action && JSON.stringify(selectedAction?.params) === JSON.stringify(act.params);
                        return (
                          <div
                            key={actIdx}
                            className={`action-card-select ${isSelected ? "selected" : ""}`}
                            onClick={() => {
                              setSelectedAction(act);
                              setPreviewData(null);
                            }}
                          >
                            <div>
                              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.4rem" }}>
                                <span style={{ fontWeight: 600, fontSize: "0.92rem", color: "var(--text-primary)" }}>
                                  {act.label}
                                </span>
                                {actIdx === 0 && (
                                  <span className="badge badge-phase" style={{ fontSize: "0.68rem" }}>
                                    Recommended
                                  </span>
                                )}
                              </div>
                              <p style={{ fontSize: "0.82rem", color: "var(--text-secondary)", marginTop: "0.3rem" }}>
                                {act.impact_explanation || (act.is_destructive ? "Permanently excludes affected rows." : "Preserves row count.")}
                              </p>
                            </div>

                            <div style={{ marginTop: "0.75rem", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                              <span style={{ fontSize: "0.72rem", color: act.is_destructive ? "var(--accent-rose)" : "var(--accent-emerald)" }}>
                                {act.is_destructive ? "⚠️ Alters Row Count" : "✓ Non-Destructive"}
                              </span>
                              <span style={{ fontSize: "0.8rem", color: isSelected ? "var(--accent-primary)" : "var(--text-muted)" }}>
                                {isSelected ? "● Selected" : "○ Select"}
                              </span>
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    {/* Custom Constant Parameter Input */}
                    {selectedAction?.action === "fill_null" && selectedAction.params.method === "constant" && (
                      <div style={{ marginTop: "1rem", background: "var(--bg-input)", padding: "1rem", borderRadius: "var(--radius-sm)", border: "1px solid var(--border-subtle)" }}>
                        <label style={{ display: "block", fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.4rem" }}>
                          Enter Custom Fill Value:
                        </label>
                        <input
                          type="text"
                          className="input"
                          placeholder="e.g. 0, N/A, Unknown, Unassigned"
                          value={customParamValue}
                          onChange={(e) => setCustomParamValue(e.target.value)}
                          style={{ maxWidth: "350px" }}
                        />
                      </div>
                    )}
                  </div>

                  {/* Transformation Preview Modal / Drawer */}
                  {previewData && (
                    <div style={{ marginTop: "1.5rem", padding: "1.25rem", background: "#131b2e", border: "2px solid var(--accent-primary)", borderRadius: "var(--radius-md)" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
                        <div>
                          <span className="badge badge-phase" style={{ marginBottom: "0.25rem" }}>
                            Preview Verification (Working Dataset Not Modified)
                          </span>
                          <h4 style={{ fontSize: "1.1rem", fontWeight: 700 }}>
                            {previewData.summary}
                          </h4>
                        </div>
                        <span style={{ fontSize: "0.85rem", color: "var(--accent-cyan)", fontFamily: "var(--font-mono)" }}>
                          Rows: {previewData.rows_before} → {previewData.rows_after} ({previewData.affected_row_count} affected, {previewData.rows_unchanged ?? (previewData.rows_after)} unchanged)
                        </span>
                      </div>

                      <div className="table-wrapper" style={{ maxHeight: "240px", marginBottom: "1rem" }}>
                        <table className="data-table">
                          <thead>
                            <tr>
                              <th>Stage</th>
                              {inspection.columns.map((c, i) => (
                                <th key={i}>{c.name}</th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {previewData.preview_before.slice(0, 2).map((row, rIdx) => (
                              <tr key={`b-${rIdx}`} style={{ background: "rgba(244, 63, 94, 0.05)" }}>
                                <td style={{ color: "#fda4af", fontWeight: 600 }}>Before</td>
                                {inspection.columns.map((c, cIdx) => (
                                  <td key={cIdx}>{row[c.name] === null ? <span className="null-pill">null</span> : String(row[c.name])}</td>
                                ))}
                              </tr>
                            ))}
                            {previewData.preview_after.slice(0, 2).map((row, rIdx) => (
                              <tr key={`a-${rIdx}`} style={{ background: "rgba(16, 185, 129, 0.05)" }}>
                                <td style={{ color: "#6ee7b7", fontWeight: 600 }}>After</td>
                                {inspection.columns.map((c, cIdx) => (
                                  <td key={cIdx}>{row[c.name] === null ? <span className="null-pill">null</span> : String(row[c.name])}</td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>

                      <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem" }}>
                        <button className="btn btn-secondary" onClick={handleCancelPreview} disabled={isApplying}>
                          Cancel Preview (Leave Intact)
                        </button>
                        <button className="btn btn-primary" onClick={handleConfirmAndApply} disabled={isApplying}>
                          {isApplying ? "Applying & Creating Checkpoint..." : "✓ Explicitly Approve & Apply"}
                        </button>
                      </div>
                    </div>
                  )}

                  {/* Decision Navigation Buttons */}
                  {!previewData && (
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem", marginTop: "1.75rem", borderTop: "1px solid var(--border-subtle)", paddingTop: "1.25rem" }}>
                      <div style={{ display: "flex", gap: "0.5rem" }}>
                        <button
                          className="btn btn-secondary"
                          onClick={() => setCurrentIssueIndex(Math.max(0, currentIssueIndex - 1))}
                          disabled={currentIssueIndex === 0}
                        >
                          ← Previous
                        </button>
                        <button
                          className="btn btn-secondary"
                          onClick={() => {
                            if (currentIssueIndex < totalIssuesCount - 1) {
                              setCurrentIssueIndex(currentIssueIndex + 1);
                            } else {
                              setCleaningSubView("final");
                            }
                          }}
                        >
                          Next →
                        </button>
                      </div>

                      <div style={{ display: "flex", gap: "0.6rem" }}>
                        <button className="btn btn-secondary" onClick={handleRejectIssue}>
                          Keep As-Is (Reject)
                        </button>
                        <button className="btn btn-secondary" onClick={handleSkipIssue}>
                          ↷ Skip / Defer
                        </button>
                        <button
                          className="btn btn-primary"
                          onClick={() => handleRequestPreview()}
                          disabled={!selectedAction || isPreviewLoading}
                        >
                          {isPreviewLoading ? "Calculating Preview..." : "Preview Proposed Change"}
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* SCREEN D / STEP 8: FINAL DATA QUALITY REVIEW */}
          {cleaningSubView === "final" && (
            <div className="guided-box">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1.5rem" }}>
                <div>
                  <span className="badge badge-secure" style={{ marginBottom: "0.4rem" }}>
                    Step 8 — Final Quality Review & Verification
                  </span>
                  <h3 style={{ fontSize: "1.4rem", fontWeight: 700 }}>
                    Data Quality Summary & Readiness Confirmation
                  </h3>
                </div>
                <button
                  className="btn btn-secondary"
                  onClick={() => setCleaningSubView("guided")}
                >
                  ← Return to Issues
                </button>
              </div>

              {/* Before vs. After Summary Cards */}
              <div className="stat-grid" style={{ marginBottom: "1.5rem" }}>
                <div className="stat-card">
                  <span className="stat-label">Active Working Rows</span>
                  <span className="stat-value">{inspection.row_count.toLocaleString()}</span>
                  <span className="stat-subtext">Verified records in State {stateIndex}</span>
                </div>

                <div className="stat-card">
                  <span className="stat-label">Issues Resolved</span>
                  <span className="stat-value" style={{ color: "var(--accent-emerald)" }}>
                    {resolvedCount} / {totalIssuesCount}
                  </span>
                  <span className="stat-subtext">Cleaned via approved checkpoints</span>
                </div>

                <div className="stat-card">
                  <span className="stat-label">Issues Retained / Skipped</span>
                  <span className="stat-value" style={{ color: "var(--accent-amber)" }}>
                    {skippedCount + rejectedCount}
                  </span>
                  <span className="stat-subtext">Preserved according to user decision</span>
                </div>

                <div className="stat-card">
                  <span className="stat-label">Null Cells</span>
                  <span className="stat-value" style={{ color: totalMissing > 0 ? "var(--accent-amber)" : "var(--accent-emerald)" }}>
                    {totalMissing.toLocaleString()}
                  </span>
                  <span className="stat-subtext">{totalMissingPct}% of total cells</span>
                </div>
              </div>

              {/* Action Summary by Issue */}
              <div style={{ marginBottom: "1.5rem" }}>
                <h4 style={{ fontSize: "0.95rem", fontWeight: 600, marginBottom: "0.75rem" }}>
                  Resolution Summary for Identified Quality Issues:
                </h4>

                <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                  {qualityIssues.map((issue) => {
                    const st = issueStatuses[issue.id] || "pending";
                    return (
                      <div
                        key={issue.id}
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                          background: "var(--bg-input)",
                          padding: "0.75rem 1rem",
                          borderRadius: "var(--radius-sm)",
                          border: "1px solid var(--border-subtle)"
                        }}
                      >
                        <div>
                          <span style={{ fontWeight: 600, fontSize: "0.9rem" }}>{issue.title}</span>
                          <span style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginLeft: "0.75rem" }}>
                            {issue.description}
                          </span>
                        </div>

                        <span
                          className="badge"
                          style={{
                            background:
                              st === "resolved"
                                ? "rgba(16, 185, 129, 0.15)"
                                : st === "rejected"
                                ? "rgba(244, 63, 94, 0.15)"
                                : st === "skipped"
                                ? "rgba(148, 163, 184, 0.15)"
                                : "rgba(245, 158, 11, 0.15)",
                            color:
                              st === "resolved"
                                ? "#6ee7b7"
                                : st === "rejected"
                                ? "#fda4af"
                                : st === "skipped"
                                ? "#cbd5e1"
                                : "#fcd34d"
                          }}
                        >
                          {st.toUpperCase()}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Export Cleaned Report Card (User Voice Directive) */}
              <div
                style={{
                  background: "linear-gradient(135deg, rgba(99, 102, 241, 0.08) 0%, rgba(56, 189, 248, 0.04) 100%)",
                  border: "1px solid rgba(99, 102, 241, 0.28)",
                  borderRadius: "var(--radius-md)",
                  padding: "1.25rem 1.5rem",
                  marginBottom: "1.5rem",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: "1rem"
                }}
              >
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.25rem" }}>
                    <span style={{ fontSize: "1.2rem" }}>📥</span>
                    <h4 style={{ fontSize: "1.1rem", fontWeight: 700, margin: 0, color: "var(--text-primary)" }}>
                      Download Updated Cleaned Report
                    </h4>
                    <span className="badge badge-secure" style={{ fontSize: "0.72rem" }}>
                      Error-Free Export
                    </span>
                  </div>
                  <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", margin: 0, maxWidth: "600px" }}>
                    Export your cleaned dataset as an Excel spreadsheet (.xlsx) or CSV. All duplicate entries, missing value gaps, and formatting inconsistencies have been corrected.
                  </p>
                </div>

                <div style={{ display: "flex", gap: "0.6rem", alignItems: "center", flexWrap: "wrap" }}>
                  <button
                    className="btn btn-primary"
                    style={{ fontSize: "0.84rem", padding: "0.5rem 1.1rem", display: "inline-flex", alignItems: "center", gap: "0.45rem" }}
                    onClick={() => handleDownloadCleanedReport("xlsx")}
                    title="Download cleaned report as Excel spreadsheet (.xlsx)"
                  >
                    <span>📊 Download Cleaned Excel (.xlsx)</span>
                  </button>
                  <button
                    className="btn btn-secondary"
                    style={{ fontSize: "0.84rem", padding: "0.5rem 1rem", display: "inline-flex", alignItems: "center", gap: "0.45rem" }}
                    onClick={() => handleDownloadCleanedReport("csv")}
                    title="Download cleaned report as standard CSV file (.csv)"
                  >
                    <span>📄 Download CSV</span>
                  </button>
                </div>
              </div>

              {/* Readiness Card & Non-blocking Disclosure */}
              <div
                style={{
                  background: pendingCount === 0 ? "rgba(16, 185, 129, 0.08)" : "rgba(245, 158, 11, 0.08)",
                  border: `1px solid ${pendingCount === 0 ? "rgba(16, 185, 129, 0.3)" : "rgba(245, 158, 11, 0.3)"}`,
                  borderRadius: "var(--radius-md)",
                  padding: "1.5rem"
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem" }}>
                  <div>
                    <h4 style={{ fontSize: "1.1rem", fontWeight: 700, color: pendingCount === 0 ? "var(--accent-emerald)" : "var(--accent-amber)" }}>
                      {pendingCount === 0 ? "✓ Dataset Cleaned & Verified for Analysis" : "⚠️ Review Incomplete"}
                    </h4>
                    <p style={{ fontSize: "0.88rem", color: "var(--text-primary)", marginTop: "0.3rem", maxWidth: "600px" }}>
                      {pendingCount === 0
                        ? "All detected data quality issues have been explicitly reviewed, resolved, or approved to retain. The working dataset is verified and checkpointed."
                        : `You have ${pendingCount} pending issues remaining. Review them before proceeding to ensure high-fidelity KPI calculations.`}
                    </p>
                  </div>

                  <button
                    className="btn btn-primary"
                    disabled={pendingCount > 0}
                    onClick={() => {
                      if (pendingCount > 0) {
                        setActionError(`Cannot confirm readiness: ${pendingCount} issue(s) are still pending review. Please resolve, skip, or keep as-is all issues before proceeding.`);
                        return;
                      }
                      if (onConfirmReadiness) {
                        onConfirmReadiness();
                      }
                    }}
                    title={pendingCount > 0 ? `Cannot confirm readiness: ${pendingCount} pending issues remaining` : "Confirm dataset is ready and proceed to theme selection"}
                  >
                    Confirm Readiness →
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: DATA & SCHEMA EXPLORER */}
      {activeTab === "explorer" && (
        <div>
          {/* Logical Fingerprint Banner */}
          <div className="card" style={{ padding: "1.25rem 1.5rem", marginBottom: "1.5rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem" }}>
              <div>
                <div style={{ fontSize: "0.8rem", textTransform: "uppercase", color: "var(--text-muted)", fontWeight: 600 }}>
                  Deterministic Logical Data Fingerprint (DL-014, T-02)
                </div>
                <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: "0.2rem" }}>
                  Canonical binary TLV hash verifying exact schema and cell states across restarts.
                </div>
              </div>

              <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
                <div className="fingerprint-box">
                  <code>{inspection.logical_fingerprint}</code>
                </div>
                <button className="btn btn-secondary" style={{ padding: "0.45rem 0.8rem", fontSize: "0.75rem" }} onClick={copyFingerprint}>
                  {copiedFingerprint ? "Copied" : "Copy"}
                </button>
              </div>
            </div>
          </div>

          {/* Column Schema & Type Inspection */}
          <div className="card" style={{ marginBottom: "1.5rem" }}>
            <h3 style={{ fontSize: "1.1rem", fontWeight: 600, marginBottom: "1rem" }}>
              Schema & Type Inspection
            </h3>

            <div className="table-wrapper">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Column Name</th>
                    <th>Detected Type</th>
                    <th>Null Count</th>
                    <th>Null Percentage</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {inspection.columns.map((col, idx) => {
                    const headerMeta = inspection.header_metadata.find((h) => h.canonical_name === col.name);
                    const wasRenamed = headerMeta?.was_renamed || false;
                    const isEmpty = col.null_percentage === 100;
                    const isHighNull = col.null_percentage > 30;

                    return (
                      <tr key={idx}>
                        <td style={{ color: "var(--text-muted)", fontFamily: "var(--font-mono)", fontSize: "0.8rem" }}>
                          {idx + 1}
                        </td>
                        <td>
                          <span style={{ fontWeight: 600 }}>{col.name}</span>
                          {wasRenamed && (
                            <span style={{ marginLeft: "0.5rem", fontSize: "0.7rem", color: "var(--accent-amber)" }}>
                              (renamed from {headerMeta?.original_name})
                            </span>
                          )}
                        </td>
                        <td>
                          <span className="type-pill">{col.type}</span>
                        </td>
                        <td style={{ fontFamily: "var(--font-mono)" }}>
                          {col.null_count.toLocaleString()}
                        </td>
                        <td>
                          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                            <div style={{ width: "60px", background: "var(--bg-input)", height: "5px", borderRadius: "3px", overflow: "hidden" }}>
                              <div
                                style={{
                                  width: `${col.null_percentage}%`,
                                  height: "100%",
                                  background: isEmpty ? "var(--accent-rose)" : isHighNull ? "var(--accent-amber)" : "var(--accent-emerald)"
                                }}
                              />
                            </div>
                            <span style={{ fontFamily: "var(--font-mono)", fontSize: "0.75rem" }}>
                              {col.null_percentage}%
                            </span>
                          </div>
                        </td>
                        <td>
                          {isEmpty ? (
                            <span className="badge" style={{ background: "rgba(244,63,94,0.15)", color: "#fda4af" }}>Empty</span>
                          ) : isHighNull ? (
                            <span className="badge" style={{ background: "rgba(245,158,11,0.15)", color: "#fcd34d" }}>High Nulls</span>
                          ) : (
                            <span className="badge" style={{ background: "rgba(16,185,129,0.15)", color: "#6ee7b7" }}>Valid</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Active Data Preview (First 10 Rows) */}
          <div className="card">
            <h3 style={{ fontSize: "1.1rem", fontWeight: 600, marginBottom: "0.5rem" }}>
              Active Data Preview (First 10 Rows)
            </h3>
            <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginBottom: "1rem" }}>
              Direct inspection of working dataset state (State {stateIndex}).
            </p>

            {inspection.sample_rows && inspection.sample_rows.length > 0 ? (
              <div className="table-wrapper">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th style={{ width: "40px" }}>Row</th>
                      {inspection.columns.map((col, idx) => (
                        <th key={idx}>{col.name}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {inspection.sample_rows.map((row, rowIdx) => (
                      <tr key={rowIdx}>
                        <td style={{ color: "var(--text-muted)", fontFamily: "var(--font-mono)", fontSize: "0.75rem" }}>
                          {rowIdx + 1}
                        </td>
                        {inspection.columns.map((col, colIdx) => {
                          const val = row[col.name];
                          return (
                            <td key={colIdx} style={{ fontFamily: typeof val === "number" ? "var(--font-mono)" : "inherit" }}>
                              {val === null || val === undefined ? (
                                <span className="null-pill">null</span>
                              ) : typeof val === "boolean" ? (
                                <span style={{ color: val ? "var(--accent-emerald)" : "var(--accent-rose)", fontWeight: 600 }}>
                                  {val ? "true" : "false"}
                                </span>
                              ) : (
                                String(val)
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div style={{ color: "var(--text-muted)", fontStyle: "italic", fontSize: "0.85rem" }}>
                No preview rows available.
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: AUDIT HISTORY & RECOVERY */}
      {activeTab === "history" && (
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1.25rem" }}>
            <div>
              <h3 style={{ fontSize: "1.2rem", fontWeight: 700 }}>
                Operations Audit Trail & Recovery Checkpoints
              </h3>
              <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginTop: "0.2rem" }}>
                Append-only log of every transformation, parameters, timestamps, and before/after fingerprints.
              </p>
            </div>

            {stateIndex > 0 && (
              <button className="btn btn-secondary" onClick={handleUndo} disabled={isUndoing}>
                {isUndoing ? "Reverting..." : "↺ Undo Last Operation"}
              </button>
            )}
          </div>

          {isLoadingHistory ? (
            <div style={{ padding: "2rem", textAlign: "center", color: "var(--text-muted)" }}>
              Loading audit log...
            </div>
          ) : historyItems.length === 0 ? (
            <div style={{ padding: "2rem", textAlign: "center", color: "var(--text-muted)" }}>
              Dataset is currently at initial State 0. No transformations applied yet.
            </div>
          ) : (
            <div className="history-timeline">
              {historyItems.map((item, idx) => (
                <div key={idx} className="timeline-item">
                  <div className="timeline-dot" />
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "0.5rem" }}>
                    <div>
                      <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                        <span className="badge badge-phase">
                          State {item.state_from} → State {item.state_to}
                        </span>
                        <span
                          className="badge"
                          style={{
                            background: item.status === "APPLIED" ? "rgba(16, 185, 129, 0.15)" : "rgba(244, 63, 94, 0.15)",
                            color: item.status === "APPLIED" ? "#6ee7b7" : "#fda4af"
                          }}
                        >
                          {item.status}
                        </span>
                        <span style={{ fontWeight: 600, fontSize: "0.95rem" }}>
                          {item.action ? item.action.toUpperCase() : "MUTATION"}
                        </span>
                      </div>
                      <p style={{ fontSize: "0.88rem", color: "var(--text-primary)", marginTop: "0.35rem" }}>
                        {item.summary || `Operation ${item.op_id}`}
                      </p>
                    </div>

                    <span style={{ fontSize: "0.75rem", color: "var(--text-muted)", fontFamily: "var(--font-mono)" }}>
                      {new Date(item.created_at).toLocaleString()}
                    </span>
                  </div>

                  <div style={{ display: "flex", gap: "1rem", marginTop: "0.5rem", fontSize: "0.75rem", color: "var(--text-muted)", fontFamily: "var(--font-mono)" }}>
                    <span>Before: {item.before_hash.slice(0, 12)}...</span>
                    {item.expected_after_hash && (
                      <span>After: {item.expected_after_hash.slice(0, 12)}...</span>
                    )}
                    {item.affected_rows !== null && item.affected_rows !== undefined && (
                      <span style={{ color: "var(--accent-cyan)" }}>Affected: {item.affected_rows} rows</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
