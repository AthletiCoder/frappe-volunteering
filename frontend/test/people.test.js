import assert from "node:assert/strict";
import test from "node:test";
import { directoryGroups, directoryViews, movedPeopleRoute, personTabs } from "../src/lib/people.js";

const none = { record: false, bank: false, leave: false, salary: false };
const ids = (...args) => personTabs(...args).map((tab) => tab.id);
const active = { name: "E1", status: "Active" };

test("each role gets only its own tabs", () => {
	assert.deepEqual(ids({ record: true, bank: true, leave: true, salary: true }, active, false), ["record", "bank", "leave", "salary"]);
	assert.deepEqual(ids({ ...none, bank: true, salary: true }, active, false), ["bank", "salary"]);
	assert.deepEqual(ids(none, active, true), ["overview"]);
	assert.deepEqual(ids(none, active, false), []);
	assert.deepEqual(ids({ ...none, bank: true, salary: true }, { name: "E2", status: "Left" }, false), ["bank"]);
	assert.deepEqual(ids({ record: true, bank: true, leave: true, salary: true }, { name: "new" }, false), ["record"]);
	assert.deepEqual(ids({ ...none, bank: true }, { name: "new" }, false), []);
});

test("the directory splits paid and unpaid only when the user may see it", () => {
	const people = [
		{ name: "E1", employee_name: "Asha Rao", status: "Active", is_unpaid: false, department: "Kitchen" },
		{ name: "E2", employee_name: "Bala", status: "Active", is_unpaid: true },
		{ name: "E3", employee_name: "Chitra", status: "Left", is_unpaid: false },
	];
	assert.deepEqual(directoryGroups(people, "Active", "").map((group) => [group.label, group.people.map((row) => row.name)]),
		[["Active paid employees", ["E1"]], ["Active unpaid employees", ["E2"]]]);
	assert.deepEqual(directoryGroups(people, "All", "rao kitchen").map((group) => group.people.map((row) => row.name)), [["E1"]]);
	const plain = people.map(({ name, employee_name, status }) => ({ name, employee_name, status }));
	assert.deepEqual(directoryGroups(plain, "Active", "").map((group) => group.people.length), [2]);
	assert.deepEqual(directoryViews(plain).map((view) => [view.value, view.count]), [["Active", 2], ["All", 3], ["Inactive", 0], ["Left", 1], ["Suspended", 0]]);
});

test("old addresses open the matching part of People and leave other screens alone", () => {
	const go = (path, query) => movedPeopleRoute({ path, query });
	assert.deepEqual(go("/hr-management"), { path: "/people" });
	assert.deepEqual(go("/team"), { path: "/people", query: { view: "team" } });
	assert.deepEqual(go("/hr-management/leave-taken"), { path: "/people", query: { tab: "leave" } });
	assert.deepEqual(go("/bank-account", { enter: "1" }), { path: "/people", query: { tab: "bank" } });
	for (const [path, query] of [["/bank-account", {}], ["/bank-account", { queue: "1" }], ["/hr-management/payroll", {}], ["/hr-management/employee-settings", {}], ["/people/E1", {}]])
		assert.equal(go(path, query), undefined);
});
