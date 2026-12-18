# Design 0003: Lysis — Architecture, Clean-Room Firewall & Work-Graph Blueprint

- **Status:** Ready for Implementation
- **Proposal:** [`../proposals/0003-lysis.md`](../proposals/0003-lysis.md)
- **Sibling Dependency:** [`0002-organon`](../proposals/0002-organon.md) ([Design](./0002-organon.md))
- **Affected Repos:** `exokomodo/lysis` (new), `exokomodo/skills`, `exokomodo/templates`, `exokomodo/workspace`, `exokomodo/organon` (dependency)
- **Licensing Policy:** `MIT-0` (`Copyright 2026 ExoKomodo`) for all code, adapters, blueprints, and scripts; `CC0-1.0` for documentation, schemas, planning artifacts, and emitted behavioral specifications; `* @exokomodo/admins` in `.github/CODEOWNERS`.

---

## 1. Context & Architecture

Lysis is a public-domain **Reverse Engineering, Analysis & Clean-Room Re-Implementation (REA) Toolkit** for AI agents. Given an existing piece of software (native binary, bytecode/JS/Wasm bundle, web app/API, CLI/TUI, desktop GUI, or file format/protocol), it orchestrates multi-agent inspection, enforces a clean-room legal boundary, scaffolds an ExoKomodo target repository from `exokomodo/templates`, compiles behavioral specifications into concrete internal issues, and drives autonomous worker agents through cyclic implementation and differential verification.

Crucially, Lysis **does not build its own workflow engine**. It treats sibling project **Organon** (`0002-organon`) as its authoritative orchestration, typed state, cyclic-verification, checkpoint/rollback, and live visualization substrate.

### 1.1 High-Level System Architecture

```mermaid
flowchart TB
    User["Human Operator"]
    Coord["Coordinator Agent (loads lysis + organon skills)"]
    WG["Organon (MCP Server + State Store + Live Web Visualizer)"]
    REAMCP["Lysis CLI & Thin MCP Helpers (blueprint compiler, sanitizer, oracle, scaffolder)"]

    subgraph RoomA["Room A: Analysis / Extractor Compartment (Tainted)"]
        ExtWorkers["Extractor Agents (room_a workers)"]
        Adapters["Pluggable Analyzer Adapters (binary, bytecode, cli, web/cuj, protocol, format)"]
        Target["Target Software & Raw Captures (room-a/)"]
    end

    subgraph Firewall["Clean-Room Firewall Cut-Set"]
        Sanitize["Sanitizer Normalizer"]
        Scanner["Contamination Scanner (verification node)"]
        HumanGate["Legal Hygiene Gate (Organon gate node)"]
        AuditLog["Hash-Chained Provenance Log (provenance-audit.v1.jsonl)"]
    end

    subgraph RoomB["Room B: Implementation Compartment (Clean)"]
        Arch["Clean-Room Architect & Scaffolder (exokomodo/templates)"]
        Compiler["Spec-to-Issue Compiler & graph_expand Driver"]
        ImplWorkers["Implementer & Reviewer Agents (fresh room_b sessions)"]
        TargetRepo["New Public-Domain Target Repo (MIT-0 / CC0-1.0)"]
    end

    Oracle["Black-Box Oracle Proxy (isolated runner; no Room B read access)"]

    User <-->|"Approve gates, inspect cycles & progress"| WG
    Coord <-->|"MCP: graph_submit, graph_expand, gate_*"| WG
    Coord <-->|"CLI / MCP helpers"| REAMCP

    WG <-->|"MCP: graph_next_work(room_a), node_*"| ExtWorkers
    ExtWorkers --> Adapters
    Adapters --> Target

    RoomA -->|"Candidate Spec Bundle"| Sanitize
    Sanitize --> Scanner
    Scanner -->|"on_fail (max_traversals: 3)"| Sanitize
    Scanner -->|"on_pass"| HumanGate
    HumanGate -->|"Promote SHA-256 Clean Snapshot"| RoomB
    Scanner --> AuditLog
    HumanGate --> AuditLog

    WG <-->|"MCP: graph_next_work(room_b), node_*"| Arch
    WG <-->|"MCP: graph_next_work(room_b), node_*"| Compiler
    WG <-->|"MCP: graph_next_work(room_b), node_*"| ImplWorkers

    Arch --> TargetRepo
    Compiler -->|"graph_expand per-issue subgraphs"| WG
    ImplWorkers --> TargetRepo

    ImplWorkers -->|"Input vectors only"| Oracle
    Oracle -.->|"Executes target in sandbox"| Target
    Oracle -->|"Sanitized behavioral diff only"| ImplWorkers
```

### 1.2 Approved Language Evaluation & Stack Decision

Per ExoKomodo's approved workspace languages (**Go**, **Python**, **TypeScript**, **Rust**, **C**, and ExoKomodo's Scheme only inside `summa`), we evaluated **Go** vs **Python 3.11+** for implementing Lysis itself:

| Criterion | Go (`exokomodo/templates/golang/`) — **Selected** | Python 3.11+ (`exokomodo/templates/python/`) — Evaluated Alternative |
| --- | --- | --- |
| **Toolchain & distribution uniformity** | **Strong advantage.** Standardizes all ExoKomodo agent tooling (`Organon` + `Lysis`) on single static binaries (`go install` + SHA-256 GitHub Releases, zero PyPI/PEP 668/venv friction). | Introduces `uvx`/`pipx`/PEP 668 virtualenv management alongside `Organon`'s Go binary. |
| **RE tool & analyzer ecosystem** | Native stdlib binary/network inspection (`debug/elf`, `debug/pe`, `debug/macho`, `net/http`) in the core binary, plus a clean JSON-over-stdio subprocess adapter protocol (`lysis-adapter.v1`) for external RE suites (Ghidra, radare2, Playwright, mitmproxy, Python/Node helper scripts). | Native bindings (`r2pipe`, `lief`, `mitmproxy`, Playwright) run in-process, though heavy RE tools still require external binaries/browsers. |
| **Contamination scanner & Oracle Proxy** | High-throughput concurrent scanning (Winnowing/MinHash + regex/AST rules), strong static typing for schemas, and native process/sandbox supervision inside `lysis oracle-serve`. | Expressive prototyping, slower CPU-bound corpus scanning and higher subprocess startup overhead. |
| **MCP interop with `Organon`** | Uses the same official Go MCP SDK (`github.com/modelcontextprotocol/go-sdk`) as `Organon`, plus consumes `Organon` over stdio/Streamable HTTP MCP or `organon cli`. | Protocol-agnostic over MCP/CLI, but duplicates SDK/tooling stack across languages. |
| **Plugin & adapter extensibility** | Language-agnostic JSON-over-stdio subprocess adapters (`lysis-adapter.v1`)—can be authored in Go, Python, Rust, or TypeScript without linking constraints. | `importlib.metadata` entry points plus subprocess plugins. |

**Decision:** Implement Lysis in **Go (`exokomodo/templates/golang/`)** as a **single static binary** paired with **JSON-over-stdio subprocess RE adapters (`lysis-adapter.v1`)**. This keeps `Lysis` and `Organon` unified on identical single-binary distribution and instant on-the-spot installation (`go install` -> SHA-256 Release tarball via a zero-dep Python 3.11+ stdlib `bootstrap.py` in `exokomodo/skills`), while letting optional external RE suites run cleanly as subprocess plugins without bloating the core binary.

