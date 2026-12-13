import { expect, test } from '@playwright/test';

const headers = { 'X-Studio-Request': '1' };
// a 1×1 PNG: a synthetic logo for the test
const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==', 'base64');

test('brand kits: create, add a logo, turn on the watermark, pick it in chat, delete', async ({ page }) => {
  const name = 'E2E Kit ' + Date.now();
  await page.goto('/#brand-kits-styles');  // first, for the Studio session cookie the API needs
  for (const old of await (await page.request.get('/api/brand-kits')).json() as { slug: string; name: string }[])
    if (old.name.startsWith('E2E Kit ')) await page.request.delete('/api/brand-kits/' + old.slug, { headers });  // left by an earlier failed run
  await page.reload();
  await page.getByRole('button', { name: 'New brand kit' }).click();
  const editor = page.getByRole('form', { name: 'New brand kit' });
  await editor.getByLabel('Brand kit name').fill(name);
  await editor.getByRole('button', { name: 'Save brand kit' }).click();

  const saved = page.getByRole('form', { name: 'Edit brand kit ' + name });
  await expect(saved).toBeVisible();
  await saved.getByLabel('Add logo').setInputFiles({ name: 'e2e-logo.png', mimeType: 'image/png', buffer: png });
  await expect(saved.getByRole('button', { name: 'Remove e2e-logo.png' })).toBeVisible();
  await saved.getByRole('checkbox', { name: 'Add the logo to videos' }).check();
  await saved.getByRole('button', { name: 'Save brand kit' }).click();

  const kits = await (await page.request.get('/api/brand-kits')).json() as { slug: string; name: string; logos: string[]; watermark: { enabled: boolean; logo: string } }[];
  const kit = kits.find(item => item.name === name);
  expect(kit?.logos).toEqual(['e2e-logo.png']);
  expect(kit?.watermark).toMatchObject({ enabled: true, logo: 'e2e-logo.png' });
  expect((await page.request.post(`/api/brand-kits/${kit?.slug}/files`, { headers, multipart: { file: { name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('x') } } })).status()).toBe(400);

  await page.goto('/#ai-creative-chat');
  await page.getByRole('combobox', { name: 'Brand kit', exact: true }).selectOption({ label: name });
  await expect(page.getByRole('combobox', { name: 'Brand kit', exact: true })).toHaveValue(kit!.slug);

  await page.goto('/#brand-kits-styles');
  await page.getByRole('button', { name: 'Edit ' + name }).click();
  await page.getByRole('form', { name: 'Edit brand kit ' + name }).getByRole('button', { name: 'Delete' }).click();
  await page.getByRole('button', { name: 'Delete kit' }).click();
  await expect(page.getByRole('button', { name: 'Edit ' + name })).toBeHidden();
  expect((await page.request.get(`/api/brand-kits/${kit?.slug}`)).status()).toBe(404);
});
