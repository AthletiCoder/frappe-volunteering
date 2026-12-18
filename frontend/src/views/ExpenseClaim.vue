<template>
	<div class="mx-auto max-w-6xl">
		<PageHeader
			:title="
				isCorrection
					? `Correct ${correctionName}`
					: isIntegrated
						? 'Prepare invoice and submit expense'
						: 'Submit an expense'
			"
			:subtitle="
				isCorrection
					? 'Correct the returned details or receipts, then send the claim through receipt review again.'
					: isIntegrated
						? 'Use an existing invoice or prepare and sign one here, then submit the expense for review.'
						: 'Record project expenses, attach the bills, and send them for independent receipt review.'
			"
			eyebrow="Expenses"
		>
			<template #actions>
				<RouterLink to="/expense-claims" class="btn-secondary">My claims</RouterLink>
				<RouterLink to="/home" class="btn-back">Back to Home</RouterLink>
			</template>
		</PageHeader>

		<div v-if="loading" class="text-muted">Loading your claim options…</div>
		<section v-else-if="result?.claims" class="form-card space-y-4">
			<h2 class="text-xl font-semibold text-ink">Sent for receipt review</h2>
			<p>{{ result.claims.length }} invoices totalling {{ money(result.total) }} were sent together. You can track each claim separately.</p>
			<p v-if="result.filed_for" class="text-sm font-medium">Filed for {{ result.filed_for }}.</p>
			<ul class="divide-y divide-line rounded-xl border border-line">
				<li v-for="claim in result.claims" :key="claim.name">
					<RouterLink :to="{ path: '/expense-claims', query: { claim: claim.name, view: result.filed_for ? 'filed' : undefined } }" class="flex items-center justify-between gap-3 p-4 text-accent hover:bg-bg">
						<span>{{ claim.name }}</span><span>{{ money(claim.total) }} →</span>
					</RouterLink>
				</li>
			</ul>
			<div v-if="batchWarnings.length" class="warning-box">
				<p class="mb-2 font-semibold">Advisories for review</p>
				<p v-for="warning in batchWarnings" :key="warning" class="mt-1">{{ plainText(warning) }}</p>
			</div>
			<div class="flex flex-wrap gap-3">
				<button type="button" class="btn-primary" @click="startAnother">Submit another expense</button>
				<RouterLink to="/home" class="btn-secondary">Return Home</RouterLink>
			</div>
		</section>
		<div v-else-if="result" class="space-y-5">
			<section class="form-card text-center py-8">
				<div class="success-mark" aria-hidden="true">✓</div>
				<h2 class="text-xl font-semibold text-ink mt-3">
					{{
						isCorrection
							? "Corrections sent for receipt review"
							: "Sent for receipt review"
					}}
				</h2>
				<p class="text-muted mt-2">
					Expense Claim <strong class="text-ink">{{ result.name }}</strong>
					{{ isCorrection ? "was resubmitted" : "was created" }}
					for {{ money(result.total) }}.
				</p>
				<p v-if="result.filed_for" class="mt-2 text-sm font-medium text-ink">Filed for {{ result.filed_for }}.</p>
				<p v-if="result.skips_manager_approval" class="text-sm text-muted mt-1">
					After independent receipt review, the claim goes to Accounts for classification.
				</p>
				<p v-else class="text-sm text-muted mt-1">
					A receipt reviewer checks the evidence first. The claim moves to
					reporting-manager approval only after that review is verified.
				</p>
				<p v-if="result.generated_invoice_number" class="text-sm text-muted mt-1">
					Signed invoice
					<strong class="text-ink">{{ result.generated_invoice_number }}</strong>
					was attached privately to the claim.
				</p>
				<div v-if="result.warnings?.length" class="warning-box mt-4 text-left">
					<p class="font-semibold mb-2">Advisories for review</p>
					<p v-for="warning in result.warnings" :key="warning" class="mt-1">
						{{ plainText(warning) }}
					</p>
				</div>
				<div class="flex flex-wrap justify-center gap-2 mt-5">
					<RouterLink
						:to="{ path: '/expense-claims', query: { claim: result.name, view: result.filed_for ? 'filed' : undefined } }"
						class="btn-primary px-5 py-2.5"
						>Track this claim</RouterLink
					>
					<button
						v-if="!isCorrection"
						type="button"
						class="btn-primary px-5 py-2.5"
						@click="startAnother"
					>
						Submit another expense
					</button>
					<RouterLink to="/home" class="btn-secondary px-5 py-2.5"
						>Return Home</RouterLink
					>
				</div>
			</section>
		</div>
		<form v-else class="form-layout" :novalidate="usesInvoiceCards" @submit.prevent="submitClaim">
			<div class="min-w-0 space-y-5">
			<div v-if="error" class="error-box" role="alert">{{ error }}</div>
            <div v-if="submissionStatus" class="warning-box" role="status"><p>{{ submissionStatus }}</p><button v-if="!submitting && submission?.pending?.args" type="button" class="btn-secondary mt-3" @click="retrySavedSubmission">Retry saved submission</button></div>
			<div v-if="isCorrection && correctionDetail?.receipt_review_notes" class="warning-box">
				<strong>Why correction was requested</strong>
				<p class="mt-1 whitespace-pre-wrap">{{ correctionDetail.receipt_review_notes }}</p>
			</div>

			<section class="form-card">
				<h2 class="step-title"><span class="step-num" :class="{ 'step-num--done': isCorrection || form.project }" aria-hidden="true">{{ stepNo.context }}</span>Claim context</h2>
				<ExpenseClaimantPicker v-if="!isCorrection && defaults.can_file_for_others" :key="claimantPickerKey"
					:model-value="form.claimant" :disabled="submitting || readingFiles || switchingClaimant || !!submissionStatus"
					:start-for-other="!submissionStatus && (route.query.for === 'another-employee' || !defaults.projects.length)"
					:requires-shared-project="defaults.requires_shared_project"
					@choosing="choosingOther = $event" @change="changeClaimant" />
				<div v-if="!claimantPending" class="mb-4 flex flex-wrap gap-2">
					<span class="person-chip"><Avatar :name="defaults.employee_name" size="sm" /><span class="min-w-0"><span class="block text-[11px] text-muted">Employee</span><span class="block truncate text-sm font-semibold text-ink">{{ defaults.employee_name || "—" }}</span></span></span>
					<span class="person-chip"><Avatar :name="defaults.approver?.name || '?'" size="sm" tone="slate" /><span class="min-w-0"><span class="block text-[11px] text-muted">Reporting manager</span><span class="block truncate text-sm font-semibold text-ink">{{ defaults.approver?.name || "Not configured" }}</span></span></span>
				</div>
				<div class="expense-portal-grid">
					<label v-if="!isCorrection" class="field-label sm:col-span-2"
						>Project *<select
							v-model="form.project"
							:disabled="claimantPending"
							required
							class="field-input"
							@change="projectChanged"
						>
							<option value="" disabled>Select an eligible project</option>
							<option
								v-for="project in defaults.projects"
								:key="project.value"
								:value="project.value"
							>
								{{ project.label }} · {{ project.description }}
							</option>
						</select></label
					>
					<label v-else class="field-label sm:col-span-2"
						>Project<input
							:value="correctionDetail?.project_name || correctionDetail?.project"
							readonly
							class="field-input"
					/></label>
				</div>
				<p v-if="claimantPending" class="mt-3 text-sm text-muted">Select the employee to load their eligible projects.</p>
				<p v-else-if="!isCorrection && !defaults.projects.length" class="warning-box mt-3">
					{{ defaults.can_file_for_others && !defaults.requires_shared_project && !form.claimant
						? 'You have no projects eligible for your own claim. Choose Another employee to file for a colleague.'
						: 'No active project with approved expense categories is available for this employee.' }}
				</p>
			</section>

			<section v-if="!isCorrection" class="form-card">
				<h2 class="step-title"><span class="step-num step-num--done" aria-hidden="true">{{ stepNo.paid }}</span>{{ hasMultipleInvoices ? 'How were these paid?' : 'How was this paid?' }}</h2>
				<p v-if="form.claimant" class="text-sm text-muted">{{ defaults.employee_name }} paid personally and will be reimbursed after approval.</p>
				<p v-else-if="hasMultipleInvoices" class="mb-3 text-sm text-muted">Use the same payment source for all invoices in this submission.</p>
				<p v-if="form.reimbursement_source === 'MANAGER_ADVANCE' && !managerAdvance?.enabled" class="mb-3 text-sm text-muted">
					Your saved submission uses your manager’s advance.
				</p>
				<div v-if="!form.claimant" class="grid sm:grid-cols-2 gap-3" :class="{ 'lg:grid-cols-3': managerAdvance?.enabled }">
					<button
						v-for="source in sourceChoices"
						:key="source.value"
						type="button"
						:disabled="source.disabled"
						:class="['option-card', form.reimbursement_source === source.value ? 'option-card--on' : '']"
						:aria-pressed="form.reimbursement_source === source.value"
						@click="form.reimbursement_source = source.value"
					>
						<span class="font-semibold">{{ source.label }}</span>
						<span class="text-sm text-muted">{{ source.hint }}</span>
					</button>
				</div>
				<label v-if="form.reimbursement_source === 'OWN_ADVANCE'" class="field-label mt-4"
					>Employee advance *<select
						v-model="form.employee_advance"
						required
						class="field-input"
					>
						<option value="" disabled>Select the advance to settle</option>
						<option
							v-for="advance in defaults.own_advances"
							:key="advance.name"
							:value="advance.name"
						>
							{{ advance.name }} · {{ advance.purpose || "Advance" }} ·
							{{ money(advance.residual) }} available
						</option>
					</select></label
				>
				<p v-if="selectedAdvance && total > 0" class="form-hint mt-3 mb-0">
					{{ money(Math.min(total, selectedAdvance.residual)) }} will be offset against
					this advance. Any remaining
					{{ money(Math.max(total - selectedAdvance.residual, 0)) }}
					is due for reimbursement after approval.
				</p>
				<p v-if="form.reimbursement_source === 'MANAGER_ADVANCE' && managerAdvance?.enabled" class="form-hint mt-3 mb-0">
					{{ managerAdvance.manager_name || "Your manager" }} has {{ money(managerAdvance.maximum_available) }} available on a single eligible advance. Approved bills are settled from that advance.
				</p>
				<p v-if="managerFundingShortfall" class="warning-box mt-3">
					The claim total exceeds the available balance. Choose a different payment source or review your invoice amounts.
				</p>
			</section>

			<section v-if="isIntegrated && !isCorrection && !form.claimant" class="form-card">
				<h2 class="step-title"><span class="step-num" :class="{ 'step-num--done': invoicePath }" aria-hidden="true">{{ stepNo.invoice }}</span>Do you already have a proper invoice?</h2>
				<div class="grid sm:grid-cols-2 gap-3">
					<button
						type="button"
						:class="['option-card', invoicePath === 'EXISTING' ? 'option-card--on' : '']"
						@click="invoicePath = 'EXISTING'"
					>
						<span class="font-semibold">Yes, I have an invoice</span>
						<span class="text-sm text-muted"
							>Attach it and continue through the normal expense-claim flow.</span
						>
					</button>
					<button
						type="button"
						:class="['option-card', invoicePath === 'GENERATE' ? 'option-card--on' : '']"
						@click="invoicePath = 'GENERATE'"
					>
						<span class="font-semibold">No, prepare one now</span>
						<span class="text-sm text-muted"
							>Complete and sign an invoice on this device; it will be attached
							privately.</span
						>
					</button>
				</div>
			</section>

			<section v-if="usesInvoiceCards" class="min-w-0 space-y-3" aria-labelledby="invoice-section-title">
				<div class="flex flex-wrap items-end justify-between gap-3">
					<div class="min-w-0">
						<h2 id="invoice-section-title" class="step-title !mb-0"><span class="step-num" :class="{ 'step-num--done': itemsComplete }" aria-hidden="true">{{ stepNo.items }}</span>Invoices</h2>
						<p class="mt-1 text-sm text-muted">Attach one receipt per invoice. Its date determines the accounting period.</p>
					</div>
					<button type="button" class="btn-secondary" :disabled="invoiceBusy || invoices.length >= 10" @click="addInvoice">+ Add another invoice</button>
				</div>
				<p v-if="hasMultipleInvoices" class="text-sm text-muted">These invoices share the selected project. Each becomes a separate claim with approval based on its own amount.</p>
				<ExpenseInvoiceCard v-for="(invoice, index) in invoices" :key="invoice.key"
					:invoice="invoice" :number="index + 1" :open="activeInvoice === invoice.key"
					:removable="hasMultipleInvoices" :busy="invoiceBusy" :currency="defaults.currency" :today="defaults.expense_date"
					:accounts="accountOptions" :accounts-disabled="!form.project || loadingAccounts" :money="money"
					:total="invoiceTotal(invoice)" :ready="isInvoiceReady(invoice)"
					@toggle="activeInvoice = activeInvoice === invoice.key ? null : invoice.key"
					@receipt="chooseReceipt($event, invoice)" @add-item="invoice.items.push(blankInvoiceItem())"
					@remove-item="invoice.items.splice($event, 1)" @remove="removeInvoice(index)"
				/>
			</section>

			<section v-else-if="isCorrection || generatesInvoice || legacyExpenseDraft" class="space-y-3">
				<div class="flex flex-wrap items-end justify-between gap-2">
					<div>
						<h2 class="step-title !mb-0"><span class="step-num" :class="{ 'step-num--done': itemsComplete }" aria-hidden="true">{{ stepNo.items }}</span>Expense items</h2>
						<p class="text-sm text-muted mt-1">
							<template v-if="generatesInvoice">
								Enter the item name and project category. The signed invoice
								below supplies the amount and receipt evidence.
							</template>
							<template v-else>
								All items in this claim share the same bill date, which determines its accounting year.
							</template>
						</p>
					</div>
					<button
						v-if="!isCorrection && !generatesInvoice"
						type="button"
						class="btn-secondary"
						:disabled="form.expenses.length >= 10"
						@click="addExpense"
					>
						+ Add expense item
					</button>
				</div>

				<article v-for="(item, index) in form.expenses" :key="item.key" class="form-card item-card">
					<div class="flex items-center justify-between gap-3 mb-4">
						<h3 class="flex items-center gap-2.5 font-semibold text-ink"><span class="item-badge" aria-hidden="true">{{ index + 1 }}</span>Expense item {{ index + 1 }}</h3>
						<span v-if="!generatesInvoice && Number(item.amount) > 0" class="ml-auto text-sm font-semibold tabular-nums text-ink">{{ money(item.amount) }}</span>
						<button
							v-if="!isCorrection && !generatesInvoice && form.expenses.length > 1"
							type="button"
							class="text-sm font-medium text-bad"
							@click="removeExpense(index)"
						>
							Remove
						</button>
					</div>
					<div class="expense-portal-grid">
						<label class="field-label sm:col-span-2"
							>Item name *<input v-model.trim="item.item_name" maxlength="140" required class="field-input" />
						</label>
						<label class="field-label"
							>Date shown on invoice / bill *<input
								v-model="item.expense_date"
								type="date"
								required
								:max="defaults.expense_date"
								class="field-input"
						/></label>
						<SearchSelect
							v-model="item.account"
							:options="accountOptions"
							:disabled="!form.project || loadingAccounts"
							label="Project expense category *"
							placeholder="Type to find an approved expense category"
							required
						/>
						<label v-if="!generatesInvoice" class="field-label"
							>Supplier / payee<input
								v-model.trim="item.supplier_name"
								maxlength="160"
								class="field-input"
						/></label>
						<label v-if="!generatesInvoice" class="field-label"
							>Receipt / invoice number<input
								v-model.trim="item.invoice_number"
								maxlength="100"
								class="field-input"
						/></label>
						<label class="field-label sm:col-span-2"
							>Description and business purpose (optional)<textarea
								v-model.trim="item.description"
								maxlength="1000"
								rows="3"
								class="field-input"
							></textarea>
						</label>
						<label v-if="!generatesInvoice" class="field-label"
							>Amount ({{ defaults.currency }}) *<input
								v-model.number="item.amount"
								type="number"
								min="0.01"
								step="0.01"
								required
								class="field-input"
						/></label>
						<label v-else class="field-label"
							>Generated invoice total<input
								:value="money(form.expenses[0].amount)"
								readonly
								class="field-input"
						/></label>
						<label v-if="!generatesInvoice" class="field-label"
							>Receipt evidence *<input
								type="file"
								accept=".pdf,.png,.jpg,.jpeg"
								:required="!item.receipt_attachment && !item.receipt_content"
								:disabled="readingFiles || submitting"
								class="field-input"
								@change="chooseReceipt($event, item)"
						/></label>
					</div>
					<p v-if="generatesInvoice" class="form-hint mt-3 mb-0">
						The signed invoice prepared below will be used as this item's private
						receipt evidence. Its grand total becomes the expense amount.
					</p>
					<p v-if="item.receipt_filename" class="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-ok">
						<Icon name="check" size="sm" />Ready to upload privately: {{ item.receipt_filename }}
					</p>
					<a
						v-else-if="item.receipt_attachment"
						:href="item.receipt_attachment"
						target="_blank"
						rel="noopener"
						class="text-sm text-accent underline mt-2 inline-block"
						>Keep current receipt, or choose a replacement above</a
					>
				</article>
			</section>

			<section v-if="generatesInvoice" aria-label="Invoice generation">
				<div class="mb-3">
					<h2 class="text-xl font-semibold text-ink">Prepare and sign the invoice</h2>
					<p class="text-sm text-muted mt-1">
						No file download is created in this flow. The signed PDF is attached
						directly to your claim when you submit it.
					</p>
				</div>
				<InvoiceGenerator
					ref="invoiceGenerator"
					embedded
					:seed="invoiceSeed"
					:signature-context="claimSignatureContext"
					@total-change="setGeneratedInvoiceTotal"
				/>
			</section>

			<section v-if="isCorrection" class="form-card">
				<label class="field-label"
					>Correction note<textarea
						v-model.trim="form.correction_note"
						maxlength="500"
						rows="3"
						class="field-input"
						placeholder="Briefly tell the reviewer what you corrected"
					></textarea>
				</label>
			</section>

			</div>

			<aside class="form-rail space-y-4">
				<section class="summary-card" aria-label="Claim summary">
					<p class="eyebrow">Total claimed</p>
					<p class="summary-total">{{ money(total) }}</p>
					<dl class="summary-list">
						<div v-if="usesInvoiceCards"><dt>Invoices</dt><dd>{{ invoices.length }}</dd></div>
						<div><dt>Items</dt><dd>{{ claimItems.length }}</dd></div>
						<div v-if="!generatesInvoice"><dt>Receipts attached</dt><dd :class="receiptsReady === receiptRows.length ? 'text-ok' : ''">{{ receiptsReady }} of {{ receiptRows.length }}</dd></div>
						<div v-if="projectLabel"><dt>Project</dt><dd>{{ projectLabel }}</dd></div>
						<div v-if="!isCorrection"><dt>Paid via</dt><dd>{{ sourceLabel }}</dd></div>
					</dl>
					<button
						type="submit"
						class="btn-primary mt-4 min-h-11 w-full"
						:disabled="
							submitting ||
							claimantPending ||
							readingFiles ||
							(!isCorrection && !defaults.projects.length) ||
							(isIntegrated && !invoicePath) ||
							(generatesInvoice && total <= 0) ||
							managerFundingShortfall
						"
					>
						{{
							submitting
								? "Submitting…"
								: isCorrection
									? "Resubmit for receipt review"
									: generatesInvoice
										? "Sign and submit for receipt review"
										: hasMultipleInvoices
											? "Submit all invoices for review"
											: "Submit for receipt review"
						}}
					</button>
				</section>
				<section class="summary-card">
					<p class="text-sm font-semibold text-ink">What happens next</p>
					<ol class="next-steps mt-3">
						<li><span class="next-steps__dot">1</span><span>Next: independent receipt review</span></li>
						<li><span class="next-steps__dot">2</span><span><template v-if="defaults.skips_manager_approval">Then: Accounts classification</template><template v-else>Then: manager approval<template v-if="hasMultipleInvoices"> for each invoice</template><template v-else-if="!form.claimant && defaults.approver?.name"> by {{ defaults.approver.name }}</template></template></span></li>
						<li><span class="next-steps__dot">3</span><span>{{ form.claimant ? `Reimbursement due to ${defaults.employee_name}` : form.reimbursement_source === "PERSONAL" ? "Reimbursed to your approved bank account" : "Settled against the selected advance" }}</span></li>
					</ol>
				</section>
			</aside>
		</form>
	</div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";
