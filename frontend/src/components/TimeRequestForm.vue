<template>
  <div>
    <dialog ref="leaveOffDialog" class="leave-off-dialog" role="alertdialog" aria-labelledby="leave-off-title" aria-describedby="leave-off-text" @close="leaveOffClosed">
      <h2 id="leave-off-title" class="text-base font-semibold text-ink">Leave is not enabled</h2>
      <p id="leave-off-text" class="mt-2 text-sm text-muted">{{ workspace.leave_off_message }}</p>
      <form method="dialog" class="mt-4 flex justify-end"><button class="btn-primary" autofocus>OK</button></form>
    </dialog>
    <dialog ref="splitDialog" class="leave-off-dialog" aria-labelledby="split-title" aria-describedby="split-text">
      <template v-if="split">
        <h2 id="split-title" class="text-base font-semibold text-ink">{{ noneCovered ? 'No paid leave for these days' : 'Not enough paid leave' }}</h2>
        <p id="split-text" class="mt-2 text-sm text-muted">{{ noneCovered ? `The ${split.labels[form.type]} balance does not cover these days. The request would be unpaid.` : `The ${split.labels[form.type]} balance covers part of this request. The rest would be unpaid.` }}</p>
        <ul class="mt-3 divide-y divide-line border-y border-line text-sm">
          <li v-for="part in split.split" :key="part.from_date" class="flex justify-between gap-3 py-2"><span class="text-ink">{{ splitDates(part) }}</span><strong class="shrink-0 text-ink">{{ part.days }} {{ part.days === 1 ? 'day' : 'days' }} {{ part.type === form.type ? 'paid' : 'unpaid' }}</strong></li>
        </ul>
        <p v-if="split.other_covers" class="mt-3 text-sm text-muted">The {{ split.labels[split.other_covers] }} balance covers all of these days. Go back and choose it to stay fully paid.</p>
      </template>
      <div class="mt-4 flex flex-wrap justify-end gap-3"><button type="button" class="btn-secondary" autofocus @click="splitDialog.close()">Go back</button><button type="button" class="btn-primary" :disabled="busy" @click="sendSplit">{{ noneCovered ? 'Send as unpaid' : 'Send both parts' }}</button></div>
    </dialog>
    <dialog ref="runDialog" class="leave-off-dialog" aria-labelledby="run-title" aria-describedby="run-text">
      <h2 id="run-title" class="text-base font-semibold text-ink">No full day off for {{ longRun?.days }} days</h2>
      <p id="run-text" class="mt-2 text-sm text-muted">{{ longRun ? requestRunText(longRun) : '' }} You can still send the request, and plan a rest day before then.</p>
      <div class="mt-4 flex flex-wrap justify-end gap-3"><button type="button" class="btn-secondary" autofocus @click="runDialog.close()">Go back</button><button type="button" class="btn-primary" :disabled="busy" @click="sendAnyway">Send request</button></div>
    </dialog>
    <section v-if="open" ref="card" class="form-card request-card space-y-4" aria-labelledby="request-form-title">
      <div class="flex items-center justify-between gap-3"><h2 id="request-form-title" class="form-title">{{ onBehalf ? 'Request for an employee' : 'New request' }}</h2><button type="button" class="request-close" aria-label="Close form" :disabled="busy" @click="emit('close')">×</button></div>
          <form @submit.prevent="submit" class="request-form space-y-4">
            <div class="form-grid">
              <label v-if="onBehalf" class="field-label">Employee<select v-model="form.employee" required aria-label="Employee" class="field-input"><option value="">Choose employee</option><option v-for="person in others" :key="person.name" :value="person.name">{{ person.employee_name }}</option></select></label>
              <label class="field-label">Request type<select aria-label="Request type" v-model="form.type" class="field-input" @change="typeChanged"><option v-for="type in requestTypes" :key="type" :value="type">{{ workspace.type_labels?.[type] || type }}</option></select></label>
              <label v-if="timeLeaveHasCategory(form.type)" class="field-label">Leave category<select aria-label="Leave category" v-model="form.category" class="field-input"><option>Normal</option><option>Emergency</option><option v-if="workspace.special_effective_from">Medical</option></select></label>
              <div class="request-date-row">
                <label class="field-label">{{ form.type === 'Weekly Off Swap' ? 'Usual off to work on' : form.type === 'Compensatory Credit' ? 'Day worked' : form.type === LATE_LOG ? 'Day you missed' : 'From date' }}<input v-model="form.from_date" type="date" required class="field-input" /></label>
                <label v-if="!SINGLE_DAY.includes(form.type)" class="field-label">{{ form.type === 'Weekly Off Swap' ? 'Alternative day off' : 'To date' }}<input v-model="form.to_date" type="date" required class="field-input" /></label>
              </div>
              <label v-if="form.type === 'Attendance Correction'" class="field-label">Correct attendance to<select v-model="form.requested_status" class="field-input"><option v-for="status in attendanceStatuses" :key="status">{{ status }}</option></select></label>
              <label v-if="isLeave && !['Maternity Leave','Paternity Leave','Optional Holiday'].includes(form.type)" class="flex gap-2 items-center text-sm"><input v-model="form.half_day" type="checkbox" /> Include a half day</label>
              <label v-if="timeLeaveHasCategory(form.type) && form.half_day" class="field-label">Half-day date<input v-model="form.half_day_date" type="date" required class="field-input" /></label>
              <label v-if="timeLeaveHasCategory(form.type) && form.category === 'Medical'" class="field-label">Manager informed on<input v-model="form.manager_notified_on" type="date" :max="workspace.today" required class="field-input" /></label>
              <label v-if="['Maternity Leave','Paternity Leave'].includes(form.type)" class="field-label">Expected or actual childbirth date<input v-model="form.childbirth_date" type="date" required class="field-input" /></label>
              <label v-if="form.type === 'Maternity Leave'" class="field-label">Parental leave case<select aria-label="Parental leave case" v-model="form.parental_case" class="field-input"><option>Birth</option><option>Two or more surviving children</option><option>Adoption or commissioning</option></select></label>
              <div v-if="isLeave && (form.category === 'Medical' || ['Maternity Leave','Paternity Leave'].includes(form.type))" class="sm:col-span-2 space-y-2"><label class="field-label">Private supporting certificate<input type="file" accept=".pdf,.png,.jpg,.jpeg" :disabled="busy" class="field-input" @change="selectCertificate($event,false)" /></label><a v-if="form.certificate_url" :href="form.certificate_url" target="_blank" class="text-sm text-accent underline">View uploaded certificate</a><p class="text-xs text-muted">PDF, PNG or JPEG, up to 5 MB. Medical certificates are required before approval for more than two consecutive days. HR verifies parental eligibility separately.</p></div>
              <label class="field-label sm:col-span-2">Reason<textarea v-model.trim="form.reason" minlength="10" maxlength="2000" rows="3" required class="field-input" :placeholder="form.type === LATE_LOG ? 'Why was this day not logged in time?' : 'Explain the request so your manager can decide.'"></textarea></label>
            </div>
            <p v-if="['Maternity Leave','Paternity Leave','Optional Holiday'].includes(form.type) || form.category === 'Medical'" class="text-sm text-muted">Revised entitlement rules apply to dates from {{workspace.special_effective_from}}.</p>
            <p v-if="form.type === LATE_LOG" class="text-sm text-muted">Your manager decides and HR is notified. Once it is approved, you can fill in the work log for this day.</p>
            <p v-if="form.type === 'Compensatory Credit' && form.from_date >= '2027-01-01'" class="text-sm text-muted">Working your weekly off, even for a short time, earns one full paid rest day. Take it within 7 days before or after. You can ask up to a week ahead if you know you will work. Work on a paid holiday earns one to use within {{ workspace.policy?.comp_valid_months }} months. Once this is approved, request Compensatory Leave for the day you want off.</p>
            <p v-else-if="form.type === 'Compensatory Credit'" class="text-sm text-muted">The server checks your submitted work log. {{ workspace.policy?.comp_hours ? `At least ${workspace.policy.comp_hours} hours earns one day; shorter work goes to HR.` : 'Any submitted hours earn one day.' }} Credit expires after {{ workspace.policy?.comp_valid_months }} month(s).</p>
            <label v-if="onBehalf" class="field-label">HR exception reason<textarea v-model.trim="form.hr_exception_reason" rows="2" minlength="10" maxlength="2000" required class="field-input" placeholder="Why you are submitting this for the employee."></textarea></label>
            <details v-else-if="workspace.can_override" class="rounded-xl border border-line p-4"><summary class="font-medium text-ink cursor-pointer">HR exception</summary><label class="field-label mt-3">Exception reason<textarea v-model.trim="form.hr_exception_reason" rows="2" minlength="10" maxlength="2000" class="field-input" placeholder="Required for late requests."></textarea></label></details>
            <div class="flex items-center justify-end gap-3"><button type="button" class="btn-secondary" :disabled="busy" @click="emit('close')">Cancel</button><button class="btn-primary" :disabled="busy">{{ busy ? 'Saving request…' : 'Submit request' }}</button></div>
          </form>
    </section>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue';
