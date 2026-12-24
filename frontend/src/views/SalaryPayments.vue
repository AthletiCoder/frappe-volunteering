<template>
	<div class="mx-auto max-w-6xl space-y-5 pb-6">
		<PageHeader title="Salary payments" eyebrow="Accounts" subtitle="Salaries HR has submitted. Pay from the bank as usual, then record the payment here." />
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="notice" class="message-success" role="status">{{ notice }}</p>
		<p v-if="loading" class="text-sm text-muted" role="status">Loading salaries…</p>

		<template v-if="workspace">
			<section v-if="!workspace.setup.ready" class="form-card space-y-3" aria-labelledby="setup-heading">
				<h2 id="setup-heading" class="form-title">Set up {{ workspace.setup.label || "payroll payable" }}</h2>
				<template v-if="workspace.setup.ledger">
					<p class="text-sm text-muted">This ledger needs the type “Payable” so that it can show what each employee is owed. HR cannot submit salary slips until this is done. Amounts already in the ledger do not change.</p>
					<button type="button" class="btn-primary" :disabled="busy" @click="setUp">Set it up</button>
				</template>
				<p v-else class="text-sm text-muted">Ask HR to choose the payroll payable ledger under HR management → Payroll → Home payroll ledgers.</p>
			</section>

			<div class="segmented" role="tablist" aria-label="Salary payment views">
				<button v-for="tab in tabs" :key="tab.id" type="button" role="tab" :aria-selected="view === tab.id" :class="view === tab.id ? 'btn-primary' : 'btn-secondary'" :disabled="busy" @click="view = tab.id">{{ tab.label }}</button>
			</div>

			<div v-if="view === 'unpaid'" class="grid items-start gap-5" :class="{ 'lg:grid-cols-2': selected }">
				<section class="kit-panel min-w-0 overflow-hidden" aria-label="Salaries to pay">
					<ul v-if="workspace.unpaid.length" class="divide-y divide-line">
						<li v-for="row in workspace.unpaid" :key="row.slip" class="flex flex-wrap items-center justify-between gap-3 px-5 py-4" :class="{ 'bg-soft': selected?.slip === row.slip }">
							<div class="min-w-0">
								<p class="font-semibold text-ink">{{ row.employee_name }}</p>
								<p class="text-sm text-muted">{{ salaryMonth(row) }}<template v-if="row.owed !== row.amount"> · {{ money(row.amount - row.owed) }} of {{ money(row.amount) }} paid</template></p>
							</div>
							<div class="flex items-center gap-3">
								<span class="font-semibold tabular-nums text-ink">{{ money(row.owed) }}</span>
								<span v-if="row.withheld" class="text-sm text-muted">Withheld</span>
								<button v-else type="button" class="btn-secondary" :disabled="busy" :aria-label="`Pay ${row.employee_name}, ${salaryMonth(row)}`" @click="choose(row)">Pay</button>
							</div>
						</li>
					</ul>
					<p v-else class="px-6 py-12 text-center text-sm text-muted">No salaries are waiting to be paid.</p>
					<p v-if="workspace.unpaid.length > 1" class="flex justify-between border-t border-line px-5 py-3 text-sm font-semibold text-ink"><span>Total</span><span class="tabular-nums">{{ money(total) }}</span></p>
				</section>

				<form v-if="selected" ref="panel" class="form-card min-w-0 space-y-4" aria-labelledby="pay-heading" @submit.prevent="pay">
					<div>
						<h2 id="pay-heading" class="form-title">{{ selected.employee_name }}</h2>
						<p class="mt-1 text-sm text-muted">{{ salaryMonth(selected) }} · {{ money(selected.owed) }} to pay</p>
					</div>
					<div class="rounded-xl bg-soft p-4 text-sm">
						<dl v-if="selected.bank" class="space-y-1">
							<div v-for="[label, value] in bankRows" :key="label" class="flex justify-between gap-3"><dt class="text-muted">{{ label }}</dt><dd class="min-w-0 break-words text-right font-medium text-ink">{{ value }}</dd></div>
						</dl>
						<p v-else class="text-ink">This employee has no approved bank details, so only a cash payment can be recorded. <RouterLink class="font-semibold underline" :to="`/people/${encodeURIComponent(selected.employee)}?tab=bank`">See their bank details</RouterLink></p>
					</div>
					<div class="grid gap-4 sm:grid-cols-2">
						<label class="field-label">Paid from *
							<select v-model="form.paid_from" class="field-input" required @change="accountChanged">
								<option value="" disabled>Choose an account</option>
								<option v-for="account in payable" :key="account.name" :value="account.name">{{ account.account_name }} · {{ account.account_type }}</option>
							</select>
						</label>
						<label class="field-label">Amount *<input v-model.number="form.amount" class="field-input" type="number" min="0.01" step="0.01" :max="selected.owed" required /></label>
						<label class="field-label">Payment date *<input v-model="form.posting_date" class="field-input" type="date" :max="workspace.today" required /></label>
						<label class="field-label">Payment mode
							<select v-model="form.mode_of_payment" class="field-input">
								<option value="">Not specified</option>
								<option v-for="mode in modes" :key="mode.name" :value="mode.name">{{ mode.name }}</option>
							</select>
						</label>
						<label v-if="fromBank" class="field-label sm:col-span-2">Transaction reference *<input v-model.trim="form.reference_no" class="field-input" maxlength="140" required /></label>
					</div>
					<p class="text-sm text-muted">This records the payment in the accounts. It does not send any money. The employee is emailed that the payment is complete.</p>
					<div class="flex flex-wrap justify-end gap-2">
						<button type="button" class="btn-secondary" :disabled="busy" @click="selected = null">Cancel</button>
						<button class="btn-primary" :disabled="busy">{{ busy ? "Recording…" : "Record payment" }}</button>
					</div>
				</form>
			</div>

			<section v-else class="kit-panel min-w-0 overflow-hidden" aria-label="Salary payments made">
				<ul v-if="workspace.payments.length" class="divide-y divide-line">
					<li v-for="row in workspace.payments" :key="row.name + row.end_date" class="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
						<div class="min-w-0">
							<p class="font-semibold text-ink">{{ row.employee_name }} <span class="font-normal text-muted">· {{ salaryMonth(row) }}</span></p>
							<p class="break-words text-sm text-muted">{{ [`Paid ${day(row.posting_date)}`, row.paid_from, row.mode_of_payment, row.reference_no, row.name].filter(Boolean).join(" · ") }}</p>
						</div>
						<span class="font-semibold tabular-nums text-ink">{{ money(row.amount) }}</span>
					</li>
				</ul>
				<p v-else class="px-6 py-12 text-center text-sm text-muted">No salary payments yet.</p>
				<p v-if="workspace.payments.length" class="border-t border-line px-5 py-3 text-xs text-muted">Recorded one wrongly? Cancel its Payment Entry in Desk and the salary returns to the list to pay.</p>
			</section>
		</template>
	</div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref } from "vue";
