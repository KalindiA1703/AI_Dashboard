import React, { useState } from "react";
import type { AuthResponse } from "../types";
import { apiFetch, setAuthToken } from "../config/api";

interface LoginPageProps {
  selectedPlan?: string | null;
  initialMode?: "login" | "signup";
  onLoginSuccess: (auth: AuthResponse) => void;
  onBackToLanding: () => void;
}

export const LoginPage: React.FC<LoginPageProps> = ({
  selectedPlan,
  initialMode = "login",
  onLoginSuccess,
  onBackToLanding,
}) => {
  const [mode, setMode] = useState<"login" | "signup">(initialMode);
  const [identifier, setIdentifier] = useState("");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const switchMode = (nextMode: "login" | "signup") => {
    setMode(nextMode);
    setError(null);
    setPassword("");
    setConfirmPassword("");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (mode === "signup") {
      if (!email.trim() || !username.trim() || !password) {
        setError("Email, username, and password are required.");
        return;
      }
      if (password.length < 8) {
        setError("Password must be at least 8 characters long.");
        return;
      }
      if (password !== confirmPassword) {
        setError("Passwords do not match.");
        return;
      }
    } else {
      if (!identifier.trim() || !password) {
        setError("Please enter your email or username and password.");
        return;
      }
    }

    setIsSubmitting(true);
    try {
      const endpoint = mode === "signup" ? "/api/auth/signup" : "/api/auth/login";
      const body =
        mode === "signup"
          ? {
              email: email.trim(),
              username: username.trim(),
              full_name: fullName.trim(),
              password,
              plan_tier: selectedPlan || "free",
            }
          : {
              identifier: identifier.trim(),
              password,
            };

      const resp = await apiFetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });

      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        setError(data?.detail || "Authentication failed. Please check your details.");
        return;
      }

      if (data?.access_token) {
        setAuthToken(data.access_token);
      }
      onLoginSuccess(data as AuthResponse);
    } catch {
      setError("Could not reach the server. Please verify the backend is running.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const inputStyle: React.CSSProperties = {
    width: "100%",
    padding: "0.68rem 0.9rem",
    background: "var(--bg-input)",
    border: "1px solid var(--border-subtle)",
    borderRadius: "var(--radius-sm)",
    color: "var(--text-primary)",
    fontSize: "0.94rem",
    outline: "none",
  };

  const labelStyle: React.CSSProperties = {
    display: "block",
    fontSize: "0.82rem",
    fontWeight: 600,
    color: "var(--text-secondary)",
    marginBottom: "0.35rem",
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

      {/* Centered Auth Card */}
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
            maxWidth: "460px",
            padding: "2rem 2.25rem",
            background: "linear-gradient(160deg, rgba(24, 34, 52, 0.96), rgba(15, 23, 42, 0.96))",
            border: "1px solid rgba(99, 102, 241, 0.35)",
            boxShadow: "0 20px 50px rgba(0, 0, 0, 0.5)",
          }}
        >
          <div style={{ textAlign: "center", marginBottom: "1.25rem" }}>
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
              {mode === "signup" ? "Create Your Personal Workspace" : "Sign In to Your Workspace"}
            </h2>
            <p style={{ fontSize: "0.86rem", color: "var(--text-secondary)", margin: 0 }}>
              {mode === "signup"
                ? "Your datasets, drafts, and dashboards stay private inside your own account"
                : "Access your private datasets, saved drafts, and executive dashboards"}
            </p>
            {selectedPlan && (
              <div style={{ marginTop: "0.65rem" }}>
                <span className="badge badge-secure" style={{ fontSize: "0.72rem" }}>
                  Selected: {selectedPlan}
                </span>
              </div>
            )}
          </div>

          {/* Mode Tabs */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: "0.4rem",
              padding: "0.3rem",
              background: "rgba(15, 23, 42, 0.75)",
              border: "1px solid var(--border-subtle)",
              borderRadius: "var(--radius-sm)",
              marginBottom: "1.25rem",
            }}
          >
            <button
              type="button"
              onClick={() => switchMode("login")}
              style={{
                padding: "0.52rem 0.75rem",
                borderRadius: "6px",
                border: "none",
                cursor: "pointer",
                fontWeight: 700,
                fontSize: "0.86rem",
                background: mode === "login" ? "var(--accent-indigo)" : "transparent",
                color: mode === "login" ? "#fff" : "var(--text-secondary)",
              }}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => switchMode("signup")}
              style={{
                padding: "0.52rem 0.75rem",
                borderRadius: "6px",
                border: "none",
                cursor: "pointer",
                fontWeight: 700,
                fontSize: "0.86rem",
                background: mode === "signup" ? "var(--accent-indigo)" : "transparent",
                color: mode === "signup" ? "#fff" : "var(--text-secondary)",
              }}
            >
              Create Account
            </button>
          </div>

          {error && (
            <div className="alert-banner alert-error" style={{ marginBottom: "1rem", fontSize: "0.84rem" }}>
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: "0.95rem" }}>
            {mode === "signup" ? (
              <>
                <div>
                  <label htmlFor="signup-fullname" style={labelStyle}>
                    Full Name <span style={{ color: "var(--text-muted)", fontWeight: 400 }}>(optional)</span>
                  </label>
                  <input
                    id="signup-fullname"
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g. Aarav Mehta"
                    style={inputStyle}
                  />
                </div>

                <div>
                  <label htmlFor="signup-email" style={labelStyle}>
                    Email ID
                  </label>
                  <input
                    id="signup-email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@company.com"
                    autoFocus
                    required
                    style={inputStyle}
                  />
                </div>

                <div>
                  <label htmlFor="signup-username" style={labelStyle}>
                    Username
                  </label>
                  <input
                    id="signup-username"
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="e.g. aarav.analytics"
                    required
                    style={inputStyle}
                  />
                </div>
              </>
            ) : (
              <div>
                <label htmlFor="login-identifier" style={labelStyle}>
                  Email ID or Username
                </label>
                <input
                  id="login-identifier"
                  type="text"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="Enter your email or username"
                  autoFocus
                  required
                  style={inputStyle}
                />
              </div>
            )}

            <div>
              <label htmlFor="auth-password" style={labelStyle}>
                Password {mode === "signup" && <span style={{ color: "var(--text-muted)", fontWeight: 400 }}>(min. 8 characters)</span>}
              </label>
              <input
                id="auth-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === "signup" ? "Create a strong password" : "Enter password"}
                required
                style={inputStyle}
              />
            </div>

            {mode === "signup" && (
              <div>
                <label htmlFor="signup-confirm-password" style={labelStyle}>
                  Confirm Password
                </label>
                <input
                  id="signup-confirm-password"
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Re-enter password"
                  required
                  style={inputStyle}
                />
              </div>
            )}

            <button
              type="submit"
              disabled={isSubmitting}
              className="btn btn-primary"
              style={{ width: "100%", padding: "0.75rem", fontSize: "0.95rem", fontWeight: 700, marginTop: "0.25rem" }}
            >
              {isSubmitting
                ? mode === "signup"
                  ? "Creating Workspace..."
                  : "Signing In..."
                : mode === "signup"
                ? "Create Account & Open Workspace →"
                : "Sign In & Continue →"}
            </button>
          </form>
        </div>
      </main>
    </div>
  );
};
