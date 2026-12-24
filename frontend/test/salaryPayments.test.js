import assert from "node:assert/strict";
import test from "node:test";
import { modesFor, payableFrom, salaryMonth } from "../src/lib/salaryPayments.js";

const accounts = [{ name: "Axis", account_type: "Bank" }, { name: "Cash", account_type: "Cash" }];

test("a whole month is named and a part month shows its dates", () => {
	assert.equal(salaryMonth({ start_date: "2026-12-01", end_date: "2026-12-31" }), "December 2026");
	assert.equal(salaryMonth({ start_date: "2028-02-01", end_date: "2028-02-29" }), "February 2028");
	assert.match(salaryMonth({ start_date: "2026-12-01", end_date: "2026-12-15" }), /1 Dec.* – 15 Dec/);
	assert.match(salaryMonth({ start_date: "2025-12-01", end_date: "2026-12-31" }), / – /);
});

test("without approved bank details only cash is offered", () => {
	assert.deepEqual(payableFrom(accounts, { bank: null }).map((row) => row.name), ["Cash"]);
	assert.deepEqual(payableFrom(accounts, { bank: {} }).map((row) => row.name), ["Axis", "Cash"]);
});

test("payment modes follow the account", () => {
	const modes = [{ name: "NEFT", type: "Bank" }, { name: "Cash", type: "Cash" }];
	assert.deepEqual(modesFor(modes, accounts[0]).map((row) => row.name), ["NEFT"]);
	assert.deepEqual(modesFor(modes, undefined), []);
});
