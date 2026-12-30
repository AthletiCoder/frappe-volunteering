<template>
	<div class="space-y-2">
		<p v-if="period === 'Yearly'" class="text-sm font-semibold">Budget for each year</p>
		<div v-if="period === CUSTOM" class="grid sm:grid-cols-2 gap-3">
			<label v-for="(range, index) in ranges" :key="range.id" class="field-label"
				>{{ range.from && range.to ? rangeLabel(range.from, range.to) : `Period ${index + 1}`
				}}<input
					type="number"
					min="0"
					step="0.01"
					class="field-input"
					:value="modelValue[range.id] || ''"
					placeholder="0"
					@input="setPeriod(range.id, $event.target.value)"
			/></label>
		</div>
		<div v-else-if="period === 'Yearly'" class="grid grid-cols-2 sm:grid-cols-3 gap-3">
			<label v-for="year in years" :key="year" class="field-label"
				>{{ yearLabel(year) }}<input
					type="number"
					min="0"
					step="0.01"
					class="field-input"
					:value="modelValue[year] ?? ''"
					placeholder="0"
					@input="setPeriod(year, $event.target.value)"
			/></label>
		</div>
		<template v-else>
			<details
				v-for="year in years"
				:key="year"
				class="rounded-xl border border-line bg-surface"
				:open="years.length === 1 || year === openYear"
			>
				<summary class="cursor-pointer px-3 py-3 text-sm flex justify-between gap-3">
					<strong>{{ yearLabel(year) }}</strong>
					<span>{{ currency(yearTotal(year)) }}</span>
				</summary>
				<div class="px-3 pb-3 space-y-3">
					<label v-if="!disabled" class="field-label"
						>Amount for the year<input
							type="number"
							min="0"
							step="0.01"
							class="field-input"
							:value="yearTotal(year) || ''"
							placeholder="0"
							@change="setYear(year, $event.target.value)"
						/><span class="field-help"
							>Splits equally over the {{ period === "Monthly" ? "months" : "quarters" }}.
							You can then change any of them.</span
						></label
					>
					<div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
						<label
							v-for="start in yearPeriods(year, period)"
							:key="start"
							class="field-label"
							>{{ periodLabel(start, period) }}<input
								type="number"
								min="0"
								step="0.01"
								class="field-input"
								:value="modelValue[start] ?? ''"
								placeholder="0"
								@input="setPeriod(start, $event.target.value)"
						/></label>
					</div>
				</div>
			</details>
		</template>
	</div>
</template>

<script setup>
import {
	activePeriods,
	CUSTOM,
	periodLabel,
	periodsTotal,
	rangeLabel,
	splitEqually,
	yearLabel,
	yearPeriods,
	yearStart,
} from "../lib/budgetPeriods";

const props = defineProps({
	modelValue: { type: Object, default: () => ({}) },
	period: { type: String, required: true },
	years: { type: Array, default: () => [] },
	ranges: { type: Array, default: () => [] },
	from: { type: String, default: "" },
	to: { type: String, default: "" },
	openYear: { type: String, default: "" },
	disabled: Boolean,
	currency: { type: Function, required: true },
});
const emit = defineEmits(["update:modelValue"]);

function yearTotal(year) {
	return periodsTotal(
		Object.fromEntries(
			Object.entries(props.modelValue).filter(([start]) => yearStart(start) === year),
		),
	);
}
function setPeriod(start, value) {
	emit("update:modelValue", {
		...props.modelValue,
		[start]: value === "" ? 0 : Number(value),
	});
}
function setYear(year, value) {
	const others = Object.fromEntries(
		Object.entries(props.modelValue).filter(([start]) => yearStart(start) !== year),
	);
	emit("update:modelValue", {
		...others,
		...splitEqually(Number(value || 0), activePeriods(year, props.period, props.from, props.to)),
	});
}
</script>
