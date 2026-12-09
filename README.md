# Agent Dotfiles & Customizations

Global, portable repository for personal AI agent customizations — skills, plugins, Claude Code (`claude-personal`) configuration, local mods, and sanitized MCP templates — designed for fast multi-device setup.

For full agent-executable installation steps (plugins, marketplaces, MCP commands, and Boekti Vault key mapping), see [AGENTS.md](./AGENTS.md).

## Repository Structure

```text
agent-dotfiles/
├── AGENTS.md                         # Agent setup playbook (MCPs, plugins, mods, Vault map)
├── install.sh                        # Installer (--all, --claude, --antigravity, --force)
├── .gitignore                        # Excludes local secrets and rendered configs
├── mcp/
│   └── mcp_config.template.json      # Sanitized global MCP server registry
├── claude/                           # Claude Code (claude-personal) configuration
│   ├── CLAUDE.md                     # Personal Boekti workflow instructions
│   ├── settings.template.json        # Hooks, statusLine, enabledPlugins, marketplaces, theme, autoMode
│   ├── statusline.sh                 # [LATOE] status bar (ponytail + model + context + 5h/7d + cost)
│   ├── ponytail-statusline.sh        # Ponytail mode badge helper
│   └── mods/                         # Local Claude Code marketplace (context-pane side panel)
├── automation/                       # Stdlib Python ecosystem watcher, mirror sync & skill auditor
│   ├── watchlist.json                # Tracked agent tools, tech stacks, MCP packages & version pins
│   ├── run_all.py                    # Single entrypoint (watch -> sync -> audit)
│   ├── ECOSYSTEM_REPORT.md           # Generated release tracker report
│   └── SKILL_AUDIT.md                # Generated token budget, stale pin, lint & secret audit
├── sidecars/                         # Native Antigravity App Automations (~/.gemini/config/sidecars/)
│   └── dotfiles-watch/sidecar.json   # Weekly Monday 08:00 WIB autonomous ecosystem & skill sync
├── skills/                           # Global standalone skills (shared across Claude & Antigravity)
│   ├── boekti-bootstrap/             # Boekti init, wiki push, and CSV epic/story import
│   ├── coolify-deploy/               # Coolify + Cloudflare deploy runbook (sanitized; keys in Boekti Vault)
│   ├── dotfiles-maintainer/          # Runbook for updating skills, syncing mirrors & enforcing audits
│   ├── humanizer/                    # Anti-AI writing rewrite guide (MIT, auto-synced from blader/humanizer)
│   └── mobile-store-cicd/            # Flutter GitHub Actions -> Play Store & TestFlight CI/CD
└── plugins/                          # Multi-skill engineering plugins
    ├── backend-engineer/             # backend-architecture, api-security, database-sql, cs-algorithms
    ├── flutter-developer/            # Flutter 3.x MVVM + Repository + Riverpod + freezed
    ├── golang-developer/             # Go 1.24+, chi/v5, pgx/v5, sqlc, goose, RLS Tx, MCP
    ├── growth-marketing/             # seo-geo, product-marketing
    ├── ponytail/                     # Lazy senior developer mode (auto-synced from DietrichGebert/ponytail)
    ├── product-planning/             # prd-discovery, feature-planning
    ├── python-developer/             # python-developer, python-data-analysis
    ├── rust-developer/               # Rust 2024, Axum, SQLx, Tokio, WASM
    └── typescript-developer/         # typescript-developer, frontend-developer, module-structure, atomic-design
```

## Quick Setup on a New Machine

1. Clone this repository:
   ```bash
   git clone git@github.com:lazlanrafar/agent-dotfiles.git ~/Developer/agent-dotfiles
   cd ~/Developer/agent-dotfiles
   ```
2. Run the installer (installs both `~/.claude-personal` and `~/.gemini/config` by default):
   ```bash
   ./install.sh
   # Or target one environment:
   # ./install.sh --claude
   # ./install.sh --antigravity
   ```
3. Complete plugin installation and MCP token wiring by following [AGENTS.md](./AGENTS.md) (or ask your AI agent to read `AGENTS.md` and run the setup using tokens from Boekti Vault).

## Division of Responsibility with Boekti

- **Git Repository (`agent-dotfiles`, public)**: Static rules, skills, plugins, mods, scripts, and sanitized templates shared across machines. Zero raw secrets.
- **Boekti (`boekti.lazlanrafar.com`, private)**: Encrypted Vault for MCP tokens and infra credentials, plus dynamic project memory, ADRs, tickets, and wiki docs.
