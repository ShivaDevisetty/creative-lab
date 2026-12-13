import { expect, test } from '@playwright/test';

const headers = { 'X-Studio-Request': '1' };

test('providers: keys are masked, never returned, and removable; cloud stays off until allowed', async ({ page }) => {
  await page.goto('/#ai-providers-engines');
  await expect(page.getByRole('heading', { name: 'AI Providers & Engines', level: 1 })).toBeVisible();
  for (const name of ['Ollama', 'Anthropic Claude', 'OpenAI', 'Google Gemini', 'OpenRouter', 'Groq', 'Hugging Face', 'Replicate'])
    await expect(page.getByRole('article', { name, exact: true })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Generation engines' })).toBeVisible();

  const groq = page.getByRole('article', { name: 'Groq', exact: true });
  await expect(groq.getByRole('link', { name: 'Get a key' })).toHaveAttribute('href', /^https:\/\//);
  const secret = 'gsk_e2e_fake_' + Date.now() + '_9z8y';
  await groq.getByLabel(/Add API key/).fill(secret);
  await groq.getByRole('button', { name: 'Save key' }).click();
  if (process.platform !== 'win32') {
    await expect(page.getByText(/Credential Manager/)).toBeVisible();
    return;
  }
  await expect(groq.getByText('…9z8y')).toBeVisible();
  const listed = await (await page.request.get('/api/providers')).text();
  expect(listed).not.toContain(secret);
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain(secret);
  await expect(groq.getByRole('checkbox', { name: /Allow cloud processing/ })).not.toBeChecked();
  await expect(groq.getByRole('checkbox', { name: 'Allow sending attachments' })).toBeDisabled();
  await groq.getByRole('button', { name: 'Remove' }).click();
  await expect(groq.getByText('…9z8y')).toBeHidden();
  const after = await (await page.request.get('/api/providers')).json() as { providers: { id: string; credential: string | null }[] };
  expect(after.providers.find(item => item.id === 'groq')?.credential).toBeNull();
  expect((await page.request.put('/api/providers/groq/credential', { headers, data: { secret: '' } })).status()).toBeGreaterThanOrEqual(400);
});
