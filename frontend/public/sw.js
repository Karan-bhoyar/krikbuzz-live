const CACHE = 'krikbuzz-v1'

self.addEventListener('install', event => event.waitUntil((async () => {
  const cache = await caches.open(CACHE)
  const page = await fetch('/', { cache: 'reload' })
  const html = await page.clone().text()
  await cache.put('/', page)
  const files = [...html.matchAll(/(?:src|href)="(\/[^"]+)"/g)].map(m => m[1])
  await Promise.allSettled(files.map(f => cache.add(f)))
  await self.skipWaiting()
})()))

self.addEventListener('activate', event => event.waitUntil(self.clients.claim()))

self.addEventListener('fetch', event => {
  const { request } = event
  if (request.method !== 'GET') return
  const url = new URL(request.url)
  const score = /\/api\/matches\/[^/]+\/(status|scorecard|summary|balls)$/.test(url.pathname)
  if (!score && url.origin !== location.origin) return

  event.respondWith((async () => {
    const cache = await caches.open(CACHE)
    try {
      const res = await fetch(request)
      if (res.ok) await cache.put(request, res.clone())
      return res
    } catch {
      const saved = await cache.match(request)
      if (saved) return saved
      if (request.mode === 'navigate') return (await cache.match('/')) || Response.error()
      return Response.error()
    }
  })())
})

self.addEventListener('push', event => {
  const data = event.data.json()
  event.waitUntil(self.registration.showNotification(data.title, {
    body: data.body, icon: '/icon-192.png', tag: 'wicket', renotify: true }))
})

self.addEventListener('notificationclick', event => {
  event.notification.close()
  event.waitUntil(self.clients.openWindow('/'))
})
