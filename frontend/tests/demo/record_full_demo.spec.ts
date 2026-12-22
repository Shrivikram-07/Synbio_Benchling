import fs from 'node:fs';
import path from 'node:path';
import { expect, Page, test } from '@playwright/test';

const OUT_DIR = path.resolve('..', 'demo', 'recordings');
const DEMO_EMAIL = process.env.SYNDATAX_DEMO_EMAIL || 'demo@syndatax.lab';
const DEMO_PASSWORD = process.env.SYNDATAX_DEMO_PASSWORD || 'SynDataxDemo!2026';

interface ChapterMark {
  index: number;
  title: string;
  start_sec: number;
  end_sec?: number;
  status: 'ok' | 'partial' | 'skipped';
  note?: string;
}

async function setChapterHud(page: Page, label: string, subtitle?: string) {
  await page.evaluate(
    ({ lbl, sub }) => {
      let hud = document.getElementById('syndatax-demo-hud');
      if (!hud) {
        hud = document.createElement('div');
        hud.id = 'syndatax-demo-hud';
        hud.style.cssText =
          'position:fixed;bottom:18px;right:22px;z-index:99999;pointer-events:none;' +
          'background:rgba(15,23,42,0.88);color:#fff;padding:10px 18px;border-radius:10px;' +
          'font-family:system-ui,-apple-system,sans-serif;box-shadow:0 8px 28px rgba(0,0,0,0.28);' +
          'border:1px solid rgba(148,163,184,0.35);max-width:460px;backdrop-filter:blur(6px);' +
          'transition:opacity 0.25s ease;';
        document.body.appendChild(hud);
      }
      hud.innerHTML =
        `<div style="font-size:13px;font-weight:700;letter-spacing:0.01em;color:#f8fafc;">${lbl}</div>` +
        (sub ? `<div style="font-size:11px;color:#cbd5e1;margin-top:2px;">${sub}</div>` : '');
      hud.style.opacity = '1';
    },
    { lbl: label, sub: subtitle || '' },
  );
}

async function showTitleCard(page: Page, heading: string, sub: string, footer: string, ms: number) {
  await page.evaluate(
    ({ h, s, f }) => {
      let card = document.getElementById('syndatax-title-card');
      if (!card) {
        card = document.createElement('div');
        card.id = 'syndatax-title-card';
        card.style.cssText =
          'position:fixed;inset:0;z-index:100000;display:flex;flex-direction:column;' +
          'align-items:center;justify-content:center;text-align:center;color:#f8fafc;' +
          'background:linear-gradient(135deg,#0f172a 0%,#1e3a8a 55%,#0f172a 100%);' +
          'font-family:system-ui,-apple-system,sans-serif;padding:48px;';
        document.body.appendChild(card);
      }
      card.innerHTML =
        `<div style="font-size:14px;font-weight:700;letter-spacing:0.22em;text-transform:uppercase;color:#93c5fd;margin-bottom:18px;">SynDatax v2.5.0 · Internal Beta</div>` +
        `<h1 style="font-size:52px;font-weight:800;letter-spacing:-0.02em;max-width:1100px;line-height:1.12;margin:0;">${h}</h1>` +
        `<p style="font-size:21px;color:#cbd5e1;max-width:860px;line-height:1.5;margin-top:22px;">${s}</p>` +
        `<div style="margin-top:38px;font-size:14px;color:#94a3b8;border-top:1px solid rgba(148,163,184,0.28);padding-top:18px;">${f}</div>`;
    },
    { h: heading, s: sub, f: footer },
  );
  await page.waitForTimeout(ms);
  await page.evaluate(() => document.getElementById('syndatax-title-card')?.remove());
}

