<template>
	<div class="space-y-4">
		<div class="person-grid">
			<span v-for="name in ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']" :key="name" class="text-center text-xs font-semibold text-muted">{{ name }}</span>
			<template v-for="(entry, index) in cells" :key="entry?.date || index">
				<button v-if="entry" type="button" class="person-day" :class="['kind-' + entry.kind, { 'day-open': entry.date === openDate, 'day-today': entry.date === today }]" :data-date="entry.date"
					:aria-label="entry.label" :aria-pressed="entry.date === openDate" :disabled="disabled || entry.kind === 'none'" @click="emit('choose', entry.date)">
					<span class="font-semibold tabular-nums text-ink">{{ Number(entry.date.slice(8)) }}</span>
					<span class="hidden w-full truncate text-xs sm:block">{{ ["none", "coming"].includes(entry.kind) ? "" : kinds[entry.kind].label }}</span>
					<span class="text-xs font-semibold sm:hidden">{{ kinds[entry.kind].mark }}</span>
					<span v-if="entry.hours != null" class="text-[11px] text-muted">{{ hoursLabel(entry.hours) }} h</span>
					<span v-if="entry.requested" class="day-requested" aria-hidden="true"></span>
				</button>
				<span v-else aria-hidden="true"></span>
			</template>
		</div>
		<ul class="flex flex-wrap gap-x-4 gap-y-2 border-t border-line pt-3 text-xs text-muted" aria-label="Key">
			<li v-for="kind in legend" :key="kind" class="inline-flex items-center gap-1.5"><span class="day-key" :class="'kind-' + kind" aria-hidden="true">{{ kinds[kind].mark }}</span>{{ kinds[kind].label }}</li>
			<li v-if="entries.some((entry) => entry.requested)" class="inline-flex items-center gap-1.5"><span class="day-requested day-requested--key" aria-hidden="true"></span>Request waiting</li>
		</ul>
	</div>
</template>

<script setup>
import { computed } from "vue";
import "../dayKinds.css";
import { hoursLabel, monthDates } from "../lib/workLogCalendar";

// One person's month. Each entry is { date, kind, label, hours, requested }.
const props = defineProps({
	month: { type: String, required: true }, entries: { type: Array, required: true }, kinds: { type: Object, required: true },
	openDate: { type: String, default: "" }, today: { type: String, default: "" }, disabled: Boolean,
});
const emit = defineEmits(["choose"]);
const cells = computed(() => {
	const days = new Map(props.entries.map((entry) => [entry.date, entry]));
	return monthDates(props.month).map((date) => days.get(date));
});
const legend = computed(() => {
	const used = new Set(props.entries.map((entry) => entry.kind));
	return Object.keys(props.kinds).filter((kind) => !["none", "coming"].includes(kind) && used.has(kind));
});
</script>

<style scoped>
.person-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: clamp(3px, 0.75vw, 8px); }
.person-day { position: relative; display: flex; min-width: 0; min-height: 4.25rem; flex-direction: column; align-items: flex-start; gap: 0.125rem; border-radius: 0.5rem; padding: 0.375rem 0.5rem; text-align: left; }
.person-day:disabled { opacity: 0.5; }
.person-day.kind-off, .person-day.kind-open, .person-day.kind-none { background: var(--soft); }
.person-day.kind-coming { box-shadow: inset 0 0 0 1px var(--line); }
.person-day:hover:not(:disabled) { box-shadow: inset 0 0 0 1.5px var(--navy-200); }
.person-day.day-today > span:first-child { text-decoration: underline; text-decoration-thickness: 2px; text-underline-offset: 3px; }
.person-day.day-open, .person-day.day-open:hover { box-shadow: inset 0 0 0 2px var(--navy-900); }
.day-requested { position: absolute; top: 0.5rem; right: 0.5rem; width: 0.5rem; height: 0.5rem; border-radius: 999px; background: var(--marigold); }
.day-requested--key { position: static; }
</style>
