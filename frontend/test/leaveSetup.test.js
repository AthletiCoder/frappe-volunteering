import assert from "node:assert/strict";
import test from "node:test";
import { holidayChanges, holidayRow, isLocked, missingFestivals, missingNational } from "../src/lib/holidayYear.js";
import { openingChanged, openingResult, openingRow } from "../src/lib/leaveOpening.js";

const saved = (name, date) => holidayRow({ name: `H-${date}`, modified: "m", holiday_name: name, holiday_date: date, kind: "Fixed" });

test("only added, changed and removed holidays are sent", () => {
	const rows = [saved("Republic Day", "2027-01-26"), saved("Holi", "2027-03-22"), saved("Eid", "2027-03-10"), holidayRow({ holiday_name: " Diwali ", holiday_date: "2027-10-29" })];
	rows[1].holiday_date = "2027-03-23";
	rows[2].removed = true;
	assert.deepEqual(holidayChanges(rows), {
		rows: [{ name: "H-2027-03-22", modified: "m", holiday_name: "Holi", holiday_date: "2027-03-23" }, { name: "", modified: "", holiday_name: "Diwali", holiday_date: "2027-10-29" }],
		removed: [{ name: "H-2027-03-10", modified: "m" }],
	});
	assert.equal(isLocked(rows[0], "2027-02-01"), true);
	assert.equal(isLocked(rows[3], "2027-12-01"), false, "a new row stays editable");
});

test("quick adds skip what is on the list or already past", () => {
	const national = [{ holiday_date: "2027-01-26" }, { holiday_date: "2027-05-01" }, { holiday_date: "2027-08-15" }];
	assert.deepEqual(missingNational([saved("May Day", "2027-05-01")], national, "2027-02-01"), [national[2]]);
	assert.deepEqual(missingFestivals([saved("Diwali", "2027-10-29")], ["diwali", "Holi"]), ["Holi"]);
});

test("an opening balance shows what carries over, what is paid out and the first total", () => {
	assert.equal(openingResult({ remaining: "" }, 45, 10), null);
	assert.deepEqual(openingResult({ remaining: 52.5, rate: 1100 }, 45, 10), { carried: 45, paidOut: 7.5, amount: 8250, total: 55 });
	assert.deepEqual(openingResult({ remaining: -2 }, 45, 10), { carried: -2, paidOut: 0, amount: 0, total: 8 });
	const row = openingRow({ opening: { remaining_days: 0, payout_rate: 0 } });
	assert.equal(row.remaining, 0);
	assert.equal(openingChanged(row), false);
	assert.equal(openingChanged({ ...row, remaining: 3 }), true);
	assert.equal(openingChanged(openingRow({ opening: null })), false);
	assert.equal(openingChanged({ ...openingRow({ opening: null }), remaining: 0 }), true, "zero is a real balance");
});
