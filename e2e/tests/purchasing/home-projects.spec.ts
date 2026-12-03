import { expect, test } from '@playwright/test';

const project = {
	name: 'PROJ-HOME', project_name: 'Pune Community Kitchen', purpose: 'Provide meals to families in Pune.',
	status: 'Active', starts_on: '2026-10-01', ends_on: '2026-12-31',
	can_submit_expense: true, can_request_advance: true, can_place_purchase_order: true,
};

async function mockHome(page: any, persona: string, projects = [project]) {
	await page.route('**/api/method/**', async (route: any) => {
		const name = new URL(route.request().url()).pathname.split('.').pop();
		const args = route.request().postDataJSON() || {};
		const purchasing = [{ id: 'my_purchase_requests', label: 'My purchase requests', route: '/volunteering/vendor-purchases' }];
		if (persona === 'manager') purchasing.push({ id: 'purchase_approvals', label: 'Purchase approvals', route: '/volunteering/purchase-approvals' });
		if (persona === 'accounts manager') purchasing.push({ id: 'approved_purchases', label: 'Approved purchases — Accounts', route: '/volunteering/purchase-accounts' });
		const order = { name: 'PO-PROJECT', supplier_name: 'Demo Pune Supplier', project: project.name, project_name: project.project_name,
			workflow_state: 'Approved', grand_total: 1800, items: [], invoices: [], attachments: [], receipts: [], payments: [], actions: {} };
		let message: any = {};
		if (name === 'get_home_payload') message = {
			allowed: true, persona, full_name: 'Rahul Deshmukh', employee: 'EMP-HOME',
			flags: { show_member_projects: true }, member_projects: projects, nav: {}, actions: { purchasing },
			waiting: [], resume: [], waiting_count: 0,
		};
		if (name === 'get_purchase_workspace') message = {
			today: '2026-10-21', currency: 'INR', orders: args.project === project.name ? [order] : [],
			project_name: args.project === project.name ? project.project_name : null,
			projects: [{ value: 'PROJ-HOME', label: 'Pune Community Kitchen' }, { value: 'PROJ-OTHER', label: 'Another project' }],
			suppliers: [], items: [], warehouses: [], tax_templates: [], payment_accounts: [], expense_accounts: [], modes: [],
			capabilities: { create: true, accounts: false, manage_suppliers: false },
		};
		if (name === 'get_purchase') message = order;
		if (name === 'get_project') message = {
			...project, company: 'Sevamrita Foundation', operational_status: 'Active',
			attachments: [], revisions: [],
			capabilities: { can_view_financials: persona === 'accounts manager', can_review_spending: persona === 'accounts manager' },
		};
		if (name === 'get_spending') message = {
			claims: [{ name: 'CLAIM-PROJECT', employee_name: 'Arjun Sharma', claimed_amount: 350, posting_date: '2026-10-21', stage: 'Receipt review', pending_with: 'Receipt reviewers' }],
			orders: [{ ...order, stage: 'Pending Approval', pending_with: 'Vikram Rao · Board of Directors' }],
			ledger_budget: [{ expense_account: 'Kitchen Supplies - SF', is_budgeted: true, allocated: 5000, consumed: 1800, remaining: 3200 }],
		};
		if (name === 'get_expense_claim_work_item') message = {
			name: args.name, employee_name: 'Arjun Sharma', project_name: project.project_name,
			stage: 'Receipt review', pending_with: 'Receipt reviewers', claimed_amount: 350, access: {},
			expenses: [{ name: 'EXP-1', description: 'Kitchen groceries', category: 'Supplies', amount: 350 }],
		};
		if (name === 'get_purchase' && args.view === 'project-review') message = {
			...order, workflow_state: 'Pending Approval', stage: 'Pending Approval',
			pending_with: 'Vikram Rao · Board of Directors', status: 'Draft', currency: 'INR',
		};
		await route.fulfill({ json: { message } });
	});
}

for (const persona of ['employee', 'manager', 'projects manager', 'accounts manager', 'HR manager', 'director']) {
	test(`${persona} sees active projects first, opens details through the title, and places a project-linked order`, async ({ page }) => {
		await mockHome(page, persona);
		await page.goto('/volunteering/home');
		const section = page.locator('main section').first();
		await expect(section.getByRole('heading', { level: 1, name: 'Your active projects' })).toBeVisible();
		const card = section.locator('article').first();
		await expect(card.getByRole('heading', { name: project.project_name }).getByRole('link')).toHaveAttribute('href', /projects\?project=PROJ-HOME$/);
		await expect(card.getByRole('link', { name: 'View project', exact: true })).toHaveCount(0);
		for (const name of ['Submit an expense', 'Request an advance', 'Prepare an invoice', 'Place purchase order', 'View purchase orders']) await expect(card.getByRole('link', { name, exact: true })).toBeVisible();
		await card.getByRole('link', { name: 'Place purchase order', exact: true }).click();
		await expect(page).toHaveURL(/vendor-purchases\?new=1&project=PROJ-HOME$/);
		await expect(page.getByRole('combobox', { name: 'Project *', exact: true })).toHaveValue(project.project_name);
	});
}

