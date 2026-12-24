<template>
	<form class="space-y-3" @submit.prevent="review">
		<fieldset class="space-y-2" :disabled="busy">
			<legend class="text-sm font-medium text-ink">Pay for this day</legend>
			<div class="flex flex-wrap gap-4 text-sm text-ink">
				<label v-for="option in choices" :key="option.id" class="inline-flex items-center gap-2"><input v-model="choice" type="radio" :name="`pay-${uid}`" :value="option.id" required /> {{ option.label }}</label>
			</div>
		</fieldset>
		<label v-if="choice === 'unpaid'" class="field-label">Unpaid part of the day
			<input v-model.number="portion" class="field-input" type="number" min="0.000001" max="1" step="0.000001" required :disabled="busy" />
			<span class="text-xs text-muted">Enter 1 for the full day or 0.5 for half.</span>
		</label>
		<label class="field-label">Reason for this pay decision<textarea v-model.trim="reason" class="field-input" rows="2" minlength="10" maxlength="2000" required :disabled="busy" /></label>
		<div class="flex flex-wrap gap-2">
			<button class="btn-secondary" :disabled="busy">Save pay for this day</button>
			<button type="button" class="btn-secondary" :disabled="busy" @click="emit('cancel')">Cancel</button>
		</div>
		<dialog ref="dialog" role="alertdialog" :aria-labelledby="`pay-title-${uid}`" :aria-describedby="`pay-text-${uid}`" class="form-card m-auto w-11/12 max-w-md space-y-4 text-ink backdrop:bg-black/50">
			<h2 :id="`pay-title-${uid}`" class="form-title">Pay this day differently from its attendance?</h2>
			<p :id="`pay-text-${uid}`" class="text-sm text-muted">{{ warning }}</p>
			<div class="flex flex-wrap justify-end gap-2">
				<button type="button" class="btn-secondary" autofocus @click="dialog.close()">Go back</button>
				<button type="button" class="btn-primary" @click="save">{{ unpaid === 1 ? "Mark as unpaid" : unpaid ? "Change the pay" : "Mark as paid" }}</button>
			</div>
		</dialog>
	</form>
</template>

<script setup>
import { computed, ref, useId } from "vue";
import { payChoices, payWarning } from "../lib/dayPay.js";

const props = defineProps({ row: { type: Object, required: true }, busy: Boolean });
const emit = defineEmits(["save", "cancel"]);
const uid = useId(), dialog = ref(null);
const choices = computed(() => payChoices(props.row));
const same = (a, b) => Math.abs(a - b) < 1e-6;
const choice = ref(props.row.decided ? choices.value.find((option) => same(option.unpaid, props.row.day_unpaid))?.id || "unpaid" : "");
const portion = ref(props.row.decided && choice.value === "unpaid" ? props.row.day_unpaid : 1), reason = ref("");
const unpaid = computed(() => (choice.value === "unpaid" ? Number(portion.value) : choices.value.find((option) => option.id === choice.value)?.unpaid || 0));
const warning = computed(() => payWarning(props.row, unpaid.value));

function review() {
	if (warning.value) dialog.value.showModal();
	else save();
}
function save() {
	dialog.value.close();
	emit("save", { decision: unpaid.value ? "Unpaid" : "Exempt", unpaid_days: unpaid.value, reason: reason.value });
}
</script>
