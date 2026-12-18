# Proposal 0002: Organon — AI Work-Graph Engine, MCP Server & Live Visualizer

- **Status:** Accepted
- **Target Form:** Library / Tooling & Local Web App (Single-Binary CLI + MCP Server + Embedded Live Web Visualizer + Companion Agent Skill)
- **Affected Repos:** `exokomodo/organon` (new), `exokomodo/skills`, `exokomodo/workspace` (tracking & planning; consumed by sibling proposal [`0003-lysis`](./0003-lysis.md))
- **Related Designs:** [`planning/designs/0002-organon.md`](../designs/0002-organon.md)
- **Related Issues:**
  - `exokomodo/organon`: [#1](https://github.com/exokomodo/organon/issues/1) (Phase 1), [#2](https://github.com/exokomodo/organon/issues/2) (Phase 2), [#3](https://github.com/exokomodo/organon/issues/3) (Phase 3), [#4](https://github.com/exokomodo/organon/issues/4) (Phase 4), [#5](https://github.com/exokomodo/organon/issues/5) (Phase 5)
  - `exokomodo/skills`: [#1](https://github.com/exokomodo/skills/issues/1) (companion skill)

## Problem & SaaS / Tool Replaced

### The Fragility of Prompt Loops and Linear Checklists

AI coding agents today mostly operate in one of two brittle modes:

1. **Unstructured autonomous prompt loops** (e.g., bash retry loops like early-2026 `ralph`, or open-ended single-agent ReAct loops): Work state lives inside an ephemeral LLM context window. When context compacts, a session crashes, or a task spans multiple worker agents, the agent loses track of what is verified, what failed, and what remains—often repeating work, declaring premature victory, or spiraling into unbounded retry loops.
2. **Flat linear TODO lists**: Built-in agent checklists cannot express parallel fan-out/fan-in, typed shared state, conditional routing, dynamic subgraph expansion after discovery, human-in-the-loop (HITL) approval gates, or **bounded verification cycles** (e.g., `implement -> verify -> fail -> fix -> re-verify`).

### Proprietary SaaS & Heavyweight Frameworks Replaced

Inspired by Nhu Hoang's *"Graph Engineering for AI Agents: From Prompts and Loops to Workflows"*, modern agent reliability requires moving from ad-hoc prompts and loops to **explicit directed cyclic graphs (DCGs) with typed state reducers, conditional routing, explicit cycle budgets, and checkpointed persistence**. Existing tools in this space have major drawbacks for ExoKomodo's local-first, public-domain ethos:

- **Hosted / Proprietary Control Planes** (LangGraph Cloud / LangSmith Studio, Temporal Cloud, proprietary agent orchestration SaaS): Require accounts, telemetry, paid studio UIs, or heavyweight cloud infrastructure just to visualize and steer a local coding workflow.
- **Framework-Coupled Runtimes** (Python-only LangGraph SDKs, framework-specific graphs): Force agents to be written *inside* a single Python framework rather than letting *any* MCP-capable AI agent (Claude Code, Codex, Antigravity, Copilot CLI, custom agents) submit, inspect, and execute work graphs over an open protocol.
- **Zero-Observability Multi-Agent Runs**: When sibling projects like `Lysis` (`0003-lysis`) fan out reverse-engineering and re-implementation across dozens of modules and parallel subagents, humans have no live, trustworthy control plane to see topology, active leases, cycle counts, artifacts, or pending approval gates.

## Goals & Non-Goals

### Goals

1. **Canonical Externalized Source of Truth:** Persist the full work graph, node statuses, artifacts, shared state, event log, and checkpoints in local ACID storage (SQLite WAL) so agent context compaction, session restarts, or multi-agent handoffs never lose state.
2. **First-Class Bounded Cycles:** Support directed cyclic graphs natively (e.g., `implement -> verify -> on_fail -> fix -> re-verify`) with mandatory cycle budgets (`max_traversals`), node retry caps (`max_retries`), and run-level step fuses validated at submission time so loops can never run away.
3. **Dynamic Runtime Subgraph Expansion:** Allow a planning or discovery node to expand into $N$ typed subgraphs (tasks, verifiers, gates, fan-out/join) at runtime without losing history—directly supporting `Lysis` (`0003-lysis`) discovery-to-implementation workflows.
4. **MCP-Native Multi-Agent Coordination:** Expose a complete Model Context Protocol (MCP) tool & resource surface supporting safe concurrent claims via leases/heartbeats, optimistic concurrency (CAS), and deterministic shared-state reducers so parallel workers never clobber each other.
5. **Embedded Live Web Visualizer & Control Plane:** Serve a real-time localhost web UI directly from the tool itself (zero separate frontend server or Node.js runtime) displaying cyclic graph topology cleanly, live node progress, attempt histories, artifacts, state diffs, event timelines, and interactive HITL gate approvals/overrides.
6. **Instant On-the-Spot Installation via Companion Skill:** Ship a companion skill in `exokomodo/skills` (`skills/organon/SKILL.md`) that automatically detects, installs/updates on the spot, verifies connectivity (with 1:1 CLI JSON fallback if MCP is not yet loaded in the current session), prints the live visualizer URL, and teaches any AI agent how to drive the graph reliably.
7. **Public-Domain Licensing & Org Compliance:** Dedicated entirely to the public domain (`MIT-0` with `Copyright 2026 ExoKomodo` for code; `CC0-1.0` for docs/data; `* @exokomodo/admins` in `.github/CODEOWNERS`; tracked in `workspace.toml`).

### Non-Goals

- **Not a Hosted Cloud SaaS or Multi-Tenant Scheduler:** The tool runs locally on a developer's or agent's machine (loopback-only by default). Remote distributed clustering is out of scope for v1.
- **Not an LLM Inference Runtime:** The engine orchestrates and persists *work state*, leases, reducers, and gates—it does **not** wrap LLM provider APIs or call models directly. External AI agents act as the workers over MCP/CLI.
- **Not a Replacement for GitHub Issues:** Per-repo backlog tracking stays on GitHub Issues; the work graph tracks active execution topology, verification cycles, and fine-grained artifacts (and can link to/from GitHub Issue/PR URLs as node artifacts).
- **Not an Unsandboxed Remote Code Execution Engine:** Verification is agent-attested by default (agents run checks in their own sandboxed environment and submit structured evidence/diagnostics), with an opt-in `--allow-local-validators` flag when deterministic engine-executed local shell/file checks are explicitly desired.

## High-Level Approach

### Decisive Language Choice: Go (Primary) vs. Python

Because the companion skill in `exokomodo/skills` **must guarantee instant, on-the-spot installation and execution** for any agent or user, we evaluated the two eligible instant-install runtimes from ExoKomodo's approved language list (**Go** vs. **Python**):

| Criterion | **Go (Recommended)** | **Python (`uvx` / `pipx`)** |
| --- | --- | --- |
| **On-the-spot install ergonomics** | Single command `go install github.com/exokomodo/organon/cmd/organon@latest` straight from GitHub (no PyPI publishing needed), **plus** zero-toolchain prebuilt static binaries from GitHub Releases (`curl` + SHA-256). | Requires `uv` or `pipx` pre-installed (`uvx --from git+...` needs git + wheel build), or hits PEP 668 `externally-managed-environment` errors on modern macOS/Linux system Python. |
| **Web UI asset bundling** | First-class `//go:embed` compiles static HTML/CSS/JS directly into the single binary. Zero runtime Node.js, zero package-data path bugs. | Must ship static assets inside wheel `package_data` and manage runtime serving across varying virtualenvs. |
| **MCP + HTTP/SSE + SQLite concurrency** | Native goroutines handle MCP stdio/Streamable-HTTP, embedded web server, SSE fan-out broker, background lease sweeper, and SQLite WAL cleanly in one `<15ms` startup binary. | GIL + `asyncio` impedance mismatch with blocking stdlib `sqlite3`; higher cold-start latency (~150–400ms) per spawned stdio MCP process. |
| **Zero-CGO cross-platform SQLite** | Pure-Go `modernc.org/sqlite` compiles with `CGO_ENABLED=0` across macOS (arm64/amd64), Linux (arm64/amd64), and Windows (amd64). | Stdlib `sqlite3` is great, though SQLite extension/version parity varies across OS Python builds. |
| **ExoKomodo template fit** | Supported by `exokomodo/templates` (`golang`) with `MIT-0`, `CODEOWNERS`, and CI. | Also supported (`python`), well-suited for lightweight helper scripts (e.g., skill `bootstrap.py`). |

**Decision:** Build the core engine, MCP server (using the official `github.com/modelcontextprotocol/go-sdk` behind an internal transport interface), CLI, local hub daemon, and embedded web UI in **Go** (zero-CGO pure-Go SQLite + `//go:embed` prebuilt TypeScript static assets in `web/dist/`). Use a zero-dependency **Python 3.11+ stdlib** bootstrap helper inside `exokomodo/skills/skills/organon/scripts/bootstrap.py` (matching existing `exokomodo/skills` conventions) so the companion skill works portably across macOS, Linux, and Windows to detect, install (`go install` or verified GitHub Release binary), and verify the Go executable on the spot.

### Architecture Summary

1. **Core Graph Engine & Persistent Store (Go + SQLite WAL):**
   - Stores graphs, runs, nodes, edges (with `max_traversals` and `traversal_count`), attempts, artifacts, typed shared state with deterministic reducers, native clean-room `isolation_policy`, append-only event logs, and checkpoints in an XDG state directory keyed by repo hash (`$XDG_STATE_HOME/exokomodo/organon/<repo-hash>/state.db`, overridable via `--db` / `ORGANON_DB`) so Git working trees remain completely clean.
   - Enforces Tarjan SCC cycle-bound validation on submission and dynamic expansion (`graph_expand`).
2. **Multi-Agent Shared Hub & MCP Surface:**
   - Exposes 14 structured MCP tools (`graph_submit`, `graph_patch`/`graph_expand`, `graph_status`, `graph_next_work`, `node_claim`, `node_heartbeat`, `node_progress`, `node_complete`, `node_fail`, `gate_request`, `gate_resolve`, `graph_checkpoint`, `graph_rollback`, `graph_events`) plus read-only MCP resources over **stdio** and **Streamable HTTP**.
   - Multiple concurrent stdio MCP agent processes coordinate safely over SQLite WAL (`BEGIN IMMEDIATE` lease CAS + fencing tokens) and attach to an auto-elected local hub daemon so all agents feed one unified live web UI without port collisions.
   - Every MCP tool has a **1:1 identical JSON CLI command** (`organon cli <tool>`) so an agent installing the skill mid-session can use the engine immediately without restarting its MCP host.
3. **Embedded Live Web Visualizer (Compiled TypeScript SVG/Canvas via `embed.FS` + SSE):**
   - Renders forward DAG edges in a clean layered Sugiyama layout (grouping dynamically expanded subgraphs into collapsible compound containers) and routes cyclic back-edges along dedicated return lanes with explicit traversal badges (`2/3`).
   - Streams updates via SSE (`Last-Event-ID` backed by `events.seq`) and provides an interactive inspector (logs, attempts, artifacts, state diffs, event timeline) plus token-protected HITL gate approval/rejection and manual retry/override controls.
4. **Companion Skill (`exokomodo/skills/skills/organon/`):**
   - Registered in `plugin.json` and `.claude-plugin/plugin.json` following `exokomodo/skills` conventions.
   - Automates on-the-spot binary installation, hub/UI launch, MCP config generation, CLI fallback, and agent graph-decomposition/verification-loop discipline.
5. **Licensing & Governance:**
   - New repo `exokomodo/organon` scaffolded from `exokomodo/templates/golang` with `MIT-0` (`Copyright 2026 ExoKomodo`), `.github/CODEOWNERS` (`* @exokomodo/admins`), and `CC0-1.0` for docs/planning artifacts.
   - Registered in `exokomodo/workspace/workspace.toml` via `python3 scripts/ws.py add organon --sync`.

See [`planning/designs/0002-organon.md`](../designs/0002-organon.md) for full data models, reducer semantics, MCP JSON schemas, layout architecture, companion skill specification, and verification plan.

## Resolved Architecture Decisions

1. **MCP Transport Layer:** Use the official MIT-licensed `github.com/modelcontextprotocol/go-sdk` behind an internal transport interface (`internal/mcp`), tracking MCP spec updates (stdio + Streamable HTTP) cleanly while remaining easy to swap if needed.
2. **Default Database & Hub State Path:** Store state outside Git working trees in an XDG state directory keyed by canonical repo/cwd hash (`$XDG_STATE_HOME/exokomodo/organon/<repo-hash>/state.db`, with `hub.json`, `hub.lock`, and `hub.sock` alongside it; overridable via `--db` or `ORGANON_DB`).
3. **Local Validator Execution (v1):** Agent-attested verification by default + opt-in `--allow-local-validators` CLI/server flag to execute declared local shell/file checks when explicitly requested.
4. **Embedded Web Visualizer Authoring:** Author the frontend in TypeScript (`web/src/`) compiled into prebuilt static assets (`web/dist/`) and embedded into the Go binary via `//go:embed` (zero Node.js at runtime).
5. **Native Clean-Room Isolation (for `Lysis` & Clean-Room Consumers):** Ship `isolation_policy` (`compartment`, `reads_state`/`writes_state` slices, `disjoint_session_compartments`, and `required_cut_sets`) natively in **`organon` v1 MVP** (Phase 1 engine/store + Phase 2 MCP enforcement) for kernel-level clean-room guarantees from day one.