test('project tiles and the purchase action fit mobile without hiding other actions', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await mockHome(page, 'accounts manager');
	await page.goto('/volunteering/home');
	await expect(page.getByRole('link', { name: 'Place purchase order', exact: true })).toBeVisible();
	await expect(page.getByRole('link', { name: 'View purchase orders', exact: true })).toBeVisible();
	expect(await page.locator('main').evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
	await page.screenshot({ path: 'output/qa/home-all-roles-projects-mobile.png', fullPage: true });
});

test('Accounts opens project purchases and keeps the project filter when switching views or returning from an order', async ({ page }) => {
	await mockHome(page, 'accounts manager');
	await page.goto('/volunteering/home');
	await page.getByRole('link', { name: 'View purchase orders', exact: true }).click();
	await expect(page).toHaveURL(/purchase-accounts\?project=PROJ-HOME$/);
	const filter = page.getByRole('region', { name: 'Project filter', exact: true });
	await expect(filter.getByRole('heading', { name: project.project_name })).toBeVisible();
	await page.getByRole('button', { name: /Demo Pune Supplier/ }).click();
	await expect(page.getByRole('heading', { name: 'PO-PROJECT', exact: true })).toBeVisible();
	await page.getByRole('button', { name: 'Approved purchases — Accounts', exact: true }).click();
	await expect(page).toHaveURL(/purchase-accounts\?project=PROJ-HOME$/);
	await filter.getByRole('link', { name: 'My purchase requests', exact: true }).click();
	await expect(page).toHaveURL(/vendor-purchases\?project=PROJ-HOME$/);
	await filter.getByRole('link', { name: 'Clear project filter', exact: true }).click();
	await expect(page).toHaveURL(/vendor-purchases$/);
	await expect(filter).toHaveCount(0);
});

test('board-level employees can view their project title while existing purchase restrictions remain', async ({ page }) => {
	await mockHome(page, 'admin', [{ ...project, can_place_purchase_order: false }]);
	await page.goto('/volunteering/home');
	await expect(page.getByRole('heading', { name: project.project_name }).getByRole('link')).toBeVisible();
	await expect(page.getByRole('button', { name: 'Place purchase order', exact: true })).toBeDisabled();
	await expect(page.getByRole('link', { name: 'Place purchase order', exact: true })).toHaveCount(0);
	await expect(page.getByRole('link', { name: 'View purchase orders', exact: true })).toBeVisible();
});

test('a person with no active member projects still gets the section and all-projects link', async ({ page }) => {
	await mockHome(page, 'accounts manager', []);
	await page.goto('/volunteering/home');
	await expect(page.getByRole('heading', { name: 'Your active projects', exact: true })).toBeVisible();
	await expect(page.getByRole('link', { name: 'Open all projects', exact: true })).toHaveAttribute('href', /projects\?view=approved$/);
	await expect(page.getByText('No active projects list you as a member right now.', { exact: false })).toBeVisible();
	await expect(page.getByRole('link', { name: 'Place purchase order', exact: true })).toHaveCount(0);
});

test('a forged or no-longer-eligible project URL is not preselected in a new purchase', async ({ page }) => {
	await mockHome(page, 'employee');
	await page.goto('/volunteering/vendor-purchases?new=1&project=PROJ-NOT-A-MEMBER');
	await expect(page.getByRole('combobox', { name: 'Project *', exact: true })).toHaveValue('');
});

test('Accounts Manager opens project claims and orders outside the action queues', async ({ page }) => {
	await mockHome(page, 'accounts manager');
	await page.goto('/volunteering/projects?project=PROJ-HOME');
	const spending = page.getByRole('region', { name: 'Project spending register' });
	await expect(spending.getByText('With Receipt reviewers')).toBeVisible();
	await spending.getByRole('link', { name: /CLAIM-PROJECT/ }).click();
	await expect(page.getByRole('heading', { name: 'CLAIM-PROJECT', exact: true })).toBeVisible();
	await expect(page.getByText('Kitchen groceries', { exact: true })).toBeVisible();
	await expect(page.getByText('Receipt reviewers', { exact: true })).toBeVisible();
	await expect(page.getByRole('button', { name: 'Verify receipts', exact: true })).toHaveCount(0);

	await page.getByRole('link', { name: 'Back to project spending' }).click();
	await spending.getByRole('button', { name: /Purchase orders/ }).click();
	await expect(spending.getByText('With Vikram Rao · Board of Directors')).toBeVisible();
	await spending.getByRole('link', { name: /PO-PROJECT/ }).click();
	await expect(page.getByRole('heading', { name: 'PO-PROJECT', exact: true })).toBeVisible();
	await expect(page.getByText('With Vikram Rao · Board of Directors')).toBeVisible();
	await expect(page.getByRole('button', { name: 'Approve purchase order', exact: true })).toHaveCount(0);

	await page.getByRole('link', { name: 'Back to project spending' }).click();
	await expect(spending.getByRole('button', { name: /Purchase orders/ })).toHaveAttribute('aria-pressed', 'true');
	await spending.getByRole('button', { name: /Ledger budget/ }).click();
	await expect(spending.getByRole('rowheader', { name: 'Kitchen Supplies - SF' })).toBeVisible();
});
