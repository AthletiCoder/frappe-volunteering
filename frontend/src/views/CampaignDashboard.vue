<template>
	<div class="page-enter">
		<!-- Header -->
		<div class="mb-5 flex flex-col gap-3 md:mb-6 md:flex-row md:items-end md:justify-between">
			<div class="min-w-0">
				<p class="eyebrow mb-1.5">Campaign dashboard</p>
				<CampaignPicker v-model="campaignId" :campaigns="campaigns" :compact="isPhone" />
				<p v-if="campaign" class="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[15px] text-muted">
					<span v-if="subtitle">{{ subtitle }}</span>
					<span v-if="campaign.status" class="pill pill--info">{{ campaign.status }}</span>
				</p>
			</div>
			<div v-if="!isPhone && campaign" class="flex shrink-0 items-center gap-2">
				<a class="btn-ghost text-sm font-semibold" :href="reportHref">Open event report</a>
				<button type="button" class="btn-secondary" :disabled="!visibleRows.length" @click="exportCsv"><Icon name="download" size="sm" /> Export</button>
			</div>
		</div>

		<p v-if="error" class="message-error mb-4" role="alert">{{ error }}</p>

		<div v-if="loading && !data" class="grid gap-3">
			<div class="grid grid-cols-2 gap-3 md:grid-cols-4"><div v-for="n in 4" :key="n" class="skeleton h-[6.5rem]"></div></div>
			<div class="skeleton h-80"></div>
		</div>

		<div v-else-if="!campaigns.length && !loading" class="kit-panel px-6 py-14 text-center">
			<p class="font-display text-lg font-semibold text-ink">No campaigns yet</p>
			<p class="mt-1 text-sm text-muted">Campaigns appear here once an NGO Event is created.</p>
		</div>

		<template v-else-if="data">
			<!-- Phone -->
			<PhoneDashboard
				v-if="isPhone"
				v-model:tab="phoneTab"
				v-model:assigned-only="assignedOnly"
				v-model:search="search"
				:rows="visibleRows"
				:all-rows="scopedRows"
				:summary="summary"
				@save="saveCell"
				@open="openDrawer"
			/>

			<!-- Laptop -->
			<template v-else>
				<div class="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
					<button v-for="tile in tiles" :key="tile.id" type="button" class="stat-tile cd-tile text-left" :class="{ 'stat-tile--attention': tile.attention, 'cd-tile--on': tileFilter === tile.id }" :aria-pressed="tileFilter === tile.id" @click="toggleTile(tile.id)">
						<span class="flex items-center justify-between gap-2"><span class="stat-tile__label">{{ tile.label }}</span><span class="stat-tile__icon"><Icon :name="tile.icon" size="sm" /></span></span>
						<span class="stat-tile__value">{{ tile.value }}</span>
						<span class="stat-tile__hint">{{ tile.hint }}</span>
					</button>
				</div>

				<div class="mb-3 flex flex-wrap items-center justify-between gap-2">
					<div class="segmented" role="tablist" aria-label="Views">
						<button v-for="view in views" :key="view.id" type="button" role="tab" :aria-selected="view.id === viewId" :class="view.id === viewId ? 'btn-primary' : 'btn-secondary'" @click="selectView(view.id)">
							{{ view.view_name }}<span v-if="view.is_shared && !view.mine" class="sr-only"> (shared)</span>
						</button>
						<button type="button" class="btn-secondary !text-navy-600" @click="createView"><Icon name="plus" size="sm" /> New view</button>
					</div>
					<div class="flex items-center gap-1.5">
						<template v-if="columnsChanged">
							<span class="text-sm text-muted">Columns changed</span>
							<button type="button" class="btn-ghost !py-1.5 text-sm font-semibold" @click="columns = [...activeView.columns]">Reset</button>
							<button v-if="canSaveActive" type="button" class="btn-primary !py-1.5" :disabled="savingView" @click="saveActiveView">{{ savingView ? "Saving…" : "Save view" }}</button>
							<button v-else type="button" class="btn-primary !py-1.5" @click="createView">Save as new view</button>
						</template>
						<div v-else-if="viewMenuItems.length" class="relative" data-cd-pop="view-menu">
							<button type="button" class="btn-ghost !py-1.5 text-sm font-semibold" :aria-expanded="viewMenuOpen" @click="viewMenuOpen = !viewMenuOpen">View options <Icon name="chevron-down" size="sm" /></button>
							<div v-if="viewMenuOpen" class="cd-pop absolute right-0 top-full z-30 mt-1 w-60 p-1.5" role="menu">
								<button v-for="item in viewMenuItems" :key="item.label" type="button" role="menuitem" class="cd-pop__item w-full" :class="item.danger ? 'text-bad' : ''" @click="viewMenuOpen = false; item.run()"><Icon :name="item.icon" size="sm" :class="item.danger ? '' : 'text-muted'" /> {{ item.label }}</button>
							</div>
						</div>
					</div>
				</div>

				<div class="relative mb-3 flex flex-wrap items-center gap-2">
					<label class="relative min-w-[14rem] flex-1">
						<span class="sr-only">Search participants</span>
						<Icon name="search" size="sm" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
						<input v-model="search" class="field-input !mt-0 !py-2 pl-9" placeholder="Search by name, phone or company" />
					</label>
					<button type="button" class="cd-chip" :class="{ 'cd-chip--on': assignedOnly }" :aria-pressed="assignedOnly" @click="assignedOnly = !assignedOnly"><Icon name="user-check" size="sm" /> Assigned to me</button>
					<button type="button" class="btn-secondary !py-2" data-cd-pop="columns" :aria-expanded="columnsOpen" @click="openColumns(false)"><Icon name="columns" size="sm" /> Columns</button>
					<div v-if="columnsOpen" class="absolute right-0 top-full z-30 mt-2" data-cd-pop="columns">
						<ColumnsPopover v-model:columns="columns" :fields="data.fields" :view-name="activeView?.view_name || ''" :focus-search="columnsFocus" :create-question="addQuestion" @close="columnsOpen = false" />
					</div>
				</div>

				<ParticipantGrid
					v-model:columns="columns"
					v-model:selected="selected"
					:rows="visibleRows"
					:fields="data.fields"
					:cell-state="cellState"
					:empty-title="emptyTitle"
					:empty-hint="emptyHint"
					@save="saveCell"
					@open="openDrawer"
					@add-column="openColumns(true)"
					@delete-question="deleteQuestion"
					@bulk="bulkSave"
				/>
			</template>
		</template>

		<ParticipantDrawer
			v-if="drawerRow"
			:row="drawerRow"
			:fields="data.fields"
			:campaign="campaign"
			:templates="data.whatsapp_templates"
			:cell-state="cellState"
			:sheet="isPhone"
			:has-next="Boolean(nextFollowUp)"
			:focus="drawer.focus"
			:initial-mode="drawer.mode"
			:start-with-menu="drawer.menu"
			@close="drawer = null"
			@save="saveCell"
			@next="drawer = { name: nextFollowUp.name }"
			@reassigned="onReassigned"
		/>

		<div v-if="toast" class="cd-toast" role="status" aria-live="polite">
			<span :class="toast.tone === 'bad' ? 'text-[#ffb4bb]' : ''">{{ toast.message }}</span>
			<button v-if="toast.action" type="button" class="cd-toast__action" @click="toast.action.run()"><Icon name="undo" size="sm" /> {{ toast.action.label }}</button>
		</div>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import Icon from "../components/Icon.vue";
