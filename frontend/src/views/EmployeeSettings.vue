<template>
	<div class="mx-auto max-w-5xl space-y-5 pb-6">
		<PageHeader title="Departments, grades and designations" eyebrow="HR management" subtitle="Manage the options shown on employee records.">
			<template #actions><RouterLink to="/hr-management" class="btn-back">Back to employees</RouterLink></template>
		</PageHeader>

		<p v-if="loading" class="text-muted" role="status">Loading employee settings…</p>
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="success" class="message-success" role="status">{{ success }}</p>

		<template v-if="lists">
			<nav aria-label="Departments, grades and designations" class="grid grid-cols-2 gap-2 sm:grid-cols-4">
				<button
					v-for="(option, key) in categories" :key="key" type="button"
					class="flex min-h-11 items-center justify-between gap-2 rounded-xl border px-3 py-2 text-left text-sm font-semibold"
					:class="kind === key ? 'border-accent bg-soft text-accent' : 'border-line bg-panel text-ink hover:bg-soft'"
					:aria-pressed="kind === key" :disabled="saving" @click="selectKind(key)"
				>
					{{ option.plural }} <span class="text-xs tabular-nums text-muted">{{ lists[key].length }}</span>
				</button>
			</nav>

			<section class="kit-panel overflow-hidden" :aria-label="category.plural">
				<div class="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4 sm:px-5">
					<div>
						<h2 class="text-lg font-semibold text-ink">{{ category.plural }}</h2>
						<RouterLink v-if="kind === 'grades'" to="/expense-approval-limits" class="text-sm text-accent underline">
							Set approval limits
						</RouterLink>
						<p v-else-if="kind === 'employment_types'" class="mt-1 text-sm text-muted">
						Use a name starting with “Unpaid” for unpaid staff.
						</p>
					</div>
					<button type="button" class="btn-primary" :disabled="saving" @click="openEditor()">
						Add {{ category.singular.toLowerCase() }}
					</button>
				</div>

				<form v-if="editor" class="space-y-3 border-b border-line bg-soft p-4 sm:px-5" @submit.prevent="save">
					<h3 class="font-semibold text-ink">{{ editor.name ? `Rename ${editor.originalLabel}` : `New ${category.singular.toLowerCase()}` }}</h3>
					<div class="flex flex-wrap items-end gap-3">
						<label class="field-label min-w-0 flex-[1_1_15rem]">
							Name
							<input ref="nameInput" v-model.trim="editor.label" class="field-input" maxlength="140" required :disabled="saving" />
						</label>
						<div class="flex flex-wrap gap-2">
							<button type="button" class="btn-secondary" :disabled="saving" @click="editor = null">Cancel</button>
							<button type="submit" class="btn-primary" :disabled="saving || !editor.label || editor.label === editor.originalLabel">
								{{ saving ? "Saving…" : editor.name ? "Save name" : "Add to list" }}
							</button>
						</div>
					</div>
					<p v-if="editor.name && editor.employeeCount" class="text-sm text-muted">
						{{ employeeCount(editor.employeeCount) }} will keep this assignment under the new name.
					</p>
				</form>

				<div class="border-b border-line px-4 py-3 sm:px-5">
					<label class="field-label block max-w-sm">
						<span class="sr-only">Find {{ category.plural.toLowerCase() }}</span>
						<input v-model.trim="search" type="search" class="field-input !mt-0" :placeholder="`Find ${category.plural.toLowerCase()}`" />
					</label>
				</div>
				<p v-if="!visibleRows.length" class="px-4 py-8 text-center text-sm text-muted">
					{{ search ? "No options match your search." : "No options have been added yet." }}
				</p>
				<ul v-else class="divide-y divide-line">
					<li v-for="row in visibleRows" :key="row.name" class="flex items-center justify-between gap-3 px-4 py-3 sm:px-5">
						<div class="min-w-0">
							<p class="break-words text-sm font-semibold text-ink">{{ row.label }}</p>
							<p class="mt-0.5 text-xs text-muted">
								{{ employeeCount(row.employee_count) }}<template v-if="kind === 'employment_types'"> · {{ row.is_unpaid ? "Unpaid" : "Paid" }}</template>
							</p>
						</div>
						<span v-if="row.built_in" class="shrink-0 rounded-lg bg-soft px-2 py-1 text-xs text-muted">Built-in</span>
						<button v-else type="button" class="btn-secondary shrink-0" :aria-label="`Rename ${row.label}`" :disabled="saving" @click="openEditor(row)">
							Rename
						</button>
					</li>
				</ul>
			</section>
		</template>
	</div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from "vue";
import PageHeader from "../components/PageHeader.vue";
import { call } from "../lib/frappe";

const API = "volunteering.volunteering.people_management.";
const categories = {
	departments: { singular: "Department", plural: "Departments" },
	designations: { singular: "Designation", plural: "Designations" },
	grades: { singular: "Grade", plural: "Grades" },
	employment_types: { singular: "Employment type", plural: "Employment types" },
};
const kind = ref("departments");
const lists = ref(null);
const loading = ref(true);
const saving = ref(false);
const search = ref("");
const error = ref("");
const success = ref("");
const editor = ref(null);
const nameInput = ref(null);
const category = computed(() => categories[kind.value]);
const visibleRows = computed(() => (lists.value?.[kind.value] || []).filter(
	(row) => row.label.toLowerCase().includes(search.value.toLowerCase()),
));

function employeeCount(count) {
	return count === 1 ? "1 employee" : `${count} employees`;
}

function selectKind(value) {
	kind.value = value;
	search.value = "";
	editor.value = null;
	error.value = "";
	success.value = "";
}

async function openEditor(row) {
	editor.value = {
		name: row?.name,
		label: row?.label || "",
		originalLabel: row?.label || "",
		modified: row?.modified,
		employeeCount: row?.employee_count || 0,
	};
	error.value = "";
	success.value = "";
	await nextTick();
	nameInput.value?.focus();
}

async function save() {
	saving.value = true;
	error.value = "";
	const { name, label, modified } = editor.value;
	try {
		lists.value[kind.value] = await call(`${API}save_employee_option`, { kind: kind.value, label, name, expected_modified: modified });
		success.value = name ? `Renamed to ${label}.` : `Added ${label}.`;
		editor.value = null;
		search.value = "";
	} catch (err) {
		error.value = err.message;
	} finally {
		saving.value = false;
	}
}

onMounted(async () => {
	try {
		lists.value = await call(`${API}get_employee_settings`);
	} catch (err) {
		error.value = err.message;
	} finally {
		loading.value = false;
	}
});
</script>
