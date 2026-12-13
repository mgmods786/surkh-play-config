# WatanFlix — Supabase, Cloudflare cache, Drive backup

## Supabase (Google + email login)
App code is ready (Supabase Auth REST, Google OAuth via
`surkhplay://login-callback`). To go live, account owner must:
1. Create Supabase project `watanflix` (free plan).
2. Authentication > Providers: enable Email; enable Google with a
   Google Cloud OAuth client (Web) — add Supabase callback URL there.
3. Authentication > URL Configuration: add redirect
   `surkhplay://login-callback`.
4. Put project URL + anon (publishable) key into `config.json`
   fields `supabaseUrl` / `supabaseAnonKey` and publish.
Never put service-role key in config/app.

## Cloudflare cache
`cloudflare/worker.js` caches config.json 60s at edge (Workers free:
100k requests/day). Deploy: `npx wrangler deploy` in cloudflare/,
then point app config URL to the Worker URL. Not deployed yet —
needs owner's Cloudflare account login.

## Google Drive backup plan
- Every release: upload newest APK to Drive, delete old (only newest).
- Weekly: export config.json + Admin APK copy to Drive folder
  `WatanFlix Backup` (private). Keep Admin APK private, never public.
- Repos stay private except this config repo (no secrets in it).
