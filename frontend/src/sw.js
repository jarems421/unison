/* Opens the app with no signal. It keeps this build's own files and nothing else: never an answer from
   the planner, a trip, or a private link. Trips are kept by the page itself (live/device.ts). */
const CACHE = "BUILD", FILES = ["FILES"];

self.addEventListener("install", e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(caches.keys()
  .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  if (e.request.mode === "navigate") {
    // The newest page when there is signal; after three seconds of trying, the one kept here.
    const fresh = fetch(e.request);
    const slow = new Promise((_, no) => setTimeout(no, 3000));
    e.respondWith(Promise.race([fresh, slow]).catch(() => caches.match("/").then(kept => kept ?? fresh)));
  } else if (FILES.includes(url.pathname)) {
    e.respondWith(caches.match(url.pathname).then(kept => kept ?? fetch(e.request)));
  }
});
