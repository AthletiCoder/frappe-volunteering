<template>
	<div class="space-y-5">
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="notice" class="message-success" role="status">{{ notice }}</p>
		<p v-if="loading" class="text-sm text-muted" role="status">Loading policy…</p>
		<template v-if="workspace">
			<section ref="editor" class="form-card space-y-5">
				<div>
					<h2 class="form-title">{{ payroll ? 'Payroll rules' : 'Leave and attendance rules' }}</h2>
					<p class="mt-1 text-sm text-muted">Set an effective date for changes. Historical records keep their original policy.</p>
				</div>
				<form class="space-y-5" @submit.prevent="publish">
					<fieldset v-for="group in groups" :key="group.title" class="space-y-3">
						<legend class="mb-3 font-semibold text-ink">{{ group.title }}</legend>
						<div v-if="group.switchKey" class="space-y-1 rounded-xl bg-soft p-3">
							<label class="flex items-center gap-2 text-sm font-medium text-ink">
								<input v-model="form[group.switchKey]" type="checkbox" :true-value="1" :false-value="0" :aria-describedby="group.switchKey + '-help'" />
								{{ workspace.labels[group.switchKey] }}
							</label>
							<p :id="group.switchKey + '-help'" class="text-xs text-muted">{{ group.help }}</p>
						</div>
						<div class="form-grid">
							<label v-for="key in group.keys" :key="key" :class="booleanKeys.has(key) ? 'flex items-center gap-2 py-2 text-sm' : 'field-label'">
								<input v-if="booleanKeys.has(key)" v-model="form[key]" type="checkbox" :true-value="1" :false-value="0" />
								{{ workspace.labels[key] }}
								<select v-if="weekdayKeys.has(key)" v-model.number="form[key]" class="field-input">
									<option v-for="(day, index) in weekdays" :key="day" :value="index">{{ day }}</option>
								</select>
								<select v-else-if="key === 'leave_year_start_month'" v-model.number="form[key]" class="field-input">
									<option v-for="(month, index) in months" :key="month" :value="index + 1">{{ month }}</option>
								</select>
								<input v-else-if="!booleanKeys.has(key)" v-model.number="form[key]" type="number" :step="stepFor(key)" min="0" required class="field-input" />
							</label>
						</div>
					</fieldset>
					<p v-if="!payroll" class="text-sm text-muted">{{ form.earned_leave_days || form.casual_leave_days ? "Leave is credited on fixed dates." : `Annual entitlement at this rate is ${Number(form.monthly_leave) * 12} days.` }} Changes apply to future credits.</p>
					<p v-if="laterPolicy" class="text-sm font-medium text-warn">Another policy starts on {{ formatDate(laterPolicy) }} and keeps its own values. To make this change last, publish it from that date too.</p>
					<div class="form-grid border-t border-line pt-4">
						<label class="field-label">Effective from<input v-model="effectiveFrom" type="date" :min="workspace.today" required class="field-input" /></label>
						<label class="field-label">Reason for change<textarea v-model.trim="reason" rows="2" required minlength="10" maxlength="2000" class="field-input" /></label>
					</div>
					<div class="flex justify-end"><button class="btn-primary" :disabled="busy">{{ busy ? 'Publishing…' : 'Publish policy revision' }}</button></div>
				</form>
			</section>
			<section class="form-card">
				<h2 class="form-title mb-3">Policy history</h2>
				<div v-for="revision in workspace.history" :key="revision.name" class="border-t border-line py-4">
					<div class="flex flex-wrap justify-between gap-3"><strong class="text-sm">Effective {{ formatDate(revision.effective_from) }}</strong><span class="text-xs text-muted">{{ revision.published_by }}</span></div>
					<p class="mt-2 text-sm">{{ revision.reason }}</p>
					<details class="mt-2 text-sm text-muted">
						<summary class="cursor-pointer">View values</summary>
						<dl class="mt-3 grid gap-2 sm:grid-cols-2"><div v-for="(value, key) in revisionValues(revision)" :key="key"><dt>{{ workspace.labels[key] }}</dt><dd class="text-ink">{{ displayValue(key, value) }}</dd></div></dl>
					</details>
					<button class="btn-secondary mt-3" :disabled="busy" @click="useRevision(revision)">Use as starting values</button>
				</div>
			</section>
		</template>
	</div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { call } from '../../lib/frappe';
import { policyOn } from '../../lib/hrSetup.js';

