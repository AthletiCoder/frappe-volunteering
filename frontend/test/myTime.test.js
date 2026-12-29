import assert from "node:assert/strict";
import test from "node:test";
import { dayActions, monthSummary, myDayKind, requestsOn } from "../src/lib/myTime.js";
import { movedTimeRoute } from "../src/lib/timeRoutes.js";

const today = "2026-12-16";
const day = (values) => ({ date: today, status: "Not filled", attendance: "", leave: "", holiday: "", missing: false, can_log: false, attendance_applies: true, ...values });
const ids = (...args) => dayActions(...args).map((action) => action.id);

test("own days show what can still be logged and what is coming up", () => {
	assert.equal(myDayKind(day({ can_log: true, attendance: "Present" })), "tolog");
	assert.equal(myDayKind(day({ missing: true })), "missing");
	assert.equal(myDayKind(day({ status: "Submitted", to_review: true })), "review");
	assert.equal(myDayKind(day({ status: "Future" })), "coming");
	assert.equal(myDayKind(day({ status: "Future", leave: "Privilege Leave" })), "leave");
	assert.equal(myDayKind(day({ status: "Future", leave: "Privilege Leave", half_day: true })), "coming");
	assert.equal(myDayKind(day({ status: "Future", holiday: "Weekly Off" })), "off");
	assert.equal(myDayKind(day({ status: "Future" }), [{ type: "WFH", status: "Approved" }]), "home");
	assert.equal(myDayKind(day({ status: "Outside employment" })), "none");
});

test("a swap touches its two days, other requests their whole range", () => {
	const swap = { type: "Weekly Off Swap", status: "Open", from_date: "2026-12-20", to_date: "2026-12-19" };
	const leave = { type: "Privilege Leave", status: "Approved", from_date: "2026-12-18", to_date: "2026-12-22" };
	const rejected = { ...leave, status: "Rejected" };
	assert.deepEqual(requestsOn([swap, leave, rejected], "2026-12-19"), [swap, leave]);
	assert.deepEqual(requestsOn([swap, leave, rejected], "2026-12-21"), [leave]);
	assert.deepEqual(requestsOn([swap], "2026-12-18"), []);
});

test("each day offers only what fits it", () => {
	assert.deepEqual(ids(day({ can_log: true }), today), ["log", "Privilege Leave", "WFH", "Attendance Correction"]);
	assert.deepEqual(ids(day({ date: "2026-12-18", status: "Future" }), today), ["Privilege Leave", "WFH"]);
	assert.deepEqual(ids(day({ date: "2026-12-10" }), today), ["Privilege Leave", "Attendance Correction"]);
	assert.deepEqual(ids(day({ date: "2026-12-13", holiday: "Weekly Off", status: "Submitted" }), today), ["Attendance Correction", "Compensatory Credit"]);
	assert.deepEqual(ids(day({ date: "2026-12-20", status: "Future", holiday: "Weekly Off" }), today), []);
	assert.deepEqual(ids(day({ date: "2026-12-18", status: "Future", attendance_applies: false }), today), ["Privilege Leave"]);
	assert.deepEqual(ids(day({ date: "2026-12-18", status: "Future" }), today, [{ type: "WFH", status: "Open", doctype: "Staff Time Request" }]), ["Privilege Leave"]);
});

test("the month adds up hours and days that need attention", () => {
	assert.deepEqual(monthSummary([day({ can_log: true }), day({ missing: true }), day({ status: "Submitted", to_review: true, hours: 5 }), day({ status: "Submitted", to_review: false, hours: 1 }), day({ status: "Reviewed", hours: 1.5 })]),
		{ hours: 7.5, toLog: 1, waiting: 1, missing: 1 });
});

test("older links open the matching screen", () => {
	const go = (path, query) => movedTimeRoute({ path, query });
	assert.deepEqual(go("/work-logs", {}), { path: "/my-time", query: {} });
	assert.deepEqual(go("/work-logs", { view: "team", employee: "E1", month: "2026-11" }), { path: "/team-time", query: { view: "month", month: "2026-11", employee: "E1" } });
	assert.equal(go("/work-logs", { log: "L1" }), undefined);
	assert.equal(go("/work-logs", { new: "1", date: today }), undefined);
	assert.deepEqual(go("/time-leave", {}), { path: "/my-time", query: { view: "requests" } });
	assert.deepEqual(go("/time-leave", { type: "WFH" }), { path: "/my-time", query: { type: "WFH" } });
	assert.deepEqual(go("/time-leave", { view: "team" }), { path: "/team-time" });
	assert.equal(go("/time-leave", { view: "policy" }), undefined);
	assert.equal(go("/my-time", {}), undefined);
});

test("a missed day can be asked for once, and logged after approval", () => {
	const missed = day({ date: "2026-12-05", missing: true, can_ask_log: true });
	const row = (status) => ({ type: "Late Work Log", status, from_date: missed.date, to_date: missed.date });
	assert.equal(ids(missed, today)[0], "Late Work Log");
	assert.ok(!ids(missed, today, requestsOn([row("Open")], missed.date)).includes("Late Work Log"));
	assert.ok(ids(missed, today, requestsOn([row("Rejected")], missed.date)).includes("Late Work Log"));
	assert.equal(ids({ ...missed, can_ask_log: false, can_log: true }, today, [row("Approved")])[0], "log");
});
