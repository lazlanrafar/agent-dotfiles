#!/usr/bin/env python3
"""Safely sync 1:1 upstream skill/plugin mirrors (ponytail and humanizer).

Validates every downloaded file (non-empty, valid YAML frontmatter with name and
description, zero secret leaks) in a temporary staging directory before touching
the working tree.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any

from _common import (
    REPO_ROOT,
    http_get_json,
    http_get_text,
    load_json,
    normalize_version,
    parse_frontmatter,
    scan_text_for_secrets,
)


def _fetch_raw(repo: str, ref: str, file_path: str) -> str:
    quoted_ref = urllib.parse.quote(ref, safe="")
    quoted_path = urllib.parse.quote(file_path, safe="/")
    url = f"https://raw.githubusercontent.com/{repo}/{quoted_ref}/{quoted_path}"
    return http_get_text(url)


def _validate_skill_md(content: str, label: str) -> list[str]:
    errs: list[str] = []
    if not content.strip():
        return [f"{label}: file is empty"]
    fm, body, fm_errs = parse_frontmatter(content)
    errs.extend(f"{label}: {e}" for e in fm_errs)
    if not fm.get("name"):
        errs.append(f"{label}: missing frontmatter 'name'")
    if not fm.get("description"):
        errs.append(f"{label}: missing frontmatter 'description'")
    if not body.strip():
        errs.append(f"{label}: empty markdown body")
    errs.extend(scan_text_for_secrets(content, label))
    return errs


def sync_ponytail(*, check_only: bool) -> dict[str, Any]:
    repo = "DietrichGebert/ponytail"
    target_dir = REPO_ROOT / "plugins" / "ponytail"
    plugin_json_path = target_dir / "plugin.json"
    local_manifest = load_json(plugin_json_path)
    local_ver = str(local_manifest.get("version", ""))

    rel = http_get_json(f"https://api.github.com/repos/{repo}/releases/latest", github=True)
    tag = str(rel["tag_name"])
    upstream_ver = normalize_version(tag)

    if local_ver == upstream_ver:
        return {"id": "ponytail", "status": "up_to_date", "version": upstream_ver}

    tree = http_get_json(
        f"https://api.github.com/repos/{repo}/git/trees/{urllib.parse.quote(tag, safe='')}?recursive=1",
        github=True,
    )
    skill_paths = sorted(
        entry["path"]
        for entry in tree.get("tree", [])
        if entry.get("type") == "blob"
        and entry["path"].startswith("skills/")
        and entry["path"].endswith("/SKILL.md")
    )
    if not skill_paths:
        raise RuntimeError(f"ponytail@{tag}: no skills/*/SKILL.md files found upstream")

    if check_only:
        return {
            "id": "ponytail",
            "status": "update_available",
            "from": local_ver,
            "to": upstream_ver,
            "files": len(skill_paths) + 1,
        }

    with tempfile.TemporaryDirectory(prefix="sync-ponytail-") as tmp:
        stage = Path(tmp)
        validation_errors: list[str] = []

        agents_md = _fetch_raw(repo, tag, "AGENTS.md")
        if not agents_md.strip():
            validation_errors.append("ponytail AGENTS.md is empty")
        validation_errors.extend(scan_text_for_secrets(agents_md, "ponytail/rules/AGENTS.md"))
        (stage / "rules").mkdir(parents=True, exist_ok=True)
        (stage / "rules" / "AGENTS.md").write_text(agents_md, encoding="utf-8")

        for sp in skill_paths:
            content = _fetch_raw(repo, tag, sp)
            validation_errors.extend(_validate_skill_md(content, f"ponytail/{sp}"))
            dest = stage / sp
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")

        if validation_errors:
            raise RuntimeError("ponytail validation failed:\n  " + "\n  ".join(validation_errors))

        # Apply atomically per directory
        (target_dir / "rules").mkdir(parents=True, exist_ok=True)
        shutil.copy2(stage / "rules" / "AGENTS.md", target_dir / "rules" / "AGENTS.md")

        target_skills = target_dir / "skills"
        if target_skills.exists():
            shutil.rmtree(target_skills)
        shutil.copytree(stage / "skills", target_skills)

        local_manifest["version"] = upstream_ver
        plugin_json_path.write_text(json.dumps(local_manifest, indent=2) + "\n", encoding="utf-8")

    return {"id": "ponytail", "status": "synced", "from": local_ver, "to": upstream_ver}


def sync_humanizer(*, check_only: bool) -> dict[str, Any]:
    repo = "blader/humanizer"
    target_dir = REPO_ROOT / "skills" / "humanizer"
    skill_path = target_dir / "SKILL.md"
    local_text = skill_path.read_text(encoding="utf-8")
    fm, _, _ = parse_frontmatter(local_text)
    local_ver = normalize_version(fm.get("metadata", ""))

    rel = http_get_json(f"https://api.github.com/repos/{repo}/releases/latest", github=True)
    tag = str(rel["tag_name"])
    upstream_ver = normalize_version(tag)

    if local_ver == upstream_ver:
        return {"id": "humanizer", "status": "up_to_date", "version": upstream_ver}

    if check_only:
        return {"id": "humanizer", "status": "update_available", "from": local_ver, "to": upstream_ver}

    with tempfile.TemporaryDirectory(prefix="sync-humanizer-") as tmp:
        stage = Path(tmp)
        skill_md = _fetch_raw(repo, tag, "SKILL.md")
        license_txt = _fetch_raw(repo, tag, "LICENSE")

        validation_errors = _validate_skill_md(skill_md, "humanizer/SKILL.md")
        if not license_txt.strip():
            validation_errors.append("humanizer/LICENSE is empty")
        validation_errors.extend(scan_text_for_secrets(license_txt, "humanizer/LICENSE"))
        if validation_errors:
            raise RuntimeError("humanizer validation failed:\n  " + "\n  ".join(validation_errors))

        (stage / "SKILL.md").write_text(skill_md, encoding="utf-8")
        (stage / "LICENSE").write_text(license_txt, encoding="utf-8")

        target_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(stage / "SKILL.md", target_dir / "SKILL.md")
        shutil.copy2(stage / "LICENSE", target_dir / "LICENSE")

    return {"id": "humanizer", "status": "synced", "from": local_ver, "to": upstream_ver}


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync 1:1 upstream skill/plugin mirrors.")
    parser.add_argument("--check", action="store_true", help="Check for mirror updates without modifying files.")
    args = parser.parse_args()

    exit_code = 0
    for fn in (sync_ponytail, sync_humanizer):
        try:
            res = fn(check_only=args.check)
            print(json.dumps(res))
        except Exception as exc:
            print(f"ERROR syncing {fn.__name__}: {exc}", file=sys.stderr)
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