const props = defineProps({ section: { type: String, required: true } });
// Leave and payroll rules are published as one dated policy, so both editors share it:
// publishing one must not make the other's unsaved entries out of date.
const workspace = defineModel('workspace', { type: Object, default: null });
const payroll = computed(() => props.section === 'payroll');
const groups = computed(() => payroll.value ? [
	{ title: 'Pay calculation', keys: ['attendance_based_payroll'], help: 'Monthly pay uses calendar days, including paid weekly offs. When pay follows attendance, present days are paid and absent days are unpaid, and HR can change any day.' },
	{
		title: 'Provident Fund', switchKey: 'pf_enabled',
		help: 'Turn this off to pause employee PF deductions and employer contributions for everyone.',
		keys: ['pf_employee_rate', 'pf_employer_rate', 'pf_wage_ceiling'],
	},
	{
		title: 'Professional Tax', switchKey: 'pt_enabled',
		help: 'Turn this off to pause automatic Professional Tax deductions for everyone.',
		keys: ['pt_male_lower', 'pt_male_upper', 'pt_female_exempt', 'pt_middle_rate', 'pt_regular_rate', 'pt_february_rate'],
	},
] : [
	{ title: 'Work week and logging', keys: ['weekly_off_day', 'swap_off_day', 'swap_notice_weekday', 'work_log_days', 'half_day_hours', 'full_day_hours'] },
	{ title: 'Compensatory leave', keys: ['comp_hours', 'comp_valid_months', 'comp_half_day_enabled'] },
	{ title: 'Accrual and leave year', keys: ['earned_leave_days', 'casual_leave_days', 'monthly_leave', 'carry_forward_days', 'leave_year_start_month', 'allow_negative_paid_leave', 'apply_to_unpaid'] },
	{ title: 'Parental and optional leave', keys: ['maternity_weeks', 'paternity_days', 'paternity_window_months', 'optional_holidays', 'medical_certificate_days', 'medical_notice_days'] },
	{ title: 'Notice and emergency leave', keys: ['short_leave_days', 'extended_notice_days', 'emergency_max_days', 'emergency_regularize_hours', 'director_approval_days'] },
]);
const fieldKeys = computed(() => groups.value.flatMap(group => group.switchKey ? [group.switchKey, ...group.keys] : group.keys));
const weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const weekdayKeys = new Set(['weekly_off_day', 'swap_off_day', 'swap_notice_weekday']);
const booleanKeys = new Set(['comp_half_day_enabled', 'allow_negative_paid_leave', 'apply_to_unpaid', 'attendance_based_payroll', 'calendar_day_payroll', 'pf_enabled', 'pt_enabled']);
const laterPolicy = computed(() => (workspace.value?.history || []).map(row => row.effective_from).filter(day => day > effectiveFrom.value).sort()[0]);
const quarterKeys = new Set(['monthly_leave', 'carry_forward_days', 'full_day_hours', 'half_day_hours', 'comp_hours']);
const stepFor = key => key === 'earned_leave_days' ? '0.5' : quarterKeys.has(key) ? '0.25' : key === 'pf_employee_rate' || key === 'pf_employer_rate' ? '0.01' : '1';
const formatDate = value => new Date(`${value}T12:00:00`).toLocaleDateString('en-IN', { dateStyle: 'medium' });
const api = 'volunteering.volunteering.hr_policy.';
const editor = ref(null), form = reactive({});
const effectiveFrom = ref(''), reason = ref('');
const loading = ref(true), busy = ref(false), error = ref(''), notice = ref('');

function fromSection(values) {
	return Object.fromEntries(fieldKeys.value.filter(key => key in values).map(key => [key, values[key]]));
}

function revisionValues(revision) {
	return fromSection(typeof revision.settings === 'string' ? JSON.parse(revision.settings) : revision.settings);
}

function displayValue(key, value) {
	if (weekdayKeys.has(key)) return weekdays[value];
	if (key === 'leave_year_start_month') return months[value - 1];
	if (booleanKeys.has(key)) return Number(value) ? 'Yes' : 'No';
	return value;
}

// The form follows the policy in force on the chosen date, keeping what HR has typed. Otherwise a change
// dated after a scheduled policy would put today's older values back.
let base = {};
function followDate() {
	const policy = policyOn(workspace.value.history, effectiveFrom.value);
	if (!policy) return;
	const next = fromSection(policy);
	for (const key of Object.keys(next)) if (form[key] === base[key]) form[key] = next[key];
	base = next;
}
watch(effectiveFrom, () => { if (workspace.value && effectiveFrom.value) followDate(); });

function useRevision(revision) {
	Object.assign(form, fromSection(workspace.value.policy), revisionValues(revision));
	const date = revision.effective_from < workspace.value.today ? workspace.value.today : revision.effective_from;
	base = fromSection(policyOn(workspace.value.history, date) || {});
	effectiveFrom.value = date;
	reason.value = '';
	editor.value?.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

onMounted(async () => {
	try {
		const current = workspace.value || await call(api + 'get_hr_policy_workspace');
		Object.assign(form, fromSection(current.policy));
		base = fromSection(current.policy);
		effectiveFrom.value = current.today;
		workspace.value = current;
	} catch (err) {
		error.value = err.message;
	} finally {
		loading.value = false;
	}
});

async function publish() {
	if (busy.value) return;
	busy.value = true;
	error.value = '';
	notice.value = '';
	try {
		workspace.value = await call(api + 'publish_hr_policy', {
			section: props.section, values: { ...form }, effective_from: effectiveFrom.value, reason: reason.value,
			expected_revision: workspace.value.revision, expected_publication_revision: workspace.value.publication_revision,
		});
		base = fromSection(policyOn(workspace.value.history, effectiveFrom.value) || {});
		reason.value = '';
		notice.value = 'Dated policy revision published.';
	} catch (err) {
		error.value = err.message;
	} finally {
		busy.value = false;
		// The message is above a long form.
		window.scrollTo({ top: 0, behavior: 'smooth' });
	}
}
</script>
