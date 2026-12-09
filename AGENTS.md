# Agent Dotfiles — Implementation & Setup Playbook

This repository is the global, tool-agnostic source of truth for personal AI agent configurations (Claude Code `claude-personal`, Antigravity, and compatible agents). Read this file when setting up a new device or syncing customizations.

> **Security rule**: This repository is **public**. Never commit real tokens, passwords, `.claude.json`, `settings.json`, `mcp_config.json`, or project-specific internal environments. All secrets live in **Boekti Vault** (`boekti.lazlanrafar.com`, organization `lazlanrafar`).

## Repository Layout

| Path | Scope | Purpose |
| --- | --- | --- |
| `skills/` | Global (all agents) | Standalone `SKILL.md` skills: `boekti-bootstrap`, `coolify-deploy`, `dotfiles-maintainer`, `humanizer`, `mobile-store-cicd` |
| `plugins/` | Global / Antigravity | Multi-skill domain plugins (`backend-engineer`, `flutter-developer`, `golang-developer`, `growth-marketing`, `ponytail`, `product-planning`, `python-developer`, `rust-developer`, `typescript-developer`) |
| `sidecars/` | Antigravity App | Scheduled Automations (`dotfiles-watch/sidecar.json`) symlinked into `~/.gemini/config/sidecars/` |
| `automation/` | Maintenance engine | Zero-dependency Python 3 watcher (`watch_ecosystem.py`), mirror sync (`sync_upstream.py`), and skill/security auditor (`audit_skills.py`) |
| `mcp/mcp_config.template.json` | Global (all agents) | Canonical sanitized MCP server registry (`boekti`, `coolify`, `github`, `kadocms`, `cloudflare`, `hostinger`, `sentry`, `firebase`, `gcloud`, `exa`, `shadcn`) |
| `claude/` | Claude Code (`claude-personal`) | `CLAUDE.md`, `settings.template.json`, `statusline.sh`, `ponytail-statusline.sh`, and local marketplace `mods/` (`context-pane`) |
| `install.sh` | Installer | Symlinks global `skills/`, `plugins/`, and `sidecars/`, renders `claude/settings.template.json`, and seeds `mcp_config.json` |

## Boekti Vault Credential Map

Fetch credentials from Boekti Vault (`organization: lazlanrafar`, organization-level) when wiring MCP servers or running infra workflows:

| Secret / Document Title | Boekti ID | Type | Used For |
| --- | --- | --- | --- |
| `Claude Personal MCP Setup` | `doc_sspa42vxzkds0jrcv7p4hrd7` | page | Copy-paste MCP setup guide |
| `MCP: Coolify` | `doc_yyehnla10p6e9vtx75apmx4u` | `api_key` | `COOLIFY_MCP_TOKEN` (Bearer) |
| `MCP: GitHub` | `doc_x0pu732hggp8aq7m8xzq4ipj` | `api_key` | `GITHUB_MCP_TOKEN` (Bearer) |
| `MCP: KadoCMS` | `doc_xj6t357a9h9cs80ujcbun9rv` | `api_key` | `KADOCMS_MCP_TOKEN` (Bearer) |
| `Infra: Shared Postgres (Coolify)` | `doc_pspatmf0vgf0bo7qumz5q2gu` | `database` | `coolify-deploy` shared Postgres |
| `Infra: Shared Redis (Coolify)` | `doc_yy1ajgsive4j1jnmlgdnqkaz` | `database` | `coolify-deploy` shared Redis |
| `Infra: 9router JWT_SECRET` | `doc_ej3ict9cmezmv17v01raynr6` | `api_key` | `coolify-deploy` 9router |
| `Infra: Cloudflare R2 & VPS (Coolify)` | `doc_rbmoj1j5jq2ql0l4h3pvvu23` | `env` | R2 credentials, CF account ID, VPS IP |

> Vault `api_key` values store raw tokens without the `Bearer ` prefix. Always format HTTP auth headers as `Authorization: Bearer <token>`.

---

## Implementing Setup on a New Device

### 1. Prerequisites

Ensure the following CLIs exist on `PATH` before configuring Claude Code or Antigravity:

- `node` / `npx` (for `firebase`, `gcloud`, and `shadcn` stdio MCPs)
- `python3` (used by `claude/statusline.sh`)
- `rtk` (used by the `PreToolUse` Bash hook `rtk hook claude` in `claude/settings.template.json`; if unavailable, remove or disable the hook)
- `boekti` CLI (logged into org `lazlanrafar`)
- Optional for stdio MCPs: `firebase login` and `gcloud auth login`

### 2. Claude Code (`claude-personal`)

