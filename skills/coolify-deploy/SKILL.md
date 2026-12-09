---
name: coolify-deploy
description: Deploy, migrate, or manage anything on Azlan's self-hosted Coolify + Cloudflare infrastructure (Hostinger VPS, shared Postgres/Redis, Cloudflare R2). Use whenever the user asks to deploy a project to Coolify, migrate an app off Railway/another host onto this infra, add a new app/database to an existing Coolify project, or debug/inspect/change env vars, domains, databases, or R2 storage on this Coolify instance. Also covers the claude-in-chrome browser-automation patterns needed for the Coolify UI actions the Coolify MCP token can't do directly (create project/app, edit networking, domains, shared variables, terminal exec).
---

# Coolify deploy

Knowledge built up across real deployments (loyalty-member-system → `ramayana`,
`oewang`, `boxling`, plus the shared `infrastructure` project) on one
self-hosted Coolify instance. Don't re-derive this from scratch — reuse it,
and update this file when something changes (new project, rotated
credential, new gotcha).

## Local credentials

`COOLIFY_API_TOKEN` and `COOLIFY_BASE_URL` live in `~/.zshrc` (not in this
file, not in any repo) — source before any raw `curl` against the Coolify
API (`source ~/.zshrc` or a fresh shell). Same values also get mirrored
into each project's **GitHub repo secrets** (`COOLIFY_API_TOKEN`,
`COOLIFY_BASE_URL`, plus one `COOLIFY_<APP>_UUID` secret per app) so the
GitHub Actions deploy workflow (below) can call the same API from CI —
`gh secret set COOLIFY_API_TOKEN --body "$COOLIFY_API_TOKEN" --repo
<owner>/<repo>` etc.

## Infra overview

- Coolify: https://coolify.lazlanrafar.com (v4.3.14), team "Root Team"
- VPS: single Hostinger server, IP `<COOLIFY_VPS_IP>`, Docker network `coolify`
- Cloudflare account "lazlanrafar", account id `<CLOUDFLARE_ACCOUNT_ID>`
- GitHub: repos owned by `lazlanrafar`, connected via Coolify's GitHub App integration

## Tools to use together

- **`mcp__coolify__*`** — since 2026-11 it also creates and changes things:
  `manage_project` (project and environment), `create_application`
  (docker_image etc.), `manage_application` (domains,
  `custom_network_aliases`, health checks), `manage_env`, `manage_storage`,
  `manage_registry`, `manage_dns` (only when Coolify has a Cloudflare
  integration token for the zone; lazlanrafar.com has none, so use the
  Cloudflare MCP). No exec into containers via the MCP; use SSH instead
  (below). Secrets: set them with
  `curl` against the REST API from local files (`PATCH
  /api/v1/applications/<uuid>/envs/bulk`, `POST .../storages`), so values
  never pass through the conversation. A project's shared variables read
  back over REST at `GET /api/v1/projects/<uuid>/envs`.
- **SSH to the VPS** — `ssh root@<COOLIFY_VPS_IP> '<cmd>'` works from this
  laptop with no extra key setup (verified 2026-11-19, host `srv1945815`).
  Preferred over the web Terminal for container exec and full logs:
  `docker ps`, `docker exec <container> psql ...`, `docker logs <container>`.
  Container names start with the resource UUID. Root shell on the box that
  runs every project and the shared Postgres: read freely, but ask before
  any write, restart, or delete.
- **`mcp__cloudflare__*`** — `search` the OpenAPI spec first to find the
  right endpoint/schema, then `execute` inline JS against it. Used for DNS
  records, R2 buckets/objects, zone lookups.
