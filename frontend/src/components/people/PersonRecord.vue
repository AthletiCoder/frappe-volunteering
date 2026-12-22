<template>
	<div>
		<p v-if="loading" class="text-muted" role="status">Loading employee record…</p>
		<p v-if="error" class="message-error mb-4" role="alert">{{ error }}</p>
		<div v-if="ready" class="form-layout">
			<form class="kit-panel step-panel min-w-0" @submit.prevent="save">
				<fieldset class="form-step">
					<legend class="form-step__title"><span aria-hidden="true" class="step-num" :class="{ 'step-num--done': form.first_name && form.gender && form.date_of_birth }">1</span>Name and identity</legend>
					<div class="form-step__grid">
						<label class="field-label"
							>First name *<input
								v-model.trim="form.first_name"
								required
								maxlength="140"
								class="field-input"
						/></label>
						<label class="field-label"
							>Middle name<input
								v-model.trim="form.middle_name"
								maxlength="140"
								class="field-input"
						/></label>
						<label class="field-label sm:col-span-2"
							>Last name<input
								v-model.trim="form.last_name"
								maxlength="140"
								class="field-input"
						/></label>
						<label class="field-label"
							>Gender *<select v-model="form.gender" required class="field-input">
								<option value="">Select gender</option>
								<option v-for="gender in workspace.options.genders" :key="gender">
									{{ gender }}
								</option>
							</select></label
						>
						<label class="field-label"
							>Date of birth *<input
								v-model="form.date_of_birth"
								type="date"
								required
								class="field-input"
						/></label>
					</div>
				</fieldset>

				<fieldset class="form-step">
					<legend class="form-step__title"><span aria-hidden="true" class="step-num" :class="{ 'step-num--done': form.status && form.date_of_joining }">2</span>Employment</legend>
					<div class="form-step__grid">
						<label class="field-label"
							>Status *<select v-model="form.status" required class="field-input">
								<option v-for="status in workspace.options.statuses" :key="status">
									{{ status }}
								</option>
							</select></label
						>
						<label class="field-label"
							>Date of joining *<input
								v-model="form.date_of_joining"
								type="date"
								required
								class="field-input"
						/></label>
						<label v-if="form.status === 'Left'" class="field-label sm:col-span-2"
							>Relieving date *<input
								v-model="form.relieving_date"
								type="date"
								required
								class="field-input"
						/></label>
						<label class="field-label"
							>Department<select v-model="form.department" class="field-input">
								<option value="">Not assigned</option>
								<option v-for="value in workspace.options.departments" :key="value">
									{{ value }}
								</option>
							</select></label
						>
						<label class="field-label"
							>Primary designation<select v-model="form.designation" class="field-input" @change="removeDesignation(form.designation)">
								<option value="">Not assigned</option>
								<option v-for="value in workspace.options.designations" :key="value">
									{{ value }}
								</option>
							</select></label
						>
						<label v-if="workspace.options.grades.length" class="field-label"
							>Grade<select v-model="form.grade" class="field-input">
								<option value="">Not assigned</option>
								<option v-for="value in workspace.options.grades" :key="value">
									{{ value }}
								</option></select
							><span class="field-help"
								>Grade controls financial approval authority.</span
							></label
						>
						<label class="field-label"
							>Employment type<select v-model="form.employment_type" class="field-input">
								<option value="">Not assigned</option>
								<option v-for="value in workspace.options.employment_types" :key="value">
									{{ value }}
								</option>
							</select></label
						>
						<div v-if="workspace.options.supports_additional_designations" class="min-w-0 space-y-2 sm:col-span-2">
							<label class="field-label block">
								Additional designations
								<select class="field-input" :disabled="!form.designation" @change="addDesignation">
									<option value="">{{ form.designation ? "Add a designation" : "Choose a primary designation first" }}</option>
									<option v-for="title in availableDesignations" :key="title" :value="title">{{ title }}</option>
								</select>
							</label>
							<ul v-if="form.additional_designations.length" class="flex flex-wrap gap-2" aria-label="Assigned additional designations">
								<li v-for="title in form.additional_designations" :key="title" class="flex max-w-full items-center gap-1 rounded-xl border border-line bg-soft pl-3 text-sm text-ink">
									<span class="min-w-0 break-words py-1">{{ title }}</span>
									<button type="button" class="h-9 w-9 shrink-0 rounded-xl text-lg text-muted hover:text-ink focus-visible:outline focus-visible:outline-accent" :aria-label="`Remove ${title}`" @click="removeDesignation(title)">×</button>
								</li>
							</ul>
						</div>
					</div>
				</fieldset>

				<fieldset class="form-step">
					<legend class="form-step__title"><span aria-hidden="true" class="step-num" :class="{ 'step-num--done': form.user_id }">3</span>Login and reporting</legend>
					<div class="form-step__grid">
						<label class="field-label sm:col-span-2"
							>Linked User account<select v-model="form.user_id" class="field-input">
								<option value="">No login account linked</option>
								<option
									v-for="user in workspace.options.users"
									:key="user.name"
									:value="user.name"
									:disabled="user.linked && user.name !== form.user_id"
								>
									{{ user.full_name || user.name }} · {{ user.name
									}}{{
										user.linked && user.name !== form.user_id
											? " · already linked"
											: ""
									}}
								</option></select
							><span class="field-help"
								>System Management creates login accounts. HR links an existing account
								here.</span
							></label
						>
						<label class="field-label sm:col-span-2"
							>Reports to<select v-model="form.reports_to" class="field-input">
								<option value="">No reporting manager</option>
								<option
									v-for="employee in reportingManagers"
									:key="employee.name"
									:value="employee.name"
								>
									{{ employee.employee_name }} · {{ employee.name }}
								</option>
							</select></label
						>
					</div>
				</fieldset>

				<fieldset v-if="workspace.can_manage_employee_settings" class="form-step">
					<legend class="form-step__title"><span aria-hidden="true" class="step-num">4</span>Work and leave</legend>
					<div class="form-step__grid">
						<label class="field-label">Work logging
							<select v-model="form.work_logs" class="field-input">
								<option value="Default">Enabled</option>
								<option value="Disabled">Disabled</option>
							</select>
							<span class="field-help">Disable the work-log screens and missing-log reminders for this employee.</span>
						</label>
						<label class="field-label">Leave
							<select v-model="form.personal_leave" class="field-input">
								<option value="Applicable">Applicable</option>
								<option value="Not applicable">Not applicable</option>
							</select>
							<span class="field-help">Turn off leave accrual, balances and leave requests for this employee. They can still approve their team’s leave.</span>
						</label>
					</div>
				</fieldset>

				<fieldset class="form-step">
					<legend class="form-step__title"><span aria-hidden="true" class="step-num" :class="{ 'step-num--done': form.cell_number || form.company_email || form.personal_email }">{{ workspace.can_manage_employee_settings ? 5 : 4 }}</span>Contact</legend>
					<div class="form-step__grid">
						<label class="field-label"
							>Mobile<input
								v-model.trim="form.cell_number"
								type="tel"
								maxlength="40"
								class="field-input"
						/></label>
						<label class="field-label"
							>Company email<input
								v-model.trim="form.company_email"
								type="email"
								maxlength="140"
								class="field-input"
						/></label>
						<label class="field-label sm:col-span-2"
							>Personal email<input
								v-model.trim="form.personal_email"
								type="email"
								maxlength="140"
								class="field-input"
						/></label>
					</div>
				</fieldset>

				<div class="form-step__foot">
					<RouterLink to="/people" class="btn-secondary">Back to directory</RouterLink>
					<button type="submit" class="btn-primary" :disabled="saving">
						{{ saving ? "Saving…" : "Save employee" }}
					</button>
				</div>
			</form>

			<aside class="form-rail min-w-0 space-y-4" aria-label="Employee summary">
				<div class="kit-panel record-card">
					<div class="record-card__head">
						<Avatar :name="previewName || 'New employee'" size="lg" />
						<div class="min-w-0">
							<h2 class="truncate font-display text-base font-semibold text-ink">
								{{ form.name ? form.employee_name : "New employee" }}
							</h2>
							<p class="truncate text-xs text-muted">
								{{ form.name || "The employee number will be assigned automatically." }}
							</p>
						</div>
					</div>
					<dl class="summary-list">
						<div><dt>Status</dt><dd><span :class="pillClass(employeeTone(form.status))">{{ form.status || "—" }}</span></dd></div>
						<div><dt>Designations</dt><dd>{{ [form.designation, ...form.additional_designations].filter(Boolean).join(" · ") || "Not assigned" }}</dd></div>
						<div v-if="form.grade"><dt>Grade</dt><dd>{{ form.grade }}</dd></div>
						<div><dt>Department</dt><dd>{{ form.department || "Not assigned" }}</dd></div>
						<div><dt>Reports to</dt><dd>{{ managerName || "No manager" }}</dd></div>
						<div><dt>Login</dt><dd>{{ form.user_id || "Not linked" }}</dd></div>
					</dl>
				</div>
				<p class="rounded-2xl bg-soft p-4 text-sm text-muted">
					Employee records are retained for audit history. To end access, mark the
					employee Left or Inactive and disable their User account separately.
				</p>
			</aside>
		</div>
	</div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { RouterLink } from "vue-router";
