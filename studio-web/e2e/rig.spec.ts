import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test('A 2D rig walks with planted feet, is edited, saved and rendered with HyperFrames', async ({ page }, info) => {
  test.setTimeout(300_000);
  const slug = 'rig-proof-' + Date.now();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto('/');
  const engines = await (await page.request.get('/api/auto-editor/engines')).json();
  test.skip(!engines.hyperframes.ready, 'HyperFrames is not installed on this machine');
  await page.getByRole('button', { name: 'New project', exact: true }).click();
  await page.getByLabel('Project name').fill('Rig verification');
  await page.getByLabel('Project folder').fill(slug);
  await page.getByRole('button', { name: 'Create project', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Creative Workspace', level: 1 })).toBeVisible();
  await page.getByRole('navigation', { name: 'Studio navigation' }).getByRole('button', { name: 'Finishing Studio', exact: true }).click();
  await page.getByRole('button', { name: '2D rig', exact: true }).click();
  const panel = page.getByRole('region', { name: '2D rig' });
  await panel.getByRole('button', { name: 'Start from the walking figure' }).click();
  const measured = panel.getByLabel('Rig measurements');
  await expect(measured).toContainText('91 frames');
  await expect(measured).toContainText(/slip at most 0\.0\d px over 6 contacts/);
  const before = await measured.textContent();

  // a longer stride: the evaluated travel changes and the feet stay planted
  await panel.getByRole('combobox', { name: /^Part/ }).selectOption('thigh-l');
  await panel.getByLabel('Angle', { exact: true }).first().fill('30');
  await panel.getByRole('combobox', { name: /^Part/ }).selectOption('thigh-r');
  await panel.getByLabel('Angle', { exact: true }).first().fill('-30');
  await expect(measured).not.toHaveText(before ?? '');
  await expect(measured).toContainText(/slip at most 0\.0\d px/);
  await panel.getByRole('slider', { name: 'Preview time' }).fill('45');
  await expect(panel.getByText('1.50 s', { exact: true })).toBeVisible();
  await expect(panel.getByRole('button', { name: 'Add a key at 1.50 s' })).toBeVisible();

  await panel.getByRole('button', { name: 'Save rig' }).click();
  await expect(panel.getByRole('button', { name: 'Render saved rig' })).toBeEnabled();
  await panel.getByRole('button', { name: 'Render saved rig' }).click();
  const jobs = page.getByRole('heading', { name: 'Recent jobs' }).locator('..');
  const row = jobs.locator('.production-stage').filter({ hasText: /^rig-v101-walker-/ });
  await expect(row.getByText('Done', { exact: true })).toBeVisible({ timeout: 240_000 });
  await row.getByRole('button', { name: 'Open result' }).click();
  await expect(row.getByLabel(/Rig measurements for rig-v101-walker-/)).toContainText(/rendered in [\d.]+ s with HyperFrames/);

  const axe = await new AxeBuilder({ page }).include('.production-layout').withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze();
  expect(axe.violations.map(v => v.id)).toEqual([]);
  await page.setViewportSize({ width: 1440, height: 2400 });
  await page.locator('.production-layout').screenshot({ path: info.outputPath('rig.png') });
});
