import { useState } from "react";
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
  onOpenAccountSettings?: () => void;
  isAdminView?: boolean;
  onToggleAdminView?: () => void;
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
  onOpenAccountSettings,
  isAdminView,
  onToggleAdminView,
}) => {
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);

  return (
    <>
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
            <div style={{ minWidth: 0 }}>
              <h1 className="logo-title">AI-Guided Analytics Platform</h1>
            </div>
          </div>

          {/* Center: Active Project Indicator (Desktop) */}
          {activeProjectName && (
            <div className="header-project-pill desktop-only-flex">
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

          {/* Desktop Action Buttons (100% preserved) */}
          <div className="badge-group desktop-only-flex" style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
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

            {currentUser?.role === "admin" && onToggleAdminView && (
              <button
                type="button"
                onClick={onToggleAdminView}
                className="btn btn-secondary"
                style={{
                  fontSize: "0.78rem",
                  padding: "0.35rem 0.7rem",
                  cursor: "pointer",
                  borderColor: "rgba(99, 102, 241, 0.45)",
                  color: "#c7d2fe",
                }}
                title={isAdminView ? "Switch to User Workspace" : "Open Admin Analytics Dashboard"}
              >
                {isAdminView ? "📊 Workspace" : "🛡️ Admin"}
              </button>
            )}

            {onOpenAccountSettings && (
              <button
                type="button"
                onClick={onOpenAccountSettings}
                className="btn btn-secondary"
                style={{
                  fontSize: "0.78rem",
                  padding: "0.35rem 0.7rem",
                  cursor: "pointer",
                }}
                title="Edit Profile & Change Password"
              >
                ⚙️ Account
              </button>
            )}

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

          {/* Mobile Compact Actions (Hidden on Desktop) */}
          <div className="mobile-only-flex" style={{ alignItems: "center", gap: "0.45rem", flexShrink: 0 }}>
            {onSaveDraft && (
              <button
                type="button"
                onClick={onSaveDraft}
                disabled={savingDraft}
                className="btn btn-secondary"
                style={{
                  fontSize: "0.75rem",
                  padding: "0.35rem 0.65rem",
                  minHeight: "38px",
                  background: "rgba(99, 102, 241, 0.15)",
                  borderColor: "rgba(99, 102, 241, 0.4)",
                  color: "#c7d2fe",
                }}
              >
                {savingDraft ? "⏳" : "💾 Save"}
              </button>
            )}
            <button
              type="button"
              className="mobile-menu-btn"
              aria-label="Open workspace menu"
              aria-expanded={mobileDrawerOpen}
              onClick={() => setMobileDrawerOpen((prev) => !prev)}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
                <line x1="3" y1="6" x2="21" y2="6" />
                <line x1="3" y1="12" x2="21" y2="12" />
                <line x1="3" y1="18" x2="21" y2="18" />
              </svg>
            </button>
          </div>
        </div>

        {/* Mobile Compact Active Project Strip */}
        {activeProjectName && (
          <div className="header-project-pill mobile-only-flex">
            <span style={{ color: "var(--text-muted)" }}>Project:</span>
            <strong style={{ color: "var(--text-primary)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: 1 }}>
              {activeProjectName}
            </strong>
            {lastSavedTime && (
              <span style={{ fontSize: "0.68rem", color: "var(--accent-emerald)", flexShrink: 0 }}>
                ✓ {lastSavedTime}
              </span>
            )}
          </div>
        )}
      </header>

      {/* Mobile Slide-Over Workspace Drawer */}
      {mobileDrawerOpen && (
        <div className="mobile-drawer-overlay" onClick={() => setMobileDrawerOpen(false)}>
          <div className="mobile-drawer-sheet" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", paddingBottom: "0.65rem", borderBottom: "1px solid var(--border-subtle)" }}>
              <span style={{ fontWeight: 700, fontSize: "0.95rem", color: "var(--text-primary)" }}>Workspace Menu</span>
              <button
                type="button"
                className="mobile-menu-btn"
                aria-label="Close workspace menu"
                onClick={() => setMobileDrawerOpen(false)}
              >
                ✕
              </button>
            </div>

            <div className="badge badge-secure" style={{ alignSelf: "flex-start" }}>
              <span className="badge-pulse-dot" />
              {currentWorkspace?.name || (currentUser ? `@${currentUser.username}` : "Private Workspace")}
            </div>

            {activeProjectName && (
              <div style={{ background: "rgba(255,255,255,0.04)", border: "1px solid var(--border-subtle)", borderRadius: "var(--radius-sm)", padding: "0.65rem 0.75rem", fontSize: "0.8rem" }}>
                <div style={{ color: "var(--text-muted)", fontSize: "0.72rem" }}>Active Project</div>
                <div style={{ color: "var(--text-primary)", fontWeight: 600, wordBreak: "break-word" }}>{activeProjectName}</div>
                {lastSavedTime && <div style={{ color: "var(--accent-emerald)", fontSize: "0.72rem", marginTop: "0.2rem" }}>✓ Saved {lastSavedTime}</div>}
              </div>
            )}

            {onSaveDraft && (
              <button
                type="button"
                className="btn btn-primary"
                disabled={savingDraft}
                style={{ width: "100%", justifyContent: "flex-start" }}
                onClick={() => {
                  setMobileDrawerOpen(false);
                  onSaveDraft();
                }}
              >
                {savingDraft ? "⏳ Saving Draft..." : "💾 Save Draft"}
              </button>
            )}

            {onNavigateHome && !isAdminView && (
              <button
                type="button"
                className="btn btn-secondary"
                style={{ width: "100%", justifyContent: "flex-start" }}
                onClick={() => {
                  setMobileDrawerOpen(false);
                  onNavigateHome();
                }}
              >
                📁 Recent Projects
              </button>
            )}

            {currentUser?.role === "admin" && onToggleAdminView && (
              <button
                type="button"
                className="btn btn-secondary"
                style={{ width: "100%", justifyContent: "flex-start", borderColor: "rgba(99, 102, 241, 0.45)", color: "#c7d2fe" }}
                onClick={() => {
                  setMobileDrawerOpen(false);
                  onToggleAdminView();
                }}
              >
                {isAdminView ? "📊 Open Workspace" : "🛡️ Admin Dashboard"}
              </button>
            )}

            {onOpenAccountSettings && (
              <button
                type="button"
                className="btn btn-secondary"
                style={{ width: "100%", justifyContent: "flex-start" }}
                onClick={() => {
                  setMobileDrawerOpen(false);
                  onOpenAccountSettings();
                }}
              >
                ⚙️ Profile &amp; Password
              </button>
            )}

            {onSignOut && (
              <button
                type="button"
                className="btn btn-secondary"
                style={{ width: "100%", justifyContent: "flex-start", marginTop: "auto", color: "#fda4af", borderColor: "rgba(244, 63, 94, 0.35)" }}
                onClick={() => {
                  setMobileDrawerOpen(false);
                  onSignOut();
                }}
              >
                Sign Out
              </button>
            )}
          </div>
        </div>
      )}
    </>
  );
};
