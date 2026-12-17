# CLAUDE.md

See [`AGENTS.md`](./AGENTS.md) for the full ExoKomodo AI workspace guide, org licensing rules (`MIT-0` for code / `CC0-1.0` for non-code material & data, `Copyright 2026 ExoKomodo`), `@exokomodo/admins` governance, and `planning/` vs per-repo issue-board workflow.

## Essential Commands

```sh
make test            # Run workspace unit tests (Python stdlib unittest)
make list            # List repos tracked in workspace.toml
make org             # Query all repositories in github.com/exokomodo
make sync            # Clone missing repos into repos/ and fast-forward clean branches
make status          # Check local branch/dirty/behind status across tracked repos
make validate        # Validate newest commit of every active org repo via GitHub API
make validate-local  # Validate local repos/ checkouts and flag out-of-sync HEADs
```
