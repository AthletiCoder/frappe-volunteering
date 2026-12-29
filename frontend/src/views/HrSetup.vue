<template>
	<div class="mx-auto max-w-6xl space-y-5 pb-6">
		<PageHeader v-if="onlyLimits" title="Expense and advance limits" eyebrow="Accounts" subtitle="Set approval authority by employee grade." />
		<PageHeader v-else title="HR setup" eyebrow="HR management" subtitle="Lists, rules and limits that apply to everyone. Open People to change one employee." />

		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<p v-else-if="!homePayload" class="text-muted" role="status">Loading HR setup…</p>
		<p v-else-if="!tabs.length" class="message-error" role="alert">You do not have access to HR setup.</p>
		<template v-else>
			<div v-if="tabs.length > 1" class="segmented" role="tablist" aria-label="HR setup">
				<button v-for="item in tabs" :key="item.id" type="button" role="tab" :aria-selected="tab === item.id"
					:class="tab === item.id ? 'btn-primary' : 'btn-secondary'" @click="router.replace({ query: { tab: item.id } })">{{ item.label }}</button>
			</div>
			<!-- Tabs stay loaded, so switching between them keeps unsaved entries. -->
			<KeepAlive>
				<EmployeeLists v-if="tab === 'lists'" key="lists" @grades-changed="gradesVersion++" />
				<HrPolicyEditor v-else-if="tab === 'leave'" key="leave" v-model:workspace="policy" section="time_leave" />
				<OpeningBalances v-else-if="tab === 'opening'" key="opening" />
				<HrPolicyEditor v-else-if="tab === 'payroll'" key="payroll" v-model:workspace="policy" section="payroll" />
				<HolidaySettings v-else-if="tab === 'holidays'" key="holidays" />
				<GuideSettings v-else-if="tab === 'guide'" key="guide" :opens-records="opensEmployeeRecords(homePayload)" />
				<StatutoryForms v-else-if="tab === 'forms'" key="forms" />
				<!-- Limits are set per grade, so a new or renamed grade reloads them. -->
				<ApprovalLimits v-else :key="`limits-${gradesVersion}`" />
			</KeepAlive>
		</template>
	</div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import PageHeader from "../components/PageHeader.vue";
import ApprovalLimits from "../components/setup/ApprovalLimits.vue";
import EmployeeLists from "../components/setup/EmployeeLists.vue";
import GuideSettings from "../components/setup/GuideSettings.vue";
import HolidaySettings from "../components/setup/HolidaySettings.vue";
import HrPolicyEditor from "../components/setup/HrPolicyEditor.vue";
import OpeningBalances from "../components/setup/OpeningBalances.vue";
import StatutoryForms from "../components/setup/StatutoryForms.vue";
import { homePayload, loadHomePayload } from "../lib/home";
import { opensEmployeeRecords, setupTabs } from "../lib/hrSetup.js";

const route = useRoute(), router = useRouter();
const error = ref(""), policy = ref(null), gradesVersion = ref(0);
const tabs = computed(() => setupTabs(homePayload.value));
const tab = computed(() => (tabs.value.find((item) => item.id === route.query.tab) || tabs.value[0])?.id);
// Accounts Managers set the limits too, and nothing else here.
const onlyLimits = computed(() => tabs.value.length === 1 && tab.value === "limits");

onMounted(async () => {
	if (homePayload.value) return;
	try {
		await loadHomePayload();
	} catch (e) {
		if (!homePayload.value) error.value = e.message || String(e);
	}
});
</script>
