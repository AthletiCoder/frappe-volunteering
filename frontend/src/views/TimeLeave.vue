<template>
  <div class="max-w-6xl mx-auto space-y-5">
    <PageHeader title="Time and leave" subtitle="Your leave, weekly offs and attendance requests." eyebrow="People">
      <template #actions>
        <button v-if="(workspace.eligible || workspace.can_override) && tab !== 'policy'" class="btn-primary" @click="newRequest()">New request</button>
      </template>
    </PageHeader>
    <p v-if="error" role="alert" class="message-error">{{ error }}</p><p v-if="notice" role="status" class="message-success">{{ notice }}</p>
    <dialog ref="leaveOffDialog" class="leave-off-dialog" role="alertdialog" aria-labelledby="leave-off-title" aria-describedby="leave-off-text">
      <h2 id="leave-off-title" class="text-base font-semibold text-ink">Leave is not enabled</h2>
      <p id="leave-off-text" class="mt-2 text-sm text-muted">{{ leaveOffMessage }}</p>
      <form method="dialog" class="mt-4 flex justify-end"><button class="btn-primary" autofocus>OK</button></form>
    </dialog>
    <div class="segmented" role="tablist" aria-label="Time and leave views">
      <button v-for="item in tabs" :key="item.id" role="tab" :aria-selected="tab === item.id" :class="tab === item.id ? 'btn-primary' : 'btn-secondary'" @click="changeTab(item.id)">{{ item.label }}</button>
    </div>
    <p v-if="loading" role="status" class="text-muted">Loading time and leave…</p>
    <template v-else>
      <PeopleCentre v-if="tab === 'resources'" @request-holiday="requestHoliday" />
      <template v-else-if="tab !== 'policy'">
        <p v-if="tab === 'mine' && workspace.leave_applicable === false" role="status" class="form-card text-sm text-muted">{{ leaveOffMessage }}</p>
        <div v-else-if="tab === 'mine'" class="grid grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4">
          <section class="form-card !p-4 sm:!p-5"><p class="text-[13px] text-muted">Paid leave remaining</p><p class="mt-1.5 font-display text-2xl font-semibold tabular-nums text-ink sm:text-3xl">{{ number(workspace.paid_balance) }} <span class="text-sm font-normal">days</span></p></section>
          <section class="form-card !p-4 sm:!p-5"><p class="text-[13px] text-muted">Compensatory leave remaining</p><p class="mt-1.5 font-display text-2xl font-semibold tabular-nums text-navy-900 sm:text-3xl">{{ number(workspace.comp_balance) }} <span class="text-sm font-normal">days</span></p></section>
          <section class="form-card col-span-2 !p-4 sm:col-span-1 sm:!p-5"><p class="text-[13px] text-muted">Leave year</p><p class="mt-1.5 font-semibold text-ink">{{ timeDate(workspace.leave_year?.[0]) }} – {{ timeDate(workspace.leave_year?.[1]) }}</p><p class="text-xs text-muted mt-2">{{ workspace.policy?.monthly_leave }} days earned each month</p></section>
        </div>
        <p v-if="workspace.legacy_allocation && tab === 'mine'" class="form-card text-sm">Your existing allocation keeps its original year and accrual schedule. HR can verify its balance and adopt the calendar-year policy without granting it twice.</p>
        <section v-if="editing" class="form-card request-card space-y-4">
          <div class="flex items-center justify-between gap-3"><h2 class="form-title">New request</h2><button type="button" class="request-close" aria-label="Close form" :disabled="busy" @click="editing = false">×</button></div>
          <form @submit.prevent="submit" class="request-form space-y-4">
            <div class="form-grid">
              <label v-if="workspace.can_override" class="field-label">Employee<select v-model="form.employee" required aria-label="Employee" class="field-input"><option v-if="workspace.employee" :value="workspace.employee.name">Myself</option><option v-else value="">Choose employee</option><option v-for="person in workspace.people" :key="person.name" :value="person.name">{{ person.employee_name }}</option></select></label>
              <label class="field-label">Request type<select aria-label="Request type" v-model="form.type" class="field-input" @change="typeChanged"><option v-for="type in requestTypes" :key="type">{{ type }}</option></select></label>
              <label v-if="timeLeaveHasCategory(form.type)" class="field-label">Leave category<select aria-label="Leave category" v-model="form.category" class="field-input"><option>Normal</option><option>Emergency</option><option v-if="workspace.special_effective_from">Medical</option></select></label>
              <div class="request-date-row">
                <label class="field-label">{{ form.type === 'Weekly Off Swap' ? 'Usual off to work on' : form.type === 'Compensatory Credit' ? 'Day worked' : 'From date' }}<input v-model="form.from_date" type="date" required class="field-input" /></label>
                <label v-if="form.type !== 'Compensatory Credit' && form.type !== 'Attendance Correction'" class="field-label">{{ form.type === 'Weekly Off Swap' ? 'Alternative day off' : 'To date' }}<input v-model="form.to_date" type="date" required class="field-input" /></label>
              </div>
              <label v-if="form.type === 'Attendance Correction'" class="field-label">Correct attendance to<select v-model="form.requested_status" class="field-input"><option v-for="status in attendanceStatuses" :key="status">{{ status }}</option></select></label>
              <label v-if="isLeave && !['Maternity Leave','Paternity Leave','Optional Holiday'].includes(form.type)" class="flex gap-2 items-center text-sm"><input v-model="form.half_day" type="checkbox" /> Include a half day</label>
              <label v-if="timeLeaveHasCategory(form.type) && form.half_day" class="field-label">Half-day date<input v-model="form.half_day_date" type="date" required class="field-input" /></label>
              <label v-if="timeLeaveHasCategory(form.type) && form.category === 'Medical'" class="field-label">Manager informed on<input v-model="form.manager_notified_on" type="date" :max="workspace.today" required class="field-input" /></label>
              <label v-if="['Maternity Leave','Paternity Leave'].includes(form.type)" class="field-label">Expected or actual childbirth date<input v-model="form.childbirth_date" type="date" required class="field-input" /></label>
              <label v-if="form.type === 'Maternity Leave'" class="field-label">Parental leave case<select aria-label="Parental leave case" v-model="form.parental_case" class="field-input"><option>Birth</option><option>Two or more surviving children</option><option>Adoption or commissioning</option></select></label>
              <div v-if="isLeave && (form.category === 'Medical' || ['Maternity Leave','Paternity Leave'].includes(form.type))" class="sm:col-span-2 space-y-2"><label class="field-label">Private supporting certificate<input type="file" accept=".pdf,.png,.jpg,.jpeg" :disabled="busy" class="field-input" @change="selectCertificate($event,false)" /></label><a v-if="form.certificate_url" :href="form.certificate_url" target="_blank" class="text-sm text-accent underline">View uploaded certificate</a><p class="text-xs text-muted">PDF, PNG or JPEG, up to 5 MB. Medical certificates are required before approval for more than two consecutive days. HR verifies parental eligibility separately.</p></div>
              <label class="field-label sm:col-span-2">Reason<textarea v-model.trim="form.reason" minlength="10" maxlength="2000" rows="3" required class="field-input" placeholder="Explain the request so your manager can decide."></textarea></label>
            </div>
            <p v-if="['Maternity Leave','Paternity Leave','Optional Holiday'].includes(form.type) || form.category === 'Medical'" class="text-sm text-muted">Revised entitlement rules apply to dates from {{workspace.special_effective_from}}.</p>
            <p v-if="form.type === 'Compensatory Credit'" class="text-sm text-muted">The server checks your submitted work log. At least {{ workspace.policy?.comp_hours }} hours earns one day; shorter work goes to HR. Credit expires after {{ workspace.policy?.comp_valid_months }} month(s).</p>
            <details v-if="workspace.can_override" class="rounded-xl border border-line p-4"><summary class="font-medium text-ink cursor-pointer">HR exception</summary><label class="field-label mt-3">Exception reason<textarea v-model.trim="form.hr_exception_reason" rows="2" minlength="10" maxlength="2000" class="field-input" placeholder="Required for late requests or submitting on another employee’s behalf."></textarea></label></details>
            <div class="flex items-center justify-end gap-3"><button type="button" class="btn-secondary" :disabled="busy" @click="editing = false">Cancel</button><button class="btn-primary" :disabled="busy">{{ busy ? 'Saving request…' : 'Submit request' }}</button></div>
          </form>
        </section>
        <div :class="{ 'leave-triage': selected }">
        <TimeRequestDetail v-if="selected" :key="selected.name" v-model:busy="busy" :request="selected" :can-override="workspace.can_override"
          @close="selected = null" @updated="requestUpdated" @decided="requestDecided" @error="error = $event" />
        <div class="list-board leave-triage__list">
          <aside class="min-w-0 space-y-3">
            <div class="filter-rail kit-panel" role="group" aria-label="Filter requests by status">
              <button v-for="option in statusOptions" :key="option.value" type="button" class="filter-btn" :class="{ 'filter-btn--active': status === option.value }" :aria-pressed="status === option.value" @click="status = option.value">
                <span class="filter-btn__dot" :class="option.tone"></span><span class="min-w-0 flex-1 truncate text-left">{{ option.label }}</span><span class="filter-btn__count">{{ option.count }}</span>
              </button>
            </div>
          </aside>
          <section class="min-w-0" aria-label="Requests">
            <div v-if="filteredRequests.length" class="kit-panel overflow-hidden">
              <button v-for="request in filteredRequests" :key="request.doctype + request.name" type="button" class="leave-row group" :class="{ 'leave-row--open': request.status === 'Open', 'leave-row--active': selected && selected.name === request.name && selected.doctype === request.doctype }" :aria-current="selected && selected.name === request.name && selected.doctype === request.doctype ? 'true' : undefined" @click="openRequest(request)">
                <span class="leave-row__icon"><Icon :name="timeRequestIcon(request)" size="sm" /></span>
                <span class="min-w-0 flex-1">
                  <span class="flex flex-wrap items-center gap-x-2 gap-y-0.5"><span class="text-sm font-semibold text-ink">{{ request.type }}</span><span class="text-xs text-muted">{{ timeRequestDates(request) }}</span></span>
                  <span class="mt-0.5 block truncate text-[13px] text-ink-2">{{ request.reason }}</span>
                  <span v-if="request.requires_hr && request.status === 'Open'" class="mt-1 inline-flex items-center gap-1 text-xs font-semibold text-warn"><Icon name="user-shield" size="sm" />HR decision required</span>
                </span>
                <span class="leave-status" :class="timeStatusTone(request.status)"><span class="h-1.5 w-1.5 rounded-full bg-current"></span>{{ request.status }}</span>
                <Icon name="arrow-right" size="sm" class="hidden shrink-0 text-muted transition-transform duration-200 group-hover:translate-x-0.5 group-hover:text-navy-900 sm:block" />
              </button>
            </div>
            <div v-else class="kit-panel flex flex-col items-center px-6 py-12 text-center"><span class="flex h-12 w-12 items-center justify-center rounded-2xl bg-ok-soft text-ok"><Icon name="check" /></span><p class="mt-3 text-sm text-muted">No requests match this view.</p></div>
          </section>
        </div>
        </div>
        <section v-if="tab === 'mine' && workspace.credits?.length" class="form-card"><h2 class="form-title">Compensatory credits</h2><div v-for="credit in workspace.credits" :key="credit.name" class="py-3 border-t border-line flex flex-wrap justify-between gap-2 text-sm"><span>Worked {{ timeDate(credit.from_date) }} · {{ number(credit.credit_days) }} day(s)</span><span>{{ number(credit.available) }} available · valid through {{ timeDate(credit.valid_until) }}</span></div></section>
      </template>
      <template v-else-if="workspace.can_override">
        <HrPolicyEditor section="time_leave" />
        <section class="form-card space-y-4"><h2 class="form-title">Employee balance and leave-year adoption</h2><label class="field-label">Employee<select aria-label="Employee" v-model="balanceEmployee" class="field-input" @change="balancePreview = null"><option value="">Choose employee</option><option v-for="person in workspace.people" :key="person.name" :value="person.name">{{ person.employee_name }}</option></select></label><button class="btn-secondary" :disabled="!balanceEmployee || busy" @click="previewBalance">Preview current balance</button>
          <template v-if="balancePreview"><div class="rounded-xl bg-slate-50 p-4 space-y-1 text-sm"><p>Current balance: <strong>{{ number(balancePreview.balance) }} days</strong></p><p>Current allocation: {{ timeDate(balancePreview.allocation?.from_date) }} – {{ timeDate(balancePreview.allocation?.to_date) }}</p><p v-if="balancePreview.has_future_leave" class="text-amber-700">Resolve open or future approved leave before adopting a different year.</p></div><label class="field-label">Reason<textarea v-model.trim="balanceReason" rows="2" minlength="10" maxlength="2000" class="field-input"></textarea></label><div class="form-grid"><label class="field-label">Adjust by days <span class="font-normal">Use a negative number to reduce</span><input v-model.number="balanceAdjustment" type="number" step="0.25" class="field-input" /></label><div class="flex items-end"><button class="btn-primary" :disabled="busy || balanceReason.length < 10 || !balanceAdjustment" @click="adjustBalance">Post balance adjustment</button></div></div><div v-if="balancePreview.needs_adoption" class="border-t border-line pt-5 space-y-3"><p class="text-sm">Adoption closes the old allocation as of yesterday, retains its past entries, and starts a new allocation today through the end of the configured leave year. Verify the opening amount before continuing.</p><label class="field-label">Verified opening balance<input v-model.number="openingBalance" type="number" step="0.25" class="field-input" /></label><label class="flex gap-2 text-sm items-start"><input v-model="confirmAdoption" type="checkbox" class="mt-1" /> I checked the opening balance and understand this changes the allocation period.</label><button class="btn-secondary" :disabled="busy || !confirmAdoption || balanceReason.length < 10 || balancePreview.has_future_leave" @click="adoptYear">Adopt leave year with this opening balance</button></div></template>
        </section>
      </template>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue';
