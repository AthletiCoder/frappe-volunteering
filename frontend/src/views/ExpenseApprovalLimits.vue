<template>
	<div class="max-w-5xl mx-auto space-y-5">
		<PageHeader
			title="Expense Claim and advance approval limits"
			subtitle="Set approval authority by employee grade."
		>
			<template #actions>
				<RouterLink to="/home" class="btn-back">Back to Home</RouterLink>
			</template>
		</PageHeader>

		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="message" class="message-success" role="status">{{ message }}</p>
		<p v-if="loading" class="text-muted" role="status">Loading approval limits…</p>

		<template v-else-if="authorized">
			<section class="rounded-2xl border border-line bg-accent-soft p-5 text-sm">
				<strong>Manager review follows the reporting chain.</strong>
				<p class="mt-2 text-muted">
					Expense Claim limits apply to each invoice. Advance limits apply to the employee’s total outstanding advances, including the request under review. Reviewers can escalate requests that exceed their limit.
				</p>
			</section>

			<form class="form-card space-y-5" @submit.prevent="save">
				<div>
					<h2 class="form-title mb-1">Limits by employee grade</h2>
					<p class="form-hint mb-0">An assigned approver with delegated approval enabled can approve a claim they filed for someone else, within their limit. Board of Directors claims go to Accounts after receipt review.</p>
				</div>

				<div class="space-y-3">
					<div
						v-for="row in rows"
						:key="row.grade"
						class="grid gap-3 rounded-xl border border-line bg-bg p-4 sm:grid-cols-2 lg:grid-cols-4 lg:items-center"
					>
						<div>
							<span class="text-xs text-muted">Employee grade</span>
							<p class="font-semibold mt-1">{{ row.grade }}</p>
						</div>
						<label class="field-label mb-0">
							Advance approval limit
							<span v-if="row.unlimited" class="field-input block bg-soft">Unlimited</span>
							<input
								v-else
								v-model.number="row.advance_approval_limit"
								type="number"
								min="0"
								step="0.01"
								max="999999999999.99"
								required
								:disabled="saving"
								class="field-input"
								:aria-label="`${row.grade} advance approval limit`"
							/>
						</label>
						<label class="field-label mb-0">
							Expense Claim limit
							<span v-if="row.unlimited" class="field-input block bg-soft"
								>Unlimited</span
							>
							<input
								v-else
								v-model.number="row.expense_claim_limit"
								type="number"
								min="0"
								step="0.01"
								max="999999999999.99"
								required
								:disabled="saving"
								class="field-input"
								:aria-label="`${row.grade} Expense Claim limit`"
							/>
						</label>
						<label class="flex cursor-pointer items-center gap-2 text-sm font-medium text-ink">
							<input
								v-model="row.allow_delegated_claim_approval"
								type="checkbox"
								:disabled="saving"
								:aria-label="`${row.grade} can approve claims filed for others`"
							/>
							Approve claims filed for others
						</label>
					</div>
				</div>

				<div class="space-y-2 border-t border-line pt-5">
					<label for="limit-proof" class="field-label">Supporting documents (optional)</label>
					<p id="limit-proof-help" class="text-sm text-muted">Attach up to three files, 5 MB each. PDF, PNG, JPEG, DOCX, XLSX or CSV.</p>
					<input id="limit-proof" type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.docx,.xlsx,.csv"
						aria-describedby="limit-proof-help" :disabled="saving" @change="chooseProof"
						class="block w-full rounded-lg border border-dashed border-line bg-bg p-3 text-sm" />
					<p v-if="fileError" class="text-sm text-bad" role="alert">{{ fileError }}</p>
					<ul v-if="proofFiles.length" class="space-y-2">
						<li v-for="(file, index) in proofFiles" :key="`${file.name}-${index}`" class="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line px-3 py-2 text-sm">
							<span class="[overflow-wrap:anywhere]">{{ file.name }}</span>
							<button type="button" class="link-arrow" :disabled="saving" :aria-label="`Remove ${file.name}`" @click="removeProof(index)">Remove</button>
						</li>
					</ul>
				</div>

				<div class="flex justify-end">
					<button type="submit" class="btn-primary" :disabled="saving">
						{{ saving ? "Saving…" : "Save approval limits" }}
					</button>
				</div>
			</form>

			<section class="form-card" aria-labelledby="limit-history-heading">
				<h2 id="limit-history-heading" class="form-title">Recent limit changes</h2>
				<p v-if="!history.length" class="text-sm text-muted">No changes have been recorded here yet.</p>
				<ul v-else class="divide-y divide-line">
					<li v-for="revision in history" :key="revision.name" class="space-y-2 py-3">
						<p class="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-sm">
							<strong class="break-all text-ink">{{ revision.owner }}</strong>
							<span class="text-muted">{{ changeTime(revision.creation) }}</span>
						</p>
						<ul class="space-y-1 text-sm">
							<li v-for="change in revision.changes" :key="change.grade">
								<strong>{{ change.grade }}</strong>
								<template v-if="change.previous != null">
									<span class="block text-muted">Expense Claim limit changed from {{ money(change.previous) }} to <strong class="text-ink">{{ money(change.new) }}</strong></span>
								</template>
								<span v-if="change.advance_approval" class="block text-muted">Advance approval limit changed from {{ money(change.advance_approval.previous) }} to <strong class="text-ink">{{ money(change.advance_approval.new) }}</strong></span>
								<span v-if="change.delegated_approval" class="block text-muted">{{ change.delegated_approval.new ? 'Enabled' : 'Disabled' }} approval of claims filed for others</span>
							</li>
						</ul>
						<ul v-if="revision.attachments.length" class="flex flex-wrap gap-x-3 gap-y-1 text-sm">
							<li v-for="file in revision.attachments" :key="file.name" class="min-w-0">
								<a :href="file.file_url" target="_blank" rel="noopener noreferrer" class="link-arrow [overflow-wrap:anywhere]">{{ file.file_name }}</a>
							</li>
						</ul>
					</li>
				</ul>
			</section>
		</template>
	</div>
