<template>
	<div class="mx-auto max-w-6xl space-y-5 pb-6">
		<PageHeader title="My time" eyebrow="People" subtitle="Your work logs, leave and attendance.">
			<template #actions><button v-if="workspace?.eligible" type="button" class="btn-primary" @click="ask('')">New request</button></template>
		</PageHeader>
		<p v-if="error" role="alert" class="message-error">{{ error }}</p>
		<p v-if="notice" role="status" class="message-success">{{ notice }}</p>
		<dialog ref="loggingOffDialog" class="logging-off-dialog" role="alertdialog" aria-labelledby="logging-off-title" aria-describedby="logging-off-text">
			<h2 id="logging-off-title" class="text-base font-semibold text-ink">Work logging is off</h2>
			<p id="logging-off-text" class="mt-2 text-sm text-muted">Your work logging is turned off. Contact HR if this is a mistake.</p>
			<form method="dialog" class="mt-4 flex justify-end"><button class="btn-primary" autofocus>OK</button></form>
		</dialog>

		<div class="segmented" role="tablist" aria-label="My time views">
			<button v-for="tab in tabs" :key="tab.id" type="button" role="tab" :aria-selected="view === tab.id" :class="view === tab.id ? 'btn-primary' : 'btn-secondary'"
				:disabled="busy" @click="setQuery({ view: tab.id === 'calendar' ? undefined : tab.id, date: undefined, request: undefined })">{{ tab.label }}</button>
		</div>

		<TimeRequestForm v-if="asking && workspace" :key="`${route.query.type}-${formKey}`" v-model:busy="busy" :workspace="workspace" :type="String(route.query.type || '')" :date="String(route.query.date || '')"
			@close="closeForm" @saved="requestSaved" @error="error = $event" />

		<PeopleCentre v-if="view === 'guide'" @request-holiday="requestHoliday" />

		<div v-else-if="view === 'requests'" :class="{ 'leave-triage': selected }">
			<TimeRequestDetail v-if="selected" :key="selected.name" v-model:busy="busy" :request="selected" :can-override="workspace.can_override"
				@close="setQuery({ request: undefined })" @updated="requestUpdated" @decided="requestDecided" @error="error = $event" />
			<p v-if="!workspace && !error" role="status" class="text-muted">Loading your requests…</p>
			<div v-else-if="workspace" class="list-board leave-triage__list">
				<aside class="min-w-0">
					<div class="filter-rail kit-panel" role="group" aria-label="Filter requests by status">
						<button v-for="option in statusOptions" :key="option.value" type="button" class="filter-btn" :class="{ 'filter-btn--active': status === option.value }" :aria-pressed="status === option.value" @click="status = option.value">
							<span class="filter-btn__dot" :class="option.tone"></span><span class="min-w-0 flex-1 truncate text-left">{{ option.label }}</span><span class="filter-btn__count">{{ option.count }}</span>
						</button>
					</div>
				</aside>
				<section class="min-w-0" aria-label="Requests">
					<div v-if="shownRequests.length" class="kit-panel overflow-hidden">
						<button v-for="request in shownRequests" :key="request.doctype + request.name" type="button" class="leave-row" :class="{ 'leave-row--open': request.status === 'Open', 'leave-row--active': selected === request }"
							:aria-current="selected === request ? 'true' : undefined" :disabled="busy" @click="openRequest(request)">
							<span class="leave-row__icon"><Icon :name="timeRequestIcon(request)" size="sm" /></span>
							<span class="min-w-0 flex-1">
								<span class="flex flex-wrap items-center gap-x-2 gap-y-0.5"><span class="text-sm font-semibold text-ink">{{ request.type_label || request.type }}</span><span class="text-xs text-muted">{{ timeRequestDates(request) }}</span></span>
								<span class="mt-0.5 block truncate text-[13px] text-muted">{{ request.reason }}</span>
								<span v-if="request.requires_hr && request.status === 'Open'" class="mt-1 inline-flex items-center gap-1 text-xs font-semibold text-warn"><Icon name="user-shield" size="sm" />HR decision required</span>
							</span>
							<span class="leave-status" :class="timeStatusTone(request.status)">{{ request.status }}</span>
						</button>
					</div>
					<p v-else class="kit-panel px-6 py-12 text-center text-sm text-muted">{{ status ? "No requests match this view." : "You have not made any requests yet." }}</p>
				</section>
			</div>
		</div>

		<template v-else>
			<p v-if="!month && !error" role="status" class="text-muted">Loading your calendar…</p>
			<p v-if="month?.long_run" role="status" class="rounded-xl bg-warn-soft px-4 py-3 text-sm font-medium text-warn">{{ ownRunText(month.long_run) }}</p>
			<div v-if="month" class="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_20rem]">
				<section class="kit-panel min-w-0 space-y-4 p-3 sm:p-5" aria-label="My calendar">
					<div class="flex flex-wrap items-center justify-between gap-3">
						<div class="flex items-center gap-2">
							<button type="button" class="btn-secondary !px-3" aria-label="Previous month" :disabled="busy" @click="chooseMonth(offsetMonth(month.month, -1))">‹</button>
							<input type="month" aria-label="Month" class="field-input !mt-0 !w-auto" :value="month.month" :max="lastMonth" :disabled="busy" @change="chooseMonth($event.target.value)" />
							<button type="button" class="btn-secondary !px-3" aria-label="Next month" :disabled="busy || month.month >= lastMonth" @click="chooseMonth(offsetMonth(month.month, 1))">›</button>
						</div>
						<button v-if="month.month !== month.today.slice(0, 7)" type="button" class="text-sm font-medium text-accent hover:underline" :disabled="busy" @click="chooseMonth(month.today.slice(0, 7))">This month</button>
					</div>
					<p class="text-sm text-muted">{{ summaryText }}</p>
					<PersonMonth :month="month.month" :entries="entries" :kinds="MY_DAY_KINDS" :open-date="day?.date" :today="month.today" :disabled="busy" @choose="chooseDay" />
				</section>

				<aside class="min-w-0 space-y-4">
					<section v-if="day" ref="dayPanel" tabindex="-1" class="kit-panel space-y-4 p-4 sm:p-5" aria-labelledby="my-day">
						<div class="flex items-start justify-between gap-3"><h2 id="my-day" class="form-title">{{ fullDate(day.date) }}</h2><button type="button" class="btn-secondary shrink-0" :disabled="busy" @click="setQuery({ date: undefined })">Close</button></div>
						<dl class="space-y-3 text-sm">
							<div v-if="day.date <= month.today && (day.attendance || day.attendance_applies)"><dt class="text-xs text-muted">Attendance</dt><dd class="font-semibold text-ink">{{ day.attendance || "Not recorded" }}</dd></div>
							<div v-if="day.date <= month.today"><dt class="text-xs text-muted">Work log</dt><dd class="font-semibold" :class="day.missing && !day.can_log ? 'text-bad' : 'text-ink'">{{ logText }}</dd></div>
							<div v-if="day.extra_pay"><dt class="text-xs text-muted">{{ paidByHour(day.extra_pay) ? "Pay" : "Double pay" }}</dt><dd class="font-semibold first-letter:uppercase" :class="day.extra_pay === 'Declined' ? 'text-bad' : 'text-ink'">{{ extraPayText(day.extra_pay) }}</dd></div>
							<div v-if="day.leave"><dt class="text-xs text-muted">Approved leave</dt><dd class="font-semibold text-ink">{{ day.leave }}{{ day.half_day ? " · half day" : "" }}</dd></div>
							<div v-if="day.holiday"><dt class="text-xs text-muted">Day off</dt><dd class="font-semibold text-ink">{{ day.holiday }}</dd></div>
							<div v-if="dayRequests.length"><dt class="text-xs text-muted">Requests</dt>
								<dd v-for="request in dayRequests" :key="request.name"><button type="button" class="text-left font-semibold text-accent hover:underline" @click="openRequest(request)">{{ request.type_label || request.type }} · {{ request.status }}</button></dd>
							</div>
						</dl>
						<div class="flex flex-col gap-2">
							<RouterLink v-if="day.log || day.cancelled" :to="logLink({ log: day.log || day.cancelled })" class="btn-secondary">{{ !day.log ? "Open cancelled log" : day.status === "Draft" ? (day.can_ask_log ? "Open draft log" : "Finish work log") : "Open work log" }}</RouterLink>
							<button v-for="action in actions" :key="action.id" type="button" :class="['log', 'Late Work Log'].includes(action.id) ? 'btn-primary' : 'btn-secondary'" :disabled="busy" @click="start(action.id)">{{ action.label }}</button>
						</div>
					</section>
					<p v-else class="kit-panel p-4 text-sm text-muted sm:p-5">Choose a day to log work, request leave or fix attendance.</p>

					<section v-if="workspace" class="kit-panel space-y-3 p-4 sm:p-5" aria-label="Leave balances">
						<h2 class="form-title">Leave balance</h2>
						<p v-if="workspace.leave_applicable === false" class="text-sm text-muted">{{ workspace.leave_off_message }}</p>
						<template v-else>
							<dl class="grid grid-cols-2 gap-3">
								<div v-for="item in paidBalances" :key="item.leave_type"><dt class="text-xs text-muted">{{ item.label }}</dt><dd class="font-display text-2xl font-semibold tabular-nums text-ink">{{ number(item.balance) }} <span class="text-sm font-normal">days</span></dd>
									<dd v-if="item.next_credit" class="text-xs text-muted">{{ number(item.next_credit.days) }} more on {{ timeDate(item.next_credit.date) }}</dd>
									<dd v-if="item.refused_days" class="text-xs text-muted">{{ number(item.refused_days) }} refused, kept above the carry-forward limit</dd></div>
								<div v-if="!workspace.leave_balances?.length || workspace.comp_balance"><dt class="text-xs text-muted">Compensatory</dt><dd class="font-display text-2xl font-semibold tabular-nums text-ink">{{ number(workspace.comp_balance) }} <span class="text-sm font-normal">days</span></dd></div>
							</dl>
							<p class="text-xs text-muted">Leave year {{ timeDate(workspace.leave_year?.[0]) }} – {{ timeDate(workspace.leave_year?.[1]) }}.{{ workspace.policy?.monthly_leave ? ` You earn ${workspace.policy.monthly_leave} days each month.` : "" }}</p>
							<p v-if="workspace.legacy_allocation" class="text-xs text-muted">Your existing allocation keeps its original year and accrual schedule until HR adopts the calendar-year policy.</p>
							<ul v-if="workspace.credits?.length" class="space-y-1 border-t border-line pt-3 text-xs text-muted" aria-label="Compensatory credits"><li v-for="credit in workspace.credits" :key="credit.name">Worked {{ timeDate(credit.from_date) }}: {{ number(credit.available) }} of {{ number(credit.credit_days) }} left, use by {{ timeDate(credit.valid_until) }}</li></ul>
							<MyLeavePayout v-if="workspace.leave_balances?.length" />
								<MyLeaveBook v-if="workspace.leave_balances?.length" />
						</template>
					</section>

					<section v-if="openRequests.length" class="kit-panel overflow-hidden" aria-label="Waiting for a decision">
						<h2 class="form-title px-4 pt-4 sm:px-5">Waiting for a decision</h2>
						<button v-for="request in openRequests.slice(0, 5)" :key="request.name" type="button" class="leave-row" @click="openRequest(request)"><span class="min-w-0 flex-1"><span class="block text-sm font-semibold text-ink">{{ request.type_label || request.type }}</span><span class="text-xs text-muted">{{ timeRequestDates(request) }}</span></span></button>
					</section>
				</aside>
			</div>
		</template>
	</div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import Icon from "../components/Icon.vue";
