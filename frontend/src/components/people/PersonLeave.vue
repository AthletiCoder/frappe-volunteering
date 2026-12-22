<template>
	<div class="space-y-5">
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="notice" class="message-success" role="status">{{ notice }}</p>

		<section class="kit-panel overflow-hidden" aria-labelledby="leave-results">
			<header class="flex flex-wrap items-end justify-between gap-4 border-b border-line px-5 py-4">
				<div>
					<h2 id="leave-results" class="font-display text-lg font-semibold text-ink">Leave taken</h2>
					<p class="mt-1 text-sm text-muted">Approved leave days between two dates.</p>
				</div>
				<form class="flex flex-wrap items-end gap-3" @submit.prevent="loadTaken">
					<label class="field-label">From date<input v-model="fromDate" class="field-input" type="date" :max="toDate || today" :disabled="loadingTaken" required /></label>
					<label class="field-label">To date<input v-model="toDate" class="field-input" type="date" :min="fromDate" :max="today" :disabled="loadingTaken" required /></label>
					<button type="submit" class="btn-secondary" :disabled="loadingTaken">Show</button>
				</form>
			</header>
			<p v-if="loadingTaken" class="px-5 py-6 text-sm text-muted" role="status">Calculating leave taken…</p>
			<template v-else-if="report">
				<div class="flex items-baseline justify-between gap-3 px-5 py-4">
					<span class="text-sm text-muted">Total days taken, {{ timeDate(report.from_date) }} – {{ timeDate(report.to_date) }}</span>
					<strong class="font-display text-2xl tabular-nums text-ink">{{ number(report.total_days) }}</strong>
				</div>
				<table v-if="report.leave_types.length" class="w-full table-fixed text-sm" aria-label="Days taken by leave type">
					<thead class="text-muted">
						<tr><th scope="col" class="px-5 py-3 text-left font-medium">Leave type</th><th scope="col" class="w-32 px-5 py-3 text-right font-medium">Days taken</th></tr>
					</thead>
					<tbody>
						<tr v-for="row in report.leave_types" :key="row.leave_type" class="border-t border-line">
							<th scope="row" class="break-words px-5 py-3 text-left font-medium text-ink">{{ row.leave_type }}</th>
							<td class="px-5 py-3 text-right tabular-nums text-ink">{{ number(row.days) }}</td>
						</tr>
					</tbody>
				</table>
				<p v-else class="px-5 pb-6 text-sm text-muted">No approved leave was taken during this period.</p>
			</template>
		</section>

		<section v-if="person.status === 'Active'" class="form-card space-y-4" aria-labelledby="leave-balance">
			<h2 id="leave-balance" class="form-title">Paid leave balance</h2>
			<p v-if="!person.leave_applies" class="text-sm text-muted">Leave is set to “Not applicable” for this employee. HR can change that in their record.</p>
			<p v-else-if="loadingBalance" class="text-sm text-muted" role="status">Loading balance…</p>
			<template v-else-if="balance">
				<div class="space-y-1 rounded-xl bg-soft p-4 text-sm">
					<p>Current balance: <strong>{{ number(balance.balance) }} days</strong></p>
					<p v-if="balance.allocation">Current allocation: {{ timeDate(balance.allocation.from_date) }} – {{ timeDate(balance.allocation.to_date) }}</p>
					<p v-if="balance.needs_adoption && balance.has_future_leave" class="text-warn">Resolve open or future approved leave before adopting a different year.</p>
				</div>
				<details class="rounded-xl border border-line p-4" :open="balance.needs_adoption">
					<summary class="cursor-pointer text-sm font-medium text-ink">Change this balance</summary>
					<div class="mt-4 space-y-4">
						<label class="field-label">Reason<textarea v-model.trim="reason" rows="2" minlength="10" maxlength="2000" class="field-input"></textarea></label>
						<div class="form-grid">
							<label class="field-label">Adjust by days <span class="font-normal">Use a negative number to reduce</span><input v-model.number="adjustment" type="number" step="0.25" class="field-input" /></label>
							<div class="flex items-end"><button type="button" class="btn-primary" :disabled="busy || reason.length < 10 || !adjustment" @click="adjust">Post balance adjustment</button></div>
						</div>
						<div v-if="balance.needs_adoption" class="space-y-3 border-t border-line pt-5">
							<p class="text-sm">Adoption closes the old allocation as of yesterday, retains its past entries, and starts a new allocation today through the end of the configured leave year. Verify the opening amount before continuing.</p>
							<label class="field-label">Verified opening balance<input v-model.number="opening" type="number" step="0.25" class="field-input" /></label>
							<label class="flex items-start gap-2 text-sm"><input v-model="confirmed" type="checkbox" class="mt-1" /> I checked the opening balance and understand this changes the allocation period.</label>
							<button type="button" class="btn-secondary" :disabled="busy || !confirmed || reason.length < 10 || balance.has_future_leave" @click="adopt">Adopt leave year with this opening balance</button>
						</div>
					</div>
				</details>
			</template>
		</section>
	</div>
