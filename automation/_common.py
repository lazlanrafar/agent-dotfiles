"""Shared stdlib-only helpers for agent-dotfiles automation scripts."""

from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
AUTOMATION_DIR = REPO_ROOT / "automation"
WATCHLIST_PATH = AUTOMATION_DIR / "watchlist.json"
STATE_PATH = AUTOMATION_DIR / "state.json"

USER_AGENT = "agent-dotfiles-automation/1.0 (+https://github.com/lazlanrafar/agent-dotfiles)"

_GH_TOKEN_CACHE: str | None = None
_GH_TOKEN_CHECKED = False

SEMVER_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")

# Patterns indicating real leaked secrets (placeholders like ${VAR} or <TOKEN> are excluded).
SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("GitHub classic PAT", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("GitHub fine-grained PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("OpenAI API key", re.compile(r"\bsk-(?:proj|live|test)-[A-Za-z0-9_-]{20,}\b")),
    ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Private key header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    (
        "Hardcoded Bearer token",
        re.compile(r"Authorization[\"']?\s*[:=]\s*[\"']?Bearer\s+(?!\$\{|<)[A-Za-z0-9._~+/=-]{20,}"),
    ),
]


def get_github_token() -> str | None:
    """Return GitHub token from env or authenticated gh CLI, cached per process."""
    global _GH_TOKEN_CACHE, _GH_TOKEN_CHECKED
    if _GH_TOKEN_CHECKED:
        return _GH_TOKEN_CACHE
    _GH_TOKEN_CHECKED = True

    for env_key in ("GITHUB_TOKEN", "GH_TOKEN"):
        val = os.environ.get(env_key, "").strip()
        if val:
            _GH_TOKEN_CACHE = val
            return _GH_TOKEN_CACHE

    try:
        proc = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            _GH_TOKEN_CACHE = proc.stdout.strip()
    except (FileNotFoundError, subprocess.SubprocessError):
        pass
    return _GH_TOKEN_CACHE


def http_get_text(url: str, *, github: bool = False, timeout: int = 12) -> str:
    headers = {"User-Agent": USER_AGENT}
    if github:
        headers["Accept"] = "application/vnd.github+json"
        token = get_github_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def http_get_json(url: str, *, github: bool = False, timeout: int = 12) -> Any:
    return json.loads(http_get_text(url, github=github, timeout=timeout))


def parse_semver(raw: str | None) -> tuple[int, int, int] | None:
    """Extract (major, minor, patch) tuple from a tag or version string."""
    if not raw:
        return None
    m = SEMVER_RE.search(raw)
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))


def normalize_version(raw: str) -> str:
    """Return clean dotted semver string if parseable, else stripped raw string."""
    parsed = parse_semver(raw)
    if parsed is None:
        return raw.strip()
    return f"{parsed[0]}.{parsed[1]}.{parsed[2]}"


def version_change_kind(old: str | None, new: str | None) -> str:
    """Classify version change as 'initial', 'major', 'minor', 'patch', 'changed', or 'none'."""
    if not new:
        return "none"
    if not old:
        return "initial"
    if old == new:
        return "none"
    p_old = parse_semver(old)
    p_new = parse_semver(new)
    if not p_old or not p_new:
        return "changed" if old != new else "none"
    if p_new <= p_old:
        return "none"
    if p_new[0] > p_old[0]:
        return "major"
    if p_new[1] > p_old[1]:
        return "minor"
    if p_new[2] > p_old[2]:
        return "patch"
    return "none"


def is_noteworthy_change(old: str | None, new: str | None, policy: str) -> bool:
    """Determine if a version delta should be surfaced under policy ('all' or 'minor_major')."""
    kind = version_change_kind(old, new)
    if kind in ("none", "initial"):
        return False
    if policy == "minor_major":
        return kind in ("major", "minor", "changed")
    return True


def parse_frontmatter(text: str) -> tuple[dict[str, str], str, list[str]]:
    """Minimal stdlib YAML frontmatter parser for SKILL.md files.

    Returns (fields_dict, body_text, errors). Supports single-line values and
    folded/literal block scalars (>, >-, |, |-).
    """
    errors: list[str] = []
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text, ["Missing opening YAML frontmatter delimiter '---'"]

    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return {}, text, ["Missing closing YAML frontmatter delimiter '---'"]

    fm_lines = lines[1:end_idx]
    body = "\n".join(lines[end_idx + 1 :])
    fields: dict[str, str] = {}
    i = 0
    while i < len(fm_lines):
        line = fm_lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        if line[0].isspace():
            # Nested mapping line (e.g., metadata:\n  version: "4.0.0")
            i += 1
            continue
        if ":" not in line:
            errors.append(f"Invalid frontmatter line {i + 2}: {line!r}")
            i += 1
            continue
        key, rest = line.split(":", 1)
        key = key.strip()
        val = rest.strip()
        if val in (">", ">-", "|", "|-"):
            block_lines: list[str] = []
            i += 1
            while i < len(fm_lines) and (fm_lines[i].startswith(" ") or fm_lines[i].startswith("\t") or not fm_lines[i].strip()):
                block_lines.append(fm_lines[i].strip())
                i += 1
            sep = " " if val.startswith(">") else "\n"
            fields[key] = sep.join(part for part in block_lines if part).strip()
            continue
        if val == "":
            # Nested YAML mapping (e.g. metadata:) - collect raw indented block
            sub_lines: list[str] = []
            i += 1
            while i < len(fm_lines) and (fm_lines[i].startswith(" ") or fm_lines[i].startswith("\t")):
                sub_lines.append(fm_lines[i].strip())
                i += 1
            fields[key] = "\n".join(sub_lines)
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        fields[key] = val
        i += 1

    return fields, body, errors


def scan_text_for_secrets(text: str, rel_path: str) -> list[str]:
    """Return list of human-readable secret leak findings (never echoing the full secret)."""
    findings: list[str] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                findings.append(f"{rel_path}:{line_no}: possible {label}")
    return findings


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json_if_changed(path: Path, data: Any) -> bool:
    rendered = json.dumps(data, indent=2, sort_keys=True) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == rendered:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(rendered, encoding="utf-8")
    return True


def write_text_if_changed(path: Path, content: str) -> bool:
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True