import MyLeaveBook from "../components/MyLeaveBook.vue";
import MyLeavePayout from "../components/MyLeavePayout.vue";
import PageHeader from "../components/PageHeader.vue";
import PersonMonth from "../components/PersonMonth.vue";
import TimeRequestDetail from "../components/TimeRequestDetail.vue";
import TimeRequestForm from "../components/TimeRequestForm.vue";
import PeopleCentre from "./PeopleCentre.vue";
import { extraPayText, paidByHour } from "../lib/dayPay.js";
import { call } from "../lib/frappe";
import { MY_DAY_KINDS, dayActions, monthSummary, myDayKind, requestsOn } from "../lib/myTime.js";
import { ownRunText } from "../lib/restRuns.js";
import { timeDate, timeRequestDates, timeRequestIcon, timeStatusTone } from "../lib/timeRequests.js";
import { durationLabel, hoursLabel, offsetMonth } from "../lib/workLogCalendar";

const route = useRoute(), router = useRouter();
const month = ref(null), workspace = ref(null), busy = ref(false), error = ref(""), notice = ref("");
const status = ref(""), dayPanel = ref(null), loggingOffDialog = ref(null);

const view = computed(() => (["requests", "guide"].includes(route.query.view) ? route.query.view : "calendar"));
const requests = computed(() => workspace.value?.requests || []);
const paidBalances = computed(() => (workspace.value?.leave_balances?.length ? workspace.value.leave_balances : [{ leave_type: "Privilege Leave", label: "Paid leave", balance: workspace.value?.paid_balance }]));
const openRequests = computed(() => requests.value.filter((row) => row.status === "Open"));
const tabs = computed(() => [
	{ id: "calendar", label: "Calendar" },
	{ id: "requests", label: openRequests.value.length ? `Requests (${openRequests.value.length})` : "Requests" },
	{ id: "guide", label: "Holidays and guide" },
]);
const setQuery = (changes) => router.replace({ query: { ...route.query, ...changes } });

