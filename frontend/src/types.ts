/**
 * TypeScript types for Auth, Workspaces, Data Ingestion, Quality Profiling, and Dashboards.
 */

export interface AuthUser {
  id: string;
  email: string;
  username: string;
  full_name: string;
  plan_tier: string;
  role?: "user" | "admin";
}

export interface AdminMetricsSummary {
  total_accounts: number;
  active_accounts: number;
  logged_in_users: number;
  total_logins: number;
  signups_last_24h: number;
  signups_last_7d: number;
  active_users_last_24h: number;
  active_users_last_7d: number;
  users_who_uploaded: number;
  total_datasets_uploaded: number;
  csv_uploads: number;
  xlsx_uploads: number;
  uploads_last_7d: number;
  users_who_cleaned: number;
  datasets_cleaned: number;
  total_cleaning_operations: number;
  users_with_dashboards: number;
  total_completed_dashboards: number;
  total_in_progress_drafts: number;
  total_dashboard_configs: number;
  total_feedback_submissions: number;
}

export interface AdminDailyTrendPoint {
  date: string;
  signups: number;
  uploads: number;
  dashboards: number;
}

export interface AdminMetricsResponse {
  generated_at: string;
  summary: AdminMetricsSummary;
  daily_trend: AdminDailyTrendPoint[];
}

export interface AuthWorkspace {
  id: string;
  name: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: AuthUser;
  workspace: AuthWorkspace;
}

export interface ColumnMetric {
  name: string;
  type: string;
  null_count: number;
  null_percentage: number;
}

export interface HeaderMetadata {
  column_index: number;
  original_name: string;
  canonical_name: string;
  was_renamed: boolean;
}

export interface QualityWarning {
  level: "warning" | "info" | "error";
  category: string;
  message: string;
  suggested_action: string;
}

export interface CleaningAction {
  action: string;
  label: string;
  params: Record<string, any>;
  is_destructive: boolean;
  impact_explanation?: string;
}

export interface QualityIssue {
  id: string;
  category: string;
  title: string;
  severity: "confirmed_issue" | "potential_anomaly";
  affected_column: string | null;
  affected_count: number;
  detection_rule: string;
  limitations: string;
  description: string;
  why_it_matters?: string;
  examples?: string[];
  recommended_actions: CleaningAction[];
}

export type IssueStatus = "pending" | "resolved" | "skipped" | "rejected";

export interface CleaningPreviewResponse {
  action: string;
  affected_row_count: number;
  rows_unchanged?: number;
  summary: string;
  rows_before: number;
  rows_after: number;
  preview_before: Record<string, any>[];
  preview_after: Record<string, any>[];
}

export interface OperationHistoryItem {
  op_id: string;
  dataset_id: string;
  state_from: number;
  state_to: number;
  status: string;
  action: string | null;
  parameters: string | null;
  affected_rows: number | null;
  summary: string | null;
  created_at: string;
  before_hash: string;
  expected_after_hash: string | null;
}

export interface ComplexityProfile {
  recommended_mode: "standard" | "advanced";
  active_mode: "standard" | "advanced";
  mode_source?: "auto" | "manual";
  score: number;
  reasons: string[];
  signals?: Record<string, any>;
}

export interface InspectionResponse {
  dataset_id: string;
  dataset_name: string;
  original_filename: string;
  original_hash: string;
  working_hash: string;
  logical_fingerprint: string;
  state_index?: number;
  epoch_index?: number;
  row_count: number;
  column_count: number;
  columns: ColumnMetric[];
  duplicate_rows_count: number;
  header_metadata: HeaderMetadata[];
  quality_warnings: QualityWarning[];
  sample_rows: Record<string, any>[];
  operation_summary?: string;
  affected_row_count?: number;
  undo_info?: Record<string, any>;
  analysis_mode?: "standard" | "advanced";
  complexity_profile?: ComplexityProfile;
  available_sheets?: string[];
  selected_sheet?: string | null;
  ingestion_meta?: Record<string, any>;
  quality_profile?: QualityProfileResponse;
}

