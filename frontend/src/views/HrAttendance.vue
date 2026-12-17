<template>
	<div class="mx-auto max-w-7xl space-y-5 pb-6">
		<PageHeader title="Attendance calendar" eyebrow="HR management" />
		<SearchSelect v-if="people" :model-value="employee" :options="people" label="Employee"
			placeholder="Search by name or employee ID" empty-text="No employees match your search."
			:disabled="saving" class="max-w-lg" @update:model-value="chooseEmployee" />
		<p v-if="error" role="alert" class="message-error">{{ error }}</p>
		<p v-if="loading" role="status" class="text-sm text-muted">Loading attendance…</p>
		<p v-else-if="people && !employee" class="kit-panel p-5 text-sm text-muted">Select an employee to see their attendance and work logs.</p>

		<div v-if="calendar" class="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(16rem,19rem)]">
			<section class="kit-panel min-w-0 space-y-4 p-3 sm:p-5" aria-label="Employee attendance calendar">
				<div class="flex items-center justify-between gap-2">
					<button type="button" class="btn-secondary month-button" aria-label="Previous month"
						:disabled="saving || calendar.month === '0001-01'" @click="chooseMonth(offsetMonth(calendar.month, -1))">‹</button>
					<label class="sr-only" for="attendance-month">Month</label>
					<input id="attendance-month" type="month" class="field-input !mt-0 !w-auto min-w-0"
						:value="calendar.month" :max="calendar.today.slice(0, 7)" :disabled="saving" @change="chooseMonth($event.target.value)" />
					<button type="button" class="btn-secondary month-button" aria-label="Next month"
						:disabled="saving || calendar.month >= calendar.today.slice(0, 7)" @click="chooseMonth(offsetMonth(calendar.month, 1))">›</button>
				</div>
				<p class="text-sm text-muted">Each date shows the attendance status and work logged. Select a date for details.</p>
				<div class="attendance-grid">
					<span v-for="weekday in weekdays" :key="weekday" class="text-center text-xs font-semibold text-muted">{{ weekday }}</span>
					<template v-for="(day, index) in dates" :key="day?.date || index">
						<button v-if="day" type="button" class="day-cell"
							:class="{ 'day-selected': selected?.date === day.date }"
							:aria-pressed="selected?.date === day.date" :aria-label="dayLabel(day)" :data-date="day.date"
							:disabled="saving || day.date > calendar.today || (!day.in_employment && !day.name && !day.attendance)"
							@click="chooseDate(day.date)">
							<span class="font-semibold tabular-nums text-ink">{{ Number(day.date.slice(-2)) }}</span>
							<span :class="attendanceTone(day)" :title="attendanceLabel(day)" class="mark-label">{{ shortAttendance(day) }}</span>
							<span :class="logTone(day)" :title="logLabel(day)" class="log-label">
								<span v-if="day.name && !day.cancelled" class="sm:hidden">{{ hoursLabel(day.total_hours) }} h</span>
								<span :class="{ 'hidden sm:inline': day.name && !day.cancelled }">{{ shortLog(day) }}</span>
							</span>
						</button>
						<span v-else aria-hidden="true"></span>
					</template>
				</div>
			</section>

			<section v-if="selected" ref="dayPanel" tabindex="-1" class="kit-panel min-w-0 space-y-4 p-4 sm:p-5" aria-labelledby="attendance-day-heading">
				<h2 id="attendance-day-heading" class="form-title">{{ dateLabel(selected.date) }}</h2>
				<dl class="space-y-3 text-sm">
					<div>
						<dt class="text-xs text-muted">Attendance</dt>
						<dd class="font-semibold" :class="attendanceTone(selected)">{{ attendanceLabel(selected) }}</dd>
						<dd v-if="selected.attendance?.half_day_status" class="text-xs text-muted">Other half · {{ selected.attendance.half_day_status }}</dd>
						<dd v-if="selected.attendance?.regularized" class="text-xs text-muted">Attendance corrected</dd>
						<dd v-if="selected.approved_leave" class="text-xs text-muted">{{ selected.approved_leave }}</dd>
					</div>
					<div>
						<dt class="text-xs text-muted">Work log</dt>
						<dd class="font-semibold" :class="logTone(selected)">{{ logLabel(selected) }}</dd>
					</div>
				</dl>
				<RouterLink v-if="selected.name || selected.can_add_log" :to="workLogLink" class="btn-secondary"
					:aria-disabled="saving || undefined" @click="preventWhileSaving">{{ selected.name ? "Open work log" : "Add work log" }}</RouterLink>
				<p v-if="selected.payroll_submitted" class="text-sm text-muted">Payroll has been submitted for this date. Changes require a payroll correction.</p>
				<p v-else-if="calendar.is_own_record" class="text-sm text-muted">Another HR Manager can correct your attendance.</p>
				<RouterLink v-else-if="selected.approved_leave" to="/time-leave?view=team" class="block text-sm font-medium text-accent">Review approved leave</RouterLink>
				<form v-if="selected.can_correct" class="space-y-3 border-t border-line pt-4" @submit.prevent="correct">
					<label class="field-label">Correct attendance to
						<select v-model="status" class="field-input" required :disabled="saving">
							<option value="">Choose status</option>
							<option v-for="option in statuses" :key="option">{{ option }}</option>
						</select>
					</label>
					<label class="field-label">Reason for correction
						<textarea v-model.trim="reason" rows="2" minlength="10" maxlength="2000" required class="field-input" :disabled="saving" />
					</label>
					<button class="btn-primary" :disabled="saving">{{ saving ? "Saving…" : "Save attendance correction" }}</button>
				</form>
				<p v-if="notice" role="status" class="message-success">{{ notice }}</p>
				<p v-if="saveError" role="alert" class="message-error">{{ saveError }}</p>
			</section>
		</div>
	</div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import PageHeader from "../components/PageHeader.vue";