import Avatar from "../Avatar.vue";
import { call } from "../../lib/frappe";
import { employeeTone } from "../../lib/people.js";
import { pillClass } from "../../lib/tones.js";

// "new" adds an employee.
const props = defineProps({ employee: { type: String, required: true } });
const emit = defineEmits(["saving", "saved"]);
const API = "volunteering.volunteering.people_management.";
const loading = ref(true), ready = ref(false), saving = ref(false), error = ref("");
const workspace = reactive({ can_manage_employee_settings: false, options: {} });
const blank = () => ({
	name: "",
	modified: "",
	employee_name: "",
	first_name: "",
	middle_name: "",
	last_name: "",
	status: "Active",
	gender: "",
	date_of_birth: "",
	date_of_joining: "",
	relieving_date: "",
	user_id: "",
	department: "",
	designation: "",
	additional_designations: [],
	grade: "",
	employment_type: "",
	reports_to: "",
	cell_number: "",
	company_email: "",
	personal_email: "",
	work_logs: "Default",
	personal_leave: "Applicable",
});
const form = reactive(blank());
const availableDesignations = computed(() => workspace.options.designations.filter(
	(title) => title !== form.designation && !form.additional_designations.includes(title),
));
const reportingManagers = computed(() =>
	workspace.options.reporting_managers.filter(
		(employee) => employee.status === "Active" && employee.name !== form.name,
	),
);
const previewName = computed(
	() =>
		form.employee_name ||
		[form.first_name, form.middle_name, form.last_name].filter(Boolean).join(" "),
);
const managerName = computed(() => {
	if (!form.reports_to) return "";
	const manager = workspace.options.reporting_managers.find((row) => row.name === form.reports_to);
	return manager?.employee_name || form.reports_to;
});
function addDesignation(event) {
	const title = event.target.value;
	if (availableDesignations.value.includes(title)) form.additional_designations.push(title);
	event.target.value = "";
}
function removeDesignation(title) {
	form.additional_designations = form.additional_designations.filter((assigned) => assigned !== title);
}

onMounted(async () => {
	try {
		const [setup, record] = await Promise.all([
			call(`${API}get_hr_management_workspace`),
			props.employee === "new" ? {} : call(`${API}get_managed_employee`, { name: props.employee }),
		]);
		Object.assign(workspace, setup);
		Object.assign(form, record);
		ready.value = true;
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		loading.value = false;
	}
});

async function save() {
	saving.value = true;
	error.value = "";
	emit("saving");
	try {
		const { work_logs, personal_leave, ...details } = form;
		if (workspace.can_manage_employee_settings) Object.assign(details, { work_logs, personal_leave });
		const result = await call(`${API}save_managed_employee`, {
			details,
			name: form.name || null,
			expected_modified: form.modified || null,
		});
		Object.assign(workspace, result.workspace);
		Object.assign(form, blank(), result.employee);
		emit("saved", result.employee);
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		saving.value = false;
	}
}
</script>
