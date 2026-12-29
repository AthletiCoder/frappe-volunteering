import assert from "node:assert/strict";
import test from "node:test";
import { movedSetupRoute, opensEmployeeRecords, policyOn, setupTabs } from "../src/lib/hrSetup.js";
import { movedTimeRoute } from "../src/lib/timeRoutes.js";

const home = (groups) => ({ actions: Object.fromEntries(Object.entries(groups).map(([group, ids]) => [group, ids.map((id) => ({ id }))])) });
const ids = (payload) => setupTabs(payload).map((tab) => tab.id);

test("each role sees only the setup it may change", () => {
	assert.deepEqual(ids(home({ hr_management: ["manage_employees", "employee_settings", "hr_policy", "expense_approval_limits"] })), ["lists", "leave", "opening", "payroll", "holidays", "guide", "forms", "limits"]);
	const system = home({ hr_management: ["payroll", "hr_attendance"], system_management: ["hr_policy", "manage_users"] });
	assert.deepEqual(ids(system), ["leave", "opening", "payroll", "holidays", "guide", "forms"]);
	assert.equal(opensEmployeeRecords(system), false);
	assert.deepEqual(ids(home({ hr_management: ["payroll"], accounts: ["expense_approval_limits"] })), ["limits"]);
	for (const payload of [home({ hr_management: ["manage_employees"] }), home({ time: ["log_work"] }), {}, null]) assert.deepEqual(ids(payload), []);
});

test("old addresses open the matching part of HR setup and leave other screens alone", () => {
	const go = (path, query) => movedSetupRoute({ path, query });
	assert.deepEqual(go("/hr-management/employee-settings"), { path: "/hr-setup", query: { tab: "lists" } });
	assert.deepEqual(go("/time-leave", { view: "policy" }), { path: "/hr-setup", query: { tab: "leave" } });
	assert.deepEqual(go("/expense-approval-limits"), { path: "/hr-setup", query: { tab: "limits" } });
	for (const [path, query] of [["/hr-setup", { tab: "leave" }], ["/hr-management/payroll", {}], ["/hr-management", {}]]) assert.equal(go(path, query), undefined);
	// Every other /time-leave link belongs to My time or Team time.
	for (const query of [{}, { view: "team" }, { type: "WFH" }, { view: "policy" }]) assert.ok(movedTimeRoute({ path: "/time-leave", query }) || go("/time-leave", query));
});

test("a rule change starts from the policy in force on its date", () => {
	const history = [{ effective_from: "2027-01-01", settings: '{"casual_leave_days":10}' }, { effective_from: "2026-12-01", settings: { casual_leave_days: 0 } }];
	assert.equal(policyOn(history, "2026-12-31").casual_leave_days, 0);
	assert.equal(policyOn(history, "2027-01-01").casual_leave_days, 10);
	assert.equal(policyOn(history, "2026-11-01"), undefined);
});
