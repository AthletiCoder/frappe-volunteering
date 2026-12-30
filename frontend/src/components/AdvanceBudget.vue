<template>
	<section class="form-card mb-5" aria-labelledby="advance-budget-title">
		<h2 id="advance-budget-title" class="form-title">{{ title }}</h2>
		<p v-if="loading" class="text-sm text-muted" role="status">Loading the project budget…</p>
		<div v-else-if="error" class="flex flex-wrap items-center gap-3" role="alert">
			<p class="text-sm text-bad">{{ error }}</p>
			<button type="button" class="btn-secondary" @click="load">Retry</button>
		</div>
		<template v-else>
			<p class="form-hint">
				{{ projectName }}. {{ periodic ? `This is the ${word} in which the money will be used.` : "One budget covers the whole project." }}
			</p>

			<dl class="grid grid-cols-2 gap-3 lg:grid-cols-4">
				<div class="figure">
					<dt>Budget</dt>
					<dd>{{ now.has_budget ? formatMoney(now.available) : "None" }}</dd>
					<dd v-if="now.has_budget && budgetHint(now)" class="figure__note">{{ budgetHint(now) }}</dd>
				</div>
				<div class="figure">
					<dt>Advances given</dt>
					<dd>{{ formatMoney(now.given) }}</dd>
					<dd v-if="now.given" class="figure__note">{{ formatMoney(now.given_to_person) }} of it to {{ employeeName }}</dd>
				</div>
				<div class="figure">
					<dt>Spent</dt>
					<dd>{{ formatMoney(now.spent) }}</dd>
					<dd class="figure__note">Approved bills<template v-if="now.pending">; {{ formatMoney(now.pending) }} more waiting</template></dd>
				</div>
				<div class="figure" :class="{ 'figure--over': over }">
					<dt>Left after request</dt>
					<dd :class="{ 'text-bad': over }">{{ over ? `${formatMoney(-now.left_after)} over` : formatMoney(now.left_after) }}</dd>
					<dd class="figure__note">After bills and advances not billed yet</dd>
				</div>
			</dl>

			<p v-if="!now.has_budget" class="warning-box mt-4">
				No budget is approved for {{ now.label || "this project" }}. You can still decide this request.
			</p>
			<p v-else-if="over" class="warning-box mt-4">
				This request would go {{ formatMoney(-now.left_after) }} past the budget{{ periodic ? ` for ${now.label}` : "" }}. You can still decide it.
			</p>

			<div v-if="now.has_budget" class="mt-5">
				<div class="bar" aria-hidden="true">
					<span
						v-for="part in shownParts"
						:key="part.key"
						:class="['bar__part', `part--${part.key}`]"
						:style="{ width: `${part.width}%` }"
						:title="`${part.label}: ${formatMoney(part.amount)}`"
					/>
					<span v-if="bar.limit !== null" class="bar__limit" :style="{ left: `${bar.limit}%` }" />
				</div>
				<ul class="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-sm">
					<li v-for="part in bar.parts" :key="part.key" class="flex items-center gap-2">
						<span :class="['swatch', `part--${part.key}`]" aria-hidden="true" />
						<span class="text-muted">{{ part.label }}</span>
						<strong class="tabular-nums">{{ formatMoney(part.amount) }}</strong>
					</li>
				</ul>
				<p v-if="bar.limit !== null" class="mt-2 text-xs text-muted">The line on the bar is where the budget ends.</p>
			</div>

			<ul v-if="notes.length" class="mt-4 space-y-1 text-sm text-muted">
				<li v-for="note in notes" :key="note">{{ note }}</li>
			</ul>

			<div v-if="periodic" class="mt-6 border-t border-line pt-5">
				<h3 class="text-base font-semibold">Earlier {{ word }}s</h3>
				<p v-if="!budget.earlier.length" class="mt-1 text-sm text-muted">There are no earlier {{ word }}s with a budget or spending.</p>
				<ul v-else class="mt-2 divide-y divide-line">
					<li v-for="row in shownEarlier" :key="row.label" class="py-4">
						<div class="flex flex-wrap items-baseline justify-between gap-x-4">
							<strong class="text-sm">{{ row.label }}<span v-if="row.running" class="ml-2 rounded-full bg-soft px-2 py-0.5 text-xs font-medium text-muted">Still running</span></strong>
							<span class="text-sm text-muted">{{ usedPercent(row) === null ? "No budget" : `${usedPercent(row)}% used` }}</span>
						</div>
						<div v-if="usedPercent(row) !== null" class="bar bar--thin mt-2" aria-hidden="true">
							<span v-if="row.spent" class="bar__part part--spent" :style="{ width: `${share(row, row.spent)}%` }" />
							<span v-if="row.pending" class="bar__part part--pending" :style="{ width: `${share(row, row.pending)}%` }" />
						</div>
						<dl class="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 text-sm sm:grid-cols-4">
							<div>
								<dt class="text-xs text-muted">Budget</dt>
								<dd class="font-medium tabular-nums">{{ row.has_budget ? formatMoney(row.available) : "None" }}</dd>
								<dd v-if="row.has_budget && budgetHint(row)" class="text-xs text-muted">{{ budgetHint(row) }}</dd>
							</div>
							<div>
								<dt class="text-xs text-muted">Advances given</dt>
								<dd class="font-medium tabular-nums">{{ formatMoney(row.given) }}</dd>
								<dd v-if="row.still_held" class="text-xs text-muted">{{ formatMoney(row.still_held) }} not billed or returned yet</dd>
							</div>
							<div>
								<dt class="text-xs text-muted">Spent</dt>
								<dd class="font-medium tabular-nums">{{ formatMoney(row.spent) }}</dd>
								<dd v-if="row.pending" class="text-xs text-muted">{{ formatMoney(row.pending) }} more waiting</dd>
							</div>
							<div>
								<dt class="text-xs text-muted">{{ row.left < 0 ? "Over budget" : "Left unspent" }}</dt>
								<dd class="font-medium tabular-nums" :class="{ 'text-bad': row.left < 0 }">{{ formatMoney(Math.abs(row.left)) }}</dd>
							</div>
						</dl>
					</li>
				</ul>
				<button v-if="budget.earlier.length > SHOWN" type="button" class="btn-secondary mt-2 text-sm" @click="showAll = !showAll">
					{{ showAll ? "Show fewer" : `Show all ${budget.earlier.length}` }}
				</button>
			</div>
		</template>
	</section>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { call } from "../lib/frappe";
