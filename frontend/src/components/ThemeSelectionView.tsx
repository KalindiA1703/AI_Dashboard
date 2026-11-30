import React, { useState } from "react";
import type { InspectionResponse, DashboardTheme } from "../types";

export const AVAILABLE_THEMES: DashboardTheme[] = [
  {
    id: "midnight-executive",
    name: "Midnight Executive",
    tagline: "Deep navy dark mode with blue & green accents",
    description: "Dark mode with deep navy surfaces and crisp contrast.",
    bestFor: "General Reports",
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
    tagline: "Dark forest green with bright mint highlights",
    description: "Green-toned dark theme suited for growth and finance.",
    bestFor: "Finance & Growth",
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
    tagline: "Warm dark plum with coral, orange & amber accents",
    description: "Warm high-energy colors for sales and marketing.",
    bestFor: "Sales & Marketing",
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
    tagline: "Black backdrop with vivid purple & cyan contrast",
    description: "Bold neon highlights on a pure dark backdrop.",
    bestFor: "Tech & Operations",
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
    tagline: "Clean white & light gray with classic blue accents",
    description: "Crisp light mode ideal for printing and sharing.",
    bestFor: "Print & Presentations",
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
  onSelectTheme?: (theme: DashboardTheme) => void;
  initialThemeId?: string;
  onSaveDraftAndExit?: () => void;
}

export const ThemeSelectionView: React.FC<ThemeSelectionViewProps> = ({
  inspection,
  onBack,
  onProceedNext,
  onSelectTheme,
  initialThemeId = "midnight-executive",
}) => {
  const [selectedThemeId, setSelectedThemeId] = useState<string>(initialThemeId);

  const activeTheme = AVAILABLE_THEMES.find((t) => t.id === selectedThemeId) || AVAILABLE_THEMES[0];

  const sampleBars = [
    { label: "Q1", pct: 82 },
    { label: "Q2", pct: 64 },
    { label: "Q3", pct: 91 },
    { label: "Q4", pct: 52 },
    { label: "Q5", pct: 73 }
  ];

  return (
    <div className="theme-selection-view">
      {/* Single Clean Header */}
      <div className="inspection-header" style={{ marginBottom: "1.5rem" }}>
        <div>
          <h2 className="dataset-title" style={{ marginBottom: "0.25rem" }}>
            Choose Dashboard Theme
          </h2>
          <p style={{ fontSize: "0.88rem", color: "var(--text-secondary)", margin: 0 }}>
            Pick the look and colors for your dashboard. You can change this later anytime.
          </p>
        </div>

        <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onBack}
          >
            ← Back to Cleaning
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => onProceedNext(activeTheme)}
          >
            Use This Theme & Continue →
          </button>
        </div>
      </div>

      {/* Main Grid: Compact Theme List & Clean Live Preview */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(360px, 1fr))", gap: "1.5rem", marginBottom: "2rem" }}>
        {/* Left Column: Compact Theme Cards */}
        <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
          <h3 style={{ fontSize: "1.1rem", fontWeight: 700, marginBottom: "0.15rem" }}>
            Available Themes
          </h3>

          {AVAILABLE_THEMES.map((theme) => {
            const isSelected = theme.id === selectedThemeId;
            return (
              <div
                key={theme.id}
                role="button"
                tabIndex={0}
                onClick={() => {
                  setSelectedThemeId(theme.id);
                  onSelectTheme?.(theme);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    setSelectedThemeId(theme.id);
                    onSelectTheme?.(theme);
                  }
                }}
                style={{
                  background: isSelected ? "rgba(99, 102, 241, 0.1)" : "var(--bg-card)",
                  border: `2px solid ${isSelected ? "var(--accent-primary)" : "var(--border-subtle)"}`,
                  borderRadius: "var(--radius-md)",
                  padding: "1rem 1.25rem",
                  cursor: "pointer",
                  transition: "all var(--transition-fast)",
                  boxShadow: isSelected ? "0 0 20px -3px rgba(99, 102, 241, 0.3)" : "none"
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.75rem" }}>
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.55rem" }}>
                      <h4 style={{ fontSize: "1rem", fontWeight: 700, color: "var(--text-primary)", margin: 0 }}>
                        {theme.name}
                      </h4>
                      {isSelected && (
                        <span className="badge badge-phase" style={{ fontSize: "0.68rem", padding: "0.12rem 0.5rem" }}>
                          Selected
                        </span>
                      )}
                    </div>
                    <p style={{ fontSize: "0.82rem", color: "var(--text-secondary)", margin: "0.25rem 0 0.6rem 0" }}>
                      {theme.tagline}
                    </p>
                    <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                      {theme.palette.chartColors.map((color, cIdx) => (
                        <span
                          key={cIdx}
                          style={{
                            width: "20px",
                            height: "20px",
                            borderRadius: "4px",
                            background: color,
                            border: "1px solid rgba(255, 255, 255, 0.15)",
                            display: "inline-block"
                          }}
                        />
                      ))}
                    </div>
                  </div>

                  <span
                    style={{
                      width: "16px",
                      height: "16px",
                      flexShrink: 0,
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
            );
          })}
        </div>

        {/* Right Column: Clean Live Dashboard Preview */}
        <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
          <h3 style={{ fontSize: "1.1rem", fontWeight: 700, marginBottom: "0.15rem" }}>
            Live Preview
          </h3>

          <div
            style={{
              background: activeTheme.palette.bg,
              border: `1px solid ${activeTheme.palette.border}`,
              borderRadius: "var(--radius-lg)",
              padding: "1.5rem",
              boxShadow: "0 10px 30px -5px rgba(0, 0, 0, 0.4)",
              transition: "all 300ms ease"
            }}
          >
            {/* Preview Header */}
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1.25rem", paddingBottom: "0.85rem", borderBottom: `1px solid ${activeTheme.palette.border}` }}>
              <h4 style={{ fontSize: "1.15rem", fontWeight: 700, color: activeTheme.palette.textPrimary, margin: 0 }}>
                {inspection.dataset_name}
              </h4>
              <span
                style={{
                  fontSize: "0.75rem",
                  padding: "0.22rem 0.65rem",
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

            {/* Clean Sample Metric Cards */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem", marginBottom: "1.25rem" }}>
              <div
                style={{
                  background: activeTheme.palette.cardBg,
                  border: `1px solid ${activeTheme.palette.border}`,
                  borderRadius: "var(--radius-md)",
                  padding: "1.15rem"
                }}
              >
                <span style={{ fontSize: "0.78rem", color: activeTheme.palette.textSecondary, display: "block", marginBottom: "0.3rem" }}>
                  Total Records
                </span>
                <div style={{ fontSize: "1.6rem", fontWeight: 700, color: activeTheme.palette.textPrimary, fontFamily: "var(--font-mono)" }}>
                  {inspection.row_count.toLocaleString()}
                </div>
              </div>

              <div
                style={{
                  background: activeTheme.palette.cardBg,
                  border: `1px solid ${activeTheme.palette.border}`,
                  borderRadius: "var(--radius-md)",
                  padding: "1.15rem"
                }}
              >
                <span style={{ fontSize: "0.78rem", color: activeTheme.palette.textSecondary, display: "block", marginBottom: "0.3rem" }}>
                  Columns Included
                </span>
                <div style={{ fontSize: "1.6rem", fontWeight: 700, color: activeTheme.palette.textPrimary, fontFamily: "var(--font-mono)" }}>
                  {inspection.column_count}
                </div>
              </div>
            </div>

            {/* Clean Sample Chart Preview */}
            <div
              style={{
                background: activeTheme.palette.cardBg,
                border: `1px solid ${activeTheme.palette.border}`,
                borderRadius: "var(--radius-md)",
                padding: "1.25rem"
              }}
            >
              <span style={{ fontSize: "0.85rem", fontWeight: 600, color: activeTheme.palette.textPrimary, display: "block", marginBottom: "1rem" }}>
                Sample Chart Colors
              </span>

              <div style={{ display: "flex", alignItems: "flex-end", gap: "0.85rem", height: "120px", paddingTop: "0.5rem" }}>
                {sampleBars.map((bar, idx) => (
                  <div key={bar.label} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: "0.4rem", height: "100%", justifyContent: "flex-end" }}>
                    <div
                      style={{
                        width: "100%",
                        height: `${bar.pct}%`,
                        borderRadius: "6px 6px 0 0",
                        background: activeTheme.palette.chartColors[idx % activeTheme.palette.chartColors.length],
                        transition: "height 250ms ease, background 250ms ease"
                      }}
                    />
                    <span style={{ fontSize: "0.72rem", color: activeTheme.palette.textSecondary }}>
                      {bar.label}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
