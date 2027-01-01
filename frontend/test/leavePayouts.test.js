import assert from "node:assert/strict";
import test from "node:test";
import { payoutActions, payoutAmount, payoutDays, payoutState } from "../src/lib/leavePayouts.js";

test("each payout offers only what can still be done", () => {
	const row = { kind: "Requested", status: "Requested" };
	assert.deepEqual(payoutActions(row), ["approve", "decline"]);
	assert.deepEqual(payoutActions({ ...row, status: "To pay" }), ["paid", "rate", "cancel"]);
	assert.deepEqual(payoutActions({ kind: "Year end", status: "To pay", needs_rate: true }), ["rate"], "days above the limit cannot be cancelled");
	assert.deepEqual(payoutActions({ ...row, status: "In salary slip", salary_slip: "SLIP-1" }), []);
	assert.deepEqual(payoutActions({ ...row, status: "Paid", salary_slip: "SLIP-1", paid_on: "2027-02-01" }), []);
	assert.deepEqual(payoutActions({ ...row, status: "Paid", paid_on: "2027-02-01" }), ["unpay"]);
	assert.deepEqual(payoutActions({ kind: "Leaving", status: "Nothing to pay" }), ["cancel"]);
	assert.deepEqual(payoutActions({ ...row, status: "Declined" }), []);
});

test("days, amounts and states read plainly", () => {
	assert.equal(payoutDays(1), "1 day");
	assert.equal(payoutDays(7.5), "7.5 days");
	assert.equal(payoutAmount(2.5, 933.33), 2333.33);
	assert.equal(payoutState({ status: "To pay", needs_rate: true }), "Needs a daily rate");
	assert.equal(payoutState({ status: "In salary slip", salary_slip: "SLIP-1" }), "In the salary slip, waiting for Accounts to pay");
	assert.equal(payoutState({ status: "Paid", salary_slip: "SLIP-1", paid_on: "2027-02-01" }), "Paid on 1 Feb 2027 with salary");
	assert.equal(payoutState({ status: "Paid", paid_on: "2027-02-01" }), "Paid on 1 Feb 2027");
});
