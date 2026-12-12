import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { createReadStream, writeFileSync } from 'node:fs';

interface Result { id: string; output: string; status: string; final: boolean; operation: string; style_name: string; error?: string }
test('V10 plans, renders, combines and approves real local previews', async ({ page }, info) => {
  test.setTimeout(240_000);
  const slug = 'v10-check-' + Date.now();
  const root = '/api/projects/' + slug;
  const headers = { 'X-Studio-Request': '1' };
  const exact = 'Create four vertical reel previews from approved project footage, 2 seconds at 540x960. Keep dialogue and add the supplied caption.';
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto('/');
  await page.getByRole('button', { name: 'New project', exact: true }).click();
  await page.getByLabel('Project name').fill('Local production verification');
  await page.getByLabel('Project folder').fill(slug);
  await page.getByRole('button', { name: 'Create project', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Creative Workspace', level: 1 })).toBeVisible();
  for (const [name, color, tone] of [['first.mp4', 'teal', '440'], ['second.mp4', 'orange', '550']]) {
    const file = info.outputPath(name);
    execFileSync('ffmpeg', ['-v', 'error', '-f', 'lavfi', '-i', 'color=' + color + ':s=160x240:r=30',
      '-f', 'lavfi', '-i', 'sine=frequency=' + tone, '-t', '2', '-c:v', 'libx264', '-threads', '2', '-c:a', 'aac', file]);
    const uploaded = await page.request.post(root + '/assets', { headers, multipart: { file: createReadStream(file) } });
    expect(uploaded.status(), await uploaded.text()).toBe(201);
  }

  const mark = info.outputPath('mark.png');
  execFileSync('ffmpeg', ['-v', 'error', '-f', 'lavfi', '-i', 'color=gold:s=60x40', '-frames:v', '1', '-threads', '1', '-update', '1', mark]);
  const markUpload = await page.request.post(root + '/assets', { headers, multipart: { file: createReadStream(mark) } });
  expect(markUpload.status(), await markUpload.text()).toBe(201);

  const nav = page.getByRole('navigation', { name: 'Studio navigation' });
  async function go(name: string) {
    await nav.getByRole('button', { name, exact: true }).click();
    await expect(page.getByRole('heading', { name, exact: true, level: 1 })).toBeVisible();
  }
  async function results(): Promise<Result[]> {
    const response = await page.request.get(root + '/production-v10');
    expect(response.ok()).toBeTruthy();
    return (await response.json()).results;
  }
  async function finished(predicate: (result: Result) => boolean, count = 1) {
    await expect.poll(async () => {
      const selected = (await results()).filter(predicate);
      return selected.some(item => item.status === 'failed') ? selected.find(item => item.status === 'failed')?.error : selected.filter(item => item.status === 'done').length;
    }, { timeout: 75_000 }).toBe(count);
    return (await results()).filter(predicate);
  }
  const screenshot = (name: string) => page.screenshot({ path: info.outputPath(name + '.png'), animations: 'disabled' });
  async function audit() {
    const report = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
    expect(report.violations.map(row => [row.id, row.nodes.map(node => node.target)])).toEqual([]);
  }

  await go('Production Planner');
  await page.getByRole('textbox', { name: 'Master creative requirement' }).fill(exact);
  await page.getByText('Constraints and output', { exact: true }).click();
  await page.getByRole('textbox', { name: 'Title or product name' }).fill('Two colors, one reel');
  await page.getByRole('textbox', { name: 'Caption or on-screen message' }).fill('Creative Lab production check');
  await page.getByText('Media and reference inputs', { exact: true }).click();
  const footage = page.getByRole('group', { name: 'Source footage and images' });
  const refs = page.getByRole('group', { name: 'Reference media' });
  for (const name of ['first.mp4', 'second.mp4']) {
    await footage.getByRole('checkbox', { name, exact: true }).check();
    await refs.getByRole('checkbox', { name, exact: true }).check();
  }
  await page.getByRole('combobox', { name: 'Overlay media' }).selectOption('mark.png');
  await page.getByRole('checkbox', { name: /I have rights/ }).check();
  await page.getByRole('button', { name: 'Analyze reference media' }).click();
  await finished(item => item.operation === 'reference-v10');
  await expect(page.getByRole('textbox', { name: 'Editable reference style guide' })).toBeVisible();
  await page.getByRole('button', { name: 'Use as project style guide' }).click();
  await expect(page.getByText('Project style guide updated')).toBeVisible();
  await screenshot('v10-reference-analysis');
  await page.getByRole('button', { name: 'Analyze requirement' }).click();
  const select = page.getByRole('combobox', { name: 'Frame and render the video' });
  await expect(select).toHaveValue('ffmpeg-fit', { timeout: 180_000 });  // local model advice when inference is on
  await select.selectOption('ffmpeg-fill');
  await expect(select).toHaveValue('ffmpeg-fill');
  await page.getByRole('button', { name: 'Validate plan' }).click();
  await expect(page.getByText('Production plan validated')).toBeVisible();
  await audit();
  await page.evaluate(() => window.scrollTo(0, 0));
  await screenshot('v10-production-planner');
  await page.getByRole('button', { name: 'Generate previews' }).click();
  await expect(page.getByRole('heading', { name: 'Preview Gallery', level: 1 })).toBeVisible();
  const variants = await finished(item => item.operation === 'production-v10' && !item.final, 4);
  const unique = new Set();
  for (const item of variants) {
    const response = await page.request.get(root + '/files/exports/' + item.output);
    const file = await response.body();
    unique.add(createHash('sha256').update(file).digest('hex'));
    const manifest = await (await page.request.get(root + '/production-v10/variant/' + item.id)).json();
    expect(manifest.snapshot.engines.edit).toBe('ffmpeg-fill');
    expect(manifest.snapshot.timeline.width).toBe(540);
    expect(manifest.snapshot.timeline.overlays[0].file).toBe('mark.png');
    writeFileSync(info.outputPath(item.output), file);
    const player = page.getByLabel('Video preview ' + item.output, { exact: true });
    await player.evaluate(async (element: HTMLVideoElement) => { element.muted = true; await element.play(); });
    await expect.poll(() => player.evaluate((element: HTMLVideoElement) => element.currentTime)).toBeGreaterThan(.1);
    await player.evaluate((element: HTMLVideoElement) => element.pause());
  }
  expect(unique.size).toBe(4);
  await audit();
  await page.getByRole('button', { name: 'Compare variant', exact: true }).first().click();
  await page.getByRole('button', { name: 'Compare variant', exact: true }).nth(1).click();
  await expect(page.getByRole('heading', { name: 'Side-by-side comparison' })).toBeVisible();
  await page.getByRole('checkbox', { name: 'Synchronize playback' }).check();
  const comparisonPlayers = page.getByLabel(/^Compare .* variant /);
  await comparisonPlayers.nth(0).evaluate((video: HTMLVideoElement) => { video.currentTime = .65; });
  await expect.poll(() => comparisonPlayers.nth(1).evaluate((video: HTMLVideoElement) => video.currentTime)).toBeGreaterThan(.5);
  await expect.poll(() => comparisonPlayers.nth(1).evaluate((video: HTMLVideoElement) => video.seeking)).toBe(false);
  await screenshot('v10-compare-previews');
  await page.getByRole('button', { name: 'Annotate this time' }).first().click();
  await page.getByRole('textbox', { name: 'Timestamp note' }).fill('Increase the clarity of the opening caption.');
  await page.getByRole('button', { name: 'Save timestamp note' }).click();
  await expect(page.getByText('Annotation saved')).toBeVisible();
  await page.getByText('Revise captions in a selected range', { exact: true }).click();
  await page.getByLabel('Revision start (s)', { exact: true }).fill('0.5');
  await page.getByLabel('Revision end (s)', { exact: true }).fill('1.25');
  await page.getByLabel('Replacement caption', { exact: true }).fill('A clearer caption');
  await page.getByRole('button', { name: 'Render caption revision' }).click();
  const [revised] = await finished(item => Boolean(item.style_name?.includes('Revised')));
  const revisedManifest = await (await page.request.get(root + '/production-v10/variant/' + revised.id)).json();
  expect(revisedManifest.snapshot.timeline.captions.map((row: { start: number; end: number; text: string }) =>
    [row.start, row.end, row.text])).toEqual([
    [0, .5, 'Creative Lab production check'], [.5, 1.25, 'A clearer caption'], [1.25, 2, 'Creative Lab production check'],
  ]);
  await page.getByText('Combine compatible variants', { exact: true }).click();
  for (const [index, label] of ['Base timeline', 'Color treatment', 'Audio mix', 'Captions'].entries()) {
    await page.getByRole('combobox', { name: label, exact: true }).selectOption(variants[index].id);
  }
  await page.getByRole('button', { name: 'Generate combined preview' }).click();
  const [combined] = await finished(item => Boolean(item.style_name?.startsWith('Combined')) && !item.final);
  await page.locator('article').filter({ hasText: combined.output }).getByRole('button', { name: 'Approve final', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Approve and render' }).click();
  const [final] = await finished(item => item.final);
  const verified = info.outputPath('v10-verified-final.mp4');
  writeFileSync(verified, await (await page.request.get(root + '/files/exports/' + final.output)).body());
  const videoReport = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', verified], { encoding: 'utf8' }));
  const stream = videoReport.streams.find((row: { codec_type: string }) => row.codec_type === 'video');
  expect([stream.width, stream.height]).toEqual([540, 960]);
  expect(videoReport.streams.some((row: { codec_type: string }) => row.codec_type === 'audio')).toBeTruthy();
  writeFileSync(info.outputPath('v10-ffprobe.json'), JSON.stringify(videoReport, null, 2));
  writeFileSync(info.outputPath('v10-approved-manifest.json'), JSON.stringify(await (await page.request.get(root + '/production-v10/variant/' + final.id)).json(), null, 2));
  await page.getByRole('combobox', { name: 'Show variants' }).selectOption('final');
  await expect(page.getByRole('heading', { name: 'Final export', exact: true })).toBeVisible();
  await screenshot('v10-final-export');

  const alternate = combined.id;
  const before = await (await page.request.get(root + '/timeline')).json();
  const placeholder = { ...before, width: 320, height: 240 };
  expect((await page.request.put(root + '/timeline', { headers, data: placeholder })).ok()).toBeTruthy();
  expect((await page.request.post(root + '/production-v10/open-timeline',
    { headers, data: { variant: alternate, approved: false } })).ok()).toBeFalsy();
  await page.getByRole('combobox', { name: 'Show variants' }).selectOption('current');
  await page.locator('article').filter({ hasText: combined.output }).getByRole('button', { name: 'Open in Video Editor' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Load variant timeline' }).click();
  await expect(page.getByRole('heading', { name: 'Video Editor', level: 1 })).toBeVisible();
  const editable = await (await page.request.get(root + '/timeline')).json();
  expect([editable.width, editable.height]).toEqual([540, 960]);

  await go('Settings');
  await page.getByRole('navigation', { name: 'Settings categories' }).getByRole('button', { name: 'Open-Source Integrations' }).click();
  await page.getByRole('searchbox', { name: 'Search integrations' }).fill('Claude Real Video');
  await expect(page.getByText('Claude Real Video', { exact: false }).first()).toBeVisible();
  await screenshot('v10-integrations');
  await go('Instructions and Guides');
  await page.getByRole('searchbox', { name: 'Search prompts' }).fill('wordmark');
  await page.getByRole('button', { name: 'Wordmark and graphic', exact: true }).click();
  await screenshot('v10-prompt-library');
});
