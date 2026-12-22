<template>
	<div class="mx-auto max-w-4xl space-y-5 pb-10">
		<PageHeader title="Historical transactions" eyebrow="Accounts"
			subtitle="Record past expenditures and keep their bills together.">
			<template #actions><RouterLink to="/home" class="btn-back">Back to Home</RouterLink></template>
		</PageHeader>
		<p v-if="loading" role="status" class="text-sm text-muted">Loading transactions…</p>
		<div v-if="error || message" ref="notices" class="scroll-mt-4">
			<p v-if="error" role="alert" class="message-error">{{ error }}</p>
			<p v-else role="status" class="message-success">{{ message }}</p>
		</div>
		<template v-if="workspace">
			<form ref="formPanel" class="kit-panel scroll-mt-4 overflow-hidden" @submit.prevent="save(false)">
				<div class="border-b border-line px-5 py-4 sm:px-6">
					<h2 class="font-display text-lg font-semibold text-ink">{{ editing ? 'Edit expenditure' : 'Record an expenditure' }}</h2>
					<p v-if="editing" class="mt-1 break-words text-sm text-muted">Editing {{ editing.transaction_reference }}. Previous values stay in its history.</p>
				</div>
				<fieldset :disabled="saving" class="space-y-5 p-5 sm:p-6">
					<label class="field-label">Transaction reference <span class="required">*</span>
						<input v-model.trim="form.transaction_reference" class="field-input" required maxlength="140"
							placeholder="Enter bank, UPI or voucher reference" />
					</label>
					<div class="grid gap-4 sm:grid-cols-2">
						<label class="field-label">Transaction date <span class="required">*</span>
							<input v-model="form.transaction_date" type="date" :max="workspace.today" class="field-input" required />
						</label>
						<label class="field-label">Amount spent ({{ workspace.currency }}) <span class="required">*</span>
							<input v-model="form.amount" class="field-input tabular-nums" type="number" inputmode="decimal"
								placeholder="0.00" min="0.01" max="999999999999.99" step="0.01" required />
						</label>
					</div>
					<div class="space-y-3 border-t border-line pt-5">
						<div class="flex flex-wrap items-baseline justify-between gap-2">
							<h3 class="font-display text-base font-semibold text-ink">Bills and receipts <span class="text-sm font-normal text-muted">(optional)</span></h3>
							<span v-if="files.length" class="text-xs font-medium text-muted">{{ files.length }} {{ files.length === 1 ? 'file' : 'files' }} selected</span>
						</div>
						<button type="button" class="upload-zone" :class="{ 'upload-zone--active': dragging }"
							@click="fileInput.click()" @dragover.prevent="dragging = true" @dragleave.prevent="dragging = false" @drop.prevent="dropFiles">
							<span class="upload-icon"><Icon name="document-plus" size="lg" /></span>
							<span class="min-w-0 flex-1 text-left">
								<strong class="block text-sm text-ink">{{ files.length ? 'Add more bills' : 'Choose bills or drag them here' }}</strong>
								<span class="mt-1 block text-xs text-muted">PDF, PNG, JPEG, DOCX, XLSX or CSV · 5 MB per file</span>
							</span>
							<Icon name="plus" />
						</button>
						<input ref="fileInput" type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.docx,.xlsx,.csv" class="sr-only"
							aria-label="Choose bills" tabindex="-1" @change="selectFiles" />
						<ul v-if="editing?.bills.length" class="divide-y divide-line rounded-xl border border-line" aria-label="Saved bills">
							<li v-for="bill in editing.bills" :key="bill.name" class="flex items-center gap-3 px-3 py-2.5">
								<Icon name="invoice" class="text-muted" />
								<div class="min-w-0 flex-1">
									<a :href="bill.file_url" target="_blank" rel="noopener noreferrer" class="break-all text-sm font-medium text-ink hover:underline" :class="{ 'line-through': removedBills.includes(bill.name) }">{{ bill.file_name }}</a>
									<p class="text-xs text-muted">{{ removedBills.includes(bill.name) ? 'Will be deleted when you save' : 'Saved' }}</p>
								</div>
								<button type="button" class="btn-secondary shrink-0 !px-3 !py-1.5 text-xs" :aria-label="`${removedBills.includes(bill.name) ? 'Keep' : 'Remove'} ${bill.file_name}`" @click="toggleBill(bill.name)">{{ removedBills.includes(bill.name) ? 'Keep' : 'Remove' }}</button>
							</li>
						</ul>
						<ul v-if="files.length" class="divide-y divide-line rounded-xl border border-line">
							<li v-for="(file, index) in files" :key="index" class="flex items-center gap-3 px-3 py-2.5">
								<Icon name="invoice" class="text-muted" />
								<div class="min-w-0 flex-1"><p class="break-all text-sm font-medium text-ink">{{ file.name }}</p><p class="text-xs text-muted">{{ fileSize(file.size) }}</p></div>
								<button type="button" class="btn-secondary shrink-0 !px-3 !py-1.5 text-xs" :aria-label="`Remove ${file.name}`" @click="files.splice(index, 1)">Remove</button>
							</li>
						</ul>
						<p class="text-xs text-muted">You can save a transaction without bills. Attachments are stored privately. Up to 15 MB of new files per save.</p>
					</div>
				</fieldset>
				<div v-if="duplicates.length" ref="duplicatePanel" role="alert" class="space-y-3 border-t border-line bg-warn-soft px-5 py-4 text-sm sm:px-6">
					<p class="font-semibold text-ink">{{ duplicates.length === 1 ? 'This transaction is already saved' : `This transaction is already saved ${duplicates.length} times` }}</p>
					<ul class="space-y-1 text-ink">
						<li v-for="match in duplicates" :key="match.name" class="break-words">{{ match.transaction_reference }} · {{ dateLabel(match.transaction_date) }} · {{ money(match.amount, match.currency) }} · {{ billCount(match) }} · recorded {{ dateLabel(match.creation.slice(0, 10)) }}</li>
					</ul>
					<p class="text-muted">The reference, date and amount all match. Nothing has been saved. Save it only if it really is a separate transaction.</p>
					<button type="button" class="btn-secondary" :disabled="saving" @click="save(true)">{{ editing ? 'Save changes anyway' : 'Save as a separate transaction' }}</button>
				</div>
				<div class="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-soft px-5 py-4 sm:px-6">
					<p class="text-sm text-muted">Saved for later accounting classification.</p>
					<div class="ml-auto flex gap-3">
						<button v-if="editing" type="button" class="btn-secondary" :disabled="saving" @click="stopEditing">Cancel</button>
						<button type="submit" class="btn-primary" :disabled="saving">{{ saving ? 'Saving…' : editing ? 'Save changes' : 'Save transaction' }}</button>
					</div>
				</div>
			</form>
			<section class="kit-panel overflow-hidden" aria-labelledby="saved-transactions">
				<header class="border-b border-line px-5 py-4 sm:px-6">
					<h2 id="saved-transactions" class="font-display text-base font-semibold text-ink">Saved transactions</h2>
				</header>
				<p v-if="!transactions.length" class="px-5 py-8 text-center text-sm text-muted">No transactions recorded yet.</p>
				<div v-for="transaction in transactions" :key="transaction.name" class="border-b border-line px-5 py-4 last:border-0 sm:px-6">
					<div class="flex items-start justify-between gap-4">
						<div class="min-w-0"><p class="break-words font-semibold text-ink">{{ transaction.transaction_reference }}</p><p class="mt-1 text-sm text-muted">{{ dateLabel(transaction.transaction_date) }}</p></div>
						<strong class="shrink-0 text-right tabular-nums text-ink">{{ money(transaction.amount, transaction.currency) }}</strong>
					</div>
					<div v-if="transaction.bills.length" class="mt-3 flex flex-wrap gap-2">
						<a v-for="bill in transaction.bills" :key="bill.name" :href="bill.file_url" target="_blank" rel="noopener noreferrer"
							class="inline-flex min-w-0 items-center gap-1.5 rounded-lg border border-line px-2.5 py-1.5 text-xs font-medium text-navy-900 hover:bg-soft">
							<Icon name="invoice" size="sm" /><span class="break-all">{{ bill.file_name }}</span>
						</a>
					</div>
					<p v-else class="mt-2 text-xs text-muted">No bills attached</p>
					<div v-if="deleting === transaction.name" role="alert" class="mt-3 rounded-xl bg-soft p-4 text-sm">
						<p class="text-ink">Delete {{ transaction.transaction_reference }}{{ transaction.bills.length ? ` and its ${billCount(transaction)}` : '' }}? {{ transaction.bills.length ? 'The bills cannot be recovered.' : '' }}</p>
						<div class="mt-3 flex gap-3">
							<button type="button" class="btn-secondary" :disabled="saving" @click="deleting = ''">Keep it</button>
							<button type="button" class="btn-primary" :disabled="saving" @click="remove(transaction)">{{ saving ? 'Deleting…' : 'Delete transaction' }}</button>
						</div>
					</div>
					<div v-else class="mt-3 flex gap-2">
						<button type="button" class="btn-secondary !px-3 !py-1.5 text-xs" :disabled="saving || editing?.name === transaction.name" :aria-label="`Edit ${transaction.transaction_reference}`" @click="edit(transaction)">{{ editing?.name === transaction.name ? 'Editing' : 'Edit' }}</button>
						<button type="button" class="btn-secondary !px-3 !py-1.5 text-xs" :disabled="saving || editing?.name === transaction.name" :aria-label="`Delete ${transaction.transaction_reference}`" @click="deleting = transaction.name">Delete</button>
					</div>
				</div>
				<div v-if="hasMore" class="border-t border-line p-3 text-center"><button class="btn-secondary" type="button" :disabled="loadingMore" @click="loadMore">{{ loadingMore ? 'Loading…' : 'Load more transactions' }}</button></div>
			</section>
		</template>
	</div>