import CampaignPicker from "../components/campaign/CampaignPicker.vue";
import ColumnsPopover from "../components/campaign/ColumnsPopover.vue";
import ParticipantDrawer from "../components/campaign/ParticipantDrawer.vue";
import ParticipantGrid from "../components/campaign/ParticipantGrid.vue";
import PhoneDashboard from "../components/campaign/PhoneDashboard.vue";
import "../components/campaign/campaign.css";
import { call } from "../lib/frappe";
import { formatValue, matchesSearch, needsFollowUp, sameColumns, summarize } from "../lib/campaignDashboard";

const API = "volunteering.volunteering.campaign_dashboard";
const route = useRoute();
const router = useRouter();

const campaigns = ref([]);
const campaignId = ref("");
const data = ref(null);
const loading = ref(true);
const error = ref("");
const viewId = ref("");
const columns = ref([]);
const search = ref("");
const assignedOnly = ref(false);
const tileFilter = ref("");
const selected = ref([]);
const cellState = ref({});
const drawer = ref(null);
const columnsOpen = ref(false);
const columnsFocus = ref(false);
const viewMenuOpen = ref(false);
const savingView = ref(false);
const toast = ref(null);
const phoneTab = ref("queue");
const isPhone = ref(false);

// ── Derived state ──────────────────────────────────────────────────
const campaign = computed(() => data.value?.campaign || null);
const rows = computed(() => data.value?.rows || []);
const views = computed(() => data.value?.views || []);
const activeView = computed(() => views.value.find((v) => v.id === viewId.value) || views.value[0] || null);
const columnsChanged = computed(() => Boolean(activeView.value) && !sameColumns(columns.value, activeView.value.columns));
const canSaveActive = computed(() => activeView.value && (activeView.value.builtin || activeView.value.mine || data.value?.can_manage_views));
const scopedRows = computed(() => (assignedOnly.value ? rows.value.filter((r) => r.relationship_manager === data.value?.me) : rows.value));
const TILE_FILTERS = {
	follow_up: needsFollowUp,
	completed: (r) => r.logging_status === "Completed",
	undelivered: (r) => r.shipping_status === "Undelivered",
	hours: (r) => Number(r.expected_hours) > 0 && Number(r.hours_logged || 0) < Number(r.expected_hours),
};
const visibleRows = computed(() => {
	const filter = TILE_FILTERS[tileFilter.value];
	return scopedRows.value.filter((r) => (!filter || filter(r)) && matchesSearch(r, search.value));
});
const summary = computed(() => summarize(scopedRows.value));
const tiles = computed(() => {
	const s = summary.value;
	return [
		{ id: "follow_up", label: "Needs follow-up", value: s.needsFollowUp, icon: "phone", hint: `${s.notResponding} not responding`, attention: s.needsFollowUp > 0 },
		{ id: "completed", label: "Completed", value: s.completed, icon: "circle-check", hint: `of ${s.total} registered` },
		{ id: "undelivered", label: "Kits undelivered", value: s.undelivered, icon: "truck", hint: s.deliveryIssues ? `${s.deliveryIssues} delivery ${s.deliveryIssues === 1 ? "issue" : "issues"}` : "Shipping status" },
		{ id: "hours", label: "Hours logged", value: s.hoursLogged, icon: "clock", hint: s.hoursExpected ? `of ${s.hoursExpected} expected` : "No hours expected yet" },
	];
});
const subtitle = computed(() => {
	const c = campaign.value;
	if (!c) return "";
	const fmt = (d) => (d ? new Date(`${d}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "");
	const dates = [fmt(c.startdate), fmt(c.enddate)].filter(Boolean);
	return [c.location_name, [...new Set(dates)].join("–"), `${rows.value.length} participants`].filter(Boolean).join(" · ");
});
const reportHref = computed(() => `/desk/query-report/Generic%20Event%20Participation%20Report?event=${encodeURIComponent(campaignId.value)}`);
const drawerRow = computed(() => (drawer.value ? rows.value.find((r) => r.name === drawer.value.name) : null));
const nextFollowUp = computed(() => {
	if (!drawerRow.value) return null;
	const list = (isPhone.value ? scopedRows.value : visibleRows.value).filter(needsFollowUp);
	const at = list.findIndex((r) => r.name === drawerRow.value.name);
	const next = list.find((_, i) => i > at && list[i].name !== drawerRow.value.name) || list.find((r) => r.name !== drawerRow.value.name);
	return next || null;
});
const emptyTitle = computed(() => (rows.value.length ? "No one matches" : "No participants yet"));
const emptyHint = computed(() => (rows.value.length ? "Try another search, or clear the tile and column filters." : "People appear here once they register for this campaign."));
const viewMenuItems = computed(() => {
	const view = activeView.value;
	if (!view) return [];
	const items = [];
	if (view.builtin && view.customised) items.push({ label: "Restore default columns", icon: "refresh", run: restoreDefault });
	if (!view.builtin && (view.mine || data.value?.can_manage_views)) {
		items.push({ label: view.is_shared ? "Stop sharing" : "Share with coordinators", icon: "people", run: toggleShare });
		items.push({ label: "Delete view", icon: "trash", danger: true, run: deleteView });
	}
	return items;
});

// ── Loading ────────────────────────────────────────────────────────
async function loadCampaigns() {
	const result = await call(`${API}.get_campaigns`);
	campaigns.value = result.campaigns;
	const wanted = route.query.campaign;
	campaignId.value = result.campaigns.some((c) => c.name === wanted) ? wanted : result.default || "";
}
async function loadDashboard({ keepView = false } = {}) {
	if (!campaignId.value) {
		loading.value = false;
		return;
	}
	loading.value = true;
	error.value = "";
	try {
		data.value = await call(`${API}.get_dashboard`, { event: campaignId.value });
		const wanted = keepView ? viewId.value : route.query.view;
		const view = data.value.views.find((v) => v.id === wanted) || data.value.views[0];
		viewId.value = view?.id || "";
		columns.value = [...(view?.columns || [])];
		selected.value = [];
		cellState.value = {};
	} catch (err) {
		error.value = err.message || "Couldn't load this campaign.";
	} finally {
		loading.value = false;
	}
}

// ── Saving ─────────────────────────────────────────────────────────
const rowQueues = new Map();
const stateTimers = new Map();
let toastTimer = null;

function showToast(message, { tone = "ok", action = null, ms = 4500 } = {}) {
	clearTimeout(toastTimer);
	toast.value = { message, tone, action };
	toastTimer = setTimeout(() => (toast.value = null), ms);
}
function setCellState(name, key, state) {
	const id = `${name}|${key}`;
	clearTimeout(stateTimers.get(id));
	cellState.value = { ...cellState.value, [id]: state };
	if (state === "saved" || state === "conflict") {
		stateTimers.set(id, setTimeout(() => {
			const next = { ...cellState.value };
			delete next[id];
			cellState.value = next;
		}, state === "saved" ? 1400 : 4000));
	}
}
function replaceRow(row) {
	if (!row || !data.value) return;
	const index = data.value.rows.findIndex((r) => r.name === row.name);
	if (index !== -1) data.value.rows.splice(index, 1, row);
}
function labelOf(key) {
	return data.value?.fields.find((f) => f.key === key)?.label || "Field";
}

// Saves run one at a time per row so each uses the row's latest timestamp.
function saveCell(name, key, value, { undoable = true } = {}) {
	const row = rows.value.find((r) => r.name === name);
	if (!row) return Promise.resolve();
	const previous = row[key];
	row[key] = value;
	setCellState(name, key, "saving");
	const run = async () => {
		const current = rows.value.find((r) => r.name === name);
		try {
			const result = await call(`${API}.update_cell`, { name, key, value, modified: current?.modified });
			replaceRow(result.row);
			if (result.conflict) {
				setCellState(name, key, "conflict");
				showToast(`${result.row?.display_name || "This person"} was just changed by someone else. Showing the latest details.`, { tone: "bad", ms: 6000 });
				return;
			}
			setCellState(name, key, "saved");
			if (undoable) {
				const who = result.row?.display_name || "";
				showToast(`${labelOf(key)} saved${who ? ` for ${who}` : ""}`, {
					action: { label: "Undo", run: () => { toast.value = null; saveCell(name, key, previous ?? "", { undoable: false }); } },
					ms: 8000,
				});
			}
		} catch (err) {
			const latest = rows.value.find((r) => r.name === name);
			if (latest) latest[key] = previous;
			setCellState(name, key, "error");
			showToast(err.message || "Couldn't save that change.", { tone: "bad", ms: 6000 });
		}
	};
	const chained = (rowQueues.get(name) || Promise.resolve()).then(run);
	rowQueues.set(name, chained);
	return chained;
}

async function bulkSave(key, value) {
	const names = [...selected.value];
	names.forEach((name) => setCellState(name, key, "saving"));
	try {
		const result = await call(`${API}.bulk_update`, { names, key, value });
		result.rows.forEach((row) => {
			replaceRow(row);
			setCellState(row.name, key, "saved");
		});
		result.errors.forEach((e) => setCellState(e.name, key, "error"));
		const ok = result.rows.length;
		showToast(result.errors.length ? `Updated ${ok}, couldn't update ${result.errors.length}. ${result.errors[0].message}` : `${labelOf(key)} set to “${value}” for ${ok} ${ok === 1 ? "person" : "people"}`, { tone: result.errors.length ? "bad" : "ok" });
		selected.value = [];
	} catch (err) {
		names.forEach((name) => setCellState(name, key, "error"));
		showToast(err.message || "Couldn't update those people.", { tone: "bad" });
	}
}

function onReassigned(row) {
	replaceRow(row);
	showToast(`${row.display_name} is now assigned to ${row.relationship_manager_name || "the new coordinator"}`);
}

// ── Columns and questions ──────────────────────────────────────────
function openColumns(focus) {
	columnsFocus.value = focus;
	columnsOpen.value = focus ? true : !columnsOpen.value;
}
async function addQuestion(label) {
	const field = await call(`${API}.add_question`, { event: campaignId.value, question: label });
	data.value.fields.push(field);
	showToast(`Added “${field.label}” to this campaign`);
	return field;
}
async function deleteQuestion(key) {
	const question = key.replace(/^q:/, "");
	const answered = rows.value.filter((r) => r[key]).length;
	const warning = answered ? `${answered} ${answered === 1 ? "answer" : "answers"} will be deleted. This can't be undone.` : "No one has answered it yet.";
	if (!window.confirm(`Delete the “${question}” question from this campaign?\n\n${warning}`)) return;
	try {
		await call(`${API}.delete_question`, { event: campaignId.value, question });
		data.value.fields = data.value.fields.filter((f) => f.key !== key);
		data.value.rows.forEach((r) => delete r[key]);
		data.value.views.forEach((v) => (v.columns = v.columns.filter((c) => c !== key)));
		columns.value = columns.value.filter((c) => c !== key);
		showToast(`Deleted “${question}”`);
	} catch (err) {
		showToast(err.message, { tone: "bad" });
	}
}

// ── Views ──────────────────────────────────────────────────────────
function selectView(id) {
	if (id === viewId.value) return;
	if (columnsChanged.value && !window.confirm("Switch views? Your column changes to this view haven't been saved.")) return;
	viewId.value = id;
	columns.value = [...(activeView.value?.columns || [])];
}
async function saveActiveView() {
	const view = activeView.value;
	savingView.value = true;
	try {
		const id = await call(`${API}.save_view`, {
			view_name: view.view_name,
			columns: columns.value,
			name: view.builtin ? null : view.id,
			preset: view.preset,
			event: view.event,
			is_shared: view.is_shared,
		});
		await loadDashboard({ keepView: false, });
		viewId.value = id;
		columns.value = [...(activeView.value?.columns || columns.value)];
		showToast(`Saved “${view.view_name}”`);
	} catch (err) {
		showToast(err.message, { tone: "bad" });
	} finally {
		savingView.value = false;
	}
}
async function createView() {
	const name = window.prompt("Name this view", columnsChanged.value ? `${activeView.value.view_name} (my copy)` : "");
	if (!name?.trim()) return;
	try {
		const id = await call(`${API}.save_view`, { view_name: name.trim(), columns: columns.value, event: null });
		const kept = [...columns.value];
		await loadDashboard();
		viewId.value = id;
		columns.value = [...(activeView.value?.columns || kept)];
		showToast(`Created “${name.trim()}”. Use View options to share it.`);
	} catch (err) {
		showToast(err.message, { tone: "bad" });
	}
}
async function restoreDefault() {
	const view = activeView.value;
	try {
		await call(`${API}.delete_view`, { name: view.id });
		await loadDashboard();
		const restored = views.value.find((v) => v.preset === view.preset);
		viewId.value = restored?.id || viewId.value;
		columns.value = [...(restored?.columns || [])];
		showToast(`Restored “${view.view_name}”`);
	} catch (err) {
		showToast(err.message, { tone: "bad" });
	}
}
async function toggleShare() {
	const view = activeView.value;
	try {
		await call(`${API}.save_view`, { name: view.id, view_name: view.view_name, columns: view.columns, event: view.event, is_shared: view.is_shared ? 0 : 1 });
		view.is_shared = view.is_shared ? 0 : 1;
		showToast(view.is_shared ? `“${view.view_name}” is now shared with coordinators` : `“${view.view_name}” is only visible to you`);
	} catch (err) {
		showToast(err.message, { tone: "bad" });
	}
}
async function deleteView() {
	const view = activeView.value;
	if (!window.confirm(`Delete the “${view.view_name}” view?${view.is_shared ? " Other coordinators will lose it too." : ""}`)) return;
	try {
		await call(`${API}.delete_view`, { name: view.id });
		data.value.views = data.value.views.filter((v) => v.id !== view.id);
		viewId.value = data.value.views[0]?.id || "";
		columns.value = [...(activeView.value?.columns || [])];
		showToast(`Deleted “${view.view_name}”`);
	} catch (err) {
		showToast(err.message, { tone: "bad" });
	}
}

// ── Misc ───────────────────────────────────────────────────────────
function toggleTile(id) {
	tileFilter.value = tileFilter.value === id ? "" : id;
}
function openDrawer(name, options = {}) {
	drawer.value = { name, focus: options.focus || "", mode: "main", menu: options.mode === "menu" };
}
function exportCsv() {
	const fields = Object.fromEntries(data.value.fields.map((f) => [f.key, f]));
	const keys = columns.value.filter((k) => fields[k]);
	const cell = (row, key) => (key === "relationship_manager" ? row.relationship_manager_name : formatValue(fields[key], row[key]));
	const quote = (v) => `"${String(v ?? "").replaceAll('"', '""')}"`;
	const lines = [["Name", ...keys.map((k) => fields[k].label)].map(quote).join(",")];
	visibleRows.value.forEach((row) => lines.push([row.display_name, ...keys.map((k) => cell(row, k))].map(quote).join(",")));
	const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
	const link = document.createElement("a");
	link.href = URL.createObjectURL(blob);
	link.download = `${(campaign.value?.title || "campaign").replace(/[^\w-]+/g, "-")}-${activeView.value?.view_name.replace(/[^\w-]+/g, "-") || "participants"}.csv`;
	link.click();
	URL.revokeObjectURL(link.href);
}

let media = null;
const syncPhone = () => (isPhone.value = media.matches);
// Menus close on any click outside their own trigger and panel.
const closeMenus = (event) => {
	if (!event.target.closest?.('[data-cd-pop="columns"]')) columnsOpen.value = false;
	if (!event.target.closest?.('[data-cd-pop="view-menu"]')) viewMenuOpen.value = false;
};
function onBeforeUnload(event) {
	if ([...Object.values(cellState.value)].includes("saving")) event.preventDefault();
}

watch(campaignId, async (id, old) => {
	if (!id || id === old) return;
	if (old) {
		drawer.value = null;
		tileFilter.value = "";
		search.value = "";
	}
	await loadDashboard();
});
// Keep the address shareable. Wait for the first load, which reads ?view= itself.
watch([campaignId, viewId], ([campaignValue, viewValue]) => {
	if (!campaignValue || !data.value) return;
	const query = { ...route.query, campaign: campaignValue, view: viewValue || undefined };
	if (query.campaign !== route.query.campaign || query.view !== route.query.view) router.replace({ query });
});

onMounted(async () => {
	media = window.matchMedia("(max-width: 767px)");
	syncPhone();
	media.addEventListener("change", syncPhone);
	document.addEventListener("click", closeMenus);
	window.addEventListener("beforeunload", onBeforeUnload);
	try {
		await loadCampaigns();
		if (!campaignId.value) loading.value = false;
	} catch (err) {
		error.value = err.message || "Couldn't load campaigns.";
		loading.value = false;
	}
});
onBeforeUnmount(() => {
	media?.removeEventListener("change", syncPhone);
	document.removeEventListener("click", closeMenus);
	window.removeEventListener("beforeunload", onBeforeUnload);
	clearTimeout(toastTimer);
});
</script>
