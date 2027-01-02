# Design 0004: Nomos — Microkernel, `DRON v2` Arena IPC, `NIR` AOT Runtime & Semantic Compositor

- **Status:** Implemented
- **Proposal:** [`../proposals/0004-nomos.md`](../proposals/0004-nomos.md)
- **Affected Repos:** `exokomodo/nomos` (new), `exokomodo/summa`, `exokomodo/workspace`
- **Licensing Policy:** `MIT-0` (`Copyright 2026 ExoKomodo`) for all code and build scripts; `CC0-1.0` for specifications, schemas, and documentation; `* @exokomodo/admins` in `.github/CODEOWNERS`.

---

## 1. Context & Architecture

**Nomos** is an operating system designed around structured binary memory objects (`DRON v2`), install-time AOT-compiled portable bytecode (`NIR`), unforgeable kernel capabilities, a content-addressed Datalog object store, and an OS-composited immediate-mode semantic UI with built-in AI agent observability.

### 1.1 System Layering & Isolation Boundaries

```mermaid
flowchart TD
    subgraph Userspace["Isolated Userspace Processes (NIR -> AOT Native CodeArenas)"]
        Nsh["nsh (Paren-Optional Lisp-1 Shell & Typed | Pipelines)"]
        Apps["Desktop & Dev Apps (C23 & R7RS Scheme)"]
        AIAgents["Authorized AI Agents (UiInspect / UiAct / Store Caps)"]
        PosixMod["Optional Loadable POSIX Personality (Deferred)"]
    end

    subgraph SystemDaemons["Isolated Core Services (Zero Ring-0 Bloat)"]
        Comp["compositor (^UiFrame Renderer, Themes, SPIR-V ^Canvas, Agent Bus)"]
        Stored["stored (BLAKE3 Sealed Arena Store, Datalog Index, ^Package Loader)"]
        CompilerD["compilerd (NIR Verifier + Pure-C23 Install-Time AOT Backend)"]
        NetD["netd (Capability-Scoped TCP / TLS 1.3 / HTTP / CIDR)"]
        Drv["Portable .nir Drivers (virtio-gpu, virtio-blk, virtio-input, virtio-net)"]
    end

    subgraph Microkernel["Nomos C23 Microkernel (EL1 / Ring 0)"]
        CSpace["CSpace Capability Table & nomos_spawn"]
        Mailbox["Async Credit-Bounded Channels & Port WaitSets"]
        ArenaMMU["16 KB Arena Page Mapper (move / seal / PublishSlot / PodRing)"]
        SMP["Preemptive Per-Core Thread Scheduler"]
        HwBroker["Hardware Capability Broker (DeviceMmio / DmaGrant / IrqLine)"]
    end

    Userspace -->|"Async DRON v2 Arenas"| SystemDaemons
    SystemDaemons -->|"Capability Syscalls"| Microkernel
    Userspace -->|"Capability Syscalls"| Microkernel
    Drv -->|"MMIO / IOMMU DMA / IRQ"| HwBroker
```

---

## 2. Layer 0 — The Nomos Microkernel (`C23`)

### 2.1 Hardware & MMU Contract

- **Primary Bring-Up Target:** `aarch64` booting via UEFI (`BOOTAA64.EFI`) and direct QEMU `virt` kernel load (`qemu-system-aarch64 -M virt -cpu host -accel hvf` on Apple Silicon macOS hosts, plus Cortex-A72/Neoverse TCG in CI).
- **16 KB Canonical Arena Quantum:** Because Apple Silicon ARM64 uses 16 KB hardware page granules while `x86_64` and `riscv64` commonly use 4 KB granules, every zero-copy `Arena` managed by the kernel is allocated and aligned on **16 KB (`0x4000`) boundaries**. Page-table ownership flips (`move`, `seal`, `PublishSlot` rotation) operate identically across 4 KB (4 contiguous PTEs) and 16 KB (1 PTE) architectures.
- **Strict `W^X`:** No page in any user `Process` is ever mapped simultaneously Writable and Executable. Native executable code resides exclusively in immutable `CodeArena` objects minted by `compilerd` via the `CodeMint` kernel capability.

### 2.2 Kernel Capability Objects (`CSpace`)