</template>

<script setup>
import { nextTick, onMounted, reactive, ref, watch } from "vue";
import PageHeader from "../components/PageHeader.vue";
import Icon from "../components/Icon.vue";
import { call } from "../lib/frappe.js";
import { uid } from "../lib/uid.js";

const api = "volunteering.volunteering.legacy_transactions.";
const workspace = ref(null);
const loading = ref(true), saving = ref(false), loadingMore = ref(false), dragging = ref(false);
const error = ref(""), message = ref("");
const form = reactive({ transaction_reference: "", transaction_date: "", amount: "" });
const files = ref([]), fileInput = ref(null), transactions = ref([]), hasMore = ref(false);
const editing = ref(null), removedBills = ref([]), duplicates = ref([]), deleting = ref("");
const formPanel = ref(null), duplicatePanel = ref(null), notices = ref(null);
let requestId = uid();
// The new entry being typed is kept while a saved one is edited.
let draft = null;

// A warning only applies to the details it was given for.
watch(form, () => { duplicates.value = []; });
// Edits and deletions start further down the page than the notices.
watch([error, message], () => nextTick(() => notices.value?.scrollIntoView({ behavior: "smooth", block: "nearest" })));

function billCount(transaction) {
	const count = transaction.bills.length;
	return count ? `${count} ${count === 1 ? "bill" : "bills"}` : "no bills";
}
function clearNotices() {
	error.value = "";
	message.value = "";
	duplicates.value = [];
}
function fill(values, selected = []) {
	Object.assign(form, { transaction_reference: values.transaction_reference, transaction_date: values.transaction_date, amount: values.amount });
	files.value = selected;
	removedBills.value = [];
}
function edit(transaction) {
	if (!editing.value) draft = { values: { ...form }, files: files.value };
	clearNotices();
	deleting.value = "";
	editing.value = transaction;
	fill(transaction);
	nextTick(() => formPanel.value?.scrollIntoView({ behavior: "smooth", block: "start" }));
}
function stopEditing() {
	clearNotices();
	editing.value = null;
	fill(draft.values, draft.files);
	draft = null;
}
function toggleBill(name) {
	removedBills.value = removedBills.value.includes(name) ? removedBills.value.filter(bill => bill !== name) : [...removedBills.value, name];
}

