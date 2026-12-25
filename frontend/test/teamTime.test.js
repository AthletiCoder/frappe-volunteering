import assert from "node:assert/strict";
import test from "node:test";
import { dayKind, dayMark, waitingItems } from "../src/lib/teamTime.js";

const day = (values) => dayKind({ status: "Reviewed", attendance: "", missing: false, ...values });

test("days that need action win over recorded attendance", () => {
	assert.equal(day({ status: "Not filled", missing: true, attendance: "Absent" }), "missing");
	assert.equal(day({ status: "Submitted", to_review: true, attendance: "Present" }), "review");
	assert.equal(day({ status: "Draft", attendance: "Absent" }), "draft");
});

test("settled days show attendance, then leave, offs and logs", () => {
	assert.equal(day({ attendance: "Present" }), "present");
	assert.equal(day({ attendance: "Work From Home" }), "home");
	assert.equal(day({ attendance: "Half Day" }), "half");
	assert.equal(day({ status: "On leave" }), "leave");
	assert.equal(day({ status: "Holiday" }), "off");
	assert.equal(day({ status: "Holiday", attendance: "Present" }), "present");
	assert.equal(day({}), "logged");
	assert.equal(day({ status: "Submitted", to_review: false }), "logged");
	assert.equal(day({ status: "Submitted", to_review: false, attendance: "Present" }), "present");
	assert.equal(day({ status: "Not filled" }), "open");
	assert.equal(day({ status: "Future" }), "none");
	assert.equal(day({ status: "Outside employment", attendance: "Present" }), "none");
});

test("the grid shows hours worked, and letters where there are none", () => {
	const mark = (values) => dayMark({ status: "Reviewed", attendance: "", missing: false, hours: null, ...values });
	assert.equal(mark({ attendance: "Present", hours: 6.5 }), "6.5");
	assert.equal(mark({ attendance: "Half Day", hours: 4 }), "4");
	assert.equal(mark({ attendance: "Absent", hours: 2.25 }), "2.3");
	assert.equal(mark({ status: "Submitted", to_review: true, hours: 7 }), "7");
	assert.equal(mark({ status: "Not filled", attendance: "Absent" }), "0");
	assert.equal(mark({ status: "Not filled", attendance: "Present" }), "P");
	assert.equal(mark({ status: "On leave" }), "L");
	assert.equal(mark({ attendance: "On Leave", hours: 3 }), "L");
	assert.equal(mark({ status: "Draft", hours: 5 }), "D");
	assert.equal(mark({ status: "Not filled", missing: true, attendance: "Absent" }), "M");
	assert.equal(mark({ status: "Holiday" }), "–");
});

test("the waiting list follows the chosen people", () => {
	const requests = [{ name: "1", employee: "A", status: "Open" }, { name: "2", employee: "B", status: "Open" }, { name: "3", employee: "A", status: "Approved" }];
	const logs = [{ name: "L", employee: "A" }];
	const names = (result) => [result.open, result.decided, result.logs].map((rows) => rows.map((row) => row.name).join());
	assert.deepEqual(names(waitingItems({ requests, logs })), ["1,2", "3", "L"]);
	assert.deepEqual(names(waitingItems({ requests, logs, scope: "reports", employees: ["A"] })), ["1", "3", "L"]);
	assert.deepEqual(names(waitingItems({ requests, logs, employee: "B" })), ["2", "", ""]);
});
