const date = (value) => new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(value));
const days = (value) => `${Number(value || 0).toLocaleString("en-IN", { maximumFractionDigits: 3 })} ${Number(value) === 1 ? "day" : "days"}`;
export const payoutDays = days;
export const payoutAmount = (count, rate) => Math.round(Number(count || 0) * Number(rate || 0) * 100) / 100;

const KINDS = {
	"Opening balance": "Above the limit when the policy started",
	"Year end": "Above the limit at the year end",
	Requested: "Asked by the employee",
	Leaving: "Leaving settlement",
};
export const payoutKind = (kind) => KINDS[kind] || kind;

/** Where a payout stands, in words. */
export function payoutState(row) {
	if (row.status === "Requested") return "Waiting for HR";
	if (row.status === "To pay") return row.needs_rate ? "Needs a daily rate" : row.kind === "Leaving" ? "To be paid with the final salary slip or separately" : "To be paid with the next salary slip";
	if (row.status === "In salary slip") return "In the salary slip, waiting for Accounts to pay";
	if (row.status === "Paid") return [row.paid_on ? `Paid on ${date(row.paid_on)}` : "Paid", row.salary_slip && "with salary"].filter(Boolean).join(" ");
	return { "Nothing to pay": "Settled, nothing to pay", Declined: "Not approved" }[row.status] || row.status;
}
export const payoutTone = (row) => (row.status === "Requested" || row.needs_rate ? "text-warn" : row.status === "Paid" ? "text-ok" : "text-muted");

/** What HR can do with a payout. The first is the usual next step. */
export function payoutActions(row) {
	if (row.status === "Requested") return ["approve", "decline"];
	const undo = ["Requested", "Leaving"].includes(row.kind) ? ["cancel"] : [];
	if (row.status === "To pay") return row.needs_rate ? ["rate", ...undo] : ["paid", "rate", ...undo];
	if (row.status === "Paid" && !row.salary_slip) return ["unpay"];
	return row.status === "Nothing to pay" ? undo : [];
}
