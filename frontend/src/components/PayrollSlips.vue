<template>
	<div class="space-y-5">
		<p v-if="error" role="alert" class="message-error">{{ error }}</p>
		<p v-if="notice" role="status" class="message-success">{{ notice }}</p>
		<form class="form-card space-y-4" @submit.prevent="generate">
			<div>
				<h2 class="form-title">Salary slips</h2>
				<p class="mt-1 text-sm text-muted">Generate, review and submit individual salary slips.</p>
			</div>
			<div class="grid items-end gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,0.55fr)_auto]">
				<label class="field-label min-w-0">Employee
					<select v-model="employee" aria-label="Salary slip employee" class="field-input" :disabled="busy || !people" required>
						<option value="">Choose employee</option>
						<option v-for="person in people" :key="person.name" :value="person.name">
							{{ person.employee_name }} · {{ person.name }}{{ person.status !== 'Active' ? ` · ${person.status}` : '' }}
						</option>
					</select>
				</label>
				<label class="field-label min-w-0">Payroll month
					<input v-model="month" aria-label="Salary slip month" type="month" class="field-input" :disabled="busy" required />
				</label>
				<button v-if="canGenerate" class="btn-primary" :disabled="busy || !employee || !month || !canGenerateEmployee">
					{{ existingSlip ? 'View existing slip' : 'Generate draft salary slip' }}
				</button>
			</div>
		</form>

		<div v-if="employee" class="grid items-start gap-5 lg:grid-cols-[minmax(0,0.58fr)_minmax(0,1fr)]">
			<section class="form-card min-w-0 space-y-3" aria-labelledby="slip-history-heading">
				<h2 id="slip-history-heading" class="form-title">{{ month.slice(0, 4) }} slip history</h2>
				<p v-if="!slips.length" class="text-sm text-muted">{{ busy ? 'Loading salary slips…' : 'No slips for this year.' }}</p>
				<ul v-else class="divide-y divide-line">
					<li v-for="row in slips" :key="row.name">
						<button type="button" class="flex w-full items-center justify-between gap-3 rounded-xl px-3 py-3 text-left hover:bg-soft" :class="{ 'bg-soft': slip?.name === row.name }" :aria-current="slip?.name === row.name ? 'true' : undefined" :disabled="busy" @click="view(row.name)">
							<span class="min-w-0">
								<span class="block font-medium text-ink">{{ period(row.start_date, row.end_date) }}</span>
								<span class="block break-words text-xs text-muted">{{ row.name }}</span>
							</span>
							<span class="shrink-0 rounded-full bg-soft px-2 py-1 text-xs font-medium text-ink">{{ status(row) }}</span>
						</button>
					</li>
				</ul>
			</section>

			<article v-if="slip" class="form-card min-w-0 space-y-5" aria-labelledby="selected-slip-heading">
				<header class="flex flex-wrap items-start justify-between gap-3">
					<div class="min-w-0">
						<h2 id="selected-slip-heading" class="form-title">{{ slip.employee_name }}</h2>
						<p class="mt-1 text-sm text-muted">{{ period(slip.start_date, slip.end_date) }}</p>
						<p class="break-words text-xs text-muted">{{ slip.name }}</p>
					</div>
					<span class="rounded-full bg-soft px-3 py-1 text-sm font-medium text-ink">{{ status(slip) }}</span>
				</header>
				<p v-if="slip.needs_calendar_recalculation" class="rounded-xl bg-soft p-3 text-sm text-ink">This draft was saved with an earlier payroll calculation. Recalculate it to include paid weekly offs.</p>
				<div class="grid gap-3 rounded-xl bg-soft p-4 sm:grid-cols-3">
					<dl v-for="[label, amount] in [['Gross pay', slip.gross_pay], ['Total deductions', totalDeductions], ['Take-home pay', slip.net_pay]]" :key="label">
						<dt class="text-sm text-muted">{{ label }}</dt>
						<dd class="text-xl font-semibold tabular-nums text-ink">{{ money(amount) }}</dd>
					</dl>
				</div>
				<details v-if="slip.attendance_review?.length" class="rounded-xl border border-line p-4" :key="`review-${slip.name}`">
					<summary class="cursor-pointer font-semibold text-ink">
						Attendance review <span class="ml-1 text-sm font-normal text-muted">{{ pendingDates.length ? `${pendingDates.length} to review` : 'Up to date' }}</span>
					</summary>
					<form class="mt-3 space-y-3" @submit.prevent="saveAttendanceDecision">
						<label class="field-label">Scheduled work date
							<select v-model="reviewDate" class="field-input" required :disabled="busy">
								<option value="">Choose a date</option>
								<option v-for="record in reviewDates" :key="record.date" :value="record.date">
									{{ day(record.date) }} · {{ reviewStatus(record) }}
								</option>
							</select>
						</label>
						<template v-if="selectedReview">
							<p class="text-sm text-muted">{{ reviewEvidence(selectedReview) }}</p>
							<p v-if="selectedReview.reason" class="text-sm text-muted">{{ selectedReview.reason }} · {{ selectedReview.reviewed_by }}</p>
							<div class="grid gap-3 sm:grid-cols-2">
								<label class="field-label">Payroll decision
									<select v-model="decision" class="field-input" required :disabled="busy">
										<option value="">Choose a decision</option>
										<option value="Exempt">Paid exemption</option>
										<option value="Unpaid">Verified unpaid absence</option>
									</select>
								</label>
								<label v-if="decision === 'Unpaid'" class="field-label">Unpaid portion of the day
									<input v-model.number="unpaidDays" class="field-input" type="number" min="0.000001" :max="selectedReview.available_days" step="0.000001" required :disabled="busy" />
									<span class="text-xs text-muted">Enter 1 for a full day or 0.5 for half a day.</span>
								</label>
							</div>
							<label class="field-label">Reason for decision<textarea v-model.trim="reviewReason" class="field-input" rows="2" minlength="10" maxlength="2000" required :disabled="busy" /></label>
							<button class="btn-secondary" :disabled="busy">Save decision and recalculate</button>
						</template>
					</form>
				</details>
				<section v-if="slip.calculation" class="space-y-3 rounded-xl border border-line p-4" aria-labelledby="payable-days-heading">
					<h3 id="payable-days-heading" class="font-semibold text-ink">Payable days calculation</h3>
					<dl class="space-y-2 text-sm">
						<div v-for="[label, value] in dayAdjustments" :key="label" class="flex justify-between gap-3">
							<dt class="text-muted">{{ label }}</dt>
							<dd class="shrink-0 tabular-nums text-ink">{{ value }}</dd>
						</div>
						<div class="flex justify-between gap-3 border-t border-line pt-2 font-semibold text-ink">
							<dt>Payable days</dt>
							<dd class="tabular-nums">{{ number(slip.payment_days) }}</dd>
						</div>
					</dl>
					<p v-if="slip.calculation.timesheet" class="text-sm text-muted">
						Timesheet pay · {{ number(slip.calculation.timesheet.hours) }} hours × {{ money(slip.calculation.timesheet.rate) }} per hour
					</p>
					<details v-if="slip.calculation.attendance.length" class="border-t border-line pt-3 text-sm" :key="slip.name">
						<summary class="cursor-pointer font-medium text-ink">Attendance and leave dates</summary>
						<p class="mt-2 text-xs text-muted">Current attendance records for the slip period.</p>
						<dl class="mt-1 divide-y divide-line">
							<div v-for="record in slip.calculation.attendance" :key="record.attendance_date" class="flex justify-between gap-3 py-2">
								<dt class="shrink-0 text-muted">{{ day(record.attendance_date) }}</dt>
								<dd class="min-w-0 break-words text-right text-ink">{{ attendanceLabel(record) }}</dd>
							</div>
						</dl>
					</details>
				</section>
				<section v-for="[heading, rows] in breakdown" :key="heading" class="space-y-2">
					<h3 class="font-semibold text-ink">{{ heading }}</h3>
					<dl v-if="rows.length" class="divide-y divide-line">
						<div v-for="(row, index) in rows" :key="index" class="flex justify-between gap-3 py-2 text-sm">
							<dt class="min-w-0 break-words text-ink">
								{{ row.component === 'SF Home Basic' ? 'Basic pay' : row.component }}
								<span v-if="row.proration_base != null" class="block text-xs tabular-nums text-muted">{{ money(row.proration_base) }} × {{ number(slip.payment_days) }} ÷ {{ number(slip.calculation.payroll_days) }}</span>
								<span v-if="!row.included_in_total" class="block text-xs text-muted">Informational</span>
							</dt>
							<dd class="shrink-0 tabular-nums text-ink">{{ money(row.amount) }}</dd>
						</div>
					</dl>
					<p v-else class="text-sm text-muted">None for this period.</p>
				</section>
				<section v-if="slip.accounting" class="space-y-3 rounded-xl border border-line p-4" aria-labelledby="accounting-heading">
					<h3 id="accounting-heading" class="font-semibold text-ink">Accounts</h3>
					<template v-if="slip.accounting.status === 'planned'">
						<div v-if="slip.accounting.problems.length" class="space-y-1 text-sm text-ink">
							<p class="font-medium">Set these up before submitting:</p>
							<ul class="list-disc space-y-1 pl-5"><li v-for="problem in slip.accounting.problems" :key="problem">{{ problem }}</li></ul>
						</div>
						<template v-else-if="slip.accounting.rows.length">
							<p class="text-sm text-muted">Recorded when you submit, dated {{ day(slip.accounting.posting_date) }}.</p>
							<table class="w-full text-sm">
								<thead><tr class="text-left text-xs text-muted"><th class="pb-1 font-medium">Ledger</th><th class="pb-1 text-right font-medium">Debit</th><th class="pb-1 text-right font-medium">Credit</th></tr></thead>
								<tbody class="divide-y divide-line">
									<tr v-for="(row, index) in slip.accounting.rows" :key="index">
										<td class="min-w-0 break-words py-2 pr-2 text-ink">{{ row.ledger }}</td>
										<td class="py-2 pl-2 text-right tabular-nums text-ink">{{ row.debit ? money(row.debit) : '' }}</td>
										<td class="py-2 pl-2 text-right tabular-nums text-ink">{{ row.credit ? money(row.credit) : '' }}</td>
									</tr>
								</tbody>
							</table>
							<p v-if="slip.employer_contributions.length" class="text-xs text-muted">Employer contributions are not included. Accounts records those separately.</p>
						</template>
						<p v-else class="text-sm text-muted">Nothing to record, as there is no pay on this slip.</p>
					</template>
					<p v-else-if="slip.accounting.status === 'posted'" class="text-sm text-muted">Recorded on {{ day(slip.accounting.posting_date) }} as {{ slip.accounting.journal_entry }}.<template v-if="slip.accounting.owed != null"> {{ slip.accounting.owed > 0 ? `${money(slip.accounting.owed)} is still to be paid by Accounts.` : 'Paid.' }}</template></p>
					<p v-else-if="slip.accounting.status === 'missing'" class="text-sm text-ink">This salary is not linked to an entry in the accounts. Ask Accounts whether it was recorded separately.</p>
					<p v-else class="text-sm text-muted">Nothing to record, as there is no pay on this slip.</p>
				</section>
				<footer v-if="slip.docstatus === 0 && (slip.can_submit || slip.in_payroll_run || slip.can_recalculate)" class="flex flex-wrap items-center gap-3 border-t border-line pt-4">
					<button v-if="slip.can_recalculate" type="button" class="btn-secondary" :disabled="busy" @click="recalculate()">Recalculate draft</button>
					<p v-if="slip.in_payroll_run" class="text-sm text-muted">This slip is submitted with its payroll run.</p>
					<template v-else-if="slip.can_submit">
						<button type="button" class="btn-primary" :disabled="busy || !!pendingDates.length || slip.needs_calendar_recalculation || !!slip.accounting?.problems.length" @click="submitDialog.showModal()">Submit salary slip</button>
						<p v-if="pendingDates.length" class="basis-full text-sm text-muted">Resolve the pending work dates before submitting.</p>
						<dialog ref="submitDialog" role="alertdialog" aria-labelledby="submit-slip-title" aria-describedby="submit-slip-details" class="form-card m-auto w-11/12 max-w-md space-y-4 text-ink backdrop:bg-black/50">
							<h2 id="submit-slip-title" class="form-title">Submit salary slip?</h2>
							<div id="submit-slip-details" class="space-y-2 text-sm text-muted">
								<p>{{ slip.employee_name }} · {{ period(slip.start_date, slip.end_date) }}</p>
								<p>Submitting finalises this slip and makes it available to the employee under My payslips.</p>
								<p v-if="slip.accounting?.rows.length">It also records the salary in the accounts, dated {{ day(slip.accounting.posting_date) }}, with {{ money(slip.net_pay) }} to pay the employee.</p>
								<p v-if="slip.emails_on_submit">Payroll settings also send a copy to the employee’s preferred email address, if set.</p>
							</div>
							<form class="flex flex-wrap justify-end gap-2" @submit.prevent="submit">
								<button type="button" class="btn-secondary" autofocus @click="submitDialog.close()">Cancel</button>
								<button class="btn-primary">Submit salary slip</button>
							</form>
						</dialog>
					</template>
				</footer>
			</article>
		</div>

		<details v-if="canGenerate" class="form-card" @toggle="loadLedgers">
			<summary class="cursor-pointer font-medium text-ink">Home payroll ledgers</summary>
			<p v-if="ledgerError" role="alert" class="message-error mt-3">{{ ledgerError }}</p>
			<form v-if="ledgers" class="mt-4 space-y-3" @submit.prevent="saveLedgers">
				<p class="text-sm text-muted">When a slip is submitted, Basic pay is recorded in the expense ledger and the amount to pay in the payable ledger.</p>
				<div class="grid gap-3 sm:grid-cols-2">
					<label class="field-label">Salary expense ledger
						<select v-model="ledgers.expense" aria-label="Salary expense ledger" class="field-input" required>
							<option value="">Choose ledger</option>
							<option v-for="account in ledgers.expense_options" :key="account.name" :value="account.name">{{ account.label }}</option>
						</select>
					</label>
					<label class="field-label">Home payroll payable ledger
						<select v-model="ledgers.payable" aria-label="Home payroll payable ledger" class="field-input" required>
							<option value="">Choose ledger</option>
							<option v-for="account in ledgers.payable_options" :key="account.name" :value="account.name">{{ account.label }}</option>
						</select>
					</label>
				</div>
				<label class="field-label">Reason for changing Home payroll ledgers
					<textarea v-model.trim="ledgerReason" class="field-input" rows="2" minlength="10" required />
				</label>
				<button class="btn-secondary" :disabled="savingLedgers">Save Home payroll ledgers</button>
			</form>
		</details>
	</div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import { call } from '../lib/frappe';

