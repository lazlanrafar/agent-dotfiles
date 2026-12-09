#!/usr/bin/env python3
"""Fetch latest stable versions across all tracked tools and write ECOSYSTEM_REPORT.md.

Zero external dependencies (Python 3 stdlib only). Safe for unattended Antigravity
Automations: transient fetch errors preserve previously known state, and unchanged
runs produce zero git diff.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import re
import sys
import urllib.parse
from pathlib import Path
from typing import Any

from _common import (
    AUTOMATION_DIR,
    STATE_PATH,
    WATCHLIST_PATH,
    http_get_json,
    http_get_text,
    is_noteworthy_change,
    load_json,
    normalize_version,
    parse_semver,
    save_json_if_changed,
    version_change_kind,
    write_text_if_changed,
)

REPORT_PATH = AUTOMATION_DIR / "ECOSYSTEM_REPORT.md"


def _summarize_body(body: str | None, max_lines: int = 4, max_chars: int = 320) -> str:
    if not body:
        return ""
    picked: list[str] = []
    for raw in body.splitlines():
        line = raw.strip()
        if not line or line.startswith("<!--") or line.startswith("![") or line.startswith("---"):
            continue
        # Strip noisy markdown headings like "## What's Changed"
        if line.lower() in ("## what's changed", "### what's changed", "## changelog"):
            continue
        clean = re.sub(r"\s+", " ", line)
        picked.append(clean)
        if len(picked) >= max_lines:
            break
    summary = " | ".join(picked)
    if len(summary) > max_chars:
        summary = summary[: max_chars - 1].rstrip() + "…"
    return summary


def fetch_item(item: dict[str, Any]) -> dict[str, Any]:
    source = item["source"]
    try:
        if source == "github_release":
            repo = item["repo"]
            data = http_get_json(f"https://api.github.com/repos/{repo}/releases/latest", github=True)
            tag = str(data.get("tag_name") or "").strip()
            return {
                "version": normalize_version(tag),
                "raw_tag": tag,
                "published_at": str(data.get("published_at") or "")[:10],
                "url": data.get("html_url") or f"https://github.com/{repo}/releases",
                "highlights": _summarize_body(data.get("body")),
            }

        if source == "github_tags":
            repo = item["repo"]
            tag_re = re.compile(item.get("tag_regex", r"^v?(\d+\.\d+\.\d+)$"))
            tags = http_get_json(f"https://api.github.com/repos/{repo}/tags?per_page=100", github=True)
            best: tuple[tuple[int, int, int], str] | None = None
            for entry in tags:
                name = str(entry.get("name") or "")
                m = tag_re.match(name)
                if not m:
                    continue
                sv = parse_semver(m.group(1))
                if sv and (best is None or sv > best[0]):
                    best = (sv, name)
            if not best:
                raise RuntimeError(f"No matching tags found for {repo}")
            ver = f"{best[0][0]}.{best[0][1]}.{best[0][2]}"
            return {
                "version": ver,
                "raw_tag": best[1],
                "published_at": "",
                "url": f"https://github.com/{repo}/releases/tag/{best[1]}",
                "highlights": "",
            }

        if source == "npm":
            pkg = item["package"]
            encoded = urllib.parse.quote(pkg, safe="")
            data = http_get_json(f"https://registry.npmjs.org/{encoded}/latest")
            ver = str(data.get("version") or "").strip()
            repo = item.get("repo")
            url = f"https://github.com/{repo}/releases" if repo else f"https://www.npmjs.com/package/{pkg}"
            return {
                "version": normalize_version(ver),
                "raw_tag": ver,
                "published_at": "",
                "url": url,
                "highlights": "",
            }

        if source == "pypi":
            pkg = item["package"]
            data = http_get_json(f"https://pypi.org/pypi/{pkg}/json")
            info = data.get("info", {})
            ver = str(info.get("version") or "").strip()
            releases = data.get("releases", {}).get(ver, [])
            pub = str(releases[0].get("upload_time_iso_8601") or "")[:10] if releases else ""
            return {
                "version": normalize_version(ver),
                "raw_tag": ver,
                "published_at": pub,
                "url": f"https://pypi.org/project/{pkg}/{ver}/",
                "highlights": "",
            }

        if source == "crates_io":
            pkg = item["package"]
            data = http_get_json(f"https://crates.io/api/v1/crates/{pkg}")
            crate = data.get("crate", {})
            ver = str(crate.get("max_stable_version") or crate.get("newest_version") or "").strip()
            pub = str(crate.get("updated_at") or "")[:10]
            repo_url = crate.get("repository") or f"https://crates.io/crates/{pkg}"
            return {
                "version": normalize_version(ver),
                "raw_tag": ver,
                "published_at": pub,
                "url": repo_url,
                "highlights": "",
            }

        if source == "pub_dev":
            pkg = item["package"]
            data = http_get_json(f"https://pub.dev/api/packages/{pkg}")
            latest = data.get("latest", {})
            ver = str(latest.get("version") or "").strip()
            pub = str(latest.get("published") or "")[:10]
            return {
                "version": normalize_version(ver),
                "raw_tag": ver,
                "published_at": pub,
                "url": f"https://pub.dev/packages/{pkg}/changelog",
                "highlights": "",
            }

        if source == "go_dl":
            releases = http_get_json("https://go.dev/dl/?mode=json")
            stable = [r for r in releases if r.get("stable")]
            if not stable:
                raise RuntimeError("No stable Go releases returned")
            tag = str(stable[0].get("version") or "")
            return {
                "version": normalize_version(tag),
                "raw_tag": tag,
                "published_at": "",
                "url": f"https://go.dev/doc/devel/release#{tag}",
                "highlights": "",
            }

        if source == "flutter_stable":
            data = http_get_json(
                "https://storage.googleapis.com/flutter_infra_release/releases/releases_linux.json"
            )
            stable_hash = data["current_release"]["stable"]
            rel = next(r for r in data["releases"] if r["hash"] == stable_hash)
            ver = str(rel["version"])
            return {
                "version": normalize_version(ver),
                "raw_tag": ver,
                "published_at": str(rel.get("release_date") or "")[:10],
                "url": "https://docs.flutter.dev/release/release-notes",
                "highlights": "",
            }

        if source == "antigravity_changelog":
            text = http_get_text(item["url"])
            in_app = False
            ver = ""
            headline = ""
            for line in text.splitlines():
                if line.startswith("## "):
                    if in_app:
                        break
                    in_app = "Antigravity App" in line
                    continue
                if not in_app:
                    continue
                if not ver:
                    m = re.search(r"v(\d+\.\d+\.\d+)", line)
                    if m:
                        ver = m.group(1)
                        continue
                elif line.startswith("### ") and not headline:
                    headline = line.removeprefix("### ").strip()
                    break
            if not ver:
                raise RuntimeError("Could not parse Antigravity App version from changelog")
            return {
                "version": ver,
                "raw_tag": f"v{ver}",
                "published_at": "",
                "url": "https://antigravity.google/docs/changelog",
                "highlights": headline,
            }

        raise RuntimeError(f"Unsupported source type: {source}")
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def render_report(items: list[dict[str, Any]], state: dict[str, Any]) -> str:
    pending: list[tuple[dict[str, Any], dict[str, Any]]] = []
    errors: list[tuple[dict[str, Any], str]] = []
    by_layer: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {
        "agent_tools": [],
        "tech_stack": [],
        "mcp_packages": [],
    }

    for item in items:
        entry = state.get("items", {}).get(item["id"], {})
        by_layer.setdefault(item["layer"], []).append((item, entry))
        if entry.get("last_error"):
            errors.append((item, entry["last_error"]))
        if entry.get("pending_update"):
            pending.append((item, entry))

    lines: list[str] = [
        "# Ecosystem Watch Report",
        "",
        "Generated deterministically by `automation/watch_ecosystem.py`. "
        "State is stored in `automation/state.json` (unchanged runs create zero git diff).",
        "",
        f"- **Tracked items**: {len(items)}",
        f"- **Pending noteworthy updates**: {len(pending)}",
        f"- **Fetch errors**: {len(errors)}",
        "",
    ]

    lines.append("## Pending Noteworthy Updates")
    lines.append("")
    if not pending:
        lines.append("_None — all tracked tools match their last reviewed baseline._")
        lines.append("")
    else:
        lines.append("| Tool | Layer | Reviewed | Latest | Change | Affected Files | Release |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for item, entry in pending:
            reviewed = entry.get("reviewed_version") or "—"
            latest = entry.get("latest_version") or "—"
            kind = version_change_kind(reviewed, latest)
            files = ", ".join(f"`{f}`" for f in item.get("skill_files", [])) or "—"
            url = entry.get("url") or ""
            link = f"[notes]({url})" if url else "—"
            lines.append(
                f"| **{item['name']}** (`{item['id']}`) | `{item['layer']}` | `{reviewed}` | `{latest}` | `{kind}` | {files} | {link} |"
            )
        lines.append("")
        for item, entry in pending:
            if entry.get("highlights"):
                lines.append(f"- **{item['name']} `{entry.get('latest_version')}`**: {entry['highlights']}")
        lines.append("")

    layer_titles = [
        ("agent_tools", "Agent Tools, Plugins & Upstream Skills (all stable releases)"),
        ("tech_stack", "Tech Stack & Frameworks (Minor / Major releases)"),
        ("mcp_packages", "MCP Packages (Minor / Major releases)"),
    ]
    for layer_key, title in layer_titles:
        lines.append(f"## {title}")
        lines.append("")
        lines.append("| Tool | Policy | Latest | Reviewed | Published | Auto-Sync | Release |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for item, entry in by_layer.get(layer_key, []):
            latest = entry.get("latest_version") or "unknown"
            reviewed = entry.get("reviewed_version") or "—"
            pub = entry.get("published_at") or "—"
            sync = "yes" if item.get("auto_sync") else "no"
            url = entry.get("url") or ""
            link = f"[link]({url})" if url else "—"
            status = " ⚠️" if entry.get("pending_update") else ""
            lines.append(
                f"| {item['name']}{status} | `{item['release_policy']}` | `{latest}` | `{reviewed}` | {pub} | {sync} | {link} |"
            )
        lines.append("")

    if errors:
        lines.append("## Fetch Warnings")
        lines.append("")
        for item, err in errors:
            lines.append(f"- `{item['id']}` ({item['name']}): `{err}`")
        lines.append("")

    return "\n".join(lines)


def ack_items(state: dict[str, Any], ids: list[str], ack_all: bool) -> int:
    changed = 0
    for item_id, entry in state.get("items", {}).items():
        if ack_all or item_id in ids:
            latest = entry.get("latest_version")
            if latest and (entry.get("reviewed_version") != latest or entry.get("pending_update")):
                entry["reviewed_version"] = latest
                entry["pending_update"] = False
                changed += 1
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description="Check ecosystem versions for agent-dotfiles.")
    parser.add_argument("--ack", nargs="*", default=[], help="Mark item IDs as reviewed at current latest version.")
    parser.add_argument("--ack-all", action="store_true", help="Mark all items as reviewed at current latest version.")
    parser.add_argument("--offline", action="store_true", help="Skip network fetches and only re-render report.")
    args = parser.parse_args()

    watchlist = load_json(WATCHLIST_PATH)
    items: list[dict[str, Any]] = watchlist["items"]
    state: dict[str, Any] = load_json(STATE_PATH, default={"items": {}})
    state.setdefault("items", {})

    if args.ack or args.ack_all:
        count = ack_items(state, args.ack, args.ack_all)
        save_json_if_changed(STATE_PATH, state)
        write_text_if_changed(REPORT_PATH, render_report(items, state))
        print(f"Acknowledged {count} item(s).")
        return 0

    results: dict[str, dict[str, Any]] = {}
    if not args.offline:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            fut_map = {pool.submit(fetch_item, item): item for item in items}
            for fut in concurrent.futures.as_completed(fut_map):
                item = fut_map[fut]
                results[item["id"]] = fut.result()

    noteworthy_count = 0
    error_count = 0
    for item in items:
        item_id = item["id"]
        prev = state["items"].get(item_id, {})
        fetched = results.get(item_id)
        if not fetched:
            continue
        if "error" in fetched:
            prev["last_error"] = fetched["error"]
            state["items"][item_id] = prev
            error_count += 1
            continue

        new_ver = fetched["version"]
        reviewed_ver = prev.get("reviewed_version")
        if not reviewed_ver:
            # First-time seed: baseline equals current version so initial seed isn't noisy;
            # stale skill pins are caught independently by audit_skills.py.
            reviewed_ver = new_ver

        pending = is_noteworthy_change(reviewed_ver, new_ver, item["release_policy"])
        if pending:
            noteworthy_count += 1

        entry: dict[str, Any] = {
            "latest_version": new_ver,
            "raw_tag": fetched.get("raw_tag", new_ver),
            "reviewed_version": reviewed_ver,
            "pending_update": pending,
            "published_at": fetched.get("published_at") or prev.get("published_at", ""),
            "url": fetched.get("url") or prev.get("url", ""),
        }
        if fetched.get("highlights"):
            entry["highlights"] = fetched["highlights"]
        elif prev.get("highlights") and prev.get("latest_version") == new_ver:
            entry["highlights"] = prev["highlights"]
        state["items"][item_id] = entry

    # Drop removed watchlist IDs from state
    valid_ids = {item["id"] for item in items}
    for old_id in list(state["items"].keys()):
        if old_id not in valid_ids:
            del state["items"][old_id]

    state_changed = save_json_if_changed(STATE_PATH, state)
    report_changed = write_text_if_changed(REPORT_PATH, render_report(items, state))
    print(
        f"Ecosystem watch complete: {len(items)} tracked, "
        f"{noteworthy_count} pending update(s), {error_count} fetch error(s) "
        f"(state_changed={state_changed}, report_changed={report_changed})."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
