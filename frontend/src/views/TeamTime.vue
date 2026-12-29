<template>
	<div class="mx-auto max-w-7xl space-y-5 pb-6">
		<PageHeader title="Team time" eyebrow="People" subtitle="Leave, attendance and work logs for the people you look after.">
			<template #actions>
				<RouterLink v-if="canOverride" :to="{ path: employee ? `/people/${encodeURIComponent(employee)}` : '/people', query: { tab: 'leave' } }" class="btn-secondary">Leave taken and balances</RouterLink>
				<button v-if="canOverride" type="button" class="btn-secondary" :disabled="busy" @click="setQuery({ view: 'review', new: '1', date: undefined, of: undefined })">Request for an employee</button>
			</template>
		</PageHeader>
		<p v-if="error" role="alert" class="message-error">{{ error }}</p>
		<p v-if="notice" role="status" class="message-success">{{ notice }}</p>

		<div class="flex flex-wrap items-end justify-between gap-3">
			<div class="segmented" role="tablist" aria-label="Team time views">
				<button v-for="tab in tabs" :key="tab.id" type="button" role="tab" :aria-selected="view === tab.id"
					:class="view === tab.id ? 'btn-primary' : 'btn-secondary'" :disabled="busy" @click="setQuery({ view: tab.id, date: undefined, of: undefined })">{{ tab.label }}</button>
			</div>
			<div class="flex flex-wrap items-end gap-3">
				<label v-if="scopes.length > 1" class="field-label">Show
					<select aria-label="Show" :value="scope" class="field-input" :disabled="busy" @change="setQuery({ scope: $event.target.value, employee: undefined, date: undefined, of: undefined })">
						<option value="everyone">Everyone</option>
						<option value="reports">My direct reports</option>
					</select>
				</label>
				<label class="field-label">Employee
					<select aria-label="Employee" :value="employee" class="field-input max-w-64" :disabled="busy" @change="setQuery({ employee: $event.target.value || undefined, date: undefined, of: undefined })">
						<option value="">All</option>
						<option v-for="person in people" :key="person.value" :value="person.value">{{ person.label }}</option>
					</select>
				</label>
			</div>
		</div>

		<p v-if="loading" role="status" class="text-muted">Loading team time…</p>

		<section v-if="!loading && longRuns.length" class="rounded-xl bg-warn-soft px-4 py-3 text-sm text-warn" aria-labelledby="long-runs">
			<h2 id="long-runs" class="font-semibold">More than {{ longRuns[0].limit }} days without a day off</h2>
			<ul class="mt-1 space-y-1">
				<li v-for="run in longRuns" :key="run.employee + run.from_date"><button type="button" class="text-left hover:underline" :disabled="busy" @click="setQuery({ view: 'month', month: run.from_date.slice(0, 7) > today.slice(0, 7) ? undefined : run.from_date.slice(0, 7), employee: run.employee, date: undefined, of: undefined })"><strong>{{ run.employee_name }}</strong> {{ teamRunText(run, today) }}</button></li>
			</ul>
			<p class="mt-1">Agree a rest day with them.</p>
		</section>

		<TimeRequestForm v-if="view === 'review' && route.query.new && workspace?.can_override" v-model:busy="busy" on-behalf :workspace="workspace"
			@close="setQuery({ new: undefined })" @saved="requestSaved" @error="error = $event" />
		<div v-if="!loading && view === 'review'" :class="{ 'leave-triage': selected }">
			<TimeRequestDetail v-if="selected" :key="selected.name" v-model:busy="busy" :request="selected" :can-override="canOverride"
				@close="selected = null" @updated="requestUpdated" @decided="requestDecided" @error="error = $event" />
			<div class="list-board leave-triage__list">
				<aside class="min-w-0">
					<div class="filter-rail kit-panel" role="group" aria-label="Filter what is waiting">
						<button v-for="option in filters" :key="option.id" type="button" class="filter-btn" :class="{ 'filter-btn--active': filter === option.id }"
							:aria-pressed="filter === option.id" @click="filter = option.id; selected = null">
							<span class="filter-btn__dot" :class="option.tone"></span><span class="min-w-0 flex-1 truncate text-left">{{ option.label }}</span><span class="filter-btn__count">{{ option.count }}</span>
						</button>
					</div>
				</aside>
				<section class="min-w-0 space-y-3" aria-label="Requests and work logs">
					<div v-if="shownRequests.length || shownLogs.length" class="kit-panel overflow-hidden">
						<button v-for="request in shownRequests" :key="request.doctype + request.name" type="button" class="leave-row"
							:class="{ 'leave-row--open': request.status === 'Open', 'leave-row--active': selected?.name === request.name }" :disabled="busy" @click="openRequest(request)">
							<Avatar :name="request.employee_name" />
							<span class="min-w-0 flex-1">
								<span class="flex flex-wrap items-center gap-x-2 gap-y-0.5"><span class="text-sm font-semibold text-ink">{{ request.employee_name }}</span><span class="kind-tag">{{ request.type_label || request.type }}</span><span class="text-xs text-muted">{{ timeRequestDates(request) }}</span></span>
								<span class="mt-0.5 block truncate text-[13px] text-muted">{{ request.reason }}</span>
								<span v-if="request.requires_hr && request.status === 'Open'" class="mt-1 inline-flex items-center gap-1 text-xs font-semibold text-warn"><Icon name="user-shield" size="sm" />HR decision required</span>
							</span>
							<span class="leave-status" :class="timeStatusTone(request.status)">{{ request.status }}</span>
						</button>
						<RouterLink v-for="log in shownLogs" :key="log.name" :to="logLink(log.employee, log.date, log.name)" class="leave-row leave-row--open">
							<Avatar :name="log.employee_name" />
							<span class="min-w-0 flex-1">
								<span class="flex flex-wrap items-center gap-x-2 gap-y-0.5"><span class="text-sm font-semibold text-ink">{{ log.employee_name }}</span><span class="kind-tag">{{ log.day_off ? `Work on a ${log.day_off.toLowerCase()}` : "Work log" }}</span><span class="text-xs text-muted">{{ timeDate(log.date) }} · {{ durationLabel(log.total_hours) }}</span></span>
								<span class="mt-0.5 block truncate text-[13px] text-muted">{{ log.tasks.join(", ") }}</span>
							</span>
							<span class="leave-status bg-warn-soft text-warn">{{ log.to_pay ? "Double pay to decide" : "To review" }}</span>
						</RouterLink>
					</div>
					<p v-else class="kit-panel px-6 py-12 text-center text-sm text-muted">{{ filter === "decided" ? "No past decisions to show." : "Nothing is waiting for you." }}</p>
					<p v-if="shownLogs.length && queue.total > queue.rows.length" class="text-xs text-muted">Showing the oldest {{ queue.rows.length }} of {{ queue.total }} work logs. The rest appear as you review these.</p>
				</section>
			</div>
		</div>

		<div v-else-if="!loading && month" class="grid items-start gap-5" :class="{ 'xl:grid-cols-[minmax(0,1fr)_20rem]': day }">
			<section class="kit-panel min-w-0 space-y-4 p-3 sm:p-5" aria-label="Team month">
				<div class="flex flex-wrap items-center justify-between gap-3">
					<div class="flex items-center gap-2">
						<button type="button" class="btn-secondary !px-3" aria-label="Previous month" :disabled="busy" @click="chooseMonth(offsetMonth(month.month, -1))">‹</button>
						<input type="month" aria-label="Month" class="field-input !mt-0 !w-auto" :value="month.month" :max="month.today.slice(0, 7)" :disabled="busy" @change="chooseMonth($event.target.value)" />
						<button type="button" class="btn-secondary !px-3" aria-label="Next month" :disabled="busy || month.month >= month.today.slice(0, 7)" @click="chooseMonth(offsetMonth(month.month, 1))">›</button>
					</div>
					<label class="flex items-center gap-2 text-sm font-medium text-ink"><input type="checkbox" :checked="onlyMissing" @change="setQuery({ missing: $event.target.checked ? '1' : undefined })" /> Only people with missing logs</label>
				</div>
				<p class="text-sm text-muted">{{ missingSummary }}</p>

				<div v-if="person" class="space-y-3">
					<div class="flex flex-wrap items-center justify-between gap-2"><h2 class="form-title">{{ person.employee_name }}</h2><button type="button" class="btn-secondary" @click="setQuery({ employee: undefined, date: undefined, of: undefined })">Show all people</button></div>
					<PersonMonth :month="month.month" :entries="personEntries" :kinds="DAY_KINDS" :open-date="day?.date" :today="month.today" :disabled="busy" @choose="(date) => chooseDay(person, person.days.find((entry) => entry.date === date))" />
				</div>

				<div v-else-if="rows.length" ref="scroller" class="grid-scroll" tabindex="0" role="region" aria-label="Everyone's days, scrolls sideways">
					<table class="team-grid">
						<thead><tr>
							<th scope="col" class="name-cell">Employee</th>
							<th v-for="entry in rows[0].days" :key="entry.date" scope="col" :class="{ 'is-today': entry.date === month.today }"><span class="block text-[10px]">{{ weekday(entry.date) }}</span>{{ Number(entry.date.slice(8)) }}</th>
						</tr></thead>
						<tbody>
							<tr v-for="row in rows" :key="row.employee">
								<th scope="row" class="name-cell"><button type="button" class="block w-full truncate text-left font-semibold text-ink hover:underline" @click="setQuery({ employee: row.employee, date: undefined, of: undefined })">{{ row.employee_name }}</button><span v-if="row.missing" class="text-[11px] font-medium text-bad">{{ row.missing }} missing</span></th>
								<td v-for="entry in row.days" :key="entry.date">
									<button v-if="dayKind(entry) !== 'none'" type="button" class="team-cell" :class="['kind-' + dayKind(entry), { 'day-open': isOpen(row, entry) }]"
										:data-date="entry.date" :data-employee="row.employee" :aria-label="cellLabel(row, entry)" :title="cellLabel(row, entry)" :aria-pressed="isOpen(row, entry)" :disabled="busy" @click="chooseDay(row, entry)">{{ dayMark(entry) }}</button>
								</td>
							</tr>
						</tbody>
					</table>
				</div>
				<p v-else class="py-8 text-center text-sm text-muted">{{ onlyMissing ? "No work logs are missing this month." : "No employees to show." }}</p>

				<ul v-if="!person" class="flex flex-wrap gap-x-4 gap-y-2 border-t border-line pt-3 text-xs text-muted" aria-label="Key">
					<li class="w-full">Numbers are hours worked. The colour shows how the day counts.</li>
					<li v-for="item in legend" :key="item.kind" class="inline-flex items-center gap-1.5"><span class="day-key" :class="'kind-' + item.kind" aria-hidden="true">{{ item.mark }}</span>{{ DAY_KINDS[item.kind].label }}</li>
				</ul>
			</section>

			<section v-if="day" ref="dayPanel" tabindex="-1" class="kit-panel min-w-0 space-y-4 p-4 sm:p-5 xl:sticky xl:top-[5.5rem]" aria-labelledby="team-day">
				<div class="flex items-start justify-between gap-3">
					<div><h2 id="team-day" class="form-title">{{ dayOwner.employee_name }}</h2><p class="text-sm text-muted">{{ fullDate(day.date) }}</p></div>
					<button type="button" class="btn-secondary shrink-0" :disabled="busy" @click="setQuery({ date: undefined, of: undefined })">Close</button>
				</div>
				<dl class="space-y-3 text-sm">
					<div v-if="month.shows_attendance"><dt class="text-xs text-muted">Attendance</dt><dd class="font-semibold text-ink">{{ attendanceText }}</dd><dd v-if="detail?.attendance?.half_day_status" class="text-xs text-muted">Other half · {{ detail.attendance.half_day_status }}</dd><dd v-if="detail?.attendance?.regularized" class="text-xs text-muted">Attendance corrected</dd></div>
					<div><dt class="text-xs text-muted">Work log</dt><dd class="font-semibold" :class="day.missing ? 'text-bad' : 'text-ink'">{{ logText }}</dd></div>
					<div v-if="day.leave"><dt class="text-xs text-muted">Approved leave</dt><dd class="font-semibold text-ink">{{ day.leave }}{{ day.half_day ? " · half day" : "" }}</dd></div>
					<div v-if="day.holiday"><dt class="text-xs text-muted">Day off</dt><dd class="font-semibold text-ink">{{ day.holiday }}</dd></div>
				</dl>
				<RouterLink v-if="day.log" :to="logLink(dayOwner.employee, day.date, day.log)" class="btn-secondary">{{ day.to_review ? "Review work log" : "Open work log" }}</RouterLink>
				<RouterLink v-else-if="detail?.can_add_log" :to="logLink(dayOwner.employee, day.date)" class="btn-secondary">Add work log</RouterLink>
				<template v-if="month.can_correct">
					<p v-if="detailLoading" role="status" class="text-sm text-muted">Loading attendance details…</p>
					<p v-else-if="detail?.payroll_submitted" class="text-sm text-muted">Payroll has been submitted for this date. Changes require a payroll correction.</p>
					<button v-else-if="detail?.approved_leave" type="button" class="block text-sm font-medium text-accent hover:underline" @click="openLeave">Review approved leave</button>
					<form v-if="detail?.can_correct" class="space-y-3 border-t border-line pt-4" @submit.prevent="correct">
						<label class="field-label">Correct attendance to
							<select aria-label="Correct attendance to" v-model="correction.status" class="field-input" required :disabled="busy"><option value="">Choose status</option><option v-for="option in ATTENDANCE_STATES" :key="option">{{ option }}</option></select>
						</label>
						<label class="field-label">Reason for correction<textarea v-model.trim="correction.reason" rows="2" minlength="10" maxlength="2000" required class="field-input" :disabled="busy" /></label>
						<p v-if="detail.pay" class="text-xs text-muted">Pay follows the attendance you choose{{ detail.pay.decided ? ", replacing HR’s earlier pay decision for this day" : "" }}.</p>
						<button class="btn-primary" :disabled="busy">{{ busy ? "Saving…" : "Save attendance correction" }}</button>
					</form>
					<div v-if="detail?.pay" class="space-y-2 border-t border-line pt-4 text-sm">
						<div class="flex items-center justify-between gap-3">
							<p><span class="block text-xs text-muted">Pay</span><span class="font-semibold" :class="detail.pay.day_unpaid ? 'text-bad' : 'text-ink'">{{ payText(detail.pay.day_unpaid) }}</span></p>
							<button v-if="detail.can_change_pay && !changingPay" type="button" class="text-sm font-medium text-accent hover:underline" :disabled="busy" @click="changingPay = true">Change pay</button>
						</div>
						<p class="text-xs text-muted">{{ detail.pay.decided ? `${detail.pay.changed_by_hr ? "Changed" : "Decided"} by HR · ${detail.pay.reason} · ${detail.pay.reviewed_by}` : "Follows attendance and leave." }}</p>
						<DayPay v-if="changingPay" :row="detail.pay" :busy="busy" @save="savePay" @cancel="changingPay = false" />
					</div>
				</template>
			</section>
		</div>
	</div>
