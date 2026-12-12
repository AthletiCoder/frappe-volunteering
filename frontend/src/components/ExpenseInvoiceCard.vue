<template>
	<article :data-invoice-key="invoice.key" :aria-labelledby="headingId" class="invoice-card" :class="{ 'invoice-card--open': open }">
		<h3 :id="headingId" class="min-w-0">
			<button
				type="button" class="invoice-toggle" :aria-label="`Invoice ${number}`" :aria-describedby="summaryId"
				:aria-expanded="open" :aria-controls="panelId" @click="$emit('toggle')"
			>
				<span class="badge" aria-hidden="true">{{ number }}</span>
				<span class="min-w-0 flex-1">
					<span class="block font-semibold text-ink">Invoice {{ number }}</span>
					<span v-if="details" class="block truncate text-xs font-normal text-muted" :title="details">{{ details }}</span>
				</span>
				<span :id="summaryId" class="min-w-0 text-right">
					<span class="block text-sm font-semibold tabular-nums text-ink">{{ money(total) }}</span>
					<span class="block text-xs font-normal" :class="ready ? 'text-ok' : 'text-muted'">{{ ready ? 'Ready' : 'Needs details' }}</span>
				</span>
				<span class="chevron" :class="{ 'rotate-180': open }" aria-hidden="true">⌄</span>
			</button>
		</h3>
		<div v-show="open" :id="panelId" class="border-t border-line bg-surface px-4 pb-4 pt-5 sm:px-5">
			<div class="grid gap-4 sm:grid-cols-2">
				<label class="field-label">Date shown on invoice / bill *<input v-model="invoice.invoice_date" type="date" :max="today" required class="field-input" /></label>
				<label class="field-label">Receipt / invoice number<input v-model.trim="invoice.invoice_number" maxlength="100" class="field-input" /></label>
				<label class="field-label">Supplier / payee<input v-model.trim="invoice.supplier_name" maxlength="160" class="field-input" /></label>
				<label class="field-label">Receipt evidence *<input type="file" accept=".pdf,.png,.jpg,.jpeg" :required="!invoice.receipt_content" class="field-input" :disabled="busy" @change="$emit('receipt', $event)" /></label>
			</div>
			<p v-if="invoice.receipt_filename" class="mt-2 inline-flex max-w-full items-center gap-1.5 text-xs font-medium text-ok">
				<Icon name="check" size="sm" /><span class="break-all">Ready to upload privately: {{ invoice.receipt_filename }}</span>
			</p>
			<div class="mt-5 space-y-3">
				<div class="flex flex-wrap items-center justify-between gap-2">
					<h4 class="text-sm font-semibold text-ink">Items on this invoice</h4>
					<button type="button" class="btn-secondary" :disabled="busy || invoice.items.length >= 10" @click="$emit('add-item')">+ Add expense item</button>
				</div>
				<section v-for="(item, index) in invoice.items" :key="item.key" class="rounded-xl border border-line bg-soft/50 p-3.5 sm:p-4">
					<div class="mb-3 flex items-center justify-between gap-2">
						<h5 class="text-sm font-semibold text-ink">Expense item {{ index + 1 }}</h5>
						<button v-if="invoice.items.length > 1" type="button" class="text-sm font-medium text-bad" :aria-label="`Remove expense item ${index + 1}`" :disabled="busy" @click="$emit('remove-item', index)">Remove</button>
					</div>
					<div class="grid gap-4 sm:grid-cols-2">
						<label class="field-label sm:col-span-2">Item name *<input v-model.trim="item.item_name" maxlength="140" required class="field-input" /></label>
						<SearchSelect v-model="item.account" :options="accounts" :disabled="accountsDisabled" label="Project expense category *" placeholder="Type to find an approved expense category" required />
						<label class="field-label">Amount ({{ currency }}) *<input v-model.number="item.amount" type="number" min="0.01" step="0.01" required class="field-input" /></label>
						<label class="field-label sm:col-span-2">Description and business purpose (optional)<textarea v-model.trim="item.description" maxlength="1000" rows="2" class="field-input" /></label>
					</div>
				</section>
			</div>
			<div v-if="removable" class="mt-4 flex justify-end">
				<button type="button" class="text-sm font-medium text-bad" :disabled="busy" @click="$emit('remove')">Remove invoice</button>
			</div>
		</div>
	</article>
</template>

<script setup>
import { computed, useId } from "vue";
import Icon from "./Icon.vue";
import SearchSelect from "./SearchSelect.vue";

const props = defineProps({
	invoice: { type: Object, required: true },
	number: { type: Number, required: true },
	open: Boolean,
	removable: Boolean,
	busy: Boolean,
	accounts: { type: Array, required: true },
	accountsDisabled: Boolean,
	currency: { type: String, required: true },
	today: { type: String, required: true },
	money: { type: Function, required: true },
	total: { type: Number, required: true },
	ready: Boolean,
});
defineEmits(["toggle", "add-item", "remove-item", "remove", "receipt"]);

const id = useId();
const headingId = `${id}-heading`, summaryId = `${id}-summary`, panelId = `${id}-panel`;
const details = computed(() => {
	const invoice = props.invoice;
	const date = invoice.invoice_date && new Date(`${invoice.invoice_date}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
	return [invoice.supplier_name, invoice.invoice_number, date].filter(Boolean).join(" · ");
});
</script>

<style scoped>
.invoice-card { @apply min-w-0 rounded-xl border border-line bg-surface; }
.invoice-card--open { border-color: color-mix(in srgb, var(--accent) 38%, var(--line)); }
.invoice-toggle { @apply flex min-h-16 w-full items-center gap-2.5 rounded-xl px-3.5 py-3 text-left hover:bg-soft sm:gap-3 sm:px-5; }
.invoice-card--open .invoice-toggle { @apply rounded-b-none bg-accent-soft; }
.badge { @apply inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-accent-soft text-xs font-semibold text-accent; }
.invoice-card--open .badge { @apply bg-surface; }
.chevron { @apply shrink-0 text-lg text-muted transition-transform; }
</style>
