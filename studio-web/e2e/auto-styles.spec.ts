import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { createReadStream, mkdirSync } from 'node:fs';

// Synthetic references only: bright test cards with a hard cut every second and tone bursts split by 0.3 s pauses.
test('personal editing style is measured, versioned, rolled back and reused in a second project', async ({ page }, info) => {
  test.setTimeout(240_000);
  const stamp = Date.now();
  const headers = { 'X-Studio-Request': '1' };
  const ffmpeg = (args: string[]) => execFileSync('ffmpeg', ['-v', 'error', '-nostdin', ...args]);
  mkdirSync(info.outputDir, { recursive: true });
  const bursts = [0, 1.3, 2.6, 3.9, 5.2].map(start => `between(t,${start},${(start + 1).toFixed(1)})`).join('+');
  for (const [name, brightness] of [['reference-a.mp4', .2], ['reference-b.mp4', .25]] as const) {
    ffmpeg(['-f', 'lavfi', '-i', `testsrc2=size=640x360:rate=30:duration=6.2,eq=brightness=${brightness}:saturation=1.6,` +
      "drawbox=x=0:y=0:w=iw:h=ih/2:color=black:t=fill:enable='mod(floor(t),2)'", '-f', 'lavfi', '-i',
      'sine=frequency=300:sample_rate=48000:duration=6.2', '-filter:a', `volume='if(${bursts},1,0)':eval=frame`,
      '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', info.outputPath(name)]);
  }
  ffmpeg(['-f', 'lavfi', '-i', 'testsrc2=size=640x360:rate=30:duration=3,eq=brightness=-.2:saturation=.5', '-f', 'lavfi',
    '-i', 'sine=duration=3', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', info.outputPath('footage.mp4')]);
  const styleName = 'Bright jump cuts ' + stamp.toString(36).slice(-4);
  const styleSlug = styleName.toLowerCase().replace(/[^a-z0-9]+/g, '-');

  async function project(slug: string, title: string, files: string[]) {
    await page.getByRole('navigation', { name: 'Studio navigation' }).getByRole('button', { name: 'Overview', exact: true }).click();
    await page.getByRole('button', { name: 'New project', exact: true }).click();
    await page.getByLabel('Project name').fill(title);
    await page.getByLabel('Project folder').fill(slug);
    await page.getByRole('button', { name: 'Create project', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Creative Workspace', level: 1 })).toBeVisible();
    for (const file of files) {
      const upload = await page.request.post(`/api/projects/${slug}/assets`, { headers, multipart: { file: createReadStream(info.outputPath(file)) } });
      expect(upload.status(), await upload.text()).toBe(201);
    }
    await page.getByRole('navigation', { name: 'Studio navigation' }).getByRole('button', { name: 'Auto Video Editor', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Auto Video Editor', level: 1 })).toBeVisible();
    await page.getByLabel('Raw footage').selectOption('footage.mp4');
  }
  async function applyStyle(target: Page, revision: number) {
    await target.getByRole('combobox', { name: 'Editing style' }).selectOption({ label: `${styleName} (revision ${revision})` });
    await expect(target.getByText(/Colour grade measured for this footage: brightness \+/)).toBeVisible();
  }

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto('/');
  await project('style-source-' + stamp, 'Style source', ['reference-a.mp4', 'reference-b.mp4', 'footage.mp4']);
  const styles = page.getByRole('region', { name: '5. Personal editing styles' });
  await styles.getByLabel('reference-a.mp4').check();
  await styles.getByLabel('reference-b.mp4').check();
  await expect(styles.getByRole('button', { name: 'Measure references' })).toBeDisabled();
  await styles.getByLabel('Your right to use them').selectOption('own');
  await styles.getByRole('button', { name: 'Measure references' }).click();
  await expect(styles.getByRole('heading', { name: 'Measured references' })).toBeVisible({ timeout: 90_000 });
  await expect(styles.getByText(/reference-a\.mp4: \d+\.\d cuts\/min.*median pause 0\.(2|3)\d?s/)).toBeVisible();
  await styles.getByLabel('Style name').fill(styleName);
  await styles.getByRole('button', { name: 'Create style from measurements' }).click();
  await expect(styles.getByText('Revision 1: Measured from 2 reference(s) in style-source-' + stamp)).toBeVisible();
  const guide = styles.locator('pre.auto-guide');
  await expect(guide).toContainText('## Measured references');
  await expect(guide).toContainText('reference-a.mp4 (own)');

  await applyStyle(page, 1);
  const profile = await (await page.request.get('/api/auto-styles/' + styleSlug)).json();
  const edited = await page.request.put('/api/auto-styles/' + styleSlug, { headers, data: { revision: 1, params: { ...profile.params, keep_pause: .5 } } });
  expect(edited.status(), await edited.text()).toBe(200);
  await styles.getByLabel('Saved style').selectOption('');
  await styles.getByLabel('Saved style').selectOption(styleSlug);
  await expect(styles.getByText('Revision 2: Edited parameters')).toBeVisible();
  await styles.getByRole('button', { name: 'Roll back' }).click();
  await expect(styles.getByText('Revision 3: Rolled back to revision 1')).toBeVisible();
  const rolled = await (await page.request.get('/api/auto-styles/' + styleSlug)).json();
  expect(rolled.params.keep_pause).toBe(profile.params.keep_pause);
  const report = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(report.violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).join(', '))).toEqual([]);
  await styles.scrollIntoViewIfNeeded();
  await page.screenshot({ path: info.outputPath('auto-styles.png'), animations: 'disabled' });

  const second = 'style-reuse-' + stamp;
  await project(second, 'Style reuse', ['footage.mp4']);
  await applyStyle(page, 3);
  const stored = await (await page.request.get(`/api/projects/${second}/auto-editor`)).json();
  expect(stored.edit.style).toEqual({ slug: styleSlug, revision: 3 });
  expect(stored.edit.settings.keep_pause).toBe(profile.params.keep_pause);
  expect(stored.edit.grade.brightness).toBeGreaterThan(0);
  expect(stored.edit.grade.saturation).toBeGreaterThan(1);
});
