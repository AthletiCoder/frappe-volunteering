import { expect, test } from '@playwright/test';
import { AdvancesPage } from '../../pages/advances.page';
import {
	cleanupEmployeeAdvances,
	cleanupExpenseClaimsForProject,
	e2eCall,
	getCast,
} from '../../helpers/e2e-api';
import {
	seedApproveExpenseClaim,
	seedEscalateExpenseClaim,
	seedManagerFloatClaim,
	setupManagerPaidAdvance,
} from '../../helpers/manager-float-fixtures';
import { PERSONAS, personaStorage } from '../../helpers/personas';
import { getE2eProject } from '../../helpers/ui-fixtures';
import { ExpenseClaimFormPage } from '../../pages/desk/expense-claim.page';
import { callMethod } from '../../helpers/frappe';

test.describe('Manager float reimbursement @accounts @ui', () => {
	test.describe.configure({ mode: 'serial' });

	// API fixtures use admin persona via fetch — default project storageState.
	test('AC-MFL-001 @regression @critical: Out of Pocket settles with the firm, not manager float', async ({
		request,
	}) => {
		test.setTimeout(120_000);
		const project = await getE2eProject(request);
		await cleanupExpenseClaimsForProject(request, project);

		const claim = await seedManagerFloatClaim(request, {
			amount: 1500,
			reimbursementSource: 'Out of Pocket',
		});
		expect(claim.reimbursement_source).toBe('Out of Pocket');

		const approved = await seedApproveExpenseClaim(request, claim.name, {
			budgetOverrideReason: 'E2E firm reimbursement approval.',
		});

		expect(approved.workflow_state).toBe('Pending Accounts Classification');
		expect(approved.manager_float_advance || '').toBeFalsy();
		expect(Number(approved.total_amount_reimbursed || 0)).toBe(0);
	});

	test('AC-MFL-002 @regression @critical: Manager Advance classification settles from manager paid advance', async ({
		request,
	}) => {
		test.setTimeout(180_000);
		const cast = await getCast(request, 'employee');
		const mgrEmp = cast.manager.employee!;
		const project = await getE2eProject(request);
		await cleanupExpenseClaimsForProject(request, project);
		const advanceName = await setupManagerPaidAdvance(request, 5000);

		const claim = await seedManagerFloatClaim(request, {
			amount: 1500,
			reimbursementSource: 'Manager Advance',
		});
		expect(claim.manager_float_holder).toBe(mgrEmp);

		const approved = await seedApproveExpenseClaim(request, claim.name, {
			budgetOverrideReason: 'E2E manager float approval.',
		});
		expect(approved.workflow_state).toBe('Pending Accounts Classification');

		const workItem = await callMethod<{
			classification: {
				accounts: Array<{ value: string }>;
				items: Array<{ expense_detail: string; required_amount: number; suggested_accounts: string[] }>;
			};
		}>(
			request,
			'volunteering.volunteering.expense_claim_workflow_portal.get_expense_claim_work_item',
			{ name: claim.name },
			'accounts',
		);
		const account = workItem.classification.items[0]?.suggested_accounts?.[0]
			|| workItem.classification.accounts[0]?.value;
		expect(account).toBeTruthy();
		const classified = await callMethod<{ workflow_state: string }>(
			request,
			'volunteering.volunteering.expense_claim_workflow_portal.classify_expense_claim_accounts',
			{
				name: claim.name,
				allocations: workItem.classification.items.map((item) => ({
					expense_detail: item.expense_detail,
					allocations: [{ expense_account: account, amount: item.required_amount }],
				})),
			},
			'accounts',
		);
		expect(classified.workflow_state).toBe('Approved');

		const claimedAmount = await e2eCall<number>(
			request,
			'get_doc_field',
			{ doctype: 'Employee Advance', name: advanceName, field: 'claimed_amount' },
			'admin',
		);

		expect(await e2eCall(request, 'get_doc_field', {
			doctype: 'Expense Claim', name: claim.name, field: 'manager_float_advance',
		})).toBe(advanceName);
		expect(Number(await e2eCall(request, 'get_doc_field', {
			doctype: 'Expense Claim', name: claim.name, field: 'total_amount_reimbursed',
		}))).toBe(1500);
		expect(Number(claimedAmount)).toBe(1500);
	});

	test('AC-MFL-006 @regression: Manager Advance blocked when employee has own paid advance', async ({
		request,
	}) => {
		test.setTimeout(120_000);
		const cast = await getCast(request, 'employee');
		const empEmp = cast.employee.employee!;
		const project = await getE2eProject(request);
		await cleanupEmployeeAdvances(request, empEmp);
		await cleanupExpenseClaimsForProject(request, project);
		await setupManagerPaidAdvance(request, 5000);

		await e2eCall(
			request,
			'seed_employee_paid_advance',
			{ employee: empEmp, paid_amount: 1500 },
			'admin',
		);

		const result = await e2eCall<{ ok: boolean; error?: string }>(
			request,
			'try_seed_expense_claim',
			{
				employee: empEmp,
				amount: 1200,
				reimbursement_source: 'Manager Advance',
				submit: 0,
			},
			'admin',
		);

		expect(result.ok).toBe(false);
		expect(result.error || '').toMatch(/Get Advances|unsettled Employee Advance/i);
	});

	test('AC-MFL-007 @regression: Manager Advance allowed when own advance is fully settled', async ({
		request,
	}) => {
		test.setTimeout(120_000);
		const cast = await getCast(request, 'employee');
		const empEmp = cast.employee.employee!;
		const project = await getE2eProject(request);
		await cleanupEmployeeAdvances(request, empEmp);
		await cleanupExpenseClaimsForProject(request, project);
		await setupManagerPaidAdvance(request, 5000);

		const ownAdvance = await e2eCall<{ name: string }>(
			request,
			'seed_employee_paid_advance',
			{ employee: empEmp, paid_amount: 1500 },
			'admin',
		);
		await e2eCall(
			request,
			'set_advance_settlement',
			{
				name: ownAdvance.name,
				paid_amount: 1500,
				claimed_amount: 1500,
				status: 'Claimed',
			},
			'admin',
		);

		const result = await e2eCall<{ ok: boolean; data?: { reimbursement_source?: string } }>(
			request,
			'try_seed_expense_claim',
			{
				employee: empEmp,
				amount: 1200,
				reimbursement_source: 'Manager Advance',
				submit: 0,
			},
			'admin',
		);

		expect(result.ok).toBe(true);
		expect(result.data?.reimbursement_source).toBe('Manager Advance');
	});

	test.describe('as employee', () => {
		test.use({ storageState: personaStorage('employee') });

		test('AC-MFL-004 @regression: New claims only offer personal funds and the employee’s own advances', async ({
			page,
			request,
		}) => {
			const cast = await getCast(request, 'employee');
			await cleanupEmployeeAdvances(request, cast.employee.employee!);
			await setupManagerPaidAdvance(request, 5000);

			const advances = new AdvancesPage(page);
			await advances.goto();
			await advances.expectLoaded();
			await expect(advances.managerFloatPanelHeading()).toHaveCount(0);
			await expect(advances.managerFloatClaimLink()).toHaveCount(0);
			await page.goto('/volunteering/expense-claim?reimbursement_source=MANAGER_ADVANCE');
			await expect(page.getByRole('button', { name: /Paid personally/ })).toHaveAttribute('aria-pressed', 'true');
			await expect(page.getByRole('button', { name: /Against my advance/ })).toBeVisible();
			await expect(page.getByRole('button', { name: /Against manager/ })).toHaveCount(0);
		});
	});

	test.describe('as manager', () => {
		test.use({ storageState: personaStorage('manager') });

		test('AC-MFL-003 @regression @critical: Manager without float blocks Approve and allows Escalate', async ({
			page,
			request,
		}) => {
			test.setTimeout(300_000);
			const cast = await getCast(request, 'manager');
			const mgrEmp = cast.manager.employee!;
			const project = await getE2eProject(request);
			await cleanupEmployeeAdvances(request, mgrEmp);
			await cleanupExpenseClaimsForProject(request, project);

			const claim = await seedManagerFloatClaim(request, {
				amount: 1200,
				reimbursementSource: 'Manager Advance',
			});

			const flags = await e2eCall<{
				can_approve: boolean;
				can_escalate: boolean;
				manager_float_blocked?: boolean;
			}>(
				request,
				'get_approver_flags',
				{ doctype: 'Expense Claim', name: claim.name },
				'manager',
			);
			expect(flags.can_approve).toBe(false);
			expect(flags.can_escalate).toBe(true);
			expect(flags.manager_float_blocked).toBe(true);

			const mgrClaim = new ExpenseClaimFormPage(page);
			await mgrClaim.open(claim.name);
			await mgrClaim.expectApproveNotVisible();

			const escalated = await seedEscalateExpenseClaim(
				request,
				claim.name,
				'Manager has no paid advance float.',
			);
			expect(escalated.pending_approver).toBe(PERSONAS.director.email);
			expect(escalated.workflow_state).toBe('Pending Approval');

			const pendingApprover = await e2eCall<string>(
				request,
				'get_doc_field',
				{ doctype: 'Expense Claim', name: claim.name, field: 'pending_approver' },
				'admin',
			);
			const workflowState = await e2eCall<string>(
				request,
				'get_doc_field',
				{ doctype: 'Expense Claim', name: claim.name, field: 'workflow_state' },
				'admin',
			);
			expect(pendingApprover).toBe(PERSONAS.director.email);
			expect(workflowState).toBe('Pending Approval');
		});

		test('AC-MFL-005 @regression: Advance Portal lists pending team manager-float request', async ({
			page,
			request,
		}) => {
			test.setTimeout(180_000);
			const project = await getE2eProject(request);
			await setupManagerPaidAdvance(request, 5000);
			await cleanupExpenseClaimsForProject(request, project);

			const claim = await seedManagerFloatClaim(request, {
				amount: 900,
				reimbursementSource: 'Manager Advance',
			});

			const advances = new AdvancesPage(page);
			await advances.goto();
			await advances.expectLoaded();
			await advances.waitForTeamRequestsLoaded();
			await expect(advances.teamFloatRequestsHeading()).toBeVisible();
			await expect(advances.teamFloatRequestRow(claim.name)).toBeVisible();
			await expect(advances.teamFloatRequestStatus(claim.name)).toHaveText('Can fund');
		});
	});
});
