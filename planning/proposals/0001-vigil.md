# Proposal 0001: Vigil — Public-Domain, Self-Hostable Accountability & Content Blocker

- **Status:** Draft
- **Target Form:** Web App + Native Desktop App + Mobile Clients + Infrastructure
- **Affected Repos:** `exokomodo/vigil` (new repository), `exokomodo/workspace` (planning & `workspace.toml` registration), `exokomodo/templates` (Rust/TypeScript/Python scaffolding)
- **Related Issues:** (to be filed on `exokomodo/vigil` once this proposal and [Design 0001](../designs/0001-vigil.md) are accepted)

## Problem & SaaS / Tool Replaced

Proprietary accountability and adult-content blocking tools—most notably **Covenant Eyes** (and its **Victory Shield** / Victory app ecosystem), **Canopy**, **Accountable2You**, **Qustodio**, and **Bark**—suffer from fundamental structural flaws for individuals, families, and small communities who want reliable protection against pornography and compulsive browsing:

1. **Recurring SaaS Subscription & Vendor Lock-In:** Users pay ongoing per-person/per-device fees to a closed-source vendor that controls policy capabilities, retention, and platform support.
2. **Invasive Cloud Telemetry & Privacy/Legal Exposure:** Traditional accountability tools continuously capture and upload screenshots, browsing histories, and activity streams to third-party servers. Storing or transmitting raw screenshots creates severe privacy hazards (banking, passwords, private messages) and acute legal risk whenever minors or illicit imagery are involved.
3. **Weak Customizability vs. Developer/Power-User Reality:** Existing consumer filters often break legitimate engineering workflows (local servers, dev domains, package registries, work VPNs) while still being trivial for a technically savvy user to bypass via DNS-over-HTTPS (DoH), QUIC, alternate browsers, or local privilege escalation.
4. **Symmetric Self-Lockouts or Trivial Self-Bypass:** Purely local blockers either lock the user out with no safe recovery path or allow the user to click "disable" in a moment of temptation. What is missing is a clean **asymmetric authority model** where the protected user cannot easily bypass protection on impulse, while a trusted **Moderator / Admin** (accountability partner, spouse, or mentor) can effortlessly inspect alerts, grant time-bounded exceptions, update policies, or cleanly unenroll a device.

Vigil replaces these proprietary SaaS offerings with a **public-domain, self-hostable, cross-platform** blocker and accountability suite spanning **iOS, Android, macOS, Windows, and Linux**, plus an optional home/roaming network DNS gateway.

## Goals & Non-Goals

### Goals

- **Asymmetric User vs. Moderator Authority:** Cryptographically separate the protected user (modeled as a motivated self-adversary during moments of temptation) from the Moderator/Admin using Ed25519-signed policies, moderator-held unlock authority, and offline challenge-response break-glass codes.
- **Cross-Platform Coverage with Honest OS Enforcement Tiers:** Support **iOS/iPadOS, Android, macOS, Windows, and Linux** using the strongest native enforcement mechanisms each OS allows (Supervised MDM / FamilyControls on iOS; Device Owner + Always-On Lockdown VPN on Android; Network System Extensions + standard-user separation on macOS; WFP + hardened service on Windows; `nftables`/eBPF + non-`sudo` standard user on Linux), and transparently report each device's actual protection tier to the moderator.
- **Dead-Man's-Switch & Tamper Telemetry:** Detect and alert moderators on missed heartbeats, uninstall attempts, VPN/DoH/QUIC bypass attempts, clock tampering, firewall/profile removal, or Safe Mode boots.
- **Highly Customizable, Layered Policy Engine:** Declarative, versioned, signed policies with inheritance (`defaults -> profile -> user -> device -> temporary grant`) supporting DNS/SNI/IP categories, custom allow/deny lists, app/URL/keyword rules, schedules/curfews, SafeSearch/YouTube Restricted enforcement, and anti-bypass rules.
- **Privacy-First Optional On-Device AI:** Support optional Victory Shield–style local visual/text screening executed **strictly on-device** with zero raw screenshot uploads, metadata-only alerts, and strict exclusion lists for sensitive apps (banking, password managers, healthcare, `FLAG_SECURE` surfaces).
- **Lightweight Self-Hosting:** Single-binary self-hosted control plane with embedded SQLite (PostgreSQL optional), a TypeScript web admin portal, and pluggable alert channels (`email`, webhooks, `ntfy`, `Matrix`, `Signal`).
- **ExoKomodo Approved-Language Stack & Public-Domain Charter:** Build core logic, daemons, CLI, control plane, and web UI strictly in ExoKomodo-approved languages (**Rust**, **TypeScript**, **Python**, and optional **C** where kernel/driver boundaries demand it), keeping OS-mandated mobile/Apple SDK shims (Swift/Kotlin) razor-thin.

### Non-Goals

- **Covert Spyware / Non-Consensual Stalkerware:** Enrollment is explicit, transparent, and requires informed consent (or legitimate parental guardianship on supervised family devices). The protected user can view active rules and see what telemetry is reported.
- **Global TLS MITM Root CA Injection by Default:** We will not install a custom root CA to decrypt arbitrary HTTPS traffic (banking, health, pinned mobile apps) by default. We rely on DNS + TLS SNI/ECH-stripping + QUIC controls + optional browser extensions + optional local on-device AI instead.
- **Cloud Screenshot Archival:** We will not build a cloud-hosted screenshot archive or transmit raw screenshots to third-party services.
- **Defeating Unenrolled Devices or Nation-State Adversaries:** A user who buys an unenrolled burner phone or wipes and reinstalls an OS physically escapes local enforcement; the system's guarantee is **high-friction circumvention** plus **unmistakable dead-man's-switch visibility** to the moderator.
- **Hosted Commercial SaaS Operation:** ExoKomodo will not monetize or operate a paid multi-tenant SaaS service; all components are self-hostable public-domain artifacts.

