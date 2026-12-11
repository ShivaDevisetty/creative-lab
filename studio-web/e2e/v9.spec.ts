import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { writeFileSync } from 'node:fs';

test('V9 studios round-trip editable project media and render delivery', async ({ page }, info) => {
  const slug = 'v9-proof-' + Date.now();
  const video = info.outputPath('reference.mp4');
  const audio = info.outputPath('score.wav');
  const style = info.outputPath('editing-style.zip');
  const python = process.env.STUDIO_PYTHON || 'python';
  execFileSync('ffmpeg', ['-v', 'error', '-f', 'lavfi', '-i', 'color=c=teal:s=160x240:r=24',
    '-f', 'lavfi', '-i', 'color=c=orange:s=160x240:r=24',
    '-filter_complex', '[0:v]trim=duration=1[a];[1:v]trim=duration=1[b];[a][b]concat=n=2:v=1:a=0[v]',
    '-map', '[v]', '-c:v', 'libx264', '-threads', '2', video]);
  execFileSync('ffmpeg', ['-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=550:sample_rate=48000',
    '-t', '2', audio]);
  execFileSync(python, ['-c', 'import json,sys,zipfile; z=zipfile.ZipFile(sys.argv[1],"x"); z.writestr("manifest.json",json.dumps({"name":"check","title":"Verification style","version":"1","license":"CC0","provenance":"Synthetic fixture"})); z.writestr("STYLE.md","Maintain clear title contrast."); z.close()', style]);
  await page.goto('/');
  const nav = page.getByRole('navigation', { name: 'Studio navigation' });
  async function go(name: string) {
    const label = name === 'Storyboards' ? 'Storyboard Studio' : name === 'AI Workflows' ? 'AI Workflow Studio' : name;
    await nav.getByRole('button', { name: label, exact: true }).click();
    await expect(page.getByRole('heading', { name, level: 1, exact: true })).toBeVisible();
    await expect(page.getByRole('status', { name: 'Loading content' })).toHaveCount(0);
  }
  async function done(output: string) {
    await expect.poll(async () => {
      const response = await page.request.get('/api/jobs');
      const jobs = await response.json() as { project: string; output: string; status: string; error?: string }[];
      const current = jobs.find(job => job.project === slug && job.output === output);
      if (current?.status === 'failed') return current.error || 'failed';
      return current?.status;
    }, { timeout: 30_000, message: 'Render ' + output }).toBe('done');
  }

  await page.getByRole('button', { name: 'New project', exact: true }).click();
  await page.getByLabel('Project name').fill('V9 Verification');
  await page.getByLabel('Project folder').fill(slug);
  await page.getByRole('button', { name: 'Create project', exact: true }).click();
  await page.getByLabel('Creative brief').fill('Synthetic V9 verification');
  await page.getByRole('button', { name: 'Save brief' }).click();
  await expect(page.getByText('Creative brief saved')).toBeVisible();
  await page.getByLabel('STYLE.md', { exact: true }).fill('Use a restrained palette and short cuts.');
  await page.getByRole('button', { name: 'Save style guide' }).click();
  await expect(page.getByText('Saved style guide')).toBeVisible();
  await page.getByLabel('Import editing style ZIP').setInputFiles(style);
  await expect(page.getByText('Verification style · 1')).toBeVisible();
  await page.getByRole('button', { name: 'Enable', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Disable', exact: true })).toBeVisible();

  await go('Asset Library');
  await page.locator('input[type=file]').setInputFiles([video, audio]);
  await expect(page.getByText('2 assets imported')).toBeVisible();
  await page.getByRole('button', { name: 'Details: reference.mp4' }).click();
  await expect(page.getByText(/SHA-256 [a-z0-9]{64}/)).toBeVisible();
  await page.keyboard.press('Escape');

  await go('Image Studio');
  await page.getByRole('button', { name: 'Add rectangle' }).click();
  await page.getByRole('button', { name: 'Add text', exact: true }).click();
  await page.getByLabel('Layer text', { exact: true }).fill('Creative Lab V9');
  await expect(page.getByRole('img', { name: 'Graphic canvas preview' })).toBeVisible();
  await page.getByLabel('Layer y', { exact: true }).fill('215');
  await page.getByLabel('Output filename', { exact: true }).first().fill('graphic.png');
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: info.outputPath('v9-graphic.png'), animations: 'disabled' });
  await page.getByRole('button', { name: 'Render graphic' }).click();
  await done('graphic.png');

  await go('Storyboards');
  await page.getByRole('combobox', { name: 'Reference video', exact: true }).selectOption('reference.mp4');
  await page.getByRole('button', { name: 'Analyze reference' }).click();
  await done('reference-analysis.json');
  await go('Storyboards');
  await page.getByRole('button', { name: 'Load shot report' }).click();
  await expect(page.getByRole('heading', { name: 'Shot 2', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Export storyboard' }).click();
  await done('storyboard.svg');

  await go('Data Visualization');
  await page.getByRole('button', { name: 'Add data point' }).click();
  await page.getByLabel('Value 1').fill('42');
  await page.getByRole('button', { name: 'Preview chart' }).click();
  await expect.poll(() => page.getByAltText('Rendered chart with values from the chart data fields').evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
  await page.getByRole('button', { name: 'Render chart' }).click();
  await done('chart.svg');

  await go('3D Studio');
  await expect(page.getByRole('img', { name: '3D cube preview' })).toBeVisible();
  await page.getByRole('slider', { name: 'Camera rotation' }).fill('45');
  await expect(page.locator('.v9-cube')).toHaveCSS('transform-style', 'preserve-3d');
  await page.screenshot({ path: info.outputPath('v9-object.png'), animations: 'disabled' });

  await go('AI Workflows');
  await page.getByRole('button', { name: 'Check connection' }).click();
  await expect(page.getByRole('region', { name: 'Local providers' }).getByRole('status')).toBeVisible();
  await page.getByRole('button', { name: 'Add waveform' }).click();
  await page.getByRole('combobox', { name: 'Source media', exact: true }).selectOption('score.wav');
  await page.getByRole('button', { name: 'Add waveform' }).click();
  await page.getByRole('combobox', { name: 'Source media', exact: true }).nth(1).selectOption('score.wav');
  const dependency = page.getByRole('group', { name: 'Run step-2 after' }).getByRole('checkbox', { name: 'step-1' });
  await expect(dependency).toBeChecked();
  await dependency.uncheck();
  await expect(dependency).not.toBeChecked();
  await dependency.check();
  await expect(page.getByRole('heading', { name: 'Workflow graph' })).toBeVisible();
  await page.getByRole('button', { name: 'Run workflow', exact: true }).click();
  await done('workflow.json');
  await go('AI Workflows');
  await page.getByRole('button', { name: 'Read workflow result' }).click();
  await expect(page.getByText(/"peaks"/)).toBeVisible();

  await go('Audio Studio');
  await page.getByLabel('Waveform source').selectOption('score.wav');
  await page.getByRole('button', { name: 'Measure waveform' }).click();
  await expect(page.getByRole('img', { name: 'Measured audio waveform' })).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: /decoded.*peak/ })).toBeVisible();
  await page.getByLabel('Audio length (seconds)').fill('1.25');
  await page.getByRole('button', { name: 'Render audio trim' }).click();
  await done('audio-trim.wav');
  await go('Audio Studio');
  await page.getByRole('button', { name: 'Add cue', exact: true }).click();
  await page.getByRole('button', { name: 'Render cue sheet', exact: true }).click();
  await done('cues.wav');
  await go('Exports');
  await page.getByRole('button', { name: 'Use as asset: cues.wav' }).click();
  await expect(page.getByText('Export copied to project assets')).toBeVisible();

  await go('Video Editor');
  await page.getByRole('button', { name: 'Add clip', exact: true }).click();
  await page.getByRole('spinbutton', { name: 'Duration (s)', exact: true }).fill('2');
  await page.getByRole('button', { name: 'Add track', exact: true }).click();
  await page.getByLabel('Track 1').selectOption('score.wav');
  await page.getByRole('button', { name: 'Add track', exact: true }).click();
  await page.getByLabel('Track 2').selectOption('cues.wav');
  await page.getByRole('button', { name: 'Add caption', exact: true }).click();
  await page.getByLabel('Caption 1').fill('V9 reference reel');
  await page.getByLabel('End (s)').fill('1.5');
  await page.getByLabel('First preview frame').fill('15');
  await page.getByLabel('End preview frame (exclusive)').fill('45');
  await page.getByRole('button', { name: 'Render selected range' }).click();
  await done('range-preview.mp4');
  await go('Video Editor');
  await page.getByRole('button', { name: 'Export subtitles' }).click();
  await done('captions.vtt');
  await go('Video Editor');
  await page.getByRole('button', { name: 'Import exported subtitles' }).click();
  await expect(page.getByLabel('Caption 1')).toHaveValue('V9 reference reel');
  await page.getByRole('button', { name: 'Render timeline' }).click();
  await done('timeline.mp4');

  await go('Exports');
  await page.getByRole('button', { name: 'Preview timeline.mp4' }).click();
  const player = page.getByRole('dialog').locator('video');
  await player.evaluate(async (video: HTMLVideoElement) => {
    video.muted = true;
    await video.play();
  });
  await expect.poll(() => player.evaluate((video: HTMLVideoElement) => video.currentTime)).toBeGreaterThan(.5);
  await player.evaluate((video: HTMLVideoElement) => { video.pause(); });
  await page.screenshot({ path: info.outputPath('v9-reel.png'), animations: 'disabled' });
  await page.keyboard.press('Escape');
  const download = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Download timeline.mp4' }).click();
  const result = await download;
  const rendered = info.outputPath('verified-reel.mp4');
  await result.saveAs(rendered);
  const report = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', rendered], { encoding: 'utf8' }));
  const stream = report.streams.find((stream: { codec_type: string }) => stream.codec_type === 'video');
  expect([stream.width, stream.height]).toEqual([1080, 1920]);
  expect(report.streams.some((stream: { codec_type: string }) => stream.codec_type === 'audio')).toBeTruthy();
  writeFileSync(info.outputPath('v9-ffprobe.json'), JSON.stringify(report, null, 2));
  execFileSync('ffmpeg', ['-v', 'error', '-i', rendered, '-vf', 'fps=3/2,scale=180:320,tile=3x1',
    '-frames:v', '1', '-threads', '1', info.outputPath('v9-contact-sheet.png')]);
  await page.getByRole('button', { name: 'Package project' }).click();
  await done('delivery.zip');

  for (const name of ['Storyboards', '3D Studio', 'Data Visualization', 'AI Workflows']) {
    await go(name);
    const report = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
    expect(report.violations.map(violation => [violation.id, violation.nodes.map(node => node.target)]), name).toEqual([]);
  }
});
