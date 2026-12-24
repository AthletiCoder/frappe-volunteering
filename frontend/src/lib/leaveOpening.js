// Leave remaining when the new leave policy starts, as HR types it.
const round = (value) => Math.round(value * 1000) / 1000;

/** What an entry means: days carried over, days paid out above the limit, and the first balance. Empty until a number is typed. */
export function openingResult(row, limit, credit) {
	if (row.remaining === "" || row.remaining == null || !Number.isFinite(Number(row.remaining))) return null;
	const remaining = Number(row.remaining), paidOut = Math.max(0, round(remaining - limit));
	return { carried: round(remaining - paidOut), paidOut, amount: Math.round(paidOut * Number(row.rate || 0) * 100) / 100, total: round(remaining - paidOut + credit) };
}

export function openingRow(row) {
	return { ...row, remaining: row.opening ? row.opening.remaining_days : "", rate: row.opening?.payout_rate || "" };
}

export function openingChanged(row) {
	if (row.remaining === "" || row.remaining == null) return false;
	return !row.opening || Number(row.remaining) !== row.opening.remaining_days || Number(row.rate || 0) !== Number(row.opening.payout_rate || 0);
}
