import assert from "node:assert/strict";
import test from "node:test";
import {
	activePeriods,
	budgetYears,
	cleanPeriods,
	convertPeriods,
	customFrom,
	customTo,
	nextDay,
	periodLabel,
	periodStart,
	periodsTotal,
	rangeAmounts,
	rangeLabel,
	rangeProblem,
	rangesOf,
	splitEqually,
	yearLabel,
	yearPeriods,
	yearStart,
} from "../src/lib/budgetPeriods.js";

test("financial years run from April to March", () => {
	assert.equal(yearStart("2027-03-31"), "2026-04-01");
	assert.equal(yearStart("2027-04-01"), "2027-04-01");
	assert.equal(yearLabel("2027-04-01"), "2027–28");
	assert.deepEqual(yearPeriods("2027-04-01", "Quarterly"), [
		"2027-04-01",
		"2027-07-01",
		"2027-10-01",
		"2028-01-01",
	]);
	assert.equal(yearPeriods("2027-04-01", "Monthly").at(-1), "2028-03-01");
	assert.equal(periodStart("2028-02-15", "Quarterly"), "2028-01-01");
});

test("periods are named the way people say them", () => {
	assert.equal(periodLabel("2027-04-01", "Monthly"), "April 2027");
	assert.equal(periodLabel("2028-01-01", "Quarterly"), "Jan–Mar 2028");
	assert.equal(periodLabel("2027-10-01", "Quarterly"), "Oct–Dec 2027");
	assert.equal(periodLabel("2027-04-01", "Yearly"), "2027–28");
});

test("an equal split never loses a rupee or a paisa", () => {
	const months = splitEqually(100000, yearPeriods("2027-04-01", "Monthly"));
	assert.equal(months["2027-04-01"], 8333);
	assert.equal(months["2028-03-01"], 8337);
	assert.equal(periodsTotal(months), 100000);
	assert.equal(periodsTotal(splitEqually(100.55, yearPeriods("2027-04-01", "Quarterly"))), 100.55);
});

test("changing the period keeps each year's money", () => {
	const quarters = { "2027-04-01": 3000, "2028-01-01": 900, "2028-04-01": 100 };
	const months = convertPeriods(quarters, "Quarterly", "Monthly");
	assert.equal(months["2027-05-01"], 1000);
	assert.equal(months["2028-03-01"], 300);
	assert.equal(periodsTotal(months), 4000);
	assert.deepEqual(convertPeriods(months, "Monthly", "Yearly"), {
		"2027-04-01": 3900,
		"2028-04-01": 100,
	});
	assert.deepEqual(convertPeriods(quarters, "Quarterly", "Whole project"), {});
	// A project that starts in February gets nothing in the months before it.
	assert.deepEqual(
		convertPeriods({ "2027-04-01": 90 }, "Yearly", "Monthly", 0, ["2028-02-01", "2028-03-01"]),
		{ "2028-02-01": 45, "2028-03-01": 45 },
	);
	assert.deepEqual(
		convertPeriods({}, "Whole project", "Quarterly", 10, ["2027-04-01", "2027-07-01"]),
		{ "2027-04-01": 5, "2027-07-01": 5 },
	);
});

test("project dates decide the years and periods offered", () => {
	assert.deepEqual(budgetYears([], "2027-01-10", "2028-05-01", "2026-12-29"), [
		"2026-04-01",
		"2027-04-01",
		"2028-04-01",
	]);
	assert.deepEqual(budgetYears([], "", "", "2026-12-29"), ["2026-04-01"]);
	assert.deepEqual(
		budgetYears([{ periods: { "2028-07-01": 5 } }], "", "", "2026-12-29"),
		["2026-04-01", "2028-04-01"],
	);
	assert.deepEqual(activePeriods("2026-04-01", "Monthly", "2027-01-10", "2028-05-01"), [
		"2027-01-01",
		"2027-02-01",
		"2027-03-01",
	]);
});

test("an untouched budget does not look changed", () => {
	assert.deepEqual(
		JSON.stringify(cleanPeriods({ "2027-05-01": "20", "2027-04-01": 10, "2027-06-01": 0 })),
		JSON.stringify({ "2027-04-01": 10, "2027-05-01": 20 }),
	);
});

test("custom periods are named by their dates", () => {
	assert.equal(rangeLabel("2027-04-15", "2027-06-30"), "15 Apr – 30 Jun 2027");
	assert.equal(rangeLabel("2027-12-15", "2028-03-14"), "15 Dec 2027 – 14 Mar 2028");
	assert.equal(rangeLabel("2027-09-01", "2027-09-01"), "1 Sep 2027");
	assert.equal(periodLabel("2027-04-15/2027-06-30", "Custom"), "15 Apr – 30 Jun 2027");
	assert.equal(nextDay("2028-02-28"), "2028-02-29");
	assert.equal(nextDay("2027-12-31"), "2028-01-01");
});

test("saved custom dates load and save unchanged, even without an amount", () => {
	const rows = [
		{ periods: { "2027-04-15/2027-06-30": 10, "2027-08-01/2027-08-31": 0 } },
		{ periods: { "2027-08-01/2027-08-31": 5 } },
	];
	const ranges = rangesOf(rows);
	assert.deepEqual(rangeAmounts(rows[0].periods, ranges), rows[0].periods);
	assert.deepEqual(rangeAmounts(rows[1].periods, ranges), {
		"2027-04-15/2027-06-30": 0,
		"2027-08-01/2027-08-31": 5,
	});
	// Changing a date keeps the amount entered for that period.
	ranges[0].to = "2027-07-31";
	assert.equal(rangeAmounts(rows[0].periods, ranges)["2027-04-15/2027-07-31"], 10);
});

test("unfinished, reversed and overlapping dates are explained", () => {
	const range = (from, to) => ({ id: from + to, from, to });
	assert.equal(rangeProblem([range("2027-04-01", "")]), "");
	assert.match(rangeProblem([range("2027-04-01", "")], true), /both dates/);
	assert.match(rangeProblem([], true), /at least one/);
	assert.match(rangeProblem([range("2027-04-02", "2027-04-01")]), /ends before it starts/);
	const one = range("2027-06-30", "2027-07-31");
	assert.match(rangeProblem([one, range("2027-04-15", "2027-06-30")]), /overlap/);
	assert.equal(rangeProblem([one, range("2027-04-15", "2027-06-29")], true), "");
});

test("switching to and from custom dates keeps the money", () => {
	const whole = customFrom([{}, {}], "Whole project", [900, 0], "2027-04-15", "2027-06-30");
	assert.deepEqual(rangeAmounts(whole.periods[0], whole.ranges), { "2027-04-15/2027-06-30": 900 });
	const rows = [{ periods: { "2027-04-01": 30, "2028-01-01": 60 } }, { periods: {} }];
	const quarters = customFrom(rows, "Quarterly", [90, 0]);
	assert.deepEqual(rangeAmounts(quarters.periods[0], quarters.ranges), {
		"2027-04-01/2027-06-30": 30,
		"2028-01-01/2028-03-31": 60,
	});
	assert.deepEqual(customTo(whole.periods[0], whole.ranges, "Monthly", []), {
		"2027-04-01": 300,
		"2027-05-01": 300,
		"2027-06-01": 300,
	});
	assert.deepEqual(customTo(quarters.periods[0], quarters.ranges, "Yearly", []), { "2027-04-01": 90 });
	const undated = customFrom([{}], "Whole project", [50], "", "");
	assert.deepEqual(customTo(undated.periods[0], undated.ranges, "Yearly", ["2027-04-01"]), {
		"2027-04-01": 50,
	});
});
