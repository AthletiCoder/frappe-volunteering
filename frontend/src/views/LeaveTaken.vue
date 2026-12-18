<template>
	<div class="mx-auto max-w-5xl space-y-5 pb-6">
		<PageHeader title="Leave taken" eyebrow="HR management" subtitle="See approved leave days for an employee over a date range.">
			<template #actions><RouterLink to="/time-leave?view=team" class="btn-back">Team review</RouterLink></template>
		</PageHeader>

		<p v-if="loading" class="text-muted" role="status">Loading employees…</p>
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>

		<template v-if="workspace">
			<form class="kit-panel grid items-end gap-4 p-4 sm:p-5 lg:grid-cols-[minmax(14rem,2fr)_1fr_1fr_auto]" @submit.prevent="runReport">
				<SearchSelect v-model="employee" :options="people" label="Employee" placeholder="Search by name or employee ID"
					empty-text="No employees match your search." selection-error="Choose an employee from the suggestions."
					:disabled="busy" required class="sm:col-span-full lg:col-span-1" />
				<label class="field-label min-w-0">From date
					<input v-model="fromDate" class="field-input" type="date" :max="toDate || workspace.today" :disabled="busy" required />
				</label>
				<label class="field-label min-w-0">To date
					<input v-model="toDate" class="field-input" type="date" :min="fromDate" :max="workspace.today" :disabled="busy" required />
				</label>
				<button type="submit" class="btn-primary whitespace-nowrap" :disabled="busy || !employee">{{ busy ? "Running…" : "View report" }}</button>
			</form>

			<p v-if="busy" class="sr-only" role="status">Calculating leave taken…</p>
			<section v-if="visibleReport" class="kit-panel overflow-hidden" aria-labelledby="leave-results">
				<header class="flex flex-wrap items-center justify-between gap-4 border-b border-line px-5 py-4 sm:px-6">
					<div>
						<h2 id="leave-results" class="font-display text-lg font-semibold text-ink">{{ visibleReport.employee.employee_name }}</h2>
						<p class="mt-1 text-sm text-muted">{{ dateLabel(visibleReport.from_date) }} – {{ dateLabel(visibleReport.to_date) }}</p>
					</div>
					<div class="rounded-xl bg-soft px-4 py-3 text-right">
						<p class="text-xs font-medium text-muted">Total days taken</p>
						<p class="font-display text-2xl font-semibold tabular-nums text-ink">{{ number.format(visibleReport.total_days) }}</p>
					</div>
				</header>
				<table v-if="visibleReport.leave_types.length" class="w-full table-fixed text-sm" aria-label="Days taken by leave type">
					<thead class="text-muted">
						<tr><th scope="col" class="px-5 py-3 text-left font-medium sm:px-6">Leave type</th><th scope="col" class="w-32 px-5 py-3 text-right font-medium sm:px-6">Days taken</th></tr>
					</thead>
					<tbody>
						<tr v-for="row in visibleReport.leave_types" :key="row.leave_type" class="border-t border-line">
							<th scope="row" class="break-words px-5 py-3 text-left font-medium text-ink sm:px-6">{{ row.leave_type }}</th>
							<td class="px-5 py-3 text-right tabular-nums text-ink sm:px-6">{{ number.format(row.days) }}</td>
						</tr>
					</tbody>
				</table>
				<p v-else class="px-5 py-6 text-sm text-muted sm:px-6">No approved leave was taken during this period.</p>
			</section>
		</template>
	</div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue";
import PageHeader from "../components/PageHeader.vue";
import SearchSelect from "../components/SearchSelect.vue";
import { call } from "../lib/frappe";

const API = "volunteering.volunteering.leave_taken_report.";
const loading = ref(true);
const busy = ref(false);
const error = ref("");
const workspace = ref(null);
const employee = ref("");
const fromDate = ref("");
const toDate = ref("");
const report = ref(null);
const number = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
const dates = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "UTC" });
const dateLabel = (day) => dates.format(new Date(day));

const people = computed(() => (workspace.value?.employees || []).map((person) => ({
	value: person.name,
	label: person.employee_name,
	description: person.status === "Active" ? person.name : `${person.name} · ${person.status}`,
})));
const visibleReport = computed(() => {
	const current = report.value;
	return current?.employee.name === employee.value && current.from_date === fromDate.value && current.to_date === toDate.value ? current : null;
});

watch([employee, fromDate, toDate], () => { error.value = ""; });

async function runReport() {
	if (busy.value || !employee.value) return;
	busy.value = true;
	error.value = "";
	report.value = null;
	try {
		report.value = await call(`${API}get_leave_taken`, {
			employee: employee.value, from_date: fromDate.value, to_date: toDate.value,
		});
	} catch (err) {
		error.value = err.message;
	} finally {
		busy.value = false;
	}
}

onMounted(async () => {
	try {
		workspace.value = await call(`${API}get_leave_taken_workspace`);
		fromDate.value = workspace.value.month_start;
		toDate.value = workspace.value.today;
	} catch (err) {
		error.value = err.message;
	} finally {
		loading.value = false;
	}
});
</script>
