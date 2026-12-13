import { expect, type Page } from '@playwright/test';

/** Open a Studio tool by its visible name through the command palette (exact names are listed first). */
export async function openTool(page: Page, name: string) {
  const search = page.getByRole('searchbox', { name: 'Search commands' });
  // The shortcut listener attaches after the first render and navigation closes the palette, so retry the whole step.
  await expect(async () => {
    if (!await search.isVisible()) await page.keyboard.press('Control+K');
    await search.fill(name, { timeout: 2_000 });
    await search.press('Enter', { timeout: 2_000 });
    await expect(search).toBeHidden({ timeout: 2_000 });
  }).toPass({ timeout: 20_000 });
}
