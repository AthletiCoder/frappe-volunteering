// The holiday list HR edits for one year. Rows keep what is saved, so only real changes are sent.
export const holidayRow = (row = {}) => ({
	name: row.name || "", modified: row.modified || "", kind: row.kind || "Fixed",
	holiday_name: row.holiday_name || "", holiday_date: row.holiday_date || "",
	saved_name: row.name ? row.holiday_name : "", saved_date: row.name ? row.holiday_date : "", removed: false,
});

/** Past dates are records and cannot change. */
export const isLocked = (row, today) => Boolean(row.name && row.saved_date < today);

const changed = (row) => !row.name || row.holiday_name.trim() !== row.saved_name || row.holiday_date !== row.saved_date;

export function holidayChanges(rows) {
	return {
		rows: rows.filter((row) => !row.removed && changed(row)).map(({ name, modified, holiday_name, holiday_date }) => ({ name, modified, holiday_name: holiday_name.trim(), holiday_date })),
		removed: rows.filter((row) => row.removed).map(({ name, modified }) => ({ name, modified })),
	};
}

/** National holidays not on the list yet, leaving out dates that have passed. */
export const missingNational = (rows, national, today) => national.filter((holiday) => holiday.holiday_date >= today && !rows.some((row) => !row.removed && row.holiday_date === holiday.holiday_date));

/** Last year's festivals to date again, without the ones already on the list. */
export function missingFestivals(rows, names) {
	const present = new Set(rows.filter((row) => !row.removed).map((row) => row.holiday_name.trim().toLowerCase()));
	return names.filter((name) => !present.has(name.trim().toLowerCase()));
}