</template>

<script setup>
import { onMounted, ref } from "vue";
import { RouterLink } from "vue-router";
import PageHeader from "../components/PageHeader.vue";
import { call } from "../lib/frappe";

const method = "volunteering.volunteering.expense_approval_limits_portal.";
const loading = ref(true);
const saving = ref(false);
const authorized = ref(false);
const error = ref("");
const message = ref("");
const currency = ref("INR");
const rows = ref([]);
const modified = ref("");
const history = ref([]);
const proofFiles = ref([]);
const fileError = ref("");

function applyPayload(payload) {
	authorized.value = Boolean(payload?.can_edit);
	currency.value = payload?.currency || "INR";
	rows.value = (payload?.rows || []).map((row) => ({ ...row }));
	modified.value = payload?.modified || "";
	history.value = payload?.history || [];
}

function money(value) {
	return new Intl.NumberFormat("en-IN", {
		style: "currency",
		currency: currency.value,
		maximumFractionDigits: 2,
	}).format(Number(value || 0));
}

function changeTime(value) {
	const date = new Date(String(value).replace(" ", "T"));
	return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat("en-IN", {
		dateStyle: "medium", timeStyle: "short",
	}).format(date);
}

function chooseProof(event) {
	const selected = Array.from(event.target.files || []);
	event.target.value = "";
	fileError.value = "";
	if (proofFiles.value.length + selected.length > 3) {
		fileError.value = "Attach no more than three supporting documents.";
		return;
	}
	if (selected.some((file) => !/\.(pdf|png|jpe?g|docx|xlsx|csv)$/i.test(file.name) || !file.size || file.size > 5 * 1024 * 1024)) {
		fileError.value = "Choose supported files of 5 MB or less.";
		return;
	}
	proofFiles.value = [...proofFiles.value, ...selected];
}

function removeProof(index) {
	proofFiles.value.splice(index, 1);
	fileError.value = "";
}

function proofPayload(file) {
	return new Promise((resolve, reject) => {
		const reader = new FileReader();
		reader.onload = () => resolve({ file_name: file.name, content: String(reader.result).split(",")[1] });
		reader.onerror = () => reject(new Error(`Could not read ${file.name}.`));
		reader.readAsDataURL(file);
	});
}

async function load() {
	loading.value = true;
	error.value = "";
	try {
		applyPayload(await call(method + "get_expense_approval_limits"));
	} catch (err) {
		authorized.value = false;
		error.value = err.message || "Unable to load approval limits.";
	} finally {
		loading.value = false;
	}
}

async function save() {
	if (saving.value) return;
	saving.value = true;
	error.value = "";
	message.value = "";
	try {
		applyPayload(
			await call(method + "save_expense_approval_limits", {
				rows: rows.value.map(({ grade, expense_claim_limit, allow_delegated_claim_approval }) => ({
					grade,
					expense_claim_limit,
					allow_delegated_claim_approval,
				})),
				advance_limits: Object.fromEntries(
					rows.value.filter((row) => !row.unlimited).map((row) => [row.grade, row.advance_approval_limit]),
				),
				expected_modified: modified.value,
				attachments: await Promise.all(proofFiles.value.map(proofPayload)),
			}),
		);
		proofFiles.value = [];
		fileError.value = "";
		message.value = "Approval limits saved.";
	} catch (err) {
		error.value = err.message || "Unable to save approval limits.";
	} finally {
		saving.value = false;
	}
}

onMounted(load);
</script>