defineProps({ canGenerate: Boolean });
const employee = defineModel('employee', { type: String, required: true });
const month = defineModel('month', { type: String, required: true });
const api = 'volunteering.volunteering.salary_slips_portal.';
const people = ref(null), slips = ref([]), slip = ref(null);
const busy = ref(false), error = ref(''), notice = ref(''), canGenerateEmployee = ref(false);
const submitDialog = ref(null);
const reviewDate = ref(''), decision = ref(''), unpaidDays = ref(''), reviewReason = ref('');
const reviewDates = computed(() => (slip.value?.attendance_review || []).filter(row => row.available_days));
const pendingDates = computed(() => reviewDates.value.filter(row => row.pending));
const selectedReview = computed(() => reviewDates.value.find(row => row.date === reviewDate.value));
const ledgers = ref(null), ledgerError = ref(''), ledgerReason = ref(''), savingLedgers = ref(false);
const existingSlip = computed(() => slips.value.find(row =>
	row.docstatus !== 2 && row.start_date === `${month.value}-01` && row.end_date.slice(0, 7) === month.value));
const totalDeductions = computed(() => Number(slip.value.total_deduction || 0) + Number(slip.value.total_loan_repayment || 0));
const dayAdjustments = computed(() => {
	const { payroll_days, uses_calendar_days, absent_days, unpaid_leave, other_days } = slip.value.calculation;
	return [
		[uses_calendar_days ? 'Calendar days including weekly offs' : 'Payroll days before adjustments', number(payroll_days)],
		[slip.value.attendance_review ? 'Verified unpaid absence' : 'Absence (day equivalents)', absenceDays(absent_days)],
		['Leave without pay', absenceDays(unpaid_leave)],
		...(other_days ? [['Other day adjustments', `${other_days < 0 ? '−' : '+'}${number(Math.abs(other_days))}`]] : []),
	];
});
const breakdown = computed(() => [
	['Earnings', slip.value.earnings],
	['Deductions', [
		...slip.value.deductions,
		...(slip.value.total_loan_repayment ? [{ component: 'Loan repayments', amount: slip.value.total_loan_repayment, included_in_total: true }] : []),
	]],
	...(slip.value.employer_contributions.length ? [['Employer contributions', slip.value.employer_contributions]] : []),
]);
const status = row => row.status || ({ 0: 'Draft', 1: 'Submitted', 2: 'Cancelled' }[row.docstatus]);
const day = value => new Date(`${value}T12:00:00`).toLocaleDateString('en-IN', { dateStyle: 'medium' });
const period = (start, end) => `${day(start)} – ${day(end)}`;
const money = value => Number(value || 0).toLocaleString('en-IN', { style: 'currency', currency: slip.value.currency || 'INR' });
const number = value => Number(value || 0).toLocaleString('en-IN', { maximumFractionDigits: 6 });
const absenceDays = value => value ? `−${number(value)}` : '0';
const attendanceLabel = record => [
	record.status, record.leave_type, record.half_day_status === 'Absent' ? 'half absent' : '',
].filter(Boolean).join(' · ');
const reviewStatus = record => {
	if (record.pending) return 'Needs review';
	if (record.decision === 'Exempt') return 'Paid exemption';
	if (record.decision === 'Unpaid') return `${number(record.unpaid_days)} days unpaid`;
	if (record.present_by_default) return 'Present by default';
	return record.attendance || 'Recorded leave';
};
const reviewEvidence = record => [
	record.attendance || (record.present_by_default ? '' : 'No attendance recorded'),
	record.attendance === 'Half Day' && record.half_day_status ? `Other half: ${record.half_day_status.toLowerCase()}` : '',
	record.leave_type,
	record.work_hours != null ? `${number(record.work_hours)} hours logged` : record.work_logging_disabled ? 'Work logging off · counts as present unless HR marks it unpaid' : 'No submitted work log',
].filter(Boolean).join(' · ');

