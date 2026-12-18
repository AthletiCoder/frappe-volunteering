<template>
	<div>
		<PageHeader
			eyebrow="Expenses"
			:title="selected ? selected.name : 'Expense claim work'"
			:subtitle="
				selected
					? `${selected.employee_name} · ${selected.project_name || selected.project}`
					: 'Verify receipts, decide claims and reimburse approved expenses from Home.'
			"
		>
			<template #actions>
				<RouterLink v-if="approvalHistory" to="/approved-requests/expenses" class="btn-secondary">Back to my approvals</RouterLink>
				<RouterLink v-else-if="reviewProject" :to="{ path: '/projects', query: { project: reviewProject, spending: 'claims' } }" class="btn-secondary">Back to project spending</RouterLink>
				<button v-else-if="selected" type="button" class="btn-secondary" @click="closeDetail">
					Back to queue
				</button>
				<RouterLink to="/home" class="btn-back">Home</RouterLink>
			</template>
		</PageHeader>

		<p v-if="error" class="error-box mb-4" role="alert">{{ error }}</p>
		<p v-if="success" class="success-box mb-4" role="status">{{ success }}</p>
		<p v-if="loading" class="text-muted" role="status">Loading expense claims…</p>

		<template v-if="!loading && !selected && !readOnly">
			<div class="list-board">
				<aside class="min-w-0">
					<div class="filter-rail kit-panel" role="group" aria-label="Queues">
						<button
							v-for="option in visibleTabs"
							:key="option.key"
							type="button"
							:class="['filter-btn', tab === option.key ? 'filter-btn--active' : '']"
							:aria-pressed="tab === option.key"
							@click="tab = option.key"
						>
							<span class="min-w-0 flex-1 truncate text-left">{{ option.label }}</span> <span class="filter-btn__count">{{ counts[option.key] || 0 }}</span>
						</button>
					</div>
				</aside>
				<section class="min-w-0" aria-label="Queue">
					<div v-if="!currentQueue.length" class="kit-panel flex flex-col items-center px-6 py-12 text-center">
						<span class="flex h-12 w-12 items-center justify-center rounded-2xl bg-ok-soft text-ok"><Icon name="check" /></span>
						<h2 class="mt-3 text-base font-semibold">Nothing waiting here</h2>
						<p class="mt-1 text-sm text-muted">This queue is clear.</p>
					</div>
					<div v-else class="kit-panel overflow-hidden">
						<button
							v-for="claim in currentQueue"
							:key="claim.name"
							type="button"
							class="queue-row group"
							@click="openDetail(claim.name)"
						>
							<Avatar :name="claim.employee_name" />
							<span class="min-w-0 flex-1">
								<strong class="block truncate text-sm text-ink">{{ claim.employee_name }}</strong>
								<span class="block truncate text-xs text-muted">{{ claim.name }} · {{ claim.project || "No project" }}</span>
							</span>
							<span class="shrink-0 text-right">
								<strong class="block tabular-nums text-ink">{{ money(claim.amount, claim.currency) }}</strong>
								<span class="block text-xs text-muted">{{ date(claim.posting_date) }}</span>
							</span>
							<Icon name="arrow-right" size="sm" class="hidden shrink-0 text-muted transition-transform group-hover:translate-x-0.5 group-hover:text-navy-900 sm:block" />
						</button>
					</div>
				</section>
			</div>
		</template>

		<template v-if="!loading && selected">
			<div :class="readOnly ? 'mx-auto max-w-5xl' : 'triage'">
				<QueueRail
					v-if="!readOnly"
					class="triage__rail hidden xl:flex"
					:items="railItems"
					:active-key="selected.name"
					:label="railLabel"
					@open="openDetail"
					@close="closeDetail"
				/>
				<div class="min-w-0">
			<section class="form-card mb-5">
				<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
					<Summary label="Employee" :value="selected.employee_name" />
					<Summary v-if="selected.filed_by" label="Filed by" :value="selected.filed_by" />
					<Summary label="Project" :value="selected.project_name || selected.project" />
					<Summary label="Payment source" :value="selected.source" />
					<Summary label="Workflow" :value="selected.stage || selected.workflow_state" />
					<Summary v-if="selected.pending_with" label="Pending with" :value="selected.pending_with" />
					<Summary v-if="selected.approved_on" label="Approved by you" :value="date(selected.approved_on)" />
					<Summary label="Accounting date" :value="date(selected.posting_date)" />
				</div>
				<div class="grid gap-3 grid-cols-2 sm:grid-cols-3 mt-4">
					<Amount
						label="Claimed"
						:value="money(selected.claimed_amount, selected.currency)"
					/>
					<Amount
						label="Sanctioned"
						:value="reviewProject && !selected.approval_recorded ? '—' : money(selected.sanctioned_amount, selected.currency)"
					/>
					<Amount
						label="Already settled"
						:value="money(selected.reimbursed_amount, selected.currency)"
					/>
				</div>
			</section>
			<section v-if="selected.duplicate_receipts?.length" class="warning-box mb-5" aria-labelledby="duplicate-receipt-heading">
				<h2 id="duplicate-receipt-heading" class="font-semibold">Possible duplicate receipt</h2>
				<p v-if="selected.receipt_review_status === 'Verified'" class="mt-1 text-sm">Receipts were verified. Check the matching claims before processing this expense.</p>
				<p v-if="!readOnly && selected.receipt_review_status === 'Verified' && selected.receipt_review_notes" class="mt-1 whitespace-pre-wrap text-sm">{{ selected.receipt_review_notes }}</p>
				<ul class="mt-3 space-y-2 text-sm">
					<li v-for="match in selected.duplicate_receipts" :key="match.name">
						<RouterLink v-if="match.review_project" :to="{ path: '/expense-claim-workflow', query: { claim: match.name, review_project: match.review_project } }" class="font-semibold underline" target="_blank" rel="noopener">{{ match.name }}</RouterLink>
						<strong v-else>{{ match.name }}</strong>
						<span> · {{ date(match.posting_date) }} · {{ match.stage }}</span>
						<span class="block">{{ match.reasons.join(' · ') }}</span>
					</li>
				</ul>
			</section>
			<section v-if="readOnly && (selected.remark || selected.receipt_review_notes || selected.classification_note)" class="form-card mb-5 space-y-2">
				<h2 class="form-title">Claim notes</h2>
				<p v-if="selected.remark" class="whitespace-pre-wrap text-sm">{{ selected.remark }}</p>
				<p v-if="selected.receipt_review_notes" class="whitespace-pre-wrap text-sm"><strong>Receipt review</strong> · {{ selected.receipt_review_notes }}</p>
				<p v-if="selected.classification_note" class="whitespace-pre-wrap text-sm"><strong>Accounts classification</strong> · {{ selected.classification_note }}</p>
			</section>
			<section v-if="selected.related_invoices?.length > 1" class="form-card mb-5">
				<h2 class="form-title">Linked invoice submission</h2>
				<p class="text-sm text-muted mb-3">Approval authority for this invoice is based on {{ money(selected.approval_basis, selected.currency) }}. Each linked invoice is reviewed separately.</p>
				<div class="divide-y divide-line">
					<div v-for="invoice in selected.related_invoices" :key="invoice.name" class="flex w-full justify-between gap-3 py-3 text-left text-sm text-muted">
						<span>{{ invoice.name }} · {{ date(invoice.posting_date) }} · {{ invoice.workflow_state }}</span><span>{{ money(invoice.total_claimed_amount, selected.currency) }}</span>
					</div>
				</div>
			</section>

			<section class="form-card mb-5">
				<h2 class="form-title">Expense items and receipts</h2>
				<article v-for="item in selected.expenses" :key="item.name" class="expense-row">
					<div class="flex flex-wrap justify-between gap-3">
						<div class="min-w-0">
							<strong>{{ item.item_name || item.category }}</strong>
							<p v-if="item.description" class="text-sm mt-1 whitespace-pre-wrap">{{ item.description }}</p>
							<p class="text-xs text-muted mt-1">
								<span v-if="item.item_name">{{ item.category }} · </span>
								{{ item.supplier_name || "Supplier not recorded" }}
								<span v-if="item.invoice_number">
									· {{ item.invoice_number }}</span
								>
								· {{ date(item.expense_date) }}
							</p>
						</div>
						<strong>{{ money(item.amount, selected.currency) }}</strong>
					</div>
					<ul v-if="item.allocations?.length" class="mt-3 space-y-1 rounded-lg bg-soft px-3 py-2 text-sm">
						<li v-for="allocation in item.allocations" :key="allocation.expense_account" class="flex justify-between gap-3">
							<span>{{ allocation.expense_account }}</span>
							<strong>{{ money(allocation.amount, selected.currency) }}</strong>
						</li>
					</ul>
					<a
						v-if="item.receipt_attachment"
						:href="item.receipt_attachment"
						target="_blank"
						rel="noopener"
						class="text-sm text-accent underline mt-2 inline-block"
						>Open private receipt</a
					>
				</article>
			</section>
			<section v-if="selected.payments?.length" class="form-card mb-5">
				<h2 class="form-title">Payment history</h2>
				<div v-for="entry in selected.payments" :key="entry.name" class="expense-row text-sm">
					<div class="flex flex-wrap justify-between gap-2"><strong>{{ entry.name }}</strong><strong>{{ money(entry.amount, selected.currency) }}</strong></div>
					<p class="mt-1 text-muted">Posted {{ date(entry.posting_date) }} · {{ entry.paid_from }}</p>
					<p v-if="entry.reference_no" class="mt-1 text-muted">{{ entry.reference_no }} · {{ date(entry.reference_date) }}</p>
				</div>
			</section>
			<section v-if="selected.timeline?.length" class="form-card mb-5">
				<h2 class="form-title">Claim history</h2>
				<div v-for="(event, index) in selected.timeline" :key="index" class="expense-row text-sm">
					<div class="flex flex-wrap justify-between gap-2"><strong>{{ event.label }}</strong><span class="text-muted">{{ date(event.when) }}</span></div>
					<p v-if="event.by" class="text-muted">{{ event.by }}</p>
					<p v-if="event.detail" class="mt-1 whitespace-pre-wrap">{{ event.detail }}</p>
				</div>
			</section>

			<section v-if="selected.access.receipt_review" class="form-card mb-5">
				<h2 class="form-title">Receipt review</h2>
				<p class="form-hint">Open the attached receipts before recording your decision.</p>
				<label class="field-label mt-4"
					>Review notes<textarea
						v-model.trim="review.notes"
						rows="3"
						class="field-input"
					></textarea>
				</label>
				<div class="flex flex-wrap justify-end gap-2 mt-4">
					<button
						type="button"
						class="btn-danger"
						:disabled="busy"
						@click="requestCorrection"
					>
						Request correction
					</button>
					<button
						type="button"
						class="btn-primary"
						:disabled="busy"
						@click="verifyReceipts"
					>
						Verify receipts
					</button>
				</div>
			</section>

			<section v-if="selected.access.approval" class="form-card mb-5">
				<h2 class="form-title">Manager decision</h2>
				<p class="form-hint">
					Approve the full claim or reduce individual sanctioned amounts. A zero total
					should be rejected.
				</p>
				<div class="space-y-3">
					<label v-for="item in selected.expenses" :key="item.name" class="sanction-row">
						<span>
							<strong>{{ item.category }}</strong>
							<small>Claimed {{ money(item.amount, selected.currency) }}</small>
						</span>
						<input
							v-model.number="sanctioned[item.name]"
							type="number"
							min="0"
							:max="item.amount"
							step="0.01"
							class="field-input mt-0"
							:aria-label="`Sanctioned amount for ${item.category}`"
						/>
					</label>
				</div>
				<p class="text-right font-semibold mt-3">
					Sanctioned total: {{ money(sanctionedTotal, selected.currency) }}
				</p>
				<div v-if="approvalMessage" class="warning-box mt-4">{{ approvalMessage }}</div>
				<label class="field-label mt-4"
					>Decision note / reason<textarea
						v-model.trim="decisionReason"
						rows="3"
						class="field-input"
					></textarea>
				</label>
				<div class="flex flex-wrap justify-end gap-2 mt-4">
					<button
						type="button"
						class="btn-danger"
						v-if="selected.approval_flags.can_reject"
						:disabled="busy"
						@click="decide('reject')"
					>
						Reject
					</button>
					<button
						v-if="selected.approval_flags.can_escalate"
						type="button"
						class="btn-secondary"
						:disabled="busy"
						@click="decide('escalate')"
					>
						Escalate
					</button>
					<button
						v-if="selected.approval_flags.can_approve"
						type="button"
						class="btn-primary"
						:disabled="busy"
						@click="decide('approve')"
					>
						Approve {{ money(sanctionedTotal, selected.currency) }}
					</button>
				</div>
			</section>

			<section v-if="selected.access.classification" class="form-card mb-5">
				<h2 class="form-title">Accounts classification</h2>
				<p class="form-hint">
					Allocate every sanctioned item to one
					or more Expense Accounts. This submits the claim and posts the expense liability;
					payment remains a separate later step.
				</p>
				<div class="space-y-4">
					<section
						v-for="item in classificationRows"
						:key="item.expense_detail"
						class="rounded-xl border border-line bg-bg p-4"
					>
						<div class="flex flex-wrap justify-between gap-2 mb-3">
							<div>
								<strong>{{ item.label }}</strong>
								<p v-if="item.suggested_accounts.length" class="field-help mt-1">
									Project suggestions: {{ suggestedLabels(item) }}
								</p>
							</div>
							<strong>{{ money(item.required_amount, selected.currency) }}</strong>
						</div>
						<div class="space-y-3">
							<div
								v-for="(allocation, index) in item.allocations"
								:key="`${item.expense_detail}-${index}`"
								class="grid gap-3 sm:grid-cols-[minmax(0,1fr)_10rem_auto] sm:items-end"
							>
								<SearchSelect
									v-model="allocation.expense_account"
									:label="`Expense account ${index + 1}`"
									:required="true"
									:disabled="busy"
									:options="classificationAccountOptions(item, index)"
								/>
								<label class="field-label"
									>Amount *<input
										v-model.number="allocation.amount"
										type="number"
										min="0.01"
										step="0.01"
										class="field-input"
								/></label>
								<button
									type="button"
									class="btn-secondary text-bad"
									:disabled="busy || item.allocations.length === 1"
									@click="removeAllocation(item, index)"
								>
									Remove
								</button>
							</div>
						</div>
						<div class="flex flex-wrap items-center justify-between gap-3 mt-3">
							<button type="button" class="btn-secondary" :disabled="busy" @click="addAllocation(item)">
								+ Split to another account
							</button>
							<p :class="['text-sm font-semibold', allocationMatches(item) ? 'text-ok' : 'text-bad']">
								Allocated {{ money(allocationTotal(item), selected.currency) }} of
								{{ money(item.required_amount, selected.currency) }}
							</p>
						</div>
					</section>
				</div>
				<label class="field-label mt-4"
					>Accounts note<textarea v-model.trim="classificationNote" rows="3" class="field-input"></textarea>
				</label>
				<div class="flex justify-end mt-5">
					<button type="button" class="btn-primary" :disabled="busy || !classificationValid" @click="finaliseClassification">
						Finalise accounts and submit claim
					</button>
				</div>
			</section>

			<section v-if="selected.access.reimbursement" class="form-card">
				<h2 class="form-title">Accounts reimbursement</h2>
				<p class="form-hint">
					Submitting creates the accounting Payment Entry and settles the approved
					liability. It does not call a bank API.
				</p>
				<div class="grid gap-4 sm:grid-cols-2">
					<label class="field-label"
						>Pay from *<select
							v-model="payment.paid_from"
							required
							class="field-input"
						>
							<option value="" disabled>Select a bank or cash ledger</option>
							<option
								v-for="account in selected.payment.accounts"
								:key="account.value"
								:value="account.value"
							>
								{{ account.label }} · {{ account.type }}
							</option>
						</select></label
					>
					<label class="field-label"
						>Mode of payment<select
							v-model="payment.mode_of_payment"
							class="field-input"
						>
							<option value="">Not specified</option>
							<option
								v-for="mode in selected.payment.modes_of_payment"
								:key="mode.name"
								:value="mode.name"
							>
								{{ mode.name }}
							</option>
						</select></label
					>
					<label class="field-label"
						>Posting date *<input
							v-model="payment.posting_date"
							type="date"
							required
							class="field-input"
					/></label>
					<template v-if="selectedPaymentAccount?.type === 'Bank'">
						<label class="field-label"
							>Transaction reference number *<input
								v-model.trim="payment.reference_no"
								required
								class="field-input"
						/></label>
						<label class="field-label"
							>Transaction reference date *<input
								v-model="payment.reference_date"
								type="date"
								required
								class="field-input"
						/></label>
					</template>
				</div>
				<div v-if="selectedPaymentAccount?.type === 'Bank'" class="info-box mt-4">
					<template v-if="selected.payment.approved_bank">
						<strong>Approved employee bank details</strong>
						<p class="mt-1">
							{{ selected.payment.approved_bank.bank_name }} ·
							{{ selected.payment.approved_bank.account_number_masked }} ·
							{{ selected.payment.approved_bank.ifsc }}
						</p>
					</template>
					<p v-else>
						No approved employee bank account is available; choose Cash or obtain
						approval first.
					</p>
				</div>
				<div class="flex justify-end mt-5">
					<button
						type="button"
						class="btn-primary"
						:disabled="busy || !payment.paid_from"
						@click="reimburse"
					>
						Create and submit Payment Entry
					</button>
				</div>
			</section>
				</div>
			</div>
		</template>
	</div>
