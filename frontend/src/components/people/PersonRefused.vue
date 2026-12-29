<template>
	<section v-if="error || data?.rows.length" class="form-card space-y-4" aria-labelledby="refused-leave">
		<div>
			<h2 id="refused-leave" class="form-title">Refused earned leave</h2>
			<p v-if="data?.rows.length" class="mt-1 text-sm text-muted">{{ payoutDays(data.kept) }} of the balance can carry into the next year on top of the usual limit.</p>
		</div>
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-if="notice" class="message-success" role="status">{{ notice }}</p>
		<ul v-if="data?.rows.length" class="divide-y divide-line border-y border-line">
			<li v-for="row in data.rows" :key="row.name" class="space-y-3 py-4">
				<div class="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
					<div class="min-w-0 text-sm">
						<p class="text-base font-medium text-ink">{{ payoutDays(row.days) }}<span class="font-normal text-muted"> · {{ timeDate(row.from_date) }}{{ row.to_date !== row.from_date ? ` – ${timeDate(row.to_date)}` : "" }}</span></p>
						<p class="text-muted">Asked on {{ timeDate(row.applied_on) }}, refused on {{ timeDate(row.refused_on) }} by {{ row.refused_by }}</p>
						<p v-if="row.reason" class="break-words text-muted">“{{ row.reason }}”</p>
						<p v-if="!row.counted" class="break-words font-medium text-warn">Not carried forward: {{ row.note }}</p>
						<p v-else-if="row.note" class="break-words text-muted">Counted again: {{ row.note }}</p>
					</div>
					<button v-if="!data.own && open !== row.name" type="button" class="btn-secondary" :disabled="busy" @click="start(row)">{{ row.counted ? "Don't count" : "Count again" }}</button>
				</div>
				<form v-if="open === row.name" class="space-y-3 rounded-xl bg-soft p-4" @submit.prevent="save(row)">
					<p class="text-sm text-ink">{{ row.counted ? "These days will follow the usual carry-forward limit. The balance itself does not change." : "These days will carry forward on top of the usual limit again." }}</p>
					<label class="field-label">Reason<textarea v-model.trim="reason" class="field-input" rows="2" minlength="10" maxlength="2000" required :disabled="busy" /></label>
					<div class="flex flex-wrap gap-2"><button class="btn-primary" :disabled="busy">Save</button><button type="button" class="btn-secondary" :disabled="busy" @click="open = ''">Go back</button></div>
				</form>
			</li>
		</ul>
		<p v-if="data?.own" class="text-sm text-muted">Another HR Manager or a System Manager must handle your own refused leave.</p>
	</section>
</template>

<script setup>
import { onMounted, ref } from "vue";
import { call } from "../../lib/frappe";
import { payoutDays } from "../../lib/leavePayouts.js";
import { timeDate } from "../../lib/timeRequests.js";

const props = defineProps({ employee: { type: String, required: true } });
const emit = defineEmits(["changed"]);
const data = ref(null), error = ref(""), notice = ref(""), busy = ref(false), open = ref(""), reason = ref("");

function start(row) {
	open.value = row.name;
	reason.value = notice.value = error.value = "";
}
async function run(method, args, message) {
	if (busy.value) return;
	busy.value = true;
	error.value = notice.value = "";
	try {
		data.value = await call(`volunteering.volunteering.refused_leave.${method}`, args);
		open.value = "";
		if (message) {
			notice.value = message;
			emit("changed");
		}
	} catch (e) {
		error.value = e.message;
	} finally {
		busy.value = false;
	}
}
const save = (row) => run("count_refused_leave", { name: row.name, expected_modified: row.modified, counted: row.counted ? 0 : 1, reason: reason.value }, "Saved.");
onMounted(() => run("get_refused_leave", { employee: props.employee }));
</script>