</template>

<script setup>
import { computed, nextTick, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import Avatar from "../components/Avatar.vue";
import DayPay from "../components/DayPay.vue";
import Icon from "../components/Icon.vue";
import PageHeader from "../components/PageHeader.vue";
import PersonMonth from "../components/PersonMonth.vue";
import TimeRequestDetail from "../components/TimeRequestDetail.vue";
import TimeRequestForm from "../components/TimeRequestForm.vue";
import "../dayKinds.css";
import { payText } from "../lib/dayPay.js";
import { call } from "../lib/frappe";
import { teamRunText } from "../lib/restRuns.js";
import { DAY_KINDS, dayKind, dayMark, waitingItems } from "../lib/teamTime.js";
import { timeDate, timeRequestDates, timeStatusTone } from "../lib/timeRequests.js";
import { durationLabel, hoursLabel, offsetMonth } from "../lib/workLogCalendar";

const TEAM = "volunteering.volunteering.team_time.", HR = "volunteering.volunteering.hr_attendance.";
const ATTENDANCE_STATES = ["Present", "Half Day", "Absent", "Work From Home"];
const route = useRoute(), router = useRouter();
const queue = ref(null), workspace = ref(null), month = ref(null), selected = ref(null);
const loading = ref(true), busy = ref(false), error = ref(""), notice = ref("");
const filter = ref("all"), scroller = ref(null), dayPanel = ref(null);
const detail = ref(null), detailLoading = ref(false), changingPay = ref(false), correction = reactive({ status: "", reason: "" });

const employee = computed(() => String(route.query.employee || ""));
const scopes = computed(() => (month.value || queue.value)?.scopes || []);
const scope = computed(() => String(route.query.scope || (month.value || queue.value)?.scope || ""));
const view = computed(() => (route.query.view === "month" ? "month" : "review"));
const onlyMissing = computed(() => route.query.missing === "1");
const canOverride = computed(() => Boolean(workspace.value?.can_override || month.value?.can_correct));

const waiting = computed(() => waitingItems({
	requests: workspace.value?.requests, logs: queue.value?.rows, scope: canOverride.value ? scope.value : "",
	employees: queue.value?.employees, employee: employee.value,
}));
const logCount = computed(() => (employee.value ? waiting.value.logs.length : queue.value?.total || 0));
const tabs = computed(() => [
	{ id: "review", label: queue.value ? `To review (${waiting.value.open.length + logCount.value})` : "To review" },
	...(queue.value && !scopes.value.length ? [] : [{ id: "month", label: "Month" }]),
]);
const filters = computed(() => [
	{ id: "all", label: "Everything waiting", tone: "text-warn", count: waiting.value.open.length + logCount.value },
	...(queue.value?.can_review_requests ? [{ id: "requests", label: "Requests", tone: "text-navy-600", count: waiting.value.open.length }] : []),
	...(scopes.value.length ? [{ id: "logs", label: "Work logs", tone: "text-navy-600", count: logCount.value }] : []),
	...(queue.value?.can_review_requests ? [{ id: "decided", label: "Past decisions", tone: "text-muted", count: waiting.value.decided.length }] : []),
]);
const shownRequests = computed(() => (filter.value === "decided" ? waiting.value.decided : filter.value === "logs" ? [] : waiting.value.open));
const shownLogs = computed(() => (["all", "logs"].includes(filter.value) ? waiting.value.logs : []));
const people = computed(() => {
	const source = view.value === "month" ? month.value?.people || [] : [...waiting.value.open, ...waiting.value.decided, ...waiting.value.logs, ...(workspace.value?.people || []).map((row) => ({ employee: row.name, employee_name: row.employee_name }))];
	return [...new Map(source.map((row) => [row.employee, row.employee_name]))].map(([value, label]) => ({ value, label })).sort((a, b) => a.label.localeCompare(b.label));
});

const person = computed(() => month.value?.people.find((row) => row.employee === employee.value));
const personEntries = computed(() => person.value.days.map((entry) => ({ date: entry.date, kind: dayKind(entry), hours: entry.hours, label: cellLabel(person.value, entry) })));
const today = computed(() => month.value?.today || queue.value?.today || "");
const longRuns = computed(() => (view.value === "month" ? (month.value?.people || []).flatMap((row) => row.long_runs.map((run) => ({ ...run, employee: row.employee, employee_name: row.employee_name }))) : queue.value?.long_runs || [])
	.filter((run) => !employee.value || run.employee === employee.value));
const rows = computed(() => (month.value?.people || []).filter((row) => !onlyMissing.value || row.missing));
const legend = computed(() => {
	// A kind that only appears as hours has no letter to explain.
	const days = rows.value.flatMap((row) => row.days.map((entry) => ({ kind: dayKind(entry), mark: dayMark(entry) })));
	return Object.keys(DAY_KINDS).filter((kind) => kind !== "none" && days.some((entry) => entry.kind === kind))
		.map((kind) => ({ kind, mark: days.some((entry) => entry.kind === kind && entry.mark === DAY_KINDS[kind].mark) ? DAY_KINDS[kind].mark : "" }));
});
const missingSummary = computed(() => {
	const source = person.value ? [person.value] : month.value.people;
	const total = source.reduce((sum, row) => sum + row.missing, 0), count = source.filter((row) => row.missing).length;
	const who = person.value ? "" : ` from ${count} of ${source.length} people`;
	return `${total} work ${total === 1 ? "log" : "logs"} missing${who}. Days after ${timeDate(month.value.closed_through)} can still be logged, so they are not counted.`;
});
const dayOwner = computed(() => month.value?.people.find((row) => row.employee === (route.query.of || employee.value)));
const day = computed(() => dayOwner.value?.days.find((entry) => entry.date === route.query.date && dayKind(entry) !== "none"));
const attendanceText = computed(() => day.value.attendance || "Not recorded");
const logText = computed(() => day.value.log ? `${day.value.status} · ${durationLabel(day.value.hours)}`
	: day.value.missing ? "Missing" : day.value.status === "Work logging off" ? "Work logging is off"
	: day.value.status === "Not filled" ? "Not submitted yet" : "Not needed");

const dateParts = (options) => { const format = new Intl.DateTimeFormat("en-IN", { ...options, timeZone: "UTC" }); return (date) => format.format(new Date(date)); };
const fullDate = dateParts({ dateStyle: "full" }), weekday = dateParts({ weekday: "narrow" });
const isOpen = (row, entry) => day.value === entry && dayOwner.value === row;
const cellLabel = (row, entry) => [row.employee_name, fullDate(entry.date), DAY_KINDS[dayKind(entry)].label, entry.leave && dayKind(entry) !== "leave" ? entry.leave : "", entry.hours != null ? `${hoursLabel(entry.hours)} hours logged` : ""].filter(Boolean).join(", ");
const logLink = (person, date, log) => ({ path: "/work-logs", query: { view: "team", employee: person, month: date.slice(0, 7), date, ...(log ? { log } : { new: "1" }), return: route.fullPath } });

const setQuery = (changes) => router.replace({ query: { ...route.query, ...changes } });
function chooseMonth(value) {
	if (value && value !== month.value.month && value <= month.value.today.slice(0, 7)) setQuery({ month: value, date: undefined, of: undefined });
}
async function chooseDay(row, entry) {
	await setQuery({ date: entry.date, of: row.employee });
	if (window.matchMedia("(max-width: 1279px)").matches) { await nextTick(); dayPanel.value?.focus(); }
}
function openRequest(row) { selected.value = row; notice.value = ""; }
function openLeave() {
	filter.value = "decided";
	setQuery({ view: "review", employee: dayOwner.value.employee, date: undefined, of: undefined });
}
function requestUpdated(row, message) { selected.value = row; notice.value = message; }
async function requestSaved(row) {
	await setQuery({ new: undefined });
	await load();
	if (error.value) return;
	openRequest(row);
	notice.value = "Request saved and sent for review.";
}
async function requestDecided() {
	selected.value = null;
	await load();
	if (!error.value) notice.value = "Decision recorded.";
}

let revision = 0;
async function load() {
	const current = ++revision, wanted = view.value;
	loading.value = wanted === "month" ? !month.value : !queue.value;
	busy.value = true; error.value = ""; notice.value = "";
	try {
		if (wanted === "month") {
			const data = await call(TEAM + "get_team_month", { month: route.query.month || "", scope: route.query.scope || "" });
			if (current !== revision) return;
			month.value = data; loading.value = false;
			await nextTick();
			const today = scroller.value?.querySelector(".is-today");
			if (today) scroller.value.scrollLeft = Math.max(0, today.offsetLeft - scroller.value.clientWidth + 60);
		} else {
			const logs = await call(TEAM + "get_logs_to_review", { scope: route.query.scope || "" });
			const requests = logs.can_review_requests ? await call("volunteering.volunteering.time_leave_portal.get_time_workspace", { view: "team" }) : null;
			if (current !== revision) return;
			queue.value = logs; workspace.value = requests;
		}
	} catch (err) { if (current === revision) error.value = err.message; }
	finally { if (current === revision) { loading.value = false; busy.value = false; } }
}
watch(() => [view.value, route.query.month, route.query.scope].join("|"), () => { selected.value = null; load(); }, { immediate: true });

// HR's correction form needs the live record version and payroll state, so it is fetched for the chosen day.
let detailRevision = 0;
async function loadDetail() {
	const current = ++detailRevision, entry = day.value, owner = dayOwner.value;
	detail.value = null; changingPay.value = false; correction.status = ""; correction.reason = "";
	if (!entry || !month.value.can_correct) return;
	detailLoading.value = true;
	try {
		const data = await call(HR + "get_attendance_calendar", { employee: owner.employee, month: month.value.month });
		if (current === detailRevision) detail.value = data.days.find((row) => row.date === entry.date);
	} catch (err) { if (current === detailRevision) error.value = err.message; }
	finally { if (current === detailRevision) detailLoading.value = false; }
}
watch(day, (now, before) => { if (now !== before) loadDetail(); });

async function correct() {
	if (busy.value || !detail.value?.can_correct) return;
	const entry = day.value, owner = dayOwner.value;
	busy.value = true; error.value = ""; notice.value = "";
	try {
		const attendance = await call(HR + "correct_attendance", {
			employee: owner.employee, work_date: entry.date, status: correction.status, reason: correction.reason, expected_version: detail.value.attendance?.version || "",
		});
		entry.attendance = attendance.status;
		if (day.value === entry) await loadDetail();
		notice.value = "Attendance correction saved.";
	} catch (err) { error.value = err.message; }
	finally { busy.value = false; }
}

async function savePay(details) {
	if (busy.value) return;
	const entry = day.value, owner = dayOwner.value;
	busy.value = true; error.value = ""; notice.value = "";
	try {
		const pay = await call(HR + "set_day_pay", { employee: owner.employee, work_date: entry.date, ...details });
		if (day.value === entry && detail.value) { detail.value.pay = pay; changingPay.value = false; }
		notice.value = "Pay for the day saved. The attendance is unchanged.";
	} catch (err) { error.value = err.message; }
	finally { busy.value = false; }
}
</script>

<style scoped>
.grid-scroll { overflow-x: auto; border: 1px solid var(--line); border-radius: 0.75rem; }
.team-grid { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 0.8125rem; }
.team-grid thead th { padding: 0.375rem 0; font-size: 0.75rem; font-weight: 600; color: var(--muted); text-align: center; border-bottom: 1px solid var(--line); }
.team-grid tbody tr + tr > * { border-top: 1px solid var(--line); }
.team-grid td { min-width: 1.75rem; padding: 0.1875rem 1px; }
.team-grid .is-today { color: var(--navy-900); box-shadow: inset 0 -2px 0 var(--navy-900); }
.team-grid .name-cell { position: sticky; left: 0; z-index: 1; width: 10rem; min-width: 10rem; max-width: 10rem; padding: 0.375rem 0.75rem; text-align: left; background: var(--surface); }
@media (min-width: 1024px) { .team-grid .name-cell { width: 13rem; min-width: 13rem; max-width: 13rem; } }
@media (max-width: 640px) { .team-grid .name-cell { width: 7rem; min-width: 7rem; max-width: 7rem; padding-inline: 0.5rem; } }
.team-cell { display: flex; width: 100%; min-width: 1.625rem; height: 1.875rem; align-items: center; justify-content: center; border-radius: 0.375rem; font-size: 0.75rem; font-weight: 600; font-variant-numeric: tabular-nums; }
/* Half days share this colour, so a log to review also carries a dot. */
.team-cell.kind-review, .day-key.kind-review { position: relative; }
.team-cell.kind-review::after, .day-key.kind-review::after { position: absolute; top: 2px; right: 2px; width: 5px; height: 5px; border-radius: 999px; background: var(--warn); content: ""; }
.team-cell:hover:not(:disabled) { box-shadow: inset 0 0 0 1px var(--navy-200); }
.team-cell.day-open { box-shadow: inset 0 0 0 2px var(--navy-900); }
</style>
