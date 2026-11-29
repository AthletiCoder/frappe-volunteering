// Icon for each Campaign Dashboard column (names from components/Icon.vue).
const ICONS = {
	temp_phone: "phone",
	logging_status: "clipboard-check",
	hours_logged: "clock",
	expected_hours: "clock",
	status: "calendar-check",
	kits_requested: "package",
	kits_delivered: "package",
	shipping_status: "truck",
	comments: "message",
	temp_email: "chat",
	temp_company: "folder",
	temp_employee_id: "user",
	temp_address: "map-pin",
	relationship_manager: "user-check",
	modified: "refresh",
};

export function columnIcon(field) {
	if (String(field?.key || "").startsWith("q:")) return "spark";
	return ICONS[field?.key] || "document-history";
}