test('record full SynDatax 1920x1080 platform walkthrough', async ({ page }) => {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const t0 = Date.now();
  const chapters: ChapterMark[] = [];
  const consoleErrors: string[] = [];
  page.on('pageerror', (err) => consoleErrors.push(err.message));

  const startChapter = (index: number, title: string) => {
    const start_sec = Number(((Date.now() - t0) / 1000).toFixed(2));
    chapters.push({ index, title, start_sec, status: 'ok' });
    console.log(`[DEMO-CH ${index}] START @ ${start_sec}s — ${title}`);
  };
  const endChapter = (status: 'ok' | 'partial' | 'skipped' = 'ok', note?: string) => {
    const ch = chapters[chapters.length - 1];
    if (ch) {
      ch.end_sec = Number(((Date.now() - t0) / 1000).toFixed(2));
      ch.status = status;
      if (note) ch.note = note;
    }
  };

  // --- CH 1: Opening Title Card ---
  await page.goto('/');
  await page.waitForLoadState('networkidle');
  startChapter(1, 'Opening & Platform Introduction');
  await showTitleCard(
    page,
    'SynDatax — Integrated Molecular Biology Research Platform',
    'Unified DNA Studio, Biological Registry, ELN, Sample Inventory, Research Workflow Engine, Provenance Explorer & Grounded AI Assistant.',
    'Full Live Application Walkthrough · PostgreSQL 18.0 · React 19 + FastAPI · Synthetic Demo Workspace',
    4500,
  );
  endChapter('ok');

  // --- CH 2: Authentication & Workspace Shell ---
  startChapter(2, 'Authentication & Workspace Access');
  await setChapterHud(page, '01 · Authentication', 'Dedicated synthetic demo account · JWT + shared DB revocation');
  await expect(page.getByRole('heading', { name: /Sign in to SynDatax/i })).toBeVisible();
  await page.waitForTimeout(1600);
  await page.getByPlaceholder('researcher@lab.org').fill(DEMO_EMAIL);
  await page.getByPlaceholder('Enter password').fill(DEMO_PASSWORD);
  await page.waitForTimeout(800);
  await page.getByRole('button', { name: 'Sign In' }).click();
  const nav = page.getByRole('navigation', { name: 'SynDatax workspace navigation' });
  await expect(nav).toBeVisible();
  await page.waitForTimeout(2400);
  endChapter('ok');

  // --- CH 3: Dashboard & Projects ---
  startChapter(3, 'Dashboard & Project Management');
  await setChapterHud(page, '02 · Dashboard', 'Live project & entity KPIs from PostgreSQL');
  await page.waitForTimeout(2600);
  await nav.getByRole('button', { name: 'Projects' }).click();
  await expect(page.getByRole('heading', { name: /Organizations & Projects/i })).toBeVisible();
  await setChapterHud(page, '02 · Organizations & Projects', 'Role-scoped workspaces (owner / admin / editor / researcher / viewer)');
  await page.waitForTimeout(2600);
  endChapter('ok');

  // --- CH 4: Biological Registry & Lineage ---
  startChapter(4, 'Biological Registry & Lineage Graph');
  await nav.getByRole('button', { name: 'Registry' }).click();
  await expect(page.getByRole('heading', { name: 'Biological Registry' })).toBeVisible();
  await setChapterHud(page, '03 · Biological Registry', 'Stable IDs (PLS-/PRM-), metadata schemas & zero sequence duplication');
  await page.waitForTimeout(2200);
  const gfpRow = page.getByText('pDEMO-GFP-Express Construct').first();
  if (await gfpRow.isVisible()) {
    await gfpRow.click();
    await page.waitForTimeout(2800);
    // Scroll detail panel to show lineage graph, samples & notebook links
    await page.evaluate(() => {
      document.querySelectorAll('div').forEach((d) => {
        if (d.scrollHeight > d.clientHeight + 100 && d.textContent?.includes('Biological Lineage')) {
          d.scrollTop = 260;
        }
      });
    });
    await setChapterHud(page, '03 · Biological Lineage', 'Cycle-guarded BFS lineage: derived_from & used_primer edges');
    await page.waitForTimeout(2800);
  }
  endChapter('ok');

  // --- CH 5: DNA Studio (Maps, Editor, Find/Replace, Revisions) ---
  startChapter(5, 'DNA Studio — Maps, Sequence Editor & Revisions');
  const openStudioBtn = page.getByRole('button', { name: /Open in DNA Studio/i }).first();
  if (await openStudioBtn.isVisible()) {
    await openStudioBtn.click();
  } else {
    await nav.getByRole('button', { name: 'DNA Studio' }).click();
  }
  await page.waitForTimeout(2400);
  await setChapterHud(page, '04 · DNA Studio — Circular Map', 'D3.js interactive circular plasmid map & annotations');
  await page.waitForTimeout(2600);

  for (const [label, hudSub] of [
    ['Linear Map', 'Linear topology & feature track view'],
    ['Sequence Editor', 'Coordinate-aware nucleotide editor'],
    ['Split View', 'Synchronized map + sequence split workspace'],
  ] as const) {
    const btn = page.getByRole('button', { name: label, exact: true }).first();
    if (await btn.isVisible()) {
      await btn.click();
      await setChapterHud(page, `04 · DNA Studio — ${label}`, hudSub);
      await page.waitForTimeout(2200);
    }
  }

  // Open Find / Replace briefly
  const findBtn = page.getByRole('button', { name: /Find \/ Replace/i }).first();
  if (await findBtn.isVisible()) {
    await findBtn.click();
    await page.waitForTimeout(1800);
    await page.keyboard.press('Escape');
    const closeFind = page.getByRole('button', { name: /Close|Cancel/i }).first();
    if (await closeFind.isVisible()) await closeFind.click().catch(() => {});
  }

  // Open Revisions modal
  const revBtn = page.getByRole('button', { name: /^Revisions$/i }).first();
  if (await revBtn.isVisible()) {
    await revBtn.click();
    await setChapterHud(page, '04 · Sequence Revisions & Usage', 'Version history, diff comparison & cross-module usage');
    await page.waitForTimeout(2400);
    await page.keyboard.press('Escape');
    const closeRev = page.locator('button[aria-label*="Close" i]').first();
    if (await closeRev.isVisible()) await closeRev.click().catch(() => {});
  }
  endChapter('ok');

  // --- CH 6: DNA Studio — Scientific Analysis Suite ---
  startChapter(6, 'DNA Studio — Scientific Analysis Engines');
  const analysisTabs = [
    ['Statistics', 'GC%, melting temp, molecular weight & nucleotide counts'],
    ['6-Frame Translation', 'Forward & reverse-complement reading frame translations'],
    ['Enzymes & Digestion', 'Biopython REBASE restriction analysis & virtual agarose gel'],
    ['Primers & PCR', 'primer3-py thermodynamic primer design & PCR simulation'],
    ['Cloning & Assembly', 'pydna Gibson, Golden Gate, restriction & ligation cloning'],
  ] as const;
  for (const [tabName, desc] of analysisTabs) {
    const tabBtn = page.getByRole('button', { name: new RegExp(tabName, 'i') }).first();
    if (await tabBtn.isVisible()) {
      await tabBtn.click();
      await setChapterHud(page, `05 · ${tabName}`, desc);
      await page.waitForTimeout(2400);
      if (tabName === 'Enzymes & Digestion') {
        const fragTab = page.getByRole('button', { name: /Fragment/i }).first();
        if (await fragTab.isVisible()) {
          await fragTab.click();
          await page.waitForTimeout(1600);
        }
      }
    }
  }
  endChapter('ok');

  // --- CH 7: Protocols & Electronic Lab Notebook (ELN) ---
  startChapter(7, 'Protocols & Electronic Lab Notebook (ELN)');
  await nav.getByRole('button', { name: 'Notebook' }).click();
  await expect(page.getByRole('heading', { name: /Electronic Lab Notebook/i })).toBeVisible();
  await setChapterHud(page, '06 · Electronic Lab Notebook', 'Structured experiments, pinned sequence revisions & results');
  await page.waitForTimeout(2000);

  const protTab = page.getByRole('button', { name: /Protocols/i }).first();
  if (await protTab.isVisible()) {
    await protTab.click();
    await setChapterHud(page, '06 · Versioned Protocols', 'Immutable protocol history (v1 -> v2 annealing update)');
    await page.waitForTimeout(2500);
    const entriesTab = page.getByRole('button', { name: /Entries|Notebook Entries/i }).first();
    if (await entriesTab.isVisible()) await entriesTab.click();
    await page.waitForTimeout(1200);
  }

  const demoEntry = page.getByText(/DEMO PCR Validation/i).first();
  if (await demoEntry.isVisible()) {
    await demoEntry.click();
    await setChapterHud(page, '06 · Completed ELN Record', 'Linked construct, observations, revision history & results');
    await page.waitForTimeout(2600);
    const resTab = page.getByRole('button', { name: /Results/i }).first();
    if (await resTab.isVisible()) {
      await resTab.click();
      await page.waitForTimeout(2200);
    }
  }
  endChapter('ok');

  // --- CH 8: Sample & Inventory Management ---
  startChapter(8, 'Sample & Inventory Management');
  await nav.getByRole('button', { name: 'Inventory' }).click();
  await expect(page.getByRole('heading', { name: /Sample & Inventory/i })).toBeVisible();
  await setChapterHud(page, '07 · Sample & Inventory', 'Physical samples linked to Registry IDs & immutable TXN ledger');
  await page.waitForTimeout(2200);

  const locTab = page.getByRole('button', { name: /Locations/i }).first();
  if (await locTab.isVisible()) {
    await locTab.click();
    await setChapterHud(page, '07 · Storage Hierarchy', 'Lab -> Freezer -20°C -> Box A1');
    await page.waitForTimeout(2200);
  }

  const samplesTab = page.getByRole('button', { name: /^Samples/i }).first();
  if (await samplesTab.isVisible()) {
    await samplesTab.click();
    await page.waitForTimeout(1400);
  }
  const demoSample = page.getByText(/Miniprep Stock/i).first();
  if (await demoSample.isVisible()) {
    await demoSample.click();
    await setChapterHud(page, '07 · Sample Lineage & Ledger', '65 µL remaining (100 - 25 aliquot - 10 consumed)');
    await page.waitForTimeout(2800);
  }
  endChapter('ok');

  // --- CH 9: Research Workflow Engine ---
  startChapter(9, 'Research Workflow Engine & DAG');
  await nav.getByRole('button', { name: 'Workflows' }).click();
  await expect(page.getByRole('heading', { name: /Research Workflows/i })).toBeVisible();
  await setChapterHud(page, '08 · Research Workflows', 'Versioned templates & DAG dependency execution');
  await page.waitForTimeout(2000);

  const tplTab = page.getByRole('button', { name: /^templates$/i }).first();
  if (await tplTab.isVisible()) {
    await tplTab.click();
    await page.waitForTimeout(2000);
    await page.getByRole('button', { name: /^runs$/i }).first().click();
    await page.waitForTimeout(1200);
  }
  const demoRun = page.getByText(/DEMO Construct Validation Run/i).first();
  if (await demoRun.isVisible()) {
    await demoRun.click();
    await setChapterHud(page, '08 · DAG Execution Graph', 'Completed step #1, ready & blocked downstream tasks');
    await page.waitForTimeout(3200);
  }
  endChapter('ok');

  // --- CH 10: Insights & Analytics ---
  startChapter(10, 'Scientific Insights & Analytics');
  await nav.getByRole('button', { name: 'Insights' }).click();
  await expect(page.getByRole('heading', { name: /Scientific Insights/i })).toBeVisible();
  await setChapterHud(page, '09 · Insights Dashboard', 'Real-time database metrics across all modules');
  await page.waitForTimeout(2600);
  const analyticsTab = page.getByRole('button', { name: /Analytics/i }).first();
  if (await analyticsTab.isVisible()) {
    await analyticsTab.click();
    await setChapterHud(page, '09 · Research Analytics', 'Status breakdowns, workflows & sample utilization');
    await page.waitForTimeout(2600);
  }
  endChapter('ok');

  // --- CH 11: Unified Search & Provenance Explorer ---
  startChapter(11, 'Unified Search & Provenance Explorer');
  const searchTab = page.getByRole('button', { name: /Unified Search|Search/i }).first();
  if (await searchTab.isVisible()) {
    await searchTab.click();
    const sInput = page.getByPlaceholder(/Search/i).first();
    await sInput.fill('pDEMO-GFP');
    await sInput.press('Enter');
    await setChapterHud(page, '10 · Unified Scientific Search', 'Authorized cross-module search (Registry, ELN, Samples, Runs)');
    await page.waitForTimeout(2600);

    const provBtn = page.getByRole('button', { name: /Provenance/i }).nth(1);
    if (await provBtn.isVisible()) {
      await provBtn.click();
      await setChapterHud(page, '10 · Provenance Explorer', 'Recorded-only end-to-end graph across biological records');
      await page.waitForTimeout(3200);
    }
  }
  endChapter('ok');

  // --- CH 12: Grounded Scientific AI Assistant ---
  startChapter(12, 'Grounded AI Assistant & Citations');
  await nav.getByRole('button', { name: 'AI Assistant' }).click();
  await expect(page.getByRole('heading', { name: /Grounded Scientific AI Assistant/i })).toBeVisible();
  await setChapterHud(page, '11 · Grounded AI Assistant', 'Retrieval-only mode with verified clickable citations');
  await page.waitForTimeout(1600);

  const qBox = page.getByPlaceholder(/Ask about registered constructs/i);
  await qBox.fill('What constructs have I registered in this project?');
  await page.getByRole('button', { name: /^Ask$/i }).click();
  await page.waitForTimeout(3200);

  await setChapterHud(page, '11 · Honest Insufficient-Evidence Guard', 'Non-SynDatax unknown code XYZ-99999 returns 0 citations');
  await qBox.fill('What is the mass spec peak for Mars sample XYZ-99999?');
  await page.getByRole('button', { name: /^Ask$/i }).click();
  await page.waitForTimeout(3200);
  endChapter('ok');

  // --- CH 13: Sign Out & Closing Title Card ---
  startChapter(13, 'Sign Out & Closing');
  await setChapterHud(page, '12 · Secure Sign Out', 'Revokes JWT server-side in shared PostgreSQL table');
  await page.waitForTimeout(1200);
  await Promise.all([
    page.waitForResponse((r) => r.url().includes('/api/auth/logout') && r.request().method() === 'POST'),
    nav.getByRole('button', { name: 'Sign out' }).click(),
  ]);
  await expect(page.getByRole('heading', { name: /Sign in to SynDatax/i })).toBeVisible();
  await page.waitForTimeout(1400);

  await showTitleCard(
    page,
    'Thank You — SynDatax v2.5.0',
    'Unified DNA Studio · Biological Registry · ELN · Inventory · Workflow Engine · Insights · Grounded AI',
    'Status: INTERNAL BETA (Feature-Frozen) · Verified live on PostgreSQL 18.0 + React 19 + FastAPI',
    4500,
  );
  endChapter('ok');

  const meta = {
    recorded_at: new Date().toISOString(),
    resolution: '1920x1080',
    browser: 'Google Chrome (Playwright)',
    total_duration_sec: Number(((Date.now() - t0) / 1000).toFixed(2)),
    console_errors: consoleErrors,
    chapters,
  };
  fs.writeFileSync(path.join(OUT_DIR, 'chapter_timestamps.json'), JSON.stringify(meta, null, 2));
  console.log(`[DEMO-DONE] Total duration: ${meta.total_duration_sec}s | Page errors: ${consoleErrors.length}`);
  expect(consoleErrors, `Page errors during recording: ${consoleErrors.join('; ')}`).toEqual([]);
});