import { useRoute } from 'vue-router';
import PeopleCentre from './PeopleCentre.vue';
import HrPolicyEditor from '../components/HrPolicyEditor.vue';
import {timeLeaveHasCategory, timeLeaveCategory} from "../lib/timeLeaveForm.js";
import PageHeader from '../components/PageHeader.vue';
import Icon from '../components/Icon.vue';
import TimeRequestDetail from '../components/TimeRequestDetail.vue';
import { timeDate, timeRequestDates, timeRequestIcon, timeStatusTone, uploadCertificate } from '../lib/timeRequests.js';
import { call } from '../lib/frappe';
const API = 'volunteering.volunteering.time_leave_portal.', BALANCE = 'volunteering.volunteering.hr_leave_balances.';
const route = useRoute(), workspace = ref({}), tab = ref(route.query.view === 'policy' ? 'policy' : 'mine');
const loading = ref(true), busy = ref(false), error = ref(''), notice = ref(''), editing = ref(false), selected = ref(null), status = ref('');
const form = reactive({});
const LEAVE_OFF_MESSAGE = 'The leave system is not enabled for you. Contact HR if this is a mistake.';
const leaveOffDialog = ref(null);
const leaveOffMessage = computed(() => workspace.value.leave_off_message || LEAVE_OFF_MESSAGE);
let lastType = '';
// HR can turn leave off per employee; their own leave requests then explain why instead of opening.
function leaveBlocked(type, employee = form.employee) {
  const own = !employee || employee === workspace.value.employee?.name;
  return own && workspace.value.leave_applicable === false && (workspace.value.leave_request_types || []).includes(type);
}
function showLeaveOff() { if (!leaveOffDialog.value?.open) leaveOffDialog.value?.showModal(); }
let requestKey = ''; const newKey = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), x => x.toString(16).padStart(2,'0')).join('');
const types = ['Privilege Leave','Compensatory Leave','Leave Without Pay','Weekly Off Swap','Compensatory Credit','WFH','Attendance Correction'];
const attendanceStatuses = ['Present','Half Day','Absent','Holiday','Work From Home'];
const balanceEmployee = ref(''), balancePreview = ref(null), balanceAdjustment = ref(0), openingBalance = ref(0), balanceReason = ref(''), confirmAdoption = ref(false);
let balanceKey = newKey(), adoptionKey = newKey();
const tabs = computed(() => [{id:'mine',label:'My requests'}, {id:'resources',label:'People centre'}, ...(workspace.value.can_override ? [{id:'policy',label:'HR policy & balances'}] : [])]);
const STATUS_TONES = { Open: 'text-warn', Approved: 'text-ok', Rejected: 'text-bad', Cancelled: 'text-muted' };
const statusOptions = computed(() => { const rows = workspace.value.requests || []; return [{ value: '', label: 'All requests', tone: 'text-navy-600', count: rows.length }, ...['Open', 'Approved', 'Rejected', 'Cancelled'].map(value => ({ value, label: value, tone: STATUS_TONES[value], count: rows.filter(row => row.status === value).length }))]; });
const filteredRequests = computed(() => (workspace.value.requests || []).filter(x => !status.value || x.status === status.value));
const requestTypes = computed(()=>workspace.value.request_types || types);
const isLeave = computed(() => ['Privilege Leave','Compensatory Leave','Leave Without Pay','Maternity Leave','Paternity Leave','Optional Holiday'].includes(form.type));
function requestHoliday(day){if(leaveBlocked('Optional Holiday', workspace.value.employee?.name)){showLeaveOff();return;}tab.value='mine';newRequest('Optional Holiday');if(!editing.value)return;form.from_date=day;form.to_date=day;}
const number = value => Number(value || 0).toLocaleString('en-IN',{maximumFractionDigits:3});
onMounted(async()=>{await load();if(route.query.type && (workspace.value.eligible || workspace.value.can_override || leaveBlocked(route.query.type, workspace.value.employee?.name)))newRequest();else if(route.query.new && workspace.value.can_override)newRequest();});
async function load(){loading.value = true; error.value = '';try {workspace.value = await call(API+'get_time_workspace',{view:'mine'});if(tab.value === 'policy' && !workspace.value.can_override)tab.value='mine';}catch(e){error.value=e.message;}finally{loading.value=false;}}
async function changeTab(value){if(busy.value)return;tab.value=value;editing.value=false;selected.value=null;await load();}
function newRequest(wanted=''){
  form.employee=workspace.value.employee?.name;
  const asked = wanted || (requestTypes.value.includes(route.query.type) ? route.query.type : '');
  if (asked && leaveBlocked(asked)) { showLeaveOff(); return; }
  const type = asked || requestTypes.value.find(choice => !leaveBlocked(choice));
  if (!type) { showLeaveOff(); return; }
  lastType = type;
  Object.assign(form,{type,category:'Normal',from_date:workspace.value.today,to_date:workspace.value.today,half_day:false,half_day_date:workspace.value.today,reason:'',requested_status:'Present',hr_exception_reason:'',manager_notified_on:workspace.value.today,childbirth_date:'',parental_case:'Birth',certificate_url:''});requestKey=newKey();editing.value=true;selected.value=null;}
