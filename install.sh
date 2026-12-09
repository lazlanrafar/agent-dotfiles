#!/usr/bin/env bash
# install.sh: install global agent customizations for Claude Code (claude-personal)
# and Antigravity (~/.gemini/config).
#
# Usage:
#   ./install.sh                  # Install both Claude Personal and Antigravity
#   ./install.sh --claude         # Install Claude Personal only
#   ./install.sh --antigravity    # Install Antigravity (~/.gemini/config) only
#   ./install.sh --force          # Overwrite existing rendered configs (backs up first)
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLAUDE_DIR="${CLAUDE_CONFIG_DIR:-${HOME}/.claude-personal}"
GEMINI_DIR="${HOME}/.gemini/config"

DO_CLAUDE=false
DO_ANTIGRAVITY=false
FORCE=false

for arg in "$@"; do
  case "$arg" in
    --claude) DO_CLAUDE=true ;;
    --antigravity|--gemini) DO_ANTIGRAVITY=true ;;
    --all) DO_CLAUDE=true; DO_ANTIGRAVITY=true ;;
    --force) FORCE=true ;;
    -h|--help)
      sed -n '2,10p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

if ! $DO_CLAUDE && ! $DO_ANTIGRAVITY; then
  DO_CLAUDE=true
  DO_ANTIGRAVITY=true
fi

link_item() {
  local src="$1"
  local dest="$2"
  local label="$3"

  if [ -L "$dest" ]; then
    local current
    current="$(readlink "$dest")"
    if [ "$current" = "$src" ]; then
      echo "  [OK] ${label} already symlinked"
      return
    fi
    ln -sfn "$src" "$dest"
    echo "  [RELINKED] ${label} -> ${src}"
  elif [ -e "$dest" ]; then
    if $FORCE; then
      mv "$dest" "${dest}.bak.$(date +%Y%m%d%H%M%S)"
      ln -s "$src" "$dest"
      echo "  [BACKUP+LINKED] ${label} -> ${src}"
    else
      echo "  [SKIP] ${label} exists as regular file/dir (use --force to backup and replace)"
    fi
  else
    ln -s "$src" "$dest"
    echo "  [LINKED] ${label} -> ${src}"
  fi
}

install_antigravity() {
  echo "==> Installing Antigravity config into ${GEMINI_DIR}..."
  mkdir -p "${GEMINI_DIR}/plugins" "${GEMINI_DIR}/skills" "${GEMINI_DIR}/sidecars"

  for plugin_path in "${REPO_DIR}"/plugins/*; do
    [ -d "$plugin_path" ] || continue
    local name
    name="$(basename "$plugin_path")"
    link_item "$plugin_path" "${GEMINI_DIR}/plugins/${name}" "plugin/${name}"
  done

  for skill_path in "${REPO_DIR}"/skills/*; do
    [ -d "$skill_path" ] || continue
    local name
    name="$(basename "$skill_path")"
    link_item "$skill_path" "${GEMINI_DIR}/skills/${name}" "skill/${name}"
  done

  for sidecar_path in "${REPO_DIR}"/sidecars/*; do
    [ -d "$sidecar_path" ] || continue
    local name
    name="$(basename "$sidecar_path")"
    link_item "$sidecar_path" "${GEMINI_DIR}/sidecars/${name}" "sidecar/${name}"
  done

  local mcp_dest="${GEMINI_DIR}/mcp_config.json"
  if [ ! -f "$mcp_dest" ] || $FORCE; then
    [ -f "$mcp_dest" ] && cp "$mcp_dest" "${mcp_dest}.bak.$(date +%Y%m%d%H%M%S)"
    cp "${REPO_DIR}/mcp/mcp_config.template.json" "$mcp_dest"
    echo "  [CREATED] ${mcp_dest} from template (populate tokens from Boekti Vault)"
  else
    echo "  [OK] ${mcp_dest} already exists"
  fi
}

install_claude() {
  echo "==> Installing Claude Personal config into ${CLAUDE_DIR}..."
  mkdir -p "${CLAUDE_DIR}/skills"

  link_item "${REPO_DIR}/claude/CLAUDE.md" "${CLAUDE_DIR}/CLAUDE.md" "CLAUDE.md"
  link_item "${REPO_DIR}/claude/statusline.sh" "${CLAUDE_DIR}/statusline.sh" "statusline.sh"
  link_item "${REPO_DIR}/claude/ponytail-statusline.sh" "${CLAUDE_DIR}/ponytail-statusline.sh" "ponytail-statusline.sh"
  link_item "${REPO_DIR}/claude/mods" "${CLAUDE_DIR}/mods" "mods"

  for skill_path in "${REPO_DIR}"/skills/*; do
    [ -d "$skill_path" ] || continue
    local name
    name="$(basename "$skill_path")"
    link_item "$skill_path" "${CLAUDE_DIR}/skills/${name}" "skill/${name}"
  done

  local settings_dest="${CLAUDE_DIR}/settings.json"
  if [ ! -f "$settings_dest" ] || $FORCE; then
    [ -f "$settings_dest" ] && cp "$settings_dest" "${settings_dest}.bak.$(date +%Y%m%d%H%M%S)"
    sed "s|{{CLAUDE_CONFIG_DIR}}|${CLAUDE_DIR}|g" \
      "${REPO_DIR}/claude/settings.template.json" > "$settings_dest"
    echo "  [RENDERED] ${settings_dest} (CLAUDE_CONFIG_DIR=${CLAUDE_DIR})"
  else
    echo "  [OK] ${settings_dest} already exists (use --force to re-render)"
  fi

  echo "  Note: Run MCP registration & plugin install steps from AGENTS.md to finish Claude setup."
}

$DO_ANTIGRAVITY && install_antigravity
$DO_CLAUDE && install_claude

echo "==> Installation complete."
