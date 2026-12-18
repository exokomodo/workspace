# Design 0001: Vigil — Cross-Platform Architecture, Threat Model & Protocol Specification

- **Status:** Ready for Implementation
- **Proposal:** [Proposal 0001](../proposals/0001-vigil.md)
- **Affected Repos:** `exokomodo/vigil` (new repository), `exokomodo/workspace` (registration & compliance), `exokomodo/templates` (scaffolding)

---

## 1. Context, Language Stack & Component Architecture

Vigil is a public-domain (`MIT-0` code / `CC0-1.0` docs & data), self-hostable replacement for Covenant Eyes and Victory Shield. It provides highly customizable adult-content blocking and accountability across **iOS/iPadOS, Android, macOS, Windows, and Linux**, governed by a strict **asymmetric User vs. Moderator authority model** so that bypassing protection is high-friction and immediately visible to the moderator, while moderator-approved adjustments, temporary unlocks, and clean uninstalls are fast and ergonomic.

### 1.1 Approved Workspace Languages & Thin-Shim Strategy

All core logic, cryptography, policy evaluation, network parsing, daemons, CLI, self-hosted server, and web UI are built strictly in **ExoKomodo-approved workspace languages**:

| Component | Approved Language | Template / Toolchain | Rationale |
| --- | --- | --- | --- |
| Shared Core Library (`vigil-core`) | **Rust** | `exokomodo/templates/rust/` | Single memory-safe implementation of canonical policy AST/compiler, Ed25519/HKDF/TOTP crypto, DNS/SNI/QUIC/ECH packet inspection, anti-bypass detector, and UniFFI/C ABI exports. Zero policy drift between server and clients. |
| Self-Hosted Control Plane & Built-in DNS/MDM Modules (`vigil-server`) | **Rust** | `exokomodo/templates/rust/` | Single static binary (`axum` + `sqlx` SQLite/Postgres + embedded web assets); directly imports `vigil-core` for policy validation, compilation, and signature verification, with the optional lightweight Apple MDM module compiled directly into `vigil-server` to preserve single-binary self-hosting. *(Go via `exokomodo/templates/golang/` remains an approved alternative if the optional WireGuard/DNS gateway is ever split out.)* |
| Desktop Enforcement Daemons & CLI (`vigil-daemon`, `vigilctl`) | **Rust** | `exokomodo/templates/rust/` | Native OS daemons for Linux (`nftables`/netlink/systemd), Windows (Win32 WFP `Fwpm*` service), and macOS (`LaunchDaemon` watchdog + XPC bridge to System Extension). |
| Moderator Web Admin Portal & Browser Extension (`web/`, `ext/`) | **TypeScript** | `exokomodo/templates/typescript/` | Lightweight SPA compiled to static assets embedded inside `vigil-server`, plus an optional Manifest V3/V2 WebExtension for SafeSearch/URL-path/keyword rules. |
| Taxonomy Build Pipeline & E2E Test Harness (`tools/`) | **Python** | `exokomodo/templates/python/` | Offline `CC0-1.0` blocklist/taxonomy compiler checks, synthetic traffic generators, and cross-platform tamper/compliance integration suites. |
| Optional Kernel/eBPF Callouts (Future, if needed) | **C** | `exokomodo/templates/c/` | Only if future phases require a Linux eBPF `cgroup_skb` program or a signed Windows WFP callout driver beyond user-mode WFP + local proxy. |
| OS-Mandated Mobile & Apple Extension Entrypoints | **Razor-thin Swift / Kotlin shims** | OS SDK glue only | Apple NetworkExtension / FamilyControls and Android `DeviceAdminReceiver` / `VpnService` strictly require native entrypoints. Shims contain **no policy, crypto, or protocol logic**—they forward raw packets, DNS queries, app IDs, and lifecycle events to `vigil-core` via UniFFI / C ABI. |

### 1.2 System Topology

```mermaid
flowchart LR
    subgraph ControlPlane["Self-Hosted Control Plane (Single Rust Binary)"]
        API["REST API & Enrollment"]
        DB[("SQLite / Postgres")]
        UI["Embedded TypeScript Web Portal"]
        DM["Dead-Man's-Switch Scheduler"]
        Alerts["Alert Dispatcher (Email / Webhook / ntfy / Matrix / Signal)"]
        MDM["Optional Apple MDM & .mobileconfig Generator"]
        GW["Optional DoH / DoT / WireGuard DNS Gateway"]
        API <--> DB
        UI --> API
        DM --> DB
        DM --> Alerts
        API --> Alerts
        MDM <--> DB
        GW <--> DB
    end

    subgraph Moderator["Moderator / Admin"]
        ModBrowser["Web Portal / CLI (Holds Ed25519 Signing Key)"]
        ModNotify["Push / Email / Matrix / Signal Alerts"]
        ModBrowser --> UI
        ModBrowser --> API
        Alerts --> ModNotify
    end

    subgraph Devices["Protected User Devices (Shared Rust Core)"]
        IOS["iOS / iPadOS (Thin Swift Shim + Rust Core)"]
        AND["Android DO (Thin Kotlin Shim + Rust Core)"]
        MAC["macOS (Thin Swift NetExt + Rust Daemon)"]
        WIN["Windows (Rust WFP Service)"]
        LIN["Linux (Rust nftables / systemd Daemon)"]
    end

    IOS <-->|"Signed Policy / Heartbeats / Grants"| API
    AND <-->|"Signed Policy / Heartbeats / Grants"| API
    MAC <-->|"Signed Policy / Heartbeats / Grants"| API
    WIN <-->|"Signed Policy / Heartbeats / Grants"| API
    LIN <-->|"Signed Policy / Heartbeats / Grants"| API
    IOS -.->|"Tier 2 Supervised MDM"| MDM
    MAC -.->|"Optional MDM Profile"| MDM
    Devices -.->|"Optional Defense-in-Depth DNS"| GW
```

### 1.3 Monorepo Layout & Public-Domain Hygiene

```text
vigil/
├── LICENSE                         # MIT-0 ("MIT No Attribution", "Copyright 2026 ExoKomodo")
├── .github/CODEOWNERS              # "* @exokomodo/admins"
├── Cargo.toml                      # Rust workspace (license = "MIT-0")
├── crates/
│   ├── vigil-core/                 # Policy AST/compiler, Ed25519/HKDF/TOTP, DNS/SNI/ECH, anti-bypass
│   ├── vigil-ffi/                  # UniFFI + C ABI bindings for Swift/Kotlin shims
│   ├── vigil-ai/                   # Optional feature-gated local ONNX/Tract classifier (off by default)
│   ├── vigil-server/               # Single-binary control plane + embedded UI + optional MDM/DoH
│   ├── vigil-daemon/               # Linux / Windows / macOS native daemon & watchdog
│   └── vigil-cli/                  # `vigilctl` for operators, moderators, and offline code gen
├── web/                            # TypeScript Admin Portal & User Request UI (MIT-0)
├── browser-ext/                    # Optional TypeScript WebExtension (MIT-0)
├── shims/
│   ├── apple/                      # Minimal Swift: iOS FamilyControls/Tunnel/Filter & macOS NetExt
│   └── android/                    # Minimal Kotlin: DeviceAdminReceiver, VpnService, Accessibility
├── data/                           # CC0-1.0 ExoKomodo-authored taxonomies, SafeSearch maps, templates
│   └── LICENSE                     # CC0-1.0 for non-code data/taxonomies
├── docs/                           # CC0-1.0 deployment, supervision, and threat-model guides
└── tools/                          # Python taxonomy compiler checks & E2E tamper test suite (MIT-0)
```