function typeChanged(){if(leaveBlocked(form.type)){form.type=lastType;showLeaveOff();return;}lastType=form.type;form.category=timeLeaveCategory(form.type,form.category);if(!timeLeaveHasCategory(form.type))form.half_day=false;if(['Compensatory Credit','Attendance Correction'].includes(form.type))form.to_date=form.from_date;}
async function operation(fn){if(busy.value)return;busy.value=true;error.value='';notice.value='';try{await fn();}catch(e){error.value=e.message;}finally{busy.value=false;}}
async function submit(){await operation(async()=>{const payload={...form};if(['Compensatory Credit','Attendance Correction'].includes(payload.type))payload.to_date=payload.from_date;const row=await call(API+'submit_time_request',{details:payload,request_key:requestKey});editing.value=false;await load();openRequest(row);notice.value='Request saved and sent for review.';});}
function openRequest(row){selected.value=row;}
function requestUpdated(row,message){selected.value=row;notice.value=message;}
async function requestDecided(){selected.value=null;await load();notice.value='Decision recorded.';}
async function selectCertificate(event){const file=event.target.files?.[0];if(!file)return;await operation(async()=>{form.certificate_url=(await uploadCertificate(file)).file_url;});event.target.value='';}
async function previewBalance(){await operation(async()=>{balancePreview.value=await call(BALANCE+'preview_leave_adoption',{employee:balanceEmployee.value});openingBalance.value=balancePreview.value.balance;confirmAdoption.value=false;});}
async function adjustBalance(){await operation(async()=>{await call(BALANCE+'adjust_leave_balance',{employee:balanceEmployee.value,days:balanceAdjustment.value,reason:balanceReason.value,request_key:balanceKey});balanceKey=newKey();balancePreview.value=await call(BALANCE+'preview_leave_adoption',{employee:balanceEmployee.value});balanceAdjustment.value=0;notice.value='Reasoned leave adjustment posted.';});}
async function adoptYear(){await operation(async()=>{balancePreview.value=await call(BALANCE+'adopt_leave_year',{employee:balanceEmployee.value,opening_balance:openingBalance.value,reason:balanceReason.value,expected_allocation:balancePreview.value.allocation?.name,request_key:adoptionKey});adoptionKey=newKey();confirmAdoption.value=false;notice.value='Leave year adopted with the verified opening balance.';});}
</script>

