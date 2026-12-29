<template>
	<Teleport to="body">
		<div class="app-scrim anim-fade fixed inset-0 z-50" @click.self="$emit('close')" @keydown.esc="$emit('close')">
			<aside
				ref="panel"
				:class="sheet ? 'cd-sheet anim-sheet' : 'cd-drawer anim-drawer-right'"
				role="dialog"
				aria-modal="true"
				:aria-label="row.display_name"
				tabindex="-1"
			>
				<div v-if="sheet" class="mx-auto mb-3 h-1 w-9 rounded-full bg-line-strong" aria-hidden="true"></div>

				<template v-if="mode === 'templates'">
					<button type="button" class="btn-back -ml-2 mb-2" @click="mode = 'main'">Back</button>
					<h2 class="font-display text-base font-semibold text-ink">WhatsApp {{ first }}</h2>
					<p class="mb-2 text-sm text-muted">Opens WhatsApp with the message filled in. You can edit it before sending.</p>
					<a v-for="template in templates" :key="template.key" :href="whatsappLink(row.contact_phone, fillTemplate(template.text, row, campaign))" target="_blank" rel="noopener" class="cd-action-row">
						<span class="cd-pop__icon"><Icon name="message" size="sm" /></span>
						<span class="min-w-0 flex-1">
							<span class="block font-semibold text-ink">{{ template.label }}</span>
							<span class="block truncate text-xs text-muted">{{ fillTemplate(template.text, row, campaign) }}</span>
						</span>
						<Icon name="external" size="sm" class="text-muted" />
					</a>
				</template>

				<template v-else-if="mode === 'reassign'">
					<button type="button" class="btn-back -ml-2 mb-2" @click="mode = 'main'">Back</button>
					<h2 class="font-display text-base font-semibold text-ink">Reassign {{ first }}</h2>
					<p class="mb-3 text-sm text-muted">They'll move to this coordinator in every campaign they're part of.</p>
					<p v-if="!row.volunteer" class="warning-box">This participant isn't linked to a volunteer record yet, so they can't be reassigned.</p>
					<template v-else>
						<p v-if="coordinatorsLoading" class="text-sm text-muted">Loading coordinators…</p>
						<button v-for="user in coordinators" :key="user.name" type="button" class="cd-action-row w-full text-left" :disabled="reassigning" @click="reassign(user.name)">
							<Avatar :name="user.full_name || user.name" size="sm" />
							<span class="min-w-0 flex-1 truncate font-semibold text-ink">{{ user.full_name || user.name }}</span>
							<span v-if="user.name === row.relationship_manager" class="pill pill--info">Current</span>
						</button>
					</template>
					<p v-if="actionError" class="mt-2 text-sm text-bad" role="alert">{{ actionError }}</p>
				</template>

				<template v-else>
					<header class="flex items-start gap-3">
						<Avatar :name="row.display_name" size="lg" />
						<div class="min-w-0 flex-1">
							<h2 class="font-display text-lg font-semibold leading-tight text-ink">{{ row.display_name }}</h2>
							<p class="text-sm text-muted">{{ [row.contact_phone, row.temp_company].filter(Boolean).join(" · ") || "No contact details" }}</p>
							<p v-if="row.relationship_manager_name" class="mt-0.5 text-xs text-muted">Assigned to {{ row.relationship_manager_name }}</p>
						</div>
						<div class="relative">
							<button type="button" class="btn-ghost" aria-label="More actions" :aria-expanded="moreOpen" @click.stop="moreOpen = !moreOpen"><Icon name="more" /></button>
							<div v-if="moreOpen" class="cd-pop absolute right-0 top-10 z-10 w-64 p-1.5" role="menu" @click.stop>
								<button type="button" role="menuitem" class="cd-pop__item w-full" :disabled="!whatsappLink(row.contact_phone)" @click="mode = 'templates'; moreOpen = false"><Icon name="message" size="sm" class="text-muted" /> Send a WhatsApp template</button>
								<button type="button" role="menuitem" class="cd-pop__item w-full" @click="reportDeliveryIssue"><Icon name="truck" size="sm" class="text-muted" /> Report a delivery issue</button>
								<button type="button" role="menuitem" class="cd-pop__item w-full" @click="openReassign"><Icon name="user-share" size="sm" class="text-muted" /> Reassign to another coordinator</button>
								<button type="button" role="menuitem" class="cd-pop__item w-full" :disabled="!row.contact_phone" @click="copyPhone"><Icon name="copy" size="sm" class="text-muted" /> {{ copied ? "Copied" : "Copy phone number" }}</button>
								<a role="menuitem" class="cd-pop__item w-full" :href="`/desk/participation/${encodeURIComponent(row.name)}`" target="_blank" rel="noopener"><Icon name="external" size="sm" class="text-muted" /> Open full record</a>
							</div>
						</div>
						<button type="button" class="btn-ghost -mr-2" aria-label="Close" @click="$emit('close')"><Icon name="close" /></button>
					</header>

					<div class="mt-4 grid grid-cols-2 gap-2">
						<a :href="callLink(row.contact_phone) || undefined" class="btn-primary" :class="{ 'pointer-events-none opacity-50': !callLink(row.contact_phone) }"><Icon name="phone" size="sm" /> Call</a>
						<a :href="whatsappLink(row.contact_phone) || undefined" target="_blank" rel="noopener" class="btn-secondary" :class="{ 'pointer-events-none opacity-50': !whatsappLink(row.contact_phone) }"><Icon name="whatsapp" size="sm" /> WhatsApp</a>
					</div>

					<p class="eyebrow mb-2 mt-5">How did it go?</p>
					<div class="grid grid-cols-2 gap-2">
						<button v-for="outcome in OUTCOMES" :key="outcome.label" type="button" class="btn-secondary !px-3" @click="applyOutcome(outcome)">{{ outcome.label }}</button>
					</div>

					<section v-for="group in groups" :key="group.title" class="mt-5">
						<p class="eyebrow mb-2">{{ group.title }}</p>
						<div class="grid grid-cols-2 gap-x-3 gap-y-2.5">
							<label v-for="field in group.fields" :key="field.key" :class="field.wide ? 'col-span-2' : ''">
								<span class="flex items-center gap-1 text-[13px] font-medium text-ink">
									{{ field.label }}
									<Icon v-if="field.group === 'campaign'" name="spark" size="sm" class="text-todo" />
									<span v-if="stateFor(field.key) === 'saving'" class="ml-auto text-xs font-normal text-muted">Saving…</span>
									<span v-else-if="stateFor(field.key) === 'saved'" class="ml-auto text-xs font-normal text-ok">Saved</span>
									<span v-else-if="stateFor(field.key) === 'error' || stateFor(field.key) === 'conflict'" class="ml-auto text-xs font-normal text-bad">Not saved</span>
								</span>
								<select v-if="field.fieldtype === 'Select'" class="field-input !mt-1 !py-2" :value="row[field.key] || ''" @change="save(field, $event.target.value)">
									<option value="">—</option>
									<option v-for="option in field.options" :key="option" :value="option">{{ option }}</option>
								</select>
								<textarea v-else-if="field.multiline" :ref="field.key === 'comments' ? 'comments' : undefined" class="field-input !mt-1 !min-h-[4.5rem] !py-2" :value="row[field.key] || ''" @change="save(field, $event.target.value)"></textarea>
								<input v-else class="field-input !mt-1 !py-2" :type="['Int', 'Float'].includes(field.fieldtype) ? 'number' : 'text'" :step="field.fieldtype === 'Float' ? '0.25' : '1'" :value="row[field.key] ?? ''" @change="save(field, $event.target.value)" />
							</label>
						</div>
					</section>

					<footer v-if="hasNext" class="sticky bottom-0 -mx-5 mt-6 border-t border-line bg-surface px-5 py-3">
						<button type="button" class="btn-primary w-full" @click="$emit('next')">Next person to follow up <Icon name="chevron-right" size="sm" /></button>
					</footer>
				</template>
			</aside>
		</div>
	</Teleport>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from "vue";
