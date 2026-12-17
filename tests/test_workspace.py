"""Unit tests for workspace configuration, manager commands, and org validator."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.config import (
    OrgPolicy,
    RepoEntry,
    WorkspaceConfig,
    WorkspaceSettings,
    dump_config,
    load_config,
    save_config,
)
from scripts.manager import cmd_add, cmd_remove
from scripts.validator import (
    OrgValidationReport,
    RepoSnapshot,
    evaluate_org_drift,
    format_validation_markdown,
    report_to_json,
    validate_codeowners_text,
    validate_manifest_file,
    validate_mit0_text,
    validate_repo_snapshot,
)

VALID_MIT0 = """MIT No Attribution

Copyright 2026 ExoKomodo

Permission is hereby granted, free of charge, to any person obtaining a copy of this
software and associated documentation files (the "Software"), to deal in the Software
without restriction, including without limitation the rights to use, copy, modify,
merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""

VALID_CC0 = """Creative Commons Legal Code

CC0 1.0 Universal

Statement of Purpose
"""


class ConfigTests(unittest.TestCase):
    def test_roundtrip_and_sorting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "workspace.toml"
            cfg = WorkspaceConfig(
                workspace=WorkspaceSettings(org="exokomodo", checkout_dir="repos", clone_protocol="https"),
                policy=OrgPolicy(),
                repos=[
                    RepoEntry(name="zeta", kind="code", branch="main", tags=["z"]),
                    RepoEntry(name=".github", kind="content", branch="main", description='Org "docs"'),
                    RepoEntry(name="alpha", kind="code", branch="main", ignored_paths=["vendor"]),
                ],
            )
            save_config(cfg, path)
            reloaded = load_config(path)
            self.assertEqual([r.name for r in reloaded.repos], [".github", "alpha", "zeta"])
            self.assertEqual(reloaded.get_repo(".github").description, 'Org "docs"')
            self.assertEqual(reloaded.get_repo("alpha").ignored_paths, ["vendor"])

    def test_add_and_remove_offline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_path = root / "workspace.toml"
            initial = WorkspaceConfig(
                workspace=WorkspaceSettings(),
                policy=OrgPolicy(),
                repos=[RepoEntry(name="workspace", kind="code", branch="main", self=True)],
            )
            save_config(initial, cfg_path)

            rc = cmd_add(
                config_path=cfg_path,
                workspace_root=root,
                client=None,
                names=["newapp"],
                kind="code",
                branch="main",
                description="Native desktop app",
                tags=["native"],
                offline=True,
            )
            self.assertEqual(rc, 0)
            after_add = load_config(cfg_path)
            self.assertIsNotNone(after_add.get_repo("newapp"))
            self.assertEqual(after_add.get_repo("newapp").tags, ["native"])

            with self.assertRaises(ValueError):
                cmd_add(
                    config_path=cfg_path,
                    workspace_root=root,
                    client=None,
                    names=["newapp"],
                    offline=True,
                )

            rc = cmd_remove(config_path=cfg_path, workspace_root=root, names=["newapp"])
            self.assertEqual(rc, 0)
            self.assertIsNone(load_config(cfg_path).get_repo("newapp"))

            with self.assertRaises(ValueError):
                cmd_remove(config_path=cfg_path, workspace_root=root, names=["workspace"])

    def test_duplicate_repo_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "workspace.toml"
            path.write_text(
                '[[repos]]\nname = "dup"\n\n[[repos]]\nname = "dup"\n',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                load_config(path)


class LicenseAndGovernanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = OrgPolicy()

    def _make_snapshot(
        self,
        repo: RepoEntry,
        files: dict[str, str],
        github_spdx: str | None = None,
        team_perms: dict[str, str] | None = None,
        is_remote: bool = True,
    ) -> RepoSnapshot:
        return RepoSnapshot(
            repo=repo,
            is_remote=is_remote,
            commit_sha="abcdef1234567890",
            commit_date="2026-12-17T08:00:00Z",
            default_branch=repo.branch,
            archived=False,
            github_license_spdx=github_spdx if github_spdx is not None else repo.expected_license(self.policy),
            paths=sorted(files.keys()),
            read_text=lambda p: files.get(p),
            team_permissions=team_perms if team_perms is not None else {"admins": "admin"},
        )

    def test_mit0_text_checks(self) -> None:
        self.assertEqual(validate_mit0_text(VALID_MIT0, 2026, "ExoKomodo"), [])
        self.assertTrue(validate_mit0_text(VALID_MIT0.replace("ExoKomodo", "James Orson"), 2026, "ExoKomodo"))
        self.assertTrue(validate_mit0_text(VALID_MIT0.replace("2026", "2025"), 2026, "ExoKomodo"))
        regular_mit = VALID_MIT0 + "\nThe above copyright notice and this permission notice shall be included in all copies.\n"
        self.assertTrue(validate_mit0_text(regular_mit, 2026, "ExoKomodo"))

    def test_valid_code_and_content_repos(self) -> None:
        code_repo = RepoEntry(name="app", kind="code", branch="main")
        res = validate_repo_snapshot(
            self._make_snapshot(
                code_repo,
                {
                    "LICENSE": VALID_MIT0,
                    ".github/CODEOWNERS": "* @exokomodo/admins\n",
                    "README.md": "# app\n\n## License\n\nMIT No Attribution (MIT-0).\n",
                    "package.json": json.dumps({"name": "app", "license": "MIT-0"}),
                },
            ),
            self.policy,
        )
        self.assertTrue(res.passed, res.errors)

        content_repo = RepoEntry(name=".github", kind="content", branch="main")
        res2 = validate_repo_snapshot(
            self._make_snapshot(
                content_repo,
                {
                    "LICENSE": VALID_CC0,
                    "CODEOWNERS": "* @ExoKomodo/Admins\n",
                    "profile/README.md": "# Org\n\n## License\n\nDedicated under CC0 1.0 Universal.\n",
                },
            ),
            self.policy,
        )
        self.assertTrue(res2.passed, res2.errors)

    def test_wrong_license_missing_codeowners_and_team_perm(self) -> None:
        repo = RepoEntry(name="broken", kind="code", branch="main")
        res = validate_repo_snapshot(
            self._make_snapshot(
                repo,
                {"LICENSE": VALID_CC0},
                github_spdx="CC0-1.0",
                team_perms={"admins": "push"},
            ),
            self.policy,
        )
        self.assertFalse(res.passed)
        joined = "\n".join(res.errors)
        self.assertIn("GitHub detected license", joined)
        self.assertIn("MIT No Attribution", joined)
        self.assertIn("Missing CODEOWNERS", joined)
        self.assertIn("admins:admin", joined)

    def test_nested_license_and_ignored_paths(self) -> None:
        repo = RepoEntry(name="clython", kind="code", branch="main", ignored_paths=["tests/conformance"])
        files = {
            "LICENSE": VALID_MIT0,
            ".github/CODEOWNERS": "* @exokomodo/admins\n",
            "tests/conformance/pyproject.toml": '[project]\nname = "vendor"\nlicense = {text = "MIT"}\n',
            "subpkg/LICENSE": VALID_CC0,
        }
        res = validate_repo_snapshot(self._make_snapshot(repo, files), self.policy)
        self.assertFalse(res.passed)
        self.assertTrue(any("subpkg/LICENSE" in e for e in res.errors))
        self.assertFalse(any("tests/conformance" in e for e in res.errors))

    def test_manifest_validators(self) -> None:
        self.assertEqual(
            validate_manifest_file("Cargo.toml", '[package]\nname = "x"\nlicense = "MIT-0"\n', "MIT-0"),
            [],
        )
        self.assertTrue(
            validate_manifest_file("Cargo.toml", '[package]\nname = "x"\nlicense = "CC0-1.0"\n', "MIT-0")
        )
        self.assertEqual(
            validate_manifest_file("pyproject.toml", '[project]\nname = "x"\nlicense = "MIT-0"\n', "MIT-0"),
            [],
        )
        self.assertTrue(
            validate_manifest_file("pyproject.toml", '[project]\nname = "x"\nlicense = "MIT"\n', "MIT-0")
        )
        # Dev-only root package.json with no "name" (like summa) should pass
        self.assertEqual(
            validate_manifest_file("package.json", '{"scripts": {"lint": "ok"}}', "MIT-0"),
            [],
        )
        # Named public package.json without license should fail
        self.assertTrue(
            validate_manifest_file("package.json", '{"name": "spigot"}', "MIT-0")
        )
        self.assertEqual(
            validate_manifest_file("rhema.asd", '(defsystem :rhema\n  :license "MIT-0")\n', "MIT-0"),
            [],
        )
        self.assertTrue(
            validate_manifest_file("rhema.asd", '(defsystem :rhema\n  :license "CC0-1.0")\n', "MIT-0")
        )
        self.assertEqual(
            validate_manifest_file("plugin.json", '{"name": "s", "license": "MIT-0"}', "MIT-0"),
            [],
        )
        self.assertTrue(
            validate_manifest_file("plugin.json", '{"name": "s", "license": "MIT"}', "MIT-0")
        )

    def test_codeowners_validation(self) -> None:
        self.assertEqual(validate_codeowners_text("# comment\n* @exokomodo/admins\n", "@exokomodo/admins"), [])
        self.assertTrue(validate_codeowners_text("*.py @exokomodo/admins\n", "@exokomodo/admins"))
        self.assertTrue(validate_codeowners_text("* @exokomodo/other\n", "@exokomodo/admins"))

    def test_org_drift_and_reporting(self) -> None:
        cfg = WorkspaceConfig(
            workspace=WorkspaceSettings(org="exokomodo"),
            policy=OrgPolicy(),
            repos=[RepoEntry(name="summa", kind="code", branch="main")],
        )
        org_repos = [
            {"name": "summa", "archived": False, "default_branch": "master"},
            {"name": "new-repo", "archived": False, "default_branch": "main"},
            {"name": "old-repo", "archived": True, "default_branch": "main"},
        ]
        errs, _ = evaluate_org_drift(cfg, org_repos)
        self.assertEqual(len(errs), 2)
        self.assertTrue(any("new-repo" in e for e in errs))
        self.assertTrue(any("default_branch" in e for e in errs))

        report = OrgValidationReport(
            org="exokomodo",
            mode="remote",
            org_errors=[],
            repo_results=[
                validate_repo_snapshot(
                    self._make_snapshot(
                        RepoEntry(name="summa", kind="code", branch="main"),
                        {"LICENSE": VALID_MIT0, ".github/CODEOWNERS": "* @exokomodo/admins\n"},
                    ),
                    self.policy,
                )
            ],
        )
        md = format_validation_markdown(report)
        self.assertIn("PASSED", md)
        self.assertIn("abcdef1", md)
        parsed = json.loads(report_to_json(report))
        self.assertTrue(parsed["passed"])
        self.assertEqual(parsed["repos"][0]["name"], "summa")


if __name__ == "__main__":
    unittest.main()
