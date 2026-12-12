---
title: Mediane cybersecurity engineering, architecture and validation
document_id: MED-SEC-000
last_reviewed: 2026-12-07
verified_against_commit: 46c6cc3
implementation_status: partial
deployment_status: production (API, VPS, SIEM agent, SOC VM) and prototype (cabin unit, robot car)
validation_scope: repository on 46c6cc3, read-only review of the production VPS on 2026-12-07, SOC evidence export of 2026-12-06, SIEM campaign of 2026-12-06, CI and code-scanning API on 2026-12-07
classification: public-sanitized
---

# MEDIANE — Cybersecurity Engineering, Architecture and Validation

This document is the single entry point to the cybersecurity of Mediane (CabinGuard-ADI). It
describes what is **implemented**, what is **deployed**, what has been **validated** and what is still
**open**, with a reference to the code, configuration, test or observation behind each claim. It
consolidates and re-verifies the detailed pages under `docs/`; when a detail lives elsewhere, the
section links to it instead of repeating it.

| Item | Value |
| --- | --- |
| Verified against | Commit `46c6cc3` (main after PR #13); production runs image `sha-741523d` (PR #12): the later commits change documentation and comments only |
| Production review | Read-only SSH review of the VPS on **2026-12-07 08:34 UTC** |
| SOC review | SOC evidence export `20261206T144355Z` (2026-12-06). The SOC VM was **unreachable** on 2026-12-07 (SSH timeout; agent disconnected since 2026-12-06 21:36 UTC), so no live SOC observation is newer than the export |
| Experimental evidence | SIEM end-to-end campaign of 2026-12-06 (`siem-e2e-2612061040-2612061043`), deployment report of 2026-12-05, CI runs on `741523d` |
| Code scanning | GitHub code-scanning API, 2026-12-07 |
| Audience | Research-paper authors, jury, reviewers, maintainers and AI-assisted code review |

## Evidence classes and status vocabulary

Every statement carries one evidence class, as in the [documentation conventions](reference/documentation-conventions.md):

| Class | Meaning |
| --- | --- |
| **Observed** | Seen on a running system (VPS, SOC export, GitHub API) at the date given |
| **Repository** | Present in code or configuration on `46c6cc3` |
| **CI** | Result of a GitHub Actions run |
| **Historical** | Recorded in a dated report (campaign, deployment) kept outside the repository ([evidence register](evidence/README.md)) |
| **Reported** | Stated by a team member, not independently verified |
| **Gap** | Not evidenced; must not be claimed |

Control status: **Implemented** (in code or configuration), **Deployed** (running in production),
**Validated** (a test or observation shows it works), **Partial**, **Not implemented**. Validation
levels are kept apart: *synthetic* (rule test with sample lines), *laboratory* (production-mode stack
built from the commit) and *production* (real production events reaching the SIEM).

## Table of contents

1. [Executive Summary](#1-executive-summary)
2. [System Context and Security Scope](#2-system-context-and-security-scope)
3. [Cybersecurity Architecture](#3-cybersecurity-architecture)
4. [Protected Assets and Data Classification](#4-protected-assets-and-data-classification)
5. [Threat Modeling and Risk Assessment](#5-threat-modeling-and-risk-assessment)
6. [Automotive and Embedded Cybersecurity](#6-automotive-and-embedded-cybersecurity)
7. [IoT-to-Backend Security](#7-iot-to-backend-security)
8. [Identity and Access Management](#8-identity-and-access-management)
9. [Application and API Security](#9-application-and-api-security)
10. [Web and Mobile Security](#10-web-and-mobile-security)
11. [Database Security](#11-database-security)
12. [Medical Data Protection and Privacy](#12-medical-data-protection-and-privacy)
13. [AI Security and Model Integrity](#13-ai-security-and-model-integrity)
14. [Production Infrastructure Security](#14-production-infrastructure-security)
15. [Tailscale and Network Segmentation](#15-tailscale-and-network-segmentation)
16. [DevSecOps and Software Supply Chain Security](#16-devsecops-and-software-supply-chain-security)
17. [Security Observability](#17-security-observability)
18. [Wazuh SIEM Architecture and Deployment](#18-wazuh-siem-architecture-and-deployment)
19. [Endpoint Security Monitoring](#19-endpoint-security-monitoring)
20. [Application Security Logging](#20-application-security-logging)
21. [Detection Engineering](#21-detection-engineering)
22. [SOC Command Center V2](#22-soc-command-center-v2)
23. [Cyberattack Scenarios and Experimental Validation](#23-cyberattack-scenarios-and-experimental-validation)
24. [Cybersecurity Evaluation Results](#24-cybersecurity-evaluation-results)
25. [Standards, Frameworks and Regulatory References](#25-standards-frameworks-and-regulatory-references)
26. [Security Controls Matrix](#26-security-controls-matrix)
27. [Residual Risks and Security Limitations](#27-residual-risks-and-security-limitations)
28. [Research Paper Integration](#28-research-paper-integration)
29. [Presentation and Jury Defense](#29-presentation-and-jury-defense)
30. [Evidence and Technical References](#30-evidence-and-technical-references)

---

## 1. Executive Summary

**Objectives.** Mediane detects acute driver incapacitation (cardiac arrest, seizure, stroke) and
answers with a minimal-risk manoeuvre and an emergency alert. A system that can stop a vehicle and
that processes health data must (1) accept vehicle commands only from authorised sources, (2) never
let a forged, replayed or delayed detection trigger an emergency, (3) expose the minimum personal data
needed for the response, and (4) make abuse visible to an analyst.

**Protected assets.** Health data (detections, incidents, vitals), location at incident time,
personal data of drivers and their contacts, account credentials and sessions, device and car keys,
vehicle commands, firmware, AI models, the audit trail and security logs, and the deployment
pipeline ([section 4](#4-protected-assets-and-data-classification)).

**Architecture.** Defense in depth across six layers: the in-vehicle link (two versioned ESP32
firmware roles over encrypted ESP-NOW, command whitelist, fail-safe timeouts), signed device-to-cloud
traffic (HMAC-SHA256 over HTTPS with nonces and a ±300 s window), a NestJS API with global guards
(rate limit → CSRF → JWT → roles → account state), a managed PostgreSQL database reached over TLS
`verify-full`, a hardened container host behind Caddy, and an isolated Wazuh SOC reached only through
Tailscale.

**Production deployment.** One Ubuntu 24.04 VPS (2 vCPU, 3.8 GiB) runs Caddy, the API (distroless,
uid 65532, read-only root, all capabilities dropped) and the observability stack; the console runs on
Vercel and the database on Supabase. Images are signed with cosign, attested (SBOM and SLSA
provenance) and deployed by digest after verification (Observed 2026-12-07, Historical 2026-12-05).

**Monitoring.** The API writes one structured `mediane.security/1` JSON line per security fact
(74 actions, 99 reasons); Caddy writes a sanitized access log. A native Wazuh agent ships both files
to a single-node Wazuh 4.14.11 SOC over Tailscale, where 56 custom rules (8 correlation rules) raise
alerts. Prometheus carries 36 alert rules, 11 of them on security and SIEM health.

**Main experimental results** (2026-12-06, synthetic data only):

| Result | Value | Class |
| --- | --- | --- |
| Synthetic rule tests on the deployed rules | **74 / 74 pass** (58 single-line cases + 16 correlation cases) | Observed (SOC export) |
| Laboratory application scenarios | **50 / 50 pass** | Historical |
| Production application scenarios | **14 / 15 pass**; the failure is a test-plan error (rate limit already reached) | Historical |
| Production API events received by the Wazuh manager | **11 / 11**, each with its expected rule | Observed (SOC export) |
| Rules validated end to end on production events | **9** of 56, including correlation rules **100180** (brute force, T1110) and **100186** (scanner) | Observed (SOC export) |
| Canary secrets found in the production logs | **0** | Historical |
| Security events dropped by the API during the campaign | **0** | Historical |
| Log rotation under traffic (laboratory) | API **60 / 60** events, Caddy **60 / 60** lines | Historical |

**Residual risks.** The ESP-NOW keys are in the public firmware sources, so in-vehicle frames can be
forged by anyone in radio range (R-30); the paper's CAN bus, SecOC, MQTT with mutual TLS and signed
updates are **not implemented**; MFA is optional for administrators (R-16); `main` has no branch
protection (R-01); security gates run in audit mode with 217 open code-scanning alerts (R-02); the SOC
is a single workstation VM, and it was observed **disconnected for more than 11 hours** on 2026-12-07
(R-23); two detection gaps were found (scanner path list, unauthenticated invitation enumeration).

### Verified cybersecurity achievements

| Achievement | Evidence | Status |
| --- | --- | --- |
| Signed, replay-protected device and car requests | [`device-signature.ts`](../backend/src/modules/devices/domain/device-signature.ts), e2e tests "rejects replays, tampering, stale clocks and wrong keys alike" | Implemented, deployed, validated (CI; production IoT events detected) |
| Replay and delayed detections can never open an emergency incident | `safety.e2e-spec.ts` "never activates replay or delayed data" | Implemented, validated (CI) |
| Vehicle interface limited to three commands; reset only when parked | [`sensor_ecu.ino`](../firmware/sensor_ecu/sensor_ecu.ino), [`drive_ecu.ino`](../firmware/drive_ecu/drive_ecu.ino) | Implemented; bench results not recorded |
| Signed car commands with 30 s expiry and signed replies | `vehicle.e2e-spec.ts`, [`cloud_link.h`](../firmware/sensor_ecu/cloud_link.h) | Implemented, validated (CI) |
| Argon2id, lockout, refresh rotation with reuse detection, channel binding | `auth.e2e-spec.ts`, `sessions.service.spec.ts` | Implemented, validated (CI + lab) |
| Privacy audit events on 19 sensitive routes, without the data itself | `sensitive-data-access.spec.ts`; lab PRV-01..07 | Implemented, validated (lab) |
| Hardened container runtime | `docker inspect` on 2026-12-07 | Deployed (Observed) |
| Signed images, SBOM, SLSA provenance, digest-pinned deployment | `containers.yml`; `cosign verify` at deployment | Deployed (Historical 2026-12-05) |
| SIEM over a private overlay with no public SOC port | SOC sockets and export | Deployed (Observed 2026-12-06) |
| Brute force and scanner detected by correlation in production | Alerts 100180 and 100186 on 2026-12-06 | Validated end to end |

---

## 2. System Context and Security Scope

### Mission and safety coupling

A cardiac arrest, seizure or stroke can leave a moving vehicle without a driver within seconds.
Mediane confirms the event over time, lets the driver cancel a false alarm, then requests a pull-over
and alerts contacts. Cybersecurity is a precondition of safety here: a forged emergency stops a car
that did not need it, a suppressed emergency leaves an incapacitated driver on the road, and a leak
exposes special-category health data.

### Two paths with different security needs

| Path | Purpose | Components | Main property needed |
| --- | --- | --- | --- |
| **Vehicle safety path** | Bring the vehicle to a safe stop | Cabin unit → gateway ECU → drive ECU, over USB serial and ESP-NOW; or backend → gateway ECU over Wi-Fi | Integrity and authenticity of commands; fail-safe on loss |
| **Emergency management path** | Record, escalate and notify | Cabin unit → API → database → SMS, e-mail, mobile app, console | Authenticity of detections, confidentiality of health data, availability of alerts |

The vehicle never needs the cloud to stop: the cable path works offline, and the drive ECU pulls over
by itself when the keep-alive stops. The cloud path adds remote commands when the car runs on
batteries without a cable.

### Identities

| Kind | Identity | Credential | Where verified |
| --- | --- | --- | --- |
| Human | Administrator | Password (Argon2id) + optional TOTP; web console only | `JwtAuthGuard`, `RolesGuard`, channel policy |
| Human | Driver | Password + optional TOTP; mobile app only | Same |
| Human | Family member, emergency contact | No account for contacts; family members are drivers | Family membership and per-member sharing flags |
| Machine | Cabin unit (`VehicleDevice`, credential `UNIT`) | Per-unit 32-byte secret, HMAC-SHA256 | `DeviceAuthGuard` |
| Machine | Robot car gateway (credential `CAR`) | Car key derived one-way from the unit secret | `DeviceAuthGuard`, car route only |
| Machine | Drive ECU ↔ gateway ECU | ESP-NOW PMK/LMK shared by the pair (public in Git) | ESP-NOW encryption only |
| Machine | Wazuh agent 001 | Agent key (`client.keys`) | Wazuh manager |
| Machine | CI workflow | GitHub OIDC identity | Sigstore (cosign keyless) |

### Data processed

Health data (detection type, confidence, details, incident status), location at the time of an
incident, identity and contact data of drivers, emergency contacts and family members, network
identifiers (IP address, user agent) for sessions and audit. The demonstration replays **public
research datasets and simulated signals**; no real patient data is processed by the cabin unit
([section 12](#12-medical-data-protection-and-privacy)).

### Infrastructure boundary

| In scope | Out of scope (trusted providers or not instrumented) |
| --- | --- |
| API, database schema, web console code, mobile app, cabin-unit software, firmware, VPS, SOC VM, CI/CD | Supabase, Vercel, GitHub, Let's Encrypt, Tailscale and the SMS gateway as platforms; the hypervisor workstation of the SOC; a real vehicle network |

### Vehicle prototype hardware

The robot car uses **three ESP32 boards** with the roles **Drive ECU**, **Gateway ECU** and **Sensor
ECU** (Reported by the team and described in the challenge presentation). The repository versions
firmware for two of them:

| Role | Firmware in the repository | Responsibilities |
| --- | --- | --- |
| Gateway ECU + Sensor ECU | [`firmware/sensor_ecu/`](../firmware/sensor_ecu/sensor_ecu.ino), header "Sensor + Gateway ECU" | Three ultrasonic sensors; receives `0`/`1`/`R` from the cabin unit on USB serial; Wi-Fi link to the API; BLE setup; forwards distances and command to the drive ECU every 50 ms |
| Drive ECU | [`firmware/drive_ecu/`](../firmware/drive_ecu/drive_ecu.ino) | Motors, steering servo, lights; pull-over state machine; fail-safe timeouts |
| Third board | **No firmware in the repository** | Gap: cannot be documented beyond its existence |

No Raspberry Pi is part of the implemented hardware: the cabin unit is a laptop running the Python AI
dashboard and gateway.

---

## 3. Cybersecurity Architecture

### Global architecture

```mermaid
flowchart LR
  subgraph Vehicle["Vehicle prototype"]
    CU["Cabin unit (laptop)<br/>AI dashboard + signed gateway"]
    GW["Gateway + sensor ECU<br/>ESP32"]
    DE["Drive ECU<br/>ESP32"]
  end
  subgraph Clients["Clients"]
    BR["Browser"]
    MA["Mobile app (Flutter)"]
  end
  subgraph Vercel["Vercel"]
    WEB["Next.js console"]
  end
  subgraph VPS["Production VPS (Ubuntu 24.04)"]
    CAD["Caddy 2.11<br/>TLS, body limits, sanitized logs"]
    API["NestJS API<br/>global guards, SecurityLogger"]
    OBS["Prometheus, Loki, Alloy,<br/>Alertmanager, Grafana"]
    AG["Wazuh agent 001"]
  end
  DB[("Supabase PostgreSQL<br/>TLS verify-full")]
  SMS["TextBee SMS / SMTP"]
  subgraph SOC["SOC VM (VMware, Docker)"]
    MGR["Wazuh manager<br/>56 custom rules"]
    IDX[("Wazuh indexer")]
    DSH["Dashboard 127.0.0.1"]
  end
  CU -- "USB serial: 0 / 1 / R" --> GW
  GW -- "ESP-NOW, encrypted, CRC-8 + counter" --> DE
  CU -- "HTTPS + HMAC (unit key)" --> CAD
  GW -- "HTTPS + HMAC (car key), signed replies" --> CAD
  MA -- "HTTPS + Bearer" --> CAD
  MA -- "BLE (PIN): Wi-Fi setup" --> GW
  BR -- "HTTPS, cookies + CSRF" --> WEB -- "rewrite /api/v1" --> CAD
  CAD --> API --> DB
  API --> SMS
  API -. "security.jsonl" .-> AG
  CAD -. "access.jsonl" .-> AG
  AG -- "TCP 1514 over Tailscale" --> MGR --> IDX --> DSH
  API -. metrics .-> OBS
```

### Defense in depth

```mermaid
flowchart TB
  L1["1. Embedded: 3-command whitelist, reset only when parked,<br/>keep-alive and sensor timeouts, CRC-8 + alive counter (safety, not authentication)"]
  L2["2. In-vehicle link: ESP-NOW encryption with a shared PMK/LMK (keys public: R-30)"]
  L3["3. Device-to-cloud: HTTPS with server verification, HMAC-SHA256, nonce, ±300 s,<br/>separate car key, signed replies, quotas and lock-out"]
  L4["4. Identity and API: Argon2id, lockout, JWT 15 min, rotating refresh tokens,<br/>CSRF, roles, account state, channel binding, strict validation"]
  L5["5. Data: TLS verify-full, AES-256-GCM secrets, hashed tokens, privacy events,<br/>retention purges, minimal SMS"]
  L6["6. Platform: distroless non-root read-only containers, UFW, key-only SSH,<br/>fail2ban, signed images, digest pinning"]
  L7["7. Detection: structured security events, Prometheus alerts,<br/>Wazuh rules and correlation over Tailscale, FIM, SCA"]
  L1 --> L2 --> L3 --> L4 --> L5 --> L6 --> L7
```

| Layer | Implemented controls | Main gap |
| --- | --- | --- |
| Embedded | Command whitelist, parked-only reset, fail-safe timeouts, CRC-8, counters ([section 6](#6-automotive-and-embedded-cybersecurity)) | No message authentication, no secure boot, no flash encryption |
| IoT communication | HMAC-SHA256, nonce store, timestamp window, HTTPS, server certificate verification on the ESP32, signed replies ([section 7](#7-iot-to-backend-security)) | Unit secret in clear on the laptop |
| Identity and access | Argon2id, lockout, TOTP, recovery codes, refresh rotation, roles, account states ([section 8](#8-identity-and-access-management)) | MFA optional for administrators |
| Application and API | Validation pipe, CSRF, CORS allow-list, Helmet, rate limits, error envelope ([section 9](#9-application-and-api-security)) | Console CSP allows inline scripts |
| Database | TLS `verify-full`, encrypted and hashed secrets, SQL invariants, append-only audit ([section 11](#11-database-security)) | Backups and restores not evidenced |
| Mobile and web | Secure storage, `HttpOnly` cookies, `FLAG_SECURE`, HTTPS enforcement ([section 10](#10-web-and-mobile-security)) | No certificate pinning; phone number in `localStorage` |
| Infrastructure | Hardened containers, UFW, SSH keys, fail2ban, AppArmor, unattended upgrades ([section 14](#14-production-infrastructure-security)) | Root login by key, no swap, no memory limits |
| Network segmentation | Internal Docker networks, Tailscale-only SOC port, loopback dashboard ([section 15](#15-tailscale-and-network-segmentation)) | Applied tailnet policy not evidenced |
| Supply chain | SHA-pinned actions, digest-pinned images, cosign, SBOM, SLSA provenance, scanners ([section 16](#16-devsecops-and-software-supply-chain-security)) | Audit-mode gates, no branch protection |
| Observability | Metrics, logs, 36 alert rules ([section 17](#17-security-observability)) | — |
| SIEM and detection | Structured events, 56 rules, correlation, FIM, SCA ([sections 18–21](#18-wazuh-siem-architecture-and-deployment)) | Single SOC VM, no retention policy, two rule gaps |

---

## 4. Protected Assets and Data Classification

Ratings: **H** high, **M** medium, **L** low; *Safety impact* is the effect on the occupants or other
road users if the property is lost.

| Asset | Where it lives | Class | C | I | A | Potential safety impact |
| --- | --- | --- | --- | --- | --- | --- |
| Medical events and incidents (type, confidence, details, status, timeline) | Supabase (`medical_events`, `incidents`, `incident_timeline_entries`) | Health data | H | H | H | Integrity or availability loss can suppress or fake an emergency |
| Physiological signals (ECG, PPG, motion, face landmarks, voice) | Cabin unit memory only; demonstration replays public datasets | Health data | H | H | H | Manipulated signals can cause a false or missed detection |
| GPS location at incident time | `incidents` (cleared after 90 days), SMS link | Location data | H | M | H | Wrong position delays help |
| Personal information (names, e-mail, phone, birth date, avatar) | `users`, `user_profiles`, `uploads` volume | Personal data | H | M | L | — |
| Emergency contacts | `emergency_contacts` | Personal data (third parties) | H | H | H | Wrong or missing contact means no alert |
| Authentication credentials (password hashes, TOTP secrets, recovery codes) | `users`, `user_mfa`, `mfa_recovery_codes` | Secret (hash or AES-256-GCM) | H | H | M | Account takeover gives the other assets |
| User sessions (refresh tokens, access JWT) | `refresh_sessions` (hashes), cookies, mobile secure storage | Secret | H | H | M | — |
| Device identities (serials, assignments) | `vehicle_devices` | Internal | M | H | H | Re-assignment would route detections to the wrong driver |
| Device secrets and car keys | `vehicle_devices` (AES-256-GCM); laptop `.gateway/` (clear); ESP32 flash (not encrypted) | Secret | H | H | H | Forged detections or car commands |
| ESP-NOW keys and BLE PIN | Firmware sources (public) | Secret by intent, **public in fact** | H | H | H | Forged frames to the drive ECU |
| Vehicle commands (`0`, `1`, `R`; `EMERGENCY`, `RESET`) | USB serial, ESP-NOW frames, `car_commands` | Safety-relevant command | M | **H** | **H** | Directly moves or stops the vehicle |
| Firmware | `firmware/`, ESP32 flash | Code | L (public) | H | H | Malicious firmware controls actuators |
| AI models (four pickles) and manifest | Cabin unit `models/`, backend hash allow-list | Code (pickle executes on load) | L | H | H | Swapped model executes code or misclassifies |
| Database records (all of the above) | Supabase, session pooler, TLS | Mixed | H | H | H | — |
| Security logs and audit trail | `audit_logs`; `/var/log/mediane/*`; Wazuh indexer | Network identifiers + opaque IDs | M | H | M | Loss of detection and accountability |
| Infrastructure credentials (`.env`, Docker secrets, agent key, SSH keys, cosign identity) | VPS `/opt/mediane/deploy`, SOC VM, GitHub | Secret | H | H | H | Production takeover |

Full column-level classification: [data dictionary](04-database/data-dictionary.md) and
[data classification](11-privacy-and-compliance/data-classification.md).

---

## 5. Threat Modeling and Risk Assessment

### Method

1. **Items and assets** come from [section 4](#4-protected-assets-and-data-classification).
2. **Trust boundaries** are the points where data or commands change owner or medium (below).
3. **Threats** are listed per boundary with STRIDE and checked against the code and configuration.
4. **Impact rating** follows the four ISO/SAE 21434 impact categories (safety, financial,
   operational, privacy), keeping the highest: *Severe* (4), *Major* (3), *Moderate* (2),
   *Negligible* (1). Safety is rated for the intended use in a road vehicle, not for the 1:10 robot.
5. **Attack feasibility** is rated qualitatively from the attack-potential factors (expertise,
   knowledge of the item, window of opportunity, equipment), **after** the existing controls:
   *High* (public knowledge, cheap equipment, remote or within radio range), *Medium* (needs some
   insider knowledge, proximity or a stolen device), *Low* (needs a secret, privileged access or a
   chain of failures), *Very low* (needs to break cryptography or several independent controls).
6. **Risk value** (1 to 5) is read from the matrix below, modelled on the example risk matrix of
   ISO/SAE 21434 Annex H. It is a team assessment for prioritisation, **not a formal TARA**: no
   cybersecurity goals, CAL or item definition were produced to the standard's work-product level.

| Impact \ Feasibility | Very low | Low | Medium | High |
| --- | --- | --- | --- | --- |
| Severe | 2 | 3 | 4 | 5 |
| Major | 1 | 2 | 3 | 4 |
| Moderate | 1 | 2 | 2 | 3 |
| Negligible | 1 | 1 | 1 | 1 |

### Trust boundaries and data flows

```mermaid
flowchart LR
  subgraph TBV["Vehicle"]
    S["Cabin sensors<br/>(replayed datasets in the demo)"]
    CU["Cabin unit"]
    GW["Gateway ECU"]
    DE["Drive ECU"]
  end
  subgraph TBC["Clients"]
    BR["Browser"]
    MA["Mobile app"]
  end
  WEB["Vercel console"]
  API["Caddy + API (VPS)"]
  DB[("Supabase")]
  EXT["SMS / SMTP providers"]
  SOC["Wazuh SOC"]
  CI["GitHub Actions + GHCR"]
  S -- "TB0 physical signals" --> CU
  CU -- "TB1 USB serial 0/1/R" --> GW
  GW -- "TB2 ESP-NOW PMK/LMK" --> DE
  MA -- "TB3 BLE + PIN" --> GW
  CU -- "TB4 HTTPS + HMAC unit key" --> API
  GW -- "TB5 HTTPS + HMAC car key" --> API
  BR -- "TB6 cookies + CSRF" --> WEB --> API
  MA -- "TB7 Bearer" --> API
  API -- "TB8 TLS verify-full" --> DB
  API -- "TB9 HTTPS API" --> EXT
  API -. "TB10 Tailscale + Wazuh AES" .-> SOC
  CI -- "TB11 signed images by digest" --> API
```

| Boundary | Crossing | Authentication | Integrity and confidentiality |
| --- | --- | --- | --- |
| TB0 | Driver → sensors → cabin unit | None (physical inputs) | Temporal confirmation only |
| TB1 | Cabin unit → gateway ECU (USB serial, 115200 baud) | None: physical cable | Whitelist `0`, `1`, `R`; `R` only when parked |
| TB2 | Gateway ECU ↔ drive ECU (ESP-NOW) | Shared PMK/LMK (public in Git) | ESP-NOW encryption, magic byte, CRC-8, forward-moving counter |
| TB3 | Mobile app → gateway ECU (BLE) | Static pairing PIN | Encrypted, MITM-protected BLE link; Wi-Fi change only when stopped |
| TB4 | Cabin unit → API | HMAC-SHA256, per-unit secret | HTTPS, nonce, ±300 s, body hash |
| TB5 | Gateway ECU ↔ API | HMAC with the derived car key | HTTPS with server verification on the board, signed replies |
| TB6 | Browser → Vercel → API | `HttpOnly` cookies, optional TOTP | HTTPS, CSRF Origin check + signed double-submit token |
| TB7 | Mobile app → API | Bearer JWT + rotating refresh token | HTTPS (enforced in production builds) |
| TB8 | API → database | Database credentials | TLS `verify-full`, pinned CA |
| TB9 | API → SMS gateway, SMTP | Provider API key, SMTP credentials | HTTPS / provider TLS |
| TB10 | Agent → manager | Wazuh agent key | WireGuard (Tailscale) + Wazuh AES |
| TB11 | CI → registry → VPS | GitHub OIDC (cosign keyless) | Signatures, attestations, digest pinning (verified manually) |

### STRIDE overview

| STRIDE | Main threats | Where treated |
| --- | --- | --- |
| Spoofing | Forged device or car requests; forged ESP-NOW frames; credential stuffing; stolen refresh tokens | T-01, T-06, T-07, T-15, T-16 |
| Tampering | Modified commands, model files, deployment, stored secrets | T-03, T-04, T-13, T-26 |
| Repudiation | Denial of an administrative or device action | Audit trail, signed requests ([section 8](#8-identity-and-access-management)) |
| Information disclosure | IDOR on incidents, logs leaking data, SMS content, token theft | T-17, T-22, T-23, T-25 |
| Denial of service | Jamming or silencing the keep-alive, request floods, SOC outage, SMS failure | T-02, T-11, T-24, T-31 |
| Elevation of privilege | Driver to admin, container escape, car key on other routes | T-09, T-20, T-29 |

### Preliminary TARA (risk after existing controls)

| ID | Asset | Boundary | STRIDE | Attack scenario | Potential impact | Safety implication | Preventive control | Detective control | Validation evidence | Residual risk |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T-01 | Vehicle commands | TB2 | S, T | Attacker within radio range builds ESP-NOW frames with the public PMK/LMK and sends an emergency or a stale command to the drive ECU | Severe | Unrequested pull-over or stop in lane of a moving vehicle | Encryption with public keys only; command whitelist | None (no in-vehicle monitoring) | Keys found in `sensor_ecu.ino` and `drive_ecu.ino` | Severe × High → **5** (R-30, R-32) |
| T-02 | Keep-alive | TB1, TB2 | D | Jamming 2.4 GHz or cutting the serial keep-alive | Moderate | Forced pull-over (safe state); cannot prevent one | Fail-safe: keep-alive lost 1,000 ms → pull-over; link lost 300 ms → stop in lane | Event reported to the gateway and dashboard | Firmware constants; bench sketches not recorded | Moderate × High → **3** |
| T-03 | Vehicle commands | TB1 | T, E | A compromised cabin unit or a person with the USB cable sends commands | Major | Unwanted pull-over; never speed or steering | Only `0`, `1`, `R`; `R` refused unless parked; drive ECU never on USB or Internet | Dashboard shows state; car timeline over Wi-Fi | Code review of `readCommands()` and `handleCommand()` | Major × Low → **2** |
| T-04 | Firmware, car key | ESP32 | T, I | Physical access: read flash, extract the car key or replace the firmware | Major | Malicious firmware controls actuators | None (no secure boot, no flash encryption) | None | Build configuration | Major × Medium → **3** (R-31) |
| T-05 | Car network setup | TB3 | S, T | Attacker pairs over BLE with the default PIN from the public source and changes the Wi-Fi network | Moderate | Remote command path lost (cable path unaffected) | Encrypted, MITM-protected BLE; change only while stopped; TLS verification blocks a rogue server | None | `net_setup.h`; manual test | Moderate × Medium → **2** |
| T-06 | Detections | TB4 | S | Fake cabin unit sends a detection to open an incident and queue `EMERGENCY` | Severe | False emergency, SMS to contacts | HMAC-SHA256 per unit, unknown serial rejected, quarantine on pairing change | `iot.auth_failed` → rule 100131, correlation 100183 | `device-signature.spec.ts`; production P-IOT-01/03/04 detected | Severe × Very low → **2** |
| T-07 | Detections, car status | TB4, TB5 | S, T | Replay of a captured signed request | Major | Duplicate events | Nonce stored per device, ±300 s window | `iot.replay_detected` → 100130, correlation 100181 | e2e "accepts a replayed request once, even when the copies race"; lab IOT-05 | Major × Very low → **1** |
| T-08 | Unit secret | Cabin unit | I, S | Malware or theft of the laptop reads `.gateway/` (clear text) | Severe | Forged detections and car commands | Secret rotation and revocation from the console | Anomalies only through IoT rules | `gateway/configure.py`, `.gitignore` | Severe × Medium → **4** (R-33) |
| T-09 | Car commands | TB5 | E | Car key used on unit routes or vice versa | Major | Forged detections from a stolen car key | Credential type checked per route | `iot.auth_failed` | `vehicle.e2e-spec.ts` "accepts each key only on its own routes" | Major × Very low → **1** |
| T-10 | Car commands | TB5 | T | Man-in-the-middle between the car and the API injects or replays a command | Severe | Unwanted pull-over | Server certificate and host name verified; replies signed with the car key and the report nonce; 30 s command lifetime; last ID in flash | — | `firmware/test_tls` (manual); `vehicle.e2e-spec.ts` | Severe × Very low → **2** |
| T-11 | API availability | TB4, TB5 | D | Flood of device requests | Moderate | Delayed detections | 600/min per address, 240 per unit, 120 per car; 20 bad signatures in 5 min → 15 min lock-out | `iot.address_locked_out`, `iot.quota_exceeded`; Prometheus `DeviceSignatureFailures` | `device-rate-limiter.spec.ts`; lab IOT-16 | Moderate × Medium → **2** |
| T-12 | Incidents | TB4 | T | Replayed or delayed (old) data presented as live to trigger an emergency | Severe | False emergency | `REPLAY` and `DELAYED` never actionable; a live detection older than 60 s is classified `DELAYED` | Recorded with mode | `safety.e2e-spec.ts` "never activates replay or delayed data" | Severe × Very low → **2** |
| T-13 | AI models | Cabin unit | T, E | Replacing a pickle model and its manifest executes code on the cabin unit | Severe | Wrong detections or code execution | SHA-256 manifest checked before loading; backend accepts only three approved hashes | `AiModelIntegrityFailure` alert (local stack) | `pipeline/detectors.py`, `ai-model-manifest.ts` | Severe × Low → **3** (R-34) |
| T-14 | Detection input | TB0 | S, T | Sensor spoofing or adversarial input (face, voice, ECG electrodes) | Major | False alarm (safe state) or missed event | Temporal confirmation, cancel window, per-condition models | Dashboard shows signals and probabilities | No adversarial testing | Major × Medium → **3** |
| T-15 | Admin account | TB6 | S | Credential stuffing or phishing of an administrator, who can read every driver's health data | Severe | Privacy breach; tampering with contacts | Argon2id; 5 sign-ins/min per address; lockout after 5 failures; generic errors; MFA available but optional | `security.login_failed` → 100110, correlation 100180 (T1110) | Production P-IAM-01..04 detected | Severe × Medium → **4** (R-16) |
| T-16 | Sessions | TB6, TB7 | S | Stolen refresh token reused | Major | — | Rotation; reuse after the 10 s grace revokes the session | `security.refresh_token_reuse_detected` → 100114 (level 12) | `sessions.service.spec.ts`; lab IAM-09 | Major × Low → **2** |
| T-17 | Incidents | TB6, TB7 | I | Broken object-level authorization: reading another driver's incident | Major | — | Ownership checks in services; family sharing opt-in | `privacy.medical_data_read` failure → 100160, correlation 100185 | e2e suites; lab PRV-07 | Major × Low → **2** |
| T-18 | Console session | TB6 | T | Cross-site request forgery | Major | — | `SameSite=Strict`, Origin allow-list, signed double-submit token | `http.csrf_rejected` → 100151 | `app.e2e-spec.ts`; production P-API-03 detected | Major × Very low → **1** |
| T-19 | Console | TB6 | T, I | Cross-site scripting acting in the administrator's session | Major | — | React escaping, `HttpOnly` tokens, CSP (with `'unsafe-inline'`) | ZAP nightly | ZAP: 10 CSP warnings | Major × Low → **2** (R-10) |
| T-20 | Admin routes | API | E | Driver calls administrator routes | Severe | — | Global `RolesGuard`, channel policy | `http.access_denied` → 100150, correlation 100184 | `admin-users.e2e-spec.ts`; lab API-02 | Severe × Very low → **2** |
| T-21 | Family data | API | I | Enumeration of invitation codes | Moderate | — | 10 lookups per hour per address; owner approval for every join | Rules 100174/100187 only on 404: **unauthenticated 401 not detected** | Production P-CAD-05 | Moderate × Low → **2** (detection gap) |
| T-22 | Logs | API, Caddy | I | Secrets or health data copied into logs | Major | — | Whitelisted event builder, Pino serializers, Caddy URI sanitization, header deletion | Canary checks | Production canary occurrences = 0 | Major × Low → **2** |
| T-23 | Mobile session | Phone | I | Token theft from the phone | Major | — | Keystore-backed secure storage, optional biometric lock, `FLAG_SECURE` | Session list in the app | Code review | Major × Low → **2** |
| T-24 | Emergency alert | TB9 | D | SMS gateway down or blocked; alert not delivered | Severe | Contacts not informed | Outbox with lease and retries; LOG fallback when TextBee is not configured | `EmergencyNotificationFailed`, `EmergencyOutboxStuck` alerts | Unit tests with simulated channels; no real delivery evidenced | Severe × Medium → **4** |
| T-25 | SMS content | TB9 | I | SMS read on the carrier network or on the contact's phone | Moderate | — | Minimal content: no diagnosis, no readings, no model score | — | Workflow tests | Moderate × Medium → **2** |
| T-26 | Deployment | TB11 | T | Unreviewed commit reaches `main` and is built, signed and deployed | Severe | Malicious API | Signed images, manual verification; CI on every push | Code scanning (audit mode) | GitHub API: no branch protection | Severe × Low → **3** (R-01) |
| T-27 | Dependencies, images | TB11 | T | Vulnerable dependency or base image exploited | Major | — | Lock files, digest-pinned bases, distroless runtime, daily rescan | Trivy, Dependabot alerts | 217 open alerts (2026-12-07) | Major × Low → **2** (R-02, R-03) |
| T-28 | VPS | Host | S, E | SSH compromise | Severe | Full production control | Key-only SSH, UFW `LIMIT`, fail2ban (233 bans), AppArmor | Wazuh FIM on `/etc/ssh`, journald | Observed 2026-12-07 | Severe × Very low → **2** (R-21) |
| T-29 | VPS | API container | E | Container escape after an API compromise | Severe | — | Distroless, uid 65532, read-only root, `cap_drop ALL`, `no-new-privileges` | — | `docker inspect`, 2026-12-07 | Severe × Very low → **2** |
| T-30 | Database | TB8 | I, T | Database credentials leaked or connection intercepted | Severe | — | Secrets outside Git, TLS `verify-full` with pinned CA, session pooler | FIM on `.env` and secrets (no content) | Configuration observed | Severe × Low → **3** |
| T-31 | Detection | TB10 | D | SOC VM off or agent disconnected: attacks go unseen | Moderate | Indirect | Agent buffer (5,000 events), logs kept 14 days on the VPS | Agent state on the VPS; no alert on disconnection | **Observed**: agent disconnected from 2026-12-06 21:36 UTC to at least 2026-12-07 08:34 UTC | Moderate × High → **3** (R-23) |
| T-32 | Security logs | VPS | T, R | Root on the VPS edits the log files before they are shipped | Moderate | — | API can only append; files `0640`; shipped within seconds while connected | Gaps in counters (`events_written` vs. alerts) | Permissions observed | Moderate × Low → **2** |
| T-33 | SOC, VPS | Tailnet | S, E | Another tailnet device reaches SSH on the SOC or the VPS | Major | — | SSH keys; working-copy policy grants only production → SOC `tcp:1514` | — | Applied policy not evidenced | Major × Low → **2** (R-24) |
| T-34 | SOC | Manager | S | Rogue agent enrollment | Moderate | — | `authd` port 1515 not published outside Docker | Agent list | SOC export | Moderate × Very low → **1** |
| T-35 | SOC | Indexer | D | Alert flood fills the SOC disk or memory | Moderate | Indirect | Minimum alert level 3; `logall` off | — | No ISM policy, no memory limits | Moderate × Low → **2** (R-25) |

The full STRIDE narrative and abuse scenarios are in the [threat model](10-cybersecurity/threat-model.md);
risk owners and treatments are in the [risk register](10-cybersecurity/risk-register.md).

---

## 6. Automotive and Embedded Cybersecurity

### What exists

| Element | Status | Evidence |
| --- | --- | --- |
| Gateway + sensor ECU (ESP32) | Implemented | [`sensor_ecu.ino`](../firmware/sensor_ecu/sensor_ecu.ino), [`cloud_link.h`](../firmware/sensor_ecu/cloud_link.h), [`net_setup.h`](../firmware/sensor_ecu/net_setup.h) |
| Drive ECU (ESP32) | Implemented | [`drive_ecu.ino`](../firmware/drive_ecu/drive_ecu.ino) |
| Third ESP32 board | Reported; **no firmware in the repository** | Gap |
| In-vehicle link | **ESP-NOW** (Wi-Fi 2.4 GHz peer-to-peer), encrypted with a PMK and an LMK | Both sketches |
| CAN bus (500 kbit/s), AUTOSAR SecOC | **Not implemented** (no CAN driver, no TWAI or MCP2515 code) | `grep` over `firmware/` |
| Secure boot, flash encryption, signed firmware updates | **Not implemented** | Build notes: "Huge APP (3MB No OTA)" partition, no OTA |
| Bench tests | Seven manual sketches (`test_espnow_*`, `test_pullover`, `test_tls`, `test_ultrasonic`, …); results not recorded | Gap |

### ECU responsibilities and commands

| ECU | Inputs | Outputs | May move the vehicle |
| --- | --- | --- | --- |
| Gateway + sensor | USB serial from the cabin unit (`0`, `1`, `R`, or one JSON provisioning line); three HC-SR04 sensors; Wi-Fi replies from the API; BLE from the app | `SensorFrame` to the drive ECU every 50 ms | No |
| Drive | `SensorFrame` (distances, faults, command) | Motors, steering servo, LEDs; `DriveStatus` every 100 ms | **Yes, the only one** |

The cabin unit repeats the current command every 100 ms on the serial line; this is also the
keep-alive (`server/robot_link.py`, `TICK = 0.1`). Any other byte is ignored (`readCommands()`); a JSON
line starting with `{` is treated as provisioning, never as a command, and is accepted by
`cloud::provision()` only while the car is stopped. `R` is sent three times in case a frame is lost.

### Vehicle safety state machine (drive ECU)

```mermaid
stateDiagram-v2
  [*] --> IDLE
  IDLE --> NORMAL: "0" and sensors ready
  IDLE --> WARN: "1" (EMERGENCY_FROM_IDLE)
  NORMAL --> WARN: "1" or keep-alive lost 1,000 ms
  WARN --> CHECK: after 1.5 s (hazards, slow down)
  CHECK --> MOVE: right side free
  CHECK --> STOP_IN_LANE: roadside blocked 10 s
  MOVE --> STRAIGHTEN: at the curb
  STRAIGHTEN --> PARKED
  NORMAL --> STOP_IN_LANE: no valid frame 300 ms or sensor fault
  MOVE --> STOP_IN_LANE: timeout 4 s or fault
  STOP_IN_LANE --> PARKED
  PARKED --> IDLE: "R" (refused in any other state)
```

| Mechanism | Value | Purpose |
| --- | --- | --- |
| Frame check | Magic byte (`0xA5` / `0x5A`), length, CRC-8 (poly 0x07) | Detect corruption |
| Alive counter | Must move forward by 1 to 50; frozen or repeated frames rejected; resynchronises after a loss | Detect frozen or stale frames |
| Link timeout | No valid `SensorFrame` for 300 ms → stop in lane (`LINK_TIMEOUT_MS`) | Fail-safe on link loss |
| Keep-alive | No `0`/`1` for 1,000 ms while driving → warning, then pull-over (`KEEPALIVE_MS`) | Fail-safe on cabin-unit loss |
| Sensor fault | 10 missed echoes in a row → fault flag → stop in lane | Fail-safe on sensor loss |
| Roadside check | Blocked for 10 s → stop in lane (`CHECK_TIMEOUT_MS`) | Never force the curb |
| Reset | `R` accepted only in `PARKED`; refusal reported | No automatic restart |
| Remote command expiry | Backend command older than 30 s never delivered; last ID kept in flash | No late or duplicate pull-over |

### Functional safety versus cybersecurity

| Mechanism | Category | Protects against | Does **not** protect against |
| --- | --- | --- | --- |
| CRC-8 | Functional safety (E2E-style) | Random bit errors | An attacker: CRC-8 is a public, keyless function anyone can recompute |
| Alive counter | Functional safety | Frozen, repeated or lost frames from a faulty sender | An attacker who reads one frame and continues the sequence |
| Magic byte, length | Robustness | Wrong frame type | Anything deliberate |
| Timeouts, keep-alive | Functional safety | Loss of a sender or link | An attacker who keeps sending valid-looking frames |
| Command whitelist, parked-only reset | Safety and security (attack-surface reduction) | Speed or steering control through the interface; restart while moving | A forged `1` (emergency) |
| ESP-NOW encryption (PMK/LMK) | Cybersecurity, in principle | Eavesdropping and forging by parties without the keys | Anyone who read the public repository (R-30) |
| HMAC on the cloud link | Cybersecurity | Forged or replayed cloud commands | Physical extraction of the car key (R-31) |

**Why CRC and counters are not authentication.** Authentication requires a secret that the attacker
does not have. CRC-8 and the counter are computed from the frame content alone, with a published
polynomial and a predictable sequence, so they prove only that the frame was not corrupted by
accident. A cryptographic MAC (for example a truncated HMAC-SHA256 or AES-CMAC with a freshness value,
as in AUTOSAR SecOC) with per-pair keys kept out of source control would be needed; it is **not
implemented** (R-32).

**Design trade-off.** "A lost keep-alive means an emergency" lets an attacker who can jam or silence
the link force a pull-over, but never prevent one. This is the intended fail-safe direction and must
be validated on the bench (Gap).

### Embedded security architecture (as implemented)

```mermaid
flowchart LR
  subgraph Laptop["Cabin unit (laptop)"]
    DASH["AI dashboard<br/>5 s cancel window"]
    GWY["Signed gateway<br/>unit secret (clear, R-33)"]
  end
  subgraph Car["Robot car"]
    G["Gateway + sensor ECU<br/>whitelist 0/1/R, JSON provisioning only when stopped<br/>car key + root CAs in flash (not encrypted, R-31)"]
    D["Drive ECU<br/>state machine, timeouts<br/>never on USB or Internet"]
  end
  APP["Mobile app"]
  API["Backend API"]
  DASH -- "USB serial, every 100 ms" --> G
  G -- "ESP-NOW encrypted (public PMK/LMK, R-30)<br/>magic + counter + CRC-8 (safety)" --> D
  D -- "DriveStatus every 100 ms" --> G
  APP -- "BLE, encrypted + MITM-protected, static PIN" --> G
  GWY -- "HTTPS + HMAC unit key" --> API
  G -- "HTTPS (CA + host verified) + HMAC car key<br/>signed replies, 30 s expiry" --> API
```

### Hardware security gaps

No secure boot, no flash encryption, ESP-NOW keys and the default BLE PIN in public sources, no
message authentication between ECUs, no signed firmware update path (no OTA), third board without
versioned firmware. None of these is claimed as implemented in this document.

---

## 7. IoT-to-Backend Security

### Protocol actually used

The cabin unit and the car gateway talk to the API over **HTTPS/REST with HMAC-SHA256 request
signatures**. There is **no MQTT, no mutual TLS and no per-device X.509 certificate** in the
implementation (Repository). The server is authenticated by TLS; the device is authenticated by its
signature.

### Lifecycle

| Step | Implementation | Evidence |
| --- | --- | --- |
| Enrollment | An administrator registers the unit in the console (`POST /admin/devices`); the API generates a 32-byte secret (`DevicePolicy.SECRET_BYTES`), stores it encrypted, and shows it once | `devices.service.ts`, `device.ts` |
| Pairing | `POST /admin/devices/:id/pair` binds the unit to one driver; the AI gateway pins the association ID returned by `GET /device/ai/session`, and quarantines its queue when the pairing changes | `ai-gateway.service.ts`, `gateway/outbox.py` |
| Identity | Serial number in `x-device-serial`; credential type `UNIT` or `CAR` per route | [`device-auth.guard.ts`](../backend/src/modules/devices/presentation/device-auth.guard.ts) |
| Secret storage (server) | AES-256-GCM with the device ID as associated data | [`device-secret.cipher.ts`](../backend/src/modules/devices/infrastructure/device-secret.cipher.ts) (tag length not pinned, R-12) |
| Secret storage (unit) | Clear text in the ignored `.gateway/` folder of the laptop | R-33 |
| Car key | `HMAC(unit secret, "cabinguard/car-link/v1")`, written to the gateway ECU flash over USB by `gateway.provision_car`; the unit secret never leaves the laptop | `device-signature.ts`, `cloud_link.h` |
| Rotation | `POST /admin/devices/:id/rotate-secret` (audited as `device.device_secret_rotated`) | Lab IOT-10 |
| Revocation | `POST /admin/devices/:id/revoke`, `unpair`, `DELETE` (audited) | Lab IOT-12..15 |

### Request authentication

| Element | Value | Source |
| --- | --- | --- |
| Headers | `x-device-serial`, `x-device-timestamp`, `x-device-nonce` (16–64 URL-safe characters), `x-device-signature` (64 hex) | [`device-signature.ts`](../backend/src/modules/devices/domain/device-signature.ts) |
| Canonical string | `METHOD \n PATH \n TIMESTAMP \n NONCE \n hex(SHA-256(raw body))` | Same; the API keeps the raw body of `/device/*` requests for this check ([`configure-app.ts`](../backend/src/bootstrap/configure-app.ts)) |
| MAC | HMAC-SHA256 with the unit secret or the car key; `timingSafeEqual` comparison | Same |
| Freshness | ±300 s (`DEVICE_SIGNATURE_WINDOW_SECONDS`); the car corrects its clock from NTP or from the `Date` of a verified HTTPS answer | `cloud_link.h` |
| Replay | Nonce stored per device until the window ends (`device_request_nonces`); a second use is `nonce_replayed` | e2e "accepts a replayed request once, even when the copies race" |
| Transport | Requests that did not arrive over HTTPS are refused in production (`iot.insecure_transport`) | Commit `0ac7a0b`; lab IOT-06 |
| Body limit | 64 KB for `/api/v1/device/*` at Caddy, 100 kB in the API | [`deploy/Caddyfile`](../deploy/Caddyfile) |
| Rate limits | 600/min per address, 240/min per unit, 120/min per car | `rate-limit.policies.ts`, `DeviceAuthGuard` |
| Address lock-out | 20 bad signatures in 300 s → 900 s block (`iot.address_locked_out`) | [`device-rate-limiter.ts`](../backend/src/modules/devices/application/device-rate-limiter.ts) |
| Replies to the car | `x-reply-signature = HMAC(car key, "cabinguard/car-reply/v1\n<nonce>\n<command id>\n<kind>")`; the gateway forwards a command only when it checks out | `cloud_link.h` `handleAnswer()` |

Failure reasons written to the security log: `malformed`, `stale_timestamp`, `unknown_device`,
`secret_unreadable`, `invalid_signature` (`iot.auth_failed`), `nonce_replayed`
(`iot.replay_detected`), plus `iot.insecure_transport`, `iot.address_locked_out` and
`iot.quota_exceeded`.

### Sequence

```mermaid
sequenceDiagram
  autonumber
  participant U as Cabin unit / car gateway
  participant C as Caddy
  participant G as DeviceAuthGuard
  participant N as Nonce store
  participant S as Business service
  participant L as SecurityLogger
  U->>U: canonical = METHOD, PATH, TS, NONCE, SHA-256(body)
  U->>U: signature = HMAC-SHA256(secret, canonical)
  U->>C: HTTPS POST /api/v1/device/... + x-device-* headers
  C->>G: forward (body ≤ 64 KB)
  G->>G: HTTPS? headers well formed? serial known?
  G->>G: |now - TS| ≤ 300 s? recompute HMAC, constant-time compare
  G->>N: insert (device, nonce) once
  alt valid and fresh
    N-->>G: inserted
    G->>S: authenticated device, credential type checked for the route
    S-->>U: 2xx (car: signed reply with the next command)
  else invalid signature, unknown device, stale or malformed
    G->>L: iot.auth_failed (reason)
    G-->>U: 401
  else nonce already used
    N-->>G: duplicate
    G->>L: iot.replay_detected (nonce_replayed)
    G-->>U: 401
  else too many failures from the address
    G->>L: iot.address_locked_out
    G-->>U: 429
  end
  L-->>L: append to security.jsonl → Wazuh rules 100131 / 100130 / 100183 / 100181
```

### Sanitized examples

Legitimate request (values are placeholders):

```http
POST /api/v1/device/ai/heartbeat HTTP/1.1
Host: <api-domain>
Content-Type: application/json
x-device-serial: <unit-serial>
x-device-timestamp: <unix-seconds>
x-device-nonce: <22-character random nonce>
x-device-signature: <64 hex characters>

{"associationId":"<uuid>","runtimeVersion":"<version>","bootId":"<uuid>","queueDepth":0,
 "cardiac":"<status>","seizure":"<status>","stroke":"<status>"}
```

Rejected request and the resulting security event (from the production campaign P-IOT-04, identifiers
shortened, address replaced by a documentation address):

```json
{"schema":"mediane.security/1","@timestamp":"2026-12-06T10:44:06.4Z","service":"mediane-api",
 "event":{"action":"iot.auth_failed","category":"iot","outcome":"failure","severity":"medium","reason":"stale_timestamp"},
 "request_id":"cmp-2612061043-P-IOT-04","source":{"ip":"203.0.113.10"},"actor":{"type":"ANONYMOUS"},
 "http":{"method":"POST","route":"/api/v1/device/heartbeat","status":401}}
```

The response is a generic `401` envelope: the client does not learn which check failed.

---

## 8. Identity and Access Management

### Controls

| Control | Value | Source |
| --- | --- | --- |
| Password hashing | Argon2id, 64 MiB, 3 iterations, parallelism 4 | [`argon2-password.hasher.ts`](../backend/src/modules/security/infrastructure/argon2-password.hasher.ts) |
| Password policy | 12 to 128 characters; no breached-password check (R-15) | `auth` module |
| Sign-in limits | 5 per 60 s per address and route, then 300 s block; account lockout after 5 consecutive failures for 15 min; same `INVALID_CREDENTIALS` answer for every cause | `rate-limit.policies.ts`, `auth.service.ts` |
| Access token | JWT HS256, 900 s; web in `__Host-cg_at` cookie, mobile as Bearer | `JwtAuthGuard` |
| Refresh token | Opaque, stored as a hash; rotated on every use; web cookie `__Secure-cg_rt` scoped to `/api/v1/auth`, mobile in secure storage | [`sessions.service.ts`](../backend/src/modules/sessions/application/sessions.service.ts) |
| Reuse detection | A rotated token presented more than 10 s after rotation revokes the whole session and emits `security.refresh_token_reuse_detected` (level 12 in Wazuh) | Same |
| Session limits | Idle 7 days (web 30 min), absolute 30 days | Same |
| Revocation | Sign-out, sign-out everywhere, revoke one or all other sessions, password change, suspension, deletion, administrator action | `auth/sessions` routes |
| MFA | TOTP (RFC 6238) with AES-256-GCM-encrypted secret; challenges valid 5 min with 5 attempts; 10 single-use recovery codes (hashed) | [`totp.ts`](../backend/src/modules/mfa/domain/totp.ts), [`mfa-secret.cipher.ts`](../backend/src/modules/mfa/infrastructure/mfa-secret.cipher.ts) |
| MFA policy | **Optional for every role, administrators included** (`MFA_REQUIRED_ROLES = []`, commit `5f75f0c`) | [`account-state.ts`](../backend/src/modules/users/domain/account-state.ts), R-16 |
| Password reset | Same answer whether or not the account exists; at most a few requests per account and window; token random, stored as a hash, valid 30 min, single use, all other tokens invalidated; `FORGOT_PASSWORD` 3 per 15 min per address | `auth.service.ts` `requestPasswordReset()` |
| Channel binding | Administrators only on the web console (`WEB`), drivers only in the mobile app (`MOBILE`); enforced at sign-in, refresh and every request | `SessionChannel` |
| Account lifecycle | `INVITED` → `PASSWORD_CHANGE_REQUIRED` → (`MFA_SETUP_REQUIRED`) → `PROFILE_SETUP_REQUIRED` → `ACTIVE`; `SUSPENDED`, `DELETED` | [`account-state.guard.ts`](../backend/src/modules/auth/presentation/guards/account-state.guard.ts) |
| Audit | Every authentication and administrative action in `audit_logs` (append-only, no foreign key) and mirrored to the security log | `audit` module |

### Authentication sequence (web console)

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser
  participant V as Vercel console
  participant A as API
  participant D as Database
  B->>V: GET /auth/csrf (via rewrite)
  V->>A: forward
  A-->>B: __Host-cg_csrf cookie (signed double-submit token)
  B->>A: POST /auth/login + X-CSRF header (Origin checked)
  A->>A: Throttler: 5 / 60 s per address
  A->>D: user by e-mail, Argon2id verify, lockout counters
  alt wrong password or unknown account
    A-->>B: 401 INVALID_CREDENTIALS (security.login_failed → Wazuh 100110)
  else MFA enabled
    A-->>B: 200 MFA challenge (5 min, 5 attempts)
  else success
    A->>D: create refresh session (channel WEB, hash only)
    A-->>B: __Host-cg_at (15 min) + __Secure-cg_rt (path /api/v1/auth), HttpOnly, Secure, SameSite=Strict
  end
```

### MFA sequence

```mermaid
sequenceDiagram
  autonumber
  participant C as Client
  participant A as API
  participant D as Database
  C->>A: POST /auth/login (correct password)
  A->>D: store MFA challenge (hashed token, expires 5 min, attempts 0)
  A-->>C: challenge token
  C->>A: POST /auth/mfa/challenge (token + TOTP or recovery code)
  A->>D: decrypt TOTP secret (AES-256-GCM, user ID as AAD)
  alt valid code within the time step tolerance
    A->>D: consume challenge, mark the recovery code used if one was given
    A-->>C: session tokens (security.login_succeeded, recovery use → 100113)
  else invalid code (attempts < 5)
    A-->>C: 401 (security.mfa_verification_failed → 100112, 5 in 120 s → 100182)
  else challenge exhausted or expired
    A-->>C: 401 (no further event, a known logging gap)
  end
```

### Session lifecycle

```mermaid
stateDiagram-v2
  [*] --> Active: sign-in (+ MFA)
  Active --> Active: refresh → new token, old hash kept 10 s
  Active --> Revoked: sign-out / revoke / password change / suspension / admin action
  Active --> Revoked: rotated token reused after 10 s (reuse detected)
  Active --> Expired: idle 7 days (web 30 min) or absolute 30 days
  Revoked --> [*]
  Expired --> [*]
```

### Role-permission matrix

| Capability | Administrator (web) | Driver (mobile) | Family member (driver) | Cabin unit (`UNIT`) | Car gateway (`CAR`) |
| --- | --- | --- | --- | --- | --- |
| Manage accounts and invitations | Yes | No | No | No | No |
| Register, pair, rotate, revoke units | Yes | No | No | No | No |
| Read all incidents and users | Yes (audited, `admin` scope) | No | No | No | No |
| Read own events, incidents, profile | — | Yes (`self` scope) | — | No | No |
| Read a family member's incidents | No | — | Only when that member enabled `shareIncidents` (`family` scope) | No | No |
| Trigger SOS, acknowledge an incident | No | Yes | No | Acknowledge only (`POST /device/acknowledge`) | No |
| Send detections, heartbeats | No | No | No | Yes | No |
| Queue a car command | No | No | No | Yes (`POST /device/car/commands`) | No |
| Report car status, collect commands | No | No | No | No | Yes (only route) |

### Authorization enforcement matrix

| Layer | Mechanism | Applies to | Evidence |
| --- | --- | --- | --- |
| Rate limit | `ThrottlerGuard` (global 100/60 s + 18 named policies) | Every route | e2e suites; campaign P-API-04 |
| CSRF | [`csrf.guard.ts`](../backend/src/modules/security/presentation/csrf.guard.ts): Origin/Referer allow-list + signed double-submit token | State-changing cookie requests; Bearer and device requests exempt | `app.e2e-spec.ts`; P-API-03 |
| Authentication | [`jwt-auth.guard.ts`](../backend/src/modules/auth/presentation/guards/jwt-auth.guard.ts); `DeviceAuthGuard` for `@DeviceAuth()` | All routes except `@Public()` | `app.e2e-spec.ts` "rejects unauthenticated access" |
| Role | [`roles.guard.ts`](../backend/src/modules/auth/presentation/guards/roles.guard.ts): `@Roles(ADMIN)` / `@Roles(DRIVER)` | Controllers and routes | `admin-users.e2e-spec.ts` |
| Account state | `AccountStateGuard`: `ACTIVE` unless `@AllowAccountStates(...)` | All authenticated routes | `account-state.spec.ts` |
| Object level | Ownership checks in services (driver ID from the session, never from the request); family sharing flags | Safety, profile, family, car routes | e2e suites; lab PRV-07 |
| Credential type | `UNIT` versus `CAR` per device route | `/device/*` | `vehicle.e2e-spec.ts` |

The generated [API reference](03-backend/api-reference.md) lists the guards, roles, account states,
CSRF mode, rate-limit policy and privacy event of every route (115 routes).

---

## 9. Application and API Security

| Control | Implementation | Evidence | Status |
| --- | --- | --- | --- |
| Input validation | Global `ValidationPipe`: whitelist, forbid unknown properties and values, explicit transformation only, no input echoed in errors | `common/http/validation/validation.pipe.ts`; `app.e2e-spec.ts` "rejects unknown body properties" | Implemented |
| DTO validation | `class-validator` decorators on every DTO; enums with `@IsIn`; UUID parameters | Controllers | Implemented |
| Error sanitization | `AllExceptionsFilter`: uniform envelope with code, message and request ID; no stack trace or internals | `all-exceptions.filter.spec.ts` | Implemented |
| CORS | Explicit origin allow-list (`CORS_ORIGINS`), credentials, fixed methods and headers, never `*` | [`configure-app.ts`](../backend/src/bootstrap/configure-app.ts) | Implemented |
| Security headers (API) | Helmet: CSP `default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`, HSTS 1 year, `no-referrer`, CORP `same-site`, nosniff; Caddy removes `Server` | `configure-app.ts`, `Caddyfile`; observed with `curl -I` 2026-12-06 | Implemented |
| CSRF | Origin/Referer allow-list and signed double-submit token | `CsrfGuard`; P-API-03 | Implemented, validated in production |
| Rate limiting | Global 100/60 s, 18 named policies, in-memory (single instance) | `rate-limit.policies.ts`; P-API-04 | Implemented, validated in production |
| Request size | Caddy 10 MB general, 64 KB on device routes; API JSON and form bodies 100 kB | `Caddyfile`, `app.config.ts` | Implemented |
| SQL injection | Prisma query builder with parameters; raw SQL only in migrations; sort fields restricted by `@IsIn` | Code review | Implemented |
| Object-level authorization | Session-derived owner IDs; failures logged as `privacy.*` with `incident_not_found` | e2e; lab | Implemented |
| Production configuration guard | Refuses to start with insecure cookies, Swagger on, non-HTTPS origins, wrong proxy trust or storage driver | `env.validation.ts`, `env.validation.spec.ts` | Implemented |
| Files | Avatars served only through signed, expiring links; storage keys validated | `local-files.controller.ts` | Implemented |
| Metrics isolation | Prometheus metrics on a separate listener, `/metrics` answered 404 by Caddy | `Caddyfile`; `app.e2e-spec.ts` | Implemented |
| Dependency security | Lock files, `npm ci`, Trivy, dependency review, CodeQL, Semgrep | [section 16](#16-devsecops-and-software-supply-chain-security) | Partial (audit mode) |

### Mapping to OWASP API Security Top 10 (2023)

| Risk | Mediane controls | Gap |
| --- | --- | --- |
| API1 Broken object level authorization | Owner from the session; family sharing flags; privacy events on failures | Correlation 100185 validated only synthetically |
| API2 Broken authentication | Argon2id, lockout, rate limit, rotating refresh tokens, device HMAC | MFA optional for administrators |
| API3 Broken object property level authorization | Whitelisting pipe (unknown properties rejected); response DTOs | — |
| API4 Unrestricted resource consumption | Rate limits, body limits, device quotas | Single VPS, in-memory counters |
| API5 Broken function level authorization | Global `RolesGuard`, channel policy | — |
| API6 Unrestricted access to sensitive business flows | SOS and safety actions limited (`SAFETY_ACTION` 30/min); car commands one pending, 30 s | — |
| API7 Server-side request forgery | No user-supplied URLs fetched by the API | — |
| API8 Security misconfiguration | Production configuration guard; Swagger off; Helmet; ZAP nightly | Console CSP `'unsafe-inline'` (R-10) |
| API9 Improper inventory management | Generated API reference with `--check`; single versioned prefix `/api/v1` | — |
| API10 Unsafe consumption of APIs | SMS and e-mail providers called with fixed templates; no third-party data trusted for decisions | — |

### Mapping to OWASP ASVS 5.0.0 (selected chapters)

| ASVS chapter | Mediane evidence | Assessment |
| --- | --- | --- |
| V1 Encoding and sanitization | Validation pipe, Prisma parameters, React escaping | Aligned for the API |
| V2 Validation and business logic | DTO validation, one pending car command, one active incident per driver (SQL) | Aligned |
| V3 Web frontend security | Cookie prefixes, `SameSite=Strict`, frame and referrer policies | Partial: CSP with inline scripts |
| V4 API and web service | Uniform envelope, versioned routes, CORS allow-list | Aligned |
| V6 Authentication | Argon2id, lockout, TOTP, recovery codes | Partial: MFA not enforced for privileged users; no breached-password check |
| V7 Session management | Rotation, reuse detection, idle and absolute limits, revocation | Aligned |
| V8 Authorization | Global guards, object checks | Aligned |
| V11 Cryptography | AES-256-GCM with AAD, HMAC-SHA256, constant-time compares | Partial: GCM tag length not pinned |
| V12 Secure communication | HTTPS everywhere, HSTS, TLS `verify-full` to the database | Aligned |
| V14 Data protection | Minimal SMS, privacy events, retention purges | Partial: no export or self-service deletion |
| V16 Security logging and error handling | `mediane.security/1`, no sensitive values, dropped-event metrics | Aligned |

This is an engineering mapping by the team, not an ASVS verification at a given level.

---

## 10. Web and Mobile Security

### Web console (Next.js on Vercel)

| Area | Implementation | Evidence |
| --- | --- | --- |
| Token storage | Access and refresh tokens in `HttpOnly` cookies; JavaScript never sees them | `auth-cookie.service.ts`, `lib/api/client.ts` |
| Cookies | `__Host-cg_at`, `__Secure-cg_rt` (path `/api/v1/auth`), `__Host-cg_csrf`; `Secure`, `SameSite=Strict` | `auth.e2e-spec.ts` |
| "Keep me signed in" off | Browser-session cookies; server limits still apply | `sessions` module |
| Idle sign-out | 30 minutes of inactivity for web sessions (commit `4df4636`) | `sessions.service.ts` |
| Route protection | Server-side checks on every API call; client-side route guards only improve navigation and are **not** a security boundary | API guards |
| Security headers | CSP (`default-src 'self'`, scripts and styles with `'unsafe-inline'`, `object-src 'none'`, `frame-ancestors 'none'`), `X-Frame-Options DENY`, `strict-origin-when-cross-origin`, Permissions-Policy denying camera, microphone, geolocation, payment, USB; COOP `same-origin`; HSTS 2 years | [`next.config.js`](../frontend/apps/web/next.config.js) |
| Sensitive data | Administrator phone number cached in `localStorage` | R-13 |
| API path | Same-origin rewrite of `/api/v1/*` to the API | Vercel configuration |

### Mobile app (Flutter, Android)

| Area | Implementation | Evidence |
| --- | --- | --- |
| Token storage | `flutter_secure_storage` (Android Keystore, iOS Keychain `first_unlock_this_device`); never shared preferences | `lib/core/storage/` |
| Logout | Local session cleared at once, then server revocation best-effort (`session_manager.dart` `signOut()`); "sign out everywhere" available | Code review |
| App lock | Optional biometric unlock (`local_auth`), feature-flagged by the API bootstrap | `app_lock.dart` |
| Screen capture | `FLAG_SECURE` on screens that show secrets (recovery codes, authenticator setup) | `secret_screen_guard.dart` |
| Transport | Production builds refuse a non-HTTPS API at start-up; cleartext only in debug or with an explicit build flag (`usesCleartextTraffic` placeholder) | `AndroidManifest.xml`, configuration |
| Certificate validation | Platform trust store; **no certificate pinning** | Code review (no pinning code) |
| Permissions | `INTERNET`, `CAMERA` (QR codes), `USE_BIOMETRIC`, `BLUETOOTH_SCAN` (`neverForLocation`), `BLUETOOTH_CONNECT`; legacy Bluetooth and location permissions limited to Android ≤ 11 | `AndroidManifest.xml` |
| Car pairing | BLE characteristics need an encrypted, MITM-protected link with the PIN shown on the robot | `net_setup.h` |
| Release integrity | APK signed with a dedicated key; SHA-256 and signer fingerprint published on the download page | [Mobile release](17-operations/mobile-release.md) |
| Version enforcement | Mandatory-update screen below `minimumSupportedVersion` | Bootstrap |

### Mapping to OWASP MASVS v2.1 (where justified)

| MASVS group | Evidence | Assessment |
| --- | --- | --- |
| MASVS-STORAGE | Secure storage for tokens; `FLAG_SECURE` | Aligned for credentials |
| MASVS-CRYPTO | No custom cryptography in the app | Not applicable beyond platform storage |
| MASVS-AUTH | Server-side authentication; optional biometric unlock as a local gate | Aligned |
| MASVS-NETWORK | HTTPS enforced in production builds | Partial: no pinning |
| MASVS-PLATFORM | Limited permissions; App Links verified by `assetlinks.json` | Aligned |
| MASVS-CODE | Version enforcement; dependencies locked | Partial: no mobile dependency scanning job identified |
| MASVS-RESILIENCE | No obfuscation or root detection | Not implemented |
| MASVS-PRIVACY | No analytics SDK identified; notifications without medical details | Partial |

---

## 11. Database Security

| Area | Implementation | Evidence |
| --- | --- | --- |
| Platform | Supabase managed PostgreSQL (EU region); a local `postgres:18.6` container is kept only as a rollback option | [Database](04-database/README.md) |
| Connection | Session pooler (port 5432), TLS `sslmode=verify-full` with the pinned CA [`deploy/supabase-ca.crt`](../deploy/supabase-ca.crt) | Observed configuration |
| Credentials | `DATABASE_URL` in `deploy/.env` (mode restricted, FIM without content) | VPS |
| Roles | Application role from Supabase; read-only `mediane_monitor` (`pg_monitor`) for the exporter | Migrations, observability |
| Row-level security | **Not used**: isolation is enforced by the API; no `CREATE POLICY` in the migrations. The API is the only client of the database | Repository |
| ORM | Prisma 7 with the `pg` adapter; parameterised queries; raw SQL only in migrations | Repository |
| Secrets at rest | Argon2id or HMAC-SHA256 hashes for passwords and tokens; AES-256-GCM with owner ID as AAD for TOTP and device secrets | Schema header |
| Constraints | Partial unique indexes (one owner per family, one pending join request, **one active incident per driver**, **one pending car command per car**); check constraints (confidence 0–1, `deliveredAt` exactly when delivered) | Migrations |
| Audit | `audit_logs` without foreign keys, so hard deletes never erase it | Schema |
| Retention | Medical event details 90 days, incident summaries 365 days, incident locations cleared after 90 days, notifications 90 days, car timeline purged; each purge emits `privacy.medical_data_purged` | `safety-retention.service.ts` |
| Encryption at rest | Provider-managed (Supabase); not independently verified | Gap |
| Backups | Provider backups not documented; no restore test | R-20 |

### Sensitive data model

```mermaid
erDiagram
  USER ||--o| USER_PROFILE : "personal data"
  USER ||--o{ EMERGENCY_CONTACT : "third-party personal data"
  USER ||--o{ REFRESH_SESSION : "token hashes, IP, user agent"
  USER ||--o| USER_MFA : "TOTP secret (AES-256-GCM)"
  USER ||--o{ MFA_RECOVERY_CODE : "hashes"
  USER ||--o{ MEDICAL_EVENT : "health data"
  USER ||--o{ INCIDENT : "health + location data"
  INCIDENT ||--o{ INCIDENT_TIMELINE_ENTRY : "health data"
  INCIDENT ||--o{ INCIDENT_NOTIFICATION : "delivery state"
  VEHICLE_DEVICE ||--o{ MEDICAL_EVENT : "signed source"
  VEHICLE_DEVICE ||--o{ DEVICE_REQUEST_NONCE : "replay store"
  VEHICLE_DEVICE ||--o{ CAR_COMMAND : "safety command"
  VEHICLE_DEVICE ||--o{ CAR_EVENT : "car timeline"
  FAMILY ||--o{ FAMILY_MEMBER : "sharing flags + consent time"
  AUDIT_LOG }o..o{ USER : "no foreign key"
```

Full schema: [entity-relationship diagram](04-database/entity-relationship-diagram.md) and
[data dictionary](04-database/data-dictionary.md) (sensitivity class of every column).

---

## 12. Medical Data Protection and Privacy

This section describes privacy **engineering** controls. It is not a legal opinion, a data protection
impact assessment or a statement of conformity with the GDPR or Tunisian Organic Law 2004-63.

### Lifecycle of sensitive information

| Stage | What happens | Control | Evidence |
| --- | --- | --- | --- |
| Collection | Physiological signals (ECG, PPG, accelerometer, face landmarks, voice) enter the cabin unit; in the demonstration they are **replayed public datasets or simulated signals** | No real patient data in the demonstration | [AI module](08-ai/README.md) |
| Local processing | Windows, features and model scores computed on the laptop | Raw samples and normal windows stay local | `gateway/` episodes |
| AI inference | Four local models; decisions confirmed over several windows | Model hash check | `pipeline/detectors.py` |
| Transmission | Only an alarm **episode** leaves the vehicle: event type, time, confidence, optional heart rate, SpO₂ and respiratory rate, optional location, and AI provenance (model, model hash, feature and decision versions, window start and end, input kind) | HMAC-signed HTTPS; no raw signal, image, video or audio field exists in the API (`DeviceEventDto`, `AiProvenanceDto`) | DTOs in `safety/presentation/dto` |
| Storage | `medical_events`, `incidents`, timeline | Classification per column; TLS to the database | [Data dictionary](04-database/data-dictionary.md) |
| Access | Driver (`self`), opted-in family (`family`), administrators (`admin`), devices (`device`) | Global guards, ownership checks, per-member sharing flags (off by default, consent time recorded) | e2e suites |
| Emergency sharing | SMS to contacts: name, time, driver's phone number, last known position link; **no diagnosis, reading or score** | Fixed template | [Workflows](09-business-workflows/README.md#emergency-sms-content) |
| Monitoring | `privacy.medical_data_read` / `written` / `purged` events with category, scope and count, **never the data** | `@SensitiveDataAccess` on 19 routes | `sensitive-data-access.spec.ts`; lab PRV-01..07 |
| Retention | Event details 90 days, incident summaries 365 days, locations cleared after 90 days | Hourly purge jobs, each audited | `safety-retention.service.spec.ts` |
| Deletion | Soft and hard delete by an administrator; owned data cascades; the audit trail stays | No self-service deletion, no export | Gap |

### Privacy-aware data flow

```mermaid
flowchart LR
  subgraph Vehicle["Vehicle (stays local)"]
    RAW["Raw signals<br/>ECG, PPG, motion, face, voice"]
    FEAT["Windows + features"]
    DEC["Per-condition decision<br/>temporal confirmation"]
  end
  subgraph Cloud["Backend"]
    EV[("Medical event<br/>type, time, confidence,<br/>optional vitals + location")]
    INC[("Incident")]
    AUD["privacy.* events<br/>category, scope, count only"]
  end
  RAW --> FEAT --> DEC
  DEC -- "episode only, HMAC + HTTPS" --> EV --> INC
  INC -- "minimal SMS: name, time, phone, position link" --> CONTACT["Emergency contacts"]
  INC -- "opt-in sharing" --> FAM["Family members"]
  INC -- "audited reads" --> ADM["Administrators"]
  EV -. "after 90 days" .-> PURGE["Purge job<br/>privacy.medical_data_purged"]
  INC -. every read / write .-> AUD
```

### Data minimization and log hygiene

| Mechanism | Implementation | Verification |
| --- | --- | --- |
| Security events built field by field from a whitelist | `toSecurityEventRecord` never spreads objects; invalid values are dropped | Unit tests; `security-events.e2e-spec.ts` with real values |
| No passwords, tokens, cookies, signatures, nonces, bodies, names, e-mail, serials or GPS in security events | Event schema | Same |
| Pino serializers remove secrets and personal fields from operational logs | [`pino-options.ts`](../backend/src/infrastructure/logging/pino-options.ts) | `pino-options.spec.ts` |
| Caddy removes query strings, invitation codes and file names from `request.uri`, and deletes device signature and nonce headers | [`Caddyfile`](../deploy/Caddyfile) | Production: 0 lines with `?`, 0 canary |
| Metrics labels are bounded enumerations | `app-metrics.ts` | `app-metrics.spec.ts` |
| Audit metadata sanitized | [`sanitize-metadata.ts`](../backend/src/modules/audit/domain/sanitize-metadata.ts) | `sanitize-metadata.spec.ts` (R-14: `__proto__` key to triage) |

**Pseudonymisation.** Security events, metrics and the SIEM carry opaque UUIDv7 identifiers only. The
application database itself is not pseudonymised: it links health data to named accounts, as the
emergency workflow requires.

**Limits.** Reads by the database owner, Supabase operators or direct SQL bypass the API audit.
Contracts and data processing agreements with Supabase, Vercel, the VPS provider and the SMS gateway
are not documented in the repository. Detail: [privacy and compliance](11-privacy-and-compliance/README.md).

---

## 13. AI Security and Model Integrity

| Concern | Implemented protection | Evidence | Status |
| --- | --- | --- | --- |
| Training datasets | Public research datasets (CinC 2015, VTaC, PTT, Open Seizure Database, NeuroFace); the licensed NeuroFace data is kept out of Git (`AI module/dashboard_ai_models/data/` ignored) | `.gitignore`, [AI module](08-ai/README.md) | Implemented (licensing hygiene) |
| Model artifacts | Four pickle files with SHA-256 in `models/manifest.json` | Repository | Implemented |
| Model loading | `pipeline/detectors.py` refuses a file whose hash differs from the manifest, **before** unpickling | Repository; `test_observability.py` | Implemented |
| Backend allow-list | The API accepts AI detections only with one of three approved model hashes (`ai-model-manifest.ts`) | `ai-gateway.service.ts` | Implemented |
| Inference pipeline isolation | Each model in its own worker; a failing worker marks its detector unavailable | `pipeline/` | Implemented |
| Input validation (backend) | Model name, hash, versions, window times, confidence 0–1 (SQL check), input kind `REPLAY` or `SENSOR` | `AiProvenanceDto`, migration check | Implemented |
| Replay and stale data | `REPLAY` and `DELAYED` (older than 60 s) detections are recorded, never actionable | `safety.e2e-spec.ts` | Implemented, validated (CI) |
| Temporal confirmation | Seizure: two high scores in a row; cardiac: one very high or two high scores; stroke: averaged over clips; three clear windows re-arm a detector | `pipeline/`, gateway episodes | Implemented |
| False-alarm mitigation | 5 s cancel window on the dashboard before `1` is sent (`ROBOT_CANCEL_S`); driver acknowledgement in the app (20 s response window) | `server/robot_link.py`, [workflows](09-business-workflows/README.md) | Implemented |
| Explainability | Dashboard shows signals, features, per-model probabilities, thresholds and the decision | Dashboard | Implemented (not a formal XAI method) |
| Pairing change | The gateway quarantines its queue; data is never re-assigned to another driver | `gateway/outbox.py` | Implemented |

### Unresolved AI security risks

| Risk | Why it remains | Reference |
| --- | --- | --- |
| Pickle code execution | The manifest sits next to the models and is unsigned: it detects corruption, not an attacker with write access | R-34 |
| Adversarial and spoofed inputs | No adversarial testing; sensors are not authenticated (camera, microphone, electrodes) | T-14 |
| Data poisoning | Training is offline from public datasets; no provenance record of the training runs beyond the notebooks | [Model export](08-ai/model-export-from-notebooks.md) |
| Calibration and reliability | The only stored baseline (simulated signals, 2026-11-16) fails 9 quality checks; reported AUCs are not reproduced in the repository | [Model validation](08-ai/model-validation.md) |
| Unit secret on the laptop | Stored in clear | R-33 |
| Python tests not in CI | Gateway regressions could go unnoticed | G-06 |

---

## 14. Production Infrastructure Security

### Host (Observed 2026-12-07 08:34 UTC, read-only)

| Item | Observed value |
| --- | --- |
| OS | Ubuntu 24.04.5 LTS, kernel 6.8.0-147 |
| Resources | 2 vCPU, 3.8 GiB RAM, **no swap** |
| Firewall | UFW active; default deny incoming and routed; `22/tcp LIMIT`, `80/tcp` and `443/tcp` allowed (IPv4 and IPv6); one rule allowing Prometheus to node-exporter on the `br-mediane-host` bridge only |
| SSH | `passwordauthentication no`, `kbdinteractiveauthentication no`, `pubkeyauthentication yes`, **`permitrootlogin without-password`**, **`x11forwarding yes`**, `maxauthtries 6` |
| fail2ban | `sshd` jail; 233 bans in total, 12 active at inspection |
| MAC | AppArmor loaded, 118 profiles |
| Updates | Unattended upgrades enabled (`Update-Package-Lists 1`, `Unattended-Upgrade 1`) |
| TLS | Let's Encrypt certificate obtained by Caddy, valid until 2027-02-15; TLS 1.3 observed (2026-12-06) |
| Overlay | Tailscale 1.106.3 |
| Wazuh agent | 4.14.11; **`status='disconnected'`** since the last acknowledgement at 2026-12-06 21:35 UTC (the SOC VM was off or unreachable) |
| Deployed code | `/opt/mediane` at `741523d`; API image `cabinguard-backend:sha-741523d` pinned by digest |

### Containers (Observed 2026-12-07)

| Service | Hardening observed | Memory limit | Published |
| --- | --- | --- | --- |
| `api` | User `65532:65532`, read-only root, `cap_drop ALL`, no added capability, `no-new-privileges`, not privileged | **None** | No |
| `caddy` | `cap_drop ALL` + `NET_BIND_SERVICE`, `no-new-privileges` | **None** | 80, 443 (TCP) |
| `grafana` | Read-only root, capabilities dropped (Repository) | Yes | Loopback port 3101 only |
| Prometheus, Alertmanager, Loki, Alloy, exporters, socket proxy | Pinned by digest, read-only root, `cap_drop ALL`, memory limits (Repository) | Yes | No |

Eleven containers run; Docker reaches Alloy through a filtering socket proxy, not the raw socket.

| Docker network | Internal | Use |
| --- | --- | --- |
| `edge` | No | Caddy ↔ API; API egress (database, SMS, e-mail) |
| `data` | Yes | Bundled PostgreSQL (unused in production) |
| `monitoring` | Yes | Scraping and log collection |
| `hostmetrics` | No (fixed /28) | Prometheus → node-exporter |
| `observability-egress` | No | Probes, alert e-mail, exporter to the managed database |

### Secrets and filesystem

| Secret | Storage | Protection |
| --- | --- | --- |
| API secrets (JWT, cipher keys, database URL, SMS and SMTP keys) | `deploy/.env` and Docker secret files in `/opt/mediane/deploy/secrets` | Outside Git; FIM real time on `secrets/` and scheduled on `.env`, both without content capture (`nodiff`) |
| Security log directory | `/var/log/mediane/api` `root:65532 0750`, file `0640` | API can append but not create, rename or delete |
| TLS keys | `caddy-data` volume | Docker volume |
| Agent key | `/var/ossec/etc/client.keys` | Root only (not read) |

### Reverse proxy

[`deploy/Caddyfile`](../deploy/Caddyfile): automatic HTTPS, `Server` header removed, request bodies
capped (10 MB, 64 KB on device routes), `/metrics` answered 404, sanitized JSON access log, separate
SIEM log snippet [`siem-access-log.caddy`](../deploy/caddy/siem-access-log.caddy). Caddy does not
trust client `X-Forwarded-For`; the API trusts exactly one proxy hop (`TRUST_PROXY=1`).

### Secure production deployment

```mermaid
flowchart TB
  NET(("Internet"))
  subgraph VPS["Production VPS — UFW default deny"]
    direction TB
    subgraph EDGE["Docker network edge"]
      CAD["caddy :80 :443<br/>cap NET_BIND_SERVICE only"]
      API["api (distroless, uid 65532,<br/>read-only, cap_drop ALL)"]
    end
    subgraph MON["Docker network monitoring (internal)"]
      PROM["Prometheus"] --- LOKI["Loki"] --- ALLOY["Alloy"]
      AM["Alertmanager"] --- GRAF["Grafana 127.0.0.1:3101"]
    end
    LOGS[("/var/log/mediane<br/>security.jsonl, access.jsonl")]
    AGENT["Wazuh agent (native, root)<br/>FIM, SCA, rootcheck, syscollector"]
    SSH["sshd: keys only, fail2ban, UFW LIMIT"]
  end
  NET -- "443/80" --> CAD --> API
  NET -- "22" --> SSH
  API -- "TLS verify-full" --> SUPA[("Supabase")]
  API --> LOGS
  CAD --> LOGS
  LOGS --> AGENT
  AGENT -- "Tailscale, TCP 1514" --> SOC["SOC VM"]
  API -. ":9464 metrics" .-> PROM
  GHCR["GHCR: signed images"] -- "pull by digest after cosign verify" --> API
```

Findings: key-based root login and X11 forwarding allowed (R-21), no swap and no memory limit on
`api` and `caddy` (R-22), no off-host backup of uploads and configuration (R-20). Detail:
[infrastructure](12-infrastructure/README.md).

---

## 15. Tailscale and Network Segmentation

| Item | Production VPS | SOC VM | Evidence |
| --- | --- | --- | --- |
| Tailscale | 1.106.3, native client | 1.106.3, native client | Observed 2026-12-06/07 |
| Peer link | `active; direct` (2026-12-06) | Same | Observed 2026-12-06 |
| Wazuh role | Agent connects to the manager's **tailnet address**, TCP 1514 | Manager publishes 1514 **on its tailnet address only** | SOC sockets, export |
| Dashboard | — | `127.0.0.1:443` only | SOC sockets |
| Manager API 55000, indexer 9200, enrollment 1515 | — | Not published on the host | SOC sockets, export |
| SSH | 22 on all interfaces (Internet, rate limited) | 22 on all interfaces (VMware NAT and tailnet) | Observed |
| Tailnet policy | Working copy on the SOC grants **one flow**: production → SOC `tcp:1514` | Same file | SOC export; **applied policy not evidenced** |

```mermaid
flowchart LR
  subgraph Internet
    ANY["Any Internet host"]
  end
  subgraph Tailnet["Tailscale tailnet (WireGuard)"]
    VPS["Production VPS<br/>agent 001"]
    SOC["SOC VM<br/>manager :1514 (tailnet IP)"]
    OTHER["Other tailnet devices"]
  end
  subgraph SOCDOCKER["SOC Docker network"]
    MGR["manager 1515, 1516, 55000"]
    IDX["indexer 9200"]
    DSH["dashboard 5601 → 127.0.0.1:443"]
  end
  ANY -- "443, 80 allowed; 22 rate-limited" --> VPS
  ANY -. "no route (NAT)" .-> SOC
  VPS -- "allowed: tcp 1514" --> SOC
  OTHER -. "policy not evidenced (SSH 22 listens)" .-> SOC
  SOC --- MGR --- IDX --- DSH
```

### Allowed and denied traffic

| Source → destination | Port | Expected | Evidence |
| --- | --- | --- | --- |
| Internet → VPS | 443, 80 | Allowed | UFW, observed |
| Internet → VPS | 22 | Allowed, rate-limited, keys only | UFW `LIMIT`, sshd |
| Internet → VPS | Any other (Grafana 3101, metrics 9464, node-exporter 9100) | Denied | UFW default deny; Grafana on loopback |
| Internet → SOC | Any | No route | NAT, no public port |
| VPS → SOC (tailnet) | 1514 | Allowed | Agent connected until 2026-12-06 21:35 UTC |
| VPS → SOC | 1515, 55000, 9200 | Denied (not listening on the host) | SOC sockets |
| Any → SOC dashboard | 443 | Loopback only | SOC sockets |
| Other tailnet devices → VPS or SOC SSH | 22 | **Unknown**: depends on the applied policy | Gap (R-24) |

**Encryption is not authorization.** WireGuard encrypts and authenticates nodes, and Wazuh adds AES
per agent, but which node may reach which port is decided by the tailnet policy and the host
firewalls. Only the SOC working copy of the policy is evidenced; the policy applied in the admin
console, key expiry and tailnet membership are not. No connectivity matrix test was run. Detail:
[Tailscale architecture](12-infrastructure/tailscale-architecture.md).

---

## 16. DevSecOps and Software Supply Chain Security

```mermaid
flowchart LR
  DEV["Pull request / push to main"] --> CI["ci.yml<br/>lint, types, unit + e2e (PostgreSQL),<br/>web, mobile, Playwright, observability"]
  DEV --> SEC["security.yml<br/>Gitleaks, CodeQL, Semgrep,<br/>Trivy fs + IaC, dependency review, pre-commit"]
  DEV --> CON["containers.yml<br/>build backend, migrate, web;<br/>Trivy image scan"]
  CON -- "main and tags only" --> PUB["Push to GHCR by digest<br/>SBOM (SPDX + BuildKit), provenance,<br/>cosign keyless signature, attestations,<br/>self-verification"]
  PUB --> VERIFY["Manual: cosign verify +<br/>gh attestation verify"]
  VERIFY --> PRE["deploy/siem/preflight.sh<br/>(read-only host checks)"]
  PRE --> DEPLOY["deploy.sh with pinned digests<br/>migrate, then api"]
  DEPLOY --> POST["Health checks, 15-minute watch,<br/>rollback to previous digests"]
  CRON1["Daily"] --> RESCAN["Re-scan published images"]
  CRON2["Nightly"] --> DAST["dast.yml: OWASP ZAP<br/>on an isolated production-mode stack"]
  CRON3["Weekly"] --> SEC
  SEC --> CS[("Code scanning (SARIF)")]
  CON --> CS
  RESCAN --> CS
  DAST --> CS
```

### Tools

| Tool | Integration | Trigger | Target | Evidence produced | Failure behaviour | Blocking? |
| --- | --- | --- | --- | --- | --- | --- |
| Gitleaks | `security.yml` | PR, push, weekly, manual | Git history and changes | SARIF → code scanning | Exit 0 in audit mode | **Audit only** (`SECURITY_GATE_MODE` unset) |
| CodeQL | `security.yml` | Same | JavaScript/TypeScript, Actions | Code scanning | Audit mode | **Audit only** |
| Semgrep OSS | `security.yml` | Same | Source code | Code scanning | Audit mode | **Audit only** |
| Trivy filesystem | `security.yml` | Same | Lock files, Dockerfiles, Compose | Code scanning | `exit-code` 0 unless `enforce` | **Audit only** |
| Trivy image | `containers.yml` | Image builds, daily rescan | Published images (high, critical) | Code scanning `trivy-published-*` | Same | **Audit only** |
| Dependency review | `security.yml` | Pull requests | New dependencies | PR check | Fails on high severity or denied licences | **Blocking on PRs** |
| OWASP ZAP | `dast.yml` | Nightly, manual | API and console built from the commit, isolated network | SARIF + report artifact | `SECURITY_GATE_MODE` default `audit` | **Audit only** |
| GitHub secret scanning | Repository setting | Every push | Pushes | Security tab; push protection on | Push blocked by push protection | Blocking (push protection) |
| SBOM | `containers.yml` | Publishing | Images | SPDX artifact + attestation | Build fails if generation fails | — |
| Cosign | `containers.yml` | Publishing | Images | Keyless signature (Sigstore, OIDC identity of the workflow) | Self-verification step | — |
| SLSA provenance | `actions/attest` | Publishing | Images | Provenance attestation in the registry | Self-verification step | — |

`SECURITY_GATE_MODE` is **not set** as a repository variable (verified 2026-12-07 with
`gh variable list`), so every scanner above except dependency review runs in **audit mode**
(`ENFORCE: ${{ vars.SECURITY_GATE_MODE == 'enforce' }}` in the workflows). Workflow success therefore
does not mean "no findings".

### Open code-scanning alerts (GitHub API, 2026-12-07)

| Tool | Open | Severity |
| --- | --- | --- |
| Trivy | 149 | high 16, medium 104, low 26, note 3; no critical |
| ZAP | 30 | warning 10 (CSP `unsafe-inline`), informational 20 |
| Semgrep | 17 | error 5, warning 12 |
| CodeQL | 15 | high 14, medium 1 |
| Gitleaks | 6 | warning 6 |
| **Total** | **217** | None triaged formally |

**Secret-scanning findings.** The six Gitleaks alerts (rule `generic-api-key`) point to
`docs/DEPLOYMENT_VERCEL_VPS.md` (a document removed by PR #13), `firmware/test_tls/test_tls.ino`
(placeholder Wi-Fi value in a bench sketch) and three test files (`pino-options.spec.ts`,
`cli.test-env-spec.ts`, `env.validation.spec.ts`). None was found to be a real credential (values not
reproduced). GitHub secret scanning lists **no alert**. Separately, the ESP-NOW keys and the BLE PIN
are real, intentionally hard-coded prototype secrets in public sources (R-30), which pattern-based
scanners do not flag.

### Deployment integrity

| Step | Control | Evidence |
| --- | --- | --- |
| Pinning | Actions by full SHA; base images and infrastructure images by digest; production `BACKEND_IMAGE`/`MIGRATE_IMAGE` as `:sha-<commit>@sha256:<digest>` | Repository; VPS 2026-12-07 |
| Verification | `cosign verify` (cosign ≥ 3) with the workflow identity and `gh attestation verify` | Passed on 2026-12-05 (Historical) |
| Preflight | [`deploy/siem/preflight.sh`](../deploy/siem/preflight.sh): containers healthy, timer, agent, SSH configuration, Prometheus rules (read-only) | 16/16 checks in its harness (Historical) |
| Post-deployment | Health probes and a 15-minute watch | 15/15 checks 200, 0 5xx; 7.1 s unavailability (Historical 2026-12-05) |
| Rollback | Previous digests noted before each deployment; `deploy.sh` with the old digests | [Deployment runbook](17-operations/deployment-runbook.md) |

**Signed images are not signed firmware.** Cosign signatures and SLSA provenance cover the three
container images only. The ESP32 firmware and the Python cabin-unit software have no signed release
artifacts and no secure update path.

Gaps: no branch protection or ruleset on `main` (R-01, verified 2026-12-07: "Branch not protected"),
Dependabot security updates off (R-05), Python AI tests and firmware builds not in CI, signature
verification not enforced by the VPS at pull time.

---

## 17. Security Observability

**Observability versus SIEM.** Observability answers "is the service healthy, and why is it slow or
failing?" from metrics and operational logs. The SIEM answers "is someone attacking or abusing it?"
from dedicated, schema-stable security events. Mediane keeps both pipelines **separate**: Pino stdout
logs go to Loki through Alloy; the two security JSONL files go to Wazuh only.

| Component | Role | Security relevance |
| --- | --- | --- |
| Prometheus | Scrapes the API (internal listener `:9464`), Caddy, node-exporter, postgres-exporter, blackbox probes | Security metrics and alert rules |
| Alertmanager | Routes alerts by e-mail | Notification of security alerts |
| Loki + Alloy | Operational logs of every container (Docker `local` driver) | Investigation by `request_id` |
| Grafana | Dashboards, loopback only | — |
| Exporters | node-exporter (host), postgres-exporter (read-only `pg_monitor` role), blackbox (HTTPS probes, certificate expiry) | `TlsCertificateExpiringSoon`, `ProbeFailed` |
| Health checks | API `/api/v1/health`, container health checks | Deployment watch |

36 Prometheus alert rules in six files ([`observability/prometheus/rules/`](../observability/prometheus/rules/security.yml)),
tested with `promtool` in CI:

| File | Alerts with a security meaning |
| --- | --- |
| `security.yml` (7) | `LoginFailureSpike`, `MfaFailureSpike`, `RefreshTokenReuseDetected`, `DeviceReplayDetected`, `DeviceSignatureFailures`, `DeviceClockDrift`, `AccessDeniedSpike` |
| `siem.yml` (4) | `SecurityEventsDropped` (first dropped event), `SecurityLogSilent`, `SecurityLogDisabled`, `HostDiskWillFillIn24h` |
| `application.yml`, `emergency.yml`, `infrastructure.yml`, `ai.yml` (25) | `ApiRateLimitingSpike`, `EmergencyNotificationFailed`, `EmergencyOutboxStuck`, `MedicalEventsRejected`, `TlsCertificateExpiringSoon`, `HostOomKill`, `AiModelIntegrityFailure`, … |

Security logging metrics: `mediane_security_events_written_total{category,outcome}`,
`mediane_security_events_dropped_total{reason}` (exported at 0 from start-up), and
`mediane_security_log_enabled`. Detail: [observability](14-observability/README.md).

Limit: there is **no alert on the Wazuh agent disconnecting**; the disconnection observed on
2026-12-07 raised no notification.

---

## 18. Wazuh SIEM Architecture and Deployment

### Deployment summary

| Item | Value | Evidence class |
| --- | --- | --- |
| Product | Wazuh 4.14.11 (manager, indexer, dashboard images `wazuh/wazuh-*:4.14.11`) | Observed (export) |
| Dashboard base | OpenSearch Dashboards 2.19.7 | Reported (build string not captured in the export) |
| Host | Dedicated Ubuntu 24.04.3 VM under VMware Workstation, 6 vCPU, 10 GiB RAM (about 5 GiB used) | Observed 2026-12-06 |
| Topology | Docker Compose, single node (cluster daemon stopped) | Observed (export) |
| Agent | Native package 4.14.11 on the production VPS, **ID 001**, groups `default` and `mediane-prod` | Observed (export, agent) |
| Transport | Agent → manager TCP 1514 over Tailscale; Wazuh AES message encryption with the per-agent key | Observed |
| Response | Active Response disabled on the agent, not configured on the manager | Observed (export) |

### Component responsibilities

| Component | Responsibility | Network exposure | Storage |
| --- | --- | --- | --- |
| `wazuh-manager` | Receives agent events (`remoted`), decodes, applies the 56 Mediane rules (`analysisd`), keeps agent state (`wazuh-db`), serves the manager API (`apid`), enrols agents (`authd`), runs vulnerability detection (`modulesd`) | 1514/tcp on the VM's tailnet address only; 1515, 1516 and 55000 inside the Docker network | Configuration, rules, logs, queues and agent keys in named volumes |
| `wazuh-indexer` | Stores alerts in `wazuh-alerts-*` and state indices | None (9200 inside the Docker network) | Indexer data volume; JVM heap 1 GiB |
| `wazuh-dashboard` | Search, visualizations, SOC dashboards | `127.0.0.1:443` → 5601 only | Dashboard settings volume |

### Trust relationships and certificates

| Relationship | Mechanism | Evidence |
| --- | --- | --- |
| Agent ↔ manager | Enrollment once through `authd` (no password, but port 1515 never published outside the container network); afterwards a per-agent key in `client.keys`, AES-encrypted messages on TCP 1514 | Export (`ossec.conf`, sockets); key files not read |
| Manager → indexer, dashboard → indexer | TLS 1.2 with certificates from the Wazuh certificate generator (internal CA) | Export (indexer configuration working copy); certificates excluded from the export |
| Analyst → dashboard | TLS on loopback; sessions expire after 15 min; multitenancy off; reached from the VM console or an SSH tunnel | Export, sockets |
| Network | Tailscale (WireGuard) between the two nodes; policy working copy allows only production → SOC `tcp:1514` | Export; applied policy not evidenced |

### Persistence, configuration and collection

- **Volumes.** 14 named Docker volumes (manager configuration, logs, queues, integrations, indexer
  data, dashboard settings). No backup of these volumes is documented.
- **Centralized configuration.** Group `mediane-prod` holds the shared FIM settings
  ([section 19](#19-endpoint-security-monitoring)) and an `<agent_config>` limited to the production
  agent's name with two `<localfile>` entries (`log_format json`), labelled `mediane_stream=api-security`
  and `mediane_stream=caddy-access`. The agent reported "configuration synchronized" (export).
- **Logcollector.** Reads the two JSONL files, the systemd journal and `dpkg.log`. Counters on
  2026-12-06: `security.jsonl` events 4 → 15 during the campaign, 0 drops; `access.jsonl` 0 drops.
- **Indexing.** Alerts at level ≥ 3 are written to `alerts.json` and indexed in `wazuh-alerts-*` (the
  index pattern used by every dashboard). `logall` is off: events below the alert threshold are not
  archived.
- **Retention.** No index state management policy exists: alerts stay until someone deletes them (R-25).
- **Resources.** No memory limit on the three containers; indexer heap 1 GiB.
- **Agent buffering.** Client buffer of 5,000 events at 500 events per second; reconnection every 60 s.
  Events beyond the buffer are lost while the manager is unreachable.
- **Availability dependency.** The SOC exists only while the workstation hosting the VM is on. On
  2026-12-07 the agent showed `status='disconnected'`, last acknowledgement 2026-12-06 21:35 UTC
  (Observed). No alert fires on this condition (R-23).

### SIEM architecture

```mermaid
flowchart LR
  subgraph PROD["Production VPS"]
    direction TB
    SJ[("security.jsonl<br/>0640 65532:65532")]
    AJ[("access.jsonl<br/>0640 root")]
    JR["journald, dpkg.log"]
    FIMSRC["/etc, /opt/mediane/deploy,<br/>secrets, systemd units"]
    subgraph AGENT["Wazuh agent 001 (native, root)"]
      LC["logcollector (json)<br/>labels api-security / caddy-access"]
      SC["syscheck (FIM)"]
      SCA["SCA (CIS Ubuntu 24.04)"]
      RC["rootcheck"]
      SY["syscollector"]
      BUF["client buffer<br/>5,000 events"]
    end
    SJ --> LC
    AJ --> LC
    JR --> LC
    FIMSRC --> SC
    LC --> BUF
    SC --> BUF
    SCA --> BUF
    RC --> BUF
    SY --> BUF
  end
  BUF -- "TCP 1514, AES per agent key<br/>inside Tailscale (WireGuard)" --> REM
  subgraph SOCVM["SOC VM (VMware, Ubuntu 24.04, 6 vCPU, 10 GiB)"]
    direction TB
    subgraph MGR["wazuh-manager 4.14.11"]
      REM["remoted :1514<br/>tailnet address only"]
      AN["analysisd<br/>JSON decoder + 56 Mediane rules<br/>8 correlation rules"]
      VD["vulnerability detection"]
      GRP["group mediane-prod<br/>shared agent.conf"]
      AUTHD["authd :1515<br/>not published"]
    end
    IDX[("wazuh-indexer<br/>wazuh-alerts-*<br/>TLS 1.2, no ISM policy")]
    DSH["wazuh-dashboard<br/>127.0.0.1:443"]
    REM --> AN --> IDX
    VD --> IDX
    IDX --> DSH
    GRP -. "configuration sync" .-> REM
  end
  ANALYST(("Analyst")) -- "VM console or SSH tunnel" --> DSH
```

Detail: [SIEM architecture](15-siem-and-soc/siem-architecture.md),
[SOC platform](15-siem-and-soc/wazuh-soc-platform.md), [agent deployment](15-siem-and-soc/wazuh-agent-deployment.md).

---

## 19. Endpoint Security Monitoring

Configuration is **Observed** on the VPS and in the `mediane-prod` group of the export. Results (FIM
alerts, SCA score, vulnerability list, rootcheck findings) live on the manager and **were not
exported**: they are reported here as gaps, not as results.

### File integrity monitoring

| Scope | Mode | Content captured |
| --- | --- | --- |
| `/etc`, `/usr/bin`, `/usr/sbin`, `/bin`, `/sbin`, `/boot` | Scheduled, every 12 h and at start | Default |
| `/opt/mediane/deploy/Caddyfile`, `compose.prod.yaml`, `.env` | Scheduled | No (`report_changes="no"`, `.env` in `nodiff`) |
| `/opt/mediane/deploy/secrets` | **Real time** | No (`nodiff`) |
| `/opt/mediane/observability/alloy` | Real time | No |
| `/etc/ssh`, `/etc/sudoers.d`, `/etc/ufw`, `/etc/fail2ban`, `/etc/docker` | Real time | No (`/etc/ssh` in `nodiff`) |
| `/etc/systemd/system` | Real time | No |
| `/var/lib/mediane-fim-test` | Real time | No (controlled test directory) |

Verified configuration excerpt (shared group configuration, sanitized):

```xml
<syscheck>
  <directories realtime="yes" report_changes="no">/opt/mediane/deploy/secrets</directories>
  <directories realtime="yes" report_changes="no">/etc/ssh,/etc/sudoers.d,/etc/ufw,/etc/fail2ban,/etc/docker</directories>
  <nodiff>/opt/mediane/deploy/.env</nodiff>
  <nodiff>/etc/shadow</nodiff>
  <max_eps>50</max_eps>
</syscheck>
```

**Sensitive file protection.** A change to a secret file or `.env` raises an alert with hashes, size,
owner and permissions, never the content, so the SIEM never stores a secret. **Exclusions**: Docker
volumes, container root filesystems, `/var/log/mediane` (append-only logs) and the application
checkout outside the listed files.

### Other agent modules

| Module | Configuration | Results |
| --- | --- | --- |
| SCA | Enabled, scan at start; the manager selects the CIS Ubuntu Linux 24.04 policy | **Not exported** (score and failed checks unknown). An enabled SCA is not CIS compliance |
| Rootcheck | Every 12 h; ignores `/var/lib/containerd` and `/var/lib/docker/overlay2` | Not exported |
| Syscollector | Packages, ports, processes, groups | Feeds vulnerability detection |
| Vulnerability detection | Enabled on the manager | **Not exported**. A package flagged by Wazuh is a **candidate finding**, not a confirmed exploitable vulnerability: exposure must be assessed per package. Container packages are covered by Trivy, not syscollector |
| SSH, sudo and PAM events | Read from the systemd journal and decoded by the stock Wazuh rule set | Stock rules only; no Mediane rule; no exported result |

Host facts used alongside the agent (Observed 2026-12-07): fail2ban `sshd` jail with 233 bans in total
(159 on 2026-12-06), 12 active; SSH key-only authentication; root login with a key and X11 forwarding
still allowed (R-21). Detail: [endpoint security](15-siem-and-soc/endpoint-security.md).

---

## 20. Application Security Logging

### Event model

The API writes one JSON line per security fact, schema `mediane.security/1`, to
`/var/log/mediane/api/security.jsonl` (stream label `api-security`). Caddy writes a sanitized access
log to `/var/log/mediane/caddy/access.jsonl` (`caddy-access`). Both are independent of the Pino
operational logs.

| Aspect | Implementation |
| --- | --- |
| Producers | `SecurityLogger` ([`security-logger.ts`](../backend/src/infrastructure/security-events/security-logger.ts)), fed by the device guard and the exception filter (edge events), the audit service (mirrored audit actions) and the `@SensitiveDataAccess` interceptor (privacy events) |
| Record builder | [`security-event.ts`](../backend/src/infrastructure/security-events/security-event.ts) `toSecurityEventRecord`: whitelist, field by field, never an object spread |
| Catalog | **74 actions** in 10 categories, **99 reasons** ([`CATALOG.md`](../deploy/wazuh/CATALOG.md), generated by `npm run siem:artifacts`) |
| Severity semantics | `info` 30 actions, `low` 21, `medium` 20, `high` 3 (`iot.replay_detected`, `security.refresh_token_reuse_detected`, `system.admin_bootstrapped`); `critical` defined, unused. Proposed Wazuh mapping info 3, low 5, medium 8, high 12 |
| `request_id` | `^[A-Za-z0-9._-]{1,64}$`; joins the SIEM, Loki and the audit trail |
| `actor`, `target`, `device` | Type plus opaque UUID; any non-UUID value dropped |
| `source.ip` | Client address after one trusted proxy hop; `::ffff:` removed; validated with `net.isIP` |
| `event.outcome` | `success` / `failure`; failures written immediately (survive a rollback), successes after commit |
| `http.route` | Route template only (`/admin/users/:userId`), never the URL or query |
| Never written | Bodies, medical payloads, signatures, nonces, secrets, tokens, cookies, headers, user agents, e-mail, names, serials, GPS |
| File permissions | Directory `root:65532 0750`; file `0640 65532:65532`; the API can append but not create, rename or delete |
| Rotation | Hourly systemd timer, logrotate rename + `create 0640` (never `copytruncate`), `maxsize 20M`, 14 files |
| Reopening | The writer detects the new inode within one second, or on SIGHUP, and reopens |
| Atomicity | One `write(2)` per line on an `O_APPEND` descriptor |
| Failure handling | `emit` never throws; one retry after reopening, then the line is dropped and `mediane_security_events_dropped_total{reason}` incremented; alert `SecurityEventsDropped` on the first drop |
| Caddy | Query strings, invitation codes and file names masked; headers, TLS details and `user_id` removed; `roll_size 20MiB`, 10 files, 14 days |

### Event pipeline

```mermaid
sequenceDiagram
  autonumber
  participant C as Client
  participant CD as Caddy
  participant G as Guards / filter / interceptor
  participant SL as SecurityLogger
  participant F as security.jsonl
  participant A as Wazuh agent 001
  participant M as Wazuh manager
  participant I as Indexer
  C->>CD: HTTPS request (X-Request-Id)
  CD->>CD: Write sanitized line to access.jsonl
  CD->>G: Forward (one trusted hop)
  G->>SL: emit(action, reason, actor, route, request_id)
  SL->>SL: toSecurityEventRecord (whitelist, validation)
  alt failure event
    SL->>F: append now (O_APPEND, one write)
  else success event
    SL->>F: append after the DB commit
  end
  SL-->>SL: events_written_total += 1 (or dropped_total on error)
  A->>F: logcollector reads new lines (json)
  A->>M: TCP 1514 over Tailscale (label api-security)
  M->>M: JSON decoder, rule 100100 (schema) then child rule
  M->>I: alert at level ≥ 3 in wazuh-alerts-*
```

### Sanitized examples

From the generated samples (synthetic values, documentation address ranges):

```json
{"schema":"mediane.security/1","@timestamp":"2026-12-03T10:00:25.000Z","service":"mediane-api",
 "event":{"action":"http.csrf_rejected","category":"access","outcome":"failure","severity":"medium","reason":"csrf_validation_failed"},
 "request_id":"smpl-0024","source":{"ip":"192.0.2.66"},"actor":{"type":"ANONYMOUS"},
 "http":{"method":"POST","route":"/api/v1/auth/logout","status":403}}
```

```json
{"schema":"mediane.security/1","@timestamp":"2026-12-03T10:00:28.000Z","service":"mediane-api",
 "event":{"action":"privacy.medical_data_read","category":"privacy","outcome":"success","severity":"info"},
 "request_id":"smpl-0027","source":{"ip":"203.0.113.10"},
 "actor":{"type":"USER","id":"01a23c00-0000-7000-8000-00000000d001"},
 "target":{"type":"INCIDENT","id":"01a23c00-0000-7000-8000-00000000c001"},
 "http":{"method":"GET","route":"/api/v1/safety/incidents/:incidentId"},"data":{"category":"incident","scope":"self"}}
```

```json
{"level":"info","ts":1796292300.75,"logger":"http.log.access.siem","msg":"handled request",
 "request":{"remote_ip":"192.0.2.66","client_ip":"192.0.2.66","proto":"HTTP/2.0","method":"POST",
 "host":"api.example.test","uri":"/api/v1/auth/login"},"duration":0.004213,"size":98,"status":401}
```

The production alerts of 2026-12-06 carry the same structure; the export kept only rule, level,
`request_id`, action and reason (for example `cmp-…-P-IOT-04`, `iot.auth_failed`, `stale_timestamp`,
rule 100131, level 8). Detail: [application security events](15-siem-and-soc/application-security-events.md),
[log collection and rotation](15-siem-and-soc/log-collection-and-rotation.md).

---

## 21. Detection Engineering

### Verified baseline

| Item | Reported | Verified | Source |
| --- | --- | --- | --- |
| Custom rules | 56 | **56** in 9 files (`0100`–`0910`) | Deployed XML (export) |
| Correlation (frequency) rules | 8 | **8** (100180–100187) | Deployed XML |
| Synthetic tests | 74 passed | **74 / 74** (58 single-line + 8 positive and 8 negative correlation cases) | `extended-rules/results.json` |
| Rules with production evidence | — | **9** validated, 1 received but not attributable (100171) | Alerts of 2026-12-06 |
| Rules never tested | — | **13** | Results file vs XML |
| MITRE mapping in XML | — | **1** rule (100180 → T1110) | Deployed XML |

Every rule descends from parent 100100 (`schema` = `mediane.security/1`, level 0) or 100170 (Caddy
logger, level 0), so a Pino line or an older schema can never match (negative samples 4 and 5).

### Coverage by domain

| Domain | Rules | Detected behaviour |
| --- | --- | --- |
| IAM | 100110, 100111, 100116–100118, 100120–100122 | Login failure and success, password change, session revocation, identity lifecycle, hard deletion, administrator bootstrap (level 12) |
| MFA | 100112, 100113, 100115, 100119 | Failed code, recovery code used, MFA disabled or reset, configuration change |
| Refresh-token abuse | 100114 (level 12) | Reuse of a rotated refresh token after the 10 s grace |
| IoT authentication | 100131, 100133, 100134 | Malformed, unknown device, stale timestamp, bad signature; address lock-out; quota |
| Replay | 100130 (level 10) | Nonce already used |
| Insecure transport | 100132 | Device request over plain HTTP |
| Device lifecycle | 100135–100138 | Secret rotation, revocation or deletion, other lifecycle changes, connection |
| API abuse | 100150, 100152 | 403 access denied, 429 rate limit |
| CSRF | 100151 | Missing or invalid double-submit token |
| Medical privacy | 100160–100167 | Failed reads, audited reads and writes, administrator reads, bulk reads ≥ 100 rows (level 10), purges, deletion or export |
| Caddy access | 100171–100176 | 401, 429, scanner paths, invitation 404, 403, 5xx |
| Business | 100190–100196 | Operational audit of access, account, family and safety actions (levels 3–8) |
| Temporal correlation | 100180–100187 | See below |

### Correlation rules (verified against the deployed XML)

| Rule | Level | Detection | Base rule | Threshold (XML) | Grouping field (XML) | Reported threshold | Matches report |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 100180 | 10 | Repeated authentication failures | 100110 | 5 in 60 s | `source.ip` | 5 / 60 s | Yes |
| 100181 | 12 | Repeated IoT replay attempts | 100130 | 3 in 60 s | `device.id` | 3 / 60 s | Yes |
| 100182 | 10 | Repeated MFA failures | 100112 | 5 in 120 s | `actor.id` | 5 / 120 s | Yes |
| 100183 | 10 | Repeated IoT authentication failures | 100131 | 10 in 60 s | `source.ip` | 10 / 60 s | Yes |
| 100184 | 10 | Repeated HTTP access denials | 100150 | 10 in 300 s | `actor.id` | 10 / 300 s | Yes |
| 100185 | 10 | Repeated failed medical reads (IDOR pattern) | 100160 | 5 in 300 s | `actor.id` | 5 / 300 s | Yes |
| 100186 | 10 | Repeated scanner paths | 100173 | 4 in 60 s | `request.client_ip` | 4 / 60 s | Yes |
| 100187 | 10 | Repeated missing invitation codes | 100174 | 5 in 300 s | `request.client_ip` | 5 / 300 s | Yes, but see gap below |

**Matching behaviour observed in production.** When the threshold is reached, the correlation alert
**replaces** the base alert for the triggering event: the fifth failed sign-in of P-IAM-04 produced
100180 instead of a fifth 100110; the fourth matching scanner request produced 100186 instead of a
fourth 100173.

**Constraints from the application.** The login limiter (5 per 60 s per address and route) means a
sixth attempt yields `http.rate_limited`, not a login failure, so 100180 sees at most 5 failures per
minute and fires exactly at the limit. An MFA challenge accepts 5 codes and the sixth attempt writes
no event, so 100182 must fire at ≤ 5. Web-console traffic reaches Caddy through Vercel, so per-address
rules group many browsers.

### Correlation workflow

```mermaid
sequenceDiagram
  autonumber
  participant ATK as Client (same address)
  participant API as API
  participant LOG as security.jsonl
  participant AN as analysisd
  participant IDX as wazuh-alerts-*
  loop attempts 1 to 4 within 60 s
    ATK->>API: POST /auth/login (wrong password)
    API-->>ATK: 401 INVALID_CREDENTIALS
    API->>LOG: security.login_failed (source.ip)
    LOG->>AN: event
    AN->>AN: 100100 → 100110, counter[source.ip] += 1
    AN->>IDX: alert 100110 (level 5)
  end
  ATK->>API: attempt 5
  API-->>ATK: 401
  API->>LOG: security.login_failed
  LOG->>AN: event
  AN->>AN: 100110 matched, 5 in 60 s same source.ip → 100180
  AN->>IDX: alert 100180 (level 10, T1110)
  ATK->>API: attempt 6
  API-->>ATK: 429 (blocked 300 s)
  API->>LOG: http.rate_limited
  LOG->>AN: event
  AN->>IDX: alert 100152 (level 5)
```

### Gaps found with the production evidence

| Gap | Evidence | Recommendation |
| --- | --- | --- |
| 100173 lists only `/.env`, `/.git…`, `/wp-login.php`, `/actuator…`; six scanner paths of P-CAD-04 raised nothing | 4 × 100173 + 1 × 100186 for 11 requests | Extend the path list and add samples |
| 100174 / 100187 expect a **404** on `/families/invites/:code`; without a session the API answers **401** | P-CAD-05: no 100174/100187, only generic 100171 | Add a 401 variant for the invitation route |
| 13 rules never tested: 100117, 100119, 100120, 100137, 100138, 100166, 100167, 100190, 100192–100196 | Results file | Add samples, then run `wazuh-logtest` |
| Only one rule carries MITRE data | XML | Review candidates: T1110 (100112, 100182), T1550 (100114), T1595 (100173, 100186) |

### Rule catalog

Generated from the deployed XML and the synthetic results of the SOC export (2026-12-06). "Candidate"
MITRE entries are proposals, not deployed mappings. Validation values: *Production* = alert observed
for a campaign request; *Synthetic only* = `wazuh-logtest` case passed; *Not tested* = no case.

| Rule | Level | Description | Parent | Required fields | Detection conditions | Domain | MITRE ATT&CK | Synthetic test cases | Validation | False-positive considerations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 100100 | 0 | Mediane security event. |  | schema, service | decoder json; schema = mediane.security/1; service = mediane-api | Base / mixed | — | parent only | Parent rule | Parent rule (level 0) or single events, see the specific domain |
| 100110 | 5 | Mediane: Authentication failure. | 100100 | event.action, event.outcome | event.action = security.login_failed; event.outcome = failure | IAM | — | iam, iam-corr-negative, iam-corr-positive | Production (2026-12-06) + synthetic | Mistyped passwords; shared NAT address |
| 100111 | 3 | Mediane: Authentication succeeded. | 100100 | event.action, event.outcome | event.action = security.login_succeeded; event.outcome = success | IAM | — | iam, negative | Synthetic only | Mistyped passwords; shared NAT address |
| 100112 | 8 | Mediane: MFA verification failed. | 100100 | event.action, event.outcome | event.action = security.mfa_verification_failed; event.outcome = failure | IAM | T1110 (candidate) | iam, mfa-corr-negative, mfa-corr-positive | Synthetic only | Mistyped passwords; shared NAT address |
| 100113 | 8 | Mediane: MFA recovery code used. | 100100 | event.action, event.outcome | event.action = security.mfa_recovery_code_used; event.outcome = success | IAM | — | iam | Synthetic only | Mistyped passwords; shared NAT address |
| 100114 | 12 | Mediane: Refresh token reuse detected. | 100100 | event.action, event.outcome | event.action = security.refresh_token_reuse_detected; event.outcome = failure | IAM | T1550 (candidate) | iam | Synthetic only | Mistyped passwords; shared NAT address |
| 100115 | 8 | Mediane: MFA disabled or reset or authenticator replaced. | 100100 | event.action, event.outcome | event.action = security.mfa_disabled\|security.mfa_reset_by_admin\|security.mfa_authenticator_replaced; event.outcome = success | IAM | — | iam | Synthetic only | Mistyped passwords; shared NAT address |
| 100116 | 5 | Mediane: Password changed or reset completed. | 100100 | event.action, event.outcome | event.action = security.password_changed\|security.password_reset_completed; event.outcome = success | IAM | — | iam | Synthetic only | Mistyped passwords; shared NAT address |
| 100117 | 5 | Mediane: Password change failed. | 100100 | event.action, event.outcome | event.action = security.password_changed; event.outcome = failure | IAM | — | none | Not tested | Mistyped passwords; shared NAT address |
| 100118 | 5 | Mediane: All sessions revoked. | 100100 | event.action, event.outcome | event.action = security.all_sessions_revoked; event.outcome = success | IAM | — | iam | Synthetic only | Mistyped passwords; shared NAT address |
| 100119 | 5 | Mediane: MFA configuration changed. | 100100 | event.action, event.outcome | event.action = security.mfa_enabled\|security.mfa_recovery_codes_regenerated; event.outcome = success | IAM | — | none | Not tested | Mistyped passwords; shared NAT address |
| 100120 | 3 | Mediane: Identity lifecycle audit. | 100100 | event.action, event.outcome | event.action = security.mfa_challenge_issued\|security.password_reset_requested\|security.session_revoked; event.outcome = success | IAM | — | none | Not tested | Mistyped passwords; shared NAT address |
| 100121 | 8 | Mediane: User hard deleted. | 100100 | event.action, event.outcome | event.action = account.user_hard_deleted; event.outcome = success | IAM | — | iam | Synthetic only | Mistyped passwords; shared NAT address |
| 100122 | 12 | Mediane: Administrator bootstrapped via CLI. | 100100 | event.action, event.outcome | event.action = system.admin_bootstrapped; event.outcome = success | IAM | — | iam | Synthetic only | Mistyped passwords; shared NAT address |
| 100130 | 10 | Mediane: IoT replay attempt detected. | 100100 | event.action, event.outcome | event.action = iot.replay_detected; event.outcome = failure | IoT | — | iot, iot-replay-corr-negative, iot-replay-corr-positive | Synthetic only | Unit clock drift (`stale_timestamp`), provisioning mistakes |
| 100131 | 8 | Mediane: IoT authentication failed. | 100100 | event.action, event.outcome | event.action = iot.auth_failed; event.outcome = failure | IoT | — | iot, iot-auth-corr-negative, iot-auth-corr-positive | Production (2026-12-06) + synthetic | Unit clock drift (`stale_timestamp`), provisioning mistakes |
| 100132 | 8 | Mediane: Insecure IoT transport rejected. | 100100 | event.action, event.outcome | event.action = iot.insecure_transport; event.outcome = failure | IoT | — | iot | Synthetic only | Unit clock drift (`stale_timestamp`), provisioning mistakes |
| 100133 | 8 | Mediane: IoT address locked out. | 100100 | event.action, event.outcome | event.action = iot.address_locked_out; event.outcome = failure | IoT | — | iot | Synthetic only | Unit clock drift (`stale_timestamp`), provisioning mistakes |
| 100134 | 5 | Mediane: IoT quota exceeded. | 100100 | event.action, event.outcome | event.action = iot.quota_exceeded; event.outcome = failure | IoT | — | iot | Synthetic only | Unit clock drift (`stale_timestamp`), provisioning mistakes |
| 100135 | 8 | Mediane: Device secret rotated. | 100100 | event.action, event.outcome | event.action = device.device_secret_rotated; event.outcome = success | IoT | — | iot | Synthetic only | Unit clock drift (`stale_timestamp`), provisioning mistakes |
| 100136 | 8 | Mediane: Device revoked or deleted. | 100100 | event.action, event.outcome | event.action = device.device_revoked\|device.device_deleted; event.outcome = success | IoT | — | iot | Synthetic only | Unit clock drift (`stale_timestamp`), provisioning mistakes |
| 100137 | 5 | Mediane: Device lifecycle change. | 100100 | event.action, event.outcome | event.action = device.device_paired\|device.device_registered\|device.device_unpaired; event.outcome = success | IoT | — | none | Not tested | Unit clock drift (`stale_timestamp`), provisioning mistakes |
| 100138 | 3 | Mediane: Device connected. | 100100 | event.action, event.outcome | event.action = device.device_connected; event.outcome = success | IoT | — | none | Not tested | Unit clock drift (`stale_timestamp`), provisioning mistakes |
| 100150 | 5 | Mediane: HTTP access denied. | 100100 | event.action, event.outcome | event.action = http.access_denied; event.outcome = failure | API / HTTP | — | http, http-deny-corr-negative, http-deny-corr-positive | Synthetic only | Front-end bugs calling admin routes; legitimate bursts |
| 100151 | 8 | Mediane: CSRF validation rejected. | 100100 | event.action, event.outcome | event.action = http.csrf_rejected; event.outcome = failure | API / HTTP | — | http | Production (2026-12-06) + synthetic | Front-end bugs calling admin routes; legitimate bursts |
| 100152 | 5 | Mediane: HTTP rate limit reached. | 100100 | event.action, event.outcome | event.action = http.rate_limited; event.outcome = failure | API / HTTP | — | http | Production (2026-12-06) + synthetic | Front-end bugs calling admin routes; legitimate bursts |
| 100160 | 5 | Mediane: Medical data read failed. | 100100 | event.action, event.outcome | event.action = privacy.medical_data_read; event.outcome = failure | Medical privacy | — | privacy, privacy-deny-corr-negative, privacy-deny-corr-positive | Synthetic only | Administrators reading incidents during an emergency |
| 100161 | 3 | Mediane: Medical data read audit. | 100100 | event.action, event.outcome | event.action = privacy.medical_data_read; event.outcome = success | Medical privacy | — | negative, privacy | Synthetic only | Administrators reading incidents during an emergency |
| 100162 | 5 | Mediane: Administrative medical data read. | 100161 | data.scope | data.scope = admin | Medical privacy | — | privacy | Synthetic only | Administrators reading incidents during an emergency |
| 100163 | 10 | Mediane: Medical data read of at least 100 records. | 100161,100162 | data.count | data.count = \[1-9\]\[0-9\]{2,} | Medical privacy | — | privacy | Synthetic only | Administrators reading incidents during an emergency |
| 100164 | 3 | Mediane: Medical data write audit. | 100100 | event.action, event.outcome | event.action = privacy.medical_data_written; event.outcome = success | Medical privacy | — | privacy | Synthetic only | Administrators reading incidents during an emergency |
| 100165 | 3 | Mediane: Medical retention purge audit. | 100100 | event.action, event.outcome | event.action = privacy.medical_data_purged; event.outcome = success | Medical privacy | — | privacy | Synthetic only | Administrators reading incidents during an emergency |
| 100166 | 8 | Mediane: Medical data deletion or export. | 100100 | event.action, event.outcome | event.action = privacy.medical_data_deleted\|privacy.medical_data_exported; event.outcome = success | Medical privacy | — | none | Not tested | Administrators reading incidents during an emergency |
| 100167 | 5 | Mediane: Medical data write, deletion or export failed. | 100100 | event.action, event.outcome | event.action = privacy.medical_data_written\|privacy.medical_data_deleted\|privacy.medical_data_exported; event.outcome = failure | Medical privacy | — | none | Not tested | Administrators reading incidents during an emergency |
| 100170 | 0 | Mediane Caddy security access event. |  | logger | decoder json; logger = http.log.access.siem | Base / mixed | — | parent only | Parent rule | Parent rule (level 0) or single events, see the specific domain |
| 100171 | 4 | Mediane Caddy: HTTP unauthorized response. | 100170 | status | status ~ ^401$ | Caddy access | — | caddy | Production lines received, not attributable + synthetic | Internet background scanning; expired sessions (401) |
| 100172 | 6 | Mediane: Caddy rate limit response. | 100170 | status | status ~ ^429$ | Caddy access | — | caddy | Production (2026-12-06) + synthetic | Internet background scanning; expired sessions (401) |
| 100173 | 6 | Mediane: Caddy request to known scanner path. | 100170 | request.uri, status | request.uri = /.env(?:/.*)?\|/.git(?:/.*)?\|/wp-login.php\|/actuator(?:/.*)?; status ~ ^404$ | Caddy access | T1595 (candidate) | caddy, scanner-corr-negative, scanner-corr-positive | Production (2026-12-06) + synthetic | Internet background scanning; expired sessions (401) |
| 100174 | 5 | Mediane: Caddy invitation route not found. | 100170 | request.uri, status | request.uri = /api/v1/families/invites/:code; status ~ ^404$ | Caddy access | — | caddy, invite-corr-negative, invite-corr-positive | Synthetic only | Internet background scanning; expired sessions (401) |
| 100175 | 5 | Mediane: Caddy forbidden response. | 100170 | status | status ~ ^403$ | Caddy access | — | caddy | Production (2026-12-06) + synthetic | Internet background scanning; expired sessions (401) |
| 100176 | 7 | Mediane: Caddy upstream or server error. | 100170 | status | status ~ ^5\[0-9\]{2}$ | Caddy access | — | caddy | Synthetic only | Internet background scanning; expired sessions (401) |
| 100180 | 10 | Mediane: Repeated authentication failures from the same source. | 100110 | source.ip | source.ip = .+; 5 in 60 s, same source.ip | Correlation | T1110 (deployed) | iam-corr-positive | Production (2026-12-06) + synthetic | Several users behind one address (Vercel egress for web traffic) |
| 100181 | 12 | Mediane: Repeated IoT replay attempts targeting the same device identity. | 100130 | device.id | device.id = .+; 3 in 60 s, same device.id | Correlation | — | iot-replay-corr-positive | Synthetic only | Several users behind one address (Vercel egress for web traffic) |
| 100182 | 10 | Mediane: Repeated MFA verification failures for the same actor. | 100112 | actor.id | actor.id = (?!null$).+; 5 in 120 s, same actor.id | Correlation | T1110 (candidate) | mfa-corr-positive | Synthetic only | Several users behind one address (Vercel egress for web traffic) |
| 100183 | 10 | Mediane: Repeated IoT authentication failures from the same source. | 100131 | source.ip | source.ip = (?!null$).+; 10 in 60 s, same source.ip | Correlation | — | iot-auth-corr-positive | Synthetic only | Several users behind one address (Vercel egress for web traffic) |
| 100184 | 10 | Mediane: Repeated HTTP access denials for the same actor. | 100150 | actor.id | actor.id = (?!null$).+; 10 in 300 s, same actor.id | Correlation | — | http-deny-corr-positive | Synthetic only | Several users behind one address (Vercel egress for web traffic) |
| 100185 | 10 | Mediane: Repeated failed medical reads for the same actor. | 100160 | actor.id | actor.id = (?!null$).+; 5 in 300 s, same actor.id | Correlation | — | privacy-deny-corr-positive | Synthetic only | Several users behind one address (Vercel egress for web traffic) |
| 100186 | 10 | Mediane: Repeated scanner path requests from the same client. | 100173 | request.client_ip | request.client_ip = (?!null$).+; 4 in 60 s, same request.client_ip | Correlation | T1595 (candidate) | scanner-corr-positive | Production (2026-12-06) + synthetic | Several users behind one address (Vercel egress for web traffic) |
| 100187 | 10 | Mediane: Repeated missing invitation responses from the same client. | 100174 | request.client_ip | request.client_ip = (?!null$).+; 5 in 300 s, same request.client_ip | Correlation | — | invite-corr-positive | Synthetic only | Several users behind one address (Vercel egress for web traffic) |
| 100190 | 3 | Mediane: Access operational audit (level 3). | 100100 | event.action, event.outcome | event.action = access.invitation_accepted\|access.invitation_resent\|access.invitation_revoked\|access.invitation_sent; event.outcome = success | Business (safety, family, device) | — | none | Not tested | Legitimate administration and test activity |
| 100191 | 3 | Mediane: Account operational audit (level 3). | 100100 | event.action, event.outcome | event.action = account.profile_avatar_removed\|account.profile_avatar_updated\|account.profile_completed\|account.profile_updated\|account.user_created\|account.user_updated; event.outcome = success | Business (safety, family, device) | — | negative | Synthetic only | Legitimate administration and test activity |
| 100192 | 5 | Mediane: Account operational audit (level 5). | 100100 | event.action, event.outcome | event.action = account.user_reactivated\|account.user_restored\|account.user_soft_deleted\|account.user_suspended; event.outcome = success | Business (safety, family, device) | — | none | Not tested | Legitimate administration and test activity |
| 100193 | 3 | Mediane: Family operational audit (level 3). | 100100 | event.action, event.outcome | event.action = family.family_created\|family.family_invite_rotated\|family.family_join_approved\|family.family_join_cancelled\|family.family_join_rejected\|family.family_join_requested\|family.family_member_left\|family.family_renamed; event.outcome = success | Business (safety, family, device) | — | none | Not tested | Legitimate administration and test activity |
| 100194 | 5 | Mediane: Family operational audit (level 5). | 100100 | event.action, event.outcome | event.action = family.family_dissolved\|family.family_member_added\|family.family_member_removed\|family.family_ownership_transferred\|family.family_sharing_updated; event.outcome = success | Business (safety, family, device) | — | none | Not tested | Legitimate administration and test activity |
| 100195 | 3 | Mediane: Safety operational audit (level 3). | 100100 | event.action, event.outcome | event.action = safety.announcement_sent\|safety.car_command_delivered\|safety.incident_acknowledged\|safety.incident_resolved; event.outcome = success | Business (safety, family, device) | — | none | Not tested | Legitimate administration and test activity |
| 100196 | 8 | Mediane: Safety operational audit (level 8). | 100100 | event.action, event.outcome | event.action = safety.car_command_queued\|safety.car_pull_over_reported\|safety.incident_escalated\|safety.incident_opened\|safety.sos_triggered; event.outcome = success | Business (safety, family, device) | — | none | Not tested | Legitimate administration and test activity |

Repository catalog with full XML conditions: [custom rules catalog](15-siem-and-soc/custom-rules-catalog.md).

---

## 22. SOC Command Center V2

| Item | Status | Evidence |
| --- | --- | --- |
| "SOC Command Center V2", 18 panels | **Reported** by the project owner: imported and rendered on the SOC dashboard | Saved objects **not exported**; no screenshot in the repository |
| Dashboard pack v1 (`detection-engineering/dashboards/v1`) | **Observed (export)** | NDJSON files generated offline by `build_dashboards.py`; structurally validated, not exported from the live instance |

Because the V2 NDJSON is not in the evidence, its exact queries cannot be documented. What is
verified is the v1 pack and the alert data it reads:

| v1 fact | Value |
| --- | --- |
| Dashboards | 7, titled `Mediane \| 01 - SOC Command Center` to `Mediane \| 07 - Endpoint Security` (Identity & Access, IoT & Vehicle, API & Web, Medical Data Privacy, Threat Detection & Correlation) |
| Visualizations | 62 in `mediane-soc.ndjson`; 55 in `mediane-soc-core.ndjson`, which omits the dynamic `data.mediane_stream` and `data.event.reason` aggregations |
| Index pattern | Existing `wazuh-alerts-*` (all 62 references), time field `timestamp`; the bundle ships no index-pattern object |
| Scope of every panel | `agent.id:"001"` plus the rule IDs of the view, for example `(agent.id:"001") AND (rule.id:[100100 TO 100199])` |
| High-severity panel | `... AND (rule.level:[10 TO 15])` |
| Correlation panel | `... AND (rule.id:[100180 TO 100187])` |
| Endpoint view | Stock Wazuh rules 550, 553, 554 (FIM), 5402 (sudo), 5501, 5502 (PAM sessions), 5710 (SSH unknown user), 19007 (SCA) |
| Object IDs | All start with `mediane-soc-v1-` (clean rollback) |

Reported V2 panel families: application alert KPIs, high-severity alerts, IoT security alerts,
correlation alerts, threat activity timeline, severity distribution, detection domain distribution,
top detection rules, priority alert queue, and IAM, IoT, API, medical privacy and endpoint monitoring.

### KPI semantics

- An **alert count** is the number of indexed alerts, not the number of attacks, requests or
  incidents. One brute-force attempt yields four 100110 alerts and one 100180 alert.
- "High severity" means Wazuh level ≥ 10 (correlation rules, 100114, 100122, 100130, 100163).
- "IoT alerts" are signed-HTTP authentication events seen by the API. They give **no visibility** into
  ESP-NOW, serial or CAN traffic inside the vehicle.
- On 2026-12-06 the dashboards showed 44 Mediane alerts from 10 rules, 2 correlation alerts and
  4 IoT alerts, all produced by the synthetic campaign and earlier checks that morning.

### Investigation queries (Lucene, `wazuh-alerts-*`)

The first four rows reuse the v1 panel queries; the others are analyst examples built on fields present
in the exported alerts (`rule.id`, `rule.level`, `data.request_id`, `data.event.*`).

| Purpose | Query |
| --- | --- |
| All Mediane alerts from production | `(agent.id:"001") AND (rule.id:[100100 TO 100199])` |
| Correlation alerts only | `(agent.id:"001") AND (rule.id:[100180 TO 100187])` |
| High-severity queue | `(agent.id:"001") AND (rule.id:[100100 TO 100199]) AND (rule.level:[10 TO 15])` |
| Scenario 04, reconnaissance | `(agent.id:"001") AND (rule.id:("100173" OR "100186"))` |
| Scenario 01, brute force | `rule.id:("100110" OR "100180" OR "100152" OR "100172")` |
| Scenario 02, device impersonation | `rule.id:("100130" OR "100131" OR "100133" OR "100183")` |
| One campaign request | `data.request_id:*P-IOT-04` |
| Medical access failures | `rule.id:("100160" OR "100185")` |
| Failure outcomes by category | `data.event.outcome:failure AND data.event.category:privacy` |

---

## 23. Cyberattack Scenarios and Experimental Validation

All scenarios used **synthetic data only**: no real account, patient, vehicle command, SOS, SMS or
call; no control disabled; no load test; production bursts stayed below the alert thresholds. Request
IDs started with `cmp-<run>-<test id>` so each event could be followed through the API log, Caddy log,
Loki and the SIEM.

```mermaid
flowchart TB
  subgraph S1["Scenario 01 — brute force"]
    A1["5 failed sign-ins<br/>same address, 60 s"] --> B1["API 401<br/>security.login_failed"] --> C1["100110 ×4<br/>→ 100180 (level 10)"]
    A1b["6th attempt"] --> B1b["429<br/>http.rate_limited"] --> C1b["100152 + Caddy 100172"]
  end
  subgraph S2["Scenario 02 — rogue device"]
    A2["Heartbeat: malformed,<br/>unknown device, stale time"] --> B2["DeviceAuthGuard 401<br/>iot.auth_failed"] --> C2["100131 ×3 (level 8)"]
  end
  subgraph S3["Scenario 03 — log leakage"]
    A3["Canary e-mail, token, Bearer,<br/>Cookie, password"] --> B3["SecurityLogger whitelist<br/>Caddy sanitized-uri"] --> C3["0 canary in both logs<br/>0 query strings"]
  end
  subgraph S4["Scenario 04 — reconnaissance"]
    A4["11 scanner paths"] --> B4["Caddy 404<br/>access.jsonl"] --> C4["100173 ×4<br/>→ 100186 (level 10)"]
  end
```

### Scenario 01 — Account takeover / brute force

| Field | Content |
| --- | --- |
| Objective | Show that repeated password guessing is slowed by the API and detected by the SIEM |
| Threat and assets | T-15 (credential guessing and stuffing); driver and administrator accounts, health data behind them |
| Preconditions | Production API with `SIEM_ENABLED=true`; agent 001 connected; unknown test e-mail (no real account) |
| Environment | Production (P-IAM-01..05, P-API-04) and laboratory (IAM-01..16) |
| Procedure | Five mobile sign-ins with an unknown account from one address within 60 s, then a sixth |
| Expected | Five 401 responses with `security.login_failed` / `unknown_account`; four 100110 alerts (level 5) and one 100180 (level 10, T1110); sixth request 429 with `http.rate_limited` → 100152 and Caddy 100172 |
| Observed | Exactly as expected: 100110 at 10:43:58–10:44:00 UTC, **100180 at 10:44:02.495** for P-IAM-04, 100152 for P-API-04 and P-IAM-05, 100172 × 2 |
| Preventive controls | Login limit 5/60 s then 300 s block; per-account lockout after 5 failures for 15 min; Argon2id; uniform error |
| Detective controls | 100110, 100180, 100152, 100172; Prometheus `LoginFailureSpike` |
| MITRE ATT&CK | T1110 Brute Force (deployed on 100180) |
| Evidence | [Validation report](15-siem-and-soc/siem-validation-report.md#manager-reception-2026-12-06) |
| Status | **Validated end to end (production)** |
| Limitations | P-IAM-05 is recorded as **FAIL**: the masking test P-CAD-06 was also a sign-in and consumed a slot, so the "fifth failure" was the sixth request and was correctly rate-limited. Kept as a test-plan error, not rewritten as a pass. Distributed guessing from many addresses is not correlated (per-address grouping) |

### Scenario 02 — Rogue IoT device / device impersonation

| Field | Content |
| --- | --- |
| Objective | Show that the backend rejects unauthenticated device traffic and that each rejection is detected |
| Threat and assets | T-06 (forged device identity); medical events, incidents, vehicle commands |
| Preconditions | No valid unit secret used; production device routes |
| Environment | Production (P-IOT-01, 03, 04); laboratory (IOT-01..16, including invalid signature, nonce replay, insecure transport, lock-out); CI e2e |
| Procedure | Heartbeats with (1) a malformed signature header, (3) an unknown device ID, (4) a timestamp outside ±300 s |
| Expected | 401 from `DeviceAuthGuard`; `iot.auth_failed` with reasons `malformed`, `unknown_device`, `stale_timestamp`; rule 100131 (level 8) |
| Observed | Three 401s; three events; **three 100131 alerts** at 10:44:04–10:44:06 UTC with the expected reasons |
| Preventive controls | HMAC-SHA256 over method, path, timestamp, nonce and body hash; ±300 s window; nonce store; `timingSafeEqual`; device rate limits; 20 bad signatures in 300 s → address lock-out 900 s |
| Detective controls | 100131, 100130 (replay), 100132 (insecure transport), 100133 (lock-out), 100183 (correlation); Prometheus `DeviceSignatureFailures`, `DeviceReplayDetected` |
| Evidence | Validation report; [`safety.e2e-spec.ts`](../backend/test/safety.e2e-spec.ts) "rejects replays, tampering, stale clocks and wrong keys alike" |
| Status | **Validated end to end (production)** for 100131; replay, insecure transport and lock-out validated in the laboratory and by synthetic rule tests only |
| Limitations | This protects the **backend** from impersonated devices. It does **not** protect the in-vehicle link: ESP-NOW keys are public (R-30), CRC-8 and the alive counter are not authentication, there is no CAN bus and no SecOC. A stolen unit secret (stored in clear on the laptop, R-33) defeats the HMAC |

### Scenario 03 — Privacy-preserving security monitoring

| Field | Content |
| --- | --- |
| Objective | Show that security logging does not leak secrets or personal data |
| Threat and assets | T-22 (sensitive data in logs); credentials, tokens, personal data |
| Preconditions | Synthetic canary values (fake e-mail, fake token, fake Bearer, fake Cookie, fake password) |
| Environment | Production (P-CAD-06) and laboratory (Caddy 9,000-request roll test, PRV-01..07) |
| Procedure | Sign-in with the canary in the query string, `Authorization`, `Cookie` and body; then search **both production log files** (`security.jsonl`, `access.jsonl`) for each canary value and for `?` in URIs |
| Expected | Event written with action and reason only; Caddy line without query string or headers; no canary anywhere |
| Observed | **0 canary occurrences** in both files; **0** Caddy lines with `?`; 8 invitation lines masked as `:code`; laboratory: 9,000 lines, 0 leaks |
| Preventive controls | `toSecurityEventRecord` whitelist; Caddy `sanitized-uri` and header deletion; Pino redaction; bounded metric labels |
| Detective controls | Privacy events `privacy.*` (category, scope, count only) and rules 100160–100167 |
| Evidence | [Caddy security logs](15-siem-and-soc/caddy-security-logs.md#verification); unit tests `pino-options.spec.ts`, `security-events.e2e-spec.ts` |
| Status | **Validated (production logs searched directly)** |
| Limitations | The proof is the direct search of the log files, **not** the absence of Wazuh alerts: zero matching alerts alone would prove nothing. Loki (Pino stdout) was checked for availability, not searched for every canary. Privacy events were validated in the laboratory, not in production (no real medical route was exercised) |

### Scenario 04 — Web reconnaissance

| Field | Content |
| --- | --- |
| Objective | Show that scanner-style probing is logged at the edge and correlated |
| Threat and assets | Reconnaissance before exploitation (precursor of T-19, T-27); public API surface |
| Preconditions | Caddy `siem` logger enabled |
| Environment | Production (P-CAD-04); laboratory (CAD-01..06) |
| Procedure | Eleven requests to common scanner paths (`/.env`, `/.git/config`, `/wp-login.php`, `/actuator/...`, `/phpmyadmin/`, `/xmlrpc.php`, …) within seconds |
| Expected | 404 for each; 100173 (level 6) per known path; 100186 (level 10) after 4 in 60 s from one client |
| Observed | 11 × 404 logged; **4 × 100173 and 1 × 100186** at 10:44:06–10:44:10 UTC for the 5 paths in the rule list; **6 paths raised nothing** |
| Preventive controls | The API serves none of these paths; `/metrics` answers 404; UFW exposes only 80/443 |
| Detective controls | 100173, 100186 |
| MITRE ATT&CK | T1595 Active Scanning (**candidate**, not in the XML) |
| Evidence | Validation report, Caddy lines table |
| Status | **Validated end to end (production)**, with a confirmed coverage gap |
| Limitations | Path list incomplete; per-client grouping misses distributed scans |

### Additional scenarios (with implementation and test evidence)

| ID | Scenario | Environment | Observed result | Rules | Status |
| --- | --- | --- | --- | --- | --- |
| 05 | CSRF: web sign-in without the double-submit token | Production (P-API-03) | 403, `http.csrf_rejected` / `csrf_validation_failed`, **100151** (level 8) and Caddy **100175** | 100151, 100175 | Validated end to end |
| 06 | Unauthenticated access to protected routes and invitation enumeration | Production (P-API-01, P-CAD-05) | 401 without API event (by design); Caddy 100171 × 20 received but not attributable per request; 100174/100187 **did not fire** (401, not 404) | 100171, 100174, 100187 | Partial: detection gap confirmed |
| 07 | Refresh-token reuse | Laboratory (IAM), CI | `security.refresh_token_reuse_detected` (high) after the 10 s grace; token family revoked | 100114 | Validated (laboratory + synthetic) |
| 08 | IoT nonce replay | Laboratory (IOT), CI | 401, `iot.replay_detected` (high) | 100130, 100181 | Validated (laboratory + synthetic) |
| 09 | Medical data access monitoring | Laboratory (PRV-01..07) | Reads, writes, administrator reads and denied reads produce `privacy.*` with category, scope and count only | 100160–100165, 100185 | Validated (laboratory + synthetic) |
| 10 | Replay and delayed AI detections | CI (`safety.e2e-spec.ts`) | Recorded, never actionable; no incident opened | — (application control) | Validated (CI) |

Not run anywhere: `iot.quota_exceeded` (a load test), physical attacks on the vehicle, ESP-NOW forging,
adversarial AI inputs, DAST against production.

---

## 24. Cybersecurity Evaluation Results

### Verification of the reported baseline

| Evaluation | Reported | Verified | Source and class |
| --- | --- | --- | --- |
| Custom Wazuh rules | 56 | **56** | Deployed XML, Observed (export) |
| Correlation rules | 8 | **8** | Deployed XML |
| Synthetic detection tests | 74/74 | **74/74** | `results.json`, Observed (export) |
| Application laboratory tests | 50/50 | **50/50** (1 skipped) | Campaign results, Historical |
| Production application tests | 14/15 | **14/15**; the FAIL (P-IAM-05) hit the configured rate limit and is kept as recorded | Campaign results, Historical |
| Additional skipped scenarios | 39 | **39** in the results file; the report table adds up to **38** (35 production + 1 laboratory + 2 infrastructure). Not reconciled | Historical |
| API laboratory log rotation | 60/60 | **60/60** events | Historical |
| Caddy laboratory log rotation | 60/60 | **60/60** lines | Historical |
| Canary secrets in tested logs | 0 | **0** (both production files) | Historical |
| API dropped events during campaign | 0 | **0** (`events_dropped` unchanged; `security.jsonl` +11 lines = `events_written` +11) | Historical |
| Production correlation detections | 2 | **2** (100180, 100186) | Observed (export) |
| SOC dashboard panels | 18 | **18** reported; saved objects not exported | Reported |

### Results by validation class

| Class | What it proves | Result |
| --- | --- | --- |
| Synthetic (`wazuh-logtest`) | Each rule matches its sample and each negative sample stays ≤ level 3 | 74/74; 43 of 56 rules covered (13 untested) |
| Laboratory (production image, production mode, no Wazuh) | The application writes the right event, with the right fields | 50/50; rotation 60/60 + 60/60, 0 lost or duplicated; 60,000-line forced-rotation test, 0 loss |
| Production, application side | Real requests produce events, are logged without secrets, and are read by the agent | 14/15; 11 events, 0 drops, 0 canary, logcollector 4 → 15 |
| Production, manager side | The SIEM receives and classifies them | 11/11 API events with the expected rule; Caddy 429, 403 and scanner matched by time; 401 received but not attributable |

There is **no aggregate effectiveness score**: the classes measure different things, and the tested
cases are a small, chosen set.

### Other evaluated properties

| Property | Evidence | Result |
| --- | --- | --- |
| Detection accuracy within tested cases | Synthetic + production | Every positive tested case raised its expected rule, except the two confirmed gaps (6 scanner paths; invitation enumeration on 401) |
| False-positive and negative tests | `negative.jsonl` (5 lines) and the first two Caddy samples; 8 negative correlation cases | All stayed at or below level 3 |
| Correlation thresholds | XML vs report | All 8 match; 100180 and 100186 fired in production at exactly their thresholds |
| Correlation timing | Alert timestamps | 100180 fired 4 s after the first failure of the series; 100186 within the 4-second burst. End-to-end **detection latency was not measured** (event write time is not in the export) |
| Network isolation | SOC sockets, UFW | 1514 only on the tailnet address; dashboard loopback; Grafana loopback; no connectivity matrix test |
| Log collection | Logcollector counters, manager alerts | 0 drops; 11/11 received. Production collection across a rotation not verified end to end |
| Data sanitization | Canary search | 0 leaks |
| Deployment integrity | Deployment report 2026-12-05 | Images deployed by digest; 7.1 s unavailability; 15/15 health checks 200 |
| Container signature verification | `cosign verify` with the workflow identity | Passed before the switch (Historical) |
| Build provenance verification | `gh attestation verify` | Passed (Historical) |
| Processing overhead, resource use | — | **Not measured** for the SIEM path; host memory (3.8 GiB, no swap) observed only |

---

## 25. Standards, Frameworks and Regulatory References

**Alignment is not compliance.** Mediane uses the references below as engineering guides. No
conformity assessment, audit, type approval or certification has been performed, and none is claimed.
Editions were verified on 2026-12-07 from the publishers' pages listed in
[section 30](#30-evidence-and-technical-references).

### Verified editions

| Reference | Edition used | Note |
| --- | --- | --- |
| ISO/SAE 21434 | 2021 | Road vehicles, cybersecurity engineering |
| UN Regulation No. 155 / No. 156 | Original series (2021) with amendments | Type approval of vehicle CSMS and SUMS: applies to manufacturers, not to a prototype |
| ISO 26262 | 2018 (2nd edition) | Functional safety |
| ISO 21448 | 2022 | SOTIF |
| ISO 23793-1 | 2024 (1st edition) | Minimal risk manoeuvre: straight stop and in-lane stop |
| AUTOSAR E2E Library / SecOC | Classic Platform R25-11 (E2E); SecOC specification R24-11 is the latest found | Profiles and protocols, not implemented |
| ISO/IEC 27001, 27002, 27005 | 2022 | ISMS, controls, risk management |
| NIST Cybersecurity Framework | 2.0 (2024) | Govern, Identify, Protect, Detect, Respond, Recover |
| OWASP ASVS | 5.0.0 (2025) | Mapping in [section 9](#9-application-and-api-security) |
| OWASP API Security Top 10 | 2023 | Mapping in section 9 |
| OWASP MASVS | v2.1.0 | Mapping in [section 10](#10-web-and-mobile-security) |
| OWASP IoT Top 10 | 2018 | Still the latest list |
| OWASP Logging Cheat Sheet | Living document | — |
| ETSI EN 303 645 | V3.1.3 (2024-09) | Consumer IoT baseline |
| CIS Ubuntu Linux 24.04 LTS Benchmark | v2.0.0 (2026) current; Wazuh SCA policy version not exported | — |
| MITRE ATT&CK | Enterprise v20 (October 2026) | T1110, T1550, T1595 used |
| SLSA | v1.2 (Build track used) | — |
| ISO 27799 | 2025 (3rd edition, based on ISO/IEC 27002:2022) | Health information security controls |
| IEC 62304 | 2006 + A1:2015 (2nd edition still in draft) | Medical device software life cycle |
| ISO 14971 | 2019 | Medical device risk management |
| GDPR | Regulation (EU) 2016/679 | Applies only if EU residents' data are processed |
| Tunisian data protection | Organic Law 2004-63; a replacement bill exists, adoption not confirmed from primary sources | — |

### Standards traceability matrix

| Reference | Requirement or principle | Applicability | Implemented control | Implementation evidence | Validation evidence | Residual gap | Assessment |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ISO/SAE 21434 (cl. 15, Annex H) | TARA: assets, threat scenarios, impact, feasibility, risk value, treatment | Guide for the vehicle and its cloud link | TARA T-01..T-35 with the Annex H style matrix | [Section 5](#5-threat-modeling-and-risk-assessment) | Document review only | No cybersecurity case, no CSMS, no item definition sign-off | Engineering alignment (partial) |
| UN R155 Annex 5 | Threat catalogue (back-end, vehicle communication, update, external connectivity) | Used as a checklist; regulation not applicable to a prototype | STRIDE per boundary cross-checked with the catalogue | Section 5 | — | No CSMS, no type approval | Reference only |
| UN R156 | Software update management | Not applicable to the prototype | Signed container images (cloud side) | `containers.yml` | `cosign verify` | **No firmware update mechanism**, signed or not | Not addressed for the vehicle |
| ISO 26262 / ISO 21448 | Safe state, fault reaction, insufficiencies of the intended function | Guide | Fail-safe timeouts, parked-only reset, temporal confirmation of detections | Firmware, `pipeline/` | Bench sketches (results not recorded); AI baseline | No hazard analysis signed off, no ASIL decomposition, no SOTIF validation | Engineering alignment (partial) |
| ISO 23793-1 | In-lane stop and straight stop as MRM types | Guide for the manoeuvre | Pull-over, stop in lane when blocked or on link loss | `drive_ecu.ino` | Not recorded | Robot scale only; no test against the standard's test requirements | Reference only |
| AUTOSAR E2E | CRC + counter + timeout to detect corruption, repetition, loss | Implemented in spirit | CRC-8, alive counter, 300 ms and 1,000 ms timeouts | Firmware | Not recorded | Not an E2E profile implementation; **not security** | Partial (safety only) |
| AUTOSAR SecOC | Freshness value + MAC on in-vehicle messages | Relevant | — | — | — | **Not implemented** (R-32, R-35) | Gap |
| ISO/IEC 27001/27002 | Annex A / clause 5–8 controls (access, cryptography, logging, monitoring, secure development, supplier) | Guide for the platform | Controls C-IAM, C-WEB, C-DAT, C-PLT, C-DET | [Section 26](#26-security-controls-matrix) | Tests and observations per control | No ISMS, no statement of applicability, no internal audit | Engineering alignment |
| ISO/IEC 27005 | Risk identification, analysis, evaluation, treatment | Guide | Risk register R-01..R-35 | [Risk register](10-cybersecurity/risk-register.md) | — | One documented acceptance only (RA-2026-01) | Partial |
| NIST CSF 2.0 | Identify, Protect, Detect (DE.CM, DE.AE), Respond, Recover | Guide | Detect: SIEM, Prometheus; Protect: IAM, signing; Recover: rollback | Sections 16–22 | Campaign 2026-12-06 | Respond: no automated response, no incident playbooks tested; Recover: no tested backup (R-20) | Partial |
| OWASP ASVS 5.0.0 | V6 authentication, V7 session, V8 authorization, V16 logging | Applicable to API and console | Argon2id, lockout, rotation, guards, structured logs | Section 9 | e2e suites, campaign | MFA optional for admins (R-16); CSP `unsafe-inline` (R-10) | Engineering alignment (level 2 not assessed) |
| OWASP API Top 10 2023 | API1 BOLA, API2 auth, API4 resource consumption, API8 misconfiguration | Applicable | Ownership checks, guards, 18 limit policies, production config guard | Section 9 | e2e suites, ZAP | No dedicated BOLA fuzzing | Engineering alignment |
| OWASP MASVS v2.1.0 | STORAGE, CRYPTO, AUTH, NETWORK, PLATFORM | Applicable to the Flutter app | Secure storage, Bearer channel binding, HTTPS only | Section 10 | Flutter tests | No MASTG testing, no certificate pinning | Partial |
| OWASP IoT Top 10 2018 | I1 weak passwords, I2 insecure network services, I4 lack of secure update, I7 insecure transfer | Applicable | HMAC, HTTPS with certificate check, BLE PIN | Sections 6–7 | CI, campaign | Hard-coded BLE PIN and ESP-NOW keys (I1), no secure update (I4) | Partial |
| OWASP Logging Cheat Sheet | Log what is needed, never secrets; protect logs; detect tampering | Applicable | Whitelisted events, sanitized Caddy log, file permissions, FIM | Section 20 | 0 canary leaks | Root can edit logs before shipping (T-32) | Engineering alignment |
| ETSI EN 303 645 | 5.1 no universal default passwords, 5.3 keep software updated, 5.5 communicate securely | Reference for the device | HMAC-signed HTTPS cloud link | Sections 6–7 | — | 5.1 and 5.3 not met by the prototype (static PIN, no update) | Gap for the device |
| CIS Ubuntu 24.04 | Host hardening recommendations | Applicable to VPS | UFW, SSH keys, AppArmor, unattended upgrades; Wazuh SCA enabled | Section 14 | SCA score **not exported** | Root login by key, X11 forwarding (R-21) | Not assessed |
| MITRE ATT&CK v20 | Technique taxonomy for detections | Applicable | Rule 100180 mapped to T1110 | Rule XML | Production alert 100180 | Only 1 rule mapped | Partial |
| SLSA v1.2 | Build provenance, hosted build platform | Applicable to images | GitHub-hosted builds, provenance attestation, cosign | `containers.yml` | `gh attestation verify` | Source track not addressed (no branch protection, R-01) | Build-track provenance; SLSA level not assessed |
| ISO 27799:2025 | Health information security controls | Guide | Privacy audit events, retention, minimal SMS | Section 12 | Laboratory PRV-01..07 | No ISMS | Engineering alignment (partial) |
| IEC 62304 | Software life cycle for medical device software | Mentioned as a guide by the paper | Version control, CI tests, code review practice | Repository | CI | No software safety classification, no SOUP list, no life-cycle records | **Not applied** |
| ISO 14971 | Hazard identification and risk control for medical devices | Guide | Hazard-driven fail-safe design | Section 6 | — | No risk management file | **Not applied** |
| GDPR | Art. 5 principles, Art. 9 health data, Art. 25 by design, Art. 32 security, Art. 30 records | Only if EU data subjects | Minimization, retention, access audit, encryption in transit | Sections 11–12 | Purge and audit tests | No DPIA, no records of processing, no data subject rights tooling (export, self-deletion) | Not compliant; not assessed |
| Organic Law 2004-63 (Tunisia) | Prior declaration or authorization (health data), consent, security, retention | Applicable to a Tunisian deployment | Consent timestamps for family sharing, retention | Section 12 | — | No INPDP declaration or authorization evidenced | Not assessed |

---

## 26. Security Controls Matrix

Legend. **Type**: P preventive, D detective, C corrective. **Mode**: A automated, M manual.
**Status**: Implemented, Deployed, Validated (see the evidence classes in the header), Partial.
Missing controls are listed after the matrix. Threat IDs refer to the TARA of
[section 5](#5-threat-modeling-and-risk-assessment).

| ID | Domain | Threat | Control | Type | Mode | Reference | Standard | Validation evidence | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C-VEH-01 | Vehicle | T-03 | Command whitelist `0`/`1`/`R`; any other byte ignored | P | A | `sensor_ecu.ino` `readCommands()` | ISO/SAE 21434 (attack surface) | Code review; bench not recorded | Implemented |
| C-VEH-02 | Vehicle | T-03 | Reset accepted only in `PARKED`; refusal reported | P | A | `drive_ecu.ino` | ISO 26262 (safe state) | Code review | Implemented |
| C-VEH-03 | Vehicle | Faults (not attacks) | CRC-8, magic byte, length, forward alive counter on frames | D | A | Firmware frame code | AUTOSAR E2E (principle) | Code review | Implemented (safety only) |
| C-VEH-04 | Vehicle | T-02 | Link timeout 300 ms → stop in lane; keep-alive 1,000 ms → pull-over; sensor fault → stop | C | A | `LINK_TIMEOUT_MS`, `KEEPALIVE_MS` | ISO 26262, ISO 23793-1 | Bench sketches, not recorded | Implemented |
| C-VEH-05 | Vehicle | T-03 | Provisioning line accepted only while the car is stopped | P | A | `cloud::provision()` | — | Code review | Implemented |
| C-VEH-06 | Vehicle | T-01 | ESP-NOW encryption (PMK/LMK) | P | A | Firmware | — | — | Partial: keys public (R-30) |
| C-DEV-01 | IoT | T-06, T-07 | HMAC-SHA256 over method, path, timestamp, nonce, body hash; ±300 s; single-use nonce; `timingSafeEqual` | P | A | `device-signature.ts` | OWASP IoT I7, ASVS V6 | Unit + e2e; production P-IOT-01/03/04 | Validated |
| C-DEV-02 | IoT | T-30 | Device secrets AES-256-GCM at rest, device ID as AAD | P | A | `device-secret.cipher.ts` | ISO/IEC 27002 8.24 | Unit test | Partial: tag length not pinned (R-12) |
| C-DEV-03 | IoT | T-11 | Device quotas (600/min address, 240 unit, 120 car) and lock-out after 20 bad signatures in 300 s for 900 s | P | A | `device-rate-limiter` | API4:2023 | Unit test; laboratory IOT-16 | Validated (laboratory) |
| C-DEV-04 | IoT | T-10 | HTTPS required for device routes in production | P | A | Device guard | OWASP IoT I7 | Laboratory IOT-06 | Validated (laboratory) |
| C-DEV-05 | IoT | T-09 | Separate car key derived one way; accepted on car routes only | P | A | `DeviceCredential.CAR` | — | `vehicle.e2e-spec.ts` | Validated (CI) |
| C-DEV-06 | IoT | T-10 | Signed replies to the car, one pending command, 30 s lifetime, last ID kept in flash | P | A | `vehicle` module, `cloud_link.h` | — | `vehicle.e2e-spec.ts` | Validated (CI) |
| C-DEV-07 | IoT | T-10 | Server certificate and host-name check on the ESP32 | P | A | `cloud_link.h` | ETSI EN 303 645 5.5 | Bench sketch (manual) | Implemented |
| C-DEV-08 | IoT | T-05 | BLE provisioning over an encrypted, MITM-protected link with a PIN; serial compared with the assigned unit | P | A | `net_setup.h` | — | Manual | Partial: static public PIN |
| C-AI-01 | AI | T-13 | Model SHA-256 checked against the manifest before unpickling | P | A | `pipeline/detectors.py` | — | `test_observability.py` | Implemented (not in CI) |
| C-AI-02 | AI | T-06 | Backend accepts AI detections only with one of three approved model hashes | P | A | `ai-model-manifest.ts` | — | e2e suite | Validated (CI) |
| C-AI-03 | AI | T-12 | `REPLAY` and `DELAYED` (> 60 s) detections recorded, never actionable | P | A | Safety module | — | `safety.e2e-spec.ts` | Validated (CI) |
| C-AI-04 | AI | T-14 | Temporal confirmation per condition; three clear windows re-arm | P | A | `pipeline/`, gateway | ISO 21448 (principle) | AI baseline (fails 9 quality checks) | Implemented |
| C-AI-05 | AI | T-14 | 5 s cancel window before `1`; driver acknowledgement (20 s) | C | M | `robot_link.py`, app | — | Demonstrated, not recorded | Implemented |
| C-AI-06 | AI / privacy | T-12 | Gateway outbox quarantined on pairing change; data never re-assigned | P | A | `gateway/outbox.py` | — | Python tests (not in CI) | Implemented |
| C-IAM-01 | IAM | T-15 | Argon2id (64 MiB, t=3, p=4), 12–128 characters | P | A | `modules/auth` | ASVS V6 | `auth.e2e-spec.ts` | Validated (CI) |
| C-IAM-02 | IAM | T-15 | Login limit 5/60 s (block 300 s) and lockout 5 failures / 15 min | P | A | `rate-limit.policies.ts` | ASVS V6, API2:2023 | Production P-IAM-05, P-API-04 | Validated (production) |
| C-IAM-03 | IAM | T-15 | TOTP MFA, encrypted secret, 5 attempts per challenge, 10 recovery codes | P | A | `modules/mfa` | ASVS V6 | `mfa.e2e-spec.ts`; laboratory | Validated (CI + laboratory) |
| C-IAM-05 | IAM | T-16 | JWT 900 s; refresh rotation with reuse detection (10 s grace) and family revocation | P/D | A | `modules/sessions` | ASVS V7 | `sessions.service.spec.ts`; laboratory | Validated (laboratory) |
| C-IAM-06 | IAM | T-16 | Idle 7 days (web 30 min) and absolute 30 days | P | A | `modules/sessions` | ASVS V7 | Unit test | Validated (CI) |
| C-IAM-07 | IAM | T-23 | Channel binding: web by cookie, mobile by Bearer; admins on the web only | P | A | Channel policy | ASVS V7 | `auth.e2e-spec.ts` | Validated (CI) |
| C-IAM-08 | IAM | T-20 | Global guards Throttler → CSRF → JWT → Roles → AccountState | P | A | `app.module.ts` | API5:2023 | `admin-users.e2e-spec.ts` | Validated (CI) |
| C-IAM-10 | IAM | T-15 | Password reset tokens expire after 30 min | P | A | Auth module | ASVS V6 | e2e suite | Validated (CI) |
| C-WEB-01 | Web | T-19 | `__Host-` cookies, `HttpOnly`, `Secure`, `SameSite=Strict` | P | A | `auth-cookie.service.ts` | ASVS V7 | e2e suite | Validated (CI) |
| C-WEB-02 | Web | T-18 | Origin/Referer allow-list + signed double-submit CSRF token | P | A | `CsrfGuard` | ASVS V3 | Production P-API-03 | Validated (production) |
| C-WEB-03 | API | T-17 | Validation whitelist, unknown properties refused, no input echo | P | A | `validation.pipe.ts` | API3:2023 | e2e suites | Validated (CI) |
| C-WEB-04 | API | Information disclosure | Uniform error envelope, no stack trace | P | A | `AllExceptionsFilter` | API8:2023 | Unit test | Validated (CI) |
| C-WEB-05 | API | T-19 | Helmet headers, HSTS 1 year, CSP `default-src 'none'` on the API | P | A | `main.ts`, Caddy | ASVS V3 | `curl -I` 2026-12-06 | Deployed (Observed) |
| C-WEB-06 | Web | T-19 | Console CSP | P | A | `next.config.js` | ASVS V3 | ZAP (10 warnings) | Partial: `unsafe-inline` (R-10) |
| C-WEB-07 | API | T-11 | Global 100/60 s plus 18 named in-memory policies | P | A | `ThrottlerModule` | API4:2023 | Production P-API-04 | Validated (production) |
| C-WEB-08 | API | T-30 | Production configuration guard (secure cookies, Swagger off, HTTPS origins, trusted proxy) | P | A | `env.validation.ts` | API8:2023 | `env.validation.spec.ts` | Validated (CI) |
| C-WEB-09 | API | T-17 | Signed, expiring file links | P | A | `local-files.controller.ts` | API1:2023 | e2e suite | Validated (CI) |
| C-WEB-10 | API | T-11 | CORS allow-list; JSON body ≤ 100 kB; Caddy 10 MB (64 KB on device routes) | P | A | `main.ts`, Caddyfile | API4:2023 | Configuration observed | Deployed |
| C-WEB-11 | API | T-17 | Object-level ownership checks on incidents, events, cars and family data | P | A | Services and policies | API1:2023 | e2e suites | Validated (CI) |
| C-DAT-01 | Privacy | T-22 | Pino serializers remove secrets and personal fields; bounded metric labels | P | A | `pino-options.ts`, `app-metrics.ts` | Logging Cheat Sheet | Unit tests | Validated (CI) |
| C-DAT-02 | Audit | Repudiation | Append-only audit trail, sanitized metadata | D | A | `audit` module | ISO/IEC 27002 8.15 | Unit tests | Validated (CI); R-14 to triage |
| C-DAT-03 | Privacy | T-17, T-22 | `privacy.*` events on 19 sensitive routes (category, scope, count only) | D | A | `@SensitiveDataAccess` | ISO 27799 | Laboratory PRV-01..07 | Validated (laboratory) |
| C-DAT-04 | Privacy | Over-retention | Purge: event details 90 days, incident summaries 365 days, locations 90 days | C | A | Retention jobs | GDPR Art. 5(1)(e) | Unit tests | Validated (CI) |
| C-DAT-05 | Database | T-30 | TLS `verify-full` with pinned CA to the managed database | P | A | `DATABASE_URL`, `supabase-ca.crt` | ISO/IEC 27002 8.24 | Configuration observed | Deployed |
| C-DAT-07 | Privacy | T-25 | Emergency SMS template: name, time, phone, position link; no diagnosis | P | A | Notification templates | GDPR Art. 5(1)(c) | Template review | Implemented |
| C-DAT-08 | Privacy | T-17 | Family sharing per member, off by default, consent time recorded | P | A | Family module | GDPR Art. 7 | `families.e2e-spec.ts` | Validated (CI) |
| C-DAT-09 | Privacy | T-22 | No raw signal, image, video or audio field in the device API | P | A | `DeviceEventDto`, `AiProvenanceDto` | GDPR Art. 25 | DTO review | Implemented |
| C-PLT-01 | Platform | T-29 | Distroless API, uid 65532, read-only root, `cap_drop ALL`, `no-new-privileges` | P | A | Dockerfile, Compose | CIS Docker (principle) | `docker inspect` 2026-12-07 | Deployed (Observed) |
| C-PLT-02 | Supply chain | T-26, T-27 | Digest pinning; cosign keyless signature; SBOM | P | A | `containers.yml` | SLSA v1.2 | `cosign verify` 2026-12-05 | Deployed (Historical) |
| C-PLT-03 | Supply chain | T-27 | Gitleaks, CodeQL, Semgrep, Trivy (fs, IaC, image) | D | A | `security.yml`, `containers.yml` | NIST CSF DE.CM | 217 open alerts | Partial: audit mode (R-02) |
| C-PLT-04 | Supply chain | T-19, T-27 | Nightly ZAP DAST on an isolated production-mode stack | D | A | `dast.yml` | ASVS | ZAP report (0 high) | Implemented (audit mode) |
| C-PLT-06 | Host | T-28 | UFW default deny, SSH keys only, fail2ban, AppArmor, unattended upgrades | P | A | VPS | CIS Ubuntu 24.04 | Observed 2026-12-07 | Deployed (root login by key allowed, R-21) |
| C-PLT-07 | Network | T-33 | SIEM transport over Tailscale; no public SOC port; dashboard on loopback | P | A | Tailscale, Wazuh Compose | NIST CSF PR.IR | Sockets observed | Deployed (policy not evidenced, R-24) |
| C-PLT-08 | Host | T-28, T-29 | FIM on deployment files, secrets and system configuration, without content capture | D | A | `mediane-prod` group | CIS, ISO/IEC 27002 8.16 | Configuration observed; results not exported | Deployed (results pending) |
| C-PLT-09 | Supply chain | T-26 | GitHub Actions pinned by full SHA | P | A | Workflows | SLSA | Repository | Implemented |
| C-PLT-10 | Supply chain | T-26 | SLSA provenance attestation and self-verification | D | A | `actions/attest` | SLSA v1.2 | `gh attestation verify` | Deployed (Historical) |
| C-PLT-11 | Deployment | Availability | Read-only preflight, post-deployment 15-minute watch, rollback to noted digests | C | M | `preflight.sh`, runbook | NIST CSF RC | 2026-12-05: 15/15 checks | Validated (Historical) |
| C-PLT-12 | Supply chain | T-27 | Dependency review blocks high-severity or denied-licence dependencies on PRs | P | A | `security.yml` | — | PR checks | Implemented (blocking) |
| C-PLT-13 | Supply chain | Secret leak | GitHub secret scanning with push protection | P | A | Repository setting | — | 0 secret-scanning alerts | Implemented |
| C-PLT-14 | Host | T-29 | Docker socket reached only through a filtering proxy; internal Docker networks; Grafana on loopback | P | A | Compose | CIS Docker | Observed | Deployed |
| C-PLT-15 | Edge | T-22, T-11 | Caddy: automatic HTTPS, `Server` removed, `/metrics` 404, client `X-Forwarded-For` not trusted | P | A | Caddyfile | ASVS V12 | Observed TLS 1.3 | Deployed |
| C-DET-01 | Detection | All | Structured `mediane.security/1` events (74 actions, 99 reasons) | D | A | `security-events/` | Logging Cheat Sheet | `security-events.e2e-spec.ts`; production 11 events | Validated (production) |
| C-DET-02 | Detection | T-15, T-06 | Prometheus security alerts (7) and SIEM health alerts (4) | D | A | `observability/prometheus/rules` | NIST CSF DE.AE | `promtool` in CI | Implemented |
| C-DET-03 | Detection | T-15, T-06, T-18, T-21 | 56 Wazuh rules, 8 correlation rules | D | A | Rule XML on the SOC | MITRE ATT&CK | 74/74 synthetic; 9 rules on production events | Validated (gaps: 100173 list, 100174/100187) |
| C-DET-05 | Detection | T-32 | Security log files `0640`, directory `0750`, append-only for the API | P | A | `prepare-host.sh` | Logging Cheat Sheet | Observed | Deployed |
| C-DET-06 | Detection | Log loss | Rotation by rename + create, reopen on inode change or SIGHUP; drop metric and alert | D/C | A | `security-log-file.ts`, logrotate | — | Laboratory 60/60 + 60/60; 0 drops | Validated (laboratory) |
| C-DET-07 | Detection / privacy | T-22 | Sanitized Caddy SIEM logger (query, invitation codes, file names, headers removed) | P | A | `siem-access-log.caddy` | Logging Cheat Sheet | 0 canary in production | Validated (production) |
| C-DET-08 | Endpoint | T-28 | SCA, rootcheck, syscollector, vulnerability detection | D | A | Agent configuration | CIS | Results not exported | Deployed (results pending) |

**Count**: 68 controls: 33 validated by tests (8 of them with production evidence: C-DEV-01, C-IAM-02,
C-WEB-02, C-WEB-07, C-PLT-11, C-DET-01, C-DET-03, C-DET-07), 13 deployed and observed, 17 implemented
and checked by code review or manual test only, 5 partial.

### Missing or rejected controls

| ID | Control | Reason | Risk |
| --- | --- | --- | --- |
| C-IAM-04 | MFA mandatory for administrators | Made optional in `5f75f0c` | R-16 |
| C-IAM-09 | Breached-password check | Not implemented | R-15 |
| C-DEV-09 | ESP32 secure boot and flash encryption | Not implemented | R-31 |
| C-DEV-10 | Authenticated in-vehicle messages (SecOC-style), CAN bus | Not implemented | R-32, R-35 |
| — | Signed firmware updates | No update mechanism | R-35 |
| C-DAT-06 | Backups with tested restore | Not implemented | R-20 |
| C-PLT-05 | Branch protection on `main` | Not configured | R-01 |
| C-DET-04 | Automated response (Wazuh Active Response) | Disabled by decision (ADR-0012) | — |
| — | Alert on Wazuh agent disconnection | Not configured | R-23 |
| — | Device secret in an OS keyring on the cabin unit | Not implemented | R-33 |

---

## 27. Residual Risks and Security Limitations

Status was verified on 2026-12-07. "Open" means no treatment and **no documented acceptance**. The only
documented acceptance is RA-2026-01 (R-04, `effect` ReDoS through the Prisma CLI, until 2027-01-31).

| Item | Verified current state | Evidence | Risk | Status |
| --- | --- | --- | --- | --- |
| CAN message authentication | No CAN bus, no SecOC; ESP-NOW with public keys; CRC-8 and counters are not authentication | Firmware, `grep` | R-30, R-32, R-35 | Open (highest risk, T-01 = 5) |
| Physical tampering | No secure boot or flash encryption; USB cable accepts commands; BLE PIN static | Firmware | R-31, T-03, T-04, T-05 | Open |
| Sensor manipulation | No adversarial testing; sensors not authenticated | AI module | T-14 | Open |
| SOC VM availability | Single workstation VM, no HA | SOC observation | R-23 | Open |
| Extended agent disconnection | `disconnected` since 2026-12-06 21:35 UTC at inspection (2026-12-07 08:34 UTC); no alert fired; buffer 5,000 events | VPS `wazuh-control`, agent state | R-23 | Open, observed |
| Production log collection continuity | Production collection across a rotation not verified end to end; events beyond the buffer lost while the SOC is off | Validation report | — | Verification gap |
| Security gates in audit mode | `SECURITY_GATE_MODE` unset; only dependency review blocks | `gh variable list` | R-02 | Open |
| Unresolved vulnerability findings | 217 open code-scanning alerts (Trivy 149 incl. 16 high); Wazuh vulnerability list not exported | Code-scanning API 2026-12-07 | R-02, R-03 | Open (untriaged) |
| Historical secret exposure findings | 6 Gitleaks `generic-api-key` alerts on a removed document, a bench sketch and three test files; none found to be a real credential; ESP-NOW keys and BLE PIN are real and public by design | Code scanning, source review | R-30 | Findings open; ESP-NOW keys open |
| Incomplete security test coverage | 13 rules untested; IoT quota not tested; no DAST in production; Python tests and firmware builds not in CI; no adversarial AI tests | Section 21, CI | — | Open |
| Automotive production validation | Robot scale only; no real vehicle, no CAN, no HIL; bench results not recorded | Section 6 | R-35 | Open |
| No automatic SIEM remediation | Active Response disabled by decision; no SOAR | ADR-0012 | — | By design (no automated change to production) |
| MFA optional for administrators | `MFA_REQUIRED_ROLES = []` | `account-state.ts` | R-16 | Open |
| No branch protection | "Branch not protected" (GitHub API, 2026-12-07) | GitHub API | R-01 | Open |
| Backups | No off-host backup of uploads and configuration; restore never tested | Operations docs | R-20 | Open |
| SSH root login by key, X11 forwarding | `sshd -T` | VPS | R-21 | Open |
| No memory limits, no swap | `api`, `caddy` without limits | `docker inspect` | R-22 | Open |
| Tailnet policy not evidenced | Working copy only | SOC export | R-24 | Open |
| No alert retention | No ISM policy | SOC export | R-25 | Open |
| Unit secret in clear on the laptop | `.gateway/` JSON | Gateway code | R-33 | Open |
| Pickle models | Manifest unsigned, next to models | `models/` | R-34 | Open |
| Emergency SMS without network | No GSM module (`HAS_GSM_MODULE = false`); SMS sent by the backend | `net_setup.h`, notification module | T-24 | Open (paper claim to correct) |

---

## 28. Research Paper Integration

Source: `Paper_EMBS_chalenge.pdf` ("Till All Are Safe: A Secure Autonomous Response…"), read on
2026-12-07. Statements are compared with the repository at `46c6cc3` and the production observations.

### Correction table

| Paper section | Existing statement | Verified current implementation | Required correction | Evidence |
| --- | --- | --- | --- | --- |
| Abstract; V | "a 1:10 car-like robot with three ECUs on a CAN bus" | Three ESP32 boards; two firmware roles (gateway + sensor ECU, drive ECU) linked by **ESP-NOW**; the third board has no firmware; no CAN driver | "three ESP32 boards; the gateway/sensor and drive roles communicate over encrypted ESP-NOW; a CAN implementation is future work" | `firmware/`, R-35 |
| V | "Edge AI computer (Jetson Orin Nano or Raspberry Pi 5)" | The cabin-unit software runs on a **laptop**; no Jetson or Raspberry Pi in the implemented hardware | Replace with "a laptop runs the models in the prototype" | `gateway/`, `server/` |
| V | "a GPS and GSM module" in the cabin unit | No GSM module (`HAS_GSM_MODULE = false`); location from the phone or configuration | Remove GSM; describe Wi-Fi connectivity | `net_setup.h` |
| V | "The Gateway ECU … repeats it every 100 ms, which also serves as a keep-alive" | The **cabin unit** repeats the command every 100 ms over USB serial; the gateway sends a `SensorFrame` every 50 ms | Correct the sender and periods | `robot_link.py`, firmware |
| V | "Every CAN message carries a counter and a checksum" | ESP-NOW frames carry CRC-8 and an alive counter | Replace "CAN message" with "in-vehicle frame" | Firmware |
| VII, Table III | "CRC-8, alive counter, timeouts" against corrupted or frozen frames | Correct, and the paper already says they catch faults, not attacks | Keep; add that the ESP-NOW keys are in public sources | R-30, R-32 |
| VII, Table III | "Fake or replayed cloud event: mTLS, device certificate, HMAC, timestamp, nonce" | HTTPS with **server** authentication only; **no mTLS, no device certificate**; HMAC-SHA256, ±300 s, single-use nonce, plus REPLAY/DELAYED non-actionable | "HMAC-SHA256 request signatures with timestamp window and single-use nonces over server-authenticated TLS" | `device-signature.ts` |
| VII | "The cabin unit has its own certificate and uses MQTT with mutual TLS" | **No MQTT, no mTLS, no device certificate**; HTTPS/REST with a per-unit shared secret | Rewrite (paragraph 2 below) | Section 7 |
| VII, Table III | "Malicious update: signed package, hash check, rollback"; "updates are signed and reversible" | Signed **container images** (cosign, SLSA provenance) and rollback for the cloud; **no firmware update mechanism**, no firmware signing, no secure boot | Restrict the claim to server images; state firmware updates as future work | `containers.yml`, R-31 |
| VII | "The device is hardened [42]" (ETSI EN 303 645) | Static BLE PIN and ESP-NOW keys in public sources; no secure boot | Remove or qualify as "not yet assessed against EN 303 645" | R-30, R-31 |
| VII, Table III | "Health-data leak: local processing, pseudonymised ID, encryption" | Raw signals stay local; only episodes leave; the server links events to named accounts (not pseudonymised); TLS in transit; secrets encrypted at rest; no column-level encryption of health data | "Local processing, data minimization, TLS in transit" | Section 12 |
| VII | "camera frames are deleted after inference" | Not verified in this review; the demonstration replays public datasets | Keep only if verified in code, otherwise remove | — |
| VII, Table III | "administrators use two-factor login" | MFA available but **optional** for all roles | "two-factor authentication is available" | R-16 |
| VII | "data handling follows the GDPR and Tunisian Law 2004-63" | Engineering measures exist; no DPIA, no INPDP declaration, no records of processing | "is designed with GDPR and Law 2004-63 principles in mind; compliance has not been assessed" | Section 12, 25 |
| VII | "Without internet, detection, the pull-over and the SMS still work" | Detection and pull-over work offline (serial path); **the SMS needs the backend and the Internet** | Remove "and the SMS" | Section 6, `net_setup.h` |
| VII, Table III | "SOS not delivered: GSM fallback, delivery check, retries" | Outbox with lease and retries; no GSM fallback; no delivery receipt evidenced | "Outbox with retries; GSM fallback is future work" | T-24 |
| VII, Table III | "CAN injection or replay: message authentication (planned)" | Correct (planned, not implemented) | Keep; name ESP-NOW instead of CAN | R-32 |
| VIII | "pull-over within 300 ms of keep-alive loss" | Keep-alive timeout **1,000 ms → pull-over**; 300 ms **link** timeout → stop in lane | Correct the values | `drive_ecu.ino` |
| VIII, IX | "the robot-car and security tests have not been run yet" | Security tests **were run**: CI e2e suites; laboratory 50/50; production 14/15; SIEM 74/74 synthetic, 11/11 events received, 9 rules validated end to end. Robot-car bench results are not recorded | Add the security results (paragraph 7); keep the robot-car limitation | Sections 23–24 |
| VII | "six trust domains" | The implementation has twelve boundaries TB0–TB11 (adds SOC, CI/CD, database, SMS) | Optionally extend | Section 5 |
| — | Nothing on monitoring | A Wazuh SIEM with 56 rules exists and was validated | Add (paragraph 5) | Section 18–21 |

### Publication-ready paragraphs (IEEE style)

**1. Cybersecurity architecture.** Mediane applies defense in depth across six layers: the in-vehicle
link, the device-to-cloud link, the application programming interface (API), the database, the
container host and an isolated security operations center (SOC). The cabin unit can send only three
commands (emergency, normal, reset), and a reset is accepted only when the vehicle is parked, so a
faulty or compromised detector cannot command speed or steering. Threats were identified with STRIDE
at twelve trust boundaries and rated with an impact–feasibility matrix modelled on Annex H of ISO/SAE
21434 [6], which is used as an engineering guide; no conformity assessment has been performed.

**2. IoT and identity security.** Each cabin unit and each vehicle holds a distinct shared secret
issued at provisioning. Every request to the server is signed with HMAC-SHA256 over the method, path,
timestamp, a single-use nonce and a hash of the body, and is rejected outside a ±300 s window or when
the nonce has been seen before. Transport uses TLS with server authentication; mutual TLS and device
certificates are not used. Detections marked as replayed or older than 60 s are stored but can never
open an emergency. Commands to the vehicle are signed by the server and expire after 30 s. Human users
authenticate with Argon2id-hashed passwords, rotating refresh tokens with reuse detection and optional
TOTP two-factor authentication. Inside the vehicle, frames carry a CRC-8 and an alive counter, which
detect faults but do not authenticate the sender; message authentication remains future work.

**3. Privacy-preserving monitoring.** Raw physiological signals remain on the cabin unit; only a
confirmed alarm episode leaves the vehicle, with event type, time, confidence, optional vital signs
and location, and model provenance. Security monitoring is designed not to become a new leak: the API
emits one structured event per security fact built from a field whitelist, and the reverse proxy
removes query strings, invitation codes and headers from its access log. In a production test with
synthetic canary credentials placed in the query string, headers and body, a direct search of both
log files found no occurrence of any canary value.

**4. Secure production deployment.** The server components run as signed container images built by
a hosted pipeline that also publishes a software bill of materials and SLSA build provenance; images
are deployed by digest after signature and provenance verification. The API runs as a non-root user
with a read-only file system and no Linux capabilities, behind a reverse proxy that is the only
Internet-facing service. The host enforces a default-deny firewall and key-only SSH. Security scanners
run in continuous integration but, at the time of writing, report findings without blocking merges.

**5. SIEM and detection engineering.** A Wazuh 4.14.11 single-node SOC runs on a separate virtual
machine and receives the security and access logs from a host agent over a WireGuard-based overlay
network, with no SOC port exposed to the Internet. Fifty-six custom rules, eight of which correlate
repeated events in time windows of 60 to 300 s, cover authentication, multi-factor authentication,
token reuse, device authentication and replay, cross-site request forgery, rate limiting, access to
medical data and reconnaissance. Automated response is deliberately disabled.

**6. Experimental cybersecurity methodology.** Validation was performed in three classes that are
reported separately: (i) synthetic rule tests, in which each rule is exercised with positive and
negative log samples through the Wazuh rule-testing tool; (ii) laboratory tests on the production
container stack, built from the same commit and run in production mode, which verify that the
application emits the expected event; and (iii) a production campaign of about 34 unauthenticated
synthetic requests, tagged with traceable request identifiers and kept below alerting thresholds.
No real account, patient, vehicle command or emergency message was used.

**7. Experimental cybersecurity results.** All 74 synthetic rule tests passed. The laboratory run
passed 50 of 50 application scenarios, and log rotation under traffic retained 60 of 60 API events
and 60 of 60 proxy lines. In production, 14 of 15 scenarios passed; the remaining case reached the
configured sign-in rate limit because of an ordering error in the test plan and is reported as
failed. All 11 security events written by the API were received by the SIEM with their expected rule,
including a brute-force correlation alert (rule 100180) and a scanner correlation alert (rule 100186);
no security event was dropped. Nine of the 56 rules were thus validated end to end on production
traffic. The campaign also revealed two detection gaps: an incomplete list of scanner paths and an
enumeration rule that expects a different HTTP status. These results concern a small set of chosen
synthetic cases and do not measure detection performance against real attacks.

**8. Residual risks and limitations.** The prototype does not implement a CAN bus, secure onboard
communication, secure boot, flash encryption or signed firmware updates, and the keys of the
in-vehicle radio link are present in the public source code; the vehicle side must therefore be
considered unauthenticated against a nearby attacker. Two-factor authentication is optional for
administrators, the SOC runs on a single workstation virtual machine and was observed disconnected
for several hours, security gates operate in audit mode, and emergency SMS delivery depends on network
connectivity. The work claims no regulatory compliance or certification.

---

## 29. Presentation and Jury Defense

### What to present

| Topic | Key message | Suggested diagram | Evidence to show |
| --- | --- | --- | --- |
| Defense in depth | Six layers; the car accepts three commands only | [Section 3](#3-cybersecurity-architecture) defense-in-depth diagram | Firmware `readCommands()`; state machine (section 6) |
| Secure deployment | Signed, attested images deployed by digest; hardened container | Production deployment (section 14) | `cosign verify` output; `docker inspect` summary |
| IoT authentication | HMAC + timestamp + nonce; replay never actionable | IoT sequence (section 7) | e2e test names; production alerts 100131 |
| Wazuh architecture | Separate SOC, private overlay, no public port | SIEM architecture (section 18) | Socket table; agent group configuration |
| Attack demonstrations | Brute force → 100180; scanner → 100186; rogue device → 100131 | Correlation sequence (section 21), scenarios diagram (section 23) | Alert table of 2026-12-06; dashboard screenshots (to be captured from the SOC, sanitized) |
| Medical data protection | Raw signals stay local; privacy events without data; minimal SMS | Privacy data flow (section 12) | DTO fields; canary result 0 |
| DevSecOps | Six scanners, SBOM, provenance; gates in audit mode (said openly) | DevSecOps pipeline (section 16) | Workflow files; alert counts |
| Results | 74/74, 50/50, 14/15, 11/11, 9 rules end to end, 0 leaks, 0 drops | Results table (section 24) | Validation report |
| References | ISO/SAE 21434 as a guide, OWASP ASVS/API Top 10, MITRE ATT&CK; no certification | Traceability matrix (section 25) | — |

No sanitized SOC screenshot is stored in the repository. Capture them from the SOC dashboard before the
defense, hide addresses and agent names, and keep the originals out of Git.

### Likely questions and evidence-based answers

| Question | Answer |
| --- | --- |
| Is the CAN bus secure? | There is no CAN bus in the prototype. The ECUs use ESP-NOW; its keys are in the public repository, and CRC and counters only detect faults. We say so in the risk register (R-30, R-32, R-35); message authentication is future work. |
| Can someone forge an emergency from the Internet? | Not without a unit secret: every device request is HMAC-signed with a timestamp and a single-use nonce, and replayed or delayed detections never open an incident. Three forged requests in production were rejected and detected (rule 100131). |
| Why not mutual TLS? | The ESP32 and cabin unit use a per-device shared secret with request signing over server-authenticated TLS. It protects integrity and freshness at the application layer; mTLS would add device identity at the transport layer and is not implemented. |
| What does 74/74 prove? | That each rule matches its samples and negative samples stay quiet. It does not prove detection of real attacks; production evidence covers 9 rules. |
| Why did a production test fail? | The test plan reused a sign-in slot, so the request hit the rate limit (429). The control behaved correctly; we kept the failure as recorded. |
| What if the SOC is off? | The agent buffers 5,000 events, then events are lost; no alert fires. We observed it disconnected on 2026-12-07 (R-23). |
| Is the medical data GDPR compliant? | We apply minimization, retention, audit and encryption in transit; no DPIA or legal assessment was done, so we claim no compliance. |
| Do signed images mean signed firmware? | No. Only the three server images are signed; the ESP32 firmware has no signing or update mechanism. |
| Why is MFA optional for administrators? | It was made optional in commit `5f75f0c` for usability; it is an open high-impact risk (R-16), and enforcing it is the first recommendation. |
| Do you block vulnerable code in CI? | Only dependency review blocks; the other scanners run in audit mode with 217 open alerts to triage (R-02). |
| Is the AI robust to spoofing? | No adversarial testing was done; temporal confirmation and the cancel window reduce false alarms, not attacks (T-14). |

---

## 30. Evidence and Technical References

**Verification record.** Date 2026-12-07; repository commit `46c6cc3` (merge of PR #13); production
deployment at `741523d` (merge of PR #12); environments: repository, production VPS (read-only
inspection 2026-12-07 08:34 UTC), SOC VM (read-only observation 2026-12-06 and evidence export
`20261206T144355Z`), GitHub API (2026-12-07).

### Source code and configuration

| Claim | Evidence |
| --- | --- |
| Device request signing | [`device-signature.ts`](../backend/src/modules/devices/domain/device-signature.ts), `DeviceAuthGuard`, device rate limiter |
| AI model allow-list | [`ai-model-manifest.ts`](../backend/src/modules/safety/domain/ai-model-manifest.ts), [`models/manifest.json`](<../AI module/dashboard_ai_models/models/manifest.json>) |
| Security event log | [`security-event.ts`](../backend/src/infrastructure/security-events/security-event.ts), [`security-log-file.ts`](../backend/src/infrastructure/security-events/security-log-file.ts), [`security-logger.ts`](../backend/src/infrastructure/security-events/security-logger.ts), [`sensitive-data-access.ts`](../backend/src/infrastructure/security-events/sensitive-data-access.ts) |
| Event catalog and samples | [`deploy/wazuh/CATALOG.md`](../deploy/wazuh/CATALOG.md), [`deploy/wazuh/samples/`](../deploy/wazuh/samples/iam.jsonl), [`agent.conf.fragment.xml`](../deploy/wazuh/agent.conf.fragment.xml) |
| Log redaction | [`pino-options.ts`](../backend/src/infrastructure/logging/pino-options.ts), [`sanitize-metadata.ts`](../backend/src/modules/audit/domain/sanitize-metadata.ts) |
| Edge configuration | [`deploy/Caddyfile`](../deploy/Caddyfile), [`siem-access-log.caddy`](../deploy/caddy/siem-access-log.caddy), [`compose.siem.yaml`](../deploy/compose.siem.yaml) |
| Host preparation and rotation | [`deploy/siem/preflight.sh`](../deploy/siem/preflight.sh), [`logrotate-siem.conf`](../deploy/siem/logrotate-siem.conf) |
| Firmware | [`sensor_ecu.ino`](../firmware/sensor_ecu/sensor_ecu.ino), [`cloud_link.h`](../firmware/sensor_ecu/cloud_link.h), [`net_setup.h`](../firmware/sensor_ecu/net_setup.h), [`drive_ecu.ino`](../firmware/drive_ecu/drive_ecu.ino) |
| Prometheus alerts | [`observability/prometheus/rules/security.yml`](../observability/prometheus/rules/security.yml) |
| CI/CD | `.github/workflows/ci.yml`, `security.yml`, `containers.yml`, `dast.yml` |

### Tests

| Area | Files |
| --- | --- |
| Device and safety | [`safety.e2e-spec.ts`](../backend/test/safety.e2e-spec.ts), `vehicle.e2e-spec.ts`, `device-signature.spec.ts`, `device-rate-limiter.spec.ts` |
| IAM | `auth.e2e-spec.ts`, `mfa.e2e-spec.ts`, `sessions.service.spec.ts`, `admin-users.e2e-spec.ts` |
| Security events | [`security-events.e2e-spec.ts`](../backend/test/security-events.e2e-spec.ts), `siem-artifacts.e2e-spec.ts`, `security-event.spec.ts` |
| Privacy | `sensitive-data-access.spec.ts`, `safety-retention.service.spec.ts` |
| Prometheus rules | `promtool` tests in CI |

### Reports and evidence outside the repository

| Evidence | Location (kept by the project owner, not in Git) | Content |
| --- | --- | --- |
| SIEM campaign 2026-12-06 | Backup folder `2026-12-06-siem-e2e` (`results.json`, `report.md`) | Production and laboratory results |
| SOC evidence export | `mediane-soc-export-20261206T144355Z` (154 files, self-check passed) | Deployed rules, synthetic results, manager alerts (reduced), dashboards v1 |
| Deployment report | 2026-12-05 | Signature verification, unavailability, 15-minute watch |
| Research paper | `Paper_EMBS_chalenge.pdf` | Section 28 |

Repository documentation: [threat model](10-cybersecurity/threat-model.md),
[risk register](10-cybersecurity/risk-register.md),
[controls matrix](10-cybersecurity/security-controls-matrix.md),
[SIEM validation report](15-siem-and-soc/siem-validation-report.md),
[detection engineering](15-siem-and-soc/detection-engineering.md),
[rule catalog](15-siem-and-soc/custom-rules-catalog.md),
[evidence register](evidence/README.md).

### Commits and pull requests

| Reference | Date | Subject |
| --- | --- | --- |
| `4df4636` | 2026-10-19 | Sign dashboard sessions out after 30 minutes of inactivity |
| `5f75f0c` | 2026-11-16 | Let administrators turn two-step verification off (origin of R-16) |
| `0ac7a0b` | 2026-12-03 | Enforce HTTPS and harden the device transport |
| `99db068` | 2026-12-03 | Harden the robot car link |
| PR #9 (`308a623`) | 2026-12-03 | Transport security |
| `08c2d79` | 2026-12-05 | Structured security event log for the SIEM |
| `c688229` | 2026-12-05 | Ship the security and access logs to Wazuh |
| `bcd113a` | 2026-12-05 | Address the CodeQL findings of the security event code |
| `0be7245` | 2026-12-05 | Update body-parser, undici, cross-spawn and multer |
| PR #12 (`741523d`) | 2026-12-05 | SIEM security events (deployed in production) |
| PR #13 (`46c6cc3`) | 2026-12-06 | Project documentation v2 |

### Official references

| Reference | Publisher page |
| --- | --- |
| ISO/SAE 21434:2021 | <https://www.iso.org/standard/70918.html> |
| UN Regulations 155 and 156 | <https://unece.org/transport/vehicle-regulations-wp29/standards/addenda-1958-agreement-regulations-141-160> |
| ISO 26262-1:2018 | <https://www.iso.org/standard/68383.html> |
| ISO 21448:2022 | <https://www.iso.org/standard/77490.html> |
| ISO 23793-1:2024 | <https://www.iso.org/standard/81711.html> |
| AUTOSAR R25-11 (E2E Library) | <https://www.autosar.org/fileadmin/standards/R25-11/CP/AUTOSAR_CP_SWS_E2ELibrary.pdf> |
| AUTOSAR SecOC (R24-11) | <https://autosar.org/fileadmin/standards/R24-11/CP/AUTOSAR_CP_SWS_SecureOnboardCommunication.pdf> |
| ISO/IEC 27001:2022 | <https://www.iso.org/standard/27001> |
| NIST CSF 2.0 | <https://www.nist.gov/cyberframework> |
| OWASP ASVS | <https://owasp.org/www-project-application-security-verification-standard/> |
| OWASP API Security Top 10 2023 | <https://owasp.org/API-Security/editions/2023/en/0x11-t10/> |
| OWASP MASVS | <https://mas.owasp.org/MASVS/> |
| OWASP Logging Cheat Sheet | <https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html> |
| ETSI EN 303 645 | <https://www.etsi.org/deliver/etsi_en/303600_303699/303645/> |
| CIS Ubuntu Linux Benchmarks | <https://www.cisecurity.org/benchmark/ubuntu_linux/> |
| MITRE ATT&CK | <https://attack.mitre.org/resources/updates/> |
| SLSA v1.2 | <https://slsa.dev/spec/v1.2/> |
| ISO 27799:2025 | <https://www.iso.org/standard/84647.html> |
| IEC 62304 | <https://webstore.iec.ch/en/publication/6792> |
| ISO 14971:2019 | <https://www.iso.org/standard/72704.html> |
| GDPR | <https://eur-lex.europa.eu/eli/reg/2016/679/oj> |
| Wazuh 4.14 documentation | <https://documentation.wazuh.com/current/> |
