import React, { useState } from "react";
import type { InspectionResponse, DashboardTheme } from "../types";
import { API_BASE_URL } from "../config/api";

export const AVAILABLE_THEMES: DashboardTheme[] = [
  {
    id: "midnight-executive",
    name: "Midnight Executive",
    tagline: "Ultra-sleek C-suite dark mode with electric indigo & ice cyan accents",
    description: "Built for high-contrast executive decision-making. Delivers crisp typography and commanding visual hierarchy with deep navy surfaces.",
    bestFor: "Executive Dashboards, Enterprise SaaS, Operations Telemetry",
    palette: {
      bg: "#0b0f19",
      cardBg: "#111827",
      border: "#1f293d",
      primary: "#6366f1",
      secondary: "#38bdf8",
      accent: "#10b981",
      textPrimary: "#f8fafc",
      textSecondary: "#94a3b8",
      chartColors: ["#6366f1", "#38bdf8", "#10b981", "#f59e0b", "#ec4899"]
    }
  },
  {
    id: "emerald-nebula",
    name: "Emerald Nebula",
    tagline: "Deep forest pine with vibrant mint neon & aurora telemetry highlights",
    description: "Engineered for sustainable growth, wealth tracking, and fintech analytics. High-energy green gradients emphasize revenue velocity and positive margins.",
    bestFor: "Fintech, Wealth Management, ESG Metrics, Bio-Tech",
    palette: {
      bg: "#051b14",
      cardBg: "#0b281f",
      border: "#164e3d",
      primary: "#10b981",
      secondary: "#34d399",
      accent: "#38bdf8",
      textPrimary: "#f0fdf4",
      textSecondary: "#86efac",
      chartColors: ["#10b981", "#34d399", "#38bdf8", "#fbbf24", "#a78bfa"]
    }
  },
  {
    id: "solar-horizon",
    name: "Solar Horizon",
    tagline: "Warm dusk charcoal backdrop with radiant amber, coral & tangerine gradients",
    description: "Optimized for consumer brands, retail velocity, and conversion tracking. Warm vibrant hues naturally draw focus to critical volume thresholds.",
    bestFor: "E-Commerce, Consumer Sales, Retail Inventory, Marketing ROI",
    palette: {
      bg: "#180d1d",
      cardBg: "#24142b",
      border: "#3b1d45",
      primary: "#f43f5e",
      secondary: "#fb923c",
      accent: "#fbbf24",
      textPrimary: "#fff1f2",
      textSecondary: "#fda4af",
      chartColors: ["#f43f5e", "#fb923c", "#fbbf24", "#818cf8", "#34d399"]
    }
  },
  {
    id: "prism-cyberpunk",
    name: "Prism Cyberpunk",
    tagline: "Deep obsidian black with hyper-violet & electric laser blue contrast",
    description: "Designed for engineering telemetry, AI compute clusters, and crypto analytics. High-contrast neon aesthetics guarantee instant anomaly detection.",
    bestFor: "AI & ML Infrastructure, Cloud Telemetry, Developer Tools, Web3",
    palette: {
      bg: "#09090f",
      cardBg: "#12121e",
      border: "#222238",
      primary: "#8b5cf6",
      secondary: "#06b6d4",
      accent: "#f43f5e",
      textPrimary: "#faf5ff",
      textSecondary: "#c084fc",
      chartColors: ["#8b5cf6", "#06b6d4", "#f43f5e", "#eab308", "#10b981"]
    }
  },
  {
    id: "titanium-light",
    name: "Titanium Minimalist Light",
    tagline: "Clean porcelain white with royal cobalt & precision slate typography",
    description: "A pristine high-contrast light theme built for formal audit presentations, PDF exports, and institutional boardroom presentations.",
    bestFor: "Annual Reports, Boardroom Audits, Print & PDF Documentation",
    palette: {
      bg: "#f8fafc",
      cardBg: "#ffffff",
      border: "#e2e8f0",
      primary: "#2563eb",
      secondary: "#0284c7",
      accent: "#059669",
      textPrimary: "#0f172a",
      textSecondary: "#475569",
      chartColors: ["#2563eb", "#0284c7", "#059669", "#d97706", "#7c3aed"]
    }
  }
];