import PageHeader from "../components/PageHeader.vue";
import Avatar from "../components/Avatar.vue";
import Icon from "../components/Icon.vue";
import SearchSelect from "../components/SearchSelect.vue";
import ExpenseClaimantPicker from "../components/ExpenseClaimantPicker.vue";
import ExpenseInvoiceCard from "../components/ExpenseInvoiceCard.vue";
import InvoiceGenerator from "./InvoiceGenerator.vue";
import { call } from "../lib/frappe";
import { ExpenseSubmission } from "../lib/expenseSubmission";

const API = "volunteering.volunteering.expense_claim_portal.";
const route = useRoute();
const isIntegrated = computed(() => route.name === "InvoiceExpenseClaim");
const correctionName = computed(() => String(route.query.correct || "").trim());
const isCorrection = computed(() => Boolean(correctionName.value));
const correctionDetail = ref(null);
const invoicePath = ref("");
const invoiceGenerator = ref(null);
let itemKey = 1;
let accountRequest = 0;
const defaults = ref({
	employee_name: "",
	currency: "INR",
	expense_date: "",
	projects: [],
	own_advances: [],
	approver: {},
});
const blankExpense = () => ({
	key: itemKey++,
	expense_date: defaults.value.expense_date || "",
	account: "",
	supplier_name: "",
	invoice_number: "",
	item_name: "",
	description: "",
	amount: null,
	receipt_filename: "",
	receipt_content: "",
	receipt_attachment: "",
});
const accountOptions = ref([]);
const blankInvoiceItem = () => ({
	key: itemKey++, item_name: "", description: "", amount: null,
	account: accountOptions.value.length === 1 ? accountOptions.value[0].value : "",
});
const blankInvoice = () => ({
	key: itemKey++, invoice_date: defaults.value.expense_date, supplier_name: "", invoice_number: "",
	receipt_filename: "", receipt_content: "", items: [blankInvoiceItem()],
});
const form = reactive({
	claimant: "",
	project: "",
	reimbursement_source: "PERSONAL",
	employee_advance: "",
	correction_note: "",
	expenses: [blankExpense()],
});
const invoices = ref([blankInvoice()]);
const activeInvoice = ref(invoices.value[0].key);
const legacyExpenseDraft = ref(false);
const usesInvoiceCards = computed(() => !isCorrection.value && !legacyExpenseDraft.value && (!isIntegrated.value || invoicePath.value === "EXISTING"));
const hasMultipleInvoices = computed(() => usesInvoiceCards.value && invoices.value.length > 1);
const claimItems = computed(() => usesInvoiceCards.value ? invoices.value.flatMap(invoice => invoice.items) : form.expenses);
const receiptRows = computed(() => usesInvoiceCards.value ? invoices.value : form.expenses);
const stepNo = computed(() => {
	let n = 0;
	const steps = { context: ++n };
	if (!isCorrection.value) steps.paid = ++n;
	if (isIntegrated.value && !isCorrection.value) steps.invoice = ++n;
	steps.items = ++n;
	return steps;
});
const invoiceTotal = invoice => invoice.items.reduce((sum, item) => sum + Number(item.amount || 0), 0);
const itemIdentified = item => item.account && item.item_name?.trim();
const completeItem = item => itemIdentified(item) && Number(item.amount) > 0;
const isInvoiceReady = invoice => Boolean(invoice.invoice_date && invoice.invoice_date <= defaults.value.expense_date && invoice.receipt_content && invoice.items.every(completeItem));
const receiptsReady = computed(() => receiptRows.value.filter(item => item.receipt_content || item.receipt_attachment).length);
const itemsComplete = computed(() => usesInvoiceCards.value ? invoices.value.every(isInvoiceReady) : form.expenses.every(item => generatesInvoice.value ? itemIdentified(item) : completeItem(item) && (item.receipt_content || item.receipt_attachment)));
const projectLabel = computed(() => isCorrection.value ? correctionDetail.value?.project_name || correctionDetail.value?.project || "" : defaults.value.projects.find((project) => project.value === form.project)?.label || "");
const sourceLabel = computed(() => form.reimbursement_source === "MANAGER_ADVANCE"
	? "Manager’s advance"
	: sourceChoices.value.find((source) => source.value === form.reimbursement_source)?.label || "Personal funds");
