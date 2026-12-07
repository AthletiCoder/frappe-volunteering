<template>
	<section v-if="rows.length" class="kit-panel space-y-3 p-4 sm:p-5" aria-labelledby="supplier-queue-title">
		<h2 id="supplier-queue-title" class="text-lg font-semibold">{{ accounts ? 'Approved supplier requests' : 'Supplier requests to review' }}</h2>
		<article v-for="row in rows" :key="row.name" class="rounded-xl border border-line p-4">
			<div class="flex flex-wrap items-start justify-between gap-3">
				<div>
					<h3 class="font-semibold">{{ row.kind }} · {{ money(row) }}</h3>
					<p class="text-sm text-muted">{{ row.supplier_name }} · {{ row.purchase_order }} · {{ row.project }}</p>
				</div>
				<RouterLink v-if="accounts" :to="{ path: '/purchase-accounts', query: { order: row.purchase_order, followup: row.name, project: project || undefined } }" class="btn-secondary">Open supplier request</RouterLink>
			</div>
			<p v-if="row.reason" class="mt-2 whitespace-pre-wrap text-sm">{{ row.reason }}</p>
			<p v-if="row.bill_no || row.bill_date" class="mt-2 text-sm text-muted">{{ [row.bill_no, row.bill_date].filter(Boolean).join(' · ') }}</p>
			<a v-if="row.file" :href="row.file.file_url" target="_blank" rel="noopener" class="mt-2 inline-block break-all text-sm font-medium text-accent underline">{{ row.file.file_name }}</a>
			<details v-if="!accounts" class="mt-3">
				<summary class="cursor-pointer text-sm font-semibold text-accent">Review request</summary>
				<form class="mt-3 space-y-3" @submit.prevent>
					<label class="block text-sm font-medium">Review note<textarea v-model.trim="notes[row.name]" class="mt-1 block w-full rounded-lg border border-line bg-surface p-2" rows="2" maxlength="1000" /></label>
					<div class="flex flex-wrap justify-end gap-2">
						<button type="button" class="btn-secondary" :disabled="saving || !notes[row.name]" @click="decide(row, 'reject')">Reject request</button>
						<button v-if="row.can_approve" type="button" class="btn-primary" :disabled="saving" @click="decide(row, 'approve')">Approve request</button>
						<button v-else type="button" class="btn-primary" :disabled="saving || !notes[row.name]" @click="decide(row, 'escalate')">Escalate request</button>
					</div>
				</form>
			</details>
		</article>
	</section>
</template>

<script setup>
import { reactive } from "vue";
import { RouterLink } from "vue-router";

defineProps({ rows: { type: Array, required: true }, accounts: Boolean, saving: Boolean, project: String });
const emit = defineEmits(["decide"]);
const notes = reactive({});
const money = (row) => new Intl.NumberFormat("en-IN", { style: "currency", currency: row.currency || "INR" }).format(row.amount);
function decide(row, action) {
	emit("decide", { name: row.name, action, modified: row.modified, note: notes[row.name] || "" });
}
</script>
