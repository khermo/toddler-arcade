const CACHE_NAME = 'toddler-arcade-v12';
const ASSETS = [
  './',
  './index.html',
  './manifest.json',
  './icon.png',
  './dino.svg',
  './games/touch-pop.html',
  './games/bubbles.html',
  './games/piano.html',
  './games/match.html',
  './games/vehicles.html',
  './games/colors.html',
  './games/christmas.html',
  './games/lights.html',
  './games/eggs.html'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  event.respondWith(
    caches.match(event.request).then((cached) => cached || fetch(event.request))
  );
});
