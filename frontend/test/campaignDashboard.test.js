import test from "node:test";
import assert from "node:assert/strict";
import {
	fillTemplate,
	matchesSearch,
	moveItem,
	needsFollowUp,
	nextNoAnswerStatus,
	parseInput,
	sanitizePhone,
	statusTone,
	summarize,
	whatsappLink,
} from "../src/lib/campaignDashboard.js";

test("follow-up covers blank, reminded and not-responding stages only", () => {
	assert.equal(needsFollowUp({ logging_status: "" }), true);
	assert.equal(needsFollowUp({ logging_status: "Not Responding 3" }), true);
	assert.equal(needsFollowUp({ logging_status: "Partially Logged" }), false);
	assert.equal(needsFollowUp({ logging_status: "Blacklisted" }), false);
});

test("no answer walks the not-responding ladder and stops at 3", () => {
	assert.equal(nextNoAnswerStatus(""), "Not Responding 1");
	assert.equal(nextNoAnswerStatus("Reminded"), "Not Responding 1");
	assert.equal(nextNoAnswerStatus("Not Responding 1"), "Not Responding 2");
	assert.equal(nextNoAnswerStatus("Not Responding 3"), "Not Responding 3");
});

test("phones follow the Desk rules and build WhatsApp links with text", () => {
	assert.equal(sanitizePhone("98450 12345"), "919845012345");
	assert.equal(sanitizePhone("+1 415 555 0172"), "14155550172");
	assert.equal(sanitizePhone("123"), null);
	assert.equal(whatsappLink("9845012345", "Hi there"), "https://wa.me/919845012345?text=Hi%20there");
	assert.equal(whatsappLink(""), null);
});

test("templates use the first name and campaign title", () => {
	const text = fillTemplate("Hi {first_name}, thanks for {campaign}", { display_name: "Asha Rao" }, { title: "Kit day" });
	assert.equal(text, "Hi Asha, thanks for Kit day");
});

test("search matches names and phone digits", () => {
	const row = { display_name: "Asha Rao", contact_phone: "+91-98450 12345", temp_email: "", temp_company: "Dell", name: "PRTN-1" };
	assert.equal(matchesSearch(row, "asha"), true);
	assert.equal(matchesSearch(row, "12345"), true);
	assert.equal(matchesSearch(row, "dell"), true);
	assert.equal(matchesSearch(row, "ravi"), false);
});

test("summary counts stages, hours and deliveries", () => {
	const s = summarize([
		{ logging_status: "", hours_logged: 0, expected_hours: 2 },
		{ logging_status: "Not Responding 2", shipping_status: "Undelivered", hours_logged: 0, expected_hours: 2 },
		{ logging_status: "Completed", hours_logged: 2.5, expected_hours: 2 },
		{ logging_status: "Redlisted", hours_logged: 0.1, expected_hours: 0 },
	]);
	assert.equal(s.total, 4);
	assert.equal(s.needsFollowUp, 2);
	assert.equal(s.notResponding, 1);
	assert.equal(s.completed, 1);
	assert.equal(s.undelivered, 1);
	assert.equal(s.hoursLogged, 2.6);
	assert.equal(s.hoursExpected, 6);
	assert.equal(s.otherStages, 1);
});

test("tones and input parsing", () => {
	assert.equal(statusTone("logging_status", "Completed"), "ok");
	assert.equal(statusTone("logging_status", "Blacklisted"), "bad");
	assert.equal(statusTone("shipping_status", "Shipped"), "info");
	assert.equal(statusTone("status", ""), "muted");
	assert.equal(parseInput({ fieldtype: "Int" }, "3.7"), 3);
	assert.equal(parseInput({ fieldtype: "Float" }, ""), 0);
	assert.deepEqual(moveItem(["a", "b", "c"], 0, 2), ["b", "c", "a"]);
});
