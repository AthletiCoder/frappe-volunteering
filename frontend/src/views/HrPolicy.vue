<template>
  <div class="max-w-6xl mx-auto space-y-5">
    <PageHeader title="Leave and attendance policy" subtitle="Dated leave and attendance rules." eyebrow="HR management">
      <template #actions><RouterLink :to="{ path: '/people', query: { tab: 'leave' } }" class="btn-secondary">Leave balances</RouterLink></template>
    </PageHeader>
    <p v-if="error" role="alert" class="message-error">{{ error }}</p>
    <p v-if="loading" role="status" class="text-muted">Loading HR policy…</p>
    <template v-else-if="workspace.can_override">
        <HrPolicyEditor section="time_leave" />
    </template>
    <p v-else-if="!error" role="alert" class="message-error">Only HR Managers can open HR policy.</p>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue';
import { RouterLink } from 'vue-router';
import HrPolicyEditor from '../components/HrPolicyEditor.vue';
import PageHeader from '../components/PageHeader.vue';
import { call } from '../lib/frappe';
const workspace = ref({}), loading = ref(true), error = ref('');
onMounted(async () => {
  try { workspace.value = await call('volunteering.volunteering.time_leave_portal.get_time_workspace', { view: 'mine' }); }
  catch (err) { error.value = err.message; }
  finally { loading.value = false; }
});
</script>