const loading = ref(true);
const loadingAccounts = ref(false);
const readingFiles = ref(false);
const submitting = ref(false);
const error = ref("");
const result = ref(null);
const batchWarnings = computed(() => [...new Set(result.value?.claims?.flatMap(claim => claim.warnings || []) || [])]);
const submissionStatus = ref("");
const choosingOther = ref(false);
const switchingClaimant = ref(false);
const claimantPickerKey = ref(0);
const claimantPending = computed(() => switchingClaimant.value || (choosingOther.value && !form.claimant));
const invoiceBusy = computed(() => readingFiles.value || submitting.value || switchingClaimant.value);
let submission;
let submitterEmployee;
async function recoverSubmission({ pendingOnly = false } = {}) {
	if (isCorrection.value || !submitterEmployee) return;
	const status = value => submissionStatus.value = value;
	const primary = new ExpenseSubmission({ slot: submitterEmployee + (isIntegrated.value ? ":combined" : ":single"), call, status });
	const slots = [primary];
	// Old multi-invoice attempts have their own storage slot. Retry them with
	// their original request key even when opened from the unified form.
	if (!isIntegrated.value) slots.push(new ExpenseSubmission({ slot: submitterEmployee + ":multiple", call, status, store: primary.store }));
	const entries = await Promise.all(slots.map(async client => ({ client, record: await client.store.get(client.slot) })));
	const matching = entries.find(entry => entry.record?.args) || (!pendingOnly && entries.find(entry => entry.record));
	submission = matching?.client || primary;
	if (!matching) return;
	const recovered = await submission.restore();
	if (recovered) { result.value = recovered; return; }
	const saved = submission.pending?.draft;
	if (!saved) return;
	const { claimant, project, reimbursement_source, employee_advance, expenses } = saved.form || saved;
	if (claimant) defaults.value = await call(`${API}get_expense_claim_form`, { claimant });
	Object.assign(form, { claimant, project, reimbursement_source, employee_advance });
	if (expenses) form.expenses = expenses;
	if (saved.invoices?.length) {
		invoices.value = saved.invoices;
		activeInvoice.value = invoices.value[0].key;
	}
	invoicePath.value = saved.invoicePath || "";
	legacyExpenseDraft.value = !saved.invoices && !generatesInvoice.value;
	const keys = [...form.expenses, ...invoices.value.flatMap(invoice => [invoice, ...invoice.items])];
	itemKey = Math.max(itemKey, ...keys.map(item => Number(item.key) + 1));
	accountOptions.value = await call(`${API}get_project_accounts`, { project, claimant });
	submissionStatus.value ||= "Your previous submission is saved on this device. Retry it safely below.";
}
async function retrySavedSubmission() {
    if (submitting.value || !submission?.pending) return;
    submitting.value = true; error.value = "";
    try { result.value = await submission.retry(); }
    catch (e) { error.value = e.message; }
    finally { submitting.value = false; }
}
const total = computed(() => claimItems.value.reduce((sum, item) => sum + Number(item.amount || 0), 0));
const generatesInvoice = computed(
	() => isIntegrated.value && invoicePath.value === "GENERATE" && !isCorrection.value,
);
const invoiceSeed = computed(() => ({
	expense_date: form.expenses[0]?.expense_date || "",
	description: form.expenses[0]?.item_name || form.expenses[0]?.description || "",
}));
const claimSignatureContext = computed(() => {
	const item = form.expenses[0] || {};
	return {
		project: form.project,
		reimbursement_source: form.reimbursement_source,
		employee_advance: form.employee_advance,
		expense: {
			expense_date: item.expense_date,
			account: item.account,
			item_name: item.item_name,
			description: item.description,
			amount: item.amount,
		},
	};
});
const selectedAdvance = computed(() =>
	form.reimbursement_source === "OWN_ADVANCE"
		? defaults.value.own_advances.find((advance) => advance.name === form.employee_advance)
		: null,
);
const managerAdvance = computed(() => defaults.value.manager_advance);
const managerFundingShortfall = computed(() =>
	form.reimbursement_source === "MANAGER_ADVANCE" && managerAdvance.value?.enabled &&
	total.value > Number(managerAdvance.value.maximum_available || 0),
);
const sourceChoices = computed(() => [
	{
		value: "PERSONAL",
		label: "Paid personally",
		hint: "Reimburse me after approval",
		disabled: false,
	},
	{
		value: "OWN_ADVANCE",
		label: "Against my advance",
		hint: defaults.value.own_advances.length
			? "Settle an advance already paid to me"
			: "No paid unsettled advance is available",
		disabled: !defaults.value.own_advances.length,
	},
	...(managerAdvance.value?.enabled ? [{
		value: "MANAGER_ADVANCE",
		label: "Against manager’s advance",
		hint: managerAdvance.value.available ? "Use your manager’s paid advance" : "No eligible balance is available",
		disabled: !managerAdvance.value.available,
	}] : []),
]);

