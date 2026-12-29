<template>
	<div v-if="error || data?.payable_days || data?.payouts.length" class="space-y-3 border-t border-line pt-3">
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<template v-if="data">
			<ul v-if="data.payouts.length" class="space-y-2 text-sm" aria-label="Leave payouts">
				<li v-for="row in data.payouts" :key="row.name" class="flex flex-wrap items-baseline justify-between gap-x-3">
					<span class="text-ink">Payout of {{ payoutDays(row.days) }}<span v-if="row.amount" class="tabular-nums"> · {{ money(row.amount) }}</span></span>
					<span class="text-xs" :class="payoutTone(row)">{{ payoutState(row) }}</span>
					<span v-if="row.status === 'Declined' && row.payment_note" class="w-full break-words text-xs text-muted">{{ row.payment_note }}</span>
					<button v-if="row.status === 'Requested'" type="button" class="text-xs font-medium text-accent hover:underline" :disabled="busy" @click="run('withdraw_leave_payout', { name: row.name })">Withdraw</button>
				</li>
			</ul>
			<template v-if="data.payable_days && !waiting">
				<button v-if="!asking" type="button" class="btn-secondary w-full" @click="asking = true">Ask for leave payout</button>
				<form v-else class="space-y-3" @submit.prevent="run('ask_leave_payout', { days, reason: note })">
					<p class="text-sm text-muted">You can be paid for earned leave above {{ data.keep_days }} days. Up to {{ payoutDays(data.payable_days) }} now.</p>
					<label class="field-label">Days to be paid for<input v-model.number="days" class="field-input" type="number" min="0.25" :max="data.payable_days" step="0.25" required :disabled="busy" /></label>
					<label class="field-label">Note <span class="font-normal">(optional)</span><input v-model.trim="note" class="field-input" maxlength="500" :disabled="busy" /></label>
					<div class="flex flex-wrap gap-2"><button class="btn-primary" :disabled="busy">Send to HR</button><button type="button" class="btn-secondary" :disabled="busy" @click="asking = false">Cancel</button></div>
				</form>
			</template>
		</template>
	</div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";
import { call } from "../lib/frappe";
import { payoutDays, payoutState, payoutTone } from "../lib/leavePayouts.js";

const data = ref(null), error = ref(""), busy = ref(false), asking = ref(false), days = ref(""), note = ref("");
const waiting = computed(() => data.value.payouts.some((row) => row.status === "Requested"));
const money = (value) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(value);

async function run(method, args = {}) {
	if (busy.value) return;
	busy.value = true;
	error.value = "";
	try {
		data.value = await call(`volunteering.volunteering.leave_payouts.${method}`, args);
		asking.value = false;
		days.value = note.value = "";
	} catch (e) {
		error.value = e.message;
	} finally {
		busy.value = false;
	}
}
onMounted(() => run("get_my_leave_payouts"));
</script>
