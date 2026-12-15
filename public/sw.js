const CACHE_NAME = 'shanhai-h5-cache-v3';
const CORE_SHELL = [
  './',
  './index.html',
  './manifest.webmanifest',
  './icons/app-icon-192.png',
  './icons/app-icon-512.png',
];

const STATIC_EXT_RE = /\.(?:js|mjs|css|woff2?|ttf|png|jpe?g|webp|svg|ico|webmanifest)$/i;

function isCacheableStaticRequest(req, url) {
  if (
    url.pathname.endsWith('/sw.js') ||
    url.pathname.startsWith('/@vite/') ||
    url.pathname.startsWith('/@fs/') ||
    url.pathname.startsWith('/src/') ||
    url.pathname.startsWith('/node_modules/')
  ) {
    return false;
  }
  if (
    url.pathname.includes('/assets/') ||
    url.pathname.includes('/icons/') ||
    url.pathname.endsWith('.webmanifest') ||
    STATIC_EXT_RE.test(url.pathname)
  ) {
    return true;
  }
  const dest = req.destination;
  return dest === 'script' || dest === 'style' || dest === 'font' || dest === 'image';
}

function isCacheableResponse(res) {
  return Boolean(res && res.status === 200 && (res.type === 'basic' || res.type === 'cors'));
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) =>
        Promise.allSettled(CORE_SHELL.map((item) => cache.add(item))),
      )
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => key.startsWith('shanhai-h5-cache-') && key !== CACHE_NAME)
            .map((key) => caches.delete(key)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Navigation requests: Network-First with multi-level cache fallback
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (isCacheableResponse(res)) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy)).catch(() => undefined);
          }
          return res;
        })
        .catch(() =>
          caches
            .match(req)
            .then((cached) => cached || caches.match('./') || caches.match('./index.html'))
            .then(
              (fallback) =>
                fallback ||
                new Response('离线状态：请先联网加载山海界资源', {
                  status: 503,
                  headers: { 'Content-Type': 'text/plain; charset=utf-8' },
                }),
            ),
        ),
    );
    return;
  }

  // Static assets, icons, manifest, and same-origin scripts/styles: Cache-First with background refresh
  if (isCacheableStaticRequest(req, url)) {
    event.respondWith(
      caches.match(req).then((cached) => {
        const revalidate = fetch(req)
          .then((res) => {
            if (isCacheableResponse(res)) {
              const copy = res.clone();
              caches.open(CACHE_NAME).then((cache) => cache.put(req, copy)).catch(() => undefined);
            }
            return res;
          })
          .catch(() => cached);

        if (cached) {
          event.waitUntil(revalidate.catch(() => undefined));
          return cached;
        }
        return revalidate.then((res) => res || Response.error());
      }),
    );
  }
});
