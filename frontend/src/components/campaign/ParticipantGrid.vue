<template>
	<div ref="root" class="relative">
		<div v-if="selected.length" class="cd-bulk mb-2" role="region" aria-label="Change selected participants">
			<span class="text-sm font-semibold text-navy-900">{{ selected.length }} selected</span>
			<label v-for="field in bulkFields" :key="field.key" class="cd-bulk__select">
				<span class="sr-only">Set {{ field.label }}</span>
				<select :value="''" @change="onBulk(field.key, $event)">
					<option value="" disabled>Set {{ field.label.toLowerCase() }}…</option>
					<option v-for="option in field.options" :key="option" :value="option">{{ option }}</option>
				</select>
			</label>
			<button type="button" class="btn-ghost ml-auto !py-1 text-sm font-semibold" @click="$emit('update:selected', [])">Clear</button>
		</div>

		<div v-if="filterChips.length" class="mb-2 flex flex-wrap items-center gap-1.5">
			<span class="text-xs text-muted">Filtered by</span>
			<button v-for="chip in filterChips" :key="chip.key" type="button" class="cd-filter-chip" @click="clearFilter(chip.key)">
				{{ chip.label }} <Icon name="close" size="sm" />
				<span class="sr-only">Remove filter</span>
			</button>
		</div>

		<div
			ref="scroller"
			class="cd-grid kit-panel"
			tabindex="0"
			role="grid"
			:aria-rowcount="displayRows.length + 1"
			aria-label="Participants"
			@keydown="onKeydown"
		>
			<table>
				<thead>
					<tr>
						<th class="cd-grid__check">
							<input type="checkbox" :checked="allSelected" :indeterminate.prop="someSelected" aria-label="Select all shown participants" @change="toggleAll" />
						</th>
						<th v-for="(key, c) in allColumns" :key="key" :class="{ 'cd-grid__name': c === 0 }" :aria-sort="sort.key === key ? (sort.dir === 'asc' ? 'ascending' : 'descending') : undefined">
							<span class="inline-flex items-center gap-1">
								{{ c === 0 ? "Name" : labelFor(key) }}
								<Icon v-if="isQuestion(key)" name="spark" size="sm" class="text-todo" aria-label="Campaign question" />
								<Icon v-if="sort.key === key" name="sort" size="sm" :class="sort.dir === 'desc' ? 'rotate-180' : ''" />
								<button type="button" class="cd-grid__menu btn-ghost !p-0.5" data-cd-pop="grid-menu" :aria-label="`${c === 0 ? 'Name' : labelFor(key)} column options`" @click="openMenu(key, $event)"><Icon name="chevron-down" size="sm" /></button>
							</span>
						</th>
						<th class="w-11 !pl-1 !pr-2">
							<button type="button" class="btn-ghost !p-1" data-cd-pop="columns" aria-label="Add a column" @click="$emit('add-column')"><Icon name="plus" size="sm" /></button>
						</th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="(row, r) in displayRows" :key="row.name" :class="{ 'cd-grid__row--selected': selectedSet.has(row.name) }">
						<td class="cd-grid__check">
							<input type="checkbox" :checked="selectedSet.has(row.name)" :aria-label="`Select ${row.display_name}`" @change="toggleRow(row.name)" />
						</td>
						<td
							v-for="(key, c) in allColumns"
							:key="key"
							:data-cell="`${r}-${c}`"
							role="gridcell"
							:class="cellClass(row, key, r, c)"
							@click="onCellClick(r, c)"
							@dblclick="startEdit(r, c)"
						>
							<template v-if="isEditing(r, c) && !isSelect(key)">
								<input
									ref="editor"
									v-model="draft"
									class="cd-grid__editor"
									:type="isNumber(key) ? 'number' : 'text'"
									:step="fieldFor(key).fieldtype === 'Float' ? '0.25' : '1'"
									@keydown.stop="onEditorKey($event, row, key)"
									@blur="commit(row, key, draft, { silent: true })"
								/>
							</template>
							<template v-else-if="c === 0">
								<button type="button" class="cd-grid__person" @click.stop="$emit('open', row.name)">
									<Avatar :name="row.display_name" size="sm" />
									<span class="truncate">{{ row.display_name }}</span>
								</button>
							</template>
							<template v-else>
								<span v-if="isStatus(key) && row[key]" :class="pillClass(statusTone(key, row[key]))">{{ row[key] }}</span>
								<span v-else-if="key === 'temp_phone'" class="inline-flex items-center gap-2">
									<span class="tabular-nums" :class="{ 'text-muted': !row.temp_phone }">{{ row.temp_phone || row.contact_phone || "—" }}</span>
									<a v-if="whatsappLink(row.contact_phone)" :href="whatsappLink(row.contact_phone)" target="_blank" rel="noopener" class="cd-grid__link" :aria-label="`WhatsApp ${row.display_name}`" @click.stop><Icon name="whatsapp" size="sm" /></a>
									<a v-if="callLink(row.contact_phone)" :href="callLink(row.contact_phone)" class="cd-grid__link" :aria-label="`Call ${row.display_name}`" @click.stop><Icon name="phone" size="sm" /></a>
								</span>
								<span v-else-if="key === 'relationship_manager'">{{ row.relationship_manager_name || "—" }}</span>
								<span v-else-if="formatValue(fieldFor(key), row[key]) !== ''">{{ formatValue(fieldFor(key), row[key]) }}</span>
								<span v-else class="text-muted">—</span>
							</template>
							<span v-if="stateOf(row, key) === 'saving'" class="cd-grid__state" aria-label="Saving"></span>
						</td>
						<td></td>
					</tr>
					<tr v-if="!displayRows.length">
						<td :colspan="allColumns.length + 2" class="!py-12 text-center">
							<p class="font-semibold text-ink">{{ emptyTitle }}</p>
							<p class="mt-1 text-sm text-muted">{{ emptyHint }}</p>
						</td>
					</tr>
				</tbody>
			</table>
		</div>
		<p class="mt-2 hidden text-xs text-muted md:block">Arrow keys move · Enter edits · Esc cancels · Tab saves and moves right</p>

		<div v-if="picker" class="cd-pop fixed z-40 p-1.5" :style="{ top: `${picker.y}px`, left: `${picker.x}px`, minWidth: `${picker.w}px` }" role="listbox" data-cd-pop="grid-picker" :aria-label="labelFor(picker.key)">
			<button
				v-for="(option, i) in pickerOptions"
				:key="option || 'blank'"
				type="button"
				role="option"
				:aria-selected="option === (picker.row[picker.key] || '')"
				class="cd-pop__item w-full justify-between"
				:class="{ 'bg-soft': i === picker.index }"
				@mouseenter="picker.index = i"
				@click="choose(option)"
			>
				<span v-if="option" :class="isStatus(picker.key) ? pillClass(statusTone(picker.key, option)) : 'font-medium text-ink'">{{ option }}</span>
				<span v-else class="text-muted">Clear</span>
				<Icon v-if="option === (picker.row[picker.key] || '')" name="check" size="sm" class="text-navy-600" />
			</button>
		</div>

		<div v-if="menu" class="cd-pop fixed z-40 w-[13.5rem] p-1.5" :style="{ top: `${menu.y}px`, left: `${menu.x}px` }" role="menu" data-cd-pop="grid-menu" @keydown.esc="menu = null">
			<p class="cd-pop__section !pt-1.5">{{ menu.key === NAME_KEY ? "Name" : labelFor(menu.key) }}</p>
			<button type="button" role="menuitem" class="cd-pop__item w-full" @click="setSort(menu.key, 'asc')"><Icon name="sort" size="sm" class="text-muted" /> Sort A to Z</button>
			<button type="button" role="menuitem" class="cd-pop__item w-full" @click="setSort(menu.key, 'desc')"><Icon name="sort" size="sm" class="rotate-180 text-muted" /> Sort Z to A</button>
			<template v-if="menu.key !== NAME_KEY">
				<div class="my-1 border-t border-line"></div>
				<p class="cd-pop__section !pt-1">Show only</p>
				<div class="max-h-44 overflow-y-auto">
					<button v-for="option in filterOptions(menu.key)" :key="option.label" type="button" role="menuitem" class="cd-pop__item w-full" @click="setFilter(menu.key, option.filter)">
						<Icon name="filter" size="sm" class="text-muted" /> {{ option.label }}
					</button>
				</div>
				<div class="my-1 border-t border-line"></div>
				<button type="button" role="menuitem" class="cd-pop__item w-full" :disabled="menuIndex <= 0" @click="moveColumn(-1)"><Icon name="arrow-left" size="sm" class="text-muted" /> Move left</button>
				<button type="button" role="menuitem" class="cd-pop__item w-full" :disabled="menuIndex >= columns.length - 1" @click="moveColumn(1)"><Icon name="arrow-right" size="sm" class="text-muted" /> Move right</button>
				<button type="button" role="menuitem" class="cd-pop__item w-full" @click="hideColumn"><Icon name="eye-off" size="sm" class="text-muted" /> Hide from view</button>
				<button v-if="isQuestion(menu.key)" type="button" role="menuitem" class="cd-pop__item w-full text-bad" @click="deleteQuestion"><Icon name="trash" size="sm" /> Delete question…</button>
			</template>
		</div>
	</div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import Avatar from "../Avatar.vue";
