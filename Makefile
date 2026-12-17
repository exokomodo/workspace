PYTHON ?= python3
REPOS_DIR ?= repos

.PHONY: help list org sync status validate validate-local test check test-rhema test-summa test-all

help: ## Show available workspace targets
	@awk 'BEGIN {FS = ":.*##"; printf "\nExoKomodo Workspace Targets:\n\n"} /^[a-zA-Z_\/-]+:.*?##/ { printf "  %-18s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

list: ## List repositories tracked in workspace.toml
	$(PYTHON) scripts/ws.py list

org: ## Query all repositories in github.com/exokomodo
	$(PYTHON) scripts/ws.py org

sync: ## Clone missing tracked repos into $(REPOS_DIR)/ and fast-forward clean branches
	$(PYTHON) scripts/ws.py sync

status: ## Show local checkout status across tracked repos
	$(PYTHON) scripts/ws.py status --fetch

validate: ## Validate newest commit of every active org repo via GitHub API
	$(PYTHON) scripts/ws.py validate --mode remote

validate-local: ## Validate local $(REPOS_DIR)/ checkouts and flag out-of-sync HEADs
	$(PYTHON) scripts/ws.py validate --mode local

test: ## Run workspace unit tests
	$(PYTHON) -m unittest discover -s tests -v

check: test ## Run workspace unit tests and CLI smoke checks
	$(PYTHON) scripts/ws.py list >/dev/null

test-rhema: ## Run Rhema test suite (requires synced repos/rhema and repos/clython)
	CL_SOURCE_REGISTRY="$(CURDIR)/$(REPOS_DIR)/rhema:$(CURDIR)/$(REPOS_DIR)/clython" $(MAKE) -C $(REPOS_DIR)/rhema check

test-summa: ## Run Summa Bazel test suite (requires synced repos/summa)
	cd $(REPOS_DIR)/summa && bazel test --config=asan //... && bazel test --config=release //...

test-all: check test-rhema test-summa ## Run workspace checks, Rhema tests, and Summa tests
