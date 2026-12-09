import { expect, test } from '@playwright/test';
import { loginViaAPI } from '../../helpers/auth';
import { PERSONAS } from '../../helpers/personas';

test.beforeEach(({ baseURL }) => {
  const url = new URL(baseURL || 'http://invalid');
  if (!['localhost', '127.0.0.1'].includes(url.hostname) || url.port !== '8002') {
    throw new Error('Navigation regression requires the isolated local test site.');
  }
});

for (const width of [320, 390, 1440]) {
  test.describe(`${width}px intent navigation`, () => {
    test.use({ viewport: { width, height: 960 } });

    test('New offers employee requests, opens the form and leaves typing alone', async ({ page }) => {
      await loginViaAPI(page.request, PERSONAS.employee.email, PERSONAS.employee.password);
      await page.goto('/volunteering/home');
      await expect(page.getByRole('heading', { name: 'Your active projects', exact: true })).toBeVisible();
      await page.getByRole('button', { name: 'New', exact: true }).click();
      const sheet = page.getByRole('dialog', { name: 'Start something new', exact: true });
      await expect(sheet).toBeVisible();
      for (const label of ['Submit an expense', 'Prepare an invoice', 'Request an advance', 'Log work', 'Apply for leave']) {
        await expect(sheet.getByRole('link', { name: new RegExp('^' + label) })).toBeVisible();
      }
      await expect(sheet.getByRole('link', { name: 'Submit several invoices' })).toHaveCount(0);
      await expect(sheet.getByRole('link', { name: /Chart of Accounts|Manage users|Register donations/i })).toHaveCount(0);
      const bounds = await sheet.boundingBox();
      expect(bounds!.x).toBeGreaterThanOrEqual(0);
      expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(width + 1);
      await sheet.getByRole('link', { name: /^Submit an expense/ }).click();
      await expect(page).toHaveURL(/\/volunteering\/expense-claim$/);
      await expect(sheet).toHaveCount(0);
      const supplier = page.getByLabel('Supplier / payee', { exact: true });
      await supplier.fill('Indian Stationery');
      await supplier.press('n');
      await expect(sheet).toHaveCount(0);
      await expect(supplier).toHaveValue('Indian Stationeryn');
    });

    test('Records exposes personal histories without financial administration', async ({ page }) => {
      await loginViaAPI(page.request, PERSONAS.employee.email, PERSONAS.employee.password);
      await page.goto('/volunteering/home');
      await page.getByRole('link', { name: /^Work logs to fill/ }).click();
      await expect(page).toHaveURL(/\/volunteering\/work-logs$/);
      await expect(page.getByRole('heading', { name: 'My work log', exact: true })).toBeVisible();
      await page.goto('/volunteering/home');
      await page.getByRole('link', { name: 'Records', exact: true }).click();
      await expect(page).toHaveURL(/\/volunteering\/records$/);
      await page.reload();
      const records = page.getByRole('navigation', { name: 'Record kinds', exact: true });
      for (const label of ['Expense claims', 'Advances', 'Time and leave', 'Work logs']) {
        await expect(records.getByRole('link', { name: new RegExp('^' + label) })).toBeVisible();
      }
      await expect(records.locator('a[href^="/desk/"]')).toHaveCount(0);
      await expect(records.getByRole('link', { name: /Chart of Accounts|Fiscal years|Manage users/i })).toHaveCount(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      await records.getByRole('link', { name: /^Expense claims/ }).click();
      await expect(page.getByRole('heading', { name: 'My reimbursement claims', exact: true })).toBeVisible();
    });
  });
}
