import React, { useState } from "react";

interface LoginPageProps {
  selectedPlan?: string | null;
  onLoginSuccess: () => void;
  onBackToLanding: () => void;
}

export const LoginPage: React.FC<LoginPageProps> = ({
  selectedPlan,
  onLoginSuccess,
  onBackToLanding,
}) => {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (username.trim() === "111" && password.trim() === "111") {
      onLoginSuccess();
    } else {
      setError("Invalid username or password. For testing access, enter 111 for both.");
    }
  };

  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      {/* Top Bar */}
      <header className="app-header">
        <div className="header-content">
          <div className="logo-group" onClick={onBackToLanding} style={{ cursor: "pointer" }}>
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

          <button
            type="button"
            className="btn btn-secondary"
            onClick={onBackToLanding}
            style={{ fontSize: "0.85rem", padding: "0.45rem 0.95rem" }}
          >
            ← Back to Home
          </button>
        </div>
      </header>

      {/* Centered Login Card */}
      <main
        style={{
          flex: 1,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          padding: "2rem 1rem",
        }}
      >
        <div
          className="card"
          style={{
            width: "100%",
            maxWidth: "430px",
            padding: "2rem 2.25rem",
            background: "linear-gradient(160deg, rgba(24, 34, 52, 0.96), rgba(15, 23, 42, 0.96))",
            border: "1px solid rgba(99, 102, 241, 0.35)",
            boxShadow: "0 20px 50px rgba(0, 0, 0, 0.5)",
          }}
        >
          <div style={{ textAlign: "center", marginBottom: "1.5rem" }}>
            <div
              className="logo-icon"
              style={{ width: "48px", height: "48px", margin: "0 auto 0.85rem" }}
            >
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M3 3v18h18" />
                <path d="m19 9-5 5-4-4-3 3" />
              </svg>
            </div>
            <h2 style={{ fontSize: "1.5rem", fontWeight: 800, marginBottom: "0.3rem" }}>
              Sign In to Your Workspace
            </h2>
            <p style={{ fontSize: "0.86rem", color: "var(--text-secondary)", margin: 0 }}>
              Access data ingestion, cleaning, and executive dashboard builder
            </p>
            {selectedPlan && (
              <div style={{ marginTop: "0.65rem" }}>
                <span className="badge badge-secure" style={{ fontSize: "0.72rem" }}>
                  Selected: {selectedPlan}
                </span>
              </div>
            )}
          </div>

          {error && (
            <div className="alert-banner alert-error" style={{ marginBottom: "1rem", fontSize: "0.84rem" }}>
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
            <div>
              <label
                htmlFor="login-username"
                style={{ display: "block", fontSize: "0.82rem", fontWeight: 600, color: "var(--text-secondary)", marginBottom: "0.35rem" }}
              >
                Username
              </label>
              <input
                id="login-username"
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Enter username (111)"
                autoFocus
                style={{
                  width: "100%",
                  padding: "0.68rem 0.9rem",
                  background: "var(--bg-input)",
                  border: "1px solid var(--border-subtle)",
                  borderRadius: "var(--radius-sm)",
                  color: "var(--text-primary)",
                  fontSize: "0.95rem",
                  outline: "none",
                }}
              />
            </div>

            <div>
              <label
                htmlFor="login-password"
                style={{ display: "block", fontSize: "0.82rem", fontWeight: 600, color: "var(--text-secondary)", marginBottom: "0.35rem" }}
              >
                Password
              </label>
              <input
                id="login-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password (111)"
                style={{
                  width: "100%",
                  padding: "0.68rem 0.9rem",
                  background: "var(--bg-input)",
                  border: "1px solid var(--border-subtle)",
                  borderRadius: "var(--radius-sm)",
                  color: "var(--text-primary)",
                  fontSize: "0.95rem",
                  outline: "none",
                }}
              />
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              style={{ width: "100%", padding: "0.75rem", fontSize: "0.95rem", fontWeight: 700, marginTop: "0.25rem" }}
            >
              Sign In & Continue →
            </button>
          </form>

          <div
            style={{
              marginTop: "1.25rem",
              padding: "0.65rem 0.85rem",
              borderRadius: "var(--radius-sm)",
              background: "rgba(16, 185, 129, 0.08)",
              border: "1px solid rgba(16, 185, 129, 0.28)",
              fontSize: "0.78rem",
              color: "#6ee7b7",
              textAlign: "center",
            }}
          >
            🧪 <strong>Testing Access:</strong> Username <code>111</code> • Password <code>111</code>
          </div>
        </div>
      </main>
    </div>
  );
};
