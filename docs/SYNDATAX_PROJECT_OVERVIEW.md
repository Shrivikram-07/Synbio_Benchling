# SynDatax — Project Overview (`v2.5.0`)

## 1. Vision & Problem Statement

Molecular biology teams often juggle disconnected tools: a plasmid viewer for sequence design, spreadsheets for strain/construct registries, static documents for lab notebooks, and ad-hoc folders for sample boxes and PCR protocols. Over time, **sequence revisions drift out of sync with experiments**, physical samples lose lineage to digital constructs, and institutional knowledge becomes unsearchable.

**SynDatax** unifies these workflows into a single, connected research platform inspired by **SnapGene** (molecular design) and **Benchling** (biological registry, ELN, inventory, and workflow orchestration)—while enforcing project-scoped authorization, immutable audit trails, and exact sequence-revision pinning across every module.

---

## 2. Platform Architecture

```mermaid
flowchart TB
    UI["React 19 + TypeScript + Vite 8 + Tailwind v4 + Zustand + D3.js"]
    NGX["Nginx Reverse Proxy (optional Docker stack)"]
    API["FastAPI (Python 3.10+ / 3.13) + Pydantic v2"]
    AUTH["JWT (HS256) + PBKDF2 + Shared DB Auth State\n(revoked_tokens, auth_rate_events)"]
    SCI["Scientific Engines\nBiopython | primer3-py | pydna"]
    SVC["Domain Services\nRegistry | ELN/Protocols | Inventory | Workflows | Insights | Grounded AI"]
    DB[("PostgreSQL (JSONB + advisory locks)\nSQLite async dev fallback")]
    FS[("ELN Attachment Storage")]

    UI --> NGX --> API
    UI -. "Dev proxy (/api, /health, /ready)" .-> API
    API --> AUTH --> SVC
    SVC --> SCI
    SVC --> DB
    SVC --> FS
```

---

## 3. Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 19, TypeScript, Vite 8, Tailwind CSS v4, Zustand 5, D3.js 7 / SVG, `lucide-react`, Playwright E2E |
| **Backend** | Python 3.10+ (tested 3.13.5), FastAPI, Pydantic v2, SQLAlchemy async ORM, Alembic (`0001_baseline` → `0006_phase10_auth_state`), Uvicorn, `httpx` |
| **Scientific Engines** | Biopython (`Bio.Seq`, `Bio.SeqIO`, `Bio.SeqFeature`, `Bio.Restriction`), `primer3-py`, `pydna` |
| **Database** | PostgreSQL (`JSONB`, `pg_advisory_xact_lock`, tested live on **PostgreSQL 18.0**) with async SQLite development fallback (`aiosqlite`) |
| **Security** | HS256 JWT (fail-fast secret validation), PBKDF2-HMAC-SHA256 (310k iterations), DB-backed revocation & rate limiting, project-scoped RBAC, HTTP security headers & HSTS |

---

## 4. Major Modules

1. **DNA Studio (Preserved Core):** Circular/linear D3/SVG maps, sequence editor, split view, annotations, origin-spanning circular edits, 6-frame translation, IUPAC circular search, restriction analysis (32 / 623 / 1,088 REBASE enzymes), virtual agarose gel electrophoresis, Primer3 design & PCR simulation, Gibson/Golden Gate/restriction/ligation assembly (`pydna`), GenBank/FASTA import & export, NCBI fetch, sequence versioning with diff & usage views, and Undo/Redo.
2. **Organizations & Projects:** Multi-project workspace ownership and role-based memberships (`viewer`, `researcher`, `editor`, `admin`, `owner`).
3. **Biological Registry (`PLS-`, `DNA-`, `RNA-`, `PRT-`, `PRM-`, `SMP-`, `RCN-`, `ENT-`):** Configurable metadata schemas referencing canonical `sequences.id` without duplicating nucleotide strings; cycle-guarded BFS lineage graph; delete protection (`409 Conflict`).
4. **Electronic Lab Notebook & Protocols (`NB-`, `PRTC-`):** Versioned reusable protocols, structured notebook entries, immutable revision snapshots, experiment results, secure file attachments (size-capped & sanitized filenames), scientific record links, and exact sequence revision pinning.
5. **Sample & Inventory Management (`LOC-`, `SMP-`, `TXN-`):** Nested storage hierarchy (`laboratory` → `freezer` → `rack` → `box` → `position`), physical samples linked to Registry constructs & pinned sequence revisions, parent/aliquot lineage, atomic movement/consumption/reservation, immutable transaction ledger, and low-stock threshold alerts.
6. **Research Workflow Engine (`WFT-`, `WFR-`, `TSK-`):** Versioned workflow templates, DAG dependency orchestration, optimistic locking, and dynamic execution panels directly wired to Primer3, Bio.Restriction, PCR, pydna Assembly, Registry, ELN, and Inventory.
7. **Scientific Insights, Unified Search & Provenance Explorer:** Real-time project KPIs, workflow/experiment analytics, authorized cross-module search, and recorded-only provenance graphs.
8. **Grounded Scientific AI Assistant:** Read-only, project-scoped retrieval with explicit clickable citations (`CIT-1`, `CIT-2`, …), prompt-injection hardening, unknown-code insufficient-evidence guards, and offline retrieval-only mode when no LLM key is configured.

