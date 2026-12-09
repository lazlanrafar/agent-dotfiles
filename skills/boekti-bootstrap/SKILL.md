---
name: boekti-bootstrap
description: Set up a personal repo in Boekti, the user's own project tracker (boekti.lazlanrafar.com, CLI `boekti`), and push a PRD or plan into it as wiki pages, epics and stories. Use when the user says "boekti init", "init ke boekti", "push ke boekti", "bikin project di boekti", or asks to turn a PRD/plan into Boekti tickets. "boekti" is a command and a product name, never a typo. Personal projects only; office projects use the boneconsulting-project MCP.
---

# Boekti bootstrap

Boekti is the user's own product: tickets, wiki, memory, agent sessions. Source: `~/Documents/lazlanrafar/boekti` (Go API in `apps/api/internal/`). Org slug: `lazlanrafar`. The CLI is already logged in. Do not read the source for anything this file covers.

After `boekti init`, the repo gets its own skill at `.claude/skills/boekti/` (ticket flow, docs rules, memory). Use that skill for day-to-day work; this one only covers getting a repo and a plan into Boekti.

## 1. Init the repo

```bash
boekti api GET /organizations/lazlanrafar/projects        # existing keys and names
boekti init --create-project --project KEY --name "Name"   # new project
boekti init --project KEY                                  # existing project
boekti init --check                                        # report what is missing
```

- Ask the user for the key if not given. Key regex `^[A-Z][A-Z0-9]{1,9}$` (2 to 10 chars), immutable. Name max 100 chars.
- Init writes (no token in any of them): `.boekti.json`, `.claude/settings.json` hooks, `.claude/skills/boekti/`, `.agents/`, `.mcp.json` (`boekti` MCP via `boekti mcp-headers`), `.codex/`, `.opencode/`, `opencode.json`, `AGENTS.md` block, synced org agents in `.claude/agents/`, `.boekti-lock.json`. Merged files keep a `.bak`; do not commit `.bak` files.
- Create-project only runs when `.boekti.json` is incomplete.

## 2. Push docs to the wiki

Keep docs in `docs/` (root `.md` files like `AGENTS.md` would be pushed too).

```bash
boekti docs push docs [--dry-run] [--prune]
```

Every `.md` becomes a page (title = first `#` heading), folders become wiki folders, `README.md`/`index.md` is the folder page. Pushing again updates in place. Warnings above 1500 words per page or 600 per section are advice, not errors.

## 3. Push a plan as epics and stories

No bulk create endpoint. `POST /items` takes `description` as plain text only. Use the CSV import job: it accepts markdown descriptions and a `parent` column.

1. Epics CSV (columns `title,type,priority,description`), then stories CSV (`title,type,priority,parent,description`) with `parent` = epic key from the first import's report.
2. Body for both preview and import:
   ```json
   {"filename":"x.csv","csv":"<csv text>","mapping":{"columns":[{"column":"title","field":"title"}, ...],"description_format":"markdown"}}
   ```
3. Preview (writes nothing), then import (202, queued), then poll:
   ```bash
   boekti api POST /organizations/lazlanrafar/projects/KEY/imports/preview "$BODY"
   boekti api POST /organizations/lazlanrafar/projects/KEY/imports "$BODY"   # returns {id: imp_...}
   boekti api GET  /organizations/lazlanrafar/projects/KEY/imports/imp_...    # status, created_count, failed_count, report.created[{row,key}]
   ```
   `report.created[].row` is the CSV line number (header = row 1), so data row i (0-based) = row i+2.
4. Build the CSV with a Python script in the session scratchpad (`csv.DictWriter`), pass the JSON as one argv string to `boekti api`.

Limits: 800 KiB, 2000 rows, 60 columns per import. Import targets: title, description, type, status, priority, assignees, labels, sprint, release, start_date, due_date, estimate_ms, parent.

## Item rules

- Types: `epic` (level 0), `story` / `task` / `bug` (level 1), `subtask` (level 2). Parent must be exactly one level up, same project. No `feature` type.
- Priorities: `urgent|high|medium|low|none`. Default statuses: To do, In progress, In review, Done, Canceled (`status_id` is an id from `GET /organizations/lazlanrafar/projects/KEY`, not a name).
- Title max 255 chars. Description max 50,000 chars. No acceptance-criteria field: put a `## Acceptance criteria` checklist in the description.
- Title format for every item, epics too: `TYPE(Scope): description`, e.g. `FEAT(User Management): add user invitation`. Scope is the module (Title Case; children usually share their epic's scope; reuse names already in the project so tickets read per module). Description is lowercase and imperative. TYPE is one of FEAT (new feature), FIX (bug), IMPROVE (existing feature), REFACTOR (code structure), CHORE (maintenance), DOCS, TEST, SPIKE (research), SECURITY, DESIGN (UI/UX). Same rule as the repo skill's reference.md.
- Estimates: `estimate_ms` (no story points). Dates `YYYY-MM-DD`.

## API cheat sheet

`boekti api <METHOD> <path> [json] [--if-match N]` calls `/api/v1` (encrypted transport; never curl it) and prints `data`. Prefix everything with `/organizations/lazlanrafar`.

| Need | Route |
|---|---|
| Projects | `GET/POST /projects`, `GET/PATCH /projects/{key}` |
| Items | `GET/POST /items` (filters: `project, status, type, priority, parent, label, sprint, release`), `GET/PATCH/DELETE /items/{key}` |
| Bulk update | `POST /items/bulk` (update only) |
| Links | `POST /links` `{source, type, target}`; types blocks, relates, duplicates, clones, documents, uses, designs |
| Labels | `GET/POST /projects/{key}/labels` `{name, color}` |
| Sprints | `GET/POST /sprints` `{project, name, goal, start_date, end_date}` |
| Releases | `GET/POST /releases` `{project, name, description, status, release_date}` |
| Imports | `POST /projects/{key}/imports/preview`, `POST /projects/{key}/imports`, `GET /projects/{key}/imports/{id}` |

PATCH needs `--if-match <version>` from the item's current `version`.

## Before anything outward-facing

Creating a project or importing items is visible to the user's Boekti org. Do it when the user asked for it ("push ke boekti", "init"); otherwise confirm first. Report keys created (for example `DJAYA-001..016`).
