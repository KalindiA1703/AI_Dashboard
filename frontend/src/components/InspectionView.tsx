import React, { useState, useEffect, useRef, useMemo } from "react";
import type {
  InspectionResponse,
  QualityIssue,
  CleaningAction,
  CleaningPreviewResponse,
  IssueStatus,
  OperationHistoryItem,
  QualityProfileResponse
} from "../types";
import { apiFetch } from "../config/api";
import { TransformLabPanel } from "./TransformLabPanel";
import {
  formatActionLabel,
  formatCompactExample,
  formatShortActionSummary,
  formatShortProblemSummary,
  getCustomConstantAction,
  getPrimarySolutions,
  isActionableIssue,
  isProbableKeyColumn,
  isSafeAutoFixIssue,
} from "../utils/cleaningPlainText";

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
  // Primary simplified view state
  const [activeTab, setActiveTab] = useState<"cleaning" | "explorer" | "history">("cleaning");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [reviewCompleted, setReviewCompleted] = useState(false);

  // Quality Issues & Review State
  const [qualityIssues, setQualityIssues] = useState<QualityIssue[]>([]);
  const [checksPerformed, setChecksPerformed] = useState<string[]>([]);
  const [checksNotPerformed, setChecksNotPerformed] = useState<string[]>([]);
  const [profilingLimitations, setProfilingLimitations] = useState<string[]>([]);
  const [isLoadingIssues, setIsLoadingIssues] = useState(false);
  const [hasLoadedProfile, setHasLoadedProfile] = useState(false);
  const [currentIssueIndex, setCurrentIssueIndex] = useState(0);
  const [issueStatuses, setIssueStatuses] = useState<Record<string, IssueStatus>>({});

  // Duplicate Key Auto-Detection
  const [candidateKeyColumns, setCandidateKeyColumns] = useState<string[]>([]);
  const [selectedKeyColumn, setSelectedKeyColumn] = useState<string>("");
  const initializedKeyDatasetRef = useRef<string | null>(null);
  const pendingTargetIdRef = useRef<string | null>(null);
  const lastResolvedIdsRef = useRef<string[][]>([]);
  const skipNextProfileHashRef = useRef<string | null>(null);

  // Solution Execution & Optional Custom/Preview Controls
  const [applyingActionKey, setApplyingActionKey] = useState<string | null>(null);
  const [pendingDestructiveAction, setPendingDestructiveAction] = useState<CleaningAction | null>(null);
  const [isAutoFixing, setIsAutoFixing] = useState(false);
  const [isUndoing, setIsUndoing] = useState(false);
  const [showCustomInput, setShowCustomInput] = useState(false);
  const [customParamValue, setCustomParamValue] = useState<string>("");
  const [previewData, setPreviewData] = useState<CleaningPreviewResponse | null>(null);
  const [previewedAction, setPreviewedAction] = useState<CleaningAction | null>(null);
  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [showAllPreviewColumns, setShowAllPreviewColumns] = useState(false);

  // Notifications
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccessMessage, setActionSuccessMessage] = useState<string | null>(null);

  // Audit History & Clipboard (Advanced View)
  const [historyItems, setHistoryItems] = useState<OperationHistoryItem[]>([]);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const [copiedFingerprint, setCopiedFingerprint] = useState(false);
  const [isSwitchingMode, setIsSwitchingMode] = useState(false);
  const [isReparsing, setIsReparsing] = useState(false);
  const [showTransformLab, setShowTransformLab] = useState(false);
  const [isApplyingTransform, setIsApplyingTransform] = useState(false);
  const [downloadingFormat, setDownloadingFormat] = useState<"xlsx" | "csv" | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const stateIndex = inspection.state_index ?? 0;
  const activeMode = inspection.analysis_mode || inspection.complexity_profile?.active_mode || "standard";
  const complexityProfile = inspection.complexity_profile;
  const availableSheets = inspection.available_sheets || [];
  const selectedSheet = inspection.selected_sheet || availableSheets[0] || "";

  // Derived issue lists: focus strictly on actionable issues
  const actionableIssues = useMemo(
    () => qualityIssues.filter(isActionableIssue),
    [qualityIssues]
  );
  const infoOnlyNotes = useMemo(
    () => qualityIssues.filter((issue) => !isActionableIssue(issue)),
    [qualityIssues]
  );

  const confirmedInfoNotes = useMemo(
    () => infoOnlyNotes.filter((issue) => issue.severity === "confirmed_issue"),
    [infoOnlyNotes]
  );
  const advisoryInfoNotes = useMemo(
    () => infoOnlyNotes.filter((issue) => issue.severity !== "confirmed_issue"),
    [infoOnlyNotes]
  );

  const safeCurrentIndex =
    actionableIssues.length > 0 ? Math.min(currentIssueIndex, actionableIssues.length - 1) : 0;
  const currentIssue: QualityIssue | undefined = actionableIssues[safeCurrentIndex];

  const primarySolutions = useMemo(
    () => (currentIssue ? getPrimarySolutions(currentIssue) : []),
    [currentIssue]
  );
  const customConstantAction = useMemo(
    () => (currentIssue ? getCustomConstantAction(currentIssue) : null),
    [currentIssue]
  );

  const totalActionable = actionableIssues.length;
  const resolvedCount = Object.values(issueStatuses).filter((s) => s === "resolved").length;
  const skippedCount = Object.values(issueStatuses).filter(
    (s) => s === "skipped" || s === "rejected"
  ).length;
  const pendingActionableCount = actionableIssues.filter(
    (issue) => (issueStatuses[issue.id] || "pending") === "pending"
  ).length;
  const progressPercent =
    totalActionable > 0
      ? Math.round(((totalActionable - pendingActionableCount) / totalActionable) * 100)
      : 100;

  const safeAutoFixIssues = useMemo(
    () =>
      actionableIssues.filter(
        (issue) =>
          (issueStatuses[issue.id] || "pending") === "pending" && isSafeAutoFixIssue(issue)
      ),
    [actionableIssues, issueStatuses]
  );

  const previewColumns = useMemo(() => {
    if (showAllPreviewColumns) return inspection.columns;
    const targetNames = new Set<string>();
    if (currentIssue?.affected_column) {
      currentIssue.affected_column.split(",").forEach((c) => targetNames.add(c.trim()));
    }
    const probable = candidateKeyColumns.filter(isProbableKeyColumn);
    const idCol = selectedKeyColumn || probable[0];
    if (targetNames.size > 0) {
      const focused = inspection.columns.filter(
        (c) => targetNames.has(c.name) || (idCol && c.name === idCol)
      );
      if (focused.length > 0) return focused;
    }
    return inspection.columns.slice(0, Math.min(4, inspection.columns.length));
  }, [showAllPreviewColumns, inspection.columns, currentIssue, selectedKeyColumn, candidateKeyColumns]);

  const resetIssueTransientState = () => {
    setPreviewData(null);
    setPreviewedAction(null);
    setPendingDestructiveAction(null);
    setShowCustomInput(false);
    setCustomParamValue("");
    setShowAllPreviewColumns(false);
    setActionError(null);
  };

  const handleDownloadCleanedReport = async (format: "xlsx" | "csv" = "xlsx") => {
    if (downloadingFormat) return;
    setDownloadingFormat(format);
    setDownloadError(null);
    setActionError(null);
    try {
      const resp = await apiFetch(`/api/datasets/${inspection.dataset_id}/export?format=${format}`);
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        const msg = err.detail || `Export failed (HTTP ${resp.status})`;
        setDownloadError(msg);
        setActionError(msg);
        return;
      }
      const blob = await resp.blob();
      const blobUrl = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = blobUrl;
      const baseName = (inspection.original_filename || inspection.dataset_name || "dataset").replace(/\.[^/.]+$/, "");
      link.setAttribute("download", `cleaned_${baseName}_state${stateIndex}.${format}`);
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      setTimeout(() => URL.revokeObjectURL(blobUrl), 10000);
    } catch (err: any) {
      const msg = err?.message || "Failed to download cleaned export.";
      setDownloadError(msg);
      setActionError(msg);
    } finally {
      setDownloadingFormat(null);
    }
  };

  const copyFingerprint = () => {
    navigator.clipboard.writeText(inspection.logical_fingerprint);
    setCopiedFingerprint(true);
    setTimeout(() => setCopiedFingerprint(false), 2000);
  };

  const fetchAuditHistory = async () => {
    setIsLoadingHistory(true);
    try {
      const resp = await apiFetch(`/api/datasets/${inspection.dataset_id}/history`);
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

  const fetchQualityProfileWithKey = async (keyCol?: string) => {
    setIsLoadingIssues(true);
    try {
      let activeKey = keyCol !== undefined ? keyCol : selectedKeyColumn;

      // Resolve probable key column before fetching so initial load only runs /profile once
      if (initializedKeyDatasetRef.current !== inspection.dataset_id) {
        initializedKeyDatasetRef.current = inspection.dataset_id;
        if (!activeKey) {
          const inspectionColNames = inspection.columns.map((c) => c.name);
          const autoKey = inspectionColNames.find(isProbableKeyColumn);
          if (autoKey) {
            activeKey = autoKey;
            setSelectedKeyColumn(autoKey);
          }
        }
      }

      const url = activeKey
        ? `/api/datasets/${inspection.dataset_id}/profile?key_column=${encodeURIComponent(activeKey)}`
        : `/api/datasets/${inspection.dataset_id}/profile`;

      const resp = await apiFetch(url);
      if (resp.ok) {
        const data: QualityProfileResponse = await resp.json();
        const issues = data.issues || [];
        const cols =
          data.candidate_key_columns && data.candidate_key_columns.length > 0
            ? data.candidate_key_columns
            : inspection.columns.map((c) => c.name);
        setCandidateKeyColumns(cols);
        applyLoadedIssues(data, issues);
      }
    } catch {
      // Retain existing state on failure
    } finally {
      setIsLoadingIssues(false);
      setHasLoadedProfile(true);
    }
  };

  const applyLoadedIssues = (report: QualityProfileResponse, issues: QualityIssue[]) => {
    setQualityIssues(issues);
    setChecksPerformed(report.checks_performed || []);
    setChecksNotPerformed(report.checks_not_performed || []);
    setProfilingLimitations(report.limitations || []);
    const nextActionable = issues.filter(isActionableIssue);

    setIssueStatuses((prev) => {
      const updated = { ...prev };
      issues.forEach((issue) => {
        if (!updated[issue.id]) {
          updated[issue.id] = "pending";
        }
      });
      return updated;
    });

    const targetId = pendingTargetIdRef.current;
    pendingTargetIdRef.current = null;

    if (nextActionable.length === 0 || targetId === "__DONE__") {
      setReviewCompleted(true);
      setCurrentIssueIndex(0);
    } else if (targetId) {
      const targetIdx = nextActionable.findIndex((i) => i.id === targetId);
      setCurrentIssueIndex(targetIdx >= 0 ? targetIdx : 0);
      setReviewCompleted(false);
    } else if (currentIssueIndex >= nextActionable.length) {
      setCurrentIssueIndex(0);
    }
  };

  useEffect(() => {
    if (skipNextProfileHashRef.current && skipNextProfileHashRef.current === inspection.working_hash) {
      skipNextProfileHashRef.current = null;
    } else {
      fetchQualityProfileWithKey();
    }
    fetchAuditHistory();
  }, [inspection.dataset_id, inspection.working_hash]);

  const handleKeyColumnChange = (newKey: string) => {
    setSelectedKeyColumn(newKey);
    resetIssueTransientState();
    setReviewCompleted(false);
    fetchQualityProfileWithKey(newKey);
  };

  const findNextPendingActionable = (justHandledId: string): { index: number; id: string } | null => {
    const forward = actionableIssues.findIndex(
      (issue, idx) =>
        idx > safeCurrentIndex &&
        issue.id !== justHandledId &&
        (issueStatuses[issue.id] || "pending") === "pending"
    );
    if (forward >= 0) {
      return { index: forward, id: actionableIssues[forward].id };
    }
    const earlier = actionableIssues.findIndex(
      (issue) =>
        issue.id !== justHandledId &&
        (issueStatuses[issue.id] || "pending") === "pending"
    );
    if (earlier >= 0) {
      return { index: earlier, id: actionableIssues[earlier].id };
    }
    return null;
  };

  // Direct 1-click cleaning: selecting a solution cleans the data immediately
  const handleSelectAndApplySolution = async (act: CleaningAction, customVal?: string) => {
    if (!currentIssue || applyingActionKey) return;

    const actionKey = `${act.action}:${JSON.stringify(act.params)}`;
    setApplyingActionKey(actionKey);
    setActionError(null);
    setActionSuccessMessage(null);

    const params = { ...act.params };
    if (act.action === "fill_null" && params.method === "constant" && customVal !== undefined) {
      params.value = customVal.trim();
    }

    try {
      const resp = await apiFetch(`/api/datasets/${inspection.dataset_id}/clean/apply`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: act.action,
          params,
          approved: true,
          key_column: selectedKeyColumn || undefined,
        })
      });

      if (resp.ok) {
        const updatedData: InspectionResponse = await resp.json();
        lastResolvedIdsRef.current.push([currentIssue.id]);
        setIssueStatuses((prev) => ({ ...prev, [currentIssue.id]: "resolved" }));
        const next = findNextPendingActionable(currentIssue.id);
        pendingTargetIdRef.current = next ? next.id : "__DONE__";
        resetIssueTransientState();
        if (updatedData.quality_profile) {
          skipNextProfileHashRef.current = updatedData.working_hash;
          const profileIssues = updatedData.quality_profile.issues || [];
          const cols =
            updatedData.quality_profile.candidate_key_columns &&
            updatedData.quality_profile.candidate_key_columns.length > 0
              ? updatedData.quality_profile.candidate_key_columns
              : updatedData.columns.map((c) => c.name);
          setCandidateKeyColumns(cols);
          applyLoadedIssues(updatedData.quality_profile, profileIssues);
        }
        setActionSuccessMessage(
          `✓ ${formatActionLabel(act)} applied (${updatedData.affected_row_count ?? currentIssue.affected_count} rows updated).`
        );
        onUpdateInspection(updatedData);
        if (updatedData.working_hash === inspection.working_hash) {
          fetchAuditHistory();
        }
      } else {
        const errJson = await resp.json();
        setActionError(errJson.detail || "Could not apply this fix.");
      }
    } catch (err: any) {
      setActionError(`Connection error: ${err.message}`);
    } finally {
      setApplyingActionKey(null);
    }
  };

  const handleLeaveAsIs = () => {
    if (!currentIssue) return;
    setIssueStatuses((prev) => ({ ...prev, [currentIssue.id]: "skipped" }));
    resetIssueTransientState();
    const next = findNextPendingActionable(currentIssue.id);
    if (next) {
      setCurrentIssueIndex(next.index);
    } else {
      setReviewCompleted(true);
    }
  };

  const handleOptionalPreview = async (act: CleaningAction) => {
    const actKey = `${act.action}:${JSON.stringify(act.params)}`;
    const currPreviewKey = previewedAction
      ? `${previewedAction.action}:${JSON.stringify(previewedAction.params)}`
      : null;
    if (previewData && currPreviewKey === actKey) {
      setPreviewData(null);
      setPreviewedAction(null);
      return;
    }

    setActionError(null);
    setIsPreviewLoading(true);
    try {
      const resp = await apiFetch(`/api/datasets/${inspection.dataset_id}/clean/preview`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: act.action,
          params: act.params
        })
      });
      if (resp.ok) {
        const data: CleaningPreviewResponse = await resp.json();
        setPreviewData(data);
        setPreviewedAction(act);
      } else {
        const errJson = await resp.json();
        setActionError(errJson.detail || "Failed to load preview.");
      }
    } catch (err: any) {
      setActionError(`Connection error: ${err.message}`);
    } finally {
      setIsPreviewLoading(false);
    }
  };

  const handleSolutionCardClick = (act: CleaningAction) => {
    if (Boolean(applyingActionKey) || isAutoFixing || isLoadingIssues) return;
    if (act.is_destructive) {
      setPendingDestructiveAction(act);
      return;
    }
    handleSelectAndApplySolution(act);
  };

  const handleAutoFixSafeIssues = async () => {
    if (safeAutoFixIssues.length === 0 || isLoadingIssues) return;

    setIsAutoFixing(true);
    setActionError(null);
    setActionSuccessMessage(null);

    const actionsPayload = safeAutoFixIssues.map((issue) => ({
      action: issue.recommended_actions[0].action,
      params: { ...issue.recommended_actions[0].params },
    }));
    const resolvedIds = safeAutoFixIssues.map((issue) => issue.id);

    try {
      const resp = await apiFetch(`/api/datasets/${inspection.dataset_id}/clean/apply-batch`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          actions: actionsPayload,
          approved: true,
          key_column: selectedKeyColumn || undefined,
        }),
      });

      if (!resp.ok) {
        const errJson = await resp.json().catch(() => ({}));
        setActionError(errJson.detail || "Auto-fix could not be applied.");
        return;
      }

      const latestInspection: InspectionResponse = await resp.json();
      lastResolvedIdsRef.current.push(resolvedIds);
      setIssueStatuses((prev) => {
        const next = { ...prev };
        resolvedIds.forEach((id) => {
          next[id] = "resolved";
        });
        return next;
      });

      const remaining = actionableIssues.filter(
        (issue) =>
          !resolvedIds.includes(issue.id) &&
          (issueStatuses[issue.id] || "pending") === "pending"
      );
      pendingTargetIdRef.current = remaining.length > 0 ? remaining[0].id : "__DONE__";
      resetIssueTransientState();
      if (latestInspection.quality_profile) {
        skipNextProfileHashRef.current = latestInspection.working_hash;
        const profileIssues = latestInspection.quality_profile.issues || [];
        const cols =
          latestInspection.quality_profile.candidate_key_columns &&
          latestInspection.quality_profile.candidate_key_columns.length > 0
            ? latestInspection.quality_profile.candidate_key_columns
            : latestInspection.columns.map((c) => c.name);
        setCandidateKeyColumns(cols);
        applyLoadedIssues(latestInspection.quality_profile, profileIssues);
      }
      onUpdateInspection(latestInspection);
      if (latestInspection.working_hash === inspection.working_hash) {
        fetchAuditHistory();
      }
      const appliedCount = resolvedIds.length;
      setActionSuccessMessage(
        `✓ Fixed ${appliedCount} formatting issue${appliedCount === 1 ? "" : "s"} automatically.`
      );
    } catch (err: any) {
      setActionError(`Connection error: ${err.message}`);
    } finally {
      setIsAutoFixing(false);
    }
  };

  const handleUndo = async () => {
    if (stateIndex <= 0) return;

    setIsUndoing(true);
    setActionError(null);
    setActionSuccessMessage(null);

    try {
      const undoUrl = selectedKeyColumn
        ? `/api/datasets/${inspection.dataset_id}/undo?key_column=${encodeURIComponent(selectedKeyColumn)}`
        : `/api/datasets/${inspection.dataset_id}/undo`;
      const resp = await apiFetch(undoUrl, {
        method: "POST"
      });
      if (resp.ok) {
        const restoredData: InspectionResponse = await resp.json();
        const undoneIds = lastResolvedIdsRef.current.pop() || [];
        if (undoneIds.length > 0) {
          setIssueStatuses((prev) => {
            const next = { ...prev };
            undoneIds.forEach((id) => {
              next[id] = "pending";
            });
            return next;
          });
          pendingTargetIdRef.current = undoneIds[0];
        }
        resetIssueTransientState();
        setReviewCompleted(false);
        if (restoredData.quality_profile) {
          skipNextProfileHashRef.current = restoredData.working_hash;
          applyLoadedIssues(restoredData.quality_profile, restoredData.quality_profile.issues || []);
        }
        setActionSuccessMessage(
          `↺ Undid last change (${restoredData.state_index === 0 ? "back to Original File" : `${restoredData.state_index} fix(es) remaining`}).`
        );
        onUpdateInspection(restoredData);
        if (restoredData.working_hash === inspection.working_hash) {
          fetchAuditHistory();
        }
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

  const handleToggleAnalysisMode = async (nextMode: "standard" | "advanced") => {
    setIsSwitchingMode(true);
    setActionError(null);
    try {
      const resp = await apiFetch(`/api/datasets/${inspection.dataset_id}/mode`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: nextMode }),
      });
      if (resp.ok) {
        const updated: InspectionResponse = await resp.json();
        if (nextMode === "standard") {
          setShowTransformLab(false);
        }
        onUpdateInspection(updated);
        setActionSuccessMessage(
          nextMode === "advanced"
            ? "⚡ Advanced Level Mode is now ON."
            : "Switched back to Standard Mode."
        );
        await fetchQualityProfileWithKey(selectedKeyColumn);
      } else {
        const err = await resp.json().catch(() => ({}));
        setActionError(err.detail || "Could not switch analysis mode.");
      }
    } catch (err: any) {
      setActionError(`Connection error: ${err.message}`);
    } finally {
      setIsSwitchingMode(false);
    }
  };

  const handleSwitchSheet = async (sheetName: string) => {
    if (!sheetName || sheetName === selectedSheet) return;
    setIsReparsing(true);
    setActionError(null);
    setActionSuccessMessage(null);
    try {
      const resp = await apiFetch(`/api/datasets/${inspection.dataset_id}/reparse`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sheet_name: sheetName, analysis_mode: "auto" }),
      });
      if (resp.ok) {
        const updated: InspectionResponse = await resp.json();
        initializedKeyDatasetRef.current = null;
        setSelectedKeyColumn("");
        setIssueStatuses({});
        setCurrentIssueIndex(0);
        onUpdateInspection(updated);
        setActionSuccessMessage(`Loaded sheet "${sheetName}".`);
        if (updated.working_hash === inspection.working_hash) {
          await fetchQualityProfileWithKey("");
        }
      } else {
        const err = await resp.json().catch(() => ({}));
        setActionError(err.detail || `Could not switch to sheet '${sheetName}'.`);
      }
    } catch (err: any) {
      setActionError(`Connection error: ${err.message}`);
    } finally {
      setIsReparsing(false);
    }
  };

  const handleApplyStructuralTransform = async (action: string, params: Record<string, any>) => {
    setIsApplyingTransform(true);
    setActionError(null);
    setActionSuccessMessage(null);
    try {
      const resp = await apiFetch(`/api/datasets/${inspection.dataset_id}/clean/apply`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, params, approved: true, key_column: selectedKeyColumn || undefined }),
      });
      if (resp.ok) {
        const updated: InspectionResponse = await resp.json();
        if (updated.quality_profile) {
          skipNextProfileHashRef.current = updated.working_hash;
          applyLoadedIssues(updated.quality_profile, updated.quality_profile.issues || []);
        }
        onUpdateInspection(updated);
        setActionSuccessMessage(updated.operation_summary || "Transformation applied.");
        if (updated.working_hash === inspection.working_hash) {
          await fetchQualityProfileWithKey(selectedKeyColumn);
          await fetchAuditHistory();
        }
      } else {
        const err = await resp.json().catch(() => ({}));
        setActionError(err.detail || "Transformation failed.");
      }
    } catch (err: any) {
      setActionError(`Connection error: ${err.message}`);
    } finally {
      setIsApplyingTransform(false);
    }
  };

  return (
    <div className="inspection-view">
      {/* Single Clean Header Bar */}
      <div className="inspection-header">
        <div>
          <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "0.75rem", marginBottom: "0.35rem" }}>
            <h2 className="dataset-title">{inspection.dataset_name}</h2>
            <span className="badge badge-secure">
              {stateIndex === 0 ? "Original File" : `${stateIndex} Fix${stateIndex === 1 ? "" : "es"} Applied`}
            </span>
          </div>
          <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
            <span className="meta-pill">
              {inspection.row_count.toLocaleString()} rows × {inspection.column_count} columns
            </span>
            <span style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
              Your original file is never modified — you can undo anytime.
            </span>
          </div>
        </div>

        <div style={{ display: "flex", gap: "0.65rem", alignItems: "center", flexWrap: "wrap" }}>
          <button
            className="btn btn-secondary"
            onClick={handleUndo}
            disabled={isUndoing || stateIndex <= 0}
            title={stateIndex > 0 ? "Undo the most recent cleaning change" : "No changes to undo yet"}
            style={{
              opacity: stateIndex > 0 ? 1 : 0.5,
              borderColor: stateIndex > 0 ? "rgba(99, 102, 241, 0.5)" : undefined,
            }}
          >
            {isUndoing ? "Undoing..." : stateIndex > 0 ? `↺ Undo (${stateIndex})` : "↺ Undo"}
          </button>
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
            >
              💾 Save & Exit
            </button>
          )}
          <button className="btn btn-secondary" onClick={onReset}>
            Upload New File
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ fontSize: "0.82rem", padding: "0.55rem 0.9rem" }}
            onClick={() => {
              const next = !showAdvanced;
              setShowAdvanced(next);
              if (!next) setActiveTab("cleaning");
            }}
          >
            {showAdvanced ? "Hide Details" : "Details & Export"}
          </button>
        </div>
      </div>

      {/* Advanced Mode Banner (shown ONLY when dataset is detected/switched to Advanced Mode) */}
      {activeMode === "advanced" && (
        <div
          className="alert-banner"
          style={{
            background: "linear-gradient(90deg, rgba(99, 102, 241, 0.14), rgba(16, 185, 129, 0.1))",
            border: "1px solid rgba(99, 102, 241, 0.4)",
            borderRadius: "var(--radius-md)",
            padding: "0.85rem 1.15rem",
            marginBottom: "1rem",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "1rem",
            flexWrap: "wrap",
          }}
        >
          <div>
            <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "0.55rem", fontWeight: 700, fontSize: "0.95rem", color: "var(--text-primary)" }}>
              <span>⚡ Advanced-Level Data Detected — Now Advanced Level Mode is ON</span>
              <span className="badge badge-secure" style={{ background: "rgba(99, 102, 241, 0.25)", color: "#c7d2fe" }}>
                ADVANCED MODE
              </span>
            </div>
            {complexityProfile?.reasons && complexityProfile.reasons.length > 0 ? (
              <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: "0.25rem" }}>
                Detected: {complexityProfile.reasons.join(" • ")}
              </div>
            ) : (
              <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: "0.25rem" }}>
                Advanced parsing, precision-safe storage, and extended analytics checks are active.
              </div>
            )}
          </div>
          <div style={{ display: "flex", gap: "0.6rem", alignItems: "center", flexWrap: "wrap" }}>
            {availableSheets.length > 1 && (
              <select
                aria-label="Select Excel Sheet"
                value={selectedSheet}
                disabled={isReparsing}
                onChange={(e) => handleSwitchSheet(e.target.value)}
                style={{
                  background: "var(--bg-primary)",
                  border: "1px solid var(--border-subtle)",
                  borderRadius: "var(--radius-sm)",
                  padding: "0.35rem 0.65rem",
                  color: "var(--text-primary)",
                  fontSize: "0.8rem",
                }}
              >
                {availableSheets.map((sh) => (
                  <option key={sh} value={sh}>
                    Sheet: {sh}
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => setShowTransformLab((prev) => !prev)}
              style={{ fontSize: "0.78rem", padding: "0.35rem 0.75rem" }}
            >
              {showTransformLab ? "Close Transform Lab" : "⚡ Open Transform Lab"}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              disabled={isSwitchingMode}
              onClick={() => handleToggleAnalysisMode("standard")}
              style={{ fontSize: "0.78rem", padding: "0.35rem 0.75rem" }}
            >
              {isSwitchingMode ? "Switching..." : "Switch to Standard Mode"}
            </button>
          </div>
        </div>
      )}

      {/* Notifications */}
      {activeMode === "advanced" && showTransformLab && (
        <TransformLabPanel
          inspection={inspection}
          onApplyTransformation={handleApplyStructuralTransform}
          isApplying={isApplyingTransform}
        />
      )}
      {actionSuccessMessage && (
        <div className="alert-banner alert-success" style={{ justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <polyline points="20 6 9 17 4 12" />
            </svg>
            <span>{actionSuccessMessage}</span>
          </div>
          {stateIndex > 0 && (
            <button
              type="button"
              className="btn btn-secondary"
              style={{ fontSize: "0.78rem", padding: "0.3rem 0.7rem" }}
              onClick={handleUndo}
              disabled={isUndoing}
            >
              ↺ Undo
            </button>
          )}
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
            <strong>Could not apply:</strong> {actionError}
          </div>
        </div>
      )}

      {/* Optional Advanced Tabs (hidden by default so cleaning stays distraction-free) */}
      {showAdvanced && (
        <div className="view-tabs" style={{ justifyContent: "space-between", alignItems: "center", flexWrap: "wrap" }}>
          <div style={{ display: "flex", gap: "0.5rem" }}>
            <button
              className={`view-tab ${activeTab === "cleaning" ? "active" : ""}`}
              onClick={() => setActiveTab("cleaning")}
            >
              <span>Data Cleaning</span>
            </button>
            <button
              className={`view-tab ${activeTab === "explorer" ? "active" : ""}`}
              onClick={() => setActiveTab("explorer")}
            >
              <span>Raw Data & Columns</span>
              <span className="tab-badge">{inspection.column_count}</span>
            </button>
            <button
              className={`view-tab ${activeTab === "history" ? "active" : ""}`}
              onClick={() => {
                setActiveTab("history");
                fetchAuditHistory();
              }}
            >
              <span>Change History</span>
              <span className="tab-badge">{historyItems.length}</span>
            </button>
          </div>

          <div style={{ display: "flex", gap: "0.5rem", marginBottom: "0.25rem" }}>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ fontSize: "0.8rem", padding: "0.35rem 0.85rem" }}
              disabled={downloadingFormat !== null}
              onClick={() => handleDownloadCleanedReport("xlsx")}
            >
              {downloadingFormat === "xlsx" ? "⏳ Preparing Excel..." : "📥 Export Excel (.xlsx)"}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ fontSize: "0.8rem", padding: "0.35rem 0.85rem" }}
              disabled={downloadingFormat !== null}
              onClick={() => handleDownloadCleanedReport("csv")}
            >
              {downloadingFormat === "csv" ? "⏳ Preparing CSV..." : "📄 Export CSV"}
            </button>
          </div>
        </div>
      )}

      {/* MAIN CLEANING FLOW */}
      {activeTab === "cleaning" && (
        <div>
          {!hasLoadedProfile && isLoadingIssues ? (
            <div className="guided-box" style={{ textAlign: "center", padding: "3rem 2rem" }}>
              <h3 style={{ fontSize: "1.2rem", fontWeight: 700, marginBottom: "0.4rem" }}>
                Checking your file...
              </h3>
              <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)" }}>
                Looking for duplicate rows, blank cells, and formatting issues.
              </p>
            </div>
          ) : !reviewCompleted && totalActionable > 0 && currentIssue ? (
            <div className="guided-box">
              {/* Compact Progress Header */}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem", marginBottom: "0.75rem" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                  <span className="badge badge-phase">
                    Issue {safeCurrentIndex + 1} of {totalActionable}
                  </span>
                  <span style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                    {resolvedCount} fixed{skippedCount > 0 ? ` · ${skippedCount} skipped` : ""}
                  </span>
                </div>

                {safeAutoFixIssues.length > 0 && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ fontSize: "0.8rem", padding: "0.35rem 0.8rem" }}
                    onClick={handleAutoFixSafeIssues}
                    disabled={isAutoFixing || Boolean(applyingActionKey) || isLoadingIssues}
                    title="Fix extra spaces, capitalization, and number formatting without deleting rows"
                  >
                    {isAutoFixing
                      ? "Fixing..."
                      : `⚡ Auto-Fix ${safeAutoFixIssues.length} Formatting Issue${safeAutoFixIssues.length === 1 ? "" : "s"}`}
                  </button>
                )}
              </div>

              <div className="progress-track" style={{ marginBottom: "1.5rem" }}>
                <div className="progress-fill" style={{ width: `${progressPercent}%` }} />
              </div>

              {/* Short Problem Title & 1-Line Explanation */}
              <h3 style={{ fontSize: "1.35rem", fontWeight: 700, marginBottom: "0.45rem" }}>
                {currentIssue.title}
              </h3>
              <p style={{ fontSize: "0.98rem", color: "var(--text-secondary)", lineHeight: 1.5, marginBottom: "1rem" }}>
                {formatShortProblemSummary(currentIssue)}
              </p>

              {/* Inline Duplicate Column Picker (only shown on duplicate cards) */}
              {(currentIssue.category === "duplicate_key" || currentIssue.category === "duplicate_rows") && (
                <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", flexWrap: "wrap", marginBottom: "1rem" }}>
                  <label style={{ fontSize: "0.84rem", color: "var(--text-secondary)", fontWeight: 600 }}>
                    Check duplicates using:
                  </label>
                  <select
                    className="input"
                    style={{ padding: "0.35rem 0.7rem", fontSize: "0.84rem", width: "auto" }}
                    value={selectedKeyColumn}
                    onChange={(e) => handleKeyColumnChange(e.target.value)}
                  >
                    <option value="">Exact identical rows only</option>
                    {candidateKeyColumns.map((col) => (
                      <option key={col} value={col}>
                        {col}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              {/* Up to 3 Short Examples (no clutter) */}
              {currentIssue.examples && currentIssue.examples.length > 0 && (
                <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap", marginBottom: "1.5rem" }}>
                  <span style={{ fontSize: "0.8rem", color: "var(--text-muted)", fontWeight: 600 }}>
                    Examples:
                  </span>
                  {currentIssue.examples.slice(0, 3).map((ex, idx) => (
                    <span key={idx} className="example-chip">
                      {formatCompactExample(ex)}
                    </span>
                  ))}
                </div>
              )}

              {/* 2-3 Direct Solutions (click = clean automatically; destructive asks 1-line confirm; each card has Preview) */}
              <div>
                <div style={{ marginBottom: "0.6rem" }}>
                  <h4 style={{ fontSize: "0.95rem", fontWeight: 600, color: "var(--text-primary)" }}>
                    Select a solution to fix it automatically:
                  </h4>
                </div>

                <div className="action-grid">
                  {primarySolutions.map((act, idx) => {
                    const actKey = `${act.action}:${JSON.stringify(act.params)}`;
                    const isThisApplying = applyingActionKey === actKey;
                    const isThisPreviewed =
                      previewData &&
                      previewedAction &&
                      `${previewedAction.action}:${JSON.stringify(previewedAction.params)}` === actKey;
                    const isDisabled = Boolean(applyingActionKey) || isAutoFixing || isLoadingIssues;
                    return (
                      <div
                        key={actKey}
                        role="button"
                        tabIndex={isDisabled ? -1 : 0}
                        className={`action-card-select ${
                          pendingDestructiveAction &&
                          `${pendingDestructiveAction.action}:${JSON.stringify(pendingDestructiveAction.params)}` === actKey
                            ? "selected"
                            : ""
                        }`}
                        style={{ textAlign: "left", width: "100%", opacity: isDisabled ? 0.65 : 1 }}
                        onClick={() => handleSolutionCardClick(act)}
                        onKeyDown={(e) => {
                          if ((e.key === "Enter" || e.key === " ") && !isDisabled) {
                            e.preventDefault();
                            handleSolutionCardClick(act);
                          }
                        }}
                      >
                        <div>
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem", marginBottom: "0.35rem" }}>
                            <span style={{ fontWeight: 600, fontSize: "0.95rem", color: "var(--text-primary)" }}>
                              {isThisApplying ? "Applying fix..." : formatActionLabel(act)}
                            </span>
                            {idx === 0 && (
                              <span className="badge badge-phase" style={{ fontSize: "0.68rem" }}>
                                Recommended
                              </span>
                            )}
                          </div>
                          <p style={{ fontSize: "0.84rem", color: "var(--text-secondary)", margin: 0 }}>
                            {formatShortActionSummary(act, currentIssue.affected_count)}
                          </p>
                        </div>

                        <div style={{ marginTop: "0.75rem", display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem" }}>
                          <span style={{ fontSize: "0.74rem", color: act.is_destructive ? "var(--accent-rose)" : "var(--accent-emerald)" }}>
                            {act.is_destructive ? "⚠️ Removes rows" : "✓ Keeps all rows"}
                          </span>
                          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                            <button
                              type="button"
                              className="btn btn-secondary"
                              style={{ fontSize: "0.72rem", padding: "0.2rem 0.55rem" }}
                              disabled={isPreviewLoading || isDisabled}
                              onClick={(e) => {
                                e.stopPropagation();
                                handleOptionalPreview(act);
                              }}
                            >
                              {isThisPreviewed ? "Hide Preview" : "Preview"}
                            </button>
                            <span style={{ fontSize: "0.8rem", fontWeight: 600, color: "var(--accent-primary)" }}>
                              {isThisApplying ? "Working..." : "Apply →"}
                            </span>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>

                {/* Quick 1-Line Confirmation Only for Row-Deleting Actions (Fix 3) */}
                {pendingDestructiveAction && (
                  <div
                    className="alert-banner alert-warning"
                    style={{ marginTop: "0.75rem", marginBottom: "0.75rem", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}
                  >
                    <div>
                      <strong>Confirm row removal:</strong> "{formatActionLabel(pendingDestructiveAction)}" will remove{" "}
                      <strong>{currentIssue.affected_count.toLocaleString()}</strong> row{currentIssue.affected_count === 1 ? "" : "s"} (you can still undo anytime).
                    </div>
                    <div style={{ display: "flex", gap: "0.5rem" }}>
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ padding: "0.4rem 0.85rem", fontSize: "0.82rem" }}
                        disabled={Boolean(applyingActionKey)}
                        onClick={() => setPendingDestructiveAction(null)}
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        className="btn btn-primary"
                        style={{ padding: "0.4rem 0.95rem", fontSize: "0.82rem", background: "var(--accent-rose)" }}
                        disabled={Boolean(applyingActionKey) || isLoadingIssues}
                        onClick={() => handleSelectAndApplySolution(pendingDestructiveAction)}
                      >
                        {applyingActionKey ? "Removing..." : "Yes, Remove Rows →"}
                      </button>
                    </div>
                  </div>
                )}

                {/* Optional Custom Value Fill (tucked away until clicked) */}
                {customConstantAction && (
                  <div style={{ marginTop: "0.5rem" }}>
                    {!showCustomInput ? (
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ fontSize: "0.78rem", padding: "0.3rem 0.7rem" }}
                        onClick={() => setShowCustomInput(true)}
                      >
                        Or fill with your own custom value...
                      </button>
                    ) : (
                      <div style={{ marginTop: "0.5rem", background: "var(--bg-input)", padding: "0.85rem 1rem", borderRadius: "var(--radius-sm)", border: "1px solid var(--border-subtle)", display: "flex", gap: "0.6rem", alignItems: "center", flexWrap: "wrap" }}>
                        <input
                          type="text"
                          className="input"
                          placeholder="Type value (e.g. 0, N/A, Unknown)"
                          value={customParamValue}
                          onChange={(e) => setCustomParamValue(e.target.value)}
                          style={{ maxWidth: "260px", padding: "0.4rem 0.7rem", fontSize: "0.85rem" }}
                        />
                        <button
                          type="button"
                          className="btn btn-primary"
                          style={{ padding: "0.45rem 1rem", fontSize: "0.85rem" }}
                          disabled={Boolean(applyingActionKey) || customParamValue.trim() === ""}
                          onClick={() => handleSelectAndApplySolution(customConstantAction, customParamValue)}
                        >
                          Fill & Apply →
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          style={{ padding: "0.45rem 0.8rem", fontSize: "0.82rem" }}
                          onClick={() => {
                            setShowCustomInput(false);
                            setCustomParamValue("");
                          }}
                        >
                          Cancel
                        </button>
                      </div>
                    )}
                  </div>
                )}

                {/* Optional Focused Sample Preview (supports any card's option — Fix 4) */}
                {previewData && (
                  <div style={{ marginTop: "1rem", padding: "1rem", background: "var(--bg-input)", border: "1px solid var(--border-subtle)", borderRadius: "var(--radius-md)" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.6rem", flexWrap: "wrap", gap: "0.5rem" }}>
                      <span style={{ fontSize: "0.82rem", color: "var(--text-secondary)", fontWeight: 600 }}>
                        {previewedAction ? `Preview (${formatActionLabel(previewedAction)})` : "Sample preview"} — {previewData.affected_row_count} affected · Rows: {previewData.rows_before} → {previewData.rows_after}
                      </span>
                      <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                        {inspection.columns.length > previewColumns.length || showAllPreviewColumns ? (
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ fontSize: "0.74rem", padding: "0.25rem 0.6rem" }}
                            onClick={() => setShowAllPreviewColumns((prev) => !prev)}
                          >
                            {showAllPreviewColumns ? "Show changed column only" : `Show all ${inspection.column_count} columns`}
                          </button>
                        ) : null}
                        {previewedAction && (
                          <button
                            type="button"
                            className="btn btn-primary"
                            style={{ fontSize: "0.74rem", padding: "0.25rem 0.7rem" }}
                            disabled={Boolean(applyingActionKey)}
                            onClick={() => handleSolutionCardClick(previewedAction)}
                          >
                            Apply This Fix →
                          </button>
                        )}
                      </div>
                    </div>
                    <div className="table-wrapper" style={{ maxHeight: "200px" }}>
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Stage</th>
                            {previewColumns.map((c, i) => (
                              <th key={i}>{c.name}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {previewData.preview_before.slice(0, 2).map((row, rIdx) => (
                            <tr key={`b-${rIdx}`} style={{ background: "rgba(244, 63, 94, 0.05)" }}>
                              <td style={{ color: "#fda4af", fontWeight: 600 }}>Before</td>
                              {previewColumns.map((c, cIdx) => (
                                <td key={cIdx}>
                                  {row[c.name] === null ? <span className="null-pill">blank</span> : String(row[c.name])}
                                </td>
                              ))}
                            </tr>
                          ))}
                          {previewData.preview_after.slice(0, 2).map((row, rIdx) => (
                            <tr key={`a-${rIdx}`} style={{ background: "rgba(16, 185, 129, 0.05)" }}>
                              <td style={{ color: "#6ee7b7", fontWeight: 600 }}>After</td>
                              {previewColumns.map((c, cIdx) => (
                                <td key={cIdx}>
                                  {row[c.name] === null ? <span className="null-pill">blank</span> : String(row[c.name])}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>

              {/* Minimal Footer: Back & Skip */}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: "1.5rem", paddingTop: "1rem", borderTop: "1px solid var(--border-subtle)" }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={safeCurrentIndex === 0 || Boolean(applyingActionKey)}
                  onClick={() => {
                    resetIssueTransientState();
                    setCurrentIssueIndex(Math.max(0, safeCurrentIndex - 1));
                  }}
                >
                  ← Back
                </button>

                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={Boolean(applyingActionKey)}
                  onClick={handleLeaveAsIs}
                >
                  Skip (Leave As-Is) →
                </button>
              </div>
            </div>
          ) : (
            /* CLEAN COMPLETION SCREEN */
            <div className="guided-box" style={{ textAlign: "center", padding: "2.5rem 2rem" }}>
              <span className="badge badge-secure" style={{ marginBottom: "0.75rem" }}>
                ✓ Ready for Your Dashboard
              </span>
              <h3 style={{ fontSize: "1.5rem", fontWeight: 700, marginBottom: "0.5rem" }}>
                {stateIndex === 0 && totalActionable === 0
                  ? "Your File Already Looks Clean!"
                  : "Cleaning Complete"}
              </h3>
              <p style={{ fontSize: "0.95rem", color: "var(--text-secondary)", maxWidth: "560px", margin: "0 auto 1.25rem" }}>
                {inspection.row_count.toLocaleString()} rows are ready
                {resolvedCount > 0 ? ` · ${resolvedCount} fix${resolvedCount === 1 ? "" : "es"} applied` : ""}
                {skippedCount > 0 ? ` · ${skippedCount} left as-is` : ""}.
              </p>

              {/* Clear Warning Banner for Confirmed Data Integrity Issues (e.g. Date Conflicts — Fix 2) */}
              {confirmedInfoNotes.length > 0 && (
                <div
                  className="alert-banner alert-warning"
                  style={{ textAlign: "left", maxWidth: "680px", margin: "0 auto 1.25rem", flexDirection: "column", gap: "0.45rem" }}
                >
                  <strong style={{ fontSize: "0.92rem" }}>⚠️ Attention Needed in Your Sheet</strong>
                  {confirmedInfoNotes.map((note) => (
                    <div key={note.id} style={{ fontSize: "0.84rem" }}>
                      <strong>{note.title}</strong> ({note.affected_count.toLocaleString()} row{note.affected_count === 1 ? "" : "s"}): {note.description}
                      {note.examples && note.examples.length > 0 && (
                        <span style={{ color: "var(--text-secondary)", marginLeft: "0.4rem" }}>
                          (e.g., {note.examples.slice(0, 2).join(", ")})
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {/* Quiet FYI note for advisory items (outliers / repeated secondary IDs) if any */}
              {advisoryInfoNotes.length > 0 && (
                <p style={{ fontSize: "0.82rem", color: "var(--text-muted)", maxWidth: "560px", margin: "0 auto 1.5rem" }}>
                  Note: {advisoryInfoNotes.map((n) => n.title).join(" · ")} (kept as-is in your data).
                </p>
              )}

              <div style={{ display: "flex", justifyContent: "center", gap: "0.75rem", flexWrap: "wrap" }}>
                {totalActionable > 0 && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => {
                      resetIssueTransientState();
                      setCurrentIssueIndex(0);
                      setReviewCompleted(false);
                    }}
                  >
                    ← Review Issues Again
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={downloadingFormat !== null}
                  onClick={() => handleDownloadCleanedReport("xlsx")}
                >
                  {downloadingFormat === "xlsx" ? "⏳ Preparing Excel..." : "📥 Download Clean Excel"}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={downloadingFormat !== null}
                  onClick={() => handleDownloadCleanedReport("csv")}
                >
                  {downloadingFormat === "csv" ? "⏳ Preparing CSV..." : "📄 Download CSV"}
                </button>
                <button
                  id="header-confirm-readiness-btn"
                  type="button"
                  className="btn btn-primary"
                  style={{ background: "var(--accent-emerald)", fontWeight: 700 }}
                  onClick={() => {
                    if (onConfirmReadiness) onConfirmReadiness();
                  }}
                >
                  Continue to Dashboard →
                </button>
              </div>
              {downloadError && (
                <div className="alert-banner alert-error" style={{ marginTop: "1rem", textAlign: "left" }}>
                  <span>Download failed: {downloadError}</span>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* ADVANCED TAB: RAW DATA & COLUMNS */}
      {showAdvanced && activeTab === "explorer" && (
        <div>
          <div className="card" style={{ padding: "1.25rem 1.5rem", marginBottom: "1.5rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem" }}>
              <div>
                <div style={{ fontSize: "0.8rem", textTransform: "uppercase", color: "var(--text-muted)", fontWeight: 600 }}>
                  Dataset Verification Fingerprint
                </div>
                <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: "0.2rem" }}>
                  Unique hash verifying exact schema and cell states.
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

          <div className="card" style={{ marginBottom: "1.5rem" }}>
            <h3 style={{ fontSize: "1.1rem", fontWeight: 600, marginBottom: "1rem" }}>
              Columns Overview ({inspection.column_count})
            </h3>
            <div className="table-wrapper">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Column Name</th>
                    <th>Type</th>
                    <th>Blank Cells</th>
                    <th>Blank %</th>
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
                            <span className="badge" style={{ background: "rgba(245,158,11,0.15)", color: "#fcd34d" }}>Many Blanks</span>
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

          <div className="card">
            <h3 style={{ fontSize: "1.1rem", fontWeight: 600, marginBottom: "0.5rem" }}>
              Sample Rows (First 10)
            </h3>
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
                                <span className="null-pill">blank</span>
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

          {/* Checks Performed & Limitations Disclosure inside Details & Export (Fix 5) */}
          {(checksPerformed.length > 0 || checksNotPerformed.length > 0 || profilingLimitations.length > 0) && (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: "1.5rem", marginTop: "1.5rem" }}>
              <div className="card">
                <h4 style={{ fontSize: "0.95rem", fontWeight: 700, color: "var(--accent-emerald)", marginBottom: "0.75rem" }}>
                  ✓ Validation Checks Performed ({checksPerformed.length})
                </h4>
                <ul style={{ listStyle: "none", display: "flex", flexDirection: "column", gap: "0.4rem" }}>
                  {checksPerformed.map((chk, idx) => (
                    <li key={idx} style={{ fontSize: "0.82rem", color: "var(--text-secondary)", display: "flex", gap: "0.5rem" }}>
                      <span style={{ color: "var(--accent-emerald)" }}>•</span>
                      <span>{chk}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="card">
                <h4 style={{ fontSize: "0.95rem", fontWeight: 700, color: "var(--accent-amber)", marginBottom: "0.75rem" }}>
                  ⚠️ Checks Not Performed & Limitations
                </h4>
                {checksNotPerformed.length > 0 && (
                  <ul style={{ listStyle: "none", display: "flex", flexDirection: "column", gap: "0.4rem", marginBottom: "0.75rem" }}>
                    {checksNotPerformed.map((chk, idx) => (
                      <li key={idx} style={{ fontSize: "0.82rem", color: "var(--text-secondary)", display: "flex", gap: "0.5rem" }}>
                        <span style={{ color: "var(--accent-amber)" }}>•</span>
                        <span>{chk}</span>
                      </li>
                    ))}
                  </ul>
                )}
                {profilingLimitations.length > 0 && (
                  <ul style={{ listStyle: "none", display: "flex", flexDirection: "column", gap: "0.4rem" }}>
                    {profilingLimitations.map((lim, idx) => (
                      <li key={idx} style={{ fontSize: "0.82rem", color: "var(--text-muted)", display: "flex", gap: "0.5rem" }}>
                        <span>•</span>
                        <span>{lim}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ADVANCED TAB: CHANGE HISTORY */}
      {showAdvanced && activeTab === "history" && (
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1.25rem" }}>
            <div>
              <h3 style={{ fontSize: "1.2rem", fontWeight: 700 }}>
                Change History & Undo Checkpoints
              </h3>
              <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginTop: "0.2rem" }}>
                Every change you applied, with timestamps and instant undo support.
              </p>
            </div>
            {stateIndex > 0 && (
              <button className="btn btn-secondary" onClick={handleUndo} disabled={isUndoing}>
                {isUndoing ? "Undoing..." : "↺ Undo Last Change"}
              </button>
            )}
          </div>

          {isLoadingHistory ? (
            <div style={{ padding: "2rem", textAlign: "center", color: "var(--text-muted)" }}>
              Loading change history...
            </div>
          ) : historyItems.length === 0 ? (
            <div style={{ padding: "2rem", textAlign: "center", color: "var(--text-muted)" }}>
              No changes applied yet.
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
                          Step {item.state_to}
                        </span>
                        <span style={{ fontWeight: 600, fontSize: "0.95rem" }}>
                          {item.summary || item.action || `Change ${item.op_id}`}
                        </span>
                      </div>
                    </div>
                    <span style={{ fontSize: "0.75rem", color: "var(--text-muted)", fontFamily: "var(--font-mono)" }}>
                      {new Date(item.created_at).toLocaleString()}
                    </span>
                  </div>
                  {item.affected_rows !== null && item.affected_rows !== undefined && (
                    <div style={{ marginTop: "0.4rem", fontSize: "0.78rem", color: "var(--accent-cyan)" }}>
                      Affected rows: {item.affected_rows}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
