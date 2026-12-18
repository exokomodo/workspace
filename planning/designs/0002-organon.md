# Design 0002: Organon — Architecture, MCP Contract, Visualizer & Companion Skill

- **Status:** Ready for Implementation
- **Proposal:** [`planning/proposals/0002-organon.md`](../proposals/0002-organon.md)
- **Affected Repos:** `exokomodo/organon` (new Go repo), `exokomodo/skills`, `exokomodo/workspace` (sibling consumer: [`0003-lysis`](./0003-lysis.md))
- **Licensing:** Code under `MIT-0` (`Copyright 2026 ExoKomodo`); documentation, schemas, and planning artifacts under `CC0-1.0`; `.github/CODEOWNERS` set to `* @exokomodo/admins`.

---

## 1. Context & Architecture

### 1.1 Design Thesis

Inspired by *"Graph Engineering for AI Agents: From Prompts and Loops to Workflows"*, Organon replaces fragile in-context agent loops and flat checklists with an **externalized, ACID-persisted Directed Cyclic Graph (DCG)** that serves as the **canonical source of truth** for AI agents and human operators.

Key architectural invariants:

1. **Graph state outlives every agent turn:** Context compaction, crashes, or subagent restarts resume cleanly from the persisted graph and event log.
2. **Cycles are first-class and provably bounded:** Verification loops (`implement -> verify -> on_fail -> fix -> re-verify`) are explicitly modeled as cyclic back-edges with mandatory `max_traversals` budgets validated before execution.
3. **Parallelism is deterministic:** Multiple worker agents safely claim ready nodes via time-bounded leases + fencing tokens and update shared state strictly through declared deterministic reducers.
4. **Instant on-the-spot availability:** One self-contained Go binary (embedded web UI + zero-CGO SQLite + MCP server + 1:1 JSON CLI) paired with an auto-bootstrapping companion skill in `exokomodo/skills`.

### 1.2 Language & Runtime Selection: Go vs. Python

| Dimension | **Go (Selected Primary)** | **Python (`uvx` / `pipx`)** |
| --- | --- | --- |
| **Instant Install** | `go install github.com/exokomodo/organon/cmd/organon@latest` pulls directly from GitHub with no package registry publishing; prebuilt static GitHub Release tarballs cover zero-toolchain machines. | `uvx --from git+...` requires `uv` + `git` + wheel build; `pip` hits PEP 668 system-Python blocks on modern macOS/Linux. |
| **Web UI Bundling** | `//go:embed web/dist/*` compiles the entire frontend into the single binary. Zero runtime Node.js or virtualenv path issues. | Wheel `package_data` + runtime static file resolution across virtualenvs. |
| **Concurrency** | Native goroutines multiplex MCP stdio/HTTP, embedded HTTP/SSE broker, lease sweeper, and SQLite WAL in one binary (`<15ms` cold start). | GIL + blocking stdlib `sqlite3` inside `asyncio` event loops; higher stdio cold-start latency (~150–400ms). |
| **Zero-CGO Persistence** | `modernc.org/sqlite` provides pure-Go SQLite with WAL & JSON1, cross-compiling with `CGO_ENABLED=0` for macOS, Linux, and Windows. | Stdlib `sqlite3` is convenient but ties SQLite feature versions to the host Python build. |
| **Dependency Footprint** | Ultra-lean: Go stdlib + `modernc.org/sqlite` + official `github.com/modelcontextprotocol/go-sdk` (wrapped behind an internal transport interface). | Requires third-party `mcp`, ASGI server (`uvicorn`/`starlette`), and SSE libraries. |

**Architecture Split:**
- **`exokomodo/organon` (Go 1.24+):** Graph engine, SQLite store, reducer evaluator, condition evaluator, MCP server, CLI, local hub daemon, and `//go:embed` web visualizer.
- **`exokomodo/skills/skills/organon/scripts/bootstrap.py` (Python 3.11+ stdlib only):** Cross-platform on-the-spot binary detector/installer/doctor script following existing `exokomodo/skills` conventions.

### 1.3 System Topology & Multi-Agent Concurrency

A critical practical constraint of MCP coding agents (Claude Code, Codex, Antigravity, Cursor) is that **each agent or subagent session spawns its own stdio MCP child process**. If every process ran an isolated HTTP server or held an exclusive DB lock, multi-agent runs would fragment the web UI and fail on contention.

Organon solves this with **Shared SQLite WAL + an Auto-Electing Local Hub**:

```mermaid
flowchart LR
    subgraph Agents["AI Agent Processes"]
        A1["Orchestrator Agent (MCP stdio)"]
        A2["Worker Agent 1 (MCP stdio)"]
        A3["Worker Agent 2 (CLI / MCP stdio)"]
    end

    subgraph Runtime["Local organon Runtime"]
        M1["organon mcp (proc 1)"]
        M2["organon mcp (proc 2)"]
        C3["organon cli (proc 3)"]
        HUB["Auto-Elected Local Hub\n127.0.0.1:<port> + Unix Socket\n(HTTP API + SSE Broker + Lease Sweeper)"]
    end

    DB[("SQLite WAL\n$XDG_STATE_HOME/exokomodo/organon/<hash>/state.db")]
    UI["Browser: Live Web Visualizer\n(Embedded embed.FS + SSE)"]

    A1 <--> M1
    A2 <--> M2
    A3 <--> C3

    M1 -->|"Fast path: forward/notify"| HUB
    M2 -->|"Fast path: forward/notify"| HUB
    C3 -->|"Fast path: forward/notify"| HUB

    M1 -.->|"Fallback: direct WAL TX"| DB
    M2 -.->|"Fallback: direct WAL TX"| DB
    HUB <-->|"BEGIN IMMEDIATE + WAL"| DB
    HUB <-->|"REST + SSE (Last-Event-ID)"| UI
```

#### Hub Election & Discovery Protocol
1. **Database & State Dir Resolution:** Resolved in order: `--db <path>` flag -> `ORGANON_DB` env var -> `$XDG_STATE_HOME/exokomodo/organon/<repo-hash>/state.db` (Unix fallback `~/.local/state/exokomodo/organon/<repo-hash>/state.db`; Windows `%LOCALAPPDATA%\exokomodo\organon\<repo-hash>\state.db`, where `<repo-hash>` is the truncated SHA-256 of the canonical `<git-repo-root>` or `<cwd>`). Git working trees stay 100% clean.
2. **Hub Lockfile (`<state-dir>/hub.json`):** Stores `{pid, port, socket_path, token, db_path, version, started_at}` inside the same resolved state directory alongside `state.db` (with `hub.sock` on Unix). Acquired via atomic `O_CREATE|O_EXCL` / `flock` lock on `<state-dir>/hub.lock`.
3. **Startup / Attach:**
   - When any `organon mcp --ui` or `organon cli` runs, it checks `<state-dir>/hub.json` and pings `GET /healthz` over the local Unix domain socket (or `127.0.0.1:<port>` on Windows).
   - If healthy, the process attaches to the existing hub: mutations either route through the hub's local socket (giving instant zero-polling SSE fan-out) or commit directly via SQLite WAL and send a lightweight `POST /internal/notify` event-seq poke.
   - If missing or stale (dead PID), the process spawns `organon hub --db <path> --port 0` (preferring default `127.0.0.1:7742`, falling back to an ephemeral loopback port) as a detached background daemon, waits up to 2s for `healthz`, and returns the live URL (`http://127.0.0.1:<port>/?token=<token>` or run-scoped link).
   - If the hub crashes mid-run, MCP/CLI processes **never block**: they fall back immediately to direct SQLite `BEGIN IMMEDIATE` WAL transactions (`PRAGMA busy_timeout = 5000`) and run lazy lease expiration inside `graph_next_work`.
4. **Idle Shutdown:** Auto-spawned hubs shut down gracefully after an idle period (default `30m` with no active SSE clients and no `in_progress` leases; configurable via `--idle-timeout`, disabled when started explicitly via `organon serve`).

### 1.4 Repository Layout (`exokomodo/organon`)

Scaffolded from `exokomodo/templates/golang`:

```text
exokomodo/organon/
├── .github/
│   ├── CODEOWNERS               # * @exokomodo/admins
│   └── workflows/
│       ├── ci.yml               # go test -race, vet, frontend tests, cross-compile check
│       └── release.yml          # tagged GoReleaser/static builds + checksums.txt
├── cmd/organon/
│   └── main.go                  # subcommands: mcp, hub/serve, cli, version, doctor
├── internal/
│   ├── engine/                  # Graph engine, SCC cycle validator, scheduler, lease manager
│   ├── reducer/                 # Deterministic state reducers + schema validation
│   ├── expr/                    # Safe bounded condition expression parser & evaluator
│   ├── store/                   # SQLite WAL schema, migrations, CAS queries, snapshots
│   ├── mcp/                     # Official go-sdk MCP server behind internal transport interface (stdio + Streamable HTTP)
│   ├── hub/                     # Local hub election, SSE event broker, lease sweeper, HTTP API
│   └── web/                     # //go:embed dist/* handler
├── web/                         # Frontend source (TypeScript + SVG/Canvas graph UI)
│   ├── src/                     # Layout engine, back-edge router, SSE store, inspector panels
│   └── dist/                    # Prebuilt static assets embedded into Go binary
├── docs/                        # CC0-1.0 documentation & protocol examples
├── LICENSE                      # MIT-0 (Copyright 2026 ExoKomodo)
├── go.mod
├── go.sum
├── Makefile
└── README.md
```

---

## 2. Data Model & Engine Semantics

### 2.1 Relational Schema (SQLite WAL)

All tables live in a single SQLite file with `PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000;`.

```sql
CREATE TABLE runs (
    run_id              TEXT PRIMARY KEY,
    graph_id            TEXT NOT NULL,
    title               TEXT NOT NULL,
    schema_version      INTEGER NOT NULL DEFAULT 1,
    revision            INTEGER NOT NULL DEFAULT 1,
    status              TEXT NOT NULL CHECK (status IN (
                            'created','running','waiting_gate','paused','completed','failed','aborted'
                        )),
    metadata_json       TEXT NOT NULL DEFAULT '{}',
    state_schema_json   TEXT NOT NULL DEFAULT '{}',
    state_json          TEXT NOT NULL DEFAULT '{}',
    isolation_policy_json TEXT,
    default_cycle_budget INTEGER NOT NULL DEFAULT 3,
    max_total_steps     INTEGER NOT NULL DEFAULT 500,
    total_steps         INTEGER NOT NULL DEFAULT 0,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

CREATE TABLE nodes (
    run_id                   TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    id                       TEXT NOT NULL,
    parent_node_id           TEXT,
    kind                     TEXT NOT NULL CHECK (kind IN (
                                 'task','verification','gate','fanout','join','subgraph'
                             )),
    title                    TEXT NOT NULL,
    description              TEXT NOT NULL DEFAULT '',
    status                   TEXT NOT NULL CHECK (status IN (
                                 'pending','ready','in_progress','blocked','passed','failed','skipped'
                             )),
    revision                 INTEGER NOT NULL DEFAULT 1,
    priority                 INTEGER NOT NULL DEFAULT 0,
    capabilities_json        TEXT NOT NULL DEFAULT '[]',
    compartment              TEXT,
    reads_state_json         TEXT,
    writes_state_json        TEXT,
    inputs_json              TEXT NOT NULL DEFAULT '{}',
    outputs_json             TEXT NOT NULL DEFAULT '{}',
    acceptance_criteria_json TEXT NOT NULL DEFAULT '[]',
    validators_json          TEXT NOT NULL DEFAULT '[]',
    assigned_agent           TEXT,
    assigned_session_id      TEXT,
    lease_id                 TEXT,
    lease_expires_at         TEXT,
    last_heartbeat_at        TEXT,
    attempt                  INTEGER NOT NULL DEFAULT 0,
    max_retries              INTEGER NOT NULL DEFAULT 3,
    progress_percent         INTEGER NOT NULL DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100),
    progress_summary         TEXT NOT NULL DEFAULT '',
    last_error_json          TEXT,
    created_at               TEXT NOT NULL,
    updated_at               TEXT NOT NULL,
    PRIMARY KEY (run_id, id)
);

CREATE TABLE edges (
    run_id          TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    id              TEXT NOT NULL,
    from_node       TEXT NOT NULL,
    to_node         TEXT NOT NULL,
    kind            TEXT NOT NULL CHECK (kind IN (
                        'depends_on','on_pass','on_fail','conditional'
                    )),
    condition_expr  TEXT,
    max_traversals  INTEGER NOT NULL DEFAULT 1 CHECK (max_traversals >= 1),
    traversal_count INTEGER NOT NULL DEFAULT 0,
    is_back_edge    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (run_id, id),
    FOREIGN KEY (run_id, from_node) REFERENCES nodes(run_id, id) ON DELETE CASCADE,
    FOREIGN KEY (run_id, to_node)   REFERENCES nodes(run_id, id) ON DELETE CASCADE
);

CREATE TABLE node_attempts (
    run_id            TEXT NOT NULL,
    node_id           TEXT NOT NULL,
    attempt           INTEGER NOT NULL,
    agent_id          TEXT,
    lease_id          TEXT,
    status            TEXT NOT NULL,
    started_at        TEXT NOT NULL,
    finished_at       TEXT,
    summary           TEXT,
    diagnostics_json  TEXT,
    state_delta_json  TEXT,
    PRIMARY KEY (run_id, node_id, attempt),
    FOREIGN KEY (run_id, node_id) REFERENCES nodes(run_id, id) ON DELETE CASCADE
);

CREATE TABLE artifacts (
    artifact_id   TEXT PRIMARY KEY,
    run_id        TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    node_id       TEXT NOT NULL,
    attempt       INTEGER NOT NULL,
    kind          TEXT NOT NULL,        -- e.g. 'file','issue_url','pr_url','spec','test_report','diff','hash'
    uri_or_path   TEXT NOT NULL,
    sha256        TEXT,
    mime_type     TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at    TEXT NOT NULL
);

CREATE TABLE gates (
    gate_id          TEXT PRIMARY KEY,
    run_id           TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    node_id          TEXT NOT NULL,
    status           TEXT NOT NULL CHECK (status IN ('open','approved','rejected','revision_requested','cancelled')),
    prompt           TEXT NOT NULL,
    context_json     TEXT NOT NULL DEFAULT '{}',
    resolution_json  TEXT,
    resolved_by      TEXT,
    created_at       TEXT NOT NULL,
    resolved_at      TEXT
);

CREATE TABLE events (
    seq              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id           TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    ts               TEXT NOT NULL,
    actor_type       TEXT NOT NULL CHECK (actor_type IN ('agent','human','system')),
    actor_id         TEXT NOT NULL,
    event_type       TEXT NOT NULL,
    node_id          TEXT,
    edge_id          TEXT,
    graph_revision   INTEGER NOT NULL,
    payload_json     TEXT NOT NULL DEFAULT '{}',
    state_delta_json TEXT
);

CREATE TABLE checkpoints (
    checkpoint_id   TEXT PRIMARY KEY,
    run_id          TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    event_seq       INTEGER NOT NULL,
    label           TEXT NOT NULL,
    reason          TEXT NOT NULL CHECK (reason IN ('manual','pre_expand','pre_gate','cycle_boundary','auto')),
    snapshot_json   TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE TABLE idempotency_keys (
    run_id        TEXT NOT NULL,
    key           TEXT NOT NULL,
    tool_name     TEXT NOT NULL,
    response_json TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    PRIMARY KEY (run_id, key)
);

CREATE TABLE session_compartments (
    run_id       TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    session_id   TEXT NOT NULL,
    compartment  TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    PRIMARY KEY (run_id, session_id, compartment)
);

CREATE INDEX idx_nodes_run_status ON nodes(run_id, status);
CREATE INDEX idx_edges_run_from   ON edges(run_id, from_node);
CREATE INDEX idx_edges_run_to     ON edges(run_id, to_node);
CREATE INDEX idx_events_run_seq   ON events(run_id, seq);
CREATE INDEX idx_artifacts_node   ON artifacts(run_id, node_id);
```

### 2.2 Node Kinds & Status State Machine

