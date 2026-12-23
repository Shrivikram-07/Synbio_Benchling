import fs from 'node:fs';
import path from 'node:path';
import { expect, test } from '@playwright/test';

const OUT_DIR = path.resolve('..', 'demo', 'ui_audit');
const DEMO_EMAIL = process.env.SYNDATAX_DEMO_EMAIL || 'demo@syndatax.lab';
const DEMO_PASSWORD = process.env.SYNDATAX_DEMO_PASSWORD || 'SynDataxDemo!2026';

const VIEWPORTS = [
  { width: 320, height: 640, name: '320px' },
  { width: 375, height: 812, name: '375px' },
  { width: 390, height: 844, name: '390px' },
  { width: 768, height: 1024, name: '768px' },
  { width: 1024, height: 768, name: '1024px' },
  { width: 1440, height: 900, name: '1440px' },
];

test('responsive overflow check & redesigned UI screenshots across viewports', async ({ page }) => {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));

  // 1. Auth screen screenshots & password visibility toggle check
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByRole('heading', { name: /Sign in to SynDatax/i })).toBeVisible();
  await page.getByRole('button', { name: 'Show password' }).click();
  await expect(page.locator('#auth-password')).toHaveAttribute('type', 'text');
  await page.getByRole('button', { name: 'Hide password' }).click();
  await expect(page.locator('#auth-password')).toHaveAttribute('type', 'password');
  await page.screenshot({ path: path.join(OUT_DIR, 'login_1440.png') });

  // 2. Sign in with demo account
  await page.getByPlaceholder('researcher@lab.org').fill(DEMO_EMAIL);
  await page.getByPlaceholder('Enter password').fill(DEMO_PASSWORD);
  await page.getByRole('button', { name: 'Sign In' }).click();
  const nav = page.getByRole('navigation', { name: 'SynDatax workspace navigation' });
  await expect(nav).toBeVisible();
  await page.waitForTimeout(1000);
  await page.screenshot({ path: path.join(OUT_DIR, 'dashboard_1440.png') });

  // 3. Desktop screenshots of key redesigned modules
  await nav.getByRole('button', { name: 'Registry' }).click();
  await expect(page.getByRole('heading', { name: 'Biological Registry' })).toBeVisible();
  await page.waitForTimeout(600);
  const gfp = page.getByText('pDEMO-GFP-Express Construct').first();
  if (await gfp.isVisible()) await gfp.click();
  await page.waitForTimeout(700);
  await page.screenshot({ path: path.join(OUT_DIR, 'registry_1440.png') });

  await nav.getByRole('button', { name: 'DNA Studio' }).click();
  await page.waitForTimeout(900);
  await page.screenshot({ path: path.join(OUT_DIR, 'studio_1440.png') });

  // 4. Verify zero horizontal page overflow across all 6 required viewports
  await nav.getByRole('button', { name: 'Dashboard' }).click();
  await page.waitForTimeout(400);
  for (const vp of VIEWPORTS) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await page.waitForTimeout(250);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    console.log(`[RESPONSIVE] Dashboard @ ${vp.name}: overflow=${overflow}px`);
    expect(overflow, `Dashboard horizontal overflow at ${vp.name}`).toBeLessThanOrEqual(2);
    if (vp.width === 390) {
      await page.screenshot({ path: path.join(OUT_DIR, 'dashboard_390_mobile.png') });
      await page.getByRole('button', { name: 'Open navigation menu' }).click();
      await page.waitForTimeout(250);
      await page.screenshot({ path: path.join(OUT_DIR, 'mobile_drawer_390.png') });
      await page.getByRole('button', { name: 'Close navigation menu' }).click();
      await page.waitForTimeout(200);
    }
  }

  expect(errors, `Page errors: ${errors.join('; ')}`).toEqual([]);
});
