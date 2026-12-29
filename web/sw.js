// Keeps Kirdaar readable without a connection. The newest version always comes first; the kept copy is only for
// when the network is gone, or takes too long. Talking needs a connection, so nothing of it is kept.
const KEPT = "kirdaar-1", PATIENCE = 5000;
const SHELL = ["/", "/style.css", "/app.js", "/manifest.webmanifest", "/fonts/fonts.css", "/api/books",
  ...["dracula", "crime", "jonathan", "mina", "raskolnikov", "razumihin", "nastasya", "icon"].map(n => `/art/${n}.svg`),
  "/art/grain.png", "/art/grain-art.png", "/art/icon-192.png",
  ...["rozha-one-latin-400", "rozha-one-devanagari-400", "literata-latin-wght", "mukta-latin-400", "mukta-latin-600", "kalam-latin-400"].map(n => `/fonts/${n}-normal.woff2`)];

self.addEventListener("install", e => e.waitUntil((async () => {
  const kept = await caches.open(KEPT);
  await Promise.allSettled(SHELL.map(u => kept.add(new Request(u, { cache: "reload" }))));
  await self.skipWaiting();
})()));
self.addEventListener("activate", e => e.waitUntil((async () => {
  for (const name of await caches.keys()) if (name !== KEPT) await caches.delete(name);
  await self.clients.claim();
})()));

self.addEventListener("fetch", e => {
  const { request } = e, url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== location.origin || request.headers.has("range")) return;
  if (url.pathname.startsWith("/api/") && !/^\/api\/books(\/|$)/.test(url.pathname)) return;
  const key = request.mode === "navigate" ? "/" : request;
  const fresh = fetch(request).then(async r => {
    if (r.ok && r.type === "basic") { const copy = r.clone(); e.waitUntil(caches.open(KEPT).then(kept => kept.put(key, copy)).catch(() => {})); }
    return r;
  });
  e.respondWith((async () => {
    const slow = new Promise(done => setTimeout(done, PATIENCE));
    try { const r = await Promise.race([fresh, slow]); if (r) return r; } catch {}
    return await caches.match(key) || fresh;
  })());
  e.waitUntil(fresh.catch(() => {}));
});
