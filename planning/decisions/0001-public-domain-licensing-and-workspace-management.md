# ADR 0001: Public-Domain Licensing (`MIT-0` / `CC0-1.0`), Admin Governance, and Config-Driven Workspace

- **Date:** 2026-12-17
- **Status:** Accepted

## Context

ExoKomodo builds free and open-source software for the public domain with no monetization goals, focusing on web apps, native desktop apps, and foundational tooling that outlast SaaS. Previously:

1. Active repositories had mixed licenses (`MIT`, `CC0-1.0`, `MIT-0`, or missing `LICENSE` files) and inconsistent copyright owners.
2. `CODEOWNERS` and `@exokomodo/admins` team collaborator permissions were missing across most active repositories.
3. `exokomodo/workspace` pinned active repositories via Git submodules, causing gitlink pointers to drift behind upstream `main` on every commit.

## Decision

1. **Public-Domain Licensing:**
   - **All code** (`code` repos, scripts, libraries, templates, web apps, desktop apps) uses **MIT No Attribution (`MIT-0`)** with `Copyright 2026 ExoKomodo`.
   - **All non-code material & data** (`content` repos such as `.github`, documentation, datasets, and document transcriptions) uses **CC0 1.0 Universal (`CC0-1.0`)**.
   - Vendored upstream third-party dependencies keep their original licenses in explicitly ignored subpaths (`ignored_paths` in `workspace.toml`).
2. **Governance:**
   - Every active repository assigns `* @exokomodo/admins` in `CODEOWNERS` (`.github/CODEOWNERS`, or root `CODEOWNERS` in `.github`).
   - Every active repository grants the `@exokomodo/admins` team `Admin` collaborator permission.
3. **Config-Driven Workspace (No Submodules):**
   - Remove all Git submodules from `exokomodo/workspace`.
   - Track active repositories declaratively in `workspace.toml` and manage clones, syncs, org queries, and cross-org validation using the stdlib-only Python CLI (`scripts/ws.py`).
   - Run cross-org validation daily via GitHub Actions (`.github/workflows/org-validate.yml`) inspecting the newest commit on every active repository's default branch.

## Consequences

- Agents and contributors no longer fight stale submodule pointers or external pip/toolchain dependencies to manage the org workspace.
- Any new non-archived repository created under `github.com/exokomodo` must be registered in `workspace.toml` (`python3 scripts/ws.py add <name>`) and comply with `MIT-0`/`CC0-1.0` and `@exokomodo/admins` ownership rules; otherwise the daily validation workflow flags the drift.