- **`mcp__claude-in-chrome__*`** — drives the Coolify web UI for everything
  the MCP can't do directly:
  - Creating a Project / Environment / Application (git-based or Docker
    Image).
  - **Networking**: the "Exposed ports" field under General → Access is
    **read-only display only**. The actual editable field is "Ports
    exposes", reached via the **"Edit networking"** button (or the
    Networking section further down the same page in the newer combined
    General view).
  - **Domains**: add/edit per-app domain, protocol, port override.
  - **Shared Variables**: reached via left-nav "Shared Variables" →
    "Projects" tab → pick the project (not the per-app "Environment
    Variables" scope selector — that page doesn't expose the Team/Project
    scopes). Use **Developer view** (top-right toggle) and edit the whole
    block as one textarea — far more reliable than the per-variable "Edit
    environment variable" modal for bulk changes.
  - **Terminal**: per-resource web terminal execs into the *running*
    container. Load it via
    `.../project/<uuid>/environment/<uuid>/application/<uuid>/terminal` (or
    `.../database/<uuid>/terminal`).

## Existing inventory

| Project | Project UUID | Environment UUID | Apps (uuid — port — domain) |
|---|---|---|---|
| `ramayana` | `ipdefcx6zogp1wacmn2xiv6o` | `kh11kwn6rhelqzv7pig4u8ce` | api (3002, api-rmyn.lazlanrafar.com) · app (3000, app-rmyn.lazlanrafar.com) · pos (3001, pos-rmyn.lazlanrafar.com) · simulator (3009, simulator-rmyn.lazlanrafar.com) |
| `boxling` | `id3utbxpwrqeqpms9p75wjbl` | `z7j59ct3ofnbypfjgabq9bzl` | api (uuid `ytzhso8y4gdrpoaeyy4usgoe`, api.boxlingcoffee.com, health `/health`) · app (uuid `f4hqoj360mboi0m73hsxivbe`, app.boxlingcoffee.com) |
| `oewang` | `h4sb6a67iku0es9qm7q2nbzq` | `4h0aw8mrpocsttuuoicxxwpa` | Rewrite since 2026-11-05 (repo `lazlanrafar/oewang`, images `ghcr.io/lazlanrafar/oewang/{app,api,ai}`): app (`odmcyiu69jqc911zn8moo2xy`, 3000, app.oewang.com) · api (`cfylffttlteh9od5jjp8t43m`, 3002, api.oewang.com, alias `oewang-api`, Traefik label blocks `/v1/internal` with 403) · ai (`lfct70x3uubkj7qvx4s5o1vh`, 3004, no domain, alias `oewang-ai`) · website (`j5zm1gkgnkaetnp8tfxtb3rf`, 3003, oewang.com, still oewang-old's image; old repo is `lazlanrafar/oewang-old`). Old env snapshot: `.env.oewang-old` in the repo (gitignored). Prod OWE1 keys + DB role passwords: `~/.config/oewang/prod/` |
| `boekti` | `7nc5h3npc57veq8yvtauaskq` | `6aiavn913szztx3s7rnngkxd` | Since 2026-11-06 (D178, repo `lazlanrafar/boekti`, images `ghcr.io/lazlanrafar/boekti-{api,app}`, push to `main` deploys): api (`7enz7fvh3lltcvhmaff9ad2z`, 8080, no domain, alias `boekti-api`, migrations at start, root and signing keys as file mounts under `/run/secrets/boekti/`) · app (`2yssitbatwfzywrwkvyxwfjw`, 80, Caddy, boekti.lazlanrafar.com, proxies `/api` `/mcp` `/oauth` `/.well-known` to `boekti-api:8080`). DB `boekti` on the shared Postgres with roles `boekti_owner/app/system`; R2 bucket `boekti` (token `boekti-r2`, bucket-scoped); mail via Resend SMTP (oewang's key). Prod keys and DB passwords: `~/.config/boekti/prod/` |
| `kadocms` | `fmvdoyoa0cfybvuk6kz7khuf` | `iressl62gzkuzcskpvhbwdd9` | Since 2026-11-18 (repo `lazlanrafar/kadocms`, image `ghcr.io/lazlanrafar/kadocms`, push to `main` deploys via `deploy.yml`, tests local only): kado (`sf8atduicyk3ul6rzdyyelsj`, 8080, health `/healthz`, kado.lazlanrafar.com plus `*.kado` wildcard via custom Traefik labels and resolver `letsencrypt-dns`, migrations at start). DB `kadocms` on the shared Postgres, roles `kado_owner/kado_app`; R2 bucket `kadocms` (token `kadocms-r2`); daily backup `mnhatw2xqoazqgpoznjccrbl` 03:00 WITA to R2 `coolify`. No Redis. Secrets: `~/.config/kadocms/prod/`. Custom domains (since 2026-11-20, D121): stable network alias `kado-app`; app env `TRAEFIK_PROVIDER_TOKEN` (copy in `~/.config/kadocms/prod/traefik_provider_token`); the proxy compose `/data/coolify/proxy/docker-compose.yml` has `--providers.http.endpoint=http://kado-app:8080/internal/traefik/config` + `--providers.http.headers.Authorization=Bearer <token>` (poll 30 s), edited on disk with a backup in `/data/coolify/proxy/backups/`; if Coolify ever regenerates the proxy config, re-add those lines. Proxy recreate: `cd /data/coolify/proxy && docker compose up -d` (brief blip; startup logs "service does not exist" for `noindex.yaml` routers until the Docker provider loads, harmless) |
| `infrastructure` | `r2vuqfvgrnpbzsu4yknvs1sx` | `3hybhwnzpjl3tvtocluqylch` | postgresql (shared DB) · redis (shared cache) · 9router (`didn5zsgsqyyw80ihaxokztv`, 20128, 9router.lazlanrafar.com) · beszel monitoring (service `bjzj8jupatefuq4cclmi6zyx` from template, hub app `uqz0izodnpgmkdma7ppndidl` 8090 beszel.lazlanrafar.com + agent app `wxp3kol2eoyo8rbg0h8j20zy`, agent needs `KEY`/`TOKEN` from hub "Add System") |

Re-verify with `mcp__coolify__list_projects` / `list_applications` before
trusting a UUID here — this table can drift.

## Shared infrastructure credentials

**Postgres** (in `infrastructure`, container `xgbnbkrl2rjwrueshwrqy6dm`, port 5432):
```
DATABASE_URL=postgresql://postgres:<POSTGRES_PASSWORD>@xgbnbkrl2rjwrueshwrqy6dm:5432/<dbname>
# Secret stored in Boekti Vault: "Infra: Shared Postgres (Coolify)" (doc_pspatmf0vgf0bo7qumz5q2gu)
```
- Existing logical databases: `postgres` (default, unused), `boxling`, `ramayana`, `oewang` (oewang-old, unused since 2026-11-05), `oewang_v2` (owner `oewang_migrator`, app role `oewang_app`).
- A new project gets its **own logical database** on this same instance —
  create it via the Postgres app's web Terminal: `createdb -U postgres
  <name> && psql -U postgres -l` (verify before proceeding — the terminal
  session resets on page reload, so re-check after any navigation).
- Image is `postgres:18-alpine` — **no pgvector extension available**
  (`SELECT * FROM pg_available_extensions WHERE name='vector'` → 0 rows). A
  project needing pgvector needs either an image swap on this shared
  instance (blast radius: affects every project above — confirm with user
  first) or its own dedicated Postgres instance.

**Redis** (in `infrastructure`, container `7uwvoz9qs3rtmp7elea8nbd`, port 6379):
```
REDIS_URL=redis://default:<REDIS_PASSWORD>@7uwvoz9qs3rtmp7elea8nbd:6379/<db_index>
# Secret stored in Boekti Vault: "Infra: Shared Redis (Coolify)" (doc_yy1ajgsive4j1jnmlgdnqkaz)
```
- db-index convention: `boxling`=0, `ramayana`=1, `oewang`=2 → next new
  project uses **3** (bump this list when you allocate one).

**9router** (self-hosted LLM router/proxy, `decolua/9router`, tag pinned to
an exact version (0.5.112 since 2026-11-05), port 20128, app uuid
`didn5zsgsqyyw80ihaxokztv`, data on persistent volume `/app/data` = `DATA_DIR`):
- Update: check tags on Docker Hub, `manage_application update`
  `docker_registry_image_tag=<version>`, then `deploy force=true` (rolling
  update, no downtime). Verify with public `GET /api/version`. Never use the
  in-app "Update now" button (runs npm inside the container, lost on redeploy).
- Live dashboard/API: **https://9router.lazlanrafar.com/dashboard** — this
  is Azlan's actual/primary instance. When wiring `MODEL_BASE_URL` /
  `MODEL_API_KEY` for any other project (e.g. oewang's AI provider config),
  point at this server URL + a key generated in its dashboard — **not**
  `http://localhost:20128/v1` (that's only for local dev).
- `JWT_SECRET=<9ROUTER_JWT_SECRET> (Boekti Vault: Infra: 9router JWT_SECRET [doc_ej3ict9cmezmv17v01raynr6])`
- `INITIAL_PASSWORD` env var is **stale** — the container's data.sqlite was
  later overwritten with Azlan's real local 9router data (auth included),
  so login now needs whatever password his account actually has, not the
  init env var. If locked out, 9router's own login screen documents a
  reset-to-default flow: exec into the container and look for a `cli`
  entry point / interactive menu → Settings → Reset Password to Default
  (falls back to `123456`) — the `cli:pack`/`cli:publish` npm scripts in
  this image's `package.json` are the *maintainer's* release tooling, not
  something bundled into the running container, so don't expect a `cli/`
  folder inside `/app`; check `custom-server.js`/`server.js`/`src` for the
  actual auth check before assuming a CLI exists in this image at all.

## Cloudflare zones / R2 buckets

- Zone `lazlanrafar.com` → id `0c16f3dd4459e2a3e133df935e5ea6b7`
- Zone `oewang.com` → id `81415f73c55d09911ceed93f03d8f9b1`
- Zone `boxlingcoffee.com` → used by boxling's domains/R2 custom domain
- R2 bucket `boxling` → custom domain `cdn.boxlingcoffee.com`
- R2 bucket `oewang` → custom domain `cdn.oewang.com`
- R2 S3-compatible endpoint: `https://<CLOUDFLARE_ACCOUNT_ID>.r2.cloudflarestorage.com`
- Existing R2 API token (bucket `boxling`): access key id
  `<R2_ACCESS_KEY_ID>` / secret
  `<R2_SECRET_ACCESS_KEY> (Boekti Vault: Infra: Cloudflare R2 & VPS (Coolify) [doc_rbmoj1j5jq2ql0l4h3pvvu23])`. The
  Cloudflare MCP token can now mint account tokens (2026-11-06:
  `POST /accounts/{account}/tokens` with the R2 bucket-item permission
  groups scoped to `com.cloudflare.edge.r2.bucket.<account>_default_<bucket>`;
  S3 access key id = token id, secret = sha256 hex of the token value).
  Before that it could not mint a *new* R2 API token — but it CAN call
  `POST /accounts/{account}/r2/temp-access-credentials` with
  `parentAccessKeyId` set to this existing key to derive short-lived,
  narrowly-scoped (bucket + prefix) credentials for a one-off file
  transfer. Always scope to a `prefixes: ["scratch-.../"]` path and a short
  `ttlSeconds`, and delete the scratch object afterward.

## Standard new-project deploy procedure

Default is **GitHub Actions builds the image, Coolify only pulls and runs
it** (Docker Image resource) — not Coolify building from git source itself.
Coolify's shared VPS builds all projects' images on the same CPU, which is
slow and makes build-vs-hung indistinguishable on a busy day; building in
CI instead is faster, reproducible, and doesn't touch the VPS for
compilation. Reference implementation: `oewang`'s
`.github/workflows/build-and-push.yml` — copy its shape for every new
project rather than re-deriving it.

1. Read the target repo's `docker-compose.yml`, `CLAUDE.md`, and
   `.env.example` to learn services/ports/env vars needed.
2. Write per-app Dockerfiles (turbo-prune multi-stage pattern, matching
   whatever the repo already does for other apps) + root `.dockerignore`
   if missing; commit and push.
3. **Env var docs** (write these alongside the Dockerfiles, before wiring
   Coolify): one `.env.<app>` file at repo root per app (`.env.app`,
   `.env.api`, `.env.website`, …) — a **template**, not a real secrets
   file, listing that app's own keys with app-specific ones as literal
   placeholders and any project-shared key written as `{{project.KEY}}`.
   Add a root `docs/ENV_VARS.md` with one table per app (Required/Optional
   columns, one-line note per var) — copy `oewang`'s `docs/ENV_VARS.md` as
   the template. The **literal** values for shared keys go only in
   Coolify's Project-scope Shared Variables (step 7), never committed —
   these root `.env.<app>` files exist so a human/agent can see at a
   glance which vars an app needs without opening the Coolify UI.
4. New workflow `.github/workflows/build-and-push.yml`: trigger on push to
   `main` (+ `workflow_dispatch` for manual testing from a branch),
   `docker/setup-buildx-action` → `docker/login-action` (`ghcr.io`,
   `github.actor`/`GITHUB_TOKEN`, `packages: write` permission — no extra
   PAT needed to push) → `docker/build-push-action` per app, tag
   `ghcr.io/<owner>/<repo>-<app>:${{ github.sha }}` and `:latest`,
   `cache-from`/`cache-to: type=gha`. After first push, flip each new GHCR
   package private (`gh api --method PATCH
   /user/packages/container/<repo>-<app> -f visibility=private`) — the
   workflow's own `GITHUB_TOKEN` can't do this, the authenticated `gh` CLI
   on this machine can, once.
5. Coolify project creation: ask the user to create the Project (and its
   `production` Environment) themselves if it doesn't exist yet — no MCP
   tool for this. Per-app "New Resource" *can* be done via browser
   automation once the project/environment exists.
6. Per app: create as a **Docker Image** resource pointed at
   `ghcr.io/<owner>/<repo>-<app>:latest`, attach a registry credential (a
   classic PAT scoped to `read:packages`, registered once in Coolify — the
   one unavoidable manual click, everything else is automated), set the
   real port via **Edit networking → Ports exposes** (not the read-only
   display field), set the domain. Only fall back to the git-based
   Dockerfile build pack for a quick throwaway/one-off resource — not for
   anything meant to stay in production.
7. Database/cache: reuse the shared Postgres/Redis in `infrastructure` —
   create a new logical database + take the next Redis db-index, per the
   "Shared infrastructure credentials" section above. Don't spin up a new
   Postgres/Redis service per project unless there's a real isolation
   reason (e.g. pgvector).
8. Env vars: set **full literal values** in the project's Project-scope
   Shared Variables (Shared Variables → Projects → pick project →
   Developer view, bulk textarea) — this is the actual source of truth the
   step-3 `.env.<app>` docs describe. Then in each app's own Environment
   Variables, reference them as `{{project.KEY}}` — **single level only**;
   Coolify does not resolve a `{{team.X}}` placeholder nested inside a
   project-scope variable's value, so never nest template references
   across scopes.
9. R2 storage if the project needs object storage: create a bucket, attach
   a **custom domain** (never the rate-limited `*.r2.dev`), get an access
   key via the `temp-access-credentials` trick above or ask the user to
   make one manually in the Cloudflare dashboard if no parent token exists
   yet for that bucket.
10. DNS: create an A record on Cloudflare pointing the subdomain at
    `<COOLIFY_VPS_IP>`, **DNS-only (grey cloud)** initially. Only flip to
    Proxied + Full(strict) after confirming in Coolify that the Let's
    Encrypt certificate actually issued.
11. Deploy trigger, SHA-pinned: add a step at the end of
    `build-and-push.yml` (after a successful push) that PATCHes the
    Coolify app's `docker_registry_image_tag` to `github.sha`, then calls
    the deploy endpoint — pulling `:latest` + `force=true` alone can leave
    Coolify restarting the same cached image without actually re-pulling:
    ```yaml
    - run: |
        curl -fsS -X PATCH "$COOLIFY_BASE_URL/api/v1/applications/$COOLIFY_APP_UUID" \
          -H "Authorization: Bearer $COOLIFY_API_TOKEN" -H "Content-Type: application/json" \
          -d "{\"docker_registry_image_tag\": \"${{ github.sha }}\"}"
        curl -fsS -X POST "$COOLIFY_BASE_URL/api/v1/deploy?uuid=$COOLIFY_APP_UUID&force=true" \
          -H "Authorization: Bearer $COOLIFY_API_TOKEN"
    ```
    Verify the exact PATCH field name against the running Coolify
    version's API docs (`mcp__coolify__coolify_help`) before finalizing —
    confirm this interactively, don't assume it's stable across versions.
    For a manual/local deploy outside CI, run the same two `curl` calls
    with `COOLIFY_API_TOKEN`/`COOLIFY_BASE_URL` sourced from `~/.zshrc`.
12. First deploy of a new pipeline: poll
    `get_deployment(uuid, include_log_summary: true)` until `status:
    "finished"` — watch the log summary for a "PORT mismatch" warning
    (`ports_exposes` must equal whatever `PORT` env var the app itself
    reads). Soak one low-risk app first (e.g. a stateless marketing site)
    before cutting the rest of the project's apps over.

## Keeping internal subdomains out of Google (since 2026-11-19)

Opt-in list, so a subdomain meant to be shared stays indexable unless added:
- **Proxied hosts** (orange cloud): Cloudflare zone `lazlanrafar.com`, Rules > Transform Rules > Response header, rule "noindex internal subdomains" (`http_response_headers_transform` phase) sets `X-Robots-Tag: noindex, nofollow, noarchive` for an explicit `http.host in {...}` list (coolify, dbadmin, hermes, dokploy, the 3000/3002/3005/3105/9000/9001 tunnels, cdn-rmyn).
- **DNS-only hosts** on this VPS: `/data/coolify/proxy/dynamic/noindex.yaml` mirrors each app's Coolify router (priority 10000, same middlewares, `service: <router service>@docker`, `tls: {}`) and adds the `noindex` middleware. Covered: 9router, boekti, kado + `*.kado`, api-rmyn, app-rmyn, member-rmyn, simulator-rmyn. Traefik reloads the file live; delete a router to undo.
- **New internal app:** add its host to the Cloudflare list (proxied) or a router to `noindex.yaml` (DNS-only; get the service name from the container's `traefik.http.routers.https-0-<uuid>.service` label). Never put the header on the Traefik entrypoint: oewang.com and boxlingcoffee.com run on this proxy and must stay indexable.
- beszel and pos-rmyn were down (503) on 2026-11-19 and are not covered yet.

## Known gotchas (hit for real, this session)

- **Coolify `www.` domains without DNS**: the ramayana apps (api-rmyn, app-rmyn, member-rmyn) list `www.<host>` domains that have no DNS record, so Traefik retries ACME for them on every config reload and logs NXDOMAIN errors (Let's Encrypt counts failed validations). Remove those domains in Coolify, or add the DNS records.

- **Wildcard certs need DNS-01**: Traefik resolver `letsencrypt-dns` (Cloudflare, `CF_DNS_API_TOKEN`, storage `/traefik/acme-dns.json`) added to the proxy config 2026-11-18. The VPS blocks outbound UDP 53 to public resolvers, so use `propagation.delayBeforeChecks=30s` and `propagation.disableChecks=true`, never `resolvers=`.
- **Coolify's Cloudflare blocks Python's urllib user agent** (403 on every
  API call). Send `User-Agent: curl/...` when scripting the API from Python.
- **Private keys and other file mounts**: POST
  `/api/v1/applications/<uuid>/storages` with
  `{type:"file", mount_path, content}` built by `jq --rawfile` from the
  local file, so the secret never passes through the conversation.
- **Creating a Postgres role without typing its password**: generate a
  SCRAM-SHA-256 verifier locally and use it as the `PASSWORD '...'` value.
- **create_application(docker_image) without `domains`** autogenerates an
  sslip.io domain. For an internal-only service, update `domains` to `""`
  right after.

- **Silent unsaved edits**: editing a field on an app's General page then
  switching tabs before clicking "Save changes" discards the edit with no
  warning. Always save before navigating away.
- **Read-only vs editable port field**: "Exposed ports" under
  Access/Internal access is a read-only display (has a copy icon like
  other display-only fields, easy to mistake for editable). The real field
  is "Ports exposes" under Networking, reached via "Edit networking".
- **Web Terminal resets per navigation**: each fresh page load of a
  resource's Terminal starts a brand-new exec session — don't assume state
  (cwd, background processes, files under `/tmp`) survived a reload.
  Re-verify after navigating back to it.
- **Clipboard paste truncates in the web Terminal**: pasting a large
  single blob (observed truncation around ~2KB) via `cmd+v` into the
  xterm-based Coolify Terminal silently truncates — don't try to
  type/paste file contents directly for anything bigger than a short
  command. For real file transfers into a container: upload to an R2
  bucket with a public custom domain, then `wget`/`curl` it from inside
  the container instead.
- **Stop/start on a Docker-Image app recreates the container**: Coolify's
  "start" after "stop" is a fresh deployment, not a resume — it wipes
  anything staged under `/tmp`. If you need to stop-then-swap-then-start,
  redo any `/tmp` staging *after* the start, before touching the
  persistent volume.
- **Safe live-swap of a SQLite file inside a running app**: back up the
  current file first (`cp -p original original.bak-preswap`), `mv` the new
  file into place, remove any `-wal`/`-shm` siblings, then restart the app
  so the new process opens the fresh file cleanly. A bare `mv` while the
  app is running doesn't corrupt anything (existing open file descriptors
  keep pointing at the old inode) but also doesn't take effect until
  restart — so restart is required either way.
- **9Router OAuth redirect quirk**: `NEXT_PUBLIC_BASE_URL` controls
  9Router's *own* client-side URL construction, but some provider
  connections (e.g. "Antigravity") use Google's own registered OAuth
  client with a hardcoded loopback `redirect_uri=http://localhost:443/callback`
  that can't be changed via any 9Router env var. 9Router's own connect
  modal has a "paste the failed callback URL manually" fallback built in
  for exactly this — that's the actual fix, not a config change.
- **Auto-mode safety classifier can wedge a whole session**: once it
  blocks one action-type tool call (Coolify/Cloudflare/browser/Bash/
  WebSearch — any of them) over something in the conversation history, it
  can block *all* action-type tool calls for the rest of that session,
  regardless of tool or how narrowly the call is rewritten — but it can
  also clear up on its own after enough turns pass. Don't burn turns
  retrying the exact same call back-to-back; if a later, unrelated action
  succeeds, it's safe to retry the blocked one.

## Safety rules

- Never rename, migrate, or drop a **live production** database, change a
  domain's Cloudflare proxy mode, or redeploy something serving live
  traffic without explicit user confirmation first (`AskUserQuestion`).
- Never report a deploy/migration as successful without actually polling
  `get_deployment` / `get_application` to confirm — deployment UUIDs are
  returned immediately by `deploy`/`control`, but "queued" isn't "done".
