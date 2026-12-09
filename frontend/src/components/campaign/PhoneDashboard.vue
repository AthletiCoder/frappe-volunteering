<template>
	<div>
		<div class="mb-3 flex items-center justify-between gap-2">
			<div class="segmented" role="tablist" aria-label="Dashboard sections">
				<button v-for="tab in TABS" :key="tab.id" type="button" role="tab" :aria-selected="tab.id === modelTab" :class="tab.id === modelTab ? 'btn-primary' : 'btn-secondary'" @click="$emit('update:tab', tab.id)">{{ tab.label }}</button>
			</div>
		</div>
		<button type="button" class="cd-chip mb-3" :class="{ 'cd-chip--on': assignedOnly }" :aria-pressed="assignedOnly" @click="$emit('update:assignedOnly', !assignedOnly)">
			<Icon name="user-check" size="sm" /> Assigned to me
		</button>

		<!-- Queue -->
		<section v-if="modelTab === 'queue'" aria-label="Follow-up queue">
			<div v-if="!queue.length" class="kit-panel flex flex-col items-center px-6 py-12 text-center">
				<span class="flex h-12 w-12 items-center justify-center rounded-xl bg-ok-soft text-ok"><Icon name="circle-check" size="lg" /></span>
				<p class="mt-3 font-display font-semibold text-ink">Everyone's followed up</p>
				<p class="mt-1 text-sm text-muted">{{ assignedOnly ? "No one assigned to you needs a call right now." : "No one in this campaign needs a call right now." }}</p>
				<button type="button" class="btn-secondary mt-4" @click="$emit('update:tab', 'people')">See all people</button>
			</div>
			<template v-else-if="current">
				<div class="mb-2 flex items-center justify-between">
					<p class="text-sm text-muted"><strong class="font-semibold text-ink">{{ position + 1 }}</strong> of {{ queue.length }} need follow-up</p>
					<div class="flex">
						<button type="button" class="btn-ghost" aria-label="Previous person" @click="step(-1)"><Icon name="chevron-left" /></button>
						<button type="button" class="btn-ghost" aria-label="Next person" @click="step(1)"><Icon name="chevron-right" /></button>
					</div>
				</div>
				<article class="kit-panel p-4" :aria-label="current.display_name">
					<div class="flex items-start gap-3">
						<Avatar :name="current.display_name" />
						<div class="min-w-0 flex-1">
							<h2 class="font-display text-[17px] font-semibold leading-tight text-ink">{{ current.display_name }}</h2>
							<p class="text-xs text-muted">{{ cardMeta(current) }}</p>
						</div>
						<button type="button" class="btn-ghost -mr-1 -mt-1" aria-label="More actions" @click="$emit('open', current.name, { mode: 'menu' })"><Icon name="more" /></button>
					</div>
					<div class="mt-3"><span :class="pillClass(statusTone('logging_status', current.logging_status))">{{ current.logging_status || "Not set" }}</span></div>
					<p v-if="current.comments" class="mt-3 rounded-[10px] bg-soft px-3 py-2 text-sm text-[color:var(--ink-2)]">“{{ current.comments }}”</p>
					<div class="mt-3 grid grid-cols-2 gap-2">
						<a :href="callLink(current.contact_phone) || undefined" class="btn-primary !py-3" :class="{ 'pointer-events-none opacity-50': !callLink(current.contact_phone) }"><Icon name="phone" size="sm" /> Call</a>
						<a :href="whatsappLink(current.contact_phone) || undefined" target="_blank" rel="noopener" class="btn-secondary !py-3" :class="{ 'pointer-events-none opacity-50': !whatsappLink(current.contact_phone) }"><Icon name="whatsapp" size="sm" /> WhatsApp</a>
					</div>
					<p class="eyebrow mb-2 mt-4">How did it go?</p>
					<div class="grid grid-cols-2 gap-2">
						<button type="button" class="btn-secondary" @click="outcome(nextNoAnswerStatus(current.logging_status))">No answer</button>
						<button type="button" class="btn-secondary" @click="outcome('Reminded')">Reminded</button>
						<button type="button" class="btn-secondary" @click="outcome('Completed')">Logged</button>
						<button type="button" class="btn-secondary" @click="$emit('open', current.name, { focus: 'comments' })"><Icon name="pencil" size="sm" /> Add note</button>
					</div>
				</article>
			</template>
		</section>

		<!-- People -->
		<section v-else-if="modelTab === 'people'" aria-label="People">
			<label class="relative mb-3 block">
				<span class="sr-only">Find a participant</span>
				<Icon name="search" size="sm" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
				<input ref="searchInput" :value="search" class="field-input !mt-0 pl-9" placeholder="Find someone who called back" @input="$emit('update:search', $event.target.value)" />
			</label>
			<div class="kit-panel overflow-hidden">
				<button v-for="row in rows" :key="row.name" type="button" class="list-row !grid-cols-[auto_minmax(0,1fr)_auto] !gap-3" @click="$emit('open', row.name)">
					<Avatar :name="row.display_name" size="sm" />
					<span class="min-w-0">
						<span class="block truncate font-semibold text-ink">{{ row.display_name }}</span>
						<span class="block truncate text-xs text-muted">{{ row.contact_phone || "No phone" }}</span>
					</span>
					<span :class="pillClass(statusTone('logging_status', row.logging_status))">{{ shortStatus(row.logging_status) }}</span>
				</button>
				<p v-if="!rows.length" class="px-4 py-10 text-center text-sm text-muted">No one matches that search.</p>
			</div>
		</section>

		<!-- Progress -->
		<section v-else aria-label="Campaign progress">
			<div class="grid grid-cols-2 gap-2.5">
				<StatTile label="Needs follow-up" :value="summary.needsFollowUp" icon="phone" :hint="`${summary.notResponding} not responding`" :attention="summary.needsFollowUp > 0" />
				<StatTile label="Completed" :value="summary.completed" icon="circle-check" :hint="`of ${summary.total} registered`" />
				<StatTile label="Kits undelivered" :value="summary.undelivered" icon="truck" />
				<StatTile label="Hours logged" :value="summary.hoursLogged" icon="clock" :hint="summary.hoursExpected ? `of ${summary.hoursExpected} expected` : ''" />
			</div>
			<p class="eyebrow mb-2 mt-5">Follow-up stages</p>
			<div class="kit-panel p-4">
				<div v-for="stage in stages" :key="stage.label" class="flex items-center gap-3 py-1 text-[13px]">
					<span class="w-32 shrink-0 text-[color:var(--ink-2)]">{{ stage.label }}</span>
					<span class="h-1.5 flex-1 overflow-hidden rounded-full bg-soft"><span class="block h-full rounded-full" :class="stage.bar" :style="{ width: `${summary.total ? (stage.count / summary.total) * 100 : 0}%` }"></span></span>
					<span class="w-6 text-right font-semibold tabular-nums text-ink">{{ stage.count }}</span>
				</div>
			</div>
		</section>
	</div>
