#!/usr/bin/env python3
"""Audit skills, plugins, configs, MCP endpoints, and secret hygiene for agent-dotfiles.

Produces automation/SKILL_AUDIT.md deterministically (no volatile timestamps).
With --strict, exits non-zero if any hard structural error or secret leak is detected.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from _common import (
    AUTOMATION_DIR,
    REPO_ROOT,
    STATE_PATH,
    USER_AGENT,
    WATCHLIST_PATH,
    load_json,
    parse_frontmatter,
    parse_semver,
    scan_text_for_secrets,
    write_text_if_changed,
)

AUDIT_REPORT_PATH = AUTOMATION_DIR / "SKILL_AUDIT.md"

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
FENCE_RE = re.compile(r"^\s*(?:```|~~~)")

STOPWORDS = {
    "a", "an", "and", "any", "are", "as", "at", "based", "be", "by", "can", "code",
    "do", "enforces", "every", "for", "from", "in", "into", "is", "it", "its", "like",
    "make", "modern", "never", "not", "of", "on", "one", "only", "or", "other", "our",
    "personal", "project", "projects", "reviewing", "rules", "set", "skill", "skills",
    "so", "that", "the", "their", "this", "to", "up", "use", "used", "user", "using",
    "when", "whenever", "with", "without", "work", "working", "writing", "you", "your",
}


def est_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4) if text else 0


def discover_skill_files(root: Path = REPO_ROOT) -> list[Path]:
    found: list[Path] = []
    for base in (root / "skills", root / "plugins"):
        if base.exists():
            found.extend(sorted(base.rglob("SKILL.md")))
    return sorted(found)


def strip_fenced_code(text: str) -> list[tuple[int, str]]:
    """Return (1-based line_no, line) outside fenced code blocks."""
    out: list[tuple[int, str]] = []
    in_fence = False
    for idx, line in enumerate(text.splitlines(), start=1):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append((idx, line))
    return out


def check_markdown_links(md_path: Path, root: Path = REPO_ROOT) -> list[str]:
    errors: list[str] = []
    text = md_path.read_text(encoding="utf-8")
    rel = md_path.relative_to(root).as_posix()
    for line_no, line in strip_fenced_code(text):
        # Remove inline code spans so template links inside backticks aren't checked
        scrubbed = re.sub(r"`[^`]*`", "", line)
        for m in LINK_RE.finditer(scrubbed):
            target = m.group(1).strip()
            if not target or target.startswith(("#", "http://", "https://", "mailto:", "file://")):
                continue
            target_no_anchor = target.split("#", 1)[0].split("?", 1)[0].strip()
            if not target_no_anchor:
                continue
            resolved = (md_path.parent / target_no_anchor).resolve()
            if not resolved.exists():
                errors.append(f"{rel}:{line_no}: broken relative link `{target}`")
    return errors


def check_stale_pins(
    watchlist: dict[str, Any],
    state: dict[str, Any],
    root: Path = REPO_ROOT,
) -> list[dict[str, str]]:
    stale: list[dict[str, str]] = []
    minor_gap = int(watchlist.get("thresholds", {}).get("stale_minor_gap", 2))
    state_items = state.get("items", {})

    for item in watchlist.get("items", []):
        latest_raw = state_items.get(item["id"], {}).get("latest_version")
        latest_sv = parse_semver(latest_raw)
        if not latest_raw or not latest_sv:
            continue
        for pin in item.get("pin_patterns", []):
            file_path = root / pin["file"]
            if not file_path.exists():
                continue
            text = file_path.read_text(encoding="utf-8")
            m = re.search(pin["regex"], text)
            if not m:
                continue
            pinned_str = m.group(1)
            pinned_sv = parse_semver(pinned_str) if "." in pinned_str else (int(pinned_str), 0, 0)
            if not pinned_sv:
                continue

            mode = pin.get("compare", "major")
            is_stale = False
            reason = ""
            if mode == "exact" and pinned_sv != latest_sv:
                is_stale = True
                reason = f"exact mismatch ({pinned_str} vs {latest_raw})"
            elif mode == "major" and pinned_sv[0] < latest_sv[0]:
                is_stale = True
                reason = f"major behind ({pinned_str} vs {latest_raw})"
            elif mode == "minor":
                if pinned_sv[0] < latest_sv[0]:
                    is_stale = True
                    reason = f"major behind ({pinned_str} vs {latest_raw})"
                elif pinned_sv[0] == latest_sv[0] and (latest_sv[1] - pinned_sv[1]) >= minor_gap:
                    is_stale = True
                    reason = f"{latest_sv[1] - pinned_sv[1]} minors behind ({pinned_str} vs {latest_raw})"

            if is_stale:
                stale.append(
                    {
                        "tool": item["name"],
                        "file": pin["file"],
                        "label": pin.get("label", item["id"]),
                        "pinned": pinned_str,
                        "latest": latest_raw,
                        "reason": reason,
                    }
                )
    return stale


def check_trigger_overlaps(
    skill_records: list[dict[str, Any]],
    threshold: float,
) -> list[dict[str, Any]]:
    def tokenize(desc: str) -> set[str]:
        words = re.findall(r"[a-z0-9][a-z0-9_-]{2,}", desc.lower())
        return {w for w in words if w not in STOPWORDS}

    tok_map = [(rec["rel_path"], rec["name"], tokenize(rec["description"])) for rec in skill_records]
    overlaps: list[dict[str, Any]] = []
    for i in range(len(tok_map)):
        for j in range(i + 1, len(tok_map)):
            p1, n1, s1 = tok_map[i]
            p2, n2, s2 = tok_map[j]
            if not s1 or not s2:
                continue
            inter = s1 & s2
            union = s1 | s2
            score = len(inter) / len(union)
            if score >= threshold and len(inter) >= 4:
                overlaps.append(
                    {
                        "a": n1,
                        "b": n2,
                        "score": round(score, 2),
                        "shared": sorted(inter)[:8],
                        "paths": (p1, p2),
                    }
                )
    overlaps.sort(key=lambda x: (-x["score"], x["a"], x["b"]))
    return overlaps


def check_mcp_endpoints(mcp_path: Path) -> list[dict[str, str]]:
    if not mcp_path.exists():
        return []
    cfg = load_json(mcp_path)
    servers = cfg.get("mcpServers", {})
    http_targets = [
        (name, spec["url"])
        for name, spec in sorted(servers.items())
        if spec.get("type") == "http" and spec.get("url")
    ]

    def probe(name: str, url: str) -> dict[str, str]:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                return {"name": name, "url": url, "status": "ok", "detail": f"HTTP {resp.status}"}
        except urllib.error.HTTPError as exc:
            # 400/401/403/405/406 means the MCP HTTP endpoint is reachable and enforces auth/POST/Accept.
            if exc.code in (400, 401, 403, 405, 406):
                return {"name": name, "url": url, "status": "ok", "detail": f"HTTP {exc.code} (reachable)"}
            return {"name": name, "url": url, "status": "warn", "detail": f"HTTP {exc.code}"}
        except Exception as exc:
            return {"name": name, "url": url, "status": "warn", "detail": f"{type(exc).__name__}: {exc}"}

    results: list[dict[str, str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(probe, n, u) for n, u in http_targets]
        for fut in futs:
            results.append(fut.result())
    results.sort(key=lambda r: r["name"])
    return results


def scan_repo_secrets(root: Path = REPO_ROOT) -> list[str]:
    findings: list[str] = []
    skip_dirs = {".git", "node_modules", "__pycache__", ".venv"}
    for path in sorted(root.rglob("*")):
        if any(part in skip_dirs for part in path.parts):
            continue
        if not path.is_file():
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw[:4096]:
            continue
        text = raw.decode("utf-8", errors="ignore")
        rel = path.relative_to(root).as_posix()
        findings.extend(scan_text_for_secrets(text, rel))
    return findings


def validate_json_configs(root: Path = REPO_ROOT) -> list[str]:
    errors: list[str] = []
    json_targets: list[Path] = [
        root / "mcp" / "mcp_config.template.json",
        root / "claude" / "settings.template.json",
        root / "automation" / "watchlist.json",
    ]
    if (root / "plugins").exists():
        for plugin_dir in sorted((root / "plugins").iterdir()):
            if not plugin_dir.is_dir():
                continue
            manifest = plugin_dir / "plugin.json"
            if not manifest.exists():
                errors.append(f"plugins/{plugin_dir.name}: missing plugin.json")
                continue
            json_targets.append(manifest)
    if (root / "sidecars").exists():
        for sc_dir in sorted((root / "sidecars").iterdir()):
            if not sc_dir.is_dir():
                continue
            sc_json = sc_dir / "sidecar.json"
            if not sc_json.exists():
                errors.append(f"sidecars/{sc_dir.name}: missing sidecar.json")
                continue
            json_targets.append(sc_json)

    for jp in json_targets:
        if not jp.exists():
            continue
        rel = jp.relative_to(root).as_posix()
        try:
            data = json.loads(jp.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{rel}: invalid JSON ({exc})")
            continue
        if jp.name == "plugin.json" and data.get("name") != jp.parent.name:
            errors.append(f"{rel}: plugin name {data.get('name')!r} != directory {jp.parent.name!r}")
        if jp.name == "sidecar.json":
            if bool(data.get("command")) == bool(data.get("builtin")):
                errors.append(f"{rel}: exactly one of 'command' or 'builtin' must be set")
    return errors


def render_audit_report(
    *,
    skill_records: list[dict[str, Any]],
    thresholds: dict[str, Any],
    hard_errors: list[str],
    secret_findings: list[str],
    stale_pins: list[dict[str, str]],
    overlaps: list[dict[str, Any]],
    mcp_results: list[dict[str, str]],
) -> str:
    max_lines = int(thresholds["skill_max_lines"])
    max_tokens = int(thresholds["skill_max_tokens"])
    max_desc = int(thresholds["description_max_chars"])

    upstream_prefixes = ("plugins/ponytail/", "skills/humanizer/")
    bloated = [
        r
        for r in skill_records
        if not r["rel_path"].startswith(upstream_prefixes)
        and (r["lines"] > max_lines or r["tokens"] > max_tokens)
    ]
    long_desc = [
        r
        for r in skill_records
        if not r["rel_path"].startswith(upstream_prefixes) and r["desc_chars"] > max_desc
    ]
    total_desc_tokens = sum(est_tokens(r["description"]) for r in skill_records)
    mcp_warns = [m for m in mcp_results if m["status"] != "ok"]

    lines: list[str] = [
        "# Skill Efficiency, Lint & Security Audit",
        "",
        "Generated deterministically by `automation/audit_skills.py`.",
        "",
        f"- **Total skills scanned**: {len(skill_records)}",
        f"- **Always-loaded description budget**: ~{total_desc_tokens:,} tokens across all skill descriptions",
        f"- **Hard structural errors**: {len(hard_errors)}",
        f"- **Secret leak findings**: {len(secret_findings)}",
        f"- **Bloat warnings (personal skills)** (`>{max_lines}` lines or `>{max_tokens}` est. tokens): {len(bloated)}",
        f"- **Long description warnings (personal skills)** (`>{max_desc}` chars): {len(long_desc)}",
        f"- **Stale version pins**: {len(stale_pins)}",
        f"- **Trigger overlap warnings**: {len(overlaps)}",
        f"- **MCP endpoint warnings**: {len(mcp_warns)}" + (" (skipped)" if not mcp_results else ""),
        "",
    ]

    lines.append("## 1. Security & Structural Gate (Must Be Zero)")
    lines.append("")
    if not hard_errors and not secret_findings:
        lines.append("PASS — Zero structural errors and zero secret leaks detected.")
    else:
        for err in secret_findings:
            lines.append(f"- **SECRET**: {err}")
        for err in hard_errors:
            lines.append(f"- **ERROR**: {err}")
    lines.append("")

    lines.append("## 2. Stale Version Pins")
    lines.append("")
    if not stale_pins:
        lines.append("_None — all monitored version pins are current._")
    else:
        lines.append("| Tool | File | Pinned | Latest | Reason |")
        lines.append("| --- | --- | --- | --- | --- |")
        for s in stale_pins:
            lines.append(f"| {s['tool']} | `{s['file']}` | `{s['pinned']}` | `{s['latest']}` | {s['reason']} |")
    lines.append("")

    lines.append(f"## 3. Token & Line Budget (Thresholds: <= {max_lines} lines, <= {max_tokens} est. tokens, desc <= {max_desc} chars)")
    lines.append("")
    lines.append("| Skill | Path | Lines | Est. Tokens | Desc Chars | Status |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for rec in sorted(skill_records, key=lambda r: (-r["tokens"], r["rel_path"])):
        flags: list[str] = []
        if rec["lines"] > max_lines:
            flags.append("lines")
        if rec["tokens"] > max_tokens:
            flags.append("tokens")
        if rec["desc_chars"] > max_desc:
            flags.append("desc")
        if flags and rec["rel_path"].startswith(upstream_prefixes):
            status = "INFO (upstream: " + ", ".join(flags) + ")"
        elif flags:
            status = "WARN (" + ", ".join(flags) + ")"
        else:
            status = "OK"
        lines.append(
            f"| `{rec['name']}` | `{rec['rel_path']}` | {rec['lines']} | ~{rec['tokens']} | {rec['desc_chars']} | {status} |"
        )
    lines.append("")

    lines.append("## 4. Trigger / Description Overlap")
    lines.append("")
    if not overlaps:
        lines.append("_None above threshold._")
    else:
        lines.append("| Skill A | Skill B | Jaccard | Shared Keywords |")
        lines.append("| --- | --- | --- | --- |")
        for ov in overlaps:
            shared = ", ".join(f"`{w}`" for w in ov["shared"])
            lines.append(f"| `{ov['a']}` | `{ov['b']}` | {ov['score']:.2f} | {shared} |")
    lines.append("")

    if mcp_results:
        lines.append("## 5. HTTP MCP Endpoint Health")
        lines.append("")
        lines.append("| Server | URL | Status | Detail |")
        lines.append("| --- | --- | --- | --- |")
        for m in mcp_results:
            lines.append(f"| `{m['name']}` | {m['url']} | {m['status'].upper()} | {m['detail']} |")
        lines.append("")

    return "\n".join(lines)


def run_audit(*, skip_mcp_health: bool = False, write_report: bool = True) -> dict[str, Any]:
    watchlist = load_json(WATCHLIST_PATH)
    thresholds = watchlist["thresholds"]
    state = load_json(STATE_PATH, default={"items": {}})

    hard_errors: list[str] = []
    skill_records: list[dict[str, Any]] = []

    for skill_path in discover_skill_files():
        rel = skill_path.relative_to(REPO_ROOT).as_posix()
        text = skill_path.read_text(encoding="utf-8")
        fm, _, fm_errs = parse_frontmatter(text)
        hard_errors.extend(f"{rel}: {e}" for e in fm_errs)

        name = fm.get("name", "").strip()
        desc = fm.get("description", "").strip()
        if not name:
            hard_errors.append(f"{rel}: missing frontmatter 'name'")
        elif name != skill_path.parent.name:
            hard_errors.append(f"{rel}: frontmatter name {name!r} != folder {skill_path.parent.name!r}")
        if not desc:
            hard_errors.append(f"{rel}: missing frontmatter 'description'")

        hard_errors.extend(check_markdown_links(skill_path))
        skill_records.append(
            {
                "name": name or skill_path.parent.name,
                "rel_path": rel,
                "lines": len(text.splitlines()),
                "tokens": est_tokens(text),
                "description": desc,
                "desc_chars": len(desc),
            }
        )

    for top_md in (REPO_ROOT / "AGENTS.md", REPO_ROOT / "README.md"):
        if top_md.exists():
            hard_errors.extend(check_markdown_links(top_md))

    hard_errors.extend(validate_json_configs())
    secret_findings = scan_repo_secrets()
    stale_pins = check_stale_pins(watchlist, state)
    overlaps = check_trigger_overlaps(skill_records, float(thresholds.get("overlap_jaccard_warn", 0.35)))
    mcp_results = [] if skip_mcp_health else check_mcp_endpoints(REPO_ROOT / "mcp" / "mcp_config.template.json")

    report = render_audit_report(
        skill_records=skill_records,
        thresholds=thresholds,
        hard_errors=hard_errors,
        secret_findings=secret_findings,
        stale_pins=stale_pins,
        overlaps=overlaps,
        mcp_results=mcp_results,
    )
    report_changed = write_text_if_changed(AUDIT_REPORT_PATH, report) if write_report else False

    return {
        "skills": len(skill_records),
        "hard_errors": hard_errors,
        "secret_findings": secret_findings,
        "stale_pins": stale_pins,
        "overlaps": overlaps,
        "mcp_warns": [m for m in mcp_results if m["status"] != "ok"],
        "report_changed": report_changed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit skills, lint structure, and scan secrets.")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on structural errors or secret leaks.")
    parser.add_argument("--skip-mcp-health", action="store_true", help="Skip live HTTP MCP endpoint checks.")
    parser.add_argument("--no-write", action="store_true", help="Do not update automation/SKILL_AUDIT.md.")
    args = parser.parse_args()

    res = run_audit(skip_mcp_health=args.skip_mcp_health, write_report=not args.no_write)
    print(
        f"Audit complete: {res['skills']} skills, "
        f"{len(res['hard_errors'])} hard error(s), "
        f"{len(res['secret_findings'])} secret finding(s), "
        f"{len(res['stale_pins'])} stale pin(s), "
        f"{len(res['overlaps'])} overlap warning(s), "
        f"{len(res['mcp_warns'])} MCP warning(s)."
    )
    if args.strict and (res["hard_errors"] or res["secret_findings"]):
        for err in res["secret_findings"]:
            print(f"SECRET: {err}", file=sys.stderr)
        for err in res["hard_errors"]:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
