---
name: dotfiles-maintainer
description: >-
  Audit and maintain agent-dotfiles skills, plugins, MCP templates, and upstream mirrors.
  Use for weekly Antigravity Automation runs or when asked to check tool updates, sync
  ponytail/humanizer, trim bloated SKILL.md files, or fix stale version pins.
---

# Dotfiles Maintainer Runbook

Keep `agent-dotfiles` up to date, token-efficient, and secret-free. Designed for both unattended Antigravity Automations (`sidecars/dotfiles-watch/sidecar.json`) and on-demand local runs.

## 1. Sync & Collect Deterministic Reports

```bash
git pull --ff-only
python3 automation/run_all.py
```

This runs three stdlib-only scripts in order:
1. `automation/watch_ecosystem.py` — updates `automation/state.json` and `automation/ECOSYSTEM_REPORT.md` (all stable releases for agent tools; minor/major only for tech stack & MCP packages).
2. `automation/sync_upstream.py` — validates and mirrors 1:1 upstream skills (`DietrichGebert/ponytail` → `plugins/ponytail/`, `blader/humanizer` → `skills/humanizer/`).
3. `automation/audit_skills.py` — generates `automation/SKILL_AUDIT.md` (token/line budget, stale version pins, structural lint, trigger overlaps, MCP endpoint liveness, and secret-leak scan).

## 2. Evaluate Updates & Refactor Skills

Read `automation/ECOSYSTEM_REPORT.md` and `automation/SKILL_AUDIT.md`, then act only on genuine findings:

- **Pending noteworthy updates & stale version pins**:
  - Open the linked release notes/changelogs for major or breaking minor releases.
  - Update affected `SKILL.md` / `plugin.json` / `references/*.md` files only when idioms, APIs, CLI flags, or version baselines actually changed. Do **not** rewrite personal workflow conventions (`boekti`, `coolify-deploy`, `mobile-store-cicd`) unless an upstream tool breaking change requires it.
  - After evaluating an update (whether you edited a skill or confirmed no rule change is needed), mark it reviewed:
    ```bash
    python3 automation/watch_ecosystem.py --ack <item_id_1> <item_id_2>
    ```
- **Bloat & context efficiency warnings**:
  - Target `<= 400` lines / `<= 3,500` est. tokens per `SKILL.md`, and `<= 450` chars for frontmatter `description` (descriptions are always loaded in the system prompt).
  - Trim filler or move long code examples into sibling `references/*.md` files linked from `SKILL.md`.
- **Trigger overlaps**:
  - Sharpen overlapping `description` triggers so each skill has distinct activation boundaries.
- **Upstream mirrors (`ponytail`, `humanizer`)**:
  - Never hand-edit synced mirror files; `sync_upstream.py` owns them.

## 3. Mandatory Safety Gate (Before Any Commit)

```bash
python3 automation/audit_skills.py --strict
python3 automation/test_automation.py
```

- **Hard stop**: If either command exits non-zero (broken links, invalid frontmatter/JSON, or any secret-leak finding), **do NOT commit or push**. Fix the issue or report the exact error.
- This repository is **public**: never commit real tokens, `.claude.json`, `settings.json`, or `mcp_config.json`.

## 4. Commit & Push

Only commit if `git status --porcelain` is non-empty after the safety gate passes:

```bash
git add -A
git commit -m "chore(dotfiles): weekly ecosystem sync and skill maintenance"
git push origin main
```

End with a concise summary: synced mirrors, skills updated (with release versions), audit warnings remaining, and skipped items.
