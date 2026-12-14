.PHONY: init update test-rhema test-summa test-all

init:
	git submodule update --init --recursive

update:
	git submodule update --remote --merge

test-rhema:
	CL_SOURCE_REGISTRY="$(CURDIR)/rhema:$(CURDIR)/clython" $(MAKE) -C rhema check

test-summa:
	cd summa && bazel test --config=asan //... && bazel test --config=release //...

test-all: test-rhema test-summa
