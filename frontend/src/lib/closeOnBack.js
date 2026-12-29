// The phone's Back button closes an open menu or pop-up instead of leaving the page behind it.
// Touch screens only: on a computer the same browser feature also listens for Escape.
import { onScopeDispose, watch } from "vue";

export function closeOnBack(isOpen, close) {
	let watcher = null;
	const stop = () => { watcher?.destroy(); watcher = null; };
	const start = () => {
		if (typeof CloseWatcher === "undefined" || !matchMedia("(pointer: coarse)").matches) return;
		watcher = new CloseWatcher();
		// A pop-up that is still saving may refuse to close; keep listening for the next Back.
		watcher.onclose = () => { watcher = null; close(); if (isOpen()) start(); };
	};
	watch(isOpen, (open) => { stop(); if (open) start(); }, { immediate: true, flush: "sync" });
	onScopeDispose(stop);
}
