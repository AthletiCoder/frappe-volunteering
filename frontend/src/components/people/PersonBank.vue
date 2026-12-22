<template>
	<div class="space-y-5">
		<p v-if="loading" class="text-muted" role="status">Loading bank details…</p>
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="success" class="message-success" role="status">{{ success }}</p>
		<template v-if="data">
		<section class="kit-panel p-5 text-sm" aria-labelledby="current-bank">
			<div class="flex flex-wrap items-center justify-between gap-2">
				<h2 id="current-bank" class="text-base font-semibold text-ink">Current account</h2>
				<RouterLink v-if="data.pending" to="/bank-account?queue=1" class="link-arrow">Change awaiting approval</RouterLink>
			</div>
			<BankAccountDetails v-if="data.can_view_all" :person="data" />
			<p v-else-if="data.is_own" class="mt-2 text-muted">Your own bank details are kept in <RouterLink to="/bank-account" class="font-semibold text-navy-600 hover:text-navy-900">Reimbursement bank account</RouterLink>. An Accounts Manager approves changes.</p>
			<p v-else-if="data.current" class="mt-2 font-medium text-ink">{{ data.current.bank_name }} · {{ data.current.account_number_masked }} · {{ data.current.ifsc }}</p>
			<p v-else class="mt-2 text-muted">No bank details yet.</p>
		</section>
		<section v-if="data.can_enter" class="kit-panel min-w-0 overflow-hidden" aria-labelledby="enter-bank">
			<div class="border-b border-line px-5 py-4 sm:px-6">
				<h2 id="enter-bank" class="text-lg font-semibold text-ink">{{ data.current ? "Replace the bank account" : "Enter bank details" }}</h2>
				<p class="mt-1 text-sm text-muted">These take effect at once, without Accounts approval.</p>
			</div>
			<form class="grid gap-4 px-5 py-5 sm:px-6" @submit.prevent="save">
				<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
					<label class="field-label">Account-holder name *<input v-model.trim="form.account_holder_name" required maxlength="160" class="field-input" /></label>
					<label class="field-label">Bank name *<input v-model.trim="form.bank_name" required maxlength="100" class="field-input" /></label>
					<label class="field-label">Branch<input v-model.trim="form.branch" maxlength="140" class="field-input" /></label>
					<label class="field-label">IFSC *<input v-model.trim="form.ifsc" required minlength="11" maxlength="11" class="field-input font-mono uppercase tracking-wider" autocapitalize="characters" spellcheck="false" /></label>
					<label class="field-label">Account number *<input v-model="form.account_number" required maxlength="30" autocomplete="off" inputmode="numeric" class="field-input font-mono tracking-wider" /></label>
					<label class="field-label">Re-enter account number *<input v-model="form.account_number_confirmation" required maxlength="30" autocomplete="off" inputmode="numeric" class="field-input font-mono tracking-wider" /></label>
					<label class="field-label">Account type *<select v-model="form.account_type" required class="field-input"><option v-for="type in accountTypes" :key="type" :value="type">{{ type }}</option></select></label>
					<label class="field-label">SWIFT, if applicable<input v-model.trim="form.swift" maxlength="11" class="field-input font-mono uppercase tracking-wider" /></label>
					<div class="min-w-0"><label class="field-label">Cancelled cheque or bank proof *<input ref="proofInput" type="file" required :disabled="readingProof || saving" accept=".pdf,.png,.jpg,.jpeg" class="mt-1.5" @change="chooseProof" /></label>
						<span v-if="readingProof" class="field-help">Reading the file…</span>
						<span v-else-if="form.proof_filename" class="field-ok"><Icon name="check" size="sm" />{{ form.proof_filename }} is ready</span>
						<span v-else class="field-help">PDF, PNG or JPEG, maximum 5 MB. Visible only to you and Accounts Managers.</span>
					</div>
				</div>
				<label class="field-label">Reason *<textarea v-model.trim="form.reason" required rows="2" maxlength="500" class="field-input" placeholder="For example: employee has left and final dues are pending"></textarea></label>
				<label class="confirm-row"><input v-model="form.ownership_confirmed" type="checkbox" required class="mt-0.5" /><span>I have checked the proof shows this employee’s account details.</span></label>
				<div class="flex flex-wrap items-center justify-end gap-3">
					<button type="submit" class="btn-primary min-h-11" :disabled="saving || readingProof">{{ saving ? "Saving…" : "Save and use these details" }}</button>
				</div>
			</form>
		</section>
		</template>
	</div>
</template>

<script setup>
import { onMounted, reactive, ref } from "vue";
import { RouterLink } from "vue-router";
import Icon from "../Icon.vue";
import BankAccountDetails from "./BankAccountDetails.vue";
import { readBankProof } from "../../lib/bankProof.js";
import { call } from "../../lib/frappe";

const props = defineProps({ employee: { type: String, required: true } });
const API = "volunteering.volunteering.employee_bank_accounts.";
const accountTypes = ["Savings", "Current", "Salary", "Other"];
const blank = () => ({
	reason: "", account_holder_name: "", bank_name: "", branch: "", account_type: "Savings",
	account_number: "", account_number_confirmation: "", ifsc: "", swift: "",
	proof_filename: "", proof_content: "", ownership_confirmed: false,
});
const data = ref(null), loading = ref(true), saving = ref(false), readingProof = ref(false);
const error = ref(""), success = ref(""), proofInput = ref(null);
const form = reactive(blank());

async function load() {
	data.value = await call(API + "get_employee_bank_details", { employee: props.employee });
}

onMounted(async () => {
	try {
		await load();
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		loading.value = false;
	}
});

async function chooseProof(event) {
	form.proof_filename = form.proof_content = "";
	error.value = "";
	const file = event.target.files?.[0];
	if (!file) return;
	readingProof.value = true;
	try {
		Object.assign(form, await readBankProof(file));
	} catch (e) {
		error.value = e.message || String(e);
		event.target.value = "";
	} finally {
		readingProof.value = false;
	}
}

async function save() {
	if (saving.value) return;
	saving.value = true;
	error.value = success.value = "";
	try {
		if (readingProof.value || !form.proof_content) throw new Error("Choose a bank proof and wait for it to finish loading.");
		const { reason, ...details } = form;
		const saved = await call(API + "enter_bank_details_for_employee", { employee: props.employee, reason, details });
		success.value = `Saved. ${saved.employee_name || saved.employee} will now be paid to ${saved.bank_name} ${saved.account_number_masked}.`;
		Object.assign(form, blank());
		if (proofInput.value) proofInput.value.value = "";
		await load();
		window.scrollTo({ top: 0, behavior: "smooth" });
	} catch (e) {
		error.value = e.message || String(e);
		window.scrollTo({ top: 0, behavior: "smooth" });
	} finally {
		saving.value = false;
	}
}
</script>

<style scoped>
.field-ok { margin-top: 0.375rem; display: flex; align-items: center; gap: 0.3rem; font-size: 0.75rem; font-weight: 500; color: var(--ok); }
.confirm-row { display: flex; align-items: flex-start; gap: 0.75rem; padding: 0.875rem 1rem; border: 1px solid var(--line); border-radius: 12px; background: var(--soft); font-size: 0.875rem; color: var(--ink); cursor: pointer; }
</style>
