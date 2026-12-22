# SynDatax Architecture Audit

> **Audit Date:** 2026-12-22  
> **Repository Root:** `D:\SYNDATAX`  
> **Baseline Commit:** `a14c12a Initial commit: SynDatax DNA Engineering Suite`  
> **Purpose:** Establish an accurate baseline of the existing SynDatax repository before evolving it into an integrated Benchling-inspired molecular biology research platform (starting with **Phase 1: Scientific Data Foundation and Biological Registry**).

---

## 1. Current System Architecture

SynDatax is a two-tier web application separating a React/TypeScript SPA from an async FastAPI backend powered by bioinformatics libraries and SQLAlchemy.

```text
Browser (React 19 + TypeScript + Vite 8 + Tailwind CSS v4 + Zustand 5 + D3.js 7)
    │
    │  HTTP / JSON  (Vite dev proxy: /api -> http://127.0.0.1:8000)
    ▼
FastAPI Backend (Python 3.10+, Uvicorn, Pydantic v2)
    ├── API Routers (/api)
    │     ├── sequences.py      (/api/plasmids)
    │     ├── features.py       (/api/plasmids/{id}/features)
    │     ├── files.py          (/api/files)
    │     ├── ncbi.py           (/api/ncbi)
    │     ├── restriction.py    (/api/restriction)
    │     ├── primers.py        (/api/primers, /api/plasmids/{id}/primers)
    │     └── assembly.py       (/api/assembly)
    ├── Service Layer
    │     ├── sequence_service.py     (Biopython stats, edits, IUPAC search, translation)
    │     ├── genbank_service.py      (Bio.SeqIO GenBank/FASTA parsing & export)
    │     ├── restriction_service.py  (Bio.Restriction 32/623/1,088 catalogs & gel sim)
    │     ├── primer_service.py       (primer3-py thermodynamics, design, PCR sim)
    │     ├── assembly_service.py     (pydna.assembly2 Gibson/Golden Gate/ligation/cloning)
    │     ├── db_service.py           (async CRUD, versioning, seeding, paginated summaries)
    │     └── reference_data.py       (pUC19 2,686 bp + pBR322 4,361 bp seed data)
    └── Persistence Layer (SQLAlchemy Async ORM)
          ├── Production target: PostgreSQL via DATABASE_URL
          └── Dev default: SQLite async (sqlite+aiosqlite:///backend/syndatax.db)
```

### Runtime Environment Observations (Audit Findings)
- **Gitignored / Absent locally:** `backend/venv/`, `backend/syndatax.db`, and `frontend/node_modules/` are not currently checked in or present in the workspace.
- **System interpreters available:**
  - `C:\Python314\python.exe` (Python 3.14.2): has `fastapi`, `uvicorn`, `pydantic`, `pytest`, `httpx`, `numpy`, `scipy`, etc. (missing `sqlalchemy`, `aiosqlite`, `alembic`, `biopython`, `primer3-py`, `pydna`).
  - `C:\Users\User\anaconda3\python.exe` (Python 3.13.5): has `SQLAlchemy 2.0.39`, `pydantic 2.10.3` (missing `fastapi`, `aiosqlite`, `alembic`, `biopython`, `primer3-py`, `pydna`).
  - Node.js `v24.13.0` / npm `11.17.0` available.
- **Dependency manifests:** `backend/` currently has **no `requirements.txt` or `pyproject.toml`**.

---

## 2. Existing Features and Implementation Status

