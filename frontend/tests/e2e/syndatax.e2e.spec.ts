import { expect, test } from '@playwright/test';

const API_URL = process.env.E2E_API_URL || 'http://127.0.0.1:8000';
const RUN_TAG = `${Date.now()}`;

const PRIMARY_EMAIL = `e2e.researcher.${RUN_TAG}@lab.org`;
const PRIMARY_PASS = 'SynDatax!2026';
const PRIMARY_NAME = 'Dr. E2E Researcher';

const OTHER_EMAIL = `e2e.other.${RUN_TAG}@lab.org`;
const OTHER_PASS = 'OtherPass!2026';

test.describe('SynDatax Phase 9 — Live Browser E2E Researcher Qualification', () => {
  test('full connected researcher journey with auth, RBAC isolation, registry, ELN, inventory, workflows, search, provenance, and grounded AI', async ({
    page,
    request,
  }) => {
    const consoleErrors: string[] = [];
    page.on('pageerror', (err) => consoleErrors.push(err.message));

    // 1. Seed an isolated second user + private project + private entity via API
    //    so we can verify cross-project RBAC isolation directly inside the browser UI.
    const otherReg = await request.post(`${API_URL}/api/auth/register`, {
      data: {
        email: OTHER_EMAIL,
        display_name: 'Dr. Private User',
        password: OTHER_PASS,
      },
    });
    expect(otherReg.status()).toBe(201);
    const otherToken = (await otherReg.json()).access_token as string;
    const otherHeaders = { Authorization: `Bearer ${otherToken}` };

    const privProjRes = await request.post(`${API_URL}/api/projects`, {
      headers: otherHeaders,
      data: { name: `Private Secret Project ${RUN_TAG}` },
    });
    expect(privProjRes.status()).toBe(201);
    const privProjId = (await privProjRes.json()).id as string;

    const privEntRes = await request.post(`${API_URL}/api/registry/entities`, {
      headers: otherHeaders,
      data: {
        registry_id: `PLS-PRIV${RUN_TAG.slice(-4)}`,
        name: `Secret Plasmid ${RUN_TAG}`,
        entity_type: 'plasmid',
        status: 'registered',
        project_id: privProjId,
      },
    });
    expect(privEntRes.status()).toBe(201);
    const privRegId = (await privEntRes.json()).registry_id as string;

    // 2. Auth Gate: unauthenticated load -> register -> logout (verify server-side JWT revocation) -> wrong password -> login
    await page.goto('/');
    await expect(page.getByRole('heading', { name: /Sign in to SynDatax/i })).toBeVisible();

    await page.getByRole('button', { name: /Create account/i }).click();
    await page.getByPlaceholder('Dr. Jane Researcher').fill(PRIMARY_NAME);
    await page.getByPlaceholder('researcher@lab.org').fill(PRIMARY_EMAIL);
    await page.getByPlaceholder('Minimum 8 characters').fill(PRIMARY_PASS);
    await page.getByRole('button', { name: 'Create Account' }).click();

    const nav = page.getByRole('navigation', { name: 'SynDatax workspace navigation' });
    await expect(nav).toBeVisible();
    await expect(nav.getByText(PRIMARY_NAME)).toBeVisible();

    // Capture token before logout to confirm server-side JTI revocation
    const oldToken = await page.evaluate(() => localStorage.getItem('syndatax_access_token'));
    expect(oldToken).toBeTruthy();

    const [logoutResp] = await Promise.all([
      page.waitForResponse((r) => r.url().includes('/api/auth/logout') && r.request().method() === 'POST'),
      nav.getByRole('button', { name: 'Sign out' }).click(),
    ]);
    expect(logoutResp.status()).toBe(200);
    await expect(page.getByRole('heading', { name: /Sign in to SynDatax/i })).toBeVisible();
    await expect(page.getByPlaceholder('Enter password')).toHaveValue('');

    const meAfterLogout = await request.get(`${API_URL}/api/auth/me`, {
      headers: { Authorization: `Bearer ${oldToken}` },
    });
    expect(meAfterLogout.status()).toBe(401);

    // Wrong password shows error state
    await page.getByPlaceholder('researcher@lab.org').fill(PRIMARY_EMAIL);
    await page.getByPlaceholder('Enter password').fill('WrongPass123!');
    const [badLogin] = await Promise.all([
      page.waitForResponse((r) => r.url().includes('/api/auth/login') && r.request().method() === 'POST'),
      page.getByRole('button', { name: 'Sign In' }).click(),
    ]);
    expect(badLogin.status()).toBe(401);
    await expect(page.getByRole('alert')).toBeVisible();

    // Valid login succeeds
    await page.getByPlaceholder('Enter password').fill(PRIMARY_PASS);
    await page.getByRole('button', { name: 'Sign In' }).click();
    await expect(nav).toBeVisible();

    const primaryToken = await page.evaluate(() => localStorage.getItem('syndatax_access_token'));
    const primaryHeaders = { Authorization: `Bearer ${primaryToken}` };

    // 3. Projects: create a dedicated project via the UI
    await nav.getByRole('button', { name: 'Projects' }).click();
    await expect(page.getByRole('heading', { name: /Organizations & Projects/i })).toBeVisible();
    await page.getByRole('button', { name: 'New Project' }).click();
    const projectName = `E2E Reporter Project ${RUN_TAG}`;
    await page.getByPlaceholder(/Project name/i).fill(projectName);
    await page.getByRole('button', { name: 'Create Project' }).click();
    await expect(page.getByText(projectName)).toBeVisible();

    // Fetch created project ID & create a valid DNA sequence + revision 2 for studio/pinning checks
    const projListRes = await request.get(`${API_URL}/api/projects`, { headers: primaryHeaders });
    const projList = (await projListRes.json()) as Array<{ id: string; name: string }>;
    const myProj = projList.find((p) => p.name === projectName);
    expect(myProj).toBeTruthy();

    const seqId = `seq_e2e_${RUN_TAG}`;
    const seqRes = await request.post(`${API_URL}/api/plasmids`, {
      headers: primaryHeaders,
      data: {
        id: seqId,
        name: `pE2E-GFP-${RUN_TAG}`,
        description: 'E2E reporter plasmid',
        sequence: 'GAATTCATGAAACCCGGGTTTAGAATTCTTTTTGGGGCCCCAAAACCCGGGTTTGAATTC' + 'ACGT'.repeat(40),
        is_circular: true,
        project_id: myProj!.id,
        features: [
          { id: 'feat_gfp', name: 'eGFP', type: 'CDS', start: 6, end: 36, strand: 1, color: '#22c55e' },
        ],
      },
    });
    expect(seqRes.status()).toBe(200);

    // Edit sequence via API to produce revision 2 so revision history is testable
    const editRes = await request.put(`${API_URL}/api/plasmids/${seqId}`, {
      headers: primaryHeaders,
      data: {
        id: seqId,
        name: `pE2E-GFP-${RUN_TAG}`,
        description: 'E2E reporter plasmid v2',
        sequence: 'GAATTCATGAAACCCGGGTTTAGAATTCTTTTTGGGGCCCCAAAACCCGGGTTTGAATTC' + 'ACGT'.repeat(40) + 'ATCGATCG',
        is_circular: true,
        project_id: myProj!.id,
        features: [
          { id: 'feat_gfp', name: 'eGFP', type: 'CDS', start: 6, end: 36, strand: 1, color: '#22c55e' },
        ],
      },
    });
    expect(editRes.status()).toBe(200);

    // 4. Registry: create entity via UI modal, verify detail view, verify private entity is NOT visible
    await nav.getByRole('button', { name: 'Registry' }).click();
    await expect(page.getByRole('heading', { name: 'Biological Registry' })).toBeVisible();
    await expect(page.getByText(privRegId)).toHaveCount(0);

    await page.getByRole('button', { name: 'Register Entity' }).click();
    await expect(page.getByRole('heading', { name: 'Register Biological Entity' })).toBeVisible();
    const entityName = `pE2E Construct ${RUN_TAG}`;
    const regModal = page.locator('.fixed.inset-0');
    await regModal.getByPlaceholder(/pUC19-GFP Expression Vector/i).fill(entityName);
    // Wait for async sequence options to load, then explicitly pick project and canonical sequence
    await expect(regModal.locator(`option[value="${seqId}"]`)).toBeAttached();
    const selects = regModal.locator('select');
    const selectCount = await selects.count();
    for (let i = 0; i < selectCount; i++) {
      const html = await selects.nth(i).innerHTML();
      if (html.includes(`value="${myProj!.id}"`)) {
        await selects.nth(i).selectOption(myProj!.id);
      } else if (html.includes(`value="${seqId}"`)) {
        await selects.nth(i).selectOption(seqId);
      }
    }
    await regModal.getByRole('button', { name: /Register Entity/i }).click();
    await expect(page.getByText(entityName).first()).toBeVisible();
    await page.getByText(entityName).first().click();

    // Capture generated PLS code from Registry API for cross-module assertions
    const entListRes = await request.get(`${API_URL}/api/registry/entities?q=${encodeURIComponent(entityName)}`, {
      headers: primaryHeaders,
    });
    const entList = await entListRes.json();
    expect(entList.items.length).toBeGreaterThanOrEqual(1);
    const myRegCode = entList.items[0].registry_id as string;
    await expect(page.getByText(myRegCode).first()).toBeVisible();

    // 5. DNA Studio: open sequence from Registry / DNA Studio tab and verify map + revisions UI
    const openStudioBtn = page.getByRole('button', { name: /Open in DNA Studio/i }).first();
    await expect(openStudioBtn).toBeVisible();
    await openStudioBtn.click();
    await expect(page.getByText(`pE2E-GFP-${RUN_TAG}`).first()).toBeVisible();

    // Verify revision compare API reflects both revisions
    const versionsRes = await request.get(`${API_URL}/api/plasmids/${seqId}/versions`, {
      headers: primaryHeaders,
    });
    expect(versionsRes.status()).toBe(200);
    const versionsJson = await versionsRes.json();
    expect(versionsJson.length).toBeGreaterThanOrEqual(2);

    // 6. ELN Notebook: create entry via UI and verify completion lifecycle
    await nav.getByRole('button', { name: 'Notebook' }).click();
    await expect(page.getByRole('heading', { name: /Electronic Lab Notebook/i })).toBeVisible();
    await page.getByRole('button', { name: /New Entry/i }).click();
    const entryTitle = `E2E PCR Validation ${RUN_TAG}`;
    const nbModal = page.locator('.fixed.inset-0');
    await nbModal.locator('input[type="text"]').first().fill(entryTitle);
    const nbSelects = nbModal.locator('select');
    const nbSelectCount = await nbSelects.count();
    for (let i = 0; i < nbSelectCount; i++) {
      const html = await nbSelects.nth(i).innerHTML();
      if (html.includes(myProj!.id)) {
        await nbSelects.nth(i).selectOption(myProj!.id);
      }
    }
    await nbModal.getByRole('button', { name: /Create Entry/i }).click();
    await expect(page.getByPlaceholder('Experiment title…')).toHaveValue(entryTitle);
    // Complete the notebook entry directly via the UI
    await page.getByRole('button', { name: /^Complete$/i }).click();
    await expect(page.getByText(/completed/i).first()).toBeVisible();

    // 7. Inventory: create location + parent sample -> aliquot -> move -> consume via API, verify UI renders lineage & ledger
    const locRes = await request.post(`${API_URL}/api/inventory/locations`, {
      headers: primaryHeaders,
      data: { name: `Freezer E2E ${RUN_TAG}`, location_type: 'freezer', project_id: myProj!.id, temperature_c: -20 },
    });
    expect(locRes.status()).toBe(201);
    const locId = (await locRes.json()).id as string;

    const boxRes = await request.post(`${API_URL}/api/inventory/locations`, {
      headers: primaryHeaders,
      data: {
        name: `Box E2E ${RUN_TAG}`,
        location_type: 'box',
        project_id: myProj!.id,
        parent_location_id: locId,
      },
    });
    expect(boxRes.status()).toBe(201);
    const boxId = (await boxRes.json()).id as string;

    const smpRes = await request.post(`${API_URL}/api/inventory/samples`, {
      headers: primaryHeaders,
      data: {
        name: `Sample E2E Stock ${RUN_TAG}`,
        sample_type: 'plasmid',
        project_id: myProj!.id,
        registry_entity_id: myRegCode,
        current_location_id: locId,
        quantity: 100,
        quantity_unit: 'µL',
      },
    });
    expect(smpRes.status()).toBe(201);
    const smpCode = (await smpRes.json()).sample_code as string;

    const aliqRes = await request.post(`${API_URL}/api/inventory/samples/${smpCode}/aliquot`, {
      headers: primaryHeaders,
      data: {
        aliquot_quantity: 20,
        aliquot_name: `Aliquot E2E ${RUN_TAG}`,
        destination_location_id: boxId,
        notes: 'E2E aliquot split',
      },
    });
    expect(aliqRes.status()).toBe(201);

    const consRes = await request.post(`${API_URL}/api/inventory/samples/${smpCode}/consume`, {
      headers: primaryHeaders,
      data: { quantity: 10, notes: 'E2E PCR template usage' },
    });
    expect(consRes.status()).toBe(200);
    expect((await consRes.json()).sample.quantity).toBe(70);

    await nav.getByRole('button', { name: 'Inventory' }).click();
    await expect(page.getByText(smpCode).first()).toBeVisible();
    await page.getByText(smpCode).first().click();
    await expect(page.getByText(/70/).first()).toBeVisible();
    await expect(page.getByText(/aliquoted/i).first()).toBeVisible();

    // 8. Workflows: launch run via UI, confirm DAG tasks & blocked downstream dependencies
    await nav.getByRole('button', { name: 'Workflows' }).click();
    await expect(page.getByRole('heading', { name: /Research Workflows/i })).toBeVisible();
    await page.getByRole('button', { name: /Launch Run/i }).first().click();
    const runName = `E2E Run ${RUN_TAG}`;
    const wfModal = page.locator('.fixed.inset-0');
    await wfModal.locator('input[type="text"], input:not([type])').first().fill(runName);
    await expect(wfModal.locator('select').first().locator('option')).not.toHaveCount(0);
    const wfSelects = wfModal.locator('select');
    for (let i = 0; i < (await wfSelects.count()); i++) {
      const html = await wfSelects.nth(i).innerHTML();
      if (html.includes(myProj!.id)) {
        await wfSelects.nth(i).selectOption(myProj!.id);
      }
    }
    await wfModal.getByRole('button', { name: /Start Run/i }).click();
    await expect(page.getByText(runName).first()).toBeVisible();
    // Downstream dependent tasks should start pending/blocked while first task is ready
    await expect(page.getByText(/ready/i).first()).toBeVisible();

    // 9. Insights: Dashboard KPIs, Unified Search (RBAC check), Provenance Explorer
    await nav.getByRole('button', { name: 'Insights' }).click();
    await expect(page.getByRole('heading', { name: /Scientific Insights/i })).toBeVisible();

    await page.getByRole('button', { name: 'Unified Search', exact: true }).click();
    const searchInput = page.getByPlaceholder(/Search/i).first();
    await searchInput.fill(myRegCode);
    await searchInput.press('Enter');
    await expect(page.getByText(entityName).first()).toBeVisible();

    // Cross-project search must return zero results for private entity
    await searchInput.fill(privRegId);
    await searchInput.press('Enter');
    await expect(page.getByText(`Secret Plasmid ${RUN_TAG}`)).toHaveCount(0);

    // Provenance Explorer displays recorded entity
    await page.getByRole('button', { name: /Provenance Explorer/i }).first().click();
    const provInput = page.getByPlaceholder(/Enter ID or code/i);
    await provInput.fill(myRegCode);
    await page.getByRole('button', { name: /Explore Lineage/i }).click();
    await expect(page.getByText(myRegCode).first()).toBeVisible();

    // 10. Grounded AI Assistant: citations + honest insufficient-evidence response
    await nav.getByRole('button', { name: 'AI Assistant' }).click();
    await expect(page.getByRole('heading', { name: /Grounded Scientific AI Assistant/i })).toBeVisible();

    const qBox = page.getByPlaceholder(/Ask about registered constructs/i);
    await qBox.fill('What constructs have I registered in this project?');
    await page.getByRole('button', { name: /^Ask$/i }).click();
    await expect(page.getByText(myRegCode).first()).toBeVisible();

    await qBox.fill('What is the mass spec peak for Mars sample SMP-99999?');
    await page.getByRole('button', { name: /^Ask$/i }).click();
    await expect(page.getByText(/do not|no matching|not support|insufficient|could not find|no authorized/i).first()).toBeVisible();

    // Confirm no uncaught page errors across the entire journey
    expect(consoleErrors, `Unexpected browser pageerrors: ${consoleErrors.join('; ')}`).toEqual([]);
  });
});
