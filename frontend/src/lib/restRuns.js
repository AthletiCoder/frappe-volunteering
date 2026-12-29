// More than 10 working days in a row without a full day off. The screens warn; they never block.
const parts = (value) => new Date(`${value}T00:00:00Z`);
const format = (value, options) => new Intl.DateTimeFormat("en-IN", { ...options, timeZone: "UTC" }).format(parts(value));

export function runDates({ from_date: from, to_date: to }) {
	const sameMonth = from.slice(0, 7) === to.slice(0, 7);
	return `${format(from, sameMonth ? { day: "numeric" } : { day: "numeric", month: "short" })} to ${format(to, { day: "numeric", month: "short" })}`;
}

const limit = (run) => `The limit is ${run.limit} days.`;
export const ownRunText = (run) => `You are due to work ${run.days} days in a row, ${runDates(run)}, without a full day off. ${limit(run)} Ask for a rest day before then.`;
export const teamRunText = (run, today) => `${run.to_date < today ? "worked" : "is due to work"} ${run.days} days in a row, ${runDates(run)}`;
export const requestRunText = (run) => `This would mean ${run.days} working days in a row, ${runDates(run)}, without a full day off. ${limit(run)}`;