#### Node Kinds
| Kind | Semantics |
| --- | --- |
| `task` | Concrete unit of agent work (code edit, analysis, doc generation, fix). |
| `verification` | Validates outputs against `acceptance_criteria` / `validators` (unit tests, differential oracle, linter, conformance check). Primary source of `on_pass` / `on_fail` routing. Verification is **agent-attested by default**; when `--allow-local-validators` is explicitly enabled on the CLI/hub, Organon executes declared local shell/file checks with bounded timeouts and records stdout/stderr/exit codes directly. |
| `gate` | Human-in-the-loop (HITL) approval checkpoint. Automatically opens a `gates` record when activated (or via `gate_request`), pauses downstream progression, and transitions to `passed` (`approved`), `failed` (`rejected`), or triggers an `on_fail` revision edge (`revision_requested`). |
| `fanout` | Structural scatter node. Completing a `fanout` node (or expanding children under it) activates all outgoing parallel branches concurrently. |
| `join` | Structural barrier & reducer node. Waits until all active incoming branches settle (`passed` or `skipped`, respecting conditional pruning), applies deterministic reducers across branch outputs, and automatically becomes `ready` (or auto-completes if configured as pure structural barrier). |
| `subgraph` | Container node representing a dynamically expandable phase (e.g., `discover-modules` -> expanded into $N$ child `task`/`verification` subgraphs linked via `parent_node_id`). Completes automatically when all its terminal child nodes pass, or when explicitly completed by the owning agent. |

#### Node Status Transitions
```text
pending ──(all required incoming deps satisfied)──► ready
ready   ──(node_claim CAS)────────────────────────► in_progress
in_progress ──(node_complete)─────────────────────► passed
in_progress ──(node_fail, terminal or on_fail)────► failed
in_progress ──(gate_request / dep blocked)────────► blocked
in_progress ──(lease expired & retries remain)────► ready
in_progress ──(lease expired & retries exhausted)─► failed
blocked ──(gate approved / blocker resolved)──────► ready (or passed for pure gate node)
failed  ──(on_fail back-edge target re-opened)────► ready (on target node; attempt++)
pending/ready ──(conditional branch not taken)────► skipped
```

### 2.3 Cyclic Edges, Validation & Bounded Termination

Cycles are a primary feature of the engine, not an afterthought.

#### 1. Static Cycle Validation (at `graph_submit` and `graph_expand`)
Every submission or structural mutation runs **Tarjan's Strongly Connected Components (SCC)** algorithm plus DFS back-edge classification:
- Any edge closing a cycle is tagged `is_back_edge = 1` (and `on_fail` edges targeting an ancestor are automatically classified as back-edges).
- **Hard Rule:** Every elementary cycle (every non-trivial SCC) MUST contain at least one edge with an explicit finite `max_traversals >= 1` AND every node in the cycle MUST have a finite `max_retries >= 1`.
- **Run-Level Fuse:** Every run enforces `max_total_steps` (default `500`, configurable). Even complex nested cycles are mathematically guaranteed to terminate.
- Unbounded cycles are **rejected immediately** with `ERR_UNBOUNDED_CYCLE` listing the exact offending cycle path (`A -> B -> A`).

#### 2. Cycle Traversal Semantics (`on_fail` / `conditional` Back-Edges)
When a node `V` calls `node_fail` (with structured `diagnostics`):
1. The engine evaluates outgoing `on_fail` and `conditional` edges from `V` in deterministic `(edge_id)` order.
2. For a matching back-edge `E = (V -> T)`:
   - Check `E.traversal_count < E.max_traversals` AND `T.attempt < T.max_retries` AND `run.total_steps < run.max_total_steps`.
   - If allowed:
     - Auto-capture a lightweight checkpoint (`reason: "cycle_boundary"`) if configured.
     - Increment `E.traversal_count` and `run.total_steps`.
     - Append `V`'s structured `diagnostics` + artifact refs into `T.inputs._failure_context` (and into `state._last_failure` if declared).
     - Preserve `V`'s failed attempt record in `node_attempts` (immutable audit history!).
     - Reset `T` to `ready` (incrementing `T.attempt` on next claim, clearing stale lease/progress), and reset all nodes strictly on forward paths from `T` back to `V` (including `V`) to `pending` so the verification chain re-executes cleanly with updated code/artifacts.
     - Emit `edge.traversed` and `cycle.reopened` events.
   - If `E.traversal_count >= E.max_traversals` (cycle budget exhausted):
     - Emit `cycle.budget_exhausted`.
     - If an escalation edge exists (e.g., `conditional` edge with `edge.budget_exhausted == true` pointing to a human `gate` node), activate the escalation `gate` so a human can inspect diagnostics, grant extra budget (`max_traversals += N`), patch state, or abort.
     - Otherwise mark `V` terminally `failed` and transition the run to `failed` (if no alternative path remains).

#### 3. Safe Condition Expression DSL (`internal/expr`)
Edges of kind `conditional` accept a strictly bounded, non-Turing-complete expression string evaluated against read-only `{state, node, result, edge}` context:
- Allowed operators: `==`, `!=`, `<`, `<=`, `>`, `>=`, `&&`, `||`, `!`, `in`, `contains(a, b)`, `len(x)`, dotted path lookup (`state.diff_count`, `result.failure_class`, `node.attempt`).
- Forbidden: arbitrary code execution, loops, function definitions, regex backtracking, file/network I/O.
- Hard limits: max AST depth `16`, max evaluation ops `256`. Invalid expressions fail fast at `graph_submit` / `graph_expand`.

### 2.4 Dynamic Subgraph Expansion (`graph_expand` / `graph_patch`)

To support discovery-driven workflows (such as `0003-lysis`, where the exact list of modules/issues is unknown until static/dynamic analysis completes), an agent can expand the live graph atomically:

