// What People shows: which tabs a person has for this user, and the directory's views.
export const PERSON_TABS = [
	{ id: "record", label: "Record" },
	{ id: "bank", label: "Bank details" },
	{ id: "leave", label: "Leave" },
	{ id: "salary", label: "Salary setup" },
	{ id: "overview", label: "Overview" },
];

export function personTabs(access, person, isReport) {
	const allowed = {
		...access,
		// Payroll profiles can only be saved for active employees.
		salary: access.salary && person?.status === "Active",
		overview: isReport,
	};
	return PERSON_TABS.filter((tab) => (person?.name === "new" ? tab.id === "record" && access.record : allowed[tab.id]));
}

export const employeeTone = (status) => ({ Active: "ok", Left: "muted", Inactive: "warn", Suspended: "warn" })[status] || "info";

const PAY_VIEWS = [
	{ value: "Paid", label: "Active paid employees" },
	{ value: "Unpaid", label: "Active unpaid employees" },
];
const STATUSES = ["Active", "Inactive", "Left", "Suspended"];
const knowsPay = (people) => people.some((person) => "is_unpaid" in person);
const inView = (person, view) => {
	if (view === "All") return true;
	if (view === "Paid" || view === "Unpaid") return person.status === "Active" && Boolean(person.is_unpaid) === (view === "Unpaid");
	return person.status === view;
};

export function directoryViews(people) {
	return [
		{ value: "Active", label: "Active employees" },
		...(knowsPay(people) ? PAY_VIEWS : []),
		{ value: "All", label: "All employees" },
		...STATUSES.slice(1).map((value) => ({ value, label: value })),
	].map((view) => ({ ...view, count: people.filter((person) => inView(person, view.value)).length }));
}

export function directoryGroups(people, view, search) {
	const words = search.toLowerCase().split(/\s+/).filter(Boolean);
	const found = people.filter((person) => {
		const text = [person.employee_name, person.name, person.user_id, person.department, person.designation, ...(person.additional_designations || []), person.grade]
			.filter(Boolean).join(" ").toLowerCase();
		return words.every((word) => text.includes(word));
	});
	const shown = view === "Active" && knowsPay(people) ? PAY_VIEWS : directoryViews(people).filter((row) => row.value === view);
	return shown.map(({ value, label }) => ({ value, label, people: found.filter((person) => inView(person, value)) }));
}

// Screens People replaced. The server still sends these links for the Android app.
export function movedPeopleRoute({ path, query = {} }) {
	if (path === "/hr-management") return { path: "/people" };
	if (path === "/hr-management/leave-taken") return { path: "/people", query: { tab: "leave" } };
	if (path === "/team") return { path: "/people", query: { view: "team" } };
	if (path === "/bank-account" && query.enter) return { path: "/people", query: { tab: "bank" } };
}
