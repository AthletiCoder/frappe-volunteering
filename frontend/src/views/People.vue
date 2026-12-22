<template>
	<div class="mx-auto max-w-6xl space-y-5 pb-6">
		<PageHeader :title="title" eyebrow="People" :subtitle="subtitle">
			<template #actions>
				<template v-if="employee">
					<RouterLink v-if="person?.status === 'Active' && (access.record || access.leave || report)" :to="{ path: '/team-time', query: { view: 'month', employee } }" class="btn-secondary">Attendance and work logs</RouterLink>
					<RouterLink :to="{ path: '/people', query: listQuery }" class="btn-back">Back to People</RouterLink>
				</template>
				<RouterLink v-else-if="access.record" to="/people/new" class="btn-primary">Add employee</RouterLink>
			</template>
		</PageHeader>

		<p v-if="loading" class="text-muted" role="status">Loading people…</p>
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="notice" class="message-success" role="status">{{ notice }}</p>

		<template v-if="data && employee">
			<p v-if="!person || !tabs.length" class="message-error" role="alert">You cannot open this employee, or they are no longer in your list.</p>
			<template v-else>
				<div v-if="tabs.length > 1" class="segmented" role="tablist" aria-label="Employee details">
					<button v-for="item in tabs" :key="item.id" type="button" role="tab" :aria-selected="tab === item.id"
						:class="tab === item.id ? 'btn-primary' : 'btn-secondary'" @click="openTab(item.id)">{{ item.label }}</button>
				</div>
				<!-- Tabs stay loaded for one employee, so switching between them keeps unsaved entries. -->
				<div :key="employee === added ? 'new' : employee">
					<KeepAlive>
						<PersonRecord v-if="tab === 'record'" :employee="employee" @saving="notice = ''" @saved="recordSaved" />
						<PersonBank v-else-if="tab === 'bank'" :employee="employee" />
						<PersonLeave v-else-if="tab === 'leave'" :key="String(person.leave_applies) + person.status" :person="person" :today="data.today" />
						<PersonSalary v-else-if="tab === 'salary'" :employee="employee" />
						<PersonOverview v-else :person="report" @changed="report.advance_control = $event" />
					</KeepAlive>
				</div>
			</template>
		</template>

		<template v-else-if="data">
			<div v-if="hasDirectory && data.has_team" class="segmented" role="tablist" aria-label="People views">
				<button type="button" role="tab" :aria-selected="view === 'all'" :class="view === 'all' ? 'btn-primary' : 'btn-secondary'" @click="openView('all')">Everyone</button>
				<button type="button" role="tab" :aria-selected="view === 'team'" :class="view === 'team' ? 'btn-primary' : 'btn-secondary'" @click="openView('team')">My team</button>
			</div>

			<section v-if="view === 'team'" class="space-y-2" aria-labelledby="my-team">
				<div class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
					<h2 id="my-team" class="text-base font-semibold text-ink">My team</h2>
					<span class="text-sm text-muted">{{ countLabel(team.length) }}</span>
				</div>
				<div class="kit-panel overflow-hidden">
					<RouterLink v-for="row in team" :key="row.employee" :to="{ path: `/people/${encodeURIComponent(row.employee)}`, query: { view: 'team', tab: 'overview' } }" class="directory-card dir-row">
						<Avatar :name="row.employee_name" />
						<span class="min-w-0">
							<strong class="block truncate text-sm text-ink">{{ row.employee_name }}</strong>
							<span class="block truncate text-xs text-muted">{{ [row.designation, ...(row.additional_designations || []), row.department].filter(Boolean).join(" · ") || row.employee }}</span>
						</span>
						<span class="dir-row__meta truncate">Today: {{ row.attendance.today.status }}<template v-if="waiting(row)"> · {{ waiting(row) }} waiting</template></span>
						<span :class="pillClass(row.advance_control.frozen ? 'bad' : 'ok')">{{ row.advance_control.frozen ? "Advances frozen" : row.status }}</span>
						<Icon name="arrow-right" size="sm" class="dir-row__arrow" />
					</RouterLink>
				</div>
			</section>

			<section v-else class="min-w-0 space-y-6" aria-label="Employees">
				<div class="kit-panel grid items-end gap-4 p-4 sm:grid-cols-[minmax(0,1fr)_16rem]">
					<label class="field-label min-w-0">
						Find an employee
						<span class="relative mt-1 block">
							<Icon name="search" size="sm" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
							<input v-model.trim="search" class="field-input !mt-0 pl-9" type="search" :placeholder="access.record ? 'Name, employee ID, email or department' : 'Name or employee ID'" />
						</span>
					</label>
					<label class="field-label min-w-0">
						Employee view
						<select v-model="status" aria-label="Employee view" class="field-input">
							<option v-for="option in views" :key="option.value" :value="option.value">{{ option.label }} ({{ option.count }})</option>
						</select>
					</label>
				</div>
				<p v-if="wantedTab" class="text-sm text-muted">Choose an employee to open {{ wantedTab.label.toLowerCase() }}.</p>
				<section v-for="group in groups" :key="group.value" class="space-y-2" :aria-label="group.label">
					<div class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
						<h2 class="text-base font-semibold text-ink">{{ group.label }}</h2>
						<span class="text-sm text-muted">{{ countLabel(group.people.length) }}</span>
					</div>
					<div v-if="!group.people.length" class="kit-panel px-4 py-5 text-sm text-muted">{{ search ? "No employees match this search." : "No employees in this view." }}</div>
					<div v-else class="kit-panel overflow-hidden">
						<RouterLink v-for="row in group.people" :key="row.name" :to="{ path: `/people/${encodeURIComponent(row.name)}`, query: listQuery }" class="directory-card dir-row">
							<Avatar :name="row.employee_name" />
							<span class="min-w-0">
								<strong class="block truncate text-sm text-ink">{{ row.employee_name }}</strong>
								<span class="block truncate text-xs text-muted">{{ row.name }}<template v-if="row.user_id"> · {{ row.user_id }}</template></span>
							</span>
							<span class="dir-row__meta truncate">{{ access.record ? details(row) || "Employment details not assigned" : "" }}</span>
							<span :class="pillClass(employeeTone(row.status))">{{ row.status }}</span>
							<Icon name="arrow-right" size="sm" class="dir-row__arrow" />
						</RouterLink>
					</div>
				</section>
			</section>
		</template>
	</div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import Avatar from "../components/Avatar.vue";