export interface QualityProfileResponse {
  dataset_id: string;
  issues: QualityIssue[];
  candidate_key_columns?: string[];
  selected_key_column?: string | null;
  checks_performed: string[];
  checks_not_performed: string[];
  limitations: string[];
}

export interface ApiErrorResponse {
  detail: string;
}

export interface DashboardTheme {
  id: string;
  name: string;
  tagline: string;
  description: string;
  bestFor: string;
  palette: {
    bg: string;
    cardBg: string;
    border: string;
    primary: string;
    secondary: string;
    accent: string;
    textPrimary: string;
    textSecondary: string;
    chartColors: string[];
  };
}

export interface DashboardLogo {
  has_logo: boolean;
  filename?: string;
  logo_url?: string;
  data_url?: string;
}

export interface KpiFilterCondition {
  column: string;
  operator: string;
  value?: any;
  values?: any[];
  logic?: string;
}

export interface KpiOperandConfig {
  source_table?: string;
  column: string;
  operation: string;
  filters: KpiFilterCondition[];
}

export interface KpiCandidateApproach {
  id: string;
  title: string;
  description: string;
  formula_structure: "simple_aggregation" | "ratio_percentage" | string;
  operand_1: KpiOperandConfig;
  operand_2?: KpiOperandConfig;
  multiplier?: number;
  units?: string;
  precision?: number;
}

export interface KpiSlotConfig {
  id: string;
  kpi_name: string;
  query: string;
  status: "draft" | "needs_clarification" | "awaiting_approval" | "approved" | "validated" | "blocked";
  interpretation?: string;
  recommended_formula?: string;
  chosen_formula?: string;
  formula_structure?: "simple_aggregation" | "ratio_percentage" | string;
  operand_1?: KpiOperandConfig;
  operand_2?: KpiOperandConfig | null;
  multiplier?: number;
  plain_language_formula?: string;
  ai_discovery_summary?: string;
  candidate_approaches?: KpiCandidateApproach[];
  formula_options?: string[];
  field_mappings: Record<string, any>;
  filters: KpiFilterCondition[];
  units: string;
  precision: number;
  approved: boolean;
  clarification_questions?: string[];
  candidate_denominators?: Array<{ id: string; label: string; description: string }>;
  selected_denominator?: string;
  known_limitations?: string[];
  grain_context?: string;
  display_name_suggestions?: string[];
  guided_hints?: {
    step1_type?: string;
    step2_measure?: string;
    step3_filter?: string;
    suggested_column?: string;
    suggested_operation?: string;
    suggested_filters?: KpiFilterCondition[];
    recommended_is_ratio?: boolean;
    has_filter_hint?: boolean;
  };
  preview_result?: {
    status: string;
    is_preview: boolean;
    raw_value: number;
    formatted_display: string;
    plain_language_formula?: string;
    calculation_timestamp?: string;
    matched_rows?: number;
    total_dataset_rows?: number;
    warnings: string[];
  } | null;
  validated_result?: {
    status: string;
    raw_value: number;
    formatted_display: string;
    formula: string;
    plain_language_formula?: string;
    field_mappings: Record<string, any>;
    calculation_timestamp: string;
    matched_rows?: number;
    total_dataset_rows?: number;
    warnings: string[];
    grain_note?: string;
  } | null;
}

export interface ChartFormatOptions {
  show_data_labels?: boolean;
  show_x_axis?: boolean;
  show_y_axis?: boolean;
  show_gridlines?: boolean;
  show_legend?: boolean;
  show_tooltips?: boolean;
  show_annotations?: boolean;
  number_scale?: "full" | "auto" | "indian" | "thousands" | "lakhs" | "crores" | "millions";
}

export interface ChartSlotConfig {
  id: string;
  title: string;
  selected_fields: string[];
  status: "draft" | "recommended" | "validated";
  recommended_type?: string;
  chosen_type?: string;
  alternative_types?: string[];
  all_compatible_types?: string[];
  explanation?: string;
  title_suggestions?: string[];
  field_mappings?: {
    x_axis?: string;
    y_axis?: string;
    series_group?: string;
    aggregation?: string;
  };
  preview_data?: Array<Record<string, any>>;
  previews_by_type?: Record<string, Array<Record<string, any>>>;
  analytical_intent?: string;
  assumptions_limitations?: string[];
  format_options?: ChartFormatOptions;
}

