<template>
	<div class="space-y-5">
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="notice" class="message-success" role="status">{{ notice }}</p>
		<p v-if="!data && !error" class="text-sm text-muted" role="status">Loading holidays…</p>
		<form v-if="data" class="form-card space-y-5" @submit.prevent="save">
			<div class="flex flex-wrap items-start justify-between gap-3">
				<div>
					<h2 class="form-title">Holidays in {{ data.year }}</h2>
					<p class="mt-1 text-sm text-muted">Paid holidays for everyone. {{ countText }}</p>
				</div>
				<div class="flex items-center gap-2">
					<button type="button" class="btn-secondary !px-3" aria-label="Previous year" :disabled="busy || data.year <= 2024" @click="choose(data.year - 1)">‹</button>
					<strong class="min-w-12 text-center tabular-nums text-ink">{{ data.year }}</strong>
					<button type="button" class="btn-secondary !px-3" aria-label="Next year" :disabled="busy || data.year >= 2100" @click="choose(data.year + 1)">›</button>
				</div>
			</div>

			<div class="flex flex-wrap gap-2">
				<button type="button" class="btn-secondary" :disabled="busy" @click="add([{}])">Add a holiday</button>
				<button v-if="national.length" type="button" class="btn-secondary" :disabled="busy" @click="add(national)">Add national holidays ({{ national.length }})</button>
				<button v-if="festivals.length" type="button" class="btn-secondary" :disabled="busy" @click="add(festivals.map((name) => ({ holiday_name: name })))">Add last year’s festivals ({{ festivals.length }})</button>
			</div>

			<p v-if="!rows.length" class="text-sm text-muted">No holidays have been added for this year yet.</p>
			<ul v-else class="divide-y divide-line border-y border-line">
				<li v-for="row in rows" :key="row.key" class="py-3">
					<div v-if="row.removed || isLocked(row, data.today)" class="flex items-center justify-between gap-3">
						<p class="min-w-0 text-sm" :class="row.removed ? 'text-muted line-through' : 'text-ink'"><strong class="break-words">{{ row.saved_name }}</strong> · {{ dateLabel(row.saved_date) }}<span v-if="row.kind === 'Optional'"> · Optional</span></p>
						<button v-if="row.removed" type="button" class="btn-secondary shrink-0" :aria-label="`Keep ${row.saved_name}`" :disabled="busy" @click="row.removed = false">Keep</button>
						<span v-else class="shrink-0 text-xs text-muted">Past</span>
					</div>
					<div v-else class="grid items-end gap-3 sm:grid-cols-[minmax(0,1fr)_12rem_auto]">
						<label class="field-label">Holiday name<span v-if="row.kind === 'Optional'" class="font-normal text-muted"> (optional holiday)</span><input v-model="row.holiday_name" class="field-input" required maxlength="140" :disabled="busy" /></label>
						<label class="field-label">Date<input v-model="row.holiday_date" class="field-input" type="date" :min="firstDate" :max="`${data.year}-12-31`" required :disabled="busy" /></label>
						<button type="button" class="btn-secondary sm:mb-2.5" :aria-label="`Remove ${row.holiday_name || 'this holiday'}`" :disabled="busy" @click="remove(row)">Remove</button>
					</div>
				</li>
			</ul>

			<label v-if="started && changeCount" class="field-label">Reason for this change<textarea v-model.trim="reason" class="field-input" rows="2" minlength="10" maxlength="2000" required :disabled="busy" /><span class="text-xs font-normal text-muted">{{ data.year }} has started, so changes are recorded with a reason. Past dates cannot change.</span></label>
			<div class="flex flex-wrap items-center justify-end gap-3">
				<span v-if="changeCount" class="text-sm text-muted">{{ changeCount }} unsaved {{ changeCount === 1 ? "change" : "changes" }}</span>
				<button v-if="changeCount" type="button" class="btn-secondary" :disabled="busy" @click="use(data)">Undo changes</button>
				<button class="btn-primary" :disabled="busy || !changeCount">{{ busy ? "Saving…" : `Save ${data.year} holidays` }}</button>
			</div>
		</form>
	</div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";
import { call } from "../../lib/frappe";
import { holidayChanges, holidayRow, isLocked, missingFestivals, missingNational } from "../../lib/holidayYear.js";

const API = "volunteering.volunteering.holiday_calendar.";
const data = ref(null), rows = ref([]), reason = ref("");
const busy = ref(false), error = ref(""), notice = ref("");
let nextKey = 0;
const dateLabel = (value) => new Date(`${value}T12:00:00`).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric" });

const started = computed(() => data.value.today >= `${data.value.year}-01-01`);
const firstDate = computed(() => (started.value ? data.value.today : `${data.value.year}-01-01`));
const national = computed(() => missingNational(rows.value, data.value.national, data.value.today));
const festivals = computed(() => missingFestivals(rows.value, data.value.previous_names));
const changes = computed(() => holidayChanges(rows.value));
const changeCount = computed(() => changes.value.rows.length + changes.value.removed.length);
const countText = computed(() => {
	const dates = new Set(data.value.national.map((row) => row.holiday_date));
	const fixed = rows.value.filter((row) => !row.removed && row.kind === "Fixed" && row.holiday_date);
	const festivalCount = fixed.filter((row) => !dates.has(row.holiday_date)).length;
	return `${fixed.length - festivalCount} of 4 national holidays and ${festivalCount} ${festivalCount === 1 ? "festival" : "festivals"} on the list; the policy asks for at least 4 festivals.`;
});

function use(value) {
	data.value = value;
	rows.value = value.holidays.map((row) => ({ ...holidayRow(row), key: nextKey++ }));
	reason.value = "";
}
const add = (list) => rows.value.push(...list.map((row) => ({ ...holidayRow(row), key: nextKey++ })));
function remove(row) {
	if (!row.name) rows.value = rows.value.filter((item) => item !== row);
	else Object.assign(row, { removed: true, holiday_name: row.saved_name, holiday_date: row.saved_date });
}

async function run(work) {
	if (busy.value) return;
	busy.value = true;
	error.value = notice.value = "";
	try {
		await work();
	} catch (e) {
		error.value = e.message || String(e);
		window.scrollTo({ top: 0, behavior: "smooth" });
	} finally {
		busy.value = false;
	}
}
const load = (year) => run(async () => use(await call(`${API}get_holiday_year`, { year })));
function choose(year) {
	if (changeCount.value && !window.confirm(`Leave ${data.value.year} without saving your changes?`)) return;
	load(year);
}
const save = () => run(async () => {
	use(await call(`${API}save_holiday_year`, { year: data.value.year, ...changes.value, reason: reason.value }));
	notice.value = `Holidays for ${data.value.year} saved.`;
	window.scrollTo({ top: 0, behavior: "smooth" });
});

// Near the end of a year, next year's list is the one to prepare.
onMounted(() => load(new Date().getFullYear() + (new Date().getMonth() >= 10 ? 1 : 0)));
</script>
