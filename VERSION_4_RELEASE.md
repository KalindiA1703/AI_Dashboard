# AI-Guided Analytics Platform — Version 4.1.0 (Release Lock)

**Release Date:** 2026-12-06  
**Status:** LOCKED & PRODUCTION LIVE  
**Git Branch:** `v4`  
**Git Tag:** `v4.1.0-locked`  
**Live Frontend:** `https://aidashboard-zeta.vercel.app/`  

---

## 🎯 Executive Summary
Version 4.1.0 locks the complete multi-user SaaS production release of the **AI-Guided Analytics Platform**. Built on top of the V3 analytics engine, V4 adds PostgreSQL-backed multi-user authentication and strict workspace isolation, durable database blob persistence across server restarts, mobile-responsive app-like UX & PWA support, production SEO (`sitemap.xml`, `robots.txt`, canonical/OG tags, Google Search Console verification), user account management (`Edit Profile` & `Change Password`), and a privacy-preserving Admin Analytics Dashboard.

---

## 🔒 Key Accomplishments & Locked Feature Set

### 1. Multi-User Authentication, Workspace Isolation & Account Management
- Secure JWT + HttpOnly cookie authentication with bcrypt password hashing (`backend/app/services/auth_service.py`).
- Strict per-user, per-workspace directory and database isolation across datasets, checkpoints, projects, configurations, and feedback.
- **Self-Service Account Settings** (`AccountSettingsModal.tsx`): Every user (and admin) can update Email ID, Full Name, Username (automatically syncing workspace labels), and Change Password.

### 2. Durable PostgreSQL Persistence Across Restarts
- Dual PostgreSQL (`psycopg` connection pool) and SQLite WAL database adapter (`backend/app/services/db.py`).
- Active `working.parquet` persistence in `dataset_blobs` with automatic disk restoration across ephemeral container restarts (`backend/app/services/storage.py`).

### 3. Role-Based Admin Analytics Dashboard
- Privacy-preserving `GET /api/admin/metrics` endpoint (`backend/app/services/admin_service.py`) computing aggregate-only counts (`Total Accounts`, `Users Logged In`, `Users Uploaded Data` with CSV/Excel breakdown, `Users Cleaned Files`, `Users Built Dashboards`, `Configs & Feedback`, conversion funnel, and 14-day daily trend) without exposing user files or PII.
- Automatic role routing to `AdminDashboardView.tsx` on login for configured admin accounts, with one-click switching to the personal workspace.

### 4. Mobile-Responsive App-Like Experience & PWA
- Desktop UI (`> 768px`) preserved 1:1 while adding responsive breakpoints (`<= 768px`, `<= 420px`), slide-over mobile navigation drawers, full-screen modal sheets, 3D canvas legend adaptation, and iOS/in-app browser input zoom prevention (`frontend/src/index.css`).
- Installable PWA metadata (`frontend/public/manifest.webmanifest`, `frontend/public/app-icon.svg`, and mobile viewport meta tags).

### 5. Production SEO & Search Console Readiness
- Valid XML Sitemap (`frontend/public/sitemap.xml`) and `robots.txt` (`frontend/public/robots.txt`) excluded from SPA catch-all rewrites in `vercel.json` and `frontend/vercel.json`.
- Canonical URL, `index, follow` robots meta, Open Graph tags, Google Tag Manager (`GTM-MRR2TCZQ`), and Google Search Console verification meta tag in `frontend/index.html`.

### 6. Core Analytics Pipeline (Preserved from V3 + V4 Enhancements)
- Smart CSV/XLSX ingestion (up to 50 MiB, 250,000 rows), auto Standard/Advanced mode detection, guided cleaning with unlimited step-by-step Undo, Transform Coach, AI KPI Builder, 5 executive themes, interactive cross-filtering slicers, 2D & 3D WebGL Chart Explorer, AI Dashboard Editor, and standalone report exports.

---

## 🧪 Verification & Test Results (At Release Lock)
- **Backend Tests (`pytest`, isolated SQLite mode):** **153 / 153 passed** (100% pass rate across all 22 test files).
- **Frontend Production Build (`tsc -b && vite build`):** Passed with **0 errors**.
- **Frontend Lint (`oxlint`):** **0 errors** (14 pre-existing non-blocking warnings).

---

## 🚀 How to Run Locally in the Future

```bash
# Terminal 1 - Backend (port 8002):
cd backend
venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8002

# Terminal 2 - Frontend (port 5175):
cd frontend
npm run dev -- --port 5175
```
Access in browser: `http://127.0.0.1:5175/`
