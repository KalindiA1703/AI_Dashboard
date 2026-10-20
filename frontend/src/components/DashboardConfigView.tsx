import React, { useState, useEffect, useRef } from "react";
import type {
  InspectionResponse,
  DashboardTheme,
  DashboardLogo,
  DashboardConfigState,
  KpiSlotConfig,
  ChartSlotConfig,
  SlicerCandidate,
  SlicerConfig,
  ValidationReport,
  MetadataProfileResponse,
  ChartFormatOptions,
} from "../types";
import { ChartPreviewRenderer } from "./ChartPreviewRenderer";
import { API_BASE_URL } from "../config/api";

interface DashboardConfigViewProps {
  inspection: InspectionResponse;
  theme: DashboardTheme;
  onBackToTheme: () => void;
  onReset: () => void;
  onLaunchDashboard?: (config: DashboardConfigState) => void;
  initialStep?: ConfigStep;
  onStepChange?: (step: ConfigStep) => void;
  onSaveDraftAndExit?: () => void;
}

export type ConfigStep = "identity" | "kpis" | "charts" | "slicers" | "review";

export function DashboardConfigView({
  inspection,
  theme,
  onBackToTheme,
  onReset,
  onLaunchDashboard,
  initialStep,
  onStepChange,
  onSaveDraftAndExit,
}: DashboardConfigViewProps) {
  const [activeStep, setActiveStepState] = useState<ConfigStep>(initialStep || "identity");

  const setActiveStep = (step: ConfigStep) => {
    setActiveStepState(step);
    onStepChange?.(step);
  };

  // Metadata Profile
  const [metadataProfile, setMetadataProfile] = useState<MetadataProfileResponse | null>(null);

  // 1. Dashboard Identity State
  const [dashboardTitle, setDashboardTitle] = useState<string>("Enterprise Executive Overview");
  const [confirmedTitle, setConfirmedTitle] = useState<string>("Enterprise Executive Overview");
  const [titleSuggestions, setTitleSuggestions] = useState<string[]>([]);
  const [logoChoice, setLogoChoice] = useState<"no" | "yes">("no");
  const [logo, setLogo] = useState<DashboardLogo | null>(null);
  const [uploadingLogo, setUploadingLogo] = useState<boolean>(false);
  const logoFileInputRef = useRef<HTMLInputElement>(null);

  // 2. Section A: KPI Slots - starts with 1 blank card per user requirement
  const [kpiSlots, setKpiSlots] = useState<KpiSlotConfig[]>([
    {
      id: "kpi-1",
      kpi_name: "",
      query: "",
      status: "draft",
      chosen_formula: "distinct_count",
      formula_structure: "simple_aggregation",
      operand_1: {
        source_table: "active_dataset",
        column: inspection.columns[0]?.name || "",
        operation: "distinct_count",
        filters: [],
      },
      operand_2: null,
      multiplier: 100.0,
      field_mappings: { entity_column: inspection.columns[0]?.name || "" },
      filters: [],
      units: "count",
      precision: 0,
      approved: false,
    },
  ]);
  const [interpretingKpiId, setInterpretingKpiId] = useState<string | null>(null);
  const [calculatingKpiId, setCalculatingKpiId] = useState<string | null>(null);
  const [previewingKpiId, setPreviewingKpiId] = useState<string | null>(null);
  const [columnValuesCache, setColumnValuesCache] = useState<Record<string, string[]>>({});
  const liveAssistDebounceRef = useRef<Record<string, any>>({});

  // 3. Section B: Chart Slots
  const [chartSlots, setChartSlots] = useState<ChartSlotConfig[]>([
    {
      id: "chart-1",
      title: "Revenue by Department",
      selected_fields: [],
      status: "draft",
    },
    {
      id: "chart-2",
      title: "Attrition Analysis by Department",
      selected_fields: [],
      status: "draft",
    },
  ]);
  const [recommendingChartId, setRecommendingChartId] = useState<string | null>(null);

  // 4. Section C: Slicers
  const [candidateSlicers, setCandidateSlicers] = useState<SlicerCandidate[]>([]);
  const [selectedSlicers, setSelectedSlicers] = useState<SlicerConfig[]>([]);
  const [customSlicerCol, setCustomSlicerCol] = useState<string>("");
  const [customSlicerControl, setCustomSlicerControl] = useState<"chips" | "list" | "multi_select" | "date_range" | "dropdown">("chips");

  // 5. Section D: Review & Validation
  const [validationReport, setValidationReport] = useState<ValidationReport | null>(null);
  const [savingConfig, setSavingConfig] = useState<boolean>(false);
  const [saveSuccessMessage, setSaveSuccessMessage] = useState<string | null>(null);
  const [isConfigConfirmed, setIsConfigConfirmed] = useState<boolean>(false);

  // --------------------------------------------------------------------------
  // INITIAL DATA FETCHING
  // --------------------------------------------------------------------------
  useEffect(() => {
    let isMounted = true;

    async function loadData() {
      try {
        // Fetch metadata profile
        const metaRes = await fetch(
          `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/metadata-profile`
        );
        if (metaRes.ok) {
          const metaData: MetadataProfileResponse = await metaRes.json();
          if (isMounted) setMetadataProfile(metaData);
        }

        // Fetch dashboard title suggestions
        const titleRes = await fetch(
          `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/titles/suggestions`
        );
        if (titleRes.ok) {
          const tData = await titleRes.json();
          if (isMounted && tData.suggestions?.length > 0) {
            setTitleSuggestions(tData.suggestions);
            setDashboardTitle(tData.suggestions[0]);
            setConfirmedTitle(tData.suggestions[0]);
          }
        }

        // Fetch slicer candidates
        const slicerRes = await fetch(
          `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/slicers/candidates`
        );
        if (slicerRes.ok) {
          const sData = await slicerRes.json();
          if (isMounted) {
            setCandidateSlicers(sData.candidates || []);
            const initialSlicers: SlicerConfig[] = (sData.candidates || [])
              .slice(0, 2)
              .map((c: SlicerCandidate) => ({
                column: c.column,
                field_type: c.field_type,
                control_type: c.recommended_control,
                handle_nulls: "exclude",
                default_selection: "all",
              }));
            setSelectedSlicers(initialSlicers);
          }
        }

        // Fetch any existing saved config
        const cfgRes = await fetch(
          `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/config`
        );
        if (cfgRes.ok) {
          const cfgData = await cfgRes.json();
          if (isMounted && cfgData.status === "loaded" && cfgData.config) {
            if (cfgData.config.dashboard_title) {
              setDashboardTitle(cfgData.config.dashboard_title);
              setConfirmedTitle(cfgData.config.dashboard_title);
            }
            if (cfgData.config.logo) {
              setLogo(cfgData.config.logo);
              setLogoChoice(cfgData.config.logo.has_logo ? "yes" : "no");
            }
            if (cfgData.config.kpi_slots?.length > 0) {
              setKpiSlots(cfgData.config.kpi_slots);
            }
            if (cfgData.config.chart_slots?.length > 0) {
              setChartSlots(cfgData.config.chart_slots);
            }
            if (cfgData.config.selected_slicers?.length > 0) {
              setSelectedSlicers(cfgData.config.selected_slicers);
            }
            if (cfgData.validation) {
              setValidationReport(cfgData.validation);
            }
          }
        }
      } catch (err) {
        console.error("Error initializing dashboard configuration:", err);
      }
    }

    loadData();
    return () => {
      isMounted = false;
    };
  }, [inspection.dataset_id]);

  const availableColumns =
    metadataProfile?.observed_facts?.columns?.map((c) => c.name) ||
    inspection.columns.map((c) => c.name);

  const numericColumns =
    metadataProfile?.observed_facts?.columns
      ?.filter((c) => c.is_numeric)
      ?.map((c) => c.name) ||
    inspection.columns
      .filter((c) => {
        const t = (c.type || "").toLowerCase();
        return t.includes("int") || t.includes("float") || t.includes("num") || t.includes("double");
      })
      .map((c) => c.name);

  // --------------------------------------------------------------------------
  // STEP 1: DASHBOARD IDENTITY & LOGO HANDLERS
  // --------------------------------------------------------------------------
  const handleSelectTitleSuggestion = (sug: string) => {
    setDashboardTitle(sug);
    setConfirmedTitle(sug);
  };

  const handleConfirmTitle = () => {
    if (!dashboardTitle.trim()) {
      alert("Please enter a valid dashboard title.");
      return;
    }
    setConfirmedTitle(dashboardTitle.trim());
  };

  const handleLogoFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    // Validate extension & size (5MB)
    const validExts = [".png", ".jpg", ".jpeg", ".svg", ".webp"];
    const ext = file.name.substring(file.name.lastIndexOf(".")).toLowerCase();
    if (!validExts.includes(ext)) {
      alert(`Invalid image format '${ext}'. Allowed: PNG, JPG, JPEG, SVG, WebP.`);
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      alert("Logo file size exceeds the 5MB limit.");
      return;
    }

    setUploadingLogo(true);
    try {
      const formData = new FormData();
      formData.append("file", file);

      const resp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/logo`,
        {
          method: "POST",
          body: formData,
        }
      );

      if (!resp.ok) {
        const errJson = await resp.json();
        throw new Error(errJson.detail || "Logo upload failed");
      }

      const res = await resp.json();

      // Read as Data URL for instant resilient preview
      const reader = new FileReader();
      reader.onload = (loadEvent) => {
        setLogo({
          has_logo: true,
          filename: file.name,
          logo_url: res.logo_url,
          data_url: loadEvent.target?.result as string,
        });
      };
      reader.readAsDataURL(file);
    } catch (err: any) {
      alert(`Logo upload error: ${err.message}`);
    } finally {
      setUploadingLogo(false);
    }
  };

  const handleRemoveLogo = async () => {
    try {
      await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/logo`,
        { method: "DELETE" }
      );
    } catch (err) {
      console.warn("Logo deletion call warning:", err);
    }
    setLogo(null);
    if (logoFileInputRef.current) logoFileInputRef.current.value = "";
  };

  // --------------------------------------------------------------------------
  // SECTION A: KPI CARD HANDLERS (AI-Assisted, User-Controlled)
  // --------------------------------------------------------------------------
  const fetchColumnValues = async (colName: string) => {
    if (!colName || columnValuesCache[colName]) return;
    try {
      const resp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/columns/${encodeURIComponent(colName)}/values`
      );
      if (resp.ok) {
        const data = await resp.json();
        setColumnValuesCache((prev) => ({
          ...prev,
          [colName]: data.unique_values || [],
        }));
      }
    } catch (e) {
      console.error("Failed to fetch column values:", e);
    }
  };

  const handleAddKpiSlot = () => {
    if (kpiSlots.length >= 8) return;
    const defaultCol = availableColumns[0] || "";
    const newSlot: KpiSlotConfig = {
      id: `kpi-${Date.now()}`,
      kpi_name: "",
      query: "",
      status: "draft",
      chosen_formula: "distinct_count",
      formula_structure: "simple_aggregation",
      operand_1: {
        source_table: "active_dataset",
        column: defaultCol,
        operation: "distinct_count",
        filters: [],
      },
      operand_2: null,
      multiplier: 100.0,
      field_mappings: { entity_column: defaultCol, measure_column: defaultCol },
      filters: [],
      units: "count",
      precision: 0,
      approved: false,
    };
    setKpiSlots([...kpiSlots, newSlot]);
  };

  const handleRemoveKpiSlot = (id: string) => {
    if (kpiSlots.length <= 1) return;
    setKpiSlots(kpiSlots.filter((k) => k.id !== id));
  };

  const handleMoveKpiSlot = (index: number, direction: "up" | "down") => {
    const targetIdx = direction === "up" ? index - 1 : index + 1;
    if (targetIdx < 0 || targetIdx >= kpiSlots.length) return;
    const copy = [...kpiSlots];
    const temp = copy[index];
    copy[index] = copy[targetIdx];
    copy[targetIdx] = temp;
    setKpiSlots(copy);
  };

  const handleKpiFieldChange = (id: string, updates: Partial<KpiSlotConfig>) => {
    setKpiSlots(
      kpiSlots.map((k) => {
        if (k.id !== id) return k;
        const isDefinitionChange =
          "query" in updates ||
          "kpi_name" in updates ||
          "chosen_formula" in updates ||
          "formula_structure" in updates ||
          "operand_1" in updates ||
          "operand_2" in updates ||
          "multiplier" in updates ||
          "field_mappings" in updates ||
          "filters" in updates ||
          "selected_denominator" in updates ||
          "units" in updates ||
          "precision" in updates;
        return {
          ...k,
          ...updates,
          ...(isDefinitionChange
            ? {
                approved: false,
                validated_result: null,
                preview_result: null,
                status: "draft" as const,
              }
            : {}),
        };
      })
    );
  };

  const triggerAiInterpretation = async (slotId: string, query: string) => {
    const q = query.trim();
    if (!q) return;
    setInterpretingKpiId(slotId);
    try {
      const resp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/kpis/interpret`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query: q }),
        }
      );
      if (!resp.ok) throw new Error("KPI interpretation failed");
      const proposal = await resp.json();

      // Prefetch column values for any filter columns
      if (proposal.operand_1?.filters) {
        proposal.operand_1.filters.forEach((f: any) => {
          if (f.column) fetchColumnValues(f.column);
        });
      }
      if (proposal.operand_2?.filters) {
        proposal.operand_2.filters.forEach((f: any) => {
          if (f.column) fetchColumnValues(f.column);
        });
      }
      if (proposal.filters?.[0]?.column) {
        fetchColumnValues(proposal.filters[0].column);
      }

      // Title suggestions
      let displaySuggestions: string[] = [];
      try {
        const titleResp = await fetch(
          `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/kpis/titles`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ kpi_query: q }),
          }
        );
        if (titleResp.ok) {
          const tJson = await titleResp.json();
          displaySuggestions = tJson.suggestions || [];
        }
      } catch {
        // fallback
      }

      setKpiSlots((prev) =>
        prev.map((k) => {
          if (k.id !== slotId) return k;
          return {
            ...k,
            query: q,
            status: "draft",
            approved: false,
            validated_result: null,
            preview_result: null,
            interpretation: proposal.interpretation,
            ai_discovery_summary: proposal.ai_discovery_summary || proposal.interpretation,
            grain_context: proposal.grain_context,
            clarification_questions: proposal.clarification_questions || [],
            candidate_approaches: proposal.candidate_approaches || [],
            plain_language_formula: proposal.plain_language_formula,
            formula_structure: proposal.formula_structure || "simple_aggregation",
            recommended_formula: proposal.recommended_formula,
            chosen_formula: proposal.operand_1?.operation || proposal.recommended_formula || "distinct_count",
            operand_1: proposal.operand_1 || {
              source_table: "active_dataset",
              column: proposal.field_mappings?.entity_column || availableColumns[0] || "",
              operation: proposal.recommended_formula || "distinct_count",
              filters: proposal.filters || [],
            },
            operand_2: proposal.operand_2 || null,
            multiplier: proposal.multiplier ?? 100.0,
            formula_options: proposal.formula_options || [proposal.recommended_formula],
            field_mappings: proposal.field_mappings || {},
            filters: proposal.filters || [],
            units: proposal.units || "count",
            precision: proposal.precision ?? 0,
            candidate_denominators: proposal.candidate_denominators || [],
            selected_denominator: proposal.candidate_denominators?.[0]?.id || "distinct_headcount",
            known_limitations: proposal.known_limitations || [],
            display_name_suggestions: displaySuggestions,
          };
        })
      );
    } catch (err: any) {
      console.error("AI interpretation failed:", err);
    } finally {
      setInterpretingKpiId(null);
    }
  };

  const handleTitleChangeWithLiveAiAssist = (slotId: string, newTitle: string) => {
    // 1. Immediately update local title state
    handleKpiFieldChange(slotId, { kpi_name: newTitle, query: newTitle });

    // 2. Clear prior debounce timeout
    if (liveAssistDebounceRef.current[slotId]) {
      clearTimeout(liveAssistDebounceRef.current[slotId]);
    }

    // 3. Debounce live consultative inspection (450ms)
    if (newTitle.trim().length >= 3) {
      liveAssistDebounceRef.current[slotId] = setTimeout(() => {
        triggerAiInterpretation(slotId, newTitle);
      }, 450);
    }
  };

  const handleApplyApproach = (slotId: string, approach: any) => {
    // Prefetch filter column values
    if (approach.operand_1?.filters) {
      approach.operand_1.filters.forEach((f: any) => {
        if (f.column) fetchColumnValues(f.column);
      });
    }
    if (approach.operand_2?.filters) {
      approach.operand_2.filters.forEach((f: any) => {
        if (f.column) fetchColumnValues(f.column);
      });
    }

    setKpiSlots((prev) =>
      prev.map((k) => {
        if (k.id !== slotId) return k;
        return {
          ...k,
          formula_structure: approach.formula_structure || "simple_aggregation",
          chosen_formula: approach.operand_1?.operation || k.chosen_formula,
          operand_1: approach.operand_1,
          operand_2: approach.operand_2 || null,
          multiplier: approach.multiplier ?? 100.0,
          units: approach.units || k.units,
          precision: approach.precision ?? k.precision,
          approved: false,
          validated_result: null,
          preview_result: null,
          status: "draft",
        };
      })
    );
  };

  const handleAddFilterCondition = (slotId: string, targetOperand: "operand_1" | "operand_2") => {
    const defaultCol = availableColumns[0] || "";
    fetchColumnValues(defaultCol);

    setKpiSlots((prev) =>
      prev.map((k) => {
        if (k.id !== slotId) return k;
        const currentOp = k[targetOperand] || {
          source_table: "active_dataset",
          column: defaultCol,
          operation: "distinct_count",
          filters: [],
        };
        const updatedFilters = [
          ...(currentOp.filters || []),
          { column: defaultCol, operator: "equals", value: "", logic: "AND" },
        ];
        return {
          ...k,
          approved: false,
          validated_result: null,
          preview_result: null,
          status: "draft",
          [targetOperand]: {
            ...currentOp,
            filters: updatedFilters,
          },
          ...(targetOperand === "operand_1" ? { filters: updatedFilters } : {}),
        };
      })
    );
  };

  const handleUpdateFilterCondition = (
    slotId: string,
    targetOperand: "operand_1" | "operand_2",
    filterIndex: number,
    field: string,
    val: any
  ) => {
    if (field === "column" && val) {
      fetchColumnValues(val);
    }

    setKpiSlots((prev) =>
      prev.map((k) => {
        if (k.id !== slotId) return k;
        const currentOp = k[targetOperand];
        if (!currentOp || !currentOp.filters) return k;
        const updatedFilters = currentOp.filters.map((f: any, idx: number) => {
          if (idx !== filterIndex) return f;
          return { ...f, [field]: val };
        });
        return {
          ...k,
          approved: false,
          validated_result: null,
          preview_result: null,
          status: "draft",
          [targetOperand]: {
            ...currentOp,
            filters: updatedFilters,
          },
          ...(targetOperand === "operand_1" ? { filters: updatedFilters } : {}),
        };
      })
    );
  };

  const handleRemoveFilterCondition = (
    slotId: string,
    targetOperand: "operand_1" | "operand_2",
    filterIndex: number
  ) => {
    setKpiSlots((prev) =>
      prev.map((k) => {
        if (k.id !== slotId) return k;
        const currentOp = k[targetOperand];
        if (!currentOp || !currentOp.filters) return k;
        const updatedFilters = currentOp.filters.filter((_: any, idx: number) => idx !== filterIndex);
        return {
          ...k,
          approved: false,
          validated_result: null,
          preview_result: null,
          status: "draft",
          [targetOperand]: {
            ...currentOp,
            filters: updatedFilters,
          },
          ...(targetOperand === "operand_1" ? { filters: updatedFilters } : {}),
        };
      })
    );
  };

  const buildFormulaSpec = (slot: KpiSlotConfig) => {
    const isRatio = slot.formula_structure === "ratio_percentage" || slot.chosen_formula === "ratio_percentage";
    const op1 = slot.operand_1 || {
      source_table: "active_dataset",
      column: slot.field_mappings?.entity_column || slot.field_mappings?.measure_column || availableColumns[0] || "",
      operation: slot.chosen_formula || "distinct_count",
      filters: slot.filters || [],
    };
    const op2 = isRatio
      ? slot.operand_2 || {
          source_table: "active_dataset",
          column: op1.column || availableColumns[0] || "",
          operation: "distinct_count",
          filters: [],
        }
      : null;

    return {
      formula_structure: isRatio ? "ratio_percentage" : "simple_aggregation",
      formula: slot.chosen_formula || op1.operation || "distinct_count",
      operand_1: op1,
      operand_2: op2,
      multiplier: slot.multiplier ?? 100.0,
      field_mappings: {
        ...slot.field_mappings,
        entity_column: op1.column,
        measure_column: op1.column,
        ...(slot.selected_denominator ? { denominator_type: slot.selected_denominator } : {}),
      },
      filters: op1.filters || [],
      units: slot.units || "count",
      precision: slot.precision ?? 0,
    };
  };

  const handlePreviewKpi = async (slot: KpiSlotConfig) => {
    setPreviewingKpiId(slot.id);
    try {
      const formulaSpec = buildFormulaSpec(slot);
      const resp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/kpis/calculate`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ formula_spec: formulaSpec, approved: false, preview: true }),
        }
      );
      if (!resp.ok) {
        const errJson = await resp.json();
        throw new Error(errJson.detail || "Calculation preview failed");
      }
      const res = await resp.json();
      setKpiSlots((prev) =>
        prev.map((k) =>
          k.id === slot.id
            ? {
                ...k,
                preview_result: res,
                plain_language_formula: res.plain_language_formula,
              }
            : k
        )
      );
    } catch (err: any) {
      alert(`Preview calculation error: ${err.message}`);
    } finally {
      setPreviewingKpiId(null);
    }
  };

  const handleApproveAndValidateKpi = async (slot: KpiSlotConfig) => {
    setCalculatingKpiId(slot.id);
    try {
      const formulaSpec = buildFormulaSpec(slot);
      const resp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/kpis/calculate`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ formula_spec: formulaSpec, approved: true, preview: false }),
        }
      );
      if (!resp.ok) {
        const errJson = await resp.json();
        throw new Error(errJson.detail || "Validation calculation failed");
      }
      const res = await resp.json();
      setKpiSlots((prev) =>
        prev.map((k) =>
          k.id === slot.id
            ? {
                ...k,
                approved: true,
                status: "validated",
                validated_result: res,
                plain_language_formula: res.plain_language_formula,
                preview_result: null,
              }
            : k
        )
      );
    } catch (err: any) {
      alert(`Calculation error: ${err.message}`);
      setKpiSlots((prev) =>
        prev.map((k) => (k.id === slot.id ? { ...k, status: "blocked" } : k))
      );
    } finally {
      setCalculatingKpiId(null);
    }
  };

  const handleSuggestKpiTitles = async (slotId: string, query: string) => {
    if (!query.trim()) return;
    try {
      const resp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/kpis/titles`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ kpi_query: query.trim() }),
        }
      );
      if (resp.ok) {
        const data = await resp.json();
        if (data.suggestions && data.suggestions.length > 0) {
          setKpiSlots((prev) =>
            prev.map((k) =>
              k.id === slotId
                ? { ...k, display_name_suggestions: data.suggestions }
                : k
            )
          );
        }
      }
    } catch (e) {
      console.error("Failed to suggest KPI titles:", e);
    }
  };

  // --------------------------------------------------------------------------
  // SECTION B: CHART HANDLERS
  // --------------------------------------------------------------------------
  const handleAddChartSlot = () => {
    if (chartSlots.length >= 6) return;
    const newSlot: ChartSlotConfig = {
      id: `chart-${Date.now()}`,
      title: `Analysis Chart ${chartSlots.length + 1}`,
      selected_fields: [],
      status: "draft",
    };
    setChartSlots([...chartSlots, newSlot]);
  };

  const handleRemoveChartSlot = (id: string) => {
    if (chartSlots.length <= 1) return;
    setChartSlots(chartSlots.filter((c) => c.id !== id));
  };

  const handleToggleChartField = (slotId: string, colName: string) => {
    setChartSlots(
      chartSlots.map((c) => {
        if (c.id !== slotId) return c;
        const exists = c.selected_fields.includes(colName);
        let updated: string[];
        if (exists) {
          updated = c.selected_fields.filter((f) => f !== colName);
        } else {
          if (c.selected_fields.length >= 3) {
            alert("Maximum 3 analytical fields per chart to maintain visual clarity.");
            return c;
          }
          updated = [...c.selected_fields, colName];
        }
        return {
          ...c,
          selected_fields: updated,
          status: "draft",
          preview_data: undefined,
        };
      })
    );
  };

  const handleRecommendChart = async (slot: ChartSlotConfig) => {
    if (slot.selected_fields.length === 0) {
      alert("Please select at least 1 analytical field first.");
      return;
    }
    setRecommendingChartId(slot.id);
    try {
      // 1. Chart recommendation
      const resp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/charts/recommend`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ selected_fields: slot.selected_fields }),
        }
      );
      if (!resp.ok) throw new Error("Chart recommendation failed");
      const rec = await resp.json();

      // 2. Fetch chart title suggestions tailored to selected fields
      let chartTitleSug: string[] = [];
      try {
        const titleResp = await fetch(
          `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/charts/titles`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              selected_fields: slot.selected_fields,
              recommended_type: rec.recommended_type,
            }),
          }
        );
        if (titleResp.ok) {
          const tData = await titleResp.json();
          chartTitleSug = tData.suggestions || [];
        }
      } catch {
        // fallback
      }

      setChartSlots(
        chartSlots.map((c) => {
          if (c.id !== slot.id) return c;
          return {
            ...c,
            title: chartTitleSug[0] || c.title,
            status: "recommended",
            recommended_type: rec.recommended_type,
            chosen_type: rec.recommended_type,
            alternative_types: rec.alternative_types || [],
            explanation: rec.explanation,
            field_mappings: rec.field_mappings || {},
            preview_data: rec.preview_data || [],
            previews_by_type: rec.previews_by_type || {},
            analytical_intent: rec.analytical_intent,
            assumptions_limitations: rec.assumptions_limitations || [],
            title_suggestions: chartTitleSug,
          };
        })
      );
    } catch (err: any) {
      alert(`Chart recommendation failed: ${err.message}`);
    } finally {
      setRecommendingChartId(null);
    }
  };

  const handleSelectAlternativeType = (slotId: string, type: string) => {
    setChartSlots(
      chartSlots.map((c) => {
        if (c.id !== slotId) return c;
        const alternativePreview = c.previews_by_type && c.previews_by_type[type];
        return {
          ...c,
          chosen_type: type,
          preview_data: alternativePreview && alternativePreview.length > 0 ? alternativePreview : c.preview_data,
        };
      })
    );
  };

  const handleUpdateChartFormat = (slotId: string, patch: Partial<ChartFormatOptions>) => {
    setChartSlots((prev) =>
      prev.map((c) => {
        if (c.id !== slotId) return c;
        return {
          ...c,
          format_options: {
            show_data_labels: true,
            show_x_axis: true,
            show_y_axis: true,
            show_gridlines: true,
            show_legend: true,
            show_tooltips: true,
            show_annotations: false,
            ...c.format_options,
            ...patch,
          },
        };
      })
    );
  };

  // --------------------------------------------------------------------------
  // SECTION C: SLICER HANDLERS
  // --------------------------------------------------------------------------
  const handleAddCustomSlicer = () => {
    if (!customSlicerCol) return;
    if (selectedSlicers.some((s) => s.column === customSlicerCol)) return;
    if (selectedSlicers.length >= 8) {
      alert("Maximum 8 dashboard slicers recommended to maintain optimal visual balance.");
      return;
    }
    const colMetric = inspection.columns.find((c) => c.name === customSlicerCol);
    const isDate = colMetric?.type?.toLowerCase().includes("date");
    const newSlicer: SlicerConfig = {
      column: customSlicerCol,
      field_type: isDate ? "date" : "categorical",
      control_type: customSlicerControl,
      handle_nulls: "exclude",
      default_selection: "all",
      selected_values: [],
    };
    setSelectedSlicers([...selectedSlicers, newSlicer]);
    setCustomSlicerCol("");
  };

  const handleRemoveCustomSlicer = (colName: string) => {
    setSelectedSlicers(selectedSlicers.filter((s) => s.column !== colName));
  };

  const handleToggleSlicer = (candidate: SlicerCandidate) => {
    if (!candidate || !candidate.column) return;
    const exists = selectedSlicers.some((s) => s.column === candidate.column);
    if (exists) {
      setSelectedSlicers(selectedSlicers.filter((s) => s.column !== candidate.column));
    } else {
      if (selectedSlicers.length >= 6) {
        alert("Maximum 6 dashboard slicers recommended to avoid cognitive overload.");
        return;
      }
      const newSlicer: SlicerConfig = {
        column: candidate.column,
        field_type: candidate.field_type || "categorical",
        control_type: candidate.recommended_control || "chips",
        handle_nulls: "exclude",
        default_selection: "all",
      };
      setSelectedSlicers([...selectedSlicers, newSlicer]);
    }
  };

  const handleSelectTopRecommendedSlicers = () => {
    const recommended = candidateSlicers.filter(
      (c) => c.is_recommended && !c.column.toLowerCase().includes("attrition")
    );
    const pool = recommended.length >= 2 ? recommended : candidateSlicers.filter(
      (c) => !c.column.toLowerCase().includes("attrition") && !c.column.toLowerCase().endsWith("id")
    );
    const topPicks = pool.slice(0, 3);
    const newSlicers: SlicerConfig[] = topPicks.map((c) => ({
      column: c.column,
      field_type: c.field_type || "categorical",
      control_type: c.recommended_control || "chips",
      handle_nulls: "exclude",
      default_selection: "all",
    }));
    setSelectedSlicers(newSlicers);
  };

  const handleClearAllSlicers = () => {
    setSelectedSlicers([]);
  };

  const handleUpdateSlicerConfig = (
    colName: string,
    updates: Partial<SlicerConfig>
  ) => {
    setSelectedSlicers(
      selectedSlicers.map((s) => (s.column === colName ? { ...s, ...updates } : s))
    );
  };

  // --------------------------------------------------------------------------
  // SECTION D: PERSISTENCE & REVIEW HANDLERS
  // --------------------------------------------------------------------------
  const handleSaveDraft = async () => {
    setSavingConfig(true);
    setSaveSuccessMessage(null);
    try {
      const payload = {
        theme_id: theme.id,
        dashboard_title: confirmedTitle || dashboardTitle,
        logo: logo,
        kpi_slots: kpiSlots,
        chart_slots: chartSlots,
        selected_slicers: selectedSlicers,
        shared_filter_policy: {
          description: "All compatible KPI cards and charts respond to selected slicers.",
          apply_to_kpis: true,
          apply_to_charts: true,
        },
      };

      const resp = await fetch(
        `${API_BASE_URL}/api/datasets/${inspection.dataset_id}/config`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      );
      if (!resp.ok) throw new Error("Failed to save dashboard configuration.");
      const res = await resp.json();
      setValidationReport(res.validation);

      // Also persist to unified projects registry
      try {
        await fetch(`${API_BASE_URL}/api/projects/save`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            project_id: inspection.dataset_id,
            name: confirmedTitle || dashboardTitle || inspection.dataset_name || "Executive Dashboard",
            dataset_id: inspection.dataset_id,
            stage: "dashboard_config",
            status: "draft",
            config_substep: activeStep,
            theme_id: theme.id,
            row_count: inspection.row_count,
            column_count: inspection.column_count,
            original_filename: inspection.original_filename,
            inspection_data: inspection,
            dashboard_config: {
              dataset_id: inspection.dataset_id,
              theme_id: theme.id,
              dashboard_title: confirmedTitle || dashboardTitle,
              logo: logo,
              kpi_slots: kpiSlots,
              chart_slots: chartSlots,
              selected_slicers: selectedSlicers,
            },
          }),
        });
      } catch {
        // Non-blocking
      }

      setSaveSuccessMessage("Draft project configuration successfully saved to local SQLite store.");
      setTimeout(() => setSaveSuccessMessage(null), 4000);
    } catch (err: any) {
      alert(`Save error: ${err.message}`);
    } finally {
      setSavingConfig(false);
    }
  };

  const handleConfirmConfiguration = async () => {
    await handleSaveDraft();
    setIsConfigConfirmed(true);
  };

  // Metrics count
  const validatedKpisCount = kpiSlots.filter((k) => k.status === "validated").length;
  const configuredChartsCount = chartSlots.filter((c) => c.status === "recommended").length;
  const isReady = true;

  // --------------------------------------------------------------------------
  // SVG CHART RENDERER HELPER
  // --------------------------------------------------------------------------
  const renderSvgPreview = (chart: ChartSlotConfig) => {
    return <ChartPreviewRenderer chart={chart} theme={theme} />;
  };

  return (
    <div
      style={{
        maxWidth: "1400px",
        width: "100%",
        margin: "0 auto",
        color: theme.palette.textPrimary,
      }}
    >
      {/* 1. Header & Navigation Stepper */}
      <div
        className="card"
        style={{
          padding: "1.25rem 1.75rem",
          marginBottom: "1.5rem",
          background: theme.palette.cardBg,
          borderColor: theme.palette.border,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: "1rem",
            marginBottom: "1rem",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "1rem" }}>
            {logo?.has_logo && logo.data_url && (
              <img
                src={logo.data_url}
                alt="Company Logo"
                style={{
                  maxHeight: "44px",
                  maxWidth: "140px",
                  objectFit: "contain",
                  background: "rgba(255,255,255,0.06)",
                  padding: "4px",
                  borderRadius: "var(--radius-sm)",
                  border: `1px solid ${theme.palette.border}`,
                }}
              />
            )}
            <div>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "0.5rem",
                  fontSize: "0.85rem",
                  color: theme.palette.textSecondary,
                  marginBottom: "0.25rem",
                }}
              >
                <span>Theme:</span>
                <span
                  style={{
                    color: theme.palette.primary,
                    fontWeight: 600,
                    display: "flex",
                    alignItems: "center",
                    gap: "0.35rem",
                  }}
                >
                  <span
                    style={{
                      display: "inline-block",
                      width: "8px",
                      height: "8px",
                      borderRadius: "50%",
                      background: theme.palette.primary,
                    }}
                  />
                  {theme.name}
                </span>
                <span>•</span>
                <span>Dataset: {inspection.dataset_name}</span>
              </div>
              <h2
                style={{
                  fontSize: "1.6rem",
                  fontWeight: 700,
                  letterSpacing: "-0.02em",
                  margin: 0,
                }}
              >
                {confirmedTitle || "AI-Guided Dashboard Configuration"}
              </h2>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
            <button
              className="btn btn-secondary"
              onClick={onBackToTheme}
              style={{ fontSize: "0.85rem" }}
            >
              ← Back to Theme
            </button>
            <button
              className="btn btn-secondary"
              onClick={handleSaveDraft}
              disabled={savingConfig}
              style={{ fontSize: "0.85rem" }}
            >
              {savingConfig ? "Saving..." : "💾 Save Draft"}
            </button>
          </div>
        </div>

        {/* 5-Step Stepper Tabs */}
        <div
          style={{
            display: "flex",
            borderBottom: `1px solid ${theme.palette.border}`,
            gap: "0.5rem",
            overflowX: "auto",
          }}
        >
          {[
            {
              id: "identity" as ConfigStep,
              num: 1,
              title: "Identity & Logo",
              badge: confirmedTitle ? "✓ Title Set" : "Pending",
            },
            {
              id: "kpis" as ConfigStep,
              num: 2,
              title: "KPI Cards",
              badge: `${validatedKpisCount}/${kpiSlots.length} Validated`,
            },
            {
              id: "charts" as ConfigStep,
              num: 3,
              title: "Analytical Charts",
              badge: `${configuredChartsCount}/${chartSlots.length} Ready`,
            },
            {
              id: "slicers" as ConfigStep,
              num: 4,
              title: "Slicers & Filters",
              badge: `${selectedSlicers.length} Active`,
            },
            {
              id: "review" as ConfigStep,
              num: 5,
              title: "Final Review & Validation",
              badge: isReady ? "✓ Ready" : "Review",
            },
          ].map((tab) => {
            const isActive = activeStep === tab.id;
            return (
              <button
                key={tab.id}
                id={`step-tab-${tab.id}`}
                type="button"
                onClick={() => {
                  setActiveStep(tab.id);
                  window.scrollTo({ top: 0, behavior: "smooth" });
                }}
                style={{
                  background: "transparent",
                  border: "none",
                  borderBottom: isActive
                    ? `2px solid ${theme.palette.primary}`
                    : "2px solid transparent",
                  padding: "0.65rem 1rem",
                  cursor: "pointer",
                  display: "flex",
                  alignItems: "center",
                  gap: "0.5rem",
                  color: isActive ? theme.palette.textPrimary : theme.palette.textSecondary,
                  fontWeight: isActive ? 600 : 500,
                  fontSize: "0.9rem",
                  transition: "var(--transition-fast)",
                }}
              >
                <span
                  style={{
                    width: "20px",
                    height: "20px",
                    borderRadius: "50%",
                    background: isActive
                      ? theme.palette.primary
                      : "rgba(255,255,255,0.08)",
                    color: isActive ? "#fff" : theme.palette.textSecondary,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontSize: "0.75rem",
                    fontWeight: 700,
                  }}
                >
                  {tab.num}
                </span>
                <span>{tab.title}</span>
                <span
                  className="badge"
                  style={{
                    fontSize: "0.7rem",
                    padding: "0.15rem 0.45rem",
                    background: isActive
                      ? "rgba(99, 102, 241, 0.18)"
                      : "rgba(255,255,255,0.05)",
                  }}
                >
                  {tab.badge}
                </span>
              </button>
            );
          })}
        </div>

        {saveSuccessMessage && (
          <div
            style={{
              marginTop: "0.75rem",
              padding: "0.5rem 0.85rem",
              background: "rgba(16, 185, 129, 0.12)",
              border: "1px solid rgba(16, 185, 129, 0.3)",
              borderRadius: "var(--radius-sm)",
              color: "var(--accent-emerald)",
              fontSize: "0.85rem",
            }}
          >
            ✓ {saveSuccessMessage}
          </div>
        )}
      </div>

      {/* 2. Dataset Fact Disclosure Bar */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          padding: "0.65rem 1rem",
          background: "rgba(0,0,0,0.25)",
          borderRadius: "var(--radius-md)",
          border: `1px solid ${theme.palette.border}`,
          marginBottom: "1.5rem",
          fontSize: "0.85rem",
          gap: "1rem",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "1.5rem", flexWrap: "wrap" }}>
          <span>
            <strong>Working Grain:</strong>{" "}
            <span style={{ color: theme.palette.textSecondary }}>
              {metadataProfile?.grain_description || "1 row represents 1 entity/transaction record"}
            </span>
          </span>
          <span>
            <strong>Volume:</strong>{" "}
            <span style={{ fontFamily: "var(--font-mono)" }}>
              {inspection.row_count.toLocaleString()} rows • {inspection.column_count} columns
            </span>
          </span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
          <span className="badge badge-secure" style={{ fontSize: "0.75rem" }}>
            Air-Gapped Local Inspection
          </span>
        </div>
      </div>

      {/* ==================================================================== */}
      {/* STEP 1: DASHBOARD IDENTITY & LOGO */}
      {/* ==================================================================== */}
      {activeStep === "identity" && (
        <div style={{ display: "flex", flexDirection: "column", gap: "1.5rem" }}>
          <div
            className="card"
            style={{
              padding: "1.5rem 2rem",
              background: theme.palette.cardBg,
              borderColor: theme.palette.border,
            }}
          >
            <h3 style={{ fontSize: "1.3rem", fontWeight: 700, marginBottom: "0.5rem" }}>
              Step 1 — Dashboard Identity & Brand
            </h3>
            <p
              style={{
                fontSize: "0.9rem",
                color: theme.palette.textSecondary,
                lineHeight: 1.5,
                marginBottom: "1.5rem",
              }}
            >
              Establish your dashboard's executive title and optional brand logo before configuring metrics and visuals. These attributes are preserved throughout configuration and saved for the final dashboard layout.
            </p>

            {/* Dashboard Title Question */}
            <div style={{ marginBottom: "1.75rem" }}>
              <label
                style={{
                  display: "block",
                  fontSize: "1rem",
                  fontWeight: 600,
                  marginBottom: "0.5rem",
                }}
              >
                What would you like to name your dashboard?
              </label>
              <div style={{ display: "flex", gap: "0.75rem", marginBottom: "0.75rem" }}>
                <input
                  type="text"
                  value={dashboardTitle}
                  onChange={(e) => setDashboardTitle(e.target.value)}
                  placeholder="Enter a custom dashboard title..."
                  style={{
                    flex: 1,
                    padding: "0.65rem 1rem",
                    background: "var(--bg-input)",
                    border: `1px solid ${theme.palette.border}`,
                    borderRadius: "var(--radius-sm)",
                    color: "var(--text-primary)",
                    fontSize: "0.95rem",
                    fontWeight: 500,
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") handleConfirmTitle();
                  }}
                />
                <button
                  className="btn btn-primary"
                  onClick={handleConfirmTitle}
                  style={{ background: theme.palette.primary, fontSize: "0.9rem" }}
                >
                  Confirm Title
                </button>
              </div>

              {/* AI Title Suggestions */}
              {titleSuggestions.length > 0 && (
                <div>
                  <span
                    style={{
                      display: "block",
                      fontSize: "0.75rem",
                      fontWeight: 600,
                      color: theme.palette.textSecondary,
                      marginBottom: "0.4rem",
                    }}
                  >
                    AI Grounded Title Suggestions (Based on inspected dataset):
                  </span>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
                    {titleSuggestions.map((sug) => {
                      const isCurrent = confirmedTitle === sug;
                      return (
                        <button
                          key={sug}
                          type="button"
                          onClick={() => handleSelectTitleSuggestion(sug)}
                          style={{
                            padding: "0.35rem 0.75rem",
                            borderRadius: "var(--radius-full)",
                            fontSize: "0.8rem",
                            border: isCurrent
                              ? `1px solid ${theme.palette.primary}`
                              : `1px solid ${theme.palette.border}`,
                            background: isCurrent
                              ? "rgba(99, 102, 241, 0.2)"
                              : "rgba(255,255,255,0.04)",
                            color: isCurrent
                              ? theme.palette.primary
                              : theme.palette.textSecondary,
                            cursor: "pointer",
                            fontWeight: isCurrent ? 600 : 400,
                            transition: "var(--transition-fast)",
                          }}
                        >
                          {isCurrent ? "✓ " : "+ "}
                          {sug}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>

            {/* Logo Section */}
            <div
              style={{
                borderTop: "1px solid rgba(255,255,255,0.06)",
                paddingTop: "1.5rem",
              }}
            >
              <label
                style={{
                  display: "block",
                  fontSize: "1rem",
                  fontWeight: 600,
                  marginBottom: "0.5rem",
                }}
              >
                Would you like to add a company logo?
              </label>
              <p
                style={{
                  fontSize: "0.85rem",
                  color: theme.palette.textSecondary,
                  marginBottom: "0.75rem",
                }}
              >
                Upload your organization's logo (PNG, JPG, SVG, WebP up to 5MB). Logos are stored in local project storage and never transmitted to external services.
              </p>

              <div style={{ display: "flex", gap: "0.75rem", marginBottom: "1rem" }}>
                <button
                  type="button"
                  onClick={() => {
                    setLogoChoice("no");
                    handleRemoveLogo();
                  }}
                  style={{
                    padding: "0.45rem 1rem",
                    borderRadius: "var(--radius-sm)",
                    fontSize: "0.85rem",
                    border: `1px solid ${theme.palette.border}`,
                    background:
                      logoChoice === "no"
                        ? "rgba(255,255,255,0.12)"
                        : "transparent",
                    color: logoChoice === "no" ? "#fff" : theme.palette.textSecondary,
                    cursor: "pointer",
                  }}
                >
                  No Logo
                </button>
                <button
                  type="button"
                  onClick={() => setLogoChoice("yes")}
                  style={{
                    padding: "0.45rem 1rem",
                    borderRadius: "var(--radius-sm)",
                    fontSize: "0.85rem",
                    border:
                      logoChoice === "yes"
                        ? `1px solid ${theme.palette.primary}`
                        : `1px solid ${theme.palette.border}`,
                    background:
                      logoChoice === "yes"
                        ? "rgba(99, 102, 241, 0.2)"
                        : "transparent",
                    color:
                      logoChoice === "yes"
                        ? theme.palette.primary
                        : theme.palette.textSecondary,
                    cursor: "pointer",
                    fontWeight: logoChoice === "yes" ? 600 : 400,
                  }}
                >
                  + Add Company Logo
                </button>
              </div>

              {/* Logo Upload Box */}
              {logoChoice === "yes" && (
                <div
                  style={{
                    background: "rgba(0,0,0,0.25)",
                    border: `1px dashed ${theme.palette.border}`,
                    borderRadius: "var(--radius-md)",
                    padding: "1.25rem",
                    maxWidth: "520px",
                  }}
                >
                  {!logo?.has_logo ? (
                    <div>
                      <input
                        type="file"
                        ref={logoFileInputRef}
                        accept=".png,.jpg,.jpeg,.svg,.webp"
                        onChange={handleLogoFileChange}
                        style={{ display: "none" }}
                        id="logo-upload-input"
                      />
                      <label
                        htmlFor="logo-upload-input"
                        style={{
                          display: "flex",
                          flexDirection: "column",
                          alignItems: "center",
                          justifyContent: "center",
                          padding: "1.5rem",
                          cursor: "pointer",
                          color: theme.palette.textSecondary,
                          gap: "0.5rem",
                        }}
                      >
                        <span style={{ fontSize: "2rem" }}>🏢</span>
                        <span style={{ fontWeight: 600, color: theme.palette.primary }}>
                          {uploadingLogo ? "Validating & Uploading..." : "Click to select logo image"}
                        </span>
                        <span style={{ fontSize: "0.75rem" }}>
                          PNG, JPG, SVG, WebP • Max 5MB • Air-gapped storage
                        </span>
                      </label>
                    </div>
                  ) : (
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        gap: "1rem",
                      }}
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: "1rem" }}>
                        {logo.data_url && (
                          <img
                            src={logo.data_url}
                            alt="Logo preview"
                            style={{
                              maxHeight: "56px",
                              maxWidth: "160px",
                              objectFit: "contain",
                              background: "rgba(255,255,255,0.08)",
                              padding: "6px",
                              borderRadius: "var(--radius-sm)",
                              border: `1px solid ${theme.palette.border}`,
                            }}
                          />
                        )}
                        <div>
                          <span style={{ display: "block", fontSize: "0.85rem", fontWeight: 600 }}>
                            {logo.filename}
                          </span>
                          <span className="badge badge-secure" style={{ fontSize: "0.7rem" }}>
                            ✓ Locally Verified & Stored
                          </span>
                        </div>
                      </div>

                      <div style={{ display: "flex", gap: "0.5rem" }}>
                        <input
                          type="file"
                          ref={logoFileInputRef}
                          accept=".png,.jpg,.jpeg,.svg,.webp"
                          onChange={handleLogoFileChange}
                          style={{ display: "none" }}
                          id="logo-replace-input"
                        />
                        <label
                          htmlFor="logo-replace-input"
                          className="btn btn-secondary"
                          style={{ fontSize: "0.75rem", padding: "0.3rem 0.6rem", cursor: "pointer" }}
                        >
                          Replace
                        </label>
                        <button
                          className="btn btn-secondary"
                          onClick={handleRemoveLogo}
                          style={{
                            fontSize: "0.75rem",
                            padding: "0.3rem 0.6rem",
                            color: "var(--accent-rose)",
                          }}
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Navigation footer */}
            <div
              style={{
                display: "flex",
                justifyContent: "flex-end",
                marginTop: "2rem",
                paddingTop: "1rem",
                borderTop: "1px solid rgba(255,255,255,0.06)",
              }}
            >
              <button
                className="btn btn-primary"
                onClick={() => {
                  handleConfirmTitle();
                  setActiveStep("kpis");
                }}
                style={{ background: theme.palette.primary, fontSize: "0.95rem" }}
              >
                Proceed to KPI Cards →
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* SECTION A: KPI CARD CONFIGURATION (AI-Assisted, User-Controlled) */}
      {/* ==================================================================== */}
      {activeStep === "kpis" && (
        <div>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              marginBottom: "1rem",
              flexWrap: "wrap",
              gap: "0.75rem",
            }}
          >
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <h3 style={{ fontSize: "1.25rem", fontWeight: 700, margin: 0 }}>
                  Section A — Visual KPI Formula Builder
                </h3>
                <span
                  className="badge"
                  style={{
                    background: "rgba(99, 102, 241, 0.15)",
                    color: theme.palette.primary,
                    fontSize: "0.75rem",
                    fontWeight: 600,
                  }}
                >
                  AI Recommends • User Decides • Deterministic Execution
                </span>
              </div>
              <p
                style={{
                  fontSize: "0.85rem",
                  color: theme.palette.textSecondary,
                  margin: "0.25rem 0 0 0",
                }}
              >
                Enter your desired metric name below. The AI inspects actual dataset columns, types, values, and grain to recommend formulas, while you retain final authority over every column, operation, filter, and approval.
              </p>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <span style={{ fontSize: "0.85rem", color: theme.palette.textSecondary }}>
                Slot count:
              </span>
              <button
                className="btn btn-secondary"
                onClick={handleAddKpiSlot}
                disabled={kpiSlots.length >= 8}
                style={{ fontSize: "0.8rem", padding: "0.35rem 0.65rem" }}
              >
                + Add KPI Card ({kpiSlots.length}/8)
              </button>
            </div>
          </div>

          {/* Dynamic KPI Cards List */}
          <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
            {kpiSlots.map((slot, index) => {
              const isValidated = slot.status === "validated";
              const isApproved = slot.approved;
              const isInterpreting = interpretingKpiId === slot.id;
              const isCalculating = calculatingKpiId === slot.id;
              const isPreviewing = previewingKpiId === slot.id;

              const isRatioStructure =
                slot.formula_structure === "ratio_percentage" ||
                slot.chosen_formula === "ratio_percentage";

              const op1 = slot.operand_1 || {
                source_table: "active_dataset",
                column: slot.field_mappings?.entity_column || slot.field_mappings?.measure_column || availableColumns[0] || "",
                operation: slot.chosen_formula || "distinct_count",
                filters: slot.filters || [],
              };

              const op2 = slot.operand_2 || {
                source_table: "active_dataset",
                column: op1.column || availableColumns[0] || "",
                operation: "distinct_count",
                filters: [],
              };

              return (
                <div
                  key={slot.id}
                  className="card"
                  style={{
                    padding: "1.25rem 1.5rem",
                    background: theme.palette.cardBg,
                    borderColor: isValidated
                      ? "rgba(16, 185, 129, 0.45)"
                      : isApproved
                      ? theme.palette.primary
                      : "rgba(255, 255, 255, 0.12)",
                    boxShadow: isValidated
                      ? "0 4px 20px -2px rgba(16, 185, 129, 0.1)"
                      : "none",
                    transition: "var(--transition-normal)",
                  }}
                >
                  {/* Slot Header */}
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      marginBottom: "0.85rem",
                      flexWrap: "wrap",
                      gap: "0.5rem",
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", flex: 1, minWidth: "280px" }}>
                      <span
                        style={{
                          width: "26px",
                          height: "26px",
                          borderRadius: "50%",
                          background: isValidated
                            ? "var(--accent-emerald)"
                            : theme.palette.primary,
                          color: "#fff",
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          fontSize: "0.75rem",
                          fontWeight: 700,
                        }}
                      >
                        {index + 1}
                      </span>

                      <div style={{ flex: 1, position: "relative" }}>
                        <input
                          type="text"
                          value={slot.kpi_name}
                          onChange={(e) => handleTitleChangeWithLiveAiAssist(slot.id, e.target.value)}
                          placeholder="Enter KPI Name (e.g. Total Employees, Active Employees, Attrition Rate, Total Sales)..."
                          style={{
                            width: "100%",
                            background: "var(--bg-input)",
                            border: `1px solid ${theme.palette.border}`,
                            borderRadius: "var(--radius-sm)",
                            color: theme.palette.textPrimary,
                            fontSize: "0.95rem",
                            fontWeight: 600,
                            padding: "0.5rem 0.75rem",
                            outline: "none",
                          }}
                        />
                        {isInterpreting && (
                          <span
                            style={{
                              position: "absolute",
                              right: "10px",
                              top: "50%",
                              transform: "translateY(-50%)",
                              fontSize: "0.75rem",
                              color: theme.palette.primary,
                            }}
                          >
                            🤖 Inspecting data...
                          </span>
                        )}
                      </div>

                      <button
                        type="button"
                        className="btn btn-secondary"
                        onClick={() => triggerAiInterpretation(slot.id, slot.kpi_name || "Employees")}
                        disabled={isInterpreting}
                        style={{ fontSize: "0.75rem", padding: "0.4rem 0.65rem", whiteSpace: "nowrap" }}
                        title="Force AI re-inspection of working dataset"
                      >
                        ✨ AI Re-Inspect Data
                      </button>

                      <button
                        type="button"
                        className="btn btn-secondary"
                        onClick={() => handleSuggestKpiTitles(slot.id, slot.kpi_name || "Employees")}
                        style={{ fontSize: "0.75rem", padding: "0.4rem 0.65rem", whiteSpace: "nowrap" }}
                        title="AI alternative title suggestions"
                      >
                        🏷️ Suggest Names
                      </button>
                    </div>

                    <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                      <span
                        className="badge"
                        style={{
                          fontSize: "0.75rem",
                          padding: "0.25rem 0.65rem",
                          background: isValidated
                            ? "rgba(16, 185, 129, 0.18)"
                            : isApproved
                            ? "rgba(99, 102, 241, 0.18)"
                            : "rgba(245, 158, 11, 0.15)",
                          color: isValidated
                            ? "var(--accent-emerald)"
                            : isApproved
                            ? theme.palette.primary
                            : "var(--accent-amber)",
                          fontWeight: 600,
                        }}
                      >
                        {isValidated
                          ? "✓ Validated & Grounded"
                          : isApproved
                          ? "✓ Approved for Execution"
                          : "AI Recommendation (Draft)"}
                      </span>

                      <button
                        className="btn-icon"
                        onClick={() => handleMoveKpiSlot(index, "up")}
                        disabled={index === 0}
                        title="Move Up"
                        style={{ padding: "0.2rem 0.4rem", fontSize: "0.75rem" }}
                      >
                        ▲
                      </button>
                      <button
                        className="btn-icon"
                        onClick={() => handleMoveKpiSlot(index, "down")}
                        disabled={index === kpiSlots.length - 1}
                        title="Move Down"
                        style={{ padding: "0.2rem 0.4rem", fontSize: "0.75rem" }}
                      >
                        ▼
                      </button>
                      {kpiSlots.length > 1 && (
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={() => handleRemoveKpiSlot(slot.id)}
                          title="Remove this KPI"
                          style={{
                            padding: "0.25rem 0.6rem",
                            fontSize: "0.75rem",
                            color: "var(--accent-rose)",
                            borderColor: "rgba(244, 63, 94, 0.3)",
                            background: "rgba(244, 63, 94, 0.08)",
                          }}
                        >
                          🗑️ Delete
                        </button>
                      )}
                    </div>
                  </div>

                  {/* AI Alternative Title Suggestions Chips */}
                  {slot.display_name_suggestions && slot.display_name_suggestions.length > 0 && (
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "0.4rem",
                        marginBottom: "0.75rem",
                        flexWrap: "wrap",
                      }}
                    >
                      <span style={{ fontSize: "0.75rem", color: theme.palette.textSecondary }}>
                        Alternative Titles:
                      </span>
                      {slot.display_name_suggestions.map((nameSug) => {
                        const isCurrent = slot.kpi_name === nameSug;
                        return (
                          <button
                            key={nameSug}
                            type="button"
                            onClick={() => {
                              handleKpiFieldChange(slot.id, { kpi_name: nameSug });
                              triggerAiInterpretation(slot.id, nameSug);
                            }}
                            style={{
                              padding: "0.15rem 0.55rem",
                              borderRadius: "var(--radius-full)",
                              fontSize: "0.75rem",
                              border: isCurrent
                                ? `1px solid ${theme.palette.primary}`
                                : `1px solid ${theme.palette.border}`,
                              background: isCurrent
                                ? "rgba(99, 102, 241, 0.2)"
                                : "rgba(255,255,255,0.05)",
                              color: isCurrent
                                ? theme.palette.primary
                                : theme.palette.textSecondary,
                              cursor: "pointer",
                              fontWeight: isCurrent ? 600 : 400,
                            }}
                          >
                            {isCurrent ? "✓ " : "+ "}
                            {nameSug}
                          </button>
                        );
                      })}
                    </div>
                  )}

                  {/* ------------------------------------------------------------- */}
                  {/* AI DATASET DISCOVERY & ADVISORY PANEL                         */}
                  {/* ------------------------------------------------------------- */}
                  {(slot.ai_discovery_summary || (slot.clarification_questions && slot.clarification_questions.length > 0) || (slot.candidate_approaches && slot.candidate_approaches.length > 0)) && (
                    <div
                      style={{
                        background: "rgba(99, 102, 241, 0.06)",
                        border: "1px solid rgba(99, 102, 241, 0.25)",
                        borderRadius: "var(--radius-sm)",
                        padding: "0.85rem 1rem",
                        marginBottom: "1rem",
                      }}
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.4rem" }}>
                        <span style={{ fontSize: "0.85rem" }}>🤖</span>
                        <span style={{ fontSize: "0.8rem", fontWeight: 700, color: theme.palette.primary, letterSpacing: "0.03em" }}>
                          AI DATASET DISCOVERY & RECOMMENDATION SUMMARY
                        </span>
                        <span style={{ fontSize: "0.7rem", color: theme.palette.textSecondary }}>
                          (Advisory only — you retain final decision authority)
                        </span>
                      </div>

                      {slot.ai_discovery_summary && (
                        <p style={{ fontSize: "0.8rem", color: theme.palette.textPrimary, margin: "0 0 0.5rem 0", lineHeight: 1.45 }}>
                          {slot.ai_discovery_summary}
                        </p>
                      )}

                      {slot.grain_context && (
                        <div style={{ fontSize: "0.75rem", color: theme.palette.textSecondary, marginBottom: "0.5rem" }}>
                          📊 <strong>Dataset Grain:</strong> {slot.grain_context}
                        </div>
                      )}

                      {/* Clarification Notice Callout */}
                      {slot.clarification_questions && slot.clarification_questions.length > 0 && (
                        <div
                          style={{
                            background: "rgba(245, 158, 11, 0.12)",
                            border: "1px solid rgba(245, 158, 11, 0.35)",
                            borderRadius: "var(--radius-sm)",
                            padding: "0.6rem 0.75rem",
                            marginBottom: "0.65rem",
                          }}
                        >
                          <span style={{ display: "block", fontSize: "0.75rem", fontWeight: 700, color: "var(--accent-amber)", marginBottom: "0.25rem" }}>
                            ⚠️ Business Definition Confirmation Required:
                          </span>
                          {slot.clarification_questions.map((q, qIdx) => (
                            <div key={qIdx} style={{ fontSize: "0.78rem", color: theme.palette.textPrimary }}>
                              • {q}
                            </div>
                          ))}
                        </div>
                      )}

                      {/* Suggested Approaches Quick-Select Buttons */}
                      {slot.candidate_approaches && slot.candidate_approaches.length > 0 && (
                        <div>
                          <span style={{ display: "block", fontSize: "0.75rem", fontWeight: 600, color: theme.palette.textSecondary, marginBottom: "0.35rem" }}>
                            Supported Calculation Approaches (Click to populate builder, fully editable):
                          </span>
                          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                            {slot.candidate_approaches.map((appr) => (
                              <button
                                key={appr.id}
                                type="button"
                                onClick={() => handleApplyApproach(slot.id, appr)}
                                style={{
                                  padding: "0.35rem 0.75rem",
                                  borderRadius: "var(--radius-sm)",
                                  fontSize: "0.75rem",
                                  background: "rgba(255, 255, 255, 0.05)",
                                  border: `1px solid ${theme.palette.border}`,
                                  color: theme.palette.textPrimary,
                                  cursor: "pointer",
                                  textAlign: "left",
                                }}
                              >
                                <span style={{ fontWeight: 600, display: "block", color: theme.palette.primary }}>
                                  💡 {appr.title}
                                </span>
                                <span style={{ fontSize: "0.7rem", color: theme.palette.textSecondary }}>
                                  {appr.description}
                                </span>
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  {/* ------------------------------------------------------------- */}
                  {/* VISUAL FORMULA BUILDER CANVAS                                 */}
                  {/* ------------------------------------------------------------- */}
                  <div
                    style={{
                      background: "rgba(0,0,0,0.25)",
                      border: `1px solid ${theme.palette.border}`,
                      borderRadius: "var(--radius-sm)",
                      padding: "1rem",
                      marginBottom: "0.85rem",
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "0.85rem", flexWrap: "wrap", gap: "0.5rem" }}>
                      <span style={{ fontSize: "0.8rem", fontWeight: 700, letterSpacing: "0.04em", color: theme.palette.primary }}>
                        FORMULA SPECIFICATION (USER-CONFIGURED)
                      </span>

                      {/* Structure Toggle */}
                      <div style={{ display: "flex", gap: "0.4rem", background: "rgba(0,0,0,0.3)", padding: "0.2rem", borderRadius: "var(--radius-sm)" }}>
                        <button
                          type="button"
                          onClick={() => handleKpiFieldChange(slot.id, { formula_structure: "simple_aggregation" })}
                          style={{
                            padding: "0.25rem 0.65rem",
                            fontSize: "0.75rem",
                            borderRadius: "var(--radius-sm)",
                            border: "none",
                            background: !isRatioStructure ? theme.palette.primary : "transparent",
                            color: !isRatioStructure ? "#fff" : theme.palette.textSecondary,
                            cursor: "pointer",
                            fontWeight: !isRatioStructure ? 600 : 400,
                          }}
                        >
                          📊 Simple Aggregation (Count, Sum, Avg)
                        </button>
                        <button
                          type="button"
                          onClick={() => handleKpiFieldChange(slot.id, { formula_structure: "ratio_percentage", units: "percentage", precision: 1 })}
                          style={{
                            padding: "0.25rem 0.65rem",
                            fontSize: "0.75rem",
                            borderRadius: "var(--radius-sm)",
                            border: "none",
                            background: isRatioStructure ? theme.palette.primary : "transparent",
                            color: isRatioStructure ? "#fff" : theme.palette.textSecondary,
                            cursor: "pointer",
                            fontWeight: isRatioStructure ? 600 : 400,
                          }}
                        >
                          📐 Ratio / Rate (Numerator ÷ Denominator)
                        </button>
                      </div>
                    </div>

                    {/* OPERAND 1 / NUMERATOR CANVAS */}
                    <div
                      style={{
                        padding: "0.85rem",
                        background: "rgba(255,255,255,0.02)",
                        border: `1px solid rgba(255,255,255,0.08)`,
                        borderRadius: "var(--radius-sm)",
                        marginBottom: isRatioStructure ? "0.75rem" : "0.85rem",
                      }}
                    >
                      {isRatioStructure && (
                        <div style={{ fontSize: "0.75rem", fontWeight: 700, color: theme.palette.primary, marginBottom: "0.5rem" }}>
                          Numerator (Top / Event Population):
                        </div>
                      )}

                      <div
                        style={{
                          display: "grid",
                          gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                          gap: "0.75rem",
                        }}
                      >
                        {/* Target Column */}
                        <div>
                          <label style={{ display: "block", fontSize: "0.75rem", color: theme.palette.textSecondary, marginBottom: "0.25rem", fontWeight: 600 }}>
                            {isRatioStructure ? "Numerator Source Column:" : "Target Column:"}
                          </label>
                          <select
                            value={op1.column || availableColumns[0] || ""}
                            onChange={(e) => {
                              const col = e.target.value;
                              handleKpiFieldChange(slot.id, {
                                operand_1: { ...op1, column: col },
                                field_mappings: { ...slot.field_mappings, entity_column: col, measure_column: col },
                              });
                            }}
                            style={{
                              width: "100%",
                              padding: "0.45rem 0.65rem",
                              background: "var(--bg-input)",
                              border: `1px solid ${theme.palette.border}`,
                              borderRadius: "var(--radius-sm)",
                              color: "var(--text-primary)",
                              fontSize: "0.85rem",
                            }}
                          >
                            {availableColumns.map((c) => (
                              <option key={c} value={c}>
                                {c} {numericColumns.includes(c) ? "(Numeric)" : ""}
                              </option>
                            ))}
                          </select>
                        </div>

                        {/* Operation */}
                        <div>
                          <label style={{ display: "block", fontSize: "0.75rem", color: theme.palette.textSecondary, marginBottom: "0.25rem", fontWeight: 600 }}>
                            Operation:
                          </label>
                          <select
                            value={op1.operation || slot.chosen_formula || "distinct_count"}
                            onChange={(e) => {
                              const op = e.target.value;
                              let newUnits = slot.units;
                              if (["sum", "average"].includes(op) && (op1.column.toLowerCase().includes("salary") || op1.column.toLowerCase().includes("revenue") || op1.column.toLowerCase().includes("price") || op1.column.toLowerCase().includes("sales"))) {
                                newUnits = "currency";
                              }
                              handleKpiFieldChange(slot.id, {
                                chosen_formula: op,
                                operand_1: { ...op1, operation: op },
                                units: newUnits,
                              });
                            }}
                            style={{
                              width: "100%",
                              padding: "0.45rem 0.65rem",
                              background: "var(--bg-input)",
                              border: `1px solid ${theme.palette.border}`,
                              borderRadius: "var(--radius-sm)",
                              color: "var(--text-primary)",
                              fontSize: "0.85rem",
                            }}
                          >
                            <option value="distinct_count">DISTINCT COUNT — Unique Entities</option>
                            <option value="count">COUNT — Total Rows / Record Count</option>
                            <option value="sum" disabled={!numericColumns.includes(op1.column)}>
                              SUM — Total Sum {numericColumns.includes(op1.column) ? "" : "(Requires Numeric Column)"}
                            </option>
                            <option value="average" disabled={!numericColumns.includes(op1.column)}>
                              AVERAGE — Arithmetic Mean {numericColumns.includes(op1.column) ? "" : "(Requires Numeric Column)"}
                            </option>
                            <option value="min" disabled={!numericColumns.includes(op1.column)}>
                              MIN — Minimum Value {numericColumns.includes(op1.column) ? "" : "(Requires Numeric Column)"}
                            </option>
                            <option value="max" disabled={!numericColumns.includes(op1.column)}>
                              MAX — Maximum Value {numericColumns.includes(op1.column) ? "" : "(Requires Numeric Column)"}
                            </option>
                          </select>
                        </div>
                      </div>

                      {/* Filter Conditions Builder (Operand 1 / Numerator) */}
                      <div style={{ marginTop: "0.75rem" }}>
                        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "0.4rem" }}>
                          <span style={{ fontSize: "0.75rem", fontWeight: 600, color: theme.palette.accent }}>
                            🎯 Filter Conditions ({op1.filters?.length || 0}):
                          </span>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            onClick={() => handleAddFilterCondition(slot.id, "operand_1")}
                            style={{ fontSize: "0.75rem", padding: "0.2rem 0.55rem" }}
                          >
                            + Add Filter Condition
                          </button>
                        </div>

                        {(!op1.filters || op1.filters.length === 0) ? (
                          <div style={{ fontSize: "0.75rem", color: theme.palette.textSecondary, fontStyle: "italic" }}>
                            No filters applied — includes all dataset records.
                          </div>
                        ) : (
                          <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                            {op1.filters.map((flt: any, fltIdx: number) => {
                              const colVals = columnValuesCache[flt.column] || [];
                              return (
                                <div
                                  key={fltIdx}
                                  style={{
                                    display: "flex",
                                    alignItems: "center",
                                    gap: "0.5rem",
                                    background: "rgba(0,0,0,0.2)",
                                    padding: "0.4rem 0.6rem",
                                    borderRadius: "var(--radius-sm)",
                                    flexWrap: "wrap",
                                  }}
                                >
                                  {fltIdx > 0 && (
                                    <select
                                      value={flt.logic || "AND"}
                                      onChange={(e) => handleUpdateFilterCondition(slot.id, "operand_1", fltIdx, "logic", e.target.value)}
                                      style={{
                                        padding: "0.35rem 0.45rem",
                                        background: "var(--bg-input)",
                                        border: `1px solid ${theme.palette.border}`,
                                        borderRadius: "var(--radius-sm)",
                                        color: theme.palette.primary,
                                        fontWeight: 700,
                                        fontSize: "0.75rem",
                                      }}
                                    >
                                      <option value="AND">AND</option>
                                      <option value="OR">OR</option>
                                    </select>
                                  )}

                                  {/* Filter Column */}
                                  <select
                                    value={flt.column || availableColumns[0] || ""}
                                    onChange={(e) => handleUpdateFilterCondition(slot.id, "operand_1", fltIdx, "column", e.target.value)}
                                    style={{
                                      padding: "0.35rem 0.5rem",
                                      background: "var(--bg-input)",
                                      border: `1px solid ${theme.palette.border}`,
                                      borderRadius: "var(--radius-sm)",
                                      color: "var(--text-primary)",
                                      fontSize: "0.8rem",
                                      minWidth: "140px",
                                    }}
                                  >
                                    {availableColumns.map((c) => (
                                      <option key={c} value={c}>{c}</option>
                                    ))}
                                  </select>

                                  {/* Operator */}
                                  <select
                                    value={flt.operator || "equals"}
                                    onChange={(e) => handleUpdateFilterCondition(slot.id, "operand_1", fltIdx, "operator", e.target.value)}
                                    style={{
                                      padding: "0.35rem 0.5rem",
                                      background: "var(--bg-input)",
                                      border: `1px solid ${theme.palette.border}`,
                                      borderRadius: "var(--radius-sm)",
                                      color: "var(--text-primary)",
                                      fontSize: "0.8rem",
                                    }}
                                  >
                                    <option value="equals">equals (=)</option>
                                    <option value="not_equals">not equals (≠)</option>
                                    <option value="in">in list</option>
                                    <option value="greater_than">greater than (&gt;)</option>
                                    <option value="less_than">less than (&lt;)</option>
                                    <option value="greater_than_or_equal">greater or equal (≥)</option>
                                    <option value="less_than_or_equal">less or equal (≤)</option>
                                    <option value="is_null">is blank / null</option>
                                    <option value="is_not_null">is not blank</option>
                                  </select>

                                  {/* Matching Value Selector from Live Dataset */}
                                  {!["is_null", "is_not_null"].includes(flt.operator) && (
                                    <select
                                      value={flt.value ?? ""}
                                      onChange={(e) => handleUpdateFilterCondition(slot.id, "operand_1", fltIdx, "value", e.target.value)}
                                      style={{
                                        flex: 1,
                                        minWidth: "140px",
                                        padding: "0.35rem 0.5rem",
                                        background: "var(--bg-input)",
                                        border: `1px solid ${theme.palette.border}`,
                                        borderRadius: "var(--radius-sm)",
                                        color: "var(--text-primary)",
                                        fontSize: "0.8rem",
                                      }}
                                    >
                                      <option value="">(Select value from dataset...)</option>
                                      {colVals.map((v) => (
                                        <option key={v} value={v}>
                                          {v}
                                        </option>
                                      ))}
                                    </select>
                                  )}

                                  <button
                                    type="button"
                                    onClick={() => handleRemoveFilterCondition(slot.id, "operand_1", fltIdx)}
                                    style={{
                                      background: "transparent",
                                      border: "none",
                                      color: "var(--accent-rose)",
                                      cursor: "pointer",
                                      fontSize: "0.85rem",
                                      padding: "0.2rem 0.4rem",
                                    }}
                                    title="Remove this filter condition"
                                  >
                                    ✕
                                  </button>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    </div>

                    {/* DIVISION CONNECTOR & OPERAND 2 / DENOMINATOR CANVAS (Only when Ratio structure) */}
                    {isRatioStructure && (
                      <div style={{ marginBottom: "0.85rem" }}>
                        <div style={{ display: "flex", alignItems: "center", justifyContent: "center", margin: "0.5rem 0" }}>
                          <span
                            style={{
                              padding: "0.25rem 0.85rem",
                              background: "rgba(99, 102, 241, 0.2)",
                              border: `1px solid ${theme.palette.primary}`,
                              borderRadius: "var(--radius-full)",
                              fontSize: "0.85rem",
                              fontWeight: 700,
                              color: theme.palette.primary,
                            }}
                          >
                            ÷ (Divided by Denominator)
                          </span>
                        </div>

                        <div
                          style={{
                            padding: "0.85rem",
                            background: "rgba(255,255,255,0.02)",
                            border: `1px solid rgba(255,255,255,0.08)`,
                            borderRadius: "var(--radius-sm)",
                          }}
                        >
                          <div style={{ fontSize: "0.75rem", fontWeight: 700, color: theme.palette.primary, marginBottom: "0.5rem" }}>
                            Denominator (Bottom / Population Base):
                          </div>

                          <div
                            style={{
                              display: "grid",
                              gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                              gap: "0.75rem",
                            }}
                          >
                            {/* Denominator Column */}
                            <div>
                              <label style={{ display: "block", fontSize: "0.75rem", color: theme.palette.textSecondary, marginBottom: "0.25rem", fontWeight: 600 }}>
                                Denominator Source Column:
                              </label>
                              <select
                                value={op2.column || availableColumns[0] || ""}
                                onChange={(e) => {
                                  const col = e.target.value;
                                  handleKpiFieldChange(slot.id, {
                                    operand_2: { ...op2, column: col },
                                  });
                                }}
                                style={{
                                  width: "100%",
                                  padding: "0.45rem 0.65rem",
                                  background: "var(--bg-input)",
                                  border: `1px solid ${theme.palette.border}`,
                                  borderRadius: "var(--radius-sm)",
                                  color: "var(--text-primary)",
                                  fontSize: "0.85rem",
                                }}
                              >
                                {availableColumns.map((c) => (
                                  <option key={c} value={c}>{c}</option>
                                ))}
                              </select>
                            </div>

                            {/* Denominator Operation */}
                            <div>
                              <label style={{ display: "block", fontSize: "0.75rem", color: theme.palette.textSecondary, marginBottom: "0.25rem", fontWeight: 600 }}>
                                Denominator Operation:
                              </label>
                              <select
                                value={op2.operation || "distinct_count"}
                                onChange={(e) => {
                                  const op = e.target.value;
                                  handleKpiFieldChange(slot.id, {
                                    operand_2: { ...op2, operation: op },
                                  });
                                }}
                                style={{
                                  width: "100%",
                                  padding: "0.45rem 0.65rem",
                                  background: "var(--bg-input)",
                                  border: `1px solid ${theme.palette.border}`,
                                  borderRadius: "var(--radius-sm)",
                                  color: "var(--text-primary)",
                                  fontSize: "0.85rem",
                                }}
                              >
                                <option value="distinct_count">DISTINCT COUNT — Unique Entities</option>
                                <option value="count">COUNT — Total Rows</option>
                              </select>
                            </div>
                          </div>

                          {/* Denominator Filter Conditions */}
                          <div style={{ marginTop: "0.75rem" }}>
                            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "0.4rem" }}>
                              <span style={{ fontSize: "0.75rem", fontWeight: 600, color: theme.palette.accent }}>
                                🎯 Denominator Population Filters ({op2.filters?.length || 0}):
                              </span>
                              <button
                                type="button"
                                className="btn btn-secondary"
                                onClick={() => handleAddFilterCondition(slot.id, "operand_2")}
                                style={{ fontSize: "0.75rem", padding: "0.2rem 0.55rem" }}
                              >
                                + Add Denominator Filter
                              </button>
                            </div>

                            {(!op2.filters || op2.filters.length === 0) ? (
                              <div style={{ fontSize: "0.75rem", color: theme.palette.textSecondary, fontStyle: "italic" }}>
                                All population records included (standard headcount denominator).
                              </div>
                            ) : (
                              <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                                {op2.filters.map((flt: any, fltIdx: number) => {
                                  const colVals = columnValuesCache[flt.column] || [];
                                  return (
                                    <div
                                      key={fltIdx}
                                      style={{
                                        display: "flex",
                                        alignItems: "center",
                                        gap: "0.5rem",
                                        background: "rgba(0,0,0,0.2)",
                                        padding: "0.4rem 0.6rem",
                                        borderRadius: "var(--radius-sm)",
                                        flexWrap: "wrap",
                                      }}
                                    >
                                      <select
                                        value={flt.column || availableColumns[0] || ""}
                                        onChange={(e) => handleUpdateFilterCondition(slot.id, "operand_2", fltIdx, "column", e.target.value)}
                                        style={{
                                          padding: "0.35rem 0.5rem",
                                          background: "var(--bg-input)",
                                          border: `1px solid ${theme.palette.border}`,
                                          borderRadius: "var(--radius-sm)",
                                          color: "var(--text-primary)",
                                          fontSize: "0.8rem",
                                        }}
                                      >
                                        {availableColumns.map((c) => (
                                          <option key={c} value={c}>{c}</option>
                                        ))}
                                      </select>

                                      <select
                                        value={flt.operator || "equals"}
                                        onChange={(e) => handleUpdateFilterCondition(slot.id, "operand_2", fltIdx, "operator", e.target.value)}
                                        style={{
                                          padding: "0.35rem 0.5rem",
                                          background: "var(--bg-input)",
                                          border: `1px solid ${theme.palette.border}`,
                                          borderRadius: "var(--radius-sm)",
                                          color: "var(--text-primary)",
                                          fontSize: "0.8rem",
                                        }}
                                      >
                                        <option value="equals">equals (=)</option>
                                        <option value="not_equals">not equals (≠)</option>
                                      </select>

                                      <select
                                        value={flt.value ?? ""}
                                        onChange={(e) => handleUpdateFilterCondition(slot.id, "operand_2", fltIdx, "value", e.target.value)}
                                        style={{
                                          flex: 1,
                                          padding: "0.35rem 0.5rem",
                                          background: "var(--bg-input)",
                                          border: `1px solid ${theme.palette.border}`,
                                          borderRadius: "var(--radius-sm)",
                                          color: "var(--text-primary)",
                                          fontSize: "0.8rem",
                                        }}
                                      >
                                        <option value="">(Select value...)</option>
                                        {colVals.map((v) => (
                                          <option key={v} value={v}>{v}</option>
                                        ))}
                                      </select>

                                      <button
                                        type="button"
                                        onClick={() => handleRemoveFilterCondition(slot.id, "operand_2", fltIdx)}
                                        style={{
                                          background: "transparent",
                                          border: "none",
                                          color: "var(--accent-rose)",
                                          cursor: "pointer",
                                          fontSize: "0.85rem",
                                        }}
                                      >
                                        ✕
                                      </button>
                                    </div>
                                  );
                                })}
                              </div>
                            )}
                          </div>

                          {/* Multiplier */}
                          <div style={{ marginTop: "0.75rem", display: "flex", alignItems: "center", gap: "0.5rem" }}>
                            <span style={{ fontSize: "0.75rem", color: theme.palette.textSecondary, fontWeight: 600 }}>
                              Formula Multiplier:
                            </span>
                            <input
                              type="number"
                              value={slot.multiplier ?? 100}
                              onChange={(e) => handleKpiFieldChange(slot.id, { multiplier: Number(e.target.value) })}
                              style={{
                                width: "80px",
                                padding: "0.35rem 0.5rem",
                                background: "var(--bg-input)",
                                border: `1px solid ${theme.palette.border}`,
                                borderRadius: "var(--radius-sm)",
                                color: "var(--text-primary)",
                                fontSize: "0.85rem",
                              }}
                            />
                            <span style={{ fontSize: "0.8rem", color: theme.palette.textSecondary }}>
                              % (100 for standard percentage rate)
                            </span>
                          </div>
                        </div>
                      </div>
                    )}

                    {/* FORMATTING: UNITS & PRECISION */}
                    <div
                      style={{
                        display: "grid",
                        gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
                        gap: "0.75rem",
                        marginTop: "0.85rem",
                        paddingTop: "0.75rem",
                        borderTop: "1px solid rgba(255,255,255,0.08)",
                      }}
                    >
                      <div>
                        <label style={{ display: "block", fontSize: "0.75rem", color: theme.palette.textSecondary, marginBottom: "0.25rem", fontWeight: 600 }}>
                          Output Unit Display:
                        </label>
                        <select
                          value={slot.units}
                          onChange={(e) => handleKpiFieldChange(slot.id, { units: e.target.value })}
                          style={{
                            width: "100%",
                            padding: "0.45rem 0.5rem",
                            background: "var(--bg-input)",
                            border: `1px solid ${theme.palette.border}`,
                            borderRadius: "var(--radius-sm)",
                            color: "var(--text-primary)",
                            fontSize: "0.85rem",
                          }}
                        >
                          <option value="Employees">Employees (Count)</option>
                          <option value="count">Count (Units)</option>
                          <option value="currency">Currency ($)</option>
                          <option value="percentage">Percentage (%)</option>
                          <option value="number">Plain Number</option>
                        </select>
                      </div>

                      <div>
                        <label style={{ display: "block", fontSize: "0.75rem", color: theme.palette.textSecondary, marginBottom: "0.25rem", fontWeight: 600 }}>
                          Decimal Precision:
                        </label>
                        <select
                          value={slot.precision}
                          onChange={(e) => handleKpiFieldChange(slot.id, { precision: Number(e.target.value) })}
                          style={{
                            width: "100%",
                            padding: "0.45rem 0.5rem",
                            background: "var(--bg-input)",
                            border: `1px solid ${theme.palette.border}`,
                            borderRadius: "var(--radius-sm)",
                            color: "var(--text-primary)",
                            fontSize: "0.85rem",
                          }}
                        >
                          <option value={0}>0 Decimals (e.g. 16)</option>
                          <option value={1}>1 Decimal (e.g. 25.0%)</option>
                          <option value={2}>2 Decimals (e.g. $8,500.00)</option>
                          <option value={3}>3 Decimals</option>
                        </select>
                      </div>
                    </div>

                    {/* LIVE PLAIN-LANGUAGE FORMULA SUMMARY BANNER */}
                    <div
                      style={{
                        marginTop: "0.85rem",
                        padding: "0.6rem 0.85rem",
                        background: "rgba(255,255,255,0.03)",
                        border: "1px dashed rgba(255,255,255,0.15)",
                        borderRadius: "var(--radius-sm)",
                        fontSize: "0.8rem",
                      }}
                    >
                      <span style={{ color: theme.palette.textSecondary, fontWeight: 600 }}>
                        Formula in Plain Language:{" "}
                      </span>
                      <strong style={{ color: theme.palette.primary, fontFamily: "var(--font-mono)" }}>
                        {isRatioStructure
                          ? `(${op1.operation || "distinct_count"} of '${op1.column}'${op1.filters?.length ? ` where ${op1.filters.map((f) => `${f.column} = '${f.value}'`).join(" and ")}` : ""} ÷ ${op2.operation || "distinct_count"} of '${op2.column}'${op2.filters?.length ? ` where ${op2.filters.map((f) => `${f.column} = '${f.value}'`).join(" and ")}` : ""}) × ${slot.multiplier ?? 100}%`
                          : `${op1.operation || slot.chosen_formula || "distinct_count"} of '${op1.column}'${op1.filters?.length ? ` where ${op1.filters.map((f) => `${f.column} = '${f.value}'`).join(" and ")}` : ""}`}
                      </strong>
                    </div>

                    {/* ACTION BAR: PREVIEW & FINAL APPROVAL */}
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        marginTop: "1rem",
                        paddingTop: "0.75rem",
                        borderTop: "1px solid rgba(255,255,255,0.08)",
                        flexWrap: "wrap",
                        gap: "0.75rem",
                      }}
                    >
                      <div style={{ fontSize: "0.8rem", color: theme.palette.textSecondary }}>
                        {slot.status === "validated" ? (
                          <span style={{ color: "var(--accent-emerald)", fontWeight: 600 }}>
                            ✓ Deterministically calculated & approved from active dataset.
                          </span>
                        ) : slot.preview_result ? (
                          <span style={{ color: "var(--accent-amber)" }}>
                            Preview calculated. Click "Approve Final Formula" to authorize.
                          </span>
                        ) : (
                          <span>Configure fields above, preview results, and click Approve to finalize.</span>
                        )}
                      </div>

                      <div style={{ display: "flex", gap: "0.6rem" }}>
                        {/* PREVIEW BUTTON */}
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={() => handlePreviewKpi(slot)}
                          disabled={isPreviewing || isCalculating}
                          style={{
                            padding: "0.45rem 0.95rem",
                            fontSize: "0.8rem",
                            fontWeight: 600,
                            borderColor: "rgba(56, 189, 248, 0.4)",
                            color: "var(--accent-cyan)",
                            background: "rgba(56, 189, 248, 0.08)",
                          }}
                        >
                          {isPreviewing ? "Calculating Preview..." : "👁️ Preview Calculation"}
                        </button>

                        {/* FINAL APPROVE & VALIDATE BUTTON */}
                        <button
                          type="button"
                          className="btn btn-primary"
                          onClick={() => handleApproveAndValidateKpi(slot)}
                          disabled={isCalculating || isPreviewing}
                          style={{
                            padding: "0.45rem 1.1rem",
                            fontSize: "0.8rem",
                            background: "var(--accent-emerald)",
                            fontWeight: 700,
                          }}
                        >
                          {isCalculating ? "Validating..." : "✓ Approve Final Formula"}
                        </button>
                      </div>
                    </div>
                  </div>

                  {/* ------------------------------------------------------------- */}
                  {/* PREVIEW RESULT CARD (CLEARLY FLAGGED AS PREVIEW)              */}
                  {/* ------------------------------------------------------------- */}
                  {slot.preview_result && !slot.validated_result && (
                    <div
                      style={{
                        background: "rgba(56, 189, 248, 0.08)",
                        border: "1px dashed rgba(56, 189, 248, 0.4)",
                        borderRadius: "var(--radius-sm)",
                        padding: "0.85rem 1.15rem",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        flexWrap: "wrap",
                        gap: "0.75rem",
                      }}
                    >
                      <div>
                        <span
                          style={{
                            fontSize: "0.75rem",
                            color: "var(--accent-cyan)",
                            fontWeight: 700,
                            letterSpacing: "0.04em",
                            display: "block",
                          }}
                        >
                          👁️ CALCULATION PREVIEW (UNAPPROVED DRAFT)
                        </span>
                        <div
                          style={{
                            fontSize: "1.85rem",
                            fontWeight: 800,
                            fontFamily: "var(--font-mono)",
                            color: "var(--text-primary)",
                            lineHeight: 1.2,
                            marginTop: "0.2rem",
                          }}
                        >
                          {slot.preview_result.formatted_display}
                        </div>
                        <span style={{ fontSize: "0.75rem", color: theme.palette.textSecondary }}>
                          Matched: {slot.preview_result.matched_rows} records • Total rows: {slot.preview_result.total_dataset_rows} • Preview only
                        </span>
                      </div>

                      <button
                        type="button"
                        className="btn btn-primary"
                        onClick={() => handleApproveAndValidateKpi(slot)}
                        style={{
                          background: "var(--accent-emerald)",
                          fontSize: "0.8rem",
                          fontWeight: 700,
                          padding: "0.4rem 0.95rem",
                        }}
                      >
                        ✓ Looks Good, Approve Formula
                      </button>
                    </div>
                  )}

                  {/* ------------------------------------------------------------- */}
                  {/* DETERMINISTIC VALIDATED RESULT CARD                           */}
                  {/* ------------------------------------------------------------- */}
                  {slot.validated_result && (
                    <div
                      style={{
                        background: "rgba(16, 185, 129, 0.08)",
                        border: "1px solid rgba(16, 185, 129, 0.4)",
                        borderRadius: "var(--radius-sm)",
                        padding: "0.85rem 1.15rem",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        flexWrap: "wrap",
                        gap: "0.75rem",
                      }}
                    >
                      <div>
                        <span
                          style={{
                            fontSize: "0.75rem",
                            color: "var(--accent-emerald)",
                            fontWeight: 700,
                            letterSpacing: "0.04em",
                            display: "block",
                          }}
                        >
                          ✓ DETERMINISTIC VALIDATION COMPLETE — FORMULA APPROVED
                        </span>
                        <div
                          style={{
                            fontSize: "1.9rem",
                            fontWeight: 800,
                            fontFamily: "var(--font-mono)",
                            color: "var(--text-primary)",
                            lineHeight: 1.2,
                            marginTop: "0.2rem",
                          }}
                        >
                          {slot.validated_result.formatted_display}
                        </div>
                        <span style={{ fontSize: "0.75rem", color: theme.palette.textSecondary }}>
                          Formula: {slot.validated_result.plain_language_formula || slot.validated_result.formula} • Verified on working dataset
                        </span>
                      </div>

                      {slot.validated_result.warnings && slot.validated_result.warnings.length > 0 && (
                        <div style={{ fontSize: "0.75rem", color: "var(--accent-amber)", maxWidth: "340px" }}>
                          {slot.validated_result.warnings.map((w, wIdx) => (
                            <div key={wIdx}>ℹ {w}</div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Add KPI Button at bottom */}
          <div style={{ marginTop: "1rem", textAlign: "center" }}>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleAddKpiSlot}
              disabled={kpiSlots.length >= 8}
              style={{
                fontSize: "0.85rem",
                padding: "0.5rem 1.25rem",
                background: "rgba(99, 102, 241, 0.12)",
                borderColor: theme.palette.primary,
                color: theme.palette.primary,
                fontWeight: 600,
              }}
            >
              + Add Another KPI Card ({kpiSlots.length}/8)
            </button>
          </div>

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              marginTop: "1.5rem",
              gap: "0.75rem",
            }}
          >
            <button
              className="btn btn-secondary"
              onClick={() => setActiveStep("identity")}
            >
              ← Back to Identity & Logo
            </button>
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={async () => {
                  await handleSaveDraft();
                  if (onSaveDraftAndExit) onSaveDraftAndExit();
                }}
                style={{
                  borderColor: "rgba(245, 158, 11, 0.4)",
                  color: "#f59e0b",
                  fontWeight: 600,
                }}
                title="Save current KPI progress as draft and return to Home"
              >
                💾 Save Draft & Exit
              </button>
              <button
                className="btn btn-primary"
                onClick={() => setActiveStep("charts")}
                style={{ background: theme.palette.primary }}
              >
                Proceed to Charts & Visualizations →
              </button>
            </div>
          </div>
        </div>
      )}
      {/* ==================================================================== */}
      {/* SECTION B: CHART CONFIGURATION */}
      {/* ==================================================================== */}
      {activeStep === "charts" && (
        <div>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              marginBottom: "1rem",
              flexWrap: "wrap",
              gap: "0.75rem",
            }}
          >
            <div>
              <h3 style={{ fontSize: "1.25rem", fontWeight: 700, margin: 0 }}>
                Section B — AI-Guided Chart Configuration
              </h3>
              <p
                style={{
                  fontSize: "0.85rem",
                  color: theme.palette.textSecondary,
                  margin: "0.25rem 0 0 0",
                }}
              >
                Select analytical fields. The system recommends the optimal visual, generates tailored chart title suggestions, and renders a live SVG preview.
              </p>
            </div>

            <button
              className="btn btn-secondary"
              onClick={handleAddChartSlot}
              disabled={chartSlots.length >= 6}
              style={{ fontSize: "0.8rem", padding: "0.35rem 0.65rem" }}
            >
              + Add Chart Slot ({chartSlots.length}/6)
            </button>
          </div>

          {/* Dynamic Charts List */}
          <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
            {chartSlots.map((chart, index) => {
              const isRecommending = recommendingChartId === chart.id;
              const hasRecommendation = chart.status === "recommended";

              return (
                <div
                  key={chart.id}
                  className="card"
                  style={{
                    padding: "1.25rem 1.5rem",
                    background: theme.palette.cardBg,
                    borderColor: hasRecommendation
                      ? theme.palette.primary
                      : theme.palette.border,
                  }}
                >
                  {/* Slot Header */}
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      marginBottom: "0.75rem",
                      flexWrap: "wrap",
                      gap: "0.5rem",
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
                      <span
                        style={{
                          fontSize: "0.8rem",
                          fontWeight: 700,
                          padding: "0.2rem 0.5rem",
                          borderRadius: "var(--radius-sm)",
                          background: "rgba(255,255,255,0.08)",
                          color: theme.palette.textSecondary,
                        }}
                      >
                        Chart {index + 1}
                      </span>
                      <input
                        type="text"
                        value={chart.title}
                        onChange={(e) =>
                          setChartSlots(
                            chartSlots.map((c) =>
                              c.id === chart.id ? { ...c, title: e.target.value } : c
                            )
                          )
                        }
                        placeholder="Chart Title"
                        style={{
                          background: "transparent",
                          border: "none",
                          borderBottom: `1px dashed ${theme.palette.border}`,
                          color: theme.palette.textPrimary,
                          fontSize: "1.1rem",
                          fontWeight: 600,
                          padding: "0.15rem 0.25rem",
                          outline: "none",
                          width: "300px",
                        }}
                      />
                    </div>

                    <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                      {chartSlots.length > 1 && (
                        <button
                          className="btn-icon"
                          onClick={() => handleRemoveChartSlot(chart.id)}
                          title="Remove Chart Slot"
                          style={{
                            padding: "0.2rem 0.4rem",
                            fontSize: "0.75rem",
                            color: "var(--accent-rose)",
                          }}
                        >
                          ✕
                        </button>
                      )}
                    </div>
                  </div>

                  {/* AI Chart Title Suggestions */}
                  {chart.title_suggestions && chart.title_suggestions.length > 0 && (
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "0.4rem",
                        marginBottom: "0.85rem",
                        flexWrap: "wrap",
                      }}
                    >
                      <span style={{ fontSize: "0.7rem", color: theme.palette.textSecondary }}>
                        AI Title Suggestions:
                      </span>
                      {chart.title_suggestions.map((ts) => {
                        const isCurrent = chart.title === ts;
                        return (
                          <button
                            key={ts}
                            type="button"
                            onClick={() =>
                              setChartSlots(
                                chartSlots.map((c) =>
                                  c.id === chart.id ? { ...c, title: ts } : c
                                )
                              )
                            }
                            style={{
                              padding: "0.15rem 0.5rem",
                              borderRadius: "var(--radius-full)",
                              fontSize: "0.75rem",
                              border: isCurrent
                                ? `1px solid ${theme.palette.primary}`
                                : `1px solid ${theme.palette.border}`,
                              background: isCurrent
                                ? "rgba(99, 102, 241, 0.2)"
                                : "rgba(255,255,255,0.05)",
                              color: isCurrent
                                ? theme.palette.primary
                                : theme.palette.textSecondary,
                              cursor: "pointer",
                              fontWeight: isCurrent ? 600 : 400,
                            }}
                          >
                            {isCurrent ? "✓ " : "+ "}
                            {ts}
                          </button>
                        );
                      })}
                    </div>
                  )}

                  {/* Field Selector (Actual Inspected Columns Only) */}
                  <div style={{ marginBottom: "1rem" }}>
                    <label
                      style={{
                        display: "block",
                        fontSize: "0.8rem",
                        fontWeight: 600,
                        color: theme.palette.textSecondary,
                        marginBottom: "0.4rem",
                      }}
                    >
                      Select Analytical Dimensions & Measures ({chart.selected_fields.length}/3 selected):
                    </label>
                    <div
                      style={{
                        display: "flex",
                        flexWrap: "wrap",
                        gap: "0.4rem",
                        padding: "0.5rem",
                        background: "rgba(0,0,0,0.2)",
                        borderRadius: "var(--radius-sm)",
                      }}
                    >
                      {availableColumns.map((col) => {
                        const isSelected = chart.selected_fields.includes(col);
                        return (
                          <button
                            key={col}
                            type="button"
                            onClick={() => handleToggleChartField(chart.id, col)}
                            style={{
                              padding: "0.3rem 0.65rem",
                              borderRadius: "var(--radius-full)",
                              fontSize: "0.8rem",
                              border: isSelected
                                ? `1px solid ${theme.palette.primary}`
                                : `1px solid ${theme.palette.border}`,
                              background: isSelected
                                ? theme.palette.primary
                                : "rgba(255,255,255,0.04)",
                              color: isSelected ? "#fff" : theme.palette.textSecondary,
                              cursor: "pointer",
                              transition: "var(--transition-fast)",
                            }}
                          >
                            {isSelected ? "✓ " : "+ "}
                            {col}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div style={{ display: "flex", justifyContent: "flex-start", marginBottom: "1rem" }}>
                    <button
                      className="btn btn-primary"
                      onClick={() => handleRecommendChart(chart)}
                      disabled={isRecommending || chart.selected_fields.length === 0}
                      style={{
                        padding: "0.45rem 1rem",
                        fontSize: "0.85rem",
                        background: theme.palette.primary,
                      }}
                    >
                      {isRecommending ? "Analyzing Dataset..." : "Recommend Best Visual"}
                    </button>
                  </div>

                  {/* Recommendation Card & SVG Preview */}
                  {hasRecommendation && (
                    <div
                      style={{
                        display: "grid",
                        gridTemplateColumns: "1fr 1fr",
                        gap: "1.25rem",
                        background: "rgba(0,0,0,0.25)",
                        border: `1px solid ${theme.palette.border}`,
                        borderRadius: "var(--radius-md)",
                        padding: "1.25rem",
                      }}
                    >
                      {/* Left: AI Rationale & Type Picker */}
                      <div>
                        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.75rem", flexWrap: "wrap" }}>
                          <span
                            className="badge"
                            style={{
                              background: theme.palette.primary,
                              color: "#fff",
                              fontSize: "0.75rem",
                              padding: "0.2rem 0.5rem",
                              fontWeight: 600,
                            }}
                          >
                            Recommended: {(chart.recommended_type || "bar").replace(/_/g, " ").toUpperCase()}
                          </span>
                          {chart.analytical_intent && (
                            <span
                              style={{
                                fontSize: "0.7rem",
                                fontWeight: 600,
                                textTransform: "uppercase",
                                letterSpacing: "0.5px",
                                padding: "0.15rem 0.5rem",
                                borderRadius: "var(--radius-full)",
                                background: "rgba(56, 189, 248, 0.15)",
                                color: "#38bdf8",
                                border: "1px solid rgba(56, 189, 248, 0.3)",
                              }}
                            >
                              Objective: {chart.analytical_intent.replace(/_/g, " ")}
                            </span>
                          )}
                        </div>

                        <p
                          style={{
                            fontSize: "0.85rem",
                            color: theme.palette.textSecondary,
                            lineHeight: 1.5,
                            marginBottom: "1rem",
                          }}
                        >
                          {chart.explanation}
                        </p>

                        {/* Power BI-Style Visualizations Palette */}
                        <div style={{ marginBottom: "1rem" }}>
                          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "0.4rem" }}>
                            <label
                              style={{
                                display: "block",
                                fontSize: "0.78rem",
                                fontWeight: 700,
                                color: theme.palette.textPrimary,
                              }}
                            >
                              📊 Visualizations Palette (Click to switch visual):
                            </label>
                            <span style={{ fontSize: "0.7rem", color: theme.palette.textSecondary }}>
                              {Object.keys(chart.previews_by_type || {}).length} visual models ready
                            </span>
                          </div>

                          <div
                            style={{
                              display: "grid",
                              gridTemplateColumns: "repeat(auto-fill, minmax(135px, 1fr))",
                              gap: "0.45rem",
                              background: "rgba(0,0,0,0.18)",
                              padding: "0.5rem",
                              borderRadius: "var(--radius-sm)",
                              border: `1px solid ${theme.palette.border}`,
                              maxHeight: "220px",
                              overflowY: "auto",
                            }}
                          >
                            {[
                              { id: "stacked_100_column", name: "100% Stacked Col", icon: "📶" },
                              { id: "stacked_100_bar", name: "100% Stacked Bar", icon: "💳" },
                              { id: "clustered_column", name: "Clustered Col", icon: "📊" },
                              { id: "clustered_bar", name: "Clustered Bar", icon: "📑" },
                              { id: "donut", name: "Donut Chart", icon: "🍩" },
                              { id: "pie", name: "Pie Chart", icon: "🥧" },
                              { id: "treemap", name: "Treemap", icon: "🗂️" },
                              { id: "heatmap", name: "Matrix Heatmap", icon: "▦" },
                              { id: "column", name: "Column", icon: "🏢" },
                              { id: "bar", name: "Bar", icon: "📄" },
                              { id: "line", name: "Line Chart", icon: "📈" },
                              { id: "area", name: "Area Chart", icon: "📉" },
                              { id: "scatter", name: "Scatter Plot", icon: "🎯" },
                              { id: "histogram", name: "Histogram", icon: "📊" },
                              { id: "funnel", name: "Funnel", icon: "🪜" },
                              { id: "pareto", name: "Pareto (80/20)", icon: "📐" },
                              { id: "table", name: "Table Matrix", icon: "📋" },
                            ].map((vType) => {
                              const isCurrent = (chart.chosen_type || chart.recommended_type) === vType.id;
                              const isRecommended = chart.recommended_type === vType.id;
                              
                              // Intelligent compatibility: only block if physically lacking required field counts or types
                              const selFields = chart.selected_fields || [];
                              const fieldCount = selFields.length;
                              const numColsInChart = selFields.filter((f) => numericColumns.includes(f)).length;
                              
                              let isBlocked = false;
                              let blockedReason = "";
                              if (fieldCount === 0) {
                                isBlocked = true;
                                blockedReason = "Select fields from dataset first";
                              } else if (vType.id === "scatter" && numColsInChart < 2) {
                                isBlocked = true;
                                blockedReason = "Scatter plot requires 2 numeric measures";
                              } else if (vType.id === "histogram" && numColsInChart < 1) {
                                isBlocked = true;
                                blockedReason = "Histogram requires at least 1 numeric measure";
                              } else if (
                                (vType.id === "stacked_100_column" ||
                                  vType.id === "stacked_100_bar" ||
                                  vType.id === "clustered_column" ||
                                  vType.id === "clustered_bar" ||
                                  vType.id === "heatmap") &&
                                fieldCount < 2
                              ) {
                                isBlocked = true;
                                blockedReason = "Requires at least 2 fields for cross-segmentation";
                              }

                              const isAvailable = !isBlocked;

                              return (
                                <button
                                  key={vType.id}
                                  type="button"
                                  onClick={() => handleSelectAlternativeType(chart.id, vType.id)}
                                  disabled={isBlocked}
                                  style={{
                                    display: "flex",
                                    alignItems: "center",
                                    gap: "0.4rem",
                                    padding: "0.35rem 0.5rem",
                                    borderRadius: "var(--radius-sm)",
                                    fontSize: "0.74rem",
                                    border: isCurrent
                                      ? `1.5px solid ${theme.palette.primary}`
                                      : isRecommended
                                      ? "1px solid #f59e0b"
                                      : isAvailable
                                      ? `1px solid ${theme.palette.border}`
                                      : "1px solid rgba(255,255,255,0.05)",
                                    background: isCurrent
                                      ? "rgba(99, 102, 241, 0.28)"
                                      : isRecommended
                                      ? "rgba(245, 158, 11, 0.1)"
                                      : isAvailable
                                      ? "rgba(255,255,255,0.04)"
                                      : "rgba(0,0,0,0.2)",
                                    color: isCurrent
                                      ? theme.palette.primary
                                      : isRecommended
                                      ? "#fbbf24"
                                      : isAvailable
                                      ? theme.palette.textPrimary
                                      : "var(--text-muted)",
                                    cursor: isAvailable ? "pointer" : "not-allowed",
                                    fontWeight: isCurrent ? 700 : isRecommended ? 600 : 400,
                                    textAlign: "left",
                                    position: "relative",
                                    transition: "all 0.15s ease",
                                  }}
                                  title={isRecommended ? "AI Recommended Visual" : isBlocked ? blockedReason : `Click to view ${vType.name} preview`}
                                >
                                  <span style={{ fontSize: "0.95rem" }}>{vType.icon}</span>
                                  <span style={{ flex: 1, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                                    {vType.name}
                                  </span>
                                  {isRecommended && (
                                    <span style={{ fontSize: "0.6rem", color: "#f59e0b", fontWeight: 700 }}>
                                      ★
                                    </span>
                                  )}
                                  {isCurrent && !isRecommended && (
                                    <span style={{ fontSize: "0.65rem", color: theme.palette.primary, fontWeight: 700 }}>
                                      ✓
                                    </span>
                                  )}
                                </button>
                              );
                            })}
                          </div>
                        </div>

                        {/* Field Mappings Spec */}
                        <div
                          style={{
                            fontSize: "0.75rem",
                            color: theme.palette.textSecondary,
                            background: "rgba(255,255,255,0.03)",
                            padding: "0.5rem 0.75rem",
                            borderRadius: "var(--radius-sm)",
                            lineHeight: 1.6,
                          }}
                        >
                          <div>
                            <strong>Dimension / X-Axis:</strong>{" "}
                            {chart.field_mappings?.x_axis || "N/A"}
                          </div>
                          <div>
                            <strong>Measure / Y-Axis:</strong>{" "}
                            {chart.field_mappings?.y_axis || "Count"} ({chart.field_mappings?.aggregation || "sum"})
                          </div>
                          {chart.field_mappings?.series_group && (
                            <div>
                              <strong>Series Segmentation:</strong>{" "}
                              {chart.field_mappings.series_group}
                            </div>
                          )}
                        </div>

                        {/* Business Assumptions & Limitations */}
                        {chart.assumptions_limitations && chart.assumptions_limitations.length > 0 && (
                          <div
                            style={{
                              marginTop: "0.75rem",
                              padding: "0.5rem 0.75rem",
                              borderRadius: "var(--radius-sm)",
                              background: "rgba(245, 158, 11, 0.08)",
                              border: "1px solid rgba(245, 158, 11, 0.25)",
                              fontSize: "0.72rem",
                              color: "#fbbf24",
                            }}
                          >
                            <div style={{ fontWeight: 600, marginBottom: "0.25rem" }}>
                              Analytical Assumptions & Census Notes:
                            </div>
                            <ul style={{ margin: 0, paddingLeft: "1.1rem", lineHeight: 1.4 }}>
                              {chart.assumptions_limitations.map((note, nIdx) => (
                                <li key={nIdx}>{note}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>

                      {/* Right: Actual Aggregated SVG Preview & Format Controls */}
                      <div>
                        <div
                          style={{
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "space-between",
                            marginBottom: "0.5rem",
                          }}
                        >
                          <span
                            style={{
                              fontSize: "0.75rem",
                              fontWeight: 600,
                              color: theme.palette.textSecondary,
                            }}
                          >
                            LIVE AGGREGATED PREVIEW ({theme.name})
                          </span>
                          <span
                            style={{
                              fontSize: "0.7rem",
                              color: theme.palette.textSecondary,
                            }}
                          >
                            {chart.preview_data?.length || 0} data points
                          </span>
                        </div>

                        <div
                          style={{
                            background: "rgba(0,0,0,0.3)",
                            borderRadius: "var(--radius-sm)",
                            padding: "0.5rem",
                            border: `1px solid ${theme.palette.border}`,
                          }}
                        >
                          {renderSvgPreview(chart)}
                        </div>

                        {/* Visual Format & Display Controls Pane */}
                        <div
                          style={{
                            marginTop: "0.75rem",
                            padding: "0.65rem 0.85rem",
                            background: "rgba(0,0,0,0.2)",
                            borderRadius: "var(--radius-sm)",
                            border: `1px solid ${theme.palette.border}`,
                          }}
                        >
                          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "0.4rem" }}>
                            <span style={{ fontSize: "0.72rem", fontWeight: 700, color: theme.palette.textPrimary, textTransform: "uppercase", letterSpacing: "0.5px" }}>
                              ⚙️ Format Visual (Power BI Controls)
                            </span>
                            <span style={{ fontSize: "0.68rem", color: theme.palette.textSecondary }}>
                              Live preview updates
                            </span>
                          </div>

                          <div
                            style={{
                              display: "grid",
                              gridTemplateColumns: "repeat(3, 1fr)",
                              gap: "0.4rem 0.6rem",
                            }}
                          >
                            <label style={{ display: "flex", alignItems: "center", gap: "0.35rem", fontSize: "0.72rem", color: theme.palette.textSecondary, cursor: "pointer" }}>
                              <input
                                type="checkbox"
                                checked={chart.format_options?.show_data_labels ?? true}
                                onChange={(e) => handleUpdateChartFormat(chart.id, { show_data_labels: e.target.checked })}
                              />
                              Data Labels
                            </label>
                            <label style={{ display: "flex", alignItems: "center", gap: "0.35rem", fontSize: "0.72rem", color: theme.palette.textSecondary, cursor: "pointer" }}>
                              <input
                                type="checkbox"
                                checked={chart.format_options?.show_x_axis ?? true}
                                onChange={(e) => handleUpdateChartFormat(chart.id, { show_x_axis: e.target.checked })}
                              />
                              X-Axis
                            </label>
                            <label style={{ display: "flex", alignItems: "center", gap: "0.35rem", fontSize: "0.72rem", color: theme.palette.textSecondary, cursor: "pointer" }}>
                              <input
                                type="checkbox"
                                checked={chart.format_options?.show_y_axis ?? true}
                                onChange={(e) => handleUpdateChartFormat(chart.id, { show_y_axis: e.target.checked })}
                              />
                              Y-Axis
                            </label>
                            <label style={{ display: "flex", alignItems: "center", gap: "0.35rem", fontSize: "0.72rem", color: theme.palette.textSecondary, cursor: "pointer" }}>
                              <input
                                type="checkbox"
                                checked={chart.format_options?.show_gridlines ?? true}
                                onChange={(e) => handleUpdateChartFormat(chart.id, { show_gridlines: e.target.checked })}
                              />
                              Gridlines
                            </label>
                            <label style={{ display: "flex", alignItems: "center", gap: "0.35rem", fontSize: "0.72rem", color: theme.palette.textSecondary, cursor: "pointer" }}>
                              <input
                                type="checkbox"
                                checked={chart.format_options?.show_legend ?? true}
                                onChange={(e) => handleUpdateChartFormat(chart.id, { show_legend: e.target.checked })}
                              />
                              Legend
                            </label>
                            <label style={{ display: "flex", alignItems: "center", gap: "0.35rem", fontSize: "0.72rem", color: theme.palette.textSecondary, cursor: "pointer" }}>
                              <input
                                type="checkbox"
                                checked={chart.format_options?.show_tooltips ?? true}
                                onChange={(e) => handleUpdateChartFormat(chart.id, { show_tooltips: e.target.checked })}
                              />
                              Tooltips
                            </label>
                          </div>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              marginTop: "1.5rem",
              gap: "0.75rem",
            }}
          >
            <button
              className="btn btn-secondary"
              onClick={() => setActiveStep("kpis")}
            >
              ← Back to KPIs
            </button>
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={async () => {
                  await handleSaveDraft();
                  if (onSaveDraftAndExit) onSaveDraftAndExit();
                }}
                style={{
                  borderColor: "rgba(245, 158, 11, 0.4)",
                  color: "#f59e0b",
                  fontWeight: 600,
                }}
                title="Save current charts progress as draft and return to Home"
              >
                💾 Save Draft & Exit
              </button>
              <button
                id="btn-proceed-to-slicers"
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  setActiveStep("slicers");
                  window.scrollTo({ top: 0, behavior: "smooth" });
                }}
                style={{
                  background: theme.palette.primary,
                  padding: "0.6rem 1.4rem",
                  fontWeight: 700,
                  fontSize: "0.95rem",
                  boxShadow: "0 4px 14px rgba(99, 102, 241, 0.3)",
                  cursor: "pointer",
                }}
              >
                Proceed to Slicers & Filters →
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* SECTION C: SLICERS & FILTERS CONFIGURATION */}
      {/* ==================================================================== */}
      {/* ==================================================================== */}
      {/* SECTION C: SLICERS & FILTERS CONFIGURATION */}
      {/* ==================================================================== */}
      {activeStep === "slicers" && (
        <div id="section-c-slicers-container">
          <div
            style={{
              marginBottom: "1.25rem",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "flex-start",
              flexWrap: "wrap",
              gap: "1rem",
            }}
          >
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <span style={{ fontSize: "1.3rem" }}>⚡</span>
                <h3 style={{ fontSize: "1.35rem", fontWeight: 700, margin: 0 }}>
                  Slicers & Interactive Filters
                </h3>
                <span
                  className="badge"
                  style={{
                    fontSize: "0.75rem",
                    padding: "0.25rem 0.65rem",
                    background:
                      selectedSlicers.length >= 2 && selectedSlicers.length <= 4
                        ? "rgba(16, 185, 129, 0.2)"
                        : "rgba(99, 102, 241, 0.2)",
                    color:
                      selectedSlicers.length >= 2 && selectedSlicers.length <= 4
                        ? "var(--accent-emerald)"
                        : "var(--accent-indigo)",
                    fontWeight: 600,
                  }}
                >
                  {selectedSlicers.length} Selected (Recommended: 2–4)
                </span>
              </div>
              <p
                style={{
                  fontSize: "0.85rem",
                  color: theme.palette.textSecondary,
                  margin: "0.35rem 0 0 0",
                  maxWidth: "750px",
                  lineHeight: 1.45,
                }}
              >
                Choose 2 to 4 key business dimensions to filter your dashboard. Selected slicers allow viewers to slice and cross-filter all KPIs and charts in real time.
              </p>
            </div>

            {/* Quick Action Presets */}
            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleSelectTopRecommendedSlicers}
                style={{
                  fontSize: "0.8rem",
                  padding: "0.35rem 0.75rem",
                  borderColor: theme.palette.primary,
                  color: theme.palette.primary,
                  fontWeight: 600,
                }}
                title="Automatically select top 3 recommended business dimensions"
              >
                ✨ Quick Pick Top 3
              </button>
              {selectedSlicers.length > 0 && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={handleClearAllSlicers}
                  style={{
                    fontSize: "0.8rem",
                    padding: "0.35rem 0.65rem",
                    color: theme.palette.textSecondary,
                  }}
                  title="Clear all active slicers"
                >
                  ✕ Clear All
                </button>
              )}
            </div>
          </div>

          {/* 1. RECOMMENDED DIMENSIONS QUICK-PICK PILLS */}
          <div
            className="card"
            style={{
              padding: "1rem 1.25rem",
              background: "rgba(99, 102, 241, 0.05)",
              border: `1px solid ${theme.palette.border}`,
              borderRadius: "var(--radius-md)",
              marginBottom: "1.5rem",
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
              <strong
                style={{
                  fontSize: "0.85rem",
                  textTransform: "uppercase",
                  letterSpacing: "0.05em",
                  color: theme.palette.textSecondary,
                }}
              >
                🎯 Recommended Filter Dimensions (Click to Toggle)
              </strong>
              <span style={{ fontSize: "0.75rem", color: theme.palette.textSecondary }}>
                Click any dimension pill below to add or remove it
              </span>
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.6rem" }}>
              {candidateSlicers
                .filter(
                  (c) =>
                    c &&
                    c.column &&
                    !c.column.toLowerCase().includes("attrition") &&
                    !c.column.toLowerCase().endsWith("id")
                )
                .slice(0, 10)
                .map((cand) => {
                  const isSelected = selectedSlicers.some((s) => s.column === cand.column);
                  const distinctDisplay =
                    cand.cardinality ||
                    cand.distinct_count ||
                    (Array.isArray(cand.options) ? cand.options.length : "");

                  return (
                    <button
                      key={cand.column}
                      type="button"
                      onClick={() => handleToggleSlicer(cand)}
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "0.5rem",
                        padding: "0.45rem 0.85rem",
                        borderRadius: "9999px",
                        fontSize: "0.85rem",
                        fontWeight: isSelected ? 700 : 500,
                        cursor: "pointer",
                        transition: "all 0.15s ease",
                        background: isSelected
                          ? theme.palette.primary
                          : "rgba(255, 255, 255, 0.06)",
                        color: isSelected ? "#FFFFFF" : theme.palette.textPrimary,
                        border: isSelected
                          ? `1px solid ${theme.palette.primary}`
                          : `1px solid ${theme.palette.border}`,
                        boxShadow: isSelected
                          ? "0 2px 8px rgba(99, 102, 241, 0.35)"
                          : "none",
                      }}
                    >
                      <span>{isSelected ? "✓" : "+"}</span>
                      <span>{cand.column}</span>
                      {distinctDisplay && (
                        <span
                          style={{
                            fontSize: "0.7rem",
                            padding: "0.1rem 0.4rem",
                            borderRadius: "9999px",
                            background: isSelected
                              ? "rgba(0,0,0,0.2)"
                              : "rgba(255,255,255,0.08)",
                            color: isSelected ? "#FFFFFF" : theme.palette.textSecondary,
                          }}
                        >
                          {distinctDisplay}
                        </span>
                      )}
                    </button>
                  );
                })}
            </div>
          </div>

          {/* 2. ACTIVE SLICERS CONFIGURATION (SIMPLE & CLEAN) */}
          <div style={{ marginBottom: "1.5rem" }}>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                marginBottom: "0.75rem",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <span style={{ fontSize: "1.1rem" }}>📋</span>
                <h4 style={{ margin: 0, fontSize: "1rem", fontWeight: 700 }}>
                  Active Dashboard Slicers ({selectedSlicers.length})
                </h4>
              </div>
              <span style={{ fontSize: "0.8rem", color: theme.palette.textSecondary }}>
                Choose the display style for each filter on your dashboard
              </span>
            </div>

            {selectedSlicers.length === 0 ? (
              <div
                className="card"
                style={{
                  padding: "2rem",
                  textAlign: "center",
                  background: "rgba(0,0,0,0.2)",
                  border: `1px dashed ${theme.palette.border}`,
                  borderRadius: "var(--radius-md)",
                }}
              >
                <p style={{ margin: 0, color: theme.palette.textSecondary, fontSize: "0.9rem" }}>
                  No slicers selected yet. Click any recommended dimension pill above or select a column below to activate a dashboard filter.
                </p>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={handleSelectTopRecommendedSlicers}
                  style={{
                    marginTop: "0.75rem",
                    fontSize: "0.8rem",
                    background: theme.palette.primary,
                  }}
                >
                  ✨ Select Top 3 Slicers Now
                </button>
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
                {selectedSlicers.map((slicer, idx) => {
                  const candidateInfo = candidateSlicers.find(
                    (c) => c && c.column === slicer.column
                  );
                  const sampleOpts = candidateInfo?.options || [];

                  return (
                    <div
                      key={slicer.column}
                      className="card"
                      style={{
                        padding: "0.9rem 1.25rem",
                        background: theme.palette.cardBg,
                        border: `1px solid ${theme.palette.border}`,
                        borderRadius: "var(--radius-md)",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        flexWrap: "wrap",
                        gap: "1rem",
                        boxShadow: "0 2px 6px rgba(0,0,0,0.15)",
                      }}
                    >
                      {/* Left: Column Name & Sample Values Preview */}
                      <div style={{ minWidth: "220px", flex: "1 1 240px" }}>
                        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                          <span
                            style={{
                              fontSize: "0.8rem",
                              color: theme.palette.textSecondary,
                              fontWeight: 700,
                            }}
                          >
                            #{idx + 1}
                          </span>
                          <strong style={{ fontSize: "0.95rem", color: theme.palette.textPrimary }}>
                            {slicer.column}
                          </strong>
                          <span
                            className="badge"
                            style={{
                              fontSize: "0.65rem",
                              background: "rgba(255,255,255,0.08)",
                              color: theme.palette.textSecondary,
                            }}
                          >
                            {(slicer.field_type || "categorical").toUpperCase()}
                          </span>
                        </div>

                        {/* Sample preview tags */}
                        {Array.isArray(sampleOpts) && sampleOpts.length > 0 && (
                          <div
                            style={{
                              display: "flex",
                              gap: "0.3rem",
                              marginTop: "0.35rem",
                              flexWrap: "wrap",
                            }}
                          >
                            {sampleOpts.slice(0, 4).map((opt: any, oIdx: number) => {
                              const label =
                                typeof opt === "object"
                                  ? opt.value || opt.label || String(opt)
                                  : String(opt);
                              return (
                                <span
                                  key={oIdx}
                                  style={{
                                    fontSize: "0.7rem",
                                    padding: "0.1rem 0.35rem",
                                    borderRadius: "4px",
                                    background: "rgba(255,255,255,0.05)",
                                    color: theme.palette.textSecondary,
                                  }}
                                >
                                  {label}
                                </span>
                              );
                            })}
                            {sampleOpts.length > 4 && (
                              <span
                                style={{
                                  fontSize: "0.7rem",
                                  color: theme.palette.textSecondary,
                                }}
                              >
                                +{sampleOpts.length - 4} more
                              </span>
                            )}
                          </div>
                        )}
                      </div>

                      {/* Right: View Style Selector & Remove Button */}
                      <div
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: "0.75rem",
                          flexWrap: "wrap",
                        }}
                      >
                        <div style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                          <label
                            style={{
                              fontSize: "0.75rem",
                              color: theme.palette.textSecondary,
                              fontWeight: 500,
                            }}
                          >
                            Display Style:
                          </label>
                          <select
                            value={slicer.control_type || "chips"}
                            onChange={(e) =>
                              handleUpdateSlicerConfig(slicer.column, {
                                control_type: e.target.value as any,
                              })
                            }
                            style={{
                              padding: "0.35rem 0.6rem",
                              fontSize: "0.8rem",
                              background: "var(--bg-input)",
                              border: `1px solid ${theme.palette.border}`,
                              color: "var(--text-primary)",
                              borderRadius: "var(--radius-sm)",
                              cursor: "pointer",
                            }}
                          >
                            <option value="chips">🏷️ Pills / Chips (Grid View)</option>
                            <option value="list">📋 List View / Vertical Cards</option>
                            <option value="dropdown">▾ Single Dropdown</option>
                            <option value="multi_select">📑 Multi-Select Dropdown</option>
                            {slicer.field_type === "date" && (
                              <option value="date_range">📅 Date Range Picker</option>
                            )}
                          </select>
                        </div>

                        <button
                          type="button"
                          onClick={() => handleRemoveCustomSlicer(slicer.column)}
                          style={{
                            background: "rgba(244, 63, 94, 0.1)",
                            border: "1px solid rgba(244, 63, 94, 0.3)",
                            color: "var(--accent-rose)",
                            padding: "0.35rem 0.65rem",
                            borderRadius: "var(--radius-sm)",
                            fontSize: "0.75rem",
                            cursor: "pointer",
                            fontWeight: 600,
                          }}
                          title="Remove this slicer filter"
                        >
                          ✕ Remove
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* 3. ADD ANY OTHER COLUMN TOOLBAR */}
          <div
            className="card"
            style={{
              padding: "0.85rem 1.25rem",
              background: "rgba(255, 255, 255, 0.02)",
              border: `1px solid ${theme.palette.border}`,
              borderRadius: "var(--radius-md)",
              marginBottom: "1.5rem",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              flexWrap: "wrap",
              gap: "0.75rem",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
              <span style={{ fontSize: "1rem" }}>➕</span>
              <span style={{ fontSize: "0.85rem", fontWeight: 600 }}>
                Need another column as a slicer?
              </span>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
              <select
                id="custom-slicer-column-select"
                value={customSlicerCol}
                onChange={(e) => setCustomSlicerCol(e.target.value)}
                style={{
                  padding: "0.35rem 0.6rem",
                  fontSize: "0.8rem",
                  background: "var(--bg-input)",
                  border: `1px solid ${theme.palette.border}`,
                  color: "var(--text-primary)",
                  borderRadius: "var(--radius-sm)",
                  minWidth: "180px",
                }}
              >
                <option value="">Choose Column...</option>
                {availableColumns
                  .filter((col) => !selectedSlicers.some((s) => s.column === col))
                  .map((col) => (
                    <option key={col} value={col}>
                      {col}
                    </option>
                  ))}
              </select>

              <select
                id="custom-slicer-control-select"
                value={customSlicerControl}
                onChange={(e) => setCustomSlicerControl(e.target.value as any)}
                style={{
                  padding: "0.35rem 0.6rem",
                  fontSize: "0.8rem",
                  background: "var(--bg-input)",
                  border: `1px solid ${theme.palette.border}`,
                  color: "var(--text-primary)",
                  borderRadius: "var(--radius-sm)",
                }}
              >
                <option value="chips">🏷️ Pills / Chips</option>
                <option value="list">📋 List View</option>
                <option value="dropdown">▾ Single Dropdown</option>
                <option value="multi_select">📑 Multi-Select Dropdown</option>
                <option value="date_range">📅 Date Range</option>
              </select>

              <button
                id="add-custom-slicer-btn"
                type="button"
                className="btn btn-primary"
                onClick={handleAddCustomSlicer}
                disabled={!customSlicerCol}
                style={{
                  padding: "0.35rem 0.85rem",
                  fontSize: "0.8rem",
                  background: customSlicerCol ? theme.palette.primary : "var(--bg-surface)",
                  cursor: customSlicerCol ? "pointer" : "not-allowed",
                  fontWeight: 600,
                }}
              >
                + Add
              </button>
            </div>
          </div>

          {/* 4. NAVIGATION BAR */}
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginTop: "1.75rem",
              gap: "0.75rem",
              flexWrap: "wrap",
            }}
          >
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => {
                setActiveStep("charts");
                window.scrollTo({ top: 0, behavior: "smooth" });
              }}
            >
              ← Back to Charts
            </button>
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={async () => {
                  await handleSaveDraft();
                  if (onSaveDraftAndExit) onSaveDraftAndExit();
                }}
                style={{
                  borderColor: "rgba(245, 158, 11, 0.4)",
                  color: "#f59e0b",
                  fontWeight: 600,
                }}
                title="Save current slicers progress as draft and return to Home"
              >
                💾 Save Draft & Exit
              </button>
              <button
                id="btn-proceed-to-review"
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  setActiveStep("review");
                  window.scrollTo({ top: 0, behavior: "smooth" });
                }}
                style={{
                  background: theme.palette.primary,
                  padding: "0.6rem 1.4rem",
                  fontWeight: 700,
                  fontSize: "0.95rem",
                  boxShadow: "0 4px 14px rgba(99, 102, 241, 0.3)",
                  cursor: "pointer",
                }}
              >
                Proceed to Final Review & Validation →
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* SECTION D: FINAL REVIEW & CONFIRMATION */}
      {/* ==================================================================== */}
      {activeStep === "review" && (
        <div>
          <div style={{ marginBottom: "1.25rem" }}>
            <h3 style={{ fontSize: "1.25rem", fontWeight: 700, margin: 0 }}>
              Section D — Final Review & Integrity Validation
            </h3>
            <p
              style={{
                fontSize: "0.85rem",
                color: theme.palette.textSecondary,
                margin: "0.25rem 0 0 0",
              }}
            >
              Review your configured identity, KPI cards, visual charts, and slicer filters before locking configuration for downstream generation.
            </p>
          </div>

          {/* Validation Status Banner */}
          <div
            className="card"
            style={{
              padding: "1.25rem 1.5rem",
              marginBottom: "1.5rem",
              background: "rgba(16, 185, 129, 0.12)",
              borderColor: "rgba(16, 185, 129, 0.4)",
            }}
          >
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                flexWrap: "wrap",
                gap: "1rem",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "0.85rem" }}>
                <div
                  style={{
                    width: "40px",
                    height: "40px",
                    borderRadius: "50%",
                    background: "rgba(16, 185, 129, 0.25)",
                    color: "var(--accent-emerald)",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontSize: "1.25rem",
                  }}
                >
                  ✓
                </div>
                <div>
                  <h4 style={{ margin: 0, fontSize: "1rem", fontWeight: 700, color: "var(--accent-emerald)" }}>
                    Configuration Approved & Ready for Dashboard Generation
                  </h4>
                  <p
                    style={{
                      margin: "0.2rem 0 0 0",
                      fontSize: "0.85rem",
                      color: theme.palette.textSecondary,
                    }}
                  >
                    All KPI formulas, visual charts, and slicer filters are approved and ready.
                  </p>
                </div>
              </div>

              <div style={{ display: "flex", gap: "0.5rem" }}>
                <button
                  className="btn btn-secondary"
                  onClick={handleSaveDraft}
                  disabled={savingConfig}
                >
                  {savingConfig ? "Saving..." : "Save Draft"}
                </button>
                <button
                  id="confirm-configuration-btn"
                  className="btn btn-primary"
                  onClick={handleConfirmConfiguration}
                  disabled={savingConfig}
                  style={{
                    background: "var(--accent-emerald)",
                    cursor: "pointer",
                    padding: "0.6rem 1.4rem",
                    fontWeight: 700,
                  }}
                >
                  Confirm Configuration
                </button>
              </div>
            </div>
          </div>

          {/* Validation Issues Breakdown */}
          {validationReport?.validation_issues &&
            validationReport.validation_issues.length > 0 && (
              <div
                style={{
                  background: "rgba(0,0,0,0.25)",
                  border: `1px solid ${theme.palette.border}`,
                  borderRadius: "var(--radius-md)",
                  padding: "1rem 1.25rem",
                  marginBottom: "1.5rem",
                }}
              >
                <span
                  style={{
                    display: "block",
                    fontSize: "0.8rem",
                    fontWeight: 700,
                    color: "var(--accent-amber)",
                    marginBottom: "0.5rem",
                  }}
                >
                  Cross-Component Integrity Audit ({validationReport.validation_issues.length} items):
                </span>
                <div style={{ display: "flex", flexDirection: "column", gap: "0.4rem" }}>
                  {validationReport.validation_issues.map((issue, idx) => (
                    <div
                      key={idx}
                      style={{
                        fontSize: "0.8rem",
                        padding: "0.4rem 0.6rem",
                        borderRadius: "var(--radius-sm)",
                        background:
                          issue.severity === "error"
                            ? "rgba(244, 63, 94, 0.1)"
                            : "rgba(245, 158, 11, 0.1)",
                        color:
                          issue.severity === "error"
                            ? "var(--accent-rose)"
                            : "var(--accent-amber)",
                      }}
                    >
                      <strong>[{issue.component.toUpperCase()}]</strong> {issue.message}{" "}
                      {issue.remediation && (
                        <span style={{ color: theme.palette.textSecondary }}>
                          — {issue.remediation}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

          {/* Identity Summary Card */}
          <div
            className="card"
            style={{
              padding: "1.25rem 1.5rem",
              background: theme.palette.cardBg,
              borderColor: theme.palette.border,
              marginBottom: "1.5rem",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              flexWrap: "wrap",
              gap: "1rem",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: "1rem" }}>
              {logo?.has_logo && logo.data_url ? (
                <img
                  src={logo.data_url}
                  alt="Company Logo"
                  style={{
                    maxHeight: "50px",
                    maxWidth: "140px",
                    objectFit: "contain",
                    background: "rgba(255,255,255,0.06)",
                    padding: "4px",
                    borderRadius: "var(--radius-sm)",
                    border: `1px solid ${theme.palette.border}`,
                  }}
                />
              ) : (
                <div
                  style={{
                    width: "44px",
                    height: "44px",
                    borderRadius: "var(--radius-sm)",
                    background: "rgba(255,255,255,0.05)",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontSize: "1.2rem",
                  }}
                >
                  📊
                </div>
              )}
              <div>
                <span style={{ fontSize: "0.75rem", color: theme.palette.textSecondary }}>
                  Dashboard Identity
                </span>
                <h4 style={{ margin: 0, fontSize: "1.2rem", fontWeight: 700 }}>
                  {confirmedTitle}
                </h4>
                <span style={{ fontSize: "0.8rem", color: theme.palette.textSecondary }}>
                  Theme: {theme.name} • Logo: {logo?.has_logo ? logo.filename : "No logo specified"}
                </span>
              </div>
            </div>

            <button
              className="btn btn-secondary"
              onClick={() => setActiveStep("identity")}
              style={{ fontSize: "0.8rem" }}
            >
              Edit Identity & Logo →
            </button>
          </div>

          {/* Configuration Summary Grids */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: "1.25rem",
              marginBottom: "1.5rem",
            }}
          >
            {/* KPI Cards Summary */}
            <div
              className="card"
              style={{
                padding: "1.25rem",
                background: theme.palette.cardBg,
                borderColor: theme.palette.border,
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
                <h4 style={{ margin: 0, fontSize: "0.95rem", fontWeight: 700 }}>
                  Configured KPI Cards ({kpiSlots.length})
                </h4>
                <button
                  className="btn-icon"
                  onClick={() => setActiveStep("kpis")}
                  style={{ fontSize: "0.75rem", color: theme.palette.primary }}
                >
                  Edit KPIs →
                </button>
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
                {kpiSlots.map((k, i) => (
                  <div
                    key={k.id}
                    style={{
                      padding: "0.5rem 0.75rem",
                      borderRadius: "var(--radius-sm)",
                      background: "rgba(0,0,0,0.2)",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      fontSize: "0.85rem",
                    }}
                  >
                    <div>
                      <strong>
                        {i + 1}. {k.kpi_name}
                      </strong>
                      <div
                        style={{
                          fontSize: "0.75rem",
                          color: theme.palette.textSecondary,
                        }}
                      >
                        {k.chosen_formula || k.recommended_formula || "count"} •{" "}
                        {k.validated_result ? k.validated_result.formatted_display : "Not calculated"}
                      </div>
                    </div>
                    <span
                      className="badge"
                      style={{
                        fontSize: "0.7rem",
                        background:
                          k.status === "validated"
                            ? "rgba(16, 185, 129, 0.15)"
                            : "rgba(245, 158, 11, 0.15)",
                        color:
                          k.status === "validated"
                            ? "var(--accent-emerald)"
                            : "var(--accent-amber)",
                      }}
                    >
                      {k.status}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Charts Summary */}
            <div
              className="card"
              style={{
                padding: "1.25rem",
                background: theme.palette.cardBg,
                borderColor: theme.palette.border,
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
                <h4 style={{ margin: 0, fontSize: "0.95rem", fontWeight: 700 }}>
                  Configured Visual Charts ({chartSlots.length})
                </h4>
                <button
                  className="btn-icon"
                  onClick={() => setActiveStep("charts")}
                  style={{ fontSize: "0.75rem", color: theme.palette.primary }}
                >
                  Edit Charts →
                </button>
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
                {chartSlots.map((c, i) => (
                  <div
                    key={c.id}
                    style={{
                      padding: "0.5rem 0.75rem",
                      borderRadius: "var(--radius-sm)",
                      background: "rgba(0,0,0,0.2)",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      fontSize: "0.85rem",
                    }}
                  >
                    <div>
                      <strong>
                        {i + 1}. {c.title}
                      </strong>
                      <div
                        style={{
                          fontSize: "0.75rem",
                          color: theme.palette.textSecondary,
                        }}
                      >
                        Type: {(c.chosen_type || c.recommended_type || "bar").toUpperCase()} • Fields:{" "}
                        {c.selected_fields.join(", ") || "None selected"}
                      </div>
                    </div>
                    <span
                      className="badge"
                      style={{
                        fontSize: "0.7rem",
                        background:
                          c.status === "recommended"
                            ? "rgba(99, 102, 241, 0.15)"
                            : "rgba(255, 255, 255, 0.08)",
                      }}
                    >
                      {c.status}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Slicers Summary Bar */}
          <div
            className="card"
            style={{
              padding: "1.25rem",
              background: theme.palette.cardBg,
              borderColor: theme.palette.border,
              marginBottom: "1.5rem",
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
              <h4 style={{ margin: 0, fontSize: "0.95rem", fontWeight: 700 }}>
                Active Dashboard Slicers ({selectedSlicers.length})
              </h4>
              <button
                className="btn-icon"
                onClick={() => setActiveStep("slicers")}
                style={{ fontSize: "0.75rem", color: theme.palette.primary }}
              >
                Edit Slicers →
              </button>
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
              {selectedSlicers.map((s) => (
                <div
                  key={s.column}
                  style={{
                    padding: "0.35rem 0.65rem",
                    background: "rgba(0,0,0,0.2)",
                    borderRadius: "var(--radius-sm)",
                    border: `1px solid ${theme.palette.border}`,
                    fontSize: "0.8rem",
                  }}
                >
                  <strong>{s.column}</strong> ({s.control_type}) • Nulls: {s.handle_nulls}
                </div>
              ))}
              {selectedSlicers.length === 0 && (
                <span style={{ fontSize: "0.8rem", color: theme.palette.textSecondary }}>
                  No active slicers selected.
                </span>
              )}
            </div>
          </div>

          {/* Confirmation Modal / Banner */}
          {isConfigConfirmed && (
            <div
              className="card"
              style={{
                padding: "2rem",
                textAlign: "center",
                background: "rgba(16, 185, 129, 0.12)",
                border: "2px solid rgba(16, 185, 129, 0.4)",
                borderRadius: "var(--radius-lg)",
                marginBottom: "1.5rem",
              }}
            >
              <div
                style={{
                  width: "56px",
                  height: "56px",
                  borderRadius: "50%",
                  background: "rgba(16, 185, 129, 0.2)",
                  color: "var(--accent-emerald)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: "1.75rem",
                  margin: "0 auto 1rem auto",
                }}
              >
                ✓
              </div>
              <h3 style={{ fontSize: "1.5rem", fontWeight: 700, marginBottom: "0.5rem" }}>
                Milestone 5 Completed — Dashboard Configuration Locked
              </h3>
              <p
                style={{
                  maxWidth: "600px",
                  margin: "0 auto 1.5rem auto",
                  color: theme.palette.textSecondary,
                  fontSize: "0.95rem",
                  lineHeight: 1.5,
                }}
              >
                Your Dashboard Title (<strong>{confirmedTitle}</strong>), {logo?.has_logo ? "Company Logo, " : ""}KPI definitions, analytical charts, and slicer filters have been verified deterministically and saved into the SQLite database for session recovery.
              </p>
              <div
                style={{
                  display: "inline-block",
                  padding: "0.6rem 1rem",
                  background: "rgba(99, 102, 241, 0.1)",
                  border: "1px solid rgba(99, 102, 241, 0.25)",
                  borderRadius: "var(--radius-sm)",
                  fontSize: "0.85rem",
                  color: theme.palette.textSecondary,
                  marginBottom: "1rem",
                }}
              >
                ✓ All components verified deterministically. You are ready to generate the interactive dashboard.
              </div>

              <div>
                <button
                  id="launch-interactive-dashboard-btn"
                  className="btn btn-primary"
                  onClick={() => {
                    if (onLaunchDashboard) {
                      onLaunchDashboard({
                        dataset_id: inspection.dataset_id,
                        theme_id: theme.id,
                        dashboard_title: confirmedTitle || dashboardTitle,
                        logo: logo,
                        kpi_slots: kpiSlots,
                        chart_slots: chartSlots,
                        selected_slicers: selectedSlicers,
                        shared_filter_policy: {
                          description: "All compatible KPI cards and charts respond to selected slicers.",
                          apply_to_kpis: true,
                          apply_to_charts: true,
                        },
                      });
                    }
                  }}
                  style={{
                    background: "var(--accent-emerald)",
                    fontSize: "1.05rem",
                    padding: "0.85rem 2.25rem",
                    fontWeight: 700,
                    boxShadow: "0 4px 16px rgba(16, 185, 129, 0.4)",
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "0.6rem",
                    cursor: "pointer",
                  }}
                >
                  🚀 Launch Interactive AI Dashboard →
                </button>
              </div>
            </div>
          )}

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              gap: "0.75rem",
            }}
          >
            <button
              className="btn btn-secondary"
              onClick={() => setActiveStep("slicers")}
            >
              ← Back to Slicers
            </button>
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={async () => {
                  await handleSaveDraft();
                  if (onSaveDraftAndExit) onSaveDraftAndExit();
                }}
                style={{
                  borderColor: "rgba(245, 158, 11, 0.4)",
                  color: "#f59e0b",
                  fontWeight: 600,
                }}
                title="Save dashboard configuration as draft and return to Home"
              >
                💾 Save Draft & Exit
              </button>
              <button
                className="btn btn-secondary"
                onClick={onReset}
                style={{ color: "var(--accent-rose)" }}
              >
                Start New Session
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
