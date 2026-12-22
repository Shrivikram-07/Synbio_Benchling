# SynDatax Phase 9 — Browser End-to-End (Playwright) Report

**Date:** 2026-12-22  
**Test Suite:** [syndatax.e2e.spec.ts](file:///D:/SYNDATAX/frontend/tests/e2e/syndatax.e2e.spec.ts)  
**Configuration:** [playwright.config.ts](file:///D:/SYNDATAX/frontend/playwright.config.ts)  
**Browser:** Local Google Chrome (`channel: 'chrome'`, headless, `1440×900`)  
**Stack:** Fresh **PostgreSQL 18.0** database (`syndatax_phase9_e2e`, migrated via `alembic upgrade head`, dropped after run) + production-mode FastAPI (`APP_ENV=production`, `AUTO_CREATE_SCHEMA=false`, `127.0.0.1:8000`) + live Vite React 19 app (`127.0.0.1:5173`)

## 1. Setup Note

`@playwright/test` was installed in `frontend/package.json` with `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1` and configured to run against the host's installed Google Chrome (`C:\Program Files\Google\Chrome\Application\chrome.exe`), because Playwright's bundled Chromium binary was not pre-installed in `$env:LOCALAPPDATA\ms-playwright`.

Run script added to [package.json](file:///D:/SYNDATAX/frontend/package.json):

```bash
npm --prefix frontend run test:e2e
```

## 2. Result Summary

- **Status:** **PASSED (1/1)**
- **Command:** `npx playwright test --reporter=list`
- **Duration:** `21.1s` (test execution: `19.0s`)
- **Console / uncaught page errors:** `0`
- **Backend `/ready` check:** `{"status":"ready","database":"connected","dialect":"postgresql","version":"2.5.0"}`

## 3. Journeys Exercised End-to-End

1. **Multi-User Isolation Seeding:** Created a second user, private project, and private Registry plasmid (`PLS-PRIV*`) via live API.
2. **Auth Gate, Logout Revocation & Login Error Handling:**
   - Verified unauthenticated load shows `Sign in to SynDatax`.
   - Registered researcher account in browser UI and confirmed navigation shell + user display name.
   - Captured `localStorage['syndatax_access_token']`, clicked `Sign out`, awaited `POST /api/auth/logout` (`200`), confirmed login form reset with empty password, and verified old JWT returns `401` on `GET /api/auth/me`.
   - Submitted wrong password and verified error banner renders.
   - Logged back in with valid credentials.
3. **Projects:** Created a dedicated project via the Projects UI modal.
4. **Sequence Editing & Revisions:** Created a circular DNA plasmid (`eGFP` feature) and updated it via API to produce 2 sequence revisions; verified `/api/plasmids/{id}/versions` returns ≥ 2 revisions.
5. **Biological Registry & Cross-Project RBAC:**
   - Verified private entity owned by second user is **not** visible in Registry list.
   - Registered a new construct via the Registry UI modal linked to the dedicated project and canonical sequence.
   - Opened the detail panel and verified generated `PLS-*` code.
6. **DNA Studio Integration:** Clicked `Open in DNA Studio` from Registry detail panel and verified the plasmid renders in DNA Studio.
7. **ELN Notebook:** Created a new notebook entry via the UI modal, verified editor opens with the title, and clicked **Complete** in the UI to transition status to `completed`.
8. **Inventory Lifecycle:** Created Freezer → Box hierarchy, registered parent sample linked to `PLS-*`, aliquoted `20 µL` into Box, consumed `10 µL` (remaining `70 µL`), opened Inventory UI, verified `SMP-*` code, remaining quantity `70`, and `aliquoted` transaction record appear.
9. **Research Workflows:** Opened Workflows, launched a run from `WFT-00001` via the UI modal, confirmed run renders with `ready` initial task.
10. **Insights, Unified Search & Provenance Explorer:**
    - Opened Insights, searched for `PLS-*` in Unified Search and confirmed entity appears.
    - Searched for the isolated second user's `PLS-PRIV*` code and confirmed **zero** leak of `Secret Plasmid`.
    - Ran Provenance Explorer on `PLS-*` and confirmed entity appears.
11. **Grounded AI Assistant:**
    - Asked `"What constructs have I registered in this project?"` → verified `PLS-*` citation returned in retrieval-only mode.
    - Asked `"What is the mass spec peak for Mars sample SMP-99999?"` → verified honest insufficient-evidence response.

## 4. Real Defects Found & Fixed During E2E

1. **AuthGate Post-Logout Form Reset (`frontend` bug):** [AuthGate.tsx](file:///D:/SYNDATAX/frontend/src/modules/notebook/components/AuthGate.tsx) retained `mode='register'` and the prior password in component state after clicking `Sign out`. **Fixed** by resetting mode and clearing password/display name on `user` transitions.
2. **WorkflowsPage Modal Template Race (`frontend` bug):** [WorkflowsPage.tsx](file:///D:/SYNDATAX/frontend/src/modules/workflows/pages/WorkflowsPage.tsx) had `runTplId` stale/empty if **Launch Run** was clicked before templates finished loading, causing a Pydantic `string_too_short` error on `workflow_template_id`. **Fixed** `loadList` to use functional state updates, added a defensive guard in `handleCreateRun`, and disabled **Start Run** until active templates load.
3. **AI Retrieval Insufficient-Evidence Gap (documented):** In [retrieval.py](file:///D:/SYNDATAX/backend/app/services/ai/retrieval.py#L41), `_CODE_PATTERN` only matches SynDatax prefixes (`PLS|DNA|RNA|PRT|PRM|SMP|NB|WFR|WFT|SEQ|CLN|PCR`). A nonexistent non-SynDatax code (`XYZ-99999`) paired with `"sample"` returned project samples instead of an empty set. E2E verified honest refusal using SynDatax format `SMP-99999`; widening the code-prefix/relevance guard is logged as a follow-up.

## 5. Unverified Browser Items

- Multi-browser matrix (Firefox, WebKit/Safari) was not executed; only Google Chrome was tested.
- Full drag/click execution of every workflow task form (Primer3, Restriction, PCR, pydna Assembly) inside the browser UI was covered by Phase 6 API journey tests rather than Playwright.
- File upload/download attachment round-trip via browser file chooser was covered by backend Phase 2 & Phase 7 tests rather than Playwright.
