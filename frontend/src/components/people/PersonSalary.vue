<template>
	<div class="space-y-5">
		<p v-if="loading" class="text-sm text-muted" role="status">Loading salary setup…</p>
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="notice" class="message-success" role="status">{{ notice }}</p>
		<div v-if="profile" class="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,0.72fr)]">
			<section class="form-card min-w-0 space-y-4 xl:col-start-2 xl:row-start-1" aria-labelledby="salary-preview-heading">
				<div>
					<h2 id="salary-preview-heading" class="form-title">Salary calculation preview</h2>
					<p class="mt-1 text-sm text-muted">Based on the saved payroll profile.</p>
				</div>
				<p v-if="previewError" class="message-error" role="alert">{{ previewError }}</p>
				<div v-else-if="preview" class="rounded-xl bg-soft p-4 text-sm" aria-live="polite">
					<p class="mb-3 font-medium text-muted">{{ monthLabel(preview.month) }} · {{ preview.unpaid_days }} unpaid days</p>
					<dl class="space-y-2">
						<div v-if="preview.unpaid_days" class="flex justify-between gap-3"><dt class="text-muted">Salary reduction</dt><dd class="tabular-nums text-ink">{{ money(preview.salary_reduction) }}</dd></div>
						<div v-for="(row, index) in preview.salary_rows" :key="index" class="flex justify-between gap-3">
							<dt class="min-w-0 break-words text-muted">{{ row.component }} <span class="text-xs">({{ row.kind.toLowerCase() }})</span></dt>
							<dd class="shrink-0 tabular-nums text-ink">{{ money(row.kind === 'Deduction' ? -row.total : row.total) }}</dd>
						</div>
						<div v-for="[key, label, switchKey] in previewFields" :key="key" class="flex justify-between gap-3">
							<dt class="text-muted">{{ label }}<span v-if="switchKey && preview[switchKey] === false" class="block text-xs">Off in payroll rules</span></dt>
							<dd class="font-medium tabular-nums text-ink">{{ money(preview[key]) }}</dd>
						</div>
						<div class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-t border-line pt-3"><dt class="font-medium text-ink">Take-home pay</dt><dd class="text-xl font-semibold tabular-nums text-ink">{{ money(preview.net_pay ?? preview.net_before_other_deductions) }}</dd></div>
						<div class="flex justify-between gap-3 border-t border-line pt-3 text-xs text-muted"><dt>Employer PF (company share)</dt><dd class="tabular-nums">{{ money(preview.employer_pf) }}</dd></div>
					</dl>
				</div>
				<p v-else class="text-sm text-muted">{{ busy ? 'Calculating salary…' : 'Save the payroll profile to see the salary breakdown.' }}</p>
				<form v-if="profile.name" class="space-y-3" @submit.prevent="previewSalary">
					<div class="grid gap-3 sm:grid-cols-2">
						<label class="field-label min-w-0">Payroll month<input v-model="month" class="field-input" type="month" required /></label>
						<label class="field-label min-w-0">Unpaid equivalent days<input v-model.number="unpaidDays" class="field-input" type="number" min="0" max="31" step="0.5" required /></label>
					</div>
					<button class="btn-secondary" :disabled="busy">Preview calculation</button>
				</form>
				<RouterLink v-if="workspace.can_view_slips" :to="{ path: '/hr-management/payroll', query: { employee, month } }" class="btn-secondary">Open salary slips</RouterLink>
			</section>
			<form class="form-card min-w-0 space-y-5 xl:col-start-1 xl:row-start-1" @submit.prevent="saveProfile">
				<div>
					<h2 class="form-title">Payroll profile</h2>
					<p class="mt-1 text-sm text-muted">Set Basic pay and add earnings or deductions for this employee.</p>
				</div>
				<div>
					<label class="field-label">Monthly basic (INR)<input v-model.number="profile.monthly_basic" class="field-input" type="number" min="0" step="0.01" required /></label>
					<p class="mt-2 flex flex-wrap items-baseline gap-x-2 text-sm text-muted"><span>Calculated monthly gross</span><strong class="tabular-nums text-ink">{{ money(monthlyGross) }}</strong></p>
				</div>
				<p v-if="previousGross" class="rounded-xl bg-soft p-3 text-sm text-ink">The saved profile uses {{ money(previousGross) }} as gross. From the selected effective date, gross is calculated from Basic and the earnings entered here.</p>
				<fieldset class="min-w-0 space-y-3 border-t border-line pt-3">
					<legend class="pr-2 text-sm font-semibold text-ink">Salary rows</legend>
					<p class="text-sm text-muted">Enter the amount to pay or deduct. Monthly rows apply each month from the effective date.</p>
					<fieldset v-for="(row, index) in profile.payroll_rows" :key="row.key" class="min-w-0 space-y-3 rounded-xl border border-line px-3 pb-3">
						<legend class="px-1 text-sm font-semibold text-ink">{{ row.kind }} {{ index + 1 }}</legend>
						<div class="grid gap-3 sm:grid-cols-2">
							<label class="field-label min-w-0">Salary component
								<select v-model="row.component" class="field-input" required>
									<option value="">Choose component</option>
									<option v-if="row.component && !componentsFor(row.kind).some(component => component.name === row.component)" :value="row.component" disabled>{{ row.component }} (unavailable)</option>
									<option v-for="component in componentsFor(row.kind)" :key="component.name">{{ component.name }}</option>
								</select>
							</label>
							<label class="field-label">Schedule
								<select v-model="row.schedule" class="field-input">
									<option value="Monthly">Monthly</option>
									<option value="One-time">One-time</option>
									<option v-if="row.kind === 'Earning'" value="Hourly">Hourly</option>
								</select>
							</label>
							<label class="field-label">{{ row.schedule === 'Hourly' ? 'Hourly rate (INR)' : 'Amount (INR)' }}
								<input v-model.number="row.amount" type="number" class="field-input" min="0.01" max="10000000" step="0.01" required />
							</label>
							<label v-if="row.schedule !== 'Monthly'" class="field-label min-w-0">Pay month
								<input v-model="row.month" type="month" class="field-input" :min="profile.effective_from.slice(0, 7)" required />
							</label>
							<label v-if="row.schedule === 'Hourly'" class="field-label">Payable hours
								<input v-model.number="row.hours" type="number" class="field-input" min="0.01" max="744" step="0.01" required />
								<span class="text-xs font-normal text-muted">All hours worked in the month. Weekly offs and holidays are paid at the same rate.</span>
							</label>
						</div>
						<div class="flex items-center justify-between gap-3">
							<p v-if="row.schedule === 'Hourly'" class="text-sm text-muted">Pay <strong class="text-ink">{{ money(Number(row.amount) * Number(row.hours)) }}</strong></p>
							<button type="button" class="btn-ghost ml-auto" :aria-label="`Remove ${row.kind.toLowerCase()} ${index + 1}`" :disabled="busy" @click="profile.payroll_rows.splice(index, 1)">Remove</button>
						</div>
					</fieldset>
					<div class="flex flex-wrap gap-2">
						<button type="button" class="btn-secondary" :disabled="busy || profile.payroll_rows.length >= 50" @click="addRow('Earning')">Add earning</button>
						<button type="button" class="btn-secondary" :disabled="busy || profile.payroll_rows.length >= 50" @click="addRow('Deduction')">Add deduction</button>
					</div>
					<details class="rounded-xl border border-line p-3">
						<summary class="cursor-pointer text-sm font-medium text-ink">Create a salary component</summary>
						<div class="mt-3 grid gap-3 sm:grid-cols-2">
							<label class="field-label">Component name<input v-model.trim="componentForm.name" class="field-input" maxlength="100" /></label>
							<label class="field-label">Component type<select v-model="componentForm.kind" class="field-input" @change="componentForm.ledger = ''"><option>Earning</option><option>Deduction</option></select></label>
							<label class="field-label min-w-0 sm:col-span-2">Posting ledger
								<select v-model="componentForm.ledger" class="field-input">
									<option value="">Choose ledger</option>
									<option v-for="account in workspace.salary_rows?.ledgers[componentForm.kind]" :key="account.name" :value="account.name">{{ account.label }}</option>
								</select>
							</label>
							<label v-if="componentForm.kind === 'Earning'" class="flex items-center gap-2 text-sm sm:col-span-2"><input v-model="componentForm.taxable" type="checkbox" />Include in taxable earnings</label>
						</div>
						<button type="button" class="btn-secondary mt-3" :disabled="busy || !componentForm.name || !componentForm.ledger" @click="saveComponent">Create component</button>
					</details>
				</fieldset>
				<fieldset class="space-y-3 border-t border-line pt-3">
					<legend class="pr-2 text-sm font-semibold text-ink">Automatic deductions</legend>
					<div class="flex flex-wrap gap-x-6 gap-y-3 text-sm">
						<label class="flex items-center gap-2"><input v-model="profile.pf_enrolled" :true-value="1" :false-value="0" type="checkbox" />Apply PF deduction</label>
						<label class="flex items-center gap-2"><input v-model="profile.pt_applicable" :true-value="1" :false-value="0" type="checkbox" />Apply Professional Tax deduction</label>
						<label class="flex items-center gap-2"><input v-model="profile.pt_exempt" :true-value="1" :false-value="0" type="checkbox" />PT exempt</label>
					</div>
					<label v-if="profile.pt_exempt" class="field-label">PT exemption reason<textarea v-model.trim="profile.pt_exemption_reason" class="field-input" minlength="10" required rows="2" /></label>
				</fieldset>
				<div class="form-grid">
					<label class="field-label">Effective from<input v-model="profile.effective_from" class="field-input" type="date" required /></label>
					<label class="field-label">Basic salary component<input v-model="profile.basic_component" class="field-input" placeholder="Basic" /></label>
					<label class="field-label">Payroll state<select v-model="profile.payroll_state" class="field-input"><option>Maharashtra</option><option>Other</option></select></label>
				</div>
				<label class="field-label">Reason for payroll change<textarea v-model.trim="profileReason" class="field-input" minlength="10" maxlength="2000" required rows="2" /></label>
				<div class="space-y-2">
					<label for="payroll-supporting-document" class="field-label">Supporting document (optional)</label>
					<p id="payroll-document-help" class="text-sm text-muted">PDF, PNG, JPEG, DOCX, XLSX or CSV up to 5 MB. Saved privately with this change.</p>
					<input id="payroll-supporting-document" ref="documentInput" type="file"
						accept=".pdf,.png,.jpg,.jpeg,.docx,.xlsx,.csv" aria-describedby="payroll-document-help"
						class="block w-full rounded-lg border border-dashed border-line bg-bg p-3 text-sm"
						:disabled="busy" @change="chooseDocument" />
					<p v-if="documentError" class="text-sm text-bad" role="alert">{{ documentError }}</p>
					<button v-if="supportingDocument || documentError" type="button" class="btn-ghost" :disabled="busy" @click="clearDocument">
						{{ supportingDocument ? 'Remove document' : 'Clear selection' }}
					</button>
				</div>
				<div class="flex justify-end"><button class="btn-primary" :disabled="busy || !!documentError">Save payroll profile</button></div>
			</form>
		</div>
		<section v-if="history.length" class="form-card">
			<h2 class="form-title mb-3">Payroll profile history</h2>
			<div v-for="row in history" :key="row.name" class="space-y-1 border-t border-line py-3 text-sm">
				<strong>Effective {{ date(row.effective_from) }}</strong><p>{{ row.reason }}</p><p class="text-muted">{{ row.author }} · {{ row.published_on }}</p>
				<a v-if="row.supporting_document" :href="documentLink(row.supporting_document)"
					:download="row.supporting_document.file_name" class="link-arrow [overflow-wrap:anywhere]">
					{{ row.supporting_document.file_name }}
				</a>
			</div>
		</section>
	</div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue';