## High-Level Approach

1. **Approved-Language Core + Thin OS Shims:**
   - **Rust** (`exokomodo/templates/rust/`): Shared core library (`vigil-core`: canonical policy compiler/evaluator, Ed25519/HKDF/TOTP cryptography, DNS/SNI/QUIC packet & ECH parser, anti-bypass detector, optional ONNX/Tract local AI wrapper), native desktop enforcement daemons (Linux, Windows, macOS watchdog), CLI (`vigilctl`), and the single-binary self-hosted control-plane server (+ optional DoH/DoT DNS gateway and lightweight Apple MDM server).
   - **TypeScript** (`exokomodo/templates/typescript/`): Self-hosted Web Admin Portal (Moderator console + transparent User status/request view) bundled into the server binary, plus an optional browser WebExtension for SafeSearch/URL-path/keyword rules.
   - **Python** (`exokomodo/templates/python/`): Offline blocklist/taxonomy build pipelines and cross-platform end-to-end compliance & tamper test harnesses.
   - **Razor-Thin OS-Mandated Shims:** Where Apple/Android SDKs forbid direct Rust entrypoints, minimal **Swift** (iOS `FamilyControls`/`ManagedSettings`/`NEPacketTunnelProvider`/`NEFilterDataProvider`/`NEDNSProxyProvider` and macOS Network System Extension) and minimal **Kotlin** (Android `DeviceAdminReceiver`/Device Owner + Always-On `VpnService` + optional `AccessibilityService`) wrappers forward raw events/packets to the Rust shared library over UniFFI / C ABI.
2. **Cryptographic Asymmetric Control Plane:**
   - Moderators hold an Ed25519 signing key (`mod_sign_sk`) and pin the public key (`mod_sign_pk`) onto enrolled devices during a guided pairing ceremony.
   - All policy updates, temporary unlock grants, and clean unenroll authorizations require a valid Moderator signature (or an offline challenge-response code derived from a Moderator-held secret when the device lacks connectivity).
   - Devices authenticate heartbeats and tamper telemetry with hardware-backed (where available) per-device Ed25519 keys and monotonic sequence counters.
3. **Phased Delivery:**
   - Start with a fully usable **Phase 1 MVP** (Rust core + self-hosted server + TypeScript web portal + Linux `nftables`/systemd daemon + offline unlock + dead-man's-switch), followed by **Phase 2** (macOS & Windows desktop parity), **Phase 3** (Android Device Owner & iOS Tier 1/Tier 2 Supervised MDM), and **Phase 4** (optional network DoH/WireGuard gateway & optional privacy-first local AI).
4. **Public-Domain Licensing & Governance:**
   - All source code, shims, scripts, and web assets are dedicated under **`MIT-0` (MIT No Attribution)** with `Copyright 2026 ExoKomodo`.
   - All ExoKomodo-authored documentation, planning materials, policy templates, and curated domain/keyword taxonomies are dedicated under **`CC0-1.0`**.
   - Any vendored third-party blocklists or runtime artifacts retain their upstream licenses in explicitly declared `ignored_paths` in `workspace.toml` (or are fetched at runtime rather than vendored).
   - Repository enforces `* @exokomodo/admins` in `.github/CODEOWNERS`, grants `@exokomodo/admins` Admin permission, and is registered in `exokomodo/workspace/workspace.toml` via `python3 scripts/ws.py add vigil --sync`.

See [Design 0001](../designs/0001-vigil.md) for the complete threat model, platform enforcement specifications, data schemas, API contracts, phased rollout, and tamper verification plan.

## Open Questions

1. **Repository Topology:** Should all components (Rust core, server, web UI, desktop agents, mobile shims, and `CC0-1.0` taxonomies) live in a single monorepo for atomic protocol changes, or split `content/taxonomies` into a dedicated `CC0-1.0` data repo? (Design 0001 recommends a single code monorepo with a clearly demarcated `data/` `CC0-1.0` directory or optional companion data repo.)
2. **Apple Signing & Distribution Model:** macOS Network System Extensions and iOS `FamilyControls` / `NEFilterDataProvider` entitlements require an Apple Developer account (and Apple entitlement approval for `FamilyControls` distribution). Should ExoKomodo target self-signing documentation for individuals/families first, or also publish community-signed/notarized binaries?
3. **Local AI Alert Payload Policy:** Design 0001 mandates **metadata-only** alerts (zero raw screenshots) by default for privacy and legal safety. Should blurred/redacted E2EE thumbnails for consenting adult-only profiles be explicitly rejected as a permanent non-goal, or left as an opt-in future consideration?
4. **Control-Plane Scope for Apple MDM:** Should the lightweight Apple MDM server (for Supervised iOS/macOS Tier 2) be compiled directly into the main Rust control-plane binary as an optional module, or integrate with an existing FOSS MDM (e.g., NanoMDM) via webhook/API?
5. **Multi-Moderator & Quorum Policies:** For Phase 4+, should a user support multiple co-moderators (e.g., primary + backup accountability partner, or 2-of-2 quorum for uninstalls) from the initial data schema so migration is seamless? (Design 0001 pre-provisions a join table `moderator_assignments` to support this cleanly.)
