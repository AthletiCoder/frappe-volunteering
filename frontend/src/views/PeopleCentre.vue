<template>
 <div class="people-centre space-y-5">
  <div class="flex flex-wrap items-center justify-between gap-3"><div><h2 class="text-xl font-bold text-ink">Holidays and guide</h2><p class="text-sm text-muted">Work policies, holidays and reporting.</p></div><div class="flex flex-wrap items-center gap-3"><RouterLink v-if="data?.can_manage" :to="{path:'/hr-setup',query:{tab:section==='guide'?'guide':'holidays'}}" class="btn-secondary">{{section==='guide'?'Edit guide':'Edit holidays'}}</RouterLink><div class="segmented"><button v-for="item in sections" :key="item.id" :class="section===item.id?'btn-primary':'btn-secondary'" @click="section=item.id">{{ item.label }}</button></div></div></div>
  <p v-if="error" role="alert" class="alert-error">{{error}}</p>
  <template v-if="data">
   <template v-if="section==='guide'">
    <section class="card guide-intro">
     <div class="flex flex-wrap items-center justify-between gap-3"><h3 class="title">Team policy charter</h3><span class="guide-effective">Effective {{dateLabel(data.settings.effective_from)}}</span></div>
     <p v-if="data.reporting_manager" class="guide-manager"><span>Your reporting manager</span><strong>{{data.reporting_manager}}</strong></p>
    </section>
    <div class="guide-grid">
     <section v-for="group in guideSections" :key="group.title" class="card guide-section">
      <h3 class="title">{{group.title}}</h3>
      <ul class="guide-points"><li v-for="point in group.points" :key="point.label"><strong>{{point.label}}:</strong> {{point.text}}</li></ul>
     </section>
    </div>
    <section class="card guide-section"><h3 class="title">Who to contact</h3><div class="guide-contact-grid">
     <div v-for="contact in data.settings.contacts" :key="contact.area" class="guide-contact"><h4>{{contact.area}}</h4><ul class="guide-points"><li><strong>{{contact.name}}</strong><span v-if="contact.title"> · {{contact.title}}</span></li><li>{{contact.details}}</li></ul></div>
    </div></section>
   </template>
   <template v-if="section==='holidays'">
    <section class="card space-y-4"><div class="flex flex-wrap justify-between gap-3"><div><h3 class="title">Holiday calendar</h3><p class="text-sm text-muted">{{data.fixed_count}} fixed {{data.fixed_count===1?'holiday':'holidays'}} published{{data.optional_limit?` · ${data.optional_used} / ${data.optional_limit} optional holidays reserved or used`:''}}</p></div><label class="field">Year<input v-model.number="year" type="number" min="2024" max="2100" @change="load" /></label></div><p class="text-sm text-muted">Festival dates require HR confirmation. An incomplete calendar will show only the published dates.</p>
     <div v-for="row in data.holidays" :key="row.name" class="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3"><div><strong>{{row.holiday_name}}</strong><p class="text-sm text-muted">{{dateLabel(row.holiday_date)}} · {{row.kind}}{{row.enabled?'':' · Removed'}}</p></div><button v-if="row.kind==='Optional' && row.enabled && data.employee" class="btn-secondary" @click="$emit('request-holiday',row.holiday_date)">Request day off</button></div><p v-if="!data.holidays.length" class="text-muted">HR has not published holidays for this year yet.</p>
    </section>
   </template>
  </template>
 </div>
