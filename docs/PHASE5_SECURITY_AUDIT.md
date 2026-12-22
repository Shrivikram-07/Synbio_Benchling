# SynDatax Phase 5 Security Audit

> **Audit Date:** 2026-12-22  
> **Scope:** Full-platform authentication, resource-level authorization, secret management, file handling, AI retrieval safety, and PostgreSQL compatibility review across `D:\SYNDATAX`.

---

## 1. Existing Security Architecture (Pre-Phase 5)
- **Authentication:** HS256-signed JWTs + PBKDF2-HMAC-SHA256 password hashing (310,000 iterations, 16-byte per-user salt) implemented in `backend/app/core/security.py`.
- **Authorization:** Project-scoped `project_members` table with role hierarchy `viewer (1) < researcher (2) < editor (3) < admin (4) < owner (5)` enforced via `require_project_access()`.
- **Already Protected:** `/api/auth/me`, `/api/notebook/*`, `/api/notebook/protocols/*`, `/api/inventory/*`, `/api/workflows/*`.
- **Attachment Security:** Extension allowlist, PNG/JPEG/PDF magic-byte checks, 10 MB size cap, UUID storage names, resolved-path containment checks, authenticated downloads.

---

## 2. Vulnerabilities & Risks Identified

| Severity | Area | Finding | Remediation (Phase 5) |
|---|---|---|---|
| **Critical** | Legacy Phase 1 Routes | `/api/plasmids/*`, `/api/plasmids/{id}/features/*`, `/api/registry/*`, `/api/projects/*`, `/api/organizations`, `/api/files/*`, `/api/ncbi/*`, `/api/assembly/commit`, `/api/assembly/history/{id}`, and `/api/plasmids/{id}/primers/save` had no JWT dependency or project RBAC check. | Enforce `Depends(get_current_user)` and resource-level `require_project_access()` / `list_accessible_project_ids()` on every DB-backed endpoint. |
| **High** | Forged Owner / Project Scope | `POST /api/projects` accepted optional client `owner_id`. `POST /api/plasmids` and `POST /api/registry/entities` defaulted to `default_project` without verifying membership. | Derive `owner_id` / `created_by` strictly from authenticated `current_user.id`; validate `project_id` membership server-side. |
| **High** | Default JWT Secret | `config.py` always allowed `"dev-only-syndatax-change-in-production-secret-key"` even in production environments. | Add `ENVIRONMENT` + `validate_security_config()` failing fast on startup if running in production with missing, short (<32 chars), or default `JWT_SECRET`. |
| **High** | Cross-Project IDOR on Sequences/Files | Any caller could read, modify, export, or delete any `plasmid_id` or `registry_id` by guessing its ID. | Resolve record's `project_id` and require project membership (`viewer` for read/export, `researcher+` for edits/imports/saves, `editor+` for delete/membership mgmt). |
| **Medium** | Prompt Injection & Data Leakage (New AI) | Storing untrusted ELN notes or sequence descriptions introduces risk of cross-project leakage or prompt injection when sent to an LLM. | Scope retrieval strictly via `list_accessible_project_ids(db, user.id)`, wrap retrieved content in untrusted-data delimiters, forbid arbitrary SQL/shell/code execution, keep API keys server-side only, require structured record citations. |
| **Low** | CORS & Logging | Dev origins allowed; Pydantic v1 `copy()` deprecation in `sequences.py`. | Keep CORS allowlist env-configured (`CORS_ORIGINS`), avoid logging tokens/passwords/secrets, replace `doc.copy` with `doc.model_copy`. |

---

## 3. Endpoints Requiring Changes
- `backend/app/api/sequences.py` — all `/api/plasmids/*` endpoints
- `backend/app/api/features.py` — all `/api/plasmids/{id}/features/*` endpoints
- `backend/app/api/files.py` — `/import/text`, `/import/file`, `/export/genbank/{id}`, `/export/fasta/{id}`
- `backend/app/api/ncbi.py` — `/fetch`, `/fetch/{accession}`
- `backend/app/api/registry.py` — all `/api/registry/*` endpoints
- `backend/app/api/projects.py` — `/organizations`, `/projects`, `/projects/{id}/members`
- `backend/app/api/assembly.py` — `/commit`, `/history/{id}` (plus validate `plasmid_id` ownership inside `_hydrate_fragment`)
- `backend/app/api/primers.py` — `/export-amplicon`, `/plasmids/{id}/primers/save`

Stateless pure-compute endpoints (`/api/restriction/enzymes`, `/api/restriction/analyze`, `/api/restriction/digest`, `/api/primers/presets`, `/api/primers/analyze`, `/api/primers/pair-check`, `/api/primers/design`, `/api/primers/binding-sites`, `/api/assembly/validate`, `/api/assembly/insert`, `/api/assembly/ligation`, `/api/assembly/restriction`, `/api/assembly/gibson`, `/api/assembly/golden-gate`) do not read or mutate private DB records when called with raw sequence strings.

---

## 4. Compatibility & Migration Notes
- **Existing Users & Passwords:** Password hashing (`pbkdf2_sha256$310000$...`) and HS256 JWT claims remain 100% compatible with Phase 2.
- **No Destructive Schema Changes Required:** Phase 5 Insights, Search, Provenance, and Grounded AI reuse all Phase 1–4 tables (`0001`–`0005`).
- **Frontend Compatibility:** `frontend/src/services/api.ts` and `registryApi.ts` attach `Authorization: Bearer <token>` from `useAuthStore`; `App.tsx` presents a unified Sign In / Register screen so every workspace module operates with a real authenticated identity.

---

## 5. Required Security Tests
1. Unauthenticated requests to every legacy & new protected endpoint return `401`.
2. Forged/expired/malformed JWTs return `401`.
3. `viewer` cannot create/edit/delete sequences, features, entities, projects, or members (`403`).
4. Cross-project reads, edits, exports, deletions, search results, provenance graphs, and AI queries are denied (`403` or excluded).
5. Client-supplied `owner_id` / `created_by` cannot impersonate another user.
6. Production startup (`ENVIRONMENT=production`) rejects missing, short, or default `JWT_SECRET`.
7. Prompt-injection text stored inside a notebook entry cannot execute code or widen AI retrieval scope.

---

## 6. Remaining Limitations
- **PostgreSQL Live Test:** Local PostgreSQL (`psql`/`postgres`) is not installed in this environment; compatibility is verified via SQLAlchemy portable types and Alembic batch mode, but a live PostgreSQL CI test is required before production deployment.
- **Token Revocation / Refresh Tokens:** Current JWTs are stateless 12-hour access tokens; add server-side refresh/revocation lists before high-security enterprise rollout.
- **Rate Limiting:** API rate limiting and brute-force login throttling should be added at the reverse proxy (Nginx/Cloudflare) or middleware layer prior to public internet exposure.
- **Stateless Compute Endpoints:** Compute endpoints accept raw DNA strings without JWT; gate them at the API gateway if restricting compute usage by tenant is desired.
