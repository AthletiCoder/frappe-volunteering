// How one person's day reads in the Team time grid. What needs action comes before what is settled.
export const DAY_KINDS = {
	missing: { mark: "M", label: "Work log missing" },
	review: { mark: "R", label: "Work log to review" },
	draft: { mark: "D", label: "Draft log" },
	leave: { mark: "L", label: "On leave" },
	off: { mark: "–", label: "Day off" },
	present: { mark: "P", label: "Present" },
	home: { mark: "H", label: "Work from home" },
	half: { mark: "½", label: "Half day" },
	absent: { mark: "A", label: "Absent" },
	logged: { mark: "✓", label: "Work log reviewed" },
	open: { mark: "·", label: "Nothing recorded" },
	none: { mark: "", label: "Not applicable" },
};
const ATTENDANCE = { Present: "present", "Work From Home": "home", "Half Day": "half", Absent: "absent", "On Leave": "leave" };

export function dayKind(day) {
	if (["Future", "Outside employment"].includes(day.status)) return "none";
	if (day.missing) return "missing";
	if (day.status === "Submitted") return "review";
	if (day.status === "Draft") return "draft";
	if (day.status === "On leave") return "leave";
	if (ATTENDANCE[day.attendance]) return ATTENDANCE[day.attendance];
	if (day.status === "Holiday") return "off";
	return day.status === "Reviewed" ? "logged" : "open";
}

// Requests are listed for everyone HR may decide; "my direct reports" narrows them to the same people as the grid.
export function waitingItems({ requests = [], logs = [], scope = "", employees = [], employee = "" }) {
	const team = scope === "reports" && employees.length ? new Set(employees) : null;
	const shown = (row) => (!employee || row.employee === employee) && (!team || team.has(row.employee));
	return {
		open: requests.filter((row) => row.status === "Open" && shown(row)),
		decided: requests.filter((row) => row.status !== "Open" && shown(row)),
		logs: logs.filter((row) => !employee || row.employee === employee),
	};
}