---

## 5. Key Data Flow & Scientific Provenance Rules

- **Single Source of Truth:** Nucleotide sequences are stored **once** in `sequences` (with immutable history in `sequence_versions`). Registry entities, ELN entries, samples, and workflow links reference `sequence_id` and optionally pin an exact `sequence_revision_id` / `sequence_revision_number`.
- **Immutable History:** Notebook entry revisions (`entry_versions`), protocol versions (`protocol_versions`), workflow template snapshots (`workflow_template_versions`), and inventory ledger entries (`inventory_transactions`) are never silently overwritten.
- **Zero Duplicated Scientific Engines:** Workflow tasks invoke the exact same backend Biopython, Primer3, and pydna services used by DNA Studio.

---

## 6. Security Model

- **Authentication:** PBKDF2-HMAC-SHA256 salted password hashes (310k iterations) and HS256 signed JWTs with `jti` claims. Fail-fast `JWT_SECRET` validation enforces strong non-default secrets (≥ 32 chars) in production and non-SQLite environments.
- **Multi-Worker Shared Auth State (Phase 10):** `revoked_tokens` and `auth_rate_events` persist JWT logout revocations, IP rate limits, and per-email brute-force lockouts (5 failures / 60s → `429 Retry-After`) across multiple workers and restarts.
- **Authorization:** Every project-scoped endpoint derives actor identity server-side from the authenticated JWT and enforces organization/project role membership (`viewer` → `owner`) on both primary and linked records (IDOR hardened in Phase 7).
- **File & AI Safety:** Upload size limit (`ELN_MAX_UPLOAD_BYTES`, default 10 MB → `413`), sanitized `Content-Disposition` filenames, zero arbitrary code/SQL execution inside workflows or AI, and untrusted document sanitization.
- **HTTP Headers:** `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store` on `/api/auth/*`, and `Strict-Transport-Security` when `ENVIRONMENT` is `production`/`prod`/`staging`.

---

## 7. Database Design (`0001_baseline` → `0006_phase10_auth_state`)

- **Core DNA (5 tables):** `projects`, `sequences`, `sequence_features`, `sequence_versions`, `external_references`
- **Workspace & Registry (4 tables):** `organizations`, `project_members`, `registry_entities`, `entity_relationships`
- **Auth & Shared State (3 tables):** `users`, `revoked_tokens`, `auth_rate_events`
- **ELN & Protocols (6 tables):** `protocols`, `protocol_versions`, `notebook_entries`, `entry_versions`, `experiment_results`, `notebook_entity_links`, `notebook_attachments`
- **Inventory (3 tables):** `inventory_locations`, `samples`, `inventory_transactions`
- **Workflow Engine (7 tables):** `workflow_templates`, `workflow_template_versions`, `workflow_runs`, `workflow_tasks`, `workflow_task_dependencies`, `workflow_task_events`, `workflow_entity_links`
- **Concurrency Safety:** All 9 generated identifier prefixes (`PLS`, `LOC`, `SMP`, `TXN`, `NB`, `PRTC`, `WFT`, `WFR`, `TSK`) serialize on PostgreSQL via transactional advisory locks (`pg_advisory_xact_lock`).

---

## 8. Known Limitations & Future Roadmap

- **Current Status:** **`INTERNAL BETA`** (Phase 10 Project Freeze).
- **Unverified Infrastructure on Dev Host:** **PostgreSQL 16** (verified on PostgreSQL 18.0 only) and **Docker Compose / Nginx** live container execution (Docker/Podman not installed).
- **Planned Production Enhancements:**
  1. Run full qualification suite on PostgreSQL 16 (if PG 16 is the deployment target) and live Docker Compose stack.
  2. Add self-service email password-reset flow and optional refresh-token rotation.
  3. Route-level code splitting for the main Vite JS bundle (`700.97 kB`, `168.36 kB` gzip).
  4. Multi-browser Playwright matrix (Firefox, WebKit) and scheduled off-host `pg_dump` automation.
  5. Optional LLM provider evaluation harness with citation-faithfulness scoring.
