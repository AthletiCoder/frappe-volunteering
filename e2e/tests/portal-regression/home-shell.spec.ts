import { expect, test } from '@playwright/test';
import { loginViaAPI } from '../../helpers/auth';
import { PERSONAS } from '../../helpers/personas';
import { requireLocalRegression, sidebarRoute } from '../../helpers/portal-regression';

test.beforeEach(({ baseURL }) => requireLocalRegression(baseURL));

test('Home search, own records and forced-light preferences remain available without exposing management', async ({ page }) => {
	await loginViaAPI(page.request, PERSONAS.employee.email, PERSONAS.employee.password);
	await page.goto('/volunteering/home');
	await expect(page.getByRole('heading', { name: 'Your active projects', exact: true })).toBeVisible();
	await page.getByRole('button', { name: /^Search pages and actions/ }).click();
	const dialog = page.getByRole('dialog', { name: 'Search pages and actions', exact: true });
	await dialog.getByRole('searchbox', { name: 'Search your pages and actions', exact: true }).fill('invoice');
	await expect(dialog.getByRole('link', { name: /Prepare an invoice/ })).toBeVisible();
	await expect(dialog.getByRole('link', { name: /System management|HR management|Chart of Accounts/i })).toHaveCount(0);
	await page.keyboard.press('Escape');
	await page.evaluate(() => localStorage.setItem('volunteering.theme', 'dark'));
	await page.reload();
	await expect(page.locator('html')).not.toHaveClass(/dark/);
	await expect.poll(() => page.evaluate(() => localStorage.getItem('volunteering.theme'))).toBe('light');
	await expect(page.getByRole('button', { name: 'Toggle colour theme' })).toHaveCount(0);
	const nav = page.getByRole('navigation', { name: 'Sections', exact: true });
	const records = nav.locator('details').filter({ has: page.locator('summary').filter({ hasText: 'Time & leave' }) });
	await records.locator('summary').click();
	for (const route of ['/volunteering/work-logs?new=1', '/volunteering/work-logs', '/volunteering/time-leave?type=WFH', '/volunteering/time-leave', '/volunteering/time-leave?type=Privilege%20Leave', '/volunteering/time-leave?type=Attendance%20Correction'])
		await expect(records.locator(`a[href="${route}"]`)).toBeVisible();
	await expect(records.locator('a[href^="/desk/"]')).toHaveCount(0);
});

for (const actor of ['manager', 'director', 'chair', 'unpaid', 'coordinator'] as const) {
	test(`${actor} Home retains every server-authorized action without role omissions`, async ({ page }) => {
		await loginViaAPI(page.request, PERSONAS[actor].email, PERSONAS[actor].password);
		const response = page.waitForResponse(response => response.url().includes('get_home_payload'));
		await page.goto('/volunteering/home');
		const data = (await (await response).json()).message;
		await expect(page.locator('main h1')).toHaveText(/^(Home|Your active projects)$/);
		const routes = Object.values(data.actions || {}).flatMap((actions: any) => actions.flatMap((action: any) => [action.route, action.list_route].filter(Boolean)));
		const sidebar = page.getByRole('navigation', { name: 'Sections', exact: true });
		for (const route of routes) await expect(sidebar.locator(`a[href="${sidebarRoute(route)}"]`)).toHaveCount(1);
		if (data.flags.show_member_projects) await expect(page.locator('main h1')).toHaveText('Your active projects');
	});
}

test('HR and Accounts Managers reach Payroll through HR management with role-specific controls', async ({ page }) => {
	for (const actor of ['hr', 'accounts'] as const) {
		await loginViaAPI(page.request, PERSONAS[actor].email, PERSONAS[actor].password);
		await page.goto('/volunteering/home');
		const sidebar = page.getByRole('navigation', { name: 'Sections', exact: true });
		await sidebar.locator('summary').filter({ hasText: 'HR management' }).click();
		await sidebar.getByRole('link', { name: 'Payroll', exact: true }).click();
		await expect(page.getByRole('heading', { name: 'Employee payroll setup' })).toBeVisible();
		if (actor === 'hr') {
			await page.getByRole('button', { name: 'Payroll rules' }).click();
			await expect(page.getByRole('checkbox', { name: 'Enable automatic Provident Fund', exact: true })).toBeVisible();
			await expect(page.getByRole('checkbox', { name: 'Enable automatic Professional Tax', exact: true })).toBeVisible();
			await expect(page.getByLabel('Employee PF rate (%)', { exact: true })).toBeVisible();
			await expect(page.getByLabel(/month.*leave/i)).toHaveCount(0);
			await page.goto('/volunteering/time-leave?view=policy');
			await expect(page.getByRole('heading', { name: 'HR policy', exact: true })).toBeVisible();
			await expect(page.getByLabel('Employee PF rate (%)', { exact: true })).toHaveCount(0);
		} else {
			await expect(page.getByRole('button', { name: 'Payroll rules' })).toHaveCount(0);
			await page.getByRole('button', { name: 'Ledger mappings' }).click();
			await expect(page.getByLabel('PF payable ledger', { exact: true })).toBeVisible();
		}
	}
});

