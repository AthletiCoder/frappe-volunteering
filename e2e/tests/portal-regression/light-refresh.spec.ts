import { expect, test } from '@playwright/test';
import { loginViaAPI } from '../../helpers/auth';
import { PERSONAS } from '../../helpers/personas';

test.beforeEach(({ baseURL }) => {
  if (!baseURL || !['127.0.0.1', 'localhost'].includes(new URL(baseURL).hostname) || new URL(baseURL).port !== '8002') {
    throw new Error('Use the isolated local regression site for design checks.');
  }
});

for (const width of [320, 390, 1440]) {
  test.describe(`${width}px refreshed portal shell`, () => {
    test.use({ viewport: { width, height: 960 } });
    test('brand, keyboard search and account navigation remain usable', async ({ page }) => {
      const errors: string[] = [];
      page.on('pageerror', error => errors.push(error.message));
      await loginViaAPI(page.request, PERSONAS.employee.email, PERSONAS.employee.password);
      await page.goto('/volunteering/home');
      await expect(page.getByRole('heading', { name: 'Your active projects', exact: true })).toBeVisible();
      const logo = page.locator(width < 1024 ? 'header img' : '.portal-sidebar img').first();
      await expect(logo).toBeVisible();
      await expect.poll(() => logo.evaluate((img: HTMLImageElement) => img.complete && img.naturalWidth > 0)).toBe(true);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      await page.getByRole('button', { name: width < 640 ? 'Search' : /^Search pages and actions/, exact: width < 640 }).click();
      const search = page.getByRole('dialog', { name: 'Search pages and actions', exact: true });
      const input = search.getByRole('searchbox', { name: 'Search your pages and actions', exact: true });
      await expect(input).toBeFocused();
      await input.fill('Previous work logs');
      await expect(search.getByRole('link', { name: /Previous work logs/ })).toHaveCount(1);
      await input.press('Enter');
      await expect(page).toHaveURL(/\/volunteering\/work-logs$/);
      await expect(page.getByRole('heading', { name: 'My work log', exact: true })).toBeVisible();
      if (width < 1024) {
        await page.getByRole('button', { name: 'Open menu', exact: true }).click();
        const drawer = page.getByRole('complementary', { name: 'Mobile menu', exact: true });
        await expect(drawer.getByRole('button', { name: 'Logout', exact: true })).toBeVisible();
        await drawer.getByRole('button', { name: 'Close menu', exact: true }).click();
        await expect(drawer).toHaveCount(0);
      } else {
        await expect(page.getByRole('button', { name: 'Logout', exact: true })).toBeVisible();
      }
      expect(errors).toEqual([]);
    });
  });
}
