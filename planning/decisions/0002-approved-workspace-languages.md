# ADR 0002: Approved Workspace Languages and Thin OS-Shim Boundary

- **Date:** 2026-12-17
- **Status:** Accepted

## Context

ExoKomodo is expanding across web applications, cross-platform desktop/mobile software, and autonomous AI agent tooling (`vigil`, `organon`, `lysis`). Without an explicit language policy, new projects risk introducing incompatible toolchains, one-off build setups, and extra onboarding friction for both human maintainers and AI agents working across repositories.

## Decision

1. **Approved Workspace Languages:** New ExoKomodo projects, services, libraries, and tooling MUST be implemented in one of the six approved languages:
   - **Go** (`exokomodo/templates/golang/`) — primary choice for single-binary CLIs, MCP servers, local hubs, and AI agent tooling (`organon`, `lysis`).
   - **Python** (`exokomodo/templates/python/`, Python 3.11+) — stdlib workspace automation (`ws.py`), portable companion-skill bootstrap scripts (`exokomodo/skills`), compliance/tamper test harnesses, data/taxonomy pipelines, and Python services/CLIs.
   - **TypeScript** (`exokomodo/templates/typescript/`) — web apps, embedded web UIs, and browser extensions.
   - **Rust** (`exokomodo/templates/rust/`) — memory-safe security cores, cross-platform daemons, and shared FFI libraries (`vigil`).
   - **C** (`exokomodo/templates/c/`, C23) — zero-dependency systems libraries, compilers, engines (`summa`), and kernel/eBPF boundaries where required.
   - **ExoKomodo Scheme** — permitted **only** inside `exokomodo/summa`.
2. **Thin OS-Shim Exception:** Where mobile or desktop OS SDKs strictly require native entrypoints (for example, Apple `NetworkExtension`/`FamilyControls` in Swift or Android `DeviceAdminReceiver`/`VpnService` in Kotlin for `vigil`), platform shims MUST remain razor-thin SDK glue that delegates all policy, cryptography, and protocol logic to a shared library written in an approved language (e.g., Rust via UniFFI / C ABI).
3. **Grandfathered Existing Repositories:** Pre-existing specialized repositories (`rhema` and `clython` in Common Lisp, `exokomodo.com` in `.NET`/C#, and `arcade` in Lua/LÖVE2D) remain supported as grandfathered projects. Any new repository using a language outside this policy requires an explicit future ADR.

## Consequences

- New repositories scaffold uniformly from [`exokomodo/templates`](https://github.com/exokomodo/templates) (`golang`, `python`, `typescript`, `rust`, `c`) with consistent `MIT-0` (`Copyright 2026 ExoKomodo`), `@exokomodo/admins` `CODEOWNERS`, formatting, and CI checks.
- Agent tooling (`organon`, `lysis`) converges on single static Go binaries installable on the spot via `go install` or verified GitHub Releases, paired with zero-dependency Python 3.11+ stdlib skill bootstrappers.
- Mobile and desktop platform wrappers stay minimal and auditable by keeping core logic inside shared approved-language libraries.
