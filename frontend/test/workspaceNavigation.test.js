import assert from "node:assert/strict";
import test from "node:test";
import { buildSidebarItems, homeFocus } from "../src/lib/workspaceNavigation.js";

const action = (id, group) => ({
	id,
	label: id,
	route: `/volunteering/${group}/${id}`,
	list_route: `/volunteering/${group}/${id}/history`,
	list_label: `${id} history`,
});

test("Collaboration appears only when authorized actions are supplied", () => {
	assert.equal(buildSidebarItems({ actions: {} }).some(item => item.id === "collaboration"), false);
	const group = buildSidebarItems({ actions: { collaboration: [
		{ id: "chat", label: "Chat & workspaces", route: "/volunteering/collaboration" },
		{ id: "collaboration_work", label: "My collaboration work", route: "/volunteering/collaboration?view=work" },
	] } }).find(item => item.id === "collaboration");
	assert.equal(group.label, "Collaboration");
	assert.deepEqual(group.children.map(item => item.href), ["/volunteering/collaboration", "/volunteering/collaboration?view=work"]);
});

test("employee Home keeps a small personal focus while sidebar retains all work options", () => {
	const payload = {
		flags: { show_member_projects: true, can_create_projects: true },
		nav: { projects: true, advances: true },
		actions: {
			projects: [action("create_project", "projects"), action("approved_projects", "projects"), action("my_project_requests", "projects")],
			money: [action("claim", "money"), action("advance", "money"), action("invoice_generator", "money"), action("invoice_expense_claim", "money"), action("bank_account", "money"), action("future_money_action", "money")],
			time: [action("log_work", "time"), action("wfh", "time"), action("leave", "time"), action("fix_attendance", "time")],
			organisation: [action("office_addresses", "organisation")],
		},
	};
	const items = buildSidebarItems(payload);
	const menuLinks = items.flatMap((item) => item.children || []).map((child) => child.href);
	for (const group of Object.values({ ...payload.actions, time: [] })) for (const row of group) {
		assert.ok(menuLinks.includes(row.route), `${row.id} is missing from menu`);
		assert.ok(menuLinks.includes(row.list_route), `${row.id} history is missing from menu`);
	}
	assert.deepEqual(items.filter((item) => item.children).map((item) => item.label), ["Projects", "Expenses & invoices", "Advances", "Organisation resources"]);
	const focus = homeFocus(payload);
	assert.deepEqual(focus.projectActions.map((row) => row.id), ["create_project", "my_project_requests"]);
	assert.deepEqual(focus.personalActions.map((row) => row.id), ["log_work", "leave"]);
	assert.ok(!focus.personalActions.some((row) => ["claim", "advance"].includes(row.id)));
});

test("approval history appears under the three request sections for approvers", () => {
	const links = buildSidebarItems({ flags: { show_approval_history: true } });
	for (const [group, kind] of [["expenses", "expenses"], ["advances", "advances"], ["purchasing", "purchases"]]) {
		assert.ok(links.find((item) => item.id === group).children.some(
			(link) => link.label === "Approved by me" && link.href === `/volunteering/approved-requests/${kind}`,
		));
	}
	assert.ok(!buildSidebarItems({}).flatMap((item) => item.children || []).some((link) => link.label === "Approved by me"));
});

test("combined management roles keep every permitted link but Home shows selected responsibilities", () => {
	const payload = {
		flags: { show_member_projects: false, can_create_projects: true },
		nav: { projects: true, budget_health: true, volunteering: true },
		actions: {
			projects: [action("create_project", "projects"), action("approved_projects", "projects"), action("my_project_requests", "projects"), action("review_project_proposals", "projects")],
			accounts: [action("advance_disbursement", "accounts"), action("advance_returns", "accounts"), action("donations", "accounts"), action("chart_of_accounts", "accounts"), action("expense_approval_limits", "accounts"), action("opening_balances", "accounts"), action("project_account_mapping", "accounts")],
			hr_management: [action("manage_employees", "hr")],
			system_management: [action("manage_users", "system")],
			team: [action("my_team", "team")],
			money: [action("claim", "money"), action("advance", "money")],
		},
		people: [{ route: "/desk/hr-report", label: "HR report" }],
		admin: [{ route: "/desk/accounting-settings", label: "Accounting settings" }],
		programs: { workspace_route: "/desk/volunteering", report_route: "/desk/event-report" },
	};
	const menuLinks = buildSidebarItems(payload).flatMap((item) => item.children || []).map((child) => child.href);
	for (const group of Object.values(payload.actions)) for (const row of group) assert.ok(menuLinks.includes({ manage_employees: "/volunteering/people", my_team: "/volunteering/people", expense_approval_limits: "/volunteering/hr-setup?tab=limits" }[row.id] || row.route), `${row.id} is missing`);
	for (const route of ["/volunteering/budget-health", "/desk/hr-report", "/desk/accounting-settings", "/desk/volunteering", "/desk/event-report"]) assert.ok(menuLinks.includes(route));
	assert.ok(menuLinks.includes("/volunteering/expense-claim-workflow?view=classification"));
	assert.ok(menuLinks.includes("/volunteering/expense-claim-workflow?view=reimbursement"));
	const focus = homeFocus(payload);
	assert.deepEqual(focus.roleActions.map((row) => row.id), ["manage_users", "manage_employees", "review_project_proposals", "classify_claims", "settle_claims", "advance_disbursement", "donations", "opening_balances", "my_team"]);
	assert.deepEqual(focus.personalActions, []);
	assert.ok(!focus.roleActions.some((row) => row.id === "chart_of_accounts"));
});