import Icon from "../Icon.vue";
import { pillClass } from "../../lib/tones";
import {
	NAME_KEY,
	callLink,
	formatValue,
	isQuestion,
	moveItem,
	parseInput,
	statusTone,
	whatsappLink,
} from "../../lib/campaignDashboard";

const props = defineProps({
	rows: { type: Array, required: true },
	columns: { type: Array, required: true },
	fields: { type: Array, required: true },
	cellState: { type: Object, default: () => ({}) },
	selected: { type: Array, default: () => [] },
	emptyTitle: { type: String, default: "No one here" },
	emptyHint: { type: String, default: "Try another filter or search." },
});
const emit = defineEmits(["save", "open", "update:columns", "update:selected", "add-column", "delete-question", "bulk"]);

const STATUS_KEYS = new Set(["logging_status", "shipping_status", "status"]);
const NAME_FIELD = { key: NAME_KEY, label: "Name", fieldtype: "Data", editable: false };

const root = ref(null);
const scroller = ref(null);
const editor = ref(null);
const sort = ref({ key: null, dir: "asc" });
const colFilters = ref({});
const active = ref({ r: 0, c: 0 });
const editing = ref(false);
const draft = ref("");
const menu = ref(null);
const picker = ref(null);

const byKey = computed(() => Object.fromEntries(props.fields.map((field) => [field.key, field])));
const fieldFor = (key) => (key === NAME_KEY ? NAME_FIELD : byKey.value[key] || { key, label: key, fieldtype: "Data", editable: false });
const labelFor = (key) => fieldFor(key).label;
const isStatus = (key) => STATUS_KEYS.has(key);
const isSelect = (key) => fieldFor(key).fieldtype === "Select";
const isNumber = (key) => ["Int", "Float"].includes(fieldFor(key).fieldtype);
const allColumns = computed(() => [NAME_KEY, ...props.columns.filter((key) => byKey.value[key])]);
const selectedSet = computed(() => new Set(props.selected));
const bulkFields = computed(() => ["logging_status", "shipping_status", "status"].map((key) => byKey.value[key]).filter(Boolean));
const pickerOptions = computed(() => (picker.value ? ["", ...fieldFor(picker.value.key).options] : []));
const menuIndex = computed(() => (menu.value ? props.columns.indexOf(menu.value.key) : -1));

