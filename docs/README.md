---
title: Mediane engineering documentation
document_id: MED-DOC-000
last_reviewed: 2026-12-06
verified_against_commit: 741523d
implementation_status: documentation portal
deployment_status: not applicable
validation_scope: every document states its own scope and evidence
classification: public-sanitized
---

# Mediane engineering documentation

As-built documentation of the Mediane (CabinGuard) platform, verified against commit `741523d` and
the production observations of 2026-12-05 and 2026-12-06. Each statement is backed by an evidence
class (Observed, Repository, CI, Historical, Reported or Gap), explained in the
[documentation conventions](reference/documentation-conventions.md).

## By reader

| You are… | Start with |
| --- | --- |
| Jury or reviewer | [Project overview](01-project/README.md), [challenge evidence matrix](19-project-assurance/challenge-evidence-matrix.md), [security test report](19-project-assurance/security-test-report.md) |
| New developer | [Architecture](02-architecture/README.md), [backend](03-backend/README.md), [code map](reference/code-to-documentation-map.md) |
| Operator | [Deployment runbook](17-operations/deployment-runbook.md), [observability](14-observability/README.md), [SIEM troubleshooting](15-siem-and-soc/siem-troubleshooting.md) |
| Security analyst | [Consolidated cybersecurity report](CYBERSECURITY.md), [threat model](10-cybersecurity/threat-model.md), [risk register](10-cybersecurity/risk-register.md), [detection engineering](15-siem-and-soc/detection-engineering.md) |
| Privacy reviewer | [Privacy and compliance](11-privacy-and-compliance/README.md), [privacy report](19-project-assurance/privacy-report.md) |

## Sections

| Section | Content |
| --- | --- |
| [01-project](01-project/README.md) | Problem, scope, what was built, honest status |
| [02-architecture](02-architecture/README.md) | Context, components, interfaces, data flows, designed-only elements |
| [03-backend](03-backend/README.md) | NestJS API: modules, jobs, authentication, validation, configuration, [API reference](03-backend/api-reference.md) |
| [04-database](04-database/README.md) | PostgreSQL model, SQL invariants, migrations, [data dictionary](04-database/data-dictionary.md), [ER diagram](04-database/entity-relationship-diagram.md) |
| [05-frontend](05-frontend/README.md) | Web console: routes, API access, security headers |
| [06-mobile](06-mobile/README.md) | Driver app: screens, refresh, local security |
| [07-iot-and-vehicle](07-iot-and-vehicle/README.md) | ESP32 units, frames, fail-safes, car link |
| [08-ai](08-ai/README.md) | Models, pipeline, signed gateway, [validation status](08-ai/model-validation.md) |
| [09-business-workflows](09-business-workflows/README.md) | Onboarding, incident escalation, emergency SMS, families, pull-over |
| [10-cybersecurity](10-cybersecurity/README.md) | Threat model, risk register, controls matrix, risk acceptances |
| [11-privacy-and-compliance](11-privacy-and-compliance/README.md) | Processing, data classification, access audit, standards |
| [12-infrastructure](12-infrastructure/README.md) | VPS, Tailscale, storage and resources |
| [13-devsecops](13-devsecops/README.md) | CI pipelines, security scanning, supply chain |
| [14-observability](14-observability/README.md) | Metrics, alerts, logs |
| [15-siem-and-soc](15-siem-and-soc/README.md) | Security events, Wazuh agent and SOC, detection rules, validation |
| [16-testing-and-validation](16-testing-and-validation/README.md) | Test inventory, SIEM detection testing, gaps |
| [17-operations](17-operations/README.md) | Deployment, mobile release, SIEM rollout, change management, backup |
| [18-architecture-decisions](18-architecture-decisions/README.md) | Retrospective ADRs |
| [19-project-assurance](19-project-assurance/README.md) | Challenge matrix, security and privacy reports, engineering review |
| [20-design-and-branding](20-design-and-branding/README.md) | Brand, mockups, visual system |
| [evidence](evidence/README.md) | Sanitized evidence register |
| [reference](reference/documentation-inventory.md) | Inventory and migration matrix, [glossary](reference/glossary.md), [references](reference/references.md), [conventions](reference/documentation-conventions.md) |

## Maintaining this documentation

- Regenerate the references after changing controllers, guards or the Prisma schema:
  `node docs/tools/generate-reference.mjs` (`--check` fails when they are stale).
- Lint with the rules in [`.markdownlint.json`](.markdownlint.json).
- Use placeholders for hosts and addresses (`<api-domain>`, `<vps-public-ip>`, `<soc-tailnet-ip>`); never
  publish secrets, personal data or medical data.
- Update `last_reviewed` and `verified_against_commit` when you re-verify a document.