import Avatar from "../Avatar.vue";
import Icon from "../Icon.vue";
import { call } from "../../lib/frappe";
import { closeOnBack } from "../../lib/closeOnBack";
import { callLink, fillTemplate, firstName, nextNoAnswerStatus, parseInput, whatsappLink } from "../../lib/campaignDashboard";

const props = defineProps({
	row: { type: Object, required: true },
	fields: { type: Array, required: true },
	campaign: { type: Object, default: null },
	templates: { type: Array, default: () => [] },
	cellState: { type: Object, default: () => ({}) },
	sheet: Boolean,
	hasNext: Boolean,
	focus: { type: String, default: "" },
	initialMode: { type: String, default: "main" },
	startWithMenu: Boolean,
});
const emit = defineEmits(["close", "save", "next", "reassigned"]);
closeOnBack(() => true, () => emit("close"));

const OUTCOMES = [
	{ label: "No answer", value: (row) => nextNoAnswerStatus(row.logging_status) },
	{ label: "Reminded", value: () => "Reminded" },
	{ label: "Partly logged", value: () => "Partially Logged" },
	{ label: "Logged", value: () => "Completed" },
];
const GROUPS = [
	["Follow-up", ["logging_status", "hours_logged", "status"]],
	["Kits", ["kits_requested", "kits_delivered", "shipping_status"]],
	["Contact", ["temp_full_name", "temp_phone", "temp_email", "temp_company", "temp_employee_id", "temp_address"]],
];
const WIDE = new Set(["temp_full_name", "temp_address", "comments", "temp_email"]);
const MULTILINE = new Set(["temp_address", "comments"]);

