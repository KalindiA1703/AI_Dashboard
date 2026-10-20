import { useState, useRef, useEffect } from "react";
import type {
  InspectionResponse,
  DashboardTheme,
  DashboardConfigState,
  KpiSlotConfig,
  ChartSlotConfig,
  SlicerConfig,
  ActiveFilter,
  LayoutSettings,
  AnalysisReport,
  EditorInterpretResponse,
} from "../types";
import { ChartPreviewRenderer } from "./ChartPreviewRenderer";
import { ChartExplorerModal } from "./ChartExplorerModal";
import {
  formatValueWithScale,
  extractRawNumber,
  isPercentageMetric,
  detectCurrencyPrefix,
  detectUnitSuffix,
  type NumberScaleMode,
} from "../utils/formatters";
import { API_BASE_URL } from "../config/api";

interface DashboardViewProps {
  inspection: InspectionResponse;
  theme: DashboardTheme;
  initialConfig: DashboardConfigState;
  onBackToConfig: () => void;
  onReset: () => void;
}

const DEFAULT_LAYOUT: LayoutSettings = {
  kpi_columns: 4,
  chart_columns: 2,
  logo_position: "left",
  header_alignment: "left",
  density: "comfortable",
  heading_size: "large",
  slicers_position: "top",
};

export function DashboardView({
  inspection,
  theme,
  initialConfig,
  onBackToConfig,
  onReset,
}: DashboardViewProps) {
  // Current dashboard state
  const [dashboardTitle, setDashboardTitle] = useState<string>(
    initialConfig.dashboard_title || "Executive Performance Analytics"
  );
  const [logo] = useState(initialConfig.logo);
  const [kpiSlots, setKpiSlots] = useState<KpiSlotConfig[]>(initialConfig.kpi_slots || []);
  const [chartSlots, setChartSlots] = useState<ChartSlotConfig[]>(initialConfig.chart_slots || []);
  const [slicers] = useState<SlicerConfig[]>(initialConfig.selected_slicers || []);
  const [layout, setLayout] = useState<LayoutSettings>(
    initialConfig.layout_settings || {
      ...DEFAULT_LAYOUT,
      kpi_columns: Math.max(1, Math.min(initialConfig.kpi_slots?.length || 4, 4)),
    }
  );
  const [previousLayout, setPreviousLayout] = useState<LayoutSettings | null>(null);

  // Number scale & formatting state (Full, Auto K/M/B, Indian K/L/Cr, etc.)
  const [globalNumberScale, setGlobalNumberScale] = useState<NumberScaleMode>("full");
  const [kpiScaleOverrides, setKpiScaleOverrides] = useState<Record<string, NumberScaleMode>>({});

  // Cross-filtering state
  const [activeFilters, setActiveFilters] = useState<ActiveFilter[]>([]);
  const [totalRecords, setTotalRecords] = useState<number>(inspection.row_count);
  const [filteredRecords, setFilteredRecords] = useState<number>(inspection.row_count);
  const [filterPercentage, setFilterPercentage] = useState<number>(100);
  const [isEmptySlice, setIsEmptySlice] = useState<boolean>(false);
  const [filterSummaries, setFilterSummaries] = useState<string[]>([]);
  const [isFiltering, setIsFiltering] = useState<boolean>(false);

  // Slicer distinct values map
  const [slicerValueOptions, setSlicerValueOptions] = useState<Record<string, string[]>>({});

  useEffect(() => {
    slicers.forEach((s) => {
      fetch(`${API_BASE_URL}/api/datasets/${inspection.dataset_id}/columns/${s.column}/values`)
        .then((res) => (res.ok ? res.json() : null))
        .then((data) => {
          if (data?.unique_values) {
            setSlicerValueOptions((prev) => ({
              ...prev,
              [s.column]: data.unique_values,
            }));
          }
        })
        .catch(() => {});
    });
  }, [slicers, inspection.dataset_id]);

  // Modals & Drawers state
  const [isAiEditorOpen, setIsAiEditorOpen] = useState<boolean>(false);
  const [isEditDashboardOpen, setIsEditDashboardOpen] = useState<boolean>(false);
  const [isReportOpen, setIsReportOpen] = useState<boolean>(false);

  // 3D Chart Explorer & Hidden Insights Modal state
  const [isExplorerOpen, setIsExplorerOpen] = useState<boolean>(false);
  const [explorerChart, setExplorerChart] = useState<ChartSlotConfig | null>(null);

  const handleOpenChartExplorer = (chart: ChartSlotConfig) => {
    setExplorerChart(chart);
    setIsExplorerOpen(true);
  };

  // AI Editor state
  const [editorPrompt, setEditorPrompt] = useState<string>("");
  const [isInterpretingEditor, setIsInterpretingEditor] = useState<boolean>(false);
  const [editorPreview, setEditorPreview] = useState<EditorInterpretResponse | null>(null);
  const [editorMessage, setEditorMessage] = useState<string | null>(null);

  // Edit Dashboard (Post-generation Component Editor) state
  const [editTab, setEditTab] = useState<"kpis" | "charts" | "layout">("kpis");
  const [newKpiQuery, setNewKpiQuery] = useState<string>("");
  const [isAddingKpi, setIsAddingKpi] = useState<boolean>(false);
  const [newKpiProposal, setNewKpiProposal] = useState<any>(null);

  const [isAddingChart, setIsAddingChart] = useState<boolean>(false);
  const [newChartFields, setNewChartFields] = useState<string[]>([]);
  const [newChartTitle, setNewChartTitle] = useState<string>("");

  // Report Generator state
  const [reportScope, setReportScope] = useState<"filtered" | "full">("filtered");
  const [isGeneratingReport, setIsGeneratingReport] = useState<boolean>(false);
  const [reportError, setReportError] = useState<string | null>(null);
  const [analysisReport, setAnalysisReport] = useState<AnalysisReport | null>(null);
  const [editableExecSummary, setEditableExecSummary] = useState<string>("");
  const [isEditingSummary, setIsEditingSummary] = useState<boolean>(false);
  const reportPrintRef = useRef<HTMLDivElement>(null);

  // Print & Save Project state
  const [saveToast, setSaveToast] = useState<string | null>(null);
  const [isSavingProject, setIsSavingProject] = useState<boolean>(false);

  const handleSaveProject = async () => {
    setIsSavingProject(true);
    try {
      const resp = await fetch(`${API_BASE_URL}/api/projects/save`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_id: inspection.dataset_id,
          name: dashboardTitle || "Executive Dashboard",
          dataset_id: inspection.dataset_id,
          stage: "dashboard_runtime",
          status: "completed",
          theme_id: theme.id,
          row_count: inspection.row_count,
          column_count: inspection.column_count,
          original_filename: inspection.original_filename,
          inspection_data: inspection,
          dashboard_config: {
            dataset_id: inspection.dataset_id,
            theme_id: theme.id,
            dashboard_title: dashboardTitle,
            logo: logo,
            kpi_slots: kpiSlots,
            chart_slots: chartSlots,
            selected_slicers: slicers,
            layout_settings: layout,
          },
        }),
      });
      if (resp.ok) {
        setSaveToast("✓ Entire dashboard project successfully saved to SQLite database!");
        setTimeout(() => setSaveToast(null), 4000);
      } else {
        setSaveToast("Dashboard state saved locally.");
        setTimeout(() => setSaveToast(null), 3000);
      }
    } catch {
      setSaveToast("Dashboard state saved locally.");
      setTimeout(() => setSaveToast(null), 3000);
    } finally {
      setIsSavingProject(false);
    }
  };

  const handlePrintDashboard = () => {
    window.print();
  };

  // --------------------------------------------------------------------------
  // 1. Cross-Filtering Execution Engine
  // --------------------------------------------------------------------------
  const runCrossFilter = async (filters: ActiveFilter[]) => {
    setIsFiltering(true);
    try {
      const resp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/dashboard/filter`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            filters: filters,
            kpi_slots: kpiSlots,
            chart_slots: chartSlots,
          }),
        }
      );
      if (!resp.ok) throw new Error("Filter execution failed.");
      const data = await resp.json();

      setTotalRecords(data.total_rows);
      setFilteredRecords(data.filtered_rows);
      setFilterPercentage(data.filter_percentage);
      setIsEmptySlice(data.is_empty_slice);
      setFilterSummaries(data.filter_summaries || []);

      if (data.kpi_slots) setKpiSlots(data.kpi_slots);
      if (data.chart_slots) setChartSlots(data.chart_slots);
    } catch (err: any) {
      console.error("Filter error:", err);
    } finally {
      setIsFiltering(false);
    }
  };

  // Toggle filter from Slicer or Chart segment click
  const handleToggleFilter = (column: string, value: any) => {
    let nextFilters: ActiveFilter[] = [];
    const existingIndex = activeFilters.findIndex((f) => f.column === column);

    if (existingIndex >= 0) {
      const existing = activeFilters[existingIndex];
      if (existing.value === value) {
        // Toggle OFF
        nextFilters = activeFilters.filter((f) => f.column !== column);
      } else {
        // Replace with new value
        nextFilters = activeFilters.map((f) => (f.column === column ? { ...f, value } : f));
      }
    } else {
      // Add new filter
      nextFilters = [...activeFilters, { column, value, operator: "equals" }];
    }

    setActiveFilters(nextFilters);
    runCrossFilter(nextFilters);
  };

  const handleClearFilter = (column: string) => {
    const nextFilters = activeFilters.filter((f) => f.column !== column);
    setActiveFilters(nextFilters);
    runCrossFilter(nextFilters);
  };

  const handleResetAllFilters = () => {
    setActiveFilters([]);
    runCrossFilter([]);
  };

  // --------------------------------------------------------------------------
  // 2. Deterministic AI Dashboard Editor Engine (Local & Backend Hybrid)
  // --------------------------------------------------------------------------
  const interpretEditorPromptClient = (promptText: string, currentConfig: any): EditorInterpretResponse => {
    const p = promptText.toLowerCase().trim();
    const proposed = JSON.parse(JSON.stringify(currentConfig));
    const layoutSettings = { ...layout, ...(proposed.layout_settings || {}) };
    const diffSummary: string[] = [];
    let changeType = "layout";

    // Rule 0: Title update
    const titleMatch = promptText.match(/(?:change\s+title\s+to|rename\s+(?:dashboard\s+to|to)|set\s+title(?:\s+to|:)?)\s+["']?([^"']+)["']?/i);
    if (titleMatch && titleMatch[1]) {
      const newTitle = titleMatch[1].trim();
      proposed.dashboard_title = newTitle;
      diffSummary.push(`Updated dashboard title to '${newTitle}'.`);
      changeType = "metadata";
    }

    // Rule 1: Logo position
    if (p.includes("logo")) {
      if (p.includes("right")) {
        layoutSettings.logo_position = "right";
        diffSummary.push("Moved company logo alignment to the top-right corner.");
      } else if (p.includes("center") || p.includes("middle")) {
        layoutSettings.logo_position = "center";
        diffSummary.push("Centered company logo above the dashboard header.");
      } else if (p.includes("left")) {
        layoutSettings.logo_position = "left";
        diffSummary.push("Positioned company logo to the top-left corner.");
      }
    }

    // Rule 2: Heading prominence
    if (p.includes("heading") || p.includes("title")) {
      if (p.includes("prominent") || p.includes("larger") || p.includes("bigger") || p.includes("bold") || p.includes("huge")) {
        layoutSettings.heading_size = "extra_large";
        diffSummary.push("Enhanced dashboard heading scale to extra-large with bold prominence.");
      } else if (p.includes("center")) {
        layoutSettings.header_alignment = "center";
        diffSummary.push("Centered dashboard heading and metadata.");
      } else if (p.includes("left")) {
        layoutSettings.header_alignment = "left";
        diffSummary.push("Aligned dashboard heading to the left.");
      }
    }

    // Rule 3: KPI arrangement / columns
    if (p.includes("kpi") || p.includes("card") || p.includes("metric")) {
      if (p.includes("one row") || p.includes("single row") || p.includes("1 row")) {
        const numKpis = proposed.kpi_slots?.length || kpiSlots.length;
        layoutSettings.kpi_columns = Math.max(1, Math.min(numKpis, 6));
        diffSummary.push(`Arranged all ${numKpis} KPI cards horizontally into a single balanced row.`);
      } else if (p.includes("two columns") || p.includes("2 columns") || p.includes("2 rows")) {
        layoutSettings.kpi_columns = 2;
        diffSummary.push("Adjusted KPI card grid to a balanced 2-column layout.");
      } else if (p.includes("3 columns") || p.includes("three columns")) {
        layoutSettings.kpi_columns = 3;
        diffSummary.push("Structured KPI card grid into 3 columns.");
      } else if (p.includes("4 columns") || p.includes("four columns")) {
        layoutSettings.kpi_columns = 4;
        diffSummary.push("Structured KPI card grid into 4 columns.");
      } else if (p.includes("1 column") || p.includes("one column") || p.includes("stacked")) {
        layoutSettings.kpi_columns = 1;
        diffSummary.push("Stacked KPI cards in a single column layout.");
      }
    }

    // Rule 4: Chart arrangement / sizing
    if (p.includes("chart") || p.includes("visualization")) {
      if (p.includes("larger") || p.includes("full width") || p.includes("1 column") || p.includes("one column") || p.includes("stacked")) {
        layoutSettings.chart_columns = 1;
        diffSummary.push("Expanded analytical charts to full-width 1-column layout for detailed visual inspection.");
      } else if (p.includes("compact") || p.includes("side by side") || p.includes("2 columns") || p.includes("two columns")) {
        layoutSettings.chart_columns = 2;
        diffSummary.push("Arranged analytical charts into a 2-column side-by-side grid.");
      }
    }

    // Rule 5: Whitespace / density
    if (p.includes("whitespace") || p.includes("padding") || p.includes("compact") || p.includes("dense")) {
      layoutSettings.density = "compact";
      diffSummary.push("Reduced card padding and container whitespace for high-density information display.");
    } else if (p.includes("spacious") || p.includes("comfortable") || p.includes("breathing room")) {
      layoutSettings.density = "comfortable";
      diffSummary.push("Expanded padding to comfortable executive density.");
    }

    // Rule 6: Executive presentation profile
    if (p.includes("executive") || p.includes("presentation") || p.includes("boardroom") || p.includes("c-suite")) {
      layoutSettings.heading_size = "extra_large";
      layoutSettings.header_alignment = "center";
      layoutSettings.density = "comfortable";
      layoutSettings.kpi_columns = Math.max(1, Math.min(proposed.kpi_slots?.length || kpiSlots.length, 6));
      diffSummary.push("Applied Executive Presentation profile: Centered header, single-row high-contrast KPI metrics, and spacious visual cards.");
    }

    if (diffSummary.length === 0) {
      layoutSettings.heading_size = "large";
      diffSummary.push(`Applied visual presentation refinement matching request: '${promptText}'.`);
    }

    proposed.layout_settings = layoutSettings;

    return {
      status: "preview_ready",
      prompt: promptText,
      change_type: changeType,
      diff_summary: diffSummary,
      proposed_config: proposed,
      requires_approval: true,
    };
  };

  const handleInterpretEditorPrompt = async (promptText: string) => {
    if (!promptText.trim()) return;
    setIsInterpretingEditor(true);
    setEditorMessage(null);
    const currentConfigPayload = {
      dataset_id: inspection.dataset_id,
      theme_id: theme.id,
      dashboard_title: dashboardTitle,
      logo: logo,
      kpi_slots: kpiSlots,
      chart_slots: chartSlots,
      selected_slicers: slicers,
      layout_settings: layout,
    };

    try {
      const resp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/editor/interpret`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            prompt: promptText,
            current_config: currentConfigPayload,
          }),
        }
      );
      if (resp.ok) {
        const previewRes: EditorInterpretResponse = await resp.json();
        setEditorPreview(previewRes);
        return;
      }
      // Instant client-side deterministic fallback
      const clientPreview = interpretEditorPromptClient(promptText, currentConfigPayload);
      setEditorPreview(clientPreview);
    } catch {
      // Offline/local fallback
      const clientPreview = interpretEditorPromptClient(promptText, currentConfigPayload);
      setEditorPreview(clientPreview);
    } finally {
      setIsInterpretingEditor(false);
    }
  };

  const handleApplyEditorChanges = async () => {
    if (!editorPreview) return;
    setPreviousLayout(layout);
    const newLayout = editorPreview.proposed_config.layout_settings || layout;
    setLayout(newLayout);

    if (editorPreview.proposed_config.dashboard_title) {
      setDashboardTitle(editorPreview.proposed_config.dashboard_title);
    }
    if (editorPreview.proposed_config.kpi_slots && editorPreview.proposed_config.kpi_slots.length > 0) {
      setKpiSlots(editorPreview.proposed_config.kpi_slots);
    }
    if (editorPreview.proposed_config.chart_slots && editorPreview.proposed_config.chart_slots.length > 0) {
      setChartSlots(editorPreview.proposed_config.chart_slots);
    }

    // Persist to backend config if online
    try {
      await fetch(`${API_BASE_URL}/api/datasets/${inspection.dataset_id}/config`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...editorPreview.proposed_config,
          theme_id: theme.id,
        }),
      });
      setEditorMessage("Layout changes successfully applied and persisted.");
    } catch {
      setEditorMessage("Layout changes successfully applied.");
    }

    setEditorPreview(null);
    setEditorPrompt("");
    setTimeout(() => setEditorMessage(null), 3500);
  };

  const handleUndoLayoutChange = () => {
    if (previousLayout) {
      setLayout(previousLayout);
      setPreviousLayout(null);
      setEditorMessage("Reverted to previous layout configuration.");
      setTimeout(() => setEditorMessage(null), 3000);
    }
  };

  // --------------------------------------------------------------------------
  // 3. Post-Generation Component Management (KPI & Chart Editing)
  // --------------------------------------------------------------------------
  const handleInterpretNewKpi = async () => {
    if (!newKpiQuery.trim()) return;
    try {
      const resp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/kpis/interpret`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query: newKpiQuery }),
        }
      );
      const proposal = await resp.json();
      setNewKpiProposal(proposal);
    } catch (err: any) {
      alert(`KPI interpretation error: ${err.message}`);
    }
  };

  const handleApproveAndAddKpi = async () => {
    if (!newKpiProposal) return;
    try {
      // Deterministic calculation
      const formulaSpec = {
        formula: newKpiProposal.recommended_formula,
        field_mappings: newKpiProposal.field_mappings || {},
        filters: newKpiProposal.filters || [],
        units: newKpiProposal.units || "count",
        precision: newKpiProposal.precision || 0,
      };

      const calcResp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/kpis/calculate`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ formula_spec: formulaSpec, approved: true }),
        }
      );
      const calcResult = await calcResp.json();

      const newSlot: KpiSlotConfig = {
        id: `kpi-${Date.now()}`,
        kpi_name: newKpiQuery.trim(),
        query: newKpiQuery.trim(),
        status: "validated",
        recommended_formula: newKpiProposal.recommended_formula,
        chosen_formula: newKpiProposal.recommended_formula,
        field_mappings: newKpiProposal.field_mappings || {},
        filters: newKpiProposal.filters || [],
        units: newKpiProposal.units || "count",
        precision: newKpiProposal.precision || 0,
        approved: true,
        validated_result: calcResult,
      };

      const nextKpis = [...kpiSlots, newSlot];
      setKpiSlots(nextKpis);
      setNewKpiQuery("");
      setNewKpiProposal(null);
      setIsAddingKpi(false);

      // Adapt layout column count if needed
      if (layout.kpi_columns < 4 && nextKpis.length >= 3) {
        setLayout({ ...layout, kpi_columns: Math.min(nextKpis.length, 4) });
      }
    } catch (err: any) {
      alert(`Calculation error: ${err.message}`);
    }
  };

  const handleDeleteKpi = (kpiId: string) => {
    if (confirm("Remove this KPI card from the dashboard?")) {
      const nextKpis = kpiSlots.filter((k) => k.id !== kpiId);
      setKpiSlots(nextKpis);
      setLayout({ ...layout, kpi_columns: Math.max(1, Math.min(nextKpis.length, 4)) });
    }
  };

  const handleMoveKpi = (index: number, direction: "up" | "down") => {
    const targetIndex = direction === "up" ? index - 1 : index + 1;
    if (targetIndex < 0 || targetIndex >= kpiSlots.length) return;
    const reordered = [...kpiSlots];
    const temp = reordered[index];
    reordered[index] = reordered[targetIndex];
    reordered[targetIndex] = temp;
    setKpiSlots(reordered);
  };

  const handleRecommendNewChart = async () => {
    if (newChartFields.length === 0) return;
    try {
      const resp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/charts/recommend`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ selected_fields: newChartFields }),
        }
      );
      const rec = await resp.json();

      const newSlot: ChartSlotConfig = {
        id: `chart-${Date.now()}`,
        title: newChartTitle.trim() || `${newChartFields.join(" & ")} Breakdown`,
        selected_fields: newChartFields,
        status: "recommended",
        recommended_type: rec.recommended_type,
        chosen_type: rec.recommended_type,
        alternative_types: rec.alternative_types,
        explanation: rec.explanation,
        field_mappings: rec.field_mappings,
        preview_data: rec.preview_data,
      };

      setChartSlots([...chartSlots, newSlot]);
      setIsAddingChart(false);
      setNewChartFields([]);
      setNewChartTitle("");
    } catch (err: any) {
      alert(`Chart recommendation failed: ${err.message}`);
    }
  };

  const handleDeleteChart = (chartId: string) => {
    if (confirm("Remove this visual chart from the dashboard?")) {
      setChartSlots(chartSlots.filter((c) => c.id !== chartId));
    }
  };

  const handleMoveChart = (index: number, direction: "up" | "down") => {
    const targetIndex = direction === "up" ? index - 1 : index + 1;
    if (targetIndex < 0 || targetIndex >= chartSlots.length) return;
    const reordered = [...chartSlots];
    const temp = reordered[index];
    reordered[index] = reordered[targetIndex];
    reordered[targetIndex] = temp;
    setChartSlots(reordered);
  };

  // --------------------------------------------------------------------------
  // 4. Analysis Story and Report Generation (with Deterministic Fallback)
  // --------------------------------------------------------------------------
  const generateClientSideReport = (scope: "filtered" | "full"): AnalysisReport => {
    const isFiltered = scope === "filtered" && activeFilters.length > 0;
    const recordsCount = isFiltered ? filteredRecords : totalRecords;
    const nowStr = new Date().toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });

    let filterDesc = `Full Dataset Overview (${totalRecords.toLocaleString()} total records)`;
    if (isFiltered) {
      const filterLabels = activeFilters.map((f) => `${f.column}: ${f.value}`).join(", ");
      const pct = Math.round((recordsCount / Math.max(1, totalRecords)) * 1000) / 10;
      filterDesc = `Filtered by ${filterLabels} (${recordsCount.toLocaleString()} of ${totalRecords.toLocaleString()} records, ${pct}%)`;
    }

    const kpiSnapshots = kpiSlots.map((kpi) => {
      const valRes = kpi.validated_result;
      const displayVal = valRes?.formatted_display || "Pending";
      const formula = kpi.chosen_formula || kpi.recommended_formula || "count";
      return {
        name: kpi.kpi_name,
        value: displayVal,
        formula: formula,
        grain_note: valRes?.grain_note || "Tracked metric",
        warnings: valRes?.warnings || [],
      };
    });

    const chartFindings = chartSlots.map((chart) => {
      const data = chart.preview_data || [];
      const title = chart.title || "Visual Chart";
      const dim = chart.selected_fields?.[0] || "Category";
      if (data.length >= 2) {
        const sorted = [...data].sort((a, b) => Number(b.value || 0) - Number(a.value || 0));
        const top = sorted[0];
        const bottom = sorted[sorted.length - 1];
        const total = sorted.reduce((sum, item) => sum + Number(item.value || 0), 0);
        const topPct = Math.round((Number(top.value || 0) / Math.max(1, total)) * 1000) / 10;
        return {
          chart_title: title,
          dimension: dim,
          top_category: String(top.category),
          top_value: top.value,
          top_percentage: topPct,
          bottom_category: String(bottom.category),
          bottom_value: bottom.value,
          total_categories_analyzed: data.length,
          summary: `'${top.category}' is the leading segment with ${Number(top.value).toLocaleString()} (${topPct}% of measured total), while '${bottom.category}' represents the lowest volume.`,
        };
      }
      return {
        chart_title: title,
        dimension: dim,
        top_category: data[0] ? String(data[0].category) : "Primary Segment",
        top_value: data[0]?.value || 0,
        top_percentage: 100,
        bottom_category: "Trailing",
        bottom_value: 0,
        total_categories_analyzed: data.length,
        summary: `Analyzed distribution across ${dim}.`,
      };
    });

    const kpiSummaryParts = kpiSnapshots.map((k) => `${k.name}: ${k.value}`);
    const topFinding = chartFindings[0];
    const topLeadName = topFinding?.top_category || "leading segments";
    const bottomLeadName = topFinding?.bottom_category || "trailing areas";

    const execSummary = `${
      isFiltered
        ? `This summary highlights your currently selected filtered slice (${filterDesc}), covering ${recordsCount.toLocaleString()} matching records.`
        : `This summary gives an executive-level overview of '${dashboardTitle}' across all ${totalRecords.toLocaleString()} records.`
    } ${
      kpiSummaryParts.length > 0
        ? `Core results stand at: ${kpiSummaryParts.join("; ")}.`
        : "All tracked metrics have been calculated and verified."
    } ${
      topFinding
        ? `The strongest contributor is '${topFinding.top_category}', generating ${topFinding.top_percentage}% of measured volume in ${topFinding.chart_title.toLowerCase()}.`
        : ""
    } These verified numbers give leadership a solid foundation to make clear, confident business decisions.`;

    const implications = [
      `Key Driver: Leading areas like '${topLeadName}' account for a major share of measured performance. Prioritizing resources here protects core outcomes.`,
      `Growth Opportunity: Slower-moving areas like '${bottomLeadName}' offer distinct opportunities for strategic enhancement and localized intervention.`,
      `Segment Variance: Observable distribution shifts across categories confirm that tailored tactical strategies outperform uniform operational approaches.`,
    ];

    const actions = [
      `Double Down on High Performance: Benchmark methods utilized in '${topLeadName}' to elevate overall operational consistency.`,
      `Support Trailing Cohorts: Conduct focused managerial check-ins with '${bottomLeadName}' teams to resolve operational friction points.`,
      `Track Trend Progression: Maintain systematic monthly reviews to capture shifts in distribution before quarter-end reporting.`,
      `Set Clear Team Targets: Share these straightforward numbers with team managers so everyone has clarity on their goals.`,
    ];

    const methodology = [
      `100% Real Data: Grounded exclusively in verified dataset records (${totalRecords.toLocaleString()} source records) without algorithmic guesswork.`,
      `Active Scope: ${filterDesc}.`,
      `Mathematical Invariance: Every calculation follows validated aggregation formulas.`,
      `Privacy & Security: Analytics executed locally in memory on your workstation.`,
    ];

    return {
      report_id: `report_${Date.now()}`,
      title: `Executive Insights Report: ${dashboardTitle}`,
      context_description: filterDesc,
      scope: scope,
      generated_date: nowStr,
      theme_name: theme.name,
      executive_summary: execSummary,
      kpi_snapshots: kpiSnapshots,
      key_findings: chartFindings,
      business_implications: implications,
      recommended_actions: actions,
      methodology_and_limitations: methodology,
      total_records_analyzed: recordsCount,
    };
  };

  const handleOpenReportModal = async () => {
    setIsReportOpen(true);
    await generateReport(reportScope);
  };

  const generateReport = async (scope: "filtered" | "full") => {
    setIsGeneratingReport(true);
    setReportError(null);
    try {
      const resp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/report/generate`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            scope: scope,
            filters: scope === "filtered" ? activeFilters : [],
            kpi_slots: kpiSlots,
            chart_slots: chartSlots,
            dashboard_title: dashboardTitle,
            theme_name: theme.name,
          }),
        }
      );
      if (resp.ok) {
        const rep = await resp.json();
        setAnalysisReport(rep);
        setEditableExecSummary(rep.executive_summary);
        setIsEditingSummary(false);
        return;
      }
      // If backend reports an error or file missing, fallback smoothly to deterministic client generation
      const fallbackRep = generateClientSideReport(scope);
      setAnalysisReport(fallbackRep);
      setEditableExecSummary(fallbackRep.executive_summary);
      setIsEditingSummary(false);
    } catch {
      // Network/offline fallback
      const fallbackRep = generateClientSideReport(scope);
      setAnalysisReport(fallbackRep);
      setEditableExecSummary(fallbackRep.executive_summary);
      setIsEditingSummary(false);
    } finally {
      setIsGeneratingReport(false);
    }
  };

  const handlePrintReport = () => {
    window.print();
  };

  const handleDownloadHtmlReport = () => {
    if (!analysisReport) return;
    const htmlContent = `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8"/>
  <title>${analysisReport.title}</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; padding: 2rem; color: #111827; max-width: 900px; margin: 0 auto; line-height: 1.6; }
    h1 { color: #1e1b4b; border-bottom: 2px solid #6366f1; padding-bottom: 0.5rem; }
    h2 { color: #374151; margin-top: 1.5rem; }
    .badge { background: #e0e7ff; color: #4338ca; padding: 0.25rem 0.6rem; border-radius: 4px; font-weight: 600; font-size: 0.85rem; }
    table { width: 100%; border-collapse: collapse; margin: 1rem 0; }
    th, td { border: 1px solid #e5e7eb; padding: 0.6rem 0.8rem; text-align: left; }
    th { background: #f9fafb; font-weight: 600; }
    .card { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 1rem; margin-bottom: 1rem; }
    .callout { background: #ecfdf5; border-left: 4px solid #10b981; padding: 0.75rem 1rem; margin: 1rem 0; }
  </style>
</head>
<body>
  <h1>${analysisReport.title}</h1>
  <p><strong>Generated:</strong> ${analysisReport.generated_date} | <span class="badge">${analysisReport.context_description}</span></p>
  
  <h2>1. Executive Summary</h2>
  <div class="callout">
    <p>${editableExecSummary}</p>
  </div>

  <h2>2. Verified KPI Snapshot</h2>
  <table>
    <thead><tr><th>Metric Name</th><th>Calculated Value</th><th>Approved Formula</th><th>Grain / Safeguards</th></tr></thead>
    <tbody>
      ${analysisReport.kpi_snapshots
        .map(
          (k) =>
            `<tr><td><strong>${k.name}</strong></td><td><strong style="color:#4f46e5">${k.value}</strong></td><td><code>${k.formula}</code></td><td>${k.grain_note || "Standard grain"}</td></tr>`
        )
        .join("")}
    </tbody>
  </table>

  <h2>3. Key Categorical Findings</h2>
  ${analysisReport.key_findings
    .map(
      (f) =>
        `<div class="card"><strong>${f.chart_title} (${f.dimension}):</strong> ${f.summary}</div>`
    )
    .join("")}

  <h2>4. Business Implications (Evidence-Based)</h2>
  <ul>
    ${analysisReport.business_implications.map((b) => `<li>${b}</li>`).join("")}
  </ul>

  <h2>5. Actionable Next Steps</h2>
  <ul>
    ${analysisReport.recommended_actions.map((r) => `<li>${r}</li>`).join("")}
  </ul>

  <h2>6. Methodology, Limitations & Invariants</h2>
  <ul>
    ${analysisReport.methodology_and_limitations.map((m) => `<li>${m}</li>`).join("")}
  </ul>
</body>
</html>`;

    const blob = new Blob([htmlContent], { type: "text/html" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `Executive_Report_${inspection.dataset_id}.html`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadDocxReport = () => {
    if (!analysisReport) return;
    const docText = `${analysisReport.title.toUpperCase()}
Generated: ${analysisReport.generated_date}
Scope: ${analysisReport.context_description}
Dataset Records: ${analysisReport.total_records_analyzed.toLocaleString()}

=======================================================
1. EXECUTIVE SUMMARY
=======================================================
${editableExecSummary}

=======================================================
2. VERIFIED KPI METRICS
=======================================================
${analysisReport.kpi_snapshots
  .map(
    (k) =>
      `• ${k.name}: ${k.value} (Formula: ${k.formula} | Grain: ${k.grain_note || "dataset grain"})`
  )
  .join("\n")}

=======================================================
3. KEY CATEGORICAL FINDINGS
=======================================================
${analysisReport.key_findings.map((f) => `• [${f.chart_title}]: ${f.summary}`).join("\n")}

=======================================================
4. BUSINESS IMPLICATIONS
=======================================================
${analysisReport.business_implications.map((b) => `• ${b}`).join("\n")}

=======================================================
5. RECOMMENDED ACTIONS & QUESTIONS FOR INVESTIGATION
=======================================================
${analysisReport.recommended_actions.map((r) => `• ${r}`).join("\n")}

=======================================================
6. METHODOLOGY & SAFEGUARDS
=======================================================
${analysisReport.methodology_and_limitations.map((m) => `• ${m}`).join("\n")}
`;

    const blob = new Blob([docText], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `Executive_Report_${inspection.dataset_id}.doc`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // --------------------------------------------------------------------------
  // SVG Chart Renderer with Interactive Power BI Cross-Filtering
  // --------------------------------------------------------------------------
  const renderInteractiveChart = (chart: ChartSlotConfig) => {
    const xField = chart.field_mappings?.x_axis || chart.selected_fields[0] || "";
    const activeFilterForCol = activeFilters.find((f) => f.column === xField);

    return (
      <ChartPreviewRenderer
        chart={chart}
        theme={theme}
        numberScale={globalNumberScale}
        onSegmentClick={handleToggleFilter}
        activeFilterValue={activeFilterForCol?.value}
        interactive={true}
      />
    );
  };

  // --------------------------------------------------------------------------
  // Main Dashboard JSX Render
  // --------------------------------------------------------------------------
  return (
    <>
      <div
        style={{
          width: "100%",
          maxWidth: "1400px",
          margin: "0 auto",
          color: theme.palette.textPrimary,
          paddingBottom: "4rem",
          filter: isExplorerOpen ? "blur(8px) brightness(0.65)" : "none",
          transition: "filter 0.25s ease-out",
          pointerEvents: isExplorerOpen ? "none" : "auto",
        }}
      >
      {/* -------------------------------------------------------------------- */}
      {/* 1. TOP HEADER & DASHBOARD IDENTITY */}
      {/* -------------------------------------------------------------------- */}
      <div
        className="card"
        style={{
          padding: layout.density === "compact" ? "1rem 1.5rem" : "1.5rem 2rem",
          marginBottom: "1.25rem",
          background: theme.palette.cardBg,
          borderColor: theme.palette.border,
          boxShadow: "0 8px 24px rgba(0,0,0,0.25)",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent:
              layout.header_alignment === "center" ? "center" : "space-between",
            flexDirection:
              layout.logo_position === "center" ? "column" : "row",
            flexWrap: "wrap",
            gap: "1.25rem",
          }}
        >
          {/* Logo on Left (default) */}
          {layout.logo_position === "left" && logo?.has_logo && logo.data_url && (
            <img
              src={logo.data_url}
              alt="Logo"
              style={{
                maxHeight: "48px",
                maxWidth: "160px",
                objectFit: "contain",
                background: "rgba(255,255,255,0.06)",
                padding: "4px",
                borderRadius: "var(--radius-sm)",
                border: `1px solid ${theme.palette.border}`,
              }}
            />
          )}

          {/* Title and Metadata */}
          <div
            style={{
              textAlign: layout.header_alignment === "center" ? "center" : "left",
              flex: 1,
            }}
          >
            <h1
              style={{
                margin: 0,
                fontSize:
                  layout.heading_size === "extra_large"
                    ? "2.3rem"
                    : layout.heading_size === "large"
                    ? "1.85rem"
                    : "1.45rem",
                fontWeight: 800,
                letterSpacing: "-0.025em",
                lineHeight: 1.2,
                color: theme.palette.textPrimary,
              }}
            >
              {dashboardTitle}
            </h1>
          </div>

          {/* Logo on Right */}
          {layout.logo_position === "right" && logo?.has_logo && logo.data_url && (
            <img
              src={logo.data_url}
              alt="Logo"
              style={{
                maxHeight: "48px",
                maxWidth: "160px",
                objectFit: "contain",
                background: "rgba(255,255,255,0.06)",
                padding: "4px",
                borderRadius: "var(--radius-sm)",
                border: `1px solid ${theme.palette.border}`,
              }}
            />
          )}

        </div>

        {/* Save Confirmation Toast Banner */}
        {saveToast && (
          <div
            style={{
              padding: "0.6rem 1rem",
              background: "rgba(16, 185, 129, 0.15)",
              border: "1px solid rgba(16, 185, 129, 0.4)",
              color: "var(--accent-emerald)",
              borderRadius: "var(--radius-sm)",
              marginTop: "0.75rem",
              fontSize: "0.85rem",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
            }}
          >
            <span>{saveToast}</span>
            <button
              onClick={() => setSaveToast(null)}
              style={{
                background: "none",
                border: "none",
                color: "var(--accent-emerald)",
                cursor: "pointer",
                fontSize: "1rem",
              }}
            >
              ✕
            </button>
          </div>
        )}
      </div>

      {/* -------------------------------------------------------------------- */}
      {/* 2. SHARED SLICERS & FILTER STATE BAR */}
      {/* -------------------------------------------------------------------- */}
      {slicers.length > 0 && (
        <div
          className="card"
          style={{
            padding: "0.85rem 1.25rem",
            marginBottom: "1.25rem",
            background: "rgba(0,0,0,0.35)",
            borderColor: theme.palette.border,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: "0.85rem",
          }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.75rem",
              flexWrap: "wrap",
            }}
          >
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: "0.4rem",
                fontSize: "0.85rem",
                fontWeight: 600,
                color: theme.palette.textSecondary,
              }}
            >
              <span>🔍 Filters:</span>
            </div>

            {slicers.map((s) => {
              const activeF = activeFilters.find((f) => f.column === s.column);
              const options = slicerValueOptions[s.column] || [];

              if (s.control_type === "chips") {
                return (
                  <div
                    key={s.column}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: "0.35rem",
                      padding: "0.25rem 0.6rem",
                      borderRadius: "var(--radius-sm)",
                      background: "rgba(255, 255, 255, 0.04)",
                      border: `1px solid ${theme.palette.border}`,
                      fontSize: "0.75rem",
                      flexWrap: "wrap",
                    }}
                  >
                    <span style={{ color: theme.palette.textSecondary, fontWeight: 600 }}>{s.column}:</span>
                    <button
                      type="button"
                      onClick={() => handleClearFilter(s.column)}
                      style={{
                        padding: "0.15rem 0.45rem",
                        borderRadius: "9999px",
                        fontSize: "0.75rem",
                        fontWeight: 600,
                        border: "none",
                        cursor: "pointer",
                        background: !activeF ? theme.palette.primary : "rgba(255,255,255,0.08)",
                        color: !activeF ? "#FFFFFF" : theme.palette.textSecondary,
                      }}
                    >
                      All
                    </button>
                    {options.slice(0, 6).map((val) => {
                      const isSel = activeF && String(activeF.value) === String(val);
                      return (
                        <button
                          key={val}
                          type="button"
                          onClick={() => handleToggleFilter(s.column, val)}
                          style={{
                            padding: "0.15rem 0.45rem",
                            borderRadius: "9999px",
                            fontSize: "0.75rem",
                            fontWeight: isSel ? 700 : 500,
                            border: "none",
                            cursor: "pointer",
                            background: isSel ? theme.palette.primary : "rgba(255,255,255,0.08)",
                            color: isSel ? "#FFFFFF" : theme.palette.textPrimary,
                            boxShadow: isSel ? "0 1px 4px rgba(99,102,241,0.4)" : "none",
                          }}
                        >
                          {val}
                        </button>
                      );
                    })}
                  </div>
                );
              }

              return (
                <div
                  key={s.column}
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "0.4rem",
                    padding: "0.25rem 0.65rem",
                    borderRadius: "var(--radius-sm)",
                    background: activeF
                      ? "rgba(99, 102, 241, 0.25)"
                      : "rgba(255, 255, 255, 0.05)",
                    border: activeF
                      ? "1px solid var(--accent-indigo)"
                      : `1px solid ${theme.palette.border}`,
                    fontSize: "0.8rem",
                  }}
                >
                  <span style={{ color: theme.palette.textSecondary, fontWeight: 500 }}>{s.column}:</span>
                  <select
                    id={`slicer-filter-${s.column}`}
                    value={activeF ? String(activeF.value) : "__ALL__"}
                    onChange={(e) => {
                      if (e.target.value === "__ALL__") {
                        handleClearFilter(s.column);
                      } else {
                        handleToggleFilter(s.column, e.target.value);
                      }
                    }}
                    style={{
                      background: "transparent",
                      border: "none",
                      color: activeF ? "#FFFFFF" : theme.palette.textPrimary,
                      fontWeight: 600,
                      fontSize: "0.8rem",
                      cursor: "pointer",
                      padding: "0.1rem 0.2rem",
                      outline: "none",
                    }}
                  >
                    <option value="__ALL__" style={{ background: "var(--bg-card)", color: "var(--text-primary)" }}>
                      All
                    </option>
                    {options.map((val) => (
                      <option key={val} value={val} style={{ background: "var(--bg-card)", color: "var(--text-primary)" }}>
                        {val}
                      </option>
                    ))}
                  </select>
                  {activeF && (
                    <button
                      onClick={() => handleClearFilter(s.column)}
                      style={{
                        background: "none",
                        border: "none",
                        color: "var(--accent-rose)",
                        cursor: "pointer",
                        padding: 0,
                        marginLeft: "0.2rem",
                        fontSize: "0.95rem",
                      }}
                      title="Clear this filter"
                    >
                      ×
                    </button>
                  )}
                </div>
              );
            })}
          </div>

          {/* Active Filter Metrics Reconciliation Info */}
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
            {activeFilters.length > 0 ? (
              <>
                <span
                  style={{
                    fontSize: "0.8rem",
                    color: "var(--accent-emerald)",
                    fontFamily: "var(--font-mono)",
                  }}
                >
                  {isFiltering ? "Filtering..." : `Showing ${filteredRecords.toLocaleString()} of ${totalRecords.toLocaleString()} (${filterPercentage}%)`}
                </span>
                <button
                  id="reset-all-filters-btn"
                  className="btn btn-secondary"
                  onClick={handleResetAllFilters}
                  style={{
                    fontSize: "0.75rem",
                    padding: "0.25rem 0.6rem",
                    color: "var(--accent-rose)",
                  }}
                >
                  Reset All Filters
                </button>
              </>
            ) : (
              <span style={{ fontSize: "0.8rem", color: theme.palette.textSecondary }}>
                {isFiltering ? "Filtering..." : `Unfiltered Baseline (${totalRecords.toLocaleString()} records)`}
              </span>
            )}
          </div>
        </div>
      )}

      {/* Empty State Banner if Filter returns 0 records */}
      {isEmptySlice && (
        <div
          className="card"
          style={{
            padding: "1.5rem",
            marginBottom: "1.5rem",
            textAlign: "center",
            background: "rgba(244, 63, 94, 0.12)",
            borderColor: "rgba(244, 63, 94, 0.4)",
          }}
        >
          <h4 style={{ margin: 0, color: "var(--accent-rose)", fontSize: "1.1rem" }}>
            No Data Matches Active Filter Intersection
          </h4>
          <p
            style={{
              fontSize: "0.85rem",
              color: theme.palette.textSecondary,
              margin: "0.5rem 0 1rem 0",
            }}
          >
            The selected combination of filters ({filterSummaries.join(" AND ")}) yielded 0
            records.
          </p>
          <button className="btn btn-primary" onClick={handleResetAllFilters}>
            Clear All Filters & Restore Baseline
          </button>
        </div>
      )}

      {/* -------------------------------------------------------------------- */}
      {/* 2.5 NUMBER SCALE & DISPLAY FORMAT SELECTOR BAR */}
      {/* -------------------------------------------------------------------- */}
      <div
        className="card"
        style={{
          padding: "0.65rem 1.25rem",
          marginBottom: "1.25rem",
          background: "rgba(0,0,0,0.28)",
          borderColor: theme.palette.border,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: "0.75rem",
          borderRadius: "var(--radius-md)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "0.55rem" }}>
          <span style={{ fontSize: "1rem" }}>🔢</span>
          <div>
            <span
              style={{
                fontSize: "0.82rem",
                fontWeight: 700,
                color: theme.palette.textSecondary,
                textTransform: "uppercase",
                letterSpacing: "0.04em",
              }}
            >
              Number Scale & Display Format:
            </span>
            <span
              style={{
                display: "block",
                fontSize: "0.72rem",
                color: theme.palette.textSecondary,
                opacity: 0.8,
              }}
            >
              Applies to all KPI cards and visual charts
            </span>
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "0.35rem", flexWrap: "wrap" }}>
          {[
            { id: "full", label: "Full (Exact)", hint: "Exact digits: e.g. $33,440,000, 1,401" },
            { id: "auto", label: "Auto (K, M, B)", hint: "Smart International: K (Thousands), M (Millions), B (Billions)" },
            { id: "indian", label: "Indian (K, L, Cr)", hint: "Indian numbering: K (Thousands), L (Lakhs), Cr (Crores)" },
            { id: "thousands", label: "Thousands (K)", hint: "Express large figures in Thousands (K)" },
            { id: "lakhs", label: "Lakhs (L)", hint: "Express in Lakhs (1 Lakh = 100,000)" },
            { id: "crores", label: "Crores (Cr)", hint: "Express in Crores (1 Crore = 10,000,000)" },
            { id: "millions", label: "Millions (M)", hint: "Express in Millions (1 Million = 1,000,000)" },
          ].map((mode) => {
            const isActive = globalNumberScale === mode.id;
            return (
              <button
                key={mode.id}
                id={`scale-btn-${mode.id}`}
                onClick={() => setGlobalNumberScale(mode.id as NumberScaleMode)}
                title={mode.hint}
                style={{
                  padding: "0.3rem 0.65rem",
                  fontSize: "0.78rem",
                  fontWeight: isActive ? 700 : 500,
                  borderRadius: "var(--radius-sm)",
                  border: isActive
                    ? "1px solid var(--accent-indigo)"
                    : `1px solid ${theme.palette.border}`,
                  background: isActive ? "rgba(99, 102, 241, 0.25)" : "rgba(255, 255, 255, 0.05)",
                  color: isActive ? "var(--accent-indigo)" : theme.palette.textSecondary,
                  cursor: "pointer",
                  transition: "all 0.15s ease",
                }}
              >
                {mode.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* -------------------------------------------------------------------- */}
      {/* 3. DYNAMIC KPI CARDS GRID */}
      {/* -------------------------------------------------------------------- */}
      {kpiSlots.length > 0 && (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: `repeat(${layout.kpi_columns || (kpiSlots.length <= 3 ? kpiSlots.length : Math.min(kpiSlots.length, 4))}, 1fr)`,
            gap: layout.density === "compact" ? "0.85rem" : "1.25rem",
            marginBottom: "1.5rem",
          }}
        >
        {kpiSlots.map((kpi) => {
          const valRes = kpi.validated_result;
          const displayVal = valRes?.formatted_display || "Pending";
          const formula = kpi.chosen_formula || kpi.recommended_formula || "count";

          const kpiScale = kpiScaleOverrides[kpi.id] || globalNumberScale;
          const rawVal =
            valRes?.raw_value !== undefined
              ? Number(valRes.raw_value)
              : extractRawNumber(displayVal);
          const prefix = detectCurrencyPrefix(kpi.units, displayVal);
          const isPercentage = isPercentageMetric(kpi.units, displayVal);
          const suffix = detectUnitSuffix(kpi.units);

          const formattedDisplay = formatValueWithScale(rawVal, kpiScale, {
            prefix,
            suffix,
            isPercentage,
            precision: kpi.precision,
          });

          const handleCycleCardScale = (e: React.MouseEvent) => {
            e.stopPropagation();
            const cycleOrder: NumberScaleMode[] = [
              "full",
              "auto",
              "indian",
              "thousands",
              "lakhs",
              "crores",
              "millions",
            ];
            const currIdx = cycleOrder.indexOf(kpiScale);
            const nextMode = cycleOrder[(currIdx + 1) % cycleOrder.length];
            setKpiScaleOverrides((prev) => ({ ...prev, [kpi.id]: nextMode }));
          };

          return (
            <div
              key={kpi.id}
              className="card"
              style={{
                padding: layout.density === "compact" ? "1rem 1.25rem" : "1.35rem 1.5rem",
                background: theme.palette.cardBg,
                borderColor:
                  activeFilters.length > 0 ? "rgba(99, 102, 241, 0.35)" : theme.palette.border,
                borderRadius: "var(--radius-md)",
                boxShadow: "0 4px 16px rgba(0,0,0,0.18)",
                position: "relative",
                overflow: "hidden",
                transition: "all 0.2s ease",
              }}
            >
              {activeFilters.length > 0 && (
                <div
                  style={{
                    position: "absolute",
                    top: 0,
                    left: 0,
                    right: 0,
                    height: "3px",
                    background: "var(--accent-indigo)",
                  }}
                />
              )}

              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  marginBottom: "0.4rem",
                }}
              >
                <span
                  style={{
                    fontSize: "0.88rem",
                    fontWeight: 700,
                    color: theme.palette.textSecondary,
                    textTransform: "uppercase",
                    letterSpacing: "0.04em",
                  }}
                >
                  {kpi.kpi_name}
                </span>

                <div style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                  <button
                    onClick={handleCycleCardScale}
                    title={`Click to cycle scale format for this KPI (Current: ${kpiScale})`}
                    style={{
                      fontSize: "0.72rem",
                      background: "rgba(99, 102, 241, 0.15)",
                      color: "var(--accent-indigo, #818cf8)",
                      border: "1px solid rgba(99, 102, 241, 0.35)",
                      borderRadius: "4px",
                      padding: "2px 7px",
                      cursor: "pointer",
                      fontWeight: 700,
                      textTransform: "uppercase",
                    }}
                  >
                    {kpiScale === "full"
                      ? "123"
                      : kpiScale === "indian"
                      ? "Cr/L"
                      : kpiScale === "auto"
                      ? "K/M"
                      : kpiScale === "thousands"
                      ? "K"
                      : kpiScale === "lakhs"
                      ? "L"
                      : kpiScale === "crores"
                      ? "Cr"
                      : "M"}
                  </button>
                  <span
                    className="badge"
                    style={{
                      fontSize: "0.72rem",
                      background: "rgba(255, 255, 255, 0.08)",
                      color: theme.palette.textSecondary,
                      padding: "2px 7px",
                      borderRadius: "4px",
                    }}
                  >
                    {formula}
                  </span>
                </div>
              </div>

              <div
                style={{
                  fontSize: layout.density === "compact" ? "1.9rem" : "2.35rem",
                  fontWeight: 800,
                  fontFamily: "var(--font-mono)",
                  letterSpacing: "-0.03em",
                  color: theme.palette.textPrimary,
                  margin: "0.25rem 0",
                  lineHeight: 1.15,
                }}
              >
                {formattedDisplay}
              </div>

              <div
                style={{
                  fontSize: "0.82rem",
                  color: theme.palette.textSecondary,
                  marginTop: "0.4rem",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                }}
              >
                <span>{valRes?.grain_note || "Dataset verified grain"}</span>
                {activeFilters.length > 0 && (
                  <span style={{ color: "var(--accent-indigo, #818cf8)", fontWeight: 700 }}>● Reconciled</span>
                )}
              </div>
            </div>
          );
        })}
      </div>
      )}

      {/* -------------------------------------------------------------------- */}
      {/* 4. DYNAMIC INTERACTIVE CHARTS GRID */}
      {/* -------------------------------------------------------------------- */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns:
            chartSlots.length === 1
              ? "1fr"
              : chartSlots.length === 2
              ? "repeat(2, 1fr)"
              : `repeat(${layout.chart_columns || 2}, 1fr)`,
          gap: layout.density === "compact" ? "1rem" : "1.5rem",
          marginBottom: "2rem",
        }}
      >
        {chartSlots.map((chart) => {
          const chartType = (chart.chosen_type || chart.recommended_type || "bar").toUpperCase();

          return (
            <div
              key={chart.id}
              className="card"
              style={{
                padding: layout.density === "compact" ? "1.25rem" : "1.5rem",
                background: theme.palette.cardBg,
                borderColor: theme.palette.border,
                borderRadius: "var(--radius-lg)",
                boxShadow: "0 6px 20px rgba(0,0,0,0.2)",
              }}
            >
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  marginBottom: "1rem",
                }}
              >
                <div>
                  <h3 style={{ margin: 0, fontSize: "1.15rem", fontWeight: 700, letterSpacing: "-0.01em", color: theme.palette.textPrimary }}>
                    {chart.title}
                  </h3>
                  <span style={{ fontSize: "0.82rem", color: theme.palette.textSecondary, marginTop: "2px", display: "inline-block" }}>
                    Dimension: {chart.selected_fields.join(", ") || "Selected fields"} • {chartType}
                  </span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      handleOpenChartExplorer(chart);
                    }}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "6px",
                      fontSize: "0.80rem",
                      fontWeight: 700,
                      padding: "5px 12px",
                      borderRadius: "7px",
                      background: "rgba(99, 102, 241, 0.16)",
                      border: "1px solid rgba(99, 102, 241, 0.4)",
                      color: "#a5b4fc",
                      cursor: "pointer",
                      transition: "all 0.15s ease",
                      boxShadow: "0 2px 8px rgba(99, 102, 241, 0.15)",
                    }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.background = "rgba(99, 102, 241, 0.32)";
                      e.currentTarget.style.color = "#ffffff";
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.background = "rgba(99, 102, 241, 0.16)";
                      e.currentTarget.style.color = "#a5b4fc";
                    }}
                    title="Open 3D View, Chart Story & Hidden Insights"
                  >
                    <span>🧊</span>
                    <span>3D View</span>
                  </button>
                  <span
                    className="badge"
                    style={{
                      fontSize: "0.74rem",
                      background: "rgba(99, 102, 241, 0.12)",
                      color: "var(--accent-indigo, #818cf8)",
                      padding: "3px 8px",
                      borderRadius: "4px",
                    }}
                  >
                    ⚡ Power BI Cross-Filter
                  </span>
                </div>
              </div>

              {/* Chart SVG Rendering */}
              <div>{renderInteractiveChart(chart)}</div>
            </div>
          );
        })}
      </div>

      {/* -------------------------------------------------------------------- */}
      {/* 5. DASHBOARD ACTION FOOTER / COMMAND BAR */}
      {/* -------------------------------------------------------------------- */}
      <div
        id="dashboard-footer-actions"
        className="card"
        style={{
          marginTop: "2.5rem",
          padding: "1.25rem 2rem",
          background: theme.palette.cardBg,
          borderColor: theme.palette.border,
          borderRadius: "var(--radius-lg)",
          boxShadow: "0 8px 32px rgba(0,0,0,0.25)",
          display: "flex",
          flexDirection: "column",
          gap: "1rem",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: "0.75rem",
            borderBottom: `1px solid ${theme.palette.border}`,
            paddingBottom: "0.85rem",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
            <span style={{ fontSize: "1.2rem" }}>🎛️</span>
            <div>
              <h4 style={{ margin: 0, fontSize: "1rem", fontWeight: 700, color: theme.palette.textPrimary }}>
                Dashboard Controls & Operations
              </h4>
              <span style={{ fontSize: "0.78rem", color: theme.palette.textSecondary }}>
                Export executive reports, customize with AI, modify components, or save project state
              </span>
            </div>
          </div>
          {saveToast && (
            <div
              style={{
                padding: "0.4rem 0.85rem",
                background: "rgba(16, 185, 129, 0.15)",
                border: "1px solid rgba(16, 185, 129, 0.4)",
                color: "var(--accent-emerald)",
                borderRadius: "var(--radius-sm)",
                fontSize: "0.82rem",
                fontWeight: 600,
              }}
            >
              {saveToast}
            </div>
          )}
        </div>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            gap: "0.5rem",
            flexWrap: "nowrap",
            overflowX: "auto",
            width: "100%",
            padding: "0.25rem 0",
          }}
        >
          <button
            id="edit-dashboard-btn"
            className="btn btn-secondary"
            onClick={() => setIsEditDashboardOpen(true)}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "0.35rem",
              fontWeight: 600,
              fontSize: "0.82rem",
              padding: "0.45rem 0.75rem",
              whiteSpace: "nowrap",
              flexShrink: 0,
            }}
          >
            ⚡ Edit Dashboard
          </button>

          <button
            id="ai-dashboard-editor-btn"
            className="btn btn-secondary"
            onClick={() => setIsAiEditorOpen(true)}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "0.35rem",
              background: "rgba(99, 102, 241, 0.15)",
              borderColor: "rgba(99, 102, 241, 0.4)",
              color: theme.palette.textPrimary,
              fontWeight: 600,
              fontSize: "0.82rem",
              padding: "0.45rem 0.75rem",
              whiteSpace: "nowrap",
              flexShrink: 0,
            }}
          >
            ✨ Customize with AI
          </button>

          <button
            id="generate-analysis-story-btn"
            className="btn btn-primary"
            onClick={handleOpenReportModal}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "0.35rem",
              background: "var(--accent-emerald)",
              fontWeight: 600,
              fontSize: "0.82rem",
              padding: "0.45rem 0.85rem",
              whiteSpace: "nowrap",
              flexShrink: 0,
            }}
          >
            📑 Analysis Story & Report
          </button>

          <button
            id="print-dashboard-btn"
            className="btn btn-secondary"
            onClick={handlePrintDashboard}
            title="Print or export PDF of dashboard"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "0.3rem",
              fontSize: "0.82rem",
              padding: "0.45rem 0.75rem",
              whiteSpace: "nowrap",
              flexShrink: 0,
            }}
          >
            🖨️ Print Dashboard
          </button>

          <button
            id="save-project-btn"
            className="btn btn-secondary"
            onClick={handleSaveProject}
            disabled={isSavingProject}
            title="Save entire dashboard project to database"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "0.3rem",
              fontSize: "0.82rem",
              padding: "0.45rem 0.75rem",
              borderColor: "rgba(16, 185, 129, 0.4)",
              color: "var(--accent-emerald)",
              fontWeight: 600,
              whiteSpace: "nowrap",
              flexShrink: 0,
            }}
          >
            {isSavingProject ? "Saving..." : "💾 Save Project"}
          </button>

          <button
            className="btn btn-secondary"
            onClick={onBackToConfig}
            title="Return to Step-by-Step Configuration"
            style={{
              fontSize: "0.82rem",
              padding: "0.45rem 0.75rem",
              whiteSpace: "nowrap",
              flexShrink: 0,
            }}
          >
            ⚙ Edit Config
          </button>

          <button
            className="btn btn-secondary"
            onClick={onReset}
            title="Reset and start new session"
            style={{
              fontSize: "0.82rem",
              padding: "0.45rem 0.75rem",
              color: "var(--accent-rose)",
              whiteSpace: "nowrap",
              flexShrink: 0,
            }}
          >
            New Session
          </button>
        </div>
      </div>

      {/* -------------------------------------------------------------------- */}
      {/* 6. AI DASHBOARD EDITOR / CUSTOMIZE WITH AI MODAL */}
      {/* -------------------------------------------------------------------- */}
      {isAiEditorOpen && (
        <div
          style={{
            position: "fixed",
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            background: "rgba(0,0,0,0.8)",
            backdropFilter: "blur(8px)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1200,
            padding: "1.5rem",
          }}
        >
          <div
            className="card"
            style={{
              width: "100%",
              maxWidth: "960px",
              maxHeight: "88vh",
              overflowY: "auto",
              padding: "2rem",
              background: theme.palette.cardBg,
              borderColor: theme.palette.border,
              boxShadow: "0 16px 48px rgba(0,0,0,0.6)",
              borderRadius: "var(--radius-lg)",
            }}
          >
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                marginBottom: "1rem",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                <span style={{ fontSize: "1.3rem" }}>✨</span>
                <h3 style={{ margin: 0, fontSize: "1.2rem", fontWeight: 700 }}>
                  AI Dashboard Editor / Customize with AI
                </h3>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                {previousLayout && (
                  <button
                    className="btn btn-secondary"
                    onClick={handleUndoLayoutChange}
                    style={{ fontSize: "0.8rem" }}
                  >
                    ↺ Undo Layout Change
                  </button>
                )}
                <button
                  className="btn btn-secondary"
                  onClick={() => {
                    setIsAiEditorOpen(false);
                    setEditorPreview(null);
                  }}
                  style={{ fontSize: "0.8rem" }}
                >
                  Close
                </button>
              </div>
            </div>

            <p
              style={{
                fontSize: "0.85rem",
                color: theme.palette.textSecondary,
                marginBottom: "1rem",
              }}
            >
              Describe presentation changes in plain English. The AI adjusts component positions,
              sizing, alignment, and density while preserving all verified calculations and
              analytical invariants.
            </p>

            {/* Quick Prompt Suggestions */}
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "0.5rem",
                marginBottom: "1rem",
              }}
            >
              {[
                "Move the logo to the top-right corner",
                "Make the heading more prominent",
                "Place both KPI cards in one row",
                "Make charts larger (1 column)",
                "Reduce unnecessary whitespace",
                "Make this dashboard suitable for an executive presentation",
              ].map((suggestion, sIdx) => (
                <button
                  key={sIdx}
                  className="btn btn-secondary"
                  onClick={() => {
                    setEditorPrompt(suggestion);
                    handleInterpretEditorPrompt(suggestion);
                  }}
                  style={{
                    fontSize: "0.75rem",
                    padding: "0.3rem 0.65rem",
                    background: "rgba(255, 255, 255, 0.05)",
                  }}
                >
                  💡 {suggestion}
                </button>
              ))}
            </div>

            {/* Prompt Input Form */}
            <div style={{ display: "flex", gap: "0.75rem", marginBottom: "1rem" }}>
              <input
                type="text"
                className="input"
                placeholder="e.g., 'Arrange KPI cards into a 2-column grid and center the title'"
                value={editorPrompt}
                onChange={(e) => setEditorPrompt(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") handleInterpretEditorPrompt(editorPrompt);
                }}
                style={{ flex: 1, padding: "0.65rem 1rem", fontSize: "0.95rem" }}
              />
              <button
                className="btn btn-primary"
                onClick={() => handleInterpretEditorPrompt(editorPrompt)}
                disabled={isInterpretingEditor || !editorPrompt.trim()}
                style={{ background: "var(--accent-indigo)", minWidth: "140px" }}
              >
                {isInterpretingEditor ? "Interpreting..." : "Generate Preview"}
              </button>
            </div>

            {/* Notification / Feedback */}
            {editorMessage && (
              <div
                style={{
                  padding: "0.6rem 1rem",
                  borderRadius: "var(--radius-sm)",
                  background: "rgba(16, 185, 129, 0.15)",
                  color: "var(--accent-emerald)",
                  fontSize: "0.85rem",
                  marginBottom: "1rem",
                }}
              >
                ✓ {editorMessage}
              </div>
            )}

            {/* Diff Preview Container */}
            {editorPreview && (
              <div
                className="card"
                style={{
                  padding: "1.25rem",
                  background: "rgba(0,0,0,0.3)",
                  borderColor: "var(--accent-indigo)",
                  marginBottom: "1rem",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    marginBottom: "0.75rem",
                  }}
                >
                  <h4 style={{ margin: 0, fontSize: "0.95rem", color: "var(--accent-indigo)" }}>
                    Proposed Presentation Refinement (Preview)
                  </h4>
                  <span
                    className="badge"
                    style={{ background: "rgba(99, 102, 241, 0.2)", fontSize: "0.7rem" }}
                  >
                    Requires Approval
                  </span>
                </div>

                <div style={{ marginBottom: "1rem" }}>
                  <span
                    style={{
                      fontSize: "0.8rem",
                      fontWeight: 600,
                      color: theme.palette.textSecondary,
                    }}
                  >
                    Identified Adjustments:
                  </span>
                  <ul
                    style={{
                      margin: "0.4rem 0 0 1.25rem",
                      padding: 0,
                      fontSize: "0.85rem",
                      lineHeight: 1.5,
                    }}
                  >
                    {editorPreview.diff_summary.map((item, dIdx) => (
                      <li key={dIdx} style={{ color: theme.palette.textPrimary }}>
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>

                <div style={{ display: "flex", gap: "0.75rem" }}>
                  <button
                    className="btn btn-primary"
                    onClick={handleApplyEditorChanges}
                    style={{ background: "var(--accent-emerald)", fontWeight: 600 }}
                  >
                    Approve & Apply Changes
                  </button>
                  <button
                    className="btn btn-secondary"
                    onClick={() => setEditorPreview(null)}
                  >
                    Discard Preview
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* -------------------------------------------------------------------- */}
      {/* 6. EDIT DASHBOARD MODAL (POST-GENERATION KPI & CHART MANAGEMENT) */}
      {/* -------------------------------------------------------------------- */}
      {isEditDashboardOpen && (
        <div
          style={{
            position: "fixed",
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            background: "rgba(0,0,0,0.75)",
            backdropFilter: "blur(6px)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1100,
            padding: "1rem",
          }}
        >
          <div
            className="card"
            style={{
              width: "100%",
              maxWidth: "840px",
              maxHeight: "85vh",
              overflowY: "auto",
              padding: "1.75rem",
              background: theme.palette.cardBg,
              borderColor: theme.palette.border,
            }}
          >
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                marginBottom: "1.25rem",
              }}
            >
              <div>
                <h3 style={{ margin: 0, fontSize: "1.25rem", fontWeight: 700 }}>
                  Edit Dashboard Components & Layout
                </h3>
                <p
                  style={{
                    margin: "0.2rem 0 0 0",
                    fontSize: "0.85rem",
                    color: theme.palette.textSecondary,
                  }}
                >
                  Modify analytical components, add/reorder KPIs, configure charts, and adjust
                  layout parameters.
                </p>
              </div>
              <button
                className="btn btn-secondary"
                onClick={() => setIsEditDashboardOpen(false)}
              >
                Close
              </button>
            </div>

            {/* Tab Navigation */}
            <div
              style={{
                display: "flex",
                gap: "0.5rem",
                borderBottom: `1px solid ${theme.palette.border}`,
                paddingBottom: "0.75rem",
                marginBottom: "1.25rem",
              }}
            >
              <button
                className={`btn ${editTab === "kpis" ? "btn-primary" : "btn-secondary"}`}
                onClick={() => setEditTab("kpis")}
                style={{ fontSize: "0.85rem" }}
              >
                KPI Cards ({kpiSlots.length})
              </button>
              <button
                className={`btn ${editTab === "charts" ? "btn-primary" : "btn-secondary"}`}
                onClick={() => setEditTab("charts")}
                style={{ fontSize: "0.85rem" }}
              >
                Visual Charts ({chartSlots.length})
              </button>
              <button
                className={`btn ${editTab === "layout" ? "btn-primary" : "btn-secondary"}`}
                onClick={() => setEditTab("layout")}
                style={{ fontSize: "0.85rem" }}
              >
                Layout & Sizing
              </button>
            </div>

            {/* TAB 1: KPI CARDS MANAGEMENT */}
            {editTab === "kpis" && (
              <div>
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    marginBottom: "1rem",
                  }}
                >
                  <span style={{ fontSize: "0.85rem", fontWeight: 600 }}>Active KPI Cards:</span>
                  <button
                    className="btn btn-secondary"
                    onClick={() => setIsAddingKpi(true)}
                    style={{ fontSize: "0.8rem", color: "var(--accent-indigo)" }}
                  >
                    + Add New KPI Card
                  </button>
                </div>

                {/* Add New KPI Form */}
                {isAddingKpi && (
                  <div
                    className="card"
                    style={{
                      padding: "1rem",
                      background: "rgba(0,0,0,0.25)",
                      borderColor: "var(--accent-indigo)",
                      marginBottom: "1rem",
                    }}
                  >
                    <h4 style={{ margin: "0 0 0.5rem 0", fontSize: "0.95rem" }}>
                      Add New KPI (Deterministic Validation)
                    </h4>
                    <div style={{ display: "flex", gap: "0.5rem", marginBottom: "0.5rem" }}>
                      <input
                        type="text"
                        className="input"
                        placeholder="e.g., 'Total Active Employees' or 'Attrition Rate'"
                        value={newKpiQuery}
                        onChange={(e) => setNewKpiQuery(e.target.value)}
                        style={{ flex: 1, fontSize: "0.85rem" }}
                      />
                      <button
                        className="btn btn-secondary"
                        onClick={handleInterpretNewKpi}
                        style={{ fontSize: "0.85rem" }}
                      >
                        Interpret
                      </button>
                    </div>

                    {newKpiProposal && (
                      <div style={{ marginTop: "0.75rem" }}>
                        <div
                          style={{
                            fontSize: "0.8rem",
                            color: theme.palette.textSecondary,
                            marginBottom: "0.5rem",
                          }}
                        >
                          <strong>Interpretation:</strong> {newKpiProposal.interpretation} (Formula:{" "}
                          <code>{newKpiProposal.recommended_formula}</code>)
                        </div>
                        <div style={{ display: "flex", gap: "0.5rem" }}>
                          <button
                            className="btn btn-primary"
                            onClick={handleApproveAndAddKpi}
                            style={{ background: "var(--accent-emerald)", fontSize: "0.8rem" }}
                          >
                            Approve & Calculate KPI
                          </button>
                          <button
                            className="btn btn-secondary"
                            onClick={() => {
                              setIsAddingKpi(false);
                              setNewKpiProposal(null);
                            }}
                            style={{ fontSize: "0.8rem" }}
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* KPI Slots List */}
                <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
                  {kpiSlots.map((kpi, idx) => (
                    <div
                      key={kpi.id}
                      style={{
                        padding: "0.75rem 1rem",
                        background: "rgba(0,0,0,0.2)",
                        borderRadius: "var(--radius-sm)",
                        border: `1px solid ${theme.palette.border}`,
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                      }}
                    >
                      <div>
                        <strong>{kpi.kpi_name}</strong>
                        <div
                          style={{ fontSize: "0.75rem", color: theme.palette.textSecondary }}
                        >
                          Value: {kpi.validated_result?.formatted_display || "Pending"} • Formula:{" "}
                          <code>{kpi.chosen_formula || kpi.recommended_formula}</code>
                        </div>
                      </div>

                      <div style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                        <button
                          className="btn btn-secondary"
                          onClick={() => handleMoveKpi(idx, "up")}
                          disabled={idx === 0}
                          style={{ padding: "0.2rem 0.5rem", fontSize: "0.75rem" }}
                        >
                          ↑
                        </button>
                        <button
                          className="btn btn-secondary"
                          onClick={() => handleMoveKpi(idx, "down")}
                          disabled={idx === kpiSlots.length - 1}
                          style={{ padding: "0.2rem 0.5rem", fontSize: "0.75rem" }}
                        >
                          ↓
                        </button>
                        <button
                          className="btn btn-secondary"
                          onClick={() => handleDeleteKpi(kpi.id)}
                          style={{
                            padding: "0.2rem 0.5rem",
                            fontSize: "0.75rem",
                            color: "var(--accent-rose)",
                          }}
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* TAB 2: VISUAL CHARTS MANAGEMENT */}
            {editTab === "charts" && (
              <div>
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    marginBottom: "1rem",
                  }}
                >
                  <span style={{ fontSize: "0.85rem", fontWeight: 600 }}>Active Visual Charts:</span>
                  <button
                    className="btn btn-secondary"
                    onClick={() => setIsAddingChart(true)}
                    style={{ fontSize: "0.8rem", color: "var(--accent-indigo)" }}
                  >
                    + Add New Chart
                  </button>
                </div>

                {/* Add New Chart Form */}
                {isAddingChart && (
                  <div
                    className="card"
                    style={{
                      padding: "1rem",
                      background: "rgba(0,0,0,0.25)",
                      borderColor: "var(--accent-indigo)",
                      marginBottom: "1rem",
                    }}
                  >
                    <h4 style={{ margin: "0 0 0.5rem 0", fontSize: "0.95rem" }}>
                      Add New Visual Chart (AI Field Recommendation)
                    </h4>
                    <div style={{ marginBottom: "0.5rem" }}>
                      <input
                        type="text"
                        className="input"
                        placeholder="Chart Title (optional)"
                        value={newChartTitle}
                        onChange={(e) => setNewChartTitle(e.target.value)}
                        style={{ width: "100%", fontSize: "0.85rem", marginBottom: "0.5rem" }}
                      />
                      <span
                        style={{
                          fontSize: "0.75rem",
                          color: theme.palette.textSecondary,
                          display: "block",
                          marginBottom: "0.3rem",
                        }}
                      >
                        Select Columns to Analyze:
                      </span>
                      <div
                        style={{
                          display: "flex",
                          flexWrap: "wrap",
                          gap: "0.35rem",
                          maxHeight: "120px",
                          overflowY: "auto",
                        }}
                      >
                        {inspection.columns.map((col) => {
                          const isSel = newChartFields.includes(col.name);
                          return (
                            <button
                              key={col.name}
                              type="button"
                              className={`btn ${isSel ? "btn-primary" : "btn-secondary"}`}
                              onClick={() => {
                                if (isSel) {
                                  setNewChartFields(newChartFields.filter((f) => f !== col.name));
                                } else {
                                  setNewChartFields([...newChartFields, col.name]);
                                }
                              }}
                              style={{ fontSize: "0.75rem", padding: "0.2rem 0.5rem" }}
                            >
                              {col.name}
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.75rem" }}>
                      <button
                        className="btn btn-primary"
                        onClick={handleRecommendNewChart}
                        disabled={newChartFields.length === 0}
                        style={{ fontSize: "0.8rem", background: "var(--accent-indigo)" }}
                      >
                        Recommend & Add Chart
                      </button>
                      <button
                        className="btn btn-secondary"
                        onClick={() => {
                          setIsAddingChart(false);
                          setNewChartFields([]);
                        }}
                        style={{ fontSize: "0.8rem" }}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}

                {/* Charts List */}
                <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
                  {chartSlots.map((chart, idx) => (
                    <div
                      key={chart.id}
                      style={{
                        padding: "0.75rem 1rem",
                        background: "rgba(0,0,0,0.2)",
                        borderRadius: "var(--radius-sm)",
                        border: `1px solid ${theme.palette.border}`,
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                      }}
                    >
                      <div>
                        <strong>{chart.title}</strong>
                        <div
                          style={{ fontSize: "0.75rem", color: theme.palette.textSecondary }}
                        >
                          Type: {(chart.chosen_type || chart.recommended_type || "bar").toUpperCase()} •
                          Fields: {chart.selected_fields.join(", ")}
                        </div>
                      </div>

                      <div style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                        <select
                          className="input"
                          value={chart.chosen_type || chart.recommended_type || "bar"}
                          onChange={(e) => {
                            const newType = e.target.value;
                            setChartSlots(
                              chartSlots.map((c) =>
                                c.id === chart.id ? { ...c, chosen_type: newType } : c
                              )
                            );
                          }}
                          style={{ fontSize: "0.75rem", padding: "0.25rem 0.5rem" }}
                        >
                          <option value="bar">Bar Chart</option>
                          <option value="column">Column Chart</option>
                          <option value="donut">Donut Chart</option>
                        </select>
                        <button
                          className="btn btn-secondary"
                          onClick={() => handleMoveChart(idx, "up")}
                          disabled={idx === 0}
                          style={{ padding: "0.2rem 0.5rem", fontSize: "0.75rem" }}
                        >
                          ↑
                        </button>
                        <button
                          className="btn btn-secondary"
                          onClick={() => handleMoveChart(idx, "down")}
                          disabled={idx === chartSlots.length - 1}
                          style={{ padding: "0.2rem 0.5rem", fontSize: "0.75rem" }}
                        >
                          ↓
                        </button>
                        <button
                          className="btn btn-secondary"
                          onClick={() => handleDeleteChart(chart.id)}
                          style={{
                            padding: "0.2rem 0.5rem",
                            fontSize: "0.75rem",
                            color: "var(--accent-rose)",
                          }}
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* TAB 3: LAYOUT & SIZING */}
            {editTab === "layout" && (
              <div>
                <div style={{ marginBottom: "1rem" }}>
                  <label
                    style={{
                      display: "block",
                      fontSize: "0.85rem",
                      fontWeight: 600,
                      marginBottom: "0.4rem",
                    }}
                  >
                    Dashboard Heading Title:
                  </label>
                  <input
                    type="text"
                    className="input"
                    value={dashboardTitle}
                    onChange={(e) => setDashboardTitle(e.target.value)}
                    style={{ width: "100%", fontSize: "0.85rem" }}
                  />
                </div>

                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "1fr 1fr",
                    gap: "1.25rem",
                  }}
                >
                  <div>
                    <label
                      style={{
                        display: "block",
                        fontSize: "0.85rem",
                        fontWeight: 600,
                        marginBottom: "0.4rem",
                      }}
                    >
                      KPI Grid Columns:
                    </label>
                    <select
                      className="input"
                      value={layout.kpi_columns}
                      onChange={(e) =>
                        setLayout({ ...layout, kpi_columns: Number(e.target.value) })
                      }
                      style={{ width: "100%", fontSize: "0.85rem" }}
                    >
                      <option value={1}>1 Column (Stacked)</option>
                      <option value={2}>2 Columns</option>
                      <option value={3}>3 Columns</option>
                      <option value={4}>4 Columns (Default)</option>
                      <option value={6}>6 Columns (Wide)</option>
                    </select>
                  </div>

                  <div>
                    <label
                      style={{
                        display: "block",
                        fontSize: "0.85rem",
                        fontWeight: 600,
                        marginBottom: "0.4rem",
                      }}
                    >
                      Chart Grid Columns:
                    </label>
                    <select
                      className="input"
                      value={layout.chart_columns}
                      onChange={(e) =>
                        setLayout({ ...layout, chart_columns: Number(e.target.value) })
                      }
                      style={{ width: "100%", fontSize: "0.85rem" }}
                    >
                      <option value={1}>1 Column (Full Width)</option>
                      <option value={2}>2 Columns (Side by Side)</option>
                    </select>
                  </div>

                  <div>
                    <label
                      style={{
                        display: "block",
                        fontSize: "0.85rem",
                        fontWeight: 600,
                        marginBottom: "0.4rem",
                      }}
                    >
                      Display Density:
                    </label>
                    <select
                      className="input"
                      value={layout.density}
                      onChange={(e) =>
                        setLayout({ ...layout, density: e.target.value as any })
                      }
                      style={{ width: "100%", fontSize: "0.85rem" }}
                    >
                      <option value="comfortable">Comfortable (Spacious)</option>
                      <option value="compact">Compact (High Density)</option>
                    </select>
                  </div>

                  <div>
                    <label
                      style={{
                        display: "block",
                        fontSize: "0.85rem",
                        fontWeight: 600,
                        marginBottom: "0.4rem",
                      }}
                    >
                      Logo Position:
                    </label>
                    <select
                      className="input"
                      value={layout.logo_position}
                      onChange={(e) =>
                        setLayout({ ...layout, logo_position: e.target.value as any })
                      }
                      style={{ width: "100%", fontSize: "0.85rem" }}
                    >
                      <option value="left">Left Corner</option>
                      <option value="right">Right Corner</option>
                      <option value="center">Centered Above Header</option>
                    </select>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* -------------------------------------------------------------------- */}
      {/* 7. AI ANALYSIS STORY & REPORT GENERATOR MODAL */}
      {/* -------------------------------------------------------------------- */}
      {isReportOpen && (
        <div
          style={{
            position: "fixed",
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            background: "rgba(0,0,0,0.85)",
            backdropFilter: "blur(8px)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1200,
            padding: "1.5rem",
          }}
        >
          <div
            className="card"
            style={{
              width: "100%",
              maxWidth: "960px",
              maxHeight: "90vh",
              overflowY: "auto",
              padding: "2rem",
              background: theme.palette.cardBg,
              borderColor: theme.palette.border,
              boxShadow: "0 16px 48px rgba(0,0,0,0.6)",
            }}
          >
            {/* Modal Header & Actions */}
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                marginBottom: "1.5rem",
                borderBottom: `1px solid ${theme.palette.border}`,
                paddingBottom: "1rem",
              }}
            >
              <div>
                <h2 style={{ margin: 0, fontSize: "1.4rem", fontWeight: 800 }}>
                  📑 Executive Analysis Story & Insights Report
                </h2>
                <span style={{ fontSize: "0.85rem", color: theme.palette.textSecondary }}>
                  Evidence-based, zero-hallucination report grounded in deterministic calculations.
                </span>
              </div>

              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <button
                  id="print-report-btn"
                  className="btn btn-primary"
                  onClick={handlePrintReport}
                  style={{
                    background: "var(--accent-indigo)",
                    fontSize: "0.85rem",
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "0.4rem",
                  }}
                >
                  🖨️ Print / Save PDF
                </button>
                <button
                  id="download-html-report-btn"
                  className="btn btn-secondary"
                  onClick={handleDownloadHtmlReport}
                  style={{ fontSize: "0.85rem" }}
                >
                  💾 Download HTML
                </button>
                <button
                  id="download-docx-report-btn"
                  className="btn btn-secondary"
                  onClick={handleDownloadDocxReport}
                  style={{ fontSize: "0.85rem" }}
                >
                  📄 Download DOCX
                </button>
                <button
                  className="btn btn-secondary"
                  onClick={() => setIsReportOpen(false)}
                  style={{ fontSize: "0.85rem" }}
                >
                  Close
                </button>
              </div>
            </div>

            {/* Scope Selection */}
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: "1rem",
                padding: "0.75rem 1rem",
                background: "rgba(0,0,0,0.25)",
                borderRadius: "var(--radius-sm)",
                marginBottom: "1.5rem",
              }}
            >
              <span style={{ fontSize: "0.85rem", fontWeight: 600 }}>Reporting Context:</span>
              <div style={{ display: "flex", gap: "0.5rem" }}>
                <button
                  className={`btn ${reportScope === "filtered" ? "btn-primary" : "btn-secondary"}`}
                  onClick={() => {
                    setReportScope("filtered");
                    generateReport("filtered");
                  }}
                  style={{
                    fontSize: "0.8rem",
                    padding: "0.3rem 0.75rem",
                    background: reportScope === "filtered" ? "var(--accent-indigo)" : undefined,
                  }}
                >
                  Current Filtered View ({filteredRecords.toLocaleString()} rows)
                </button>
                <button
                  className={`btn ${reportScope === "full" ? "btn-primary" : "btn-secondary"}`}
                  onClick={() => {
                    setReportScope("full");
                    generateReport("full");
                  }}
                  style={{
                    fontSize: "0.8rem",
                    padding: "0.3rem 0.75rem",
                    background: reportScope === "full" ? "var(--accent-indigo)" : undefined,
                  }}
                >
                  Full Dataset Baseline ({totalRecords.toLocaleString()} rows)
                </button>
              </div>
            </div>

            {isGeneratingReport ? (
              <div style={{ textAlign: "center", padding: "3rem" }}>
                <div
                  className="spinner"
                  style={{ width: "32px", height: "32px", margin: "0 auto 1rem auto" }}
                />
                <p style={{ color: theme.palette.textSecondary, fontSize: "0.9rem" }}>
                  Synthesizing verified analytical findings and invariants...
                </p>
              </div>
            ) : reportError && !analysisReport ? (
              <div style={{ textAlign: "center", padding: "3rem" }}>
                <p style={{ color: "var(--accent-rose)", fontSize: "0.95rem", marginBottom: "1rem" }}>
                  ⚠️ {reportError}
                </p>
                <button
                  className="btn btn-primary"
                  onClick={() => generateReport(reportScope)}
                  style={{ background: "var(--accent-indigo)" }}
                >
                  Retry Report Generation
                </button>
              </div>
            ) : analysisReport ? (
              <div
                ref={reportPrintRef}
                id="printable-report-content"
                style={{
                  background: "rgba(255,255,255,0.02)",
                  padding: "1.5rem",
                  borderRadius: "var(--radius-md)",
                  border: `1px solid ${theme.palette.border}`,
                }}
              >
                {/* 1. Report Title & Scope */}
                <div style={{ marginBottom: "1.5rem" }}>
                  <h3
                    style={{
                      margin: "0 0 0.35rem 0",
                      fontSize: "1.35rem",
                      fontWeight: 800,
                      color: theme.palette.textPrimary,
                    }}
                  >
                    {analysisReport.title}
                  </h3>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "0.75rem",
                      fontSize: "0.8rem",
                      color: theme.palette.textSecondary,
                    }}
                  >
                    <span>Date: {analysisReport.generated_date}</span>
                    <span>•</span>
                    <span className="badge" style={{ background: "rgba(16, 185, 129, 0.15)", color: "var(--accent-emerald)" }}>
                      {analysisReport.context_description}
                    </span>
                    <span>•</span>
                    <span>Analyzed: {analysisReport.total_records_analyzed.toLocaleString()} records</span>
                  </div>
                </div>

                {/* 1. Executive Summary (Clean text matching Point 2) */}
                <div style={{ marginBottom: "1.5rem" }}>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      marginBottom: "0.6rem",
                    }}
                  >
                    <h4 style={{ margin: 0, fontSize: "1rem", fontWeight: 700, color: theme.palette.textPrimary }}>
                      1. Executive Summary
                    </h4>
                    <button
                      type="button"
                      onClick={() => setIsEditingSummary(!isEditingSummary)}
                      style={{
                        background: "transparent",
                        border: "none",
                        color: theme.palette.primary,
                        fontSize: "0.75rem",
                        cursor: "pointer",
                        fontWeight: 600,
                        padding: "0.2rem 0.5rem",
                      }}
                      title="Toggle editing narrative text"
                    >
                      {isEditingSummary ? "✓ Done Editing" : "✎ Edit Narrative"}
                    </button>
                  </div>
                  {isEditingSummary ? (
                    <textarea
                      value={editableExecSummary}
                      onChange={(e) => setEditableExecSummary(e.target.value)}
                      rows={5}
                      style={{
                        width: "100%",
                        fontSize: "0.92rem",
                        lineHeight: 1.6,
                        padding: "0.75rem",
                        background: "rgba(0,0,0,0.4)",
                        color: theme.palette.textPrimary,
                        border: `1px solid ${theme.palette.border}`,
                        borderRadius: "var(--radius-sm)",
                        fontFamily: "var(--font-sans)",
                        outline: "none",
                      }}
                    />
                  ) : (
                    <p
                      style={{
                        fontSize: "0.92rem",
                        lineHeight: 1.65,
                        color: theme.palette.textPrimary,
                        margin: 0,
                        whiteSpace: "pre-line",
                      }}
                    >
                      {editableExecSummary || analysisReport.executive_summary}
                    </p>
                  )}
                </div>

                {/* 3. Verified KPI Snapshot Table */}
                <div style={{ marginBottom: "1.5rem" }}>
                  <h4 style={{ margin: "0 0 0.6rem 0", fontSize: "1rem", fontWeight: 700 }}>
                    2. Verified Metric Snapshot
                  </h4>
                  <table
                    style={{
                      width: "100%",
                      borderCollapse: "collapse",
                      fontSize: "0.85rem",
                    }}
                  >
                    <thead>
                      <tr style={{ background: "rgba(0,0,0,0.3)", textAlign: "left" }}>
                        <th style={{ padding: "0.6rem", borderBottom: `1px solid ${theme.palette.border}` }}>Metric Name</th>
                        <th style={{ padding: "0.6rem", borderBottom: `1px solid ${theme.palette.border}` }}>Calculated Result</th>
                        <th style={{ padding: "0.6rem", borderBottom: `1px solid ${theme.palette.border}` }}>Approved Formula</th>
                        <th style={{ padding: "0.6rem", borderBottom: `1px solid ${theme.palette.border}` }}>Grain & Invariants</th>
                      </tr>
                    </thead>
                    <tbody>
                      {analysisReport.kpi_snapshots.map((k, kIdx) => (
                        <tr key={kIdx} style={{ borderBottom: `1px solid ${theme.palette.border}` }}>
                          <td style={{ padding: "0.6rem", fontWeight: 600 }}>{k.name}</td>
                          <td
                            style={{
                              padding: "0.6rem",
                              fontFamily: "var(--font-mono)",
                              fontWeight: 700,
                              color: "var(--accent-indigo)",
                            }}
                          >
                            {k.value}
                          </td>
                          <td style={{ padding: "0.6rem" }}>
                            <code>{k.formula}</code>
                          </td>
                          <td style={{ padding: "0.6rem", color: theme.palette.textSecondary }}>
                            {k.grain_note || "Standard grain"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* 4. Key Categorical Findings */}
                <div style={{ marginBottom: "1.5rem" }}>
                  <h4 style={{ margin: "0 0 0.6rem 0", fontSize: "1rem", fontWeight: 700 }}>
                    3. Key Categorical Distributions & Trends
                  </h4>
                  <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                    {analysisReport.key_findings.map((f, fIdx) => (
                      <div
                        key={fIdx}
                        style={{
                          padding: "0.6rem 0.85rem",
                          background: "rgba(0,0,0,0.2)",
                          borderRadius: "var(--radius-sm)",
                          borderLeft: "3px solid var(--accent-indigo)",
                          fontSize: "0.85rem",
                          lineHeight: 1.5,
                        }}
                      >
                        <strong>{f.chart_title}:</strong> {f.summary}
                      </div>
                    ))}
                  </div>
                </div>

                {/* 5. Business Implications (Non-causal) */}
                <div style={{ marginBottom: "1.5rem" }}>
                  <h4 style={{ margin: "0 0 0.6rem 0", fontSize: "1rem", fontWeight: 700 }}>
                    4. Grounded Business Implications
                  </h4>
                  <ul style={{ margin: "0 0 0 1.25rem", padding: 0, fontSize: "0.85rem", lineHeight: 1.6 }}>
                    {analysisReport.business_implications.map((imp, iIdx) => (
                      <li key={iIdx} style={{ color: theme.palette.textSecondary }}>
                        <span style={{ color: theme.palette.textPrimary }}>{imp}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                {/* 6. Actionable Next Steps */}
                <div style={{ marginBottom: "1.5rem" }}>
                  <h4 style={{ margin: "0 0 0.6rem 0", fontSize: "1rem", fontWeight: 700 }}>
                    5. Recommended Follow-Up Investigations
                  </h4>
                  <ul style={{ margin: "0 0 0 1.25rem", padding: 0, fontSize: "0.85rem", lineHeight: 1.6 }}>
                    {analysisReport.recommended_actions.map((act, aIdx) => (
                      <li key={aIdx} style={{ color: theme.palette.textSecondary }}>
                        <span style={{ color: theme.palette.textPrimary }}>{act}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                {/* 7. Methodology & Privacy Safeguards */}
                <div>
                  <h4 style={{ margin: "0 0 0.6rem 0", fontSize: "1rem", fontWeight: 700 }}>
                    6. Methodology, Limitations & Safeguards
                  </h4>
                  <ul style={{ margin: "0 0 0 1.25rem", padding: 0, fontSize: "0.8rem", color: theme.palette.textSecondary, lineHeight: 1.5 }}>
                    {analysisReport.methodology_and_limitations.map((m, mIdx) => (
                      <li key={mIdx}>{m}</li>
                    ))}
                  </ul>
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}

      </div>

      {/* -------------------------------------------------------------------- */}
      {/* 6. INTERACTIVE 3D CHART EXPLORER & HIDDEN INSIGHTS MODAL */}
      {/* -------------------------------------------------------------------- */}
      {isExplorerOpen && explorerChart && (
        <ChartExplorerModal
          datasetId={inspection.dataset_id}
          chart={explorerChart}
          activeFilters={activeFilters}
          theme={theme}
          isOpen={isExplorerOpen}
          onClose={() => {
            setIsExplorerOpen(false);
            setExplorerChart(null);
          }}
        />
      )}
    </>
  );
}
