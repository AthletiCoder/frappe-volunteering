<template>
	<div>
		<div v-if="person.current" class="mt-2 grid gap-x-4 gap-y-1 sm:grid-cols-2 lg:grid-cols-4">
			<div><span class="field-caption">Account number</span><strong class="break-all font-mono">{{ person.current.account_number }}</strong></div>
			<div><span class="field-caption">IFSC · type</span><strong>{{ person.current.ifsc }} · {{ person.current.account_type }}</strong></div>
			<div class="min-w-0"><span class="field-caption">Bank and holder</span><strong class="break-words">{{ person.current.bank_name }}<template v-if="person.current.branch"> · {{ person.current.branch }}</template></strong><span class="block break-words text-xs text-muted">{{ person.current.account_holder_name }}</span></div>
			<div><span class="field-caption">{{ person.current.entered_by_hr ? "Entered by HR" : "Approved" }}</span><strong>{{ formatDate(person.current.reviewed_on) }}</strong><span class="block text-xs text-muted break-all">{{ person.current.reviewed_by }}</span></div>
		</div>
		<p v-else class="mt-1 text-muted">No bank details.</p>
		<p v-if="person.current && !person.current.in_use" class="mt-1 text-xs font-semibold text-bad">The linked ERPNext bank account no longer matches. Bank payments to this employee are blocked.</p>
		<p v-if="person.current?.entry_reason" class="mt-1 text-xs text-ink-2">HR reason: {{ person.current.entry_reason }}</p>
		<div class="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-xs">
			<a v-if="person.current?.proof_url" :href="person.current.proof_url" target="_blank" rel="noopener" class="font-semibold text-navy-600 hover:text-navy-900">View bank proof</a>
			<details v-if="person.history.length" class="w-full">
				<summary class="cursor-pointer font-semibold text-navy-600 hover:text-navy-900">Earlier and other requests ({{ person.history.length }})</summary>
				<ul class="mt-2 space-y-1.5">
					<li v-for="row in person.history" :key="row.name" class="flex flex-wrap gap-x-3 gap-y-0.5">
						<span class="status-pill" :class="statusTone(row.request_status)">{{ row.request_status }}</span>
						<span class="font-mono break-all">{{ row.account_number }}</span>
						<span>{{ row.bank_name }} · {{ row.ifsc }}</span>
						<span class="text-muted">{{ row.entered_by_hr ? "entered by HR" : "submitted" }} {{ formatDate(row.creation) }}</span>
						<a v-if="row.proof_url" :href="row.proof_url" target="_blank" rel="noopener" class="font-semibold text-navy-600 hover:text-navy-900">Proof</a>
					</li>
				</ul>
			</details>
		</div>
	</div>
</template>

<script setup>
import { bankDate as formatDate, bankTone as statusTone } from "../../lib/bankProof.js";

// Accounts Managers only: the current account in full, and every other request.
defineProps({ person: { type: Object, required: true } });
</script>

<style scoped>
.text-ink-2 { color: var(--ink-2); }
.field-caption { @apply block text-xs text-muted mb-0.5; }
.status-pill { @apply self-start rounded-full bg-soft px-2.5 py-1 text-xs font-semibold text-ink; }
</style>
