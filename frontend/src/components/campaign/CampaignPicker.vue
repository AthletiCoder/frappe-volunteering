<template>
	<div class="relative min-w-0" data-cd-pop="campaign">
		<button type="button" class="group flex min-w-0 max-w-full items-center gap-1.5 rounded-lg text-left" :aria-expanded="open" aria-haspopup="listbox" @click="toggle">
			<h1 class="truncate font-display font-semibold tracking-tight text-ink" :class="compact ? 'text-base' : 'text-2xl'">{{ current?.title || current?.name || "Choose a campaign" }}</h1>
			<Icon name="chevron-down" :size="compact ? 'sm' : 'md'" class="shrink-0 text-muted transition-transform group-hover:text-ink" :class="{ 'rotate-180': open }" />
		</button>
		<div v-if="open" class="cd-pop absolute left-0 top-full z-40 mt-2 w-[min(24rem,calc(100vw-2rem))] p-1.5" role="listbox" aria-label="Campaigns" @keydown.esc="open = false">
			<label class="relative mb-1 block px-1 pt-1">
				<span class="sr-only">Search campaigns</span>
				<Icon name="search" size="sm" class="pointer-events-none absolute left-4 top-1/2 mt-0.5 -translate-y-1/2 text-muted" />
				<input ref="input" v-model="query" class="field-input !mt-0 !py-2 pl-9" placeholder="Search campaigns" />
			</label>
			<div class="max-h-[22rem] overflow-y-auto">
				<button
					v-for="campaign in filtered"
					:key="campaign.name"
					type="button"
					role="option"
					:aria-selected="campaign.name === modelValue"
					class="cd-pop__item w-full items-start text-left"
					:class="{ 'bg-navy-50': campaign.name === modelValue }"
					@click="choose(campaign.name)"
				>
					<span class="min-w-0 flex-1">
						<span class="block truncate font-semibold text-ink">{{ campaign.title || campaign.name }}</span>
						<span class="block truncate text-xs text-muted">{{ [campaign.location_name, `${campaign.participants} participants`].filter(Boolean).join(" · ") }}</span>
					</span>
					<span v-if="campaign.status" class="pill pill--muted shrink-0">{{ campaign.status }}</span>
				</button>
				<p v-if="!filtered.length" class="px-3 py-4 text-sm text-muted">No campaign matches that search.</p>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue";
import Icon from "../Icon.vue";

const props = defineProps({
	campaigns: { type: Array, default: () => [] },
	modelValue: { type: String, default: "" },
	compact: Boolean,
});
const emit = defineEmits(["update:modelValue"]);

const open = ref(false);
const query = ref("");
const input = ref(null);
const current = computed(() => props.campaigns.find((c) => c.name === props.modelValue));
const filtered = computed(() => {
	const q = query.value.trim().toLowerCase();
	return props.campaigns.filter((c) => !q || `${c.title} ${c.location_name || ""} ${c.status || ""}`.toLowerCase().includes(q));
});

async function toggle() {
	open.value = !open.value;
	query.value = "";
	if (open.value) {
		await nextTick();
		input.value?.focus();
	}
}
function choose(name) {
	open.value = false;
	if (name !== props.modelValue) emit("update:modelValue", name);
}
// Close on any click outside; triggers don't stop clicks, so other menus close too.
const close = (event) => {
	if (!event.target.closest?.('[data-cd-pop="campaign"]')) open.value = false;
};
onMounted(() => document.addEventListener("click", close));
onBeforeUnmount(() => document.removeEventListener("click", close));
</script>