Every `Process` holds a private, kernel-resident capability table (`CSpace`) indexed by unforgeable 64-bit capability descriptors (`nomos_cap_t`: 32-bit slot index + 24-bit generation counter + 8-bit rights mask).

1. **`Process`:** Address space (`TTBR0_EL1`), `CSpace`, thread group, and memory/CPU budgets. Instantiated solely by `nomos_spawn(code_arena_cap, bootstrap_dron_cap)`—`fork()` does not exist.
2. **`Thread`:** Preemptively scheduled execution context inside a `Process` (enabling `summa/worker_pool`-style multi-threaded jobs over private process memory).
3. **`Arena`:** 16 KB-aligned physical page backing in one of four sharing states (`MUTABLE`, `SEALED`, `PUBLISH_SLOT`, `POD_RING`).
4. **`Channel`:** Asynchronous, non-blocking bidirectional or unidirectional kernel ring queue transferring `(arena_cap, attached_caps[])`. Bounded by byte/message credits (`NOMOS_ERR_WOULD_BLOCK` on exhaustion) so bidirectional sends never deadlock.
5. **`Port`:** Readiness and completion multiplexer (`port_bind`, `port_wait`) aggregating channel arrivals, `PublishSlot` generation updates, timer expirations, child process exits, and hardware IRQs.
6. **`HwCap`:** Narrow physical device authority (`DeviceMmio` physical range, `DmaGrant` SMMU/IOMMU-pinned arena binding, `IrqLine` interrupt acknowledgement) delegated exclusively to userspace driver processes.
7. **`CodeArena`:** Verified `R-X` machine-code pages produced from `seal`ed arenas by `compilerd`.

### 2.3 Minimal Syscall Surface

| ID | Syscall | Signature Summary |
| --- | --- | --- |
| `0x01` | `sys_spawn` | `(code_cap, init_arena_cap, flags) -> proc_cap` |
| `0x02` | `sys_exit` | `(status_code) -> !` |
| `0x03` | `sys_thread_spawn` | `(entry_pc, stack_ptr, arg) -> thread_cap` |
| `0x04` | `sys_thread_yield` | `() -> void` |
| `0x05` | `sys_arena_create` | `(byte_size, mode_flags) -> (arena_cap, mapped_vaddr)` |
| `0x06` | `sys_arena_seal` | `(arena_cap) -> status` |
| `0x07` | `sys_arena_map` | `(arena_cap, access_flags) -> mapped_vaddr` |
| `0x08` | `sys_arena_unmap` | `(arena_cap) -> status` |
| `0x09` | `sys_slot_create` | `(arena_bytes) -> (write_cap, read_cap)` |
| `0x0A` | `sys_slot_publish` | `(write_cap) -> generation_u64` |
| `0x0B` | `sys_chan_create` | `(credit_limit) -> (ep_a_cap, ep_b_cap)` |
| `0x0C` | `sys_chan_send` | `(chan_cap, arena_cap, transfer_mode) -> status` |
| `0x0D` | `sys_chan_recv` | `(chan_cap) -> (arena_cap, mapped_vaddr, generation)` |
| `0x0E` | `sys_port_create` | `() -> port_cap` |
| `0x0F` | `sys_port_ctl` | `(port_cap, op, target_cap, user_tag) -> status` |
| `0x10` | `sys_port_wait` | `(port_cap, events_out, max_events, timeout_ns) -> count` |
| `0x11` | `sys_cap_derive` | `(src_cap, reduced_rights_mask) -> derived_cap` |
| `0x12` | `sys_cap_drop` | `(cap) -> status` |
| `0x13` | `sys_code_mint` | `(code_mint_cap, sealed_arena_cap) -> code_arena_cap` |
| `0x14` | `sys_hw_ctl` | `(hw_cap, op, arg0, arg1) -> result` |

---

## 3. Layer 1 — `DRON v2` ("Arena-DRON") & Memory Sharing Law

### 3.1 Binary Arena Format (`ndron.h`)

`DRON v2` preserves lossless round-trip equivalence with `summa/dron` S-expression text (`nil`, `#t`/`#f`, `i64`, `f64`, `"string"`, `#x"bytes"`, `symbol`, `:keyword`, `@ref`, `(list ...)`, `{:k v}`, `^Tag val`, plus `@cap/N`) while enabling O(1) zero-parse random access in memory.

