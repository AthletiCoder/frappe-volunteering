import { call } from "./frappe";

export const timeDate = (value) => (value ? new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(value)) : "—");
export const timeRequestDates = (row) => row.type === "Weekly Off Swap"
	? `Work: ${timeDate(row.from_date)} · Off: ${timeDate(row.to_date)}`
	: timeDate(row.from_date) + (row.from_date !== row.to_date ? ` – ${timeDate(row.to_date)}` : "");
export const timeStatusTone = (value) => ({ Open: "bg-warn-soft text-warn", Approved: "bg-ok-soft text-ok", Rejected: "bg-bad-soft text-bad" })[value] || "bg-soft text-muted";

export function timeRequestIcon(row) {
	const type = String(row.type || "").toLowerCase();
	return type.includes("log") ? "clock" : type.includes("wfh") || type.includes("home") ? "home" : type.includes("attendance") ? "calendar-check" : type.includes("off") ? "sun" : "calendar-away";
}

export async function uploadCertificate(file) {
	if (file.size > 5 * 1024 * 1024) throw new Error("Choose a certificate up to 5 MB.");
	const content = await new Promise((resolve, reject) => {
		const reader = new FileReader();
		reader.onload = () => resolve(String(reader.result).split(",")[1]);
		reader.onerror = reject;
		reader.readAsDataURL(file);
	});
	return call("volunteering.volunteering.hr_special_leave.upload_certificate", { filename: file.name, content });
}