</template>

<script setup>
import { computed, defineComponent, h, onMounted, reactive, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import PageHeader from "../components/PageHeader.vue";
import Icon from "../components/Icon.vue";
import QueueRail from "../components/QueueRail.vue";
import Avatar from "../components/Avatar.vue";
import SearchSelect from "../components/SearchSelect.vue";
import { call } from "../lib/frappe";

const API = "volunteering.volunteering.expense_claim_workflow_portal.";
const route = useRoute();
const router = useRouter();
const reviewProject = computed(() => String(route.query.review_project || ""));
const approvalHistory = computed(() => route.query.approved === "1");
const readOnly = computed(() => Boolean(reviewProject.value || approvalHistory.value));
const loading = ref(true);
const busy = ref(false);
const error = ref("");
const success = ref("");
const queuePayload = ref({ queues: {}, counts: {} });
const selected = ref(null);
const tab = ref(String(route.query.view || "receipt_review"));
const review = reactive({ notes: "" });
const sanctioned = reactive({});
const decisionReason = ref("");
const classificationRows = ref([]);
const classificationNote = ref("");
const payment = reactive({
	paid_from: "",
	mode_of_payment: "",
	posting_date: "",
	reference_no: "",
	reference_date: "",
});

const allTabs = [
	{ key: "receipt_review", label: "Receipt review" },
	{ key: "approval", label: "Manager approval" },
	{ key: "classification", label: "Accounts classification" },
	{ key: "reimbursement", label: "Accounts reimbursement" },
];
const counts = computed(() => queuePayload.value.counts || {});
const visibleTabs = computed(() =>
	allTabs.filter(
		(option) =>
			(option.key === "receipt_review" && queuePayload.value.can_review_receipts) ||
			(option.key === "reimbursement" && queuePayload.value.can_reimburse) ||
			(option.key === "classification" && queuePayload.value.can_classify) ||
			option.key === "approval",
	),
);
const currentQueue = computed(() => queuePayload.value.queues?.[tab.value] || []);
// The open claim may sit in a different queue from the last tab chosen; show
// the queue that actually contains it beside the detail.
const railKey = computed(() => {
	const queues = queuePayload.value.queues || {};
	const name = selected.value?.name;
	if ((queues[tab.value] || []).some((row) => row.name === name)) return tab.value;
	return Object.keys(queues).find((key) => (queues[key] || []).some((row) => row.name === name)) || tab.value;
});
const railLabel = computed(() => visibleTabs.value.find((item) => item.key === railKey.value)?.label || "Queue");
const railItems = computed(() =>
	(queuePayload.value.queues?.[railKey.value] || []).map((claim) => ({
		key: claim.name,
		person: claim.employee_name,
		subtitle: `${claim.name} · ${date(claim.posting_date)}`,
		amount: money(claim.amount, claim.currency),
		href: `/volunteering/expense-claim-workflow?claim=${encodeURIComponent(claim.name)}`,
	})),
);
const sanctionedTotal = computed(() =>
	Object.values(sanctioned).reduce((sum, amount) => sum + Number(amount || 0), 0),
);
const selectedPaymentAccount = computed(() =>
	selected.value?.payment?.accounts?.find((account) => account.value === payment.paid_from),
);
const classificationValid = computed(
	() =>
		classificationRows.value.length > 0 &&
		classificationRows.value.every(
			(item) =>
				allocationMatches(item) &&
				item.allocations.length > 0 &&
				item.allocations.every((row) => row.expense_account && Number(row.amount) > 0),
		),
);
const approvalMessage = computed(
	() =>
		selected.value?.approval_flags?.manager_float_message ||
		(selected.value?.approval_flags?.approval_conflict ? "Escalate this claim to another reviewer. Your grade’s settings do not allow you to approve it." : "") ||
		(selected.value?.approval_flags?.strict_budget_messages || []).join(" "),
);

const Summary = defineComponent({
	props: { label: String, value: [String, Number] },
	setup(props) {
		return () =>
			h("div", { class: "rounded-xl bg-soft p-3" }, [
				h("p", { class: "text-xs text-muted" }, props.label),
				h("p", { class: "text-sm font-medium mt-1" }, String(props.value || "—")),
			]);
	},
});
const Amount = Summary;

async function load() {
	loading.value = true;
	error.value = "";
	try {
		if (!readOnly.value) {
			queuePayload.value = await call(`${API}get_expense_claim_work_queue`);
			if (!visibleTabs.value.some((item) => item.key === tab.value)) {
				tab.value = visibleTabs.value[0]?.key || "approval";
			}
		}
		if (route.query.claim) await loadDetail(String(route.query.claim));
		else selected.value = null;
	} catch (e) {
		error.value = e.message || String(e);
		selected.value = null;
	} finally {
		loading.value = false;
	}
}

async function loadDetail(name) {
	selected.value = await call(`${API}get_expense_claim_work_item`, {
		name, review_project: reviewProject.value || undefined, approval_history: approvalHistory.value ? 1 : undefined,
	});
	review.notes = "";
	Object.keys(sanctioned).forEach((key) => delete sanctioned[key]);
	selected.value.expenses.forEach((item) => (sanctioned[item.name] = Number(item.amount || 0)));
	decisionReason.value = "";
	classificationNote.value = selected.value.classification?.note || "";
	classificationRows.value = (selected.value.classification?.items || []).map((item) => {
		let allocations = (item.allocations || []).map((row) => ({ ...row }));
		if (!allocations.length && Number(item.required_amount) > 0) {
			allocations = [
				{
					expense_account: item.suggested_accounts?.[0] || "",
					amount: Number(item.required_amount || 0),
				},
			];
		}
		return { ...item, allocations };
	});
	payment.paid_from =
		selected.value.payment?.accounts?.find((account) => account.type === "Cash")?.value || "";
	payment.mode_of_payment = "";
	payment.posting_date = selected.value.payment?.posting_date || "";
	payment.reference_no = "";
	payment.reference_date = selected.value.payment?.posting_date || "";
}

async function openDetail(name) {
	await router.push({ path: "/expense-claim-workflow", query: { claim: name } });
}
async function closeDetail() {
	await router.push({ path: "/expense-claim-workflow", query: { view: tab.value } });
}

async function runAction(task, message) {
	busy.value = true;
	error.value = "";
	success.value = "";
	try {
		const result = await task();
		success.value = typeof message === "function" ? message(result) : message;
		await router.push({ path: "/expense-claim-workflow", query: { view: tab.value } });
		await load();
	} catch (e) {
		error.value = e.message || String(e);
		window.scrollTo({ top: 0, behavior: "smooth" });
	} finally {
		busy.value = false;
	}
}

function verifyReceipts() {
	return runAction(
		() =>
			call(`${API}review_expense_claim_receipts`, {
				name: selected.value.name,
				decision: "verify",
				notes: review.notes,
			}),
		(result) => result.workflow_state === "Pending Accounts Classification"
			? "Receipts verified. The claim is now with Accounts for classification."
			: "Receipts verified; the claim is now with its manager.",
	);
}
function requestCorrection() {
	if (!review.notes) {
		error.value = "Explain what the employee must correct.";
		return;
	}
	return runAction(
		() =>
			call(`${API}review_expense_claim_receipts`, {
				name: selected.value.name,
				decision: "request_correction",
				notes: review.notes,
			}),
		"The claim was returned to the employee for correction.",
	);
}
function decide(action) {
	if (["reject", "escalate"].includes(action) && !decisionReason.value) {
		error.value = `Give a reason before you ${action} this claim.`;
		return;
	}
	return runAction(
		() =>
			call(`${API}decide_expense_claim`, {
				name: selected.value.name,
				action,
				sanctioned_amounts: sanctioned,
				reason: decisionReason.value,
			}),
		action === "approve"
			? "Claim approved by the manager and sent to Accounts for classification."
			: action === "reject"
				? "Claim rejected."
				: "Claim escalated.",
	);
}
function classificationAccountOptions(item, currentIndex) {
	const current = item.allocations[currentIndex]?.expense_account;
	return (selected.value.classification?.accounts || []).filter(
		(option) =>
			option.value === current ||
			!item.allocations.some(
				(row, index) => index !== currentIndex && row.expense_account === option.value,
			),
	);
}
function suggestedLabels(item) {
	const lookup = new Map(
		(selected.value.classification?.accounts || []).map((account) => [account.value, account.label]),
	);
	return item.suggested_accounts.map((account) => lookup.get(account) || account).join(", ");
}
function allocationTotal(item) {
	return item.allocations.reduce((sum, row) => sum + Number(row.amount || 0), 0);
}
function allocationMatches(item) {
	return Math.abs(allocationTotal(item) - Number(item.required_amount || 0)) < 0.005;
}
function addAllocation(item) {
	item.allocations.push({ expense_account: "", amount: 0 });
}
function removeAllocation(item, index) {
	item.allocations.splice(index, 1);
}
function finaliseClassification() {
	if (!classificationValid.value) {
		error.value = "Allocate every sanctioned amount exactly before finalising accounts.";
		return;
	}
	if (!window.confirm("Submit this approved claim and post its expense liability now? Payment will remain outstanding.")) return;
	return runAction(
		() =>
			call(`${API}classify_expense_claim_accounts`, {
				name: selected.value.name,
				note: classificationNote.value,
				allocations: classificationRows.value.map((item) => ({
					expense_detail: item.expense_detail,
					allocations: item.allocations.map((row) => ({
						expense_account: row.expense_account,
						amount: Number(row.amount),
					})),
				})),
			}),
		"Accounts classified and claim submitted. It is now ready for reimbursement.",
	);
}
function reimburse() {
	if (
		!window.confirm(
			"Create and submit the Payment Entry now? This posts the reimbursement to the ledgers.",
		)
	)
		return;
	return runAction(async () => {
		const result = await call(`${API}reimburse_expense_claim`, {
			name: selected.value.name,
			payment,
		});
		success.value = `Payment Entry ${result.payment_entry} submitted.`;
	}, "Payment Entry submitted and the claim settled.");
}

function money(value, currency = "INR") {
	return new Intl.NumberFormat("en-IN", {
		style: "currency",
		currency,
		maximumFractionDigits: 2,
	}).format(Number(value || 0));
}
function date(value) {
	return value
		? new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(value))
		: "—";
}

