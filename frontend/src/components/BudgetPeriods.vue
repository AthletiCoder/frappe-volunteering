<template>
	<div class="border-t border-line px-4 py-3 space-y-3">
		<p v-if="current" class="text-sm">
			<strong>{{ current.label }}:</strong>
			{{ formatMoney(current.committed) }} committed of
			{{ formatMoney(current.available) }} available,
			<strong :class="current.remaining < 0 ? 'text-bad' : ''">{{ left(current.remaining) }}</strong>
		</p>
		<p v-if="row.periods.not_allotted > 0" class="text-xs text-muted">
			{{ formatMoney(row.periods.not_allotted) }} of the approved budget is not yet allotted to
			a period.
		</p>
		<p v-if="notice" class="text-sm text-ok" role="status">{{ notice }}</p>

		<details v-for="year in row.periods.years" :key="year.start" class="rounded-xl border border-line">
			<summary class="cursor-pointer px-3 py-3 text-sm flex flex-wrap justify-between gap-x-4 gap-y-1">
				<strong>{{ year.label }}</strong>
				<span
					>{{ formatMoney(year.committed) }} of {{ formatMoney(yearBudget(year)) }} ·
					<span :class="year.remaining < 0 ? 'text-bad' : ''">{{ left(year.remaining) }}</span></span
				>
			</summary>
			<div class="px-3 pb-3 space-y-4">
				<p v-if="year.carried_in || year.carried_out" class="text-sm">
					<span v-if="year.carried_in"
						>{{ formatMoney(year.carried_in) }} was carried over from the year before.
					</span>
					<span v-if="year.carried_out"
						>{{ formatMoney(year.carried_out) }} was carried over into
						{{ year.next_label }}.</span
					>
				</p>
				<div v-if="row.periods.period !== 'Yearly'" class="overflow-x-auto">
					<table class="w-full text-sm">
						<thead class="text-left text-muted">
							<tr>
								<th class="py-2 pr-1 sm:pr-3">Period</th>
								<th class="hidden sm:table-cell py-2 px-1 sm:px-3 text-right">Allotted</th>
								<th class="py-2 px-1 sm:px-3 text-right">Available</th>
								<th class="hidden sm:table-cell py-2 px-1 sm:px-3 text-right">Approved</th>
								<th class="hidden sm:table-cell py-2 px-1 sm:px-3 text-right">Pending</th>
								<th class="sm:hidden py-2 px-1 sm:px-3 text-right">Used</th>
								<th class="py-2 pl-1 sm:pl-3 text-right">Left</th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="period in shownPeriods(year)"
								:key="period.start"
								class="border-t border-line"
								:class="period.current ? 'bg-accent-soft font-semibold' : ''"
							>
								<td class="py-2 pr-1 sm:pr-3">{{ period.label }}</td>
								<template v-if="period.budgeted">
									<td class="hidden sm:table-cell py-2 px-1 sm:px-3 text-right">{{ formatMoney(period.allotted) }}</td>
									<td class="py-2 px-1 sm:px-3 text-right">{{ formatMoney(period.available) }}</td>
								</template>
								<template v-else>
									<td class="hidden sm:table-cell" />
									<td class="py-2 px-1 sm:px-3 text-right text-muted">{{ period.outside ? "No budget" : "No budget yet" }}</td>
								</template>
								<td class="hidden sm:table-cell py-2 px-1 sm:px-3 text-right">{{ formatMoney(period.spent) }}</td>
								<td class="hidden sm:table-cell py-2 px-1 sm:px-3 text-right">
									{{ formatMoney(period.committed - period.spent) }}
								</td>
								<td class="sm:hidden py-2 px-1 sm:px-3 text-right">{{ formatMoney(period.committed) }}</td>
								<td
									class="py-2 pl-1 sm:pl-3 text-right"
									:class="period.budgeted && period.remaining < 0 ? 'text-bad' : ''"
								>
									{{ period.budgeted ? formatMoney(period.remaining) : "—" }}
								</td>
							</tr>
						</tbody>
					</table>
				</div>
				<div class="overflow-x-auto">
					<table class="w-full text-sm">
						<thead class="text-left text-muted">
							<tr>
								<th class="py-2 pr-1 sm:pr-3">Expense label</th>
								<th class="py-2 px-1 sm:px-3 text-right">Budget</th>
								<th class="hidden sm:table-cell py-2 px-1 sm:px-3 text-right">Approved</th>
								<th class="hidden sm:table-cell py-2 px-1 sm:px-3 text-right">Pending</th>
								<th class="sm:hidden py-2 px-1 sm:px-3 text-right">Used</th>
								<th class="py-2 pl-1 sm:pl-3 text-right">Left</th>
							</tr>
						</thead>
						<tbody>
							<tr v-for="label in year.labels" :key="label.budget_key" class="border-t border-line">
								<td class="py-2 pr-1 sm:pr-3">{{ label.label }}</td>
								<td class="py-2 px-1 sm:px-3 text-right">{{ formatMoney(yearBudget(label)) }}</td>
								<td class="hidden sm:table-cell py-2 px-1 sm:px-3 text-right">{{ formatMoney(label.spent) }}</td>
								<td class="hidden sm:table-cell py-2 px-1 sm:px-3 text-right">{{ formatMoney(label.pending) }}</td>
								<td class="sm:hidden py-2 px-1 sm:px-3 text-right">{{ formatMoney(label.committed) }}</td>
								<td class="py-2 pl-1 sm:pl-3 text-right" :class="label.remaining < 0 ? 'text-bad' : ''">
									{{ formatMoney(label.remaining) }}
								</td>
							</tr>
						</tbody>
					</table>
				</div>

				<button
					v-if="canCarry(year) && editing !== year.start"
					type="button"
					class="btn-secondary text-sm"
					@click="start(year)"
				>
					{{ year.carried_out ? "Change what was carried over" : "Carry over unspent money" }}
				</button>
				<p v-if="needsNextPeriod(year)" class="text-xs text-muted">
					To carry over unspent money, first add a budget period that starts in a later
					year.
				</p>
				<form
					v-if="editing === year.start"
					class="rounded-xl border border-line bg-bg p-3 space-y-3"
					@submit.prevent="carry(year)"
				>
					<p class="text-sm">
						Move unspent money from {{ year.label }} into the first period of
						{{ year.next_label }}. Anything you leave out stays in {{ year.label }}. Check that
						the grant allows it.
					</p>
					<label v-for="label in carryLabels(year)" :key="label.budget_key" class="field-label"
						>{{ label.label }}<input
							v-model="amounts[label.budget_key]"
							type="number"
							min="0"
							:max="most(label)"
							step="0.01"
							class="field-input"
							placeholder="0"
						/><span class="field-help">Up to {{ exact(most(label)) }}</span></label
					>
					<label class="field-label"
						>Reason *<textarea
							v-model.trim="reason"
							rows="2"
							maxlength="1000"
							required
							class="field-input"
							placeholder="For example, the grant allows unspent money to be used next year"
						></textarea>
					</label>
					<p v-if="error" class="text-sm text-bad" role="alert">{{ error }}</p>
					<div class="flex flex-wrap gap-2">
						<button class="btn-primary text-sm" :disabled="saving || !reason">
							{{ saving ? "Saving…" : `Carry over into ${year.next_label}` }}
						</button>
						<button type="button" class="btn-secondary text-sm" :disabled="saving" @click="editing = ''">
							Cancel
						</button>
					</div>
				</form>
			</div>
		</details>
	</div>
