import { ref } from "vue";
import { call } from "./frappe";
import { maybeNotifyNewTodos } from "./notify";

export const homePayload = ref(null);

let inflight = null;
let loadedAt = 0;

/**
 * Load the Home payload.
 * shared: reuse a request already in flight. The shell and Home both load it
 * on first paint, and the background refresh does too; they share one call.
 * Callers refreshing after their own change leave it false, so they never
 * receive a response that started before that change.
 */
export function loadHomePayload({ notify = true, shared = false } = {}) {
	if (shared && inflight) return inflight;
	const request = call("volunteering.volunteering.home_service.get_home_payload").then((payload) => {
		if (notify) maybeNotifyNewTodos(payload);
		homePayload.value = payload;
		loadedAt = Date.now();
		return payload;
	});
	inflight = request;
	request.finally(() => {
		if (inflight === request) inflight = null;
	}).catch(() => {});
	return request;
}

let pollTimer = null;
let pollMs = 45000;

function refreshIfStale() {
	if (typeof document !== "undefined" && document.hidden) return;
	// A tick can land a few ms early; allow a second's slack.
	if (Date.now() - loadedAt < pollMs - 1000) return;
	loadHomePayload({ notify: true, shared: true }).catch(() => {});
}

function onVisibility() {
	if (!document.hidden) refreshIfStale();
}

// Background tabs do not poll; a tab that becomes visible again refreshes at
// once when its data is older than one poll interval.
export function startHomePoll(ms = 45000) {
	stopHomePoll();
	pollMs = ms;
	pollTimer = setInterval(refreshIfStale, ms);
	if (typeof document !== "undefined") document.addEventListener("visibilitychange", onVisibility);
}

export function stopHomePoll() {
	if (pollTimer) {
		clearInterval(pollTimer);
		pollTimer = null;
	}
	if (typeof document !== "undefined") document.removeEventListener("visibilitychange", onVisibility);
}