| Feature Area | Status | Primary Files |
|---|---|---|
| Circular DNA Map (D3.js/SVG) | Implemented | `frontend/src/components/map/CircularMap.tsx` |
| Linear DNA Map | Implemented | `frontend/src/components/map/LinearMap.tsx` |
| Sequence Editor (zoom/complement/translation) | Implemented | `frontend/src/components/editor/SequenceEditor.tsx` |
| Split View (Circular + Sequence) | Implemented | `frontend/src/App.tsx` |
| Find/Replace & IUPAC Motif Search | Implemented | `FindReplaceModal.tsx`, `sequence_service.py` |
| Feature Annotation CRUD & Color Palette | Implemented | `RightPropertiesPanel.tsx`, `features.py`, `colorMap.ts` |
| Coordinate-Adjusting Sequence Edits | Implemented | `sequences.py`, `sequence_service.py` |
| Reverse Complement / Complement | Implemented | `sequences.py`, `sequence_service.py` |
| Sequence Statistics (GC%, AT%, Tm, MW, ε260) | Implemented | `sequence_service.py` |
| Reading Frame Translation (1–3) | Implemented | `sequences.py`, `sequence_service.py`, `dnaUtils.ts` |
| Restriction Analysis (32 / 623 / 1,088 enzymes) | Implemented | `restriction.py`, `restriction_service.py`, `BottomAnalysisPanel.tsx` |
| Virtual Agarose Gel Simulation | Implemented | `restriction_service.py`, `BottomAnalysisPanel.tsx` |
| Primer Design & Thermodynamic Analysis | Implemented | `primers.py`, `primer_service.py`, `PrimersPcrPanel.tsx` |
| PCR Simulation & Amplicon Export | Implemented | `primers.py`, `primer_service.py`, `PrimersPcrPanel.tsx` |
| Gibson / Golden Gate / Restriction / Ligation | Implemented | `assembly.py`, `assembly_service.py`, `CloningAssemblyPanel.tsx` |
| GenBank & FASTA Import/Export | Implemented | `files.py`, `genbank_service.py` |
| NCBI E-utilities On-Demand Fetch + Cache | Implemented | `ncbi.py`, `db_service.py` |
| Sequence Versioning (snapshots on edit) | Implemented | `db_models.py`, `db_service.py`, `assembly.py` |
| Paginated Metadata Search (`/summary`) | Implemented | `sequences.py`, `db_service.py`, `LeftSidebar.tsx` |
| Client Undo/Redo Stack | Implemented | `dnaStore.ts`, `AppHeader.tsx` |
| Dataset Generators & Samples | Implemented | `backend/scripts/generate_*.py`, `samples/` (653 files) |
| Authentication / RBAC / Organizations | **Not implemented** | — |
| Biological Registry & Lineage Graph | **Not implemented** | — |
| Electronic Lab Notebook (ELN) & Protocols | **Not implemented** | — |
| Sample & Inventory Management | **Not implemented** | — |
| Research Workflow Engine | **Not implemented** | — |
| Scientific Insights / Dashboards / AI | **Not implemented** | — |
| Database Migrations (Alembic) | **Not implemented** | Uses `Base.metadata.create_all()` |

---

## 3. Existing Database Schema

Defined in `backend/app/models/db_models.py` (SQLAlchemy declarative async ORM):

1. **`projects`**
   - `id` (`String(64)`, PK, indexed)
   - `name` (`String(255)`, NOT NULL)
   - `owner_id` (`String(64)`, nullable)
   - `created_at` (`DateTime`, default UTC now)
   - Relationship: `sequences` (1:N, `cascade="all, delete-orphan"`)

2. **`sequences`**
   - `id` (`String(64)`, PK, indexed)
   - `project_id` (`String(64)`, FK → `projects.id`, nullable, indexed)
   - `name` (`String(255)`, NOT NULL, indexed)
   - `description` (`Text`, nullable)
   - `nucleotide_sequence` (`Text`, NOT NULL)
   - `length` (`BigInteger`, NOT NULL, default `0`)
   - `topology` (`String(20)`, NOT NULL, default `"circular"`)
   - `molecule_type` (`String(20)`, default `"DNA"`)
   - `source_format` (`String(20)`, default `"GenBank"`)
   - `checksum` (`String(64)`, nullable — SHA-256 hex digest)
   - `created_at`, `updated_at` (`DateTime`)
   - Relationships: `project`, `features` (1:N cascade), `versions` (1:N cascade)

