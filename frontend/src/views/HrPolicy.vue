<template>
  <div class="max-w-6xl mx-auto space-y-5">
    <PageHeader title="HR policy and leave balances" subtitle="Dated leave and attendance rules, and reasoned balance adjustments." eyebrow="HR management" />
    <p v-if="error" role="alert" class="message-error">{{ error }}</p><p v-if="notice" role="status" class="message-success">{{ notice }}</p>
    <p v-if="loading" role="status" class="text-muted">Loading HR policy…</p>
    <template v-else-if="workspace.can_override">
        <HrPolicyEditor section="time_leave" />
        <section class="form-card space-y-4"><h2 class="form-title">Employee balance and leave-year adoption</h2><label class="field-label">Employee<select aria-label="Employee" v-model="balanceEmployee" class="field-input" @change="balancePreview = null"><option value="">Choose employee</option><option v-for="person in workspace.people" :key="person.name" :value="person.name">{{ person.employee_name }}</option></select></label><button class="btn-secondary" :disabled="!balanceEmployee || busy" @click="previewBalance">Preview current balance</button>
          <template v-if="balancePreview"><div class="rounded-xl bg-slate-50 p-4 space-y-1 text-sm"><p>Current balance: <strong>{{ number(balancePreview.balance) }} days</strong></p><p>Current allocation: {{ timeDate(balancePreview.allocation?.from_date) }} – {{ timeDate(balancePreview.allocation?.to_date) }}</p><p v-if="balancePreview.has_future_leave" class="text-amber-700">Resolve open or future approved leave before adopting a different year.</p></div><label class="field-label">Reason<textarea v-model.trim="balanceReason" rows="2" minlength="10" maxlength="2000" class="field-input"></textarea></label><div class="form-grid"><label class="field-label">Adjust by days <span class="font-normal">Use a negative number to reduce</span><input v-model.number="balanceAdjustment" type="number" step="0.25" class="field-input" /></label><div class="flex items-end"><button class="btn-primary" :disabled="busy || balanceReason.length < 10 || !balanceAdjustment" @click="adjustBalance">Post balance adjustment</button></div></div><div v-if="balancePreview.needs_adoption" class="border-t border-line pt-5 space-y-3"><p class="text-sm">Adoption closes the old allocation as of yesterday, retains its past entries, and starts a new allocation today through the end of the configured leave year. Verify the opening amount before continuing.</p><label class="field-label">Verified opening balance<input v-model.number="openingBalance" type="number" step="0.25" class="field-input" /></label><label class="flex gap-2 text-sm items-start"><input v-model="confirmAdoption" type="checkbox" class="mt-1" /> I checked the opening balance and understand this changes the allocation period.</label><button class="btn-secondary" :disabled="busy || !confirmAdoption || balanceReason.length < 10 || balancePreview.has_future_leave" @click="adoptYear">Adopt leave year with this opening balance</button></div></template>
        </section>
    </template>
    <p v-else-if="!error" role="alert" class="message-error">Only HR Managers can open HR policy.</p>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue';
import HrPolicyEditor from '../components/HrPolicyEditor.vue';
import PageHeader from '../components/PageHeader.vue';
import { call } from '../lib/frappe';
import { timeDate } from '../lib/timeRequests.js';
const BALANCE = 'volunteering.volunteering.hr_leave_balances.';
const workspace = ref({}), loading = ref(true), busy = ref(false), error = ref(''), notice = ref('');
const balanceEmployee = ref(''), balancePreview = ref(null), balanceAdjustment = ref(0), openingBalance = ref(0), balanceReason = ref(''), confirmAdoption = ref(false);
const newKey = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), x => x.toString(16).padStart(2, '0')).join('');
let balanceKey = newKey(), adoptionKey = newKey();
const number = value => Number(value || 0).toLocaleString('en-IN', { maximumFractionDigits: 3 });
onMounted(async () => {
  try { workspace.value = await call('volunteering.volunteering.time_leave_portal.get_time_workspace', { view: 'mine' }); }
  catch (err) { error.value = err.message; }
  finally { loading.value = false; }
});
async function operation(fn){if(busy.value)return;busy.value=true;error.value='';notice.value='';try{await fn();}catch(e){error.value=e.message;}finally{busy.value=false;}}
async function previewBalance(){await operation(async()=>{balancePreview.value=await call(BALANCE+'preview_leave_adoption',{employee:balanceEmployee.value});openingBalance.value=balancePreview.value.balance;confirmAdoption.value=false;});}
async function adjustBalance(){await operation(async()=>{await call(BALANCE+'adjust_leave_balance',{employee:balanceEmployee.value,days:balanceAdjustment.value,reason:balanceReason.value,request_key:balanceKey});balanceKey=newKey();balancePreview.value=await call(BALANCE+'preview_leave_adoption',{employee:balanceEmployee.value});balanceAdjustment.value=0;notice.value='Reasoned leave adjustment posted.';});}
async function adoptYear(){await operation(async()=>{balancePreview.value=await call(BALANCE+'adopt_leave_year',{employee:balanceEmployee.value,opening_balance:openingBalance.value,reason:balanceReason.value,expected_allocation:balancePreview.value.allocation?.name,request_key:adoptionKey});adoptionKey=newKey();confirmAdoption.value=false;notice.value='Leave year adopted with the verified opening balance.';});}
</script>
