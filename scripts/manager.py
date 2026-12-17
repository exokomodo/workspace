"""Config-driven repository management operations for ExoKomodo workspace."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Iterable

from .config import RepoEntry, WorkspaceConfig, load_config, save_config
from .github_api import GitHubAPIError, GitHubClient


def format_table(headers: list[str], rows: list[list[str]]) -> str:
    """Format rows as an aligned plain-text table."""
    widths = [len(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))
    header_line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    sep_line = "  ".join("-" * widths[i] for i in range(len(headers)))
    body = ["  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)) for row in rows]
    return "\n".join([header_line, sep_line, *body])


def _run_git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        check=check,
    )


def _local_clone_summary(repo: RepoEntry, workspace_root: Path, cfg: WorkspaceConfig) -> str:
    path = repo.local_path(workspace_root, cfg.workspace.checkout_dir)
    if repo.self:
        return "self (.)"
    if not path.exists():
        return "not cloned"
    if not (path / ".git").exists():
        return "non-git dir"
    branch_proc = _run_git(path, "rev-parse", "--abbrev-ref", "HEAD", check=False)
    branch = branch_proc.stdout.strip() if branch_proc.returncode == 0 else "?"
    dirty_proc = _run_git(path, "status", "--porcelain", check=False)
    dirty_count = len([ln for ln in dirty_proc.stdout.splitlines() if ln.strip()])
    suffix = f", dirty:{dirty_count}" if dirty_count else ""
    return f"cloned ({branch}{suffix})"


def cmd_list(cfg: WorkspaceConfig, workspace_root: Path, json_output: bool = False) -> int:
    """List repositories tracked in workspace.toml."""
    repos = cfg.sorted_repos()
    if json_output:
        payload = [
            {
                "name": r.name,
                "kind": r.kind,
                "expected_license": r.expected_license(cfg.policy),
                "branch": r.branch,
                "self": r.self,
                "path": str(r.local_path(workspace_root, cfg.workspace.checkout_dir)),
                "local": _local_clone_summary(r, workspace_root, cfg),
                "tags": r.tags,
                "ignored_paths": r.ignored_paths,
                "description": r.description,
            }
            for r in repos
        ]
        print(json.dumps(payload, indent=2))
        return 0

    rows = [
        [
            r.name,
            r.kind,
            r.expected_license(cfg.policy),
            r.branch,
            _local_clone_summary(r, workspace_root, cfg),
            r.description,
        ]
        for r in repos
    ]
    print(format_table(["NAME", "KIND", "LICENSE", "BRANCH", "LOCAL", "DESCRIPTION"], rows))
    print(f"\nTotal tracked: {len(repos)}")
    return 0


def cmd_org(
    cfg: WorkspaceConfig,
    client: GitHubClient,
    include_archived: bool = False,
    only_archived: bool = False,
    untracked_only: bool = False,
    json_output: bool = False,
) -> int:
    """Query GitHub organization repositories and compare with workspace.toml."""
    org_repos = client.list_org_repos(cfg.workspace.org)
    items: list[dict[str, object]] = []
    for raw in sorted(org_repos, key=lambda r: str(r.get("name", "")).lower()):
        name = str(raw["name"])
        archived = bool(raw.get("archived", False))
        if only_archived and not archived:
            continue
        if not include_archived and not only_archived and archived:
            continue
        tracked = cfg.get_repo(name) is not None
        if untracked_only and tracked:
            continue
        license_obj = raw.get("license") or {}
        spdx = str(license_obj.get("spdx_id") or "NONE")
        pushed_at = str(raw.get("pushed_at") or "")[:10]
        items.append(
            {
                "name": name,
                "tracked": tracked,
                "archived": archived,
                "private": bool(raw.get("private", False)),
                "default_branch": str(raw.get("default_branch") or "main"),
                "license": spdx,
                "pushed_at": pushed_at,
                "description": str(raw.get("description") or ""),
            }
        )

    if json_output:
        print(json.dumps(items, indent=2))
        return 0

    rows = [
        [
            str(it["name"]),
            "yes" if it["tracked"] else "NO",
            "yes" if it["archived"] else "no",
            "private" if it["private"] else "public",
            str(it["default_branch"]),
            str(it["license"]),
            str(it["pushed_at"]),
        ]
        for it in items
    ]
    print(
        format_table(
            ["NAME", "TRACKED", "ARCHIVED", "VISIBILITY", "BRANCH", "LICENSE", "PUSHED"],
            rows,
        )
    )
    print(f"\nShowing {len(items)} org repositories in github.com/{cfg.workspace.org}")
    return 0


def cmd_add(
    config_path: Path,
    workspace_root: Path,
    client: GitHubClient | None,
    names: list[str],
    kind: str | None = None,
    branch: str | None = None,
    description: str | None = None,
    tags: list[str] | None = None,
    ignored_paths: list[str] | None = None,
    update: bool = False,
    sync_after: bool = False,
    offline: bool = False,
    all_untracked: bool = False,
) -> int:
    """Add or update tracked repositories in workspace.toml."""
    cfg = load_config(config_path)
    entries_to_add: list[RepoEntry] = []

    if all_untracked:
        if offline or client is None:
            raise ValueError("--all-untracked requires GitHub API access (cannot use --offline)")
        org_repos = client.list_org_repos(cfg.workspace.org)
        for raw in sorted(org_repos, key=lambda r: str(r.get("name", "")).lower()):
            if raw.get("archived"):
                continue
            repo_name = str(raw["name"])
            if cfg.get_repo(repo_name) is not None and not update:
                continue
            default_branch = branch or str(raw.get("default_branch") or "main")
            repo_desc = description if description is not None else str(raw.get("description") or "")
            inferred_kind = kind or ("content" if repo_name == ".github" else "code")
            entries_to_add.append(
                RepoEntry(
                    name=repo_name,
                    kind=inferred_kind,
                    branch=default_branch,
                    description=repo_desc,
                    tags=list(tags or []),
                    ignored_paths=list(ignored_paths or []),
                    self=(repo_name == "workspace"),
                )
            )
    else:
        for repo_name in names:
            remote_meta: dict[str, object] | None = None
            if not offline and client is not None:
                try:
                    remote_meta = client.get_repo(cfg.workspace.org, repo_name)
                except GitHubAPIError as exc:
                    raise ValueError(
                        f"Could not find {cfg.workspace.org}/{repo_name} on GitHub: {exc.message}"
                    ) from exc
                if remote_meta.get("archived"):
                    raise ValueError(
                        f"Repository {cfg.workspace.org}/{repo_name} is archived on GitHub"
                    )

            existing = cfg.get_repo(repo_name)
            resolved_kind = kind or (existing.kind if existing else ("content" if repo_name == ".github" else "code"))
            resolved_branch = branch or (
                str(remote_meta.get("default_branch"))
                if remote_meta and remote_meta.get("default_branch")
                else (existing.branch if existing else "main")
            )
            resolved_desc = (
                description
                if description is not None
                else (
                    str(remote_meta.get("description") or "")
                    if remote_meta is not None
                    else (existing.description if existing else "")
                )
            )
            resolved_tags = list(tags) if tags is not None else (list(existing.tags) if existing else [])
            resolved_ignored = (
                list(ignored_paths)
                if ignored_paths is not None
                else (list(existing.ignored_paths) if existing else [])
            )
            resolved_self = existing.self if existing else (repo_name == "workspace")
            entries_to_add.append(
                RepoEntry(
                    name=repo_name,
                    kind=resolved_kind,
                    branch=resolved_branch,
                    description=resolved_desc,
                    tags=resolved_tags,
                    ignored_paths=resolved_ignored,
                    self=resolved_self,
                )
            )

    if not entries_to_add:
        print("No repositories to add.")
        return 0

    changed_names: list[str] = []
    for entry in entries_to_add:
        action = cfg.upsert_repo(entry, update=update)
        changed_names.append(entry.name)
        print(f"{action}: {entry.name} (kind={entry.kind}, branch={entry.branch})")

    save_config(cfg, config_path)
    print(f"Updated {config_path}")

    if sync_after:
        to_sync = [n for n in changed_names if not (cfg.get_repo(n) and cfg.get_repo(n).self)]  # type: ignore[union-attr]
        if to_sync:
            return cmd_sync(cfg, workspace_root, names=to_sync)
    return 0


def cmd_remove(
    config_path: Path,
    workspace_root: Path,
    names: list[str],
    delete_local: bool = False,
) -> int:
    """Remove repositories from workspace.toml (and optionally delete local clones)."""
    cfg = load_config(config_path)
    removed: list[RepoEntry] = []
    for name in names:
        entry = cfg.remove_repo(name)
        removed.append(entry)
        print(f"removed: {entry.name}")
    save_config(cfg, config_path)
    print(f"Updated {config_path}")

    if delete_local:
        for entry in removed:
            target = entry.local_path(workspace_root, cfg.workspace.checkout_dir)
            if target.exists() and not entry.self:
                shutil.rmtree(target)
                print(f"deleted local directory: {target}")
    return 0


def cmd_sync(
    cfg: WorkspaceConfig,
    workspace_root: Path,
    names: Iterable[str] | None = None,
    tags: Iterable[str] | None = None,
) -> int:
    """Clone missing tracked repositories and safely fast-forward clean ones."""
    selected = cfg.select_repos(names=names, tags=tags, include_self=False)
    checkout_root = workspace_root / cfg.workspace.checkout_dir
    checkout_root.mkdir(parents=True, exist_ok=True)

    failures = 0
    for repo in selected:
        target = repo.local_path(workspace_root, cfg.workspace.checkout_dir)
        url = repo.clone_url(cfg.workspace.org, cfg.workspace.clone_protocol)
        if not target.exists():
            print(f"[clone] {repo.name} ({repo.branch}) -> {target}")
            proc = subprocess.run(
                ["git", "clone", "--branch", repo.branch, url, str(target)],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                print(f"  ERROR cloning {repo.name}: {proc.stderr.strip()}")
                failures += 1
            continue

        if not (target / ".git").exists():
            print(f"[skip] {repo.name}: {target} exists and is not a git repo")
            failures += 1
            continue

        fetch_proc = _run_git(target, "fetch", "--prune", "origin", check=False)
        if fetch_proc.returncode != 0:
            print(f"[error] {repo.name}: git fetch failed: {fetch_proc.stderr.strip()}")
            failures += 1
            continue

        branch_proc = _run_git(target, "rev-parse", "--abbrev-ref", "HEAD", check=False)
        current_branch = branch_proc.stdout.strip()
        dirty_proc = _run_git(target, "status", "--porcelain", check=False)
        is_dirty = bool(dirty_proc.stdout.strip())

        if current_branch != repo.branch:
            print(
                f"[skip] {repo.name}: fetched origin, staying on branch {current_branch!r} "
                f"(expected {repo.branch!r})"
            )
            continue
        if is_dirty:
            print(f"[skip] {repo.name}: fetched origin, working tree has local changes")
            continue

        ff_proc = _run_git(target, "merge", "--ff-only", f"origin/{repo.branch}", check=False)
        if ff_proc.returncode != 0:
            print(f"[warn] {repo.name}: cannot fast-forward to origin/{repo.branch}: {ff_proc.stderr.strip()}")
            failures += 1
        else:
            head_sha = _run_git(target, "rev-parse", "--short", "HEAD", check=False).stdout.strip()
            print(f"[ok] {repo.name}: at {repo.branch} ({head_sha})")

    return 1 if failures else 0


def cmd_status(
    cfg: WorkspaceConfig,
    workspace_root: Path,
    fetch: bool = False,
    json_output: bool = False,
) -> int:
    """Report local checkout sync status for every tracked repository."""
    rows: list[list[str]] = []
    json_items: list[dict[str, object]] = []

    for repo in cfg.sorted_repos():
        target = repo.local_path(workspace_root, cfg.workspace.checkout_dir)
        if not target.exists() or not (target / ".git").exists():
            json_items.append({"name": repo.name, "present": False})
            rows.append([repo.name, "-", "-", "-", "-", "missing"])
            continue

        if fetch:
            _run_git(target, "fetch", "--prune", "origin", check=False)

        branch = _run_git(target, "rev-parse", "--abbrev-ref", "HEAD", check=False).stdout.strip()
        head_sha = _run_git(target, "rev-parse", "--short", "HEAD", check=False).stdout.strip()
        dirty = len([l for l in _run_git(target, "status", "--porcelain", check=False).stdout.splitlines() if l.strip()])
        counts = _run_git(
            target, "rev-list", "--left-right", "--count", f"HEAD...origin/{repo.branch}", check=False
        )
        if counts.returncode == 0:
            ahead, behind = counts.stdout.strip().split()
            sync_state = f"+{ahead}/-{behind}"
        else:
            ahead, behind = "?", "?"
            sync_state = "no-origin"

        status_label = "ok"
        if branch != repo.branch:
            status_label = f"branch!=({repo.branch})"
        elif dirty:
            status_label = "dirty"
        elif behind not in ("0", "?"):
            status_label = "behind"
        elif ahead not in ("0", "?"):
            status_label = "ahead"

        json_items.append(
            {
                "name": repo.name,
                "present": True,
                "branch": branch,
                "head": head_sha,
                "dirty": dirty,
                "ahead": ahead,
                "behind": behind,
                "status": status_label,
            }
        )
        rows.append([repo.name, branch, head_sha, str(dirty), sync_state, status_label])

    if json_output:
        print(json.dumps(json_items, indent=2))
        return 0

    print(format_table(["NAME", "BRANCH", "HEAD", "DIRTY", "AHEAD/BEHIND", "STATUS"], rows))
    return 0


def cmd_exec(
    cfg: WorkspaceConfig,
    workspace_root: Path,
    command: list[str],
    names: Iterable[str] | None = None,
    tags: Iterable[str] | None = None,
    include_self: bool = False,
) -> int:
    """Execute a command across selected tracked local repository checkouts."""
    if not command:
        raise ValueError("No command specified after `--`")
    selected = cfg.select_repos(names=names, tags=tags, include_self=include_self)
    failures = 0
    for repo in selected:
        target = repo.local_path(workspace_root, cfg.workspace.checkout_dir)
        if not target.exists():
            print(f"=== {repo.name}: skipped (not cloned) ===")
            continue
        print(f"=== {repo.name} ({target}) ===")
        proc = subprocess.run(command, cwd=target, check=False)
        if proc.returncode != 0:
            print(f"  FAILED (exit {proc.returncode})")
            failures += 1
    return 1 if failures else 0