onMounted(() => operation(async () => {
	people.value = await call(api + 'get_salary_slip_employees');
	if (employee.value) await loadSlips();
}));
watch([employee, month], refresh);
watch(() => slip.value?.name, () => { reviewDate.value = pendingDates.value[0]?.date || ''; });
watch(reviewDate, () => {
	const record = selectedReview.value;
	decision.value = record?.decision || '';
	unpaidDays.value = record?.unpaid_days || (record?.attendance === 'Half Day' ? 0.5 : record?.available_days) || '';
	reviewReason.value = '';
});

async function operation(work) {
	if (busy.value) return;
	busy.value = true;
	error.value = '';
	notice.value = '';
	try {
		await work();
	} catch (err) {
		error.value = err.message;
	} finally {
		busy.value = false;
	}
}

async function loadSlips(selected) {
	const selectedEmployee = employee.value;
	const result = await call(api + 'list_salary_slips', { employee: selectedEmployee, year: month.value.slice(0, 4) });
	slips.value = result.slips;
	canGenerateEmployee.value = result.can_generate;
	const name = selected || existingSlip.value?.name || slips.value[0]?.name;
	slip.value = name ? await call(api + 'get_salary_slip', { employee: selectedEmployee, name }) : null;
}

async function refresh() {
	slips.value = [];
	slip.value = null;
	canGenerateEmployee.value = false;
	if (employee.value && month.value) await operation(loadSlips);
}