import SearchSelect from "../components/SearchSelect.vue";
import { call } from "../lib/frappe";
import { durationLabel, hoursLabel, monthDates, offsetMonth } from "../lib/workLogCalendar";

const API = "volunteering.volunteering.hr_attendance.";
const route = useRoute(), router = useRouter();
const people = ref(null), statuses = ref([]);
const calendar = ref(null), loading = ref(true), saving = ref(false);
const dayPanel = ref(null);
const error = ref(""), saveError = ref(""), notice = ref("");
const status = ref(""), reason = ref("");
const employee = computed(() => String(route.query.employee || ""));
const month = computed(() => String(route.query.month || ""));
const selected = computed(() => calendar.value?.days.find(day => day.date === route.query.date));
const dates = computed(() => {
	const days = new Map(calendar.value.days.map(day => [day.date, day]));
	return monthDates(calendar.value.month).map(date => days.get(date));
});
const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const dateFormat = new Intl.DateTimeFormat("en-IN", { dateStyle: "full", timeZone: "UTC" });
const dateLabel = value => dateFormat.format(new Date(value));
const workLogLink = computed(() => ({
	path: "/work-logs",
	query: {
		from: "hr-attendance", view: "team", employee: employee.value, month: calendar.value.month, date: selected.value.date,
		...(selected.value.name ? { log: selected.value.name } : { new: "1" }),
	},
}));

const attendanceLabel = day => day.attendance?.status || (day.approved_leave ? "Approved leave"
	: day.status === "Future" ? "Future" : !day.in_employment ? "Outside employment" : "No attendance recorded");
const shortAttendance = day => ({ "Work From Home": "WFH", "Half Day": "Half day", "Approved leave": "Leave",
	"On Leave": "On leave", "No attendance recorded": "Unmarked", "Outside employment": "—" })[attendanceLabel(day)] || attendanceLabel(day);
const attendanceTone = day => ({
	Present: "att-present", "Work From Home": "att-present", "Half Day": "att-half", Absent: "att-absent",
})[day.attendance?.status] || "text-muted";
const logTone = day => ({ Draft: "log-draft", Submitted: "log-submitted", Reviewed: "log-reviewed" })[day.status] || "text-muted";
const logLabel = day => day.cancelled ? "Cancelled log" : day.name
	? `${day.status} · ${durationLabel(day.total_hours)}`
	: day.logging_off ? "Work logging off" : "No work log";
