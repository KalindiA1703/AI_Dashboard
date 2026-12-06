import React, { useState } from "react";

interface LandingPageProps {
  onGoToLogin: (selectedPlan?: string, mode?: "login" | "signup") => void;
}

export const LandingPage: React.FC<LandingPageProps> = ({ onGoToLogin }) => {
  const [billingCycle, setBillingCycle] = useState<"monthly" | "annual">("monthly");
  const [subscriptionNotice, setSubscriptionNotice] = useState<string | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const scrollToSection = (id: string) => {
    setMobileMenuOpen(false);
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: "smooth" });
  };

  const handlePlanSelect = (planName: string, isFree: boolean) => {
    if (isFree) {
      onGoToLogin(planName, "signup");
    } else {
      setSubscriptionNotice(
        `${planName} subscription checkout is opening soon. You can create a free Starter account right now!`
      );
    }
  };

  return (
    <div className="landing-shell">
      {/* Top Landing Navbar */}
      <header className="app-header">
        <div className="header-content landing-header-content">
          <div className="logo-group">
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

          <nav className="landing-nav desktop-only-flex">
            <button
              type="button"
              onClick={() => scrollToSection("features")}
              style={{ background: "none", border: "none", color: "var(--text-secondary)", cursor: "pointer", fontSize: "0.9rem", fontWeight: 500 }}
            >
              What It Does
            </button>
            <button
              type="button"
              onClick={() => scrollToSection("workflow")}
              style={{ background: "none", border: "none", color: "var(--text-secondary)", cursor: "pointer", fontSize: "0.9rem", fontWeight: 500 }}
            >
              How It Works
            </button>
            <button
              type="button"
              onClick={() => scrollToSection("pricing")}
              style={{ background: "none", border: "none", color: "var(--text-secondary)", cursor: "pointer", fontSize: "0.9rem", fontWeight: 500 }}
            >
              Pricing & Plans
            </button>
          </nav>

          <div className="landing-auth-actions desktop-only-flex">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => onGoToLogin(undefined, "login")}
              style={{ fontSize: "0.85rem", padding: "0.45rem 1rem" }}
            >
              Sign In
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onGoToLogin("Starter Free Plan", "signup")}
              style={{ fontSize: "0.85rem", padding: "0.48rem 1.15rem" }}
            >
              Create Free Account →
            </button>
          </div>

          {/* Mobile Compact Header Actions (hidden on desktop) */}
          <div className="mobile-only-flex" style={{ alignItems: "center", gap: "0.45rem", flexShrink: 0 }}>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onGoToLogin("Starter Free Plan", "signup")}
              style={{ fontSize: "0.78rem", padding: "0.42rem 0.78rem", minHeight: "38px" }}
            >
              Start Free
            </button>
            <button
              type="button"
              className="mobile-menu-btn"
              aria-label="Open navigation menu"
              aria-expanded={mobileMenuOpen}
              onClick={() => setMobileMenuOpen((prev) => !prev)}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
                <line x1="3" y1="6" x2="21" y2="6" />
                <line x1="3" y1="12" x2="21" y2="12" />
                <line x1="3" y1="18" x2="21" y2="18" />
              </svg>
            </button>
          </div>
        </div>
      </header>

      {/* Mobile Slide-Over Menu (only rendered when open on mobile) */}
      {mobileMenuOpen && (
        <div className="mobile-drawer-overlay" onClick={() => setMobileMenuOpen(false)}>
          <div className="mobile-drawer-sheet" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", paddingBottom: "0.65rem", borderBottom: "1px solid var(--border-subtle)" }}>
              <span style={{ fontWeight: 700, fontSize: "0.95rem", color: "var(--text-primary)" }}>Menu</span>
              <button
                type="button"
                className="mobile-menu-btn"
                aria-label="Close navigation menu"
                onClick={() => setMobileMenuOpen(false)}
              >
                ✕
              </button>
            </div>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ width: "100%", justifyContent: "flex-start" }}
              onClick={() => scrollToSection("features")}
            >
              ✨ What It Does
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ width: "100%", justifyContent: "flex-start" }}
              onClick={() => scrollToSection("workflow")}
            >
              🧭 How It Works
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ width: "100%", justifyContent: "flex-start" }}
              onClick={() => scrollToSection("pricing")}
            >
              💳 Pricing & Plans
            </button>
            <div style={{ borderTop: "1px solid var(--border-subtle)", paddingTop: "0.75rem", marginTop: "0.25rem", display: "flex", flexDirection: "column", gap: "0.6rem" }}>
              <button
                type="button"
                className="btn btn-secondary"
                style={{ width: "100%" }}
                onClick={() => {
                  setMobileMenuOpen(false);
                  onGoToLogin(undefined, "login");
                }}
              >
                Sign In
              </button>
              <button
                type="button"
                className="btn btn-primary"
                style={{ width: "100%" }}
                onClick={() => {
                  setMobileMenuOpen(false);
                  onGoToLogin("Starter Free Plan", "signup");
                }}
              >
                Create Free Account →
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Main Content */}
      <main style={{ flex: 1 }}>
        {/* HERO SECTION */}
        <section className="landing-hero">
          <div>
            <span
              className="badge badge-secure"
              style={{
                marginBottom: "1rem",
                display: "inline-flex",
                background: "rgba(99, 102, 241, 0.14)",
                borderColor: "rgba(99, 102, 241, 0.35)",
                color: "#c7d2fe",
              }}
            >
              <span className="badge-pulse-dot" />
              V4 Executive Suite • Live Now
            </span>

            <h2
              style={{
                fontSize: "clamp(2rem, 4vw, 3.1rem)",
                fontWeight: 800,
                lineHeight: 1.12,
                letterSpacing: "-0.03em",
                marginBottom: "1.1rem",
                color: "var(--text-primary)",
              }}
            >
              Turn Messy Excel & CSVs into{" "}
              <span
                style={{
                  background: "linear-gradient(135deg, var(--accent-primary), var(--accent-cyan), var(--accent-emerald))",
                  WebkitBackgroundClip: "text",
                  WebkitTextFillColor: "transparent",
                }}
              >
                Boardroom Dashboards
              </span>
            </h2>

            <p
              style={{
                fontSize: "1.05rem",
                color: "var(--text-secondary)",
                lineHeight: 1.65,
                marginBottom: "1.75rem",
                maxWidth: "590px",
              }}
            >
              An AI-guided, local-first analytics workspace for Sales, Marketing, HR, and Economic datasets. Clean irregularities with full Undo safety, build verified business KPIs, and launch interactive 2D & 3D dashboards without writing a single line of code.
            </p>

            <div className="landing-hero-cta" style={{ display: "flex", gap: "0.85rem", flexWrap: "wrap", marginBottom: "1.5rem" }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => onGoToLogin("Starter Free Plan")}
                style={{
                  fontSize: "0.98rem",
                  padding: "0.8rem 1.7rem",
                  boxShadow: "0 8px 24px rgba(99, 102, 241, 0.35)",
                }}
              >
                Login & Launch Platform →
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => scrollToSection("pricing")}
                style={{ fontSize: "0.95rem", padding: "0.8rem 1.4rem" }}
              >
                View Subscription Plans
              </button>
            </div>

            <div style={{ display: "flex", gap: "1.5rem", flexWrap: "wrap", fontSize: "0.82rem", color: "var(--text-muted)" }}>
              <span>✓ 100% Private Local Storage</span>
              <span>✓ Unlimited Step-by-Step Undo</span>
              <span>✓ Auto Standard & Advanced Mode</span>
            </div>

            <div
              style={{
                marginTop: "1rem",
                display: "inline-flex",
                alignItems: "center",
                gap: "0.55rem",
                padding: "0.55rem 0.9rem",
                borderRadius: "var(--radius-md)",
                background: "rgba(16, 185, 129, 0.08)",
                border: "1px solid rgba(16, 185, 129, 0.28)",
                fontSize: "0.82rem",
                color: "#cbd5e1",
                lineHeight: 1.45,
                maxWidth: "590px",
              }}
            >
              <span aria-hidden="true" style={{ fontSize: "0.95rem", flexShrink: 0 }}>🔒</span>
              <span>
                <strong style={{ color: "#6ee7b7" }}>100% Data Safety &amp; Privacy</strong> — Your datasets remain strictly private inside your isolated workspace and are never shared.
              </span>
            </div>
          </div>

          {/* Executive Product Preview Card */}
          <div
            className="card"
            style={{
              background: "linear-gradient(160deg, rgba(24, 34, 52, 0.96), rgba(15, 23, 42, 0.96))",
              border: "1px solid rgba(99, 102, 241, 0.35)",
              boxShadow: "0 20px 50px rgba(0, 0, 0, 0.55)",
              padding: "1.5rem",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem", marginBottom: "1.1rem" }}>
              <div style={{ fontSize: "0.85rem", fontWeight: 700, color: "var(--text-primary)" }}>
                Executive Sales & Marketing Snapshot
              </div>
              <span className="badge badge-secure" style={{ fontSize: "0.7rem" }}>
                ⚡ Live AI Preview
              </span>
            </div>

            {/* Sample KPI Row */}
            <div className="landing-kpi-grid">
              {[
                { label: "Net Profit", val: "₹20.4L", color: "var(--accent-emerald)" },
                { label: "ROAS", val: "5.40x", color: "var(--accent-cyan)" },
                { label: "Profit Margin", val: "78.4%", color: "#a5b4fc" },
              ].map((kpi) => (
                <div
                  key={kpi.label}
                  style={{
                    background: "rgba(11, 15, 25, 0.65)",
                    border: "1px solid var(--border-subtle)",
                    borderRadius: "var(--radius-sm)",
                    padding: "0.7rem",
                  }}
                >
                  <div style={{ fontSize: "0.72rem", color: "var(--text-muted)" }}>{kpi.label}</div>
                  <div style={{ fontSize: "1.15rem", fontWeight: 800, color: kpi.color, marginTop: "0.15rem" }}>
                    {kpi.val}
                  </div>
                </div>
              ))}
            </div>

            {/* Sample Visual Bars */}
            <div
              style={{
                background: "rgba(11, 15, 25, 0.6)",
                border: "1px solid var(--border-subtle)",
                borderRadius: "var(--radius-sm)",
                padding: "0.9rem",
                marginBottom: "1rem",
              }}
            >
              <div style={{ fontSize: "0.76rem", color: "var(--text-secondary)", marginBottom: "0.65rem", fontWeight: 600 }}>
                Channel Performance (Auto-Cleaned & Standardized)
              </div>
              {[
                { name: "Google Ads", pct: 86, color: "var(--accent-primary)" },
                { name: "Facebook Ads", pct: 72, color: "var(--accent-cyan)" },
                { name: "Organic / Direct", pct: 58, color: "var(--accent-emerald)" },
              ].map((bar) => (
                <div key={bar.name} style={{ marginBottom: "0.55rem" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.74rem", color: "var(--text-secondary)", marginBottom: "0.2rem" }}>
                    <span>{bar.name}</span>
                    <span>{bar.pct}%</span>
                  </div>
                  <div style={{ height: "7px", borderRadius: "999px", background: "rgba(255,255,255,0.06)", overflow: "hidden" }}>
                    <div style={{ width: `${bar.pct}%`, height: "100%", background: bar.color, borderRadius: "999px" }} />
                  </div>
                </div>
              ))}
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem", fontSize: "0.75rem", color: "var(--text-muted)" }}>
              <span>✓ 3,000+ rows processed locally</span>
              <span>↺ Checkpointed & Reversible</span>
            </div>
          </div>
        </section>

        {/* FEATURES SECTION: WHAT THIS PRODUCT DOES */}
        <section id="features" className="landing-section">
          <div style={{ textAlign: "center", marginBottom: "2.25rem" }}>
            <h3 style={{ fontSize: "clamp(1.35rem, 3vw, 1.9rem)", fontWeight: 800, letterSpacing: "-0.02em", marginBottom: "0.5rem" }}>
              Everything You Need — From Raw Spreadsheet to Executive Story
            </h3>
            <p style={{ color: "var(--text-secondary)", maxWidth: "680px", margin: "0 auto", fontSize: "0.95rem" }}>
              Built for analysts, founders, and business teams who need accurate numbers without manual Excel formulas or cloud privacy risks.
            </p>
          </div>

          <div className="landing-features-grid">
            {[
              {
                icon: "⚡",
                title: "Auto Standard & Advanced Detection",
                desc: "Simple HR/business sheets stay clean and fast. Complex Sales, Marketing, or Economic files automatically unlock Advanced Mode.",
              },
              {
                icon: "🧹",
                title: "Guided Cleaning & Full Undo",
                desc: "Catches duplicates, blank cells, ₹/$/Cr/M formatted text, mixed dates, and spelling variants — with 1-click Undo anytime.",
              },
              {
                icon: "✨",
                title: "Smart Transform Coach",
                desc: "Recommends Profit columns, outlier smoothing, and table reshaping with real Before → After examples from your own rows.",
              },
              {
                icon: "📐",
                title: "AI-Guided KPI Builder",
                desc: "Type KPI names like ROAS, Profit Margin %, Attrition Rate, AOV, or QoQ Growth — AI guides the exact formula step by step.",
              },
              {
                icon: "📊",
                title: "Interactive 2D & 3D Dashboards",
                desc: "5 executive themes, cross-filtering slicers, 3D visualization toggle, presentation mode, and AI natural-language layout edits.",
              },
              {
                icon: "🔒",
                title: "Private & Secure Data Workspace",
                desc: "Your data stays completely private inside your isolated workspace. Original uploaded files remain locked read-only, with full Undo safety and clean exports anytime.",
              },
            ].map((feat) => (
              <div key={feat.title} className="card" style={{ padding: "1.35rem", display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                <div style={{ fontSize: "1.5rem" }}>{feat.icon}</div>
                <h4 style={{ fontSize: "1.02rem", fontWeight: 700, margin: 0 }}>{feat.title}</h4>
                <p style={{ fontSize: "0.86rem", color: "var(--text-secondary)", lineHeight: 1.55, margin: 0 }}>
                  {feat.desc}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* WORKFLOW STRIP */}
        <section id="workflow" className="landing-workflow-section">
          <div className="card landing-workflow-card">
            <div style={{ textAlign: "center", marginBottom: "1.5rem" }}>
              <h3 style={{ fontSize: "1.4rem", fontWeight: 700, margin: 0 }}>
                4 Simple Steps to Your Live Dashboard
              </h3>
            </div>
            <div className="landing-workflow-grid">
              {[
                { step: "01", title: "Upload CSV or Excel", desc: "Supports up to 50 MiB & 250,000 rows with auto-encoding & multi-sheet support." },
                { step: "02", title: "Clean & Transform", desc: "Review highlighted data issues step-by-step with preview & unlimited Undo." },
                { step: "03", title: "Pick Theme & KPIs", desc: "Choose from 5 executive themes and configure KPIs, charts, and slicers." },
                { step: "04", title: "Present & Export", desc: "Filter interactively, present full-screen, or export clean CSV/XLSX/HTML." },
              ].map((s) => (
                <div key={s.step} style={{ padding: "0.75rem", borderLeft: "2px solid var(--accent-primary)" }}>
                  <div style={{ fontSize: "0.75rem", fontWeight: 800, color: "var(--accent-cyan)", letterSpacing: "0.06em" }}>
                    STEP {s.step}
                  </div>
                  <div style={{ fontSize: "0.98rem", fontWeight: 700, margin: "0.2rem 0 0.35rem" }}>{s.title}</div>
                  <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)", lineHeight: 1.45 }}>{s.desc}</div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* PRICING & SUBSCRIPTION SECTION */}
        <section id="pricing" className="landing-pricing-section">
          <div style={{ textAlign: "center", marginBottom: "1.75rem" }}>
            <h3 style={{ fontSize: "clamp(1.4rem, 3vw, 1.95rem)", fontWeight: 800, letterSpacing: "-0.02em", marginBottom: "0.5rem" }}>
              Simple, Transparent Plans
            </h3>
            <p style={{ color: "var(--text-secondary)", fontSize: "0.95rem", marginBottom: "1.1rem" }}>
              Start free right away and upgrade seamlessly as your analytics needs grow.
            </p>

            {/* Billing Cycle Switch */}
            <div style={{ display: "inline-flex", padding: "0.25rem", background: "var(--bg-card)", border: "1px solid var(--border-subtle)", borderRadius: "var(--radius-full)", gap: "0.25rem" }}>
              <button
                type="button"
                className={`btn ${billingCycle === "monthly" ? "btn-primary" : "btn-secondary"}`}
                style={{ borderRadius: "var(--radius-full)", padding: "0.35rem 0.9rem", fontSize: "0.8rem", border: "none" }}
                onClick={() => setBillingCycle("monthly")}
              >
                Monthly
              </button>
              <button
                type="button"
                className={`btn ${billingCycle === "annual" ? "btn-primary" : "btn-secondary"}`}
                style={{ borderRadius: "var(--radius-full)", padding: "0.35rem 0.9rem", fontSize: "0.8rem", border: "none" }}
                onClick={() => setBillingCycle("annual")}
              >
                Annual (Save 20%)
              </button>
            </div>
          </div>

          {subscriptionNotice && (
            <div className="alert-banner" style={{ maxWidth: "780px", margin: "0 auto 1.5rem", background: "rgba(99, 102, 241, 0.14)", borderColor: "rgba(99, 102, 241, 0.4)", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
              <span style={{ fontSize: "0.88rem" }}>{subscriptionNotice}</span>
              <button type="button" className="btn btn-primary" style={{ fontSize: "0.8rem", padding: "0.35rem 0.8rem" }} onClick={() => onGoToLogin("Starter Free Plan")}>
                Sign In Free →
              </button>
            </div>
          )}

          <div className="landing-pricing-grid">
            {/* Plan 1: Starter Free */}
            <div className="card" style={{ padding: "1.75rem", display: "flex", flexDirection: "column", justifyContent: "space-between", borderColor: "rgba(16, 185, 129, 0.45)" }}>
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
                  <span style={{ fontWeight: 700, fontSize: "1.1rem" }}>Starter • Free</span>
                  <span className="badge badge-secure" style={{ fontSize: "0.7rem" }}>ACTIVE NOW</span>
                </div>
                <div style={{ fontSize: "2.2rem", fontWeight: 800, marginBottom: "0.25rem" }}>
                  ₹0 <span style={{ fontSize: "0.85rem", fontWeight: 500, color: "var(--text-muted)" }}>/ month</span>
                </div>
                <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginBottom: "1.25rem" }}>
                  Full core access for individuals exploring local AI data cleaning & dashboards.
                </p>
                <ul style={{ listStyle: "none", display: "flex", flexDirection: "column", gap: "0.55rem", fontSize: "0.85rem", color: "var(--text-secondary)", marginBottom: "1.5rem" }}>
                  <li>✓ CSV & Excel up to 250,000 rows</li>
                  <li>✓ Standard + Auto Advanced Cleaning</li>
                  <li>✓ Smart Transform Coach & Full Undo</li>
                  <li>✓ AI KPI Builder & 5 Themes</li>
                </ul>
              </div>
              <button
                type="button"
                className="btn btn-primary"
                style={{ width: "100%", background: "var(--accent-emerald)" }}
                onClick={() => handlePlanSelect("Starter Free Plan", true)}
              >
                Get Started Free →
              </button>
            </div>

            {/* Plan 2: Pro Analyst */}
            <div
              className="card"
              style={{
                padding: "1.75rem",
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
                border: "2px solid var(--accent-primary)",
                boxShadow: "0 14px 36px rgba(99, 102, 241, 0.22)",
              }}
            >
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
                  <span style={{ fontWeight: 700, fontSize: "1.1rem" }}>Pro Analyst</span>
                  <span className="badge" style={{ background: "rgba(99, 102, 241, 0.22)", color: "#c7d2fe", fontSize: "0.7rem" }}>
                    POPULAR
                  </span>
                </div>
                <div style={{ fontSize: "2.2rem", fontWeight: 800, marginBottom: "0.25rem" }}>
                  {billingCycle === "monthly" ? "₹149" : "₹119"}{" "}
                  <span style={{ fontSize: "0.85rem", fontWeight: 500, color: "var(--text-muted)" }}>/ month</span>
                </div>
                <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginBottom: "1.25rem" }}>
                  For power analysts & consultants building recurring executive client reports.
                </p>
                <ul style={{ listStyle: "none", display: "flex", flexDirection: "column", gap: "0.55rem", fontSize: "0.85rem", color: "var(--text-secondary)", marginBottom: "1.5rem" }}>
                  <li>✓ Everything in Starter Free</li>
                  <li>✓ Multi-Sheet Workbook Pipelines</li>
                  <li>✓ Custom Branded Logo & Executive Exports</li>
                  <li>✓ Priority Support & Future Cloud Sync</li>
                </ul>
              </div>
              <button
                type="button"
                className="btn btn-primary"
                style={{ width: "100%" }}
                onClick={() => handlePlanSelect("Pro Analyst", false)}
              >
                Subscribe to Pro
              </button>
            </div>

            {/* Plan 3: Enterprise */}
            <div className="card" style={{ padding: "1.75rem", display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
                  <span style={{ fontWeight: 700, fontSize: "1.1rem" }}>Enterprise Team</span>
                  <span className="badge" style={{ background: "rgba(255,255,255,0.08)", color: "var(--text-secondary)", fontSize: "0.7rem" }}>
                    CUSTOM
                  </span>
                </div>
                <div style={{ fontSize: "2.2rem", fontWeight: 800, marginBottom: "0.25rem" }}>
                  Custom
                </div>
                <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginBottom: "1.25rem" }}>
                  For organizations requiring private on-premise servers, multi-user auth & SLA.
                </p>
                <ul style={{ listStyle: "none", display: "flex", flexDirection: "column", gap: "0.55rem", fontSize: "0.85rem", color: "var(--text-secondary)", marginBottom: "1.5rem" }}>
                  <li>✓ Dedicated On-Premise Deployment</li>
                  <li>✓ Role-Based Access & Audit Trails</li>
                  <li>✓ Custom SQL / Warehouse Connectors</li>
                  <li>✓ Dedicated Onboarding & Support</li>
                </ul>
              </div>
              <button
                type="button"
                className="btn btn-secondary"
                style={{ width: "100%" }}
                onClick={() => handlePlanSelect("Enterprise Team", false)}
              >
                Request Enterprise Plan
              </button>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="landing-footer">
        <div
          style={{
            maxWidth: "1320px",
            margin: "0 auto",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "1rem",
            fontSize: "0.82rem",
            color: "var(--text-muted)",
          }}
        >
          <span>AI-Guided Analytics Platform V4 • Private Local Executive Suite</span>
          <div style={{ display: "flex", gap: "1rem" }}>
            <button type="button" onClick={() => scrollToSection("pricing")} style={{ background: "none", border: "none", color: "var(--text-secondary)", cursor: "pointer" }}>
              Pricing
            </button>
            <button type="button" onClick={() => onGoToLogin()} style={{ background: "none", border: "none", color: "var(--accent-cyan)", cursor: "pointer", fontWeight: 600 }}>
              Sign In
            </button>
          </div>
        </div>
      </footer>
    </div>
  );
};
