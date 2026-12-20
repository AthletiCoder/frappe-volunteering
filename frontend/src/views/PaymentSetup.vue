<template>
	<div class="mx-auto max-w-6xl space-y-5">
		<PageHeader
			title="Payment modes and bank accounts"
			eyebrow="Accounts"
			:subtitle="workspace?.can_manage ? 'Choose how payments can be made and which of the organisation’s bank accounts they use.' : 'How payments can be made and the organisation’s bank accounts. Only Accounts Managers can change these.'"
		>
			<template #actions><RouterLink to="/home" class="btn-back">Back to Home</RouterLink></template>
		</PageHeader>

		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="message" class="message-success" role="status">{{ message }}</p>
		<p v-if="loading" class="text-muted" role="status">Loading payment setup…</p>

		<template v-else-if="workspace">
			<div class="form-layout">
				<section class="kit-panel min-w-0 overflow-hidden" aria-labelledby="modes-title">
					<header class="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
						<div>
							<h2 id="modes-title" class="font-display text-base font-semibold text-ink">Payment modes</h2>
							<p class="mt-0.5 text-sm text-muted">Enabled modes are offered when Accounts records a payment. Disable a mode instead of deleting it; past payments keep it.</p>
						</div>
						<button v-if="workspace.can_manage && !newMode" type="button" class="btn-secondary" @click="startNewMode">Add payment mode</button>
					</header>

					<form v-if="newMode" class="mode-edit border-b border-line" @submit.prevent="saveMode(newMode)">
						<h3 class="font-semibold text-ink">New payment mode</h3>
						<div class="grid gap-4 sm:grid-cols-3">
							<label class="field-label">Name *<input v-model.trim="newMode.mode_of_payment" required maxlength="140" class="field-input" placeholder="For example, NEFT" /></label>
							<label class="field-label">Type *<select v-model="newMode.type" required class="field-input" @change="newMode.default_account = ''"><option v-for="type in workspace.mode_types" :key="type" :value="type">{{ type }}</option></select></label>
							<label class="field-label">Default account<select v-model="newMode.default_account" class="field-input"><option value="">None</option><option v-for="ledger in ledgersFor(newMode.type)" :key="ledger.name" :value="ledger.name">{{ ledger.label }} · {{ ledger.type }}</option></select></label>
						</div>
						<p class="field-help">{{ typeHelp(newMode.type) }}</p>
						<label class="inline-flex items-center gap-2 text-sm"><input v-model="newMode.enabled" type="checkbox" />Enabled</label>
						<div class="flex justify-end gap-2">
							<button type="button" class="btn-secondary" :disabled="saving" @click="newMode = null">Cancel</button>
							<button type="submit" class="btn-primary" :disabled="saving">{{ saving ? "Saving…" : "Add payment mode" }}</button>
						</div>
					</form>

					<ul class="divide-y divide-line">
						<li v-for="mode in workspace.modes" :key="mode.name" class="px-5 py-4">
							<div class="flex items-start justify-between gap-3">
								<div class="min-w-0">
									<div class="flex flex-wrap items-center gap-2">
										<h3 class="font-semibold text-ink">{{ mode.name }}</h3>
										<span class="pill pill--info">{{ mode.type || "No type" }}</span>
										<span :class="pillClass(mode.enabled ? 'ok' : 'muted')">{{ mode.enabled ? "Enabled" : "Disabled" }}</span>
									</div>
									<p class="mt-1 text-sm text-muted">
										Default account: {{ ledgerLabel(mode.default_account) || "none" }} · used in {{ mode.payments }} {{ mode.payments === 1 ? "payment" : "payments" }}
									</p>
									<p v-if="mode.protected_reason" class="mt-1 text-xs text-muted">Always on. {{ mode.protected_reason }}</p>
									<p v-for="warning in mode.warnings" :key="warning" class="mt-1 text-xs font-semibold text-warn">{{ warning }}</p>
								</div>
								<button v-if="workspace.can_manage && editing?.name !== mode.name" type="button" class="btn-secondary shrink-0" @click="startEdit(mode)">Edit</button>
							</div>
							<form v-if="editing?.name === mode.name" class="mode-edit mt-3 rounded-xl bg-soft" @submit.prevent="saveMode(editing)">
								<div class="grid gap-4 sm:grid-cols-2">
									<label class="field-label">Type *<select v-model="editing.type" required class="field-input" :disabled="Boolean(mode.protected_reason && mode.type)" @change="editing.default_account = ''"><option v-for="type in workspace.mode_types" :key="type" :value="type">{{ type }}</option></select></label>
									<label class="field-label">Default account<select v-model="editing.default_account" class="field-input"><option value="">None</option><option v-for="ledger in ledgersFor(editing.type)" :key="ledger.name" :value="ledger.name">{{ ledger.label }} · {{ ledger.type }}</option></select></label>
								</div>
								<p class="field-help">{{ typeHelp(editing.type) }}</p>
								<p v-if="mode.default_account && editing.type === mode.type && !ledgersFor(editing.type).some((ledger) => ledger.name === mode.default_account)" class="field-help text-warn">The current default, {{ ledgerLabel(mode.default_account) }}, doesn’t suit a {{ mode.type }} mode. Saving removes it unless you choose another account.</p>
								<p v-if="mode.other_company_defaults" class="field-help">Default accounts set for other companies are kept.</p>
								<label class="inline-flex items-center gap-2 text-sm"><input v-model="editing.enabled" type="checkbox" :disabled="Boolean(mode.protected_reason)" />Enabled</label>
								<div class="flex justify-end gap-2">
									<button type="button" class="btn-secondary" :disabled="saving" @click="editing = null">Cancel</button>
									<button type="submit" class="btn-primary" :disabled="saving">{{ saving ? "Saving…" : "Save" }}</button>
								</div>
							</form>
						</li>
					</ul>
				</section>

				<aside class="form-rail min-w-0 space-y-4">
					<section class="kit-panel p-5" aria-labelledby="cash-title">
						<h2 id="cash-title" class="font-display text-base font-semibold text-ink">Cash payment limit</h2>
						<p class="mt-1 text-sm text-muted">A payment recorded with the Cash mode above this amount is refused.</p>
						<form v-if="workspace.can_manage" class="mt-3 space-y-3" @submit.prevent="saveCashLimit">
							<label class="field-label">Limit (₹) *<input v-model="cashLimit" type="number" min="1" step="0.01" required class="field-input" inputmode="decimal" /></label>
							<p v-if="workspace.cash_limit_is_default" class="field-help">No limit is saved, so the default of ₹2,000 applies.</p>
							<button type="submit" class="btn-primary w-full" :disabled="saving">{{ saving ? "Saving…" : "Save limit" }}</button>
						</form>
						<p v-else class="mt-3 font-display text-xl font-semibold text-ink">{{ money(workspace.cash_payment_limit) }}</p>
					</section>

					<section v-if="workspace.donation_settings_available" class="kit-panel p-5" aria-labelledby="donation-title">
						<h2 id="donation-title" class="font-display text-base font-semibold text-ink">Online donations</h2>
						<p class="mt-1 text-sm text-muted">The payment mode recorded on donations received online through Cashfree.</p>
						<form v-if="workspace.can_manage" class="mt-3 space-y-3" @submit.prevent="saveDonationMode">
							<label class="field-label">Payment mode *<select v-model="donationMode" required class="field-input"><option value="" disabled>Choose a mode</option><option v-for="mode in enabledModes" :key="mode.name" :value="mode.name">{{ mode.name }}</option></select></label>
							<button type="submit" class="btn-primary w-full" :disabled="saving || donationMode === workspace.donation_mode">{{ saving ? "Saving…" : "Save" }}</button>
						</form>
						<p v-else class="mt-3 font-semibold text-ink">{{ workspace.donation_mode || "Not set" }}</p>
					</section>
				</aside>
			</div>

			<section class="kit-panel min-w-0 overflow-hidden" aria-labelledby="banks-title">
				<header class="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
					<div>
						<h2 id="banks-title" class="font-display text-base font-semibold text-ink">Organisation bank accounts</h2>
						<p class="mt-0.5 text-sm text-muted">{{ workspace.company }}’s own bank accounts, each linked to its Bank account in the Chart of Accounts. The default is suggested on payments in Desk.</p>
					</div>
					<button v-if="workspace.can_manage && !bankForm" type="button" class="btn-secondary" @click="startBank()">Add bank account</button>
				</header>

				<form v-if="bankForm" class="mode-edit border-b border-line" @submit.prevent="saveBank">
					<h3 class="font-semibold text-ink">{{ bankForm.name ? `Edit ${bankForm.account_name}` : "New bank account" }}</h3>
					<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
						<label class="field-label">Account name *<input v-model.trim="bankForm.account_name" required maxlength="140" class="field-input" :disabled="Boolean(bankForm.name)" placeholder="For example, SF Axis Bank" /></label>
						<label class="field-label">Bank *<input v-model.trim="bankForm.bank" required maxlength="100" list="bank-names" class="field-input" :disabled="Boolean(bankForm.name)" /></label>
						<datalist id="bank-names"><option v-for="bank in workspace.banks" :key="bank" :value="bank" /></datalist>
						<label class="field-label">Account number *<input v-model="bankForm.account_number" required maxlength="30" autocomplete="off" class="field-input font-mono tracking-wider" /></label>
						<label class="field-label">IFSC<input v-model.trim="bankForm.ifsc" minlength="11" maxlength="11" class="field-input font-mono uppercase tracking-wider" autocapitalize="characters" spellcheck="false" /></label>
						<label class="field-label">Posts to account *<select v-model="bankForm.account" required class="field-input"><option value="" disabled>Choose a Bank account</option><option v-for="ledger in ledgersFor('Bank')" :key="ledger.name" :value="ledger.name">{{ ledger.label }}</option></select></label>
					</div>
					<p v-if="bankForm.name" class="field-help">The account name and bank can’t be changed. Add a new bank account if they differ.</p>
					<div class="flex flex-wrap gap-x-5 gap-y-2 text-sm">
						<label class="inline-flex items-center gap-2"><input v-model="bankForm.is_default" type="checkbox" :disabled="bankForm.disabled" />Default account</label>
						<label v-if="bankForm.name" class="inline-flex items-center gap-2"><input v-model="bankForm.disabled" type="checkbox" @change="bankForm.disabled && (bankForm.is_default = false)" />Disabled</label>
					</div>
					<div class="flex justify-end gap-2">
						<button type="button" class="btn-secondary" :disabled="saving" @click="bankForm = null">Cancel</button>
						<button type="submit" class="btn-primary" :disabled="saving">{{ saving ? "Saving…" : "Save bank account" }}</button>
					</div>
				</form>

				<p v-if="!workspace.bank_accounts.length" class="m-5 rounded-xl bg-soft p-4 text-sm text-muted">No organisation bank accounts are recorded yet.</p>
				<ul v-else class="divide-y divide-line">
					<li v-for="bank in workspace.bank_accounts" :key="bank.name" class="flex flex-wrap items-start justify-between gap-3 px-5 py-4">
						<div class="min-w-0">
							<div class="flex flex-wrap items-center gap-2">
								<h3 class="font-semibold text-ink">{{ bank.account_name }}</h3>
								<span v-if="bank.is_default" class="pill pill--info">Default</span>
								<span :class="pillClass(bank.disabled ? 'muted' : 'ok')">{{ bank.disabled ? "Disabled" : "In use" }}</span>
							</div>
							<p class="mt-1 text-sm text-ink-2">{{ bank.bank }} · <span v-if="bank.account_number" class="font-mono">{{ bank.account_number }}</span><span v-else class="text-warn">no account number</span><template v-if="bank.ifsc"> · {{ bank.ifsc }}</template></p>
							<p class="mt-0.5 text-xs text-muted">Posts to {{ ledgerLabel(bank.account) || bank.account || "no account" }}</p>
						</div>
						<button v-if="workspace.can_manage" type="button" class="btn-secondary shrink-0" @click="startBank(bank)">Edit</button>
					</li>
				</ul>
			</section>

			<p class="text-sm text-muted">Bank and cash accounts themselves are created in the <RouterLink to="/chart-of-accounts" class="font-semibold text-navy-600 hover:text-navy-900">Chart of Accounts</RouterLink>. Employees’ bank details are in <RouterLink to="/bank-account" class="font-semibold text-navy-600 hover:text-navy-900">Employee bank accounts</RouterLink>.</p>
		</template>
	</div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";
