<template>
	<div class="grid gap-4 sm:grid-cols-2">
		<label class="field-label">Supplier name *<input v-model.trim="details.name" class="field-input" required maxlength="140" autocomplete="organization" /></label>
		<label class="field-label">Phone (optional)<input v-model.trim="details.phone" class="field-input" type="tel" maxlength="40" autocomplete="tel" /></label>
		<label class="field-label sm:col-span-2">Address *<textarea v-model.trim="details.address" class="field-input" rows="2" required maxlength="1000" autocomplete="street-address" /></label>
		<label class="field-label">PAN *<input v-model.trim="details.pan" class="field-input uppercase" required maxlength="10" pattern="[a-zA-Z]{5}[0-9]{4}[a-zA-Z]" autocapitalize="characters" /></label>
		<label class="field-label">GSTIN (optional)<input v-model.trim="details.gstin" class="field-input uppercase" maxlength="15" autocapitalize="characters" /></label>
		<slot />
	</div>
</template>

<script setup>
defineProps({ details: { type: Object, required: true } });
</script>

<style scoped>
.field-label { @apply block min-w-0 text-sm font-medium text-ink; }
.field-input { @apply mt-1.5 block min-h-11 w-full rounded-xl border border-line bg-surface px-3 py-2.5 text-base font-normal text-ink; }
</style>