function sortValue(row, key) {
	const value = key === NAME_KEY ? row.display_name : key === "relationship_manager" ? row.relationship_manager_name : row[key];
	if (isNumber(key)) return Number(value) || 0;
	return String(value ?? "").toLowerCase();
}
function passes(row, key, filter) {
	const value = row[key];
	const empty = value === null || value === undefined || value === "";
	if (filter.mode === "empty") return empty;
	if (filter.mode === "filled") return !empty;
	return String(value ?? "") === filter.value;
}
const displayRows = computed(() => {
	let list = props.rows.filter((row) => Object.entries(colFilters.value).every(([key, filter]) => passes(row, key, filter)));
	if (sort.value.key) {
		const { key, dir } = sort.value;
		const sign = dir === "asc" ? 1 : -1;
		list = [...list].sort((a, b) => {
			const x = sortValue(a, key);
			const y = sortValue(b, key);
			return x < y ? -sign : x > y ? sign : 0;
		});
	}
	return list;
});
const allSelected = computed(() => displayRows.value.length > 0 && displayRows.value.every((row) => selectedSet.value.has(row.name)));
const someSelected = computed(() => !allSelected.value && displayRows.value.some((row) => selectedSet.value.has(row.name)));

const filterChips = computed(() =>
	Object.entries(colFilters.value).map(([key, filter]) => ({
		key,
		label: `${labelFor(key)}: ${filter.mode === "empty" ? "empty" : filter.mode === "filled" ? "filled in" : filter.value}`,
	})),
);
function filterOptions(key) {
	const field = fieldFor(key);
	const options = [];
	if (field.fieldtype === "Select") {
		const present = new Set(props.rows.map((row) => row[key] || ""));
		for (const option of field.options) if (present.has(option)) options.push({ label: option, filter: { mode: "eq", value: option } });
	}
	options.push({ label: "Empty", filter: { mode: "empty" } }, { label: "Filled in", filter: { mode: "filled" } });
	return options;
}
function setFilter(key, filter) {
	colFilters.value = { ...colFilters.value, [key]: filter };
	menu.value = null;
}
function clearFilter(key) {
	const next = { ...colFilters.value };
	delete next[key];
	colFilters.value = next;
}
function setSort(key, dir) {
	sort.value = { key, dir };
	menu.value = null;
}