</template>
<script setup>
import {computed,onMounted,ref} from 'vue';
import {RouterLink} from 'vue-router';
import {call} from '../lib/frappe';
defineEmits(['request-holiday']);
const API='volunteering.volunteering.hr_resources.';
const data=ref(null),section=ref('guide'),year=ref(new Date().getFullYear()),error=ref('');
const sections=[{id:'guide',label:'Guide'},{id:'holidays',label:'Holidays'}];
const dateLabel=value=>new Date(`${value}T12:00:00`).toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'});
const monthLabel=value=>new Date(2000,Number(value)-1,1).toLocaleDateString('en-IN',{month:'long'});
// Leave credited on fixed dates (from January 2027) or every month (before that).
const leavePoints=p=>p.earned_leave_days||p.casual_leave_days?[
   {label:'Earned leave',text:`${p.earned_leave_days} days a year, a quarter every three months from 1 January. Up to ${p.carry_forward_days} days carry into the next year.`},
   {label:'Casual leave',text:`${p.casual_leave_days} days a year, a quarter every three months from 1 January. Unused days end with the year.`},
   {label:'Joining during the year',text:'On your joining date you get both for the months left in that quarter, counting the joining month in full. Regular credits start with the next quarter.'},
   {label:'Refused earned leave',text:'Kept on record and carried into the next year on top of that limit.'},
   {label:'More than your balance',text:'Extra days can only be taken as unpaid leave.'},
   {label:'Payment for unused leave',text:`Ask in My time to be paid for earned leave above 30 days. Earned leave above ${p.carry_forward_days} days at the year end is paid out. When you leave, earned leave you have not used is paid.`}]:[
   {label:'Leave earned',text:`${p.monthly_leave??2.5} days each month (${Number(p.monthly_leave??2.5)*12} days a year).`},
   {label:'Carry-forward',text:`Up to ${p.carry_forward_days??15} days into the next leave year.`}];
// Work on a weekly off or paid holiday, from January 2027.
const dayOffPoints=p=>[
   {label:'Weekly off',text:`Double pay for the hours worked, plus a full paid rest day to take within 7 days before or after.`},
   {label:'Paid holiday',text:`Double pay for a full day, plus a paid day off to take within ${p.comp_valid_months??2} months.`},
   {label:'Approval',text:'Submit a work log for the day. Your manager reviews it, then HR approves the double pay, which is added to that month’s salary.'},
   {label:'Paid by the hour',text:'You get your usual hourly rate on any day, without double pay.'},
   {label:'Rest',text:'Nobody should work more than 10 days in a row without a full day off. My time warns you when that is coming.'},
   {label:'Swapped days',text:'After an approved swap, your usual weekly off is a normal working day.'}];