watch(() => route.fullPath, load);
watch(tab, (value) => {
	if (!readOnly.value && !selected.value && !route.query.claim && route.query.view !== value)
		router.replace({ path: "/expense-claim-workflow", query: { view: value } });
});
onMounted(load);
</script>

<style scoped>
.triage { display: block; }
@media (min-width: 1280px) {
	.triage { display: grid; grid-template-columns: 18rem minmax(0, 1fr); gap: 1.5rem; align-items: start; }
	.triage__rail { position: sticky; top: 5.5rem; }
}
.queue-row { display: flex; width: 100%; align-items: center; gap: 0.875rem; padding: 0.875rem 1rem; text-align: left; transition: background-color var(--dur-fast) ease; }
@media (min-width: 640px) { .queue-row { padding: 0.875rem 1.25rem; } }
.queue-row + .queue-row { border-top: 1px solid var(--line); }
.queue-row:hover { background: color-mix(in srgb, var(--navy-50) 70%, transparent); }

.queue-tab {
	@apply rounded-full border border-line bg-surface px-3 py-2 text-sm font-medium text-muted;
}
.queue-tab-active {
	@apply border-accent bg-accent text-on-accent;
}
.claim-card {
	@apply rounded-2xl border border-line bg-surface p-4 shadow-soft hover:shadow-lift;
}
.expense-row {
	@apply border-t border-line py-4 first:border-t-0 first:pt-0 last:pb-0;
}
.sanction-row {
	@apply grid gap-3 rounded-xl border border-line bg-bg p-3 sm:grid-cols-[minmax(0,1fr)_10rem] sm:items-center;
}
.sanction-row small {
	@apply block text-xs text-muted mt-1;
}
.btn-danger {
	@apply rounded-xl bg-bad px-4 py-2 text-sm font-semibold text-white disabled:opacity-50;
}
</style>
