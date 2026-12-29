<template>
	<section v-if="error || data?.settlement || data?.payouts.length" class="form-card space-y-4" aria-labelledby="leave-payouts">
		<h2 id="leave-payouts" class="form-title">Leave payouts</h2>
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="notice" class="message-success" role="status">{{ notice }}</p>
		<template v-if="data">
			<p v-if="data.own" class="text-sm text-muted">Another HR Manager or a System Manager must handle your own leave payout.</p>

			<form v-if="settlement && !settlement.settled" class="space-y-4 rounded-xl border border-line p-4" aria-labelledby="settle-leave" @submit.prevent="settle">
				<div>
					<h3 id="settle-leave" class="font-semibold text-ink">Settle leave on leaving</h3>
					<p class="mt-1 text-sm text-muted">Relieving date: {{ timeDate(settlement.leaving_on) }}</p>
				</div>
				<p v-if="settlement.problem" class="text-sm font-medium text-warn">{{ settlement.problem }}</p>
				<dl v-if="settlement.balance != null" class="space-y-2 text-sm">
					<div class="flex justify-between gap-3"><dt class="text-muted">Earned leave on that day</dt><dd class="tabular-nums text-ink">{{ payoutDays(settlement.balance) }}</dd></div>
					<div v-if="settlement.unearned" class="flex justify-between gap-3"><dt class="text-muted">Credited early, not earned by then</dt><dd class="tabular-nums text-ink">−{{ payoutDays(settlement.unearned) }}</dd></div>
					<div class="flex justify-between gap-3 border-t border-line pt-2 font-semibold text-ink"><dt>To pay out</dt><dd class="tabular-nums">{{ payoutDays(settlement.payable) }}</dd></div>
					<div v-if="settlement.casual" class="flex justify-between gap-3"><dt class="text-muted">Casual leave that ends unpaid</dt><dd class="tabular-nums text-muted">{{ payoutDays(settlement.casual) }}</dd></div>
				</dl>
				<template v-if="!settlement.problem && !data.own">
					<div class="form-grid">
						<label class="field-label">Reason for leaving
							<select v-model="leaving.reason" class="field-input" required :disabled="busy"><option value="" disabled>Choose a reason</option><option v-for="reason in settlement.reasons" :key="reason">{{ reason }}</option></select>
						</label>
						<label v-if="settlement.payable" class="field-label">Average daily rate (₹)
							<input v-model.number="leaving.rate" class="field-input" type="number" step="0.01" min="0.01" max="1000000" required :disabled="busy" />
							<span class="text-xs text-muted">{{ RATE_HELP }}</span>
						</label>
					</div>
					<p v-if="settlement.payable && leaving.reason" class="text-sm text-ink">
						<template v-if="leaving.rate">Amount: <strong>{{ money(payoutAmount(settlement.payable, leaving.rate)) }}</strong>. </template>Pay by {{ timeDate(settlement.due_on[leaving.reason]) }}.
					</p>
					<p v-if="settlement.payable && settlement.salary_done" class="text-sm text-warn">Their last salary is already submitted, so record this payment separately after settling.</p>
					<button class="btn-primary" :disabled="busy">Settle leave</button>
				</template>
			</form>
			<p v-if="settlement?.date_changed" class="text-sm font-medium text-warn">The relieving date changed after the settlement. Cancel the settlement and make it again.</p>

			<ul v-if="data.payouts.length" class="divide-y divide-line border-y border-line">
				<li v-for="row in data.payouts" :key="row.name" class="space-y-3 py-4">
					<div class="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
						<div class="min-w-0">
							<p class="font-medium text-ink">{{ payoutDays(row.days) }}<span v-if="row.rate" class="font-normal text-muted"> × {{ money(row.rate) }}</span></p>
							<p class="text-sm text-muted">{{ payoutKind(row.kind) }} · {{ timeDate(row.leave_date) }}</p>
							<p v-if="row.reason" class="break-words text-sm text-muted">“{{ row.reason }}”</p>
							<p v-if="row.unearned_days" class="text-sm text-muted">{{ payoutDays(row.unearned_days) }} not earned, cancelled</p>
							<p v-if="row.payment_note" class="break-words text-sm text-muted">{{ row.payment_note }}</p>
						</div>
						<div class="text-left sm:text-right">
							<p v-if="row.amount" class="font-semibold tabular-nums text-ink">{{ money(row.amount) }}</p>
							<p class="text-sm" :class="payoutTone(row)">{{ payoutState(row) }}</p>
							<p v-if="row.status === 'To pay' && row.due_on" class="text-sm" :class="row.due_on <= data.today ? 'font-medium text-warn' : 'text-muted'">Pay by {{ timeDate(row.due_on) }}</p>
						</div>
					</div>
					<div v-if="!data.own && payoutActions(row).length && open !== row.name" class="flex flex-wrap gap-2">
						<button v-for="action in payoutActions(row)" :key="action" type="button" class="btn-secondary" :disabled="busy" @click="start(row, action)">{{ ACTIONS[action].button(row) }}</button>
					</div>
					<form v-else-if="open === row.name" class="space-y-3 rounded-xl bg-soft p-4" @submit.prevent="save(row)">
						<p v-if="ACTIONS[form.action].text" class="text-sm text-ink">{{ ACTIONS[form.action].text }}</p>
						<label v-if="['approve', 'rate'].includes(form.action)" class="field-label">Average daily rate (₹)
							<input v-model.number="form.rate" class="field-input" type="number" step="0.01" min="0.01" max="1000000" required :disabled="busy" />
							<span class="text-xs text-muted">{{ RATE_HELP }}</span>
						</label>
						<p v-if="form.rate && ['approve', 'rate'].includes(form.action)" class="text-sm text-ink">Amount: <strong>{{ money(payoutAmount(row.days, form.rate)) }}</strong></p>
						<label v-if="form.action === 'paid'" class="field-label">Paid on<input v-model="form.paid_on" class="field-input" type="date" :max="data.today" required :disabled="busy" /></label>
						<label v-if="ACTIONS[form.action].note" class="field-label">{{ ACTIONS[form.action].note }}<textarea v-model.trim="form.note" class="field-input" rows="2" minlength="10" maxlength="2000" required :disabled="busy" /></label>
						<div class="flex flex-wrap gap-2">
							<button class="btn-primary" :disabled="busy">{{ ACTIONS[form.action].save }}</button>
							<button type="button" class="btn-secondary" :disabled="busy" @click="open = ''">Go back</button>
						</div>
					</form>
				</li>
			</ul>
		</template>
	</section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { call } from "../../lib/frappe";
