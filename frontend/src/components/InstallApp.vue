<template>
	<template v-if="canInstall && !(card && dismissed)">
		<section v-if="card" class="flex items-center gap-3 rounded-2xl border border-line bg-surface p-4 lg:hidden" aria-label="Install Sevamrita">
			<img :src="'/assets/volunteering/brand/icon-192.png'" alt="" class="h-11 w-11 shrink-0 rounded-xl border border-line" width="44" height="44" />
			<div class="min-w-0 flex-1">
				<p class="text-sm font-semibold text-ink">Add Sevamrita to your phone</p>
				<p class="text-xs text-muted">Opens like an app and is always up to date.</p>
			</div>
			<button type="button" class="btn-primary shrink-0" @click="start">Install</button>
			<button type="button" class="btn-ghost -mr-2 shrink-0" aria-label="Hide this" @click="dismiss"><Icon name="close" size="sm" /></button>
		</section>
		<button v-else type="button" class="mb-1.5 flex min-h-11 w-full items-center gap-2 rounded-xl px-2 text-sm font-semibold text-ink hover:bg-soft" @click="start"><Icon name="download" size="sm" />Install app</button>
	</template>
	<dialog ref="steps" class="form-card m-auto w-11/12 max-w-sm space-y-3 text-ink backdrop:bg-black/50" aria-labelledby="install-title">
		<h2 id="install-title" class="form-title">Install Sevamrita</h2>
		<ol v-if="apple" class="list-decimal space-y-2 pl-5 text-sm">
			<li>Open this page in Safari.</li>
			<li>Tap the Share button.</li>
			<li>Tap <strong>Add to Home Screen</strong>, then <strong>Add</strong>.</li>
		</ol>
		<ol v-else class="list-decimal space-y-2 pl-5 text-sm">
			<li>Open this page in Chrome.</li>
			<li>Tap the menu (three dots) at the top.</li>
			<li>Tap <strong>Install app</strong> or <strong>Add to Home screen</strong>.</li>
		</ol>
		<p class="text-sm text-muted">Sign in once in the new app. You will not need to install updates.</p>
		<div class="flex justify-end"><button type="button" class="btn-primary" @click="steps.close()">OK</button></div>
	</dialog>
</template>

<script setup>
import { ref } from "vue";
import Icon from "./Icon.vue";
import { canInstall, install, isApple } from "../lib/portalApp";

defineProps({ card: Boolean });
const HIDDEN = "volunteering.install.hidden";
const steps = ref(null), apple = isApple();
const dismissed = ref(Boolean(localStorage.getItem(HIDDEN)));
async function start() {
	if (!(await install())) steps.value.showModal();
}
function dismiss() {
	dismissed.value = true;
	localStorage.setItem(HIDDEN, "1");
}
</script>
