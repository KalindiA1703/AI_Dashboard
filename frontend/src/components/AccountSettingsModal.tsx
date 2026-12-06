import React, { useState, useEffect, useRef } from "react";
import type { AuthUser, AuthWorkspace } from "../types";
import { apiFetch } from "../config/api";

interface AccountSettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentUser: AuthUser;
  onProfileUpdated: (user: AuthUser, workspace?: AuthWorkspace) => void;
}

export const AccountSettingsModal: React.FC<AccountSettingsModalProps> = ({
  isOpen,
  onClose,
  currentUser,
  onProfileUpdated,
}) => {
  const [activeTab, setActiveTab] = useState<"profile" | "password">("profile");
  const [email, setEmail] = useState(currentUser.email || "");
  const [fullName, setFullName] = useState(currentUser.full_name || "");
  const [username, setUsername] = useState(currentUser.username || "");
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileMsg, setProfileMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [passwordSaving, setPasswordSaving] = useState(false);
  const [passwordMsg, setPasswordMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const wasOpenRef = useRef(false);

  useEffect(() => {
    if (isOpen && !wasOpenRef.current) {
      setEmail(currentUser.email || "");
      setFullName(currentUser.full_name || "");
      setUsername(currentUser.username || "");
      setProfileMsg(null);
      setPasswordMsg(null);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    }
    wasOpenRef.current = isOpen;
  }, [isOpen, currentUser]);

  if (!isOpen) return null;

  const inputStyle: React.CSSProperties = {
    width: "100%",
    padding: "0.65rem 0.85rem",
    background: "var(--bg-input)",
    border: "1px solid var(--border-subtle)",
    borderRadius: "var(--radius-sm)",
    color: "var(--text-primary)",
    fontSize: "0.92rem",
    outline: "none",
  };

  const labelStyle: React.CSSProperties = {
    display: "block",
    fontSize: "0.82rem",
    fontWeight: 600,
    color: "var(--text-secondary)",
    marginBottom: "0.35rem",
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setProfileMsg(null);
    if (!email.trim()) {
      setProfileMsg({ type: "error", text: "Email ID is required." });
      return;
    }
    if (!username.trim()) {
      setProfileMsg({ type: "error", text: "Username is required." });
      return;
    }

    setProfileSaving(true);
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 25000);
    try {
      const resp = await apiFetch("/api/auth/profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          email: email.trim(),
          full_name: fullName.trim(),
          username: username.trim(),
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        setProfileMsg({ type: "error", text: data?.detail || "Could not update profile." });
        return;
      }
      if (data?.user) {
        onProfileUpdated(data.user, data.workspace);
      }
      setProfileMsg({ type: "success", text: "Profile updated successfully." });
    } catch (err: any) {
      if (err?.name === "AbortError") {
        setProfileMsg({ type: "error", text: "Request timed out. Please try again." });
      } else {
        setProfileMsg({ type: "error", text: "Connection error. Please try again." });
      }
    } finally {
      window.clearTimeout(timeoutId);
      setProfileSaving(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPasswordMsg(null);
    if (!currentPassword) {
      setPasswordMsg({ type: "error", text: "Please enter your current password." });
      return;
    }
    if (newPassword.length < 8) {
      setPasswordMsg({ type: "error", text: "New password must be at least 8 characters long." });
      return;
    }
    if (newPassword !== confirmPassword) {
      setPasswordMsg({ type: "error", text: "New passwords do not match." });
      return;
    }

    setPasswordSaving(true);
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 25000);
    try {
      const resp = await apiFetch("/api/auth/change-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        setPasswordMsg({ type: "error", text: data?.detail || "Could not change password." });
        return;
      }
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setPasswordMsg({ type: "success", text: "Password updated successfully." });
    } catch (err: any) {
      if (err?.name === "AbortError") {
        setPasswordMsg({ type: "error", text: "Request timed out. Please try again." });
      } else {
        setPasswordMsg({ type: "error", text: "Connection error. Please try again." });
      }
    } finally {
      window.clearTimeout(timeoutId);
      setPasswordSaving(false);
    }
  };

  return (
    <div
      className="modal-backdrop-responsive"
      role="dialog"
      aria-modal="true"
      aria-labelledby="account-settings-title"
      onClick={onClose}
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(3, 7, 18, 0.78)",
        backdropFilter: "blur(8px)",
        zIndex: 9995,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "1rem",
      }}
    >
      <div
        className="card modal-card-responsive"
        onClick={(e) => e.stopPropagation()}
        style={{
          width: "100%",
          maxWidth: "500px",
          maxHeight: "90vh",
          overflowY: "auto",
          padding: "1.5rem 1.75rem",
          background: "linear-gradient(160deg, rgba(24, 34, 52, 0.98), rgba(15, 23, 42, 0.98))",
          border: "1px solid rgba(99, 102, 241, 0.35)",
          boxShadow: "0 24px 60px rgba(0, 0, 0, 0.65)",
        }}
      >
        {/* Header */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "1rem", marginBottom: "1rem" }}>
          <div>
            <h2 id="account-settings-title" style={{ margin: 0, fontSize: "1.2rem", fontWeight: 700, color: "var(--text-primary)" }}>
              Account Settings
            </h2>
            <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)", marginTop: "0.2rem", display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
              <span>{currentUser.email}</span>
              {currentUser.role === "admin" && (
                <span className="badge badge-phase" style={{ fontSize: "0.68rem", padding: "0.15rem 0.5rem" }}>
                  ADMIN
                </span>
              )}
            </div>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onClose}
            style={{ padding: "0.35rem 0.7rem", fontSize: "0.85rem", minHeight: "36px" }}
            aria-label="Close account settings"
          >
            ✕
          </button>
        </div>

        {/* Tabs */}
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
            onClick={() => setActiveTab("profile")}
            style={{
              padding: "0.5rem 0.75rem",
              borderRadius: "6px",
              border: "none",
              cursor: "pointer",
              fontWeight: 700,
              fontSize: "0.84rem",
              background: activeTab === "profile" ? "var(--accent-primary)" : "transparent",
              color: activeTab === "profile" ? "#fff" : "var(--text-secondary)",
            }}
          >
            Edit Profile
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("password")}
            style={{
              padding: "0.5rem 0.75rem",
              borderRadius: "6px",
              border: "none",
              cursor: "pointer",
              fontWeight: 700,
              fontSize: "0.84rem",
              background: activeTab === "password" ? "var(--accent-primary)" : "transparent",
              color: activeTab === "password" ? "#fff" : "var(--text-secondary)",
            }}
          >
            Change Password
          </button>
        </div>

        {activeTab === "profile" ? (
          <form onSubmit={handleSaveProfile} style={{ display: "flex", flexDirection: "column", gap: "0.95rem" }}>
            {profileMsg && (
              <div className={`alert-banner ${profileMsg.type === "success" ? "alert-success" : "alert-error"}`} style={{ marginBottom: 0 }}>
                <span>{profileMsg.text}</span>
              </div>
            )}

            <div>
              <label htmlFor="profile-email" style={labelStyle}>Email ID</label>
              <input
                id="profile-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                required
                style={inputStyle}
              />
            </div>

            <div>
              <label htmlFor="profile-fullname" style={labelStyle}>Full Name</label>
              <input
                id="profile-fullname"
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Your display name (spaces allowed)"
                style={inputStyle}
              />
            </div>

            <div>
              <label htmlFor="profile-username" style={labelStyle}>Username</label>
              <input
                id="profile-username"
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. kalindi.jr"
                required
                style={inputStyle}
              />
              <div style={{ fontSize: "0.72rem", color: "var(--text-muted)", marginTop: "0.25rem" }}>
                3–32 characters using lowercase letters, numbers, <code>.</code>, <code>_</code> or <code>-</code> (no spaces).
              </div>
            </div>

            <button type="submit" disabled={profileSaving} className="btn btn-primary" style={{ width: "100%", marginTop: "0.25rem" }}>
              {profileSaving ? "Saving Profile..." : "Save Profile Changes"}
            </button>
          </form>
        ) : (
          <form onSubmit={handleChangePassword} style={{ display: "flex", flexDirection: "column", gap: "0.95rem" }}>
            {passwordMsg && (
              <div className={`alert-banner ${passwordMsg.type === "success" ? "alert-success" : "alert-error"}`} style={{ marginBottom: 0 }}>
                <span>{passwordMsg.text}</span>
              </div>
            )}

            <div>
              <label htmlFor="current-password" style={labelStyle}>Current Password</label>
              <input
                id="current-password"
                type="password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                placeholder="Enter current password"
                required
                style={inputStyle}
              />
            </div>

            <div>
              <label htmlFor="new-password" style={labelStyle}>
                New Password <span style={{ color: "var(--text-muted)", fontWeight: 400 }}>(min. 8 characters)</span>
              </label>
              <input
                id="new-password"
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Enter new password"
                required
                style={inputStyle}
              />
            </div>

            <div>
              <label htmlFor="confirm-new-password" style={labelStyle}>Confirm New Password</label>
              <input
                id="confirm-new-password"
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter new password"
                required
                style={inputStyle}
              />
            </div>

            <button type="submit" disabled={passwordSaving} className="btn btn-primary" style={{ width: "100%", marginTop: "0.25rem" }}>
              {passwordSaving ? "Updating Password..." : "Update Password"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
};
