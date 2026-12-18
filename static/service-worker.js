const cacheName = 'student-expenses-v1';
const fallback = '/static/offline.html';

self.addEventListener('install', event => {
  event.waitUntil(caches.open(cacheName).then(cache => cache.add(fallback)));
});

self.addEventListener('activate', event => {
  event.waitUntil(self.clients.claim());
});

// Never cache account pages, exports or form data. Never replay a payment entry.
self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.mode !== 'navigate' || new URL(req.url).origin !== self.location.origin) return;
  event.respondWith(fetch(req).catch(async () => {
    const cache = await caches.open(cacheName);
    return await cache.match(fallback) || Response.error();
  }));
});
