<template>
	<aside class="portal-sidebar fixed inset-y-0 left-0 z-30 hidden w-[17rem] flex-col border-r border-line bg-surface lg:flex">
		<RouterLink to="/home" class="flex h-16 shrink-0 items-center px-5" aria-label="Sevamrita Home">
			<img :src="'/assets/volunteering/brand/logo-horizontal.png'" alt="" class="h-9 w-auto" width="155" height="36" />
		</RouterLink>
		<div v-if="canCreate" class="px-3 pb-2">
			<button type="button" class="sidebar-new group" @click="$emit('new')">
				<Icon name="plus" size="sm" /><span class="flex-1 text-left">New</span><span class="sidebar-new__kbd" aria-hidden="true">N</span>
			</button>
		</div>
		<nav aria-label="Sections" class="flex min-h-0 flex-1 flex-col">
			<div class="sidebar-scroll min-h-0 flex-1 overflow-y-auto px-3 pb-4 pt-1"><AppNav as="div" layout="sidebar" :items="items" /></div>
			<div class="account">
				<div class="account__who">
					<span class="account__avatar" aria-hidden="true">{{ initials }}</span>
					<span class="min-w-0"><span class="block truncate text-sm font-semibold text-ink">{{ fullName }}</span><span class="block truncate text-xs text-muted">{{ roleLabel }}</span></span>
				</div>
				<InstallApp />
				<div class="account__actions">
					<RouterLink to="/profile" class="account__btn" active-class="account__btn--on"><Icon name="user" size="sm" />Profile</RouterLink>
					<button type="button" class="account__btn" :disabled="loggingOut" @click="$emit('logout')"><Icon name="logout" size="sm" />{{ loggingOut ? "Logging out…" : "Logout" }}</button>
				</div>
			</div>
		</nav>
	</aside>
	<template v-if="open">
		<div class="app-scrim anim-fade fixed inset-0 z-40 lg:hidden" @click="$emit('close')"></div>
		<aside class="anim-drawer fixed inset-y-0 left-0 z-50 flex w-[min(20rem,86vw)] flex-col bg-surface shadow-pop lg:hidden" aria-label="Mobile menu">
			<div class="flex h-16 shrink-0 items-center justify-between border-b border-line pl-5 pr-3">
				<img :src="'/assets/volunteering/brand/logo-horizontal.png'" alt="Sevamrita Foundation" class="h-8 w-auto" width="138" height="32" />
				<button type="button" class="btn-ghost" aria-label="Close menu" @click="$emit('close')"><Icon name="close" /></button>
			</div>
			<nav aria-label="Mobile sections" class="flex min-h-0 flex-1 flex-col">
				<div class="min-h-0 flex-1 overflow-y-auto px-3 py-3"><AppNav as="div" layout="sidebar" :items="items" @navigate="$emit('close')" /></div>
				<div class="account pb-[max(0.75rem,env(safe-area-inset-bottom))]">
					<div class="account__who">
						<span class="account__avatar" aria-hidden="true">{{ initials }}</span>
						<span class="min-w-0"><span class="block truncate text-sm font-semibold text-ink">{{ fullName }}</span><span class="block truncate text-xs text-muted">{{ roleLabel }}</span></span>
					</div>
					<InstallApp />
					<div class="account__actions">
						<RouterLink to="/profile" class="account__btn" active-class="account__btn--on" @click="$emit('close')"><Icon name="user" size="sm" />Profile</RouterLink>
						<button type="button" class="account__btn" :disabled="loggingOut" @click="$emit('logout')"><Icon name="logout" size="sm" />{{ loggingOut ? "Logging out…" : "Logout" }}</button>
					</div>
				</div>
			</nav>
		</aside>
	</template>
</template>

<script setup>
import { RouterLink } from "vue-router";
import AppNav from "./AppNav.vue";
import Icon from "./Icon.vue";
import InstallApp from "./InstallApp.vue";

defineProps({
	items: { type: Array, default: () => [] },
	fullName: { type: String, default: "My account" },
	initials: { type: String, default: "" },
	roleLabel: { type: String, default: "Employee" },
	open: { type: Boolean, default: false },
	loggingOut: { type: Boolean, default: false },
	canCreate: { type: Boolean, default: false },
});
defineEmits(["close", "logout", "new"]);
</script>

<style scoped>
/* Account: the one place for profile and sign-out. */
.account { border-top: 1px solid var(--line); padding: 0.75rem; }
.account__who { display: flex; align-items: center; gap: 0.75rem; padding: 0.25rem 0.375rem 0.625rem; }
.account__avatar { display: inline-flex; width: 2.25rem; height: 2.25rem; flex-shrink: 0; align-items: center; justify-content: center; border-radius: 999px; background: var(--navy-900); font-size: 0.75rem; font-weight: 600; letter-spacing: 0.04em; color: #fff; }
.account__actions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.375rem; }
.account__btn { display: inline-flex; min-height: 2.25rem; align-items: center; justify-content: center; gap: 0.375rem; border-radius: 10px; border: 1px solid var(--line); font-size: 0.8125rem; font-weight: 600; color: var(--ink-2); transition: background-color var(--dur-fast) ease, color var(--dur-fast) ease, border-color var(--dur-fast) ease; }
.account__btn:hover:not(:disabled) { background: var(--soft); color: var(--ink); }
.account__btn:disabled { opacity: 0.6; }
.account__btn--on { border-color: var(--navy-100); background: var(--navy-50); color: var(--navy-900); }
.sidebar-new {
	display: flex;
	width: 100%;
	align-items: center;
	gap: 0.625rem;
	border-radius: 12px;
	background: var(--navy-900);
	padding: 0.625rem 0.875rem;
	font-size: 0.875rem;
	font-weight: 600;
	color: #fff;
	box-shadow: 0 8px 18px -10px rgb(5 34 77 / 0.6);
	transition: background-color var(--dur-fast) ease, transform var(--dur) var(--ease-out);
}
.sidebar-new:hover { background: var(--navy-800); }
.sidebar-new:active { transform: scale(0.98); }
.sidebar-new:focus-visible { outline: 2px solid var(--navy-900); outline-offset: 2px; }
.sidebar-new__kbd { border-radius: 6px; border: 1px solid rgb(255 255 255 / 0.25); padding: 0 0.375rem; font-family: inherit; font-size: 0.6875rem; color: rgb(255 255 255 / 0.75); }
</style>