import { call } from '../lib/frappe';
import { timeLeaveCategory, timeLeaveHasCategory } from '../lib/timeLeaveForm.js';
import { requestRunText } from '../lib/restRuns.js';
import { timeDate, uploadCertificate } from '../lib/timeRequests.js';

// One request for leave, work from home, a day-off swap or an attendance fix.
// People ask for themselves in My time; HR Managers ask for someone else in Team time.
const props = defineProps({ workspace: { type: Object, required: true }, type: { type: String, default: '' }, date: { type: String, default: '' }, onBehalf: Boolean });
const busy = defineModel('busy', { type: Boolean, default: false });
const emit = defineEmits(['close', 'saved', 'error']);
const attendanceStatuses = ['Present', 'Half Day', 'Absent', 'Holiday', 'Work From Home'];
const LEAVE = ['Privilege Leave', 'Casual Leave', 'Compensatory Leave', 'Leave Without Pay', 'Maternity Leave', 'Paternity Leave', 'Optional Holiday'];
const LATE_LOG = 'Late Work Log';
const SINGLE_DAY = ['Compensatory Credit', 'Attendance Correction', LATE_LOG];
const form = reactive({}), open = ref(false), card = ref(null), leaveOffDialog = ref(null);
const splitDialog = ref(null), split = ref(null), runDialog = ref(null), longRun = ref(null);
const noneCovered = computed(() => !split.value?.split.some((part) => part.type === form.type));
const splitDates = (part) => part.from_date === part.to_date ? timeDate(part.from_date) : `${timeDate(part.from_date)} – ${timeDate(part.to_date)}`;
// HR adds a late log for someone directly, so only the person themselves can ask for one.
const ownLateLog = computed(() => (!props.onBehalf && props.workspace.late_log_type) || '');
const requestTypes = computed(() => [
  ...(props.onBehalf || props.workspace.eligible ? props.workspace.request_types || [] : []),
  ...(ownLateLog.value ? [ownLateLog.value] : []),
]);
const others = computed(() => (props.workspace.people || []).filter((person) => person.name !== props.workspace.employee?.name));
const isLeave = computed(() => LEAVE.includes(form.type));
const requestKey = Array.from(crypto.getRandomValues(new Uint8Array(16)), (x) => x.toString(16).padStart(2, '0')).join('');
let lastType = '';

