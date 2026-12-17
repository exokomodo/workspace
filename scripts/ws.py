#!/usr/bin/env python3
"""ExoKomodo Workspace CLI (`ws.py`).

Config-driven Python 3.11+ stdlib CLI for managing tracked repositories,
querying the ExoKomodo GitHub organization, and validating cross-org
licensing, ownership, and commit freshness.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from scripts.config import VALID_KINDS, load_config  # noqa: E402
from scripts.github_api import GitHubAPIError, GitHubClient  # noqa: E402
from scripts.manager import (  # noqa: E402
    cmd_add,
    cmd_exec,
    cmd_list,
    cmd_org,
    cmd_remove,
    cmd_status,
    cmd_sync,
)
from scripts.validator import (  # noqa: E402
    format_validation_markdown,
    format_validation_table,
    report_to_json,
    run_validation,
)


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argparse CLI parser."""
    default_config = WORKSPACE_ROOT / "workspace.toml"
    parser = argparse.ArgumentParser(
        prog="ws.py",
        description="ExoKomodo workspace repository manager and cross-org validator.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=default_config,
        help=f"Path to workspace.toml (default: {default_config})",
    )
    parser.add_argument(
        "--token",
        default=None,
        help="GitHub API token (defaults to GITHUB_TOKEN, GH_TOKEN, or `gh auth token`).",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List tracked repositories from workspace.toml.")
    p_list.add_argument("--json", action="store_true", help="Emit JSON output.")

    p_org = sub.add_parser("org", help="Query all repositories in the GitHub organization.")
    p_org.add_argument("--all", action="store_true", help="Include archived repositories.")
    p_org.add_argument("--archived", action="store_true", help="Show only archived repositories.")
    p_org.add_argument("--untracked", action="store_true", help="Show only untracked repositories.")
    p_org.add_argument("--json", action="store_true", help="Emit JSON output.")

    p_add = sub.add_parser("add", help="Add or update tracked repositories in workspace.toml.")
    p_add.add_argument("repos", nargs="*", help="Repository name(s) in the org to track.")
    p_add.add_argument("--kind", choices=VALID_KINDS, default=None, help="Repo kind (code or content).")
    p_add.add_argument("--branch", default=None, help="Default branch override.")
    p_add.add_argument("--description", default=None, help="Short repository description.")
    p_add.add_argument("--tag", dest="tags", action="append", default=None, help="Tag (repeatable).")
    p_add.add_argument(
        "--ignore-path",
        dest="ignored_paths",
        action="append",
        default=None,
        help="Subpath excluded from license checks (repeatable).",
    )
    p_add.add_argument("--update", action="store_true", help="Update existing entries if present.")
    p_add.add_argument("--sync", action="store_true", help="Clone added repositories immediately.")
    p_add.add_argument("--offline", action="store_true", help="Skip GitHub API verification.")
    p_add.add_argument(
        "--all-untracked",
        action="store_true",
        help="Add all non-archived org repos not yet in workspace.toml.",
    )

    p_rm = sub.add_parser("remove", help="Remove repository entries from workspace.toml.")
    p_rm.add_argument("repos", nargs="+", help="Repository name(s) to untrack.")
    p_rm.add_argument(
        "--delete-local",
        action="store_true",
        help="Also delete local clone directories under repos/.",
    )

    p_sync = sub.add_parser("sync", help="Clone missing repos and fast-forward clean default branches.")
    p_sync.add_argument("repos", nargs="*", help="Optional subset of repo names.")
    p_sync.add_argument("--tag", dest="tags", action="append", default=None, help="Filter by tag.")

    p_status = sub.add_parser("status", help="Show local checkout status across tracked repos.")
    p_status.add_argument("--fetch", action="store_true", help="Fetch origin before computing status.")
    p_status.add_argument("--json", action="store_true", help="Emit JSON output.")

    p_exec = sub.add_parser("exec", help="Run a command inside selected local repo checkouts.")
    p_exec.add_argument("--repo", dest="repos", action="append", default=None, help="Filter by repo name.")
    p_exec.add_argument("--tag", dest="tags", action="append", default=None, help="Filter by tag.")
    p_exec.add_argument("--include-self", action="store_true", help="Also run inside workspace root.")
    p_exec.add_argument("cmd", nargs=argparse.REMAINDER, help="Command to execute (prefix with `--`).")

    p_val = sub.add_parser(
        "validate",
        help="Validate licenses, copyright, CODEOWNERS, team permissions, and org sync.",
    )
    p_val.add_argument(
        "--mode",
        choices=("remote", "local"),
        default="remote",
        help="Check newest commits via GitHub API ('remote') or local checkouts ('local').",
    )
    p_val.add_argument("--repo", dest="repos", action="append", default=None, help="Check specific repo(s).")
    p_val.add_argument("--no-org-check", action="store_true", help="Skip org drift check.")
    p_val.add_argument(
        "--require-team-check",
        action="store_true",
        help="Fail if GitHub API forbids reading repository team permissions.",
    )
    p_val.add_argument("--json", action="store_true", help="Emit JSON report.")
    p_val.add_argument(
        "--markdown-summary",
        type=Path,
        default=None,
        help="Write GitHub Actions Markdown summary to this file path.",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    config_path: Path = args.config.resolve()
    workspace_root = config_path.parent

    try:
        if args.command == "list":
            cfg = load_config(config_path)
            return cmd_list(cfg, workspace_root, json_output=args.json)

        if args.command == "org":
            cfg = load_config(config_path)
            client = GitHubClient(token=args.token)
            return cmd_org(
                cfg,
                client,
                include_archived=args.all,
                only_archived=args.archived,
                untracked_only=args.untracked,
                json_output=args.json,
            )

        if args.command == "add":
            if not args.all_untracked and not args.repos:
                parser.error("Provide one or more repository names or pass --all-untracked.")
            client = None if args.offline else GitHubClient(token=args.token)
            return cmd_add(
                config_path=config_path,
                workspace_root=workspace_root,
                client=client,
                names=args.repos,
                kind=args.kind,
                branch=args.branch,
                description=args.description,
                tags=args.tags,
                ignored_paths=args.ignored_paths,
                update=args.update,
                sync_after=args.sync,
                offline=args.offline,
                all_untracked=args.all_untracked,
            )

        if args.command == "remove":
            return cmd_remove(
                config_path=config_path,
                workspace_root=workspace_root,
                names=args.repos,
                delete_local=args.delete_local,
            )

        if args.command == "sync":
            cfg = load_config(config_path)
            return cmd_sync(cfg, workspace_root, names=args.repos or None, tags=args.tags)

        if args.command == "status":
            cfg = load_config(config_path)
            return cmd_status(cfg, workspace_root, fetch=args.fetch, json_output=args.json)

        if args.command == "exec":
            cfg = load_config(config_path)
            cmd = list(args.cmd)
            if cmd and cmd[0] == "--":
                cmd = cmd[1:]
            return cmd_exec(
                cfg,
                workspace_root,
                command=cmd,
                names=args.repos,
                tags=args.tags,
                include_self=args.include_self,
            )

        if args.command == "validate":
            cfg = load_config(config_path)
            need_client = args.mode == "remote" or not args.no_org_check
            client = GitHubClient(token=args.token) if need_client else None
            report = run_validation(
                cfg=cfg,
                workspace_root=workspace_root,
                mode=args.mode,
                client=client,
                names=args.repos,
                check_org=not args.no_org_check,
                require_team_check=args.require_team_check,
            )
            if args.markdown_summary:
                args.markdown_summary.parent.mkdir(parents=True, exist_ok=True)
                args.markdown_summary.write_text(
                    format_validation_markdown(report), encoding="utf-8"
                )
            if args.json:
                print(report_to_json(report))
            else:
                print(format_validation_table(report))
            return 0 if report.passed else 1

    except (ValueError, KeyError, GitHubAPIError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
