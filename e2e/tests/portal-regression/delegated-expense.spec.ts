import { expect, test } from '@playwright/test';
import { loginViaAPI } from '../../helpers/auth';
import { PERSONAS } from '../../helpers/personas';
import { portalCall, qaReceipt, requireLocalRegression } from '../../helpers/portal-regression';

const API = 'volunteering.volunteering.expense_claim_portal.';
const WORKFLOW_API = 'volunteering.volunteering.expense_claim_workflow_portal.';

test('An Expense Claim Filer files for an employee without Accounts or HR access', async ({ page, browser, baseURL }) => {
  requireLocalRegression(baseURL);
  if (new URL(baseURL!).port !== '8002') throw new Error('Use the isolated expense regression site on port 8002.');
  const employeeContext = await browser.newContext({ baseURL });
  try {
    const employee = await employeeContext.newPage();
    await loginViaAPI(employee.request, PERSONAS.employee.email, PERSONAS.employee.password);
    await employee.goto('/volunteering/home');
    await expect(employee.getByRole('heading', { name: 'Your active projects', exact: true })).toBeVisible();
    await expect(employee.getByRole('link', { name: 'File a claim for another employee', exact: true })).toHaveCount(0);
    await employee.goto('/volunteering/expense-claim');
    await expect(employee.getByRole('combobox', { name: 'Project *', exact: true })).toBeVisible();
    await expect(employee.getByRole('button', { name: 'Another employee', exact: true })).toHaveCount(0);
    const claimant = await portalCall(employee, API + 'get_expense_claim_form');
    expect(claimant.projects.length).toBeGreaterThan(0);

    await page.setViewportSize({ width: 390, height: 844 });
    await loginViaAPI(page.request, PERSONAS.expense_filer.email, PERSONAS.expense_filer.password);
    await page.goto('/volunteering/home');
    const filer = await portalCall(page, API + 'get_expense_claim_form');
    const sharedProjects = claimant.projects.filter((project: { value: string }) =>
      filer.projects.some((row: { value: string }) => row.value === project.value),
    );
    expect(sharedProjects.length).toBeGreaterThan(0);
    await page.getByRole('link', { name: 'File a claim for another employee', exact: true }).click();
    await expect(page.getByRole('combobox', { name: 'Employee to reimburse *', exact: true })).toBeVisible();
    await expect(page.getByRole('combobox', { name: 'Project *', exact: true })).toBeDisabled();
    await page.getByRole('link', { name: 'Submit multiple invoices', exact: true }).click();
    await expect(page.getByRole('combobox', { name: 'Employee to reimburse *', exact: true })).toBeVisible();
    await page.getByRole('link', { name: 'Single invoice form', exact: true }).click();
    const picker = page.getByRole('combobox', { name: 'Employee to reimburse *', exact: true });
    await picker.fill(claimant.employee);
    await picker.press('Enter');
    await expect(page.getByText(`${claimant.employee_name} paid personally and will be reimbursed after approval.`, { exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
    const projectInput = page.getByRole('combobox', { name: 'Project *', exact: true });
    expect(await projectInput.locator('option').evaluateAll(rows => rows.map(row => (row as HTMLOptionElement).value).filter(Boolean))).toEqual(
      sharedProjects.map((row: { value: string }) => row.value),
    );
    await projectInput.selectOption(sharedProjects[0].value);
    await page.getByRole('combobox', { name: 'Project expense category *', exact: true }).click();
    await page.getByRole('listbox', { name: 'Project expense category *', exact: true }).getByRole('option').first().click();
    const suffix = Date.now();
    await page.getByLabel('Supplier / payee').fill('QA only stationery');
    await page.getByLabel('Receipt / invoice number').fill(`DELEGATED-${suffix}`);
    await page.getByLabel('Description and business purpose *').fill(`QA only delegated expense ${suffix}`);
    await page.getByLabel(/Amount \(/).fill('480');
    await page.getByLabel('Receipt evidence *').setInputFiles(qaReceipt(`Delegated claim ${suffix}`));
    await page.getByRole('button', { name: 'Submit for receipt review', exact: true }).click();

    await expect(page.getByRole('heading', { name: 'Sent for receipt review', exact: true })).toBeVisible();
    await expect(page.getByText(`Filed for ${claimant.employee_name}.`, { exact: true })).toBeVisible();
    await page.getByRole('link', { name: 'Track this claim' }).click();
    await expect(page).toHaveURL(/view=filed/);
    await expect(page.getByText(`Filed for ${claimant.employee_name}`, { exact: true })).toBeVisible();
    const claimNumber = new URL(page.url()).searchParams.get('claim')!;
    await expect(page.getByRole('button', { name: 'Withdraw claim', exact: true })).toHaveCount(0);
    const queue = await portalCall(page, WORKFLOW_API + 'get_expense_claim_work_queue');
    expect(queue.can_review_receipts).toBe(false);
    expect(queue.can_classify).toBe(false);
    expect(queue.can_reimburse).toBe(false);
    await page.getByRole('button', { name: 'Back to claims', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Claims filed for others', exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: new RegExp(claimNumber) })).toBeVisible();

    await employee.goto(`/volunteering/expense-claims?claim=${encodeURIComponent(claimNumber)}`);
    await expect(employee.getByRole('heading', { name: claimNumber, exact: true })).toBeVisible();
    const receipt = employee.getByRole('link', { name: 'View attached receipt', exact: true });
    await expect(receipt).toBeVisible();
    expect((await employee.request.get((await receipt.getAttribute('href'))!)).status()).toBe(200);
  } finally {
    await employeeContext.close();
  }
});

test('A Board of Directors claim goes to Accounts after independent receipt review', async ({ page, browser, baseURL }) => {
  requireLocalRegression(baseURL);
  const reviewer = await browser.newContext({ baseURL });
  try {
    await loginViaAPI(page.request, PERSONAS.chair.email, PERSONAS.chair.password);
    await page.goto('/volunteering/expense-claim');
    const defaults = await portalCall(page, API + 'get_expense_claim_form');
    expect(defaults.skips_manager_approval).toBe(true);
    const project = page.getByRole('combobox', { name: 'Project *', exact: true });
    await project.selectOption(defaults.projects[0].value);
    await expect(page.getByText('Then: Accounts classification', { exact: true })).toBeVisible();
    await page.getByRole('combobox', { name: 'Project expense category *', exact: true }).click();
    await page.getByRole('listbox', { name: 'Project expense category *', exact: true }).getByRole('option').first().click();
    const suffix = Date.now();
    await page.getByLabel('Description and business purpose *').fill(`QA Board expense ${suffix}`);
    await page.getByLabel(/Amount \(/).fill('500');
    await page.getByLabel('Receipt evidence *').setInputFiles(qaReceipt(`QA Board expense ${suffix}`));
    await page.getByRole('button', { name: 'Submit for receipt review', exact: true }).click();
    await expect(page.getByText('After independent receipt review, the claim goes to Accounts for classification.', { exact: true })).toBeVisible();
    await page.getByRole('link', { name: 'Track this claim' }).click();
    const name = new URL(page.url()).searchParams.get('claim');
    expect(name).toBeTruthy();
    const reviewerPage = await reviewer.newPage();
    await loginViaAPI(reviewerPage.request, PERSONAS.receipt_reviewer.email, PERSONAS.receipt_reviewer.password);
    await reviewerPage.goto('/volunteering/home');
    const verified = await portalCall(reviewerPage, WORKFLOW_API + 'review_expense_claim_receipts', { name, decision: 'verify' });
    expect(verified.workflow_state).toBe('Pending Accounts Classification');
    await page.reload();
    await expect(page.getByText('Waiting for Accounts to classify and post the claim', { exact: true })).toBeVisible();
  } finally {
    await reviewer.close();
  }
});
