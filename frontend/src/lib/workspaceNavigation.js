// Keep navigation based on the server's permission-filtered Home payload.
// The sidebar is the complete action catalogue; Home only highlights likely starts.
const ACTION_ICONS = {
	chat: "chat", collaboration_work: "calendar-check",
	create_project: "document-plus", approved_projects: "folder-check", my_project_requests: "document-history",
	review_project_proposals: "clipboard-check", claim: "receipt", invoice_generator: "invoice",
	invoice_expense_claim: "invoice-claim", advance: "coins", bank_account: "bank",
	log_work: "clock", wfh: "home", leave: "calendar-away", fix_attendance: "calendar-check",
	my_team: "people", donations: "coins", chart_of_accounts: "chart", opening_balances: "bank",
	legacy_transactions: "document-history", salary_payments: "money-out",
	project_account_mapping: "folder", manage_employees: "user-plus", manage_users: "user-shield",
	payroll: "wallet", hr_setup: "clipboard-check", leave_taken: "calendar-away", hr_attendance: "calendar-check",
	fiscal_years: "calendar-check", payment_setup: "wallet",
	employee_bank_details: "bank", time_leave_review: "calendar-away", work_log_review: "clock",
	people: "people", team_time: "clock", hr_accountability: "people", regularization: "people",
	vendor_purchases: "invoice",
	my_purchase_requests: "invoice", purchase_approvals: "clipboard-check", approved_purchases: "wallet",
};

// HR's menu in the order the work comes up: people first, setup last. The main screens
// need no heading. Anything not listed here still appears, under "More".
const HR_SECTIONS = [
	["", ["people", "team_time", "payroll", "hr_setup"]],
	["More", null],
	["Older Desk pages", ["hr_accountability", "regularization"]],
];
// One screen replaces these. The server still sends them because the Android app opens its own screen for each.
const TEAM_TIME_PARTS = ["time_leave_review", "work_log_review", "hr_attendance"];
const TEAM_TIME = { id: "team_time", label: "Team time", route: "/volunteering/team-time" };
const isTeamTimePart = (action) => TEAM_TIME_PARTS.includes(action.id);
// One page per employee replaces these. Salary setup is a tab there too, so anyone with Payroll has People.
const PEOPLE_PARTS = ["manage_employees", "employee_bank_details", "leave_taken", "my_team"];
const PEOPLE = { id: "people", label: "People", route: "/volunteering/people" };
const isPeoplePart = (action) => PEOPLE_PARTS.includes(action.id);
// The organisation's lists, rules and limits are one screen too. Someone who sets only the limits,
// an Accounts Manager, keeps that link under Accounts.
const SETUP_PARTS = ["employee_settings", "hr_policy", "expense_approval_limits"];
const HR_SETUP = { id: "hr_setup", label: "HR setup", route: "/volunteering/hr-setup" };
const isSetupPart = (action) => SETUP_PARTS.includes(action.id);
// The person's own work logs, leave, work from home and attendance fixes are likewise one screen.
const MY_TIME_PARTS = ["log_work", "wfh", "leave", "fix_attendance"];
const isMyTimePart = (action) => MY_TIME_PARTS.includes(action.id);

function hrLinks(actions) {
	const placed = new Set(HR_SECTIONS.flatMap(([, ids]) => ids || []));
	const sections = HR_SECTIONS.map(([section, ids]) => [
		section,
		ids ? ids.flatMap((id) => actions.filter((action) => action.id === id)) : actions.filter((action) => !placed.has(action.id)),
	]).filter(([, rows]) => rows.length);
	// A single section needs no heading.
	return sections.flatMap(([section, rows]) => actionLinks(rows).map((link) => (sections.length > 1 ? { ...link, section } : link)));
}

function actionLinks(actions, ids) {
	const selected = ids ? actions.filter((action) => ids.includes(action.id)) : actions;
	return selected.flatMap((action) => [
		{
			href: action.route,
			label: action.label,
			icon: ACTION_ICONS[action.id] || "arrow-right",
			...(!action.list_route && action.pending ? { badge: action.pending } : {}),
		},
		...(action.list_route ? [{ href: action.list_route, label: action.list_label, icon: "document-history", badge: action.pending || 0 }] : []),
	]);
}

function addGroup(items, id, label, icon, children) {
	const unique = [...new Map(children.filter((child) => child.href).map((child) => [child.href, child])).values()];
	if (unique.length) items.push({ id, label, icon, children: unique });
}

export function projectPurchaseLinks(payload, project) {
	const actions = payload?.actions?.purchasing || [];
	return ["approved_purchases", "purchase_approvals", "my_purchase_requests"].flatMap((id) => {
		const action = actions.find((entry) => entry.id === id && entry.route);
		if (!action) return [];
		return [{
			label: action.label,
			to: { path: action.route.replace(/^\/volunteering/, ""), query: { project } },
		}];
	});
}