3. **`sequence_features`**
   - `id` (`String(64)`, PK, indexed)
   - `sequence_id` (`String(64)`, FK → `sequences.id`, NOT NULL, indexed)
   - `name` (`String(255)`, NOT NULL)
   - `feature_type` (`String(64)`, NOT NULL)
   - `start`, `end` (`BigInteger`, NOT NULL — 1-based inclusive; supports `start > end` origin wrap)
   - `strand` (`SmallInteger`, default `1`)
   - `color` (`String(32)`, nullable)
   - `qualifiers` (`JSON`, default `{}`)

4. **`sequence_versions`**
   - `id` (`String(64)`, PK, indexed)
   - `sequence_id` (`String(64)`, FK → `sequences.id`, NOT NULL, indexed)
   - `version_number` (`Integer`, NOT NULL, default `1`)
   - `sequence_snapshot` (`Text`, NOT NULL)
   - `operation_description` (`String(255)`, nullable)
   - `created_at` (`DateTime`)

5. **`external_references`**
   - `id` (`String(64)`, PK, indexed)
   - `accession` (`String(64)`, NOT NULL, indexed)
   - `source` (`String(64)`, default `"NCBI GenBank"`)
   - `version` (`String(32)`, nullable)
   - `retrieved_at` (`DateTime`)
   - `record_metadata` (`JSON`, default `{}`)

---

## 4. Existing API Endpoints

All routes under `/api` (plus `/health` on root):

- **`/api/plasmids`** (`sequences.py`): `GET /summary`, `GET ""`, `GET /{plasmid_id}`, `POST ""`, `PUT /{plasmid_id}`, `DELETE /{plasmid_id}`, `POST /{plasmid_id}/edit/insert`, `POST /{plasmid_id}/edit/delete`, `POST /{plasmid_id}/edit/replace`, `POST /{plasmid_id}/transform`, `POST /{plasmid_id}/search`, `GET /{plasmid_id}/stats`, `GET /{plasmid_id}/translate`
- **`/api/plasmids/{plasmid_id}/features`** (`features.py`): `POST ""`, `PUT /{feat_id}`, `DELETE /{feat_id}`
- **`/api/files`** (`files.py`): `POST /import/text`, `POST /import/file`, `GET /export/genbank/{plasmid_id}`, `GET /export/fasta/{plasmid_id}`
- **`/api/ncbi`** (`ncbi.py`): `POST /fetch`, `GET /fetch/{accession}`
- **`/api/restriction`** (`restriction.py`): `GET /enzymes`, `GET /enzymes/{name}`, `POST /analyze`, `POST /digest`
- **`/api/primers`** & **`/api/plasmids/{plasmid_id}/primers`** (`primers.py`): `GET /presets`, `POST /analyze`, `POST /pair-check`, `POST /design`, `POST /binding-sites`, `POST /pcr`, `POST /export-amplicon`, `POST /save`
- **`/api/assembly`** (`assembly.py`): `POST /validate`, `POST /insert`, `POST /ligation`, `POST /restriction`, `POST /gibson`, `POST /golden-gate`, `POST /commit`, `GET /history/{plasmid_id}`

---

## 5. Existing Services Reusable As-Is

All scientific and core persistence services are cleanly modularized and should be preserved and reused directly:
- `SequenceService`: sequence sanitization, GC%/Tm/MW/ε260 stats, reverse complement, complement, feature-aware insert/delete/replace, IUPAC circular search, translation.
- `GenBankService`: GenBank/FASTA parsing & export with feature color mapping.
- `restriction_service`: cached REBASE catalogs (`popular`, `commercial`, `all`), cut site analysis, digestion simulation, agarose gel migration modeling.
- `primer_service`: Primer3 thermodynamics, salt presets, pair checks, primer pair design, binding sites, PCR simulation with feature inheritance.
- `assembly_service`: `pydna.assembly2` restriction cloning, ligation, Gibson, Golden Gate, direct insertion, validation.
- `DbService`: canonical `sequences` persistence, SHA-256 checksums, automatic `sequence_versions` snapshotting, paginated summary loading, default workspace ensuring, initial seeding.
- `reference_data`: authentic `pUC19` and `pBR322` seed records.

