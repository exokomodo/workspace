"""Minimal stdlib-only GitHub REST API client for ExoKomodo workspace tools."""

from __future__ import annotations

import base64
import json
import os
import re
import ssl
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

_NEXT_LINK_RE = re.compile(r'<([^>]+)>;\s*rel="next"')


class GitHubAPIError(RuntimeError):
    """Error raised when a GitHub API request fails."""

    def __init__(self, status: int, url: str, message: str) -> None:
        self.status = status
        self.url = url
        self.message = message
        super().__init__(f"GitHub API HTTP {status} for {url}: {message}")


def resolve_github_token(explicit_token: str | None = None) -> str | None:
    """Resolve a GitHub token from explicit arg, env vars, or `gh auth token`."""
    if explicit_token:
        return explicit_token.strip() or None
    for env_var in ("GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(env_var, "").strip()
        if value:
            return value
    try:
        proc = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0:
            token = proc.stdout.strip()
            if token:
                return token
    except (FileNotFoundError, subprocess.SubprocessError):
        pass
    return None


def _build_ssl_context() -> ssl.SSLContext:
    """Build a verified SSLContext, falling back to OS CA bundles when Python lacks one."""
    defaults = ssl.get_default_verify_paths()
    if defaults.cafile or defaults.capath:
        return ssl.create_default_context()
    for candidate in (
        "/etc/ssl/cert.pem",
        "/etc/ssl/certs/ca-certificates.crt",
        "/etc/pki/tls/certs/ca-bundle.crt",
        "/opt/homebrew/etc/openssl@3/cert.pem",
        "/usr/local/etc/openssl@3/cert.pem",
    ):
        if os.path.isfile(candidate):
            return ssl.create_default_context(cafile=candidate)
    return ssl.create_default_context()


class GitHubClient:
    """Thin GitHub REST v3 client implemented with urllib.request."""

    def __init__(
        self,
        token: str | None = None,
        api_base: str = "https://api.github.com",
        timeout: float = 30.0,
    ) -> None:
        self.token = resolve_github_token(token)
        self.api_base = api_base.rstrip("/")
        self.timeout = timeout
        self._ssl_context = _build_ssl_context()

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "exokomodo-workspace",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _request_json(self, path_or_url: str) -> tuple[Any, dict[str, str]]:
        url = (
            path_or_url
            if path_or_url.startswith(("http://", "https://"))
            else f"{self.api_base}/{path_or_url.lstrip('/')}"
        )
        req = urllib.request.Request(url, headers=self._headers(), method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._ssl_context) as resp:
                raw = resp.read().decode("utf-8")
                headers = {k.lower(): v for k, v in resp.headers.items()}
                return (json.loads(raw) if raw else None), headers
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            msg = body
            try:
                parsed = json.loads(body)
                if isinstance(parsed, dict) and "message" in parsed:
                    msg = str(parsed["message"])
            except json.JSONDecodeError:
                pass
            raise GitHubAPIError(exc.code, url, msg) from exc
        except urllib.error.URLError as exc:
            raise GitHubAPIError(0, url, str(exc.reason)) from exc

    def _paginate(self, path: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        next_url: str | None = path
        while next_url:
            payload, headers = self._request_json(next_url)
            if not isinstance(payload, list):
                raise GitHubAPIError(0, next_url, f"Expected list payload, got {type(payload).__name__}")
            results.extend(payload)
            link_header = headers.get("link", "")
            match = _NEXT_LINK_RE.search(link_header)
            next_url = match.group(1) if match else None
        return results

    def list_org_repos(self, org: str) -> list[dict[str, Any]]:
        """List all repositories belonging to an organization."""
        return self._paginate(f"/orgs/{urllib.parse.quote(org)}/repos?type=all&per_page=100")

    def get_repo(self, org: str, repo: str) -> dict[str, Any]:
        """Fetch metadata for a single repository."""
        data, _ = self._request_json(f"/repos/{urllib.parse.quote(org)}/{urllib.parse.quote(repo)}")
        return dict(data)

    def get_branch(self, org: str, repo: str, branch: str) -> dict[str, Any]:
        """Fetch branch metadata including the newest commit SHA and tree SHA."""
        q_branch = urllib.parse.quote(branch, safe="")
        data, _ = self._request_json(
            f"/repos/{urllib.parse.quote(org)}/{urllib.parse.quote(repo)}/branches/{q_branch}"
        )
        return dict(data)

    def get_tree(self, org: str, repo: str, tree_sha: str, recursive: bool = True) -> dict[str, Any]:
        """Fetch a git tree object at the given SHA."""
        suffix = "?recursive=1" if recursive else ""
        data, _ = self._request_json(
            f"/repos/{urllib.parse.quote(org)}/{urllib.parse.quote(repo)}/git/trees/{tree_sha}{suffix}"
        )
        return dict(data)

    def get_blob_text(self, org: str, repo: str, blob_sha: str) -> str:
        """Fetch and UTF-8 decode a git blob object by SHA."""
        data, _ = self._request_json(
            f"/repos/{urllib.parse.quote(org)}/{urllib.parse.quote(repo)}/git/blobs/{blob_sha}"
        )
        if data.get("encoding") == "base64":
            raw = base64.b64decode(data.get("content", ""))
            return raw.decode("utf-8", errors="replace")
        return str(data.get("content", ""))

    def get_repo_teams(self, org: str, repo: str) -> list[dict[str, Any]]:
        """List teams with access to a repository."""
        return self._paginate(
            f"/repos/{urllib.parse.quote(org)}/{urllib.parse.quote(repo)}/teams?per_page=100"
        )
