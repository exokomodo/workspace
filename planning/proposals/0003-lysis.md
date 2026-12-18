# Proposal 0003: Lysis — Reverse Engineering, Analysis & Clean-Room Re-Implementation Toolkit

- **Status:** Accepted
- **Target Form:** Library / Tooling (CLI + Graph Blueprints + MCP Helpers + Agent Skill)
- **Affected Repos:** `exokomodo/lysis` (new), `exokomodo/skills`, `exokomodo/templates`, `exokomodo/workspace`, `exokomodo/organon` (dependency)
- **Design Doc:** [`../designs/0003-lysis.md`](../designs/0003-lysis.md)
- **Related Proposals:** [`0002-organon`](./0002-organon.md) (Organon — core work-graph orchestration, state, cyclic verification, and live web visualizer substrate; see [`../designs/0002-organon.md`](../designs/0002-organon.md))
- **Related Issues:**
  - `exokomodo/lysis`: [#1](https://github.com/exokomodo/lysis/issues/1) (M1), [#2](https://github.com/exokomodo/lysis/issues/2) (M2), [#3](https://github.com/exokomodo/lysis/issues/3) (M3), [#4](https://github.com/exokomodo/lysis/issues/4) (M4), [#5](https://github.com/exokomodo/lysis/issues/5) (M5)
  - `exokomodo/skills`: [#2](https://github.com/exokomodo/skills/issues/2) (companion skill)

## Problem & SaaS / Tool Replaced

ExoKomodo's mission is to replace proprietary SaaS products, closed desktop software, undocumented file formats, and locked-in developer tools with durable, public-domain (`MIT-0` / `CC0-1.0`) web apps, native desktop apps, and libraries. Today, turning an existing piece of software into a clean, public-domain re-implementation with AI agents hits five recurring bottlenecks:

1. **Ad-hoc, unrepeatable reverse engineering:** Engineers and agents manually run `strings`, Ghidra, `radare2`, browser DevTools, HAR captures, or CLI probing in scattered chat sessions, losing coverage tracking and leaving undocumented edge cases.
2. **Legal & copyright contamination risk:** Letting a single LLM session inspect proprietary source, decompiled code, or copyrighted UI assets and then directly write a "new" implementation risks tainting the output—undermining ExoKomodo's commitment to legally clean `MIT-0` public-domain releases.
3. **Spec-to-execution gap:** Even when analysis produces a long markdown report, translating it into an ordered, testable backlog with explicit acceptance criteria, dependency order, and a scaffolded ExoKomodo repository requires heavy manual glue work.
4. **No closed-loop behavioral verification:** Re-implemented features often drift from the target's real-world behavior on subtle edge cases (exit codes, wire framing, error states, file-format quirks) because there is no automated differential verification loop tying specs to tests.
5. **Fragile orchestration:** Long-running multi-stage pipelines (parallel analyzers -> human architecture sign-off -> dynamic issue expansion -> parallel worker implementation & verification cycles) cannot be reliably managed by ad-hoc bash loops or single-agent context windows.

Proprietary enterprise modernization suites, closed RE/app-migration platforms, and SaaS "AI app cloner" tools are either commercial black boxes, lack clean-room legal hygiene, or produce unmaintainable prototypes instead of clean, public-domain repositories.

## Goals & Non-Goals

### Goals

- **Unified multi-target ingestion & analysis:** Support inspecting native binaries, VM/bytecode/JS bundles (JVM, .NET, Wasm, Python, JS/TS), web apps & HTTP/WebSocket APIs, CLI/TUI tools, desktop GUIs, and file formats/protocols through a single pluggable analyzer pipeline.
- **First-class Clean-Room Firewall (`clean-room` mode, default):** Strictly separate **Room A (Analysis / Extractor agents)** from **Room B (Implementation agents)** using automated contamination scanning, mandatory human approval gates (plus an opt-in `--auto-approve-clean-audit` flag strictly for synthetic CI benchmarks when 0 scanner errors occur), isolated workspaces, `Organon` v1 MVP native worker-session taint tracking, and a black-box Oracle Proxy so `MIT-0` outputs remain legally clean. Also provide an explicit `standard` mode for already-public-domain/first-party legacy codebases.
- **Built natively on `Organon` (`0002-organon`):** Express the entire 5-stage REA lifecycle as a declarative cyclic work graph (`task`, `verification`, `gate`, `fanout`, `join`, `subgraph`) with typed state reducers, native `isolation_policy` compartment enforcement, bounded `on_fail` verification cycles, dynamic `graph_expand` issue subgraphs, checkpoints/rollback, and live visualization in `Organon`'s web UI.
- **Native ExoKomodo scaffolding, CUJ layout & issue generation:** Scaffold clean target repos directly from `exokomodo/templates` (`make new LANG=<c|golang|python|rust|typescript> NAME=<name>`) with `MIT-0` (`Copyright 2026 ExoKomodo`), `CC0-1.0` docs/specs, and `@exokomodo/admins` `CODEOWNERS`; emit `cuj-design`-compatible `cuj/<slug>/cuj.md` + `spec.md` layouts by default for UI/web targets (without Git submodules); and compile specs into local-only internal issues (`room-b/issues/`) by default with opt-in GitHub Issues sync at the Stage 3 Architecture Gate.
- **Approved-language Go single binary & instant agent install:** Implement Lysis in **Go** (single static binary + JSON-over-stdio subprocess RE adapters `lysis-adapter.v1`), standardizing all ExoKomodo agent tooling alongside `Organon` and packaged for identical on-the-spot installation (`go install` / GitHub Releases) via a companion skill in `exokomodo/skills` (`skills/lysis/`).

### Non-Goals

- **Not a replacement for `Organon` (`0002-organon`):** Lysis will NOT re-implement a graph scheduler, state store, or web visualizer; it compiles blueprints for, submits graphs to, and consumes MCP tools from `Organon`.
- **Not a decompiler or reverse-engineering suite:** Lysis wraps and normalizes existing open-source RE tools (Ghidra headless, radare2/rizin, Playwright, mitmproxy, `lief`, `wasm-tools`, etc.) rather than building a new disassembler or decompiler.
- **Not a DRM/circumvention or unauthorized-access tool:** Lysis operates only on software, binaries, packages, or endpoints the operator is legally entitled to inspect and interoperate with; it does not include exploit payloads, credential bypasses, or DRM cracking modules.
- **Not a pixel-for-pixel copyrighted asset copier:** In `clean-room` mode, proprietary artwork, fonts, icons, trademarks, and prose copy are explicitly blocked by the firewall; Lysis preserves *functional behavior and user journeys*, not copyrighted expression.

## High-Level Approach

Lysis layers domain-specific reverse-engineering adapters, a clean-room firewall, a spec-to-issue compiler, and a black-box differential verification oracle directly on top of `Organon` (`0002-organon`):

1. **Stage 1 — Target Ingestion & Surface Discovery (Room A):** Fingerprint and classify the target, capture reproducible execution fixtures, and inventory entrypoints (CLI flags, routes, exported APIs, UI screens, file formats).
2. **Stage 2 — Parallel Deep Analysis & Clean-Room Firewall (Room A -> Firewall):** Fan out specialized pluggable analyzers (static/decompilation, dynamic tracing/network capture, UI/CUJ extraction, data-format/protocol inference), merge findings via `Organon` state reducers into a canonical **Feature & Behavior Spec** + **Conformance Test Manifest**, and pass artifacts through an automated Contamination Scanner + human sign-off `gate` before promoting sanitized specs to Room B.
3. **Stage 3 — Architecture Gate & Template Scaffolding (Room B):** Clean-room architect proposes feature parity scope (`must-have` / `should-have` / `drop` / `improve`) and target stack; after human approval at an `Organon` `gate` (including opt-in `sync_github_issues`), scaffolds the target repo via `exokomodo/templates` (`c`, `golang`, `python`, `rust`, or `typescript`) and emits `cuj-design`-compatible `cuj/<slug>/` layouts by default for UI/web targets (without Git submodules).
4. **Stage 4 — Spec-to-Issue Compiler & Dynamic Graph Expansion (Room B):** Compiles approved specs and dependency DAGs into local-only internal issues (`room-b/issues/`) by default (with opt-in GitHub Issues sync toggled at Stage 3) and calls `Organon`'s `graph_expand` to materialize per-issue `implement -> unit-test -> differential-verify -> review` subgraphs with bounded `on_fail` retry loops.
5. **Stage 5 — Autonomous Execution & Differential Verification (Room B + Oracle Proxy):** Fresh clean-room worker agents claim ready issues over MCP, implement cleanly on isolated git worktrees, verify behavior against golden fixtures and a sandboxed Black-Box Oracle Proxy (which hides target internals from Room B), and drive the run to final compliance & release sign-off.

### Selected Language Stack

Evaluating ExoKomodo's approved workspace languages (**Go**, **Python**, **TypeScript**, **Rust**, **C**, and `summa` Scheme):

- **Selected for Lysis: Go (`exokomodo/templates/golang/`) — Single Static Binary + Subprocess RE Adapters (`lysis-adapter.v1`).**
  - *Why:* Standardizes all ExoKomodo agent tooling (`Organon` + `Lysis`) on single static Go binaries with identical zero-registry on-the-spot installation (`go install github.com/exokomodo/lysis/cmd/lysis@latest` -> SHA-256 GitHub Release tarballs via a zero-dep Python 3.11+ stdlib `bootstrap.py` in `exokomodo/skills`). Provides native concurrency, strong static typing, and clean process supervision for the 5-stage Contamination Scanner, Black-Box Oracle Proxy (`lysis oracle-serve`), and official Go MCP SDK (`github.com/modelcontextprotocol/go-sdk`) helper server—while shelling out cleanly to optional external RE suites (Ghidra Headless, radare2/rizin, Playwright, mitmproxy, Python/Node analyzer scripts) over a versioned JSON-over-stdio subprocess adapter protocol (`lysis-adapter.v1`).
- **Evaluated alternative: Python 3.11+** (`exokomodo/templates/python/`).
  - *Tradeoff:* Native bindings for `r2pipe`, `lief`, `mitmproxy`, and Playwright avoid subprocess IPC for heavy adapters, at the cost of `uvx`/`pipx`/PEP 668 environment complexity and diverging from `Organon`'s Go single-binary distribution. Python remains fully supported for optional external `lysis-adapter.v1` subprocess adapter scripts, the skill's stdlib `bootstrap.py`, and Stage 3 target repo scaffolding.
- **Target project scaffolding:** Supports all five approved template languages in `exokomodo/templates`: `c`, `golang`, `python`, `rust`, and `typescript` (plus in-tree `summa` Scheme when explicitly targeting a `summa` component).

### Public-Domain Licensing & Governance

- All toolkit code, adapters, blueprint generators, MCP helpers, and companion skill scripts: **`MIT-0`** (`Copyright 2026 ExoKomodo`).
- All documentation, schemas, planning artifacts, benchmark specs, and emitted clean-room behavioral specifications: **`CC0-1.0`**.
- Governance: `.github/CODEOWNERS` assigning `* @exokomodo/admins`, `@exokomodo/admins` Admin collaborator permission, and registration in `exokomodo/workspace`'s `workspace.toml`.
- Re-implemented target repositories generated in `clean-room` mode inherit `MIT-0` (code) and `CC0-1.0` (docs/specs) with a hash-chained clean-room provenance audit log (`provenance-audit.v1.jsonl`).

## Resolved Architecture Decisions

1. **Implementation Language:** Build Lysis as a **Go single static binary (`exokomodo/templates/golang/`) + JSON-over-stdio subprocess RE adapters (`lysis-adapter.v1`)**, standardizing all ExoKomodo agent tooling alongside `Organon`.
2. **Native Clean-Room Isolation in `Organon`:** `Organon` ships native `isolation_policy` (`compartment`, `reads_state`/`writes_state`, `disjoint_session_compartments`, `required_cut_sets`) in **`Organon` v1 MVP**, eliminating any need for a temporary Day-1 MCP wrapper proxy in Lysis while pairing with Lysis's physical OS workspace separation (`room-a/`, `firewall/`, `room-b/`).
3. **`firewall_signoff` Human Gate Policy (`clean-room` mode):** Mandatory human sign-off by default, plus an opt-in `--auto-approve-clean-audit` flag strictly for synthetic CI benchmarks (e.g., `lysis-bench-kv`) when the 5-stage Contamination Scanner reports `0` errors.
4. **Stage 4 Internal Issues vs. GitHub Issues Sync:** Default to local-only internal issues (`room-b/issues/`); enable GitHub Issues sync strictly via opt-in toggle at the Stage 3 Architecture Gate (`sync_github_issues: bool`, default `false`).
5. **Stage 3 UI/Web `cuj-design` Layout:** Emit `exokomodo/skills` `cuj-design`-compatible `cuj/<slug>/cuj.md` + `spec.md` layouts by default for UI/web targets (strictly without Git submodules, honoring ADR 0001).