---

## 6. Technical Debt and Architectural Weaknesses

1. **No Schema Migrations:** Database tables are created via `Base.metadata.create_all()` in `app/database.py` lifespan hook — unsafe for evolving production schemas.
2. **No Backend Dependency Manifest:** Missing `backend/requirements.txt` (or `pyproject.toml`), making reproducible environment setup harder.
3. **No Authentication / Authorization:** `allow_origins=["*"]` in CORS; no user/organization/role model; all endpoints are open.
4. **SQLite `String(20)` `source_format` Length:** `SequenceRecord.source_format` is `String(20)`, while `ncbi.py` writes `"NCBI GenBank On-Demand"` (22 chars) and `db_service.py` writes `"NCBI GenBank Reference"` (22 chars). SQLite ignores length limits, but PostgreSQL would raise a `StringDataRightTruncationError`.
5. **Pydantic v1 Method Call:** Several routes call `doc.copy(update=...)` instead of `doc.model_copy(update=...)` (deprecated in Pydantic v2).
6. **Deprecated `datetime.datetime.utcnow`:** Used in `db_models.py` column defaults (deprecated in Python 3.12+).
7. **Synchronous HTTP inside Async Route:** `ncbi.py` uses blocking `urllib.request.urlopen` inside an `async def` handler.
8. **Frontend Monolith / Store Size:** `dnaStore.ts` is ~1,296 lines covering plasmids, editing, restriction, primers, PCR, and assembly in one store. New platform modules (Registry, Notebook, Inventory, Workflows, Insights) should live in dedicated module stores rather than bloating `dnaStore.ts`.
9. **Frontend Navigation:** `App.tsx` renders only the DNA Studio layout directly with no top-level workspace shell/router to switch between platform modules.
10. **Test Runner Dependency on Live Server:** `test_end_to_end_pipeline.py` contains `test_live_pagination_commit_history_and_delete`, which assumes a live server on `127.0.0.1:8000` with 5,000+ seeded plasmids, and `test_api_endpoints.py` writes directly to the default `syndatax.db`.
11. **`save_plasmid` Full Feature Rewrite:** Deletes and re-inserts all `sequence_features` on every save; works fine now, though registry/ELN foreign keys must reference `sequences.id` and `sequence_versions.id` (never volatile feature IDs).
12. **In-Memory Fallback Gap:** `main.py` logs a warning if `init_db()` fails, saying "using in-memory fallback", though the backend DB endpoints themselves still rely on SQLAlchemy sessions (only the frontend has `DEFAULT_PLASMIDS` fallback).

---

## 7. Missing Infrastructure Required for Expansion

- **Alembic** async-compatible migration setup (`backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/`).
- **Backend Dependency Manifest** (`backend/requirements.txt`).
- **Workspace / Multi-Tenancy Foundation:** `organizations`, `project_members`, and backward-compatible `organization_id` / `description` / `updated_at` additions to `projects`.
- **Canonical Entity Registry Layer:** `registry_entities` (referencing `sequences.id` and `sequence_versions.id` without duplicating nucleotide sequences) and `entity_relationships` (typed DAG edges for lineage and cross-module provenance).
- **Reusable Provenance & Lineage Service:** graph traversal for ancestors, descendants, and related records.
- **Modular Frontend Shell:** persistent workspace navigation separating `WORKSPACE` (Dashboard, Projects, Notebook, Registry, Inventory, Workflows, Insights) and `MOLECULAR DESIGN` (DNA Studio with preserved tabs/tools), plus deep-link opening of registered sequences in the existing DNA editor.
- **Auth & Permission Hook Foundation:** clean dependency hooks (e.g., request actor / project membership checks) ready to back full JWT/OIDC auth without bypassing backend validation.
- **Isolated Test Fixtures:** temp SQLite databases for new unit/integration tests so tests never mutate developer data.

