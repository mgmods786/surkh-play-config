# WatanFlix — Supabase, Cloudflare cache, Drive backup

## Supabase (Google + email login)
LIVE: project `watanflix` created, Email auth enabled, redirects
`surkhplay://login-callback` + `surkhplayadmin://login-callback`
allowlisted, `supabaseUrl`/`supabaseAnonKey` (publishable) in
config.json, table `watanflix_config` + RLS created.
Admin account: craxpro313@gmail.com — RLS write policies MUST use
this email (earlier policies used mgmods786@gmail.com; re-run the
policy SQL below in Supabase SQL editor to fix publish).
Google provider: needs Google Cloud OAuth Web client ID/secret in
Auth > Providers > Google (callback
https://uofayxcdnbnzwbrsnrgu.supabase.co/auth/v1/callback).
Site URL must not be localhost:3000; set to surkhplay://login-callback
so email confirmation returns to the app.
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

## Admin publish table (run once in Supabase SQL editor)
Anti-SQL-injection: apps never build SQL. They call PostgREST with
fixed filters (`id=eq.1`, `select=config`, `on_conflict=id`) passed via
encoded query parameters and JSON bodies; PostgREST parameterizes
everything. RLS below is the real boundary: public can only READ the
single config row, only the verified admin email can write, and the
row id/size are constrained so no extra rows or oversized payloads
can be injected even with a stolen anon key.
```sql
create table public.watanflix_config (
  id text primary key check (id = '1'),
  config jsonb not null default '{}'::jsonb
    check (jsonb_typeof(config) = 'object')
    check (pg_column_size(config) <= 1048576),
  updated_at timestamptz not null default now());
alter table public.watanflix_config enable row level security;
alter table public.watanflix_config force row level security;
revoke all on public.watanflix_config from anon, authenticated;
grant select on public.watanflix_config to anon, authenticated;
grant insert, update on public.watanflix_config to authenticated;
create policy "public read one row" on public.watanflix_config
  for select to anon, authenticated using (id = '1');
create policy "admin insert" on public.watanflix_config
  for insert to authenticated
  with check (id = '1'
    and lower(auth.jwt() ->> 'email') = lower('craxpro313@gmail.com')
    and coalesce((auth.jwt() ->> 'email_verified')::boolean, false));
create policy "admin update" on public.watanflix_config
  for update to authenticated
  using (id = '1'
    and lower(auth.jwt() ->> 'email') = lower('craxpro313@gmail.com')
    and coalesce((auth.jwt() ->> 'email_verified')::boolean, false))
  with check (id = '1'
    and lower(auth.jwt() ->> 'email') = lower('craxpro313@gmail.com')
    and coalesce((auth.jwt() ->> 'email_verified')::boolean, false));
-- No delete policy: nobody can delete the config row via the API.
insert into public.watanflix_config (id, config) values ('1', '{}')
  on conflict (id) do nothing;
```
Never expose service-role key; anon/publishable key is safe only
because RLS above limits it to reading row id=1.
Admin app login: Supabase email/password or Google (redirect
`surkhplayadmin://login-callback` must be allowlisted too).