onMounted(loadForm);
watch(
	() => form.reimbursement_source,
	(source) => {
		if (source !== "OWN_ADVANCE") form.employee_advance = "";
	},
);
watch(invoicePath, (path) => {
	if (path !== "GENERATE") return;
	form.expenses.splice(1);
	const item = form.expenses[0];
	item.supplier_name = "";
	item.invoice_number = "";
	item.receipt_filename = "";
	item.receipt_content = "";
	item.receipt_attachment = "";
});

async function loadDefaults() {
	loading.value = true;
	error.value = "";
	try {
		defaults.value = await call(`${API}get_expense_claim_form`);
		submitterEmployee = defaults.value.employee;
		form.expenses.forEach((item) => (item.expense_date = defaults.value.expense_date));
		invoices.value.forEach(invoice => (invoice.invoice_date = defaults.value.expense_date));
		if (
			route.query.reimbursement_source === "OWN_ADVANCE" &&
			defaults.value.own_advances.some(
				(advance) => advance.name === route.query.employee_advance,
			)
		) {
			form.reimbursement_source = "OWN_ADVANCE";
			form.employee_advance = String(route.query.employee_advance);
		}
		const requestedProject = String(route.query.project || "");
		if (!isCorrection.value && defaults.value.projects.some((project) => project.value === requestedProject)) {
			form.project = requestedProject;
			await projectChanged();
		} else if (defaults.value.projects.length === 1) {
			form.project = defaults.value.projects[0].value;
			await projectChanged();
		}
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		loading.value = false;
	}
}