</template>

<script setup>
import { onMounted, ref } from "vue";
import { call } from "../../lib/frappe";
import { timeDate } from "../../lib/timeRequests.js";

const props = defineProps({ person: { type: Object, required: true }, today: { type: String, required: true } });
const TAKEN = "volunteering.volunteering.leave_taken_report.get_leave_taken";
const BALANCE = "volunteering.volunteering.hr_leave_balances.";
const employee = props.person.name;
const error = ref(""), notice = ref(""), busy = ref(false);
const fromDate = ref(`${props.today.slice(0, 4)}-01-01`), toDate = ref(props.today), report = ref(null), loadingTaken = ref(false);
const balance = ref(null), loadingBalance = ref(false), adjustment = ref(0), opening = ref(0), reason = ref(""), confirmed = ref(false);
const newKey = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (x) => x.toString(16).padStart(2, "0")).join("");
// The same key is kept until a change succeeds, so a retry cannot post it twice.
let adjustKey = newKey(), adoptKey = newKey();
const number = (value) => Number(value || 0).toLocaleString("en-IN", { maximumFractionDigits: 3 });

function useBalance(value) {
	balance.value = value;
	opening.value = value.balance;
	confirmed.value = false;
}

async function loadTaken() {
	loadingTaken.value = true;
	error.value = "";
	report.value = null;
	try {
		report.value = await call(TAKEN, { employee, from_date: fromDate.value, to_date: toDate.value });
	} catch (e) {
		error.value = e.message;
	} finally {
		loadingTaken.value = false;
	}
}

async function loadBalance() {
	loadingBalance.value = true;
	try {
		useBalance(await call(`${BALANCE}preview_leave_adoption`, { employee }));
	} catch (e) {
		error.value = e.message;
	} finally {
		loadingBalance.value = false;
	}
}

async function change(work, message) {
	if (busy.value) return;
	busy.value = true;
	error.value = notice.value = "";
	try {
		useBalance(await work());
		reason.value = "";
		notice.value = message;
	} catch (e) {
		error.value = e.message;
	} finally {
		busy.value = false;
	}
}

const adjust = () => change(async () => {
	await call(`${BALANCE}adjust_leave_balance`, { employee, days: adjustment.value, reason: reason.value, request_key: adjustKey });
	adjustKey = newKey();
	adjustment.value = 0;
	return call(`${BALANCE}preview_leave_adoption`, { employee });
}, "Leave balance adjusted.");

const adopt = () => change(async () => {
	const result = await call(`${BALANCE}adopt_leave_year`, {
		employee, opening_balance: opening.value, reason: reason.value, expected_allocation: balance.value.allocation?.name, request_key: adoptKey,
	});
	adoptKey = newKey();
	return result;
}, "Leave year adopted with the verified opening balance.");

onMounted(() => {
	void loadTaken();
	if (props.person.status === "Active" && props.person.leave_applies) void loadBalance();
});
</script>
