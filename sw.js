const CACHE = 'blindsup-static-v8';
const STATIC = ['./index.html', './manifest.json', './icons/icon.svg', './santa/santa.mp4'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(STATIC)));
  // Do NOT self.skipWaiting() here — a new version installs in the
  // background but stays "waiting" until the page explicitly asks for it
  // (see the SKIP_WAITING message below), which only happens when the user
  // presses "Check for Updates". Otherwise the app should just keep running
  // whatever was already installed, fully offline.
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('message', e => {
  if (e.data && e.data.type === 'SKIP_WAITING') self.skipWaiting();
});

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  // Cross-origin requests (the local volume helper, the launch ping) go
  // straight to the network, never through the cache.
  if (url.origin !== self.location.origin) return;
  // checkForUpdates() in index.html tags its request with this param. It must
  // bypass the cache-first rule below (a plain fetch would just get served
  // back its own stale cached copy), so fetch the network directly and
  // refresh the cached index.html as a side effect — the next reload then
  // picks up the change even though sw.js itself never changed.
  if (url.searchParams.has('swCheckUpdate')) {
    e.respondWith((async () => {
      try {
        const res = await fetch('./index.html', { cache: 'no-store' });
        // Only refresh the cache on a genuine success — a transient 404/500
        // (or a captive-portal response) must not overwrite the working
        // offline shell with an error page.
        if (res.ok) {
          const cache = await caches.open(CACHE);
          cache.put('./index.html', res.clone());
        }
        return res;
      } catch (err) {
        // Offline or unreachable — fail soft to whatever's cached rather
        // than rejecting respondWith with an uncaught error.
        return (await caches.match('./index.html')) || Response.error();
      }
    })());
    return;
  }
  // Cache-first for everything else, including normal navigations — the app
  // runs entirely from the installed cache and never touches the network on
  // its own otherwise. A network miss (offline, resource never cached) fails
  // soft instead of throwing an uncaught rejection into respondWith.
  e.respondWith((async () => {
    const cached = await caches.match(e.request);
    const range = e.request.headers.get('range');
    if (cached && range) {
      // Video players ask for byte ranges, and Safari won't accept the whole
      // file in reply, so cut the requested part out of the cached copy.
      const buf = await cached.arrayBuffer();
      const [, from, to] = /bytes=(\d+)-(\d*)/.exec(range) || [, 0, ''];
      const start = Number(from);
      const end = to ? Math.min(Number(to), buf.byteLength - 1) : buf.byteLength - 1;
      return new Response(buf.slice(start, end + 1), {
        status: 206,
        headers: {
          'Content-Type': cached.headers.get('Content-Type') || 'video/mp4',
          'Content-Range': `bytes ${start}-${end}/${buf.byteLength}`,
          'Content-Length': String(end - start + 1),
        },
      });
    }
    if (cached) return cached;
    // Navigations (e.g. launching from the home-screen icon via manifest
    // start_url ".") resolve to the directory URL, not literally
    // ".../index.html", so the exact-match lookup above always misses even
    // though the page is fully cached. Fall back to the cached shell instead
    // of hitting the network, otherwise this fails hard offline.
    if (e.request.mode === 'navigate') {
      const shell = await caches.match('./index.html');
      if (shell) return shell;
    }
    try {
      return await fetch(e.request);
    } catch (err) {
      return Response.error();
    }
  })());
});