</template>

<script setup>
import { computed, reactive, ref } from "vue";
import { call } from "../lib/frappe";
import { formatMoney } from "../lib/money";

const props = defineProps({ row: { type: Object, required: true } });
const emit = defineEmits(["changed"]);

const editing = ref("");
const reason = ref("");
const error = ref("");
const notice = ref("");
const saving = ref(false);
const amounts = reactive({});

const current = computed(() =>
	props.row.periods.years
		.flatMap((year) => year.periods)
		.find((period) => period.current && period.budgeted),
);
// Empty months before budgeting began only take up space.
const shownPeriods = (year) =>
	year.periods.filter((period) => period.budgeted || period.committed);
const yearBudget = (item) => item.allotted + item.carried_in - item.carried_out;
const left = (value) =>
	value < 0 ? `${formatMoney(-value)} over` : `${formatMoney(value)} left`;
// Limits are shown to the paisa, because the server refuses anything above them.
const exact = (value) =>
	new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(value);
const most = (label) =>
	Math.max(0, Math.round((label.remaining + label.carried_out) * 100) / 100);
const carryLabels = (year) => year.labels.filter((label) => label.can_carry && most(label) > 0);
const canCarry = (year) =>
	props.row.can_carry && year.ended && year.next_label && carryLabels(year).length > 0;
const needsNextPeriod = (year) =>
	props.row.can_carry && year.ended && !year.next_label && carryLabels(year).length > 0;

function start(year) {
	Object.keys(amounts).forEach((key) => delete amounts[key]);
	for (const label of carryLabels(year)) amounts[label.budget_key] = label.carried_out || "";
	reason.value = error.value = notice.value = "";
	editing.value = year.start;
}
async function carry(year) {
	saving.value = true;
	error.value = "";
	try {
		const fresh = await call("volunteering.volunteering.budget_periods.carry_over_unspent", {
			project: props.row.project,
			year: year.start,
			amounts: Object.fromEntries(
				carryLabels(year).map((label) => [
					label.budget_key,
					Number(amounts[label.budget_key] || 0),
				]),
			),
			reason: reason.value,
			modified: props.row.modified,
		});
		editing.value = "";
		notice.value = `Saved. Unspent money from ${year.label} is updated in ${year.next_label}.`;
		emit("changed", fresh);
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		saving.value = false;
	}
}
</script>