import { RouterLink } from 'vue-router';
import { call } from '../../lib/frappe';

const props = defineProps({ employee: { type: String, required: true } });
const api = 'volunteering.volunteering.hr_resources.';
const workspace = ref(null), loading = ref(true), busy = ref(false);
const error = ref(''), notice = ref('');
const profile = ref(null), history = ref([]), profileReason = ref('');
const documentInput = ref(null), supportingDocument = ref(null), documentError = ref('');
const previousGross = ref(null);
const month = ref(''), unpaidDays = ref(0), preview = ref(null);
const previewError = ref('');
const componentForm = reactive({ name: '', kind: 'Earning', ledger: '', taxable: true });
let nextRowKey = 0;
const monthlyGross = computed(() => Number(profile.value?.monthly_basic || 0) + (profile.value?.payroll_rows || [])
	.filter(row => row.kind === 'Earning' && row.schedule === 'Monthly')
	.reduce((total, row) => total + Number(row.amount || 0), 0));
const previewFields = [
	['gross_after_absence', 'Gross pay'], ['employee_pf', 'Employee PF', 'pf_enabled'], ['professional_tax', 'Professional Tax', 'pt_enabled'],
];
const money = value => Number(value || 0).toLocaleString('en-IN', { style: 'currency', currency: 'INR' });
const date = value => new Date(`${value}T12:00:00`).toLocaleDateString('en-IN', { dateStyle: 'medium' });
const monthLabel = value => new Date(`${value}-01T12:00:00`).toLocaleDateString('en-IN', { month: 'long', year: 'numeric' });
const documentLink = file => `${encodeURI(file.file_url)}?fid=${encodeURIComponent(file.name)}`;

