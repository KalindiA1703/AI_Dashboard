import { useState, useEffect } from "react";
import type {
  ChartSlotConfig,
  DashboardTheme,
  ActiveFilter,
  ChartExplorerResponse,
  HiddenInsightCard,
} from "../types";
import { ThreeDChartCanvas } from "./ThreeDChartCanvas";
import { ChartPreviewRenderer } from "./ChartPreviewRenderer";
import { apiFetch } from "../config/api";

interface ChartExplorerModalProps {
  datasetId: string;
  chart: ChartSlotConfig;
  activeFilters: ActiveFilter[];
  theme: DashboardTheme;
  isOpen: boolean;
  onClose: () => void;
}

export function ChartExplorerModal({
  datasetId,
  chart,
  activeFilters,
  theme,
  isOpen,
  onClose,
}: ChartExplorerModalProps) {
  const [data, setData] = useState<ChartExplorerResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // View Mode: "3d" or "2d"
  const [viewMode, setViewMode] = useState<"3d" | "2d">("3d");

  // Track expanded insight drilldowns (set of insight IDs)
  const [expandedInsights, setExpandedInsights] = useState<Record<string, boolean>>({});

  const toggleInsightExploration = (id: string) => {
    setExpandedInsights((prev) => ({
      ...prev,
      [id]: !prev[id],
    }));
  };

  // Keyboard accessibility: Escape closes modal
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && isOpen) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  // Lock body scroll when modal is open
  useEffect(() => {
    if (isOpen) {
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = "";
    }
    return () => {
      document.body.style.overflow = "";
    };
  }, [isOpen]);

  // Fetch exploration analysis on mount or chart/filter change
  useEffect(() => {
    if (!isOpen) return;

    let isMounted = true;
    setIsLoading(true);
    setError(null);

    const controller = new AbortController();

    apiFetch(`/api/datasets/${datasetId}/charts/explore`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        chart: chart,
        active_filters: activeFilters,
        theme_colors: theme.palette.chartColors,
      }),
      signal: controller.signal,
    })
      .then((res) => {
        if (!res.ok) {
          throw new Error(`Exploration failed: HTTP ${res.status}`);
        }
        return res.json();
      })
      .then((resData: ChartExplorerResponse) => {
        if (isMounted) {
          setData(resData);
          // If 3D is not supported, automatically set viewMode to 2d
          if (!resData.three_d_capability?.supports_3d) {
            setViewMode("2d");
          } else {
            setViewMode("3d");
          }
          setIsLoading(false);
        }
      })
      .catch((err) => {
        if (isMounted && err.name !== "AbortError") {
          setError(err.message || "Failed to analyze chart and dataset.");
          setIsLoading(false);
        }
      });

    return () => {
      isMounted = false;
      controller.abort();
    };
  }, [isOpen, datasetId, chart, activeFilters, theme.palette.chartColors]);

  if (!isOpen) return null;

  const supports3d = data?.three_d_capability?.supports_3d ?? false;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="chart-explorer-title"
      className="modal-backdrop-responsive"
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 9999,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "1.5rem",
        background: "rgba(10, 15, 30, 0.82)",
        backdropFilter: "blur(14px)",
        WebkitBackdropFilter: "blur(14px)",
        animation: "fadeIn 0.2s ease-out",
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        className="card modal-card-responsive"
        style={{
          width: "95vw",
          maxWidth: "1640px",
          maxHeight: "92vh",
          display: "flex",
          flexDirection: "column",
          background: theme.palette.cardBg === "#ffffff" ? "#ffffff" : "#0d1527",
          borderColor: "rgba(99, 102, 241, 0.35)",
          boxShadow: "0 25px 60px -15px rgba(0, 0, 0, 0.7), 0 0 35px rgba(99, 102, 241, 0.15)",
          borderRadius: "16px",
          overflow: "hidden",
        }}
      >
        {/* ------------------------------------------------------------------ */}
        {/* HEADER */}
        {/* ------------------------------------------------------------------ */}
        <div
          style={{
            padding: "1.25rem 1.75rem",
            borderBottom: `1px solid ${theme.palette.border}`,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: "1rem",
            background: theme.palette.cardBg === "#ffffff" ? "#f8fafc" : "#091020",
          }}
        >
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "4px" }}>
              <span style={{ fontSize: "1.4rem" }}>🪐</span>
              <h2
                id="chart-explorer-title"
                style={{
                  margin: 0,
                  fontSize: "1.25rem",
                  fontWeight: 700,
                  color: theme.palette.textPrimary,
                  letterSpacing: "-0.01em",
                }}
              >
                {chart.title}
              </h2>
              <span
                style={{
                  fontSize: "0.72rem",
                  padding: "3px 8px",
                  borderRadius: "6px",
                  fontWeight: 600,
                  background: "rgba(99, 102, 241, 0.15)",
                  color: "#818cf8",
                  border: "1px solid rgba(99, 102, 241, 0.3)",
                }}
              >
                Interactive 3D Explorer
              </span>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: "12px", fontSize: "0.8rem", color: theme.palette.textSecondary }}>
              <span>
                <strong>Dimension:</strong> {chart.selected_fields.join(", ") || "Selected fields"}
              </span>
              {activeFilters.length > 0 && (
                <>
                  <span>•</span>
                  <span style={{ color: "#38bdf8" }}>
                    ⚡ {activeFilters.length} Active Dashboard Filter{activeFilters.length > 1 ? "s" : ""} Applied
                  </span>
                </>
              )}
              {data && (
                <>
                  <span>•</span>
                  <span>
                    <strong>Records:</strong> {data.analyzed_slice_rows.toLocaleString()} of {data.total_dataset_rows.toLocaleString()} ({data.slice_percentage}%)
                  </span>
                </>
              )}
            </div>
          </div>

          {/* Controls: 3D/2D Switcher & Close */}
          <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                background: "rgba(15, 23, 42, 0.6)",
                borderRadius: "8px",
                padding: "3px",
                border: "1px solid rgba(255, 255, 255, 0.08)",
              }}
            >
              <button
                type="button"
                onClick={() => setViewMode("3d")}
                disabled={!supports3d}
                style={{
                  padding: "5px 12px",
                  fontSize: "0.75rem",
                  fontWeight: 600,
                  borderRadius: "6px",
                  border: "none",
                  cursor: supports3d ? "pointer" : "not-allowed",
                  background: viewMode === "3d" ? "var(--accent-indigo, #6366f1)" : "transparent",
                  color: viewMode === "3d" ? "#ffffff" : supports3d ? "#94a3b8" : "#475569",
                  opacity: supports3d ? 1 : 0.6,
                  transition: "all 0.15s ease",
                }}
                title={supports3d ? "Switch to interactive 3D WebGL view" : "3D is not suitable for this chart type"}
              >
                🧊 3D View
              </button>
              <button
                type="button"
                onClick={() => setViewMode("2d")}
                style={{
                  padding: "5px 12px",
                  fontSize: "0.75rem",
                  fontWeight: 600,
                  borderRadius: "6px",
                  border: "none",
                  cursor: "pointer",
                  background: viewMode === "2d" ? "var(--accent-indigo, #6366f1)" : "transparent",
                  color: viewMode === "2d" ? "#ffffff" : "#94a3b8",
                  transition: "all 0.15s ease",
                }}
              >
                📊 Expanded 2D
              </button>
            </div>

            <button
              onClick={onClose}
              aria-label="Close Explorer"
              style={{
                background: "rgba(255, 255, 255, 0.06)",
                border: `1px solid ${theme.palette.border}`,
                color: theme.palette.textSecondary,
                width: "36px",
                height: "36px",
                borderRadius: "50%",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: "1.1rem",
                cursor: "pointer",
                transition: "all 0.15s ease",
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.color = "#ffffff";
                e.currentTarget.style.background = "rgba(239, 68, 68, 0.25)";
                e.currentTarget.style.borderColor = "rgba(239, 68, 68, 0.5)";
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.color = theme.palette.textSecondary;
                e.currentTarget.style.background = "rgba(255, 255, 255, 0.06)";
                e.currentTarget.style.borderColor = theme.palette.border;
              }}
              title="Close Explorer (Esc)"
            >
              ✕
            </button>
          </div>
        </div>

        {/* ------------------------------------------------------------------ */}
        {/* MAIN SCROLLABLE CONTENT BODY */}
        {/* ------------------------------------------------------------------ */}
        <div
          style={{
            padding: "1.75rem",
            overflowY: "auto",
            display: "flex",
            flexDirection: "column",
            gap: "1.75rem",
          }}
        >
          {/* Loading State */}
          {isLoading && (
            <div
              style={{
                padding: "4rem 2rem",
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "center",
                gap: "1.25rem",
                color: theme.palette.textSecondary,
              }}
            >
              <div
                style={{
                  width: "44px",
                  height: "44px",
                  border: "3px solid rgba(99, 102, 241, 0.2)",
                  borderTopColor: "var(--accent-indigo, #6366f1)",
                  borderRadius: "50%",
                  animation: "spin 0.8s linear infinite",
                }}
              />
              <div style={{ textAlign: "center" }}>
                <h4 style={{ margin: "0 0 6px 0", color: theme.palette.textPrimary, fontSize: "1.05rem" }}>
                  Analyzing Chart & Discovering Hidden Insights...
                </h4>
                <p style={{ margin: 0, fontSize: "0.85rem", color: theme.palette.textSecondary }}>
                  Profiling dataset columns • Computing 3D coordinates • Calculating statistical evidence
                </p>
              </div>
            </div>
          )}

          {/* Error State */}
          {!isLoading && error && (
            <div
              style={{
                padding: "2.5rem",
                borderRadius: "12px",
                background: "rgba(239, 68, 68, 0.1)",
                border: "1px solid rgba(239, 68, 68, 0.3)",
                color: "#f87171",
                textAlign: "center",
              }}
            >
              <span style={{ fontSize: "2rem", display: "block", marginBottom: "0.75rem" }}>⚠️</span>
              <h4 style={{ margin: "0 0 8px 0", fontSize: "1.1rem" }}>Exploration Analysis Failed</h4>
              <p style={{ margin: "0 0 1.25rem 0", fontSize: "0.9rem", color: "#cbd5e1" }}>{error}</p>
              <button
                className="btn btn-secondary"
                onClick={onClose}
                style={{ padding: "0.5rem 1.25rem" }}
              >
                Return to Dashboard
              </button>
            </div>
          )}

          {/* Loaded Content */}
          {!isLoading && data && (
            <>
              {/* Quick Jump Navigation Pill Bar */}
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  flexWrap: "wrap",
                  gap: "8px",
                  padding: "4px 0 8px 0",
                  borderBottom: `1px solid ${theme.palette.border}`,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                  <button
                    type="button"
                    onClick={() => {
                      document.getElementById("section-visualization")?.scrollIntoView({ behavior: "smooth" });
                    }}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: "5px",
                      padding: "5px 12px",
                      borderRadius: "7px",
                      fontSize: "0.76rem",
                      fontWeight: 600,
                      cursor: "pointer",
                      color: "#c7d2fe",
                      background: "rgba(99, 102, 241, 0.15)",
                      border: "1px solid rgba(99, 102, 241, 0.35)",
                      transition: "all 0.15s ease",
                    }}
                  >
                    <span>🧊</span>
                    <span>{viewMode === "3d" ? "3D Visualization" : "2D Chart View"}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      document.getElementById("section-chart-story")?.scrollIntoView({ behavior: "smooth" });
                    }}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: "5px",
                      padding: "5px 12px",
                      borderRadius: "7px",
                      fontSize: "0.76rem",
                      fontWeight: 600,
                      cursor: "pointer",
                      color: "#cbd5e1",
                      background: "rgba(255, 255, 255, 0.05)",
                      border: "1px solid rgba(255, 255, 255, 0.1)",
                      transition: "all 0.15s ease",
                    }}
                  >
                    <span>📖</span>
                    <span>Chart Story & Metrics</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      document.getElementById("section-hidden-insights")?.scrollIntoView({ behavior: "smooth" });
                    }}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: "5px",
                      padding: "5px 12px",
                      borderRadius: "7px",
                      fontSize: "0.76rem",
                      fontWeight: 600,
                      cursor: "pointer",
                      color: "#38bdf8",
                      background: "rgba(56, 189, 248, 0.12)",
                      border: "1px solid rgba(56, 189, 248, 0.3)",
                      transition: "all 0.15s ease",
                    }}
                  >
                    <span>🔍</span>
                    <span>Universal Hidden Insights ({data.hidden_insights?.length || 0})</span>
                  </button>
                </div>
                <div style={{ fontSize: "0.74rem", color: theme.palette.textSecondary }}>
                  Scroll down or use quick jump buttons to view detailed analytics
                </div>
              </div>

              {/* 1. VISUALIZATION STAGE */}
              <div
                id="section-visualization"
                style={{
                  display: "flex",
                  flexDirection: "column",
                  gap: "0.75rem",
                }}
              >
                {/* 3D Fallback Banner if 3D is not suitable */}
                {!supports3d && (
                  <div
                    style={{
                      padding: "0.75rem 1rem",
                      borderRadius: "8px",
                      background: "rgba(56, 189, 248, 0.1)",
                      border: "1px solid rgba(56, 189, 248, 0.3)",
                      color: "#38bdf8",
                      fontSize: "0.82rem",
                      display: "flex",
                      alignItems: "center",
                      gap: "8px",
                    }}
                  >
                    <span>ℹ️</span>
                    <span>
                      <strong>Analytical Notice:</strong> {data.three_d_capability?.reason}
                    </span>
                  </div>
                )}

                {/* Visual Canvas Render */}
                {viewMode === "3d" && supports3d && data.three_d_capability?.three_d_data ? (
                  <ThreeDChartCanvas
                    modelData={data.three_d_capability.three_d_data}
                    theme={theme}
                    chartTitle={chart.title}
                  />
                ) : (
                  <div
                    style={{
                      padding: "1.5rem",
                      borderRadius: "12px",
                      background: theme.palette.cardBg === "#ffffff" ? "#f8fafc" : "#0b1329",
                      border: `1px solid ${theme.palette.border}`,
                    }}
                  >
                    <ChartPreviewRenderer
                      chart={chart}
                      theme={theme}
                      interactive={true}
                    />
                  </div>
                )}
              </div>

              {/* 2. CHART STORY SECTION */}
              <div
                id="section-chart-story"
                className="card"
                style={{
                  padding: "1.5rem 1.75rem",
                  background: theme.palette.cardBg,
                  borderColor: theme.palette.border,
                  borderRadius: "12px",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "1.25rem" }}>
                  <span style={{ fontSize: "1.2rem" }}>📖</span>
                  <h3 style={{ margin: 0, fontSize: "1.1rem", fontWeight: 700, color: theme.palette.textPrimary }}>
                    Chart Story — What This Chart Tells Us
                  </h3>
                </div>

                {/* Highlights Metrics Grid */}
                {data.chart_story.highlights.length > 0 && (
                  <div
                    style={{
                      display: "grid",
                      gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                      gap: "1rem",
                      marginBottom: "1.5rem",
                    }}
                  >
                    {data.chart_story.highlights.map((h, idx) => (
                      <div
                        key={idx}
                        style={{
                          padding: "1rem",
                          borderRadius: "10px",
                          background: theme.palette.cardBg === "#ffffff" ? "#f1f5f9" : "rgba(255, 255, 255, 0.03)",
                          border: `1px solid ${theme.palette.border}`,
                        }}
                      >
                        <span style={{ fontSize: "0.75rem", color: theme.palette.textSecondary, textTransform: "uppercase", letterSpacing: "0.05em", fontWeight: 600 }}>
                          {h.label}
                        </span>
                        <div style={{ fontSize: "1.4rem", fontWeight: 800, color: theme.palette.textPrimary, margin: "4px 0" }}>
                          {h.value}
                        </div>
                        <span style={{ fontSize: "0.78rem", color: theme.palette.textSecondary }}>
                          {h.detail}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                {/* Narrative Paragraphs */}
                <div
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    gap: "0.85rem",
                    lineHeight: 1.65,
                    fontSize: "0.92rem",
                    color: theme.palette.textPrimary,
                    marginBottom: "1.5rem",
                  }}
                >
                  {data.chart_story.narrative_paragraphs.map((p, idx) => (
                    <p
                      key={idx}
                      style={{ margin: 0 }}
                      dangerouslySetInnerHTML={{
                        __html: p.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>"),
                      }}
                    />
                  ))}
                </div>

                {/* Group Comparison Table */}
                {data.chart_story.group_comparisons.length > 0 && (
                  <div style={{ marginTop: "1rem" }}>
                    <h4 style={{ margin: "0 0 0.75rem 0", fontSize: "0.9rem", color: theme.palette.textSecondary, textTransform: "uppercase", letterSpacing: "0.05em" }}>
                      Group Breakdown ({data.chart_story.dimension_label})
                    </h4>
                    <div style={{ overflowX: "auto" }}>
                      <table
                        style={{
                          width: "100%",
                          borderCollapse: "collapse",
                          fontSize: "0.85rem",
                          textAlign: "left",
                        }}
                      >
                        <thead>
                          <tr style={{ borderBottom: `1px solid ${theme.palette.border}`, color: theme.palette.textSecondary }}>
                            <th style={{ padding: "8px 12px" }}>Category</th>
                            <th style={{ padding: "8px 12px" }}>Value</th>
                            <th style={{ padding: "8px 12px" }}>Share %</th>
                            <th style={{ padding: "8px 12px" }}>Variance from Mean</th>
                          </tr>
                        </thead>
                        <tbody>
                          {data.chart_story.group_comparisons.map((row, idx) => (
                            <tr
                              key={idx}
                              style={{
                                borderBottom: "1px solid rgba(255, 255, 255, 0.04)",
                                background: idx % 2 === 0 ? "transparent" : "rgba(255, 255, 255, 0.015)",
                              }}
                            >
                              <td style={{ padding: "8px 12px", fontWeight: 600 }}>{row.category}</td>
                              <td style={{ padding: "8px 12px", color: "#38bdf8" }}>{row.formatted_value}</td>
                              <td style={{ padding: "8px 12px" }}>{row.pct_of_total}%</td>
                              <td style={{ padding: "8px 12px", color: row.variance_from_mean_pct >= 0 ? "#10b981" : "#f59e0b" }}>
                                {row.variance_from_mean_pct >= 0 ? `+${row.variance_from_mean_pct}%` : `${row.variance_from_mean_pct}%`}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {/* Limitations & Uncertainty Footnote */}
                {data.chart_story.limitations.length > 0 && (
                  <div
                    style={{
                      marginTop: "1.25rem",
                      padding: "0.75rem 1rem",
                      borderRadius: "8px",
                      background: "rgba(100, 116, 139, 0.08)",
                      border: "1px solid rgba(100, 116, 139, 0.2)",
                      fontSize: "0.78rem",
                      color: theme.palette.textSecondary,
                    }}
                  >
                    <strong>Data Limitations & Caveats:</strong>
                    <ul style={{ margin: "4px 0 0 1.25rem", padding: 0 }}>
                      {data.chart_story.limitations.map((lim, idx) => (
                        <li key={idx}>{lim}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              {/* 3. UNIVERSAL HIDDEN INSIGHTS ENGINE SECTION */}
              <div
                id="section-hidden-insights"
                className="card"
                style={{
                  padding: "1.5rem 1.75rem",
                  background: theme.palette.cardBg,
                  borderColor: theme.palette.border,
                  borderRadius: "12px",
                }}
              >
                <div style={{ marginBottom: "1.25rem" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "6px" }}>
                    <span style={{ fontSize: "1.25rem" }}>🔮</span>
                    <h3 style={{ margin: 0, fontSize: "1.15rem", fontWeight: 700, color: theme.palette.textPrimary }}>
                      Universal Hidden Insights (In Simple Plain English)
                    </h3>
                    <span
                      style={{
                        fontSize: "0.72rem",
                        padding: "3px 8px",
                        borderRadius: "6px",
                        fontWeight: 600,
                        background: "rgba(16, 185, 129, 0.15)",
                        color: "#34d399",
                        border: "1px solid rgba(16, 185, 129, 0.3)",
                      }}
                    >
                      AI Cross-Analysis
                    </span>
                  </div>
                  <p style={{ margin: 0, fontSize: "0.92rem", color: theme.palette.textSecondary, lineHeight: 1.55 }}>
                    💡 <strong>How this works:</strong> Your 3D chart above only compares 2 fields. Here, our AI analyst looked across <em>every other column in your entire file</em> to uncover the hidden reasons, surprises, and opportunities behind your numbers in simple everyday words.
                  </p>
                </div>

                {/* Empty State when no reliable pattern detected */}
                {!data.has_insights && (
                  <div
                    style={{
                      padding: "2rem",
                      borderRadius: "10px",
                      background: "rgba(255, 255, 255, 0.02)",
                      border: `1px solid ${theme.palette.border}`,
                      textAlign: "center",
                      color: theme.palette.textSecondary,
                    }}
                  >
                    <span style={{ fontSize: "1.5rem", display: "block", marginBottom: "6px" }}>🔍</span>
                    <h4 style={{ margin: "0 0 4px 0", color: theme.palette.textPrimary, fontSize: "0.95rem" }}>
                      No Additional Hidden Patterns Found
                    </h4>
                    <p style={{ margin: 0, fontSize: "0.85rem" }}>
                      {data.empty_explanation || "Our AI scanned your remaining columns and found that the main story is already well captured by your chart above."}
                    </p>
                  </div>
                )}

                {/* Insight Cards Grid */}
                {data.has_insights && (
                  <div
                    style={{
                      display: "flex",
                      flexDirection: "column",
                      gap: "1.25rem",
                    }}
                  >
                    {data.hidden_insights.map((insight: HiddenInsightCard) => {
                      const isExpanded = Boolean(expandedInsights[insight.id]);
                      const friendlyBadge =
                        insight.technique === "Subgroup Disparity"
                          ? "💡 Hidden Gap"
                          : insight.technique === "Interaction Effect"
                          ? "🎯 Winning Combo"
                          : insight.technique === "Rate Multiplier"
                          ? "⚠️ Risk Warning"
                          : insight.technique === "Correlation Scan"
                          ? "🔗 Direct Connection"
                          : insight.technique === "Pareto Concentration"
                          ? "🥚 Heavy Reliance"
                          : "📈 Trend Direction";

                      return (
                        <div
                          key={insight.id}
                          style={{
                            padding: "1.25rem 1.5rem",
                            borderRadius: "12px",
                            background: theme.palette.cardBg === "#ffffff" ? "#f8fafc" : "rgba(15, 23, 42, 0.6)",
                            border: `1px solid ${theme.palette.border}`,
                            transition: "all 0.2s ease",
                          }}
                        >
                          <div
                            style={{
                              display: "flex",
                              alignItems: "flex-start",
                              justifyContent: "space-between",
                              gap: "1rem",
                              marginBottom: "0.85rem",
                            }}
                          >
                            <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                              <span
                                style={{
                                  fontSize: "0.75rem",
                                  fontWeight: 700,
                                  textTransform: "uppercase",
                                  padding: "3px 9px",
                                  borderRadius: "6px",
                                  background: "rgba(99, 102, 241, 0.18)",
                                  color: "#a5b4fc",
                                  border: "1px solid rgba(99, 102, 241, 0.35)",
                                }}
                              >
                                {friendlyBadge}
                              </span>
                              <h4 style={{ margin: 0, fontSize: "1.05rem", fontWeight: 700, color: theme.palette.textPrimary }}>
                                {insight.headline}
                              </h4>
                            </div>

                            {/* Explore Evidence Button */}
                            {insight.exploration_data && (
                              <button
                                type="button"
                                onClick={() => toggleInsightExploration(insight.id)}
                                style={{
                                  padding: "5px 12px",
                                  fontSize: "0.78rem",
                                  fontWeight: 600,
                                  borderRadius: "6px",
                                  border: "1px solid rgba(99, 102, 241, 0.35)",
                                  background: isExpanded ? "rgba(99, 102, 241, 0.25)" : "rgba(255, 255, 255, 0.04)",
                                  color: isExpanded ? "#c7d2fe" : theme.palette.textSecondary,
                                  cursor: "pointer",
                                  display: "flex",
                                  alignItems: "center",
                                  gap: "5px",
                                  transition: "all 0.15s ease",
                                }}
                              >
                                <span>{isExpanded ? "▲ Hide Breakdown" : "📊 See Data Numbers"}</span>
                              </button>
                            )}
                          </div>

                          {/* What the data is showing Block */}
                          <div
                            style={{
                              padding: "0.85rem 1.15rem",
                              borderRadius: "8px",
                              background: theme.palette.cardBg === "#ffffff" ? "#f1f5f9" : "rgba(255, 255, 255, 0.03)",
                              borderLeft: "4px solid #6366f1",
                              marginBottom: "0.85rem",
                              fontSize: "0.92rem",
                              color: theme.palette.textPrimary,
                              lineHeight: 1.6,
                            }}
                          >
                            <strong style={{ color: "#818cf8", display: "block", marginBottom: "4px", fontSize: "0.84rem", letterSpacing: "0.02em", textTransform: "uppercase" }}>
                              🔍 What's happening in your data:
                            </strong>
                            {insight.evidence}
                          </div>

                          {/* In Plain English & Note */}
                          <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem", fontSize: "0.88rem", lineHeight: 1.6 }}>
                            <div style={{ color: theme.palette.textPrimary, background: "rgba(56, 189, 248, 0.05)", padding: "0.75rem 1rem", borderRadius: "8px", border: "1px solid rgba(56, 189, 248, 0.15)" }}>
                              <strong style={{ color: "#38bdf8", display: "block", marginBottom: "3px", fontSize: "0.84rem", letterSpacing: "0.02em", textTransform: "uppercase" }}>
                                💡 In Plain English (Why this matters):
                              </strong>
                              {insight.interpretation}
                            </div>
                            <div style={{ color: theme.palette.textSecondary, fontSize: "0.82rem", paddingLeft: "4px" }}>
                              <strong>ℹ️ Good to know:</strong> {insight.limitations}
                            </div>
                          </div>

                          {/* How to Mitigate & Take Action Section */}
                          {insight.mitigation_strategy && (
                            <div
                              style={{
                                marginTop: "0.85rem",
                                padding: "0.85rem 1.15rem",
                                borderRadius: "8px",
                                background: theme.palette.cardBg === "#ffffff" ? "rgba(16, 185, 129, 0.08)" : "rgba(16, 185, 129, 0.1)",
                                border: "1px solid rgba(16, 185, 129, 0.28)",
                                borderLeft: "4px solid #10b981",
                              }}
                            >
                              <div style={{ display: "flex", alignItems: "center", gap: "6px", marginBottom: "0.35rem" }}>
                                <span style={{ fontSize: "1rem" }}>🛠️</span>
                                <strong style={{ fontSize: "0.88rem", color: "#34d399", letterSpacing: "0.01em" }}>
                                  How to Mitigate & Take Action:
                                </strong>
                              </div>
                              <p style={{ margin: "0 0 0.5rem 0", fontSize: "0.86rem", color: theme.palette.textPrimary, fontWeight: 600 }}>
                                {insight.mitigation_strategy.recommended_action}
                              </p>
                              {insight.mitigation_strategy.action_steps && insight.mitigation_strategy.action_steps.length > 0 && (
                                <ul style={{ margin: "0 0 0.45rem 0", paddingLeft: "1.25rem", fontSize: "0.83rem", color: theme.palette.textSecondary, lineHeight: 1.5 }}>
                                  {insight.mitigation_strategy.action_steps.map((step, sIdx) => (
                                    <li key={sIdx} style={{ marginBottom: "3px" }}>{step}</li>
                                  ))}
                                </ul>
                              )}
                              {insight.mitigation_strategy.potential_benefit && (
                                <div style={{ fontSize: "0.82rem", color: "#6ee7b7", fontStyle: "italic", display: "flex", alignItems: "center", gap: "4px" }}>
                                  <span>✨</span>
                                  <span><strong>Expected Impact:</strong> {insight.mitigation_strategy.potential_benefit}</span>
                                </div>
                              )}
                            </div>
                          )}

                          {/* Further Exploration Drilldown Tray */}
                          {isExpanded && insight.exploration_data && (
                            <div
                              style={{
                                marginTop: "1rem",
                                padding: "1rem",
                                borderRadius: "8px",
                                background: theme.palette.cardBg === "#ffffff" ? "#ffffff" : "rgba(10, 15, 30, 0.8)",
                                border: `1px solid ${theme.palette.border}`,
                                animation: "fadeIn 0.2s ease-out",
                              }}
                            >
                              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
                                <strong style={{ fontSize: "0.85rem", color: "#38bdf8" }}>
                                  📊 Supporting Evidence Breakdown: {insight.exploration_data.title}
                                </strong>
                              </div>

                              {/* Comparative Bars */}
                              {insight.exploration_data.type === "bar_comparison" && (
                                <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
                                  {insight.exploration_data.items.map((item, idx) => {
                                    const maxVal = Math.max(...insight.exploration_data!.items.map((i) => i.metric || 1));
                                    const pctWidth = Math.max(5, Math.min(100, ((item.metric || 0) / (maxVal || 1)) * 100));

                                    return (
                                      <div key={idx} style={{ fontSize: "0.8rem" }}>
                                        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "3px" }}>
                                          <span style={{ fontWeight: 600 }}>{item.label}</span>
                                          <span style={{ color: "#38bdf8" }}>
                                            {item.formatted} {item.count ? `(${item.count} rows)` : ""}
                                          </span>
                                        </div>
                                        <div
                                          style={{
                                            width: "100%",
                                            height: "7px",
                                            background: "rgba(255, 255, 255, 0.08)",
                                            borderRadius: "4px",
                                            overflow: "hidden",
                                          }}
                                        >
                                          <div
                                            style={{
                                              width: `${pctWidth}%`,
                                              height: "100%",
                                              background: idx === 0 ? "#6366f1" : "#38bdf8",
                                              borderRadius: "4px",
                                            }}
                                          />
                                        </div>
                                      </div>
                                    );
                                  })}
                                </div>
                              )}

                              {/* Correlation Scatter Sample Points */}
                              {insight.exploration_data.type === "correlation_scatter" && (
                                <div style={{ fontSize: "0.8rem" }}>
                                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "6px", color: theme.palette.textSecondary }}>
                                    <span>X: {insight.exploration_data.x_label}</span>
                                    <span>Y: {insight.exploration_data.y_label}</span>
                                  </div>
                                  <div
                                    style={{
                                      display: "flex",
                                      flexWrap: "wrap",
                                      gap: "6px",
                                      maxHeight: "130px",
                                      overflowY: "auto",
                                      padding: "6px",
                                      background: "rgba(0, 0, 0, 0.2)",
                                      borderRadius: "6px",
                                    }}
                                  >
                                    {insight.exploration_data.items.map((pt, idx) => (
                                      <span
                                        key={idx}
                                        style={{
                                          fontSize: "0.72rem",
                                          padding: "2px 6px",
                                          borderRadius: "4px",
                                          background: "rgba(56, 189, 248, 0.12)",
                                          color: "#38bdf8",
                                          border: "1px solid rgba(56, 189, 248, 0.25)",
                                        }}
                                      >
                                        ({pt.x}, {pt.y})
                                      </span>
                                    ))}
                                  </div>
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
