import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

const headers = { 'X-Studio-Request': '1' };

test('chat home: quick actions, mode, provider and accessible composer', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'What would you like to create?' })).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'AI provider' })).toHaveValue(/ollama|anthropic|openai|gemini|openrouter|groq|huggingface|custom/);
  await page.getByRole('button', { name: 'Create a reel' }).click();
  await expect(page.getByRole('textbox', { name: 'Describe what you want to create' })).toHaveValue(/^Create a 30-second Instagram reel about/);
  await expect(page.getByRole('combobox', { name: 'Creation mode' })).toHaveValue('reel');
  const scan = await new AxeBuilder({ page }).include('main').analyze();
  expect(scan.violations.filter(item => ['serious', 'critical'].includes(item.impact || ''))).toEqual([]);
});

test('conversations: rename, pin, archive, restore and delete with confirmation', async ({ page }) => {
  await page.goto('/');
  const title = 'E2E conversation ' + Date.now().toString(36);
  const made = await page.request.post('/api/chat/conversations', { headers, data: { title } });
  expect(made.status()).toBe(201);
  const { id } = await made.json() as { id: string };
  await page.reload();
  const list = page.getByRole('region', { name: 'Recent conversations' });
  await list.getByRole('searchbox', { name: 'Search conversations' }).fill(title);
  await list.getByRole('button', { name: title, exact: true }).click();
  await expect(page).toHaveURL(new RegExp('#ai-creative-chat/' + id));

  await list.getByRole('button', { name: 'Actions for ' + title }).click();
  await list.getByRole('button', { name: 'Rename' }).click();
  await page.getByRole('textbox', { name: 'Conversation name' }).fill(title + ' renamed');
  await page.getByRole('button', { name: 'Rename', exact: true }).click();
  await list.getByRole('searchbox', { name: 'Search conversations' }).fill(title + ' renamed');
  await expect(list.getByRole('button', { name: title + ' renamed', exact: true })).toBeVisible();

  await list.getByRole('button', { name: 'Actions for ' + title + ' renamed' }).click();
  await list.getByRole('button', { name: 'Pin', exact: true }).click();
  await expect(list.getByText('Pinned')).toBeVisible();

  await list.getByRole('button', { name: 'Actions for ' + title + ' renamed' }).click();
  await list.getByRole('group', { name: 'Actions for ' + title + ' renamed' }).getByRole('button', { name: 'Archive' }).click();
  await expect(list.getByRole('button', { name: title + ' renamed', exact: true })).toBeHidden();
  await list.getByRole('button', { name: 'Show archived conversations' }).click();
  await expect(list.getByRole('button', { name: title + ' renamed', exact: true })).toBeVisible();

  await list.getByRole('button', { name: 'Actions for ' + title + ' renamed' }).click();
  await list.getByRole('button', { name: 'Delete' }).click();
  await expect(page.getByRole('dialog', { name: 'Delete conversation?' })).toBeVisible();
  await page.getByRole('button', { name: 'Keep it' }).click();
  await expect(list.getByRole('button', { name: title + ' renamed', exact: true })).toBeVisible();
  await list.getByRole('button', { name: 'Actions for ' + title + ' renamed' }).click();
  await list.getByRole('button', { name: 'Delete' }).click();
  await page.getByRole('dialog', { name: 'Delete conversation?' }).getByRole('button', { name: 'Delete' }).click();
  await expect(list.getByRole('button', { name: title + ' renamed', exact: true })).toBeHidden();
  expect((await page.request.get('/api/chat/conversations/' + id)).status()).toBe(404);
});

test('a cloud provider is never used without permission', async ({ page }) => {
  await page.goto('/');
  const made = await page.request.post('/api/chat/conversations', { headers, data: { title: 'E2E cloud guard' } });
  const { id } = await made.json() as { id: string };
  const sent = await page.request.post(`/api/chat/conversations/${id}/messages`, { headers, data: { text: 'Write a tagline for a bakery', mode: 'writing', provider: 'openai' } });
  expect(sent.status()).toBe(200);
  const reply = await sent.json() as { message: { data: { error?: string; jobs?: unknown[] } } };
  expect(reply.message.data.error).toMatch(/Allow cloud processing for OpenAI|Add an API key|No key/i);
  expect(reply.message.data.jobs || []).toEqual([]);
  await page.request.delete('/api/chat/conversations/' + id, { headers });
});

test('the first message sent from the home page shows in its conversation without a reload', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('combobox', { name: 'AI provider' }).selectOption('openai');  // answers at once: no cloud permission
  const text = 'E2E first message ' + Date.now();
  await page.getByRole('textbox', { name: 'Describe what you want to create' }).fill(text);
  await page.locator('#workspace-content').getByRole('button', { name: 'Create', exact: true }).click();
  const thread = page.getByRole('list', { name: 'Conversation' });
  await expect(thread.getByText(text)).toBeVisible();
  await expect(thread.getByRole('alert')).toHaveText(/Allow cloud processing for OpenAI|Add an API key/i);
  const id = page.url().split('#ai-creative-chat/')[1];
  expect(id).toMatch(/^[0-9a-f]+$/);
  await page.request.delete('/api/chat/conversations/' + id, { headers });
});
