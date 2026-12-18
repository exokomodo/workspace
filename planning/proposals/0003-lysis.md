# Proposal 0003: Lysis — Reverse Engineering, Analysis & Clean-Room Re-Implementation Toolkit

- **Status:** Draft
- **Target Form:** Library / Tooling (CLI + Graph Blueprints + MCP Helpers + Agent Skill)
- **Affected Repos:** `exokomodo/lysis` (new), `exokomodo/skills`, `exokomodo/templates`, `exokomodo/workspace`, `exokomodo/organon` (dependency)
- **Design Doc:** [`../designs/0003-lysis.md`](../designs/0003-lysis.md)
- **Related Proposals:** [`0002-organon`](./0002-organon.md) (Organon — core work-graph orchestration, state, cyclic verification, and live web visualizer substrate; see [`../designs/0002-organon.md`](../designs/0002-organon.md))
- **Related Issues:** (to be filed on per-repo GitHub issue boards upon acceptance)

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
- **First-class Clean-Room Firewall (`clean-room` mode, default):** Strictly separate **Room A (Analysis / Extractor agents)** from **Room B (Implementation agents)** using automated contamination scanning, human approval gates, isolated workspaces, worker-session taint tracking, and a black-box Oracle Proxy so `MIT-0` outputs remain legally clean. Also provide an explicit `standard` mode for already-public-domain/first-party legacy codebases.
- **Built natively on `Organon` (`0002-organon`):** Express the entire 5-stage REA lifecycle as a declarative cyclic work graph (`task`, `verification`, `gate`, `fanout`, `join`, `subgraph`) with typed state reducers, bounded `on_fail` verification cycles, dynamic `graph_expand` issue subgraphs, checkpoints/rollback, and live visualization in `Organon`'s web UI.
- **Native ExoKomodo scaffolding & issue generation:** Scaffold clean target repos directly from `exokomodo/templates` (`make new LANG=<c|golang|python|rust|typescript> NAME=<name>`) with `MIT-0` (`Copyright 2026 ExoKomodo`), `CC0-1.0` docs/specs, and `@exokomodo/admins` `CODEOWNERS`, and compile specs into concrete internal issues (with optional GitHub Issues sync).
- **Approved-language implementation & instant agent install:** Implement Lysis in an approved ExoKomodo language (**Python 3.11+ recommended**, evaluated against **Go**), packaged for on-the-spot installation alongside `Organon` (`0002-organon`) via a companion skill in `exokomodo/skills` (`skills/lysis/`).

### Non-Goals

- **Not a replacement for `Organon` (`0002-organon`):** Lysis will NOT re-implement a graph scheduler, state store, or web visualizer; it compiles blueprints for, submits graphs to, and consumes MCP tools from `Organon`.
- **Not a decompiler or reverse-engineering suite:** Lysis wraps and normalizes existing open-source RE tools (Ghidra headless, radare2/rizin, Playwright, mitmproxy, `lief`, `wasm-tools`, etc.) rather than building a new disassembler or decompiler.
- **Not a DRM/circumvention or unauthorized-access tool:** Lysis operates only on software, binaries, packages, or endpoints the operator is legally entitled to inspect and interoperate with; it does not include exploit payloads, credential bypasses, or DRM cracking modules.
- **Not a pixel-for-pixel copyrighted asset copier:** In `clean-room` mode, proprietary artwork, fonts, icons, trademarks, and prose copy are explicitly blocked by the firewall; Lysis preserves *functional behavior and user journeys*, not copyrighted expression.

## High-Level Approach

Lysis layers domain-specific reverse-engineering adapters, a clean-room firewall, a spec-to-issue compiler, and a black-box differential verification oracle directly on top of `Organon` (`0002-organon`):

1. **Stage 1 — Target Ingestion & Surface Discovery (Room A):** Fingerprint and classify the target, capture reproducible execution fixtures, and inventory entrypoints (CLI flags, routes, exported APIs, UI screens, file formats).
2. **Stage 2 — Parallel Deep Analysis & Clean-Room Firewall (Room A -> Firewall):** Fan out specialized pluggable analyzers (static/decompilation, dynamic tracing/network capture, UI/CUJ extraction, data-format/protocol inference), merge findings via `Organon` state reducers into a canonical **Feature & Behavior Spec** + **Conformance Test Manifest**, and pass artifacts through an automated Contamination Scanner + human sign-off `gate` before promoting sanitized specs to Room B.
3. **Stage 3 — Architecture Gate & Template Scaffolding (Room B):** Clean-room architect proposes feature parity scope (`must-have` / `should-have` / `drop` / `improve`) and target stack; after human approval at an `Organon` `gate`, scaffolds the target repo via `exokomodo/templates` (`c`, `golang`, `python`, `rust`, or `typescript`).
4. **Stage 4 — Spec-to-Issue Compiler & Dynamic Graph Expansion (Room B):** Compiles approved specs and dependency DAGs into concrete local issues (with optional GitHub Issues mirror) and calls `Organon`'s `graph_expand` to materialize per-issue `implement -> unit-test -> differential-verify -> review` subgraphs with bounded `on_fail` retry loops.
5. **Stage 5 — Autonomous Execution & Differential Verification (Room B + Oracle Proxy):** Fresh clean-room worker agents claim ready issues over MCP, implement cleanly on isolated git worktrees, verify behavior against golden fixtures and a sandboxed Black-Box Oracle Proxy (which hides target internals from Room B), and drive the run to final compliance & release sign-off.

