# SynDatax Phase 7 — Independent Release Audit

Independent code-level audit of `D:\SYNDATAX` covering all FastAPI routes, scientific engines, ORM models, Alembic migrations, authentication/RBAC, cross-module linking, file handling, AI retrieval, frontend UX, and deployment hygiene.

---

## Severity Classification Summary

| ID | Severity | Area | Finding | Status |
| --- | --- | --- | --- | --- |
| SEC-01 | **Critical** | Workflow Execution | `_load_sequence_snapshot()` in [workflow_execution_service.py](file:///D:/SYNDATAX/backend/app/services/workflow_execution_service.py) fetched any `SequenceRecord` by `sequence_id` with no project authorization check (cross-project IDOR via `primer-design`, `restriction-analysis`, `pcr`, and `assembly`). | **Fixed** (enforces `require_project_access(db, actor_id, seq.project_id, min_role="viewer")`) |
| SEC-02 | **Critical** | Workflow Linking | `WorkflowTaskService.add_link()` in [workflow_task_service.py](file:///D:/SYNDATAX/backend/app/services/workflow_task_service.py) verified `sample_id`/`notebook_entry_id` project scope but omitted checks on `registry_entity_id`, `sequence_id`, and `protocol_id`. | **Fixed** (enforces `require_project_access` for all three) |
| SEC-03 | **Critical** | ELN Linking | `ScientificRecordLinkService.create_link()` in [scientific_record_link_service.py](file:///D:/SYNDATAX/backend/app/services/scientific_record_link_service.py) verified `sample_id` project scope but omitted checks on `registry_entity_id`, `sequence_id`, and `target_entry_id`. | **Fixed** (enforces `require_project_access` for all three) |
| SEC-04 | **High** | Inventory Creation | `SampleService.create_sample()` in [sample_service.py](file:///D:/SYNDATAX/backend/app/services/sample_service.py) allowed linking a `registry_entity_id` or `sequence_id` belonging to a different project. | **Fixed** (rejects cross-project entity/sequence references with HTTP `400`) |
| SEC-05 | **High** | File Import / Export | [files.py](file:///D:/SYNDATAX/backend/app/api/files.py) read uploaded files into RAM without a size cap (DoS risk) and interpolated raw `doc.name` into `Content-Disposition` (CR/LF, quote breakout, path-traversal risk). | **Fixed** (enforces `ELN_MAX_UPLOAD_BYTES` → HTTP `413`; sanitizes filenames & collapses `..`) |
| SCI-01 | **High** | Sequence Translation | `SequenceService.translate_sequence()` in [sequence_service.py](file:///D:/SYNDATAX/backend/app/services/sequence_service.py) silently mapped negative reading frames (`-1`, `-2`, `-3`) and invalid frames to frame `+1` while API returned the requested frame number. | **Fixed** (true 6-frame translation via `reverse_complement()`, invalid frames return HTTP `400`) |
| SCI-02 | **High** | Circular Sequence Edits | `SequenceService.delete_sequence()` left origin-spanning features (`start > end`) completely untouched after deletions, corrupting coordinates and potentially exceeding sequence length. | **Fixed** (adjusts gap shifts, truncation, unwrapping, and complete removal accurately) |
| SCI-03 | **High** | GenBank Round-Trip | `GenBankService.parse_genbank()` in [genbank_service.py](file:///D:/SYNDATAX/backend/app/services/genbank_service.py) flattened origin-spanning `CompoundLocation` features to `1..len(seq)`; `export_genbank()` compared 0-based `f_start` with 1-based `f_end`. | **Fixed** (preserves wrap-around coordinates & compares `feat.start <= feat.end`) |
| SCI-04 | **Medium** | DNA Validation | `SequenceService.calculate_stats()` regex included uracil (`U`), falsely marking RNA strings as `is_valid_dna=True`. | **Fixed** (`^[ACGTNRYWSKMBDHV]+$`) |
| DB-01 | **Medium** | PostgreSQL Readiness | Live PostgreSQL & Docker are not installed on this Windows host; live `asyncpg` migration/locking/sequence-code tests remain unexecuted. | **Open (Environmental Blocker)** |
| DB-02 | **Medium** | Concurrent Code Gen | Human-readable ID generators (`PLS-*`, `SMP-*`, `NB-*`, `WFR-*`) use DB max+1 logic suitable for single-node deployments; multi-worker PG should use PostgreSQL `SEQUENCE` objects. | **Open (Documented)** |
| DB-03 | **Low** | Migration Downgrade | Downgrading `0002_phase1_org_and_registry.py` shrinks `sequences.source_format` from `64` → `20`, which fails on PG if rows >20 chars exist. | **Open (Documented)** |
| UX-01 | **Low** | Duplicate Chrome | `NotebookPage.tsx` and `InventoryPage.tsx` retain inner `<AuthGate>` wrappers and header `<LogOut>` buttons redundant with `WorkspaceShell`. | **Open (Non-blocking)** |
| UX-02 | **Low** | Browser Dialogs | `WorkflowsPage.tsx` uses `window.prompt` for cancellation reason; `AppHeader.tsx` uses `alert()` on export failure. | **Open (Non-blocking)** |
| UX-03 | **Low** | Accessibility | Icon-only close buttons in `SequenceRevisionsModal.tsx` and `WorkflowsPage.tsx` lacked `aria-label`. | **Fixed** |
| PERF-01 | **Low** | Frontend Bundle | Production Vite JS chunk is `700.55 kB` (`168.26 kB` gzipped), exceeding the 500 kB advisory threshold. | **Open (Code splitting recommended)** |
| INFO-01 | **Informational** | Git & Secret Hygiene | `git ls-files` confirmed zero tracked `.env`, `.db`, `uploads/`, or credential files. Zero `eval`/`exec`/`shell=True`/raw SQL string interpolation patterns found in `backend/app/`. | **Clean** |
| INFO-02 | **Informational** | Pydantic v2 Warnings | Migrated remaining 4 `feat.copy(update=...)` calls in `sequence_service.py` to `model_copy(update=...)`; zero Pydantic deprecation warnings remain in Phase 7 pytest runs. | **Fixed** |
| INFO-03 | **Informational** | Pre-existing Test Files | `test_api_endpoints.py` invokes route handlers directly (passing FastAPI `Query` objects); `test_end_to_end_pipeline.py::test_live_pagination_commit_history_and_delete` requires a 5,000-plasmid pre-seeded DB. | **Documented** |

---

## Independent Audit Notes

- **Raw SQL / Unsafe Execution Check:** Only `main.py` `/ready` executes `text("SELECT 1")`. Zero dynamic SQL construction, `eval`, `exec`, `pickle`, `yaml.load`, or `subprocess(..., shell=True)` exist in `backend/app/`.
- **Authentication & Authorization:** All legacy and Phase 1–6 routers require Bearer JWT (`get_current_user` or `get_optional_current_user` when DB lookup is conditional). All 4 newly discovered cross-project IDOR paths (SEC-01 through SEC-04) were patched and locked down with regression tests.
- **Dev/Prod Parity:** Added `/health` and `/ready` proxies to [vite.config.ts](file:///D:/SYNDATAX/frontend/vite.config.ts) to match production [nginx.conf](file:///D:/SYNDATAX/frontend/nginx.conf).