- **`graph_expand`**: Targets an existing `subgraph` or `task` node `P` (with optimistic lock `expected_revision`). Inserts a list of new child `nodes` (automatically stamped with `parent_node_id = P.id`) and internal `edges`, plus optional `entry_edges` (connecting `P` or predecessors to child entry nodes) and `exit_edges` (wiring child terminal nodes into `P`'s downstream `join`/successor nodes).
- **`graph_patch`**: Performs fine-grained validated mutations on pending/ready portions of the graph (add/update node metadata, add/remove edges on non-completed nodes, adjust `max_traversals` or `max_retries` under operator/agent control).
- **Atomicity & Safety:**
  1. Engine creates an automatic `pre_expand` checkpoint before mutating topology.
  2. Runs full schema + Tarjan SCC cycle-bound + condition DSL validation on the post-expansion graph in memory.
  3. Commits all nodes, edges, revision bump (`run.revision++`), and `graph.expanded` event in one `BEGIN IMMEDIATE` SQLite transaction.

### 2.5 Shared State & Deterministic Reducers

Every run declares a `state_schema` mapping top-level state keys to typed reducers:

```json
{
  "modules":          { "type": "array",   "reducer": "append",               "default": [] },
  "module_reports":   { "type": "object",  "reducer": "merge_map",            "conflict": "error", "default": {} },
  "verified_ids":     { "type": "array",   "reducer": "set_union",            "default": [] },
  "total_diffs":      { "type": "integer", "reducer": "counter_add",          "default": 0 },
  "current_phase":    { "type": "string",  "reducer": "last_write_versioned", "default": "init" },
  "plan_spec_sha256": { "type": "string",  "reducer": "replace",              "default": null }
}
```

#### Built-in Reducers
| Reducer | Behavior & Concurrency Safety |
| --- | --- |
| `replace` | Overwrites key; requires `expected_revision` or sequential non-concurrent edge ancestry. Rejects unserialized concurrent writes with `ERR_STATE_CONFLICT`. |
| `last_write_versioned` | Deterministic Last-Write-Wins ordered strictly by `(event_seq, node_id)`. Never loses writes to nondeterministic wall clocks. |
| `append` | Appends element(s) to an ordered array, tagging/ordering entries deterministically by `(event_seq, node_id)`. Idempotent on checkpoint replay. |
| `set_union` | Merges scalar values into a deduplicated, canonically sorted array. Fully commutative and associative for parallel `fanout` workers. |
| `merge_map` | Merges top-level keys of a JSON object. Configurable `conflict` policy: `"error"` (default—prevents two workers writing the same module key), `"lww"`, or a nested reducer for map values. |
| `counter_add` | Adds integer/float deltas atomically (`state[k] += delta`). Fully commutative across parallel branches. |
| `max` / `min` | Keeps monotonic upper/lower bound across concurrent reports. |

**Unknown keys** outside `state_schema` are rejected by default (`strict_state: true`) so typos never silently fork state; runs may optionally declare a wildcard `extra` `merge_map` key.

### 2.5.1 Compartments & Isolation Policy (Native v1 MVP Clean-Room Support)

To support multi-compartment workflows (most notably sibling project `0003-lysis`'s clean-room Room A / Firewall / Room B separation) natively at the engine layer from **v1 MVP** without complicating ordinary runs, a graph may optionally declare `isolation_policy` and per-node `compartment`, `reads_state`, and `writes_state` projections:

- **State-Slice Projection (`reads_state` / `writes_state`):** When set on a node, `graph_next_work` and `node_claim` hydrate *only* the allowed top-level state keys and artifact namespaces, and `node_complete`/`node_fail` reject writes outside `writes_state` (`ERR_ISOLATION_VIOLATION`).
- **Session Taint Tracking (`disjoint_session_compartments`):** When `isolation_policy.disjoint_session_compartments` pairs two compartments (e.g., `[["room_a", "room_b"]]`), any `session_id` recorded in `session_compartments` for `"room_a"` is hard-rejected from claiming any `"room_b"` node (`ERR_CLEAN_ROOM_TAINT_VIOLATION`).
- **Mandatory Cut-Set Topology Validation (`required_cut_sets`):** At `graph_submit`, `graph_patch`, and `graph_expand`, the engine verifies that every directed path from source compartment `A` to target compartment `B` passes through at least one node in the designated barrier compartment (e.g., `room_a -> firewall -> room_b`), rejecting bypassing edges with `ERR_ISOLATION_VIOLATION`.

Runs that omit `isolation_policy` incur zero overhead.

### 2.6 Event Log, Checkpoints & Rollback

- **Append-Only Event Log (`events`):** Every structural change, claim, heartbeat timeout, progress update, completion, failure, cycle traversal, gate request/resolution, state delta, and rollback appends an immutable row with a monotonic `seq`.
- **Checkpoints (`checkpoints`):** Captures a complete, self-contained JSON snapshot (`runs` row + all `nodes`, `edges`, open `gates`, materialized `state`, and `event_seq`). Created manually (`graph_checkpoint`) or automatically (`pre_expand`, `pre_gate`, `cycle_boundary`).
- **Rollback / Rewind (`graph_rollback`):**
  - Accepts `checkpoint_id` (or target `event_seq`, reconstructed via nearest prior snapshot + deterministic event replay).
  - Supports two modes:
    - **`in_place` (default):** Revokes all active leases, restores graph topology/statuses/traversal counts/state to the checkpoint, increments `run.revision`, and appends a `run.rolled_back` event. **Prior events and attempts are never deleted**, preserving full auditability.
    - **`fork`:** Creates a brand-new `run_id` seeded from the checkpoint snapshot (linking `metadata.forked_from_run_id` and `forked_from_checkpoint_id`) so agents can explore an alternative strategy without touching the original run.

---

## 3. MCP Tool & Resource Surface

The engine exposes its protocol over:
1. **MCP `stdio`** (`organon mcp --db <path> --ui`) — primary mode for AI coding agents.
2. **MCP Streamable HTTP** (`organon serve --mcp-http` on `127.0.0.1:<port>/mcp`) — optional shared endpoint for multi-client HTTP MCP hosts.
3. **1:1 CLI JSON Parity** (`organon cli <tool_name> --json '<payload>'` or stdin) — invokes the exact same Go service handlers and returns identical JSON, enabling instant mid-session skill use before MCP host restart.

### 3.1 Common Envelope, Concurrency & Error Codes

- **Optimistic Concurrency:** Mutating graph-topology tools accept optional `expected_revision` (rejecting stale writes with `ERR_REVISION_CONFLICT`).
- **Lease Fencing:** Node execution tools (`node_heartbeat`, `node_progress`, `node_complete`, `node_fail`) require `lease_id`. If the lease expired or was reclaimed, they fail with `ERR_LEASE_EXPIRED` or `ERR_LEASE_MISMATCH`.
- **Idempotency:** All mutating tools accept optional `idempotency_key`; retries with the same `(run_id, idempotency_key)` return the cached result without duplicating events or double-applying reducers (critical for `append` and `counter_add`).
- **Standard Error Payload:**
  ```json
  { "error": { "code": "ERR_CYCLE_BUDGET_EXHAUSTED", "message": "...", "details": { ... } } }
  ```
  Core error codes: `ERR_INVALID_SCHEMA`, `ERR_UNBOUNDED_CYCLE`, `ERR_INVALID_CONDITION`, `ERR_NOT_FOUND`, `ERR_REVISION_CONFLICT`, `ERR_NODE_NOT_READY`, `ERR_LEASE_EXPIRED`, `ERR_LEASE_MISMATCH`, `ERR_STATE_CONFLICT`, `ERR_CYCLE_BUDGET_EXHAUSTED`, `ERR_GATE_OPEN`, `ERR_ISOLATION_VIOLATION`, `ERR_CLEAN_ROOM_TAINT_VIOLATION`.

### 3.2 MCP Tool Schemas (14 Tools)

#### 1. `graph_submit`
Create a new work-graph run from a declarative graph specification, validate all cycles and conditions, activate initial root nodes, and return the `run_id` + live visualizer URL.

```json
// Input
{
  "type": "object",
  "required": ["graph_id", "title", "nodes", "edges"],
  "properties": {
    "graph_id": { "type": "string" },
    "title": { "type": "string" },
    "metadata": { "type": "object" },
    "state_schema": { "type": "object" },
    "initial_state": { "type": "object" },
    "isolation_policy": {
      "type": "object",
      "description": "Optional compartment taint & cut-set enforcement (used by clean-room workflows such as 0003-lysis).",
      "properties": {
        "disjoint_session_compartments": { "type": "array", "items": { "type": "array", "items": { "type": "string" } } },
        "required_cut_sets": { "type": "array", "items": { "type": "object", "required": ["from", "to", "via"] } }
      }
    },
    "default_cycle_budget": { "type": "integer", "minimum": 1, "default": 3 },
    "max_total_steps": { "type": "integer", "minimum": 1, "default": 500 },
    "nodes": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["id", "kind", "title"],
        "properties": {
          "id": { "type": "string" },
          "parent_node_id": { "type": "string" },
          "kind": { "enum": ["task", "verification", "gate", "fanout", "join", "subgraph"] },
          "title": { "type": "string" },
          "description": { "type": "string" },
          "priority": { "type": "integer", "default": 0 },
          "capabilities": { "type": "array", "items": { "type": "string" } },
          "compartment": { "type": "string" },
          "reads_state": { "type": "array", "items": { "type": "string" } },
          "writes_state": { "type": "array", "items": { "type": "string" } },
          "inputs": { "type": "object" },
          "outputs": { "type": "object" },
          "acceptance_criteria": { "type": "array", "items": { "type": "string" } },
          "validators": { "type": "array", "items": { "type": "object" } },
          "max_retries": { "type": "integer", "minimum": 1, "default": 3 }
        }
      }
    },
    "edges": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["from", "to", "kind"],
        "properties": {
          "id": { "type": "string" },
          "from": { "type": "string" },
          "to": { "type": "string" },
          "kind": { "enum": ["depends_on", "on_pass", "on_fail", "conditional"] },
          "condition": { "type": "string" },
          "max_traversals": { "type": "integer", "minimum": 1 }
        }
      }
    },
    "idempotency_key": { "type": "string" }
  }
}

// Output
{
  "run_id": "run_01J...",
  "graph_id": "lysis-zlib-v1",
  "revision": 1,
  "status": "running",
  "ready_nodes": ["discover"],
  "cycles_detected": [{ "edges": ["e_fix_loop"], "max_traversals": 3 }],
  "visualizer_url": "http://127.0.0.1:7742/runs/run_01J...?token=..."
}
```

#### 2. `graph_expand` (and `graph_patch`)
Dynamically insert a validated subgraph beneath a `subgraph` or active node (`graph_expand`), or apply surgical edits to pending/ready nodes and edges (`graph_patch`).

```json
// graph_expand Input
{
  "type": "object",
  "required": ["run_id", "parent_node_id", "nodes", "edges"],
  "properties": {
    "run_id": { "type": "string" },
    "parent_node_id": { "type": "string" },
    "expected_revision": { "type": "integer" },
    "nodes": { "type": "array", "items": { "$ref": "#/definitions/NodeSpec" } },
    "edges": { "type": "array", "items": { "$ref": "#/definitions/EdgeSpec" } },
    "wire_exit_to": {
      "type": "array",
      "items": { "type": "object", "required": ["from", "to", "kind"] },
      "description": "Connect terminal nodes of the new subgraph to existing downstream nodes (e.g. a join node)."
    },
    "state_schema_additions": { "type": "object" },
    "idempotency_key": { "type": "string" }
  }
}

// graph_patch Input
{
  "type": "object",
  "required": ["run_id", "operations"],
  "properties": {
    "run_id": { "type": "string" },
    "expected_revision": { "type": "integer" },
    "operations": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["op"],
        "properties": {
          "op": { "enum": ["add_node", "update_node", "add_edge", "remove_edge", "update_edge_budget"] },
          "payload": { "type": "object" }
        }
      }
    },
    "idempotency_key": { "type": "string" }
  }
}

// Output (both)
{
  "run_id": "run_01J...",
  "revision": 2,
  "checkpoint_id": "chk_pre_expand_02",
  "added_nodes": ["mod_a.impl", "mod_a.verify"],
  "ready_nodes": ["mod_a.impl", "mod_b.impl"]
}
```

#### 3. `graph_status`
Return the authoritative snapshot of the run—counts by status, ready/in-progress/blocked/failed nodes, active cycle budgets, open gates, current shared state summary, and visualizer URL.

```json
// Input
{
  "type": "object",
  "required": ["run_id"],
  "properties": {
    "run_id": { "type": "string" },
    "include_nodes": { "type": "boolean", "default": true },
    "include_edges": { "type": "boolean", "default": true },
    "include_state": { "type": "boolean", "default": true },
    "status_filter": { "type": "array", "items": { "type": "string" } }
  }
}

// Output
{
  "run_id": "run_01J...",
  "status": "running",
  "revision": 4,
  "counts": { "pending": 3, "ready": 2, "in_progress": 1, "blocked": 0, "passed": 4, "failed": 0, "skipped": 0 },
  "open_gates": [],
  "active_cycles": [{ "edge_id": "e_verify_fail", "from": "mod_a.verify", "to": "mod_a.impl", "traversal_count": 1, "max_traversals": 3 }],
  "state": { "...": "..." },
  "nodes": [ "...full or filtered nodes..." ],
  "edges": [ "...edges..." ],
  "visualizer_url": "http://127.0.0.1:7742/runs/run_01J..."
}
```

#### 4. `graph_next_work`
Query runnable `ready` nodes (automatically sweeping expired leases first), ranked by priority and topological order, returning each node's inputs, acceptance criteria, prior failure diagnostics (if re-opened via cycle), relevant state slice, and upstream artifacts.

```json
// Input
{
  "type": "object",
  "required": ["run_id"],
  "properties": {
    "run_id": { "type": "string" },
    "agent_id": { "type": "string" },
    "session_id": { "type": "string", "description": "Optional worker session identifier for compartment taint checks." },
    "compartment": { "type": "string", "description": "Optional filter to only return ready work in a specific compartment." },
    "capabilities": { "type": "array", "items": { "type": "string" } },
    "limit": { "type": "integer", "minimum": 1, "maximum": 20, "default": 5 }
  }
}

// Output
{
  "run_id": "run_01J...",
  "run_status": "running",
  "ready_work": [
    {
      "node_id": "mod_a.impl",
      "kind": "task",
      "title": "Implement inflate block parser",
      "attempt": 2,
      "max_retries": 3,
      "acceptance_criteria": ["All 42 differential vectors pass"],
      "inputs": { "spec_path": "docs/inflate.md" },
      "failure_context": { "from_node": "mod_a.verify", "summary": "CRC32 mismatch on vector #17", "artifacts": ["art_diff_17"] },
      "state_slice": { "modules": ["inflate"] },
      "upstream_artifacts": [{ "artifact_id": "art_spec_1", "kind": "spec", "uri_or_path": "docs/inflate.md" }]
    }
  ],
  "waiting_gates": [],
  "blocked_summary": { "in_progress": 1, "pending": 4 }
}
```

#### 5. `node_claim`
Atomically claim a `ready` node via SQLite CAS, obtaining a fenced `lease_id` and TTL.

```json
// Input
{
  "type": "object",
  "required": ["run_id", "node_id", "agent_id"],
  "properties": {
    "run_id": { "type": "string" },
    "node_id": { "type": "string" },
    "agent_id": { "type": "string" },
    "session_id": { "type": "string", "description": "Worker session identifier; required when graph declares isolation_policy.disjoint_session_compartments." },
    "lease_ttl_seconds": { "type": "integer", "minimum": 15, "maximum": 3600, "default": 120 },
    "idempotency_key": { "type": "string" }
  }
}

// Output
{
  "run_id": "run_01J...",
  "node_id": "mod_a.impl",
  "status": "in_progress",
  "attempt": 2,
  "lease_id": "lease_01J...",
  "lease_expires_at": "2026-12-17T10:05:00Z",
  "context": { "...full inputs, failure_context, state_slice, upstream_artifacts..." }
}
```

#### 6. `node_heartbeat`
Extend an active lease so long-running implementation or test runs do not time out.

```json
// Input
{
  "type": "object",
  "required": ["run_id", "node_id", "lease_id"],
  "properties": {
    "run_id": { "type": "string" },
    "node_id": { "type": "string" },
    "lease_id": { "type": "string" },
    "extend_seconds": { "type": "integer", "minimum": 15, "maximum": 3600, "default": 120 }
  }
}

// Output
{ "node_id": "mod_a.impl", "lease_id": "lease_01J...", "lease_expires_at": "2026-12-17T10:07:00Z" }
```

#### 7. `node_progress`
Report incremental progress (`0..100`), structured log entries, and intermediate artifacts; implicitly refreshes the active lease.

```json
// Input
{
  "type": "object",
  "required": ["run_id", "node_id", "lease_id"],
  "properties": {
    "run_id": { "type": "string" },
    "node_id": { "type": "string" },
    "lease_id": { "type": "string" },
    "percent": { "type": "integer", "minimum": 0, "maximum": 100 },
    "summary": { "type": "string" },
    "log_entry": {
      "type": "object",
      "properties": {
        "level": { "enum": ["info", "warn", "error", "debug"], "default": "info" },
        "message": { "type": "string" },
        "data": { "type": "object" }
      }
    },
    "artifacts": { "type": "array", "items": { "$ref": "#/definitions/ArtifactInput" } }
  }
}

// Output
{ "node_id": "mod_a.impl", "progress_percent": 60, "lease_expires_at": "2026-12-17T10:08:00Z", "event_seq": 48 }
```

#### 8. `node_complete`
Mark a leased node `passed`, apply `state_updates` through declared reducers, attach output `artifacts`, evaluate outgoing `depends_on` / `on_pass` / `conditional` edges, and return newly unlocked `ready` nodes.

```json
// Input
{
  "type": "object",
  "required": ["run_id", "node_id", "lease_id"],
  "properties": {
    "run_id": { "type": "string" },
    "node_id": { "type": "string" },
    "lease_id": { "type": "string" },
    "summary": { "type": "string" },
    "outputs": { "type": "object" },
    "state_updates": { "type": "object", "description": "Key-value deltas applied via state_schema reducers." },
    "artifacts": { "type": "array", "items": { "$ref": "#/definitions/ArtifactInput" } },
    "criteria_results": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["criterion", "passed"],
        "properties": { "criterion": { "type": "string" }, "passed": { "type": "boolean" }, "evidence": { "type": "string" } }
      }
    },
    "idempotency_key": { "type": "string" }
  }
}

// Output
{
  "run_id": "run_01J...",
  "node_id": "mod_a.impl",
  "status": "passed",
  "run_status": "running",
  "newly_ready_nodes": ["mod_a.verify"],
  "newly_opened_gates": [],
  "state_revision": 7,
  "event_seq": 51
}
```

#### 9. `node_fail`
Mark a leased node `failed` with structured diagnostics. Automatically evaluates `on_fail` / `conditional` back-edges (checking `max_traversals`), re-opening the target fix/implementation node with failure context or escalating/terminating if the cycle budget is exhausted.

```json
// Input
{
  "type": "object",
  "required": ["run_id", "node_id", "lease_id", "error_summary"],
  "properties": {
    "run_id": { "type": "string" },
    "node_id": { "type": "string" },
    "lease_id": { "type": "string" },
    "error_summary": { "type": "string" },
    "failure_class": { "type": "string", "description": "Optional machine-readable class for conditional routing (e.g. 'compile_error', 'diff_mismatch')." },
    "diagnostics": { "type": "object" },
    "failing_criteria": { "type": "array", "items": { "type": "string" } },
    "artifacts": { "type": "array", "items": { "$ref": "#/definitions/ArtifactInput" } },
    "state_updates": { "type": "object" },
    "idempotency_key": { "type": "string" }
  }
}

// Output
{
  "run_id": "run_01J...",
  "node_id": "mod_a.verify",
  "status": "pending",
  "cycle_triggered": {
    "edge_id": "e_verify_fail",
    "target_node": "mod_a.impl",
    "traversal_count": 2,
    "max_traversals": 3,
    "reset_nodes": ["mod_a.impl", "mod_a.verify"]
  },
  "budget_exhausted": false,
  "run_status": "running",
  "event_seq": 55
}
```

#### 10. `gate_request`
Explicitly open or attach context to a human-in-the-loop approval gate on a `gate` (or paused) node, creating an automatic `pre_gate` checkpoint and setting run/node state to `waiting_gate` / `blocked`.

```json
// Input
{
  "type": "object",
  "required": ["run_id", "node_id", "prompt"],
  "properties": {
    "run_id": { "type": "string" },
    "node_id": { "type": "string" },
    "lease_id": { "type": "string" },
    "prompt": { "type": "string" },
    "options": { "type": "array", "items": { "type": "string" }, "default": ["approve", "request_revision", "reject"] },
    "context": { "type": "object" },
    "artifact_ids": { "type": "array", "items": { "type": "string" } }
  }
}

// Output
{
  "gate_id": "gate_01J...",
  "node_id": "gate_arch_review",
  "status": "open",
  "checkpoint_id": "chk_pre_gate_01",
  "visualizer_url": "http://127.0.0.1:7742/runs/run_01J...?gate=gate_01J..."
}
```

#### 11. `gate_resolve`
Resolve an open HITL gate (typically invoked by the web UI or a human-authorized CLI command; companion skill instructs agents **never** to self-approve human gates without explicit user instruction).

```json
// Input
{
  "type": "object",
  "required": ["run_id", "gate_id", "decision", "resolved_by"],
  "properties": {
    "run_id": { "type": "string" },
    "gate_id": { "type": "string" },
    "decision": { "enum": ["approved", "rejected", "revision_requested"] },
    "resolved_by": { "type": "string" },
    "comment": { "type": "string" },
    "state_updates": { "type": "object" },
    "extra_cycle_budget": { "type": "integer", "minimum": 0 }
  }
}

// Output
{
  "gate_id": "gate_01J...",
  "status": "approved",
  "node_status": "passed",
  "newly_ready_nodes": ["mod_a.impl", "mod_b.impl"],
  "run_status": "running",
  "event_seq": 60
}
```

#### 12. `graph_checkpoint`
Create a named durable snapshot of the run at the current `event_seq`.

```json
// Input
{
  "type": "object",
  "required": ["run_id", "label"],
  "properties": {
    "run_id": { "type": "string" },
    "label": { "type": "string" }
  }
}

// Output
{ "checkpoint_id": "chk_01J...", "run_id": "run_01J...", "event_seq": 62, "label": "post-discovery", "created_at": "..." }
```

#### 13. `graph_rollback`
Rewind the run to a prior checkpoint or `event_seq` (`in_place` or `fork`), revoking active leases while keeping full append-only event history intact.

```json
// Input
{
  "type": "object",
  "required": ["run_id"],
  "properties": {
    "run_id": { "type": "string" },
    "checkpoint_id": { "type": "string" },
    "target_event_seq": { "type": "integer" },
    "mode": { "enum": ["in_place", "fork"], "default": "in_place" },
    "reason": { "type": "string" }
  }
}

// Output
{
  "run_id": "run_01J...",
  "restored_run_id": "run_01J...",
  "restored_to_seq": 40,
  "new_revision": 9,
  "revoked_leases": ["lease_01J..."],
  "ready_nodes": ["mod_a.impl"]
}
```

#### 14. `graph_events`
Page through the append-only event log (supports cursor pagination, node filtering, and event-type filtering for diagnostics or replay).

```json
// Input
{
  "type": "object",
  "required": ["run_id"],
  "properties": {
    "run_id": { "type": "string" },
    "after_seq": { "type": "integer", "default": 0 },
    "limit": { "type": "integer", "minimum": 1, "maximum": 500, "default": 100 },
    "node_id": { "type": "string" },
    "event_types": { "type": "array", "items": { "type": "string" } }
  }
}

// Output
{
  "run_id": "run_01J...",
  "events": [ { "seq": 55, "ts": "...", "actor_type": "agent", "actor_id": "worker-1", "event_type": "cycle.reopened", "node_id": "mod_a.impl", "payload": { ... } } ],
  "next_after_seq": 55,
  "has_more": false
}
```

### 3.3 MCP Resources & Prompts

| Resource URI | Purpose |
| --- | --- |
| `organon://runs` | List active and historical runs in the current DB. |
| `organon://runs/{run_id}/summary` | Concise Markdown/JSON status digest ideal for re-hydrating agent context after compaction. |
| `organon://runs/{run_id}/nodes/{node_id}` | Full node definition, attempt history, progress logs, and artifacts. |
| `organon://runs/{run_id}/state` | Current materialized shared state + `state_schema` reducer table. |
| `organon://runs/{run_id}/events?after_seq={n}` | Tail of the append-only audit log. |

---

## 4. Live Web Visualization & Control Plane

### 4.1 Delivery, Security & Real-Time Transport

- **Embedded Single Binary (Compiled TypeScript):** Frontend source is authored in TypeScript (`web/src/`, typed directly against Go's JSON schemas) and compiled into prebuilt static assets (`web/dist/`) embedded into the Go binary via `//go:embed`. Zero Node.js or external runtime dependencies at execution time.
- **Loopback-Only & CSRF-Protected:** Binds strictly to `127.0.0.1` (`localhost`). Mutating HTTP endpoints (`POST /api/runs/{id}/gates/{gid}/resolve`, `POST /api/runs/{id}/nodes/{nid}/retry`, `POST /api/runs/{id}/pause`, `POST /api/runs/{id}/rollback`) require a per-hub random 256-bit bearer token (`X-Organon-Token`) delivered in the launch URL (`?token=...` stored in `sessionStorage` and scrubbed via `history.replaceState`) plus `Origin` check against loopback.
- **SSE Live Updates:**
  - `GET /api/runs/{run_id}/stream` streams `text/event-stream` with `id: <event.seq>`.
  - On browser reconnect, standard `Last-Event-ID` replays any missed events straight from SQLite `events WHERE seq > ?`, guaranteeing zero lost UI transitions during sleep/wake or brief network blips.

### 4.2 Cyclic Graph Layout Strategy (Anti-Spaghetti Design)

Standard force-directed layouts turn cyclic engineering workflows into unreadable hairballs, while naive DAG layouts crash or tangle on cycles. The visualizer uses a **4-stage deterministic cyclic layered layout**:

1. **Feedback Arc Set (FAS) Partitioning:**
   - Partition edges into **Forward Spanning DAG edges** (`is_back_edge == 0`: `depends_on`, `on_pass`, forward `conditional`) and **Cyclic Back-Edges** (`is_back_edge == 1`: `on_fail` loops and SCC return arcs).
2. **Hierarchical Compound Sugiyama Layout (Forward DAG):**
   - Compute ranks (left-to-right default, top-to-bottom toggle) on the forward DAG using longest-path ranking + barycenter crossing minimization.
   - Dynamically expanded children sharing `parent_node_id` are clustered inside **collapsible compound subgraph containers** (showing aggregate progress like `7/12 passed` when collapsed, or full internal topology when expanded). This keeps 50+ node graphs (e.g., REA multi-module expansions) clean and navigable.
3. **Dedicated Return-Lane Back-Edge Routing:**
   - Cyclic back-edges are **excluded from rank assignment** and routed along dedicated **return lanes** above/below the rank corridor using smooth cubic/orthogonal arcs with distinct dashed styling.
   - Each back-edge carries a live **cycle-budget pill badge** (`0/3` muted gray, `1/3` blue, `2/3` amber warning, `3/3` red exhausted) and animates a directional pulse when traversed.
4. **Node Visual Grammar:**
   - **Shape by `kind`:** Rounded rectangle (`task`), shield/hexagon (`verification`), octagon (`gate`), compact vertical split/merge bar (`fanout`/`join`), dashed group card (`subgraph`).
   - **Color + Progress by `status`:** Neutral slate (`pending`), cyan outline (`ready`), pulsing blue with inline `%` progress bar & agent badge (`in_progress`), amber (`blocked` / `waiting_gate`), emerald (`passed`), crimson (`failed`), dimmed strikethrough (`skipped`).

### 4.3 Interactive Views & Operator Controls

- **Main Graph Canvas:** Pan/zoom, minimap, fit-to-screen, search/filter by status/agent/tag, collapse/expand subgraphs, click-to-highlight upstream dependencies & active cycle loop.
- **Node Inspector Drawer:**
  - Header with status, kind, attempt counter (`Attempt 2 / 3`), assigned agent, and live lease TTL countdown.
  - **Acceptance Criteria** checklist with pass/fail evidence badges.
  - **Attempt History Tabs** (`Attempt 1 [failed]`, `Attempt 2 [in_progress]`) showing structured progress timeline, logs, and failure diagnostics fed across `on_fail` back-edges.
  - **Artifacts List** with copyable file paths, SHA-256 hashes, and clickable external URLs (GitHub Issues/PRs).
- **Shared State & Diff Drawer:** Live JSON tree of `run.state`, badge showing each key's reducer (`append`, `merge_map`, `set_union`, etc.), and event-by-event state delta diff viewer.
- **Event Log & Checkpoint Timeline:** Chronological filterable audit stream, one-click `Create Checkpoint`, diff between any two checkpoints, and `Rollback / Fork` action with confirmation modal.
- **HITL Gate Banner & Manual Override Bar:**
  - Persistent top banner whenever any gate is `open`, jumping directly to the gate drawer with prompt, linked artifacts, comment input, and **Approve / Request Revision / Reject** buttons.
  - Operator overrides: **Pause / Resume Run**, **Retry Failed Node**, **Increase Cycle Budget (`+1` / `+N`)**, and **Force-Release Stale Lease**.

### 4.4 Local Hub HTTP API

| Method & Path | Purpose |
| --- | --- |
| `GET /healthz` | Hub liveness, PID, DB path, binary version. |
| `GET /api/runs` | List runs in the active SQLite database. |
| `GET /api/runs/{run_id}` | Full run snapshot (nodes, edges, gates, state, artifacts). |
| `GET /api/runs/{run_id}/stream` | SSE event stream (`Last-Event-ID` resumable). |
| `GET /api/runs/{run_id}/events` | Paginated event log + state deltas. |
| `GET /api/runs/{run_id}/checkpoints` | List checkpoints + snapshot inspection. |
| `POST /api/runs/{run_id}/gates/{gate_id}/resolve` | Resolve HITL gate (requires `X-Organon-Token`). |
| `POST /api/runs/{run_id}/nodes/{node_id}/override` | Manual retry, lease release, or cycle budget bump (tokenized). |
| `POST /api/runs/{run_id}/rollback` | Trigger `in_place` or `fork` rollback (tokenized). |
| `POST /internal/notify` | Local Unix-socket notification from direct-WAL CLI/MCP writers to fan out SSE immediately. |

---

## 5. Companion Skill in `exokomodo/skills`

To guarantee any AI agent or developer can install and use Organon **on the spot**, we ship a first-class companion skill inside `exokomodo/skills` matching existing repository conventions (`plugin.json`, `.claude-plugin/plugin.json`, YAML frontmatter, and Python stdlib helper scripts tested by `unittest`).

### 5.1 File Layout & Manifest Updates in `exokomodo/skills`

```text
exokomodo/skills/
├── plugin.json                              # Add "./skills/organon" to "skills", bump version
├── .claude-plugin/plugin.json               # Add "./skills/organon" + keywords, bump version
├── README.md                                # Add catalog row + `npx skills add ... -s organon -g`
├── skills/
│   └── organon/
│       ├── SKILL.md                         # YAML frontmatter + bootstrap + agent graph playbook
│       └── scripts/
│           └── bootstrap.py                 # Zero-dep Python 3.11+ detector/installer/doctor/UI helper
└── tests/
    └── organon/
        └── test_skill_bootstrap.py          # Manifest, frontmatter, and bootstrap resolution tests
```

#### Exact Manifest Changes
1. **`plugin.json`:**
   - Append `"./skills/organon"` to `"skills"`.
   - Bump `"version"` (e.g., `"0.2.0"`) and update `"description"`.
2. **`.claude-plugin/plugin.json`:**
   - Append `"./skills/organon"` to `"skills"`.
   - Append keywords `["work-graph", "mcp", "workflow", "cycles", "orchestration"]` to `"keywords"`.
   - Bump `"version"` and update `"description"`.
3. **`skills/organon/SKILL.md` YAML Frontmatter:**
   ```yaml
   ---
   name: organon
   description: >-
     Submit, track, and verify multi-step AI agent work using a persistent directed cyclic
     work graph with bounded verification loops, typed state reducers, MCP tools, and a live
     web visualizer. Automatically installs organon on the spot if missing.
   ---
   ```

### 5.2 On-the-Spot Install & Bootstrap Flow (`bootstrap.py`)

When an agent activates the skill, it runs:

```bash
python3 <skill_dir>/scripts/bootstrap.py ensure --print-json
```

`bootstrap.py` executes the following deterministic resolution chain (zero third-party Python dependencies):

1. **Detect & Version-Check:**
   - Look for `organon` on `PATH`, `$GOPATH/bin`, `~/go/bin`, and `~/.local/bin/organon`.
   - Run `organon version --json` and compare SemVer against `MIN_VERSION` pinned in `bootstrap.py`.
   - If found and `>= MIN_VERSION`, skip installation.
2. **Automatic On-the-Spot Installation (if missing or outdated):**
   - **Tier 1 — Go Toolchain (`go install`):** If `go` (`>= 1.24`) is on `PATH`, run:
     ```bash
     go install github.com/exokomodo/organon/cmd/organon@<PINNED_TAG_OR_LATEST>
     ```
     Ensure the installed binary is reachable (symlink/copy into `~/.local/bin/organon` if `$(go env GOPATH)/bin` is not in `PATH`).
   - **Tier 2 — Prebuilt GitHub Release Binary (Zero-Toolchain Fallback):** If `go` is absent, detect `(sys.platform, platform.machine())` (`darwin/arm64`, `darwin/amd64`, `linux/arm64`, `linux/amd64`, `windows/amd64`), download the release archive + `checksums.txt` from `https://github.com/exokomodo/organon/releases/download/<TAG>/`, **verify SHA-256 checksum strictly**, extract to `~/.local/bin/organon`, and `chmod 0755`.
   - **Tier 3 — Local Workspace Checkout (Offline/Dev Fallback):** If `$EXOKOMODO_WORKSPACE/repos/organon` or sibling checkout exists with `go`, build locally via `go build -o ~/.local/bin/organon ./cmd/organon`.
   - If all tiers fail (e.g., offline with no binary), exit non-zero with a clear, actionable diagnostic message.
3. **Hub & Visualizer Launch:**
   - Run `organon hub ensure --db <resolved-db> --json` to start or attach to the local hub daemon and capture `visualizer_url`.
4. **MCP Connectivity Check & Immediate CLI Fallback:**
   - `bootstrap.py ensure --print-json` outputs:
     - `binary_path`, `version`, `db_path`, `visualizer_url`
     - Ready-to-paste MCP config snippet (`{ "command": "<binary_path>", "args": ["mcp", "--db", "<db_path>", "--ui"] }`) for Claude Code, Antigravity, Codex, or Cursor.
   - **Crucial Mid-Session Ergonomics:** If the agent's current session already has `organon` MCP tools loaded, it calls them directly (`graph_submit`, `node_claim`, etc.). If the skill was just installed mid-conversation and MCP tools are not yet registered in the host session, `SKILL.md` instructs the agent to immediately invoke `<binary_path> cli <tool_name> --json '{...}'` (1:1 identical JSON contract sharing the same DB and live web UI) while giving the user the MCP config snippet for permanent registration!

### 5.3 Agent Behavioral Playbook in `SKILL.md`

`SKILL.md` instructs agents to obey five non-negotiable rules:

1. **Always Externalize Multi-Step Work:** Before editing code on a complex task, submit an explicit graph (`graph_submit`) separating `task` nodes from `verification` nodes, with explicit `on_fail` back-edges and finite `max_traversals` (default `3`).
2. **Print the Live Visualizer URL Immediately:** Share the `visualizer_url` with the user right after `graph_submit` so they have real-time observability.
3. **Strict Execution Loop:** Repeatedly call `graph_next_work` -> `node_claim` -> `node_progress` (at milestones & to renew leases) -> `node_complete` (with output artifacts & criteria evidence) or `node_fail` (with structured failure diagnostics—never claim success when checks fail!).
4. **Expand Dynamically After Discovery:** Start with a coarse `subgraph` / `task` discovery node; once real scope is discovered, call `graph_expand` to materialize per-module or per-issue subgraphs and `state_schema` reducers before spawning parallel workers.
5. **Respect Human Gates:** When a node enters `waiting_gate`, stop, present the `visualizer_url` and gate prompt to the user, and wait for human resolution. Never call `gate_resolve` without explicit human approval.

---

## 6. Integration Contract with Sibling Project `0003-lysis`

`0003-lysis` (AI reverse-engineering & re-implementation toolkit) builds directly on Organon as its execution backbone. Below is the canonical integration flow:

```mermaid
flowchart LR
    D["discover\n(subgraph: analyze target binary/spec)"]
    G1["gate_plan\n(gate: human approves module plan)"]
    F["fanout_modules\n(fanout)"]

    subgraph M1["Dynamic Subgraph: Module A (via graph_expand)"]
        A1["mod_a.spec\n(task)"] --> A2["mod_a.impl\n(task)"]
        A2 --> A3["mod_a.diff_verify\n(verification)"]
        A3 -. "on_fail [max=3]\n(diff diagnostics)" .-> A2
    end

    subgraph M2["Dynamic Subgraph: Module B (via graph_expand)"]
        B1["mod_b.spec\n(task)"] --> B2["mod_b.impl\n(task)"]
        B2 --> B3["mod_b.diff_verify\n(verification)"]
        B3 -. "on_fail [max=3]\n(diff diagnostics)" .-> B2
    end

    J["join_conformance\n(join: merge module_reports)"]
    V["e2e_verify\n(verification: full suite)"]
    G2["gate_signoff\n(gate: final review)"]

    D --> G1 --> F
    F --> A1
    F --> B1
    A3 -->|on_pass| J
    B3 -->|on_pass| J
    J --> V --> G2
```

How `0003-lysis` uses every contract surface:
- **Initial Submit:** Submits the 5-stage REA master skeleton with `isolation_policy` enforcing `room_a` / `firewall` / `room_b` disjoint worker sessions, state-slice projections (`state.room_a_raw` vs. `state.room_b_clean`), mandatory firewall cut-set validation, and `state_schema` reducers (`module_reports: merge_map`, `verified_modules: set_union`, `total_diff_failures: counter_add`).
- **Clean-Room Firewall & Cycles:** `firewall_audit` routes back to `firewall_sanitize` via `on_fail` (`max_traversals: 3`), followed by a mandatory human `gate` (`firewall_signoff`) before any `room_b` node unlocks.
- **Dynamic Expansion:** After clean-room architecture approval, the spec-to-issue compiler calls `graph_expand` to insert $N$ parallel per-issue/per-module `(spec -> impl -> diff_verify)` subgraphs with `on_fail` back-edges (`max_traversals: 3`) wired between `fanout_modules` and `join_conformance`, plus an escalation edge to a `gate` if a module exhausts its differential-verification retries.
- **Parallel Workers:** Fresh Room B worker subagents run `graph_next_work(compartment="room_b")` + `node_claim(session_id=...)` (receiving only `room_b_clean` state), attaching sanitized differential reports and file hashes as `artifacts`, and merging results cleanly at `join_conformance` with zero lost updates.
- **Rewind / Rollback:** If an architectural assumption breaks during `e2e_verify`, an operator or orchestrator can inspect checkpoints in the live web UI and `graph_rollback` (`fork` or `in_place`) to `pre_expand` or `gate_plan`.

---

## 7. Verification & Rollout Plan

### 7.1 Test Strategy

| Category | Required Verification |
| --- | --- |
| **Cycle Validation & Termination (`internal/engine`)** | Table-driven unit & property tests for Tarjan SCC detection: reject unbounded 1-node, 2-node, and nested cycles; verify exact `max_traversals` enforcement; verify downstream node reset on back-edge traversal while preserving `node_attempts` history; verify escalation to `gate` upon budget exhaustion; verify `max_total_steps` safety fuse. |
| **Reducer & Condition Determinism (`internal/reducer`, `internal/expr`)** | Commutativity/associativity tests for `set_union`, `counter_add`, `merge_map` across randomized parallel commit orders; conflict rejection on `replace` and `merge_map(conflict=error)`; replay equivalence (`snapshot + replay(events) == live state`); fuzz tests for bounded AST/step limits in condition evaluator. |
| **Compartment & Isolation Enforcement (`internal/engine`)** | Verify optional `isolation_policy`: reject `session_id` crossing disjoint compartments (`ERR_CLEAN_ROOM_TAINT_VIOLATION`), reject edges bypassing `required_cut_sets` at `graph_submit`/`graph_expand`, and verify `reads_state`/`writes_state` redaction and write enforcement. |
| **Multi-Agent Concurrency & Leases (`internal/store`, `internal/hub`)** | `go test -race` with 16 concurrent goroutines **and** multi-process OS subprocess tests racing `node_claim` against one SQLite WAL file (asserting exactly 1 winner); lease expiration sweeping; fenced rejection of stale `lease_id` mutations; hub crash failover to direct WAL + re-election. |
| **MCP Protocol & CLI Parity (`internal/mcp`, `cmd/organon`)** | Golden JSON-RPC 2.0 transcript tests over stdio and Streamable HTTP for all 14 tools + resources; idempotency-key replay tests; differential tests confirming `cli <tool>` and MCP `<tool>` produce identical DB state and JSON envelopes. |
| **Live Web Visualizer (`web/`)** | Layout unit tests verifying Feedback Arc Set back-edge separation, compound subgraph collapse/expand geometry, and zero overlapping return lanes; HTTP/SSE integration tests verifying `Last-Event-ID` replay and CSRF token enforcement; headless browser E2E smoke test rendering a cyclic graph and resolving a HITL gate. |
| **Companion Skill (`exokomodo/skills`)** | `unittest` suite verifying `plugin.json` and `.claude-plugin/plugin.json` registration, `SKILL.md` YAML frontmatter, `bootstrap.py doctor`, mocked `go install` tier, SHA-256 verification (pass & tamper-rejection) on GitHub Release tier, and CLI fallback flow. |

### 7.2 Phased Rollout Milestones

1. **Phase 0 — Scaffolding & Governance:**
   - Scaffold `exokomodo/organon` from `exokomodo/templates/golang` (`MIT-0` with `Copyright 2026 ExoKomodo`, `.github/CODEOWNERS` with `* @exokomodo/admins`).
   - Register in `exokomodo/workspace/workspace.toml` via `python3 scripts/ws.py add organon --sync`, grant `@exokomodo/admins` Admin permission, and verify `python3 scripts/ws.py validate --mode remote`.
   - File milestone tracking issues on `exokomodo/organon` and `exokomodo/skills` linking back to Proposal `0002` and Design `0002`.
2. **Phase 1 — Core Graph Engine, SQLite Store, Reducers, Native Isolation & CLI:**
   - Implement XDG-keyed SQLite WAL store, Tarjan SCC validator, condition DSL, deterministic reducers, bounded cycle traversal, native `isolation_policy` (`compartment`, `reads_state`/`writes_state`, `disjoint_session_compartments`, `required_cut_sets`), checkpoints/rollback, opt-in `--allow-local-validators`, and `cli` subcommands with full `-race` test coverage.
3. **Phase 2 — MCP Server (`go-sdk`) & Multi-Agent Local Hub:**
   - Implement all 14 MCP tools + resources over stdio & Streamable HTTP via `github.com/modelcontextprotocol/go-sdk` (behind our internal transport interface) with kernel-level `isolation_policy` enforcement, lease sweeper, idempotency cache, auto-electing hub daemon, and multi-process contention tests.
4. **Phase 3 — Embedded TypeScript Live Web Visualizer & HITL Controls:**
   - Build compiled TypeScript frontend (`web/src/` -> `web/dist/` embedded via `//go:embed`), SSE streaming with `Last-Event-ID`, cyclic back-edge lane layout, collapsible compound subgraphs, node/state/event inspectors, and token-protected gate & override controls.
5. **Phase 4 — Release Pipeline & Companion Skill (`exokomodo/skills`):**
   - Publish tagged cross-platform static binaries (`darwin/linux/windows`, `amd64/arm64`) with `checksums.txt` on GitHub Releases.
   - Land `skills/organon/SKILL.md`, `scripts/bootstrap.py`, `plugin.json` + `.claude-plugin/plugin.json` updates, and `tests/organon/` in `exokomodo/skills`.
   - Smoke-test fresh installation via `npx skills add https://github.com/exokomodo/skills -s organon -g` on a clean environment.
6. **Phase 5 — `0003-lysis` Integration Validation:**
   - Run an end-to-end multi-agent reverse-engineering & differential-verification workflow using `graph_expand`, parallel worker claims, `on_fail` cycles, reducer joins, and HITL gates to validate real-world ergonomics before tagging `v0.1.0`.
