<template>
	<div class="mx-auto max-w-5xl space-y-5 pb-6">
		<PageHeader title="Missing work logs" eyebrow="HR management" subtitle="See who still owes a work log, and for which days.">
			<template #actions><RouterLink to="/work-logs?view=team" class="btn-back">Work log review</RouterLink></template>
		</PageHeader>

		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="busy && !report" class="text-muted" role="status">Checking work logs…</p>

		<template v-if="report">
			<form class="kit-panel grid items-end gap-4 p-4 sm:grid-cols-[1fr_1fr_auto] sm:p-5" @submit.prevent="load">
				<label class="field-label min-w-0">From date
					<input v-model="fromDate" class="field-input" type="date" :max="toDate || report.latest_date" :disabled="busy" required />
				</label>
				<label class="field-label min-w-0">To date
					<input v-model="toDate" class="field-input" type="date" :min="fromDate" :max="report.latest_date" :disabled="busy" required />
				</label>
				<button type="submit" class="btn-primary whitespace-nowrap" :disabled="busy">{{ busy ? "Checking…" : "Show" }}</button>
				<p class="text-xs text-muted sm:col-span-full">Weekly offs, holidays, full-day leave, days outside employment and days with work logging off are not counted. Employees can still log work for days after {{ dateLabel(report.latest_date) }}.</p>
			</form>

			<section class="kit-panel overflow-hidden" :class="{ 'opacity-60': busy }" aria-labelledby="missing-results">
				<header class="border-b border-line px-5 py-4 sm:px-6">
					<h2 id="missing-results" class="font-display text-lg font-semibold text-ink">{{ dateLabel(report.from_date) }} – {{ dateLabel(report.to_date) }}</h2>
					<p class="mt-1 text-sm text-muted">{{ summary }}</p>
				</header>
				<p v-if="!report.employees.length" class="px-5 py-8 text-center text-sm text-muted">No work logs are missing for this period.</p>
				<ul v-else>
					<li v-for="row in report.employees" :key="row.employee" class="border-b border-line px-5 py-4 last:border-0 sm:px-6">
						<div class="flex items-start justify-between gap-4">
							<div class="min-w-0">
								<RouterLink :to="calendarLink(row, report.to_date)" class="break-words font-semibold text-ink hover:underline">{{ row.employee_name }}</RouterLink>
								<p class="mt-0.5 text-xs text-muted">{{ row.employee }}<template v-if="row.department"> · {{ row.department }}</template></p>
							</div>
							<strong v-if="row.missing.length" class="shrink-0 text-sm tabular-nums text-bad">{{ count(row.missing.length, "day") }} missing</strong>
						</div>
						<div v-if="row.missing.length" class="mt-3 flex flex-wrap gap-2">
							<RouterLink v-for="day in row.missing" :key="day.date" :to="calendarLink(row, day.date)" class="rounded-lg border border-line px-2.5 py-1.5 text-xs font-medium text-ink hover:bg-soft">{{ dayLabel(day.date) }}<span v-if="day.half_day" class="text-muted"> · half-day leave</span></RouterLink>
						</div>
						<div v-if="row.drafts.length" class="mt-3 flex flex-wrap items-center gap-2">
							<span class="text-xs text-muted">Saved but not submitted:</span>
							<RouterLink v-for="day in row.drafts" :key="day.name" :to="draftLink(row, day)" class="rounded-lg bg-warn-soft px-2.5 py-1.5 text-xs font-medium text-warn hover:underline">{{ dayLabel(day.date) }}</RouterLink>
						</div>
					</li>
				</ul>
			</section>
		</template>
	</div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";
import PageHeader from "../components/PageHeader.vue";
import { call } from "../lib/frappe";

const busy = ref(false);
const error = ref("");
const report = ref(null);
const fromDate = ref("");
const toDate = ref("");
const dates = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "UTC" });
const days = new Intl.DateTimeFormat("en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
const dateLabel = (day) => dates.format(new Date(day));
const dayLabel = (day) => days.format(new Date(day));
const count = (number, word) => `${number} ${word}${number === 1 ? "" : "s"}`;

const summary = computed(() => {
	const { missing_total: missing, draft_total: drafts, employees, checked } = report.value;
	const people = employees.filter((row) => row.missing.length).length;
	return `${count(missing, "log")} missing from ${people} of ${count(checked, "active employee")}${drafts ? ` · ${count(drafts, "draft")} not submitted` : ""}`;
});
const calendarLink = (row, day) => ({ path: "/work-logs", query: { view: "team", employee: row.employee, month: day.slice(0, 7) } });
const draftLink = (row, day) => ({ path: "/work-logs", query: { ...calendarLink(row, day.date).query, log: day.name } });

async function load() {
	if (busy.value) return;
	busy.value = true;
	error.value = "";
	try {
		report.value = await call("volunteering.volunteering.missing_work_logs_report.get_missing_work_logs",
			fromDate.value ? { from_date: fromDate.value, to_date: toDate.value } : {});
		fromDate.value = report.value.from_date;
		toDate.value = report.value.to_date;
	} catch (err) {
		error.value = err.message;
	} finally {
		busy.value = false;
	}
}
onMounted(load);
</script>
