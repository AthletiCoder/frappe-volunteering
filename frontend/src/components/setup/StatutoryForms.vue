<template>
	<div class="space-y-5">
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="notice" class="message-success" role="status">{{ notice }}</p>
		<p v-if="!data && !error" class="text-sm text-muted" role="status">Loading forms…</p>
		<template v-if="data">
			<section class="form-card space-y-5" aria-labelledby="download-form">
				<div>
					<h2 id="download-form" class="form-title">Download a form</h2>
					<p class="mt-1 text-sm text-muted">Made from the records in Home at that moment.</p>
				</div>
				<form class="space-y-4" @submit.prevent="download('pdf')">
					<div class="form-grid">
						<label class="field-label">Form<select v-model="form.id" class="field-input" :disabled="!!busy"><option v-for="item in data.forms" :key="item.id" :value="item.id">{{ item.title }}: {{ item.name }}</option></select></label>
						<label v-if="chosen.period === 'month'" class="field-label">Month<input v-model="form.month" class="field-input" type="month" :max="data.today.slice(0, 7)" required :disabled="!!busy" /></label>
						<label v-if="chosen.period === 'year' && data.years.length" class="field-label">Leave year<select v-model.number="form.year" class="field-input" :disabled="!!busy" @change="load(form.year)"><option v-for="year in data.years" :key="year" :value="year">{{ year }}</option></select></label>
						<label v-if="chosen.person && data.years.length" class="field-label">Employee<select v-model="form.employee" class="field-input" :disabled="!!busy"><option value="">Everyone</option><option v-for="person in data.people" :key="person.employee" :value="person.employee">{{ person.employee_name }}</option></select></label>
					</div>
					<label v-if="chosen.period !== 'year'" class="flex items-start gap-2 text-sm text-ink"><input v-model="form.volunteers" type="checkbox" class="mt-1" :disabled="!!busy" /> Include unpaid staff</label>
					<p v-if="chosen.period === 'year' && !data.years.length" class="text-sm text-muted">Available from 1 January 2027, when the new leave policy starts.</p>
					<template v-else>
						<p v-if="chosen.blank" class="text-sm text-muted">{{ chosen.blank }}</p>
						<p v-if="chosen.id === 'P' && !data.notices.length" class="text-sm text-muted">Nobody started {{ form.year }} with 45 days of earned leave.</p>
						<div v-else class="flex flex-wrap gap-2">
							<button class="btn-primary" :disabled="!!busy">{{ busy === "pdf" ? "Preparing…" : "Download PDF" }}</button>
							<button type="button" class="btn-secondary" :disabled="!!busy" @click="download('excel')">{{ busy === "excel" ? "Preparing…" : "Download Excel" }}</button>
						</div>
					</template>
				</form>
			</section>

			<section v-if="data.notices.length" class="form-card space-y-4" aria-labelledby="leave-notices">
				<div>
					<h2 id="leave-notices" class="form-title">Leave limit notices for {{ form.year }}</h2>
					<p class="mt-1 text-sm text-muted">These employees started the year with the most earned leave they can keep. Give each of them Form P early in the first quarter.</p>
				</div>
				<ul class="divide-y divide-line border-y border-line">
					<li v-for="row in data.notices" :key="row.name" class="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3">
						<div class="min-w-0"><p class="font-medium text-ink">{{ row.employee_name }}</p><p class="text-sm" :class="row.sent_on ? 'text-ok' : 'text-muted'">{{ number(row.days) }} days · {{ row.sent_on ? `Given on ${timeDate(row.sent_on)}` : "Not given yet" }}</p></div>
						<div class="flex flex-wrap gap-2">
							<button type="button" class="btn-secondary" :aria-label="`Download the notice for ${row.employee_name}`" :disabled="!!busy" @click="fetchFile({ form: 'P', kind: 'pdf', year: form.year, employee: row.employee })">Download</button>
							<button v-if="!row.sent_on" type="button" class="btn-primary" :aria-label="`${row.has_login ? 'Send to' : 'Mark as given to'} ${row.employee_name}`" :disabled="!!busy" @click="send(row)">{{ row.has_login ? "Send in Home" : "Mark as given" }}</button>
						</div>
					</li>
				</ul>
			</section>

			<form class="form-card space-y-4" aria-labelledby="form-details" @submit.prevent="saveDetails">
				<div>
					<h2 id="form-details" class="form-title">Details printed on the forms</h2>
					<p class="mt-1 text-sm text-muted">The establishment is {{ data.establishment }}. Anything empty here is left blank on the forms.</p>
				</div>
				<div class="form-grid">
					<label v-for="field in DETAILS" :key="field.id" class="field-label">{{ field.label }}<input v-model.trim="details[field.id]" class="field-input" maxlength="140" :disabled="!!busy" /></label>
				</div>
				<label class="field-label">Address of the establishment<textarea v-model.trim="details.address" class="field-input" rows="2" maxlength="500" :disabled="!!busy" /></label>
				<button class="btn-primary" :disabled="busy || !detailsChanged">Save details</button>
			</form>
		</template>
	</div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { saveFile } from "../../lib/downloads.js";
import { call } from "../../lib/frappe";
import { timeDate } from "../../lib/timeRequests.js";

const API = "volunteering.volunteering.statutory_forms.";
const DETAILS = [
	{ id: "employer_name", label: "Name of the employer" },
	{ id: "owner_name", label: "Name of the owner" },
	{ id: "manager_name", label: "Authorised person or manager" },
	{ id: "pan_tan", label: "PAN or TAN" },
	{ id: "registration_number", label: "Registration number (LIN)" },
];
const data = ref(null), error = ref(""), notice = ref(""), busy = ref("");
const form = reactive({ id: "O", year: null, month: "", employee: "", volunteers: false });
const details = reactive({});
const chosen = computed(() => data.value.forms.find((item) => item.id === form.id));
const detailsChanged = computed(() => Object.keys(data.value.details).some((key) => (details[key] || "") !== data.value.details[key]));
const number = (value) => Number(value).toLocaleString("en-IN", { maximumFractionDigits: 3 });

function use(value) {
	data.value = value;
	if (!form.month) form.month = value.today.slice(0, 7);
	if (!value.years.includes(form.year)) form.year = value.years[0] || null;
	if (!value.people.some((person) => person.employee === form.employee)) form.employee = "";
}
async function run(name, work, message = "") {
	if (busy.value) return;
	busy.value = name;
	error.value = notice.value = "";
	try {
		await work();
		notice.value = message;
	} catch (e) {
		error.value = e.message;
	} finally {
		busy.value = "";
	}
}
const load = (year) => run("load", async () => use(await call(`${API}get_statutory_forms`, { year: year || 0 })));
const fetchFile = (args) => run(args.kind, async () => saveFile(await call(`${API}download_statutory_form`, args)));
const download = (kind) => fetchFile({
	form: form.id, kind, year: form.year || 0, month: form.month, employee: chosen.value.person ? form.employee : "", volunteers: form.volunteers ? 1 : 0,
});
const send = (row) => run("send", async () => use(await call(`${API}send_leave_notice`, { name: row.name })), row.has_login ? `Notice sent to ${row.employee_name}.` : `Marked as given to ${row.employee_name}.`);
const saveDetails = () => run("details", async () => {
	const saved = await call(`${API}save_form_details`, { details });
	data.value = { ...data.value, details: saved.details };
	Object.assign(details, saved.details);
}, "Details saved.");
onMounted(async () => {
	await load();
	if (data.value) Object.assign(details, data.value.details);
});
</script>