// Calendar
const lastMonth = computed(() => offsetMonth(month.value.today.slice(0, 7), 12));
const fullDate = (date) => new Intl.DateTimeFormat("en-IN", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" }).format(new Date(date));
const number = (value) => Number(value || 0).toLocaleString("en-IN", { maximumFractionDigits: 3 });
const entries = computed(() => month.value.days.map((entry) => {
	const asked = requestsOn(requests.value, entry.date), kind = myDayKind(entry, asked), waiting = asked.find((row) => row.status === "Open");
	return {
		date: entry.date, kind, hours: entry.hours, requested: Boolean(waiting),
		label: [fullDate(entry.date), kind === "coming" ? "" : MY_DAY_KINDS[kind].label, entry.leave && kind !== "leave" ? entry.leave : "", entry.holiday, entry.hours != null ? `${hoursLabel(entry.hours)} hours logged` : "", waiting ? `${waiting.type} requested` : ""].filter(Boolean).join(", "),
	};
}));
const summaryText = computed(() => {
	if (month.value.month > month.value.today.slice(0, 7)) return "Choose a day to request leave or work from home.";
	const total = monthSummary(month.value.days), days = (count) => `${count} ${count === 1 ? "day" : "days"}`;
	return [`${durationLabel(total.hours)} logged this month`, total.toLog ? `${days(total.toLog)} to log` : "", total.waiting ? `${days(total.waiting)} waiting for review` : "", total.missing ? `${days(total.missing)} missed` : ""].filter(Boolean).join(" · ");
});
const day = computed(() => month.value?.days.find((entry) => entry.date === route.query.date && myDayKind(entry) !== "none"));
const dayRequests = computed(() => (day.value ? requestsOn(requests.value, day.value.date) : []));
const lateRequest = computed(() => dayRequests.value.find((row) => row.type === "Late Work Log" && row.status === "Open"));
const actions = computed(() => dayActions(day.value, month.value.today, dayRequests.value));
const logText = computed(() => day.value.log ? `${day.value.status} · ${durationLabel(day.value.hours)}`
	: day.value.logging_off ? "Work logging is off" : day.value.can_log ? "Not logged yet" : day.value.missing ? (lateRequest.value ? "Missed. Waiting for your manager." : day.value.can_ask_log ? "Missed. Ask your manager to reopen this day." : "Missed. Contact HR.") : "Not needed");

function chooseMonth(value) {
	if (value && value !== month.value.month && value <= lastMonth.value) setQuery({ month: value, date: undefined });
}
async function chooseDay(date) {
	await setQuery({ date });
	if (window.matchMedia("(max-width: 1023px)").matches) { await nextTick(); dayPanel.value?.focus(); }
}
const logLink = (query) => ({ path: "/work-logs", query: { ...query, date: day.value.date } });
function showLoggingOff() { if (!loggingOffDialog.value?.open) loggingOffDialog.value?.showModal(); }
function start(action) {
	if (action !== "log") ask(action);
	else if (day.value.logging_off) showLoggingOff();
	else router.push(logLink({ new: "1" }));
}

// Requests
const formKey = ref(0);
const asking = computed(() => Boolean(route.query.type || route.query.new));
async function ask(type, changes = {}) {
	const reopened = asking.value;
	notice.value = "";
	await setQuery({ type: type || undefined, new: type ? undefined : "1", request: undefined, ...changes });
	if (reopened) formKey.value++;
}
const closeForm = () => setQuery({ type: undefined, new: undefined });
const requestHoliday = (date) => ask("Optional Holiday", { date });
const STATUS_TONES = { Open: "text-warn", Approved: "text-ok", Rejected: "text-bad", Cancelled: "text-muted" };
const statusOptions = computed(() => [
	{ value: "", label: "All requests", tone: "text-navy-600", count: requests.value.length },
	...Object.entries(STATUS_TONES).map(([value, tone]) => ({ value, label: value, tone, count: requests.value.filter((row) => row.status === value).length })),
]);
const shownRequests = computed(() => requests.value.filter((row) => !status.value || row.status === status.value));
const selected = computed(() => (view.value === "requests" && requests.value.find((row) => row.name === route.query.request)) || null);
function openRequest(row) { notice.value = ""; status.value = ""; setQuery({ view: "requests", request: row.name, date: undefined, type: undefined, new: undefined }); }
function requestUpdated(row, message) {
	workspace.value.requests = requests.value.map((item) => (item.name === row.name ? row : item));
	notice.value = message;
}
async function requestSaved(row) {
	await reload();
	openRequest(row);
	if (!error.value) notice.value = row.parts > 1 ? `Sent for review as ${row.parts} requests, paid and unpaid.` : "Request saved and sent for review.";
}
async function requestDecided() {
	await setQuery({ request: undefined });
	await reload();
	if (!error.value) notice.value = "Request updated.";
}

let revision = 0;
async function loadMonth() {
	const current = ++revision;
	busy.value = true;
	try {
		const data = await call("volunteering.volunteering.my_time.get_my_month", { month: String(route.query.month || route.query.date || "").slice(0, 7) });
		if (current === revision) month.value = data;
	} catch (err) { if (current === revision) error.value = err.message; }
	finally { if (current === revision) busy.value = false; }
}
async function loadRequests() {
	try { workspace.value = await call("volunteering.volunteering.time_leave_portal.get_time_workspace", { view: "mine" }); }
	catch (err) { error.value = err.message; }
}
async function reload() { error.value = ""; await Promise.all([loadMonth(), loadRequests()]); }

// The work log editor sends people here when their logging is off, so they still see why.
watch(() => route.query.logging_off, async (off) => {
	if (!off) return;
	await nextTick();
	showLoggingOff();
	setQuery({ logging_off: undefined });
}, { immediate: true });
watch(() => route.query.month, (now, before) => { if (now !== before) { error.value = ""; loadMonth(); } });
reload();
</script>

<style scoped>
.logging-off-dialog { @apply w-[min(26rem,calc(100vw-2rem))] rounded-2xl border border-line bg-surface p-5 shadow-soft; }
.logging-off-dialog::backdrop { background: rgb(15 23 42 / 0.4); }
</style>
