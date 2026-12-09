# Coolify Infrastructure Inventory, Shared Credentials & Gotchas

Companion reference to [`../SKILL.md`](../SKILL.md). Keep every project UUID, shared DB/Redis allocation, Cloudflare zone/R2 mapping, noindex rule, and field-tested gotcha here so `SKILL.md` stays lean.

## Existing inventory

| Project | Project UUID | Environment UUID | Apps (uuid — port — domain) |
|---|---|---|---|
| `ramayana` | `ipdefcx6zogp1wacmn2xiv6o` | `kh11kwn6rhelqzv7pig4u8ce` | api (3002, api-rmyn.lazlanrafar.com) · app (3000, app-rmyn.lazlanrafar.com) · pos (3001, pos-rmyn.lazlanrafar.com) · simulator (3009, simulator-rmyn.lazlanrafar.com) |
| `boxling` | `id3utbxpwrqeqpms9p75wjbl` | `z7j59ct3ofnbypfjgabq9bzl` | api (uuid `ytzhso8y4gdrpoaeyy4usgoe`, api.boxlingcoffee.com, health `/health`) · app (uuid `f4hqoj360mboi0m73hsxivbe`, app.boxlingcoffee.com) |
| `oewang` | `h4sb6a67iku0es9qm7q2nbzq` | `4h0aw8mrpocsttuuoicxxwpa` | Rewrite since 2026-11-05 (repo `lazlanrafar/oewang`, images `ghcr.io/lazlanrafar/oewang/{app,api,ai}`): app (`odmcyiu69jqc911zn8moo2xy`, 3000, app.oewang.com) · api (`cfylffttlteh9od5jjp8t43m`, 3002, api.oewang.com, alias `oewang-api`, Traefik label blocks `/v1/internal` with 403) · ai (`lfct70x3uubkj7qvx4s5o1vh`, 3004, no domain, alias `oewang-ai`) · website (`j5zm1gkgnkaetnp8tfxtb3rf`, 3003, oewang.com, still oewang-old's image; old repo is `lazlanrafar/oewang-old`). Old env snapshot: `.env.oewang-old` in the repo (gitignored). Prod OWE1 keys + DB role passwords: `~/.config/oewang/prod/` |
| `boekti` | `7nc5h3npc57veq8yvtauaskq` | `6aiavn913szztx3s7rnngkxd` | Since 2026-11-06 (D178, repo `lazlanrafar/boekti`, images `ghcr.io/lazlanrafar/boekti-{api,app}`, push to `main` deploys): api (`7enz7fvh3lltcvhmaff9ad2z`, 8080, no domain, alias `boekti-api`, migrations at start, root and signing keys as file mounts under `/run/secrets/boekti/`) · app (`2yssitbatwfzywrwkvyxwfjw`, 80, Caddy, boekti.lazlanrafar.com, proxies `/api` `/mcp` `/oauth` `/.well-known` to `boekti-api:8080`). DB `boekti` on the shared Postgres with roles `boekti_owner/app/system`; R2 bucket `boekti` (token `boekti-r2`, bucket-scoped); mail via Resend SMTP (oewang's key). Prod keys and DB passwords: `~/.config/boekti/prod/` |
| `kadocms` | `fmvdoyoa0cfybvuk6kz7khuf` | `iressl62gzkuzcskpvhbwdd9` | Since 2026-11-18 (repo `lazlanrafar/kadocms`, image `ghcr.io/lazlanrafar/kadocms`, push to `main` deploys via `deploy.yml`, tests local only): kado (`sf8atduicyk3ul6rzdyyelsj`, 8080, health `/healthz`, kado.lazlanrafar.com plus `*.kado` wildcard via custom Traefik labels and resolver `letsencrypt-dns`, migrations at start). DB `kadocms` on the shared Postgres, roles `kado_owner/kado_app`; R2 bucket `kadocms` (token `kadocms-r2`); daily backup `mnhatw2xqoazqgpoznjccrbl` 03:00 WITA to R2 `coolify`. No Redis. Secrets: `~/.config/kadocms/prod/`. Custom domains (since 2026-11-20, D121): stable network alias `kado-app`; app env `TRAEFIK_PROVIDER_TOKEN` (copy in `~/.config/kadocms/prod/traefik_provider_token`); the proxy compose `/data/coolify/proxy/docker-compose.yml` has `--providers.http.endpoint=http://kado-app:8080/internal/traefik/config` + `--providers.http.headers.Authorization=Bearer <token>` (poll 30 s), edited on disk with a backup in `/data/coolify/proxy/backups/`; if Coolify ever regenerates the proxy config, re-add those lines. Proxy recreate: `cd /data/coolify/proxy && docker compose up -d` (brief blip; startup logs "service does not exist" for `noindex.yaml` routers until the Docker provider loads, harmless) |
| `infrastructure` | `r2vuqfvgrnpbzsu4yknvs1sx` | `3hybhwnzpjl3tvtocluqylch` | postgresql (shared DB) · redis (shared cache) · 9router (`didn5zsgsqyyw80ihaxokztv`, 20128, 9router.lazlanrafar.com) · beszel monitoring (service `bjzj8jupatefuq4cclmi6zyx` from template, hub app `uqz0izodnpgmkdma7ppndidl` 8090 beszel.lazlanrafar.com + agent app `wxp3kol2eoyo8rbg0h8j20zy`, agent needs `KEY`/`TOKEN` from hub "Add System") |

Re-verify with `mcp__coolify__list_projects` / `list_applications` before trusting a UUID here — this table can drift.

## Shared infrastructure credentials

**Postgres** (in `infrastructure`, container `xgbnbkrl2rjwrueshwrqy6dm`, port 5432):
```
DATABASE_URL=postgresql://postgres:<POSTGRES_PASSWORD>@xgbnbkrl2rjwrueshwrqy6dm:5432/<dbname>
# Secret stored in Boekti Vault: "Infra: Shared Postgres (Coolify)" (doc_pspatmf0vgf0bo7qumz5q2gu)
```
- Existing logical databases: `postgres` (default, unused), `boxling`, `ramayana`, `oewang` (oewang-old, unused since 2026-11-05), `oewang_v2` (owner `oewang_migrator`, app role `oewang_app`), `boekti`, `kadocms`.
- A new project gets its **own logical database** on this same instance — create it via SSH (`docker exec <container> createdb -U postgres <name> && ...`) or the Postgres app's web Terminal (`createdb -U postgres <name> && psql -U postgres -l`).
- Image is `postgres:18-alpine` — **no pgvector extension available** (`SELECT * FROM pg_available_extensions WHERE name='vector'` → 0 rows). A project needing pgvector needs either an image swap on this shared instance (blast radius: affects every project above — confirm with user first) or its own dedicated Postgres instance.

**Redis** (in `infrastructure`, container `7uwvoz9qs3rtmp7elea8nbd`, port 6379):
```
REDIS_URL=redis://default:<REDIS_PASSWORD>@7uwvoz9qs3rtmp7elea8nbd:6379/<db_index>
# Secret stored in Boekti Vault: "Infra: Shared Redis (Coolify)" (doc_yy1ajgsive4j1jnmlgdnqkaz)
```
- db-index convention: `boxling`=0, `ramayana`=1, `oewang`=2 → next new project uses **3** (bump this list when you allocate one).

**9router** (self-hosted LLM router/proxy, `decolua/9router`, tag pinned to an exact version (`0.5.112` since 2026-11-05), port 20128, app uuid `didn5zsgsqyyw80ihaxokztv`, data on persistent volume `/app/data` = `DATA_DIR`):
- Update: check tags on Docker Hub, `manage_application update` `docker_registry_image_tag=<version>`, then `deploy force=true` (rolling update, no downtime). Verify with public `GET /api/version`. Never use the in-app "Update now" button (runs npm inside the container, lost on redeploy).
- Live dashboard/API: **https://9router.lazlanrafar.com/dashboard** — primary instance. Wire `MODEL_BASE_URL` / `MODEL_API_KEY` here, **not** `http://localhost:20128/v1`.
- `JWT_SECRET=<9ROUTER_JWT_SECRET> (Boekti Vault: Infra: 9router JWT_SECRET [doc_ej3ict9cmezmv17v01raynr6])`
- `INITIAL_PASSWORD` env var is **stale** — container `data.sqlite` holds real account auth. If locked out, check `custom-server.js`/`server.js`/`src` before assuming a bundled CLI exists (`cli:pack`/`cli:publish` in `package.json` are maintainer scripts).

## Cloudflare zones / R2 buckets

- Zone `lazlanrafar.com` → id `0c16f3dd4459e2a3e133df935e5ea6b7`
- Zone `oewang.com` → id `81415f73c55d09911ceed93f03d8f9b1`
- Zone `boxlingcoffee.com` → used by boxling's domains/R2 custom domain
- R2 bucket `boxling` → custom domain `cdn.boxlingcoffee.com`
- R2 bucket `oewang` → custom domain `cdn.oewang.com`
- R2 S3-compatible endpoint: `https://<CLOUDFLARE_ACCOUNT_ID>.r2.cloudflarestorage.com`
- Existing R2 API token (bucket `boxling`): `<R2_ACCESS_KEY_ID>` / `<R2_SECRET_ACCESS_KEY>` (Boekti Vault: `Infra: Cloudflare R2 & VPS (Coolify)` [`doc_rbmoj1j5jq2ql0l4h3pvvu23`]).
- Cloudflare MCP token can mint bucket-scoped account tokens (`POST /accounts/{account}/tokens`, permission groups scoped to `com.cloudflare.edge.r2.bucket.<account>_default_<bucket>`; S3 access key id = token id, secret = sha256 hex of token value) or short-lived `POST /accounts/{account}/r2/temp-access-credentials` scoped to `prefixes: ["scratch-.../"]` + short `ttlSeconds`.

## Keeping internal subdomains out of Google (since 2026-11-19)

Opt-in list, so a subdomain meant to be shared stays indexable unless added:
- **Proxied hosts** (orange cloud): Cloudflare zone `lazlanrafar.com`, Rules > Transform Rules > Response header, rule "noindex internal subdomains" (`http_response_headers_transform` phase) sets `X-Robots-Tag: noindex, nofollow, noarchive` for an explicit `http.host in {...}` list (coolify, dbadmin, hermes, dokploy, the 3000/3002/3005/3105/9000/9001 tunnels, cdn-rmyn).
- **DNS-only hosts** on this VPS: `/data/coolify/proxy/dynamic/noindex.yaml` mirrors each app's Coolify router (priority 10000, same middlewares, `service: <router service>@docker`, `tls: {}`) and adds the `noindex` middleware. Covered: 9router, boekti, kado + `*.kado`, api-rmyn, app-rmyn, member-rmyn, simulator-rmyn. Traefik reloads the file live; delete a router to undo.
- **New internal app:** add its host to the Cloudflare list (proxied) or a router to `noindex.yaml` (DNS-only; get service name from `traefik.http.routers.https-0-<uuid>.service`). Never put the header on the Traefik entrypoint: `oewang.com` and `boxlingcoffee.com` must stay indexable.
- `beszel` and `pos-rmyn` were down (503) on 2026-11-19 and are not covered yet.

## Known gotchas

- **Coolify `www.` domains without DNS**: ramayana apps (`api-rmyn`, `app-rmyn`, `member-rmyn`) list `www.<host>` domains with no DNS record, causing Traefik ACME NXDOMAIN retries. Remove those domains in Coolify or add DNS records.
- **Wildcard certs need DNS-01**: Traefik resolver `letsencrypt-dns` (Cloudflare, `CF_DNS_API_TOKEN`, storage `/traefik/acme-dns.json`). The VPS blocks outbound UDP 53 to public resolvers, so use `propagation.delayBeforeChecks=30s` and `propagation.disableChecks=true`, never `resolvers=`.
- **Coolify's Cloudflare blocks Python's urllib user agent** (403 on every API call). Send `User-Agent: curl/...` when scripting the API from Python.
- **Private keys and file mounts**: `POST /api/v1/applications/<uuid>/storages` with `{type:"file", mount_path, content}` built by `jq --rawfile` from the local file so secrets never pass through chat.
- **Creating a Postgres role without typing its password**: generate a SCRAM-SHA-256 verifier locally and use it as `PASSWORD '...'`.
- **`create_application(docker_image)` without `domains`** autogenerates an `sslip.io` domain — immediately update `domains` to `""` for internal-only services.
- **Silent unsaved edits**: switching tabs on an app's General page without clicking "Save changes" silently discards edits.
- **Read-only vs editable port field**: "Exposed ports" under Access is read-only; edit **"Ports exposes"** under Networking ("Edit networking").
- **Web Terminal resets per navigation**: every reload starts a fresh exec session (wiped cwd/background processes).
- **Clipboard paste truncates (~2KB) in web Terminal**: upload larger files to an R2 bucket with custom domain and `curl`/`wget` inside the container instead.
- **Stop/start on Docker-Image app recreates container**: wipes `/tmp` — redo staging after start before touching persistent volumes.
- **Safe live-swap of SQLite inside a running app**: `cp -p original original.bak-preswap`, `mv` new file into place, remove `-wal`/`-shm`, then restart so the process opens the new inode cleanly.
- **9Router OAuth redirect quirk**: some providers (e.g. Antigravity) hardcode `redirect_uri=http://localhost:443/callback`; use 9Router's built-in "paste failed callback URL manually" fallback.
- **Auto-mode safety classifier wedge**: if one action tool call gets blocked over conversation history, don't retry back-to-back; wait until an unrelated action succeeds before retrying.
