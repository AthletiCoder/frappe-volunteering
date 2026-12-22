<template>
	<div class="space-y-5">
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="notice" class="message-success" role="status">{{ notice }}</p>
		<p v-if="!data && !error" class="text-sm text-muted" role="status">Loading holidays…</p>
		<template v-if="data">
			<form ref="editor" class="form-card space-y-4" @submit.prevent="save">
				<h2 class="form-title">{{ holiday.name ? "Edit holiday" : "Add holiday" }}</h2>
				<div class="form-grid">
					<label class="field-label">Holiday name
						<input v-model.trim="holiday.holiday_name" class="field-input" list="holiday-names" required maxlength="140" />
					</label>
					<datalist id="holiday-names"><option v-for="name in [...data.fixed_names, ...data.optional_names]" :key="name">{{ name }}</option></datalist>
					<label class="field-label">Date<input v-model="holiday.holiday_date" class="field-input" type="date" :min="data.today" required /></label>
					<label class="field-label">Type
						<select v-model="holiday.kind" class="field-input" aria-label="Holiday type"><option>Fixed</option><option>Optional</option></select>
					</label>
					<label class="flex items-center gap-2 text-sm"><input v-model="holiday.enabled" type="checkbox" />Published</label>
				</div>
				<label class="field-label">Reason for calendar change<textarea v-model.trim="reason" class="field-input" minlength="10" required rows="2" /></label>
				<div class="flex justify-end gap-3">
					<button v-if="holiday.name" type="button" class="btn-secondary" :disabled="busy" @click="edit()">Cancel edit</button>
					<button class="btn-primary" :disabled="busy">Save holiday</button>
				</div>
			</form>

			<section class="form-card">
				<div class="mb-3 flex flex-wrap items-end justify-between gap-3">
					<div>
						<h2 class="form-title mb-0">Holiday calendar</h2>
						<p class="mt-1 text-sm text-muted">{{ data.fixed_count }} of 12 fixed holidays added for {{ data.year }}</p>
					</div>
					<label class="field-label">Year<input v-model.number="year" class="field-input" type="number" min="2024" max="2100" :disabled="busy" @change="load" /></label>
				</div>
				<p v-if="!data.holidays.length" class="text-sm text-muted">No holidays have been added for this year yet.</p>
				<ul v-else class="divide-y divide-line border-t border-line">
					<li v-for="row in data.holidays" :key="row.name" class="flex items-center justify-between gap-3 py-3">
						<div class="min-w-0">
							<p class="break-words text-sm font-semibold text-ink">{{ row.holiday_name }}</p>
							<p class="mt-0.5 text-xs text-muted">{{ dateLabel(row.holiday_date) }} · {{ row.kind }}{{ row.enabled ? "" : " · Not published" }}</p>
						</div>
						<!-- Past dates are fixed records; the server refuses changes to them. -->
						<button v-if="row.holiday_date >= data.today" type="button" class="btn-secondary shrink-0" :aria-label="`Edit ${row.holiday_name}`" :disabled="busy" @click="edit(row)">Edit</button>
					</li>
				</ul>
			</section>
		</template>
	</div>
</template>

<script setup>
import { onMounted, reactive, ref } from "vue";
import { call } from "../../lib/frappe";

const API = "volunteering.volunteering.hr_resources.";
const data = ref(null), year = ref(new Date().getFullYear()), editor = ref(null);
const busy = ref(false), error = ref(""), notice = ref("");
const holiday = reactive({}), reason = ref("");
const dateLabel = (value) => new Date(`${value}T12:00:00`).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric" });

function edit(row) {
	Object.assign(holiday, { name: "", modified: "", holiday_name: "", holiday_date: "", kind: "Fixed", enabled: true }, row, { enabled: row ? Boolean(row.enabled) : true });
	reason.value = "";
	if (row) editor.value?.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function run(work) {
	if (busy.value) return;
	busy.value = true;
	error.value = "";
	notice.value = "";
	try {
		await work();
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		busy.value = false;
	}
}

const load = () => run(async () => { data.value = await call(`${API}get_people_centre`, { year: year.value }); });
const save = () => run(async () => {
	data.value = await call(`${API}save_holiday`, { details: { ...holiday }, reason: reason.value, expected_modified: holiday.modified });
	year.value = data.value.year;
	edit();
	notice.value = "Holiday calendar updated.";
});

onMounted(() => {
	edit();
	load();
});
</script>
