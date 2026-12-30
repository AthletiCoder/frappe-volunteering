// Budget periods inside April–March financial years. Dates stay as
// "2027-04-01" text so that no time zone can move a period by a day.

export const WHOLE_PROJECT = "Whole project";
export const CUSTOM = "Custom";
export const PERIOD_OPTIONS = [WHOLE_PROJECT, "Monthly", "Quarterly", "Yearly", CUSTOM];
const MONTHS = { Monthly: 1, Quarterly: 3, Yearly: 12 };
const NAMES = [
	"January",
	"February",
	"March",
	"April",
	"May",
	"June",
	"July",
	"August",
	"September",
	"October",
	"November",
	"December",
];

export const periodName = (period) => (period === CUSTOM ? "Custom dates" : period || WHOLE_PROJECT);
export const isPeriodic = (period) => period in MONTHS || period === CUSTOM;

function parts(day) {
	const [year, month] = String(day).split("-").map(Number);
	return { year, month };
}
function isoMonth(year, month) {
	const index = year * 12 + month - 1;
	return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}-01`;
}
export function addMonths(start, count) {
	const { year, month } = parts(start);
	return isoMonth(year, month + count);
}
export function yearStart(day) {
	const { year, month } = parts(day);
	return isoMonth(month < 4 ? year - 1 : year, 4);
}
export function yearPeriods(first, period) {
	const step = MONTHS[period];
	return Array.from({ length: 12 / step }, (_, index) => addMonths(first, index * step));
}
export function periodStart(day, period) {
	return yearPeriods(yearStart(day), period)
		.filter((start) => start <= String(day).slice(0, 10))
		.at(-1);
}
export function yearLabel(first) {
	const { year } = parts(first);
	return `${year}–${String(year + 1).slice(-2)}`;
}
export function periodLabel(start, period) {
	if (period === CUSTOM) return rangeLabel(...String(start).split("/"));
	if (period === "Yearly") return yearLabel(start);
	const { year, month } = parts(start);
	if (period === "Quarterly")
		return `${NAMES[month - 1].slice(0, 3)}–${NAMES[month + 1].slice(0, 3)} ${year}`;
	return `${NAMES[month - 1]} ${year}`;
}

const rounded = (value) => Math.round(Number(value || 0) * 100) / 100;

export function periodsTotal(periods) {
	return rounded(Object.values(periods || {}).reduce((sum, value) => sum + Number(value || 0), 0));
}
// Only real amounts, in date order, so an untouched budget never looks changed.
export function cleanPeriods(periods) {
	return Object.fromEntries(
		Object.entries(periods || {})
			.map(([start, amount]) => [start, rounded(amount)])
			.filter(([, amount]) => amount)
			.sort(([a], [b]) => (a < b ? -1 : 1)),
	);
}
export function splitEqually(total, starts) {
	const amount = rounded(total);
	if (!starts.length) return {};
	const unit = Number.isInteger(amount) ? 1 : 100;
	const share = Math.floor((amount * unit) / starts.length) / unit;
	return Object.fromEntries(
		starts.map((start, index) => [
			start,
			index === starts.length - 1 ? rounded(amount - share * (starts.length - 1)) : share,
		]),
	);
}
// Periods of one year that fall inside the project's dates, or the whole year.
export function activePeriods(first, period, from, to) {
	const all = yearPeriods(first, period);
	const inside = all.filter(
		(start) => (!to || start <= to) && (!from || addMonths(start, MONTHS[period]) > from),
	);
	return inside.length ? inside : all;
}
export function budgetYears(rows, from, to, today) {
	const years = new Set();
	for (const row of rows || [])
		for (const start of Object.keys(row.periods || {})) years.add(yearStart(start));
	const first = yearStart(from || today);
	const last = yearStart(to || from || today);
	// Ten years is far beyond any project here; it only guards a mistyped date.
	for (let year = first, count = 0; year <= last && count < 10; count += 1) {
		years.add(year);
		year = addMonths(year, 12);
	}
	return [...years].sort();
}
// Keep each year's money when the period changes; the split can then be adjusted.
// "starts" are the periods inside the project's dates, which get the money first.
export function convertPeriods(periods, from, to, wholeAmount, starts = []) {
	if (!isPeriodic(to)) return {};
	if (!isPeriodic(from)) return cleanPeriods(splitEqually(wholeAmount, starts));
	if (from === to) return cleanPeriods(periods);
	const result = {};
	for (const [start, amount] of Object.entries(periods || {})) {
		const end = addMonths(start, MONTHS[from]);
		const inside = yearPeriods(yearStart(start), to).filter(
			(target) => target >= start && target < end,
		);
		const during = inside.filter((target) => starts.includes(target));
		const targets = during.length ? during : inside.length ? inside : [periodStart(start, to)];
		for (const [target, share] of Object.entries(splitEqually(amount, targets)))
			result[target] = rounded((result[target] || 0) + share);
	}
	return cleanPeriods(result);
}

// --- Custom dates ---------------------------------------------------------
// A saved period is keyed "2027-04-15/2027-06-30". While editing, amounts are
// kept under the period's id, so changing a date never loses them.

let nextRange = 0;
export const newRange = (from = "", to = "") => ({ id: `new-${++nextRange}`, from, to });

function moveDay(day, count) {
	const date = new Date(`${day}T00:00:00Z`);
	date.setUTCDate(date.getUTCDate() + count);
	return date.toISOString().slice(0, 10);
}
export const nextDay = (day) => moveDay(day, 1);

export function rangeLabel(from, to) {
	if (!from || !to) return "Dates not chosen";
	const words = (day, withYear) => {
		const [year, month, date] = day.split("-").map(Number);
		return `${date} ${NAMES[month - 1].slice(0, 3)}${withYear ? ` ${year}` : ""}`;
	};
	if (from === to) return words(to, true);
	return `${words(from, from.slice(0, 4) !== to.slice(0, 4))} – ${words(to, true)}`;
}
// Every period used by any label, in date order.
export function rangesOf(rows) {
	const keys = new Set((rows || []).flatMap((row) => Object.keys(row.periods || {})));
	return [...keys]
		.filter((key) => key.includes("/"))
		.sort()
		.map((id) => ({ id, from: id.split("/")[0], to: id.split("/")[1] }));
}
const byDate = (ranges) =>
	[...ranges].sort((a, b) => (`${a.from}/${a.to}` < `${b.from}/${b.to}` ? -1 : 1));

// A period without an amount is still sent, so that its dates are kept.
export function rangeAmounts(periods, ranges) {
	return Object.fromEntries(
		byDate(ranges).map((range) => [
			`${range.from}/${range.to}`,
			rounded(periods?.[range.id]),
		]),
	);
}
export function rangeProblem(ranges, finished = false) {
	if (finished && !ranges.length) return "Add at least one budget period.";
	if (finished && ranges.some((range) => !range.from || !range.to))
		return "Choose both dates for each budget period.";
	const dated = byDate(ranges.filter((range) => range.from && range.to));
	const backwards = dated.find((range) => range.to < range.from);
	if (backwards)
		return `The period starting on ${rangeLabel(backwards.from, backwards.from)} ends before it starts.`;
	const index = dated.findIndex((range, at) => at && range.from <= dated[at - 1].to);
	if (index > 0)
		return `${rangeLabel(dated[index - 1].from, dated[index - 1].to)} and ${rangeLabel(dated[index].from, dated[index].to)} overlap. Give each date to one period only.`;
	return "";
}
// Start custom dates from the periods already in use, or from the project's dates.
export function customFrom(rows, period, amounts, from, to) {
	if (!isPeriodic(period)) {
		const range = newRange(from || "", to || "");
		return {
			ranges: [range],
			periods: amounts.map((amount) => ({ [range.id]: rounded(amount) })),
		};
	}
	const cleaned = rows.map((row) => cleanPeriods(row.periods));
	const starts = [...new Set(cleaned.flatMap(Object.keys))].sort();
	const ids = Object.fromEntries(
		starts.map((start) => [
			start,
			newRange(start, moveDay(addMonths(start, MONTHS[period]), -1)),
		]),
	);
	return {
		ranges: starts.length ? Object.values(ids) : [newRange(from || "", to || "")],
		periods: cleaned.map((periods) =>
			Object.fromEntries(
				Object.entries(periods).map(([start, amount]) => [ids[start].id, amount]),
			),
		),
	};
}
// Spread each custom period equally over the months, quarters or years it touches.
export function customTo(periods, ranges, to, starts) {
	const result = {};
	for (const range of ranges) {
		const amount = Number(periods?.[range.id] || 0);
		if (!amount) continue;
		let targets = [];
		if (range.from && range.to >= range.from) {
			const step = MONTHS[to];
			for (
				let start = periodStart(range.from, to);
				start <= range.to && targets.length < 240;
				start = addMonths(start, step)
			)
				targets.push(start);
		} else targets = starts.slice(0, 1);
		for (const [start, share] of Object.entries(splitEqually(amount, targets)))
			result[start] = rounded((result[start] || 0) + share);
	}
	return cleanPeriods(result);
}
