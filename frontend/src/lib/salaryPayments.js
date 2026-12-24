// "December 2026" for a whole month, or the exact dates for anything else.
export function salaryMonth({ start_date, end_date }) {
	const [start, end] = [start_date, end_date].map((value) => new Date(`${value}T12:00:00`));
	const lastDay = new Date(end.getFullYear(), end.getMonth() + 1, 0).getDate();
	const whole = start.getDate() === 1 && end.getDate() === lastDay && start.getMonth() === end.getMonth() && start.getFullYear() === end.getFullYear();
	if (whole) return end.toLocaleDateString("en-IN", { month: "long", year: "numeric" });
	return [start, end].map((value) => value.toLocaleDateString("en-IN", { dateStyle: "medium" })).join(" – ");
}

// A bank payment needs approved bank details, as for every other payment to an employee.
export const payableFrom = (accounts, salary) => accounts.filter((account) => salary?.bank || account.account_type === "Cash");

export const modesFor = (modes, account) => (account ? modes.filter((mode) => mode.type === account.account_type) : []);
