<template>
	<div class="space-y-5">
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="notice" class="message-success" role="status">{{ notice }}</p>
		<p v-if="!data && !error" class="text-sm text-muted" role="status">Loading the staff guide…</p>
		<template v-if="data">
			<form class="form-card space-y-6" @submit.prevent="publish">
				<div>
					<h2 class="form-title mb-0">Staff guide</h2>
					<p class="mt-1 text-sm text-muted">
						Everyone reads this under My time. Leave, attendance and holiday details in the guide follow their own tabs here.
						<RouterLink :to="{ path: '/my-time', query: { view: 'guide' } }" class="text-accent underline">See the guide</RouterLink>
					</p>
				</div>
				<label class="field-label">Working-day availability<textarea v-model="guide.availability" class="field-input" required rows="3" /></label>
				<label class="field-label">Notice and exit terms<textarea v-model="guide.exit_terms" class="field-input" required rows="2" /></label>

				<fieldset class="space-y-4 border-t border-line pt-5">
					<legend class="sr-only">Who to contact</legend>
					<h3 class="font-semibold text-ink" aria-hidden="true">Who to contact</h3>
					<div v-for="(contact, index) in guide.contacts" :key="index" class="rounded-xl border border-line p-4">
						<div class="form-grid">
							<label class="field-label">Contact area<input v-model="contact.area" class="field-input" /></label>
							<label class="field-label">Contact name<input v-model="contact.name" class="field-input" /></label>
							<label class="field-label">Contact role<input v-model="contact.title" class="field-input" /></label>
							<label class="field-label">Help with<input v-model="contact.details" class="field-input" /></label>
						</div>
					</div>
				</fieldset>

				<fieldset class="space-y-4 border-t border-line pt-5">
					<legend class="sr-only">Organisation roles</legend>
					<div>
						<h3 class="font-semibold text-ink" aria-hidden="true">Organisation roles</h3>
						<p class="mt-1 text-sm text-muted">
							These describe the organisation in the guide and do not change employee records.
							<RouterLink v-if="opensRecords" to="/people" class="text-accent underline">Change an employee’s role or manager in People</RouterLink>
						</p>
					</div>
					<div v-for="position in guide.positions" :key="position.id" class="rounded-xl border border-line p-4">
						<div class="form-grid">
							<label class="field-label">Name<input v-model="position.name" class="field-input" required /></label>
							<label class="field-label">Role<input v-model="position.title" class="field-input" required /></label>
							<label class="field-label">Reports to position
								<select v-model="position.manager_id" class="field-input">
									<option value="">No direct reporting line</option>
									<option v-for="parent in guide.positions.filter((row) => row.id !== position.id)" :key="parent.id" :value="parent.id">{{ parent.name }} · {{ parent.title }}</option>
								</select>
							</label>
							<label class="field-label">Functional line<input v-model="position.functional_line" class="field-input" /></label>
						</div>
					</div>
				</fieldset>

				<div class="space-y-4 border-t border-line pt-5">
					<label class="field-label">Reason for guide change<textarea v-model.trim="reason" class="field-input" minlength="10" required rows="2" /></label>
					<div class="flex justify-end"><button class="btn-primary" :disabled="busy">Publish guide</button></div>
				</div>
			</form>

			<form v-if="!opensRecords" class="form-card space-y-4" @submit.prevent="saveReporting">
				<div>
					<h2 class="form-title mb-0">Employee role and reporting</h2>
					<p class="mt-1 text-sm text-muted">This changes the actual employee record. Changing employment type also controls salaried-only attendance and leave automation.</p>
				</div>
				<label class="field-label">Employee
					<select v-model="employee" class="field-input" aria-label="Reporting employee" :disabled="busy" @change="loadReporting">
						<option value="">Choose employee</option>
						<option v-for="person in data.people" :key="person.name" :value="person.name">{{ person.employee_name }}</option>
					</select>
				</label>
				<template v-if="reporting">
					<label class="field-label">Designation<input v-model="reporting.designation" class="field-input" list="organisation-designations" required /></label>
					<datalist id="organisation-designations"><option v-for="position in data.settings.positions" :key="position.id">{{ position.title }}</option></datalist>
					<label class="field-label">Reporting manager
						<select v-model="reporting.reports_to" class="field-input" aria-label="Reporting manager">
							<option value="">No reporting manager</option>
							<option v-for="person in data.people.filter((row) => row.name !== employee)" :key="person.name" :value="person.name">{{ person.employee_name }}</option>
						</select>
					</label>
					<label class="field-label">Employment type
						<select v-model="reporting.employment_type" class="field-input" aria-label="Employment type">
							<option value="" disabled>Choose employment type</option>
							<option v-for="type in data.employment_types" :key="type">{{ type }}</option>
						</select>
					</label>
					<label class="field-label">Reason for employee change<textarea v-model.trim="reportingReason" class="field-input" minlength="10" required rows="2" /></label>
					<div class="flex justify-end"><button class="btn-primary" :disabled="busy">Save employee reporting</button></div>
				</template>
			</form>
		</template>
	</div>
</template>

<script setup>
import { onMounted, reactive, ref } from "vue";
import { RouterLink } from "vue-router";
import { call } from "../../lib/frappe";

defineProps({ opensRecords: { type: Boolean, default: false } });

const API = "volunteering.volunteering.hr_resources.";
const data = ref(null), guide = reactive({}), reason = ref("");
const employee = ref(""), reporting = ref(null), reportingReason = ref("");
const busy = ref(false), error = ref(""), notice = ref("");

async function run(work) {
	if (busy.value) return;
	busy.value = true;
	error.value = "";
	notice.value = "";
	try {
		await work();
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		busy.value = false;
		// The forms here are long and the message is above them.
		if (error.value || notice.value) window.scrollTo({ top: 0, behavior: "smooth" });
	}
}

const publish = () => run(async () => {
	const result = await call(`${API}save_charter`, { settings: { ...guide }, expected_revision: data.value.revision, reason: reason.value });
	data.value = { ...data.value, ...result };
	reason.value = "";
	notice.value = "Staff guide published.";
});

const loadReporting = () => run(async () => {
	reporting.value = null;
	reportingReason.value = "";
	if (!employee.value) return;
	const current = await call(`${API}get_employee_reporting`, { employee: employee.value });
	reporting.value = { ...current, reports_to: current.reports_to || "" };
});

const saveReporting = () => run(async () => {
	const { reports_to, designation, employment_type, modified } = reporting.value;
	const saved = await call(`${API}save_employee_reporting`, {
		employee: employee.value, reports_to, designation, employment_type: employment_type || undefined,
		expected_modified: modified, reason: reportingReason.value,
	});
	reporting.value = { ...saved, reports_to: saved.reports_to || "" };
	reportingReason.value = "";
	notice.value = "Employee role and reporting updated.";
});

onMounted(() => run(async () => {
	data.value = await call(`${API}get_people_centre`);
	Object.assign(guide, JSON.parse(JSON.stringify(data.value.settings)));
}));
</script>