#### 64-Byte Arena Header (`ndron_header_t`, 16 KB-aligned base)

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| `0x00` | 4 B | `magic` | `"NDRN"` (`0x4E44524E` little-endian) |
| `0x04` | 2 B | `version` | `0x0002` (`DRON v2`) |
| `0x06` | 2 B | `flags` | `NDRON_FLAG_SEALED`, `NDRON_FLAG_POD_ONLY`, `NDRON_FLAG_HAS_CAPS` |
| `0x08` | 4 B | `total_bytes` | Total initialized bytes within the 16 KB-multiple arena |
| `0x0C` | 4 B | `root_offset` | Byte offset from arena start to the root value slot (8-byte aligned) |
| `0x10` | 4 B | `symtab_offset` | Offset to interned symbol/keyword/tag UTF-8 table |
| `0x14` | 4 B | `sym_count` | Number of interned symbols |
| `0x18` | 4 B | `cap_count` | Count of attached capability handles transferred out-of-band by kernel |
| `0x1C` | 4 B | `reserved` | Must be `0` |
| `0x20` | 32 B | `schema_hash` | `BLAKE3-256` digest of root schema (or all-zero for dynamic untyped DRON) |

#### 16-Byte Canonical Value Slot (`ndron_val_t`, 8-byte aligned)

Dynamic and container values use a uniform **16-byte fixed-stride value slot** so arrays, lists, map entries, and struct fields index in O(1) via `base + index * 16` without scanning variable-length `ULEB128` prefixes:

- `uint8_t kind` (`NIL`, `BOOL`, `INT64`, `FLOAT64`, `STRING`, `BYTES`, `SYMBOL`, `KEYWORD`, `REF`, `CAP`, `LIST`, `MAP`, `TAGGED`, `STRUCT`)
- `uint8_t flags`
- `uint16_t extra` (e.g., inline small tag or field count hint)
- `uint32_t sym_or_len` (interned symbol ID for `SYMBOL`/`KEYWORD`/`REF`/`TAGGED`/`STRUCT`; byte or element count for `STRING`/`BYTES`/`LIST`/`MAP`)
- `union { int64_t i64; double f64; uint64_t u64; struct { int32_t rel_off; uint32_t aux; } ref; } payload`
  - **Relative Offsets (`rel_off`):** Signed 32-bit byte offset *relative to the slot's own address* pointing to child 8-byte-aligned slice data inside the same arena. Bounds verification is a single unsigned range check against `total_bytes`.

### 3.2 The Four Memory Sharing Primitives

1. **`move` (Exclusive Mutable Pipeline):** `sys_chan_send(..., MODE_MOVE)` atomically clears the sender's PTEs and transfers mutable ownership to the receiver's mailbox. Zero copy, zero aliasing.
2. **`seal` (Immutable Zero-Copy Broadcast & Persistence):** `sys_arena_seal` flips physical pages permanently read-only. Unlimited processes and `stored` share the exact same physical RAM frames.
3. **`PublishSlot` (1 Writer Cap, $N$ Reader Caps — Rich `DRON v2` Graphs):** Kernel-managed triple-buffered (or CoW page-tree) arenas. The holder of `write_cap` populates the next staging generation and calls `sys_slot_publish`; holders of `read_cap` map the latest sealed generation read-only, guaranteeing zero torn offsets and zero double-fetch TOCTOU vulnerabilities.
4. **`PodRing` (1 Writer Cap, $N$ Reader Caps — Offset-Free Primitives Only):** True concurrent in-place shared pages permitted *strictly* when `NDRON_FLAG_POD_ONLY` holds (fixed-width primitive arrays/counters with zero offsets or indirections, e.g., 48 kHz `f32` audio rings), synchronized via atomic ring cursors or SeqLocks.

---

## 4. Layer 2 — `NIR` Bytecode, AOT Engine & Portable Drivers

### 4.1 `NIR` Module Design

- **`LP64` Typed SSA Bytecode:** Functions consist of basic blocks of typed SSA instructions (`i8`, `i16`, `i32`, `i64`, `f32`, `f64`, `ptr`, `cap`, `v128`) packaged inside a `DRON v2` `^NirModule` container.
- **Verification Invariants (`compilerd`):**
  1. SSA dominance, type agreement, and valid branch targets.
  2. `%cap` capability values cannot be cast from/to integers (`i64` <-> `cap` casts are rejected) or loaded from raw untrusted heap memory—capabilities enter only via function arguments or verified kernel channel receives.
  3. No raw privileged instructions (`svc`, `msr`, `hlt`, `syscall`); OS calls lower exclusively from verified `nir.sys.*` intrinsics, and `MMIO`/`DMA`/`IRQ` intrinsics (`nir.hw.*`) are rejected unless the target package manifest declares driver hardware capabilities.