import PageHeader from "../components/PageHeader.vue";
import { call } from "../lib/frappe";
import { pillClass } from "../lib/tones.js";

const API = "volunteering.volunteering.payment_setup_portal.";
const workspace = ref(null);
const loading = ref(true);
const saving = ref(false);
const error = ref("");
const message = ref("");
const newMode = ref(null);
const editing = ref(null);
const bankForm = ref(null);
const cashLimit = ref("");
const donationMode = ref("");

const enabledModes = computed(() => (workspace.value?.modes || []).filter((mode) => mode.enabled));

function apply(result) {
	workspace.value = result;
	cashLimit.value = String(result.cash_payment_limit);
	donationMode.value = result.donation_mode || "";
}

async function load() {
	loading.value = true;
	error.value = "";
	try {
		apply(await call(API + "get_payment_setup"));
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		loading.value = false;
	}
}

async function run(method, args, done) {
	saving.value = true;
	error.value = "";
	message.value = "";
	try {
		apply(await call(API + method, args));
		message.value = done;
		return true;
	} catch (e) {
		error.value = e.message || String(e);
		return false;
	} finally {
		saving.value = false;
	}
}

function ledgersFor(type) {
	const ledgers = workspace.value?.ledgers || [];
	return type === "Bank" || type === "Cash" ? ledgers.filter((ledger) => ledger.type === type) : ledgers;
}

