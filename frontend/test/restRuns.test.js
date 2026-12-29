import assert from "node:assert/strict";
import test from "node:test";
import { ownRunText, requestRunText, runDates, teamRunText } from "../src/lib/restRuns.js";

const run = { from_date: "2027-01-04", to_date: "2027-01-16", days: 13, limit: 10 };

test("a run names its dates once per month", () => {
	assert.equal(runDates(run), "4 to 16 Jan");
	assert.equal(runDates({ from_date: "2027-01-25", to_date: "2027-02-06" }), "25 Jan to 6 Feb");
});

test("each reader gets the days, the dates and the limit", () => {
	assert.match(ownRunText(run), /13 days in a row, 4 to 16 Jan.*limit is 10 days.*rest day/);
	assert.match(requestRunText(run), /13 working days in a row, 4 to 16 Jan.*limit is 10 days/);
	assert.equal(teamRunText(run, "2027-01-11"), "is due to work 13 days in a row, 4 to 16 Jan");
	assert.equal(teamRunText(run, "2027-01-20"), "worked 13 days in a row, 4 to 16 Jan");
});
