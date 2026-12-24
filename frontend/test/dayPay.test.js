import assert from "node:assert/strict";
import test from "node:test";
import { dayEvidence, needsAttention, payChoices, payText, payWarning } from "../src/lib/dayPay.js";

const absent = { attendance: "Absent", automatic_unpaid: 1, day_unpaid: 1 };

test("pay reads plainly", () => {
	assert.deepEqual([null, 0, 0.5, 1].map(payText), ["Not decided yet", "Paid", "0.5 day unpaid", "Unpaid"]);
});

test("only the opposite of what attendance says asks for confirmation", () => {
	assert.match(payWarning(absent, 0), /“Absent”, which makes it unpaid.*changing it to paid.*attendance will stay/);
	assert.match(payWarning({ attendance: "Present", automatic_unpaid: 0 }, 1), /makes it paid.*changing it to unpaid/);
	assert.equal(payWarning(absent, 1), "");
	assert.notEqual(payWarning(absent, 0.5), "");
	assert.equal(payWarning({ automatic_unpaid: null }, 1), "", "nothing to contradict before attendance is recorded");
});

test("the evidence names leave, attendance and hours once", () => {
	assert.equal(dayEvidence({ day_off: true, attendance: "Holiday" }), "Day off");
	assert.equal(dayEvidence({ attendance: "Absent", work_hours: 2 }), "Absent · 2 hours logged");
	assert.equal(dayEvidence({ attendance: "On Leave", leave_type: "Privilege Leave" }), "Privilege Leave");
	assert.equal(dayEvidence({ present_by_default: true }), "Present by default");
	assert.equal(dayEvidence({}), "Attendance not recorded");
	assert.equal(dayEvidence({ attendance: "Half Day", leave_type: "Leave Without Pay", half_day_leave: true, half_day_status: "Absent" }), "Leave Without Pay (half day) · Half Day · other half absent");
});

test("the slip lists unpaid, undecided and HR-decided days first", () => {
	assert.equal(needsAttention({ day_unpaid: 0 }), false);
	for (const row of [{ pending: true, day_unpaid: null }, { day_unpaid: 0.5 }, { day_unpaid: 0, decided: true }]) assert.ok(needsAttention(row));
});

test("pay for hours worked is offered only when a day has too few hours", () => {
	assert.deepEqual(payChoices({ unpaid_by_hours: null }).map((option) => option.id), ["paid", "unpaid"]);
	const [, hours] = payChoices({ unpaid_by_hours: 0.666667, work_hours: 2, full_day_hours: 6 });
	assert.deepEqual([hours.label, hours.unpaid], ["Paid for hours worked (2 of 6 hours)", 0.666667]);
});
