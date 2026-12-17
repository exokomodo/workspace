# ExoKomodo Meta-Planning & Design Hub

`planning/` is the shared pre-planning, proposal, cross-repo architecture, and decision workspace for agents and maintainers across `github.com/exokomodo`.

## What Lives Here vs Per-Repo Issue Boards

| Scope | Where it lives | Examples |
| --- | --- | --- |
| **Meta-planning & pre-planning** | `workspace/planning/` | Cross-repo initiatives, shared architectures, org-wide standards, SaaS-replacement roadmaps, early exploration before committing to implementation |
| **Execution & implementation** | Each repository's own GitHub issue board | Feature tickets, bug reports, refactors, release tasks scoped to one repo (e.g., `exokomodo/summa`, `exokomodo/spigot`) |

## Lifecycle

```text
1. Proposal (planning/proposals/)
   -> Problem statement, SaaS tool or workflow replaced, impacted repos, public-domain design goals
2. Design (planning/designs/)
   -> Concrete architecture, data models, interfaces, cross-repo boundaries, verification plan
3. Decision (planning/decisions/)
   -> Durable Architecture Decision Record (ADR) capturing irreversible or org-wide choices
4. Execution (Target repo GitHub Issues)
   -> Scoped implementation issues filed on each affected repo's issue board, linking back here
```

## Directory Structure

- [`ROADMAP.md`](./ROADMAP.md) — Organization-level themes and active priorities across web apps, native desktop apps, and foundational toolchains.
- [`proposals/`](./proposals/README.md) — Early-stage pre-planning RFCs and problem explorations.
- [`designs/`](./designs/README.md) — Cross-repo technical designs and system specifications.
- [`decisions/`](./decisions/README.md) — Numbered Architecture Decision Records (ADRs).

## Licensing

All documentation and planning artifacts in `planning/` are non-code material dedicated to the public domain by ExoKomodo (2026) under `CC0-1.0`.