async function loadForm() {
	await loadDefaults();
	if (!isCorrection.value || error.value) {
		if (error.value) return;
		loading.value = true;
		try { await recoverSubmission(); }
		catch (e) { error.value = e.message || String(e); }
		finally { loading.value = false; }
		return;
	}
	loading.value = true;
	try {
		const detail = await call(`${API}get_my_expense_claim`, { name: correctionName.value });
		if (!detail.can_correct) throw new Error("This claim is not available for correction.");
		correctionDetail.value = detail;
		form.project = detail.project;
		accountOptions.value = detail.account_options || [];
		form.expenses = (detail.expenses || []).map((item) => ({
			key: itemKey++,
			name: item.name,
			expense_date: item.expense_date,
			account: item.account,
			supplier_name: item.supplier_name,
			invoice_number: item.invoice_number,
			item_name: item.item_name || "",
			description: item.description,
			amount: Number(item.amount || 0),
			receipt_filename: "",
			receipt_content: "",
			receipt_attachment: item.receipt_attachment,
		}));
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		loading.value = false;
	}
}

async function changeClaimant(claimant) {
	if (claimant === form.claimant || switchingClaimant.value) return;
	const hasDetails = [...form.expenses, ...invoices.value].some(row => row.receipt_content || row.supplier_name || row.invoice_number)
		|| [...form.expenses, ...invoices.value.flatMap(invoice => invoice.items)].some(item => item.item_name || item.description || item.amount);
	if (hasDetails && !window.confirm("Changing the employee will clear the expense details and receipts. Continue?")) {
		choosingOther.value = Boolean(form.claimant);
		claimantPickerKey.value += 1;
		return;
	}
	switchingClaimant.value = true;
	try {
		const options = await call(`${API}get_expense_claim_form`, { claimant });
		defaults.value = options;
		form.claimant = claimant;
		form.reimbursement_source = "PERSONAL";
		form.employee_advance = "";
		invoicePath.value = claimant && isIntegrated.value ? "EXISTING" : "";
		form.expenses = [blankExpense()];
		resetInvoices();
		form.project = options.projects.length === 1 ? options.projects[0].value : "";
		await projectChanged();
	} catch (e) {
		error.value = e.message || String(e);
		choosingOther.value = Boolean(form.claimant);
		claimantPickerKey.value += 1;
	} finally {
		switchingClaimant.value = false;
	}
}

