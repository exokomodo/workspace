# ExoKomodo Workspace

[![Org Validation](https://github.com/exokomodo/workspace/actions/workflows/org-validate.yml/badge.svg?branch=main)](https://github.com/exokomodo/workspace/actions/workflows/org-validate.yml)

Central AI agent workspace, config-driven repository manager, meta-planning & design hub, and daily cross-org compliance validator for [`github.com/exokomodo`](https://github.com/exokomodo).

## Purpose

ExoKomodo is a home for friends creating and maintaining free and open-source software (FOSS) for the public domain with no interest in monetizing it. As LLMs continue to erode the traditional SaaS model, ExoKomodo exists as a public-domain bastion of code to replace proprietary tools with **web apps** and **native desktop apps**, along with the languages, engines, and developer tooling behind them.

## Why No Submodules?

Git submodule pointers drift out of sync almost immediately across active repositories. Instead of submodules, `workspace` declares all tracked repositories in [`workspace.toml`](./workspace.toml) and manages them with [`scripts/ws.py`](./scripts/ws.py) (zero-dependency Python 3.11+ stdlib only):

- Clones tracked repos into gitignored `repos/<name>/` directories.
- Queries every repository in `github.com/exokomodo` directly via the GitHub REST API.
- Adds/removes tracked entries cleanly in `workspace.toml`.
- Audits the **newest commit** on every active repo's default branch daily in CI to flag license drift, missing `CODEOWNERS`, permission drift, or untracked repositories.

## Quickstart

```sh
git clone git@github.com:exokomodo/workspace.git
cd workspace

# List tracked repositories from workspace.toml
python3 scripts/ws.py list

# Query all repositories in github.com/exokomodo (compare with workspace.toml)
python3 scripts/ws.py org

# Clone missing tracked repos into repos/ and fast-forward clean default branches
python3 scripts/ws.py sync

# Validate the newest commit of every active org repository
python3 scripts/ws.py validate --mode remote
```

Or via `make`:

```sh
make help
make list
make org
make sync
make status
make validate
make test
```

## Workspace CLI (`scripts/ws.py`)

| Command | Purpose |
| --- | --- |
| `python3 scripts/ws.py list [--json]` | List repositories tracked in `workspace.toml` |
| `python3 scripts/ws.py org [--all \| --archived \| --untracked]` | Query all repositories in `github.com/exokomodo` and show tracking status |
| `python3 scripts/ws.py add <repo>... [--kind code\|content] [--sync]` | Add (or `--update`) repo entries in `workspace.toml` (supports `--all-untracked`) |
| `python3 scripts/ws.py remove <repo>... [--delete-local]` | Untrack repo(s) from `workspace.toml` |
| `python3 scripts/ws.py sync [repo...] [--tag <tag>]` | Clone missing repos into `repos/` and fast-forward clean default branches |
| `python3 scripts/ws.py status [--fetch] [--json]` | Show branch, dirty count, ahead/behind, and HEAD sync status |
| `python3 scripts/ws.py exec [--repo ...] [--tag ...] -- <cmd>` | Run a command across selected local checkouts |
| `python3 scripts/ws.py validate [--mode remote\|local]` | Run cross-org license, copyright, `CODEOWNERS`, team, and sync validation |

## Tracked Repositories

| Repository | Kind | License | Purpose |
| --- | --- | --- | --- |
| [`.github`](https://github.com/exokomodo/.github) | `content` | `CC0-1.0` | Organization profile and public-domain charter |
| [`arcade`](https://github.com/exokomodo/arcade) | `code` | `MIT-0` | Playable games showcase (`rogue-type`, `komodo-demo`) |
| [`clython`](https://github.com/exokomodo/clython) | `code` | `MIT-0` | Python 3.12 interpreter implemented in Common Lisp |
| [`exokomodo.com`](https://github.com/exokomodo/exokomodo.com) | `code` | `MIT-0` | Web app (`.NET 10` Blazor WebAssembly + custom C# P5 wrapper) |
| [`nomos`](https://github.com/exokomodo/nomos) | `code` | `MIT-0` | C23 capability microkernel, `NIR` bytecode AOT runtime, `DRON v2` IPC & Datalog store, semantic compositor, and `nsh` Lisp-1 shell |
| [`rhema`](https://github.com/exokomodo/rhema) | `code` | `MIT-0` | Zero-Quicklisp Common Lisp Datalog, rollback, DRON, Obsidian, MCP |
| [`skills`](https://github.com/exokomodo/skills) | `code` | `MIT-0` | Reusable AI agent skills and plugins |
| [`spigot`](https://github.com/exokomodo/spigot) | `code` | `MIT-0` | Self-hosted RSS manager and publisher web app |
| [`summa`](https://github.com/exokomodo/summa) | `code` | `MIT-0` | C23 stdlib monorepo (`dron`, `spirv`, `scheme`), `komodo`, `bred`, `daybreak` |
| [`templates`](https://github.com/exokomodo/templates) | `code` | `MIT-0` | Unified multi-language project templates (`c`, `cpp`, `golang`, `lua`, `python`, `rust`, `typescript`) |
| [`workspace`](https://github.com/exokomodo/workspace) | `code` | `MIT-0` | Self-tracked AI workspace, repo manager, planning hub, and daily validator |

## AI Workspace & Meta-Planning

- [`AGENTS.md`](./AGENTS.md) & [`CLAUDE.md`](./CLAUDE.md): Agent entry points covering org architecture, licensing rules, and tooling.
- [`planning/`](./planning/README.md): Meta-planning, pre-planning proposals (`planning/proposals/`), cross-repo architectural designs (`planning/designs/`), roadmaps (`planning/ROADMAP.md`), and Architecture Decision Records (`planning/decisions/`).
- Individual feature bugs and repo-scoped implementation tickets still live on each repository's own GitHub issue board—`workspace/planning/` coordinates cross-repo work and early pre-planning before issues are filed.

## Daily Cross-Org Validation

[`.github/workflows/org-validate.yml`](./.github/workflows/org-validate.yml) runs once per day (`0 8 * * *` UTC) and inspects the newest commit on the default branch of every non-archived repository in `github.com/exokomodo`:

- **Org coverage:** Fails if any non-archived org repo is missing from `workspace.toml`, if a tracked repo was archived/deleted, or if default branches drift.
- **Public-domain licensing:** Enforces `MIT-0` (`Copyright 2026 ExoKomodo`) across code repositories and package manifests (`Cargo.toml`, `pyproject.toml`, `package.json`, `*.asd`, `plugin.json`), and `CC0-1.0` across non-code repositories (`.github`).
- **Governance:** Enforces `* @exokomodo/admins` in `CODEOWNERS` on every active repo and checks `@exokomodo/admins` `Admin` collaborator permissions (note: in GitHub Actions, set repository secret `ORG_READ_TOKEN` if you want Actions to strictly enforce cross-repo team membership queries, as the default repo-scoped `GITHUB_TOKEN` lacks org team read access across other repos).
- **Local checkout freshness:** Running `python3 scripts/ws.py validate --mode local` flags local `repos/<name>` checkouts that are dirty or out of sync with `origin/<branch>`.

## License

Code, scripts, and tooling in this repository are licensed under [MIT No Attribution (MIT-0)](./LICENSE) (`Copyright 2026 ExoKomodo`). Non-code documentation, designs, and planning material are dedicated to the public domain under `CC0-1.0`.