function openMenu(key, event) {
	const rect = event.currentTarget.getBoundingClientRect();
	const width = 216;
	menu.value = { key, x: Math.max(8, Math.min(rect.right - width, window.innerWidth - width - 8)), y: rect.bottom + 6 };
}
function moveColumn(step) {
	const from = menuIndex.value;
	emit("update:columns", moveItem(props.columns, from, from + step));
	menu.value = null;
}
function hideColumn() {
	emit("update:columns", props.columns.filter((key) => key !== menu.value.key));
	menu.value = null;
}
function deleteQuestion() {
	emit("delete-question", menu.value.key);
	menu.value = null;
}

// Track the latest selection locally so quick successive clicks don't drop rows.
let latestSelected = props.selected;
watch(() => props.selected, (value) => (latestSelected = value));
function toggleRow(name) {
	const next = new Set(latestSelected);
	next.has(name) ? next.delete(name) : next.add(name);
	latestSelected = [...next];
	emit("update:selected", latestSelected);
}
function toggleAll() {
	emit("update:selected", allSelected.value ? [] : displayRows.value.map((row) => row.name));
}
function onBulk(key, event) {
	const value = event.target.value;
	event.target.value = "";
	if (value) emit("bulk", key, value);
}

// ── Cells and keyboard ──────────────────────────────────────────────
const stateOf = (row, key) => props.cellState[`${row.name}|${key}`];
const isEditing = (r, c) => editing.value && active.value.r === r && active.value.c === c;
const isActive = (r, c) => active.value.r === r && active.value.c === c;
const canEdit = (key) => key !== NAME_KEY && fieldFor(key).editable;

function cellClass(row, key, r, c) {
	const state = stateOf(row, key);
	return {
		"cd-grid__name": c === 0,
		"cd-grid__cell--editable": canEdit(key),
		"cd-grid__cell--active": isActive(r, c),
		"cd-grid__cell--saved": state === "saved",
		"cd-grid__cell--error": state === "error" || state === "conflict",
		"cd-grid__cell--saving": state === "saving",
	};
}

