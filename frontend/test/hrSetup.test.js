import assert from "node:assert/strict";
import test from "node:test";
import { movedSetupRoute, opensEmployeeRecords, setupTabs } from "../src/lib/hrSetup.js";
import { movedTimeRoute } from "../src/lib/timeRoutes.js";

const home = (groups) => ({ actions: Object.fromEntries(Object.entries(groups).map(([group, ids]) => [group, ids.map((id) => ({ id }))])) });
const ids = (payload) => setupTabs(payload).map((tab) => tab.id);

test("each role sees only the setup it may change", () => {
	assert.deepEqual(ids(home({ hr_management: ["manage_employees", "employee_settings", "hr_policy", "expense_approval_limits"] })), ["lists", "leave", "payroll", "holidays", "guide", "limits"]);
	const system = home({ hr_management: ["payroll", "hr_attendance"], system_management: ["hr_policy", "manage_users"] });
	assert.deepEqual(ids(system), ["leave", "payroll", "holidays", "guide"]);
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