function ledgerLabel(name) {
	return workspace.value?.ledgers.find((ledger) => ledger.name === name)?.label || name;
}

function typeHelp(type) {
	if (type === "Bank" || type === "Cash") return `Offered on Home payment screens when paying from a ${type} account.`;
	return `${type} modes are not offered when disbursing advances or paying suppliers in Home.`;
}

function startNewMode() {
	editing.value = null;
	newMode.value = { mode_of_payment: "", type: "Bank", enabled: true, default_account: "" };
}

function startEdit(mode) {
	newMode.value = null;
	const type = mode.type || "Bank";
	const suits = ledgersFor(type).some((ledger) => ledger.name === mode.default_account);
	editing.value = { name: mode.name, type, enabled: mode.enabled, default_account: suits ? mode.default_account : "", modified: mode.modified };
}

async function saveMode(values) {
	const label = values.name || values.mode_of_payment;
	if (await run("save_payment_mode", { values }, `${label} saved.`)) {
		newMode.value = null;
		editing.value = null;
	}
}

function saveCashLimit() {
	return run("save_cash_payment_limit", { limit: cashLimit.value }, "Cash payment limit saved.");
}

function saveDonationMode() {
	return run("save_donation_mode", { mode: donationMode.value }, "Online donation payment mode saved.");
}

function startBank(bank = null) {
	bankForm.value = bank
		? { ...bank }
		: { account_name: "", bank: "", account_number: "", ifsc: "", account: "", is_default: !workspace.value.bank_accounts.some((row) => row.is_default && !row.disabled), disabled: false };
}

async function saveBank() {
	if (await run("save_company_bank_account", { values: bankForm.value }, "Bank account saved.")) bankForm.value = null;
}

function money(value) {
	return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 }).format(Number(value || 0));
}

onMounted(load);
</script>

<style scoped>
.mode-edit { display: grid; gap: 0.875rem; padding: 1rem 1.25rem; }
.text-ink-2 { color: var(--ink-2); }
.text-warn { color: var(--warn); }
</style>