async function projectChanged() {
	const request = ++accountRequest;
	error.value = "";
	const allItems = () => [...form.expenses, ...invoices.value.flatMap(invoice => invoice.items)];
	allItems().forEach((item) => (item.account = ""));
	accountOptions.value = [];
	if (!form.project) { loadingAccounts.value = false; return; }
	loadingAccounts.value = true;
	try {
		const options = await call(`${API}get_project_accounts`, { project: form.project, claimant: form.claimant });
		if (request !== accountRequest) return;
		accountOptions.value = options;
		if (accountOptions.value.length === 1) {
			allItems().forEach((item) => (item.account = accountOptions.value[0].value));
		}
	} catch (e) {
		if (request === accountRequest) error.value = e.message || String(e);
	} finally {
		if (request === accountRequest) loadingAccounts.value = false;
	}
}

function resetInvoices() {
	invoices.value = [blankInvoice()];
	activeInvoice.value = invoices.value[0].key;
}

async function addInvoice() {
	if (invoices.value.length >= 10) return;
	const invoice = blankInvoice();
	invoices.value.push(invoice);
	activeInvoice.value = invoice.key;
	await nextTick();
	document.querySelector(`[data-invoice-key="${invoice.key}"] button`)?.focus();
}

async function removeInvoice(index) {
	if (invoices.value.length <= 1) return;
	invoices.value.splice(index, 1);
	const next = invoices.value[Math.min(index, invoices.value.length - 1)];
	activeInvoice.value = next.key;
	await nextTick();
	document.querySelector(`[data-invoice-key="${next.key}"] button`)?.focus();
}

