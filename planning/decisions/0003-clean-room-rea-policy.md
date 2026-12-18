# ADR 0003: Clean-Room Reverse-Engineering, Analysis & Re-Implementation (REA) Policy

- **Date:** 2026-12-17
- **Status:** Accepted

## Context

ExoKomodo exists to build public-domain alternatives (`MIT-0` for code, `CC0-1.0` for docs and non-code material) to proprietary software and SaaS services. When using [`exokomodo/lysis`](https://github.com/exokomodo/lysis) and [`exokomodo/organon`](https://github.com/exokomodo/organon) to reverse-engineer, specify, and re-implement existing software, AI agent loops carry two acute risks:

1. **Context contamination across phases:** An LLM session that reads disassembled code, raw HTML/CSS, or proprietary source strings in analysis can accidentally reproduce copyrightable implementation structure or string literals during implementation.
2. **Traceability & license hygiene drift:** Without automated checks and an immutable provenance record, third-party code patterns, UI assets, trademarks, or incompatible licenses could leak into clean-room `MIT-0` repositories.

## Decision

Every repository created or modified via ExoKomodo's REA workflow MUST enforce the following clean-room boundary and verification policy across `lysis`, `organon`, `skills`, and `workspace`:

1. **Immutable Operating Modes (`clean-room` Default vs `standard` Opt-In):**
   - `lysis init` records an immutable `mode` in `lysis.toml` and `provenance-audit.v1.jsonl` (`ErrModeImmutable` on later mutation attempts).
   - **`clean-room` (Default for all proprietary/third-party re-implementations into `MIT-0`):** Mandatory Room A / Firewall / Room B separation, blocking 5-stage Contamination Scanner, mandatory human `firewall_signoff` gate, Black-Box Oracle Proxy differential testing, and full hash-chained audit ledger (`provenance-audit.v1.jsonl`).
   - **`standard` (Explicit opt-in):** Permitted strictly for first-party ExoKomodo ports, already-permissive/public-domain codebases, or read-only behavioral analysis not targeting an `MIT-0` clean-room claim.
2. **Physical, State-Slice, and Session-Taint Isolation (`organon` Native `isolation_policy`):**
   - Workspaces partition artifacts into `room-a/` (`0700` extractor-only captures and candidate specs), `firewall/` (sanitized staging bundle, `contamination-report.json`, and `provenance-audit.v1.jsonl`), and `room-b/` (promoted `specs/`, `issues/`, and `target-repo/`).
   - `organon` natively enforces `isolation_policy` (`disjoint_session_compartments: [["room_a", "room_b"]]`, `required_cut_sets` routing every `room_a -> room_b` path through `firewall`, and non-wildcard `reads_state`/`writes_state` slices). Any Room A worker `session_id` attempting to claim a Room B node fails with `ERR_CLEAN_ROOM_TAINT_VIOLATION`, and cut-set bypasses fail with `ERR_ISOLATION_VIOLATION`.
3. **5-Stage Deterministic Contamination Scanner & Hash-Chained Ledger:**
   - Before promoting candidate specs into `room-b/specs/`, `lysis` runs five deterministic checks: (1) v1 JSON Schema validation rejecting banned raw-source keys, (2) code/pseudocode/Ghidra/radare2/assembly/AST leak detection, (3) rolling Winnowing k-gram & MinHash Jaccard similarity scanning (`>= 12` consecutive tokens or `Jaccard >= 0.35` default) + canary detection, (4) bounded `wire_interoperability_constant` allowlist validation, and (5) asset extension/magic-byte & trademark hygiene checks.
   - All lifecycle, scan, promotion, and final Stage 5 source-tree verification events are appended to a SHA-256 hash-chained `provenance-audit.v1.jsonl` (`prev_sha256 -> entry_sha256`).
4. **Human Legal Hygiene Gate & Synthetic Benchmark Exception:**
   - Human approval at `firewall_signoff` is mandatory before promoting Room A specifications to Room B.
   - Unattended auto-approval (`--auto-approve-clean-audit`) is permitted **only** when `is_synthetic_benchmark = true` AND the Contamination Scanner reports `0` errors.
5. **Black-Box Oracle Proxy & Stage 5 Final Compliance Gate:**
   - Stage 5 Room B workers validate behavioral parity either against sanitized golden fixtures or via `lysis oracle-serve`, which executes target software inside Room A and scrubs internal file paths, symbol names, stack traces, and canaries into opaque status diagnostics (`TARGET_NONZERO_EXIT(code=N)`).
   - For web/UI targets, conformance uses structural `dom_a11y_projection` accessibility equivalence rather than copied HTML/CSS/branding, while Stage 3 scaffolds `cuj-design`-compatible `cuj/<slug>/cuj.md` + `spec.md` documents without Git submodules ([ADR 0001](./0001-public-domain-licensing-and-workspace-management.md)).
   - Final completion requires re-scanning the entire `room-b/target-repo` tree with zero scanner errors plus verifying `MIT-0` (`Copyright 2026 ExoKomodo`), `CC0-1.0` docs, `@exokomodo/admins` `CODEOWNERS`, DCO `Signed-off-by:` trailers, and the hash chain of `provenance-audit.v1.jsonl`.

## Consequences

- Every `clean-room` re-implementation produced by ExoKomodo agents carries machine-verified isolation enforcement, zero-error contamination reports, and a tamper-evident `provenance-audit.v1.jsonl` trail.
- AI agents using [`skills/lysis`](https://github.com/exokomodo/skills/tree/main/skills/lysis) and [`skills/organon`](https://github.com/exokomodo/skills/tree/main/skills/organon) cannot cross-pollinate raw analysis captures into implementation sessions without triggering kernel-level engine rejections.
- Approved-language enforcement ([ADR 0002](./0002-approved-workspace-languages.md)) and `exokomodo/templates` compliance are automatically validated during Stage 3 scaffolding and Stage 5 sign-off.
