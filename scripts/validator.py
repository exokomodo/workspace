"""Cross-org compliance and freshness validator for ExoKomodo repositories."""

from __future__ import annotations

import json
import re
import subprocess
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .config import OrgPolicy, RepoEntry, WorkspaceConfig
from .github_api import GitHubAPIError, GitHubClient
from .manager import format_table

_ASDF_LICENSE_RE = re.compile(r':license\s+"([^"]+)"')
_LICENSE_BASENAMES = {"license", "license.txt", "license.md"}


@dataclass(slots=True)
class RepoSnapshot:
    """Snapshot of a repository's files and metadata at a specific commit."""

    repo: RepoEntry
    is_remote: bool
    commit_sha: str | None
    commit_date: str | None
    default_branch: str | None
    archived: bool | None
    github_license_spdx: str | None
    paths: list[str]
    read_text: Callable[[str], str | None]
    team_permissions: dict[str, str] | None = None
    team_check_note: str | None = None
    local_dirty: bool = False
    local_head_sha: str | None = None
    origin_head_sha: str | None = None


@dataclass(slots=True)
class RepoValidationResult:
    """Validation outcome for a single tracked repository."""

    name: str
    kind: str
    expected_license: str
    branch: str
    commit_sha: str | None
    commit_date: str | None
    passed: bool
    license_status: str
    codeowners_status: str
    team_status: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class OrgValidationReport:
    """Aggregated cross-org validation report."""

    org: str
    mode: str
    org_errors: list[str]
    repo_results: list[RepoValidationResult]

    @property
    def passed(self) -> bool:
        return not self.org_errors and all(r.passed for r in self.repo_results)


def is_ignored_path(rel_path: str, ignored_prefixes: list[str]) -> bool:
    """Return True if rel_path matches any configured ignored_paths prefix."""
    normalized = rel_path.strip("/")
    for prefix in ignored_prefixes:
        clean = prefix.strip("/")
        if clean and (normalized == clean or normalized.startswith(f"{clean}/")):
            return True
    return False


def validate_mit0_text(text: str, copyright_year: int, copyright_owner: str) -> list[str]:
    """Validate that a LICENSE text is canonical MIT-0 for the expected year & owner."""
    errors: list[str] = []
    if "MIT No Attribution" not in text:
        errors.append("LICENSE does not contain 'MIT No Attribution'")
    expected_copyright = f"Copyright {copyright_year} {copyright_owner}"
    if expected_copyright not in text:
        errors.append(f"LICENSE missing exact copyright line {expected_copyright!r}")
    if "Permission is hereby granted, free of charge" not in text:
        errors.append("LICENSE missing MIT-0 permission grant clause")
    if "The above copyright notice and this permission notice shall be included" in text:
        errors.append("LICENSE contains regular MIT attribution clause instead of MIT-0")
    return errors


def validate_cc0_text(text: str) -> list[str]:
    """Validate that a LICENSE text is CC0 1.0 Universal."""
    errors: list[str] = []
    if "Creative Commons Legal Code" not in text or "CC0 1.0 Universal" not in text:
        errors.append("LICENSE is not CC0 1.0 Universal")
    if "Statement of Purpose" not in text:
        errors.append("LICENSE missing CC0 1.0 Statement of Purpose")
    return errors


def validate_license_text(text: str, expected_spdx: str, policy: OrgPolicy) -> list[str]:
    """Validate LICENSE contents against either MIT-0 or CC0-1.0."""
    if expected_spdx == "MIT-0":
        return validate_mit0_text(text, policy.copyright_year, policy.copyright_owner)
    if expected_spdx == "CC0-1.0":
        return validate_cc0_text(text)
    return [f"Unsupported expected license in policy: {expected_spdx!r}"]


def validate_codeowners_text(text: str, required_team: str) -> list[str]:
    """Verify CODEOWNERS defines a default '*' rule owning required_team."""
    target = required_team.strip().lower()
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if parts[0] == "*" and any(tok.lower() == target for tok in parts[1:]):
            return []
    return [f"CODEOWNERS missing '* {required_team}' rule"]


