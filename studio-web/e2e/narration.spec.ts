import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { openTool } from './helpers';
import { mkdirSync } from 'node:fs';

test('Narration renders a Kokoro script, previews takes and reports alignment', async ({ page }, info) => {
  test.setTimeout(600_000);
  const slug = 'narration-proof-' + Date.now();
  mkdirSync(info.outputDir, { recursive: true });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto('/#overview');
  await page.getByRole('button', { name: 'New project', exact: true }).click();
  await page.getByLabel('Project name').fill('Narration verification');
  await page.getByLabel('Project folder').fill(slug);
  await page.getByRole('button', { name: 'Create project', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Creative Workspace', level: 1 })).toBeVisible();
  await openTool(page, 'Audio Studio');
  const panel = page.getByRole('region', { name: 'Narration', exact: true });
  await expect(panel.getByRole('heading', { name: 'Narration with Kokoro' })).toBeVisible();
  const status = await (await page.request.get('/api/narration/status')).json();
  test.skip(!status.ready, 'Kokoro is not installed and approved on this machine');

  await panel.getByLabel('Narration script').fill('Creative Lab narrates scripts on your own computer. ' +
    'Doctor [Nakamura](/nˌɑkəmˈʊɹə/) checked every word.\nNothing is uploaded.');
  await panel.getByRole('button', { name: 'Split into sentences' }).click();
  await expect(panel.getByLabel('Sentence 3')).toHaveValue('Nothing is uploaded.');
  await panel.getByLabel('Voice').selectOption('bf_emma');
  await expect(panel.getByLabel('Language')).toHaveValue('English (UK)');
  await panel.getByRole('button', { name: 'Generate sentence previews' }).click();
  await expect(panel.getByLabel('Preview sentence 3')).toBeVisible({ timeout: 300_000 });

  await panel.getByLabel('Narration file').fill('narration-proof.wav');
  await panel.getByRole('button', { name: 'Render and align narration' }).click();
  const report = panel.getByRole('region', { name: 'Narration report' });
  await expect(report.getByText(/Word error rate \d/)).toBeVisible({ timeout: 300_000 });
  await expect(report.getByRole('cell', { name: /Nakamura/ }).first()).toBeVisible();
  await expect(report.getByText('narration-proof.wav', { exact: true })).toBeVisible();
  await panel.getByRole('button', { name: 'Regenerate' }).nth(2).click();
  await expect(panel.getByLabel('Preview sentence 3')).toHaveCount(0);
  await expect(panel.getByLabel('Preview sentence 1')).toBeVisible();
  const axe = await new AxeBuilder({ page }).include('[aria-label="Narration"]').withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze();
  expect(axe.violations.map(v => v.id)).toEqual([]);
  await page.setViewportSize({ width: 1440, height: 2400 });  // whole panel in view, so the sticky header does not overlap it
  await panel.screenshot({ path: info.outputPath('narration.png') });
});
