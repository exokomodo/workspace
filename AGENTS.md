# ExoKomodo AI Agent Workspace (`AGENTS.md`)

Welcome to [`exokomodo/workspace`](https://github.com/exokomodo/workspace) — the AI agent workspace, config-driven repository manager, meta-planning & design hub, and cross-org compliance validator for `github.com/exokomodo`.

## Mission & Purpose

ExoKomodo exists for friends building and maintaining free and open-source software (FOSS) dedicated to the public domain, with zero interest in monetizing it.

As LLMs continue to erode the traditional SaaS model, ExoKomodo acts as a public-domain bastion of code to replace proprietary software and services with **web apps** and **native desktop apps**—alongside the programming languages, engines, developer tools, and foundational libraries behind them.

## Repository Layout & Configuration

This workspace intentionally **does not use Git submodules** (which drift out of sync). Instead, tracked repositories are declared in [`workspace.toml`](./workspace.toml) and managed with the zero-dependency Python 3.11+ CLI at [`scripts/ws.py`](./scripts/ws.py).

- `workspace.toml` — Source of truth for org settings, public-domain policy, and tracked `[[repos]]`.
- `repos/<name>/` — Gitignored local checkouts managed via `python3 scripts/ws.py sync` (or cloned alongside `workspace`).
- `scripts/` — Stdlib-only Python manager (`ws.py`, `config.py`, `github_api.py`, `manager.py`, `validator.py`).
- `tests/` — Stdlib unit test suite (`python3 -m unittest discover -s tests -v`).
- `planning/` — Cross-repo meta-planning, pre-planning, architectural designs, and decision records (ADRs).

### Tracked Active Repositories

| Repo | Kind | Purpose |
| --- | --- | --- |
| `.github` | `content` (`CC0-1.0`) | Org profile (`profile/README.md`) & public-domain charter |
| `arcade` | `code` (`MIT-0`) | Playable games showcase (`rogue-type`, `komodo-demo`) |
| `clython` | `code` (`MIT-0`) | Python 3.12 interpreter implemented in Common Lisp |
| `ergasterion` | `code` (`MIT-0`) | Local-first agent factory for T3 Code: live dashboard and autonomous issue dispatch |
| `exokomodo.com` | `code` (`MIT-0`) | Web app (`.NET 10` Blazor WebAssembly + C# P5 wrapper) |
| `iac` | `code` (`MIT-0`) | DigitalOcean and Porkbun DNS infrastructure managed with Terraform |
| `lysis` | `code` (`MIT-0`) | AI reverse-engineering, clean-room analysis, and re-implementation toolkit built on Organon |
| `nomos` | `code` (`MIT-0`) | C23 capability microkernel, `NIR` bytecode AOT runtime, `DRON v2` IPC & Datalog store, semantic compositor, and `nsh` Lisp-1 shell |
| `organon` | `code` (`MIT-0`) | Local-first AI work-graph engine, MCP server, and live web visualizer |
| `pi-local-models` | `code` (`MIT-0`) | Drop-in local open-weight GGUF runner (`llama.cpp` router) + Pi / T3 Code configuration |
| `quietbook` | `code` (`MIT-0`) | Calm, offline, keyboard-first computer environment for kids, built on Summa and NixOS |
| `rhema` | `code` (`MIT-0`) | Zero-Quicklisp Common Lisp Datalog, rollback store, DRON, Obsidian, MCP |
| `sembench` | `code` (`MIT-0`) | What AI coding work costs in tokens, across agents and models |
| `skills` | `code` (`MIT-0`) | Reusable AI agent skills and plugins (`cuj-design`, `av-ai`, `organon`, `lysis`, `ralph`) |
| `spigot` | `code` (`MIT-0`) | Self-hosted RSS manager & publisher web app |
| `summa` | `code` (`MIT-0`) | C23 stdlib monorepo (`dron`, `spirv`, `scheme`), `komodo` SDL3 GPU engine, `bred`, `daybreak` |
| `templates` | `code` (`MIT-0`) | Multi-language project templates (`c`, `cpp`, `golang`, `lua`, `python`, `rust`, `typescript`) |
| `vigil` | `code` (`MIT-0`) | Public-domain, self-hostable cross-platform accountability & content blocker (Rust + TS) |
| `workspace` | `code` (`MIT-0`) | Self-tracked AI workspace, repo manager, planning hub, and daily validator |

## Organization Rules & Compliance Policy

Every non-archived repository in `github.com/exokomodo` must comply with these rules at its newest commit on its default branch:

1. **Code License (`MIT-0` / MIT No Attribution):**
   - Applies to all code repositories, libraries, scripts, templates, web apps, and native desktop apps.
   - Root `LICENSE` must contain `MIT No Attribution` and `Copyright 2026 ExoKomodo` (not regular MIT with an attribution notice).
   - Package manifests (`Cargo.toml`, `pyproject.toml`, `package.json`, `*.asd`, `plugin.json`) must declare `MIT-0`.
2. **Non-Code Material & Data (`CC0-1.0`):**
   - Applies to non-code repositories (such as `.github`) and non-code material/data we produce (documentation, writing, transcriptions of documents, datasets, original non-code assets).
3. **Code Ownership (`CODEOWNERS`):**
   - `.github/CODEOWNERS` (or root `CODEOWNERS` inside `.github`) must contain `* @exokomodo/admins`.
4. **Repository Collaborators:**
   - The `@exokomodo/admins` team must have `Admin` permission on every non-archived repository.
5. **No Untracked Active Repos:**
   - Any new non-archived repo in `github.com/exokomodo` must be tracked in `workspace.toml` (add via `python3 scripts/ws.py add <name>`).
6. **Vendored Third-Party Exceptions:**
   - Never overwrite upstream third-party licenses in explicitly excluded subpaths (`ignored_paths` in `workspace.toml`, e.g., `clython/tests/conformance`, `exokomodo.com/src/Client/wwwroot/css/open-iconic`, `spigot/public/vendor`).
7. **Approved Workspace Languages ([ADR 0002](./planning/decisions/0002-approved-workspace-languages.md)):**
   - New projects and tooling MUST use one of **Go**, **Python**, **TypeScript**, **Rust**, **C**, or ExoKomodo's own **Scheme** (only inside `summa`), with razor-thin OS-mandated shims (Swift/Kotlin) delegating core logic to approved-language libraries where mobile/Apple SDKs require native entrypoints.

## CLI Quick Reference

```sh
# List tracked repositories
python3 scripts/ws.py list

# Query all repositories in github.com/exokomodo (compare with workspace.toml)
python3 scripts/ws.py org
python3 scripts/ws.py org --untracked

# Add a new repo to workspace.toml (and optionally clone it)
python3 scripts/ws.py add <repo-name> --sync

# Clone missing repos & fast-forward clean default branches
python3 scripts/ws.py sync

# Check local checkout status across all tracked repos
python3 scripts/ws.py status --fetch

# Run a command across selected local checkouts
python3 scripts/ws.py exec --tag lisp -- git status -sb

# Cross-org validation against the newest remote commits
python3 scripts/ws.py validate --mode remote

# Local validation (checks local files and detects out-of-sync checkouts)
python3 scripts/ws.py validate --mode local
```

## Meta-Planning vs Per-Repo Issue Boards

- **Use `planning/` in `exokomodo/workspace`** for cross-project proposals, early pre-planning, architectural designs spanning multiple repos, and org-wide Architecture Decision Records (ADRs). See [`planning/README.md`](./planning/README.md).
- **Use each repository's own GitHub issue board** for scoped feature implementation, bug reports, and per-repo execution tracking. Once a design here is ready to build, break it down into issues in the target repository (or repositories) and link back to the `workspace` design doc.

## Commit & Pull Request Conventions

- Use `git commit -s` (`Signed-off-by:`) when committing across ExoKomodo repositories (`summa` enforces this via hook).
- Never push directly to protected `main` branches (`summa`, `clython`, `spigot`, `exokomodo.com`, `rhema`, `vigil`, `organon`, `lysis`, `skills`, `templates`, `workspace`, `iac`, `sembench`); open PRs and verify CI passes.
- Before pushing changes to `workspace`, run `make check` (`python3 -m unittest discover -s tests -v` + CLI smoke checks).
