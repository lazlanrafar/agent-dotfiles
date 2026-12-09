#!/usr/bin/env python3
"""Run the full deterministic automation pipeline for agent-dotfiles.

Steps:
1. watch_ecosystem.py  — fetch latest versions and update ECOSYSTEM_REPORT.md
2. sync_upstream.py    — sync validated 1:1 upstream mirrors (ponytail, humanizer)
3. audit_skills.py     — audit token budgets, stale pins, lint, overlaps, MCP health, secrets
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _run(script: str, extra: list[str] | None = None) -> int:
    cmd = [sys.executable, str(HERE / script), *(extra or [])]
    print(f"==> Running {script} {' '.join(extra or [])}".strip())
    proc = subprocess.run(cmd, check=False)
    return proc.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Run full dotfiles ecosystem watch, sync, and audit.")
    parser.add_argument("--skip-sync", action="store_true", help="Skip upstream mirror sync.")
    parser.add_argument("--skip-mcp-health", action="store_true", help="Skip live HTTP MCP checks.")
    parser.add_argument("--strict", action="store_true", help="Fail if audit finds hard errors or secret leaks.")
    args = parser.parse_args()

    rc = 0
    if _run("watch_ecosystem.py") != 0:
        rc = 1
    if not args.skip_sync:
        if _run("sync_upstream.py") != 0:
            rc = 1

    audit_flags: list[str] = []
    if args.skip_mcp_health:
        audit_flags.append("--skip-mcp-health")
    if args.strict:
        audit_flags.append("--strict")
    if _run("audit_skills.py", audit_flags) != 0:
        rc = 1

    return rc


if __name__ == "__main__":
    sys.exit(main())