async function view(name) {
	await operation(async () => {
		slip.value = await call(api + 'get_salary_slip', { employee: employee.value, name });
	});
}

async function generate() {
	if (existingSlip.value) return view(existingSlip.value.name);
	await operation(async () => {
		const result = await call(api + 'generate_salary_slip', { employee: employee.value, month: month.value });
		await loadSlips(result.slip.name);
		notice.value = result.created ? 'Draft salary slip generated.' : 'Existing salary slip opened.';
	});
}

async function submit() {
	submitDialog.value.close();
	await operation(async () => {
		const result = await call(api + 'submit_salary_slip', {
			employee: employee.value, name: slip.value.name, expected_modified: slip.value.modified,
		});
		setUpdatedSlip(result);
		notice.value = result.accounting?.status === 'posted' ? 'Salary slip submitted and recorded in the accounts.' : 'Salary slip submitted.';
	});
}

function setUpdatedSlip(result) {
	slip.value = result;
	slips.value = slips.value.map(row => row.name === result.name ? result : row);
}

async function recalculate(decisions) {
	await operation(async () => {
		const result = await call(api + 'recalculate_salary_slip', {
			employee: employee.value, name: slip.value.name, expected_modified: slip.value.modified, decisions,
		});
		setUpdatedSlip(result);
		if (decisions) {
			reviewDate.value = pendingDates.value[0]?.date || '';
			reviewReason.value = '';
		}
		notice.value = decisions ? 'Attendance decision saved and draft recalculated.' : 'Draft salary slip recalculated.';
	});
}

function saveAttendanceDecision() {
	return recalculate([{
		date: reviewDate.value, decision: decision.value, unpaid_days: unpaidDays.value, reason: reviewReason.value,
	}]);
}

async function loadLedgers(event) {
	if (!event.target.open || ledgers.value) return;
	ledgerError.value = '';
	try {
		ledgers.value = await call(api + 'get_home_payroll_ledgers');
	} catch (err) {
		ledgerError.value = err.message;
	}
}

async function saveLedgers() {
	if (savingLedgers.value) return;
	savingLedgers.value = true;
	ledgerError.value = '';
	try {
		const { expense, payable } = ledgers.value;
		await call(api + 'save_home_payroll_ledgers', { expense, payable, reason: ledgerReason.value });
		ledgerReason.value = '';
		if (slip.value) await view(slip.value.name);
		notice.value = 'Home payroll ledgers saved.';
	} catch (err) {
		ledgerError.value = err.message;
	} finally {
		savingLedgers.value = false;
	}
}
</script>