function dateLabel(value) {
	return new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" }).format(new Date(`${value}T00:00:00`));
}
function money(value, currency) {
	return new Intl.NumberFormat("en-IN", { style: "currency", currency }).format(value);
}
function fileSize(bytes) {
	return bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
function appendFiles(selected) {
	if (saving.value || !selected.length) return;
	const combined = [...files.value, ...selected];
	if (selected.some(file => !/\.(pdf|png|jpe?g|docx|xlsx|csv)$/i.test(file.name) || !file.size || file.size > workspace.value.max_file_bytes)) {
		error.value = "Choose supported documents, each 5 MB or smaller.";
		return;
	}
	if (combined.reduce((size, file) => size + file.size, 0) > workspace.value.max_total_bytes) {
		error.value = "The combined bill attachments must be 15 MB or smaller.";
		return;
	}
	error.value = "";
	files.value = combined;
}
function selectFiles(event) {
	appendFiles([...event.target.files]);
	event.target.value = "";
}
function dropFiles(event) {
	dragging.value = false;
	appendFiles([...event.dataTransfer.files]);
}
function readFile(file) {
	return new Promise((resolve, reject) => {
		const reader = new FileReader();
		reader.onload = () => resolve({ file_name: file.name, content: String(reader.result).split(",")[1] });
		reader.onerror = () => reject(new Error(`Could not read ${file.name}.`));
		reader.readAsDataURL(file);
	});
}
async function save(allowDuplicate) {
	if (saving.value) return;
	saving.value = true;
	clearNotices();
	try {
		const attachments = await Promise.all(files.value.map(readFile));
		const details = { ...form, attachments };
		const result = editing.value
			? await call(api + "update_transaction", { name: editing.value.name, expected_modified: editing.value.modified,
				details: { ...details, removed_bills: removedBills.value }, allow_duplicate: allowDuplicate ? 1 : 0 })
			: await call(api + "save_transaction", { details, request_id: requestId, allow_duplicate: allowDuplicate ? 1 : 0 });
		if (!result.transaction) {
			duplicates.value = result.duplicates;
			nextTick(() => duplicatePanel.value?.scrollIntoView({ behavior: "smooth", block: "nearest" }));
			return;
		}
		const saved = result.transaction;
		if (editing.value) {
			transactions.value = transactions.value.map(row => row.name === saved.name ? saved : row);
			stopEditing();
			message.value = `Changes to ${saved.transaction_reference} saved.`;
		} else {
			transactions.value = [saved, ...transactions.value.filter(row => row.name !== saved.name)];
			fill({ transaction_reference: "", transaction_date: "", amount: "" });
			requestId = uid();
			message.value = `Transaction ${saved.transaction_reference} saved.`;
		}
	} catch (e) {
		error.value = e.message || "Could not save the transaction. Try again.";
	} finally {
		saving.value = false;
	}
}
async function remove(transaction) {
	if (saving.value) return;
	saving.value = true;
	clearNotices();
	try {
		await call(api + "delete_transaction", { name: transaction.name, expected_modified: transaction.modified });
		transactions.value = transactions.value.filter(row => row.name !== transaction.name);
		deleting.value = "";
		message.value = `Transaction ${transaction.transaction_reference} deleted.`;
	} catch (e) {
		error.value = e.message || "Could not delete the transaction. Try again.";
	} finally {
		saving.value = false;
	}
}
async function loadMore() {
	loadingMore.value = true;
	error.value = "";
	try {
		const page = await call(api + "list_transactions", { before: transactions.value.at(-1)?.name });
		transactions.value.push(...page.rows);
		hasMore.value = page.has_more;
	} catch (e) {
		error.value = e.message;
	} finally {
		loadingMore.value = false;
	}
}
onMounted(async () => {
	try {
		workspace.value = await call(api + "get_workspace");
		transactions.value = workspace.value.transactions.rows;
		hasMore.value = workspace.value.transactions.has_more;
	} catch (e) {
		error.value = e.message;
	} finally {
		loading.value = false;
	}
});
</script>

<style scoped>
.upload-zone { @apply flex w-full items-center gap-3 rounded-xl border border-dashed border-line bg-soft p-4 text-navy-900 transition-colors hover:border-navy-900 hover:bg-accent-soft; }
.upload-zone--active { @apply border-navy-900 bg-accent-soft; }
.upload-icon { @apply flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-line bg-white; }
</style>
