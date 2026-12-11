import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { execFileSync, spawnSync } from 'node:child_process';
import { createReadStream, mkdirSync, writeFileSync } from 'node:fs';
import type { Job } from '../src/data';

// Synthetic fixture: Windows System.Speech reads a script with a restarted sentence over a test card.
const script = [
  ['Most people edit their videos the slow way.', 900], ['Today I will show you how to cut', 700],
  ['Today I will show you how to cut a talking head video in minutes.', 1300],
  ['Second, keep the best take when you repeat yourself.', 1500], ['That is the whole workflow.', 600],
].map(([text, pause_ms]) => ({ text, pause_ms }));

test('Auto Video Editor analyzes footage, explains cuts and exports an approved vertical MP4', async ({ page }, info) => {
  test.setTimeout(300_000);
  const slug = 'auto-editor-proof-' + Date.now();
  const root = '/api/projects/' + slug;
  const headers = { 'X-Studio-Request': '1' };
  const ffmpeg = (args: string[]) => execFileSync('ffmpeg', ['-v', 'error', '-nostdin', ...args]);
  const screenshot = (name: string) => page.screenshot({ path: info.outputPath(name + '.png'), animations: 'disabled' });
  mkdirSync(info.outputDir, { recursive: true });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto('/');
  await page.getByRole('button', { name: 'New project', exact: true }).click();
  await page.getByLabel('Project name').fill('Auto edit verification');
  await page.getByLabel('Project folder').fill(slug);
  await page.getByRole('button', { name: 'Create project', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Creative Workspace', level: 1 })).toBeVisible();

  const engines = await (await page.request.get('/api/auto-editor/engines')).json();
  const ready = engines.transcription.ready && process.platform === 'win32';
  const clip = info.outputPath('talking-head.mp4');
  if (ready) {
    const spec = info.outputPath('script.json');
    writeFileSync(spec, JSON.stringify(script));
    execFileSync('powershell', ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', '../tests/fixtures/speech_fixture.ps1',
      '-Spec', spec, '-Wav', info.outputPath('speech.wav'), '-Words', info.outputPath('truth.json')]);
    ffmpeg(['-f', 'lavfi', '-i', 'testsrc2=size=1280x720:rate=30', '-i', info.outputPath('speech.wav'), '-shortest',
      '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', clip]);
  } else {
    ffmpeg(['-f', 'lavfi', '-i', 'testsrc2=size=640x360:rate=30:duration=3', '-f', 'lavfi', '-i', 'sine=duration=3',
      '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', clip]);
  }
  const upload = await page.request.post(root + '/assets', { headers, multipart: { file: createReadStream(clip) } });
  expect(upload.status(), await upload.text()).toBe(201);

  await page.getByRole('navigation', { name: 'Studio navigation' }).getByRole('button', { name: 'Auto Video Editor', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Auto Video Editor', level: 1 })).toBeVisible();
  await page.getByLabel('Raw footage').selectOption('talking-head.mp4');
  const analyze = page.getByRole('button', { name: 'Analyze footage' });
  const axe = async () => {
    const report = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
    expect(report.violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).join(', '))).toEqual([]);
  };

  if (!ready) {
    await expect(page.getByText(/Local transcription is not ready/)).toBeVisible();
    await expect(analyze).toBeDisabled();
    await axe();
    await screenshot('auto-editor-engine-unavailable');
    return;
  }

  await analyze.click();
  await expect(page.getByRole('heading', { name: 'Suggested cuts' })).toBeVisible({ timeout: 120_000 });
  const retake = page.locator('.auto-suggestions li').filter({ hasText: 'Retake' });
  await expect(retake).toHaveCount(1);
  await expect(retake).toContainText('Today I will show you how to cut a talking head video in minutes.');
  await expect(page.locator('.auto-transcript s').first()).toBeVisible();
  await page.getByRole('button', { name: 'Save edit' }).click();
  await expect(page.getByRole('button', { name: 'Save edit' })).toBeDisabled();
  await axe();
  await screenshot('auto-editor-plan');

  // Motion: emphasize two words, take the heading from the opening sentence, render HyperFrames graphics and cues.
  await page.getByRole('button', { name: 'minutes.', exact: true }).click();
  await page.getByRole('button', { name: 'take', exact: true }).click();
  await page.getByRole('button', { name: 'Use opening sentence' }).click();
  await expect(page.getByLabel('Opening heading')).toHaveValue('Most people edit their videos the slow way');
  await page.getByRole('button', { name: 'Save edit' }).click();
  await expect(page.getByText(/\d zooms? · 2 cards · \d+ sound cues · opening heading · \d+ to render/)).toBeVisible();
  await page.getByRole('button', { name: 'Render motion graphics' }).click();
  await expect(page.getByText(/\d zooms? · 2 cards · \d+ sound cues · opening heading$/)).toBeVisible({ timeout: 300_000 });
  await page.getByRole('heading', { name: '4. Motion and sound' }).scrollIntoViewIfNeeded();
  await axe();
  await screenshot('auto-editor-motion');

  await page.getByRole('button', { name: 'Render 8-second preview' }).click();
  const approve = page.getByLabel('I reviewed this plan and approve the final export');
  await expect(approve).toBeEnabled();
  await approve.click();  // approval is saved first, so the box checks once the server confirms
  await expect(approve).toBeChecked();
  await expect(page.getByRole('button', { name: 'Export final MP4' })).toBeEnabled();
  await page.getByRole('button', { name: 'Export final MP4' }).click();

  let final: Job | undefined;
  await expect.poll(async () => {
    const rows = (await (await page.request.get('/api/jobs')).json() as Job[]).filter(row => row.project === slug);
    final = rows.find(row => row.spec.operation === 'timeline' && row.output.startsWith('auto-final'));
    const preview = rows.find(row => row.spec.operation === 'range-preview');
    if (final?.status === 'failed' || preview?.status === 'failed') return final?.error || preview?.error;
    return final?.status === 'done' && preview?.status === 'done';
  }, { timeout: 180_000 }).toBe(true);
  const response = await page.request.get(root + '/files/exports/' + final!.output + '?download=true');
  const file = info.outputPath('auto-final.mp4');
  writeFileSync(file, await response.body());
  const probe = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', file], { encoding: 'utf8' }));
  const video = probe.streams.find((s: { codec_type: string }) => s.codec_type === 'video');
  expect([video.width, video.height, video.codec_name]).toEqual([1080, 1920, 'h264']);
  expect(probe.streams.some((s: { codec_type: string; codec_name: string }) => s.codec_type === 'audio' && s.codec_name === 'aac')).toBeTruthy();
  writeFileSync(info.outputPath('auto-editor-ffprobe.json'), JSON.stringify(probe, null, 2));
  const ebur = spawnSync('ffmpeg', ['-nostdin', '-hide_banner', '-i', file, '-af', 'ebur128', '-f', 'null', '-'], { encoding: 'utf8' }).stderr;
  const integrated = Number([...ebur.matchAll(/I:\s+(-?[\d.]+) LUFS/g)].at(-1)?.[1]);
  expect(Math.abs(integrated + 14)).toBeLessThan(1.5);  // mastered to -14 LUFS
  await page.getByRole('button', { name: 'Open result' }).first().click();
  await expect(page.locator('video.v101-media').last()).toBeVisible();
  await screenshot('auto-editor-export');
});