### Recommended Language Stack

Evaluating ExoKomodo's approved workspace languages (**Go**, **Python**, **TypeScript**, **Rust**, **C**, and `summa` Scheme):

- **Recommended for Lysis: Python 3.11+** (scaffolded from `exokomodo/templates/python/`).
  - *Why:* Instant on-the-spot installation via `uvx` / `pipx` / stdlib `venv` (matching `exokomodo/skills`'s portable `bootstrap.py` pattern), first-class ecosystem glue for RE tooling (`r2pipe`, PyGhidra, `lief`/`pyelftools`, Playwright, `mitmproxy`, `tree-sitter`), rapid authoring of pluggable analyzer adapters and differential test harnesses, and seamless interop with `Organon`'s Go binary over MCP **and** its 1:1 JSON CLI fallback (`organon cli <tool>`). This pairs Go for `Organon`'s low-latency concurrent graph hub/visualizer with Python for Lysis's RE adapter and verification ecosystem.
- **Evaluated alternative: Go** (`exokomodo/templates/golang/`).
  - *Tradeoff:* Single-binary distribution and strong concurrency, ideal if Lysis were purely a thin process runner. However, nearly every binary/web/protocol RE adapter still shells out to or embeds Python tooling; Go adds an extra IPC layer without reducing external RE tool dependencies. Go remains a viable option for the isolated Oracle Proxy or if ExoKomodo standardizes all agent tooling on single static binaries.
- **Target project scaffolding:** Supports all five approved template languages in `exokomodo/templates`: `c`, `golang`, `python`, `rust`, and `typescript` (plus in-tree `summa` Scheme when explicitly targeting a `summa` component).

### Public-Domain Licensing & Governance

- All toolkit code, adapters, blueprint generators, MCP helpers, and companion skill scripts: **`MIT-0`** (`Copyright 2026 ExoKomodo`).
- All documentation, schemas, planning artifacts, benchmark specs, and emitted clean-room behavioral specifications: **`CC0-1.0`**.
- Governance: `.github/CODEOWNERS` assigning `* @exokomodo/admins`, `@exokomodo/admins` Admin collaborator permission, and registration in `exokomodo/workspace`'s `workspace.toml`.
- Re-implemented target repositories generated in `clean-room` mode inherit `MIT-0` (code) and `CC0-1.0` (docs/specs) with a hash-chained clean-room provenance audit log (`provenance-audit.v1.jsonl`).

## Open Questions

1. **Implementation Language Confirmation:** Confirm **Python 3.11+** (`uvx`/`pipx` installable with optional adapter extras) vs **Go** single-binary core + subprocess adapters.
2. **`Organon` Native Compartment Enforcement Timing:** [`Design 0002 (Organon)`](../designs/0002-organon.md) specifies optional native `isolation_policy` (`disjoint_session_compartments`, `required_cut_sets`, per-node `compartment`, `reads_state`, `writes_state`). Should that enforcement ship in `Organon`'s initial MVP (preferred for strong guarantees across all graph consumers) or be covered initially by Lysis's Day-1 MCP wrapper (`lysis mcp`) until `Organon`'s isolation module lands?
3. **Default Human Gate Strictness:** In `clean-room` mode, should `firewall_signoff` require explicit human approval on every run by default, or allow an opt-in `--auto-approve-clean-audit` flag for automated CI/benchmark dogfooding runs when the contamination scanner reports zero findings?
4. **GitHub Issues Sync Timing:** Should Stage 4 default to local-only internal issues (`room-b/issues/`) with opt-in GitHub Issues export at Stage 3's Architecture Gate, or sync automatically whenever a remote target repo is configured?
5. **CUJ / OpenSpec Integration Depth:** Should Stage 3 emit `cuj-design`-compatible `cuj/<slug>/cuj.md` + `spec.md` layouts (without Git submodules, honoring ADR 0001) for UI/web targets by default?
