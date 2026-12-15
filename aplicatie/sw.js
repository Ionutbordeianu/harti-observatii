// aplicația se deschide și fără semnal (ultima versiune a paginii și contururile județelor); prognoza se cere mereu
// din rețea, iar fără rețea pagina arată ultima prognoză salvată pe telefon (localStorage)
const C = "meteo-app-v3";
const SHELL = ["./", "index.html", "manifest.webmanifest", "icon-192.png", "icon-512.png", "judete.js"];
self.addEventListener("install", e => { e.waitUntil(caches.open(C).then(c => c.addAll(SHELL))); self.skipWaiting(); });
self.addEventListener("activate", e => { e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x.startsWith("meteo-app-") && x !== C).map(x => caches.delete(x))))); self.clients.claim(); });
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || !u.pathname.includes("/aplicatie/")) return;
  e.respondWith((async () => {
    const cache = await caches.open(C);
    try {
      const r = await fetch(e.request);
      if (r.ok && !u.search) await cache.put(e.request, r.clone()).catch(() => {});
      return r;
    } catch {
      const saved = await cache.match(e.request, {ignoreSearch:true});
      if (saved) return saved;
      if (e.request.mode === "navigate") return (await cache.match("index.html")) || Response.error();
      return Response.error();
    }
  })());
});