test('HR employee directory groups paid and unpaid active employees and filters other statuses', async ({ page }) => {
	await loginViaAPI(page.request, PERSONAS.hr.email, PERSONAS.hr.password);
	const workspace = page.waitForResponse(response => response.url().endsWith('.get_hr_management_workspace'));
	await page.goto('/volunteering/hr-management');
	const { employees }: { employees: { status: string; is_unpaid: boolean }[] } = (await (await workspace).json()).message;
	const active = employees.filter(employee => employee.status === 'Active');
	const filter = page.getByRole('combobox', { name: 'Employee view', exact: true });
	await expect(filter).toHaveValue('Active');
	await expect(page.getByRole('heading', { name: /^Active (paid|unpaid) employees$/ })).toHaveText(['Active paid employees', 'Active unpaid employees']);
	await expect(page.getByRole('region', { name: 'Active paid employees', exact: true }).locator('.directory-card')).toHaveCount(active.filter(employee => !employee.is_unpaid).length);
	await expect(page.getByRole('region', { name: 'Active unpaid employees', exact: true }).locator('.directory-card')).toHaveCount(active.filter(employee => employee.is_unpaid).length);
	await filter.selectOption('Unpaid');
	await expect(page.getByRole('region', { name: 'Active paid employees', exact: true })).toHaveCount(0);
	await expect(page.getByRole('region', { name: 'Active unpaid employees', exact: true }).locator('.directory-card')).toHaveCount(active.filter(employee => employee.is_unpaid).length);
	await filter.selectOption('Left');
	await expect(page.locator('.directory-card')).toHaveCount(employees.filter(employee => employee.status === 'Left').length);
	await filter.selectOption('All');
	await expect(page.locator('.directory-card')).toHaveCount(employees.length);
	await page.getByRole('searchbox', { name: 'Find an employee', exact: true }).fill(PERSONAS.unpaid.email);
	await expect(page.locator('.directory-card')).toHaveCount(1);
});

test('Employees see payslips under Profile and cannot open the payroll workspace', async ({ page }) => {
	await loginViaAPI(page.request, PERSONAS.employee.email, PERSONAS.employee.password);
	await page.goto('/volunteering/profile');
	await expect(page.getByRole('heading', { name: 'My payslips', exact: true })).toBeVisible();
	const sidebar = page.getByRole('navigation', { name: 'Sections', exact: true });
	await expect(sidebar.getByRole('link', { name: 'Payroll', exact: true })).toHaveCount(0);
	await page.goto('/volunteering/hr-management/payroll');
	await expect(page.getByRole('alert')).toContainText('Only HR or Accounts Managers');
	await expect(page.getByLabel('Payroll employee', { exact: true })).toHaveCount(0);
});

test('Guest cannot retrieve employee, bank, finance or management API data', async ({ request }) => {
	for (const method of [
		'employee_profile.get_my_profile',
		'employee_profile.get_my_payroll',
		'hr_resources.get_payroll_workspace',
		'employee_bank_accounts.get_my_bank_account_summary',
		'chart_of_accounts_portal.get_chart_of_accounts',
		'people_management.get_system_management_workspace',
		'fiscal_year_portal.get_fiscal_year_workspace',
		'vendor_purchases.get_purchase_workspace',
	]) {
		const response = await request.post(`/api/method/volunteering.volunteering.${method}`, { data: {} });
		expect([401, 403], method).toContain(response.status());
	}
});
