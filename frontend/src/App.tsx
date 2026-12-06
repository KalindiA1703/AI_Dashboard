import { useState, useEffect } from "react";
import { Header } from "./components/Header";
import { UploadZone } from "./components/UploadZone";
import { InspectionView } from "./components/InspectionView";
import { ThemeSelectionView, AVAILABLE_THEMES } from "./components/ThemeSelectionView";
import { DashboardConfigView } from "./components/DashboardConfigView";
import type { ConfigStep } from "./components/DashboardConfigView";
import { DashboardView } from "./components/DashboardView";
import { RecentProjectsView } from "./components/RecentProjectsView";
import { LandingPage } from "./components/LandingPage";
import { LoginPage } from "./components/LoginPage";
import { AdminDashboardView } from "./components/AdminDashboardView";
import { AccountSettingsModal } from "./components/AccountSettingsModal";
import type {
  AuthResponse,
  AuthUser,
  AuthWorkspace,
  InspectionResponse,
  DashboardTheme,
  DashboardConfigState,
  SavedProject,
} from "./types";
import { apiFetch, clearAuthToken, getAuthToken } from "./config/api";

export function App() {
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(false);
  const [authChecking, setAuthChecking] = useState<boolean>(true);
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [currentWorkspace, setCurrentWorkspace] = useState<AuthWorkspace | null>(null);
  const [publicView, setPublicView] = useState<"landing" | "login">("landing");
  const [authMode, setAuthMode] = useState<"login" | "signup">("login");
  const [selectedPlan, setSelectedPlan] = useState<string | null>(null);

  const [inspectionData, setInspectionData] = useState<InspectionResponse | null>(null);
  const [appStage, setAppStage] = useState<
    "upload" | "inspection" | "theme_selection" | "dashboard_config" | "dashboard_runtime"
  >("upload");
  const [configSubstep, setConfigSubstep] = useState<ConfigStep>("identity");
  const [selectedTheme, setSelectedTheme] = useState<DashboardTheme | null>(null);
  const [dashboardConfig, setDashboardConfig] = useState<DashboardConfigState | null>(null);
  const [savingDraft, setSavingDraft] = useState<boolean>(false);
  const [lastSavedTime, setLastSavedTime] = useState<string | null>(null);
  const [refreshProjectsTrigger, setRefreshProjectsTrigger] = useState<number>(0);
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const [isPresentationMode, setIsPresentationMode] = useState<boolean>(false);
  const [adminViewMode, setAdminViewMode] = useState<"admin" | "workspace">("workspace");
  const [isAccountSettingsOpen, setIsAccountSettingsOpen] = useState<boolean>(false);

  const defaultTheme: DashboardTheme = AVAILABLE_THEMES[0] || {
    id: "midnight-executive",
    name: "Midnight Executive",
    tagline: "Corporate depth with high-contrast emerald & indigo clarity.",
    description: "Designed for C-suite reporting with deep slate tones and neon accents.",
    bestFor: "Enterprise & Boardroom Reports",
    palette: {
      bg: "#0B0F19",
      cardBg: "#111827",
      border: "#1F2937",
      primary: "#6366F1",
      secondary: "#10B981",
      accent: "#38BDF8",
      textPrimary: "#F9FAFB",
      textSecondary: "#9CA3AF",
      chartColors: ["#6366F1", "#10B981", "#38BDF8", "#F59E0B", "#EC4899", "#8B5CF6"],
    },
  };

  const resetWorkspaceState = () => {
    setInspectionData(null);
    setAppStage("upload");
    setSelectedTheme(null);
    setDashboardConfig(null);
    setLastSavedTime(null);
    setIsPresentationMode(false);
  };

  useEffect(() => {
    let active = true;
    const verifySession = async () => {
      if (!getAuthToken()) {
        if (active) {
          setIsAuthenticated(false);
          setAuthChecking(false);
        }
        return;
      }
      try {
        const resp = await apiFetch("/api/auth/me");
        if (resp.ok && active) {
          const data = await resp.json();
          setCurrentUser(data.user);
          setCurrentWorkspace(data.workspace);
          setAdminViewMode(data.user?.role === "admin" ? "admin" : "workspace");
          setIsAuthenticated(true);
        } else if (active) {
          clearAuthToken();
          setIsAuthenticated(false);
        }
      } catch {
        if (active) {
          setIsAuthenticated(false);
        }
      } finally {
        if (active) {
          setAuthChecking(false);
        }
      }
    };
    verifySession();

    const onUnauthorized = () => {
      clearAuthToken();
      setCurrentUser(null);
      setCurrentWorkspace(null);
      setIsAuthenticated(false);
      setAdminViewMode("workspace");
      setIsAccountSettingsOpen(false);
      resetWorkspaceState();
      setAuthMode("login");
      setPublicView("login");
    };
    window.addEventListener("analytics-unauthorized", onUnauthorized);
    return () => {
      active = false;
      window.removeEventListener("analytics-unauthorized", onUnauthorized);
    };
  }, []);

  const showToast = (msg: string) => {
    setToastMessage(msg);
    setTimeout(() => setToastMessage(null), 4500);
  };

  // --------------------------------------------------------------------------
  // CORE DRAFT PERSISTENCE
  // --------------------------------------------------------------------------
  const handleSaveDraft = async (
    explicit = true,
    overrideStage?: string,
    overrideStatus?: string,
    overrides?: {
      theme?: DashboardTheme;
      config?: DashboardConfigState | null;
      inspection?: InspectionResponse;
      substep?: ConfigStep;
    }
  ) => {
    const activeInspection = overrides?.inspection || inspectionData;
    if (!activeInspection) return;
    setSavingDraft(true);
    try {
      const stageToSave = overrideStage || appStage;
      const statusToSave = overrideStatus || (stageToSave === "dashboard_runtime" ? "completed" : "draft");
      const activeTheme = overrides?.theme || selectedTheme || defaultTheme;
      const activeConfig = overrides?.config !== undefined ? overrides.config : dashboardConfig;
      const activeSubstep = overrides?.substep || configSubstep;

      const payload = {
        project_id: activeInspection.dataset_id,
        name:
          activeConfig?.dashboard_title ||
          activeInspection.dataset_name ||
          activeInspection.original_filename ||
          "Executive Project",
        dataset_id: activeInspection.dataset_id,
        stage: stageToSave,
        status: statusToSave,
        config_substep: activeSubstep,
        theme_id: activeTheme.id,
        row_count: activeInspection.row_count || 0,
        column_count: activeInspection.column_count || 0,
        original_filename: activeInspection.original_filename,
        inspection_data: activeInspection,
        dashboard_config: activeConfig,
      };

      const resp = await apiFetch(`/api/projects/save`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (resp.ok) {
        const timeNow = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
        setLastSavedTime(timeNow);
        setRefreshProjectsTrigger((prev) => prev + 1);
        if (explicit) {
          showToast("💾 Project draft saved! You can resume from Recent Projects anytime.");
        }
      }
    } catch {
      // Non-blocking
    } finally {
      setSavingDraft(false);
    }
  };

  // --------------------------------------------------------------------------
  // RESUME SAVED PROJECT / DRAFT
  // --------------------------------------------------------------------------
  const handleResumeProject = async (project: SavedProject) => {
    try {
      // Fetch full project state to ensure complete data
      const resp = await apiFetch(`/api/projects/${project.project_id}`);
      let fullProject = project;
      if (resp.ok) {
        fullProject = await resp.json();
      }

      if (fullProject.inspection_data) {
        setInspectionData(fullProject.inspection_data);
      }

      // Restore Theme
      const matchedTheme = AVAILABLE_THEMES.find((t) => t.id === fullProject.theme_id) || defaultTheme;
      setSelectedTheme(matchedTheme);

      // Restore Dashboard Config if present
      if (fullProject.dashboard_config) {
        setDashboardConfig(fullProject.dashboard_config);
      }

      // Restore Substep if in config
      if (fullProject.config_substep) {
        setConfigSubstep(fullProject.config_substep as ConfigStep);
      }

      // Format updated time
      const date = new Date(fullProject.updated_at);
      setLastSavedTime(date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }));

      // Switch to exact saved stage
      const targetStage = (fullProject.stage || "inspection") as any;
      setAppStage(targetStage);

      showToast(`✓ Resumed "${fullProject.name}" from saved draft.`);
    } catch (err: any) {
      alert(`Could not resume project: ${err.message}`);
    }
  };

  // --------------------------------------------------------------------------
  // STAGE TRANSITIONS WITH AUTO-DRAFT-SAVE
  // --------------------------------------------------------------------------
  const handleUploadSuccess = (data: InspectionResponse) => {
    setInspectionData(data);
    setAppStage("inspection");
    // Register initial draft
    setTimeout(() => {
      apiFetch(`/api/projects/save`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_id: data.dataset_id,
          name: data.dataset_name || data.original_filename || "Executive Project",
          dataset_id: data.dataset_id,
          stage: "inspection",
          status: "draft",
          config_substep: "identity",
          theme_id: defaultTheme.id,
          row_count: data.row_count || 0,
          column_count: data.column_count || 0,
          original_filename: data.original_filename,
          inspection_data: data,
        }),
      }).catch(() => {});
      setRefreshProjectsTrigger((p) => p + 1);
    }, 500);
  };

  const handleReset = () => {
    setInspectionData(null);
    setAppStage("upload");
    setSelectedTheme(null);
    setDashboardConfig(null);
    setLastSavedTime(null);
    setRefreshProjectsTrigger((p) => p + 1);
  };

  const handleNavigateHome = async () => {
    if (inspectionData) {
      await handleSaveDraft(false);
    }
    setAppStage("upload");
    setRefreshProjectsTrigger((p) => p + 1);
  };

  const handleConfirmReadiness = () => {
    setAppStage("theme_selection");
    handleSaveDraft(false, "theme_selection");
  };

  const handleBackToInspection = () => {
    setAppStage("inspection");
    handleSaveDraft(false, "inspection");
  };

  const handleProceedNext = (theme: DashboardTheme) => {
    setSelectedTheme(theme);
    const updatedConfig = dashboardConfig ? { ...dashboardConfig, theme_id: theme.id } : null;
    if (updatedConfig) {
      setDashboardConfig(updatedConfig);
    }
    setAppStage("dashboard_config");
    handleSaveDraft(false, "dashboard_config", undefined, { theme, config: updatedConfig });
  };

  const handleSignOut = async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // Non-blocking
    }
    clearAuthToken();
    setCurrentUser(null);
    setCurrentWorkspace(null);
    setIsAuthenticated(false);
    setAdminViewMode("workspace");
    setIsAccountSettingsOpen(false);
    resetWorkspaceState();
    setPublicView("landing");
  };

  if (authChecking) {
    return (
      <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", color: "var(--text-secondary)" }}>
        Loading workspace session...
      </div>
    );
  }

  if (!isAuthenticated) {
    if (publicView === "login") {
      return (
        <LoginPage
          selectedPlan={selectedPlan}
          initialMode={authMode}
          onBackToLanding={() => setPublicView("landing")}
          onLoginSuccess={(auth: AuthResponse) => {
            setCurrentUser(auth.user);
            setCurrentWorkspace(auth.workspace);
            setAdminViewMode(auth.user?.role === "admin" ? "admin" : "workspace");
            setIsAuthenticated(true);
            resetWorkspaceState();
            setRefreshProjectsTrigger((p) => p + 1);
          }}
        />
      );
    }
    return (
      <LandingPage
        onGoToLogin={(plan, mode) => {
          setSelectedPlan(plan || null);
          setAuthMode(mode || "login");
          setPublicView("login");
        }}
      />
    );
  }

  return (
    <>
      {!(appStage === "dashboard_runtime" && isPresentationMode) && (
        <Header
          onNavigateHome={() => {
            setIsPresentationMode(false);
            if (currentUser?.role === "admin") {
              setAdminViewMode("workspace");
            }
            handleNavigateHome();
          }}
          activeProjectName={
            adminViewMode === "admin"
              ? undefined
              : inspectionData?.dataset_name || inspectionData?.original_filename
          }
          onSaveDraft={
            adminViewMode === "admin" || !inspectionData
              ? undefined
              : () => handleSaveDraft(true)
          }
          savingDraft={savingDraft}
          lastSavedTime={lastSavedTime}
          onSignOut={handleSignOut}
          currentUser={currentUser}
          currentWorkspace={currentWorkspace}
          onOpenAccountSettings={() => setIsAccountSettingsOpen(true)}
          isAdminView={currentUser?.role === "admin" && adminViewMode === "admin"}
          onToggleAdminView={
            currentUser?.role === "admin"
              ? () => setAdminViewMode((m) => (m === "admin" ? "workspace" : "admin"))
              : undefined
          }
        />
      )}

      {currentUser && (
        <AccountSettingsModal
          isOpen={isAccountSettingsOpen}
          onClose={() => setIsAccountSettingsOpen(false)}
          currentUser={currentUser}
          onProfileUpdated={(updatedUser, updatedWorkspace) => {
            setCurrentUser(updatedUser);
            if (updatedWorkspace) {
              setCurrentWorkspace(updatedWorkspace);
            }
            showToast("Profile updated successfully.");
          }}
        />
      )}

      {/* Floating Toast Notification */}
      {toastMessage && (
        <div
          className="app-toast"
          style={{
            background: "rgba(17, 24, 39, 0.95)",
            backdropFilter: "blur(12px)",
            border: "1px solid var(--accent-indigo)",
            boxShadow: "0 12px 32px rgba(0,0,0,0.45)",
            color: "var(--text-primary)",
            padding: "0.75rem 1.25rem",
            borderRadius: "var(--radius-md)",
            fontSize: "0.85rem",
            fontWeight: 500,
            display: "flex",
            alignItems: "center",
            gap: "0.75rem",
            animation: "fadeIn 0.2s ease-out",
          }}
        >
          <span>{toastMessage}</span>
          <button
            onClick={() => setToastMessage(null)}
            style={{
              background: "transparent",
              border: "none",
              color: "var(--text-muted)",
              cursor: "pointer",
              fontSize: "0.9rem",
            }}
          >
            ✕
          </button>
        </div>
      )}

      <main className="app-container">
        {currentUser?.role === "admin" && adminViewMode === "admin" ? (
          <AdminDashboardView
            onOpenAccountSettings={() => setIsAccountSettingsOpen(true)}
            onSwitchToWorkspace={() => setAdminViewMode("workspace")}
          />
        ) : !inspectionData || appStage === "upload" ? (
          <div style={{ maxWidth: "1400px", width: "100%", margin: "0.75rem auto" }}>
            <div style={{ marginBottom: "1.25rem", textAlign: "center" }}>
              <h2 style={{ fontSize: "1.85rem", fontWeight: 800, letterSpacing: "-0.025em", marginBottom: "0.4rem", color: "var(--text-primary)" }}>
                Local Data Ingestion & Analytics Platform
              </h2>
              <p style={{ color: "var(--text-secondary)", fontSize: "0.95rem", lineHeight: "1.5", maxWidth: "750px", margin: "0 auto" }}>
                Upload your raw Excel or CSV datasets, or resume an existing project draft from your recent history below.
              </p>
            </div>

            <UploadZone onUploadSuccess={handleUploadSuccess} />

            {/* Recent Projects & Drafts Section */}
            <RecentProjectsView
              onResumeProject={handleResumeProject}
              onRefreshTrigger={refreshProjectsTrigger}
            />
          </div>
        ) : appStage === "inspection" ? (
          <InspectionView
            inspection={inspectionData}
            onReset={handleReset}
            onUpdateInspection={(updated) => {
              setInspectionData(updated);
              handleSaveDraft(false, "inspection", undefined, { inspection: updated });
            }}
            onConfirmReadiness={handleConfirmReadiness}
            onSaveDraftAndExit={handleNavigateHome}
          />
        ) : appStage === "theme_selection" ? (
          <ThemeSelectionView
            inspection={inspectionData}
            onBack={handleBackToInspection}
            onReset={handleReset}
            onProceedNext={handleProceedNext}
            onSelectTheme={(theme) => {
              setSelectedTheme(theme);
              const updatedConfig = dashboardConfig ? { ...dashboardConfig, theme_id: theme.id } : null;
              if (updatedConfig) {
                setDashboardConfig(updatedConfig);
              }
              handleSaveDraft(false, "theme_selection", undefined, { theme, config: updatedConfig });
            }}
            initialThemeId={selectedTheme?.id || "midnight-executive"}
            onSaveDraftAndExit={handleNavigateHome}
          />
        ) : appStage === "dashboard_config" ? (
          <DashboardConfigView
            inspection={inspectionData}
            theme={selectedTheme || defaultTheme}
            initialStep={configSubstep}
            initialConfig={dashboardConfig}
            onConfigChange={(updated) => setDashboardConfig(updated)}
            onStepChange={(step) => {
              setConfigSubstep(step);
              handleSaveDraft(false, "dashboard_config", undefined, { substep: step });
            }}
            onBackToTheme={() => {
              setAppStage("theme_selection");
              handleSaveDraft(false, "theme_selection");
            }}
            onReset={handleReset}
            onSaveDraftAndExit={handleNavigateHome}
            onLaunchDashboard={(config) => {
              setDashboardConfig(config);
              setAppStage("dashboard_runtime");
              handleSaveDraft(false, "dashboard_runtime", "completed", { config });
            }}
          />
        ) : (
          dashboardConfig && (
            <DashboardView
              inspection={inspectionData}
              theme={selectedTheme || defaultTheme}
              initialConfig={dashboardConfig}
              isPresentationMode={isPresentationMode}
              onTogglePresentationMode={() => setIsPresentationMode((p) => !p)}
              onBackToConfig={() => {
                setIsPresentationMode(false);
                setAppStage("dashboard_config");
                handleSaveDraft(false, "dashboard_config");
              }}
              onReset={() => {
                setIsPresentationMode(false);
                handleReset();
              }}
            />
          )
        )}
      </main>
    </>
  );
}

export default App;
