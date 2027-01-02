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
- [`nomos`](https://github.com/exokomodo/nomos): Public-domain capability microkernel, `NIR` bytecode install-time AOT runtime, zero-parse `DRON v2` arena IPC & Datalog object store, immediate-mode semantic UI compositor with Day-1 AI agent control, and Lisp-1 shell (`C23` + `Scheme`).

### 3. Symbolic AI Infrastructure & Developer Workflows

- [`lysis`](https://github.com/exokomodo/lysis): Go single-binary AI reverse-engineering, clean-room firewall, and re-implementation toolkit built on `organon`.
- [`organon`](https://github.com/exokomodo/organon): Local-first AI work-graph engine, official `go-sdk` MCP server, XDG-stored SQLite WAL, and live web visualizer.
- [`rhema`](https://github.com/exokomodo/rhema) & [`clython`](https://github.com/exokomodo/clython): Pure-ASDF Common Lisp symbolic reasoning (Datalog, rollback, DRON, Obsidian, MCP) and Python-in-Lisp interop.
- [`skills`](https://github.com/exokomodo/skills): Reusable AI agent skills (`cuj-design`, `source-signal-audio`, `audio-documentary`, `ralph`, `organon`, `lysis`).
- [`templates`](https://github.com/exokomodo/templates): Multi-language project templates pre-configured with `MIT-0`, `CODEOWNERS`, formatting, and CI.
- [`workspace`](https://github.com/exokomodo/workspace): Config-driven repo management (`workspace.toml`), meta-planning hub, and daily cross-org compliance checks.

## Active Proposals, Designs & Implementation Status

- **`vigil`** (*Phases 0–4 Implemented*) — [`exokomodo/vigil`](https://github.com/exokomodo/vigil) · [Proposal 0001](./proposals/0001-vigil.md) · [Design 0001](./designs/0001-vigil.md) — Public-domain, self-hostable cross-platform accountability & content blocker (`MIT-0` Rust `vigil-core`/`vigil-server`/`vigil-daemon`/`vigil-cli`/`vigil-ffi`/`vigil-ai` + TypeScript WebExtension & portal + thin iOS/Android shims, `CC0-1.0` `data/` & `docs/`, strictly metadata-only local AI; replaces Covenant Eyes / Victory Shield).
- **`organon`** (*Phases 0–5 Implemented, `v0.1.0`-ready*) — [`exokomodo/organon`](https://github.com/exokomodo/organon) · [Proposal 0002](./proposals/0002-organon.md) · [Design 0002](./designs/0002-organon.md) — Local-first AI work-graph engine, official `go-sdk` MCP server (stdio + Streamable HTTP), XDG SQLite WAL with native `isolation_policy`, auto-electing hub daemon, embedded TypeScript live web visualizer, cross-platform static release workflow, and [`exokomodo/skills` companion skill](https://github.com/exokomodo/skills/tree/main/skills/organon).
- **`lysis`** (*Milestones M0–M5 Implemented, `v0.1.0`-ready*) — [`exokomodo/lysis`](https://github.com/exokomodo/lysis) · [Proposal 0003](./proposals/0003-lysis.md) · [Design 0003](./designs/0003-lysis.md) · [ADR 0003](./decisions/0003-clean-room-rea-policy.md) — Go single-binary AI reverse-engineering, 5-stage clean-room firewall, Black-Box Oracle Proxy, 6 built-in Go + 4 `lysis-adapter.v1` subprocess RE adapters, `exokomodo/templates` scaffolder, Spec-to-Issue compiler, Stage 5 differential worker loop, `go-sdk` helper MCP server, and [`exokomodo/skills` companion skill](https://github.com/exokomodo/skills/tree/main/skills/lysis).
- **`nomos`** (*Milestones M0–M11 Implemented, `v0.5.0`-ready*) — [`exokomodo/nomos`](https://github.com/exokomodo/nomos) · [Proposal 0004](./proposals/0004-nomos.md) · [Design 0004](./designs/0004-nomos.md) — Clean-room `MIT-0` C23 `aarch64`-first capability microkernel (39-bit Stage-1 MMU, hardware `W^X`, per-process `ASID`-tagged `EL0` userspace isolation & fault containment, `VBAR_EL1` `svc #0` + GICv2/GICv3 Generic Timer preemptive thread scheduling, ARM64 `Image` + UEFI `BOOTAA64.EFI`), `LP64` typed SSA bytecode (`NIR`) with in-OS freestanding C23 (`c2nir`) & R7RS Scheme (`scm2nir`) compilers, install-time C23 `aarch64` + `x86_64` `W^X` AOT backends & portable `.nir` VirtIO drivers (`virtio-blk` R/W DMA, `virtio-gpu` 60 Hz 2D scanout & `virtio-input` HID), 16 KB zero-parse `DRON v2` (`move`/`seal`/`PublishSlot`/`PodRing`) IPC, crash-safe persistent `stored` `BLAKE3` content-addressed Datalog object store & `^Package` sysroots, interactive `2560x1600` Retina 2x HiDPI semantic UI `compositor` (freestanding `SFNT` TrueType/vector typography, draggable Z-ordered windows, native `Bred` `^TextBuffer` live `EL0` IDE, `SPIR-V` `^Canvas` & Day-1 `UiInspect`/`UiAct` AI agent bus), `nsh` Lisp-1 shell, and capability-scoped `netd`.

## How to Propose New Projects

1. Draft a proposal in [`planning/proposals/`](./proposals/README.md) using [`proposals/TEMPLATE.md`](./proposals/TEMPLATE.md).
2. Write a cross-repo design in [`planning/designs/`](./designs/README.md) if multiple repos or shared contracts are involved.
3. Scaffold new repositories with [`exokomodo/templates`](https://github.com/exokomodo/templates) (`MIT-0`, `Copyright 2026 ExoKomodo`, `@exokomodo/admins` `CODEOWNERS`).
4. Register new repositories in `workspace.toml` via `python3 scripts/ws.py add <name> --sync` and grant `@exokomodo/admins` Admin permission.
5. Track per-repo execution on the repository's own GitHub issue board.