import { formatMoney } from "../lib/money";
import { budgetHint, budgetParts, periodWord, usedPercent } from "../lib/advanceBudget";

const props = defineProps({
	advance: { type: String, required: true },
	employeeName: { type: String, default: "this employee" },
	projectName: { type: String, default: "" },
});
const SHOWN = 4;
const budget = ref(null);
const loading = ref(true);
const error = ref("");
const showAll = ref(false);

const now = computed(() => budget.value.now);
const periodic = computed(() => budget.value.period !== "Whole project");
const word = computed(() => periodWord(budget.value.period));
const title = computed(() => (budget.value?.now.label ? `Project budget · ${budget.value.now.label}` : "Project budget"));
const over = computed(() => now.value.left_after < 0);
const bar = computed(() => budgetParts(budget.value));
const shownParts = computed(() => bar.value.parts.filter((part) => part.amount > 0));
const shownEarlier = computed(() => (showAll.value ? budget.value.earlier : budget.value.earlier.slice(0, SHOWN)));
const share = (row, amount) => (amount / Math.max(row.available, row.spent + row.pending)) * 100;
const notes = computed(() => {
	const { person_held, to_pay, waiting } = budget.value;
	return [
		person_held > 0 && `${props.employeeName} still has ${formatMoney(person_held)} from earlier advances for this project, not billed or returned yet.`,
		to_pay > 0 && `${formatMoney(to_pay)} of other approved advances is waiting to be paid by Accounts.`,
		waiting.count > 0 &&
			`${waiting.count} other advance ${waiting.count === 1 ? "request is" : "requests are"} waiting for approval (${formatMoney(waiting.amount)}), not counted above.`,
	].filter(Boolean);
});

async function load() {
	const name = props.advance;
	loading.value = true;
	error.value = "";
	showAll.value = false;
	try {
		const result = await call("volunteering.volunteering.advance_budget.get_advance_budget", { name });
		if (name === props.advance) budget.value = result;
	} catch (e) {
		if (name === props.advance) error.value = e.message || String(e);
	} finally {
		if (name === props.advance) loading.value = false;
	}
}
watch(() => props.advance, () => { budget.value = null; load(); }, { immediate: true });
</script>

<style scoped>
.figure { @apply min-w-0 rounded-xl bg-soft p-3; }
.figure--over { background: var(--bad-soft); }
.figure dt { @apply text-xs text-muted; }
.figure dd { @apply mt-1 text-lg font-semibold tabular-nums; overflow-wrap: anywhere; }
.figure dd.figure__note { @apply mt-0.5 text-xs font-normal text-muted; }
/* One blue scale from certain to expected; marigold is the request being decided. */
.bar { position: relative; display: flex; height: 14px; gap: 2px; border-radius: 4px; background: var(--navy-50); }
.bar--thin { height: 6px; }
.bar__part { min-width: 2px; height: 100%; }
.bar__part:first-child { border-radius: 4px 0 0 4px; }
.bar__part:last-of-type { border-radius: 0 4px 4px 0; }
.bar__limit { position: absolute; top: -4px; bottom: -4px; width: 2px; background: var(--bad); box-shadow: 0 0 0 1px var(--surface); }
.swatch { width: 10px; height: 10px; flex: none; border-radius: 3px; }
.part--spent { background: #05224d; }
.part--pending { background: #4a74b4; }
.part--advances { background: #a9c0e2; }
.part--request { background: var(--marigold); }
</style>