- **Schema-Bound Struct Access:** `nir.dron.field_ptr %arena, %schema_id, %field_sym` resolves field offsets during install-time AOT compilation against the target schema table, decoupling source distribution from struct layout growth.

### 4.2 Pure-C23 Install-Time AOT Backend

- Implemented in freestanding-clean C23 (~10–15k LOC target across `aarch64` and `x86_64` emitters):
  - Fast single-pass SSA validation -> target instruction selection -> linear-scan register allocation -> machine-code emission into a `seal`ed arena -> `sys_code_mint`.
- **Bootstrap Path:**
  - `M0` implements `nir.h` (bytecode builder, disassembler, verifier, and `aarch64` native machine-code emitter executing live compiled functions in `R-X` memory on macOS `arm64`), alongside a build-host Clang/LLVM C23 -> `NIR` lowering path as `M2` userspace services come online.

---

## 5. Layer 3 — `stored` Object Database, Datalog & Sysroots

- **Storage Layout:** Block storage (`virtio-blk`) holds a log-structured superblock ring, an immutable `BLAKE3-256` -> 16 KB block extent table for `seal`ed `DRON v2` arenas and `^BlobTree` Merkle streams, and an atomic `Root` CAS table.
- **Capability-Scoped Datalog Engine:** On arena commit, `stored` indexes `(tag ?obj ^Type)` and `(attr ?obj :field val)` facts. Queries execute stratified Datalog evaluations restricted to the transitive reachability closure of the `Root` capabilities supplied with the query request.
- **Declarative `^Package` Sysroots:** App launch resolves the immutable `^Package` DAG in `stored`, verifies `CodeArena` cache hits (or triggers `compilerd` AOT compilation once), and calls `sys_spawn` with *only* the mapped dependency `CodeArena`s and explicitly delegated runtime capabilities.

---

## 6. Layer 4 & 5 — Semantic Compositor, AI Agent Bus & `nsh` Shell

### 6.1 Immediate-Mode `^UiFrame` + `SPIR-V` `^Canvas` + Agent Protocol

- Client apps build immediate-mode widget trees (`^UiFrame`) into a `PublishSlot` observed by `compositor`, referencing large models (`^TextBuffer`, `^TableSource`, `^ImageAsset`) via separate `PublishSlot` / `seal`ed arena capabilities.
- Custom visual surfaces embed `^Canvas` nodes backed by batched 2D draw primitives (`komodo`-compatible) or verified `SPIR-V` shaders (`summa/spirv`).
- **AI Agent & Accessibility Bus:** Authorized holders of `UiInspect(window_cap)` receive the live `^UiFrame` `DRON v2` widget hierarchy directly; holders of `UiAct(window_cap)` submit typed `^UiIntent` arenas (`:invoke`, `:set-value`, `:focus`, `:scroll`, `:select`) without screen-scraping or synthetic mouse coordinates.

### 6.2 `nsh` Paren-Optional Lisp-1 Grammar

1. **Line Normalization:** A top-level line `t0 t1 ... tn` not already enclosed in `(...)` parses as `(t0 t1 ... tn)`, splitting first on top-level `|` tokens into `(pipe stage_0 stage_1 ...)`.
2. **Single-Token Lisp-1 Rule:** In single-token command or pipe-stage position (`ps` vs `my-val`), if the resolved binding in the single Lisp-1 environment is a procedure accepting 0 arguments, `nsh` invokes `(ps)`; otherwise it yields the bound value.
3. **Quoting & Higher-Order Calls:** In argument position (`map fmt items`), symbols evaluate to their bound value (procedure or data) without auto-invocation; `'sym` / `(quote sym)` yields the literal symbol; `(values proc)` inspects a 0-arg procedure value directly.

---

## 7. Repository Layout (`exokomodo/nomos`) & Verification Plan