import { RouterLink } from "vue-router";
import PageHeader from "../components/PageHeader.vue";
import { call } from "../lib/frappe";
import { modesFor, payableFrom, salaryMonth } from "../lib/salaryPayments";

const API = "volunteering.volunteering.salary_payments_portal.";
const workspace = ref(null), selected = ref(null), panel = ref(null), view = ref("unpaid");
const loading = ref(true), busy = ref(false), error = ref(""), notice = ref("");
const form = reactive({ paid_from: "", amount: "", posting_date: "", mode_of_payment: "", reference_no: "" });

const tabs = computed(() => [{ id: "unpaid", label: `To pay (${workspace.value.unpaid.length})` }, { id: "paid", label: "Paid" }]);
const total = computed(() => workspace.value.unpaid.reduce((sum, row) => sum + row.owed, 0));
const payable = computed(() => payableFrom(workspace.value.accounts, selected.value));
const account = computed(() => payable.value.find((row) => row.name === form.paid_from));
const fromBank = computed(() => account.value?.account_type === "Bank");
const modes = computed(() => modesFor(workspace.value.modes, account.value));
const bankRows = computed(() => {
	const { account_holder_name, bank_name, branch, account_type, account_number, ifsc } = selected.value.bank;
	return [["Name", account_holder_name], ["Account number", account_number], ["IFSC", ifsc], ["Bank", [bank_name, branch].filter(Boolean).join(", ")], ["Type", account_type]].filter(([, value]) => value);
});
const money = (value) => Number(value || 0).toLocaleString("en-IN", { style: "currency", currency: "INR" });
const day = (value) => new Date(`${value}T12:00:00`).toLocaleDateString("en-IN", { dateStyle: "medium" });

async function run(work) {
	if (busy.value) return;
	busy.value = true;
	error.value = "";
	notice.value = "";
	try {
		await work();
	} catch (err) {
		error.value = err.message;
	} finally {
		busy.value = false;
		loading.value = false;
		if (error.value || notice.value) window.scrollTo({ top: 0, behavior: "smooth" });
	}
}

onMounted(() => run(async () => { workspace.value = await call(API + "get_salary_payments"); }));

function choose(row) {
	selected.value = row;
	// The account, mode and date stay for the next person; only the amount and reference are theirs.
	Object.assign(form, { amount: row.owed, reference_no: "", posting_date: form.posting_date || workspace.value.today });
	if (!payable.value.some((option) => option.name === form.paid_from)) form.paid_from = "";
	accountChanged();
	nextTick(() => panel.value?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
}

function accountChanged() {
	if (!modes.value.some((mode) => mode.name === form.mode_of_payment)) form.mode_of_payment = "";
}

function setUp() {
	return run(async () => {
		workspace.value = await call(API + "set_up_payroll_payable");
		notice.value = "Set up. HR can now submit salary slips.";
	});
}

function pay() {
	return run(async () => {
		const { employee_name, slip, owed, bank } = selected.value;
		const { reference_no, ...rest } = form;
		const result = await call(API + "pay_salary", {
			slip, expected_owed: owed, payment: { ...rest, ...(fromBank.value ? {
				reference_no, reference_date: form.posting_date, party_bank_account: bank?.bank_account,
			} : {}) },
		});
		workspace.value = result.workspace;
		selected.value = null;
		notice.value = `${money(result.amount)} to ${employee_name} recorded as ${result.payment_entry}.`;
	});
}
</script>
