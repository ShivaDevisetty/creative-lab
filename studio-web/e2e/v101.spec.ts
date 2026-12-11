import { expect, test } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { createReadStream, mkdirSync, writeFileSync } from 'node:fs';
import type { Job } from '../src/data';

test('V10.1 assembles an approved film, measures sound, keys footage and saves a story audit', async ({ page }, info) => {
  test.setTimeout(240_000);
  const slug = 'v101-proof-' + Date.now();
  const root = '/api/projects/' + slug;
  const headers = { 'X-Studio-Request': '1' };
  const ffmpeg = (args: string[]) => execFileSync('ffmpeg', ['-v', 'error', '-nostdin', ...args]);
  mkdirSync(info.outputDir, { recursive: true });
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto('/');
  await page.getByRole('button', { name: 'New project', exact: true }).click();
  await page.getByLabel('Project name').fill('Lantern relay verification');
  await page.getByLabel('Project folder').fill(slug);
  await page.getByRole('button', { name: 'Create project', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Creative Workspace', level: 1 })).toBeVisible();

  const shot = info.outputPath('relay.mp4');
  const still = info.outputPath('lantern.png');
  const background = info.outputPath('backdrop.png');
  ffmpeg(['-f', 'lavfi', '-i', 'color=0x00ff00:s=320x180:r=24,drawbox=x=110:y=35:w=100:h=108:color=orange:t=fill,drawgrid=w=80:h=70:t=1:c=green',
    '-f', 'lavfi', '-i', 'sine=frequency=500:duration=1.4,apad=pad_dur=1.2',
    '-t', '2.5', '-c:v', 'libx264', '-threads', '2', '-pix_fmt', 'yuv420p', '-c:a', 'aac', shot]);
  ffmpeg(['-i', shot, '-frames:v', '1', '-threads', '1', '-update', '1', still]);
  ffmpeg(['-f', 'lavfi', '-i', 'color=blue:s=128x128', '-frames:v', '1', '-threads', '1', '-update', '1', background]);
  for (const file of [shot, still, background]) {
    const response = await page.request.post(root + '/assets', { headers, multipart: { file: createReadStream(file) } });
    expect(response.status(), await response.text()).toBe(201);
  }

  async function go(name: string) {
    await page.getByRole('navigation', { name: 'Studio navigation' }).getByRole('button', { name, exact: true }).click();
    await expect(page.getByRole('heading', { name, exact: true, level: 1 })).toBeVisible();
  }
  async function jobs() {
    const result = await page.request.get('/api/jobs');
    expect(result.ok(), await result.text()).toBeTruthy();
    return (await result.json() as Job[]).filter(row => row.project === slug);
  }
  async function done(operation: string, extension: string) {
    let job: Job | undefined;
    await expect.poll(async () => {
      job = (await jobs()).find(row => row.spec.operation === operation && row.output.endsWith(extension));
      return job?.status === 'failed' ? job.error : job?.status;
    }, { timeout: 80_000 }).toBe('done');
    expect(job).toBeDefined();
    return job!;
  }
  async function download(job: Job, label: string) {
    const response = await page.request.get(root + '/files/exports/' + job.output + '?download=true');
    expect(response.ok(), await response.text()).toBeTruthy();
    expect(response.headers()['content-disposition']).toContain('attachment');
    const file = info.outputPath(label);
    writeFileSync(file, await response.body());
    return file;
  }
  const probe = (path: string) => JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', path], { encoding: 'utf8' }));

  await go('Animated Short Film');
  await page.getByLabel('Film idea').fill('A courier brings a lantern across a dark workshop.');
  await page.getByLabel('Film duration in seconds').fill('2');
  await page.getByLabel('Filming mode').selectOption('continuous');
  await page.getByRole('button', { name: 'Create guided outline' }).click();
  await expect(page.getByLabel('Shot length in frames')).toHaveValue('48');
  for (const [label, value] of Object.entries({
    Title: 'Lantern relay', 'Story sentence': 'A carrier keeps the workshop lit.',
    Goal: 'Light the workbench', Obstacle: 'The overhead light went out', Response: 'Bring a lantern',
    Payoff: 'The workshop reopens', Location: 'Workshop', 'Shot action': 'The lantern crosses the bench',
    Consequence: 'The bench lights up', 'Start pose': 'Lantern is beside the door', 'End pose': 'Lantern is at the bench',
  })) await page.getByLabel(label, { exact: true }).fill(value);
  await page.getByLabel('Imported motion clip').selectOption('relay.mp4');
  await page.getByRole('button', { name: 'Save film' }).click();
  await expect(page.getByText('Revision 1', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Prompts and assembly' }).click();
  await page.getByRole('button', { name: 'Review prompt package' }).click();
  await expect(page.getByText(/approved opening image, identity and environment/)).toBeVisible();
  expect(await jobs()).toEqual([]);

  await page.getByRole('button', { name: 'Character and references' }).click();
  await page.getByLabel('Reference mode').selectOption('single');
  await page.getByRole('button', { name: 'Add reference' }).click();
  await page.getByLabel('Asset for reference 1').selectOption('lantern.png');
  await expect(page.getByRole('img', { name: 'opening reference lantern.png' })).toHaveJSProperty('naturalWidth', 320);
  await page.getByLabel('Visual observations for reference 1').fill('An amber lantern in the center of the opening plate.');
  await page.getByLabel('Rights and provenance for reference 1').fill('Original synthetic FFmpeg fixture');
  await page.getByLabel('Approve reference 1').check();
  await page.getByRole('button', { name: 'Prompts and assembly' }).click();
  await page.getByLabel('I have rights to use the assigned film and audio assets').check();
  await page.getByRole('button', { name: 'Save film' }).click();
  await expect(page.getByText('Revision 2', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Review prompt package' }).click();
  await expect(page.getByLabel('Timestamped master prompt')).toHaveValue(/0\.000.2\.000s/);
  const prompts = await page.request.get(root + '/film-v101/prompts');
  writeFileSync(info.outputPath('v101-prompt-package.json'), await prompts.body());
  await page.getByRole('button', { name: 'Approve final assembly' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Render approved film' }).click();
  const film = await done('film-v101', '.mp4');
  await page.getByRole('button', { name: 'Open result' }).click();
  const media = page.getByLabel('Playback for ' + film.output);
  await expect.poll(() => media.evaluate(element => (element as HTMLVideoElement).videoWidth)).toBe(1920);
  const filmPath = await download(film, 'v101-approved-film.mp4');
  const technical = probe(filmPath);
  const visual = technical.streams.find((stream: { codec_type: string }) => stream.codec_type === 'video');
  expect([visual.width, visual.height, visual.r_frame_rate, Number(visual.nb_frames)]).toEqual([1920, 1080, '24/1', 48]);
  expect(technical.streams.some((stream: { codec_type: string }) => stream.codec_type === 'audio')).toBeTruthy();
  writeFileSync(info.outputPath('v101-film-ffprobe.json'), JSON.stringify(technical, null, 2));
  await page.screenshot({ path: info.outputPath('v101-film.png'), animations: 'disabled' });

  await go('Finishing Studio');
  await page.getByLabel('Chroma source').selectOption('lantern.png');
  await page.getByLabel('I have the rights to composite this source').check();
  await page.getByRole('button', { name: 'Render transparent asset' }).click();
  const png = await done('key-v101', '.png');
  const pngPath = await download(png, 'v101-keyed-still.png');
  expect(probe(pngPath).streams[0].pix_fmt).toBe('rgba');
  await page.getByRole('button', { name: 'Open result' }).click();
  await expect(page.getByRole('img', { name: 'Keyed still ' + png.output })).toHaveJSProperty('naturalWidth', 320);
  await page.getByLabel('Chroma source').selectOption('relay.mp4');
  await page.getByLabel('I have the rights to composite this source').check();
  await page.getByRole('button', { name: 'Render transparent asset' }).click();
  const webm = await done('key-v101', '.webm');
  const alpha = await download(webm, 'v101-keyed-clip.webm');
  const pixels = ffmpeg(['-c:v', 'libvpx-vp9', '-i', alpha, '-frames:v', '1', '-vf', 'alphaextract,scale=24:24:flags=area', '-pix_fmt', 'gray', '-f', 'rawvideo', 'pipe:1']);
  expect(Math.min(...pixels)).toBeLessThan(30);
  expect(Math.max(...pixels)).toBeGreaterThan(220);
  await page.getByLabel('Replacement background').selectOption('backdrop.png');
  await page.getByLabel('I have the rights to composite this source').check();
  await page.getByRole('button', { name: 'Render composite' }).click();
  const composite = await done('composite-v101', '.mp4');
  const compositeFile = await download(composite, 'v101-composite.mp4');
  const compositeStream = probe(compositeFile).streams[0];
  expect([compositeStream.width, compositeStream.height]).toEqual([720, 1280]);
  const topLeft = ffmpeg(['-i', compositeFile, '-frames:v', '1', '-vf', 'crop=4:4:0:0', '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1']);
  expect(topLeft[2]).toBeGreaterThan(200);
  expect(topLeft[1]).toBeLessThan(30);
  const reused = await page.request.post(root + '/finishing-v101/key', { headers, data: { source: 'relay.mp4', rights: true } });
  expect(reused.status(), await reused.text()).toBe(201);
  expect((await reused.json()).id).toEqual(webm.id);
  await page.screenshot({ path: info.outputPath('v101-finishing.png'), animations: 'disabled' });

  await page.getByRole('button', { name: 'Camera library' }).click();
  await expect(page.getByLabel('Camera test preset').locator('option')).toHaveCount(12);
  await page.getByLabel('Camera test plate').selectOption('lantern.png');
  await page.getByLabel('Test duration in seconds').fill('1');
  await page.getByRole('button', { name: 'Render camera test' }).click();
  const camera = await done('camera-v101', '.mp4');
  const cameraPath = await download(camera, 'v101-camera.mp4');
  const cameraStream = probe(cameraPath).streams[0];
  expect([cameraStream.width, cameraStream.height, Number(cameraStream.nb_frames)]).toEqual([960, 540, 24]);

  await page.getByRole('button', { name: 'Sound measurements' }).click();
  await page.getByLabel('Sound measurement source').selectOption('relay.mp4');
  await page.getByRole('button', { name: 'Measure sound' }).click();
  const sound = await done('levels-v101', '.json');
  const measurement = await page.request.get(root + '/files/exports/' + sound.output);
  const levels = await measurement.json();
  expect(levels.lufs).toBeLessThan(-5);
  expect(levels.silence[0].start).toBeCloseTo(1.4, 1);
  writeFileSync(info.outputPath('v101-levels.json'), JSON.stringify(levels, null, 2));

  await go('Story Audit');
  const csv = ['id,platform,channel,topic,format,published,days_observed,seconds,views,transcript',
    ...[1, 2, 3, 4].map(i => `video-${i},local,workshop,lighting,tutorial,2024-06-01,14,30,${i * 200},How do you light a dark bench?`)].join('\n');
  await page.getByLabel('Dataset source label').fill('Workshop synthetic fixture');
  await page.getByLabel('Analytics data').fill(csv);
  await page.getByRole('button', { name: 'Run story audit' }).click();
  await expect(page.getByRole('heading', { name: 'Synthetic cohort comparison' })).toBeVisible();
  await page.getByLabel('Script source video').selectOption('video-1');
  await expect(page.getByLabel('Original script')).toHaveValue('How do you light a dark bench?');
  await page.getByLabel('Revised script').fill('Light the bench safely in three steps.');
  await page.getByRole('button', { name: 'Save script revision' }).click();
  await expect(page.getByText('Script revision saved', { exact: true })).toBeVisible();
  await page.reload();
  await page.getByLabel('Script source video').selectOption('video-1');
  await expect(page.getByLabel('Revised script')).toHaveValue('Light the bench safely in three steps.');
  await page.screenshot({ path: info.outputPath('v101-story-audit.png'), animations: 'disabled' });
});