</template>

<script setup>
import { computed, ref } from "vue";
import Avatar from "../Avatar.vue";
import Icon from "../Icon.vue";
import StatTile from "../StatTile.vue";
import { pillClass } from "../../lib/tones";
import { LOGGING_STAGES, callLink, needsFollowUp, nextNoAnswerStatus, shortStatus, statusTone, whatsappLink } from "../../lib/campaignDashboard";

const props = defineProps({
	rows: { type: Array, required: true },
	allRows: { type: Array, required: true },
	summary: { type: Object, required: true },
	tab: { type: String, default: "queue" },
	assignedOnly: Boolean,
	search: { type: String, default: "" },
});
const emit = defineEmits(["save", "open", "update:tab", "update:assignedOnly", "update:search"]);

const TABS = [
	{ id: "queue", label: "Queue" },
	{ id: "people", label: "People" },
	{ id: "progress", label: "Progress" },
];
const BAR = { ok: "bg-ok", warn: "bg-warn", bad: "bg-bad", info: "bg-navy-600", muted: "bg-line-strong" };

const modelTab = computed(() => props.tab);
const searchInput = ref(null);
const currentName = ref(null);

// The queue ignores the People search so a lookup never hides the next call.
const queue = computed(() => props.allRows.filter(needsFollowUp));
const position = computed(() => Math.max(0, queue.value.findIndex((row) => row.name === currentName.value)));
const current = computed(() => queue.value.find((row) => row.name === currentName.value) || queue.value[0] || null);
const stages = computed(() => [
	{ label: "Not set", count: props.summary.stages[""] || 0, bar: BAR.muted },
	...LOGGING_STAGES.map((stage) => ({ label: stage, count: props.summary.stages[stage] || 0, bar: BAR[statusTone("logging_status", stage)] })),
	...(props.summary.otherStages ? [{ label: "Other", count: props.summary.otherStages, bar: BAR.bad }] : []),
]);

function cardMeta(row) {
	return [row.temp_company, `${row.kits_requested || 0} kits`, `${row.hours_logged || 0} hrs`].filter(Boolean).join(" · ");
}
function step(delta) {
	const list = queue.value;
	if (!list.length) return;
	const at = list.findIndex((row) => row.name === current.value?.name);
	currentName.value = list[(at + delta + list.length) % list.length].name;
}
// Record the result, then move on to whoever was next before the change.
function outcome(value) {
	const list = queue.value;
	const at = list.findIndex((row) => row.name === current.value.name);
	const next = list.length > 1 ? list[(at + 1) % list.length].name : null;
	emit("save", current.value.name, "logging_status", value);
	currentName.value = next;
}

defineExpose({ focusSearch: () => searchInput.value?.focus() });
</script>