// HR can turn leave off per employee; their own leave requests then explain why instead of opening.
const leaveBlocked = (type) => !props.onBehalf && props.workspace.leave_applicable === false && (props.workspace.leave_request_types || []).includes(type);
function showLeaveOff() { if (!leaveOffDialog.value?.open) leaveOffDialog.value?.showModal(); }
function leaveOffClosed() { if (!open.value) emit('close'); }

onMounted(async () => {
  const { workspace } = props, asked = requestTypes.value.includes(props.type) ? props.type : '';
  const type = asked || requestTypes.value.find((choice) => !leaveBlocked(choice));
  if (!type || leaveBlocked(type)) { showLeaveOff(); return; }
  if (props.onBehalf ? !workspace.can_override : !workspace.eligible && !ownLateLog.value) { emit('close'); return; }
  const day = props.date || workspace.today;
  lastType = type;
  Object.assign(form, { type, employee: props.onBehalf ? '' : workspace.employee.name, category: 'Normal', from_date: day, to_date: day, half_day: false, half_day_date: day, reason: '', requested_status: 'Present', hr_exception_reason: '', manager_notified_on: workspace.today, childbirth_date: '', parental_case: 'Birth', certificate_url: '' });
  open.value = true;
  await nextTick();
  card.value?.scrollIntoView({ block: 'nearest' });
  card.value?.querySelector('select')?.focus({ preventScroll: true });
});
function typeChanged() {
  if (leaveBlocked(form.type)) { form.type = lastType; showLeaveOff(); return; }
  lastType = form.type;
  form.category = timeLeaveCategory(form.type, form.category);
  if (!timeLeaveHasCategory(form.type)) form.half_day = false;
  if (SINGLE_DAY.includes(form.type)) form.to_date = form.from_date;
}
async function operation(fn) {
  if (busy.value) return;
  busy.value = true; emit('error', '');
  try { await fn(); }
  catch (err) { emit('error', err.message); }
  finally { busy.value = false; }
}
const sendSplit = () => { splitDialog.value.close(); return submit(split.value.split); };
const sendAnyway = () => { runDialog.value.close(); return submit(null, true); };
async function submit(parts, warned = false) {
  let saved;
  await operation(async () => {
    const details = { ...form };
    if (SINGLE_DAY.includes(details.type)) details.to_date = details.from_date;
    if (Array.isArray(parts)) details.split = parts;
    else if (['Privilege Leave', 'Casual Leave'].includes(details.type)) {
      // Days the balance does not cover can only be unpaid, and only if the person agrees.
      split.value = await call('volunteering.volunteering.time_leave_portal.check_leave_balance', { details });
      if (split.value.split) { splitDialog.value.showModal(); return; }
    }
    if (!warned && ['Weekly Off Swap', 'Compensatory Credit'].includes(details.type)) {
      longRun.value = (await call('volunteering.volunteering.rest_runs.check_working_days', { details })).run;
      if (longRun.value) { runDialog.value.showModal(); return; }
    }
    saved = await call('volunteering.volunteering.time_leave_portal.submit_time_request', { details, request_key: requestKey });
  });
  if (saved) emit('saved', saved);
}
async function selectCertificate(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  await operation(async () => { form.certificate_url = (await uploadCertificate(file)).file_url; });
  event.target.value = '';
}
</script>

