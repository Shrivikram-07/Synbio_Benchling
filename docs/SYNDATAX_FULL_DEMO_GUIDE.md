# SynDatax — Full-Screen Demo Walkthrough Guide

**Purpose:** Repeatable script for recording an end-to-end SynDatax (`v2.5.0`) product demonstration using an isolated, clearly synthetic dataset (`demo@syndatax.lab`).

> [!IMPORTANT]
> Never expose real researcher data, `.env` secrets, JWTs, or database credentials during recording. All demo records below are 100% fictional/synthetic and live inside the dedicated **SynDatax Demo — GFP Expression Suite** project.

---

## 1. Environment Setup (Before Recording)

### Option A — Live PostgreSQL 18.0 (Recommended)
```powershell
# 1. Start PostgreSQL 18.0 service if not already running (Windows: postgresql-x64-18)
# 2. Apply migrations (from D:\SYNDATAX\backend)
Set-Location D:\SYNDATAX\backend
$env:DATABASE_URL = "postgresql+asyncpg://postgres@127.0.0.1:5432/syndatax_demo"
$env:ENVIRONMENT = "development"
$env:AUTO_CREATE_SCHEMA = "false"
.\venv\Scripts\python.exe -m alembic upgrade head

# 3. Seed synthetic demo dataset (idempotent — safe to re-run)
.\venv\Scripts\python.exe scripts/seed_demo.py

# 4. Start backend API
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Option B — SQLite Zero-Setup Fallback
```powershell
Set-Location D:\SYNDATAX\backend
.\venv\Scripts\python.exe -m alembic upgrade head
.\venv\Scripts\python.exe scripts/seed_demo.py
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Start Frontend (Second Terminal)
```powershell
Set-Location D:\SYNDATAX\frontend
npm run dev
```
Open **`http://localhost:5173`** at `1440×900` (or `1920×1080` at 100% zoom).

### Reset Demo Database (If Needed)
- On PostgreSQL: `DROP DATABASE syndatax_demo; CREATE DATABASE syndatax_demo;`, then re-run `alembic upgrade head` and `scripts/seed_demo.py`.
- Confirm health before recording: open `http://127.0.0.1:8000/ready` → expect `"status":"ready"`.

---

## 2. Dedicated Demo Account Credentials

- **Email:** `demo@syndatax.lab`
- **Password:** `SynDataxDemo!2026`
- **Display Name:** `Dr. Alex Rivera (Demo)`
- **Demo Project:** `SynDatax Demo — GFP Expression Suite`

---

## 3. Recommended Recording Sequence (~8–10 Minutes)

| # | Module / Screen | Actions to Perform | Expected Result |
| :-: | :--- | :--- | :--- |
| 1 | **Sign In (`AuthGate`)** | Show unauthenticated login screen. Sign in as `demo@syndatax.lab`. | Navigates into `WorkspaceShell` showing `Dr. Alex Rivera (Demo)` in sidebar footer. |
| 2 | **Dashboard** | Pause briefly on KPI overview cards. | Real database counts across Registry entities, sequences, ELN entries, samples, and workflows. |
| 3 | **Projects** | Click **Projects** in sidebar. | Shows organization and `SynDatax Demo — GFP Expression Suite` project. |
| 4 | **Biological Registry** | Click **Registry**. Filter/select `pDEMO-GFP-Express Construct` (`PLS-*`). Show metadata, linked canonical sequence, and **Biological Lineage** SVG graph. | Displays `derived_from` edge to `pDEMO-Backbone Vector` and `used_primer` edge to `oDEMO-GFP-Fwd`. |
| 5 | **DNA Studio** | Click **Open in DNA Studio** from the Registry detail panel. Toggle circular/linear map, inspect `eGFP` & `AmpR` features, open **Revisions** modal (if inspecting `pDEMO-Backbone`, compare v1 vs v2). | Interactive D3 plasmid map, sequence editor, restriction/primer tools, and exact revision diff (`+12 bp Kozak spacer`). |
| 6 | **Protocols & ELN Notebook** | Click **Notebook** → **Protocols** tab to show `DEMO Colony PCR Validation Protocol` (v2 — annealed at 60°C). Switch to **Entries** tab and open `DEMO PCR Validation of pDEMO-GFP-Express`. | Shows `completed` status, structured observations, numeric result `148.5 ng/µL`, linked Registry construct, and immutable revision history. |
| 7 | **Sample & Inventory** | Click **Inventory**. Expand `DEMO Main Lab` → `DEMO Freezer -20°C` → `DEMO Box A1`. Select `pDEMO-GFP-Express Miniprep Stock` (`SMP-*`). | Shows `65 µL` remaining (`100` − `25` aliquot − `10` consumed), child aliquot lineage, and immutable `TXN-*` ledger entries. |
| 8 | **Research Workflows** | Click **Workflows**. Open `DEMO Construct Validation Run` (`WFR-*`). Click the first task (completed) and the next task (ready/blocked downstream DAG). | Displays DAG graph, task dependency blocking, linked `pDEMO-GFP-Express Construct`, and execution forms for Primer3 / Restriction / PCR / pydna Assembly. |
| 9 | **Insights, Search & Provenance** | Click **Insights**. Show **Overview**, **Analytics**, **Unified Search** (search `pDEMO-GFP`), then click **Provenance** on the search result. | Cross-module search returns Registry, sequence, sample, ELN, and workflow records; Provenance Explorer renders the recorded relationship graph. |
| 10 | **Grounded AI Assistant** | Click **AI Assistant**. Ask: (a) `"What constructs have I registered in this project?"` → click a `CIT-1` chip. (b) `"What is the mass spec peak for Mars sample XYZ-99999?"` | (a) Returns grounded retrieval-only summary with clickable `PLS-*` citation chip. (b) Honestly reports **insufficient evidence** with **0 citations** (does not hallucinate!). |
| 11 | **Sign Out** | Click **Sign out** in sidebar footer. | Calls `POST /api/auth/logout`, revokes JWT server-side across workers, resets form cleanly to Sign In with blank password. |

---

## 4. Recovery Steps if a Demo Action Fails

- **Token expired or `401`:** Click **Sign out** and sign back in with `demo@syndatax.lab`.
- **Database locked / stale state:** Stop Uvicorn (`Ctrl+C`), reset `syndatax_demo` DB, re-run `alembic upgrade head` + `scripts/seed_demo.py`, and restart Uvicorn.
- **Port already in use (`8000` / `5173`):** Check running processes with `Get-NetTCPConnection -LocalPort 8000,5173` and terminate the stale process.
- **Slow initial load on AI Assistant:** Expected in `retrieval-only` mode when no external LLM key is set—point out that retrieval-only mode works 100% offline with zero fabricated claims.

---

## 5. Features to Describe Verbally (Not Shown as Live Verified)

Be transparent during Q&A / executive walkthroughs:
- **PostgreSQL 16** — verified live on **PostgreSQL 18.0**; PG 16 was not installed on the qualification host.
- **Docker Compose / Nginx container deployment** — configuration files (`docker-compose.postgres.yml`, `Dockerfile`s, `nginx.conf`) exist and are reviewed, but were not executed live because Docker/Podman are not installed on this host.
- **LLM-generated narrative answers** — optional external provider (`AI_PROVIDER=openai_compatible`) is supported; the demo runs honestly in **retrieval-only mode** with zero API keys.
- **Self-service password reset** — not yet implemented (admin database reset required).