function addExpense() {
	if (form.expenses.length >= 10) return;
	const item = blankExpense();
	if (accountOptions.value.length === 1) item.account = accountOptions.value[0].value;
	form.expenses.push(item);
}

function removeExpense(index) {
	if (form.expenses.length > 1) form.expenses.splice(index, 1);
}

async function chooseReceipt(event, item) {
	const file = event.target.files?.[0];
	item.receipt_filename = "";
	item.receipt_content = "";
	if (!file) return;
	if (file.size > 5 * 1024 * 1024) {
		error.value = "Each receipt must be 5 MB or smaller.";
		event.target.value = "";
		return;
	}
	readingFiles.value = true;
	try {
		item.receipt_filename = file.name;
		item.receipt_content = await fileBase64(file);
	} catch (e) {
		error.value = "The selected receipt could not be read.";
		event.target.value = "";
	} finally {
		readingFiles.value = false;
	}
}

function fileBase64(file) {
	return new Promise((resolve, reject) => {
		const reader = new FileReader();
		reader.onload = () => resolve(String(reader.result || "").split(",")[1] || "");
		reader.onerror = reject;
		reader.readAsDataURL(file);
	});
}

async function submitClaim(event) {
	if (submitting.value || readingFiles.value || claimantPending.value) return;
	error.value = "";
	if (isIntegrated.value && !invoicePath.value) {
		error.value = "Choose whether you already have an invoice or need to prepare one.";
		return;
	}
	if (usesInvoiceCards.value) {
		const invalid = event.currentTarget.querySelector("input:invalid, select:invalid, textarea:invalid");
		if (invalid) {
			const panel = invalid.closest("[data-invoice-key]");
			if (panel) activeInvoice.value = Number(panel.dataset.invoiceKey);
			await nextTick();
			invalid.reportValidity();
			return;
		}
		if (loadingAccounts.value || !invoices.value.every(isInvoiceReady)) {
			const incomplete = invoices.value.find(invoice => !isInvoiceReady(invoice));
			if (incomplete) activeInvoice.value = incomplete.key;
			error.value = "Complete each invoice and enter an item name, category and amount for every item.";
			return;
		}
	} else if (
		!generatesInvoice.value &&
		form.expenses.some((item) => !item.receipt_content && !item.receipt_attachment)
	) {
		error.value = "Attach receipt evidence to every expense item.";
		return;
	}
	submitting.value = true;
	try {
		const { claimant, project, reimbursement_source, employee_advance } = form;
		const context = { project, reimbursement_source, employee_advance, ...(claimant ? { claimant } : {}) };
		// The stable key is only for Vue rendering; it is not claim data.
		const expenses = form.expenses.map(({ key, receipt_attachment, ...item }) => item);
		if (isCorrection.value) {
			result.value = await call(`${API}resubmit_expense_claim`, {
				name: correctionName.value,
				payload: { expenses, correction_note: form.correction_note },
			});
		} else if (generatesInvoice.value) {
			const invoicePayload = invoiceGenerator.value?.getSubmissionPayload();
			result.value = await submission.submit(`${API}submit_generated_invoice_expense_claim`, { claim_payload: { ...context, expenses }, invoice_payload: invoicePayload }, { form: JSON.parse(JSON.stringify(form)), invoicePath: invoicePath.value });
		} else if (usesInvoiceCards.value) {
			const bills = invoices.value.map(({ key, items, ...details }) => ({ ...details, items: items.map(({ key, ...item }) => item) }));
			const method = hasMultipleInvoices.value ? "submit_multi_invoice_expense_claim" : "submit_expense_claim";
			const payload = hasMultipleInvoices.value ? { ...context, invoices: bills } : { ...context, invoice: bills[0] };
			result.value = await submission.submit(`${API}${method}`, { payload }, {
				form: context, invoices: JSON.parse(JSON.stringify(invoices.value)), invoicePath: invoicePath.value,
			});
		} else {
			result.value = await submission.submit(`${API}submit_expense_claim`, { payload: { ...context, expenses } }, { form: JSON.parse(JSON.stringify(form)), invoicePath: invoicePath.value });
		}
		window.scrollTo({ top: 0, behavior: "smooth" });
	} catch (e) {
		error.value = e.message || String(e);
		window.scrollTo({ top: 0, behavior: "smooth" });
	} finally {
		submitting.value = false;
	}
}

