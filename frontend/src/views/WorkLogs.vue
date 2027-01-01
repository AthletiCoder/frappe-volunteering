<template>
	<div class="work-log-page mx-auto max-w-5xl space-y-4 pb-4">
        <PageHeader :title="pageTitle" eyebrow="Time & leave">
            <template #actions><RouterLink :to="backToCalendar" class="btn-back">{{ listView === "team" ? "Team time" : "My time" }}</RouterLink></template>
        </PageHeader>
		<p v-if="error" role="alert" class="message-error">{{ error }}</p>
		<p v-if="message" role="status" class="message-success">{{ message }}</p>
		<p v-if="loading" role="status" class="text-muted">Loading work logs…</p>
		<template v-else-if="workspace">
            <template v-if="log">
                <div class="log-editor">
                    <div class="min-w-0 space-y-4">
                        <div class="log-dayhead">
                            <label class="log-date" :class="{ 'log-date--locked': !canChangeDate }">
                                <span class="log-date__tile" aria-hidden="true"><span class="log-date__month">{{ monthShort(form.date) }}</span><span class="log-date__day">{{ Number(String(form.date).slice(8, 10)) || "" }}</span></span>
                                <span class="min-w-0"><span class="block text-xs font-medium text-muted">{{ weekdayLabel(form.date) }}</span><span class="block text-base font-semibold text-ink">{{ dateLabel(form.date) }}</span><span v-if="canChangeDate" class="block text-xs text-navy-600">Change date</span></span>
                                <input v-model="form.date" type="date" aria-label="Work date" :min="workspace.can_override ? undefined : workspace.earliest_date" :max="workspace.today" :disabled="!canChangeDate" @change="switchDate" />
                            </label>
                            <div class="flex flex-wrap items-center gap-2">
                                <span :class="['status', statusClass(log.status)]"><span class="h-1.5 w-1.5 rounded-full bg-current"></span>{{ log.status }}</span>
                                <span v-if="log.is_wfh" class="chip bg-navy-50 text-navy-900"><Icon name="home" size="sm" />Work from home</span>
                            </div>
                            <h2 v-if="!log.is_own" class="w-full text-base font-semibold text-ink">{{ log.employee_name }}</h2>
                        </div>
                        <form ref="logForm" id="work-log-form" class="space-y-3" @submit.prevent="save(false)">
                            <section v-for="(item, index) in form.items" :key="item.key" class="activity-card">
                                <div class="flex items-center gap-3">
                                    <span class="activity-num" aria-hidden="true">{{ index + 1 }}</span>
                                    <h2 class="min-w-0 flex-1 truncate text-[15px] font-semibold text-ink">{{ log.can_edit ? 'Activity ' + (index + 1) : item.task_title }}</h2>
                                    <div v-if="log.can_edit" class="worklog-time-picker" :aria-label="'Time spent on activity ' + (index + 1)"><Icon name="clock" size="sm" class="ml-1.5 hidden text-muted sm:block" /><label><span class="sr-only">Hours</span><select aria-label="Hours" v-model.number="item.duration_hours" :disabled="busy" @change="changeDuration(item)"><option v-for="h in 25" :key="h - 1" :value="h - 1">{{ h - 1 }} h</option></select></label><label><span class="sr-only">Minutes</span><select aria-label="Minutes" v-model.number="item.duration_minutes" :disabled="busy || item.duration_hours === 24" @change="changeDuration(item)"><option v-for="m in 60" :key="m - 1" :value="m - 1">{{ m - 1 }} min</option></select></label></div>
                                    <strong v-else class="chip whitespace-nowrap bg-navy-50 text-navy-900"><Icon name="clock" size="sm" />{{ durationLabel(item.time_spent_hours) }}</strong>
                                    <button v-if="log.can_edit && form.items.length > 1" type="button" class="remove-activity" :disabled="busy" :aria-label="'Remove activity ' + (index + 1)" @click="form.items.splice(index, 1)"><Icon name="close" size="sm" /></button>
                                </div>
                                <div v-if="log.can_edit" class="mt-4 grid gap-3 sm:grid-cols-[minmax(0,1fr)_14rem]">
                                    <label class="field-label">Activity *<input v-model.trim="item.task_title" required maxlength="140" class="field-input" :disabled="busy" placeholder="What did you work on?" /></label>
                                    <div class="min-w-0"><label class="field-label" :for="'project-' + item.key">Project</label><select :id="'project-' + item.key" v-model="item.project" class="field-input" :disabled="busy"><option value="">General work</option><option v-if="item.project && !workspace.projects.some(p => p.name === item.project)" :value="item.project">{{ item.project_name || item.project }}</option><option v-for="project in workspace.projects" :key="project.name" :value="project.name">{{ project.project_name }}</option></select></div>
                                    <label class="field-label sm:col-span-2">Details *<textarea :value="workLogDetails(item.description, item.output_link)" @input="setDetails(item, $event.target.value)" required minlength="11" maxlength="4000" rows="3" class="field-input" :disabled="busy" placeholder="Describe the work and what was completed. Paste any links here." /></label>
                                </div>
                                <template v-else>
                                    <p class="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-ink-2">{{ workLogDetails(item.description, item.output_link) }}</p>
                                    <p class="mt-3"><span class="chip bg-soft text-ink-2"><Icon name="folder" size="sm" />{{ item.project_name || 'General work' }}</span></p>
                                </template>
                            </section>
                            <div v-if="!form.items.length" class="activity-card text-sm text-muted">No activities were recorded for this day.</div>
                            <label v-if="log.can_edit && workspace.can_override" class="field-label activity-card">HR exception reason <span class="font-normal text-muted">Required for late or on-behalf entries</span><textarea v-model="form.hr_exception_reason" minlength="10" maxlength="2000" rows="2" class="field-input"></textarea></label>
                            <div v-if="log.can_edit" class="grid gap-3" :class="!showNotes && !form.notes ? 'sm:grid-cols-[minmax(0,1fr)_auto]' : ''">
                                <button type="button" class="add-tile" :disabled="busy || form.items.length >= 100" @click="form.items.push(emptyItem())">+ Add activity</button>
                                <button v-if="!showNotes && !form.notes" type="button" class="add-tile add-tile--quiet" @click="showNotes = true">+ Add notes</button>
                            </div>
                            <label v-if="log.can_edit && (showNotes || form.notes)" class="field-label activity-card">Notes (optional)<textarea v-model.trim="form.notes" rows="2" maxlength="4000" class="field-input" :disabled="busy" placeholder="Anything your manager should know about the day" /></label>
                            <div v-else-if="form.notes" class="activity-card"><h2 class="text-sm font-semibold">Notes</h2><p class="mt-2 whitespace-pre-wrap text-sm text-ink-2">{{ form.notes }}</p></div>
                        </form>
                        <section v-if="log.can_review" class="activity-card space-y-3"><h2 class="font-semibold text-ink">Manager review</h2><label class="field-label">Private review notes<textarea v-model="remarks" maxlength="4000" rows="2" class="field-input" :disabled="busy" placeholder="Visible to managers and HR" /></label></section>
                        <section v-else-if="log.manager_remarks" class="activity-card"><h2 class="font-semibold text-ink">Private review notes</h2><p class="mt-3 whitespace-pre-wrap text-sm text-muted">{{ log.manager_remarks }}</p></section>
                        <section v-if="log.day_off" class="activity-card space-y-3" aria-labelledby="day-off-heading">
                            <h2 id="day-off-heading" class="font-semibold text-ink">Work on a {{ log.day_off.kind.toLowerCase() }}</h2>
                            <p v-if="paidByHour(log.day_off.state)" class="text-sm text-ink">Paid at the usual hourly rate, like any other day.</p>
                            <p v-else class="text-sm" :class="log.day_off.state === 'Declined' ? 'text-bad' : 'text-ink'">Double pay: {{ extraPayText(log.day_off.state) }}<template v-if="log.day_off.decided_by"> · {{ log.day_off.decided_by }}</template></p>
                            <p v-if="log.day_off.reason" class="whitespace-pre-wrap text-sm text-muted">{{ log.day_off.reason }}</p>
                            <p v-if="log.day_off.amount != null" class="text-sm text-muted">{{ log.day_off.kind === 'Weekly off' ? `Twice the hourly wage for ${durationLabel(log.total_hours)}` : 'Twice a full day’s wage' }}: <strong class="text-ink">{{ rupees(log.day_off.amount) }}</strong></p>
                            <template v-if="log.day_off.can_decide">
                                <label class="field-label">Reason <span class="font-normal text-muted">Required if you do not approve</span><textarea v-model.trim="payReason" maxlength="2000" rows="2" class="field-input" :disabled="busy" /></label>
                                <div class="flex flex-wrap justify-end gap-3">
                                    <button v-if="log.day_off.state !== 'Declined'" type="button" class="btn-secondary" :disabled="busy || payReason.length < 10" @click="decidePay('Declined')">Don’t approve</button>
                                    <button v-if="log.day_off.state !== 'Approved'" type="button" class="btn-primary" :disabled="busy" @click="decidePay('Approved')">Approve double pay</button>
                                </div>
                            </template>
                        </section>
                    </div>
                    <!-- Day summary: a side card on wide screens, a sticky action bar on phones. -->
                    <footer class="form-footer">
                        <div class="hidden lg:block">
                            <p class="eyebrow">Day total</p>
                            <p class="mt-1 font-display text-[2rem] font-semibold leading-none tabular-nums text-ink">{{ durationLabel(totalHours) }}</p>
                            <div class="mt-3 h-1.5 overflow-hidden rounded-full bg-soft" aria-hidden="true"><div class="h-full rounded-full bg-navy-900 transition-[width] duration-300" :style="{ width: Math.min(100, (totalHours / 8) * 100) + '%' }"></div></div>
                            <p class="mt-1.5 text-xs text-muted">Against an 8-hour day</p>
                        </div>
                        <p class="text-sm font-medium text-ink lg:mt-4 lg:border-t lg:border-line lg:pt-4">{{ form.items.length }} {{ form.items.length === 1 ? 'activity' : 'activities' }} · {{ durationLabel(totalHours) }}</p>
                        <div v-if="log.can_edit" class="mt-2 flex gap-3 lg:mt-3 lg:flex-col-reverse"><button type="submit" form="work-log-form" class="btn-secondary min-h-11 flex-1" :disabled="busy">Save draft</button><button type="button" class="btn-primary min-h-11 flex-1" :disabled="busy" @click="submitForm">{{ busy ? 'Saving…' : 'Submit log' }}</button></div>
                        <button v-else-if="log.can_review" class="btn-primary mt-2 min-h-11 w-full" :disabled="busy" @click="review">Mark as reviewed</button>
                        <p v-if="log.can_edit" class="mt-3 hidden text-xs leading-relaxed text-muted lg:block">Drafts stay private. Submitting sends the log to your manager and updates your attendance.</p>
                    </footer>
                </div>
            </template>
		</template>
	</div>