const panel = ref(null);
const comments = ref(null);
const mode = ref(props.initialMode);
const moreOpen = ref(props.startWithMenu);
const copied = ref(false);
const coordinators = ref([]);
const coordinatorsLoading = ref(false);
const reassigning = ref(false);
const actionError = ref("");

const first = computed(() => firstName(props.row));
const byKey = computed(() => {
	const map = Object.fromEntries(props.fields.map((field) => [field.key, field]));
	map.temp_full_name = { key: "temp_full_name", label: "Full name", fieldtype: "Data", editable: true, group: "participant" };
	return map;
});
const decorate = (field) => ({ ...field, wide: WIDE.has(field.key) || field.group === "campaign", multiline: MULTILINE.has(field.key) });
const groups = computed(() => {
	const list = GROUPS.map(([title, keys]) => ({ title, fields: keys.map((key) => byKey.value[key]).filter((f) => f?.editable).map(decorate) }));
	const questions = props.fields.filter((field) => field.group === "campaign").map(decorate);
	if (questions.length) list.push({ title: "This campaign's questions", fields: questions });
	if (byKey.value.comments) list.push({ title: "Notes", fields: [decorate(byKey.value.comments)] });
	return list.filter((group) => group.fields.length);
});

const stateFor = (key) => props.cellState[`${props.row.name}|${key}`];
function save(field, raw) {
	const value = parseInput(field, raw);
	if (String(value ?? "") === String(props.row[field.key] ?? "")) return;
	emit("save", props.row.name, field.key, value);
}
function applyOutcome(outcome) {
	emit("save", props.row.name, "logging_status", outcome.value(props.row));
}
function reportDeliveryIssue() {
	moreOpen.value = false;
	emit("save", props.row.name, "shipping_status", "Undelivered");
	emit("save", props.row.name, "logging_status", "Delivery Issue");
}
async function copyPhone() {
	try {
		await navigator.clipboard.writeText(props.row.contact_phone);
		copied.value = true;
		setTimeout(() => (copied.value = false), 1600);
	} catch (_) {
		copied.value = false;
	}
}
async function openReassign() {
	moreOpen.value = false;
	mode.value = "reassign";
	actionError.value = "";
	if (coordinators.value.length) return;
	coordinatorsLoading.value = true;
	try {
		coordinators.value = await call("volunteering.volunteering.campaign_dashboard.get_coordinators");
	} catch (err) {
		actionError.value = err.message;
	} finally {
		coordinatorsLoading.value = false;
	}
}
async function reassign(user) {
	reassigning.value = true;
	actionError.value = "";
	try {
		const row = await call("volunteering.volunteering.campaign_dashboard.reassign", { name: props.row.name, user });
		emit("reassigned", row);
		mode.value = "main";
	} catch (err) {
		actionError.value = err.message;
	} finally {
		reassigning.value = false;
	}
}

async function applyFocus() {
	await nextTick();
	if (props.focus === "comments") {
		const el = Array.isArray(comments.value) ? comments.value[0] : comments.value;
		el?.focus();
		el?.scrollIntoView({ block: "center" });
	} else {
		panel.value?.focus();
	}
}
watch(() => props.row.name, () => {
	mode.value = "main";
	moreOpen.value = false;
	panel.value?.scrollTo?.({ top: 0 });
});
watch(() => props.initialMode, (value) => (mode.value = value));
onMounted(() => {
	applyFocus();
	panel.value?.addEventListener("click", () => (moreOpen.value = false));
	if (props.initialMode === "reassign") openReassign();
});
</script>