```text
nomos/
├── BUILD.bazel                 # Bazel 9 (Bzlmod) host libraries, tools, & unit tests
├── MODULE.bazel
├── Makefile                    # build, test, check (clang-format), kernel, qemu-smoke
├── defs.bzl                    # Strict C23 copts (-std=c2x -Wall -Wextra -Wpedantic -Werror)
├── include/nomos/
│   ├── ndron.h                 # M0: Zero-dep DRON v2 16 KB arena codec & S-expr text bridge
│   ├── nir.h                   # M0: NIR typed SSA bytecode format, builder & verifier
│   ├── aot_arm64.h             # M0: Pure-C23 NIR -> aarch64 native machine-code AOT compiler
│   ├── cap.h                   # M1: Capability descriptors, rights masks & syscall ABI
│   └── kernel.h                # M1: Microkernel Arena, Channel, Port & Process structures
├── src/nomos/
│   ├── ndron.c
│   ├── nir.c
│   ├── aot_arm64.c
│   └── cap.c
├── kernel/                     # M1: Freestanding aarch64 microkernel (UEFI + QEMU virt)
│   ├── arch/arm64/
│   │   ├── boot.S              # ARM64 Image / UEFI entry, EL1 setup, stack & vector table
│   │   └── uart_pl011.c        # Early PL011 UART console & QEMU semihosting/PSCI shutdown
│   ├── kmain.c                 # Early 16 KB Arena allocator, CSpace & IPC self-test on boot
│   └── build_image.py          # Zero-dep ELF64 -> ARM64 bootable Image + UEFI PE32+ packager
└── tests/
    ├── test_ndron.c            # Zero-parse arena layout, text round-trip, POD & bounds checks
    ├── test_nir_aot.c          # NIR verification, capability safety & live arm64 W^X execution
    └── test_ipc_model.c        # Arena move, seal, PublishSlot triple-buffer & Channel tests
```

### Rollout & Verification Matrix

- **Host CI (`make check && make test`):** Runs `clang-format --dry-run --Werror` and executes all 10 `ndron`, `nir`, `aot_arm64` (`W^X` `mmap` execution on `arm64`), `aot_x86_64`, `lang_nir` (`c2nir` C23 & `scm2nir` R7RS Scheme -> `.nir`), `stored` (including `NCKP` `BLAKE3-256` persistent checkpoint recovery & bit-flip rejection), `nsh`, `ui` & `m10_vecfont_bred` (`SFNT` TrueType & analytical Retina vector typography, draggable Z-ordered windows, `Bred` `^TextBuffer` live IDE, `UiInspect`/`UiAct`), `virtio_nir` (`virtio-blk` R/W DMA, `virtio-gpu`, `virtio-input` HID), and capability/IPC model unit tests under AddressSanitizer + UndefinedBehaviorSanitizer (`--config=asan`) and `--config=release`.
- **Bare-Metal Microkernel, `EL0` Isolation & 2-Boot Persistence Test (`make qemu-test` / `make qemu-uefi-test`):** Cross-compiles `kernel/` with `-target aarch64-none-elf -ffreestanding`, packs both the ARM64 bootable kernel image and UEFI `BOOTAA64.EFI` binary, and boots twice headlessly under `qemu-system-aarch64 -M virt` to verify `M0`–`M11` (in-OS C23 & Scheme -> `.nir` compilation, `ASID`-isolated `EL0` execution & fault containment, dual GICv2/GICv3 Generic Timer preemptive scheduling, `VIRTIO_BLK_T_OUT` checkpointing on Boot 1, and cold-boot `BLAKE3-256` store & `.nir` `^Package` recovery on Boot 2), exiting cleanly via PSCI `SYSTEM_OFF`.
- **Interactive Retina Graphical Desktop (`make run`):** Boots on macOS Apple Silicon (`-accel hvf -cpu host -display cocoa,zoom-to-fit=on,show-cursor=off`) or Linux GTK against a persistent `build/user-disk.img` into a live `2560x1600` (2x HiDPI `1280x800 pt`) 60 Hz desktop hosting draggable Z-ordered windows for `Nomos Shell (nsh)`, `Bred Live NIR IDE (^TextBuffer)`, and `Signal Studio + EL0 Supervisor`.
- **Org Tracking:** Registered in `exokomodo/workspace/workspace.toml` and verified via `python3 scripts/ws.py validate --mode remote`.
