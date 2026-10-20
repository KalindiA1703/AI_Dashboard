import { useState, useEffect } from "react";
import type { SavedProject } from "../types";
import { API_BASE_URL } from "../config/api";

interface RecentProjectsViewProps {
  onResumeProject: (project: SavedProject) => void;
  onRefreshTrigger?: number;
}

export function RecentProjectsView({ onResumeProject, onRefreshTrigger }: RecentProjectsViewProps) {
  const [projects, setProjects] = useState<SavedProject[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [filter, setFilter] = useState<"all" | "draft" | "completed">("all");
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const fetchRecentProjects = async () => {
    try {
      setLoading(true);
      const resp = await fetch(`${API_BASE_URL}/api/projects/recent`);
      if (resp.ok) {
        const data = await resp.json();
        setProjects(data.projects || []);
      }
    } catch {
      // Fallback
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchRecentProjects();
  }, [onRefreshTrigger]);

  const handleDeleteProject = async (e: React.MouseEvent, projectId: string) => {
    e.stopPropagation();
    if (!window.confirm("Are you sure you want to delete this project draft?")) return;

    try {
      setDeletingId(projectId);
      const resp = await fetch(`${API_BASE_URL}/api/projects/${projectId}`, {
        method: "DELETE",
      });
      if (resp.ok) {
        setProjects((prev) => prev.filter((p) => p.project_id !== projectId));
      }
    } catch (err: any) {
      alert(`Failed to delete draft: ${err.message}`);
    } finally {
      setDeletingId(null);
    }
  };

  const getStageLabel = (stage: string, substep?: string) => {
    if (stage === "dashboard_runtime") return "Completed Dashboard";
    if (stage === "dashboard_config") {
      const stepNames: Record<string, string> = {
        identity: "Identity & Branding",
        kpis: "KPI Formulas",
        charts: "Analytical Charts",
        slicers: "Slicers & Filters",
        review: "Review & Generation",
      };
      return `Draft • ${stepNames[substep || "kpis"] || "Dashboard Configuration"}`;
    }
    if (stage === "theme_selection") return "Draft • Theme Selection";
    if (stage === "inspection") return "Draft • Data Cleaning & Transformation";
    return "Draft • In Progress";
  };

  const getStageColor = (status: string, stage: string) => {
    if (status === "completed" || stage === "dashboard_runtime") return "#10b981"; // emerald
    if (stage === "dashboard_config") return "#f59e0b"; // amber
    if (stage === "inspection") return "#06b6d4"; // cyan
    return "#8b5cf6"; // purple
  };

  const formatRelativeTime = (isoString: string) => {
    try {
      const date = new Date(isoString);
      const now = new Date();
      const diffSec = Math.floor((now.getTime() - date.getTime()) / 1000);
      if (diffSec < 60) return "Just now";
      if (diffSec < 3600) return `${Math.floor(diffSec / 60)} min ago`;
      if (diffSec < 86400) return `${Math.floor(diffSec / 3600)} hr ago`;
      return date.toLocaleDateString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
    } catch {
      return "Recently";
    }
  };

  const filteredProjects = projects.filter((p) => {
    if (filter === "draft") return p.status === "draft";
    if (filter === "completed") return p.status === "completed" || p.stage === "dashboard_runtime";
    return true;
  });

  return (
    <div style={{ marginTop: "3rem" }}>
      {/* Section Header */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          marginBottom: "1.25rem",
          flexWrap: "wrap",
          gap: "1rem",
        }}
      >
        <div>
          <h3
            style={{
              fontSize: "1.45rem",
              fontWeight: 800,
              letterSpacing: "-0.015em",
              margin: 0,
              display: "flex",
              alignItems: "center",
              gap: "0.65rem",
              color: "var(--text-primary)",
            }}
          >
            <span>📁 Recent Projects & Saved Drafts</span>
            <span
              style={{
                fontSize: "0.82rem",
                fontWeight: 700,
                padding: "0.2rem 0.65rem",
                borderRadius: "var(--radius-full)",
                background: "rgba(255,255,255,0.1)",
                color: "var(--text-secondary)",
              }}
            >
              {projects.length}
            </span>
          </h3>
          <p
            style={{
              fontSize: "0.96rem",
              lineHeight: "1.5",
              color: "var(--text-secondary)",
              margin: "0.35rem 0 0 0",
            }}
          >
            Pick up right where you left off. In-progress drafts and completed dashboards are securely preserved in local storage.
          </p>
        </div>

        {/* Filter Controls & Refresh */}
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
          {(["all", "draft", "completed"] as const).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              style={{
                padding: "0.45rem 0.85rem",
                borderRadius: "var(--radius-sm)",
                fontSize: "0.86rem",
                fontWeight: filter === f ? 700 : 500,
                border: filter === f ? "1px solid var(--accent-indigo)" : "1px solid var(--border-subtle)",
                background: filter === f ? "rgba(99, 102, 241, 0.22)" : "rgba(255,255,255,0.04)",
                color: filter === f ? "var(--accent-indigo)" : "var(--text-secondary)",
                cursor: "pointer",
                textTransform: "capitalize",
              }}
            >
              {f === "all" ? `All (${projects.length})` : f === "draft" ? `Drafts (${projects.filter((p) => p.status === "draft").length})` : `Completed (${projects.filter((p) => p.status === "completed" || p.stage === "dashboard_runtime").length})`}
            </button>
          ))}
          <button
            onClick={fetchRecentProjects}
            title="Refresh recent projects"
            style={{
              padding: "0.45rem 0.65rem",
              borderRadius: "var(--radius-sm)",
              fontSize: "0.95rem",
              border: "1px solid var(--border-subtle)",
              background: "rgba(255,255,255,0.04)",
              color: "var(--text-secondary)",
              cursor: "pointer",
            }}
          >
            ↻
          </button>
        </div>
      </div>

      {/* Projects Grid / List */}
      {loading ? (
        <div
          style={{
            padding: "2rem",
            textAlign: "center",
            color: "var(--text-muted)",
            fontSize: "0.85rem",
            background: "rgba(0,0,0,0.15)",
            borderRadius: "var(--radius-md)",
            border: "1px solid var(--border-subtle)",
          }}
        >
          Loading your recent projects...
        </div>
      ) : filteredProjects.length === 0 ? (
        <div
          style={{
            padding: "2.5rem 1.5rem",
            textAlign: "center",
            background: "rgba(0,0,0,0.15)",
            borderRadius: "var(--radius-md)",
            border: "1px dashed var(--border-subtle)",
          }}
        >
          <div style={{ fontSize: "2rem", marginBottom: "0.5rem" }}>📂</div>
          <div style={{ fontWeight: 600, color: "var(--text-primary)", fontSize: "0.95rem" }}>
            No saved {filter === "all" ? "projects" : filter === "draft" ? "drafts" : "completed dashboards"} yet
          </div>
          <p style={{ fontSize: "0.8rem", color: "var(--text-secondary)", maxWidth: "420px", margin: "0.35rem auto 0 auto" }}>
            When you upload datasets, configure KPIs, or design charts, you can save your progress anytime and resume seamlessly from this dashboard.
          </p>
        </div>
      ) : (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))",
            gap: "1rem",
          }}
        >
          {filteredProjects.map((project) => {
            const isDeleting = deletingId === project.project_id;
            const stageLabel = getStageLabel(project.stage, project.config_substep);
            const stageColor = getStageColor(project.status, project.stage);

            return (
              <div
                key={project.project_id}
                className="card"
                onClick={() => onResumeProject(project)}
                style={{
                  padding: "1.4rem 1.6rem",
                  background: "var(--bg-card)",
                  border: "1px solid var(--border-subtle)",
                  borderRadius: "var(--radius-lg)",
                  cursor: "pointer",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                  transition: "all 0.2s ease",
                  position: "relative",
                  overflow: "hidden",
                }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.borderColor = stageColor;
                  e.currentTarget.style.transform = "translateY(-2px)";
                  e.currentTarget.style.boxShadow = "0 8px 24px rgba(0,0,0,0.3)";
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.borderColor = "var(--border-subtle)";
                  e.currentTarget.style.transform = "translateY(0)";
                  e.currentTarget.style.boxShadow = "none";
                }}
              >
                {/* Top: Status Badge & Delete */}
                <div>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      marginBottom: "0.85rem",
                    }}
                  >
                    <span
                      style={{
                        fontSize: "0.78rem",
                        fontWeight: 700,
                        textTransform: "uppercase",
                        letterSpacing: "0.5px",
                        padding: "0.25rem 0.65rem",
                        borderRadius: "var(--radius-full)",
                        background: `${stageColor}22`,
                        color: stageColor,
                        border: `1px solid ${stageColor}44`,
                      }}
                    >
                      {stageLabel}
                    </span>

                    <button
                      type="button"
                      onClick={(e) => handleDeleteProject(e, project.project_id)}
                      disabled={isDeleting}
                      title="Delete draft"
                      style={{
                        background: "transparent",
                        border: "none",
                        color: "var(--text-muted)",
                        cursor: "pointer",
                        fontSize: "0.95rem",
                        padding: "0.25rem 0.5rem",
                        borderRadius: "var(--radius-sm)",
                      }}
                      onMouseEnter={(e) => (e.currentTarget.style.color = "var(--accent-rose)")}
                      onMouseLeave={(e) => (e.currentTarget.style.color = "var(--text-muted)")}
                    >
                      {isDeleting ? "…" : "✕"}
                    </button>
                  </div>

                  {/* Project Name */}
                  <h4
                    style={{
                      fontSize: "1.18rem",
                      fontWeight: 700,
                      margin: "0 0 0.5rem 0",
                      color: "var(--text-primary)",
                      whiteSpace: "nowrap",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                    }}
                  >
                    {project.name}
                  </h4>

                  {/* Original Filename & Key Metadata */}
                  <div
                    style={{
                      fontSize: "0.85rem",
                      color: "var(--text-secondary)",
                      display: "flex",
                      alignItems: "center",
                      gap: "0.75rem",
                      flexWrap: "wrap",
                      marginBottom: "1rem",
                    }}
                  >
                    {project.original_filename && (
                      <span>📄 {project.original_filename}</span>
                    )}
                    <span>• {project.row_count?.toLocaleString() || 0} rows</span>
                    <span>• {project.column_count || 0} cols</span>
                  </div>
                </div>

                {/* Bottom: Relative Time & Resume CTA */}
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    paddingTop: "0.85rem",
                    borderTop: "1px solid rgba(255,255,255,0.08)",
                    fontSize: "0.84rem",
                  }}
                >
                  <span style={{ color: "var(--text-muted)" }}>
                    Modified {formatRelativeTime(project.updated_at)}
                  </span>

                  <span
                    style={{
                      color: stageColor,
                      fontWeight: 700,
                      fontSize: "0.88rem",
                      display: "flex",
                      alignItems: "center",
                      gap: "0.3rem",
                    }}
                  >
                    Resume Work →
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
