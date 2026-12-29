import { DAY_KINDS, dayKind } from "./teamTime.js";

// How the person's own day reads. Unlike the team grid, coming days matter here.
export const MY_DAY_KINDS = {
	...DAY_KINDS,
	review: { mark: "S", label: "Waiting for review" },
	tolog: { mark: "+", label: "Log your work" },
	coming: { mark: "", label: "Coming up" },
};

const ACTIVE = ["Open", "Approved"];

// A swap names two separate days; every other request covers a range.
export function requestsOn(requests = [], date) {
	return requests.filter((row) => ACTIVE.includes(row.status) && (row.type === "Weekly Off Swap"
		? [row.from_date, row.to_date].includes(date)
		: row.from_date <= date && date <= row.to_date));
}

export function myDayKind(day, requests = []) {
	if (day.status === "Future") {
		if (day.leave && !day.half_day) return "leave";
		if (day.holiday) return "off";
		return requests.some((row) => row.type === "WFH" && row.status === "Approved") ? "home" : "coming";
	}
	if (day.status === "Not filled" && day.can_log) return "tolog";
	return dayKind(day);
}

// What the person can start from this day. The server makes the final check on each one.
export function dayActions(day, today, requests = []) {
	const asked = (type) => requests.some((row) => row.type === type);
	const free = !day.holiday && !(day.leave && !day.half_day);
	const past = day.date <= today;
	return [
		...(day.can_log ? [{ id: "log", label: "Log work" }] : []),
		...(day.can_ask_log && !asked("Late Work Log") ? [{ id: "Late Work Log", label: "Ask to fill in this day" }] : []),
		...(free && !requests.some((row) => row.status === "Open" && row.doctype === "Leave Application") ? [{ id: "Privilege Leave", label: "Request leave" }] : []),
		...(free && day.date >= today && day.attendance_applies && !asked("WFH") ? [{ id: "WFH", label: "Work from home" }] : []),
		...(past && day.attendance_applies && !asked("Attendance Correction") ? [{ id: "Attendance Correction", label: "Fix attendance" }] : []),
		...(past && day.holiday && ["Submitted", "Reviewed"].includes(day.status) && !asked("Compensatory Credit") ? [{ id: "Compensatory Credit", label: "Ask for a rest day" }] : []),
		...(day.can_ask_rest && !asked("Compensatory Credit") ? [{ id: "Compensatory Credit", label: "Working this day? Ask for a rest day" }] : []),
	];
}

export function monthSummary(days) {
	return {
		hours: days.reduce((sum, day) => sum + (Number(day.hours) || 0), 0),
		toLog: days.filter((day) => day.status === "Not filled" && day.can_log).length,
		waiting: days.filter((day) => day.to_review).length,
		missing: days.filter((day) => day.missing && !day.can_log).length,
	};
}
