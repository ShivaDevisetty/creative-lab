import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test('Remove AI writing patterns shows a before and after fact check', async ({ page }, info) => {
  test.skip(process.env.STUDIO_OLLAMA_LIVE_TEST !== '1', 'Requires the reviewed local writing model');
  test.setTimeout(240_000);
  const slug = 'humanizer-proof-' + Date.now();
  await page.setViewportSize({ width: 1440, height: 1400 });
  await page.goto('/');
  await page.getByRole('button', { name: 'New project', exact: true }).click();
  await page.getByLabel('Project name').fill('Humanizer verification');
  await page.getByLabel('Project folder').fill(slug);
  await page.getByRole('button', { name: 'Create project', exact: true }).click();
  await page.getByRole('navigation', { name: 'Studio navigation' }).getByRole('button', { name: 'Writing Studio', exact: true }).click();
  await page.getByRole('combobox', { name: 'Writing task' }).selectOption('humanize');

  await page.getByRole('textbox', { name: 'Writing input' }).fill('No patterns here. Run npm install vite@5.2.0 before 9 am.');
  await page.getByRole('button', { name: 'Generate local draft' }).click();
  await expect(page.getByText('No AI writing patterns found, so the text was not sent to the model.')).toBeVisible();

  await page.getByRole('textbox', { name: 'Writing input' }).fill('In this post, we delve into captions. Research shows that 80 percent of viewers ' +
    'watch without sound, so captions play a vital role in retention. Install the plugin with npm install caption-kit@1.4.0 — and — test it. I hope this helps!');
  await page.getByRole('button', { name: 'Generate local draft' }).click();
  const check = page.getByRole('region', { name: 'Before and after check' });
  await expect(check).toBeVisible({ timeout: 180_000 });
  await expect(check.getByRole('columnheader', { name: 'Your text' })).toBeVisible();
  await expect(check.getByText(/protected facts kept|Not safe to use as is/)).toBeVisible();
  const axe = await new AxeBuilder({ page }).include('[aria-label="Before and after check"]').withTags(['wcag2a', 'wcag2aa']).analyze();
  expect(axe.violations.map(v => v.id)).toEqual([]);
  await check.screenshot({ path: info.outputPath('humanizer-check.png') });
});
