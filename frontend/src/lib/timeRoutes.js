// Older links to the time screens. The server still sends them for the Android app,
// and people have them in bookmarks and notifications.
const pick = (query, keys) => Object.fromEntries(keys.filter((key) => query[key]).map((key) => [key, query[key]]));

export function movedTimeRoute({ path, query = {} }) {
	// /work-logs only opens one log now; the calendars live in My time and Team time.
	if (path === "/work-logs" && !query.log && !query.new) {
		return query.view === "team"
			? { path: "/team-time", query: { view: "month", ...pick(query, ["month", "employee"]) } }
			: { path: "/my-time", query: pick(query, ["month"]) };
	}
	if (path === "/time-leave" && query.view !== "policy") {
		if (query.view === "team") return { path: "/team-time" };
		return { path: "/my-time", query: query.type ? { type: query.type } : { view: "requests" } };
	}
}
