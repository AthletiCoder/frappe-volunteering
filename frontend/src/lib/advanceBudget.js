// Words and proportions for the budget an advance approver sees.
import { formatMoney } from "./money.js";

const PERIOD_WORDS = { Monthly: "month", Quarterly: "quarter", Yearly: "year" };
export const periodWord = (period) => PERIOD_WORDS[period] || "period";

// "₹40,000 approved + ₹5,000 left over from before"
export function budgetHint(figures) {
	const parts = [`${formatMoney(figures.approved)} approved`];
	if (figures.brought_forward > 0) parts.push(`+ ${formatMoney(figures.brought_forward)} left over from before`);
	if (figures.brought_forward < 0) parts.push(`− ${formatMoney(-figures.brought_forward)} overspent before`);
	if (figures.moved_on > 0) parts.push(`− ${formatMoney(figures.moved_on)} moved to the next year`);
	return parts.length > 1 ? parts.join(" ") : "";
}

// Everything that uses the budget, as parts of one bar. The bar grows past the
// budget when the request does not fit, and "limit" marks where the budget ends.
export function budgetParts(budget) {
	const { now } = budget;
	const parts = [
		{ key: "spent", label: "Spent", amount: now.spent },
		{ key: "pending", label: "Bills waiting for approval", amount: now.pending },
		{ key: "advances", label: "Advances not billed yet", amount: budget.held + budget.to_pay },
		{ key: "request", label: "This request", amount: budget.request },
	];
	const used = parts.reduce((sum, part) => sum + part.amount, 0);
	const whole = Math.max(used, now.available, 0) || 1;
	return {
		parts: parts.map((part) => ({ ...part, width: (part.amount / whole) * 100 })),
		limit: used > now.available && now.available > 0 ? (now.available / whole) * 100 : null,
	};
}

export function usedPercent(row) {
	return row.available > 0 ? Math.round(((row.spent + row.pending) / row.available) * 100) : null;
}
