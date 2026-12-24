const CACHE_NAME = 'toddler-arcade-v18';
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
  './games/eggs.html',
  './games/snowman.html',
  './games/fireworks.html',
  './games/farm.html',
  './games/rocket.html',
  './games/garden.html',
  './games/shooting-star.html'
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
  if (event.request.mode === 'navigate') {
    // Pages: try network first so updates land on the next launch; cache is the offline fallback
    event.respondWith(
      fetch(event.request).catch(() => caches.match(event.request))
    );
  } else {
    // Assets: cache first (fast + offline)
    event.respondWith(
      caches.match(event.request).then((cached) => cached || fetch(event.request))
    );
  }
});