export interface SlicerCandidate {
  column: string;
  field_type: "categorical" | "date" | "boolean";
  distinct_count?: number;
  cardinality?: number;
  is_recommended?: boolean;
  options?: any[];
  date_min?: string | null;
  date_max?: string | null;
  has_nulls?: boolean;
  null_count?: number;
  recommended_control: "chips" | "list" | "multi_select" | "date_range" | "dropdown";
}

export interface SlicerConfig {
  column: string;
  field_type: string;
  control_type: "chips" | "list" | "multi_select" | "date_range" | "dropdown";
  handle_nulls: "exclude" | "include_blank";
  default_selection: "all" | "first";
  selected_values?: string[];
}

export interface ValidationIssue {
  severity: "error" | "warning" | "info";
  component: string;
  message: string;
  remediation?: string;
}

export interface ValidationReport {
  status: "ready" | "needs_clarification" | "blocked";
  is_ready_for_generation: boolean;
  validation_issues: ValidationIssue[];
  kpi_count: number;
  chart_count: number;
  slicer_count: number;
  validated_at: string;
}

export interface LayoutSettings {
  kpi_columns: number;
  chart_columns: number;
  logo_position: "left" | "center" | "right";
  header_alignment: "left" | "center";
  density: "compact" | "comfortable";
  heading_size: "normal" | "large" | "extra_large";
  slicers_position: "top" | "sidebar";
}

export interface DashboardConfigState {
  dataset_id: string;
  theme_id: string;
  dashboard_title: string;
  logo?: DashboardLogo | null;
  kpi_slots: KpiSlotConfig[];
  chart_slots: ChartSlotConfig[];
  selected_slicers: SlicerConfig[];
  shared_filter_policy?: {
    description: string;
    apply_to_kpis: boolean;
    apply_to_charts: boolean;
  };
  layout_settings?: LayoutSettings;
}

export interface ActiveFilter {
  column: string;
  value: any;
  operator?: string;
}

export interface DashboardCrossFilterResponse {
  status: string;
  total_rows: number;
  filtered_rows: number;
  filter_percentage: number;
  is_empty_slice: boolean;
  applied_filters: ActiveFilter[];
  filter_summaries: string[];
  kpi_slots: KpiSlotConfig[];
  chart_slots: ChartSlotConfig[];
  reconciled_at: string;
}

export interface EditorInterpretResponse {
  status: string;
  prompt: string;
  change_type: string;
  diff_summary: string[];
  proposed_config: DashboardConfigState;
  requires_approval: boolean;
}

export interface ReportKpiSnapshot {
  name: string;
  value: string;
  formula: string;
  grain_note?: string;
  warnings?: string[];
}

export interface ReportKeyFinding {
  chart_title: string;
  dimension: string;
  top_category: string;
  top_value: number;
  top_percentage: number;
  bottom_category: string;
  bottom_value: number;
  total_categories_analyzed: number;
  summary: string;
}

export interface AnalysisReport {
  report_id: string;
  title: string;
  context_description: string;
  scope: "filtered" | "full";
  generated_date: string;
  theme_name: string;
  executive_summary: string;
  kpi_snapshots: ReportKpiSnapshot[];
  key_findings: ReportKeyFinding[];
  business_implications: string[];
  recommended_actions: string[];
  methodology_and_limitations: string[];
  total_records_analyzed: number;
}