**Target Scaffolding Languages (Stage 3):** Regardless of the toolkit's own language, Stage 3 scaffolds new target repositories using `exokomodo/templates` across the five approved template languages:
- `c` (`exokomodo/templates/c/`)
- `golang` (`exokomodo/templates/golang/`)
- `python` (`exokomodo/templates/python/`)
- `rust` (`exokomodo/templates/rust/`)
- `typescript` (`exokomodo/templates/typescript/`)
- *(Special case)* In-tree **ExoKomodo Scheme** when the target is explicitly an in-tree module of `exokomodo/summa` (bypassing `exokomodo/templates` and integrating into `summa`'s build layout).
- Templates outside the approved list (`cpp`, `lua`) are disabled in Lysis's default Stage 3 selector unless explicitly overridden by a human at the Architecture Gate.

---

## 2. Clean-Room & Legal Hygiene Architecture

Re-implementing proprietary software into `MIT-0` public-domain code requires defensible technical separation between *observing/extracting behavior* and *writing the new implementation*.

### 2.1 Operating Modes

Every Lysis run declares an immutable `mode` at initialization (recorded in the work-graph root state and `provenance-audit.v1.jsonl`):

| Property | `clean-room` (**Default**) | `standard` (Explicit Opt-In) |
| --- | --- | --- |
| **Intended targets** | Proprietary desktop/web/CLI apps, closed protocols, undocumented formats, third-party software being cleanly re-implemented under `MIT-0`. | First-party ExoKomodo legacy code, already-public-domain/permissive codebases being ported, or read-only analysis/documentation runs not producing `MIT-0` clones. |
| **Room A / Room B separation** | **Mandatory.** Separate directories, separate worker session IDs, zero shared transcripts. | Optional (single workspace permitted; taint checks still logged as advisory). |
| **Contamination Scanner** | **Blocking.** Must pass with zero `ERROR` findings before promotion to Room B. | Advisory warning report only. |
| **Human Legal Hygiene Gate** | **Mandatory** (`gate` node before Room B unlocks; opt-in `--auto-approve-clean-audit` allowed strictly for synthetic CI benchmarks when Contamination Scanner reports 0 `ERROR`s). | Skipped by default (configurable). |
| **Differential Verification** | **Black-Box Oracle Proxy only.** Room B never reads target files or target stack traces. | Direct local invocation of target permitted. |
| **Audit Ledger** | Hash-chained `provenance-audit.v1.jsonl` shipped in target repo `docs/clean-room-audit/`. | Lightweight run log only; repo metadata explicitly notes `non-clean-room-port`. |

### 2.2 Workspace Isolation Layout

A Lysis workspace root (`<run-dir>/`) physically partitions Room A, the Firewall staging area, and Room B:

```text
<run-dir>/
├── lysis.toml                          # Run manifest (mode, target ref, Organon endpoint, graph_id)
├── room-a/                           # [TAINTED] chmod 0700 (extractor user/container only)
│   ├── target/                       # Immutable copy / mount / container ref of target software
│   ├── captures/                     # HARs, PCAPs, traces, decompiler DBs, DOM dumps, raw logs
│   ├── fragments/                    # Normalized AnalysisFragment JSONs from adapters
│   └── candidate-spec/               # Draft specs & test vectors prior to firewall scanning
├── firewall/                         # [BOUNDARY] Sanitizer & scanner workspace
│   ├── sanitized-bundle/             # Normalized candidate artifacts stripped of Room A internals
│   ├── contamination-report.json     # Detailed n-gram, AST, asset, and schema scan results
│   └── provenance-audit.v1.jsonl     # Append-only SHA-256 hash-chained audit ledger
└── room-b/                           # [CLEAN] Sole root visible to Room B agents
    ├── specs/                        # Read-only promoted clean snapshot (verified SHA-256)
    │   ├── feature-inventory.v1.json
    │   ├── behavioral-spec.v1.json
    │   ├── behavioral-spec.md
    │   ├── conformance-manifest.v1.json
    │   └── fixtures/                 # Black-box golden inputs/outputs (no target binaries/code)
    ├── issues/                       # Compiled internal issue store (ISS-0001.json + index)
    └── target-repo/                  # Newly scaffolded MIT-0 repo (workers use git worktrees)
```

### 2.3 Automated Contamination Scanner (`firewall_audit`)

Before any Room A artifact can cross into `room-b/specs/`, the `firewall_audit` (`verification`) node executes a deterministic five-stage scan over every file in `firewall/sanitized-bundle/`:

1. **Structural Schema Validation:** Verifies every artifact conforms strictly to `feature-inventory.v1.json`, `behavioral-spec.v1.json`, or `conformance-manifest.v1.json`. Free-form source code fields are banned by schema.
2. **Code, Pseudocode & Disassembly Leak Detection:** Rejects fenced code blocks or prose fields containing decompiler idioms (Ghidra `FUN_`/`DAT_`/`param_1`, radare2 `fcn.`/`sym.`, x86/ARM/Wasm instruction sequences, raw minified JS/Python AST dumps, or source-file line numbers).
3. **N-gram & Winnowing Similarity Scan:** Builds a rolling token/byte fingerprint index (k-gram / Winnowing + MinHash) over Room A's target strings, decompiled text, JS/HTML/CSS bundles, and documentation. Flags any span in the sanitized spec exceeding configurable overlap thresholds (default: >= 12 consecutive tokens or Jaccard >= 0.35 on any paragraph/fixture).
4. **Wire-Interoperability Constant Allowlist:** Protocols and file formats legitimately require exact magic bytes, HTTP header names, CLI flag names, JSON field keys, or error codes for interoperability. Room A may tag those explicitly as `wire_interoperability_constant` (e.g., `magic_bytes: "504b0304"`, `flag: "--output"`). The scanner allows tagged wire constants up to a bounded byte/token cap while rejecting untagged prose, help-text paragraphs, or proprietary identifiers.
5. **Asset & Trademark Hygiene Check:** Blocks binary image/font/audio/SVG assets copied from the target and flags proprietary product names/trademarks inside target UX descriptions so specs describe generic functional roles (e.g., `"primary navigation rail"` instead of proprietary brand copy).

If any `ERROR` finding is detected, `firewall_audit` fails and routes via `on_fail` (`max_traversals: 3`) back to `firewall_sanitize` with exact JSON pointer / line diagnostics for automated rewriting. Exhausting `max_traversals` triggers a human escalation gate.

### 2.4 Black-Box Oracle Proxy (Clean Differential Verification)

In Stage 5, Room B needs to verify behavioral parity against the target software without ever inspecting the target's binaries, scripts, or Room A captures. Lysis solves this with an isolated **Black-Box Oracle Proxy** (`lysis oracle-serve`):

- Runs natively from the Go binary (`lysis oracle-serve`) as a separate deterministic non-LLM service with read/exec access to `room-a/target/` (preferably inside a restricted container/sandbox) and exposes a narrow localhost Unix-socket or HTTP endpoint (`POST /v1/oracle/run-case`) to Room B verification nodes.
- **Request:** `{ "test_id": "CONF-0042", "candidate_endpoint_or_cmd": "...", "inputs": { ... } }` (or pre-registered test case ID from `conformance-manifest.v1.json`).
- **Behavior:** Executes the pre-registered black-box test against both the sandboxed target (or replays pre-recorded golden fixtures) and the Room B candidate implementation, applies the manifest's canonical normalizers (timestamps, temp paths, random UUIDs, floating-point tolerances, DOM accessibility-tree projection), and computes a structured diff.
- **Response Scrubbing:** Returns ONLY `{ "passed": bool, "diff_summary": [...], "normalized_expected": ..., "normalized_actual": ..., "metrics": {...} }`. Any target stderr containing internal file paths, symbol names, or stack traces is stripped/redacted to an opaque error class (`TARGET_NONZERO_EXIT(code=2)`) so target internals can never leak through oracle diagnostics.

### 2.5 Enforcement Boundary Inside `Organon`

How does `Organon` prevent context contamination between Room A and Room B? Enforcement relies on four coordinated invariants:

1. **Compartment & State-Slice Partitioning:**
   - Every node carries metadata: `compartment: "room_a" | "firewall" | "room_b"`, `allowed_roles: [...]`, and explicit state projections `reads_state: [...]` / `writes_state: [...]`.
   - `Organon`'s typed shared state is split into two disjoint top-level namespaces:
     - `state.room_a_raw` (written by Room A nodes, read ONLY by Room A and Firewall nodes)
     - `state.room_b_clean` (written ONLY by Firewall promotion & Room B nodes; read by Room B nodes)
   - When a Room B worker calls `node_claim`, the returned task context hydrates ONLY `state.room_b_clean` and promoted artifact URIs under `room-b/specs/`. Room A node logs, failure messages, and artifact paths are excluded.
2. **Worker Session Taint Tracking:**
   - Every worker registers a unique `worker_session_id` (tied to its LLM conversation/process) and `role` (`extractor`, `sanitizer`, `architect`, `implementer`, `verifier`, `reviewer`).
   - Graph state maintains an append-only reducer `tainted_sessions: set[string]`. Any `worker_session_id` that claims a `room_a` node is permanently added to `tainted_sessions`.
   - A tainted `worker_session_id` is **hard-rejected** from claiming any `room_b` node (`ERR_CLEAN_ROOM_TAINT_VIOLATION`). Room B work MUST be claimed by fresh agent sessions spun up with zero Room A conversation history.
3. **Mandatory Firewall Cut-Set Topology Invariant:**
   - At `graph_submit`, `graph_patch`, and `graph_expand`, graph validation checks that in `clean-room` mode, **every directed path from any `room_a` node to any `room_b` node passes through a `firewall` cut-set** (`firewall_audit` `verification` node + `firewall_signoff` `gate` node). Any graph submission or dynamic patch attempting to add a direct edge from `room_a` to `room_b` is rejected.
4. **Native `Organon` Kernel Enforcement + Lysis Workspace Isolation:**
   - **Core workflow substrate:** Typed shared state + reducers, node kinds (`verification`, `gate`, `fanout`, `join`, `subgraph`), bounded `on_fail` cycles, `graph_checkpoint`/`graph_rollback`, artifact references, and `graph_events` audit stream.
   - **Native isolation in `Organon` v1 MVP (per [`Design 0002`](./0002-organon.md)):** First-class `node.compartment`, `node.reads_state` / `node.writes_state` projection filters, and `graph.isolation_policy` (`disjoint_session_compartments`, `required_cut_sets`) are enforced directly by `Organon` from v1 MVP—requiring no temporary MCP proxy layer in Lysis—and pair with Lysis's OS-level directory isolation (`room-a/` `chmod 0700` vs `room-b/`).

---

## 3. End-to-End 5-Stage REA Workflow Graph Blueprint

### 3.1 Master Work-Graph Topology

```mermaid
flowchart TD
    subgraph S1["Stage 1: Ingestion & Surface Discovery (room_a)"]
        N1["ingest_target (task)"]
        N2["discover_surfaces (task)"]
        V1["ingestion_verify (verification)"]
        CP1(("cp_stage1_ingested"))
        N1 -->|"depends_on"| N2
        N2 -->|"depends_on"| V1
        V1 -->|"on_fail (max: 2)"| N1
        V1 -->|"on_pass"| CP1
    end

    subgraph S2["Stage 2: Parallel Deep Analysis & Firewall (room_a -> firewall)"]
        FO["analysis_fanout (fanout)"]
        A1["analyze_static (task)"]
        A2["analyze_dynamic (task)"]
        A3["analyze_ui_cuj (task)"]
        A4["analyze_data_protocol (task)"]
        JN["analysis_join (join + state reducers)"]
        AMB["resolve_ambiguities (task)"]
        FSAN["firewall_sanitize (task, firewall)"]
        FAUD["firewall_audit (verification, firewall)"]
        FGAT["firewall_signoff (gate, firewall)"]
        CP2(("cp_stage2_clean_spec"))

        CP1 -->|"depends_on"| FO
        FO -->|"conditional"| A1
        FO -->|"conditional"| A2
        FO -->|"conditional"| A3
        FO -->|"conditional"| A4
        A1 -->|"depends_on"| JN
        A2 -->|"depends_on"| JN
        A3 -->|"depends_on"| JN
        A4 -->|"depends_on"| JN
        JN -->|"conditional: ambiguities > 0 (max: 2)"| AMB
        AMB -->|"depends_on"| JN
        JN -->|"conditional: ambiguities == 0"| FSAN
        FSAN -->|"depends_on"| FAUD
        FAUD -->|"on_fail (max: 3)"| FSAN
        FAUD -->|"on_pass"| FGAT
        FGAT -->|"on_pass: promote to room-b/specs"| CP2
    end

    subgraph S3["Stage 3: Architecture Gate & Scaffolding (room_b)"]
        ARCH["propose_architecture (task)"]
        AGATE["architecture_gate (gate)"]
        SCAF["scaffold_project (task)"]
        SVER["scaffold_verify (verification)"]
        CP3(("cp_stage3_scaffolded"))

        CP2 -->|"depends_on"| ARCH
        ARCH -->|"depends_on"| AGATE
        AGATE -->|"on_fail: revise scope (max: 3)"| ARCH
        AGATE -->|"on_pass"| SCAF
        SCAF -->|"depends_on"| SVER
        SVER -->|"on_fail (max: 2)"| SCAF
        SVER -->|"on_pass"| CP3
    end

    subgraph S4["Stage 4: Issue Compiler & Dynamic Expansion (room_b)"]
        COMP["compile_issues (task)"]
        IVAL["validate_issue_plan (verification)"]
        GHSYNC["sync_github_issues (task, optional)"]
        EXP["expand_execution_graph (task -> graph_expand)"]
        CP4(("cp_stage4_expanded"))

        CP3 -->|"depends_on"| COMP
        COMP -->|"depends_on"| IVAL
        IVAL -->|"on_fail (max: 2)"| COMP
        IVAL -->|"on_pass"| GHSYNC
        GHSYNC -->|"depends_on"| EXP
        EXP -->|"depends_on"| CP4
    end

    subgraph S5["Stage 5: Autonomous Execution & Differential Verification (room_b)"]
        SG1["sg_iss_0001 (subgraph)"]
        SG2["sg_iss_0002 (subgraph)"]
        SG3["sg_iss_0003 (subgraph)"]
        INTJ["integration_join (join)"]
        FCONF["full_conformance_verify (verification)"]
        FAUD2["clean_room_and_license_audit (verification)"]
        RGATE["release_gate (gate)"]

        CP4 -->|"depends_on"| SG1
        CP4 -->|"depends_on"| SG2
        SG1 -->|"depends_on"| SG3
        SG2 -->|"depends_on"| SG3
        SG3 -->|"depends_on"| INTJ
        INTJ -->|"depends_on"| FCONF
        FCONF -->|"on_fail: open fix issue or rollback (max: 2)"| INTJ
        FCONF -->|"on_pass"| FAUD2
        FAUD2 -->|"on_pass"| RGATE
    end
```

### 3.2 Per-Issue Subgraph Expanded in Stage 4 (`graph_expand`)

Every internal issue `ISS-XXXX` compiled in Stage 4 is expanded into a bounded cyclic `subgraph`:

```mermaid
flowchart LR
    IMP["implement (task, git worktree lysis/iss-XXXX)"]
    UT["unit_test (verification: build, lint, unit tests)"]
    BV["behavioral_verify (verification: Oracle Proxy + conformance suite)"]
    REV["review_and_merge (task + verification: diff audit, MIT-0 check, git commit -s)"]
    ESC["escalation_gate (gate: human intervention on budget exhaustion)"]

    IMP -->|"depends_on"| UT
    UT -->|"on_fail (max_traversals: 4)"| IMP
    UT -->|"on_pass"| BV
    BV -->|"on_fail (max_traversals: 4)"| IMP
    BV -->|"on_pass"| REV
    REV -->|"on_fail (max_traversals: 2)"| IMP
    UT -.->|"budget_exhausted"| ESC
    BV -.->|"budget_exhausted"| ESC
    REV -.->|"budget_exhausted"| ESC
```

### 3.3 Stage-by-Stage Responsibilities & Graph State Reducers

#### Stage 1: Target Ingestion & Surface Discovery (`room_a`)
- **`ingest_target` (`task`):** Computes SHA-256 of the target artifact/container/URL snapshot, classifies target kind(s) (`native_binary`, `bytecode_vm`, `web_app_api`, `cli_tui`, `desktop_gui`, `file_format_protocol`), records runtime requirements (OS/arch/container/browser/env vars), and captures an initial reproducible fixture seed.
- **`discover_surfaces` (`task`):** Enumerates all externally observable surfaces: CLI subcommands/flags/env vars, HTTP/WS/gRPC routes, exported library symbols, UI views/routes, config/database paths, and supported file extensions. Writes `state.room_a_raw.surface_inventory`.
- **`ingestion_verify` (`verification`):** Runs a deterministic smoke check proving the target launches cleanly in the oracle harness and produces repeatable output on seed fixtures. Fails back to `ingest_target` (`max_traversals: 2`).
- **Checkpoint:** `graph_checkpoint("cp_stage1_ingested")`.

#### Stage 2: Parallel Deep Analysis, State Reducers & Firewall (`room_a` -> `firewall`)
- **`analysis_fanout` (`fanout`):** Inspects `surface_inventory.target_kinds` and activates only applicable parallel branches via `conditional` edges:
  - `analyze_static`: Native binaries (`lief`/`pyelftools`/Ghidra headless/radare2/rizin), VM/bytecode/JS bundles (`wasm-tools`, `javap`/`cfr`, `ilspycmd`, `tree-sitter` JS/Python AST + source maps).
  - `analyze_dynamic`: Golden CLI invocation matrix, syscall/IPC tracing, HTTP/WebSocket/TCP capture (`mitmproxy`/HAR/PCAP), error-path probing.
  - `analyze_ui_cuj`: Headless Playwright / desktop accessibility tree crawling, interactive state transitions, and Critical User Journey (CUJ) flow extraction (aligning cleanly with `exokomodo/skills`'s `cuj-design` concepts).
  - `analyze_data_protocol`: File-format magic/TLV/grammar inference, SQLite/JSON/config schema extraction, wire protocol framing & state machine discovery.
- **`analysis_join` (`join`):** Executes typed **`Organon` state reducers** over all completed branch outputs (`AnalysisFragment[]`):
  - `reduce_feature_inventory`: Merges features by canonical slug, unions `surface_refs`, keeps highest-confidence behavioral assertions, and computes surface coverage percentage.
  - `reduce_schemas`: Merges observed data/protocol/config schemas into unified JSON Schema / state-machine definitions; marks conflicting field types as `ambiguities[]`.
  - `reduce_conformance_cases`: Deduplicates golden test vectors by `(surface_id, input_digest)` and links each case to its `feature_id`.
  - `reduce_ambiguities`: Collects contradictions (e.g., static analysis found an undocumented flag never observed dynamically) and open edge cases.
- **`resolve_ambiguities` (`task`, conditional):** Fires if `len(ambiguities) > 0` (`max_traversals: 2`). Runs targeted black-box experiments to resolve discrepancies, then loops back to `analysis_join`.
- **Firewall Cut-Set (`firewall_sanitize` -> `firewall_audit` -> `firewall_signoff`):**
  - Strips Room A paths/tool output, normalizes identifiers, runs the 5-stage Contamination Scanner (`max_traversals: 3`), and pauses at `firewall_signoff` (`gate_request`) in `Organon`'s web visualizer (unless `--auto-approve-clean-audit` is explicitly set for a synthetic CI benchmark run with `0` scanner `ERROR` findings).
  - On `gate_resolve(approved=true)`, promotes verified SHA-256 artifacts into `room-b/specs/`, writes `state.room_b_clean.promoted_spec_manifest`, appends a signed entry to `provenance-audit.v1.jsonl`, and snapshots `graph_checkpoint("cp_stage2_clean_spec")`.

#### Stage 3: Human-in-the-Loop Architecture Gate & Project Scaffolding (`room_b`)
- **`propose_architecture` (`task`):** A fresh Room B architect agent reads ONLY `room-b/specs/` and drafts:
  - Feature parity matrix classifying every feature as `must-have`, `should-have`, `drop`, or `improve` (e.g., dropping telemetry/DRM/account-wall features while adding self-hosted ergonomics).
  - Target stack recommendation from approved ExoKomodo templates (`c`, `golang`, `python`, `rust`, `typescript`, or in-tree `summa` Scheme).
  - High-level module decomposition and, for UI/web targets, **default `cuj-design`-compatible layout** (`cuj/<slug>/cuj.md` + `spec.md`, strictly without Git submodules).
- **`architecture_gate` (`gate`):** Surfaced in `Organon`'s web visualizer. Human edits/approves parity decisions, final repository name, target language, and opt-in `sync_github_issues: bool` (defaults to `false`). Rejecting with feedback loops via `on_fail` (`max_traversals: 3`) back to `propose_architecture`.
- **`scaffold_project` (`task`):** Executes `exokomodo/templates`:
  ```sh
  make -C <templates_path> new LANG=<c|golang|python|rust|typescript> NAME=<target_name> DEST=<run-dir>/room-b/target-repo
  ```
  Then initializes a fresh Git repository (`git init -b main`), validates `MIT-0` (`Copyright 2026 ExoKomodo`), `.github/CODEOWNERS` (`* @exokomodo/admins`), adds `CC0-1.0` headers for `docs/` and `specs/`, copies sanitized planning docs + default `cuj-design`-compatible `cuj/<slug>/cuj.md` + `spec.md` journeys for UI/web targets (no Git submodules, honoring ADR 0001), wires the language-appropriate conformance test runner harness, and creates an initial signed commit (`git commit -s`).
- **`scaffold_verify` (`verification`):** Runs the template's native build, lint, format, and smoke test commands (`make check` / `pytest` / `cargo test` / `go test` / `bazel test` / `npm test`). `on_fail` -> `scaffold_project` (`max_traversals: 2`).
- **Checkpoint:** `graph_checkpoint("cp_stage3_scaffolded")`.

#### Stage 4: Spec-to-Issue Compiler & Dynamic Graph Expansion (`room_b`)
- **`compile_issues` (`task`):** Compiles approved `must-have` / `should-have` features, module boundaries, and conformance test IDs into atomic, dependency-ordered internal issues under `room-b/issues/`:
  - Enforces bounded issue granularity (each issue targets 1–3 cohesive modules and 1–N linked conformance tests).
  - Assigns `owned_paths[]` globs per issue so parallel workers on independent graph branches avoid merge conflicts.
- **`validate_issue_plan` (`verification`):** Deterministic validator checking: (a) issue dependency DAG is acyclic, (b) 100% of `must-have` features and `required` conformance tests are assigned to at least one issue, (c) no two parallel-eligible issues claim overlapping write paths without an explicit `depends_on` edge. `on_fail` -> `compile_issues` (`max_traversals: 2`).
- **`sync_github_issues` (`task`, conditional):** Disabled by default (`room-b/issues/` is the local canonical backlog); when opted in via `sync_github_issues: true` at Stage 3's gate, creates/updates issues on the target repository's GitHub issue board (linking back to `room-b/specs/` and `workspace/planning/`), storing `github_issue_number` in each local `issue.v1.json`.
- **`expand_execution_graph` (`task`):** Invokes `Organon`'s **`graph_expand`** MCP tool to materialize all per-issue `subgraph` nodes, inter-issue `depends_on` edges, `integration_join`, `full_conformance_verify`, `clean_room_and_license_audit`, and `release_gate`.
- **Checkpoint:** `graph_checkpoint("cp_stage4_expanded")`.

#### Stage 5: Autonomous Execution & Differential Verification (`room_b` + Oracle Proxy)
- One or more concurrent Room B worker agents (running on isolated Git worktrees `room-b/worktrees/iss-XXXX` branching from integration branch `lysis/integration`) run the standard `Organon` worker loop:

```mermaid
sequenceDiagram
    participant W as Room B Worker (fresh session)
    participant WG as Organon MCP
    participant Repo as Git Worktree (lysis/iss-XXXX)
    participant OP as Black-Box Oracle Proxy

    W->>WG: graph_next_work(compartment="room_b", role="implementer")
    WG-->>W: node_id="sg_iss_0004.implement"
    W->>WG: node_claim(node_id, worker_session_id)
    WG-->>W: clean state slice + ISS-0004.json + spec URIs
    loop While implementing
        W->>Repo: Edit code & unit tests (MIT-0)
        W->>WG: node_heartbeat + node_progress(pct, message)
    end
    W->>WG: node_complete(node_id, artifacts=[branch_ref])

    Note over WG: Schedules sg_iss_0004.unit_test -> on_pass -> behavioral_verify
    W->>WG: node_claim("sg_iss_0004.behavioral_verify")
    W->>OP: POST /v1/oracle/run-case(test_ids=ISS-0004.conformance_test_ids)
    OP-->>W: { passed: false, diff_summary: ["CONF-0019: exit_code expected 2 got 1"] }
    W->>WG: node_fail(node_id, structured_diagnostics)
    Note over WG: Follows on_fail edge (traversal 1 of 4) -> re-queues implement!
```

- **Differential Verification Strategies:**
  1. **Golden Fixture Replay:** Deterministic CLI invocations, file-format encode/decode round-trips, or recorded HTTP/RPC transcripts verified against SHA-256-locked expected outputs.
  2. **Live Side-by-Side Oracle Comparison:** Sends identical deterministic and property-based inputs to both the sandboxed Room A target (via Oracle Proxy) and the Room B build, comparing normalized outputs, status codes, wire frames, or protocol state transitions.
  3. **UI / CUJ Functional & Accessibility Equivalence:** Executes Playwright CUJ scripts against the new web/desktop app asserting accessibility-tree roles, keyboard/form interactions, routing, and persisted state outcomes—deliberately verifying *functional UX parity* rather than copyrighted visual styling.
- **Final Verification & Compliance Tail:**
  - `full_conformance_verify`: Runs the complete conformance suite across the integrated codebase.
  - `clean_room_and_license_audit`: Re-runs the Contamination Scanner over the entire Room B source tree (`git diff`), verifies `MIT-0` (`Copyright 2026 ExoKomodo`), `CC0-1.0` docs, `.github/CODEOWNERS`, DCO `Signed-off-by:` trailers on all commits, and verifies the hash chain of `provenance-audit.v1.jsonl`.
  - `release_gate`: Final human approval in `Organon`'s web visualizer before tagging/opening PR on the target repository.

### 3.4 Concrete `Organon` Blueprint & `graph_expand` Contract

Lysis's blueprint compiler emits standard `Organon` graph payloads. Below is an abridged `graph_submit` blueprint (Stages 1–4) and a Stage 4 `graph_expand` payload:

```json
{
  "graph_id": "lysis-20261217-example-cli",
  "title": "REA Clean-Room Re-Implementation: example-cli",
  "metadata": {
    "toolkit": "lysis",
    "mode": "clean-room",
    "isolation_policy": {
      "compartments": ["room_a", "firewall", "room_b"],
      "taint_compartment": "room_a",
      "clean_compartment": "room_b",
      "required_cut_set_nodes": ["firewall_audit", "firewall_signoff"]
    }
  },
  "state_schema": {
    "room_a_raw": {
      "visibility": ["room_a", "firewall"],
      "fields": {
        "surface_inventory": { "reducer": "replace" },
        "feature_fragments": { "reducer": "append_dedup_by_id" },
        "schema_fragments": { "reducer": "merge_schema_map" },
        "conformance_fragments": { "reducer": "append_dedup_by_id" },
        "ambiguities": { "reducer": "replace" }
      }
    },
    "room_b_clean": {
      "visibility": ["firewall", "room_b"],
      "fields": {
        "promoted_spec_digests": { "reducer": "replace" },
        "parity_decisions": { "reducer": "replace" },
        "target_repo": { "reducer": "replace" },
        "compiled_issues": { "reducer": "replace" },
        "completed_issue_ids": { "reducer": "union_set" }
      }
    }
  },
  "nodes": [
    {
      "id": "analysis_fanout",
      "kind": "fanout",
      "compartment": "room_a",
      "reads_state": ["room_a_raw.surface_inventory"]
    },
    {
      "id": "analysis_join",
      "kind": "join",
      "compartment": "room_a",
      "reads_state": ["room_a_raw.*"],
      "writes_state": ["room_a_raw.ambiguities"]
    },
    {
      "id": "firewall_audit",
      "kind": "verification",
      "compartment": "firewall",
      "reads_state": ["room_a_raw.*"],
      "writes_state": ["room_b_clean.promoted_spec_digests"]
    },
    {
      "id": "firewall_signoff",
      "kind": "gate",
      "compartment": "firewall",
      "gate_config": {
        "title": "Clean-Room Legal Hygiene Sign-Off",
        "artifacts": ["firewall/contamination-report.json", "firewall/sanitized-bundle/behavioral-spec.md"]
      }
    },
    {
      "id": "expand_execution_graph",
      "kind": "task",
      "compartment": "room_b",
      "reads_state": ["room_b_clean.compiled_issues", "room_b_clean.target_repo"]
    }
  ],
  "edges": [
    { "from": "analysis_join", "to": "resolve_ambiguities", "kind": "conditional", "when": "len(state.room_a_raw.ambiguities) > 0", "max_traversals": 2 },
    { "from": "analysis_join", "to": "firewall_sanitize", "kind": "conditional", "when": "len(state.room_a_raw.ambiguities) == 0" },
    { "from": "firewall_audit", "to": "firewall_sanitize", "kind": "on_fail", "max_traversals": 3 },
    { "from": "firewall_audit", "to": "firewall_signoff", "kind": "on_pass" },
    { "from": "firewall_signoff", "to": "propose_architecture", "kind": "on_pass" }
  ]
}
```

When `expand_execution_graph` runs in Stage 4, it invokes `graph_expand` to attach the dynamic Stage 5 issue subgraphs:

```json
{
  "graph_id": "lysis-20261217-example-cli",
  "anchor_node": "expand_execution_graph",
  "nodes": [
    {
      "id": "sg_iss_0001",
      "kind": "subgraph",
      "compartment": "room_b",
      "metadata": { "issue_id": "ISS-0001", "owned_paths": ["src/parser/**"] },
      "subgraph": {
        "nodes": [
          { "id": "implement", "kind": "task", "compartment": "room_b", "allowed_roles": ["implementer"] },
          { "id": "unit_test", "kind": "verification", "compartment": "room_b", "allowed_roles": ["verifier"] },
          { "id": "behavioral_verify", "kind": "verification", "compartment": "room_b", "allowed_roles": ["verifier"] },
          { "id": "review_and_merge", "kind": "task", "compartment": "room_b", "allowed_roles": ["reviewer"] },
          { "id": "escalation_gate", "kind": "gate", "compartment": "room_b" }
        ],
        "edges": [
          { "from": "implement", "to": "unit_test", "kind": "depends_on" },
          { "from": "unit_test", "to": "implement", "kind": "on_fail", "max_traversals": 4 },
          { "from": "unit_test", "to": "behavioral_verify", "kind": "on_pass" },
          { "from": "behavioral_verify", "to": "implement", "kind": "on_fail", "max_traversals": 4 },
          { "from": "behavioral_verify", "to": "review_and_merge", "kind": "on_pass" },
          { "from": "review_and_merge", "to": "implement", "kind": "on_fail", "max_traversals": 2 }
        ]
      }
    }
  ],
  "edges": [
    { "from": "expand_execution_graph", "to": "sg_iss_0001", "kind": "depends_on" },
    { "from": "sg_iss_0001", "to": "integration_join", "kind": "depends_on" }
  ]
}
```

---

## 4. Data Model, Schemas, Tool Adapters & Packaging

### 4.1 Canonical Intermediate Artifacts

All five intermediate artifacts are versioned JSON / JSONL (plus deterministic Markdown renderings for human gate review) dedicated under `CC0-1.0`.

#### 1. Feature Inventory (`feature-inventory.v1.json`)
Tracks every discovered capability, surface mapping, parity decision, and coverage status.

```json
{
  "schema_version": "lysis.feature-inventory.v1",
  "run_id": "lysis-20261217-example-cli",
  "target_classification": {
    "primary_kind": "cli_tui",
    "secondary_kinds": ["file_format_protocol"],
    "observed_surfaces": { "cli_commands": 6, "file_formats": 2, "env_vars": 4 }
  },
  "features": [
    {
      "id": "FEAT-0001",
      "slug": "config-file-parsing",
      "title": "Parse structured configuration files with section inheritance",
      "category": "data-format",
      "surface_refs": ["cli:--config", "format:example.conf"],
      "evidence_kinds": ["dynamic_cli_probe", "format_corpus"],
      "confidence": 0.96,
      "parity_decision": "must-have",
      "dependencies": [],
      "conformance_test_ids": ["CONF-0001", "CONF-0002", "CONF-0003"]
    }
  ]
}
```

#### 2. Behavioral Specification (`behavioral-spec.v1.json` + rendered `behavioral-spec.md`)
Implementation-independent description of contracts, schemas, state machines, error semantics, and CUJ user journeys. Contains **zero** proprietary code snippets or decompiler output.

```json
{
  "schema_version": "lysis.behavioral-spec.v1",
  "run_id": "lysis-20261217-example-cli",
  "clean_room_sanitized": true,
  "wire_interoperability_constants": [
    { "name": "cli_flag_config", "value": "--config", "justification": "CLI compatibility" },
    { "name": "header_magic", "value": "hex:45584b31", "justification": "File format framing" }
  ],
  "data_schemas": {
    "ConfigDocument": { "type": "object", "required": ["version", "profiles"], "properties": {} }
  },
  "state_machines": [
    {
      "id": "SM-0001",
      "feature_id": "FEAT-0002",
      "initial_state": "IDLE",
      "transitions": [
        { "from": "IDLE", "event": "OPEN_SESSION", "guard": "valid_token", "to": "ACTIVE", "outputs": ["status:200"] }
      ]
    }
  ],
  "interfaces": [
    {
      "id": "IF-CLI-001",
      "kind": "cli_subcommand",
      "command": "convert",
      "flags": [{ "name": "--strict", "type": "bool", "default": false }],
      "exit_codes": { "0": "success", "2": "invalid_input_syntax", "3": "io_error" },
      "invariants": ["Writes valid UTF-8 to stdout when --output is omitted"]
    }
  ],
  "user_journeys": [
    {
      "id": "CUJ-0001",
      "actor": "Developer",
      "trigger": "Runs convert on malformed file with --strict",
      "expected_outcome": "Exits with code 2, prints structured diagnostic to stderr, leaves output path untouched"
    }
  ]
}
```

#### 3. Conformance Test Manifest (`conformance-manifest.v1.json`)
Black-box executable verification contract bridging Room B builds and the Oracle Proxy / golden fixtures.

```json
{
  "schema_version": "lysis.conformance-manifest.v1",
  "run_id": "lysis-20261217-example-cli",
  "oracle_modes_supported": ["golden_fixture", "live_oracle_proxy"],
  "normalizers": {
    "strip_iso_timestamps": { "kind": "regex_replace", "pattern": "\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}Z", "replacement": "<TS>" },
    "normalize_temp_paths": { "kind": "path_placeholder", "placeholder": "<TMP>" }
  },
  "tests": [
    {
      "id": "CONF-0001",
      "feature_id": "FEAT-0001",
      "priority": "required",
      "oracle_mode": "golden_fixture",
      "runner": "cli",
      "input": { "args": ["convert", "--strict", "fixtures/in/valid_01.conf"], "stdin_file": null, "env": {} },
      "expected": {
        "exit_code": 0,
        "stdout_fixture": "fixtures/out/valid_01.json",
        "stdout_sha256": "e3b0c442...",
        "stderr_empty": true
      },
      "normalizers": ["strip_iso_timestamps"],
      "timeout_ms": 5000
    }
  ]
}
```

#### 4. Internal Issue Schema (`issue.v1.json`)
Concrete, dependency-ordered execution units compiled in Stage 4 and consumed by Stage 5 Room B workers.

```json
{
  "schema_version": "lysis.issue.v1",
  "id": "ISS-0001",
  "title": "Implement strict configuration parser and schema validator",
  "status": "ready",
  "priority": "p0",
  "feature_ids": ["FEAT-0001"],
  "cuj_refs": ["CUJ-0001"],
  "depends_on": [],
  "owned_paths": ["src/parser/**", "tests/test_parser.*"],
  "acceptance_criteria": [
    "Parses all valid configuration constructs defined in behavioral-spec.v1.json#ConfigDocument",
    "Returns exit code 2 on syntax errors in --strict mode without partial output writes",
    "Passes conformance tests CONF-0001, CONF-0002, CONF-0003"
  ],
  "conformance_test_ids": ["CONF-0001", "CONF-0002", "CONF-0003"],
  "clean_room_spec_digests": {
    "behavioral-spec.v1.json": "sha256:9f86d081...",
    "conformance-manifest.v1.json": "sha256:4b227777..."
  },
  "estimated_complexity": "medium",
  "work_graph_subgraph_id": "sg_iss_0001",
  "github_sync": { "repo": null, "issue_number": null, "url": null }
}
```

#### 5. Provenance & Clean-Room Audit Log (`provenance-audit.v1.jsonl`)
Append-only, hash-chained audit ledger (`entry_sha256 = sha256(prev_sha256 + canonical_json(payload))`) providing verifiable clean-room provenance for the final `MIT-0` repository:

```json
{"seq":1,"ts":"2026-12-17T10:00:00Z","event":"run_initialized","mode":"clean-room","target_sha256":"...","prev_sha256":"0000...","entry_sha256":"a1b2..."}
{"seq":2,"ts":"2026-12-17T10:12:44Z","event":"worker_session_tainted","worker_session_id":"sess-ext-01","compartment":"room_a","node_id":"analyze_static","prev_sha256":"a1b2...","entry_sha256":"c3d4..."}
{"seq":3,"ts":"2026-12-17T10:25:10Z","event":"firewall_scan_passed","scanner_version":"0.1.0","errors":0,"warnings":1,"max_ngram_overlap":4,"prev_sha256":"c3d4...","entry_sha256":"e5f6..."}
{"seq":4,"ts":"2026-12-17T10:28:00Z","event":"firewall_gate_approved","approver":"@exokomodo/admins","promoted_artifacts":{"behavioral-spec.v1.json":"sha256:9f86..."},"prev_sha256":"e5f6...","entry_sha256":"1122..."}
```

### 4.2 Pluggable Analyzer Adapter Contract

All target types share a single Stage 2 pipeline through Go's `AnalyzerAdapter` interface—implemented either natively inside Lysis or via a versioned **JSON-over-stdio subprocess plugin protocol (`lysis-adapter.v1`)** so external RE tools (Python/Node/shell/binary) plug in seamlessly:

```go
// AnalyzerAdapter executes Stage 1 surface discovery and Stage 2 deep analysis
// in-process (Go native baseline) or over lysis-adapter.v1 JSON-over-stdio subprocesses.
type AnalyzerAdapter interface {
    Name() string
    SupportedTargetKinds() []TargetKind
    ProbeCapabilities(ctx context.Context) (AdapterCapabilities, error)
    Discover(ctx context.Context, target TargetRef, workdir string) (SurfaceFragment, error)
    Analyze(ctx context.Context, target TargetRef, surfaces SurfaceInventory, workdir string) (AnalysisFragment, error)
}
```

External `lysis-adapter.v1` subprocess plugins accept one JSON request line on `stdin` (`{"protocol":"lysis-adapter.v1","op":"probe"|"discover"|"analyze",...}`) and emit one structured JSON response line on `stdout`.

**Built-In Adapter Catalog & Graceful Degradation:**

| Adapter | Target Kinds | Zero-External-Tool Go Baseline | Enhanced Subprocess Adapters (`lysis-adapter.v1`, Auto-Detected) |
| --- | --- | --- | --- |
| `cli-probe` | `cli_tui` | `--help`/`-h`/man-page parser, subcommand tree crawler, deterministic flag/stdin/exit-code matrix | `expect`/PTY driver for interactive TUIs |
| `binary-static` | `native_binary` | Go stdlib `debug/elf`, `debug/pe`, `debug/macho` headers, imports/exports, sections, strings | Ghidra Headless (`analyzeHeadless`), `radare2`/`rizin`, `objdump`/`nm` |
| `bytecode-bundle` | `bytecode_vm` | Zip/wheel/JAR/Wasm header & section scanner, source-map locator (`archive/zip`, stdlib) | `wasm-tools`, `javap`/`cfr` (JVM), `ilspycmd` (.NET), `tree-sitter` JS/Python AST adapter |
| `web-cuj-playwright` | `web_app_api`, `desktop_gui` | Native `net/http` OpenAPI/GraphQL/route & form crawler | Playwright Chromium/WebKit subprocess adapter (Accessibility Tree, DOM transitions, HAR) |
| `protocol-net` | `file_format_protocol`, `web_app_api` | Go `net`/HTTP/WebSocket probe, JSON/XML/header/frame structure inference | `mitmproxy`, `tshark`/PCAP parser |
| `format-corpus` | `file_format_protocol` | Magic bytes, TLV/chunk/delimiter grammar inference, JSON/TOML/YAML/SQLite schema inference | Differential mutation fuzzer against `lysis oracle-serve` |

### 4.3 Packaging, CLI, Optional MCP Helpers & `exokomodo/skills` Companion Skill

#### New Repository Structure (`exokomodo/lysis`)
Scaffolded from `exokomodo/templates/golang/` (`MIT-0`, `Copyright 2026 ExoKomodo`, `.github/CODEOWNERS` -> `* @exokomodo/admins`):

```text
lysis/
├── .github/
│   ├── CODEOWNERS                 # * @exokomodo/admins
│   └── workflows/
│       ├── ci.yml                 # go test -race, vet, cross-compile check
│       └── release.yml            # tagged static binaries + checksums.txt
├── LICENSE                        # MIT-0 (Copyright 2026 ExoKomodo)
├── go.mod                         # Module github.com/exokomodo/lysis
├── go.sum
├── Makefile
├── cmd/lysis/
│   └── main.go                    # CLI: init, run, analyze, audit, scaffold, compile-issues, verify, oracle-serve, mcp
├── internal/
│   ├── blueprints/                # Organon blueprint & graph_expand generators
│   ├── adapters/                  # AnalyzerAdapter registry, built-in Go adapters, lysis-adapter.v1 subprocess runner
│   ├── firewall/                  # Sanitizer, 5-stage Contamination Scanner, Provenance hash-chain ledger
│   ├── oracle/                    # Isolated Black-Box Oracle Proxy & differential normalizers
│   ├── compiler/                  # Spec-to-Issue compiler & optional GitHub Issues sync
│   ├── scaffolder/                # Wrapper over exokomodo/templates `make new` + CUJ layout + compliance checks
│   ├── schemas/                   # //go:embed Versioned JSON Schemas (v1) — CC0-1.0
│   └── mcp/                       # Optional thin helper MCP server (github.com/modelcontextprotocol/go-sdk)
├── adapters/                      # Optional external lysis-adapter.v1 helper scripts (Playwright, Ghidra/r2, mitmproxy)
├── benchmarks/                    # Synthetic canary-planted targets + clean-room red-team fixtures
├── docs/                          # CC0-1.0 documentation & protocol specs
└── tests/                         # Integration & contamination red-team suites
```

#### Thin MCP Helpers (`lysis mcp`)
Lysis's optional MCP helper server (built with `github.com/modelcontextprotocol/go-sdk` matching `Organon`) strictly complements (never duplicates) `Organon`:
- `lysis_adapter_probe` — lists available built-in and `lysis-adapter.v1` external RE tools.
- `lysis_contamination_scan` — runs the 5-stage firewall scan and returns structured findings.
- `lysis_oracle_diff` — invokes the Black-Box Oracle Proxy for one or more `CONF-*` test IDs.
- `lysis_scaffold_target` — invokes `exokomodo/templates`, generates default `cuj-design` layouts for UI/web targets, and verifies `MIT-0`/`CC0-1.0`/`CODEOWNERS` hygiene.
- `lysis_issue_query` — reads/updates local `room-b/issues/` status and optional GitHub sync links.

#### Companion Skill in `exokomodo/skills`
A new skill directory `skills/lysis/` (with `SKILL.md` + zero-dependency Python 3.11+ stdlib `scripts/bootstrap.py`) is registered in `exokomodo/skills/plugin.json` and `.claude-plugin/plugin.json` (installable via `npx skills add https://github.com/exokomodo/skills -s lysis -g`):
- **Composes with `Organon`'s skill (`skills/organon/`):**
  1. Verifies/bootstraps `Organon` (using its `bootstrap.py` / MCP server + 1:1 JSON CLI fallback for mid-session installs) and prints its live web visualizer URL.
  2. Bootstraps the `lysis` single binary on the spot using the exact same 3-tier resolution chain (`go install github.com/exokomodo/lysis/cmd/lysis@<PINNED_TAG_OR_LATEST>` -> SHA-256-verified GitHub Release binary -> local workspace checkout build).
  3. Guides the coordinator agent through submitting the Stage 1–4 blueprint via `graph_submit`.
  4. **Enforces clean-room agent hygiene at the coordinator level:** Explicitly instructs the coordinator to spawn *separate, fresh* subagent/worker sessions for Room A vs Room B—never pasting Room A raw captures or decompiled output into the coordinator or Room B prompt.
  5. Guides human check-ins at `firewall_signoff`, `architecture_gate`, and `release_gate` in `Organon`'s visualizer, and generates `cuj-design`-compatible `cuj/<slug>/` specs by default for UI/web targets.

---

## 5. Verification & Rollout Plan

### 5.1 Tiered Dogfooding & Benchmark Targets

To verify the toolkit end-to-end across target classes before using it on larger proprietary SaaS/desktop replacements, we define four progressive benchmark tiers:

| Tier | Benchmark Target | Target Kinds Exercised | Key Verification Focus |
| --- | --- | --- | --- |
| **Tier 0 (Synthetic Red-Team)** | `lysis-bench-kv` (small compiled C + Python CLI key-value store & custom binary file format authored by ExoKomodo with **planted canary strings**, hidden edge cases, and deliberate copyright traps) | `native_binary`, `cli_tui`, `file_format_protocol` | Clean-room firewall recall/precision, canary leak blocking, binary format round-trip, full 5-stage `Organon` graph automation. |
| **Tier 1 (Real Small CLI/Format)** | Small permissive/public-domain CLI & format parser (e.g., an INI/CSV/Markdown-to-HTML or `jq`-subset CLI tool) | `cli_tui`, `file_format_protocol` | Multi-language target scaffolding (`rust`, `golang`, `python`, `c`), golden-fixture differential parity >= 99%. |
| **Tier 2 (Web App & API)** | Small self-hosted REST + WebSocket web app (e.g., synthetic bookmark/notes/RSS web app modeled at `spigot` scale) | `web_app_api`, `bytecode_vm` (JS bundle) | Playwright UI/CUJ extraction, HAR/protocol schema inference, `typescript` scaffolding, functional accessibility-tree verification. |
| **Tier 3 (Stripped Native Binary & Desktop/Web GUI)** | Stripped C23/Rust binary (no debug symbols) + medium interactive GUI/web tool | `native_binary`, `desktop_gui` | Ghidra/radare2 adapter integration, ambiguity resolution loop, multi-worker parallel Room B execution & merge conflict isolation. |

### 5.2 Automated Test Suites

1. **Unit & Schema Tests:**
   - Validate all 5 artifact schemas (`v1`), state reducer determinism/idempotency, issue DAG cycle detection, file-ownership overlap checks, and `exokomodo/templates` scaffolding compliance (`MIT-0`, `CC0-1.0`, `CODEOWNERS`, DCO `git commit -s`).
2. **Clean-Room Contamination Red-Team Tests (CI-Blocking):**
   - *Negative leak tests:* Inject planted canary strings, decompiled C/Ghidra blocks (`FUN_00401230`), raw assembly, and copied SVG/CSS assets into Room A candidate specs -> assert `firewall_audit` FAILS with exact diagnostics and refuses Room B promotion.
   - *Taint isolation tests:* Attempt to claim a `room_b` node using a `worker_session_id` previously used on a `room_a` node -> assert hard rejection (`ERR_CLEAN_ROOM_TAINT_VIOLATION`).
   - *Bypass topology tests:* Submit a `graph_patch` adding a direct edge `analyze_static -> implement` bypassing `firewall_audit` -> assert rejection.
   - *Oracle scrub tests:* Force target crash with proprietary path/symbol in stderr -> assert Oracle Proxy redacts stderr before returning to Room B.
   - *Audit chain tests:* Tamper with any single byte in `provenance-audit.v1.jsonl` -> assert hash-chain verifier fails.
3. **End-to-End `Organon` Integration Tests:**
   - Spin up live `Organon` instance against Tier 0 (`lysis-bench-kv`) with mock/deterministic workers exercising:
     - `graph_submit` -> Stage 1 `on_fail` retry -> `cp_stage1_ingested`
     - Stage 2 `fanout` -> `join` reducers -> `resolve_ambiguities` conditional loop -> `firewall_audit` retry -> `gate_request`/`gate_resolve`
     - Stage 3 `scaffold_project` (testing `python` and `rust` templates)
     - Stage 4 `graph_expand` materializing 4+ issue subgraphs with diamond dependencies
     - Stage 5 concurrent workers claiming independent branches, deliberate `behavioral_verify` failure triggering `on_fail` loop, `max_traversals` exhaustion triggering `escalation_gate`, and `graph_checkpoint`/`graph_rollback` recovery.

### 5.3 Phased Rollout Milestones

| Milestone | Scope & Deliverables | Exit Criteria |
| --- | --- | --- |
| **M0: Repo & Contracts** | Scaffold `exokomodo/lysis` via `exokomodo/templates/golang/`; register in `workspace.toml`; lock `v1` JSON Schemas, `lysis-adapter.v1` subprocess contract, and `Organon` v1 MVP compartment interface. | `make check` and `ws.py validate --mode remote` pass; schema & blueprint contract tests green. |
| **M1: Firewall, Oracle Proxy & Tier 0 Benchmark** | Implement Room A/B workspace isolation, 5-stage Contamination Scanner, hash-chained `provenance-audit.v1.jsonl`, Go Black-Box Oracle Proxy, and `lysis-bench-kv` synthetic benchmark (with `--auto-approve-clean-audit` CI test mode). | 100% of red-team contamination & taint-isolation tests pass. |
| **M2: `Organon` Blueprint Compiler & Stages 1–4 Pipeline** | Implement `cli-probe` + `format-corpus` Go adapters, Stage 2 state reducers, `exokomodo/templates` scaffolder (all 5 approved languages + default `cuj-design` UI layout), local Spec-to-Issue compiler, and `graph_expand` emitter. | End-to-end Tier 0 dry-run through Stage 4 expands valid Stage 5 subgraphs in `Organon` live web visualizer. |
| **M3: Stage 5 Autonomous Workers & Tier 1 Dogfooding** | Wire full Room B worker execution loop, differential verification retries, `lysis mcp` helper server (`go-sdk`), and companion skill (`skills/lysis/`) in `exokomodo/skills`. Run full clean-room re-implementation of Tier 0 and Tier 1 CLI targets. | Unattended Tier 0 + Tier 1 builds pass 100% conformance, zero contamination, and full ExoKomodo compliance. |
| **M4: Binary, Bytecode & Web/CUJ Adapters (Tier 2–3)** | Ship `lysis-adapter.v1` subprocess bridges for `binary-static` (Ghidra/r2), `bytecode-bundle`, `web-cuj-playwright`, and `protocol-net`; add opt-in Stage 4 GitHub Issues sync. | Tier 2 web app and Tier 3 stripped binary benchmarks pass differential & CUJ parity gates. |
| **M5: Hardening & Org Adoption** | Performance tuning for large corpora, ADR documenting final clean-room policy (`planning/decisions/`), and first production ExoKomodo SaaS/app clean-room re-implementation. | Published `v0.1.0` release, updated `planning/ROADMAP.md`, and documented dogfooding case study. |

### 5.4 Cross-Repo Tracking Issues (To File Upon Proposal Acceptance)

Once Proposal 0003 is accepted, execution issues will be filed on each target repository's own GitHub issue board (linking back here):

- **`exokomodo/lysis`:** Go repo bootstrap, `v1` schemas, 5-stage Contamination Scanner & Provenance Audit Log, Black-Box Oracle Proxy, `Organon` Blueprint Compiler & `graph_expand` driver, Spec-to-Issue Compiler, `exokomodo/templates` Scaffolder (with default `cuj-design` UI layout), built-in Go + `lysis-adapter.v1` subprocess adapters, `lysis mcp`, and Tier 0–3 benchmark suite.
- **`exokomodo/skills`:** Add companion Lysis skill (`skills/lysis/SKILL.md` + `scripts/bootstrap.py`), register in `plugin.json` and `.claude-plugin/plugin.json`, document composition with `organon` and `cuj-design`, and add manifest/smoke tests.
- **`exokomodo/organon`:** Ship native `isolation_policy` (`compartment`, `reads_state`/`writes_state`, `disjoint_session_compartments`, `required_cut_sets`) in `Organon` v1 MVP so Lysis enforces clean-room isolation natively without an MCP wrapper proxy.
- **`exokomodo/workspace`:** Register new repo via `python3 scripts/ws.py add lysis --sync`, update `planning/ROADMAP.md`, and record clean-room governance ADR if promoted org-wide.
