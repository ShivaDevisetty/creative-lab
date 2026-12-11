import { execFileSync } from 'node:child_process';
import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

test('redesigned studio persists appearance and navigation and keeps every studio reachable', async ({ page }, info) => {
  const slug = 'redesign-proof-' + Date.now();
  const headers = { 'X-Studio-Request': '1' };
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1, name: 'Overview' })).toBeVisible();

  async function put(path: string, data: object) {
    const response = await page.request.put('/api' + path, { headers, data });
    expect(response.ok(), await response.text()).toBeTruthy();
  }
  const created = await page.request.post('/api/projects', { headers, data: { slug, title: 'Studio redesign check' } });
  expect(created.ok()).toBeTruthy();
  const still = info.outputPath('sample.png');
  execFileSync('ffmpeg', ['-v', 'error', '-f', 'lavfi', '-i', 'color=c=0x3390EC:s=120x120', '-frames:v', '1', '-threads', '1', still]);
  const upload = await page.request.post('/api/projects/' + slug + '/assets', { headers, multipart: { file: (await import('node:fs')).createReadStream(still) } });
  expect(upload.ok()).toBeTruthy();
  await put('/projects/' + slug + '/documents/graphic', {
    layers: [{ kind: 'rect', x: 110, y: 110, width: 170, height: 170, fill: '#3390EC' },
      { kind: 'text', x: 110, y: 355, text: 'Studio redesign check', font_size: 59, fill: '#FFFFFF' }],
  });
  await put('/projects/' + slug + '/documents/chart', {
    title: 'Production time (min)', data: [{ label: 'Prepare', value: 18 }, { label: 'Edit', value: 42 }, { label: 'Deliver', value: 24 }],
  });
  await put('/preferences', { project: slug, theme: 'light', palette: 'telegram-blue', custom_accent: null, density: 'comfortable',
    collapsed: false, reduce_motion: false, favorite_tools: [], hidden_groups: [] });
  await page.reload();
  const nav = page.getByRole('navigation', { name: 'Studio navigation' });
  const settings = page.getByRole('navigation', { name: 'Settings categories' });
  const take = (name: string) => page.screenshot({ path: info.outputPath(name + '.png'), animations: 'disabled' });

  await expect(page.getByRole('heading', { name: 'Continue working' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Local engines' })).toBeVisible();
  await expect(page.getByText('sample.png', { exact: true })).toBeVisible();
  await expect(page.locator('.brand img')).toHaveJSProperty('naturalWidth', 128);
  const favicon = await page.locator('link[rel="icon"]').getAttribute('href');
  expect(favicon).toBe('/brand/logo-128.png');
  expect((await page.request.get(favicon!)).headers()['content-type']).toContain('image/png');
  const manifest = await (await page.request.get('/brand/manifest.webmanifest')).json();
  expect(manifest.name).toBe('Creative Lab');
  await take('redesign-overview-light');

  const studios = nav.getByRole('button', { name: 'Creative Studios' });
  await studios.click();
  await expect(studios).toHaveAttribute('aria-expanded', 'false');
  await expect(nav.getByRole('button', { name: 'Video Editor' })).toBeHidden();
  await page.reload();
  await expect(studios).toHaveAttribute('aria-expanded', 'false');
  await page.keyboard.press('/');
  const find = page.getByRole('searchbox', { name: 'Find a tool' });
  await expect(find).toBeFocused();
  await find.fill('reference video');
  await expect(nav.getByRole('button', { name: 'Storyboard Studio' })).toBeVisible();
  await expect(nav.getByRole('button', { name: 'Video Editor' })).toBeHidden();
  await find.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Storyboards' })).toBeVisible();
  await page.getByRole('button', { name: 'Favorite this tool' }).click();
  await expect(page.getByRole('button', { name: 'Favorite this tool' })).toHaveAttribute('aria-pressed', 'true');
  await page.getByText('Favorites', { exact: true }).click();
  await expect(page.locator('details[open]').getByRole('button', { name: 'Storyboard Studio' })).toBeVisible();
  await page.getByRole('button', { name: 'Collapse navigation' }).click();
  await expect(page.getByRole('button', { name: 'Expand navigation' })).toBeVisible();
  await take('redesign-icon-navigation');
  await page.getByRole('button', { name: 'Expand navigation' }).click();
  await page.keyboard.press('Control+k');
  await page.getByRole('searchbox', { name: 'Search commands' }).fill('settings');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Settings' })).toBeVisible();

  const names = ['Telegram Blue', 'Ocean', 'Graphite', 'Emerald', 'Midnight', 'Copper', 'Rose', 'Monochrome', 'Classic Purple'];
  for (const theme of ['light', 'dark']) {
    await page.getByRole('combobox', { name: 'Appearance', exact: true }).selectOption(theme);
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
    for (const name of names) {
      await page.getByRole('radio', { name, exact: true }).check();
      await expect(page.locator('html')).toHaveAttribute('data-palette', name.toLowerCase().replaceAll(' ', '-'));
      const colors = await page.locator('html').evaluate(root => {
        const tokens = getComputedStyle(root);
        const luma = (value: string) => {
          const values = value.trim().slice(1).match(/../g)!.map(hex => {
            const srgb = parseInt(hex, 16) / 255;
            return srgb <= .04045 ? srgb / 12.92 : ((srgb + .055) / 1.055) ** 2.4;
          });
          return values[0] * .2126 + values[1] * .7152 + values[2] * .0722;
        };
        return [['--accent', '--selected'], ['--primary', '--accent-ink'], ['--text', '--surface'], ['--muted', '--raised']].map(([a, b]) => {
          const values = [luma(tokens.getPropertyValue(a)), luma(tokens.getPropertyValue(b))];
          return (Math.max(...values) + .05) / (Math.min(...values) + .05);
        });
      });
      expect(Math.min(...colors), theme + ' ' + name).toBeGreaterThanOrEqual(4.5);
    }
  }
  await page.getByRole('radio', { name: 'Telegram Blue', exact: true }).check();
  await take('redesign-appearance-dark');
  await nav.getByRole('button', { name: 'Overview', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Continue working' })).toBeVisible();
  await take('redesign-overview-dark');
  await nav.getByRole('button', { name: 'Settings', exact: true }).click();
  await page.getByRole('combobox', { name: 'Appearance', exact: true }).selectOption('system');
  await page.emulateMedia({ colorScheme: 'light' });
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await take('redesign-settings-light');
  await page.emulateMedia({ colorScheme: 'dark' });
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await page.getByRole('combobox', { name: 'Appearance', exact: true }).selectOption('dark');
  await page.getByLabel('Custom accent color').fill('#ffea19');
  await page.getByRole('button', { name: 'Apply accent' }).click();
  await page.getByRole('combobox', { name: 'Interface density', exact: true }).selectOption('compact');
  await page.getByRole('switch', { name: /^Reduce motion/ }).check();
  await expect.poll(async () => (await (await page.request.get('/api/preferences')).json()).custom_accent).toBe('#ffea19');
  await page.reload();
  await expect(page.getByRole('combobox', { name: 'Interface density', exact: true })).toHaveValue('compact');
  await expect(page.getByRole('switch', { name: /^Reduce motion/ })).toBeChecked();
  await expect(page.locator('html')).toHaveAttribute('data-reduced-motion', 'true');
  await page.getByRole('button', { name: 'Reset appearance' }).click();
  await expect(page.getByRole('combobox', { name: 'Interface density', exact: true })).toHaveValue('comfortable');
  await page.getByRole('combobox', { name: 'Appearance', exact: true }).selectOption('light');

  const search = page.getByRole('searchbox', { name: 'Search settings' });
  await search.fill('whisper');
  await expect(settings.getByRole('button', { name: 'Creative Engines' })).toBeVisible();
  await search.press('Enter');
  await expect(page.getByRole('heading', { name: 'Installed dependencies' })).toBeVisible();
  await page.goto('/#engine-manager');
  await expect(page.getByRole('heading', { name: 'Installed dependencies' })).toBeVisible();
  await settings.getByRole('button', { name: 'AI Models', exact: true }).click();
  await page.getByRole('button', { name: 'Check connection' }).click();
  await expect(page.getByRole('region', { name: 'Local providers' }).getByRole('status')).toBeVisible();
  await settings.getByRole('button', { name: 'Diagnostics and Performance' }).click();
  await expect(page.getByRole('heading', { name: 'Creative Lab Doctor' })).toBeVisible();
  const report = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download report' }).click();
  expect((await report).suggestedFilename()).toBe('creative-lab-doctor.json');
  await settings.getByRole('button', { name: 'About', exact: true }).click();
  await expect(page.getByText('Version 10.1.0-preview.1')).toBeVisible();
  await expect(page.locator('.about-lockup img')).toHaveJSProperty('naturalWidth', 512);

  const failures: string[] = [];
  const audit = async (name: string) => {
    const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
    failures.push(...result.violations.map(issue => name + ': ' + issue.id + ' ' + issue.nodes.map(node => node.target.join(' ')).join(', ')));
  };
  for (const title of ['General', 'Appearance', 'Workspace and Projects', 'AI Providers and Assistants', 'AI Models', 'Creative Engines',
    'Rendering and Export', 'Assets and Storage', 'Privacy and Security', 'Notifications', 'Keyboard Shortcuts', 'Diagnostics and Performance', 'About']) {
    await settings.getByRole('button', { name: title, exact: true }).click();
    await expect(page.getByRole('status', { name: 'Loading content' })).toHaveCount(0);
    await audit(title);
  }
  await nav.getByRole('button', { name: 'Image Studio', exact: true }).click();
  await page.getByRole('button', { name: 'Hide inspector' }).click();
  await expect(page.getByRole('heading', { name: 'Properties' })).toBeHidden();
  await page.getByRole('button', { name: 'Show inspector' }).click();
  await page.getByText('Resize inspector', { exact: true }).click();
  await page.getByRole('slider', { name: 'Editor inspector width' }).fill('360');
  await page.getByRole('heading', { name: 'Properties' }).click();
  await expect(page.locator('.editor-frame')).toHaveAttribute('style', /360px/);
  await page.getByRole('button', { name: 'Focus editor', exact: true }).click();
  await expect(nav).toBeHidden();
  await page.keyboard.press('Escape');
  await expect(nav).toBeVisible();
  for (const title of ['Image Studio', 'Logo and Graphic Design', 'Video Editor', 'Motion Graphics', 'Audio Studio', 'Storyboard Studio',
    '3D Studio', 'Data Visualization', 'Social Media Studio', 'AI Workflow Studio', 'Production History', 'Help and Documentation']) {
    await nav.getByRole('button', { name: title, exact: true }).click();
    await expect(page.getByRole('status', { name: 'Loading content' })).toHaveCount(0);
    if (title === 'Data Visualization') {
      await page.getByRole('button', { name: 'Preview chart' }).click();
      await expect(page.getByAltText('Rendered chart with values from the chart data fields')).toBeVisible();
    }
    await take('redesign-' + title.toLowerCase().replaceAll(' ', '-'));
  }
  await nav.getByRole('button', { name: 'Overview', exact: true }).click();
  await page.getByRole('button', { name: 'Commands' }).click();
  await take('redesign-command-palette');
  await page.keyboard.press('Escape');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await expect(page.getByRole('dialog', { name: 'Studio menu' })).toBeVisible();
  await take('redesign-mobile-navigation');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('button', { name: 'Open navigation' })).toBeFocused();
  await page.setViewportSize({ width: 320, height: 640 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  expect(failures).toEqual([]);
});