// Intent first: the places people go every day sit at the top; role
// workspaces follow; the full module catalogue stays one click away under
// "Browse everything" so every permitted action remains in the sidebar.
export function buildSidebarItems(payload) {
	const actions = payload?.actions || {};
	const nav = payload?.nav || {};
	const money = actions.money || [];
	const items = [
		{ to: "/home", label: "Home", icon: "home" },
		{ to: "/todos", label: "Waiting", icon: "check", badge: payload?.waiting_count || 0 },
	];
	const time = actions.time || [];
	if (time.some(isMyTimePart)) items.push({ to: "/my-time", label: "My time", icon: "clock", badge: time.find((action) => action.id === "log_work")?.pending || 0 });
	if (buildRecordKinds(payload).length) items.push({ to: "/records", label: "Records", icon: "document-history" });

	const workspaces = [];
	const hr = (actions.hr_management || []).filter((action) => !isTeamTimePart(action) && !isPeoplePart(action) && !isSetupPart(action));
	const hrSetup = [...(actions.hr_management || []), ...(actions.system_management || [])].some(isSetupPart) ? [HR_SETUP] : [];
	// Team time sits with HR for HR staff and under "My team" for everyone else, never in both.
	const teamTime = [...(actions.hr_management || []), ...(actions.team || [])].some(isTeamTimePart) ? [TEAM_TIME] : [];
	const isHr = (actions.hr_management || []).some((action) => ["manage_employees", "hr_attendance"].includes(action.id));
	// People likewise: with HR when they hold any HR or payroll part of it, otherwise under "My team".
	const hrPeople = (actions.hr_management || []).some((action) => isPeoplePart(action) || action.id === "payroll") ? [PEOPLE] : [];
	const teamPeople = !hrPeople.length && (nav.team || (actions.team || []).some(isPeoplePart)) ? [PEOPLE] : [];
	const team = actionLinks([...teamPeople, ...(actions.team || []).filter((action) => !isTeamTimePart(action) && !isPeoplePart(action)), ...(isHr ? [] : teamTime)]);
	addGroup(workspaces, "team", "My team", "people", team);
	const accounts = actionLinks((actions.accounts || []).filter((action) => !isSetupPart(action) || !hrSetup.length)
		.map((action) => (isSetupPart(action) ? { ...action, route: "/volunteering/hr-setup?tab=limits" } : action)));
	if (actions.accounts?.length) {
		accounts.unshift({ href: "/volunteering/expense-claim-workflow?view=reimbursement", label: "Settle expense claims", icon: "money-out" });
		if (actions.accounts.some((action) => action.id === "expense_approval_limits"))
			accounts.unshift({ href: "/volunteering/expense-claim-workflow?view=classification", label: "Classify expense claims", icon: "receipt" });
	}
	// A Projects Manager without accounts work finds it beside the projects instead.
	const budgetHealth = nav.budget_health ? [{ href: "/volunteering/budget-health", label: "Budget health", icon: "chart" }] : [];
	const budgetInProjects = !actions.accounts?.length && (actions.projects || []).some((action) => action.id === "review_project_proposals");
	if (!budgetInProjects) accounts.push(...budgetHealth);
	for (const link of payload?.admin || []) accounts.push({ href: link.route, label: link.label, icon: "chart" });
	addGroup(workspaces, "accounts", "Accounts", "bank", accounts);
	addGroup(workspaces, "hr", "HR management", "user-plus", hrLinks([...hrPeople, ...hr, ...hrSetup, ...(isHr ? teamTime : []), ...(payload?.people || [])]));
	addGroup(workspaces, "system", "System management", "user-shield", actionLinks((actions.system_management || []).filter((action) => !isSetupPart(action))));
	if (workspaces.length) items.push({ section: "Workspaces" }, ...workspaces);

	const browse = [];
	const approvalLink = (kind) => payload?.flags?.show_approval_history
		? [{ href: `/volunteering/approved-requests/${kind}`, label: "Approved by me", icon: "document-history" }]
		: [];
	const projects = actionLinks(actions.projects || []);
	if (nav.projects && !projects.length) projects.push({ href: "/volunteering/projects?view=approved", label: "Approved projects", icon: "folder-check" });
	if (budgetInProjects) projects.push(...budgetHealth);
	addGroup(browse, "projects", "Projects", "folder", projects);
	// Any future money action remains discoverable even before Home chooses to highlight it.
	addGroup(browse, "expenses", "Expenses & invoices", "receipt", [
		...actionLinks(money.filter((action) => action.id !== "advance")), ...approvalLink("expenses"),
	]);
	const advances = actionLinks(money, ["advance"]);
	if (nav.advances && !advances.length) advances.push({ href: "/volunteering/advances", label: "Advance requests", icon: "wallet" });
	addGroup(browse, "advances", "Advances", "wallet", [...advances, ...approvalLink("advances")]);
	addGroup(browse, "purchasing", "Purchasing", "invoice", [...actionLinks(actions.purchasing || []), ...approvalLink("purchases")]);
	addGroup(browse, "time", "Time & leave", "clock", actionLinks(time.filter((action) => !isMyTimePart(action))));
	addGroup(browse, "collaboration", "Collaboration", "chat", actionLinks(actions.collaboration || []));
	const organisation = actionLinks(actions.organisation || []);
	if (payload?.programs) {
		organisation.push({ href: payload.programs.workspace_route, label: "Campaign dashboard", icon: "people" });
		organisation.push({ href: payload.programs.report_route, label: "Event report", icon: "chart" });
	} else if (nav.volunteering) {
		organisation.push({ href: "/desk/volunteering", label: "Volunteering", icon: "people" });
	}
	addGroup(browse, "organisation", "Organisation resources", "map-pin", organisation);
	if (browse.length) items.push({ section: "Browse everything" }, ...browse);

	// Profile and sign-out live together in the sidebar's account block.
	return items;
}