interface ThemeSelectionViewProps {
  inspection: InspectionResponse;
  onBack: () => void;
  onReset: () => void;
  onProceedNext: (theme: DashboardTheme) => void;
  initialThemeId?: string;
  onSaveDraftAndExit?: () => void;
}

export const ThemeSelectionView: React.FC<ThemeSelectionViewProps> = ({
  inspection,
  onBack,
  onReset,
  onProceedNext,
  initialThemeId = "midnight-executive",
  onSaveDraftAndExit,
}) => {
  const [selectedThemeId, setSelectedThemeId] = useState<string>(initialThemeId);
  const [isConfirmed, setIsConfirmed] = useState<boolean>(false);
  const [confirmationNotice, setConfirmationNotice] = useState<string | null>(null);

  const activeTheme = AVAILABLE_THEMES.find((t) => t.id === selectedThemeId) || AVAILABLE_THEMES[0];
  const stateIndex = inspection.state_index ?? 0;

  const handleSelectTheme = (themeId: string) => {
    setSelectedThemeId(themeId);
    setIsConfirmed(false);
    setConfirmationNotice(null);
  };

  const handleConfirmTheme = () => {
    setIsConfirmed(true);
    setConfirmationNotice(
      `Theme "${activeTheme.name}" confirmed! Color harmony and token styling are locked for your dashboard.`
    );
  };

  const handleNextClick = () => {
    if (!isConfirmed) {
      handleConfirmTheme();
    }
    onProceedNext(activeTheme);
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

  return (
    <div className="theme-selection-view">
      {/* Top Header & Breadcrumb Context */}
      <div className="inspection-header">
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "0.35rem" }}>
            <h2 className="dataset-title">Dashboard Theme & Visual Harmony</h2>
            <span className="badge badge-secure">
              State {stateIndex} (Readiness Confirmed)
            </span>
            <span className="badge badge-phase">Step 3 of 4</span>
          </div>
          <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
            <span className="meta-pill">Dataset: {inspection.dataset_name}</span>
            <span className="meta-pill">{inspection.row_count.toLocaleString()} rows × {inspection.column_count} cols</span>
            <span className="meta-pill">Original: {inspection.original_filename}</span>
          </div>
        </div>

        <div style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
          <button
            className="btn btn-secondary"
            onClick={() => handleDownloadCleanedReport("xlsx")}
            title="Download cleaned report as Excel spreadsheet"
            style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem" }}
          >
            <span>📥 Download Cleaned Excel</span>
          </button>
          <button
            className="btn btn-secondary"
            onClick={onBack}
            title="Return to data inspection and cleaning review without losing changes"
          >
            ← Back to Data Review
          </button>
          <button className="btn btn-secondary" onClick={onReset}>
            Upload Another Dataset
          </button>
        </div>
      </div>

      {/* Progress Stepper Banner */}
      <div className="card" style={{ padding: "1.25rem 1.5rem", marginBottom: "1.5rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "1.5rem", flexWrap: "wrap" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <span className="badge" style={{ background: "rgba(16, 185, 129, 0.2)", color: "#6ee7b7" }}>✓ Step 1</span>
              <span style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>Ingestion & Profiling</span>
            </div>
            <span style={{ color: "var(--border-subtle)" }}>→</span>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <span className="badge" style={{ background: "rgba(16, 185, 129, 0.2)", color: "#6ee7b7" }}>✓ Step 2</span>
              <span style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>Quality & Cleaning</span>
            </div>
            <span style={{ color: "var(--border-subtle)" }}>→</span>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <span className="badge badge-phase">● Step 3</span>
              <span style={{ fontSize: "0.88rem", fontWeight: 700, color: "var(--text-primary)" }}>Theme Selection & Confirmation</span>
            </div>
            <span style={{ color: "var(--border-subtle)" }}>→</span>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <span className="badge" style={{ background: "rgba(148, 163, 184, 0.15)", color: "#94a3b8" }}>🔒 Step 4</span>
              <span style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>KPI & Visual Analytics (Next Milestone)</span>
            </div>
          </div>

          <div style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
            {onSaveDraftAndExit && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={onSaveDraftAndExit}
                style={{
                  borderColor: "rgba(245, 158, 11, 0.4)",
                  color: "#f59e0b",
                  fontWeight: 600,
                  fontSize: "0.85rem",
                }}
                title="Save current theme choice as draft and return to Home"
              >
                💾 Save Draft & Exit
              </button>
            )}
            <button
              className="btn btn-secondary"
              onClick={handleConfirmTheme}
              disabled={isConfirmed}
              style={{ fontSize: "0.85rem" }}
            >
              {isConfirmed ? "✓ Theme Confirmed" : "Confirm This Theme"}
            </button>
            <button
              className="btn btn-primary"
              onClick={handleNextClick}
              style={{ fontSize: "0.85rem" }}
            >
              Proceed to Next Stage →
            </button>
          </div>
        </div>
      </div>

      {/* Confirmation Notification Banner */}
      {confirmationNotice && (
        <div className="alert-banner alert-success" style={{ marginBottom: "1.5rem" }}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <polyline points="20 6 9 17 4 12" />
          </svg>
          <div>
            <strong>Theme Confirmed:</strong> {confirmationNotice}
          </div>
        </div>
      )}

      {/* Main Grid: Theme Selectors & Live Interactive Preview */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(360px, 1fr))", gap: "1.5rem", marginBottom: "2rem" }}>
        
        {/* Left Column: Theme Options Cards */}
        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          <div>
            <h3 style={{ fontSize: "1.2rem", fontWeight: 700, marginBottom: "0.3rem" }}>
              Select a Dashboard Aesthetic
            </h3>
            <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>
              Choose a calibrated color palette tailored to your analytical domain and presentation audience.
            </p>
          </div>

          {AVAILABLE_THEMES.map((theme) => {
            const isSelected = theme.id === selectedThemeId;
            return (
              <div
                key={theme.id}
                onClick={() => handleSelectTheme(theme.id)}
                style={{
                  background: isSelected ? "rgba(99, 102, 241, 0.1)" : "var(--bg-card)",
                  border: `2px solid ${isSelected ? "var(--accent-primary)" : "var(--border-subtle)"}`,
                  borderRadius: "var(--radius-md)",
                  padding: "1.25rem 1.5rem",
                  cursor: "pointer",
                  transition: "all var(--transition-fast)",
                  boxShadow: isSelected ? "0 0 20px -3px rgba(99, 102, 241, 0.3)" : "none"
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "0.5rem" }}>
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                      <h4 style={{ fontSize: "1.05rem", fontWeight: 700, color: "var(--text-primary)", margin: 0 }}>
                        {theme.name}
                      </h4>
                      {isSelected && (
                        <span className="badge badge-phase" style={{ fontSize: "0.7rem", padding: "0.15rem 0.5rem" }}>
                          ● Active Selection
                        </span>
                      )}
                    </div>
                    <p style={{ fontSize: "0.82rem", color: isSelected ? "#a5b4fc" : "var(--text-secondary)", marginTop: "0.25rem", fontStyle: "italic" }}>
                      {theme.tagline}
                    </p>
                  </div>

                  <div style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                    <span
                      style={{
                        width: "16px",
                        height: "16px",
                        borderRadius: "50%",
                        border: `2px solid ${isSelected ? "var(--accent-primary)" : "var(--border-subtle)"}`,
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        background: isSelected ? "var(--accent-primary)" : "transparent"
                      }}
                    >
                      {isSelected && <span style={{ width: "6px", height: "6px", borderRadius: "50%", background: "#ffffff" }} />}
                    </span>
                  </div>
                </div>

                <p style={{ fontSize: "0.83rem", color: "var(--text-secondary)", lineHeight: 1.45, marginBottom: "0.85rem" }}>
                  {theme.description}
                </p>

                {/* Color Palette Swatches */}
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem", paddingTop: "0.6rem", borderTop: "1px solid var(--border-subtle)" }}>
                  <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                    {theme.palette.chartColors.map((color, cIdx) => (
                      <span
                        key={cIdx}
                        title={color}
                        style={{
                          width: "22px",
                          height: "22px",
                          borderRadius: "4px",
                          background: color,
                          border: "1px solid rgba(255, 255, 255, 0.15)",
                          display: "inline-block"
                        }}
                      />
                    ))}
                  </div>

                  <span style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                    {theme.bestFor}
                  </span>
                </div>
              </div>
            );
          })}
        </div>

        {/* Right Column: Live Simulated Dashboard Preview */}
        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          <div>
            <h3 style={{ fontSize: "1.2rem", fontWeight: 700, marginBottom: "0.3rem" }}>
              Live Theme Preview
            </h3>
            <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>
              Real-time visualization of how metrics, cards, and charts render under <strong>{activeTheme.name}</strong>.
            </p>
          </div>

          <div
            style={{
              background: activeTheme.palette.bg,
              border: `1px solid ${activeTheme.palette.border}`,
              borderRadius: "var(--radius-lg)",
              padding: "1.75rem",
              boxShadow: "0 10px 30px -5px rgba(0, 0, 0, 0.4)",
              transition: "all 300ms ease"
            }}
          >
            {/* Mock Dashboard Top Bar */}
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1.5rem", paddingBottom: "1rem", borderBottom: `1px solid ${activeTheme.palette.border}` }}>
              <div>
                <span style={{ fontSize: "0.75rem", textTransform: "uppercase", letterSpacing: "0.06em", color: activeTheme.palette.textSecondary, fontWeight: 700 }}>
                  Analytics Preview
                </span>
                <h4 style={{ fontSize: "1.2rem", fontWeight: 700, color: activeTheme.palette.textPrimary, margin: "0.15rem 0 0 0" }}>
                  Executive Performance Overview
                </h4>
              </div>

              <span
                style={{
                  fontSize: "0.78rem",
                  padding: "0.25rem 0.65rem",
                  borderRadius: "var(--radius-full)",
                  background: `${activeTheme.palette.primary}25`,
                  color: activeTheme.palette.primary,
                  fontWeight: 600,
                  border: `1px solid ${activeTheme.palette.primary}50`
                }}
              >
                {activeTheme.name}
              </span>
            </div>

            {/* Mock Metric Cards */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem", marginBottom: "1.5rem" }}>
              <div
                style={{
                  background: activeTheme.palette.cardBg,
                  border: `1px solid ${activeTheme.palette.border}`,
                  borderRadius: "var(--radius-md)",
                  padding: "1.25rem"
                }}
              >
                <span style={{ fontSize: "0.78rem", color: activeTheme.palette.textSecondary, display: "block", marginBottom: "0.35rem" }}>
                  Verified Dataset Volume
                </span>
                <div style={{ fontSize: "1.65rem", fontWeight: 700, color: activeTheme.palette.textPrimary, fontFamily: "var(--font-mono)" }}>
                  {inspection.row_count.toLocaleString()}
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.4rem", marginTop: "0.4rem" }}>
                  <span style={{ fontSize: "0.75rem", color: activeTheme.palette.accent, fontWeight: 600 }}>
                    ↑ 100% Verified
                  </span>
                  <span style={{ fontSize: "0.75rem", color: activeTheme.palette.textSecondary }}>
                    State {stateIndex} Checkpointed
                  </span>
                </div>
              </div>

              <div
                style={{
                  background: activeTheme.palette.cardBg,
                  border: `1px solid ${activeTheme.palette.border}`,
                  borderRadius: "var(--radius-md)",
                  padding: "1.25rem"
                }}
              >
                <span style={{ fontSize: "0.78rem", color: activeTheme.palette.textSecondary, display: "block", marginBottom: "0.35rem" }}>
                  Schema Columns
                </span>
                <div style={{ fontSize: "1.65rem", fontWeight: 700, color: activeTheme.palette.textPrimary, fontFamily: "var(--font-mono)" }}>
                  {inspection.column_count} Fields
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.4rem", marginTop: "0.4rem" }}>
                  <span style={{ fontSize: "0.75rem", color: activeTheme.palette.secondary, fontWeight: 600 }}>
                    Logical Fingerprint
                  </span>
                  <span style={{ fontSize: "0.75rem", color: activeTheme.palette.textSecondary, fontFamily: "var(--font-mono)" }}>
                    {inspection.logical_fingerprint.slice(0, 8)}...
                  </span>
                </div>
              </div>
            </div>

            {/* Mock Chart & Distribution Area */}
            <div
              style={{
                background: activeTheme.palette.cardBg,
                border: `1px solid ${activeTheme.palette.border}`,
                borderRadius: "var(--radius-md)",
                padding: "1.25rem",
                marginBottom: "1.5rem"
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
                <span style={{ fontSize: "0.85rem", fontWeight: 600, color: activeTheme.palette.textPrimary }}>
                  Distribution Palette Visualizer
                </span>
                <span style={{ fontSize: "0.75rem", color: activeTheme.palette.textSecondary }}>
                  5 Multi-Series Channels
                </span>
              </div>

              {/* Simulated Multi-Color Segment Bar */}
              <div style={{ display: "flex", height: "14px", borderRadius: "var(--radius-full)", overflow: "hidden", gap: "2px", marginBottom: "1rem" }}>
                <div style={{ width: "35%", background: activeTheme.palette.chartColors[0] }} />
                <div style={{ width: "25%", background: activeTheme.palette.chartColors[1] }} />
                <div style={{ width: "20%", background: activeTheme.palette.chartColors[2] }} />
                <div style={{ width: "12%", background: activeTheme.palette.chartColors[3] }} />
                <div style={{ width: "8%", background: activeTheme.palette.chartColors[4] }} />
              </div>

              <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem" }}>
                {activeTheme.palette.chartColors.map((color, idx) => (
                  <div key={idx} style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
                    <span style={{ width: "10px", height: "10px", borderRadius: "50%", background: color }} />
                    <span style={{ fontSize: "0.75rem", color: activeTheme.palette.textSecondary, fontFamily: "var(--font-mono)" }}>
                      Series {idx + 1}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Theme Confirmation Status Box */}
            <div
              style={{
                background: isConfirmed ? "rgba(16, 185, 129, 0.12)" : "rgba(245, 158, 11, 0.1)",
                border: `1px solid ${isConfirmed ? "rgba(16, 185, 129, 0.35)" : "rgba(245, 158, 11, 0.3)"}`,
                borderRadius: "var(--radius-md)",
                padding: "1rem 1.25rem",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                flexWrap: "wrap",
                gap: "0.75rem"
              }}
            >
              <div>
                <span style={{ fontSize: "0.85rem", fontWeight: 700, color: isConfirmed ? "#6ee7b7" : "#fcd34d", display: "block" }}>
                  {isConfirmed ? `✓ ${activeTheme.name} Confirmed` : "● Theme Selection Pending"}
                </span>
                <span style={{ fontSize: "0.8rem", color: activeTheme.palette.textSecondary }}>
                  {isConfirmed
                    ? "Theme styling confirmed and locked for your dashboard setup."
                    : "Click 'Confirm This Theme' or proceed using 'Proceed to Next Stage'."}
                </span>
              </div>

              <button
                className={`btn ${isConfirmed ? "btn-primary" : "btn-secondary"}`}
                onClick={handleConfirmTheme}
                style={{ fontSize: "0.82rem", padding: "0.45rem 1rem" }}
              >
                {isConfirmed ? "✓ Confirmed" : "Confirm Theme"}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
