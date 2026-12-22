# SynDatax Research Platform (`v2.5.0`)

SynDatax is an integrated molecular biology and DNA engineering web platform inspired by SnapGene (**DNA Studio**) and Benchling (**Biological Registry, ELN, Protocols, Sample & Inventory Management, Research Workflow Engine, Scientific Insights, Provenance Explorer, and Grounded AI Assistant**).

> **Release Status:** **`INTERNAL BETA`** (Phase 10 Project Freeze). See [docs/PHASE10_RELEASE_QUALIFICATION_REPORT.md](docs/PHASE10_RELEASE_QUALIFICATION_REPORT.md), [docs/SYNDATAX_PROJECT_OVERVIEW.md](docs/SYNDATAX_PROJECT_OVERVIEW.md), and [docs/SYNDATAX_FULL_DEMO_GUIDE.md](docs/SYNDATAX_FULL_DEMO_GUIDE.md).

---

## Implemented Modules

- **DNA Studio (Preserved Core):** Circular & linear D3/SVG maps, sequence editor, split view, feature annotations, coordinate-adjusting edits (including origin-spanning circular features), reverse/complement & 6-frame translation, IUPAC circular motif search, restriction analysis (32 / 623 / 1,088 REBASE enzymes), virtual agarose gels, Primer3 design & PCR simulation, Gibson/Golden Gate/restriction/ligation assembly (`pydna`), GenBank & FASTA import/export, NCBI E-utilities fetch, sequence versioning with diff & usage views, and Undo/Redo.
- **Biological Registry (Phase 1):** Organizations, project memberships, configurable entity schemas, stable human-readable identifiers (`PLS-`, `PRM-`, `RCN-`, etc.) referencing canonical `sequences.id` without duplicating DNA, cycle-guarded BFS lineage graph, delete protection, and **Open in DNA Studio**.
- **Electronic Lab Notebook & Protocols (Phase 2):** Versioned protocols (`PRTC-*`), structured notebook entries (`NB-*`), immutable revision history snapshots, structured experiment results, secure file attachments (size-capped & sanitized filenames), scientific record links, and exact sequence revision pinning.
- **Sample & Inventory Management (Phase 3):** Hierarchical storage locations (`LOC-*`), physical samples (`SMP-*`), parent/aliquot lineage, atomic movement/consumption/reservation, immutable inventory transaction ledger (`TXN-*`), and configurable low-stock warnings.
- **Research Workflow Engine (Phase 4):** Versioned workflow templates (`WFT-*`), DAG-orchestrated runs (`WFR-*`), tasks (`TSK-*`) with dependency propagation, optimistic locking, and live execution forms connected to Primer3, Bio.Restriction, PCR, pydna Assembly, Registry, ELN, and Inventory.
- **Global Security, Insights & Grounded AI (Phases 5–10):** HS256 JWT + PBKDF2-HMAC-SHA256 auth, project-scoped RBAC (`viewer` → `owner`), fail-fast production `JWT_SECRET` enforcement, **shared DB-backed multi-worker JWT revocation & rate-limit/lockout state** (`revoked_tokens`, `auth_rate_events`), HTTP security headers & HSTS, advisory-locked PostgreSQL identifier generation across all 9 code prefixes, unified search, analytics dashboard, recorded-only provenance explorer, and retrieval-grounded AI assistant (optional LLM provider; retrieval-only mode works offline with zero fabricated citations).

---

## Tech Stack

- **Frontend:** React 19, TypeScript, Vite 8, Tailwind CSS v4, Zustand 5, D3.js 7 / SVG, `lucide-react`, Playwright E2E
- **Backend:** Python 3.10+ (tested on 3.13.5), FastAPI, Pydantic v2, SQLAlchemy async ORM, Alembic (`0001_baseline` → `0006_phase10_auth_state`), Biopython, Primer3-py, pydna
- **Database:** PostgreSQL (`DATABASE_URL`, `JSONB`, advisory locks; verified on **PostgreSQL 18.0**; PG 16 unverified on dev host) with async SQLite development fallback (`sqlite+aiosqlite:///backend/syndatax.db`)

---

## Quick Start

### 1. Backend Setup, Migrations & Demo Seed
```powershell
Set-Location backend
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt

# Apply database migrations (0001_baseline -> 0006_phase10_auth_state)
.\venv\Scripts\python.exe -m alembic upgrade head

# Optional: Seed isolated synthetic demo workspace (demo@syndatax.lab / SynDataxDemo!2026)
.\venv\Scripts\python.exe scripts/seed_demo.py

# Start API server (docs at http://127.0.0.1:8000/docs)
.\venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --reload
```

### 2. Frontend Setup
```powershell
Set-Location frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

---

## Verification & Build Commands

```powershell
# Backend test suites (run from D:\SYNDATAX\backend)
.\venv\Scripts\python.exe tests/test_phase10_final_qual.py
.\venv\Scripts\python.exe tests/test_phase9_pg_prod_qual.py   # set TEST_PG_URL for live PostgreSQL
.\venv\Scripts\python.exe tests/test_phase7_qa_security_perf.py
.\venv\Scripts\python.exe tests/test_phase6_journeys.py
.\venv\Scripts\python.exe tests/test_phase5_security_insights_ai.py
.\venv\Scripts\python.exe tests/test_workflows_phase4.py
.\venv\Scripts\python.exe tests/test_inventory_phase3.py
.\venv\Scripts\python.exe tests/test_notebook_phase2.py
.\venv\Scripts\python.exe tests/test_registry_service.py
.\venv\Scripts\python.exe tests/test_primer_service.py
.\venv\Scripts\python.exe tests/test_assembly_service.py
.\venv\Scripts\python.exe tests/test_restriction_service.py
.\venv\Scripts\python.exe -m pytest tests/test_sequence_service.py tests/test_genbank_service.py tests/test_end_to_end_pipeline.py -k "not live_pagination"

# Frontend type-check, build & Playwright E2E (run from D:\SYNDATAX\frontend)
npx tsc -b
npx vite build
npm run test:e2e
```