// "+ New": every request a person can start, grouped by what it is for.
const NEW_GROUPS = [
	["Money", [["claim", "Submit an expense", "receipt"], ["invoice_expense_claim", "Invoice and expense together", "invoice-claim"], ["invoice_generator", "Prepare an invoice", "invoice"], ["advance", "Request an advance", "coins"]]],
	["Time", [["log_work", "Log work", "clock"], ["leave", "Apply for leave", "calendar-away"], ["wfh", "Work from home", "home"], ["fix_attendance", "Fix attendance", "calendar-check"]]],
	["Projects and purchasing", [["create_project", "Propose a project", "document-plus"], ["my_purchase_requests", "Raise a purchase request", "vendor"]]],
];

export function buildNewActions(payload) {
	const all = Object.values(payload?.actions || {}).flat();
	const byId = new Map(all.map((action) => [action.id, action]));
	return NEW_GROUPS.map(([title, entries]) => ({
		title,
		items: entries.flatMap(([id, label, icon]) => {
			const action = byId.get(id);
			return action?.route ? [{ id, label, icon, href: action.route, hint: action.hint || "" }] : [];
		}),
	})).filter((group) => group.items.length);
}

// "Records": everything the person has raised, one list per kind.
const RECORD_KINDS = [
	["claim", "Expense claims", "receipt", "Receipts, approvals and payments"],
	["advance", "Advances", "coins", "Money received before spending"],
	["my_purchase_requests", "Purchase requests", "vendor", "Orders you raised"],
	["leave", "Time and leave", "calendar-away", "Leave, WFH and attendance fixes"],
	["log_work", "Work logs", "clock", "Daily logs and reviews"],
	["my_project_requests", "Project proposals", "document-history", "Proposals you prepared"],
	["approved_projects", "Projects", "folder-check", "Projects you belong to"],
	["bank_account", "Reimbursement bank account", "bank", "Where your reimbursements go"],
];

export function buildRecordKinds(payload) {
	const personal = [...(payload?.actions?.money || []), ...(payload?.actions?.time || []), ...(payload?.actions?.projects || []), ...(payload?.actions?.purchasing || [])];
	const byId = new Map(personal.map((action) => [action.id, action]));
	const seen = new Set();
	return RECORD_KINDS.flatMap(([id, label, icon, hint]) => {
		const action = byId.get(id);
		const href = action?.list_route || action?.route;
		if (!href || seen.has(href)) return [];
		seen.add(href);
		return [{ id, label, icon, hint, href, open: Number(action.pending || 0) }];
	});
}

function pick(actions, ids) {
	return ids.flatMap((id) => actions.find((action) => action.id === id) || []);
}

export function homeFocus(payload) {
	const actions = payload?.actions || {};
	const accounts = actions.accounts || [];
	const accountsManager = accounts.some((action) => action.id === "expense_approval_limits");
	const roleActions = [
		...pick(actions.system_management || [], ["manage_users"]),
		...pick(actions.system_management || [], ["fiscal_years"]),
		...pick(actions.hr_management || [], ["manage_employees"]),
		...pick(actions.projects || [], ["review_project_proposals"]),
		...(accountsManager ? [{ id: "classify_claims", label: "Classify expense claims", hint: "Choose the ledger accounts before approval and settlement.", route: "/volunteering/expense-claim-workflow?view=classification" }] : []),
		...(accounts.length ? [{ id: "settle_claims", label: "Settle expense claims", hint: "Record payment of approved claims.", route: "/volunteering/expense-claim-workflow?view=reimbursement" }] : []),
		...pick(accounts, ["advance_disbursement", "donations", "opening_balances"]),
		...pick(actions.team || [], ["my_team"]),
	];
	const projectActions = pick(actions.projects || [], ["create_project", "my_project_requests"]);
	const personalActions = payload?.flags?.show_member_projects
		? pick(actions.time || [], ["log_work", "leave"])
		: [
			...pick(actions.money || [], ["claim", "advance", "invoice_generator"]),
			...pick(actions.time || [], ["log_work", "leave"]),
		];
	return {
		roleActions: [...new Map(roleActions.map((action) => [action.id, action])).values()],
		projectActions: payload?.flags?.can_create_projects ? projectActions : [],
		personalActions: roleActions.length ? [] : personalActions,
	};
}