import Icon from "../components/Icon.vue";
import PageHeader from "../components/PageHeader.vue";
import PersonBank from "../components/people/PersonBank.vue";
import PersonLeave from "../components/people/PersonLeave.vue";
import PersonOverview from "../components/people/PersonOverview.vue";
import PersonRecord from "../components/people/PersonRecord.vue";
import PersonSalary from "../components/people/PersonSalary.vue";
import { call } from "../lib/frappe";
import { directoryGroups, directoryViews, employeeTone, personTabs, PERSON_TABS } from "../lib/people.js";
import { pillClass } from "../lib/tones.js";

const route = useRoute(), router = useRouter();
const data = ref(null), team = ref([]), loading = ref(true), error = ref(""), notice = ref("");
const search = ref(""), status = ref("Active");
// The employee just added: their form stays open instead of reloading under the user.
const added = ref("");

const access = computed(() => data.value?.tabs || {});
const hasDirectory = computed(() => Object.values(access.value).some(Boolean));
const view = computed(() => (data.value?.has_team && (route.query.view === "team" || !hasDirectory.value) ? "team" : "all"));
const employee = computed(() => route.params.employee || "");
const report = computed(() => team.value.find((row) => row.employee === employee.value) || null);
const person = computed(() => {
	if (employee.value === "new") return { name: "new", employee_name: "Add employee" };
	return data.value?.people.find((row) => row.name === employee.value)
		|| (report.value && { name: report.value.employee, employee_name: report.value.employee_name, status: report.value.status });
});
const tabs = computed(() => personTabs(access.value, person.value, Boolean(report.value)));
const tab = computed(() => (tabs.value.find((item) => item.id === route.query.tab) || tabs.value[0])?.id);
// Keeps "open everyone's bank details" and the team view while moving between people.
const listQuery = computed(() => (route.query.view === "team" ? { view: "team" } : wantedTab.value ? { tab: wantedTab.value.id } : {}));
const wantedTab = computed(() => PERSON_TABS.find((item) => item.id !== "record" && item.id === route.query.tab && access.value[item.id]) || null);
const views = computed(() => directoryViews(data.value.people));
const groups = computed(() => directoryGroups(data.value.people, status.value, search.value));

const title = computed(() => (employee.value ? person.value?.employee_name || "Employee" : "People"));
const subtitle = computed(() => {
	if (employee.value === "new") return "Create the employee record first. Bank details, leave and salary follow once it is saved.";
	if (employee.value) return [person.value?.name, person.value?.designation || report.value?.designation, person.value?.status !== "Active" && person.value?.status].filter(Boolean).join(" · ");
	return hasDirectory.value ? "Open an employee to see and change their details in one place." : "The people who report to you. Salary and bank details stay private.";
});
const countLabel = (count) => `${count} ${count === 1 ? "employee" : "employees"}`;
const details = (row) => [row.designation, ...(row.additional_designations || []), row.grade, row.department].filter(Boolean).join(" · ");
const waiting = (row) => row.requests.leave_pending + row.requests.wfh_pending + row.requests.attendance_fixes_pending;

const openTab = (id) => router.replace({ query: { ...route.query, tab: id } });
const openView = (id) => router.replace({ query: id === "team" ? { view: "team" } : {} });

async function load() {
	const result = await call("volunteering.volunteering.people.get_people");
	if (result.has_team) team.value = (await call("volunteering.volunteering.team_portal.get_team_dashboard")).team;
	data.value = result;
}

async function recordSaved(saved) {
	try {
		await load();
		if (employee.value === "new") {
			added.value = saved.name;
			await router.replace(`/people/${encodeURIComponent(saved.name)}`);
		}
		notice.value = `${saved.employee_name} was saved.`;
		window.scrollTo({ top: 0, behavior: "smooth" });
	} catch (e) {
		error.value = e.message || String(e);
	}
}

watch([employee, tab], () => { notice.value = ""; }, { flush: "sync" });
watch(employee, (name) => {
	if (name !== added.value) added.value = "";
	window.scrollTo({ top: 0 });
});

onMounted(async () => {
	try {
		await load();
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		loading.value = false;
	}
});
</script>