async function startAnother() {
	await submission?.reset();
	result.value = null;
	error.value = "";
	legacyExpenseDraft.value = false;
	form.project = "";
	form.reimbursement_source = "PERSONAL";
	form.employee_advance = "";
	form.expenses = [blankExpense()];
	invoicePath.value = form.claimant && isIntegrated.value ? "EXISTING" : "";
	accountOptions.value = [];
	resetInvoices();
	if (defaults.value.projects.length === 1) {
		form.project = defaults.value.projects[0].value;
		await projectChanged();
	}
	await recoverSubmission({ pendingOnly: true });
}

function setGeneratedInvoiceTotal(value) {
	if (!form.expenses[0]) return;
	form.expenses[0].amount = Number(value || 0);
}

function money(value) {
	return new Intl.NumberFormat("en-IN", {
		style: "currency",
		currency: defaults.value.currency || "INR",
		maximumFractionDigits: 2,
	}).format(Number(value || 0));
}

function plainText(value) {
	const document = new DOMParser().parseFromString(String(value), "text/html");
	return document.body.textContent || "";
}
</script>

<style scoped>
.expense-portal-grid {
	@apply grid sm:grid-cols-2 gap-4;
}
.person-chip { @apply flex min-w-0 max-w-full items-center gap-2.5 rounded-xl border border-line bg-soft py-1.5 pl-1.5 pr-3.5; }
.item-badge { @apply inline-flex h-6 w-6 items-center justify-center rounded-full bg-navy-900 text-[11px] font-bold text-white; }
.item-card { border-left: 3px solid var(--navy-100); }
.success-mark {
	@apply mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-ok-soft text-2xl font-bold text-ok;
}
</style>