<style scoped>
.leave-off-dialog { @apply w-[min(26rem,calc(100vw-2rem))] rounded-2xl border border-line bg-surface p-5 shadow-soft; }
.leave-off-dialog::backdrop { background: rgb(15 23 42 / 0.4); }

.form-card { display: block; min-width: 0; padding: 1.5rem; border: 1px solid var(--line); border-radius: 1.15rem; background: var(--surface); box-shadow: var(--shadow-soft); }
.form-title { margin: 0; color: var(--ink); font-size: 1.15rem; font-weight: 700; line-height: 1.4; }
.form-grid { background: transparent; border: 0; padding: 0; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1.25rem; min-width: 0; }
.request-card { padding: 1.1rem 1.25rem; }
.request-form .form-grid { gap: .85rem 1rem; }
.request-form .field-input { min-height: 2.6rem; margin-top: .3rem; padding: .5rem .7rem; }
.request-form textarea.field-input { min-height: 5rem; }
.request-date-row { grid-column: 1 / -1; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .75rem; }
.request-close { display: grid; place-items: center; min-width: 2.75rem; min-height: 2.75rem; border-radius: .65rem; color: var(--muted); font-size: 1.5rem; }
.request-close:hover { background: var(--soft); color: var(--ink); }
.field-label { background: transparent; border: 0; padding: 0; border-radius: 0; display: flex; flex-direction: column; min-width: 0; color: var(--ink); font-size: .875rem; font-weight: 600; line-height: 1.5; }
.field-input { display: block; width: 100%; min-width: 0; min-height: 2.9rem; margin-top: .45rem; padding: .7rem .85rem; border: 1px solid var(--line); border-radius: .7rem; background: var(--surface); color: var(--ink); font-size: .925rem; font-weight: 400; line-height: 1.45; }
input[type=checkbox] { width: 1.05rem; height: 1.05rem; flex: none; accent-color: var(--accent); }
@media (max-width: 640px) {
  .form-card { padding: 1.1rem; border-radius: 1rem; }
  .form-grid { grid-template-columns: minmax(0, 1fr); gap: 1rem; }
  .field-input { font-size: 1rem; }
  .btn-primary, .btn-secondary { min-height: 2.7rem; }
}
@media (max-width: 360px) { .request-date-row { grid-template-columns: minmax(0, 1fr); } }
</style>
