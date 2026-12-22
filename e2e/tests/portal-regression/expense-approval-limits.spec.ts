import { expect, test } from '@playwright/test';
import { loginViaAPI } from '../../helpers/auth';
import { PERSONAS } from '../../helpers/personas';
import { portalCall, qaReceipt, requireLocalRegression } from '../../helpers/portal-regression';

const API = 'volunteering.volunteering.expense_approval_limits_portal.';

test('HR Manager changes expense and advance approval limits and saves private supporting proof', async ({ page, browser, baseURL }) => {
  requireLocalRegression(baseURL);
  const employee = await browser.newContext({ baseURL });
  try {
    await loginViaAPI(page.request, PERSONAS.hr.email, PERSONAS.hr.password);
    await page.goto('/volunteering/home');
    await page.locator('nav[aria-label="Sections"] summary').filter({ hasText: 'HR management' }).click();
    await page.getByRole('link', { name: 'HR setup', exact: true }).first().click();
    await page.getByRole('tab', { name: 'Expense limits', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Limits by employee grade', exact: true })).toBeVisible();
    const input = page.getByRole('spinbutton', { name: 'Manager Expense Claim limit', exact: true });
    const advance = page.getByRole('spinbutton', { name: 'Manager advance approval limit', exact: true });
    const delegation = page.getByRole('checkbox', { name: 'Manager can approve claims filed for others', exact: true });
    await expect(input).toBeVisible();
    const original = await input.inputValue();
    const originalAdvance = await advance.inputValue();
    const wasEnabled = await delegation.isChecked();
    const updated = Number(original) + 125;
    const updatedAdvance = Number(originalAdvance) + 250;
    const suffix = Date.now();
    const proof = { ...qaReceipt(`HR approval authority ${suffix}`), name: `approval-note-${suffix}.pdf` };
    try {
      await input.fill(String(updated));
      await advance.fill(String(updatedAdvance));
      await delegation.setChecked(!wasEnabled);
      await page.getByLabel('Supporting documents (optional)', { exact: true }).setInputFiles(proof);
      await page.getByRole('button', { name: 'Save approval limits', exact: true }).click();
      await expect(page.getByRole('status')).toContainText('Approval limits saved.');
      await page.reload();
      await expect(input).toHaveValue(String(updated));
      await expect(advance).toHaveValue(String(updatedAdvance));
      expect(await delegation.isChecked()).toBe(!wasEnabled);
      await expect(page.getByText(`${wasEnabled ? 'Disabled' : 'Enabled'} approval of claims filed for others`, { exact: true }).first()).toBeVisible();
      const link = page.getByRole('link', { name: proof.name, exact: true });
      await expect(link).toBeVisible();
      await expect(page.locator('li').filter({ has: link }).filter({ hasText: 'Advance approval limit changed' }).last()).toBeVisible();
      const url = (await link.getAttribute('href'))!;
      expect(url).toMatch(/^\/private\/files\//);
      const download = await page.request.get(url);
      expect(download.status()).toBe(200);
      expect(await download.body()).toEqual(proof.buffer);

      await loginViaAPI(employee.request, PERSONAS.employee.email, PERSONAS.employee.password);
      const denied = await employee.request.get(url);
      expect([403, 404]).toContain(denied.status());
    } finally {
      const current = await portalCall(page, API + 'get_expense_approval_limits');
      const rows = current.rows.map((row: { grade: string; expense_claim_limit: number; allow_delegated_claim_approval: boolean }) =>
        row.grade === 'Manager' ? { ...row, expense_claim_limit: Number(original), allow_delegated_claim_approval: wasEnabled } : row,
      );
      await portalCall(page, API + 'save_expense_approval_limits', {
        rows, advance_limits: { Manager: Number(originalAdvance) }, expected_modified: current.modified,
      });
    }
  } finally {
    await employee.close();
  }
});
