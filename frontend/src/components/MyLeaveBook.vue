<template>
	<div v-if="error || data?.years.length" class="space-y-3 border-t border-line pt-3">
		<h3 class="text-sm font-semibold text-ink">My leave book</h3>
		<p v-if="error" class="message-error" role="alert">{{ error }}</p>
		<div v-if="data?.years.length" class="flex flex-wrap items-center gap-2">
			<select v-if="data.years.length > 1" v-model.number="year" class="field-input !mt-0 !w-auto" aria-label="Leave year" :disabled="busy"><option v-for="item in data.years" :key="item" :value="item">{{ item }}</option></select>
			<button type="button" class="btn-secondary" :disabled="busy" @click="download(year)">{{ busy ? "Preparing…" : `Download ${year}` }}</button>
		</div>
		<button v-for="item in data?.notices || []" :key="item" type="button" class="block text-left text-sm font-medium text-accent hover:underline" :disabled="busy" @click="download(item, 1)">Leave limit notice, {{ item }}</button>
	</div>
</template>

<script setup>
import { onMounted, ref } from "vue";
import { saveFile } from "../lib/downloads.js";
import { call } from "../lib/frappe";

const API = "volunteering.volunteering.statutory_forms.";
const data = ref(null), year = ref(null), error = ref(""), busy = ref(false);

async function run(work) {
	if (busy.value) return;
	busy.value = true;
	error.value = "";
	try {
		await work();
	} catch (e) {
		error.value = e.message;
	} finally {
		busy.value = false;
	}
}
const download = (item, notice = 0) => run(async () => saveFile(await call(`${API}download_my_leave_book`, { year: item, notice })));
onMounted(() => run(async () => {
	data.value = await call(`${API}get_my_leave_book`);
	year.value = data.value.years[0];
}));
</script>