def _extract_readme_license_section(text: str) -> str | None:
    lines = text.splitlines()
    in_section = False
    collected: list[str] = []
    for line in lines:
        if re.match(r"^##\s+License\b", line, re.IGNORECASE):
            in_section = True
            continue
        if in_section:
            if re.match(r"^##\s+", line):
                break
            collected.append(line)
    if not in_section:
        return None
    return "\n".join(collected)


def validate_readme_license(text: str, expected_spdx: str, readme_path: str) -> list[str]:
    """Check that any ## License section in a README aligns with expected_spdx."""
    section = _extract_readme_license_section(text)
    if section is None:
        return []
    lowered = section.lower()
    if expected_spdx == "MIT-0":
        if "mit-0" not in lowered and "mit no attribution" not in lowered:
            return [f"{readme_path} '## License' section does not reference MIT-0 / MIT No Attribution"]
    elif expected_spdx == "CC0-1.0":
        if "cc0" not in lowered:
            return [f"{readme_path} '## License' section does not reference CC0-1.0"]
    return []


def validate_manifest_file(rel_path: str, text: str, expected_spdx: str) -> list[str]:
    """Validate license metadata inside known package/system manifests."""
    name = Path(rel_path).name
    errors: list[str] = []

    if name == "Cargo.toml":
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            return [f"{rel_path}: invalid TOML ({exc})"]
        pkg = data.get("package")
        if isinstance(pkg, dict):
            lic = pkg.get("license")
            if lic != expected_spdx:
                errors.append(f"{rel_path}: package.license is {lic!r}, expected {expected_spdx!r}")
        return errors

    if name == "pyproject.toml":
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            return [f"{rel_path}: invalid TOML ({exc})"]
        proj = data.get("project")
        if isinstance(proj, dict) and "license" in proj:
            lic_val = proj["license"]
            actual = lic_val.get("text") if isinstance(lic_val, dict) else lic_val
            if actual != expected_spdx:
                errors.append(f"{rel_path}: project.license is {actual!r}, expected {expected_spdx!r}")
        return errors

    if name == "package.json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            return [f"{rel_path}: invalid JSON ({exc})"]
        if isinstance(data, dict):
            has_license = "license" in data
            is_named_public_pkg = bool(data.get("name")) and data.get("private") is not True
            if has_license or is_named_public_pkg:
                actual = data.get("license")
                if actual != expected_spdx:
                    errors.append(f"{rel_path}: license is {actual!r}, expected {expected_spdx!r}")
        return errors

    if rel_path.endswith(".asd"):
        matches = _ASDF_LICENSE_RE.findall(text)
        for actual in matches:
            if actual != expected_spdx:
                errors.append(f"{rel_path}: :license is {actual!r}, expected {expected_spdx!r}")
        return errors

    if name == "plugin.json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            return [f"{rel_path}: invalid JSON ({exc})"]
        if isinstance(data, dict) and "license" in data:
            actual = data.get("license")
            if actual != expected_spdx:
                errors.append(f"{rel_path}: license is {actual!r}, expected {expected_spdx!r}")
        return errors

    return errors


def evaluate_org_drift(
    cfg: WorkspaceConfig,
    org_repos: list[dict[str, object]],
) -> tuple[list[str], dict[str, dict[str, object]]]:
    """Compare GitHub org repositories against workspace.toml."""
    errors: list[str] = []
    by_name: dict[str, dict[str, object]] = {str(r["name"]): r for r in org_repos}

    if cfg.policy.require_all_non_archived_tracked:
        tracked_names = cfg.repo_names()
        untracked = sorted(
            name
            for name, raw in by_name.items()
            if not bool(raw.get("archived", False)) and name not in tracked_names
        )
        if untracked:
            errors.append(
                f"Untracked non-archived org repo(s) not in workspace.toml: {', '.join(untracked)}"
            )

    for entry in cfg.sorted_repos():
        raw = by_name.get(entry.name)
        if raw is None:
            errors.append(f"Tracked repo {entry.name!r} was not found in github.com/{cfg.workspace.org}")
            continue
        if bool(raw.get("archived", False)):
            errors.append(f"Tracked repo {entry.name!r} is archived on GitHub")
        remote_default = str(raw.get("default_branch") or "main")
        if remote_default != entry.branch:
            errors.append(
                f"Tracked repo {entry.name!r} branch={entry.branch!r} mismatches GitHub default_branch={remote_default!r}"
            )

    return errors, by_name


