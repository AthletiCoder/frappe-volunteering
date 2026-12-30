import assert from "node:assert/strict";
import test from "node:test";
import { budgetHint, budgetParts, periodWord, usedPercent } from "../src/lib/advanceBudget.js";

const now = { approved: 1500, brought_forward: 600, moved_on: 0, available: 2100, spent: 300, pending: 200 };

test("the bar shows every use of the budget and where it ends", () => {
	const inside = budgetParts({ now, held: 450, to_pay: 100, request: 500 });
	assert.deepEqual(inside.parts.map((part) => part.amount), [300, 200, 550, 500]);
	assert.equal(inside.limit, null);
	const over = budgetParts({ now, held: 450, to_pay: 100, request: 3150 });
	assert.equal(over.limit, 50);
	assert.equal(Math.round(over.parts.reduce((sum, part) => sum + part.width, 0)), 100);
	const none = budgetParts({ now: { ...now, available: 0, spent: 0, pending: 0 }, held: 0, to_pay: 0, request: 0 });
	assert.equal(none.parts[0].width, 0);
});

test("the budget explains money from other periods only when there is some", () => {
	assert.equal(budgetHint({ ...now, brought_forward: 0 }), "");
	assert.match(budgetHint(now), /1,500 approved \+ .*600 left over from before/);
	assert.match(budgetHint({ ...now, brought_forward: -50, moved_on: 20 }), /− .*50 overspent before − .*20 moved to the next year/);
	assert.equal(usedPercent(now), 24);
	assert.equal(usedPercent({ ...now, available: 0 }), null);
	assert.deepEqual(["Monthly", "Quarterly", "Yearly", "Custom"].map(periodWord), ["month", "quarter", "year", "period"]);
});
