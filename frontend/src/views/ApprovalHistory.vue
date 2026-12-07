<template>
	<div class="mx-auto max-w-6xl space-y-5">
		<PageHeader :eyebrow="section.label" title="Approved by me" :subtitle="section.subtitle" />
		<p v-if="loading" class="text-muted" role="status">Loading approvals…</p>
		<p v-else-if="error" class="rounded-xl border border-bad bg-bad-soft p-4 text-sm text-bad" role="alert">{{ error }}</p>
		<template v-else>
			<div class="kit-panel grid gap-4 p-4 sm:grid-cols-[1fr_14rem] sm:p-5">
				<label class="block min-w-0 text-sm font-medium">Search approvals
					<input v-model.trim="search" type="search" class="history-input" placeholder="Request ID, name, project or purpose" />
				</label>
				<label class="block text-sm font-medium">Current status
					<select v-model="status" class="history-input">
						<option value="">All statuses</option>
						<option v-for="option in statuses" :key="option">{{ option }}</option>
					</select>
				</label>
			</div>
			<section class="kit-panel overflow-hidden" aria-label="Approved requests">
				<div v-if="!filtered.length" class="p-8 text-center">
					<h2 class="font-semibold">{{ rows.length ? 'No matching approvals' : 'No approvals yet' }}</h2>
					<p class="mt-1 text-sm text-muted">{{ rows.length ? 'Try a different search or status.' : 'Requests you approve will appear here.' }}</p>
				</div>
				<template v-else>
					<div class="border-b border-line px-4 py-3 text-sm font-medium text-muted sm:px-5">
						{{ filtered.length }} {{ filtered.length === 1 ? 'approval' : 'approvals' }}
					</div>
					<ul class="divide-y divide-line">
						<li v-for="row in filtered" :key="row.name">
							<RouterLink :to="{ path: section.path, query: { [section.queryKey]: row.name, approved: '1' } }"
								class="grid gap-3 px-4 py-4 hover:bg-soft focus-visible:bg-soft sm:grid-cols-[minmax(0,1fr)_minmax(0,11rem)_auto] sm:items-center sm:px-5">
								<div class="min-w-0">
									<strong class="block break-words text-ink">{{ row.label }}</strong>
									<p class="text-xs text-muted">{{ row.name }} <span v-if="row.project">· {{ row.project }}</span></p>
									<p v-if="row.description" class="mt-1 truncate text-sm text-muted">{{ row.description }}</p>
								</div>
								<div class="text-sm">
									<span class="inline-block rounded-full bg-soft px-2.5 py-1 text-xs font-semibold text-ink">{{ row.status }}</span>
									<p class="mt-1 text-xs text-muted">Approved {{ dateLabel(row.approved_on) }}</p>
								</div>
								<span class="flex items-center gap-2 text-sm font-semibold tabular-nums text-ink sm:justify-end">
									{{ money(row) }} <Icon name="arrow-right" size="sm" class="shrink-0 text-accent" />
								</span>
							</RouterLink>
						</li>
					</ul>
				</template>
			</section>
		</template>
	</div>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";
import PageHeader from "../components/PageHeader.vue";
import Icon from "../components/Icon.vue";
import { call } from "../lib/frappe";

const sections = {
	expenses: { label: "Expenses & invoices", subtitle: "Expense claims you approved and their current settlement status.", path: "/expense-claim-workflow", queryKey: "claim" },
	advances: { label: "Advances", subtitle: "Advance requests you approved and their current status.", path: "/advance-workflow", queryKey: "advance" },
	purchases: { label: "Purchasing", subtitle: "Purchase orders you approved and their current status.", path: "/purchase-approvals", queryKey: "order" },
};
const route = useRoute();
const section = computed(() => sections[route.params.kind]);
const rows = ref([]), search = ref(""), status = ref("");
const loading = ref(true), error = ref("");
const statuses = computed(() => [...new Set(rows.value.map((row) => row.status).filter(Boolean))].sort());
const filtered = computed(() => rows.value.filter((row) =>
	(!status.value || row.status === status.value) &&
	[row.name, row.label, row.project, row.description].join(" ").toLowerCase().includes(search.value.toLowerCase()),
));
const money = (row) => new Intl.NumberFormat("en-IN", { style: "currency", currency: row.currency }).format(row.amount);
const dateLabel = (value) => new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(String(value).replace(" ", "T")));

watch(() => route.params.kind, async (kind, _previous, onCleanup) => {
	let active = true;
	onCleanup(() => { active = false; });
	error.value = search.value = status.value = "";
	loading.value = true;
	rows.value = [];
	try {
		const result = await call("volunteering.volunteering.approval_history.get_my_approvals", { kind });
		if (active) rows.value = result;
	} catch (e) {
		if (active) error.value = e.message;
	} finally {
		if (active) loading.value = false;
	}
}, { immediate: true });
</script>

<style scoped>
.history-input { @apply mt-1.5 block min-h-11 w-full rounded-xl border border-line bg-surface px-3 py-2 text-base font-normal text-ink; }
</style>
