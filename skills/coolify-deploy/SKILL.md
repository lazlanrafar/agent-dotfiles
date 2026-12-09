---
name: coolify-deploy
description: >-
  Deploy, migrate, or manage apps on Azlan's self-hosted Coolify + Cloudflare VPS
  (shared Postgres/Redis, R2, Traefik). Use when deploying to Coolify, migrating off
  Railway/other hosts, debugging envs/domains/databases/R2, or driving Coolify UI via browser.
---

# Coolify deploy

Knowledge built up across real deployments (`ramayana`, `oewang`, `boxling`, `boekti`, `kadocms`, and shared `infrastructure`) on one self-hosted Coolify instance. Reuse it and keep it updated when inventory or gotchas change.

> **Inventory, shared DB/Redis/9router/R2 details, noindex rules & gotchas**: [`references/infra-inventory-and-gotchas.md`](references/infra-inventory-and-gotchas.md)

## Local credentials & infra overview

- `COOLIFY_API_TOKEN` and `COOLIFY_BASE_URL` live in `~/.zshrc` (source before raw `curl`) and are mirrored in each project's GitHub secrets alongside `COOLIFY_<APP>_UUID` (`gh secret set ...`).
- **Coolify**: `https://coolify.lazlanrafar.com` (team "Root Team") on Hostinger VPS `<COOLIFY_VPS_IP>`, Docker network `coolify`.
- **Cloudflare**: account `lazlanrafar` (`<CLOUDFLARE_ACCOUNT_ID>`); GitHub repos under `lazlanrafar` via Coolify's GitHub App.
- **Vault secrets**: stored in Boekti Vault (`organization: lazlanrafar`) — never commit raw secrets.

## Tools to use together

- **`mcp__coolify__*`** — `manage_project`, `create_application` (`docker_image`, etc.), `manage_application` (domains, `custom_network_aliases`, health checks), `manage_env`, `manage_storage`, `manage_registry`, `manage_dns` (only when Coolify owns a CF token for the zone; for `lazlanrafar.com`, use Cloudflare MCP). Push secrets via REST `curl` from local files (`PATCH /api/v1/applications/<uuid>/envs/bulk`, `POST .../storages`) so values never enter chat; read shared vars at `GET /api/v1/projects/<uuid>/envs`.
- **SSH to VPS** — `ssh root@<COOLIFY_VPS_IP> '<cmd>'` (host `srv1945815`). Preferred over web Terminal for `docker ps`, `docker exec <container> psql ...`, and `docker logs`. Read freely; ask before any write, restart, or delete.
- **`mcp__cloudflare__*`** — `search` OpenAPI spec first, then `execute` JS for DNS records, R2 buckets/tokens, and zone lookups.
- **`mcp__claude-in-chrome__*`** — fallback for Coolify UI actions MCP can't do: Project/Environment creation, **Edit networking → Ports exposes** (never the read-only "Exposed ports" display), per-app Domains, **Shared Variables → Projects → Developer view** (bulk textarea), and web Terminal.

## Standard new-project deploy procedure

Default is **GitHub Actions builds the image → pushes to GHCR → Coolify pulls and runs** (`Docker Image` resource) to avoid CPU contention on the shared VPS. Copy `oewang`'s `.github/workflows/build-and-push.yml` shape:

1. Inspect the repo's `docker-compose.yml`, `CLAUDE.md`, and `.env.example` for services, ports, and env vars.
2. Add per-app Dockerfiles (turbo-prune multi-stage where applicable) + root `.dockerignore`; commit and push.
3. Add template `.env.<app>` files (app-specific placeholders + `{{project.KEY}}` for shared vars) and `docs/ENV_VARS.md` (Required/Optional table per app). Never commit literal secrets.
4. Add `.github/workflows/build-and-push.yml` (`push` to `main` + `workflow_dispatch`): `docker/setup-buildx-action` → `docker/login-action` (`ghcr.io`, `packages: write`) → `docker/build-push-action` tagging `ghcr.io/<owner>/<repo>-<app>:${{ github.sha }}` and `:latest` with `type=gha` cache. After first push, flip each new GHCR package private via `gh api --method PATCH /user/packages/container/<repo>-<app> -f visibility=private`.
5. Ensure Coolify Project + `production` Environment exist (ask user if missing; per-app resources can be automated after).
6. Create each app as a **Docker Image** resource (`ghcr.io/<owner>/<repo>-<app>:latest`), attach the GHCR `read:packages` registry credential, set port via **Edit networking → Ports exposes**, and configure domain (or set `domains` to `""` for internal-only apps so Coolify drops auto-generated `sslip.io`).
7. Reuse shared Postgres/Redis in `infrastructure` — allocate a new logical DB and next Redis db-index (see [`references/infra-inventory-and-gotchas.md`](references/infra-inventory-and-gotchas.md)). Only spin up a dedicated Postgres if an extension like `pgvector` is required.
8. Set **literal shared values** in Project-scope Shared Variables (Developer view textarea) and reference them as `{{project.KEY}}` in per-app envs (**single level only** — Coolify does not resolve nested `{{team.X}}` inside project vars).
9. If object storage is needed, create an R2 bucket with a **custom domain** (never `*.r2.dev`) and bucket-scoped R2 credentials.
10. Create Cloudflare `A` record pointing to `<COOLIFY_VPS_IP>` as **DNS-only (grey cloud)** until Let's Encrypt issues the cert, then optionally flip to Proxied + Full (strict). Add internal-only hosts to the noindex list.
11. Pin deploys to `github.sha` in `build-and-push.yml` (`:latest` + `force=true` alone can restart a cached image):
    ```yaml
    - run: |
        curl -fsS -X PATCH "$COOLIFY_BASE_URL/api/v1/applications/$COOLIFY_APP_UUID" \
          -H "Authorization: Bearer $COOLIFY_API_TOKEN" -H "Content-Type: application/json" \
          -d "{\"docker_registry_image_tag\": \"${{ github.sha }}\"}"
        curl -fsS -X POST "$COOLIFY_BASE_URL/api/v1/deploy?uuid=$COOLIFY_APP_UUID&force=true" \
          -H "Authorization: Bearer $COOLIFY_API_TOKEN"
    ```
    Confirm the exact PATCH field name via `mcp__coolify__coolify_help` if Coolify has upgraded.
12. Poll `get_deployment(uuid, include_log_summary: true)` until `status: "finished"`, verifying zero `PORT mismatch` warnings. Soak one low-risk app first before cutting over the rest.

## Safety rules

- Never rename, migrate, or drop a **live production** database, change a domain's Cloudflare proxy mode, or redeploy something serving live traffic without explicit user confirmation first.
- Never report a deploy/migration as successful without polling `get_deployment` / `get_application` to confirm — "queued" is not "done".