import { payoutActions, payoutAmount, payoutDays, payoutKind, payoutState, payoutTone } from "../../lib/leavePayouts.js";
import { timeDate } from "../../lib/timeRequests.js";

const props = defineProps({ employee: { type: String, required: true } });
const emit = defineEmits(["changed"]);
const API = "volunteering.volunteering.leave_payouts.";
const RATE_HELP = "Wages for the days worked in the last three months, without overtime, divided by those days.";
const ACTIONS = {
	approve: { button: () => "Approve", save: "Approve payout", done: "Payout approved. It is added to the next salary slip." },
	decline: { button: () => "Decline", save: "Decline request", note: "Reason", done: "Request declined." },
	rate: { button: (row) => (row.rate ? "Change rate" : "Enter rate"), save: "Save rate", done: "Rate saved." },
	paid: { button: () => "Paid separately", save: "Mark as paid", note: "How it was paid, with the reference", done: "Marked as paid.",
		text: "Use this only if it was paid outside the salary slip. It is then left out of the slip. Accounts records the payment itself." },
	unpay: { button: () => "Undo payment", save: "Undo payment", note: "Reason", done: "Payment undone." },
	cancel: { button: (row) => (row.kind === "Leaving" ? "Cancel settlement" : "Cancel payout"), save: "Cancel and return the leave", note: "Reason", done: "Cancelled. The days are back in their balance." },
};

const data = ref(null), error = ref(""), notice = ref(""), busy = ref(false), open = ref("");
const settlement = computed(() => data.value.settlement);
const leaving = reactive({ reason: "", rate: "" });
const form = reactive({ action: "", rate: "", paid_on: "", note: "" });
const money = (value) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(value);

function start(row, action) {
	Object.assign(form, { action, rate: row.rate || "", paid_on: data.value.today, note: "" });
	notice.value = error.value = "";
	open.value = row.name;
}
async function run(method, args, message) {
	if (busy.value) return;
	busy.value = true;
	error.value = notice.value = "";
	try {
		data.value = await call(API + method, args);
		open.value = "";
		if (message) {
			notice.value = message;
			emit("changed");
		}
	} catch (e) {
		error.value = e.message;
	} finally {
		busy.value = false;
	}
}
function save(row) {
	const at = { name: row.name, expected_modified: row.modified }, { action, rate, paid_on, note } = form;
	const [method, args] = {
		approve: ["decide_leave_payout", { decision: "Approved", rate }],
		decline: ["decide_leave_payout", { decision: "Declined", reason: note }],
		rate: ["set_leave_payout_rate", { rate }],
		paid: ["mark_leave_payout_paid", { paid_on, note }],
		unpay: ["undo_leave_payout", { reason: note }],
		cancel: ["undo_leave_payout", { reason: note }],
	}[action];
	return run(method, { ...at, ...args }, ACTIONS[action].done);
}
const settle = () => run("settle_leave", {
	employee: props.employee, leaving_on: settlement.value.leaving_on, payable: settlement.value.payable, leaving_reason: leaving.reason, rate: leaving.rate || 0,
}, "Leave settled.");
onMounted(() => run("get_leave_payouts", { employee: props.employee }));
</script>
