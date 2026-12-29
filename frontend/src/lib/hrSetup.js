// HR setup: the organisation's own settings, one tab each. The server's Home links say
// which of them this person may change; it checks again whenever something is saved.
const SETUP_TABS = [
	{ id: "lists", label: "Departments and grades", action: "employee_settings" },
	{ id: "leave", label: "Leave and attendance", action: "hr_policy" },
	{ id: "opening", label: "Opening balances", action: "hr_policy" },
	{ id: "payroll", label: "Payroll rules", action: "hr_policy" },
	{ id: "holidays", label: "Holidays", action: "hr_policy" },
	{ id: "guide", label: "Staff guide", action: "hr_policy" },
	{ id: "forms", label: "Forms and registers", action: "hr_policy" },
	{ id: "limits", label: "Expense limits", action: "expense_approval_limits" },
];

const actionIds = (payload) => new Set(Object.values(payload?.actions || {}).flat().map((action) => action.id));

export function setupTabs(payload) {
	const allowed = actionIds(payload);
	return SETUP_TABS.filter((tab) => allowed.has(tab.action));
}

// HR staff change an employee's role and manager in People. A System Manager has no Record tab there.
export const opensEmployeeRecords = (payload) => actionIds(payload).has("manage_employees");

// Screens HR setup replaced. The server still sends these links for the Android app.
export function movedSetupRoute({ path, query = {} }) {
	const open = (tab) => ({ path: "/hr-setup", query: { tab } });
	if (path === "/hr-management/employee-settings") return open("lists");
	if (path === "/time-leave" && query.view === "policy") return open("leave");
	if (path === "/expense-approval-limits") return open("limits");
}

/** Settings of the policy in force on a date. The history lists the newest first, also within one date. */
export function policyOn(history, date) {
	const revision = (history || []).find((row) => row.effective_from <= date);
	return revision && (typeof revision.settings === "string" ? JSON.parse(revision.settings) : revision.settings);
}
