// Pure helpers for the Campaign Dashboard (no Vue, so they can be unit tested).

export const LOGGING_STAGES = [
	"Reminded",
	"Not Responding 1",
	"Not Responding 2",
	"Not Responding 3",
	"Partially Logged",
	"Completed",
];
const FOLLOW_UP = new Set(["", "Reminded", "Not Responding 1", "Not Responding 2", "Not Responding 3"]);
const CLOSED_BAD = new Set(["Redlisted", "Blacklisted", "Delivery Issue", "Invalid Registration"]);

export const NAME_KEY = "temp_full_name";
export const isQuestion = (key) => String(key || "").startsWith("q:");

// A participant still needs a call or message from the coordinator.
export function needsFollowUp(row) {
	return FOLLOW_UP.has(row?.logging_status || "");
}

// "No answer" walks someone down the Not Responding ladder and stops at 3.
export function nextNoAnswerStatus(current) {
	const ladder = ["Not Responding 1", "Not Responding 2", "Not Responding 3"];
	const at = ladder.indexOf(current || "");
	if (at === -1) return ladder[0];
	return ladder[Math.min(at + 1, ladder.length - 1)];
}

export const shortStatus = (value) => String(value || "Not set").replace("Not Responding ", "NR ").replace("Partially Logged", "Partial");

// Pill tone for a status-like value: ok | warn | bad | info | muted.
export function statusTone(key, value) {
	if (!value) return "muted";
	if (key === "logging_status") {
		if (value === "Completed") return "ok";
		if (value.startsWith("Not Responding") || CLOSED_BAD.has(value)) return "bad";
		return "warn";
	}
	if (key === "shipping_status") return { Delivered: "ok", Undelivered: "bad", Shipped: "info" }[value] || "muted";
	if (key === "status") return { Attended: "ok", "No Show": "bad", Registered: "info" }[value] || "muted";
	return "muted";
}

// Phone numbers: same rules as the Desk participation list (India default).
export function sanitizePhone(raw) {
	if (!raw) return null;
	const trimmed = String(raw).trim();
	const digits = trimmed.replace(/\D/g, "");
	if (!digits) return null;
	if (trimmed.startsWith("+") && digits.length >= 8) return digits;
	if (digits.length === 10) return `91${digits}`;
	if (digits.length >= 8 && digits.length <= 15) return digits;
	return null;
}
export function callLink(raw) {
	const phone = sanitizePhone(raw);
	return phone ? `tel:+${phone}` : null;
}
export function whatsappLink(raw, text = "") {
	const phone = sanitizePhone(raw);
	if (!phone) return null;
	return text ? `https://wa.me/${phone}?text=${encodeURIComponent(text)}` : `https://wa.me/${phone}`;
}

export const firstName = (row) => String(row?.display_name || "").trim().split(/\s+/)[0] || "there";

export function fillTemplate(text, row, campaign) {
	return String(text || "")
		.replaceAll("{first_name}", firstName(row))
		.replaceAll("{campaign}", campaign?.title || "the campaign");
}

export function matchesSearch(row, query) {
	const q = String(query || "").trim().toLowerCase();
	if (!q) return true;
	const digits = q.replace(/\D/g, "");
	const haystack = [row.display_name, row.temp_email, row.temp_company, row.name].join(" ").toLowerCase();
	if (haystack.includes(q)) return true;
	const phone = String(row.contact_phone || "").replace(/\D/g, "");
	return digits.length >= 3 && phone.includes(digits);
}

export function summarize(rows) {
	const list = rows || [];
	const stages = Object.fromEntries(["", ...LOGGING_STAGES].map((stage) => [stage, 0]));
	let other = 0;
	for (const row of list) {
		const stage = row.logging_status || "";
		if (stage in stages) stages[stage] += 1;
		else other += 1;
	}
	const round = (n) => Math.round(n * 10) / 10;
	return {
		total: list.length,
		needsFollowUp: list.filter(needsFollowUp).length,
		notResponding: list.filter((r) => String(r.logging_status || "").startsWith("Not Responding")).length,
		completed: stages.Completed,
		undelivered: list.filter((r) => r.shipping_status === "Undelivered").length,
		deliveryIssues: list.filter((r) => r.logging_status === "Delivery Issue").length,
		hoursLogged: round(list.reduce((sum, r) => sum + (Number(r.hours_logged) || 0), 0)),
		hoursExpected: round(list.reduce((sum, r) => sum + (Number(r.expected_hours) || 0), 0)),
		stages,
		otherStages: other,
	};
}

// Text shown in a non-editing cell (pills are drawn by the component).
export function formatValue(field, value) {
	if (value === null || value === undefined || value === "") return "";
	if (field?.fieldtype === "Float") return String(Math.round(Number(value) * 100) / 100);
	if (field?.key === "modified") {
		const date = new Date(String(value).replace(" ", "T"));
		if (Number.isNaN(date.getTime())) return String(value);
		return date.toLocaleDateString(undefined, { day: "numeric", month: "short" }) + ", " + date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
	}
	return String(value);
}

// Cast what someone typed into the value the server expects.
export function parseInput(field, raw) {
	if (field?.fieldtype === "Int") return raw === "" ? 0 : Math.trunc(Number(raw)) || 0;
	if (field?.fieldtype === "Float") return raw === "" ? 0 : Number(raw) || 0;
	return raw;
}

export function sameColumns(a, b) {
	return (a || []).join("\u0001") === (b || []).join("\u0001");
}

export function moveItem(list, from, to) {
	const copy = [...list];
	const [item] = copy.splice(from, 1);
	copy.splice(to, 0, item);
	return copy;
}
