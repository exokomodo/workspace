# ExoKomodo Cross-Org Roadmap

ExoKomodo builds public-domain FOSS alternatives to proprietary SaaS tools—prioritizing **web apps** and **native desktop apps**, supported by minimal-dependency languages, engines, and AI tooling.

## Strategic Pillars

### 1. Public-Domain Web Apps (Replacing Hosted SaaS)

- [`spigot`](https://github.com/exokomodo/spigot): Self-hosted TypeScript + SQLite RSS manager and feed publisher.
- [`exokomodo.com`](https://github.com/exokomodo/exokomodo.com): `.NET 10` Blazor WebAssembly showcase and interactive canvas tooling.

### 2. Native Desktop Apps, Engines & Systems Tooling

- [`summa`](https://github.com/exokomodo/summa): Zero-dependency C23 standard library (`dron`, `spirv`, `scheme`), `komodo` SDL3 GPU engine, `bred` graphical mini-Emacs, and `daybreak` C23 compiler.
- [`arcade`](https://github.com/exokomodo/arcade): Playable games and interactive native showcases (`rogue-type`, `komodo-demo`).

### 3. Symbolic AI Infrastructure & Developer Workflows

- [`rhema`](https://github.com/exokomodo/rhema) & [`clython`](https://github.com/exokomodo/clython): Pure-ASDF Common Lisp symbolic reasoning (Datalog, rollback, DRON, Obsidian, MCP) and Python-in-Lisp interop.
- [`skills`](https://github.com/exokomodo/skills): Reusable AI agent skills (`cuj-design`, `source-signal-audio`, `audio-documentary`, `ralph`).
- [`templates`](https://github.com/exokomodo/templates): Multi-language project templates pre-configured with `MIT-0`, `CODEOWNERS`, formatting, and CI.
- [`workspace`](https://github.com/exokomodo/workspace): Config-driven repo management (`workspace.toml`), meta-planning hub, and daily cross-org compliance checks.

## How to Propose New Projects

1. Draft a proposal in [`planning/proposals/`](./proposals/README.md) using [`proposals/TEMPLATE.md`](./proposals/TEMPLATE.md).
2. Write a cross-repo design in [`planning/designs/`](./designs/README.md) if multiple repos or shared contracts are involved.
3. Scaffold new repositories with [`exokomodo/templates`](https://github.com/exokomodo/templates) (`MIT-0`, `Copyright 2026 ExoKomodo`, `@exokomodo/admins` `CODEOWNERS`).
4. Register new repositories in `workspace.toml` via `python3 scripts/ws.py add <name> --sync` and grant `@exokomodo/admins` Admin permission.
5. Track per-repo execution on the repository's own GitHub issue board.
