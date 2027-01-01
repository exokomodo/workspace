# Proposal 0004: Nomos — Capability Microkernel, Bytecode AOT Runtime & Structured Object OS

- **Status:** Accepted
- **Target Form:** Operating System / Systems Infrastructure (C23 Microkernel + `NIR` Bytecode AOT Runtime + `DRON v2` Object Store + Semantic UI Compositor + Lisp-1 Shell)
- **Affected Repos:** `exokomodo/nomos` (new), `exokomodo/summa` (shared C23/DRON/Scheme/SPIR-V/Rhema concepts), `exokomodo/templates`, `exokomodo/workspace`
- **Design Doc:** [`../designs/0004-nomos.md`](../designs/0004-nomos.md)
- **Related Issues:**
  - `exokomodo/nomos`: [#1](https://github.com/exokomodo/nomos/issues/1) (M0–M2, [PR #7](https://github.com/exokomodo/nomos/pull/7)), [#3](https://github.com/exokomodo/nomos/issues/3) (M3), [#4](https://github.com/exokomodo/nomos/issues/4) (M4), [#5](https://github.com/exokomodo/nomos/issues/5) (M5), [#6](https://github.com/exokomodo/nomos/issues/6) (M6)

## Problem & Legacy OS Layers Replaced

Mainstream operating systems (Linux, Windows, macOS) carry decades of accumulated architectural compromises that directly undermine security, reproducibility, developer ergonomics, and AI-native desktop computing:

1. **Untyped "Everything Is a File" & Serialization Tax:** On Unix/Linux, querying basic kernel state (such as disk mounts, process tables, or network interfaces) requires traversing synthetic directory trees (`/proc`, `/sys`, `/etc`) and parsing ad-hoc text formats. Between processes, applications repeatedly serialize and parse JSON, protobufs, or text streams rather than exchanging zero-parse typed memory structures safely.
2. **Containers & Virtualization as Band-Aids for Weak Isolation:** Developers rely on Docker containers, chroots, virtualenvs, and external package overlays (Nix) to achieve process isolation and reproducible dependency graphs—work that should be a native, zero-overhead invariant of the OS execution model.
3. **Ambient Authority & `fork()+exec()` Baggage:** Traditional processes inherit ambient filesystem and network access (`~/.ssh`, arbitrary outbound TCP sockets) simply by running under a user UID, while POSIX `fork()` clones entire page tables only to discard them on `exec()`.
4. **Architecture-Locked Native Binaries & Kernel-Crash Drivers:** Distributing raw CPU machine binaries ties packages and device drivers to a single ISA microarchitecture, prevents install-time whole-program host tuning, and—when drivers run in Ring 0—allows a single driver fault to panic the entire system.
5. **Fragmented UI Toolkits & AI-Blind Pixel Compositors:** Linux lacks a unified desktop application and windowing platform; meanwhile, modern raw-pixel compositors (Wayland) and Electron webviews hand opaque framebuffers to the OS, destroying consistent native look-and-feel and forcing screen readers and AI agents to rely on brittle screenshot OCR and coordinate clicking.

**Nomos** replaces these layers with a clean-slate, `MIT-0` public-domain operating system built around portable typed SSA bytecode (`NIR`), install-time AOT optimization, capability-enforced process and dependency isolation, zero-parse `DRON v2` memory arenas, a Datalog-indexed object database, and an OS-composited immediate-mode semantic UI with first-class AI agent observability and control.

## Goals & Non-Goals

### Goals

- **Portable Bytecode Distribution (`NIR`) + Install-Time AOT Execution:** Distribute all applications, services, and hardware device drivers as `LP64` typed SSA bytecode (`NIR`), verified and compiled AOT to native host machine code at package-ingestion time (`W^X` strictly enforced, manual intra-process memory management, zero garbage collection).
- **Clean-Room `MIT-0` C23 Capability Microkernel (`aarch64`-first):** Boot via UEFI on `aarch64` (`qemu-system-aarch64 -accel hvf` on Apple Silicon and bare-metal ARM64, followed by `x86_64` and `riscv64`) with zero kernel drivers, zero filesystems, no `fork()`, and unforgeable kernel capability handles (`CSpace`).
- **Zero-Parse `DRON v2` ("Arena-DRON") & Safe Zero-Copy IPC:** Standardize all OS calls, IPC payloads, package manifests, persistent objects, and UI frames on 16 KB-aligned `DRON v2` binary arenas (preserving `summa/dron` S-expression text equivalence) governed by four deadlock-free memory sharing primitives: `move`, `seal`, `PublishSlot` (1-writer / $N$-reader snapshots), and `PodRing` (1-writer / $N$-reader offset-free primitive streams).
- **OS-Native Content-Addressed Object Store & Datalog Index (`stored`):** Eliminate mandatory filesystems in favor of a `BLAKE3` content-addressed store of `seal`ed `DRON v2` arenas, transactional `Root` capabilities, capability-scoped Datalog queries (`rhema`-inspired), and Nix-like declarative `^Package` environments.
- **Unified OS Compositor, Immediate-Mode UI & Day-1 AI Agent Bus:** Let apps author UI using immediate-mode ergonomics (`C23` and `Scheme`) that emit compact semantic `^UiFrame` arenas (plus `SPIR-V` `^Canvas` escape hatches) to the OS compositor—delivering uniform system theming, 120 Hz responsiveness, and capability-gated structured UI inspection/actions (`UiInspect` / `UiAct`) for AI agents and accessibility tools from day one.
- **Paren-Optional Lisp-1 Shell (`nsh`):** Replace `bash` and text pipes with a single-namespace Lisp-1 shell supporting bare top-level calls (`foo 1 2 (bar 3)`), capability delegation, and typed `|` `DRON` pipelines.

### Non-Goals

- **No Garbage Collector in the OS Runtime or Bytecode VM:** `NIR` explicitly supports deterministic manual memory management (`arena`, fixed pools, private stack/heap) inside each process's MMU boundary.
- **No Core POSIX / "Everything Is a File" Mandate:** Core Nomos processes do not use file descriptors, `/proc`, environment-variable strings, or `fork()+exec()`. POSIX compatibility is deferred to an optional, isolated microkernel personality module.
- **No Copyleft Kernel Dependencies (`seL4` / Linux):** `seL4` (GPLv2) is incompatible with ExoKomodo's `MIT-0` public-domain charter and relies on synchronous blocking rendezvous IPC rather than asynchronous arena ownership transfer.
- **No Runtime JIT Requirement for MVP:** Install-time AOT compilation handles all baseline code execution; capability-gated runtime JIT (`JitMint`) is reserved as a long-term extension for dynamic engines.

## High-Level Approach

Nomos is structured into six cleanly isolated layers (`Layer 0` through `Layer 5`) across milestones `M0`–`M6`:

1. **`M0` — `DRON v2` Arena Codec & `NIR` Host Bootstrap Toolchain:** Implement the zero-dependency C23 `ndron.h` 16 KB-aligned arena codec (bidirectional with `.dron` S-expression text), the `NIR` binary module specification and verifier, a Clang/LLVM-backed build-host bootstrap translator, and a pure-C23 `NIR -> aarch64` AOT code generator verified in macOS `arm64` userspace.
2. **`M1` — `aarch64` C23 Capability Microkernel:** Bring up UEFI boot, 16 KB-granule MMU page tables, GICv3 interrupts, preemptive SMP thread scheduling, `CSpace` capability tables, async `Channel` mailbox rings, `Port` waitsets, `Arena` sharing modes (`move`, `seal`, `PublishSlot`, `PodRing`), and `nomos_spawn`.
3. **`M2` — In-OS `compilerd` & Portable Bytecode VirtIO Drivers:** Run the pure-C23 `NIR -> aarch64` AOT compiler inside an isolated `compilerd` system service (`CodeMint` `W^X`) and bring up isolated userspace `.nir` drivers (`virtio-blk`, `virtio-gpu`, `virtio-input`, `virtio-net`) using capability-gated `MMIO`, `DMA`, and `IRQ` intrinsics.
4. **`M3` — `stored` Content-Addressed Object Database & Declarative Sysroots:** Persist `BLAKE3`-hashed `seal`ed `DRON v2` arenas and `^BlobTree` extents over `virtio-blk`, expose atomic `Root` CAS handles and capability-scoped Datalog tag/attribute indexing, and load isolated apps directly from `^Package` dependency graphs.
5. **`M4` — `nsh` Lisp-1 Shell:** Deliver the paren-optional Lisp-1 interactive shell and scripting runtime with typed `|` `DRON` pipelines, Datalog query integration, and explicit capability passing.
6. **`M5` & `M6` — Semantic Compositor, AI Agent Bus, Capability Networking & `x86_64` Port:** Bring up `compositor` (`^UiFrame` immediate-mode client API, TrueType fonts, system themes, `SPIR-V` `^Canvas`, `UiInspect`/`UiAct` agent bus), capability-scoped `netd` (`TLS 1.3` / `HTTP` / `CIDR`), native desktop flagship tools, and an `x86_64` kernel HAL + AOT backend running identical `.nir` app and driver packages unmodified.

### Selected Language Stack

Per ExoKomodo's approved workspace languages ([ADR 0002](../decisions/0002-approved-workspace-languages.md)):

- **Microkernel, `DRON v2`, `NIR` Verifier & AOT Backend, Core System Services:** **C23** (`exokomodo/templates/c/`, Bazel 9 Bzlmod, `-std=c2x -Wall -Wextra -Wpedantic -Werror`), reusing freestanding-safe algorithms and designs from `exokomodo/summa`.
- **Shell (`nsh`) & High-Level Cartridges / Scripting:** **R7RS Scheme** (`summa/scheme`-compatible Lisp-1 semantics targeting `NIR` and `DRON v2`).
- **Build-Host Bootstrap Utilities:** C23 + zero-dependency Python 3.11+ / host LLVM tooling strictly for cross-compiling initial C23 packages and bootable disk images during early bring-up.

### Public-Domain Licensing & Governance

- All kernel, compiler, driver, service, library, and shell source code: **`MIT-0`** (`Copyright 2026 ExoKomodo`).
- All architecture specifications, wire/bytecode documentation, and test fixtures: **`CC0-1.0`**.
- Governance: `.github/CODEOWNERS` assigning `* @exokomodo/admins`, `@exokomodo/admins` Admin repository permission, and tracking in `exokomodo/workspace`'s `workspace.toml` once `github.com/exokomodo/nomos` is pushed remotely.

## Resolved Architecture Decisions

1. **Repository Name:** `exokomodo/nomos` (Greek *νόμος* — structured law and allotted boundaries).
2. **Kernel Base:** Clean-room `MIT-0` C23 capability microkernel (rejecting GPLv2 `seL4` and synchronous blocking IPC).
3. **Initial ISA & Arena Quantum:** `aarch64`-first (UEFI + QEMU `hvf`), `LP64` bytecode contract, and **16 KB** minimum zero-copy Arena alignment so page remapping works identically on 16 KB Apple Silicon and 4 KB `x86_64` MMUs.
4. **Bytecode & Memory Safety Boundary (Option A):** Custom typed SSA bytecode (`NIR`), install-time AOT compilation, no GC, unchecked C23-speed manual memory *within* a process's MMU sandbox, and strictly verified capability/`DRON` types at every OS and IPC boundary.
5. **CPU-Portable Bytecode Drivers:** Userspace microkernel drivers are written in C23 compiled to `.nir` using capability-gated `MMIO`, `DMA`, and `IRQ` intrinsics.
6. **Process Creation & Threading:** `fork()+exec()` is eliminated in favor of `nomos_spawn(package_cap, granted_caps_dron)`, while lightweight shared-memory worker threads remain supported *within* an isolated process.
7. **Four-Mode Deadlock-Free IPC & Memory Sharing:** Async kernel mailbox rings supporting `move`, `seal`, `PublishSlot` (1-writer / $N$-reader snapshots for rich `DRON` graphs), and `PodRing` (1-writer / $N$-reader concurrent rings restricted to offset-free `Pod` primitives).
8. **Storage & Discovery:** Content-addressed `seal`ed `DRON v2` Object Database (`stored`) with capability-scoped Datalog querying over `DRON` tags and indexed fields; no mandatory filesystem.
9. **UI & Day-1 AI Agent Control:** OS-owned `compositor` rendering immediate-mode client `^UiFrame` semantic trees + handle-referenced heavy buffers (`^TextBuffer`) + `SPIR-V` `^Canvas` nodes, exposing `UiInspect` and `UiAct` capabilities to authorized AI agents and accessibility clients from day one.
10. **Shell (`nsh`) & Networking:** Lisp-1 single-namespace shell with optional outer parens (`foo 1 2 (bar 3)`), `(quote)` for symbols, and `|` typed `DRON` pipelines; zero ambient network access (all networking gated by explicit capabilities).
