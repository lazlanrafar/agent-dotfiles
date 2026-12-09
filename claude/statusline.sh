#!/bin/bash
# Claude Code status line: config label + ponytail tag + model + context usage + 5h/7d rate limit bars + cost.
# Reads the status JSON on stdin, passes it through to the ponytail status
# script, then appends the model/usage fields.

in=$(cat)

CONFIG_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude-personal}"
TAG_SL="$CONFIG_DIR/ponytail-statusline.sh"

tags=""
[ -f "$TAG_SL" ] && tags=$(printf '%s' "$in" | bash "$TAG_SL" 2>/dev/null)

# Which Claude config this is, shown before the ponytail tag.
LABEL=$'\033[1;38;5;176m[LATOE]\033[0m'
tags="$LABEL${tags:+ $tags}"

printf '%s' "$in" | TAGS="$tags" python3 -c '
import json, os, sys, time

DIM = "\033[2m"; RESET = "\033[0m"; CYAN = "\033[38;5;110m"
GREEN = "\033[38;5;108m"; YELLOW = "\033[38;5;179m"; RED = "\033[38;5;174m"
BLOCK = "\u25b0"; EMPTY = "\u25b1"

try:
    d = json.load(sys.stdin)
except Exception:
    d = {}

def color(pct):
    return RED if pct >= 85 else YELLOW if pct >= 60 else GREEN

def short(n):
    if n >= 1_000_000:
        return f"{n/1_000_000:g}M"
    return f"{n/1000:.0f}k" if n >= 1000 else str(n)

def countdown(ts):
    left = int(ts - time.time())
    if left <= 0:
        return "now"
    h, m = divmod(left // 60, 60)
    if h >= 24:
        return f"{h // 24}d{h % 24}h"
    return f"{h}h{m:02d}m" if h else f"{m}m"

def bar(pct, cells=6):
    filled = min(cells, max(1, round(cells * pct / 100)) if pct else 0)
    return f"{color(pct)}{BLOCK * filled}{DIM}{EMPTY * (cells - filled)}{RESET}"

parts = [os.environ.get("TAGS", "").strip()]

model = (d.get("model") or {}).get("display_name")
if model:
    seg = f"{CYAN}{model}{RESET}"
    effort = (d.get("effort") or {}).get("level")
    if effort:
        seg += f"{DIM} {effort}{RESET}"
    parts.append(seg)

cw = d.get("context_window") or {}
size = cw.get("context_window_size")
cu = cw.get("current_usage") or {}
used = cu.get("input_tokens", 0) + cu.get("cache_creation_input_tokens", 0) + cu.get("cache_read_input_tokens", 0)
if size and used:
    pct = cw.get("used_percentage", round(100 * used / size))
    parts.append(f"{color(pct)}{short(used)}/{short(size)} ({pct}%){RESET}")

rl = d.get("rate_limits") or {}
for key, label in (("five_hour", "5h"), ("seven_day", "7d")):
    w = rl.get(key)
    if not w:
        # No limit data yet (fresh session, before the first API response).
        parts.append(f"{DIM}{label} {EMPTY * 6} --{RESET}")
        continue
    pct = w.get("used_percentage", 0)
    seg = f"{DIM}{label}{RESET} {bar(pct)} {color(pct)}{pct}%{RESET}"
    ra = w.get("resets_at")
    if ra:
        seg += f" {DIM}{countdown(ra)}{RESET}"
    parts.append(seg)

cost = (d.get("cost") or {}).get("total_cost_usd")
if cost:
    parts.append(f"{DIM}${cost:.2f}{RESET}")

print(f" {DIM}|{RESET} ".join(p for p in parts if p))
'
