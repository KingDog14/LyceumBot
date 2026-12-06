const CACHE_NAME = 'lyceum-gpt-v2';
const ASSETS = [
  '/',
  '/static/app.css',
  '/static/app.js',
  '/static/vendor/tailwind.js',
  '/static/vendor/alpine.js',
  '/static/vendor/marked.js',
  '/static/vendor/qrcode.js',
  '/manifest.json'
];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(ASSETS)));
});

self.addEventListener('fetch', (e) => {
  // Не кэшируем API запросы
  if (e.request.url.includes('/api/')) return;
  e.respondWith(
    caches.match(e.request).then((res) => res || fetch(e.request))
  );
});