---

## 8. Potential Compatibility Risks

1. **Breaking `projects` Table Compatibility:** Existing records and `DbService.ensure_default_project()` only pass `(id, name, owner_id)`. Any new column on `projects` (`organization_id`, `description`, `updated_at`) **must** be nullable or defaulted.
2. **Duplicating DNA Sequences:** Storing nucleotide strings in `registry_entities` would violate single-source-of-truth integrity and diverge from edits made in DNA Studio. Registry records must store `sequence_id` FK (+ optional `sequence_version_id` FK) only.
3. **Destructive Deletes on Registered Sequences:** Existing `DELETE /api/plasmids/{id}` deletes a sequence record. Foreign keys from `registry_entities.sequence_id` should use `ON DELETE SET NULL` or `RESTRICT` with explicit error handling so registry provenance cannot silently vanish.
4. **PostgreSQL vs. SQLite Portability:** Use SQLAlchemy's portable `JSON().with_variant(JSONB(), "postgresql")` (from `sqlalchemy.dialects.postgresql`) so models get `JSONB` on PostgreSQL while remaining fully runnable on SQLite. Avoid SQLite-incompatible `ALTER TABLE` commands in Alembic by using `render_as_batch=True` when dialect is SQLite.
5. **Preserving `dnaStore.ts` & Vite Dev Proxy:** Switching to a multi-module UI shell must mount the existing `AppHeader` / `TopToolbar` / `LeftSidebar` / `CircularMap` / `LinearMap` / `SequenceEditor` / `RightPropertiesPanel` / `BottomAnalysisPanel` intact when in DNA Studio mode, and keep `/api/*` paths backward compatible.

---

## 9. Recommended Implementation Sequence

1. **Phase 1 — Scientific Data Foundation & Biological Registry *(Current Phase)***
   - Add `backend/requirements.txt` and configure **Alembic** migrations.
   - Add `organizations`, `project_members`, backward-compatible `projects` extension, `registry_entities`, `entity_relationships`.
   - Implement Registry schemas, `registry_service.py`, `provenance_service.py`, and `/api/registry` (+ minimal `/api/projects` foundation) endpoints.
   - Add isolated backend tests covering CRUD, duplicate human-readable IDs, sequence linking, lineage traversal, cycle/self-loop prevention, delete rules, and DNA editor integration.
   - Build modular frontend Workspace Shell + `frontend/src/modules/registry/` (search, filter, pagination, register modal, detail view, interactive SVG lineage graph, **Open in DNA Studio** button).
   - Auto-seed baseline registry records linked to existing `pUC19` / `pBR322` canonical sequences **only when explicitly run/configured** without fabricating experimental results.

2. **Phase 2 — Electronic Lab Notebook (ELN) & Protocols**
   - Add `protocols`, `notebook_entries`, `entry_versions`, `experiment_results`, file attachment handling (secure path validation & size/type limits), autosave, linked entities/revisions/samples, revision snapshots.

3. **Phase 3 — Sample & Inventory Management**
   - Add `inventory_locations` (hierarchical: Lab → Freezer → Rack → Box → Position), `samples` (linked to `registry_entities` and optional `sequence_versions`), `inventory_transactions` (immutable audit ledger).

4. **Phase 4 — Research Workflow Engine**
   - Add `workflow_templates`, `workflow_runs`, `workflow_tasks` with task dependency DAGs and native integration into existing restriction, primer, PCR, and assembly APIs.

5. **Phase 5 — Scientific Insights, Authentication Hardening & AI Foundation**
   - Full JWT/session authentication & RBAC enforcement across all routers.
   - Project/experiment/construct/workflow analytics dashboards and cross-module provenance search.
   - Grounded RAG/AI assistant strictly citing real SynDatax database records.
