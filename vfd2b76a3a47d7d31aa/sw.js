// 네트워크 먼저, 안 되면 저장해 둔 화면을 보여 준다 (오프라인 대비)
const C = 'lck-live-v1';
self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  const r = e.request;
  if (r.method !== 'GET' || new URL(r.url).origin !== location.origin) return;
  e.respondWith(fetch(r, { cache: 'no-cache' }).then(res => {
    if (res.ok) { const copy = res.clone(); caches.open(C).then(c => c.put(r.url.split('?')[0], copy)); }
    return res;
  }).catch(() => caches.match(r.url.split('?')[0])));
});

// 앱 알림 (LCK 라이브 알림 서버에서 옴)
self.addEventListener('push', e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (_) { d = { title: 'LCK 라이브', body: e.data ? e.data.text() : '' }; }
  e.waitUntil(self.registration.showNotification(d.title || 'LCK 라이브', {
    body: d.body || '', icon: 'icons/icon2-192.png', badge: 'icons/icon2-192.png', data: { url: d.url || './' },
  }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || './';
  e.waitUntil(clients.matchAll({ type: 'window', includeUncontrolled: true }).then(ws => {
    const same = new URL(url, self.location.href).origin === self.location.origin;
    if (same) { for (const w of ws) { if (w.url.startsWith(self.registration.scope) && 'focus' in w) return w.focus(); } }
    return clients.openWindow(url);
  }));
});
