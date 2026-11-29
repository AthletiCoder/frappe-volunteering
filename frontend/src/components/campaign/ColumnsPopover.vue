<template>
	<div ref="root" class="cd-pop w-[20rem] p-1.5" role="dialog" aria-label="Columns" @keydown.esc.stop="$emit('close')">
		<div class="px-2 pb-1 pt-2">
			<p class="font-display text-[15px] font-semibold text-ink">Columns</p>
			<p class="text-xs text-muted">Changes apply to “{{ viewName }}”</p>
		</div>

		<p class="cd-pop__section">Shown</p>
		<div class="cd-pop__item text-[color:var(--ink-2)]">
			<Icon name="pin" size="sm" class="text-muted" />
			<span class="cd-pop__icon"><Icon name="user" size="sm" /></span>
			<span class="flex-1 font-medium">Name</span>
			<span class="text-xs text-muted">Always first</span>
		</div>
		<ul class="max-h-[16rem] overflow-y-auto" aria-label="Shown columns">
			<li
				v-for="(key, index) in columns"
				:key="key"
				class="cd-pop__item group cursor-grab"
				:class="{ 'opacity-40': dragFrom === index, 'cd-pop__item--over': dragOver === index && dragFrom !== index }"
				draggable="true"
				@dragstart="onDragStart(index, $event)"
				@dragover.prevent="dragOver = index"
				@dragleave="dragOver = null"
				@drop.prevent="onDrop(index)"
				@dragend="dragFrom = dragOver = null"
			>
				<Icon name="grip" size="sm" class="text-muted" />
				<span class="cd-pop__icon" :class="{ 'cd-pop__icon--campaign': isQuestion(key) }"><Icon :name="iconFor(key)" size="sm" /></span>
				<span class="min-w-0 flex-1 truncate font-medium text-[color:var(--ink-2)]">{{ labelFor(key) }}</span>
				<button type="button" class="cd-reveal btn-ghost !p-1" :aria-label="`Move ${labelFor(key)} up`" :disabled="index === 0" @click="move(index, index - 1)"><Icon name="chevron-down" size="sm" class="rotate-180" /></button>
				<button type="button" class="cd-reveal btn-ghost !p-1" :aria-label="`Hide ${labelFor(key)}`" @click="hide(key)"><Icon name="eye-off" size="sm" /></button>
			</li>
		</ul>

		<div class="mt-1.5 border-t border-line px-1 pb-0.5 pt-2.5">
			<label class="relative block">
				<span class="sr-only">Add a column</span>
				<Icon name="plus" size="sm" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
				<input ref="search" v-model.trim="query" class="field-input !mt-0 !py-2 pl-9" placeholder="Add a column" @keydown.enter.prevent="onEnter" />
			</label>
		</div>

		<div class="max-h-[15rem] overflow-y-auto">
			<template v-for="group in hiddenGroups" :key="group.id">
				<p class="cd-pop__section">{{ group.label }}</p>
				<button v-for="field in group.fields" :key="field.key" type="button" class="cd-pop__item group w-full text-left" @click="add(field.key)">
					<span class="w-4"></span>
					<span class="cd-pop__icon" :class="{ 'cd-pop__icon--campaign': field.group === 'campaign' }"><Icon :name="iconFor(field.key)" size="sm" /></span>
					<span class="min-w-0 flex-1 truncate font-medium text-[color:var(--ink-2)]">{{ field.label }}</span>
					<Icon name="plus" size="sm" class="cd-reveal text-muted" />
				</button>
			</template>
			<button v-if="canCreate" type="button" class="cd-pop__item mt-1 w-full text-left" :disabled="creating" @click="create">
				<span class="w-4"></span>
				<span class="cd-pop__icon cd-pop__icon--campaign"><Icon name="spark" size="sm" /></span>
				<span class="min-w-0 flex-1">
					<span class="block font-semibold text-navy-900">{{ creating ? "Adding…" : `Ask “${query}” in this campaign` }}</span>
					<span class="block text-xs text-muted">Adds a question every participant can answer</span>
				</span>
			</button>
			<p v-if="query && !hiddenGroups.length && !canCreate" class="px-3 py-3 text-sm text-muted">That column is already shown.</p>
			<p v-if="error" class="px-3 pb-2 text-xs text-bad" role="alert">{{ error }}</p>
		</div>
	</div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from "vue";
import Icon from "../Icon.vue";
import { isQuestion, moveItem } from "../../lib/campaignDashboard";
import { columnIcon } from "./columnIcons";

const props = defineProps({
	columns: { type: Array, required: true },
	fields: { type: Array, required: true },
	viewName: { type: String, default: "" },
	focusSearch: Boolean,
	createQuestion: { type: Function, required: true },
});
const emit = defineEmits(["update:columns", "close"]);

const query = ref("");
const search = ref(null);
const creating = ref(false);
const error = ref("");
const dragFrom = ref(null);
const dragOver = ref(null);

const byKey = computed(() => Object.fromEntries(props.fields.map((field) => [field.key, field])));
const labelFor = (key) => byKey.value[key]?.label || key.replace(/^q:/, "");
const iconFor = (key) => columnIcon(byKey.value[key] || { key });

const hiddenGroups = computed(() => {
	const q = query.value.toLowerCase();
	const hidden = props.fields.filter((field) => !props.columns.includes(field.key) && field.label.toLowerCase().includes(q));
	return [
		{ id: "participant", label: "Participant fields", fields: hidden.filter((field) => field.group === "participant") },
		{ id: "campaign", label: "This campaign's questions", fields: hidden.filter((field) => field.group === "campaign") },
	].filter((group) => group.fields.length);
});
const canCreate = computed(() => {
	const q = query.value.toLowerCase();
	return Boolean(q) && q !== "name" && !props.fields.some((field) => field.label.toLowerCase() === q);
});

function hide(key) {
	emit("update:columns", props.columns.filter((column) => column !== key));
}
function add(key) {
	emit("update:columns", [...props.columns, key]);
	query.value = "";
}
function move(from, to) {
	if (to < 0 || to >= props.columns.length) return;
	emit("update:columns", moveItem(props.columns, from, to));
}
function onDragStart(index, event) {
	dragFrom.value = index;
	event.dataTransfer.effectAllowed = "move";
	event.dataTransfer.setData("text/plain", String(index));
}
function onDrop(index) {
	if (dragFrom.value !== null && dragFrom.value !== index) move(dragFrom.value, index);
	dragFrom.value = dragOver.value = null;
}
async function create() {
	creating.value = true;
	error.value = "";
	try {
		const field = await props.createQuestion(query.value);
		if (field) add(field.key);
	} catch (err) {
		error.value = err.message || "Couldn't add that column.";
	} finally {
		creating.value = false;
	}
}
function onEnter() {
	const first = hiddenGroups.value[0]?.fields[0];
	if (first) add(first.key);
	else if (canCreate.value) create();
}

onMounted(async () => {
	if (props.focusSearch) {
		await nextTick();
		search.value?.focus();
	}
});
</script>
