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
  test.setTimeout(900_000);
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
  const still = info.outputPath('editing-timeline.png');  // synthetic B-roll still
  ffmpeg(['-f', 'lavfi', '-i', 'color=c=0x2a6f97:size=1280x720', '-frames:v', '1', still]);
  expect((await page.request.post(root + '/assets', { headers, multipart: { file: createReadStream(still) } })).status()).toBe(201);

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
  // A graphic from a scene preset, on word 12, with properties changed in the generated form.
  await page.getByLabel('New graphic').selectOption('preset:Stat callout');
  await page.getByLabel(/^Starts on word #/).fill('12');
  await page.getByLabel('End', { exact: true }).fill('3');
  await page.getByLabel('Suffix', { exact: true }).fill('x faster');
  await page.getByRole('button', { name: 'Add graphic' }).click();
  await page.getByRole('button', { name: 'Save edit' }).click();
  await expect(page.getByText(/\d zooms? · 2 cards · \d+ sound cues · 1 graphic · opening heading · \d+ to render/)).toBeVisible();
  await page.getByRole('button', { name: 'Render motion graphics' }).click();
  await expect(page.getByText(/\d zooms? · 2 cards · \d+ sound cues · 1 graphic · opening heading$/)).toBeVisible({ timeout: 300_000 });
  await page.getByRole('heading', { name: '4. Motion and sound' }).scrollIntoViewIfNeeded();
  await axe();
  await screenshot('auto-editor-motion');
  await page.getByRole('heading', { name: 'Graphics', exact: true }).scrollIntoViewIfNeeded();
  await expect(page.getByText(/on word 12 .* for 2.5s/)).toBeVisible();
  await screenshot('auto-editor-graphics');

  // Slice 4: measured emphasis, face tracking readiness, B-roll on spoken words, requirement and timestamp proposals, snapshots.
  const renderMissing = async () => {
    const render = page.getByRole('button', { name: 'Render motion graphics' });
    if (await render.isVisible()) {
      await render.click();
      await expect(render).toBeHidden({ timeout: 300_000 });
    }
  };
  const face = (await (await page.request.get('/api/auto-editor/engines')).json()).face_tracking;
  if (face.ready) {
    await page.getByRole('button', { name: 'Track the face' }).click();
    await expect(page.getByText(/Face found in \d+ of \d+ sampled frames/)).toBeVisible({ timeout: 120_000 });
    await page.getByRole('button', { name: 'Save edit' }).click();  // the tracking report is kept with the next revision
    await expect(page.getByRole('button', { name: 'Save edit' })).toBeDisabled();
  } else {
    await expect(page.getByText(/Face tracking is not ready/)).toBeVisible();
  }
  const segmentation = await (await page.request.get('/api/presenter/status')).json();
  if (segmentation.ready) {
    await page.getByRole('button', { name: 'Find the presenter', exact: true }).click();
    await expect(page.getByText(/^Presenter matte: auto-matte-/)).toBeVisible({ timeout: 120_000 });
    await page.getByRole('button', { name: 'Save edit' }).click();
    await expect(page.getByRole('button', { name: 'Save edit' })).toBeDisabled();
  }
  await expect(page.getByLabel('Vertical framing')).toHaveValue('follow');
  await expect(page.getByRole('combobox', { name: /^Presenter/ })).toHaveValue('auto');
  await page.getByRole('textbox', { name: 'Description of editing-timeline.png', exact: true }).fill('A talking head video on an editing workflow timeline');
  await page.getByRole('button', { name: 'Save description of editing-timeline.png' }).click();
  await expect(page.getByText('Description: editor')).toBeVisible();
  await page.getByRole('button', { name: 'Match by shared words' }).click();
  const brollProposal = page.getByRole('region', { name: 'B-roll matched by shared words' });
  await expect(brollProposal).toContainText('editing-timeline.png');
  await brollProposal.getByRole('button', { name: 'Apply proposal' }).click();
  await page.getByRole('button', { name: 'Save edit' }).click();
  await expect(page.getByRole('button', { name: 'Save edit' })).toBeDisabled();
  await renderMissing();
  await page.getByText('Why each effect is placed').click();
  await expect(page.getByText(/^B-roll editing-timeline\.png over/)).toBeVisible();

  await page.getByLabel('Creative requirement').fill('Tight cut for Reels with uppercase captions; emphasize the key idea');
  await page.getByRole('button', { name: 'Interpret requirement with local model' }).click();
  const direct = page.getByRole('region', { name: 'Editing decisions from the requirement' });
  await expect(direct).toBeVisible({ timeout: 180_000 });
  await expect(direct).toContainText(/Proposed by qwen3/);
  await expect(direct.locator('.auto-coverage')).toContainText(/Applied|Partly applied/);  // each clause is reported
  await expect(direct.locator('.auto-coverage')).toContainText('read from the wording');
  await axe();
  await screenshot('auto-editor-proposal');
  await direct.getByRole('button', { name: 'Dismiss' }).click();

  await page.getByRole('button', { name: 'Make keyframe snapshots' }).click();
  await expect(page.locator('.auto-snapshot img').nth(2)).toBeVisible({ timeout: 240_000 });
  await expect.poll(() => page.locator('.auto-snapshot img').evaluateAll(images =>
    images.every(image => (image as HTMLImageElement).complete && (image as HTMLImageElement).naturalWidth > 0))).toBe(true);
  const brollFrame = page.locator('.auto-snapshot').filter({ hasText: 'B-roll editing-timeline.png' }).first();
  await brollFrame.click();
  await page.getByLabel('Change at this moment').fill('make it better');  // vague: a question back, nothing changed
  await page.getByRole('button', { name: 'Propose revision' }).click();
  const question = page.getByRole('region', { name: /^Revision at \d+\.\d\ds$/ });
  await expect(question.getByRole('status')).toContainText('A revision can', { timeout: 60_000 });
  await expect(question.getByText('No changes proposed.')).toBeVisible();
  await question.getByRole('button', { name: 'Dismiss' }).click();
  await page.getByLabel('Change at this moment').fill('emphasize the word video here');
  await page.getByRole('button', { name: 'Propose revision' }).click();
  const revision = page.getByRole('region', { name: /^Revision at \d+\.\d\ds$/ });
  await expect(revision).toBeVisible({ timeout: 180_000 });
  await page.getByRole('heading', { name: 'Keyframe snapshots' }).scrollIntoViewIfNeeded();
  await axe();
  await screenshot('auto-editor-snapshots');
  await revision.getByRole('button', { name: 'Apply proposal' }).click();
  await page.getByRole('button', { name: 'Save edit' }).click();
  await expect(page.getByText('1 revision request')).toBeVisible();
  await renderMissing();
  await page.getByRole('button', { name: /^Snapshots around \d+\.\d\ds only$/ }).click();
  await expect(page.locator('.auto-snapshot').filter({ hasText: 'Revised moment' })).toBeVisible({ timeout: 240_000 });
  await page.getByText(/^Revision history/).click();
  await page.getByRole('button', { name: /^Undo: restore revision \d+$/ }).click();  // undo the revision
  await expect(page.getByText('1 revision request')).toBeHidden();
  await page.getByRole('button', { name: /^Undo: restore revision \d+$/ }).click();  // the revision before the undo comes back
  await expect(page.getByText('1 revision request')).toBeVisible();
  await axe();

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
