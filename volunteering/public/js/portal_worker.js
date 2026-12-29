// The installed portal always comes from the server. Nothing is stored on the phone, so there
// is never an old copy to update; this only adds a readable page when there is no connection.
const OFFLINE = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><title>Sevamrita</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f5f6f8;color:#0b1b34;font:16px/1.5 system-ui,sans-serif}
main{max-width:20rem;padding:1.5rem;text-align:center}h1{font-size:1.25rem;margin:0 0 .5rem}p{margin:0 0 1.25rem;color:#54627a}
button{min-height:44px;padding:0 1.25rem;border:0;border-radius:12px;background:#03204c;color:#fff;font:600 16px system-ui,sans-serif}</style></head>
<body><main><h1>Can’t reach Sevamrita</h1><p>Check your internet connection. This page opens by itself once you are back online.</p>
<button type="button" onclick="location.reload()">Try again</button></main><script>addEventListener("online",()=>location.reload());setInterval(()=>{if(navigator.onLine&&document.visibilityState==="visible")location.reload()},8000)</script></body></html>`;

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(Promise.all([
	self.clients.claim(),
	self.registration.navigationPreload?.enable(),
])));

self.addEventListener("fetch", (event) => {
	if (event.request.mode !== "navigate") return;
	event.respondWith((async () => {
		try {
			return (await event.preloadResponse) || (await fetch(event.request));
		} catch (_) {
			return new Response(OFFLINE, { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } });
		}
	})());
});

self.addEventListener("notificationclick", (event) => {
	event.notification.close();
	event.waitUntil((async () => {
		const [open] = await self.clients.matchAll({ type: "window" });
		return open ? open.focus() : self.clients.openWindow("/volunteering/todos");
	})());
});