const shortLog = day => day.cancelled ? "Cancelled" : day.name
	? `${day.status} · ${durationLabel(day.total_hours)}`
	: day.logging_off ? "Logs off" : "—";
const dayLabel = day => `${dateLabel(day.date)}, ${attendanceLabel(day)}, ${logLabel(day)}`;

function setQuery(query) {
	return router.replace({ query: { employee: employee.value || undefined, month: month.value || undefined, ...query } });
}
function chooseEmployee(value) {
	if (value !== employee.value) setQuery({ employee: value || undefined, date: undefined });
}
function chooseMonth(value) {
	if (value && value !== calendar.value.month && value <= calendar.value.today.slice(0, 7)) setQuery({ month: value, date: undefined });
}
async function chooseDate(value) {
	if (value !== selected.value?.date) await setQuery({ date: value });
	if (window.matchMedia("(max-width: 1023px)").matches) {
		await nextTick();
		dayPanel.value?.focus();
	}
}
function preventWhileSaving(event) {
	if (saving.value) event.preventDefault();
}

watch(selected, day => {
	status.value = statuses.value.includes(day?.attendance?.status) ? day.attendance.status : "";
	reason.value = "";
	saveError.value = "";
	notice.value = "";
});

let revision = 0;
async function loadCalendar() {
	const current = ++revision;
	error.value = "";
	calendar.value = null;
	loading.value = Boolean(employee.value);
	if (!employee.value) return;
	try {
		const result = await call(API + "get_attendance_calendar", { employee: employee.value, month: month.value });
		if (current === revision) calendar.value = result;
	} catch (err) {
		if (current === revision) error.value = err.message;
	} finally {
		if (current === revision) loading.value = false;
	}
}
watch([employee, month], () => { if (people.value) loadCalendar(); });

async function correct() {
	const day = selected.value;
	if (saving.value || !day?.can_correct) return;
	const target = employee.value;
	saving.value = true;
	saveError.value = "";
	notice.value = "";
	try {
		const attendance = await call(API + "correct_attendance", {
			employee: target, work_date: day.date, status: status.value, reason: reason.value,
			expected_version: day.attendance?.version || "",
		});
		if (target === employee.value && day === selected.value) {
			day.attendance = attendance;
			reason.value = "";
			notice.value = "Attendance correction saved.";
		}
	} catch (err) {
		saveError.value = err.message;
	} finally {
		saving.value = false;
	}
}

onMounted(async () => {
	try {
		const result = await call(API + "get_attendance_employees");
		statuses.value = result.statuses;
		people.value = result.employees.map(person => ({
			value: person.name,
			label: person.employee_name,
			description: person.status === "Active" ? person.name : `${person.name} · ${person.status}`,
		}));
		await loadCalendar();
	} catch (err) {
		error.value = err.message;
		loading.value = false;
	}
});
</script>

<style scoped>
.attendance-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: clamp(3px, 0.75vw, 8px); }
.month-button { @apply !min-w-10 !px-2 text-xl; }
.day-cell {
	@apply flex min-h-[76px] min-w-0 flex-col items-start gap-0.5 rounded-lg border border-line p-1 text-left transition-colors sm:min-h-[86px] sm:p-2;
}
.day-cell:hover:not(:disabled) { @apply bg-soft; }
.day-cell:disabled { @apply opacity-60; }
.day-selected { @apply border-navy-900 bg-soft ring-1 ring-navy-900; }
.mark-label, .log-label { @apply block w-full overflow-hidden text-ellipsis whitespace-nowrap text-[10px] leading-tight sm:text-xs; }
.mark-label { @apply font-semibold; }
.att-present, .log-reviewed { @apply text-ok; }
.att-half, .log-draft { @apply text-warn; }
.att-absent { @apply text-bad; }
.log-submitted { @apply text-navy-600; }
</style>
