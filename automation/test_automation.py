#!/usr/bin/env python3
"""Self-tests for agent-dotfiles automation helpers and guards (stdlib unittest)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _common as common
import audit_skills


class AutomationTests(unittest.TestCase):
    def test_semver_and_policy_filtering(self) -> None:
        self.assertEqual(common.parse_semver("bun-v1.4.5"), (1, 4, 5))
        self.assertEqual(common.parse_semver("go1.27.5"), (1, 27, 5))
        self.assertEqual(common.parse_semver("v16.5"), (16, 5, 0))
        self.assertEqual(common.version_change_kind("1.4.5", "1.4.6"), "patch")
        self.assertEqual(common.version_change_kind("1.4.5", "1.5.0"), "minor")
        self.assertEqual(common.version_change_kind("15.5.0", "16.0.0"), "major")
        self.assertEqual(common.version_change_kind("2.0.0", "1.9.9"), "none")

        self.assertFalse(common.is_noteworthy_change("1.4.5", "1.4.6", "minor_major"))
        self.assertTrue(common.is_noteworthy_change("1.4.5", "1.5.0", "minor_major"))
        self.assertTrue(common.is_noteworthy_change("1.4.5", "1.4.6", "all"))
        self.assertFalse(common.is_noteworthy_change(None, "1.4.5", "all"))

    def test_frontmatter_parser(self) -> None:
        doc = (
            "---\n"
            "name: sample-skill\n"
            "description: >-\n"
            "  First line of description\n"
            "  second line here.\n"
            "metadata:\n"
            '  version: "4.0.0"\n'
            "---\n\n# Body\nHello\n"
        )
        fm, body, errs = common.parse_frontmatter(doc)
        self.assertEqual(errs, [])
        self.assertEqual(fm["name"], "sample-skill")
        self.assertEqual(fm["description"], "First line of description second line here.")
        self.assertIn("4.0.0", fm["metadata"])
        self.assertIn("# Body", body)

        _, _, missing_errs = common.parse_frontmatter("# No frontmatter")
        self.assertTrue(missing_errs)

    def test_secret_leak_guard(self) -> None:
        safe = (
            '{"Authorization": "Bearer ${COOLIFY_MCP_TOKEN}"}\n'
            '--header "Authorization: Bearer <GITHUB_MCP_TOKEN>"\n'
        )
        self.assertEqual(common.scan_text_for_secrets(safe, "safe.json"), [])

        # Construct synthetic test fixtures dynamically so this test file itself stays clean.
        fake_gh = "ghp_" + ("A1b2C3d4E5" * 3)
        fake_bearer = "Authorization: Bearer " + ("xYz9876543210" * 2)
        self.assertEqual(len(common.scan_text_for_secrets(fake_gh, "leak.txt")), 1)
        self.assertEqual(len(common.scan_text_for_secrets(fake_bearer, "leak2.txt")), 1)

    def test_markdown_link_validator_ignores_fences_and_urls(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ok.md").write_text("# ok\n", encoding="utf-8")
            doc = root / "doc.md"
            doc.write_text(
                "[Good](./ok.md)\n"
                "[Web](https://example.com)\n"
                "`[InlineCode](./does-not-exist.md)`\n"
                "```md\n[Fenced](./also-ignored.md)\n```\n"
                "[Broken](./missing.md)\n",
                encoding="utf-8",
            )
            errs = audit_skills.check_markdown_links(doc, root=root)
            self.assertEqual(len(errs), 1)
            self.assertIn("missing.md", errs[0])

    def test_stale_pin_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = root / "SKILL.md"
            skill.write_text("# Frontend (Next.js 15, Go 1.24)\n", encoding="utf-8")
            watchlist = {
                "thresholds": {"stale_minor_gap": 2},
                "items": [
                    {
                        "id": "next",
                        "name": "Next.js",
                        "pin_patterns": [
                            {"file": "SKILL.md", "regex": r"Next\.js\s+(\d+)", "compare": "major"}
                        ],
                    },
                    {
                        "id": "go",
                        "name": "Go",
                        "pin_patterns": [
                            {"file": "SKILL.md", "regex": r"Go\s+(\d+\.\d+)", "compare": "minor"}
                        ],
                    },
                ],
            }
            state = {
                "items": {
                    "next": {"latest_version": "16.5.0"},
                    "go": {"latest_version": "1.27.5"},
                }
            }
            stale = audit_skills.check_stale_pins(watchlist, state, root=root)
            self.assertEqual(len(stale), 2)


if __name__ == "__main__":
    unittest.main()
