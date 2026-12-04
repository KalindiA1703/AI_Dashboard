import type { AuthUser, AuthWorkspace } from "../types";

interface HeaderProps {
  onNavigateHome?: () => void;
  activeProjectName?: string;
  onSaveDraft?: () => void;
  savingDraft?: boolean;
  lastSavedTime?: string | null;
  onSignOut?: () => void;
  currentUser?: AuthUser | null;
  currentWorkspace?: AuthWorkspace | null;
}

export const Header: React.FC<HeaderProps> = ({
  onNavigateHome,
  activeProjectName,
  onSaveDraft,
  savingDraft,
  lastSavedTime,
  onSignOut,
  currentUser,
  currentWorkspace,
}) => {
  return (
    <header className="app-header">
      <div className="header-content">
        <div
          className="logo-group"
          onClick={onNavigateHome}
          style={{ cursor: onNavigateHome ? "pointer" : "default" }}
          title={onNavigateHome ? "Click to return to Home / Recent Projects" : ""}
        >
          <div className="logo-icon">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 3v18h18" />
              <path d="m19 9-5 5-4-4-3 3" />
            </svg>
          </div>
          <div>
            <h1 className="logo-title">AI-Guided Analytics Platform</h1>
          </div>
        </div>

        {/* Center: Active Project Indicator */}
        {activeProjectName && (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.6rem",
              background: "rgba(255,255,255,0.05)",
              padding: "0.25rem 0.75rem",
              borderRadius: "var(--radius-full)",
              border: "1px solid var(--border-subtle)",
              fontSize: "0.8rem",
            }}
          >
            <span style={{ color: "var(--text-muted)" }}>Project:</span>
            <strong style={{ color: "var(--text-primary)", maxWidth: "200px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {activeProjectName}
            </strong>
            {lastSavedTime && (
              <span style={{ fontSize: "0.7rem", color: "var(--accent-emerald)" }}>
                ✓ Saved {lastSavedTime}
              </span>
            )}
          </div>
        )}

        <div className="badge-group" style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
          {/* Save Draft Action Button */}
          {onSaveDraft && (
            <button
              type="button"
              onClick={onSaveDraft}
              disabled={savingDraft}
              className="btn btn-secondary"
              style={{
                fontSize: "0.78rem",
                padding: "0.35rem 0.75rem",
                display: "flex",
                alignItems: "center",
                gap: "0.35rem",
                background: "rgba(99, 102, 241, 0.15)",
                borderColor: "rgba(99, 102, 241, 0.4)",
                color: "var(--accent-indigo)",
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              <span>{savingDraft ? "⏳" : "💾"}</span>
              <span>{savingDraft ? "Saving Draft..." : "Save Draft"}</span>
            </button>
          )}

          {/* Home / Recent Projects Button */}
          {onNavigateHome && (
            <button
              type="button"
              onClick={onNavigateHome}
              className="btn btn-secondary"
              style={{
                fontSize: "0.78rem",
                padding: "0.35rem 0.65rem",
                cursor: "pointer",
              }}
              title="Return to Home / Recent Projects"
            >
              Recent Projects
            </button>
          )}

          <span
            className="badge badge-secure"
            title={currentUser ? `Signed in as ${currentUser.email}` : "Private Workspace"}
          >
            <span className="badge-pulse-dot" />
            {currentWorkspace?.name || (currentUser ? `@${currentUser.username}` : "Private Workspace")}
          </span>

          {onSignOut && (
            <button
              type="button"
              onClick={onSignOut}
              className="btn btn-secondary"
              style={{
                fontSize: "0.78rem",
                padding: "0.35rem 0.7rem",
                cursor: "pointer",
              }}
              title="Sign out and return to Home Page"
            >
              Sign Out
            </button>
          )}
        </div>
      </div>
    </header>
  );
};
