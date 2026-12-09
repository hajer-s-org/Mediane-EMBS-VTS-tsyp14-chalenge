# Mediane (CabinGuard)

Mediane is a driver-safety platform built for the IEEE EMBS/VTS **TSYP14 CabinGuard-ADI** challenge.
It detects acute medical events in a driver (cardiac, seizure, stroke), gives the driver a short window
to answer, alerts emergency contacts and family with a minimal message, and brings a robot car to a
safe stop.

| Part | Status |
| --- | --- |
| Backend API (NestJS, PostgreSQL) | Production, on a VPS with Supabase |
| Web console (Next.js) | Production, on Vercel |
| Driver app (Flutter, Android) | Released, version 1.2.0 |
| Cabin unit (Python, four research models) | Laptop demonstration on replayed public datasets |
| Robot car (two ESP32) | Bench prototype |
| Observability and SIEM (Prometheus, Loki, Wazuh) | Production; SOC on a separate VM over Tailscale |

> The detection models are research models. Their accuracy on real drivers is not established, and
> detections from the replay dashboard can never open an emergency incident. No certification or
> regulatory compliance is claimed. See [project status](docs/01-project/README.md#honest-status).

## Documentation

Start at **[docs/README.md](docs/README.md)**. Key entry points:

- [Project overview](docs/01-project/README.md) and [architecture](docs/02-architecture/README.md)
- [API reference](docs/03-backend/api-reference.md) and [data dictionary](docs/04-database/data-dictionary.md) (generated)
- [Threat model](docs/10-cybersecurity/threat-model.md), [risk register](docs/10-cybersecurity/risk-register.md), [privacy](docs/11-privacy-and-compliance/README.md)
- [Deployment runbook](docs/17-operations/deployment-runbook.md)
- [Challenge evidence matrix](docs/19-project-assurance/challenge-evidence-matrix.md)

## Repository layout

```text
backend/               NestJS API, Prisma schema and migrations, CLI, tests
frontend/              pnpm + Turborepo workspace: apps/web (console) and shared packages
driver_health_app/     Flutter driver app
AI module/             Cabin unit: replay dashboard, models, signed gateway
firmware/              ESP32 sketches: sensor and gateway ECU, drive ECU, bench tests
deploy/                Production Compose files, Caddy, deploy.sh, SIEM overlay, Wazuh rules
observability/         Prometheus, Alertmanager, Loki, Alloy and Grafana configuration
docker/                Local PostgreSQL, Redis, Mailpit and observability
design/mobile-app/     Mobile mockups (the rest of design/ and marketing/ is local only)
docs/                  Engineering documentation
```

## Run locally

Prerequisites: Node.js 24, pnpm 12.4.2 (through `corepack`), Docker with Compose, Flutter (Dart
`^3.13.4`), Python 3.12 for the cabin unit.

```bash
cp docker/.env.example docker/.env
cp backend/.env.example backend/.env                      # replace every placeholder secret
cp frontend/apps/web/.env.example frontend/apps/web/.env.local

docker compose --env-file docker/.env -f docker/compose.yaml up -d

cd backend && npm ci && npm run prisma:migrate:deploy && npm run start:dev    # http://localhost:4000
npm run cli -- admin:create                                                     # first administrator

cd frontend && corepack enable && pnpm install --frozen-lockfile && pnpm dev   # http://localhost:3000

cd driver_health_app && flutter pub get && flutter run
```

Secrets can be generated with
`node -e "console.log(require('crypto').randomBytes(48).toString('base64url'))"`; use separate values
for `JWT_ACCESS_SECRET`, `TOKEN_HASH_SECRET` and `MFA_ENCRYPTION_KEY`, and keep `MFA_ENCRYPTION_KEY`
stable. Details: [backend configuration](docs/03-backend/configuration.md),
[cabin unit](docs/08-ai/README.md#run).

## How to run the dashboard

The cabin unit (the live detection dashboard: the four AI models, the "Why this alert?" panel, the
signed gateway to the backend, driver selection and the robot-car link) is in
`AI module/dashboard_ai_models/`. Its README takes a new computer from nothing to a running
dashboard, including every file that is not in git (datasets, Python environment, XAI reference
files, saved monitoring histories, gateway unit secrets and certificates):
[AI module/dashboard_ai_models/README.md, "How to run the dashboard"](AI%20module/dashboard_ai_models/README.md#how-to-run-the-dashboard).
Design, gateway rules and observability: [cabin unit](docs/08-ai/README.md).

## Tests

```bash
cd backend && npm test && npm run test:e2e           # e2e needs TEST_DATABASE_URL
cd frontend && pnpm lint && pnpm typecheck && pnpm build
cd driver_health_app && flutter test
cd "AI module/dashboard_ai_models" && python -m unittest discover -s tests -v   # cabin unit
```

See the [test inventory](docs/16-testing-and-validation/README.md).

## Security

Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).
