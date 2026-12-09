# Skill Efficiency, Lint & Security Audit

Generated deterministically by `automation/audit_skills.py`.

- **Total skills scanned**: 28
- **Always-loaded description budget**: ~2,457 tokens across all skill descriptions
- **Hard structural errors**: 0
- **Secret leak findings**: 0
- **Bloat warnings (personal skills)** (`>400` lines or `>3500` est. tokens): 0
- **Long description warnings (personal skills)** (`>450` chars): 0
- **Stale version pins**: 0
- **Trigger overlap warnings**: 0
- **MCP endpoint warnings**: 0

## 1. Security & Structural Gate (Must Be Zero)

PASS — Zero structural errors and zero secret leaks detected.

## 2. Stale Version Pins

_None — all monitored version pins are current._

## 3. Token & Line Budget (Thresholds: <= 400 lines, <= 3500 est. tokens, desc <= 450 chars)

| Skill | Path | Lines | Est. Tokens | Desc Chars | Status |
| --- | --- | --- | --- | --- | --- |
| `humanizer` | `skills/humanizer/SKILL.md` | 504 | ~8397 | 297 | INFO (upstream: lines, tokens) |
| `prd-discovery` | `plugins/product-planning/skills/prd-discovery/SKILL.md` | 122 | ~2062 | 437 | OK |
| `feature-planning` | `plugins/product-planning/skills/feature-planning/SKILL.md` | 102 | ~1947 | 398 | OK |
| `module-structure` | `plugins/typescript-developer/skills/module-structure/SKILL.md` | 175 | ~1933 | 343 | OK |
| `python-developer` | `plugins/python-developer/skills/python-developer/SKILL.md` | 185 | ~1863 | 342 | OK |
| `coolify-deploy` | `skills/coolify-deploy/SKILL.md` | 58 | ~1530 | 255 | OK |
| `atomic-design` | `plugins/typescript-developer/skills/atomic-design/SKILL.md` | 99 | ~1526 | 417 | OK |
| `boekti-bootstrap` | `skills/boekti-bootstrap/SKILL.md` | 82 | ~1516 | 450 | OK |
| `rust-developer` | `plugins/rust-developer/skills/rust-developer/SKILL.md` | 151 | ~1501 | 375 | OK |
| `database-sql` | `plugins/backend-engineer/skills/database-sql/SKILL.md` | 95 | ~1380 | 383 | OK |
| `ponytail-audit` | `plugins/ponytail/skills/ponytail-audit/SKILL.md` | 103 | ~1355 | 346 | OK |
| `seo-geo` | `plugins/growth-marketing/skills/seo-geo/SKILL.md` | 77 | ~1312 | 399 | OK |
| `mobile-store-cicd` | `skills/mobile-store-cicd/SKILL.md` | 67 | ~1307 | 250 | OK |
| `ponytail-review` | `plugins/ponytail/skills/ponytail-review/SKILL.md` | 101 | ~1286 | 370 | OK |
| `golang-developer` | `plugins/golang-developer/skills/golang-developer/SKILL.md` | 91 | ~1269 | 401 | OK |
| `product-marketing` | `plugins/growth-marketing/skills/product-marketing/SKILL.md` | 67 | ~1161 | 401 | OK |
| `backend-architecture` | `plugins/backend-engineer/skills/backend-architecture/SKILL.md` | 63 | ~1152 | 448 | OK |
| `api-security` | `plugins/backend-engineer/skills/api-security/SKILL.md` | 73 | ~1080 | 389 | OK |
| `flutter-developer` | `plugins/flutter-developer/skills/flutter-developer/SKILL.md` | 78 | ~1053 | 375 | OK |
| `python-data-analysis` | `plugins/python-developer/skills/python-data-analysis/SKILL.md` | 59 | ~1000 | 358 | OK |
| `typescript-developer` | `plugins/typescript-developer/skills/typescript-developer/SKILL.md` | 59 | ~995 | 388 | OK |
| `frontend-developer` | `plugins/typescript-developer/skills/frontend-developer/SKILL.md` | 56 | ~977 | 391 | OK |
| `cs-algorithms` | `plugins/backend-engineer/skills/cs-algorithms/SKILL.md` | 52 | ~938 | 449 | OK |
| `ponytail` | `plugins/ponytail/skills/ponytail/SKILL.md` | 52 | ~874 | 366 | OK |
| `dotfiles-maintainer` | `skills/dotfiles-maintainer/SKILL.md` | 64 | ~849 | 248 | OK |
| `ponytail-help` | `plugins/ponytail/skills/ponytail-help/SKILL.md` | 76 | ~797 | 141 | OK |
| `ponytail-gain` | `plugins/ponytail/skills/ponytail-gain/SKILL.md` | 52 | ~497 | 160 | OK |
| `ponytail-debt` | `plugins/ponytail/skills/ponytail-debt/SKILL.md` | 44 | ~443 | 201 | OK |

## 4. Trigger / Description Overlap

_None above threshold._

## 5. HTTP MCP Endpoint Health

| Server | URL | Status | Detail |
| --- | --- | --- | --- |
| `boekti` | https://boekti.lazlanrafar.com/mcp | OK | HTTP 401 (reachable) |
| `cloudflare` | https://mcp.cloudflare.com/mcp | OK | HTTP 401 (reachable) |
| `coolify` | https://coolify.lazlanrafar.com/mcp | OK | HTTP 405 (reachable) |
| `exa` | https://mcp.exa.ai/mcp | OK | HTTP 405 (reachable) |
| `github` | https://api.githubcopilot.com/mcp/ | OK | HTTP 401 (reachable) |
| `hostinger` | https://mcp.hostinger.com | OK | HTTP 405 (reachable) |
| `kadocms` | https://kado.lazlanrafar.com/mcp | OK | HTTP 401 (reachable) |
| `sentry` | https://mcp.sentry.dev/mcp | OK | HTTP 401 (reachable) |
