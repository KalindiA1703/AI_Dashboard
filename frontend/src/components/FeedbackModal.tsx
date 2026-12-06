import React, { useState } from "react";
import type { DashboardTheme } from "../types";
import { apiFetch } from "../config/api";

interface FeedbackModalProps {
  isOpen: boolean;
  onClose: () => void;
  theme: DashboardTheme;
  dashboardTitle: string;
  datasetId: string;
  onSubmitted?: () => void;
}

const FEEDBACK_EMAIL_ENDPOINT = "https://formsubmit.co/ajax/kalindisaxena173@gmail.com";

const EXPERIENCE_OPTIONS = ["Excellent", "Good", "Average", "Poor"] as const;
const EASE_OPTIONS = ["Very easy", "Somewhat easy", "Difficult"] as const;
const FEATURE_OPTIONS = [
  "Data Inspection",
  "Data Cleaning",
  "KPI Creation",
  "Dashboard Generation",
] as const;
const AI_PERFORMANCE_OPTIONS = ["Yes", "Partially", "No"] as const;
const RETURN_OPTIONS = ["Definitely", "Maybe", "No"] as const;

export const FeedbackModal: React.FC<FeedbackModalProps> = ({
  isOpen,
  onClose,
  theme,
  dashboardTitle,
  datasetId,
  onSubmitted,
}) => {
  const [name, setName] = useState("");
  const [designation, setDesignation] = useState("");
  const [place, setPlace] = useState("");
  const [field, setField] = useState("");

  const [overallExperience, setOverallExperience] = useState("");
  const [easeOfUse, setEaseOfUse] = useState("");
  const [featuresTried, setFeaturesTried] = useState<string[]>(["Dashboard Generation"]);
  const [aiPerformed, setAiPerformed] = useState("");
  const [errorsFaced, setErrorsFaced] = useState("");
  const [improvements, setImprovements] = useState("");
  const [wouldUseAgain, setWouldUseAgain] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState(false);

  if (!isOpen) return null;

  const toggleFeature = (feature: string) => {
    setFeaturesTried((prev) =>
      prev.includes(feature) ? prev.filter((f) => f !== feature) : [...prev, feature]
    );
  };

  const resetForm = () => {
    setName("");
    setDesignation("");
    setPlace("");
    setField("");
    setOverallExperience("");
    setEaseOfUse("");
    setFeaturesTried(["Dashboard Generation"]);
    setAiPerformed("");
    setErrorsFaced("");
    setImprovements("");
    setWouldUseAgain("");
    setErrorMsg(null);
    setSubmitted(false);
  };

  const handleClose = () => {
    if (submitted) {
      resetForm();
    }
    onClose();
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    if (!name.trim() || !designation.trim() || !place.trim() || !field.trim()) {
      setErrorMsg("Please fill in your Name, Designation, Place, and Field.");
      return;
    }
    if (!overallExperience || !easeOfUse || !aiPerformed || !wouldUseAgain) {
      setErrorMsg("Please answer all multiple-choice questions.");
      return;
    }
    if (featuresTried.length === 0) {
      setErrorMsg("Please select at least one feature you tried.");
      return;
    }

    setSubmitting(true);

    const submittedAt = new Date().toLocaleString();
    const emailPayload = {
      _subject: `Feedback Submitted for Your Dashboard — ${name.trim()} (${designation.trim()})`,
      _template: "table",
      _captcha: "false",
      "Notification": "Feedback submitted for your dashboard",
      "Dashboard Title": dashboardTitle || "Executive Dashboard",
      "Name": name.trim(),
      "Designation": designation.trim(),
      "Place": place.trim(),
      "Field / Industry": field.trim(),
      "1. Overall Experience": overallExperience,
      "2. Easy to Use": easeOfUse,
      "3. Features Tried": featuresTried.join(", "),
      "4. AI Performed as Expected": aiPerformed,
      "5. Errors or Difficulties": errorsFaced.trim() || "None reported",
      "6. Suggested Improvements": improvements.trim() || "None provided",
      "7. Would Use Platform Again": wouldUseAgain,
      "Submitted At": submittedAt,
    };

    const backendPayload = {
      name: name.trim(),
      designation: designation.trim(),
      place: place.trim(),
      field: field.trim(),
      overall_experience: overallExperience,
      ease_of_use: easeOfUse,
      features_tried: featuresTried,
      ai_performed_as_expected: aiPerformed,
      errors_or_difficulties: errorsFaced.trim(),
      improvements_suggested: improvements.trim(),
      would_use_again: wouldUseAgain,
      dashboard_title: dashboardTitle,
      dataset_id: datasetId,
    };

    try {
      const [emailResult, dbResult] = await Promise.allSettled([
        fetch(FEEDBACK_EMAIL_ENDPOINT, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          body: JSON.stringify(emailPayload),
        }),
        apiFetch(`/api/feedback`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(backendPayload),
        }),
      ]);

      let emailOk = false;
      if (emailResult.status === "fulfilled" && emailResult.value.ok) {
        try {
          const data = await emailResult.value.json();
          emailOk = data?.success === "true" || data?.success === true || emailResult.value.ok;
        } catch {
          emailOk = true;
        }
      }

      const dbOk = dbResult.status === "fulfilled" && dbResult.value.ok;

      if (!emailOk && !dbOk) {
        setErrorMsg(
          "Could not send feedback right now. Please check your internet connection and try again."
        );
        return;
      }

      setSubmitted(true);
      onSubmitted?.();
    } catch {
      setErrorMsg("Network error while submitting feedback. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  const inputStyle: React.CSSProperties = {
    width: "100%",
    padding: "0.58rem 0.8rem",
    background: "var(--bg-input)",
    border: `1px solid ${theme.palette.border}`,
    borderRadius: "var(--radius-sm)",
    color: theme.palette.textPrimary,
    fontSize: "0.86rem",
    outline: "none",
    boxSizing: "border-box",
  };

  const labelStyle: React.CSSProperties = {
    display: "block",
    fontSize: "0.8rem",
    fontWeight: 600,
    color: theme.palette.textPrimary,
    marginBottom: "0.35rem",
  };

  const renderSingleChoice = (
    questionLabel: string,
    options: readonly string[],
    selected: string,
    onSelect: (val: string) => void
  ) => (
    <div>
      <label style={labelStyle}>
        {questionLabel} <span style={{ color: "#f87171" }}>*</span>
      </label>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
        {options.map((opt) => {
          const isSelected = selected === opt;
          return (
            <button
              key={opt}
              type="button"
              onClick={() => onSelect(opt)}
              style={{
                padding: "0.42rem 0.85rem",
                borderRadius: "var(--radius-full)",
                fontSize: "0.8rem",
                fontWeight: isSelected ? 700 : 500,
                cursor: "pointer",
                border: isSelected
                  ? `1.5px solid ${theme.palette.primary}`
                  : `1px solid ${theme.palette.border}`,
                background: isSelected ? `${theme.palette.primary}28` : "rgba(255,255,255,0.03)",
                color: isSelected ? theme.palette.textPrimary : theme.palette.textSecondary,
                transition: "all 0.15s ease",
              }}
            >
              {isSelected ? "✓ " : ""}
              {opt}
            </button>
          );
        })}
      </div>
    </div>
  );

  return (
    <div
      className="no-print modal-backdrop-responsive"
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(3, 7, 18, 0.78)",
        backdropFilter: "blur(6px)",
        zIndex: 1200,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "1rem",
      }}
      onClick={handleClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="feedback-modal-title"
        className="modal-card-responsive"
        onClick={(e) => e.stopPropagation()}
        style={{
          width: "100%",
          maxWidth: "660px",
          maxHeight: "90vh",
          overflowY: "auto",
          background: theme.palette.cardBg,
          border: `1px solid ${theme.palette.border}`,
          borderRadius: "var(--radius-md)",
          boxShadow: "0 24px 60px rgba(0, 0, 0, 0.6)",
          padding: "1.5rem 1.75rem",
          color: theme.palette.textPrimary,
        }}
      >
        {/* Modal Header */}
        <div
          style={{
            display: "flex",
            alignItems: "flex-start",
            justifyContent: "space-between",
            gap: "1rem",
            marginBottom: "1.15rem",
            paddingBottom: "0.85rem",
            borderBottom: `1px solid ${theme.palette.border}`,
          }}
        >
          <div>
            <h2
              id="feedback-modal-title"
              style={{ margin: 0, fontSize: "1.22rem", fontWeight: 800 }}
            >
              💬 Share Your Dashboard Feedback
            </h2>
            <p
              style={{
                margin: "0.25rem 0 0 0",
                fontSize: "0.82rem",
                color: theme.palette.textSecondary,
              }}
            >
              Your response goes directly to the creator as a notification and helps improve the platform.
            </p>
          </div>
          <button
            type="button"
            onClick={handleClose}
            aria-label="Close feedback modal"
            style={{
              background: "transparent",
              border: `1px solid ${theme.palette.border}`,
              color: theme.palette.textSecondary,
              borderRadius: "var(--radius-sm)",
              width: "30px",
              height: "30px",
              cursor: "pointer",
              fontSize: "1rem",
              flexShrink: 0,
            }}
          >
            ✕
          </button>
        </div>

        {submitted ? (
          <div style={{ textAlign: "center", padding: "1.75rem 1rem" }}>
            <div style={{ fontSize: "2.6rem", marginBottom: "0.6rem" }}>🎉</div>
            <h3 style={{ margin: "0 0 0.5rem 0", fontSize: "1.2rem", fontWeight: 800 }}>
              Thank You for Your Feedback!
            </h3>
            <p
              style={{
                margin: "0 auto 1.4rem",
                maxWidth: "440px",
                fontSize: "0.88rem",
                color: theme.palette.textSecondary,
                lineHeight: 1.55,
              }}
            >
              Your feedback has been submitted and a notification has been sent for this dashboard.
            </p>
            <div style={{ display: "flex", justifyContent: "center", gap: "0.75rem" }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={handleClose}
                style={{ padding: "0.55rem 1.4rem", fontSize: "0.86rem" }}
              >
                Back to Dashboard
              </button>
            </div>
          </div>
        ) : (
          <form
            onSubmit={handleSubmit}
            style={{ display: "flex", flexDirection: "column", gap: "1.1rem" }}
          >
            {errorMsg && (
              <div className="alert-banner alert-error" style={{ fontSize: "0.83rem" }}>
                <span>{errorMsg}</span>
              </div>
            )}

            {/* Reviewer Details */}
            <div
              style={{
                padding: "0.95rem 1rem",
                borderRadius: "var(--radius-sm)",
                background: "rgba(255,255,255,0.03)",
                border: `1px solid ${theme.palette.border}`,
                display: "grid",
                gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                gap: "0.75rem",
              }}
            >
              <div>
                <label htmlFor="fb-name" style={labelStyle}>
                  Your Name <span style={{ color: "#f87171" }}>*</span>
                </label>
                <input
                  id="fb-name"
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Enter your full name"
                  style={inputStyle}
                  required
                />
              </div>
              <div>
                <label htmlFor="fb-designation" style={labelStyle}>
                  Designation <span style={{ color: "#f87171" }}>*</span>
                </label>
                <input
                  id="fb-designation"
                  type="text"
                  value={designation}
                  onChange={(e) => setDesignation(e.target.value)}
                  placeholder="e.g., Data Analyst, Manager"
                  style={inputStyle}
                  required
                />
              </div>
              <div>
                <label htmlFor="fb-place" style={labelStyle}>
                  Place <span style={{ color: "#f87171" }}>*</span>
                </label>
                <input
                  id="fb-place"
                  type="text"
                  value={place}
                  onChange={(e) => setPlace(e.target.value)}
                  placeholder="e.g., Bengaluru, Delhi, Remote"
                  style={inputStyle}
                  required
                />
              </div>
              <div>
                <label htmlFor="fb-field" style={labelStyle}>
                  Field / Industry <span style={{ color: "#f87171" }}>*</span>
                </label>
                <input
                  id="fb-field"
                  type="text"
                  value={field}
                  onChange={(e) => setField(e.target.value)}
                  placeholder="e.g., FinTech, Healthcare, IT"
                  style={inputStyle}
                  required
                />
              </div>
            </div>

            {/* Q1 */}
            {renderSingleChoice(
              "1. How was your overall experience?",
              EXPERIENCE_OPTIONS,
              overallExperience,
              setOverallExperience
            )}

            {/* Q2 */}
            {renderSingleChoice(
              "2. Was the platform easy to use?",
              EASE_OPTIONS,
              easeOfUse,
              setEaseOfUse
            )}

            {/* Q3 (Multi-select) */}
            <div>
              <label style={labelStyle}>
                3. Which feature did you try?{" "}
                <span style={{ color: theme.palette.textSecondary, fontWeight: 400 }}>
                  (Select all that apply)
                </span>{" "}
                <span style={{ color: "#f87171" }}>*</span>
              </label>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
                {FEATURE_OPTIONS.map((feat) => {
                  const isChecked = featuresTried.includes(feat);
                  return (
                    <button
                      key={feat}
                      type="button"
                      onClick={() => toggleFeature(feat)}
                      style={{
                        padding: "0.42rem 0.85rem",
                        borderRadius: "var(--radius-full)",
                        fontSize: "0.8rem",
                        fontWeight: isChecked ? 700 : 500,
                        cursor: "pointer",
                        border: isChecked
                          ? `1.5px solid ${theme.palette.secondary}`
                          : `1px solid ${theme.palette.border}`,
                        background: isChecked
                          ? `${theme.palette.secondary}26`
                          : "rgba(255,255,255,0.03)",
                        color: isChecked ? theme.palette.textPrimary : theme.palette.textSecondary,
                        transition: "all 0.15s ease",
                      }}
                    >
                      {isChecked ? "☑ " : "☐ "}
                      {feat}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Q4 */}
            {renderSingleChoice(
              "4. Did the AI perform as expected?",
              AI_PERFORMANCE_OPTIONS,
              aiPerformed,
              setAiPerformed
            )}

            {/* Q5 */}
            <div>
              <label htmlFor="fb-errors" style={labelStyle}>
                5. Did you face any errors or difficulties?
              </label>
              <input
                id="fb-errors"
                type="text"
                value={errorsFaced}
                onChange={(e) => setErrorsFaced(e.target.value)}
                placeholder="Short answer (or leave blank if none)"
                style={inputStyle}
              />
            </div>

            {/* Q6 */}
            <div>
              <label htmlFor="fb-improvements" style={labelStyle}>
                6. What improvements would you suggest?
              </label>
              <textarea
                id="fb-improvements"
                rows={3}
                value={improvements}
                onChange={(e) => setImprovements(e.target.value)}
                placeholder="Share your thoughts, feature requests, or suggestions..."
                style={{ ...inputStyle, resize: "vertical", minHeight: "76px" }}
              />
            </div>

            {/* Q7 */}
            {renderSingleChoice(
              "7. Would you use this platform again?",
              RETURN_OPTIONS,
              wouldUseAgain,
              setWouldUseAgain
            )}

            {/* Submit Actions */}
            <div
              style={{
                display: "flex",
                justifyContent: "flex-end",
                gap: "0.65rem",
                paddingTop: "0.6rem",
                borderTop: `1px solid ${theme.palette.border}`,
              }}
            >
              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleClose}
                disabled={submitting}
                style={{ padding: "0.55rem 1.05rem", fontSize: "0.85rem" }}
              >
                Cancel
              </button>
              <button
                id="submit-feedback-btn"
                type="submit"
                className="btn btn-primary"
                disabled={submitting}
                style={{ padding: "0.55rem 1.35rem", fontSize: "0.86rem", fontWeight: 700 }}
              >
                {submitting ? "Sending Feedback..." : "Submit Feedback →"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};
