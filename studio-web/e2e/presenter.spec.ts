import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { createReadStream, existsSync, mkdirSync } from 'node:fs';
import { resolve } from 'node:path';

// Public-domain U.S. Navy interview from Wikimedia Commons, kept locally (not in Git); see docs/v10.1/presenter.md.
const fixture = resolve(process.cwd(), '../.local-runtime/fixtures/real/navy-commander.webm');

test('Presenter segmentation puts text behind the presenter and renders measured crops', async ({ page }, info) => {
  test.setTimeout(600_000);
  test.skip(!existsSync(fixture), 'The licensed presenter fixture is not on this machine');
  const slug = 'presenter-proof-' + Date.now();
  mkdirSync(info.outputDir, { recursive: true });
  const clip = info.outputPath('harbor-interview.mp4');
  execFileSync('ffmpeg', ['-v', 'error', '-nostdin', '-y', '-ss', '13', '-t', '6', '-i', fixture, '-vf', 'scale=960:540',
    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', clip]);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto('/');
  await page.getByRole('button', { name: 'New project', exact: true }).click();
  await page.getByLabel('Project name').fill('Presenter verification');
  await page.getByLabel('Project folder').fill(slug);
  await page.getByRole('button', { name: 'Create project', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Creative Workspace', level: 1 })).toBeVisible();
  const upload = await page.request.post('/api/projects/' + slug + '/assets', { headers: { 'X-Studio-Request': '1' },
    multipart: { file: createReadStream(clip) } });
  expect(upload.status(), await upload.text()).toBe(201);
  await page.getByRole('navigation', { name: 'Studio navigation' }).getByRole('button', { name: 'Finishing Studio', exact: true }).click();
  await page.getByRole('button', { name: 'Presenter', exact: true }).click();
  const panel = page.getByRole('region', { name: 'Presenter segmentation' });
  await expect(panel.getByRole('heading', { name: 'Presenter segmentation' })).toBeVisible();
  const status = await (await page.request.get('/api/presenter/status')).json();
  test.skip(!status.ready, 'The segmentation model is not installed and approved on this machine');

  await panel.getByRole('combobox', { name: /^Presenter footage/ }).selectOption('harbor-interview.mp4');
  const behind = panel.getByRole('button', { name: 'Render text behind presenter' });
  await expect(behind).toBeDisabled();  // rights are confirmed first
  await panel.getByLabel('I have the rights to edit this presenter footage').check();
  await panel.getByRole('button', { name: 'Add correction' }).click();
  await panel.getByLabel('Width', { exact: true }).fill('.1');
  await panel.getByLabel('Behind text', { exact: true }).fill('HARBOR');
  await panel.getByLabel('Text starts at second', { exact: true }).fill('.2');
  await behind.click();
  const jobs = page.getByRole('heading', { name: 'Recent jobs' }).locator('..');
  const row = jobs.locator('.production-stage').filter({ hasText: /^behind-v101-/ });
  await expect(row.getByText('Done', { exact: true })).toBeVisible({ timeout: 300_000 });
  await row.getByRole('button', { name: 'Open result' }).click();
  const report = row.getByRole('region', { name: /Presenter measurements for behind-v101-/ });
  await expect(report.getByRole('cell', { name: /^\d+ of \d+$/ })).toBeVisible();
  await expect(report.getByRole('cell', { name: '1', exact: true })).toBeVisible();  // the correction was applied

  await panel.getByRole('combobox', { name: /^Crop canvas/ }).selectOption('1:1');
  await panel.getByLabel('Starts at second', { exact: true }).nth(1).fill('2');
  await panel.getByRole('button', { name: 'Render crop sequence' }).click();
  const crops = jobs.locator('.production-stage').filter({ hasText: /^crops-v101-/ });
  await expect(crops.getByText('Done', { exact: true })).toBeVisible({ timeout: 300_000 });
  await crops.getByRole('button', { name: 'Open result' }).click();
  const bounds = crops.getByRole('table', { name: /Crop bounds/ });
  await expect(bounds.getByRole('rowheader', { name: 'Close-up' })).toBeVisible();
  await expect(bounds.getByRole('rowheader', { name: 'Full body' })).toBeVisible();

  const axe = await new AxeBuilder({ page }).include('.production-layout').withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze();
  expect(axe.violations.map(v => v.id)).toEqual([]);
  await page.setViewportSize({ width: 1440, height: 3000 });
  await page.locator('.production-layout').screenshot({ path: info.outputPath('presenter.png') });
});
