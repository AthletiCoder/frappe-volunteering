<template>
	<div class="kit-panel overflow-hidden">
		<p v-if="error" class="message-error m-4" role="alert">{{ error }}</p>
		<div class="flex flex-wrap items-baseline justify-between gap-2 border-b border-line p-4 text-sm sm:px-5">
			<span class="text-muted">Today</span>
			<span class="font-semibold text-ink">{{ person.attendance.today.status }}<template v-if="person.attendance.today.working_hours"> · {{ person.attendance.today.working_hours }} hours recorded</template></span>
		</div>
		<div class="p-4 sm:p-5 grid gap-5 lg:grid-cols-2">
			<section>
				<h3 class="section-title">Attendance and requests</h3>
				<div class="flex flex-wrap gap-2 mt-2">
					<span
						v-for="(count, status) in person.attendance.month"
						:key="status"
						class="metric-chip"
						>{{ status }}: {{ count }}</span
					>
					<span
						v-if="!Object.keys(person.attendance.month).length"
						class="text-sm text-muted"
						>No attendance marked this month.</span
					>
				</div>
				<div class="grid grid-cols-3 gap-2 mt-3 text-center">
					<div class="mini-stat">
						<strong>{{ person.requests.leave_pending }}</strong
						><span>Leave pending</span>
					</div>
					<div class="mini-stat">
						<strong>{{ person.requests.wfh_pending }}</strong
						><span>WFH pending</span>
					</div>
					<div class="mini-stat">
						<strong>{{ person.requests.attendance_fixes_pending }}</strong
						><span>Fixes pending</span>
					</div>
				</div>
			</section>

			<section>
				<h3 class="section-title">Projects</h3>
				<div v-if="person.projects.length" class="flex flex-wrap gap-2 mt-2">
					<span
						v-for="project in person.projects"
						:key="project.name"
						class="metric-chip"
					>
						{{ project.project_name || project.name }} ·
						{{ project.operational_status }}
					</span>
				</div>
				<p v-else class="text-sm text-muted mt-2">
					No current project membership.
				</p>
			</section>
		</div>

		<details class="border-t border-line group" :open="person.advances.length > 0">
			<summary
				class="cursor-pointer list-none p-4 sm:px-5 flex justify-between gap-3"
			>
				<span class="font-semibold text-ink">Advances</span>
				<span class="text-sm text-muted">{{ person.advances.length }} recent</span>
			</summary>
			<div class="px-4 sm:px-5 pb-5">
				<div v-if="!person.advances.length" class="text-sm text-muted">
					No advances.
				</div>
				<div
					v-for="advance in person.advances"
					:key="advance.name"
					class="grid gap-2 border-t border-line py-3 sm:grid-cols-[1fr_auto]"
				>
					<div>
						<a
							:href="advance.route"
							class="font-medium text-accent hover:underline"
							>{{ advance.name }}</a
						>
						<p class="text-sm text-muted">{{ advance.purpose || "—" }}</p>
						<p v-if="advance.intended_project" class="text-xs text-muted">
							Project: {{ advance.intended_project }}
						</p>
					</div>
					<div class="sm:text-right text-sm">
						<p class="font-medium">
							{{ advance.workflow_state || advance.status }}
						</p>
						<p class="text-muted">
							{{ money(advance.advance_amount) }} requested ·
							{{ money(advance.residual) }} open
						</p>
					</div>
				</div>
			</div>
		</details>

		<section class="border-t border-line p-4 sm:p-5 bg-soft/40">
			<div v-if="person.advance_control.frozen" class="text-sm mb-3">
				<p class="font-medium text-bad">New advance requests are frozen.</p>
				<p class="text-muted">
					{{ person.advance_control.reason }}
					<span v-if="person.advance_control.acted_on">
						· {{ dateTime(person.advance_control.acted_on) }}</span
					>
				</p>
			</div>
			<label class="block text-sm font-medium text-ink">
				{{
					person.advance_control.frozen
						? "Reason to unfreeze"
						: "Reason to freeze new advances"
				}}
				<textarea
					v-model.trim="reason"
					rows="2"
					maxlength="500"
					class="field-input mt-1"
					placeholder="Required for the audit history"
				></textarea>
			</label>
			<div class="flex justify-end mt-2">
				<button
					type="button"
					:class="
						person.advance_control.frozen ? 'btn-secondary' : 'btn-primary'
					"
					:disabled="saving || !reason"
					@click="changeFreeze"
				>
					{{
						saving
							? "Saving…"
							: person.advance_control.frozen
								? "Unfreeze advances"
								: "Freeze new advances"
					}}
				</button>
			</div>
		</section>
	</div>
</template>

<script setup>
import { ref } from "vue";
import { call } from "../../lib/frappe";
import { formatMoney } from "../../lib/money";

// One direct report, as their manager sees them. Salary and bank details are never included.
const props = defineProps({ person: { type: Object, required: true } });
const emit = defineEmits(["changed"]);
const saving = ref(false), error = ref(""), reason = ref("");
const money = (value) => formatMoney(value || 0);
const dateTime = (value) => (value ? new Date(value.replace(" ", "T")).toLocaleString() : "");

async function changeFreeze() {
	if (!reason.value || saving.value) return;
	saving.value = true;
	error.value = "";
	try {
		emit("changed", await call("volunteering.volunteering.advance_freeze.set_advance_freeze", {
			employee: props.person.employee, frozen: props.person.advance_control.frozen ? 0 : 1, reason: reason.value,
		}));
		reason.value = "";
	} catch (e) {
		error.value = e.message || String(e);
	} finally {
		saving.value = false;
	}
}
</script>

<style scoped>
.metric-chip {
	@apply rounded-full bg-soft px-2.5 py-1 text-xs text-muted;
}
.section-title {
	@apply text-sm font-semibold text-ink;
}
.mini-stat {
	@apply rounded-xl border border-line bg-surface p-2;
}
.mini-stat strong,
.mini-stat span {
	@apply block;
}
.mini-stat span {
	@apply mt-0.5 text-[11px] text-muted;
}
</style>
