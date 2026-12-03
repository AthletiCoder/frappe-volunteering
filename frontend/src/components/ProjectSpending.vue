<template>
	<section ref="section" class="rounded-2xl border border-line bg-surface px-4 py-5 shadow-soft sm:p-6" aria-labelledby="project-spending-title">
		<h2 id="project-spending-title" class="text-lg font-semibold text-ink">Project spending register</h2>
		<p v-if="loading" class="mt-3 text-sm text-muted" role="status">Loading project spending…</p>
		<div v-else-if="error" class="mt-3 flex flex-wrap items-center gap-3" role="alert">
			<p class="text-sm text-bad">{{ error }}</p>
			<button type="button" class="btn-secondary" @click="load">Retry</button>
		</div>
		<template v-else>
			<div class="mt-4 flex flex-wrap gap-2" aria-label="Spending records" role="group">
				<button v-for="option in options" :key="option.key" type="button"
					:class="tab === option.key ? 'btn-primary' : 'btn-secondary'"
					:aria-pressed="tab === option.key" @click="switchTo(option.key)">
					{{ option.label }} <span class="ml-1 tabular-nums">{{ data[option.key].length }}</span>
				</button>
			</div>
			<template v-if="tab === 'ledger_budget'">
				<p v-if="!data.ledger_budget.length" class="mt-4 text-sm text-muted">No ledger allocations or commitments yet.</p>
				<div v-else class="mt-4 overflow-x-auto rounded-xl border border-line">
					<table class="w-full min-w-[32rem] text-left text-sm" aria-label="Budget by expense ledger">
						<thead class="bg-soft text-muted">
							<tr><th scope="col" class="px-4 py-3">Expense ledger</th><th scope="col" class="px-4 py-3 text-right">Allocated</th><th scope="col" class="px-4 py-3 text-right">Committed</th><th scope="col" class="px-4 py-3 text-right">Remaining</th></tr>
						</thead>
						<tbody class="divide-y divide-line">
							<tr v-for="line in data.ledger_budget" :key="line.expense_account">
								<th scope="row" class="px-4 py-3 font-medium">{{ line.expense_account === '__unassigned__' ? 'Ledger not assigned' : line.expense_account }}</th>
								<td class="px-4 py-3 text-right tabular-nums">{{ line.is_budgeted ? money(line.allocated) : '—' }}</td>
								<td class="px-4 py-3 text-right tabular-nums">{{ money(line.consumed) }}</td>
								<td class="px-4 py-3 text-right tabular-nums" :class="{ 'text-bad': line.is_budgeted && line.remaining < 0 }">{{ line.is_budgeted ? money(line.remaining) : '—' }}</td>
							</tr>
						</tbody>
					</table>
				</div>
			</template>
			<template v-else>
				<div class="mt-4 grid gap-3 sm:grid-cols-[1fr_minmax(11rem,16rem)]">
					<label class="block text-sm font-medium">Find a {{ tab === 'claims' ? 'claim' : 'purchase order' }}
						<input v-model.trim="search" type="search" class="register-input" :placeholder="tab === 'claims' ? 'Claim ID, employee or purpose' : 'Order ID or supplier'" />
					</label>
					<label class="block text-sm font-medium">Stage
						<select v-model="stage" class="register-input">
							<option value="">All stages</option>
							<option v-for="value in stages" :key="value">{{ value }}</option>
						</select>
					</label>
				</div>
				<p v-if="!visible.length" class="mt-4 text-sm text-muted">{{ rows.length ? 'No matching submissions.' : 'No submissions for this project yet.' }}</p>
				<ul v-else class="mt-4 divide-y divide-line rounded-xl border border-line">
					<li v-for="row in visible" :key="row.name">
						<RouterLink :to="detailRoute(row)" class="grid gap-2 px-4 py-3 hover:bg-soft focus-visible:bg-soft sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] sm:items-center">
							<div class="min-w-0">
								<strong class="block break-words text-sm text-ink">{{ row.employee_name || row.supplier_name || row.name }}</strong>
								<span class="block text-xs text-muted">{{ row.name }} · {{ dateLabel(row.posting_date || row.transaction_date) }}</span>
								<span v-if="row.purpose" class="block truncate text-sm text-muted">{{ row.purpose }}</span>
							</div>
							<div class="min-w-0 text-sm">
								<span class="inline-block rounded-full bg-soft px-2.5 py-1 text-xs font-semibold text-ink">{{ row.stage }}</span>
								<span v-if="row.pending_with" class="mt-0.5 block break-words text-xs text-muted">With {{ row.pending_with }}</span>
							</div>
							<span class="flex items-center gap-2 text-sm font-semibold tabular-nums text-ink sm:justify-end">
								{{ money(row.claimed_amount ?? row.grand_total, row.currency) }}
								<Icon name="arrow-right" size="sm" class="shrink-0 text-accent" />
							</span>
						</RouterLink>
					</li>
				</ul>
			</template>
		</template>
	</section>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";
import Icon from "./Icon.vue";
import { call } from "../lib/frappe";

const props = defineProps({
	project: { type: String, required: true },
	currency: { type: String, default: "INR" },
	startAt: { type: String, default: "" },
});
const options = [
	{ key: "claims", label: "Expense claims" },
	{ key: "orders", label: "Purchase orders" },
	{ key: "ledger_budget", label: "Ledger budget" },
];
const section = ref(null);
const data = ref({ claims: [], orders: [], ledger_budget: [] });
const loading = ref(true), error = ref("");
const tab = ref(options.some(option => option.key === props.startAt) ? props.startAt : "claims");
const search = ref(""), stage = ref("");
const rows = computed(() => data.value[tab.value]);
const stages = computed(() => [...new Set(rows.value.map(row => row.stage).filter(Boolean))].sort());
const visible = computed(() => rows.value.filter(row =>
	(!stage.value || row.stage === stage.value) &&
	[row.name, row.employee_name, row.supplier_name, row.purpose, row.pending_with].join(" ").toLowerCase().includes(search.value.toLowerCase()),
));
const dateLabel = (value) => value ? new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(value)) : "—";
const money = (amount, currency = props.currency) =>
	new Intl.NumberFormat("en-IN", { style: "currency", currency: currency || props.currency }).format(Number(amount || 0));

function switchTo(key) {
	tab.value = key;
	search.value = stage.value = "";
}
function detailRoute(row) {
	const query = { review_project: props.project };
	return tab.value === "claims"
		? { path: "/expense-claim-workflow", query: { ...query, claim: row.name } }
		: { path: "/purchase-accounts", query: { ...query, order: row.name } };
}
async function load() {
	loading.value = true;
	error.value = "";
	try {
		data.value = await call("volunteering.volunteering.project_finance.get_spending", { project: props.project });
	} catch (e) {
		error.value = e.message;
	} finally {
		loading.value = false;
	}
}
onMounted(() => {
	if (props.startAt) section.value?.scrollIntoView({ block: "start" });
	load();
});
</script>

<style scoped>
section { scroll-margin-top: 6rem; }
.register-input { @apply mt-1.5 block min-h-11 w-full rounded-xl border border-line bg-surface px-3 py-2 text-base font-normal text-ink; }
</style>