<style scoped>
.leave-off-dialog { @apply w-[min(26rem,calc(100vw-2rem))] rounded-2xl border border-line bg-surface p-5 shadow-soft; }
.leave-off-dialog::backdrop { background: rgb(15 23 42 / 0.4); }
.text-ink-2 { color: var(--ink-2); }

.form-card { display: block; min-width: 0; padding: 1.5rem; border: 1px solid var(--line); border-radius: 1.15rem; background: var(--surface); box-shadow: var(--shadow-soft); }
button.form-card { width: 100%; text-align: left; transition: border-color .15s, box-shadow .15s; }
button.form-card:hover { border-color: var(--accent); box-shadow: 0 3px 14px rgb(0 0 0 / .05); }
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
fieldset { margin: 0; padding: 0 0 1.5rem; border: 0; border-bottom: 1px solid var(--line); border-radius: 0; background: transparent; }
fieldset > legend { float: none; width: auto; margin: 0 0 1rem; padding: 0; border: 0; font-size: 1rem; line-height: 1.4; }
input[type=checkbox] { width: 1.05rem; height: 1.05rem; flex: none; accent-color: var(--accent); }
.message-error, .message-success { padding: .85rem 1rem; border: 1px solid; border-radius: .8rem; font-size: .875rem; line-height: 1.5; }
.message-error { border-color: var(--bad); background: var(--bad-soft); color: var(--bad); }
.message-success { border-color: var(--ok); background: var(--ok-soft); color: var(--ink); }
[role=tablist] { padding-bottom: .25rem; }
[role=tab] { min-height: 2.6rem; }
p, dd { overflow-wrap: anywhere; }
@media (max-width: 640px) {
  .form-card { padding: 1.1rem; border-radius: 1rem; }
  .form-grid { grid-template-columns: minmax(0, 1fr); gap: 1rem; }
  .field-input { font-size: 1rem; }
  .btn-primary, .btn-secondary { min-height: 2.7rem; }
}
@media (max-width: 360px) { .request-date-row { grid-template-columns: minmax(0, 1fr); } }
</style>
