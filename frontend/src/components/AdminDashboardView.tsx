import React, { useEffect, useState, useCallback } from "react";
import type { AdminMetricsResponse } from "../types";
import { apiFetch } from "../config/api";

interface AdminDashboardViewProps {
  onOpenAccountSettings: () => void;
  onSwitchToWorkspace: () => void;
}

export const AdminDashboardView: React.FC<AdminDashboardViewProps> = ({
  onOpenAccountSettings,
  onSwitchToWorkspace,
}) => {
  const [metrics, setMetrics] = useState<AdminMetricsResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadMetrics = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const resp = await apiFetch("/api/admin/metrics");
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        setError(err?.detail || "Could not load admin metrics.");
        return;
      }
      const data: AdminMetricsResponse = await resp.json();
      setMetrics(data);
    } catch {
      setError("Failed to connect to the backend metrics service.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadMetrics();
  }, [loadMetrics]);

  const s = metrics?.summary;

  const funnelSteps = s
    ? [
        { label: "Accounts Created", value: s.total_accounts, color: "var(--accent-primary)" },
        { label: "Users Logged In", value: s.logged_in_users, color: "var(--accent-cyan)" },
        { label: "Uploaded Data", value: s.users_who_uploaded, color: "#818cf8" },
        { label: "Cleaned Data", value: s.users_who_cleaned, color: "var(--accent-amber)" },
        { label: "Built Dashboard", value: s.users_with_dashboards, color: "var(--accent-emerald)" },
      ]
    : [];

  const maxFunnel = Math.max(1, ...funnelSteps.map((step) => step.value));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.5rem" }}>
      {/* Admin Top Banner */}
      <div
        className="card"
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: "1rem",
          background: "linear-gradient(135deg, rgba(99, 102, 241, 0.14), rgba(16, 185, 129, 0.08))",
          borderColor: "rgba(99, 102, 241, 0.35)",
        }}
      >
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", flexWrap: "wrap" }}>
            <span className="badge badge-phase">🛡️ ADMIN ANALYTICS</span>
            {metrics?.generated_at && (
              <span style={{ fontSize: "0.76rem", color: "var(--text-secondary)" }}>
                Updated {new Date(metrics.generated_at).toLocaleTimeString()}
              </span>
            )}
          </div>
          <h2 style={{ fontSize: "1.55rem", fontWeight: 800, margin: "0.4rem 0 0.2rem", letterSpacing: "-0.02em" }}>
            Platform Usage &amp; Adoption Counts
          </h2>
          <p style={{ margin: 0, fontSize: "0.86rem", color: "var(--text-secondary)" }}>
            Aggregate-only telemetry. Individual user files, datasets, and dashboard contents stay strictly private and are never exposed.
          </p>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "0.65rem", flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={loadMetrics}
            disabled={loading}
            style={{ fontSize: "0.84rem", padding: "0.55rem 0.95rem" }}
          >
            {loading ? "⏳ Refreshing..." : "🔄 Refresh"}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onOpenAccountSettings}
            style={{ fontSize: "0.84rem", padding: "0.55rem 0.95rem" }}
          >
            ⚙️ Profile &amp; Password
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={onSwitchToWorkspace}
            style={{ fontSize: "0.84rem", padding: "0.55rem 1rem" }}
          >
            📊 Open Workspace →
          </button>
        </div>
      </div>

      {error && (
        <div className="alert-banner alert-error" style={{ marginBottom: 0 }}>
          <span>{error}</span>
        </div>
      )}

      {loading && !s ? (
        <div className="card" style={{ textAlign: "center", padding: "2.5rem", color: "var(--text-secondary)" }}>
          Loading platform metrics...
        </div>
      ) : s ? (
        <>
          {/* Core Aggregate KPI Cards */}
          <div className="stat-grid">
            <div className="stat-card" style={{ borderTop: "3px solid var(--accent-primary)" }}>
              <span className="stat-label">Total Accounts</span>
              <span className="stat-value">{s.total_accounts.toLocaleString()}</span>
              <span className="stat-subtext">
                {s.active_accounts.toLocaleString()} active • +{s.signups_last_7d} in 7d (+{s.signups_last_24h} in 24h)
              </span>
            </div>

            <div className="stat-card" style={{ borderTop: "3px solid var(--accent-cyan)" }}>
              <span className="stat-label">Users Logged In</span>
              <span className="stat-value">{s.logged_in_users.toLocaleString()}</span>
              <span className="stat-subtext">
                {s.total_logins.toLocaleString()} total logins • {s.active_users_last_24h} active in 24h • {s.active_users_last_7d} in 7d
              </span>
            </div>

            <div className="stat-card" style={{ borderTop: "3px solid #818cf8" }}>
              <span className="stat-label">Users Uploaded Data</span>
              <span className="stat-value">{s.users_who_uploaded.toLocaleString()}</span>
              <span className="stat-subtext">
                {s.total_datasets_uploaded.toLocaleString()} files ({s.csv_uploads} CSV • {s.xlsx_uploads} Excel • +{s.uploads_last_7d} in 7d)
              </span>
            </div>

            <div className="stat-card" style={{ borderTop: "3px solid var(--accent-amber)" }}>
              <span className="stat-label">Users Cleaned Files</span>
              <span className="stat-value">{s.users_who_cleaned.toLocaleString()}</span>
              <span className="stat-subtext">
                {s.total_cleaning_operations.toLocaleString()} fixes applied across {s.datasets_cleaned.toLocaleString()} files
              </span>
            </div>

            <div className="stat-card" style={{ borderTop: "3px solid var(--accent-emerald)" }}>
              <span className="stat-label">Users Built Dashboards</span>
              <span className="stat-value">{s.users_with_dashboards.toLocaleString()}</span>
              <span className="stat-subtext">
                {s.total_completed_dashboards.toLocaleString()} completed dashboards • {s.total_in_progress_drafts.toLocaleString()} drafts
              </span>
            </div>

            <div className="stat-card" style={{ borderTop: "3px solid #ec4899" }}>
              <span className="stat-label">Configs &amp; Feedback</span>
              <span className="stat-value">{s.total_dashboard_configs.toLocaleString()}</span>
              <span className="stat-subtext">
                Saved dashboard configs • {s.total_feedback_submissions.toLocaleString()} user feedback entries
              </span>
            </div>
          </div>

          {/* User Adoption Funnel */}
          <div className="card">
            <h3 style={{ fontSize: "1.1rem", fontWeight: 700, marginBottom: "1rem" }}>
              User Adoption Funnel (Unique Users)
            </h3>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
              {funnelSteps.map((step) => {
                const pct = Math.round((step.value / maxFunnel) * 100);
                return (
                  <div key={step.label}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.86rem", marginBottom: "0.3rem" }}>
                      <span style={{ fontWeight: 600, color: "var(--text-primary)" }}>{step.label}</span>
                      <span style={{ fontFamily: "var(--font-mono)", fontWeight: 700, color: "var(--text-secondary)" }}>
                        {step.value.toLocaleString()} ({pct}%)
                      </span>
                    </div>
                    <div style={{ height: "10px", background: "var(--bg-input)", borderRadius: "var(--radius-full)", overflow: "hidden" }}>
                      <div style={{ width: `${pct}%`, height: "100%", background: step.color, borderRadius: "var(--radius-full)", transition: "width 250ms ease" }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* 14-Day Daily Activity Counts */}
          <div className="card">
            <h3 style={{ fontSize: "1.1rem", fontWeight: 700, marginBottom: "0.9rem" }}>
              Last 14 Days Activity Counts
            </h3>
            <div className="table-wrapper">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Date (UTC)</th>
                    <th>New Signups</th>
                    <th>Files Uploaded</th>
                    <th>Dashboards Completed</th>
                  </tr>
                </thead>
                <tbody>
                  {[...(metrics?.daily_trend || [])].reverse().map((row) => (
                    <tr key={row.date}>
                      <td style={{ fontFamily: "var(--font-mono)", fontSize: "0.82rem" }}>{row.date}</td>
                      <td>{row.signups}</td>
                      <td>{row.uploads}</td>
                      <td>{row.dashboards}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
};