def validate_repo_snapshot(
    snapshot: RepoSnapshot,
    policy: OrgPolicy,
    require_team_check: bool = False,
) -> RepoValidationResult:
    """Run all compliance and freshness checks against a single RepoSnapshot."""
    repo = snapshot.repo
    expected_spdx = repo.expected_license(policy)
    errors: list[str] = []
    warnings: list[str] = []
    lic_errors: list[str] = []
    co_errors: list[str] = []

    if not snapshot.commit_sha:
        errors.append(f"Could not resolve commit SHA for branch {repo.branch!r}")

    if snapshot.archived:
        errors.append("Repository is archived on GitHub")

    if snapshot.default_branch and snapshot.default_branch != repo.branch:
        errors.append(
            f"Configured branch {repo.branch!r} mismatches default branch {snapshot.default_branch!r}"
        )

    if snapshot.is_remote:
        if snapshot.github_license_spdx != expected_spdx:
            lic_errors.append(
                f"GitHub detected license={snapshot.github_license_spdx!r}, expected {expected_spdx!r}"
            )
    else:
        if snapshot.local_dirty:
            errors.append("Local checkout has uncommitted changes")
        if snapshot.origin_head_sha and snapshot.local_head_sha != snapshot.origin_head_sha:
            errors.append(
                f"Local HEAD {str(snapshot.local_head_sha)[:7]} is out of sync with "
                f"origin/{repo.branch} ({snapshot.origin_head_sha[:7]})"
            )

    path_set = set(snapshot.paths)

    if "LICENSE" not in path_set:
        lic_errors.append("Missing root LICENSE file")
    else:
        root_lic = snapshot.read_text("LICENSE")
        if root_lic is None:
            lic_errors.append("Unable to read root LICENSE file")
        else:
            lic_errors.extend(validate_license_text(root_lic, expected_spdx, policy))

    for rel_path in sorted(snapshot.paths):
        if is_ignored_path(rel_path, repo.ignored_paths):
            continue
        if rel_path != "LICENSE" and Path(rel_path).name.lower() in _LICENSE_BASENAMES:
            nested_lic = snapshot.read_text(rel_path)
            if nested_lic is None:
                lic_errors.append(f"Unable to read {rel_path}")
            else:
                for msg in validate_license_text(nested_lic, expected_spdx, policy):
                    lic_errors.append(f"{rel_path}: {msg}")

        base = Path(rel_path).name
        if base in ("Cargo.toml", "pyproject.toml", "package.json", "plugin.json") or rel_path.endswith(".asd"):
            manifest_text = snapshot.read_text(rel_path)
            if manifest_text is not None:
                lic_errors.extend(validate_manifest_file(rel_path, manifest_text, expected_spdx))

    readme_candidate = "profile/README.md" if repo.name == ".github" and "profile/README.md" in path_set else (
        "README.md" if "README.md" in path_set else None
    )
    if readme_candidate:
        readme_text = snapshot.read_text(readme_candidate)
        if readme_text is not None:
            lic_errors.extend(validate_readme_license(readme_text, expected_spdx, readme_candidate))

    codeowners_candidates = (
        ("CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS")
        if repo.name == ".github"
        else (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")
    )
    found_co = next((p for p in codeowners_candidates if p in path_set), None)
    if found_co is None:
        co_errors.append("Missing CODEOWNERS file")
    else:
        co_text = snapshot.read_text(found_co)
        if co_text is None:
            co_errors.append(f"Unable to read {found_co}")
        else:
            co_errors.extend(validate_codeowners_text(co_text, policy.codeowners_team))

    team_status = "n/a"
    if snapshot.is_remote:
        if snapshot.team_permissions is not None:
            perm = snapshot.team_permissions.get(policy.admin_team_slug)
            if perm == "admin":
                team_status = "admin"
            else:
                team_status = f"ERR:{perm or 'missing'}"
                errors.append(
                    f"Repo {repo.name!r} missing team '{policy.admin_team_slug}:admin' collaborator permission "
                    f"(found {perm!r})"
                )
        else:
            note = snapshot.team_check_note or "team API unavailable"
            if require_team_check:
                team_status = "ERROR"
                errors.append(f"Unable to verify '{policy.admin_team_slug}:admin' permission: {note}")
            else:
                team_status = "skipped"
                warnings.append(f"Team admin check skipped ({note})")

    errors.extend(lic_errors)
    errors.extend(co_errors)

    license_status = expected_spdx if not lic_errors else f"FAIL ({len(lic_errors)})"
    codeowners_status = policy.codeowners_team if not co_errors else "FAIL"

    return RepoValidationResult(
        name=repo.name,
        kind=repo.kind,
        expected_license=expected_spdx,
        branch=repo.branch,
        commit_sha=snapshot.commit_sha,
        commit_date=snapshot.commit_date,
        passed=not errors,
        license_status=license_status,
        codeowners_status=codeowners_status,
        team_status=team_status,
        errors=errors,
        warnings=warnings,
    )


def _fetch_remote_snapshot(
    cfg: WorkspaceConfig,
    repo: RepoEntry,
    client: GitHubClient,
    org_meta: dict[str, object] | None,
) -> RepoSnapshot:
    org = cfg.workspace.org
    meta = org_meta if org_meta is not None else client.get_repo(org, repo.name)
    lic_obj = meta.get("license") if isinstance(meta.get("license"), dict) else None
    github_spdx = str(lic_obj.get("spdx_id")) if lic_obj and lic_obj.get("spdx_id") else None
    if github_spdx == "NOASSERTION":
        github_spdx = "NOASSERTION"

    branch_info = client.get_branch(org, repo.name, repo.branch)
    commit_obj = branch_info.get("commit", {})
    commit_sha = str(commit_obj.get("sha") or "") or None
    inner_commit = commit_obj.get("commit", {})
    commit_date = str(inner_commit.get("committer", {}).get("date") or "") or None
    tree_sha = str(inner_commit.get("tree", {}).get("sha") or "") or commit_sha

    blob_shas: dict[str, str] = {}
    if tree_sha:
        tree_payload = client.get_tree(org, repo.name, tree_sha, recursive=True)
        for item in tree_payload.get("tree", []):
            if item.get("type") == "blob" and "path" in item and "sha" in item:
                blob_shas[str(item["path"])] = str(item["sha"])

    blob_cache: dict[str, str | None] = {}

    def _read_remote(path: str) -> str | None:
        if path in blob_cache:
            return blob_cache[path]
        sha = blob_shas.get(path)
        if not sha:
            blob_cache[path] = None
            return None
        text = client.get_blob_text(org, repo.name, sha)
        blob_cache[path] = text
        return text

    team_perms: dict[str, str] | None = None
    team_note: str | None = None
    try:
        teams = client.get_repo_teams(org, repo.name)
        team_perms = {str(t["slug"]): str(t.get("permission") or "") for t in teams if "slug" in t}
    except GitHubAPIError as exc:
        if exc.status in (401, 403, 404):
            team_note = f"HTTP {exc.status} (set ORG_READ_TOKEN to enforce team permission check in CI)"
        else:
            team_note = f"HTTP {exc.status}: {exc.message}"

    return RepoSnapshot(
        repo=repo,
        is_remote=True,
        commit_sha=commit_sha,
        commit_date=commit_date,
        default_branch=str(meta.get("default_branch") or "main"),
        archived=bool(meta.get("archived", False)),
        github_license_spdx=github_spdx,
        paths=sorted(blob_shas.keys()),
        read_text=_read_remote,
        team_permissions=team_perms,
        team_check_note=team_note,
    )


def _load_local_snapshot(cfg: WorkspaceConfig, repo: RepoEntry, workspace_root: Path) -> RepoSnapshot:
    target = repo.local_path(workspace_root, cfg.workspace.checkout_dir)
    if not target.exists() or not (target / ".git").exists():
        return RepoSnapshot(
            repo=repo,
            is_remote=False,
            commit_sha=None,
            commit_date=None,
            default_branch=None,
            archived=None,
            github_license_spdx=None,
            paths=[],
            read_text=lambda _p: None,
        )

    ls_proc = subprocess.run(
        ["git", "-C", str(target), "ls-files", "--cached", "--others", "--exclude-standard"],
        capture_output=True,
        text=True,
        check=False,
    )
    paths = sorted(p for p in ls_proc.stdout.splitlines() if p.strip())
    head_sha = subprocess.run(
        ["git", "-C", str(target), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    ).stdout.strip() or None
    commit_date = subprocess.run(
        ["git", "-C", str(target), "show", "-s", "--format=%cI", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip() or None
    origin_proc = subprocess.run(
        ["git", "-C", str(target), "rev-parse", f"origin/{repo.branch}"],
        capture_output=True,
        text=True,
        check=False,
    )
    origin_sha = origin_proc.stdout.strip() if origin_proc.returncode == 0 else None
    dirty_proc = subprocess.run(
        ["git", "-C", str(target), "status", "--porcelain"], capture_output=True, text=True, check=False
    )

    def _read_local(rel_path: str) -> str | None:
        fpath = target / rel_path
        if not fpath.is_file():
            return None
        return fpath.read_text(encoding="utf-8", errors="replace")

    return RepoSnapshot(
        repo=repo,
        is_remote=False,
        commit_sha=head_sha,
        commit_date=commit_date,
        default_branch=None,
        archived=None,
        github_license_spdx=None,
        paths=paths,
        read_text=_read_local,
        local_dirty=bool(dirty_proc.stdout.strip()),
        local_head_sha=head_sha,
        origin_head_sha=origin_sha,
    )


def run_validation(
    cfg: WorkspaceConfig,
    workspace_root: Path,
    mode: str = "remote",
    client: GitHubClient | None = None,
    names: list[str] | None = None,
    check_org: bool = True,
    require_team_check: bool = False,
) -> OrgValidationReport:
    """Validate all tracked repositories and org configuration."""
    selected = cfg.select_repos(names=names)
    org_errors: list[str] = []
    org_by_name: dict[str, dict[str, object]] = {}

    if mode == "remote":
        if client is None:
            raise ValueError("Remote validation requires a GitHubClient")
        if check_org and not names:
            org_repos = client.list_org_repos(cfg.workspace.org)
            org_errors, org_by_name = evaluate_org_drift(cfg, org_repos)

        def _validate_one(entry: RepoEntry) -> RepoValidationResult:
            snap = _fetch_remote_snapshot(cfg, entry, client, org_by_name.get(entry.name))
            return validate_repo_snapshot(snap, cfg.policy, require_team_check=require_team_check)

        with ThreadPoolExecutor(max_workers=min(8, max(1, len(selected)))) as pool:
            results = list(pool.map(_validate_one, selected))
    elif mode == "local":
        if check_org and client is not None and not names:
            org_repos = client.list_org_repos(cfg.workspace.org)
            org_errors, _ = evaluate_org_drift(cfg, org_repos)
        results = [
            validate_repo_snapshot(_load_local_snapshot(cfg, entry, workspace_root), cfg.policy)
            for entry in selected
        ]
    else:
        raise ValueError(f"Unsupported validation mode: {mode!r}")

    return OrgValidationReport(
        org=cfg.workspace.org,
        mode=mode,
        org_errors=org_errors,
        repo_results=results,
    )


def format_validation_table(report: OrgValidationReport) -> str:
    """Format an OrgValidationReport as a human-readable terminal table."""
    lines: list[str] = []
    if report.org_errors:
        lines.append("Organization Errors:")
        for err in report.org_errors:
            lines.append(f"  - {err}")
        lines.append("")

    rows = [
        [
            r.name,
            r.kind,
            r.branch,
            (r.commit_sha or "-")[:7],
            (r.commit_date or "-")[:19].replace("T", " "),
            r.license_status,
            r.codeowners_status,
            r.team_status,
            "PASS" if r.passed else "FAIL",
        ]
        for r in report.repo_results
    ]
    lines.append(
        format_table(
            ["REPO", "KIND", "BRANCH", "COMMIT", "COMMITTED (UTC)", "LICENSE", "CODEOWNERS", "ADMINS", "RESULT"],
            rows,
        )
    )

    failing = [r for r in report.repo_results if not r.passed]
    if failing:
        lines.append("\nFailures:")
        for res in failing:
            for err in res.errors:
                lines.append(f"  [{res.name}] {err}")

    skipped_notes = [r for r in report.repo_results if r.warnings]
    if skipped_notes:
        lines.append("\nNotes:")
        for res in skipped_notes:
            for warn in res.warnings:
                lines.append(f"  [{res.name}] {warn}")

    summary = "PASSED" if report.passed else "FAILED"
    lines.append(
        f"\nValidation {summary} ({sum(1 for r in report.repo_results if r.passed)}/"
        f"{len(report.repo_results)} repos passed, {len(report.org_errors)} org errors)"
    )
    return "\n".join(lines)


def format_validation_markdown(report: OrgValidationReport) -> str:
    """Format an OrgValidationReport as GitHub Actions Markdown summary."""
    status_emoji = "✅ PASSED" if report.passed else "❌ FAILED"
    lines = [
        f"## ExoKomodo Org Validation ({report.mode} mode) — {status_emoji}",
        "",
    ]
    if report.org_errors:
        lines.append("### Organization Drift Errors")
        for err in report.org_errors:
            lines.append(f"- {err}")
        lines.append("")

    lines.extend(
        [
            "| Repository | Kind | Newest Commit | License | CODEOWNERS | Admins | Result |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for res in report.repo_results:
        if res.commit_sha:
            commit_link = (
                f"[`{res.commit_sha[:7]}`]"
                f"(https://github.com/{report.org}/{res.name}/commit/{res.commit_sha})"
            )
        else:
            commit_link = "-"
        badge = "✅ PASS" if res.passed else "❌ FAIL"
        lines.append(
            f"| [`{res.name}`](https://github.com/{report.org}/{res.name}) | {res.kind} | "
            f"{commit_link} | `{res.license_status}` | `{res.codeowners_status}` | "
            f"`{res.team_status}` | {badge} |"
        )

    failing = [r for r in report.repo_results if not r.passed]
    if failing:
        lines.extend(["", "### Failures"])
        for res in failing:
            for err in res.errors:
                lines.append(f"- **{res.name}**: {err}")
    return "\n".join(lines) + "\n"


def report_to_json(report: OrgValidationReport) -> str:
    """Serialize an OrgValidationReport to indented JSON."""
    payload = {
        "org": report.org,
        "mode": report.mode,
        "passed": report.passed,
        "org_errors": report.org_errors,
        "repos": [
            {
                "name": r.name,
                "kind": r.kind,
                "expected_license": r.expected_license,
                "branch": r.branch,
                "commit_sha": r.commit_sha,
                "commit_date": r.commit_date,
                "passed": r.passed,
                "license_status": r.license_status,
                "codeowners_status": r.codeowners_status,
                "team_status": r.team_status,
                "errors": r.errors,
                "warnings": r.warnings,
            }
            for r in report.repo_results
        ],
    }
    return json.dumps(payload, indent=2)
