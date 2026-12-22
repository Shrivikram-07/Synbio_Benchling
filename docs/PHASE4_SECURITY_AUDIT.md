# SynDatax Phase 4 Security Audit — Legacy Route Hardening Plan

> **Audit Date:** 2026-12-22  
> **Scope:** Auth & project-scoped authorization posture across all FastAPI routers prior to multi-user / public deployment.

## Current Protection Status

| Router Prefix | JWT Auth | Project RBAC | Status |
|---|---|---|---|
| `/api/auth/me` | Required | N/A | Protected (Phase 2) |
| `/api/notebook/*` | Required | Enforced (`viewer`/`researcher`) | Protected (Phase 2) |
| `/api/notebook/protocols/*` | Required | Enforced | Protected (Phase 2) |
| `/api/inventory/*` | Required | Enforced (`viewer`/`researcher`/`editor`) | Protected (Phase 3) |
| `/api/workflows/*` | Required | Enforced (`viewer`/`researcher`/`editor`) | Protected (Phase 4) |
| `/api/plasmids/*` | **Open (Legacy)** | Not enforced | **Action Required before prod** |
| `/api/registry/*` | **Open (Legacy)** | Not enforced | **Action Required before prod** |
| `/api/projects/*`, `/api/organizations` | **Open (Legacy)** | Not enforced | **Action Required before prod** |
| `/api/files/*`, `/api/ncbi/*` | **Open (Legacy)** | Not enforced | **Action Required before prod** |
| `/api/restriction/*`, `/api/primers/*`, `/api/assembly/*` | **Open (Stateless compute)** | N/A (save/commit routes touch DB) | Gate DB-mutating routes |

## Safe Rollout Plan (Phase 5 Hardening Task)
1. **Frontend API Token Injection:** Update `frontend/src/services/api.ts` and `registryApi.ts` to send `Authorization: Bearer <token>` from `useAuthStore` on every request, and wrap `App.tsx` with an optional/required workspace login gate controlled by `VITE_REQUIRE_AUTH`.
2. **Backend Enforcement Flag:** Add `REQUIRE_GLOBAL_AUTH` (default `true` when `DATABASE_URL` is non-SQLite, configurable for local single-user dev) and attach `Depends(get_current_user)` + `require_project_access()` to `/api/plasmids/*`, `/api/registry/*`, `/api/projects/*`, `/api/files/*`, `/api/ncbi/*`, `/api/assembly/commit`, and `/api/plasmids/{id}/primers/save`.
3. **Production Secret Enforcement:** Fail fast on startup when `JWT_SECRET` equals the dev placeholder while running against PostgreSQL.
4. **Local User Migration:** Assign legacy `default_project` ownership to the first admin registered via a one-time CLI bootstrap command.
