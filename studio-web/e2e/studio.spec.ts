import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';

test('create a project, import media, render, validate and download', async ({ page }, info) => {
  const slug = 'v8-smoke-' + Date.now();
  const title = 'V8.1 Verification ' + Date.now();
  const video = info.outputPath('clip.mp4');
  const audio = info.outputPath('tone.wav');
  const image = info.outputPath('still.png');
  execFileSync('ffmpeg', ['-loglevel', 'error', '-f', 'lavfi', '-i', 'color=c=purple:s=160x240:r=24', '-t', '1',
    '-c:v', 'libx264', '-threads', '2', video]);
  execFileSync('ffmpeg', ['-loglevel', 'error', '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000', '-t', '1', audio]);
  execFileSync('ffmpeg', ['-loglevel', 'error', '-i', video, '-frames:v', '1', '-threads', '1', image]);
  await page.goto('/');
  const nav = page.getByRole('navigation', { name: 'Studio navigation' });
  const go = async (name: string) => {
    if (name === 'Engine Manager') {
      await page.goto('/#engine-manager');
      await expect(page.getByRole('heading', { name: 'Installed dependencies', exact: true })).toBeVisible();
      return;
    }
    await nav.getByRole('button', { name: name === 'Logo Studio' ? 'Logo and Graphic Design' : name, exact: true }).click();
    await expect(page.getByRole('heading', { name, exact: true, level: 1 })).toBeVisible();
  };
  await expect(page.getByRole('heading', { name: 'Overview', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'New project', exact: true }).click();
  await page.getByLabel('Project name').fill(title);
  await page.getByLabel('Project folder').fill(slug);
  await page.getByRole('button', { name: 'Create project', exact: true }).click();
  await page.getByLabel('Creative brief').fill('Synthetic production verification');
  await page.getByRole('button', { name: 'Save brief' }).click();
  await expect(page.getByText('Creative brief saved')).toBeVisible();

  await go('Asset Library');
  await page.locator('input[type=file]').setInputFiles([video, audio, image]);
  await expect(page.getByText('3 assets imported')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Preview clip.mp4' })).toBeVisible();

  await go('Video Editor');
  await page.getByLabel('Open timeline manifest (JSON)').setInputFiles({
    name: 'timeline.json', mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify({ width: 160, height: 240, fps: 24 })),
  });
  await expect(page.getByText('Timeline opened as a draft')).toBeVisible();
  await page.getByRole('button', { name: 'Add clip' }).click();
  await page.getByRole('spinbutton', { name: 'Trim start (s)', exact: true }).fill('0.1');
  await page.getByRole('spinbutton', { name: 'Duration (s)', exact: true }).fill('0.8');
  await page.getByLabel('Width', { exact: true }).fill('160');
  await page.getByLabel('Height', { exact: true }).fill('240');
  await page.getByLabel('Frames per second').fill('24');
  await page.getByRole('button', { name: 'Add track' }).click();
  await page.getByLabel('Track 1').selectOption('tone.wav');
  await page.getByLabel('Gain', { exact: true }).fill('0.25');
  await page.getByRole('button', { name: 'Add caption' }).click();
  await page.getByLabel('Caption 1').fill('Synthetic caption');
  await page.getByLabel('End (s)').fill('0.5');
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: info.outputPath('timeline.png'), animations: 'disabled' });
  await page.getByRole('button', { name: 'Render timeline' }).click();
  await expect(page.getByRole('heading', { name: 'Render Queue', level: 1 })).toBeVisible();
  const timeline = page.locator('article').filter({ hasText: slug }).filter({ has: page.getByRole('heading', { name: 'timeline.mp4' }) });
  await expect(timeline.getByText('Done', { exact: true })).toBeVisible({ timeout: 30_000 });
  await expect(timeline.getByText(/Wait .* Run /)).toBeVisible();
  await page.getByLabel('Job status').selectOption('done');
  await expect(timeline).toBeVisible();
  await page.getByLabel('Job status').selectOption('');
  await page.screenshot({ path: info.outputPath('render-queue.png'), animations: 'disabled' });

  await go('Logo Studio');
  await page.getByLabel('Brand name').fill('V8 Studio');
  await page.getByRole('button', { name: 'Start render' }).click();
  await expect(page.locator('article').filter({ hasText: slug }).filter({ hasText: 'logo.svg' }).getByText('Done', { exact: true })).toBeVisible();
  await go('Social Media Studio');
  await page.getByLabel('Title', { exact: true }).fill('V8 Studio');
  await page.getByRole('button', { name: 'Start render' }).click();
  await expect(page.locator('article').filter({ hasText: slug }).filter({ hasText: 'social.svg' }).getByText('Done', { exact: true })).toBeVisible();

  await go('Exports');
  await page.getByRole('button', { name: 'Run technical validation' }).click();
  await expect(page.getByRole('dialog').getByText(/"audio"/)).toBeVisible();
  await page.getByRole('button', { name: 'Close', exact: true }).click();
  await page.getByRole('button', { name: 'Preview timeline.mp4' }).click();
  await expect.poll(() => page.locator('video').evaluate(player => (player as HTMLVideoElement).readyState)).toBeGreaterThan(0);
  await page.getByRole('button', { name: 'Close', exact: true }).click();
  const downloadEvent = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Download timeline.mp4' }).click();
  await expect((await downloadEvent).suggestedFilename()).toBe('timeline.mp4');

  const enqueue = async (data: object) => {
    const response = await page.request.post('/api/projects/' + slug + '/jobs', { headers: { 'X-Studio-Request': '1' }, data });
    expect(response.ok(), await response.text()).toBeTruthy();
    return response.json();
  };
  const finish = async (id: string, status: string) => expect.poll(async () => {
    const result = await page.request.get('/api/jobs');
    return (await result.json()).find((entry: { id: string }) => entry.id === id)?.status;
  }, { timeout: 30_000 }).toBe(status);
  for (const data of [
    { operation: 'image-resize', source: 'still.png', output: 'resized.png', width: 128, height: 128 },
    { operation: 'audio-extract', source: 'timeline-source.mp4', output: 'extracted.wav' },
    { operation: 'master', source: 'tone.wav', output: 'master.wav' },
    { operation: 'video-trim', source: 'clip.mp4', output: 'trimmed.mp4', start: .1, seconds: 1 },
    { operation: 'video-convert', source: 'clip.mp4', output: 'converted.mp4', width: 128, height: 192 },
    { operation: 'grade', source: 'clip.mp4', output: 'graded.mp4' },
    { operation: 'contact', source: 'clip.mp4', output: 'contact.jpg', count: 4 },
    { operation: 'gif', source: 'clip.mp4', output: 'clip.gif', seconds: 1 },
    { operation: 'motion', style: 'hologram', seconds: 1, title: 'V8', output: 'motion.mp4' },
  ]) {
    if (data.operation === 'audio-extract') {
      const timelineResponse = await page.request.get('/api/projects/' + slug + '/files/exports/timeline.mp4');
      const upload = await page.request.post('/api/projects/' + slug + '/assets', {
        headers: { 'X-Studio-Request': '1' },
        multipart: { file: { name: 'timeline-source.mp4', mimeType: 'video/mp4', buffer: await timelineResponse.body() } },
      });
      expect(upload.ok()).toBeTruthy();
    }
    await finish((await enqueue(data)).id, 'done');
  }
  const bad = await enqueue({ operation: 'master', source: 'still.png', output: 'bad.wav' });
  await finish(bad.id, 'failed');
  const retry = await page.request.post('/api/jobs/' + bad.id + '/retry', { headers: { 'X-Studio-Request': '1' }, data: {} });
  expect(retry.ok()).toBeTruthy();
  await finish((await retry.json()).id, 'failed');
  const long = await enqueue({ operation: 'motion', style: 'hologram', seconds: 30, title: 'Cancel', output: 'cancel.mp4' });
  await finish(long.id, 'running');
  const cancel = await page.request.post('/api/jobs/' + long.id + '/cancel', { headers: { 'X-Studio-Request': '1' }, data: {} });
  expect(cancel.ok()).toBeTruthy();
  await finish(long.id, 'cancelled');

  for (const name of ['Projects', 'Image Studio', 'Motion Graphics', 'Audio Studio', 'Styles and Templates',
    'Fonts and Icons', 'Prompt Library', 'Engine Manager', 'Settings']) await go(name);
  await go('Fonts and Icons');
  await page.getByLabel('Filter catalog').fill('Inter');
  const inter = page.locator('article').filter({ has: page.getByRole('heading', { name: 'Inter', exact: true }) });
  await inter.getByRole('button', { name: 'Select', exact: true }).click();
  await expect(inter.getByRole('button', { name: 'Selected', exact: true })).toBeDisabled();
  await go('Creative Workspace');
  await expect(page.getByText('Synthetic production verification')).toBeVisible();
  await expect(page.getByText('Inter', { exact: true })).toBeVisible();
  await go('Asset Library');
  await page.getByRole('button', { name: 'Remove timeline-source.mp4' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Remove asset' }).click();
  await expect(page.getByRole('button', { name: 'Remove timeline-source.mp4' })).toHaveCount(0);
  await go('Settings');
  await page.getByLabel('Appearance').selectOption('dark');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await expect.poll(async () => (await (await page.request.get('/api/preferences')).json()).theme).toBe('dark');
  await page.reload();
  await expect(page.getByLabel('Appearance')).toHaveValue('dark');
  await page.keyboard.press('Control+k');
  await page.getByRole('searchbox', { name: 'Search commands' }).fill('overview');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Overview' })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 780 });
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await go('Projects');
  await expect(page.getByRole('button', { name: 'Open navigation' })).toBeVisible();
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await expect(page.getByRole('dialog', { name: 'Studio menu' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('button', { name: 'Open navigation' })).toBeFocused();
  await page.screenshot({ path: info.outputPath('mobile-projects.png'), animations: 'disabled' });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(page.locator('.sidebar')).toHaveCSS('transition-duration', '0s');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.setViewportSize({ width: 320, height: 640 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  await page.setViewportSize({ width: 1440, height: 960 });
  await go('Asset Library');
  await page.getByLabel('Filter files').fill('no match');
  await expect(page.getByText('No matching files')).toBeVisible();
  await page.getByLabel('Filter files').fill('clip');
  await expect(page.getByRole('button', { name: 'Preview clip.mp4' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Preview tone.wav' })).toHaveCount(0);

  const findings: { screen: string; rule: string; elements: unknown[] }[] = [];
  for (const name of ['Overview', 'Projects', 'Creative Workspace', 'Asset Library', 'Image Studio', 'Logo Studio',
    'Video Editor', 'Motion Graphics', 'Audio Studio', 'Social Media Studio', 'Styles and Templates', 'Fonts and Icons',
    'Prompt Library', 'Render Queue', 'Engine Manager', 'Exports', 'Settings']) {
    await go(name);
    await expect(page.getByRole('status', { name: 'Loading content' })).toHaveCount(0);
    const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
    findings.push(...results.violations.map(({ id, nodes }) => ({ screen: name, rule: id, elements: nodes.map(node => node.target) })));
  }
  expect(findings).toEqual([]);
  await go('Overview');
  await page.screenshot({ path: info.outputPath('overview.png'), animations: 'disabled' });
});
