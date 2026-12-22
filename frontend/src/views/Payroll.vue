<template>
	<div class="mx-auto max-w-6xl space-y-5">
		<PageHeader title="Payroll" eyebrow="HR management" subtitle="Salary slips, payroll rules and ledgers.">
			<template #actions><RouterLink :to="{ path: '/people', query: { tab: 'salary' } }" class="btn-secondary">Set up an employee’s salary</RouterLink></template>
		</PageHeader>
		<p v-if="loading" class="text-sm text-muted" role="status">Loading payroll…</p>
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="notice" class="message-success" role="status">{{ notice }}</p>
		<template v-if="workspace">
			<nav class="segmented" aria-label="Payroll views">
				<button v-for="view in views" :key="view.id" type="button" :class="tab === view.id ? 'btn-primary' : 'btn-secondary'" :aria-current="tab === view.id ? 'page' : undefined" :disabled="busy" @click="open(view.id)">{{ view.label }}</button>
			</nav>
			<PayrollSlips v-if="tab === 'slips' && workspace.can_view_slips" v-model:employee="employee" v-model:month="month" :can-generate="workspace.can_generate_slips" />
			<HrPolicyEditor v-else-if="tab === 'rules' && workspace.can_manage_policy" section="payroll" />
			<form v-else-if="tab === 'ledgers'" class="form-card space-y-5" @submit.prevent="saveLedgers">
				<div>
					<h2 class="form-title">Payroll liability ledgers</h2>
					<p class="mt-1 text-sm text-muted">Choose where employee PF and Professional Tax deductions are recorded when payroll is posted.</p>
				</div>
				<div class="form-grid">
					<label v-for="[key, label] in ledgerFields" :key="key" class="field-label">{{ label }}
						<select v-model="ledgers[key]" :aria-label="label" class="field-input" required>
							<option value="">Choose ledger</option>
							<option v-for="account in workspace.liability_accounts" :key="account.name" :value="account.name">{{ account.account_name }}</option>
						</select>
					</label>
				</div>
				<label class="field-label">Reason for payroll ledger change<textarea v-model.trim="ledgerReason" class="field-input" minlength="10" required rows="2" /></label>
				<div class="flex justify-end"><button class="btn-primary" :disabled="busy">Save payroll ledgers</button></div>
			</form>
		</template>
	</div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue';
import { RouterLink, useRoute } from 'vue-router';
import PageHeader from '../components/PageHeader.vue';
import HrPolicyEditor from '../components/HrPolicyEditor.vue';
import PayrollSlips from '../components/PayrollSlips.vue';
import { call } from '../lib/frappe';

const api = 'volunteering.volunteering.hr_resources.';
const route = useRoute();
const workspace = ref(null), tab = ref(''), loading = ref(true), busy = ref(false);
const error = ref(''), notice = ref('');
const employee = ref(route.query.employee || ''), month = ref('');
const ledgers = reactive({ pf_account: '', pt_account: '' }), ledgerReason = ref('');
const views = computed(() => [
	...(workspace.value?.can_view_slips ? [{ id: 'slips', label: 'Salary slips' }] : []),
	...(workspace.value?.can_manage_policy ? [{ id: 'rules', label: 'Payroll rules' }] : []),
	{ id: 'ledgers', label: 'Ledger mappings' },
]);
const ledgerFields = [['pf_account', 'PF payable ledger'], ['pt_account', 'Professional Tax payable ledger']];

onMounted(async () => {
	try {
		workspace.value = await call(api + 'get_payroll_workspace');
		month.value = /^\d{4}-\d{2}$/.test(route.query.month) ? route.query.month : workspace.value.today.slice(0, 7);
		ledgers.pf_account = workspace.value.payroll_accounts['SF Employee PF'] || '';
		ledgers.pt_account = workspace.value.payroll_accounts['SF Professional Tax'] || '';
		tab.value = views.value[0].id;
	} catch (err) {
		error.value = err.message;
	} finally {
		loading.value = false;
	}
});

function open(view) {
	tab.value = view;
	error.value = '';
	notice.value = '';
}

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

async function saveLedgers() {
	await operation(async () => {
		await call(api + 'configure_payroll_ledgers', { ...ledgers, reason: ledgerReason.value });
		ledgerReason.value = '';
		notice.value = 'Payroll liability ledgers configured.';
	});
}
</script>
