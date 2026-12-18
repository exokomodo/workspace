# ExoKomodo Cross-Org Roadmap

ExoKomodo builds public-domain FOSS alternatives to proprietary SaaS tools—prioritizing **web apps** and **native desktop apps**, supported by minimal-dependency languages, engines, and AI tooling.

## Strategic Pillars

### 1. Public-Domain Web Apps (Replacing Hosted SaaS)

- [`spigot`](https://github.com/exokomodo/spigot): Self-hosted TypeScript + SQLite RSS manager and feed publisher.
- [`exokomodo.com`](https://github.com/exokomodo/exokomodo.com): `.NET 10` Blazor WebAssembly showcase and interactive canvas tooling.

### 2. Native Desktop Apps, Engines & Systems Tooling

- [`summa`](https://github.com/exokomodo/summa): Zero-dependency C23 standard library (`dron`, `spirv`, `scheme`), `komodo` SDL3 GPU engine, `bred` graphical mini-Emacs, and `daybreak` C23 compiler.
- [`arcade`](https://github.com/exokomodo/arcade): Playable games and interactive native showcases (`rogue-type`, `komodo-demo`).
- [`vigil`](https://github.com/exokomodo/vigil): Public-domain, self-hostable cross-platform accountability and content blocker (Rust core/daemons/server + TypeScript portal + thin iOS/Android shims).

### 3. Symbolic AI Infrastructure & Developer Workflows

- [`lysis`](https://github.com/exokomodo/lysis): Go single-binary AI reverse-engineering, clean-room firewall, and re-implementation toolkit built on `organon`.
- [`organon`](https://github.com/exokomodo/organon): Local-first AI work-graph engine, official `go-sdk` MCP server, XDG-stored SQLite WAL, and live web visualizer.
- [`rhema`](https://github.com/exokomodo/rhema) & [`clython`](https://github.com/exokomodo/clython): Pure-ASDF Common Lisp symbolic reasoning (Datalog, rollback, DRON, Obsidian, MCP) and Python-in-Lisp interop.
- [`skills`](https://github.com/exokomodo/skills): Reusable AI agent skills (`cuj-design`, `source-signal-audio`, `audio-documentary`, `ralph`).
- [`templates`](https://github.com/exokomodo/templates): Multi-language project templates pre-configured with `MIT-0`, `CODEOWNERS`, formatting, and CI.
- [`workspace`](https://github.com/exokomodo/workspace): Config-driven repo management (`workspace.toml`), meta-planning hub, and daily cross-org compliance checks.

## Active Proposals & Designs

- **`vigil`** (*Accepted / Ready for Implementation*) — [`exokomodo/vigil`](https://github.com/exokomodo/vigil) · [Proposal 0001](./proposals/0001-vigil.md) · [Design 0001](./designs/0001-vigil.md) — Public-domain, self-hostable cross-platform accountability & content blocker (single monorepo with `MIT-0` Rust core/daemons/built-in MDM server + TypeScript portal + thin iOS/Android shims and `CC0-1.0` `data/`; strictly metadata-only alerts; replaces Covenant Eyes / Victory Shield).
- **`organon`** (*Accepted / Ready for Implementation*) — [`exokomodo/organon`](https://github.com/exokomodo/organon) · [Proposal 0002](./proposals/0002-organon.md) · [Design 0002](./designs/0002-organon.md) — Local-first AI work-graph engine, official `go-sdk` MCP server, XDG-stored SQLite WAL with native v1 MVP clean-room isolation, compiled TypeScript live web visualizer, and `exokomodo/skills` companion skill (Go + `//go:embed`).
- **`lysis`** (*Accepted / Ready for Implementation*) — [`exokomodo/lysis`](https://github.com/exokomodo/lysis) · [Proposal 0003](./proposals/0003-lysis.md) · [Design 0003](./designs/0003-lysis.md) — AI reverse-engineering, clean-room analysis, and re-implementation (REA) toolkit built on `organon` (Go single binary + `lysis-adapter.v1` subprocess RE adapters + `exokomodo/skills` companion skill).

## How to Propose New Projects

1. Draft a proposal in [`planning/proposals/`](./proposals/README.md) using [`proposals/TEMPLATE.md`](./proposals/TEMPLATE.md).
2. Write a cross-repo design in [`planning/designs/`](./designs/README.md) if multiple repos or shared contracts are involved.
3. Scaffold new repositories with [`exokomodo/templates`](https://github.com/exokomodo/templates) (`MIT-0`, `Copyright 2026 ExoKomodo`, `@exokomodo/admins` `CODEOWNERS`).
4. Register new repositories in `workspace.toml` via `python3 scripts/ws.py add <name> --sync` and grant `@exokomodo/admins` Admin permission.
5. Track per-repo execution on the repository's own GitHub issue board.