function focusGrid() {
	nextTick(() => scroller.value?.focus({ preventScroll: true }));
}
function revealActive() {
	nextTick(() => {
		scroller.value?.querySelector(`[data-cell="${active.value.r}-${active.value.c}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
	});
}
function setActive(r, c) {
	const maxR = displayRows.value.length - 1;
	const maxC = allColumns.value.length - 1;
	active.value = { r: Math.max(0, Math.min(r, maxR)), c: Math.max(0, Math.min(c, maxC)) };
	revealActive();
}
function onCellClick(r, c) {
	const key = allColumns.value[c];
	if (picker.value && isActive(r, c)) {
		closePicker();
		return;
	}
	setActive(r, c);
	if (!editing.value) focusGrid();
	// Status-like cells open their list straight away: it's the most common edit.
	if (isSelect(key) && canEdit(key)) startEdit(r, c);
}
function openPicker(r, c) {
	const key = allColumns.value[c];
	const row = displayRows.value[r];
	nextTick(() => {
		const cell = scroller.value?.querySelector(`[data-cell="${r}-${c}"]`);
		if (!cell) return;
		const rect = cell.getBoundingClientRect();
		const options = ["", ...fieldFor(key).options];
		const height = options.length * 36 + 14;
		const below = rect.bottom + 4 + height < window.innerHeight;
		picker.value = {
			key,
			row,
			x: Math.min(rect.left, window.innerWidth - Math.max(rect.width, 200) - 8),
			y: below ? rect.bottom + 4 : Math.max(8, rect.top - height - 4),
			w: Math.max(rect.width, 200),
			index: Math.max(0, options.indexOf(row[key] || "")),
			openedAt: Date.now(),
		};
	});
}
function closePicker() {
	picker.value = null;
	editing.value = false;
	focusGrid();
}
function choose(option, move = null) {
	const { row, key } = picker.value;
	editing.value = true;
	commit(row, key, option, { move });
	picker.value = null;
}
function startEdit(r, c, seed = null) {
	const key = allColumns.value[c];
	const row = displayRows.value[r];
	if (!row || !canEdit(key)) return;
	setActive(r, c);
	editing.value = true;
	if (isSelect(key)) {
		openPicker(r, c);
		return;
	}
	draft.value = seed ?? (row[key] ?? "");
	nextTick(() => {
		const el = Array.isArray(editor.value) ? editor.value[0] : editor.value;
		el?.focus();
		if (seed === null) el?.select?.();
	});
}
function commit(row, key, raw, { silent = false, move = null } = {}) {
	if (!editing.value) return;
	editing.value = false;
	const field = fieldFor(key);
	const value = parseInput(field, raw);
	const before = row[key] ?? (isNumber(key) ? 0 : "");
	if (String(value ?? "") !== String(before ?? "")) emit("save", row.name, key, value);
	if (move) setActive(active.value.r + move[0], active.value.c + move[1]);
	if (!silent || move) focusGrid();
}
function onEditorKey(event, row, key) {
	const value = draft.value;
	if (event.key === "Escape") {
		event.preventDefault();
		editing.value = false;
		focusGrid();
	} else if (event.key === "Enter") {
		event.preventDefault();
		commit(row, key, value, { move: [1, 0] });
	} else if (event.key === "Tab") {
		event.preventDefault();
		commit(row, key, value, { move: [0, event.shiftKey ? -1 : 1] });
	}
}
function onPickerKey(event) {
	const count = pickerOptions.value.length;
	if (event.key === "ArrowDown" || event.key === "ArrowUp") {
		event.preventDefault();
		picker.value.index = (picker.value.index + (event.key === "ArrowDown" ? 1 : -1) + count) % count;
	} else if (event.key === "Enter") {
		event.preventDefault();
		choose(pickerOptions.value[picker.value.index]);
	} else if (event.key === "Tab") {
		event.preventDefault();
		choose(pickerOptions.value[picker.value.index], [0, event.shiftKey ? -1 : 1]);
	} else if (event.key === "Escape") {
		event.preventDefault();
		closePicker();
	}
}
function onKeydown(event) {
	if (picker.value) return onPickerKey(event);
	if (editing.value || !displayRows.value.length) return;
	const { r, c } = active.value;
	const key = allColumns.value[c];
	const moves = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
	if (moves[event.key]) {
		event.preventDefault();
		setActive(r + moves[event.key][0], c + moves[event.key][1]);
	} else if (event.key === "Tab") {
		const next = c + (event.shiftKey ? -1 : 1);
		if (next < 0 || next >= allColumns.value.length) return;
		event.preventDefault();
		setActive(r, next);
	} else if (event.key === "Enter" || event.key === "F2") {
		event.preventDefault();
		if (c === 0) emit("open", displayRows.value[r].name);
		else startEdit(r, c);
	} else if ((event.key === "Backspace" || event.key === "Delete") && canEdit(key) && !isNumber(key) && fieldFor(key).fieldtype !== "Select") {
		event.preventDefault();
		emit("save", displayRows.value[r].name, key, "");
	} else if (event.key === " " && isSelect(key) && canEdit(key)) {
		event.preventDefault();
		startEdit(r, c);
	} else if (event.key.length === 1 && !event.metaKey && !event.ctrlKey && !event.altKey && canEdit(key) && !isSelect(key)) {
		event.preventDefault();
		startEdit(r, c, event.key);
	}
}

watch(displayRows, (list) => {
	if (active.value.r > list.length - 1) active.value = { ...active.value, r: Math.max(0, list.length - 1) };
});
watch(allColumns, (list) => {
	if (active.value.c > list.length - 1) active.value = { ...active.value, c: Math.max(0, list.length - 1) };
});

const closeMenu = (event) => {
	const inside = event?.target?.closest?.("[data-cd-pop]")?.dataset.cdPop;
	if (inside !== "grid-menu") menu.value = null;
	if (picker.value && inside !== "grid-picker") {
		picker.value = null;
		editing.value = false;
	}
};
// Scrolling the active cell into view fires right after opening; ignore that one.
const onScroll = () => {
	if (picker.value && Date.now() - picker.value.openedAt < 400) return;
	closeMenu();
};
onMounted(() => {
	document.addEventListener("click", closeMenu);
	window.addEventListener("scroll", onScroll, true);
});
onBeforeUnmount(() => {
	document.removeEventListener("click", closeMenu);
	window.removeEventListener("scroll", onScroll, true);
});

defineExpose({ clearFilters: () => (colFilters.value = {}) });
</script>
