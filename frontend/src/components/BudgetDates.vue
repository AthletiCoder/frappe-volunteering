<template>
	<div class="rounded-xl border border-line bg-bg p-3 space-y-3">
		<div class="flex justify-between gap-3 items-center">
			<strong class="text-sm">Budget dates *</strong>
			<button
				v-if="!disabled"
				type="button"
				class="btn-secondary text-sm"
				:disabled="modelValue.length >= 60"
				@click="add"
			>
				Add period
			</button>
		</div>
		<div
			v-for="(range, index) in modelValue"
			:key="range.id"
			class="grid grid-cols-2 sm:grid-cols-[1fr_1fr_auto] gap-x-2 gap-y-3 sm:gap-3 items-end"
		>
			<label class="field-label"
				>Period {{ index + 1 }} from<input
					type="date"
					class="field-input !px-2 sm:!px-3"
					:value="range.from"
					:disabled="disabled"
					@change="change(range.id, 'from', $event.target.value)"
			/></label>
			<label class="field-label"
				>To<input
					type="date"
					class="field-input !px-2 sm:!px-3"
					:value="range.to"
					:min="range.from"
					:disabled="disabled"
					@change="change(range.id, 'to', $event.target.value)"
			/></label>
			<button
				v-if="!disabled && modelValue.length > 1"
				type="button"
				class="text-xs text-bad text-left sm:pb-3 col-span-2 sm:col-span-1"
				:aria-label="`Remove period ${index + 1}`"
				@click="emit('remove', range.id)"
			>
				Remove
			</button>
		</div>
		<p v-if="problem" class="text-sm text-bad" role="alert">{{ problem }}</p>
	</div>
</template>

<script setup>
import { nextDay, newRange } from "../lib/budgetPeriods";

const props = defineProps({
	modelValue: { type: Array, required: true },
	problem: { type: String, default: "" },
	disabled: Boolean,
});
const emit = defineEmits(["update:modelValue", "remove"]);

function add() {
	const last = props.modelValue
		.map((range) => range.to)
		.filter(Boolean)
		.sort()
		.at(-1);
	emit("update:modelValue", [...props.modelValue, newRange(last ? nextDay(last) : "", "")]);
}
function change(id, field, value) {
	emit(
		"update:modelValue",
		props.modelValue.map((range) => (range.id === id ? { ...range, [field]: value } : range)),
	);
}
</script>
