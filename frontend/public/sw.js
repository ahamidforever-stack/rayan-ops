// Rayan Academy Families: app-shell service worker.
// Keeps ONLY the app page and its build files so the app opens fast and shows
// a friendly message with no signal. It never stores /api, /u or /calendar
// answers: children's data, messages and invoices are never kept on the phone by this file.
const SHELL = "rayan-shell-v2";
const PRIVATE = /^\/(api|u|calendar|healthz|\.well-known)(\/|$)/;

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(SHELL).then((c) => c.add("/")).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== SHELL).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin || PRIVATE.test(url.pathname)) return;
  if (req.mode === "navigate") {
    e.respondWith(fetch(req).catch(() => caches.match("/").then((r) => r || new Response("You are offline.", { status: 503 }))));
    return;
  }
  if (url.pathname.startsWith("/assets/")) {
    e.respondWith(caches.open(SHELL).then(async (c) => {
      const hit = await c.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok) c.put(req, res.clone());
      return res;
    }));
  }
});

// Notifications. The text is generic by design (no names, amounts or message words);
// details appear only after the parent opens the app and is signed in.
self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (_) { d = {}; }
  const title = typeof d.title === "string" ? d.title : "Rayan Academy";
  const body = typeof d.body === "string" ? d.body : "You have an update.";
  e.waitUntil(self.registration.showNotification(title, { body, icon: "/icon-192.png", badge: "/favicon-32.png", tag: typeof d.kind === "string" ? d.kind : "update", data: { tab: typeof d.tab === "string" ? d.tab : "today" } }));
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const tab = (e.notification.data && e.notification.data.tab) || "today";
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((list) => {
    for (const c of list) { if ("focus" in c) { c.postMessage({ openTab: tab }); return c.focus(); } }
    return self.clients.openWindow("/?tab=" + encodeURIComponent(tab));
  }));
});
