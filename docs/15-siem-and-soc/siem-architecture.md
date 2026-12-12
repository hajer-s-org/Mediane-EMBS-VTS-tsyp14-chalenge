---
title: SIEM architecture
document_id: MED-SIEM-001
last_reviewed: 2026-12-06
verified_against_commit: 741523d
implementation_status: implemented
deployment_status: production (VPS agent and log sources); SOC VM partially verified
validation_scope: production (application, agent and manager side), laboratory, synthetic rule tests (SOC export of 2026-12-06)
classification: public-sanitized
---

# SIEM architecture

## Purpose and scope

This document describes how security-relevant activity of the Mediane production system reaches the
Wazuh SIEM, and which part of that chain is verified. It covers the log producers on the production
VPS, the Wazuh agent, the network path to the SOC virtual machine and the Wazuh single-node stack.
Detection content (rules) is in [detection-engineering.md](detection-engineering.md).

## Components

| Component | Location | Role | Evidence |
| --- | --- | --- | --- |
| NestJS API `SecurityLogger` | VPS, container `api` (uid 65532) | Writes `mediane.security/1` events to `/var/log/mediane/api/security.jsonl` | Repository; Observed 2026-12-06 (file present, 0640 65532:65532) |
| Caddy `siem` logger | VPS, container `caddy` | Writes the sanitized access log to `/var/log/mediane/caddy/access.jsonl` | Repository; Observed 2026-12-06 |
| `mediane-siem-logrotate.timer` | VPS host, systemd | Hourly rotation of the API security log (rename + create) | Observed 2026-12-06 (timer active) |
| Wazuh agent 4.14.11, ID 001 | VPS host, native package | Reads the two JSON files, the journal, dpkg log, FIM, SCA, rootcheck and syscollector | Observed 2026-12-06 (`wazuh-control info`, `status='connected'`) |
| Tailscale | VPS and SOC VM, native clients | Carries agent traffic to the manager on TCP 1514 | Observed 2026-12-06 (manager address is a tailnet address; peer link `active; direct`) |
| Wazuh manager, indexer, dashboard | SOC VM, Docker Compose single-node | Decoding, rules, alert storage, SOC dashboard | Observed 2026-12-06 (listening sockets; configuration, rules and alerts from the SOC export) |

## Data flow

```mermaid
flowchart LR
  subgraph VPS["Production VPS (Ubuntu 24.04, Docker)"]
    API["NestJS API<br/>SecurityLogger"] -->|"append, O_APPEND<br/>mediane.security/1"| SJ[("/var/log/mediane/api/<br/>security.jsonl")]
    CAD["Caddy 2.11<br/>logger 'siem'"] -->|"sanitized access log"| AJ[("/var/log/mediane/caddy/<br/>access.jsonl")]
    API -->|stdout| DL["Docker 'local' log driver"]
    CAD -->|stdout| DL
    DL --> ALLOY["Alloy"] --> LOKI[("Loki")]
    API -->|":9464 metrics"| PROM["Prometheus"]
    SJ --> AG["Wazuh agent 001<br/>logcollector (json)"]
    AJ --> AG
    J["journald, dpkg.log,<br/>FIM, SCA, rootcheck,<br/>syscollector"] --> AG
  end
  AG -->|"TCP 1514, AES<br/>over Tailscale"| MGR
  subgraph SOC["SOC VM (Ubuntu 24.04, VMware)"]
    MGR["Wazuh manager<br/>decoders + custom rules"] --> IDX[("Wazuh indexer<br/>wazuh-alerts-*")]
    IDX --> DSH["Wazuh dashboard<br/>127.0.0.1:443"]
  end
```

Two streams exist side by side and are not merged:

- **Operational logs** (stdout of every container) go to Loki through Alloy. They are used for
  troubleshooting and are described in [../14-observability/loki-and-alloy.md](../14-observability/loki-and-alloy.md).
- **Security logs** (the two JSONL files) go to Wazuh. They carry only whitelisted fields and are the
  input of the detection rules.

The SIEM overlay changes only one existing behaviour: Caddy's stdout log loses query strings, invite
codes and file names in `request.uri` (see [caddy-security-logs.md](caddy-security-logs.md)).

## Trust boundaries

| Boundary | Crossing | Protection | Evidence |
| --- | --- | --- | --- |
| API container → host file | `write(2)` on a bind-mounted directory | Directory `root:65532 0750`; the API can append but cannot create, rename or delete | Repository (`prepare-host.sh`); Observed |
| Host file → agent | root-owned agent reads files `0640` | No other host user can read the files | Observed (`ubuntu` cannot read `security.jsonl`, deployment report 2026-12-05) |
| Agent → manager | Internet path replaced by the tailnet | TCP 1514 on the manager's tailnet address only; Wazuh AES message encryption; enrollment port 1515 not listening | Observed 2026-12-06 (SOC VM sockets; agent `ossec.conf`) |
| Analyst → dashboard | Local console or SSH tunnel to the SOC VM | Dashboard bound to `127.0.0.1:443` | Observed 2026-12-06 |

## Design decisions

- **Structured events from the application, not log parsing.** The API emits one JSON object per
  security fact, with a versioned schema, so rules match stable fields (`event.action`,
  `event.reason`) instead of free text. See [ADR-0010](../18-architecture-decisions/ADR-0010-structured-security-event-log.md).
- **Separate SOC host.** Detection runs on a VM outside the production VPS, so a compromise of the VPS
  does not give access to the alert store. See [ADR-0011](../18-architecture-decisions/ADR-0011-separate-soc-vm-over-tailscale.md).
- **No automated response.** Active Response is disabled on the agent: alerts inform an analyst and
  never change production. See [ADR-0012](../18-architecture-decisions/ADR-0012-active-response-disabled.md).

## Known limitations

- The SOC VM runs on a workstation hypervisor. When it is off, the agent buffers (client buffer,
  5,000 events at 500 EPS) and reconnects every 60 s; events beyond the buffer are lost. No
  high-availability manager exists.
- Wazuh manager reception of the production campaign events is confirmed by the SOC evidence export
  of 2026-12-06 for the 11 API events; Caddy 401 lines were received but cannot be tied to a request
  (see [siem-validation-report.md](siem-validation-report.md#manager-reception-2026-12-06)).
- Only the API and Caddy are instrumented. The Vercel frontend, Supabase, the AI dashboard on the
  developer laptop and the ESP32 boards send nothing to Wazuh.

## Related documentation

- [Wazuh agent deployment](wazuh-agent-deployment.md) · [SOC platform](wazuh-soc-platform.md)
- [Application security events](application-security-events.md) · [Caddy security logs](caddy-security-logs.md)
- [Log collection and rotation](log-collection-and-rotation.md) · [Validation report](siem-validation-report.md)
- [Tailscale architecture](../12-infrastructure/tailscale-architecture.md)
