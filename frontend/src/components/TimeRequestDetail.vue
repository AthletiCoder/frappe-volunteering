<template>
  <section class="kit-panel request-detail leave-triage__detail space-y-4">
    <div class="flex items-start justify-between gap-3"><div class="flex min-w-0 gap-3"><span class="request-detail__icon" aria-hidden="true"><Icon :name="timeRequestIcon(request)" size="sm" /></span><div class="min-w-0"><h2 class="font-display text-lg font-semibold text-ink">{{ request.type_label || request.type }}</h2><p class="text-sm text-muted">{{ request.employee_name }} · {{ request.name }}</p></div></div><button class="btn-secondary shrink-0" :disabled="busy" @click="emit('close')">Close</button></div>
    <ProgressTracker class="border-y border-line py-4" :steps="timeRequestSteps(request.status)" label="Request progress" />
    <p class="font-medium">{{ timeRequestDates(request) }} · {{ request.status }}</p><p class="whitespace-pre-wrap">{{ request.reason }}</p>
    <p v-if="request.type === 'Late Work Log' && request.can_decide" class="text-sm text-muted">Approving lets {{ request.employee_name }} fill in the work log for this day. Attendance and pay change only after it is submitted.</p>
    <p v-if="request.long_run" class="rounded-lg bg-warn-soft p-3 text-sm font-medium text-warn">{{ requestRunText(request.long_run) }}</p>
    <p v-if="request.keeps_refused_days && request.can_decide" class="text-sm text-muted">If you reject this, the refused earned leave is kept on record. {{ request.employee_name }} can carry it into the next year on top of the usual limit.</p>
    <p v-if="request.hr_exception_reason" class="text-sm rounded-lg bg-amber-50 p-3">HR exception: {{ request.hr_exception_reason }}</p>
    <p v-if="request.decision_reason" class="text-sm text-muted">Decision: {{ request.decision_reason }}</p>
    <div v-if="request.certificate_url" class="text-sm"><a :href="request.certificate_url" target="_blank" class="text-accent underline">Open private supporting certificate</a></div>
    <p v-if="request.childbirth_date" class="text-sm">Childbirth date: {{timeDate(request.childbirth_date)}} · {{request.parental_case}}</p>
    <p v-if="request.eligibility_verified_by" class="text-sm rounded-lg bg-soft p-3">Eligibility verified by {{request.eligibility_verified_by}}: {{request.eligibility_reason}}</p>
    <label v-if="request.can_attach_certificate" class="field-label">Attach supporting certificate<input type="file" accept=".pdf,.png,.jpg,.jpeg" class="field-input" :disabled="busy" @change="attachCertificate" /></label>
    <div v-if="request.can_verify_eligibility" class="space-y-3 rounded-xl border border-line p-4"><p class="text-sm">Verify the applicable parental entitlement and eligibility. For maternity, check the qualifying service/work record and birth, adoption or commissioning circumstances.</p><label class="field-label">HR eligibility verification notes<textarea v-model.trim="eligibilityReason" minlength="10" rows="2" class="field-input"></textarea></label><button class="btn-secondary" :disabled="busy || eligibilityReason.length < 10" @click="verifyEligibility">Verify parental eligibility</button></div>
    <template v-if="request.can_decide || request.can_cancel || request.can_reverse">
      <div v-if="request.type === 'Compensatory Credit' && canOverride" class="form-grid"><label class="field-label">Credit days<select v-model.number="decision.credit_days" class="field-input"><option :value="0">Choose after review</option><option :value="0.5">Half day</option><option :value="1">One day</option></select></label><label class="field-label">Valid until<input v-model="decision.valid_until" type="date" class="field-input" /></label></div>
      <label class="field-label">Decision / cancellation reason<textarea v-model.trim="decision.reason" rows="2" class="field-input" maxlength="2000"></textarea></label>
      <label v-if="canOverride" class="field-label">HR exception reason <span class="font-normal text-muted">Required to waive policy or change credit</span><textarea v-model.trim="decision.override" rows="2" class="field-input" maxlength="2000"></textarea></label>
      <div class="flex flex-wrap gap-3 justify-end"><button v-if="request.can_cancel" class="btn-secondary" :disabled="busy || decision.reason.length < 10" @click="decide('cancel')">Cancel request</button><button v-if="request.can_reverse" class="btn-secondary" :disabled="busy || decision.reason.length < 10" @click="decide('reverse')">Reverse approval</button><button v-if="request.can_decide" class="btn-secondary" :disabled="busy || decision.reason.length < 10" @click="decide('reject')">Reject</button><button v-if="request.can_decide" class="btn-primary" :disabled="busy" @click="decide('approve')">Approve</button></div>
    </template>
  </section>
</template>

<script setup>
import { reactive, ref } from "vue";
import Icon from "./Icon.vue";
import ProgressTracker from "./ProgressTracker.vue";
import { call } from "../lib/frappe";
import { timeRequestSteps } from "../lib/requestProgress.js";
import { requestRunText } from "../lib/restRuns.js";
import { timeDate, timeRequestDates, timeRequestIcon, uploadCertificate } from "../lib/timeRequests.js";

// One request with everything needed to decide, cancel, reverse or verify it.
const props = defineProps({ request: { type: Object, required: true }, canOverride: Boolean });
const busy = defineModel("busy", { type: Boolean, default: false });
const emit = defineEmits(["close", "updated", "decided", "error"]);
const SPECIAL = "volunteering.volunteering.hr_special_leave.";
const eligibilityReason = ref("");
const decision = reactive({ reason: "", override: "", credit_days: Number(props.request.days || 0), valid_until: props.request.valid_until || "" });

async function operation(fn) {
	if (busy.value) return;
	busy.value = true;
	emit("error", "");
	try { await fn(); }
	catch (err) { emit("error", err.message); }
	finally { busy.value = false; }
}
function decide(action) {
	return operation(async () => {
		await call("volunteering.volunteering.time_leave_portal.decide_time_request", {
			doctype: props.request.doctype, name: props.request.name, action, expected_modified: props.request.modified, ...decision,
		});
		emit("decided");
	});
}
async function attachCertificate(event) {
	const file = event.target.files?.[0];
	if (!file) return;
	await operation(async () => {
		const result = await uploadCertificate(file);
		emit("updated", await call(SPECIAL + "attach_certificate", { name: props.request.name, file_url: result.file_url, expected_modified: props.request.modified }), "Private certificate attached.");
	});
	event.target.value = "";
}
function verifyEligibility() {
	return operation(async () => {
		const row = await call(SPECIAL + "verify_parental_eligibility", { name: props.request.name, expected_modified: props.request.modified, reason: eligibilityReason.value });
		eligibilityReason.value = "";
		emit("updated", row, "Eligibility verified. The reporting manager can now decide the request.");
	});
}
</script>