onMounted(async () => {
	try {
		workspace.value = await call(api + 'get_payroll_workspace');
		month.value = workspace.value.today.slice(0, 7);
	} catch (err) {
		error.value = err.message;
	} finally {
		loading.value = false;
	}
	if (workspace.value) await operation(async () => {
		useProfile(await call(api + 'get_payroll_profile', { employee: props.employee }));
		if (profile.value.name) await loadPreview();
	});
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

function useProfile(result) {
	profile.value = result.profile;
	profile.value.payroll_rows = (result.profile.payroll_rows || []).map(row => ({ ...row, key: nextRowKey++ }));
	history.value = result.history;
	const { monthly_gross: gross, monthly_basic: basic } = result.profile;
	previousGross.value = Number(gross) > Number(basic) ? gross : null;
	if (previousGross.value && profile.value.effective_from < workspace.value.today) {
		profile.value.effective_from = workspace.value.today;
	}
	profileReason.value = '';
	clearDocument();
}

function clearDocument() {
	supportingDocument.value = null;
	documentError.value = '';
	if (documentInput.value) documentInput.value.value = '';
}

function chooseDocument(event) {
	const file = event.target.files?.[0];
	supportingDocument.value = null;
	documentError.value = '';
	if (!file) return;
	if (!/\.(pdf|png|jpe?g|docx|xlsx|csv)$/i.test(file.name) || !file.size || file.size > 5 * 1024 * 1024) {
		event.target.value = '';
		documentError.value = 'Choose a supported document of 5 MB or less.';
		return;
	}
	supportingDocument.value = file;
}

function documentPayload(file) {
	return new Promise((resolve, reject) => {
		const reader = new FileReader();
		reader.onload = () => resolve({ file_name: file.name, content: String(reader.result).split(',')[1] });
		reader.onerror = () => reject(new Error(`Could not read ${file.name}.`));
		reader.readAsDataURL(file);
	});
}

async function saveProfile() {
	if (documentError.value) return;
	await operation(async () => {
		const details = { ...profile.value };
		delete details.monthly_gross;
		details.payroll_rows = profile.value.payroll_rows.map(({ key, ...row }) => row);
		const file = supportingDocument.value;
		useProfile(await call(api + 'save_payroll_profile', {
			details, reason: profileReason.value, expected_modified: profile.value.modified,
			supporting_document: file ? await documentPayload(file) : undefined,
		}));
		notice.value = 'Effective payroll profile saved.';
		await loadPreview();
	});
}

function componentsFor(kind) {
	return (workspace.value.salary_rows?.components || []).filter(component =>
		component.type === kind && component.name !== (profile.value.basic_component || 'Basic'));
}

function addRow(kind, component = '') {
	const effectiveMonth = profile.value.effective_from.slice(0, 7);
	profile.value.payroll_rows.push({ key: nextRowKey++, kind, component, schedule: 'Monthly', amount: '', month: month.value < effectiveMonth ? effectiveMonth : month.value, hours: '' });
}

async function saveComponent() {
	await operation(async () => {
		const component = await call(api + 'create_payroll_component', { ...componentForm });
		workspace.value.salary_rows.components.push(component);
		if (profile.value.payroll_rows.length < 50) addRow(component.type, component.name);
		Object.assign(componentForm, { name: '', ledger: '', taxable: true });
		notice.value = `${component.name} is available for payroll.`;
	});
}

async function previewSalary() {
	await operation(loadPreview);
}

async function loadPreview() {
	preview.value = null;
	previewError.value = '';
	try {
		preview.value = await call(api + 'preview_payroll', { employee: props.employee, month: month.value, unpaid_days: unpaidDays.value });
	} catch (err) {
		previewError.value = err.message || 'Unable to calculate salary for the selected month.';
	}
}
</script>