test("accounts users get settlement and read-only ledgers but not manager-only classification", () => {
	const payload = { actions: { accounts: [action("advance_disbursement", "accounts"), action("chart_of_accounts", "accounts")] } };
	const menuLinks = buildSidebarItems(payload)
		.flatMap((item) => item.children || []).map((child) => child.href);
	assert.ok(menuLinks.includes("/volunteering/expense-claim-workflow?view=reimbursement"));
	assert.ok(menuLinks.includes("/volunteering/accounts/chart_of_accounts"));
	assert.ok(!menuLinks.includes("/volunteering/expense-claim-workflow?view=classification"));
	assert.ok(!homeFocus(payload).roleActions.some((row) => row.id === "classify_claims"));
});

test("unassigned users see no role-specific links", () => {
	const items = buildSidebarItems({ actions: {}, nav: {}, waiting_count: 0 });
	assert.deepEqual(items.map((item) => item.label), ["Home", "Waiting"]);
	assert.deepEqual(homeFocus({ actions: {}, flags: {} }), { roleActions: [], projectActions: [], personalActions: [] });
});

test("vendor purchases have a dedicated Home menu section", () => {
	const items = buildSidebarItems({ actions: { purchasing: [
		{ id: "my_purchase_requests", label: "My purchase requests", route: "/volunteering/vendor-purchases" },
		{ id: "purchase_approvals", label: "Purchase approvals", route: "/volunteering/purchase-approvals" },
		{ id: "approved_purchases", label: "Approved purchases — Accounts", route: "/volunteering/purchase-accounts" },
	] } });
	const purchasing = items.find(item => item.id === "purchasing");
	assert.equal(purchasing.label, "Purchasing");
	assert.equal(purchasing.children[0].href, "/volunteering/vendor-purchases");
	assert.deepEqual(purchasing.children.map(row => row.label), ["My purchase requests", "Purchase approvals", "Approved purchases — Accounts"]);
	assert.deepEqual(purchasing.children.map(row => row.href), ["/volunteering/vendor-purchases", "/volunteering/purchase-approvals", "/volunteering/purchase-accounts"]);
});


test("app chat access alone preserves the ERP sidebar and Home focus", () => {
    const previous = { flags: { show_member_projects: true, can_create_projects: true },
        nav: { projects: true, advances: true }, actions: { projects: [action("create_project", "projects")],
            money: [action("claim", "money"), action("advance", "money")], time: [action("log_work", "time")] } };
    const appOnly = { ...previous, flags: { ...previous.flags, show_chat: false }, actions: { ...previous.actions, collaboration: [] } };
    assert.deepEqual(buildSidebarItems(appOnly), buildSidebarItems(previous));
    assert.deepEqual(homeFocus(appOnly), homeFocus(previous));
});

test("+ New and Records are built only from the person's permitted actions", async () => {
	const { buildNewActions, buildRecordKinds } = await import("../src/lib/workspaceNavigation.js");
	assert.deepEqual(buildNewActions({ actions: {} }), []);
	assert.deepEqual(buildRecordKinds({ actions: {} }), []);
	const payload = { actions: {
		money: [{ ...action("claim", "money"), pending: 3 }, action("advance", "money")],
		time: [action("log_work", "time"), { ...action("leave", "time"), list_route: "/volunteering/time-leave" }, { ...action("wfh", "time"), list_route: "/volunteering/time-leave" }],
		accounts: [action("donations", "accounts")],
	} };
	const groups = buildNewActions(payload);
	assert.deepEqual(groups.map((group) => group.title), ["Money", "Time"]);
	assert.deepEqual(groups[0].items.map((item) => item.id), ["claim", "advance"]);
	assert.ok(!groups.flatMap((group) => group.items).some((item) => item.id === "donations"));
	const kinds = buildRecordKinds(payload);
	assert.deepEqual(kinds.map((kind) => kind.id), ["claim", "advance", "leave", "log_work"]);
	assert.equal(kinds[0].open, 3);
	assert.equal(kinds[0].href, "/volunteering/money/claim/history");
	assert.ok(buildSidebarItems(payload).some((item) => item.to === "/records"));
});

const hrPayload = (nav = {}) => ({
	nav,
	actions: {
		// In the server's order, plus one action the menu does not know yet.
		hr_management: ["manage_employees", "employee_settings", "payroll", "hr_attendance", "leave_taken", "hr_policy", "employee_bank_details", "expense_approval_limits", "future_hr_action"].map((id) => ({ id, label: id, route: `/volunteering/hr/${id}` })),
		team: [...(nav.team ? ["my_team"] : []), "time_leave_review", "work_log_review"].map((id) => ({ id, label: id, route: `/volunteering/team/${id}` })),
	},
	people: ["regularization", "hr_accountability"].map((id) => ({ id, label: id, route: `/desk/${id}` })),
});

