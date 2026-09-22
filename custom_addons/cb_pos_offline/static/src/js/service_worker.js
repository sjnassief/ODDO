/**
 * CareerBook POS — offline service worker
 * =======================================
 *
 * Served from the site root (see controllers/service_worker.py) so it can
 * take root scope and intercept /pos/ui.
 *
 * Caching strategy, and why each choice was made:
 *
 *  - **Navigations** (`/pos/ui`, `/pos/web`): network-first with a cache
 *    fallback. Network-first keeps the till on the freshest build whenever
 *    there is a connection; the fallback is what makes a reload during an
 *    outage open a working POS instead of the browser's dinosaur.
 *
 *  - **Odoo asset bundles** (`/web/assets/...`): cache-first. Their URLs
 *    contain a content hash, so a given URL's body never changes — serving
 *    from cache is both safe and the single biggest speed win.
 *
 *  - **Everything else** (RPC, images, `/web/content`): passed straight
 *    through. Caching an RPC response would be actively dangerous: stale
 *    stock levels or prices served as if fresh. Business data stays the
 *    responsibility of the POS's own local store.
 *
 * Nothing that mutates data is ever cached or replayed here.
 */

const CACHE_VERSION = "cb-pos-offline-v1";
const SHELL_CACHE = `${CACHE_VERSION}-shell`;
const ASSET_CACHE = `${CACHE_VERSION}-assets`;

/** Paths that must be reachable with no network. */
const SHELL_URLS = ["/pos/ui", "/pos/web"];

self.addEventListener("install", (event) => {
    event.waitUntil(
        (async () => {
            const cache = await caches.open(SHELL_CACHE);
            // `reload` bypasses the HTTP cache so the install always stores a
            // genuinely current copy rather than re-saving a stale one.
            await Promise.allSettled(
                SHELL_URLS.map((url) =>
                    cache.add(new Request(url, { cache: "reload" }))
                )
            );
            // Take over immediately — a till that just installed the worker
            // should be protected on this visit, not the next one.
            await self.skipWaiting();
        })()
    );
});

self.addEventListener("activate", (event) => {
    event.waitUntil(
        (async () => {
            const names = await caches.keys();
            await Promise.all(
                names
                    .filter((n) => !n.startsWith(CACHE_VERSION))
                    .map((n) => caches.delete(n))
            );
            await self.clients.claim();
        })()
    );
});

/** True for Odoo's hashed, immutable asset bundles. */
function isImmutableAsset(url) {
    return (
        url.pathname.startsWith("/web/assets/") ||
        url.pathname.endsWith(".woff2") ||
        url.pathname.startsWith("/web/static/") ||
        url.pathname.includes("/static/src/")
    );
}

function isPosNavigation(request, url) {
    return (
        request.mode === "navigate" &&
        (url.pathname.startsWith("/pos/") || url.pathname === "/web")
    );
}

self.addEventListener("fetch", (event) => {
    const { request } = event;

    // Only GET is ever eligible. A cached POST could be replayed and create
    // a duplicate order — never acceptable for a till.
    if (request.method !== "GET") {
        return;
    }

    const url = new URL(request.url);

    // Ignore cross-origin and the health probe (which must always hit the
    // network — that is the entire point of it).
    if (url.origin !== self.location.origin) {
        return;
    }
    if (url.pathname === "/cb_pos_offline/health") {
        return;
    }

    if (isPosNavigation(request, url)) {
        event.respondWith(networkFirst(request, SHELL_CACHE));
        return;
    }

    if (isImmutableAsset(url)) {
        event.respondWith(cacheFirst(request, ASSET_CACHE));
    }
    // Everything else falls through to the network untouched.
});

async function networkFirst(request, cacheName) {
    const cache = await caches.open(cacheName);
    try {
        const response = await fetch(request);
        if (response && response.ok) {
            cache.put(request, response.clone());
        }
        return response;
    } catch (err) {
        const cached =
            (await cache.match(request)) || (await cache.match("/pos/ui"));
        if (cached) {
            return cached;
        }
        return new Response(
            offlineFallbackHtml(),
            { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } }
        );
    }
}

async function cacheFirst(request, cacheName) {
    const cache = await caches.open(cacheName);
    const cached = await cache.match(request);
    if (cached) {
        // Refresh in the background so a new deploy is picked up next time
        // without ever making the user wait for it.
        fetch(request)
            .then((res) => res && res.ok && cache.put(request, res.clone()))
            .catch(() => {});
        return cached;
    }
    try {
        const response = await fetch(request);
        if (response && response.ok) {
            cache.put(request, response.clone());
        }
        return response;
    } catch (err) {
        return new Response("", { status: 504, statusText: "Offline" });
    }
}

/** Shown only when the POS was never cached and the network is down. */
function offlineFallbackHtml() {
    return `<!doctype html>
<html><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Offline</title>
<style>
  body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
       background:#002244;color:#fff;font-family:system-ui,-apple-system,sans-serif;text-align:center}
  .b{max-width:420px;padding:32px}
  h1{font-size:20px;margin:0 0 12px;font-weight:600}
  p{color:rgba(255,255,255,.72);line-height:1.6;margin:0 0 24px;font-size:14px}
  button{background:#00BFA5;color:#002244;border:0;border-radius:6px;
         padding:12px 24px;font-size:14px;font-weight:600;cursor:pointer}
</style></head>
<body><div class="b">
  <h1>No connection</h1>
  <p>The Point of Sale has not been saved for offline use on this device yet.
     Reconnect once to install it, and future outages will be handled
     automatically.</p>
  <button onclick="location.reload()">Try again</button>
</div></body></html>`;
}

/** Let the page ask the worker to pre-warm the shell after login. */
self.addEventListener("message", (event) => {
    if (event.data && event.data.type === "CB_CACHE_SHELL") {
        event.waitUntil(
            caches.open(SHELL_CACHE).then((cache) =>
                Promise.allSettled(
                    SHELL_URLS.map((url) =>
                        cache.add(new Request(url, { cache: "reload" }))
                    )
                )
            )
        );
    }
});
