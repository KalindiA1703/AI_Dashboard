import React, { useEffect, useState } from "react";
import type { InspectionResponse } from "../types";
import { API_BASE_URL } from "../config/api";

interface TransformLabPanelProps {
  inspection: InspectionResponse;
  onApplyTransformation: (action: string, params: Record<string, any>) => Promise<void>;
  isApplying: boolean;
}

interface TransformSuggestion {
  id: string;
  title: string;
  why: string;
  before_example: string;
  after_example: string;
  action: string;
  action_label: string;
  params: Record<string, any>;
}

type ManualTool = "" | "derive" | "rename" | "drop" | "split" | "unpivot" | "outliers";

export const TransformLabPanel: React.FC<TransformLabPanelProps> = ({
  inspection,
  onApplyTransformation,
  isApplying,
}) => {
  const [suggestions, setSuggestions] = useState<TransformSuggestion[]>([]);
  const [loadingSuggestions, setLoadingSuggestions] = useState<boolean>(false);
  const [dismissedIds, setDismissedIds] = useState<string[]>([]);
  const [activeIndex, setActiveIndex] = useState<number>(0);

  // Collapsed optional manual tool selector
  const [showCustom, setShowCustom] = useState<boolean>(false);
  const [selectedTool, setSelectedTool] = useState<ManualTool>("");

  const allCols = inspection.columns.map((c) => c.name);
  const numericCols = inspection.columns
    .filter((c) => /int|float|double|num/i.test(c.type))
    .map((c) => c.name);

  // Minimal manual tool states (shown only when user picks 1 tool)
  const [deriveNewName, setDeriveNewName] = useState("Profit");
  const [deriveColA, setDeriveColA] = useState(numericCols[0] || "");
  const [deriveOp, setDeriveOp] = useState<"subtract" | "add" | "multiply" | "divide" | "pct_ratio">("subtract");
  const [deriveColB, setDeriveColB] = useState(numericCols[1] || "");

  const [renameTarget, setRenameTarget] = useState(allCols[0] || "");
  const [renameNewName, setRenameNewName] = useState("");
  const [dropCol, setDropCol] = useState(allCols[0] || "");

  const [splitCol, setSplitCol] = useState(allCols[0] || "");
  const [splitDelim, setSplitDelim] = useState(", ");
  const [splitName1, setSplitName1] = useState("");
  const [splitName2, setSplitName2] = useState("");

  const [unpivotKeep, setUnpivotKeep] = useState(allCols[0] || "");
  const [unpivotVarName, setUnpivotVarName] = useState("Period");
  const [unpivotValName, setUnpivotValName] = useState("Value");

  const [outlierCol, setOutlierCol] = useState(numericCols[0] || "");

  useEffect(() => {
    let mounted = true;
    async function loadSuggestions() {
      setLoadingSuggestions(true);
      try {
        const resp = await fetch(`${API_BASE_URL}/api/datasets/${inspection.dataset_id}/transform-suggestions`);
        if (resp.ok) {
          const data = await resp.json();
          if (mounted) {
            setSuggestions(data.suggestions || []);
            setActiveIndex(0);
          }
        }
      } catch {
        // Non-blocking
      } finally {
        if (mounted) setLoadingSuggestions(false);
      }
    }
    loadSuggestions();
    return () => {
      mounted = false;
    };
  }, [inspection.dataset_id, inspection.state_index]);

  const visibleSuggestions = suggestions.filter((s) => !dismissedIds.includes(s.id));
  const safeIndex = visibleSuggestions.length > 0 ? Math.min(activeIndex, visibleSuggestions.length - 1) : 0;
  const currentSuggestion = visibleSuggestions[safeIndex];

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-primary)",
    border: "1px solid var(--border-subtle)",
    borderRadius: "var(--radius-sm)",
    padding: "0.45rem 0.7rem",
    color: "var(--text-primary)",
    fontSize: "0.85rem",
  };

  return (
    <div
      className="card"
      style={{
        marginBottom: "1.25rem",
        padding: "1.25rem 1.5rem",
        border: "1px solid rgba(99, 102, 241, 0.35)",
        background: "rgba(17, 24, 39, 0.78)",
      }}
    >
      {/* Clean Single Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.75rem", marginBottom: "0.9rem" }}>
        <div style={{ fontSize: "1rem", fontWeight: 700, display: "flex", alignItems: "center", gap: "0.5rem" }}>
          <span>✨ Smart Transform Coach</span>
          {visibleSuggestions.length > 0 && (
            <span
              style={{
                fontSize: "0.75rem",
                fontWeight: 600,
                padding: "0.15rem 0.55rem",
                borderRadius: "999px",
                background: "rgba(99, 102, 241, 0.2)",
                color: "#c7d2fe",
              }}
            >
              Suggestion {safeIndex + 1} of {visibleSuggestions.length}
            </span>
          )}
        </div>
        <span style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
          Optional — apply only what helps you (↺ Undo anytime)
        </span>
      </div>

      {/* 1-Card-at-a-Time Suggestion Area */}
      {loadingSuggestions ? (
        <div style={{ padding: "1rem 0", fontSize: "0.85rem", color: "var(--text-secondary)" }}>
          Checking your table for helpful improvements...
        </div>
      ) : currentSuggestion ? (
        <div
          style={{
            padding: "1rem 1.15rem",
            borderRadius: "var(--radius-md)",
            background: "rgba(255, 255, 255, 0.03)",
            border: "1px solid var(--border-subtle)",
          }}
        >
          <div style={{ fontSize: "1rem", fontWeight: 700, color: "var(--text-primary)", marginBottom: "0.3rem" }}>
            💡 {currentSuggestion.title}
          </div>
          <p style={{ margin: "0 0 0.85rem", fontSize: "0.85rem", color: "var(--text-secondary)", lineHeight: 1.45 }}>
            {currentSuggestion.why}
          </p>

          {/* Clean Before -> After Box */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
              gap: "0.65rem",
              marginBottom: "0.95rem",
            }}
          >
            <div style={{ padding: "0.55rem 0.75rem", borderRadius: "var(--radius-sm)", background: "rgba(0,0,0,0.22)", fontSize: "0.8rem" }}>
              <div style={{ fontSize: "0.7rem", textTransform: "uppercase", letterSpacing: "0.05em", color: "var(--text-muted)", marginBottom: "0.2rem" }}>
                Before (Your Data)
              </div>
              <div style={{ color: "var(--text-secondary)", fontFamily: "monospace" }}>
                {currentSuggestion.before_example}
              </div>
            </div>
            <div style={{ padding: "0.55rem 0.75rem", borderRadius: "var(--radius-sm)", background: "rgba(16, 185, 129, 0.09)", border: "1px solid rgba(16, 185, 129, 0.25)", fontSize: "0.8rem" }}>
              <div style={{ fontSize: "0.7rem", textTransform: "uppercase", letterSpacing: "0.05em", color: "#6ee7b7", marginBottom: "0.2rem" }}>
                After Applying
              </div>
              <div style={{ color: "#d1fae5", fontWeight: 600, fontFamily: "monospace" }}>
                {currentSuggestion.after_example}
              </div>
            </div>
          </div>

          {/* Simple Action Controls */}
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.6rem" }}>
            <div style={{ display: "flex", gap: "0.55rem" }}>
              <button
                type="button"
                className="btn btn-primary"
                disabled={isApplying}
                onClick={() => onApplyTransformation(currentSuggestion.action, currentSuggestion.params)}
                style={{ fontSize: "0.84rem", padding: "0.45rem 1rem" }}
              >
                {isApplying ? "Applying..." : `✓ ${currentSuggestion.action_label}`}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                disabled={isApplying}
                onClick={() => setDismissedIds((prev) => [...prev, currentSuggestion.id])}
                style={{ fontSize: "0.84rem", padding: "0.45rem 0.9rem" }}
              >
                Skip
              </button>
            </div>

            {visibleSuggestions.length > 1 && (
              <div style={{ display: "flex", gap: "0.4rem" }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ fontSize: "0.76rem", padding: "0.25rem 0.6rem" }}
                  onClick={() => setActiveIndex((i) => (i - 1 + visibleSuggestions.length) % visibleSuggestions.length)}
                >
                  ← Prev
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ fontSize: "0.76rem", padding: "0.25rem 0.6rem" }}
                  onClick={() => setActiveIndex((i) => (i + 1) % visibleSuggestions.length)}
                >
                  Next →
                </button>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div
          style={{
            padding: "0.75rem 1rem",
            borderRadius: "var(--radius-sm)",
            background: "rgba(16, 185, 129, 0.08)",
            border: "1px solid rgba(16, 185, 129, 0.25)",
            fontSize: "0.85rem",
            color: "#6ee7b7",
          }}
        >
          ✓ Your table structure looks clean and chart-ready — no extra reshaping needed.
        </div>
      )}

      {/* Optional Minimal Custom Action Toggle */}
      <div style={{ marginTop: "0.9rem", paddingTop: "0.75rem", borderTop: "1px solid rgba(255,255,255,0.06)" }}>
        <button
          type="button"
          className="btn btn-secondary"
          style={{ fontSize: "0.78rem", padding: "0.3rem 0.7rem" }}
          onClick={() => setShowCustom((v) => !v)}
        >
          {showCustom ? "Hide Custom Change" : "+ Make a Custom Change (Optional)"}
        </button>

        {showCustom && (
          <div style={{ marginTop: "0.75rem", display: "flex", flexDirection: "column", gap: "0.75rem" }}>
            <select
              aria-label="Choose a custom change"
              style={{ ...inputStyle, maxWidth: "340px" }}
              value={selectedTool}
              onChange={(e) => setSelectedTool(e.target.value as ManualTool)}
            >
              <option value="">Select what you want to do...</option>
              <option value="derive">➕ Add a Math Column (e.g. Profit = Revenue - Cost)</option>
              <option value="rename">✏️ Rename a Column</option>
              <option value="drop">🗑️ Remove an Unused Column</option>
              <option value="split">✂️ Split One Text Column into Two</option>
              <option value="outliers">📉 Smooth Extreme Spikes in a Number Column</option>
              <option value="unpivot">🔄 Turn Year Columns into Rows (for Wide Tables)</option>
            </select>

            {selectedTool === "derive" && (
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
                <input style={inputStyle} value={deriveNewName} onChange={(e) => setDeriveNewName(e.target.value)} placeholder="New column name" />
                <span>=</span>
                <select style={inputStyle} value={deriveColA} onChange={(e) => setDeriveColA(e.target.value)}>
                  {numericCols.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
                <select style={inputStyle} value={deriveOp} onChange={(e) => setDeriveOp(e.target.value as any)}>
                  <option value="subtract">minus (−)</option>
                  <option value="add">plus (+)</option>
                  <option value="multiply">times (×)</option>
                  <option value="divide">divided by (÷)</option>
                  <option value="pct_ratio">% of</option>
                </select>
                <select style={inputStyle} value={deriveColB} onChange={(e) => setDeriveColB(e.target.value)}>
                  {numericCols.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={isApplying || !deriveNewName.trim() || !deriveColA || !deriveColB}
                  onClick={() => onApplyTransformation("derive_column", { new_column: deriveNewName.trim(), operation: deriveOp, col_a: deriveColA, col_b: deriveColB })}
                >
                  Apply
                </button>
              </div>
            )}

            {selectedTool === "rename" && (
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
                <select style={inputStyle} value={renameTarget} onChange={(e) => setRenameTarget(e.target.value)}>
                  {allCols.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
                <span>→</span>
                <input style={inputStyle} value={renameNewName} onChange={(e) => setRenameNewName(e.target.value)} placeholder="New name" />
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={isApplying || !renameTarget || !renameNewName.trim()}
                  onClick={() => onApplyTransformation("rename_column", { column: renameTarget, new_name: renameNewName.trim() })}
                >
                  Rename
                </button>
              </div>
            )}

            {selectedTool === "drop" && (
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
                <select style={inputStyle} value={dropCol} onChange={(e) => setDropCol(e.target.value)}>
                  {allCols.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ color: "var(--accent-rose)", borderColor: "rgba(244, 63, 94, 0.4)" }}
                  disabled={isApplying || !dropCol || allCols.length <= 1}
                  onClick={() => onApplyTransformation("drop_columns", { columns: [dropCol] })}
                >
                  Remove Column
                </button>
              </div>
            )}

            {selectedTool === "split" && (
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
                <select style={inputStyle} value={splitCol} onChange={(e) => setSplitCol(e.target.value)}>
                  {allCols.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
                <input style={{ ...inputStyle, width: "90px" }} value={splitDelim} onChange={(e) => setSplitDelim(e.target.value)} placeholder="Split by" />
                <input style={{ ...inputStyle, width: "120px" }} value={splitName1} onChange={(e) => setSplitName1(e.target.value)} placeholder="First name" />
                <input style={{ ...inputStyle, width: "120px" }} value={splitName2} onChange={(e) => setSplitName2(e.target.value)} placeholder="Second name" />
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={isApplying || !splitCol || !splitDelim}
                  onClick={() => onApplyTransformation("split_column", {
                    column: splitCol,
                    delimiter: splitDelim,
                    new_columns: [splitName1, splitName2].filter(Boolean),
                  })}
                >
                  Split
                </button>
              </div>
            )}

            {selectedTool === "outliers" && (
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
                <select style={inputStyle} value={outlierCol} onChange={(e) => setOutlierCol(e.target.value)}>
                  {numericCols.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={isApplying || !outlierCol}
                  onClick={() => onApplyTransformation("winsorize_outliers", { column: outlierCol, method: "iqr" })}
                >
                  Cap Extreme Spikes
                </button>
              </div>
            )}

            {selectedTool === "unpivot" && (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.45rem" }}>
                <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                  Use only when your sheet has separate columns for each year/month (like 2021, 2022, 2023). Pick the main ID column to keep fixed:
                </div>
                <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
                  <select style={inputStyle} value={unpivotKeep} onChange={(e) => setUnpivotKeep(e.target.value)}>
                    {allCols.map((c) => <option key={c} value={c}>Keep Fixed: {c}</option>)}
                  </select>
                  <input style={{ ...inputStyle, width: "120px" }} value={unpivotVarName} onChange={(e) => setUnpivotVarName(e.target.value)} placeholder="Period column" />
                  <input style={{ ...inputStyle, width: "120px" }} value={unpivotValName} onChange={(e) => setUnpivotValName(e.target.value)} placeholder="Value column" />
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={isApplying || !unpivotKeep || allCols.length < 2}
                    onClick={() => onApplyTransformation("unpivot_melt", {
                      id_vars: [unpivotKeep],
                      value_vars: allCols.filter((c) => c !== unpivotKeep),
                      var_name: unpivotVarName || "Period",
                      value_name: unpivotValName || "Value",
                    })}
                  >
                    Reshape into Rows
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