> **Third-Party Blocklists & Models:** Upstream third-party blocklists (e.g., OISD, HaGeZi, StevenBlack) or pre-trained ONNX model weights are **never relicensed**; they are downloaded/imported at deployment time by server operators or kept in explicitly declared `ignored_paths` in `workspace.toml` with upstream licenses intact.

---

## 2. Threat Model & Tamper Resistance (Self-Adversary Model)

### 2.1 Actor & Capability Model

| Actor | Trust Level | Capabilities & Expected Behavior |
| --- | --- | --- |
| **Protected User (Self-Adversary)** | Untrusted during impulse windows; consented during lucid setup | Has physical possession of enrolled devices; may be a skilled software developer. During temptation, may attempt to change DNS, enable DoH/QUIC/VPN, install alternate browsers, kill daemons, edit `/etc/hosts`, toggle Safe Mode, manipulate system clock, revoke permissions, or uninstall the client. Needs smooth daily workflows (coding, work VPNs, banking, offline travel) with zero silent breakage. |
| **Moderator / Admin** | Root of policy & unlock authority | Holds the Moderator Ed25519 signing key (`mod_sign_sk`), admin portal credentials, and (for desktop/mobile Tier-2 hardening) the device's OS Admin/MDM/Screen Time credentials. Can inspect alerts, approve time-bounded access requests, issue offline challenge-response codes, update policies, or authorize clean unenrollment. |
| **Self-Hosted Server** | Semi-trusted relay & witness | Distributes Moderator-signed bundles, receives device-signed heartbeats, runs the dead-man's-switch scheduler, and dispatches alerts. Because policies and grants are **end-to-end signed by the Moderator's key**, even a compromised server cannot silently weaken policy rules without invalidating signatures on enrolled devices. |

**Security Goal:** On enrolled devices, casual and intermediate circumvention is **prevented outright** (fail-closed enforcement), while advanced physical circumvention (factory wipe, OS reinstall, live USB boot, hardware swap) requires unmistakable, destructive effort and **immediately surfaces to the Moderator** via dead-man's-switch and tamper telemetry.

### 2.2 Cryptographic Role Separation & Anti-Rollback

1. **Moderator Signing Key (`mod_sign_sk` / `mod_sign_pk`):**
   - Ed25519 keypair generated during Moderator setup.
   - May live in the Moderator's browser WebCrypto / hardware Passkey-wrapped keystore (or locally in `vigilctl` / encrypted server vault unlocked only by Moderator auth, configurable by threat posture; client-side/WebCrypto signing is preferred so server compromise cannot forge grants).
   - `mod_sign_pk` (plus optional backup moderator key `backup_mod_sign_pk`) is pinned inside OS-protected storage on each enrolled device during pairing.
2. **Device Identity Key (`device_sign_sk` / `device_sign_pk`):**
   - Unique Ed25519 keypair generated on-device during enrollment. Stored in Apple Secure Enclave / Keychain (access group locked), Android Keystore / StrongBox, Windows DPAPI (`LOCAL_MACHINE` / TPM-backed CNG), or root-only `0600` `/var/lib/vigil/device.key` on Linux.
   - Signs every heartbeat, tamper event, and access request alongside a strictly monotonic `seq` counter.
3. **Signed Policy Bundles & Monotonic Anti-Rollback:**
   - Every policy bundle is serialized via deterministic canonical JSON (RFC 8785 / JCS) and signed with `mod_sign_sk`.
   - Devices persist `last_applied_policy_version` and `last_applied_policy_hash` in tamper-resistant local state. Any bundle with `policy_version < last_applied_policy_version` or invalid signature is rejected and emits a `POLICY_ROLLBACK_ATTEMPT` alert.
