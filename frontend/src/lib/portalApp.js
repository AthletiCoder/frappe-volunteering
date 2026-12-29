// The portal can be installed on a phone. It is always served by the site, so nobody installs
// updates: a page left open moves to the newest build by itself when no typing would be lost.
import { computed, ref } from "vue";
import { homePayload, loadHomePayload } from "./home";
import { buildOf, isMissingFile, isNewerBuild, shouldReload } from "./portalBuild.js";

const RELOADED = "volunteering.portal.reloaded";

const installPrompt = ref(null);
export const installed = ref(false);
const touch = ref(false);
export const isApple = () => /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
export const canInstall = computed(() => !installed.value && (Boolean(installPrompt.value) || touch.value));

/** Opens the phone's own install question. False when the phone has none and needs written steps. */
export async function install() {
	const prompt = installPrompt.value;
	if (!prompt) return false;
	installPrompt.value = null;
	prompt.prompt();
	if ((await prompt.userChoice).outcome === "accepted") installed.value = true;
	return true;
}

export function startPortalApp(router) {
	const own = buildOf(document.querySelector('script[type="module"][src*="/frontend/assets/index-"]')?.src);
	let typed = false, hiddenAt = 0;
	const live = () => homePayload.value?.portal_build;
	const newer = () => isNewerBuild(live(), own, sessionStorage.getItem(RELOADED));
	const reload = (href) => {
		sessionStorage.setItem(RELOADED, live() || "");
		if (href) window.location.assign(href);
		else window.location.reload();
	};

	installed.value = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
	touch.value = matchMedia("(pointer: coarse)").matches && !/; wv\)/.test(navigator.userAgent);
	window.addEventListener("beforeinstallprompt", (event) => { event.preventDefault(); installPrompt.value = event; });
	window.addEventListener("appinstalled", () => { installed.value = true; installPrompt.value = null; });

	if ("serviceWorker" in navigator && window.isSecureContext) {
		navigator.serviceWorker.register("/api/method/volunteering.volunteering.portal_app.service_worker",
			{ scope: "/volunteering/", updateViaCache: "none" }).catch(() => {});
	}

	for (const type of ["input", "change"]) document.addEventListener(type, () => { typed = true; }, true);
	// Choosing a file or taking a photo leaves the page before anything is entered.
	document.addEventListener("click", (event) => { if (event.target?.type === "file") typed = true; }, true);

	router.beforeEach((to, from) => {
		if (!from.matched.length || to.path === from.path || !newer()) return true;
		reload(router.resolve(to.fullPath).href);
		return false;
	});
	router.afterEach((to, from) => { if (to.path !== from.path) typed = false; });
	// A page opened before an update asks for a screen file that has since been replaced.
	router.onError((error, to) => {
		const key = `${RELOADED}:${to.fullPath}`;
		if (!isMissingFile(error) || !navigator.onLine || sessionStorage.getItem(key)) return;
		sessionStorage.setItem(key, "1");
		window.location.assign(router.resolve(to.fullPath).href);
	});

	document.addEventListener("visibilitychange", async () => {
		if (document.visibilityState === "hidden") { hiddenAt = Date.now(); return; }
		const away = hiddenAt ? Date.now() - hiddenAt : 0;
		try { await loadHomePayload(); } catch (_) { if (!navigator.onLine) return; }
		if (shouldReload({ newer: newer(), typed, installed: installed.value, away })) reload();
	});
}
