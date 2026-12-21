const prefix = "engquiz-offline-";
const cacheName = prefix + "BUILD_HASH";
const files = /* BUILD_FILES */ [];
const scope = self.registration.scope;

self.addEventListener("install", event => {
  event.waitUntil((async () => {
    const cache = await caches.open(cacheName);
    // An incomplete download must never replace the last working offline copy.
    await cache.addAll(files.map(path => new Request(new URL(path, scope), { cache: "reload" })));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key === "engquiz-v1.0.0" || (key.startsWith(prefix) && key !== cacheName)) {
        await caches.delete(key);
      }
    }
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", event => {
  const request = event.request;
  if (request.method !== "GET" || !request.url.startsWith(scope)) return;
  // Let the browser handle byte-range media requests, including seeks on iOS.
  if (request.destination === "video" || request.headers.has("range")) return;
  event.respondWith((async () => {
    const cache = await caches.open(cacheName);
    const key = request.mode === "navigate" ? new URL("index.html", scope).href : request;
    // These are static files from our own build. A module request may carry
    // a different Origin header than the install-time preload.
    return await cache.match(key, { ignoreVary: true }) || fetch(request);
  })());
});