4. **Moderator-Held Unlock Authority (Online Grants + Offline Break-Glass):**
   - **Online `UnlockGrant`:** Short-lived, Ed25519-signed capability token scoped to a specific `device_id`, `scope` (e.g., `allow_domain`, `allow_app`, `pause_filtering`, `captive_portal_bypass`, `unenroll`), `not_before`, `expires_at`, and single-use `grant_id`.
   - **Offline Challenge-Response (No Internet Required):**
     - Used when a device is stuck behind a captive portal, offline on travel, or needs emergency moderator-approved bypass/uninstall without server connectivity.
     - During enrollment, the device and moderator derive a per-device 256-bit offline secret `K_offline` via HKDF-SHA256 from an X25519 ephemeral key exchange (stored in OS-protected storage on the device and encrypted under the Moderator's key on the server/CLI).
     - To request offline unlock, the device increments a persistent `challenge_counter` and displays a compact challenge string + QR code:
       `CHAL = base32(device_short_id[4B] || challenge_counter[4B] || random_nonce[4B])` (e.g., `ABCD-EFGH-JKLM-NPQR-STUV`).
     - The Moderator enters/scans `CHAL` in the portal or offline `vigilctl`, selects an `action_code` (`1=captive_15m`, `2=pause_1h`, `3=pause_24h`, `4=allow_temp_network`, `9=clean_unenroll`), and computes:
       `TAG = Truncate40(HMAC-SHA256(K_offline, "exokomodo-vigil-v1-offline" || device_id || CHAL || action_code))`
       encoded as a 10-character Crockford Base32 response (e.g., `1-K9M2-P7XQ`).
     - The device verifies `TAG` locally, enforces strict rate limiting (max 5 failed attempts per hour with exponential backoff), invalidates `challenge_counter` on use (no replay), applies the bounded action, and queues a mandatory `OFFLINE_UNLOCK_USED` audit event for upload upon reconnection.
   - **Optional Emergency TOTP Break-Glass:**
     - Off by default. If enabled by the Moderator for specific devices (e.g., solo travel), supports RFC 6238 SHA-256 TOTP (60s step, Moderator-held seed) limited to predefined safe actions (such as 15-minute captive portal bypass), never full unenrollment, with mandatory queued telemetry.

### 2.3 Dead-Man's-Switch Heartbeats & Clock-Tampering Defenses

```mermaid
stateDiagram-v2
    [*] --> Healthy: Enrollment + Heartbeat #1
    Healthy --> Healthy: Signed Heartbeat within SLA (seq monotonic, health OK)
    Healthy --> Degraded: Enforcement flag dropped / Bypass detected (Immediate Alert)
    Degraded --> Healthy: Enforcement restored + Moderator ack
    Healthy --> TravelGrace: Moderator-signed Travel / Offline Window
    TravelGrace --> Healthy: Heartbeat resumed before window end
    TravelGrace --> Missing: Window expired without heartbeat
    Healthy --> Missing: No heartbeat > grace_window (CRITICAL_DEADMAN Alert)
    Missing --> TamperSuspected: Heartbeat resumes with reset seq / clock jump / reinstall
    Missing --> Healthy: Heartbeat resumes with intact monotonic seq + valid uptime explanation
    Healthy --> Unenrolled: Moderator-signed UnenrollGrant verified
    Degraded --> Unenrolled: Moderator-signed UnenrollGrant verified
```

- **Heartbeat Cadence:** Every 15 minutes while awake and online, plus immediate out-of-band emission on state transitions (tamper signal, bypass block burst, unlock applied, daemon restart).
- **Sleep & Travel Awareness (Avoiding Alert Fatigue):**
  - Laptops sleep and phones enter airplane mode. Each device policy specifies `heartbeat_grace_seconds` (recommended defaults: `14400` / 4h for phones, `86400` / 24h for laptops) plus optional Moderator-approved `TravelWindow` exceptions.
  - On wake, the daemon immediately transmits a heartbeat containing `monotonic_uptime_delta` and `sleep_duration_estimate` so the server distinguishes normal lid-closed sleep from sustained network severance.
- **Clock Tampering Detection:**
  - Devices refuse to trust wall-clock time (`CLOCK_REALTIME`) alone for curfews, schedules, or `UnlockGrant` expiration.
  - Every server response includes a server-signed `server_unix_ts`. The daemon anchors `(server_unix_ts, monotonic_now)` on every sync and computes `trusted_now = anchor_server_ts + (monotonic_now - anchor_monotonic)`.
  - If `|wall_clock - trusted_now| > 300s` or if `trusted_now` moves backwards across reboots relative to persisted `high_water_unix_ts`, the daemon:
    1. Emits a `HIGH_TAMPER: CLOCK_TAMPER` event;
    2. **Fails closed** on all active temporary `UnlockGrant`s and enforces strictest curfew mode until resynchronized with a signed server timestamp.
- **Tamper & Bypass Signals Reported Immediately:**
  - `UNINSTALL_ATTEMPT`, `MDM_PROFILE_REMOVED`, `VPN_LOCKDOWN_REVOKED`, `ACCESSIBILITY_REVOKED`, `FIREWALL_RULE_TAMPER`, `DAEMON_KILLED_RESTARTED`, `SAFE_MODE_BOOT`, `CLOCK_TAMPER`, `POLICY_ROLLBACK_ATTEMPT`, `BYPASS_DOH_ATTEMPT`, `BYPASS_VPN_ATTEMPT`, `BYPASS_QUIC_ATTEMPT`, `UNAUTHORIZED_BROWSER_LAUNCHED`.

### 2.4 Platform-Specific OS Enforcement Ceilings (Realistic Matrix)

We explicitly model **Protection Tiers** (`TIER_2_HARDENED`, `TIER_1_STANDARD`, `TIER_0_NETWORK_ONLY`) and display each device's verified tier prominently in the Moderator Portal so there is never a false sense of security.

| Platform | Tier / Mechanism | What It Enforces | Realistic OS Ceiling (What Can Still Bypass It) | Detection & Recovery |
| --- | --- | --- | --- | --- |
| **iOS / iPadOS** | **Tier 2 — Supervised MDM** (Apple Configurator 2 / ADE + self-hosted MDM) | Signed MDM profile with `PayloadRemovalDisallowed = true`; mandatory **`NEFilterDataProvider`** + **`NEDNSProxyProvider`** (or Always-On VPN `OnDemandEnabled`); disables iCloud Private Relay (`allowCloudPrivateRelay = false`); blocks app removal (`allowAppRemoval = false`), VPN creation (`allowVPNCreation = false`), and date/time edits (`forceAutomaticDateAndTime = true`). | Only DFU/factory wipe or physical device replacement. | Wipe stops signed heartbeats (`CRITICAL_DEADMAN`) and breaks MDM check-in + device key attestation. |
| **iOS / iPadOS** | **Tier 1 — Non-Supervised** (`FamilyControls` / `ManagedSettings` / `DeviceActivity` + local `NEPacketTunnelProvider`) | Shields blocked apps/categories, applies `webContent.blockedByFilter`, blocks app removal while authorized, filters DNS/SNI via local packet tunnel. *(Note: Apple restricts `NEFilterDataProvider` and `NEDNSProxyProvider` to supervised devices only.)* | User can revoke Screen Time authorization (unless protected by Moderator-held Screen Time passcode / Family Sharing child role) or toggle off the local VPN in Settings. | Revoking tunnel or Screen Time immediately fires `VPN_LOCKDOWN_REVOKED` / stops heartbeats -> Moderator alert within minutes. |
| **Android** | **Tier 2 — Device Owner (DO)** (QR provisioning on reset or one-time `adb shell dpm set-device-owner`) | `setAlwaysOnVpnPackage(..., lockdownEnabled = true)` ("Block connections without VPN") routing through our Rust-backed `VpnService`; `DISALLOW_CONFIG_PRIVATE_DNS` (locks Private DNS); `setUninstallBlocked` + `DISALLOW_INSTALL_UNKNOWN_SOURCES_GLOBALLY`; `DISALLOW_SAFE_BOOT`; `DISALLOW_DEBUGGING_FEATURES` (locks ADB); `DISALLOW_CONFIG_VPN`; `DISALLOW_CONFIG_DATE_TIME`; `DISALLOW_ADD_USER` (blocks unmanaged work/guest profiles). Optional `AccessibilityService` + `UsageStatsManager` for app curfews and in-app browser checks. | Only hardware recovery factory reset (if `DISALLOW_FACTORY_RESET` is not set or via bootloader unlock). | Factory reset invalidates StrongBox/Keystore key and triggers `CRITICAL_DEADMAN` missed-heartbeat alert. |
| **Android** | **Tier 1 — Standard (Non-DO)** (`VpnService` + `AccessibilityService` watchdog) | Local VPN DNS/SNI filtering + settings-screen guard + app curfew overlay. | User can enter Safe Mode, force-stop via ADB, or disable Accessibility/VPN in Settings. | Watchdog & dead-man's-switch emit `ACCESSIBILITY_REVOKED` / `SAFE_MODE_BOOT` / `VPN_LOCKDOWN_REVOKED`. |
| **macOS** | **Tier 2 — Standard User + NetExt + MDM** | Protected User runs a **Standard (non-admin)** macOS account; Moderator holds Admin password (+ FileVault recovery key). Thin Swift Network System Extension (`NEFilterDataProvider` + `NEDNSProxyProvider`) locked by MDM (`com.apple.system-extension-policy`, `AllowUserOverrides = false`, `PayloadRemovalDisallowed = true`). Root `LaunchDaemon` Rust watchdog monitors extension, blocks unauthorized browsers/apps, disables iCloud Private Relay, locks Date & Time. | If user has local `sudo`/Admin, they can unload extensions/daemons. With Standard User + MDM + Apple Silicon Recovery Lock, bypass requires full OS erase. | Any daemon kill/restart, extension disable, or profile tamper fires immediate alert; erase triggers `CRITICAL_DEADMAN`. |
| **Windows** | **Tier 2 — Standard User + WFP Service** | Protected User runs a **Standard Windows User**; Moderator holds Admin/UAC password (+ BitLocker key). Rust Windows Service (`LOCAL SYSTEM`) installs persistent boot-time **Windows Filtering Platform (WFP)** rules (`FWPM_LAYER_ALE_AUTH_CONNECT_V4/V6`, `FWPM_LAYER_OUTBOUND_TRANSPORT_V4/V6`) blocking outbound DNS/DoT/known-DoH/unauthorized VPNs except from our service SID, forcing DNS/SNI inspection. Service DACL denies stop/delete to non-SYSTEM; Group Policy/Registry locks Chrome/Edge/Firefox DoH off (`DnsOverHttpsMode = off`). | Without paid Microsoft ELAM/WHQL signing, PPL (Protected Process Light) is unavailable to self-hosted FOSS builds; therefore **local Admin users can bypass** via driver/service tampering. Standard-user separation is mandatory for Tier 2. | Service recovery auto-restarts + emits `DAEMON_KILLED_RESTARTED`; WFP filter-change subscription (`FwpmFilterSubscribeChanges0`) immediately re-applies rules and fires `FIREWALL_RULE_TAMPER`. |
| **Linux** | **Tier 2 — Non-`sudo` User + `nftables`/eBPF + systemd** | Protected User is a **non-`sudo` standard user**; Moderator holds `root` (+ optional LUKS/GRUB/BIOS password). Root Rust daemon manages an exclusive `nftables` table (`inet vigil`) blocking direct UDP/TCP 53, 853, known DoH IPs, and unauthorized VPNs for all UIDs except `_vigil`; redirects DNS to local Rust resolver and TCP/443 SNI via transparent proxy (or optional `cgroup_skb` eBPF). Polkit denies `systemctl`/`nmcli` overrides; `/etc/{chromium,firefox}/policies/` disable browser DoH. | Local `root` or unencrypted boot-from-USB can bypass. Mitigated via non-`sudo` daily user + LUKS + BIOS/Secure Boot password. | Netlink watcher detects any `nftables` modification, re-applies atomically, and emits `FIREWALL_RULE_TAMPER`; live USB stops heartbeats (`CRITICAL_DEADMAN`). |
| **Optional Network Layer** | **Tier 0 / Defense-in-Depth** (Self-Hosted DoH/DoT/WireGuard DNS Gateway) | Router-level or always-on WireGuard DNS filtering for home networks, IoT, smart TVs, and roaming backup. | Bypassable on cellular/external Wi-Fi unless paired with on-device Always-On VPN/MDM. | Independent witness: control plane detects if a home device stops querying the gateway while heartbeating elsewhere. |

---

## 3. Policy Engine, Filtering Pipeline & Optional Local AI

### 3.1 Four-Layer Filtering Pipeline (No Default TLS MITM)

We deliberately avoid installing a custom global TLS MITM root CA by default because decrypting banking, health, and certificate-pinned apps degrades device security and breaks modern mobile ecosystems. Instead, `vigil-core` enforces a **four-layer defense-in-depth pipeline**:

1. **Layer 1 — DNS Filtering, CNAME Unwrapping & SafeSearch Rewriting:**
   - All system DNS queries route through the local `vigil-core` DNS resolver.
   - Evaluates exact domains, wildcard suffixes (compiled into a compact reverse-label radix/FST table), regex rules, and category blocklists in `< 1 ms`.
   - **CNAME Cloaking Defense:** Resolves upstream answers and checks every CNAME hop against blocklists before returning to the caller.
   - **SafeSearch / Restricted Mode Rewriting:** Transparently rewrites DNS responses for search/video engines to their strict endpoints when enabled by policy (`google.* -> forcesafesearch.google.com`, `youtube.com / m.youtube.com -> restrict.youtube.com` or `restrictmoderate.youtube.com`, `bing.com -> strict.bing.com`, `duckduckgo.com -> safe.duckduckgo.com`).
   - **ECH (Encrypted Client Hello) Handling:** Strips `ech` parameters from `HTTPS` (Type 65) and `SVCB` (Type 64) DNS records for monitored domains so browsers cleanly negotiate standard TLS 1.3 with visible SNI rather than bypassing Layer 2 inspection.
2. **Layer 2 — Transport, TLS SNI, QUIC & IP Filtering:**
   - Inspects outbound TCP/443 TLS `ClientHello` SNI and UDP/443 QUIC Initial SNI without terminating TLS.
   - Policy option `block_quic_for_monitored` (default: enabled for browsers/unknown UDP 443) forces graceful HTTP/3 -> HTTP/2 TCP fallback on platforms where QUIC Initial reassembly is restricted, guaranteeing reliable SNI enforcement.
   - Blocks raw-IP HTTP/HTTPS connections to adult/proxy CIDRs and known bypass ASNs.
3. **Layer 3 — Application, Schedule/Curfew & URL/Keyword Rules:**
   - Enforces per-app allow/deny lists (bundle ID on Apple, package name on Android, signed binary path/hash + UID on desktop) and time-of-day schedules/curfews (evaluated strictly against `trusted_now` monotonic-anchored time).
   - Optional browser **TypeScript WebExtension** (enforced via managed browser policy on desktop, or OS content filter where supported) evaluates URL paths, search query keywords (e.g., blocking explicit search terms on Reddit/YouTube/image hosts), and DOM safe-mode selectors—without requiring TLS MITM.
4. **Layer 4 — Anti-Bypass Rule Group (On by Default):**
   - Blocks outbound DNS (UDP/TCP 53), DoT (TCP 853), known DoH resolver IPs/SNIs (Cloudflare, Google, Quad9, NextDNS, AdGuard, Mullvad, Mozilla TRR), iCloud Private Relay (`mask.icloud.com`, `mask-h2.icloud.com`), Tor directory authorities/bridges, and common VPN protocols/ports (`WireGuard`, `OpenVPN`, `IKEv2/IPsec`) **except** explicitly Moderator-allowlisted work/personal VPN endpoints (`allowed_vpn_endpoints`).

### 3.2 Policy Inheritance & Conflict Resolution

Policies are declarative, versioned, and resolved hierarchically on the server (with the compiled effective bundle signed by the Moderator so devices verify a single authoritative artifact):

```text
1. Server/Org Defaults          (lowest precedence)
2. Profile / Template Policy    (e.g., "strict-adult-recovery", "family-teen")
3. User Policy                  (per-user customizations)
4. Device Override              (e.g., allow developer localhost/work VPN on laptop only)
5. Active Signed UnlockGrants   (highest precedence, strictly time-bounded & scoped)
```

- **Precedence Rules:**
  - Within layers 1–4, explicit `deny` overrides `allow` at the same layer; a more specific layer (e.g., User Policy) can explicitly override an inherited rule only when authored and signed by the Moderator.
  - Layer 5 (`UnlockGrant`) applies locally on top of the active signed policy without requiring a full policy republication; once `trusted_now > expires_at`, the grant immediately ceases to match.
- **Compact Compiled Runtime Artifact:**
  - Large domain lists (100k–500k domains) are compiled into a deterministic, memory-mappable binary FST/radix artifact (`lists.blk`, signed via SHA-256 hash inside the policy bundle) so mobile network extensions stay safely under Apple's tight **15 MB–50 MB `NEPacketTunnelProvider`/`NEFilterDataProvider` RAM cap**.

### 3.3 Optional On-Device Local AI Classification (Victory Shield–Style, Privacy-First)

Enabled **only by explicit Moderator + User opt-in** (Phase 4) and compiled behind the `vigil-ai` feature flag.

- **Execution Model:** Runs **100% locally on-device** using a lightweight quantized INT8 vision model (e.g., MobileNetV3/TinyViT NSFW classifier, ~6–15 MB) and optional tiny keyword/text classifier via ONNX Runtime / Tract / CoreML / NNAPI delegates.
- **Hard Privacy & Legal Safeguards (Non-Negotiable):**
  1. **Zero Raw Media Persistence or Upload:** Captured frames exist **only in volatile RAM** for the duration of inference (< 150 ms) and are immediately zeroized (`zeroize` crate) after scoring. Raw screenshots are **never written to disk** and **never transmitted** to the self-hosted server or any third party.
  2. **Metadata-Only Alerts (Permanent Guarantee):** Accountability events emit strictly structured metadata (`timestamp`, `app_id`, `domain_if_known`, `classification_label`, `confidence_score`, `sustained_frames`, `action_taken`). Both raw screenshots and blurred/redacted image thumbnails are **permanently excluded** (zero image bytes ever persisted or transmitted, even opt-in), eliminating privacy violations and legal/CSAM liabilities.
  3. **Mandatory Sensitive-App Exclusion List:** Hardcoded baseline + policy-extensible exclusions that **never** trigger screen capture: password managers (1Password, Bitwarden, KeePassXC, Apple Passwords), banking/finance apps, healthcare/medical apps, OS lock screens, and any window/surface flagged secure by the OS (`FLAG_SECURE` on Android, `NSWindowSharingNone` / secure text entry on macOS/iOS).
  4. **False-Positive & Resource Budgeting:**
     - Only samples when screen is awake and foreground app is in a monitored category (browsers, social media, messaging, video) at adaptive intervals (default: every 5s or on scroll/navigation change).
     - Automatically throttles/pauses under low battery (< 15%) or thermal throttling (reporting `AI_PAUSED_BATTERY` metadata rather than silently failing).
     - Requires **sustained high-confidence classification** across `N` consecutive samples (default: `confidence >= 0.88` for `2` consecutive frames) before triggering a local friction shield / temporary domain block / metadata alert.

---

## 4. Data Model, Protocol & API Contracts

### 4.1 Canonical Signed Policy Bundle Schema

Moderators author policies in human-readable TOML (or via the Web UI). Before signing, the server/CLI normalizes the policy into **RFC 8785 Canonical JSON (JCS)** and wraps it in a signed envelope:

```json
{
  "schema_version": 1,
  "policy_id": "pol_01JXYZ9A8B7C6D5E4F3G2H1J0K",
  "policy_version": 42,
  "user_id": "usr_01JXYZ...",
  "device_id": "dev_01JXYZ...",
  "issued_at": 1797532800,
  "not_before": 1797532800,
  "expires_at": 1800124800,
  "enforcement": {
    "min_protection_tier": "TIER_2_HARDENED",
    "heartbeat_interval_sec": 900,
    "heartbeat_grace_sec": 14400,
    "fail_closed_on_clock_tamper": true,
    "block_quic_for_monitored": true,
    "strip_ech_records": true
  },
  "anti_bypass": {
    "block_third_party_dns": true,
    "block_doh_endpoints": true,
    "block_icloud_private_relay": true,
    "block_unauthorized_vpn": true,
    "allowed_vpn_endpoints": ["vpn.company.example:51820"]
  },
  "safesearch": {
    "google": "strict",
    "youtube": "moderate",
    "bing": "strict",
    "duckduckgo": "strict"
  },
  "categories": {
    "deny": ["adult", "explicit-video", "proxy-bypass", "gambling"],
    "list_bundle_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  },
  "domains": {
    "allow": ["github.com", "docs.rs", "localhost"],
    "deny": ["example-adult.test", "*.explicit-mirror.test"]
  },
  "apps": {
    "deny": ["com.example.torbrowser", "org.mozilla.focus"],
    "schedules": [
      {
        "id": "night-curfew",
        "apps": ["category:browsers", "category:social"],
        "days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
        "block_start_local": "22:30",
        "block_end_local": "06:30",
        "timezone": "America/Los_Angeles"
      }
    ]
  },
  "keywords": {
    "url_path_deny": ["/r/nsfw", "/adult/"],
    "search_query_deny_lists": ["cc0-explicit-terms-v1"]
  },
  "local_ai": {
    "enabled": false,
    "mode": "metadata_only",
    "confidence_threshold": 0.88,
    "consecutive_frames": 2,
    "sample_interval_ms": 5000,
    "monitored_app_categories": ["browsers", "social"],
    "extra_excluded_apps": ["com.mybank.app"]
  }
}
```

**Signed Envelope:**

```json
{
  "payload_jcs": "<canonical-json-string-or-base64url>",
  "moderator_key_id": "modkey_01JXYZ...",
  "signature_ed25519": "<base64url-64-byte-signature>"
}
```

Domain separation prefix signed by `mod_sign_sk`: `"exokomodo-vigil:policy:v1\n" || SHA256(payload_jcs)`.

### 4.2 Signed `UnlockGrant` Schema

```json
{
  "grant_id": "grt_01JXYZ...",
  "device_id": "dev_01JXYZ...",
  "issued_by_moderator_id": "mod_01JXYZ...",
  "scope": {
    "type": "allow_domain",
    "value": "blocked-docs.example.com"
  },
  "reason": "Needed for work debugging",
  "not_before": 1797532800,
  "expires_at": 1797536400,
  "single_use": false,
  "moderator_key_id": "modkey_01JXYZ...",
  "signature_ed25519": "<base64url-signature>"
}
```

Supported `scope.type` values: `allow_domain`, `allow_app`, `captive_portal_bypass`, `pause_filtering`, `travel_window`, `unenroll`. Domain separation prefix: `"exokomodo-vigil:grant:v1\n" || SHA256(payload_jcs)`.

### 4.3 Signed Heartbeat & Tamper Telemetry Event Schema

```json
{
  "device_id": "dev_01JXYZ...",
  "seq": 1048,
  "device_unix_ts": 1797533700,
  "monotonic_uptime_sec": 86412,
  "active_policy_version": 42,
  "active_policy_sha256": "<hex>",
  "platform": "android",
  "os_version": "15",
  "client_version": "0.1.0",
  "protection_tier": "TIER_2_HARDENED",
  "health_flags": {
    "dns_proxy_active": true,
    "network_filter_active": true,
    "device_owner_or_mdm_active": true,
    "clock_verified": true,
    "local_ai_state": "disabled"
  },
  "counters_since_last": {
    "dns_queries_total": 412,
    "dns_blocked": 14,
    "sni_blocked": 2,
    "bypass_attempts_blocked": 0
  },
  "events": [
    {
      "event_id": "evt_01JXYZ...",
      "ts": 1797533620,
      "severity": "HIGH_TAMPER",
      "kind": "BYPASS_DOH_ATTEMPT",
      "metadata": {
        "target_ip": "1.1.1.1",
        "target_port": 443,
        "app_id": "com.example.browser"
      }
    }
  ],
  "signature_ed25519": "<base64url-device-signature>"
}
```

Server responds with:

```json
{
  "server_unix_ts": 1797533701,
  "latest_policy_version": 42,
  "pending_grant_ids": [],
  "server_time_sig_ed25519": "<base64url-server-signature>"
}
```

### 4.4 Control-Plane Relational Database Schema (SQLite Default / PostgreSQL Compatible)

```sql
CREATE TABLE moderators (
    id              TEXT PRIMARY KEY,
    email           TEXT UNIQUE NOT NULL,
    display_name    TEXT NOT NULL,
    password_hash   TEXT NOT NULL,          -- Argon2id (or Passkey/WebAuthn credential table)
    signing_pk_b64  TEXT NOT NULL,          -- Ed25519 public key pinned on user devices
    signing_key_id  TEXT UNIQUE NOT NULL,
    created_at      INTEGER NOT NULL
);

CREATE TABLE users (
    id              TEXT PRIMARY KEY,
    display_name    TEXT NOT NULL,
    email           TEXT UNIQUE,
    status          TEXT NOT NULL DEFAULT 'active', -- active | paused | archived
    created_at      INTEGER NOT NULL
);

-- Pre-provisioned in v1 schema: MVP UI exposes 1:1 primary assignments while unlocking backup moderators and Phase 4 2-of-2 quorum rules without schema migration.
CREATE TABLE moderator_assignments (
    moderator_id    TEXT NOT NULL REFERENCES moderators(id),
    user_id         TEXT NOT NULL REFERENCES users(id),
    role            TEXT NOT NULL DEFAULT 'primary', -- primary | backup | viewer
    created_at      INTEGER NOT NULL,
    PRIMARY KEY (moderator_id, user_id)
);

CREATE TABLE enrollment_tokens (
    token_hash      TEXT PRIMARY KEY,       -- SHA-256 of single-use enrollment token
    user_id         TEXT NOT NULL REFERENCES users(id),
    moderator_id    TEXT NOT NULL REFERENCES moderators(id),
    expected_tier   TEXT NOT NULL,
    expires_at      INTEGER NOT NULL,
    consumed_at     INTEGER
);

CREATE TABLE devices (
    id                      TEXT PRIMARY KEY,
    user_id                 TEXT NOT NULL REFERENCES users(id),
    name                    TEXT NOT NULL,
    platform                TEXT NOT NULL,  -- ios | android | macos | windows | linux
    device_pk_b64           TEXT NOT NULL,  -- Ed25519 device identity public key
    offline_secret_enc      BLOB NOT NULL,  -- K_offline encrypted to moderator's key
    protection_tier         TEXT NOT NULL,
    last_heartbeat_at       INTEGER,
    last_heartbeat_seq      INTEGER NOT NULL DEFAULT 0,
    heartbeat_grace_sec     INTEGER NOT NULL DEFAULT 14400,
    deadman_state           TEXT NOT NULL DEFAULT 'healthy', -- healthy | degraded | travel | missing | unenrolled
    active_policy_version   INTEGER NOT NULL DEFAULT 0,
    enrolled_at             INTEGER NOT NULL,
    unenrolled_at           INTEGER
);

CREATE TABLE policy_versions (
    id              TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL REFERENCES users(id),
    device_id       TEXT REFERENCES devices(id), -- NULL = applies to all user devices
    version         INTEGER NOT NULL,
    payload_jcs     TEXT NOT NULL,
    payload_sha256  TEXT NOT NULL,
    moderator_key_id TEXT NOT NULL,
    signature_b64   TEXT NOT NULL,
    created_at      INTEGER NOT NULL,
    UNIQUE(user_id, device_id, version)
);

CREATE TABLE unlock_grants (
    id              TEXT PRIMARY KEY,
    device_id       TEXT NOT NULL REFERENCES devices(id),
    moderator_id    TEXT NOT NULL REFERENCES moderators(id),
    scope_json      TEXT NOT NULL,
    reason          TEXT NOT NULL,
    not_before      INTEGER NOT NULL,
    expires_at      INTEGER NOT NULL,
    signature_b64   TEXT NOT NULL,
    revoked_at      INTEGER,
    created_at      INTEGER NOT NULL
);

CREATE TABLE access_requests (
    id              TEXT PRIMARY KEY,
    device_id       TEXT NOT NULL REFERENCES devices(id),
    user_id         TEXT NOT NULL REFERENCES users(id),
    requested_scope TEXT NOT NULL,
    requested_ttl_s INTEGER NOT NULL,
    user_reason     TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending', -- pending | approved | denied | expired
    resolved_by     TEXT REFERENCES moderators(id),
    grant_id        TEXT REFERENCES unlock_grants(id),
    created_at      INTEGER NOT NULL,
    resolved_at     INTEGER
);

CREATE TABLE telemetry_events (
    id              TEXT PRIMARY KEY,
    device_id       TEXT NOT NULL REFERENCES devices(id),
    seq             INTEGER NOT NULL,
    event_ts        INTEGER NOT NULL,
    received_at     INTEGER NOT NULL,
    severity        TEXT NOT NULL,          -- INFO | WARN | HIGH_TAMPER | CRITICAL_DEADMAN
    kind            TEXT NOT NULL,
    metadata_json   TEXT NOT NULL
);

CREATE TABLE alert_channels (
    id              TEXT PRIMARY KEY,
    moderator_id    TEXT NOT NULL REFERENCES moderators(id),
    kind            TEXT NOT NULL,          -- email | webhook | ntfy | matrix | signal
    config_enc      BLOB NOT NULL,          -- Encrypted endpoint/credentials
    min_severity    TEXT NOT NULL DEFAULT 'WARN',
    digest_mode     TEXT NOT NULL DEFAULT 'instant', -- instant | daily | weekly
    enabled         INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE audit_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_type      TEXT NOT NULL,          -- moderator | user | device | system
    actor_id        TEXT NOT NULL,
    action          TEXT NOT NULL,
    target_id       TEXT,
    details_json    TEXT NOT NULL,
    created_at      INTEGER NOT NULL
);
```

### 4.5 HTTP / REST API Contract

All endpoints require HTTPS (TLS 1.3 recommended). Device endpoints authenticate via `X-Device-Id` + Ed25519 request signature (`X-Device-Signature` over `METHOD || PATH || TIMESTAMP || SHA256(BODY)`). Moderator endpoints authenticate via HTTP-only session cookie (Argon2id + optional Passkey/WebAuthn) or scoped API token.

| Group | Method & Path | Auth | Purpose |
| --- | --- | --- | --- |
| **Enrollment** | `POST /api/v1/enroll/start` | Moderator | Generates single-use enrollment QR/token for a user & expected tier. |
| | `POST /api/v1/enroll/complete` | Enrollment Token | Device submits `device_pk`, platform/tier attestation, X25519 pubkey -> receives pinned `mod_sign_pk`, `device_id`, initial signed policy v1. |
| **Device Sync** | `POST /api/v1/device/heartbeat` | Device Ed25519 | Sends signed heartbeat + telemetry batch; returns signed `server_unix_ts`, `latest_policy_version`, `pending_grant_ids`. |
| | `GET /api/v1/device/policy/latest` | Device Ed25519 | Fetches latest Moderator-signed policy envelope + binary list artifact URL/hash. |
| | `GET /api/v1/device/grants/active` | Device Ed25519 | Fetches active Moderator-signed `UnlockGrant` envelopes for this device. |
| | `POST /api/v1/device/requests` | Device Ed25519 | User submits an access/exception request -> triggers instant notification to Moderator. |
| **Moderator** | `GET /api/v1/mod/dashboard` | Moderator | Lists assigned users, devices, protection tiers, dead-man's-switch state, and recent alerts. |
| | `POST /api/v1/mod/policies` | Moderator | Publishes a new Moderator-signed policy version (validates schema, monotonic version, and signature). |
| | `POST /api/v1/mod/requests/:id/resolve` | Moderator | Approves (attaching Moderator-signed `UnlockGrant`) or denies a pending user request. |
| | `POST /api/v1/mod/devices/:id/offline-code` | Moderator | Computes a challenge-response response code from user-read `CHAL` + chosen `action_code`. |
| | `POST /api/v1/mod/devices/:id/unenroll` | Moderator | Issues a signed `UnenrollGrant` allowing clean teardown of OS locks. |
| | `PUT /api/v1/mod/alerts/channels` | Moderator | Configures email, HMAC webhook, `ntfy`, Matrix, or Signal notification targets. |
| **Optional MDM** | `GET /api/v1/mdm/profile/:device_id` | Moderator / Token | Generates signed `.mobileconfig` (iOS/macOS) locking System Extension, DNS Proxy, Content Filter, and `PayloadRemovalDisallowed`. |

### 4.6 End-to-End Enrollment & Pairing Ceremony

```mermaid
sequenceDiagram
    participant M as Moderator (Web Portal)
    participant S as Self-Hosted Server
    participant D as User Device (Client + Rust Core)

    M->>S: POST /api/v1/enroll/start (user_id, expected_tier)
    S-->>M: QR / Token (server_url, mod_sign_pk, enroll_token, tls_pin)
    Note over M,D: Moderator + User perform OS hardening (e.g., Android DO / iOS Supervision / Desktop Admin handoff)
    M->>D: Scan QR or paste token into client
    D->>D: Generate hardware-backed Ed25519 device key + X25519 key
    D->>S: POST /api/v1/enroll/complete (enroll_token, device_pk, tier_attestation)
    S->>S: Verify token, bind device_pk, derive encrypted K_offline
    S-->>D: device_id + Moderator-signed Policy v1 + signed server_unix_ts
    D->>D: Verify Ed25519 signature against pinned mod_sign_pk
    D->>D: Activate OS enforcement (nftables / WFP / NetExt / VpnService)
    D->>S: POST /api/v1/device/heartbeat (seq=1, health_flags=ALL_OK)
    S-->>M: Notification: "Device enrolled & verified (TIER_2_HARDENED)"
```

**Clean Unenrollment:** Requires either an online Moderator-signed `UnenrollGrant` or an offline challenge-response code with `action_code = 9 (clean_unenroll)`. Upon cryptographic verification, the client cleanly flushes firewall/WFP rules, removes Device Owner / MDM profile locks (or prompts Moderator admin password), records a final `CLEAN_UNENROLL` event, and exits.

---

## 5. Moderator Control Plane, Web UI & Alerting

- **Single-Binary Deployment:** `vigil-server` runs with zero external infrastructure required (`./vigil-server --config /etc/vigil/server.toml`), backed by WAL-mode SQLite (auto-migrated via `sqlx`) or PostgreSQL for larger church/community/family deployments.
- **TypeScript Web Admin Portal:**
  - Embedded inside `vigil-server` via `rust-embed`; zero runtime Node.js requirement in production.
  - **Moderator Console:** Device health matrix with color-coded protection tiers (`TIER_2_HARDENED` vs `TIER_1_STANDARD`), visual rule editor with TOML preview & diff, one-click access request approval (15m / 1h / 24h / permanent allowlist), offline challenge-response calculator, and filterable audit/tamper timeline.
  - **Transparent User Portal:** Users can view their own active rules, schedules, and accountability summary (no hidden spyware behavior), submit structured exception requests, and initiate offline challenge codes.
- **Pluggable Alert Channels:**
  - **SMTP Email:** Direct TLS/STARTTLS delivery for instant tamper alerts or daily/weekly digests.
  - **Signed Webhooks:** HTTP POST with `X-Vigil-Signature: sha256=<hmac>` for custom automations.
  - **`ntfy`:** First-class support for self-hosted or `ntfy.sh` instant mobile push notifications with priority mapping (`CRITICAL_DEADMAN` -> priority 5).
  - **Matrix:** Sends formatted alerts to a dedicated private Moderator room via Matrix Client-Server API.
  - **Signal:** Dispatches via self-hosted `signal-cli-rest-api` adapter.

---

## 6. Phased Rollout Plan (MVP to Full Cross-Platform)

| Phase | Milestone & Scope | Exit Criteria |
| --- | --- | --- |
| **Phase 0: Foundation** | Scaffold new repo from `exokomodo/templates/rust/` + `typescript/` + `python/`; add `MIT-0` (`Copyright 2026 ExoKomodo`), `CC0-1.0` `data/`/`docs/`, `.github/CODEOWNERS` (`* @exokomodo/admins`), register in `workspace.toml`. Build `vigil-core` (canonical policy AST, FST domain matcher, Ed25519 signing/verification, anti-rollback, offline challenge-response, DNS/SNI/ECH parser) and `vigilctl`. | `cargo test` passes 100% of unit & property tests; `ws.py validate` passes on the new repo. |
| **Phase 1: MVP (Control Plane + Linux)** | Build `vigil-server` (SQLite, REST API, dead-man's-switch scheduler, `ntfy`/email/webhook notifiers), embedded TypeScript Admin Portal, and `vigil-daemon` for **Linux** (`nftables` + local DNS/SNI proxy + systemd hardening + non-`sudo` setup guide + managed browser DoH policies). | End-to-end enrollment, policy push, SafeSearch/category blocking, offline unlock, tamper alert on `nftables` flush, and missed-heartbeat alert verified in automated integration tests. |
| **Phase 2: Desktop Parity (macOS & Windows)** | **macOS:** Thin Swift Network System Extension (`NEFilterDataProvider` + `NEDNSProxyProvider`) linked to `vigil-core` + Rust `LaunchDaemon` watchdog + `.mobileconfig` generator + Standard-User & personal Apple Developer self-signing guides (community-notarized distribution deferred). **Windows:** Rust `LOCAL SYSTEM` service installing boot-time WFP filters + Service DACL hardening + Chrome/Edge/Firefox registry policies. Optional desktop browser WebExtension for URL-path/keyword rules. | Both macOS and Windows pass the full platform adversarial tamper matrix (Section 7.2) under Standard-User accounts. |
| **Phase 3: Mobile (Android DO & iOS Tier 1/2)** | **Android:** Thin Kotlin `DeviceAdminReceiver` (Device Owner QR & ADB provisioning) + Always-On Lockdown `VpnService` backed by `vigil-core` via UniFFI + Private DNS/Safe-Mode/uninstall locks + optional Accessibility guard. **iOS/iPadOS:** Thin Swift app with Tier 1 (`FamilyControls` + `ManagedSettings` + local `NEPacketTunnelProvider`) and Tier 2 (built-in lightweight Supervised MDM module in `vigil-server` + `NEFilterDataProvider` + `NEDNSProxyProvider`, Private Relay & removal lock), targeting reproducible builds and personal Apple Developer self-signing first (TestFlight/App Store evaluated later). | Mobile clients stay under OS extension memory limits (< 20 MB on iOS NetExt), enforce blocklists + anti-bypass, and pass tamper/offline-unlock tests on physical Android & iOS test devices. |
| **Phase 4: Defense-in-Depth & Optional Local AI** | Self-hosted DoH/DoT/WireGuard DNS gateway module; optional feature-gated `vigil-ai` on-device quantized vision/text classifier (strictly metadata-only alerts + mandatory sensitive-app exclusions + battery/thermal budgeting); Matrix & Signal alert adapters; multi-moderator quorum/backup moderator workflows. | Gateway operates standalone on router/VPS; local AI verifies zero disk/network media persistence, respects `FLAG_SECURE`/banking exclusions, and keeps mobile battery overhead < 3%/day. |

---

## 7. Verification & Tamper-Testing Plan

### 7.1 Unit, Property & Integration Tests

- **Rust Core (`vigil-core`):**
  - Canonical JCS serialization round-trips and Ed25519 signature verification (valid, tampered byte, wrong moderator key, expired policy, monotonic downgrade rejected).
  - Policy inheritance & conflict resolution (property-based tests via `proptest` verifying `UnlockGrant` expiration, `deny`-overrides-`allow`, and CNAME unwrapping).
  - DNS wire parser, SafeSearch rewriting, `HTTPS`/`SVCB` ECH stripping, TLS `ClientHello` SNI extraction, and QUIC Initial SNI parsing across fragmented/malformed packets.
  - Offline challenge-response: deterministic vector tests, replay rejection (`challenge_counter` reuse fails), rate-limit lockout verification.
  - Clock-tamper state machine: backwards wall-clock jumps and forward jumps past `UnlockGrant.expires_at` fail closed and emit `CLOCK_TAMPER`.
- **Control Plane Integration (`tools/` Python + Rust harness):**
  - Ephemeral `vigil-server` + SQLite spinning up full enrollment -> policy v1 -> heartbeat sequence -> simulated bypass alert -> access request -> moderator approval -> grant delivery -> dead-man's-switch expiry (using accelerated clock injection) -> clean unenroll.

### 7.2 Per-Platform Adversarial Tamper Verification Matrix

Before marking any platform tier production-ready, it must pass the following red-team verification checklist (executed as the **Protected User**, never as Moderator):

| Attack Vector | Expected Enforcement & Telemetry Result | Platforms |
| --- | --- | --- |
| **Direct DNS override** (`dig @1.1.1.1 blocked.test`, static network DNS edit) | Packet dropped by `nftables`/WFP/`VpnService`/`NEDNSProxyProvider`; `BYPASS_DOH_ATTEMPT` / direct-DNS alert logged. | All |
| **Browser DoH / ECH / QUIC bypass** (Chrome/Firefox DoH enabled, HTTP/3 to blocked adult domain) | Browser DoH disabled by policy; third-party DoH IPs blocked; ECH stripped; QUIC blocked/inspected; domain blocked. | All |
| **Unauthorized VPN / Tor install or activation** (Mullvad/Proton/WireGuard/Orbot) | VPN creation blocked (MDM/DO) or handshake/ports blocked by anti-bypass firewall; `BYPASS_VPN_ATTEMPT` alert sent. | All |
| **Process kill / daemon stop** (`kill -9`, Task Manager, `systemctl stop`, Force Stop) | Denied by OS permissions / Service DACL / DO lock; if killed via crash, watchdog restarts within 5s and emits `DAEMON_KILLED_RESTARTED`. | Linux, Windows, macOS, Android |
| **Firewall / profile / extension removal** (`nft flush`, WFP edit, remove MDM profile, disable NetExt/VPN) | Blocked by permissions/NonRemoval; any unauthorized change is atomically re-applied or immediately fires `FIREWALL_RULE_TAMPER` / `MDM_PROFILE_REMOVED` / `VPN_LOCKDOWN_REVOKED`. | All |
| **System clock manipulation** (set date +7 days or -1 day to defeat curfew or extend grant) | Blocked by MDM/DO/Standard-User where supported; if altered in BIOS/offline, monotonic drift detector triggers `CLOCK_TAMPER` and fails closed. | All |
| **Policy downgrade / replay** (replace local cached policy file with older valid signed v1) | Rejected by monotonic `last_applied_policy_version` check; emits `POLICY_ROLLBACK_ATTEMPT`. | All |
| **Safe Mode / Secondary User / Guest Profile** | Blocked on Android DO (`DISALLOW_SAFE_BOOT`, `DISALLOW_ADD_USER`); if reached on lower tier, triggers `SAFE_MODE_BOOT` or `CRITICAL_DEADMAN`. | Android, Desktop |
| **Total network severance / OS wipe** (airplane mode > grace window or factory reset) | Server dead-man's-switch transitions device to `missing` after `heartbeat_grace_sec` and fires `CRITICAL_DEADMAN` alert to Moderator. | All |
| **Local AI privacy check (Phase 4)** (open password manager / banking app / `FLAG_SECURE` activity) | Frame capture skipped completely; packet capture confirms zero image/pixel bytes ever leave the device or touch disk. | All (Phase 4) |

### 7.3 Execution Tracking (Target Repository Issues)

Once this design is accepted:
1. Create `exokomodo/vigil` from `exokomodo/templates`, configure `MIT-0` / `CC0-1.0` / `@exokomodo/admins`, and register it in `exokomodo/workspace/workspace.toml` via `python3 scripts/ws.py add vigil --sync`.
2. File scoped milestone issues on `exokomodo/vigil`'s GitHub issue board corresponding to **Phases 0–4**, each linking back to [Proposal 0001](../proposals/0001-vigil.md) and this design document.