test("HR menu is grouped by task and opens one People and one Team time screen", () => {
	const items = buildSidebarItems(hrPayload());
	const sections = {};
	for (const link of items.find((item) => item.id === "hr").children) (sections[link.section] ||= []).push(link.label);
	assert.deepEqual(sections, {
		"": ["People", "Team time", "payroll", "HR setup"],
		More: ["future_hr_action"],
		"Older Desk pages": ["hr_accountability", "regularization"],
	});
	assert.equal(items.some((item) => item.id === "team"), false);
});

test("HR setup is listed once; Accounts Managers who only set limits find them under Accounts", () => {
	const hrefs = (payload, group) => (buildSidebarItems(payload).find((item) => item.id === group)?.children || []).map((link) => link.href);
	const both = hrPayload();
	both.actions.accounts = [action("expense_approval_limits", "accounts"), action("donations", "accounts")];
	assert.equal(hrefs(both, "hr").filter((href) => href === "/volunteering/hr-setup").length, 1);
	assert.equal(hrefs(both, "accounts").some((href) => href.startsWith("/volunteering/hr-setup")), false);
	assert.ok(hrefs(both, "accounts").includes("/volunteering/accounts/donations"));
	const accounts = { actions: { hr_management: [action("payroll", "hr")], accounts: both.actions.accounts } };
	assert.ok(hrefs(accounts, "accounts").includes("/volunteering/hr-setup?tab=limits"));
	assert.equal(hrefs(accounts, "hr").includes("/volunteering/hr-setup"), false);
	const system = { actions: { hr_management: [action("payroll", "hr")], system_management: [action("hr_policy", "system"), action("manage_users", "system")] } };
	assert.ok(hrefs(system, "hr").includes("/volunteering/hr-setup"));
	assert.equal(hrefs(system, "system").includes("/volunteering/system/hr_policy"), false);
});

test("People is listed once: with HR for HR staff, under My team for team leads", () => {
	const both = buildSidebarItems(hrPayload({ team: true }));
	assert.equal(both.some((item) => item.id === "team"), false);
	assert.equal(both.find((item) => item.id === "hr").children.filter((link) => link.href === "/volunteering/people").length, 1);
	assert.equal(both.find((item) => item.id === "hr").children.filter((link) => link.href === "/volunteering/team-time").length, 1);
	const lead = hrPayload({ team: true });
	lead.actions.hr_management = [];
	lead.people = [];
	const items = buildSidebarItems(lead);
	assert.deepEqual(items.find((item) => item.id === "team").children.map((link) => link.label), ["People", "Team time"]);
	assert.equal(items.some((item) => item.id === "hr"), false);
});

test("a payroll-only menu has no headings and does not gain HR reviews", () => {
	const payload = { nav: {}, actions: {
		hr_management: [{ id: "payroll", label: "Payroll", route: "/volunteering/hr-management/payroll" }],
		team: [{ id: "work_log_review", label: "Work log review", route: "/volunteering/work-logs?view=team" }],
	} };
	const items = buildSidebarItems(payload);
	assert.deepEqual(items.find((item) => item.id === "hr").children.map((link) => [link.label, link.section]), [["People", undefined], ["Payroll", undefined]]);
	assert.equal(items.find((item) => item.id === "team").children.length, 1);
});

test("work logs, leave, work from home and attendance fixes open one My time screen", () => {
	const time = [{ ...action("log_work", "time"), pending: 2 }, action("wfh", "time"), action("leave", "time"), action("fix_attendance", "time")];
	const items = buildSidebarItems({ actions: { time } });
	assert.deepEqual(items.filter((item) => item.label === "My time").map((item) => [item.to, item.badge]), [["/my-time", 2]]);
	assert.equal(items.some((item) => item.id === "time"), false);
	// A new kind of time action stays reachable until My time covers it.
	const later = buildSidebarItems({ actions: { time: [...time, action("future_time_action", "time")] } });
	assert.deepEqual(later.find((item) => item.id === "time").children.map((link) => link.href), ["/volunteering/time/future_time_action", "/volunteering/time/future_time_action/history"]);
	assert.equal(buildSidebarItems({ actions: {} }).some((item) => item.label === "My time"), false);
});

test("a Projects Manager finds Budget health beside the projects, others under Accounts", () => {
	const projects = [{ id: "review_project_proposals", label: "Review proposals", route: "/volunteering/project-proposals/review" }];
	const groups = (payload) =>
		buildSidebarItems(payload)
			.filter((item) => item.children?.some((child) => child.href === "/volunteering/budget-health"))
			.map((item) => item.id);
	const nav = { projects: true, budget_health: true };
	assert.deepEqual(groups({ nav, actions: { projects } }), ["projects"]);
	assert.deepEqual(groups({ nav, actions: {} }), ["accounts"]);
	assert.deepEqual(
		groups({ nav, actions: { projects, accounts: [{ id: "x", label: "X", route: "/volunteering/x" }] } }),
		["accounts"],
	);
});
