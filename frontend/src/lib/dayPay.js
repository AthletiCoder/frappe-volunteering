// How one day is paid: attendance decides, and HR can change the pay without changing the attendance.
const number = (value) => Number(value || 0).toLocaleString("en-IN", { maximumFractionDigits: 3 });

export function payText(unpaid) {
	if (unpaid == null) return "Not decided yet";
	if (!unpaid) return "Paid";
	return unpaid === 1 ? "Unpaid" : `${number(unpaid)} day unpaid`;
}

export function dayEvidence(row) {
	if (row.day_off) return "Day off";
	const half = row.attendance === "Half Day" && row.half_day_leave && row.half_day_status ? `other half ${row.half_day_status.toLowerCase()}` : "";
	return [
		row.leave_type ? `${row.leave_label || row.leave_type}${row.half_day_leave ? " (half day)" : ""}` : "",
		row.attendance === "On Leave" && row.leave_type ? "" : row.attendance || (row.leave_type ? "" : row.present_by_default ? "Present by default" : "Attendance not recorded"),
		half,
		row.work_hours ? `${number(row.work_hours)} hours logged` : "",
	].filter(Boolean).join(" · ");
}

/** What to confirm before paying a day differently from what its attendance says, or nothing when they agree. */
export function payWarning(row, unpaid) {
	if (row.automatic_unpaid == null || Math.abs(row.automatic_unpaid - unpaid) < 1e-6) return "";
	const text = (value) => payText(value).toLowerCase();
	return `This day is recorded as “${dayEvidence(row)}”, which makes it ${text(row.automatic_unpaid)}. You are changing it to ${text(unpaid)}. The attendance will stay as it is.`;
}

/** The three ways HR can pay a day. Pay for hours worked is offered only on a day with too few hours for a half day. */
export function payChoices(row) {
	return [
		{ id: "paid", label: "Fully paid", unpaid: 0 },
		...(row.unpaid_by_hours > 0 ? [{ id: "hours", label: `Paid for hours worked (${number(row.work_hours)} of ${number(row.full_day_hours)} hours)`, unpaid: row.unpaid_by_hours }] : []),
		{ id: "unpaid", label: "Unpaid", unpaid: 1 },
	];
}

export const needsAttention = (row) => Boolean(row.pending || row.day_unpaid > 0 || row.decided);

const EXTRA_PAY = {
	"With manager": "waiting for the manager’s review",
	"With HR": "waiting for HR",
	Approved: "approved",
	Declined: "not approved",
	"Usual hourly rate": "usual hourly rate",
};
// Staff paid by the hour get the same rate on any day, so there is no double pay to approve.
export const paidByHour = (state) => state === "Usual hourly rate";
// Where the extra pay for work on a day off stands.
export const extraPayText = (state) => EXTRA_PAY[state] || "";
