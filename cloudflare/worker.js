// WatanFlix config cache proxy (deploy on Cloudflare Workers free plan).
// Caches config.json at the edge for 60s so the app stays fast and
// GitHub raw is not hit by every phone. Admin publish still commits
// config.json to this repo; cache refreshes within a minute.
const ORIGIN = 'https://raw.githubusercontent.com/mgmods786/surkh-play-config/main/config.json';
export default {
  async fetch(request, env, ctx) {
    const cache = caches.default;
    const key = new Request(new URL('/config.json', request.url), request);
    let res = await cache.match(key);
    if (!res) {
      const origin = await fetch(ORIGIN, { cf: { cacheTtl: 60 } });
      res = new Response(origin.body, origin);
      res.headers.set('Cache-Control', 'public, max-age=60');
      res.headers.set('Content-Type', 'application/json');
      ctx.waitUntil(cache.put(key, res.clone()));
    }
    return res;
  },
};