1. Add the profile alias to `~/.zshrc` (or `~/.bashrc`):
   ```bash
   alias claude-personal='CLAUDE_CONFIG_DIR="$HOME/.claude-personal" claude'
   ```
2. Run the installer for Claude Personal:
   ```bash
   CLAUDE_CONFIG_DIR="$HOME/.claude-personal" ./install.sh --claude
   ```
   This links `CLAUDE.md`, `statusline.sh`, `ponytail-statusline.sh`, `mods/`, and `skills/*`, and renders `settings.template.json` to `~/.claude-personal/settings.json` with expanded paths.
3. Install Claude Code marketplaces & plugins (matching `claude/settings.template.json`):
   ```bash
   export CLAUDE_CONFIG_DIR="$HOME/.claude-personal"

   # Marketplaces
   claude plugin marketplace add DietrichGebert/ponytail
   claude plugin marketplace add mksglu/context-mode
   claude plugin marketplace add "$CLAUDE_CONFIG_DIR/mods"

   # Plugins
   claude plugin install ponytail@ponytail
   claude plugin install context-mode@context-mode
   claude plugin install typescript-lsp@claude-plugins-official
   claude plugin install pyright-lsp@claude-plugins-official
   claude plugin install rust-analyzer-lsp@claude-plugins-official
   claude plugin install context-pane@boneconsulting-mods
   ```
4. Register all user-scope MCP servers (replace `<...>` placeholders with raw tokens from Boekti Vault):
   ```bash
   export CLAUDE_CONFIG_DIR="$HOME/.claude-personal"

   # HTTP MCPs with Bearer tokens
   claude mcp add --scope user --transport http coolify https://coolify.lazlanrafar.com/mcp \
     --header "Authorization: Bearer <COOLIFY_MCP_TOKEN>"
   claude mcp add --scope user --transport http github https://api.githubcopilot.com/mcp/ \
     --header "Authorization: Bearer <GITHUB_MCP_TOKEN>"
   claude mcp add --scope user --transport http kadocms https://kado.lazlanrafar.com/mcp \
     --header "Authorization: Bearer <KADOCMS_MCP_TOKEN>"

   # HTTP MCPs with browser OAuth (authenticate on first use)
   claude mcp add --scope user --transport http cloudflare https://mcp.cloudflare.com/mcp
   claude mcp add --scope user --transport http hostinger https://mcp.hostinger.com
   claude mcp add --scope user --transport http sentry https://mcp.sentry.dev/mcp

   # Stdio MCPs
   claude mcp add --scope user firebase -- npx -y firebase-tools@latest mcp
   claude mcp add --scope user gcloud -- npx -y @google-cloud/gcloud-mcp
   ```
5. Project-level MCP servers (add inside the respective repo directory when needed; all use OAuth, no static key):
   - `boxling`: `https://api.boxlingcoffee.com/mcp` (and local `http://localhost:3002/mcp`)
   - `oewang`: `https://app.oewang.com/mcp`
   - Boekti per-repo MCP is configured automatically via `boekti init --project <KEY>` (`.mcp.json`).

### 3. Antigravity / Gemini CLI (`~/.gemini/config/`)

1. Run the installer:
   ```bash
   ./install.sh --antigravity
   ```
   This symlinks `plugins/*` into `~/.gemini/config/plugins/`, `skills/*` into `~/.gemini/config/skills/`, `sidecars/*` into `~/.gemini/config/sidecars/`, and creates `~/.gemini/config/mcp_config.json` from `mcp/mcp_config.template.json` if missing.
2. Replace `${BOEKTI_TOKEN}`, `${COOLIFY_MCP_TOKEN}`, `${GITHUB_MCP_TOKEN}`, and `${KADOCMS_MCP_TOKEN}` in `~/.gemini/config/mcp_config.json` using values from Boekti Vault (or export them in the shell environment).
3. Enable the scheduled automation in **Antigravity App**: open the **Automations** tab → find **Dotfiles Ecosystem Watch** under **Paused** → set `repo_dir` to your local `agent-dotfiles` folder → review `agent_permissions` → turn it **On** (and optionally click **Run Now** to verify).

### 4. Other Agents (Codex, OpenCode, Cursor, etc.)

- **Skills**: Every directory under `skills/` and `plugins/*/skills/` follows the standard `SKILL.md` frontmatter format and can be symlinked or copied into any agent's skills directory.
- **MCP**: Use `mcp/mcp_config.template.json` as the canonical server list (`type: http` vs `type: stdio`) and adapt field names (`url` / `serverUrl`, `headers`, `command`, `args`) to the target client's schema.
- **Rules**: Domain rules live in `plugins/*/rules/AGENTS.md` and personal tracker instructions live in `claude/CLAUDE.md`.
