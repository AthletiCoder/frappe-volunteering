<template>
	<div class="mb-5 rounded-xl border border-line bg-bg p-3.5 sm:p-4">
		<p class="text-sm font-semibold text-ink">Who paid for this expense?</p>
		<div class="mt-2 grid grid-cols-2 gap-2" role="group" aria-label="Who paid for this expense?">
			<button type="button" class="btn-secondary" :class="{ 'bg-accent-soft ring-1 ring-accent': !choosingOther }"
				:aria-pressed="!choosingOther" :disabled="disabled" @click="chooseSelf">I paid</button>
			<button type="button" class="btn-secondary" :class="{ 'bg-accent-soft ring-1 ring-accent': choosingOther }"
				:aria-pressed="choosingOther" :disabled="disabled" @click="chooseOther">Another employee</button>
		</div>
		<div v-if="choosingOther" class="mt-4 space-y-2">
			<p v-if="loading" role="status" class="text-sm text-muted">Finding eligible employees…</p>
			<SearchSelect v-else-if="options.length"
				ref="selector" v-model="picked" label="Employee to reimburse *" :options="options"
				:disabled="disabled" :select-exact-on-type="false" required placeholder="Search by name or employee ID"
				empty-text="No matching employees with an eligible project."
				selection-error="Choose an employee from the suggestions." @change="$emit('change', $event.value)" />
			<p v-if="error" role="alert" class="text-sm text-bad">{{ error }}</p>
			<p v-else-if="loaded && !options.length" class="text-sm text-muted">
				{{ requiresSharedProject
					? 'You don’t share an eligible project with any other employee.'
					: 'No employees have a project eligible for expense claims.' }}
			</p>
			<template v-if="options.length">
				<p v-if="requiresSharedProject" class="text-sm text-muted">You can file for colleagues on a project you both belong to.</p>
				<p class="text-sm text-muted">Attach the employee’s invoice. They’ll see the claim in their records and receive any reimbursement.</p>
			</template>
		</div>
	</div>
</template>

<script setup>
import { nextTick, onMounted, ref, watch } from "vue";
import SearchSelect from "./SearchSelect.vue";
import { call } from "../lib/frappe";

const props = defineProps({
	modelValue: { type: String, default: "" },
	disabled: Boolean,
	startForOther: Boolean,
	requiresSharedProject: Boolean,
});
const emit = defineEmits(["change", "choosing"]);
const choosingOther = ref(Boolean(props.modelValue || props.startForOther));
const picked = ref(props.modelValue);
const options = ref([]);
const loaded = ref(false);
const loading = ref(false);
const error = ref("");
const selector = ref(null);

watch(() => props.modelValue, value => {
	picked.value = value;
	if (value) choosingOther.value = true;
});
onMounted(() => { if (choosingOther.value) chooseOther(false); });

function chooseSelf() {
	choosingOther.value = false;
	emit("choosing", false);
	picked.value = "";
	if (props.modelValue) emit("change", "");
}

async function chooseOther(focus = true) {
	choosingOther.value = true;
	emit("choosing", true);
	if (!loaded.value && !loading.value) {
		loading.value = true;
		error.value = "";
		try {
			options.value = await call("volunteering.volunteering.expense_claim_portal.get_expense_claimants");
			loaded.value = true;
		} catch (err) {
			error.value = err.message || String(err);
		} finally {
			loading.value = false;
		}
	}
	if (focus && choosingOther.value) {
		await nextTick();
		selector.value?.$el.querySelector("input")?.focus();
	}
}
</script>
