/* global self, caches, version, assets */
const prefix = "imtegrale-shell-";
const cacheName = prefix + version;
const shell = "/index.html";
const staticPaths = new Set(assets);

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(cacheName);
      try {
        await cache.addAll(
          [shell, ...assets].map(
            (path) => new Request(path, { credentials: "omit", cache: "reload", redirect: "error" }),
          ),
        );
      } catch (error) {
        await caches.delete(cacheName);
        throw error;
      }
    })(),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const names = await caches.keys();
      await Promise.all(
        names.filter((name) => name.startsWith(prefix) && name !== cacheName).map((name) => caches.delete(name)),
      );
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;

  if (request.mode === "navigate") {
    // These routes use the same public HTML shell. Keep network access checks for all other routes.
    if (url.pathname !== "/" && url.pathname !== "/results" && !/^\/results\/ue\/[^/]+$/.test(url.pathname)) return;
    event.respondWith(
      fetch(request).catch(async (error) => {
        const cached = await (await caches.open(cacheName)).match(shell);
        if (!cached) throw error;
        return cached;
      }),
    );
  } else if (!url.search && staticPaths.has(url.pathname)) {
    // Hashed build files and the public manifest are invariant across request headers.
    event.respondWith(
      (async () =>
        (await (await caches.open(cacheName)).match(url.pathname, { ignoreVary: true })) ?? fetch(request))(),
    );
  }
});
