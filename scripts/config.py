"""TOML configuration loader, serializer, and data model for workspace.toml."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

VALID_KINDS = ("code", "content")
VALID_PROTOCOLS = ("https", "ssh")


@dataclass(slots=True)
class WorkspaceSettings:
    """Global workspace repository settings."""

    org: str = "exokomodo"
    checkout_dir: str = "repos"
    clone_protocol: str = "https"


@dataclass(slots=True)
class OrgPolicy:
    """Organization-wide licensing and governance policy."""

    code_license: str = "MIT-0"
    content_license: str = "CC0-1.0"
    copyright_year: int = 2026
    copyright_owner: str = "ExoKomodo"
    codeowners_team: str = "@exokomodo/admins"
    admin_team_slug: str = "admins"
    require_all_non_archived_tracked: bool = True


@dataclass(slots=True)
class RepoEntry:
    """Tracked repository entry inside workspace.toml."""

    name: str
    kind: str = "code"
    branch: str = "main"
    description: str = ""
    tags: list[str] = field(default_factory=list)
    ignored_paths: list[str] = field(default_factory=list)
    self: bool = False

    def expected_license(self, policy: OrgPolicy) -> str:
        """Return the expected SPDX license identifier for this repo."""
        return policy.content_license if self.kind == "content" else policy.code_license

    def clone_url(self, org: str, protocol: str) -> str:
        """Return the remote clone URL for this repository."""
        if protocol == "ssh":
            return f"git@github.com:{org}/{self.name}.git"
        if protocol == "https":
            return f"https://github.com/{org}/{self.name}.git"
        raise ValueError(f"Unsupported clone protocol: {protocol!r}")

    def local_path(self, workspace_root: Path, checkout_dir: str) -> Path:
        """Return the local directory path for this repository."""
        if self.self:
            return workspace_root
        return workspace_root / checkout_dir / self.name


@dataclass(slots=True)
class WorkspaceConfig:
    """Top-level configuration parsed from workspace.toml."""

    workspace: WorkspaceSettings
    policy: OrgPolicy
    repos: list[RepoEntry]

    def sorted_repos(self) -> list[RepoEntry]:
        """Return tracked repositories sorted deterministically by name."""
        return sorted(self.repos, key=lambda r: r.name.lower())

    def get_repo(self, name: str) -> RepoEntry | None:
        """Find a tracked repository by exact or case-insensitive name."""
        for repo in self.repos:
            if repo.name == name:
                return repo
        lowered = name.lower()
        for repo in self.repos:
            if repo.name.lower() == lowered:
                return repo
        return None

    def repo_names(self) -> set[str]:
        """Return the set of tracked repository names."""
        return {repo.name for repo in self.repos}

    def upsert_repo(self, entry: RepoEntry, update: bool = False) -> str:
        """Add or update a tracked repository entry; return 'added' or 'updated'."""
        existing = self.get_repo(entry.name)
        if existing is not None:
            if not update:
                raise ValueError(f"Repository {entry.name!r} is already tracked in workspace.toml")
            existing.kind = entry.kind
            existing.branch = entry.branch
            existing.description = entry.description
            existing.tags = list(entry.tags)
            existing.ignored_paths = list(entry.ignored_paths)
            existing.self = entry.self
            self.repos = self.sorted_repos()
            return "updated"
        self.repos.append(entry)
        self.repos = self.sorted_repos()
        return "added"

    def remove_repo(self, name: str) -> RepoEntry:
        """Remove a tracked repository entry or raise KeyError if not present."""
        existing = self.get_repo(name)
        if existing is None:
            raise KeyError(f"Repository {name!r} is not tracked in workspace.toml")
        if existing.self:
            raise ValueError(f"Cannot remove self-tracked workspace entry {existing.name!r}")
        self.repos = [r for r in self.repos if r.name != existing.name]
        return existing

    def select_repos(
        self,
        names: Iterable[str] | None = None,
        tags: Iterable[str] | None = None,
        include_self: bool = True,
    ) -> list[RepoEntry]:
        """Filter tracked repositories by optional names and/or tags."""
        selected = self.sorted_repos()
        if not include_self:
            selected = [r for r in selected if not r.self]
        if names:
            wanted = list(names)
            by_name = {r.name: r for r in selected}
            missing = [n for n in wanted if n not in by_name]
            if missing:
                raise KeyError(f"Unknown tracked repo(s): {', '.join(missing)}")
            selected = [r for r in selected if r.name in set(wanted)]
        if tags:
            tag_set = set(tags)
            selected = [r for r in selected if tag_set & set(r.tags)]
        return selected


def _validate_entry(entry: RepoEntry) -> None:
    if not entry.name.strip():
        raise ValueError("Repository entry name cannot be empty")
    if entry.kind not in VALID_KINDS:
        raise ValueError(
            f"Invalid repo kind {entry.kind!r} for {entry.name!r}; expected one of {VALID_KINDS}"
        )
    if not entry.branch.strip():
        raise ValueError(f"Repository branch cannot be empty for {entry.name!r}")


def load_config(path: Path) -> WorkspaceConfig:
    """Load and validate a workspace.toml configuration file."""
    raw = tomllib.loads(path.read_text(encoding="utf-8"))

    ws_raw = raw.get("workspace", {})
    ws = WorkspaceSettings(
        org=str(ws_raw.get("org", "exokomodo")),
        checkout_dir=str(ws_raw.get("checkout_dir", "repos")),
        clone_protocol=str(ws_raw.get("clone_protocol", "https")),
    )
    if ws.clone_protocol not in VALID_PROTOCOLS:
        raise ValueError(
            f"Invalid clone_protocol {ws.clone_protocol!r}; expected one of {VALID_PROTOCOLS}"
        )

    pol_raw = raw.get("policy", {})
    policy = OrgPolicy(
        code_license=str(pol_raw.get("code_license", "MIT-0")),
        content_license=str(pol_raw.get("content_license", "CC0-1.0")),
        copyright_year=int(pol_raw.get("copyright_year", 2026)),
        copyright_owner=str(pol_raw.get("copyright_owner", "ExoKomodo")),
        codeowners_team=str(pol_raw.get("codeowners_team", "@exokomodo/admins")),
        admin_team_slug=str(pol_raw.get("admin_team_slug", "admins")),
        require_all_non_archived_tracked=bool(
            pol_raw.get("require_all_non_archived_tracked", True)
        ),
    )

    repos: list[RepoEntry] = []
    seen: set[str] = set()
    for item in raw.get("repos", []):
        entry = RepoEntry(
            name=str(item["name"]),
            kind=str(item.get("kind", "code")),
            branch=str(item.get("branch", "main")),
            description=str(item.get("description", "")),
            tags=[str(t) for t in item.get("tags", [])],
            ignored_paths=[str(p).strip("/") for p in item.get("ignored_paths", [])],
            self=bool(item.get("self", False)),
        )
        _validate_entry(entry)
        if entry.name in seen:
            raise ValueError(f"Duplicate repository entry {entry.name!r} in {path}")
        seen.add(entry.name)
        repos.append(entry)

    return WorkspaceConfig(workspace=ws, policy=policy, repos=repos)


def _toml_str(value: str) -> str:
    """Escape a Python string as a basic TOML string literal."""
    out = ['"']
    for ch in value:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\b":
            out.append("\\b")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\f":
            out.append("\\f")
        elif ch == "\r":
            out.append("\\r")
        elif ord(ch) < 0x20:
            out.append(f"\\u{ord(ch):04x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _toml_str_list(items: Iterable[str]) -> str:
    return "[" + ", ".join(_toml_str(item) for item in items) + "]"


def dump_config(cfg: WorkspaceConfig) -> str:
    """Serialize WorkspaceConfig to deterministic, valid TOML."""
    lines: list[str] = [
        "# ExoKomodo Workspace Configuration",
        "# Managed via `python3 scripts/ws.py` (Python 3.11+ stdlib only).",
        "",
        "[workspace]",
        f"org = {_toml_str(cfg.workspace.org)}",
        f"checkout_dir = {_toml_str(cfg.workspace.checkout_dir)}",
        f"clone_protocol = {_toml_str(cfg.workspace.clone_protocol)}",
        "",
        "[policy]",
        f"code_license = {_toml_str(cfg.policy.code_license)}",
        f"content_license = {_toml_str(cfg.policy.content_license)}",
        f"copyright_year = {cfg.policy.copyright_year}",
        f"copyright_owner = {_toml_str(cfg.policy.copyright_owner)}",
        f"codeowners_team = {_toml_str(cfg.policy.codeowners_team)}",
        f"admin_team_slug = {_toml_str(cfg.policy.admin_team_slug)}",
        (
            "require_all_non_archived_tracked = "
            + ("true" if cfg.policy.require_all_non_archived_tracked else "false")
        ),
    ]

    for repo in cfg.sorted_repos():
        _validate_entry(repo)
        lines.extend(
            [
                "",
                "[[repos]]",
                f"name = {_toml_str(repo.name)}",
                f"kind = {_toml_str(repo.kind)}",
                f"branch = {_toml_str(repo.branch)}",
            ]
        )
        if repo.self:
            lines.append("self = true")
        if repo.description:
            lines.append(f"description = {_toml_str(repo.description)}")
        if repo.tags:
            lines.append(f"tags = {_toml_str_list(repo.tags)}")
        if repo.ignored_paths:
            lines.append(f"ignored_paths = {_toml_str_list(repo.ignored_paths)}")

    lines.append("")
    return "\n".join(lines)


def save_config(cfg: WorkspaceConfig, path: Path) -> None:
    """Validate round-trip TOML serialization and write workspace.toml."""
    rendered = dump_config(cfg)
    tomllib.loads(rendered)
    path.write_text(rendered, encoding="utf-8")