</template>

<script setup>
import { uid } from "../lib/uid";
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue";
import { RouterLink, onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from "vue-router";
import PageHeader from "../components/PageHeader.vue";
import Icon from "../components/Icon.vue";
import { call } from "../lib/frappe";
import { extraPayText, paidByHour } from "../lib/dayPay.js";
import { hoursLabel, durationMinutes, durationHours, durationLabel, workLogDetails } from "../lib/workLogCalendar";

const API = "volunteering.volunteering.work_log_portal.";
const route = useRoute(), router = useRouter();
const workspace = ref(null), loading = ref(true), busy = ref(false), error = ref(""), message = ref("");
const form = reactive({ date: "", notes: "", items: [] });
const logForm = ref(null), showNotes = ref(false);
const remarks = ref(""), original = ref("");
const log = computed(() => workspace.value?.log);
const pageTitle = computed(() => (log.value && !log.value.is_own) ? "Team work log" : "My work log");
const listView = computed(() => route.query.view === "team" ? "team" : "mine");
const canChangeDate = computed(() => log.value?.can_edit && !log.value.name && !busy.value && listView.value === "mine");
// Back returns to the day the log was opened from.
const backToCalendar = computed(() => {
    if (listView.value === "mine") {
        const date = String(form.date || route.query.date || "");
        return { path: "/my-time", query: date ? { month: date.slice(0, 7), date } : {} };
    }
    const from = String(route.query.return || "");
    return /^\/team-time(\?|$)/.test(from) ? from : { path: "/team-time", query: { view: "month", month: route.query.month, employee: route.query.employee } };
});
const totalHours = computed(() => Number(form.items.reduce((sum, item) => sum + (Number(item.time_spent_hours) || 0), 0).toFixed(6)));
const snapshot = () => JSON.stringify(form);
const dirty = computed(() => (log.value?.can_edit && original.value && snapshot() !== original.value)
    || (log.value?.can_review && remarks.value !== (log.value.manager_remarks || "")));
const emptyItem = () => ({ key: uid(), task_title: "", project: "", description: "", time_spent_hours: "", duration_hours: 0, duration_minutes: 0, output_link: "" });
const dateLabel = value => new Date(String(value).slice(0, 10) + "T12:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
const monthShort = value => value ? new Date(String(value).slice(0, 10) + "T12:00:00").toLocaleDateString("en-IN", { month: "short" }) : "";
const weekdayLabel = value => value ? new Date(String(value).slice(0, 10) + "T12:00:00").toLocaleDateString("en-IN", { weekday: "long" }) : "";
const statusClass = status => ({ Draft: "bg-warn-soft text-warn", Submitted: "bg-navy-50 text-navy-900", Reviewed: "bg-ok-soft text-ok", Cancelled: "bg-bad-soft text-bad" })[status] || "bg-soft text-muted";
function apply(data) {
    workspace.value = data;
    if (data.log) {
        form.date = String(data.log.date).slice(0, 10); form.notes = data.log.notes || ""; form.hr_exception_reason = "";
        form.items = data.log.items.map(item => ({ ...emptyItem(), ...item, duration_hours: Math.floor(durationMinutes(item.time_spent_hours) / 60), duration_minutes: durationMinutes(item.time_spent_hours) % 60 }));
        showNotes.value = false;
        remarks.value = data.log.manager_remarks || ""; original.value = snapshot();
    }
}
let revision = 0;
async function load() {
    const current = ++revision;
    loading.value = !workspace.value; busy.value = true; error.value = ""; message.value = "";
    try {
        const data = await call(API + "get_work_log", { name: route.query.log || "", date: route.query.date || "", employee: route.query.employee || "" });
        if (current !== revision) return;
        // My time explains that logging is off, next to the person's calendar.
        if (data.logging_off) { await router.replace({ path: "/my-time", query: { date: route.query.date, logging_off: "1" } }); return; }
        apply(data);
    } catch (e) { if (current === revision) error.value = e.message; }
    finally { if (current === revision) { loading.value = false; busy.value = false; } }
}
function setDetails(item, value) {
    item.description = value; item.output_link = "";
}
function changeDuration(item) {
    if (item.duration_hours === 24) item.duration_minutes = 0;
    item.time_spent_hours = durationHours(item.duration_hours, item.duration_minutes);
}
function switchDate() {
    const date = form.date;
    if (dirty.value && form.items.some(item => item.task_title || item.description || item.time_spent_hours) && !window.confirm("Discard the unsaved work items and open the selected date?")) { form.date = log.value.date; return; }
    original.value = snapshot();
    router.replace({ path: "/work-logs", query: { new: "1", date, view: "mine", month: date.slice(0, 7) } });
}
async function save(submit) {
    if (busy.value) return;
    busy.value = true; error.value = ""; message.value = "";
    try {
        const data = await call(API + "save_work_log", { details: { name: log.value.name || "", modified: log.value.modified || "", date: form.date, employee: log.value.employee, hr_exception_reason: form.hr_exception_reason, notes: form.notes, items: form.items.map(({ key, project_name, duration_hours, duration_minutes, ...item }) => item) }, submit: Number(submit) });
        apply(data); message.value = submit ? "Work log submitted." : "Draft saved.";
    } catch (e) { error.value = e.message; }
    finally { busy.value = false; }
}
function submitForm() {
    if (!logForm.value?.reportValidity()) return;
    if (form.items.some(item => !(Number(item.time_spent_hours) > 0))) { error.value = "Set the time spent on each activity."; return; }
    if (totalHours.value <= 0 || totalHours.value > 24) { error.value = "Total hours must be greater than zero and at most 24."; return; }
    if (window.confirm("Submit this work log? Submitted logs are available for manager review and update attendance.")) save(true);
}
const payReason = ref("");
const rupees = value => Number(value || 0).toLocaleString("en-IN", { style: "currency", currency: "INR" });
async function decidePay(decision) {
    busy.value = true; error.value = ""; message.value = "";
    try {
        apply(await call("volunteering.volunteering.day_off_pay.decide_day_off_pay", { name: log.value.name, expected_modified: log.value.modified, decision, reason: payReason.value }));
        payReason.value = ""; message.value = decision === "Approved" ? "Double pay approved. It is added to that month’s salary slip." : "Double pay not approved.";
    } catch (e) { error.value = e.message; }
    finally { busy.value = false; }
}
async function review() {
    busy.value = true; error.value = "";
    try { apply(await call(API + "review_work_log", { name: log.value.name, expected_modified: log.value.modified, remarks: remarks.value })); message.value = "Work log reviewed."; }
    catch (e) { error.value = e.message; }
    finally { busy.value = false; }
}
function confirmLeave() { return !dirty.value || window.confirm("Discard unsaved work log changes?"); }
onBeforeRouteLeave(confirmLeave);
onBeforeRouteUpdate(confirmLeave);
const beforeUnload = event => { if (dirty.value) { event.preventDefault(); event.returnValue = ""; } };
window.addEventListener("beforeunload", beforeUnload);
onBeforeUnmount(() => { revision++; window.removeEventListener("beforeunload", beforeUnload); });
watch(() => route.fullPath, load, { immediate: true });
</script>

<style scoped>
.card { @apply rounded-2xl border border-line bg-surface p-5 shadow-soft sm:p-6; }
.work-log-page { min-height: calc(100dvh - 10rem); display: flex; flex-direction: column; }
@media (max-width: 420px) { .card { padding: 16px; } }
.label { @apply block text-sm font-medium text-ink; }
.input { @apply mt-2 block w-full rounded-xl border border-line bg-surface px-3 py-3 text-ink outline-none focus:border-accent disabled:bg-soft; }
.status { @apply rounded-full px-3 py-1 text-xs font-medium; }
</style>

<style scoped>
.activity-card { @apply rounded-2xl border border-line bg-surface p-4 sm:p-5; box-shadow: var(--shadow-soft); }
.activity-num { @apply flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-navy-900 text-xs font-semibold text-white; }
.worklog-time-picker { @apply flex shrink-0 items-center gap-0.5 rounded-xl border border-line-strong bg-surface p-0.5; }
.worklog-time-picker select { @apply rounded-lg border-0 bg-transparent py-1.5 pl-2 text-sm font-semibold text-ink shadow-none; min-width: 0; }
.worklog-time-picker select:focus { box-shadow: var(--ring); }
.worklog-time-picker label select { padding: 0.375rem 0.25rem 0.375rem 0.5rem; }
.worklog-time-picker label select::picker-icon { width: 0.875rem; padding-left: 0.25rem; }
.remove-activity { @apply flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-muted transition-colors hover:bg-bad-soft hover:text-bad; }
.add-tile { @apply flex min-h-[3rem] w-full items-center justify-center rounded-2xl border-[1.5px] border-dashed border-line-strong px-5 text-sm font-semibold text-navy-600 transition-colors hover:border-navy-600 hover:bg-navy-50 hover:text-navy-900 disabled:opacity-50; }
.add-tile--quiet { @apply text-muted; }
.log-editor { display: grid; gap: 1rem; align-items: start; }
@media (min-width: 1024px) { .log-editor { grid-template-columns: minmax(0, 1fr) 18rem; gap: 1.5rem; } }
.log-dayhead { @apply flex flex-wrap items-center justify-between gap-3; }
.log-date { @apply relative flex items-center gap-3 rounded-2xl border border-line bg-surface py-2 pl-2 pr-5 transition-colors; box-shadow: var(--shadow-soft); cursor: pointer; }
.log-date:not(.log-date--locked):hover { @apply border-navy-200; }
.log-date--locked { cursor: default; }
.log-date input { position: absolute; inset: 0; opacity: 0; width: 100%; cursor: inherit; }
.log-date__tile { @apply flex h-12 w-12 shrink-0 flex-col items-center justify-center overflow-hidden rounded-xl bg-navy-900 text-white; }
.log-date__month { @apply text-[10px] font-semibold uppercase tracking-wider text-white/70; }
.log-date__day { @apply font-display text-lg font-semibold leading-none; }
.status { @apply inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold; }
.form-footer { @apply sticky bottom-0 z-10 !mt-auto -mx-4 border-t border-line bg-surface px-4 py-3; padding-bottom: max(12px, env(safe-area-inset-bottom)); }
@media (min-width: 640px) { .form-footer { @apply mx-0 rounded-2xl border px-5; } }
@media (min-width: 1024px) { .form-footer { position: sticky; top: 5.5rem; bottom: auto; margin-top: 0 !important; padding: 1.25rem; box-shadow: var(--shadow-soft); } }
.text-ink-2 { color: var(--ink-2); }
</style>
