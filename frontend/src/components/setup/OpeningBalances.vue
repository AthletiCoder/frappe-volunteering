<template>
	<div class="space-y-5">
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="notice" class="message-success" role="status">{{ notice }}</p>
		<p v-if="!data && !error" class="text-sm text-muted" role="status">Loading balances…</p>
		<p v-else-if="data && !data.start" class="text-sm text-muted">Opening balances are needed only when a leave policy with yearly credits starts.</p>
		<form v-else-if="data" class="form-card space-y-5" @submit.prevent="save">
			<div>
				<h2 class="form-title">Leave remaining on {{ timeDate(data.start) }}</h2>
				<p class="mt-1 text-sm text-muted">{{ data.started
					? `The new leave policy began on ${timeDate(data.start)}. A balance you enter now is added at once and then changes only through an adjustment in People.`
					: `Enter the leave each person has left from earlier years. You can change it until ${timeDate(data.start)}, when it is added as earned leave.` }}</p>
				<p class="mt-1 text-sm text-muted">Up to {{ number(data.limit) }} days carry over. Days above that are paid out at the average daily rate you enter.</p>
			</div>
			<div class="flex flex-wrap items-end justify-between gap-3">
				<p class="text-sm font-medium" :class="missing ? 'text-warn' : 'text-ink'" role="status">{{ missing ? `${missing} of ${rows.length} people still need a balance` : "Everyone has a balance" }}</p>
				<button v-if="copyable.length" type="button" class="btn-secondary" :disabled="busy" @click="copy">Copy current balances ({{ copyable.length }})</button>
			</div>
			<p v-if="!rows.length" class="text-sm text-muted">No active employee has leave turned on.</p>
			<ul class="divide-y divide-line border-y border-line">
				<li v-for="row in rows" :key="row.employee" class="grid gap-x-4 gap-y-3 py-4 md:grid-cols-[minmax(0,1fr)_9rem_9rem_minmax(0,1.2fr)]">
					<div class="min-w-0">
						<p class="break-words text-sm font-semibold text-ink">{{ row.employee_name }}</p>
						<p class="text-xs text-muted">{{ row.employee }}</p>
						<p class="mt-1 text-xs text-muted">System balance on {{ timeDate(data.before) }}: {{ number(row.current_balance) }}</p>
						<p v-if="row.current_balance < 0 && !row.opening && !row.own" class="mt-1 text-xs font-medium text-warn">Below zero. Decide what to carry over.</p>
						<p v-if="row.balance_changed && !row.added" class="mt-1 text-xs font-medium text-warn">This was {{ number(row.previous_balance) }} when the balance was entered. Check it again.</p>
					</div>
					<p v-if="row.own" class="text-sm text-muted md:col-span-3">Your own balance must be entered by another HR Manager or a System Manager.<span v-if="row.opening"> Entered: {{ number(row.opening.remaining_days) }} days.</span></p>
					<template v-else>
						<label class="field-label">Days remaining<input v-model.number="row.remaining" class="field-input" type="number" step="0.25" min="-366" max="366" :disabled="busy || row.added" /></label>
						<label v-if="result(row)?.paidOut" class="field-label">Average daily rate<input v-model.number="row.rate" class="field-input" type="number" step="0.01" min="0" max="1000000" :disabled="busy" /></label>
						<span v-else class="hidden md:block" aria-hidden="true"></span>
						<div class="self-center text-sm text-muted">
							<template v-if="result(row)">
								<p>{{ row.added ? "Added" : "Starts with" }} {{ number(result(row).carried) }}{{ firstCredit ? ` + ${number(firstCredit)} new = ` : "" }}<strong v-if="firstCredit" class="text-ink">{{ number(result(row).total) }} earned days</strong></p>
								<p v-if="result(row).paidOut" :class="{ 'text-warn': !row.rate }">Pay out {{ number(result(row).paidOut) }} days{{ row.rate ? `: ${money(result(row).amount)}. Added to their first salary slip under this policy.` : ". Enter the rate to see the amount." }}</p>
							</template>
							<p v-else class="text-warn">Not entered yet</p>
						</div>
					</template>
				</li>
			</ul>
			<div class="flex flex-wrap items-center justify-end gap-3">
				<span v-if="changed.length" class="text-sm text-muted">{{ changed.length }} unsaved</span>
				<button class="btn-primary" :disabled="busy || !changed.length">{{ busy ? "Saving…" : "Save balances" }}</button>
			</div>
		</form>
	</div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";
import { call } from "../../lib/frappe";
import { openingChanged, openingResult, openingRow } from "../../lib/leaveOpening.js";
import { timeDate } from "../../lib/timeRequests.js";

const API = "volunteering.volunteering.hr_leave_opening.";
const data = ref(null), rows = ref([]), busy = ref(false), error = ref(""), notice = ref("");
const number = (value) => Number(value || 0).toLocaleString("en-IN", { maximumFractionDigits: 3 });
const money = (value) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(value);
const firstCredit = computed(() => data.value.first_credits.earned);
const result = (row) => openingResult(row, data.value.limit, firstCredit.value);
const missing = computed(() => rows.value.filter((row) => !row.opening).length);
const changed = computed(() => rows.value.filter((row) => !row.own && openingChanged(row)));
const empty = (row) => row.remaining === "" || row.remaining == null;
// HR decides each minus balance, so those are left blank.
const copyable = computed(() => rows.value.filter((row) => !row.own && !row.opening && empty(row) && row.current_balance >= 0));

function use(value) {
	data.value = value;
	rows.value = value.rows.map(openingRow);
}
// Quarter days are the smallest step a balance can have.
function copy() {
	for (const row of copyable.value) row.remaining = Math.round(row.current_balance * 4) / 4;
}

async function run(work) {
	if (busy.value) return;
	busy.value = true;
	error.value = notice.value = "";
	try {
		await work();
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		busy.value = false;
		window.scrollTo({ top: 0, behavior: "smooth" });
	}
}
const save = () => run(async () => {
	const count = changed.value.length;
	use(await call(`${API}save_leave_openings`, { rows: changed.value.map((row) => ({
		employee: row.employee, remaining_days: row.remaining, payout_rate: row.rate || 0, expected_modified: row.opening?.modified || "",
	})) }));
	notice.value = `Saved ${count} opening ${count === 1 ? "balance" : "balances"}.`;
});
onMounted(() => run(async () => use(await call(`${API}get_leave_openings`))));
</script>