const guideSections=computed(()=>{
 const p=data.value?.guide_policy||{},settings=data.value?.settings||{};
 const half=p.half_day_hours??3,full=p.full_day_hours??6;
 const groups=[
  {title:'Work logs and attendance',points:[
   {label:'Log your work',text:`Within ${p.work_log_days??4} calendar days of the work date.`},
   {label:'Missed a day',text:'Open that day in My time and ask to fill it in. Your manager decides and HR is notified. Once approved, you can log the work.'},
   {label:'Full day',text:`${full} hours or more.`},
   {label:'Half day',text:`${half} to under ${full} hours.`},
   {label:`Under ${half} hours`,text:'Paid for the hours worked, unless approved leave covers the day or HR decides otherwise.'}]},
  {title:'Paid leave and approvals',points:[
   ...leavePoints(p),
   {label:'Leave year',text:`Begins in ${monthLabel(p.leave_year_start_month??1)}.`},
   {label:'Short leave',text:`Up to ${p.short_leave_days??3} days: give the same number of days’ notice.`},
   {label:'Longer leave',text:`Give at least ${p.extended_notice_days??14} days’ notice.`},
   {label:'Approval',text:'Your reporting manager approves leave and weekly-off swaps.'},
   ...(p.earned_leave_days?[{label:'Leave book',text:'Download your own leave record in My time, under Leave balance.'}]:[])]},
  p.earned_leave_days?{title:'Working on a day off',points:dayOffPoints(p)}:
  {title:'Compensatory leave',points:[
   {label:'Credit',text:p.comp_hours===0?'Any submitted hours on an eligible day earn one day.':`${p.comp_hours??6}+ hours worked on an eligible day earns one day. Shorter work needs HR review.`},
   {label:'Use within',text:`${p.comp_valid_months??2} months of the eligible work date.`}]},
  {title:'Medical leave',points:[
   {label:'Inform your manager',text:(p.medical_notice_days??0)===0?'The same day. Advance notice is waived for sudden illness.':`Within ${p.medical_notice_days} days. Advance notice is waived for sudden illness.`},
   {label:'Medical certificate',text:`Required before approval for more than ${p.medical_certificate_days??2} consecutive days.`}]},
  {title:'Parental leave',points:[
   {label:'Maternity',text:`Up to ${p.maternity_weeks??26} paid weeks for eligible employees. HR verifies the applicable entitlement.`},
   {label:'Paternity',text:`${p.paternity_days??5} paid working days within ${p.paternity_window_months??3} months of childbirth.`},
   {label:'Approval',text:'HR verifies eligibility first; your reporting manager decides the request.'},
   {label:'Separate allowances',text:p.optional_holidays===0?'Parental leave does not use your annual paid-leave balance.':'Parental leave and optional holidays do not use your annual paid-leave balance.'}]},
  {title:'Working arrangements',points:[
   {label:'Availability',text:settings.availability||''},
   {label:'Notice and exit',text:settings.exit_terms||''}].filter(point=>point.text)}
 ];
 const next=data.value?.coming_leave_policy;
 if(next)groups.splice(2,0,{title:`Leave from ${dateLabel(next.from)}`,points:[...leavePoints(next),...(next.optional_holidays?[]:[{label:'Optional holidays',text:'These stop. Fixed holidays continue.'}])]});
 if(next)groups.splice(3,0,{title:`Working on a day off from ${dateLabel(next.from)}`,points:dayOffPoints(p)});
 if(p.director_approval_days>0)groups[1].points.push({label:'Extended approval',text:`Leave above ${p.director_approval_days} days requires Director approval.`});
 return groups;
});
async function load(){error.value='';try{data.value=await call(API+'get_people_centre',{year:year.value});}catch(e){error.value=e.message;}}
onMounted(load);
</script>
<style scoped>
.card{background:var(--surface);border:1px solid var(--line);border-radius:1rem;padding:1.4rem;min-width:0;box-shadow:var(--shadow-soft)}.title{font-size:1.1rem;font-weight:700;color:var(--ink)}.form-grid,.policy-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1.2rem;background:transparent;padding:0;border:0}.policy-grid p{margin-top:.4rem;font-size:.875rem;line-height:1.6;color:var(--muted)}.field{display:flex;flex-direction:column;gap:.45rem;font-size:.875rem;font-weight:600;min-width:0;background:transparent;padding:0;border:0}.field input,.field textarea,.field select{display:block;width:100%;min-width:0;min-height:2.9rem;border:1px solid var(--line);border-radius:.7rem;padding:.7rem .8rem;background:var(--surface);font-size:1rem;font-weight:400;color:var(--ink)}.field input:focus-visible,.field textarea:focus-visible,.field select:focus-visible{outline:2px solid var(--accent);outline-offset:2px}.alert-error,.alert-ok{border-radius:.8rem;padding:.9rem 1rem;font-size:.875rem}.alert-error{background:var(--bad-soft);color:var(--bad)}.alert-ok{background:var(--ok-soft)}input[type=checkbox]{accent-color:var(--accent);width:1rem;height:1rem}p{overflow-wrap:anywhere}@media(max-width:640px){.form-grid,.policy-grid{grid-template-columns:minmax(0,1fr)}.card{padding:1.1rem}}

.guide-intro{display:flex;flex-direction:column;gap:1rem}.guide-effective{font-size:.8rem;font-weight:600;color:var(--accent);white-space:nowrap}.guide-manager{display:flex;flex-wrap:wrap;justify-content:space-between;gap:.4rem;background:var(--soft);padding:.8rem 1rem;border-radius:.7rem;font-size:.875rem}.guide-manager span{color:var(--muted)}.guide-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem;align-items:start}.guide-section .title{margin:0 0 .85rem}.guide-points{list-style:disc;margin:0;padding:0 0 0 1.15rem;display:grid;gap:.65rem;font-size:.9rem;line-height:1.6;color:var(--ink)}.guide-points li{padding-left:.15rem;overflow-wrap:anywhere}.guide-points li::marker{color:var(--accent)}.guide-points strong{font-weight:600}.guide-contact-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:1.25rem}.guide-contact h4{margin:0 0 .65rem;font-size:.95rem;font-weight:600}.guide-payslip{padding:1rem 0;border-top:1px solid var(--line)}.guide-pay-values{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.8rem;font-size:.875rem}.guide-pay-values dt{color:var(--muted);margin-bottom:.15rem}.guide-pay-values dd{font-weight:600}@media(max-width:700px){.guide-grid{grid-template-columns:minmax(0,1fr)}}
</style>