export interface MetadataProfileResponse {
  dataset_id: string;
  row_count: number;
  column_count: number;
  grain_description: string;
  observed_facts: {
    columns: Array<{
      name: string;
      dtype: string;
      null_count: number;
      null_percentage: number;
      distinct_count: number;
      is_unique: boolean;
      is_numeric: boolean;
      is_datetime: boolean;
      sample_values: any[];
      stats?: { min: number; max: number; mean: number; median: number };
    }>;
  };
  candidate_interpretations: {
    entity_keys: Array<{ column: string; is_unique: boolean; distinct_count: number; grain_note: string }>;
    status_fields: Array<{ column: string; distinct_values: string[]; distinct_count: number; is_binary: boolean }>;
    measures: Array<{ column: string; unit_guess: string; mean: number }>;
    temporal_fields: Array<{ column: string; is_date: boolean }>;
    dimensions: Array<{ column: string; distinct_count: number }>;
  };
  known_limitations: string[];
}

export interface SavedProject {
  project_id: string;
  name: string;
  dataset_id: string;
  original_filename?: string;
  stage: "inspection" | "theme_selection" | "dashboard_config" | "dashboard_runtime";
  config_substep?: "identity" | "kpis" | "charts" | "slicers" | "review";
  status: "draft" | "completed";
  theme_id?: string;
  row_count: number;
  column_count: number;
  created_at: string;
  updated_at: string;
  inspection_data?: InspectionResponse;
  dashboard_config?: DashboardConfigState;
}

export interface RecentProjectsResponse {
  projects: SavedProject[];
  total: number;
}

// -----------------------------------------------------------------------------
// Interactive 3D Chart Explorer, Chart Story & Universal Hidden Insights Types
// -----------------------------------------------------------------------------

export interface ChartStoryHighlight {
  label: string;
  value: string;
  detail: string;
}

export interface GroupComparisonItem {
  category: string;
  value: number;
  formatted_value: string;
  pct_of_total: number;
  variance_from_mean_pct: number;
}

export interface ChartStoryResponse {
  metric_label: string;
  dimension_label: string;
  summary: string;
  highlights: ChartStoryHighlight[];
  narrative_paragraphs: string[];
  group_comparisons: GroupComparisonItem[];
  limitations: string[];
}

export interface ThreeDNode {
  id: string;
  category: string;
  series: string;
  value: number;
  formatted_value: string;
  pct: number;
  color: string;
  position?: { x: number; y: number; z: number };
  dimensions?: { width: number; height: number; depth: number };
  start_angle?: number;
  end_angle?: number;
  height?: number;
  radius?: number;
  inner_radius?: number;
}

export interface ThreeDModelData {
  model_type?: string;
  nodes: ThreeDNode[];
  axes: {
    x_label: string;
    y_label: string;
    z_label: string;
  };
  grid: { width: number; depth: number };
  camera_position: { x: number; y: number; z: number };
  look_at: { x: number; y: number; z: number };
}

export interface ThreeDCapability {
  supports_3d: boolean;
  mode: "3d" | "expanded_2d";
  reason: string;
  fallback_type: "expanded_2d";
  model_type: string | null;
  three_d_data: ThreeDModelData | null;
}

export interface MitigationStrategy {
  recommended_action: string;
  action_steps: string[];
  potential_benefit: string;
}

export interface HiddenInsightCard {
  id: string;
  technique: string;
  badge_color: string;
  headline: string;
  evidence: string;
  interpretation: string;
  limitations: string;
  mitigation_strategy?: MitigationStrategy;
  exploration_data?: {
    type: "bar_comparison" | "correlation_scatter";
    title: string;
    metric_label?: string;
    x_label?: string;
    y_label?: string;
    items: Array<{
      label?: string;
      metric?: number;
      formatted?: string;
      count?: number;
      x?: number;
      y?: number;
    }>;
  };
}

export interface ChartExplorerResponse {
  status: string;
  chart_id: string;
  chart_title: string;
  selected_fields: string[];
  total_dataset_rows: number;
  analyzed_slice_rows: number;
  slice_percentage: number;
  active_filters: any[];
  filter_summaries: string[];
  chart_story: ChartStoryResponse;
  three_d_capability: ThreeDCapability;
  hidden_insights: HiddenInsightCard[];
  has_insights: boolean;
  empty_explanation?: string | null;
  analyzed_at: string;
}



