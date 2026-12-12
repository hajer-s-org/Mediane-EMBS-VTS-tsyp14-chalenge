---
title: Deployment runbook (VPS backend, Vercel console, clients)
document_id: MED-OPS-001
last_reviewed: 2026-12-06
verified_against_commit: 741523d
implementation_status: implemented
deployment_status: production
validation_scope: procedure from deploy/deploy.sh and the 2026-12-05 deployment; VPS state observed 2026-12-06
classification: public-sanitized
---

# Deployment runbook

## Topology

```mermaid
flowchart LR
  B[Browser] -->|HTTPS| V[Vercel: Next.js console]
  V -->|rewrite /api/v1/*| C[Caddy on the VPS]
  M[Mobile app] -->|HTTPS| C
  G[Cabin gateway] -->|HTTPS, HMAC-signed| C
  C --> A[NestJS API]
  A -->|TLS verify-full, session pooler| S[(Supabase PostgreSQL)]
  A --> U[(uploads volume)]
```

| Element | Value |
| --- | --- |
| Source of production deployments | `main` of the deployment repository (`mediane` remote); see [change-management.md](change-management.md) |
| VPS checkout | `/opt/mediane` (observed at `741523d` on 2026-12-06) |
| API host | `<api-domain>`, certificate from Let's Encrypt via Caddy |
| Console | Vercel project, root directory `frontend/apps/web`, production URL `<vercel-production-host>` |
| Database | Supabase, `DATABASE_MODE=external`, session pooler, TLS `verify-full` with the pinned CA `deploy/supabase-ca.crt` |
| Bundled PostgreSQL | Defined behind the `local-db` profile; its volume is kept as a rollback copy |

The browser API base is `/api/v1` on the Vercel origin, so the `SameSite=Strict` session cookies stay
first-party. Do not point the browser at the VPS origin directly: changing CORS does not solve the
cookie restriction.

## Backend release (routine)

1. **Merge** to `main`. The *Containers* workflow builds, scans, signs and publishes
   `ghcr.io/<owner>/cabinguard-backend` and `cabinguard-migrate` with the tag `sha-<7-char merge sha>`.
2. **Resolve and verify the digests** (cosign 3 or later; cosign 2 finds no signature):

   ```bash
   docker buildx imagetools inspect ghcr.io/<owner>/cabinguard-backend:sha-<sha>
   cosign verify … # command in the header of .github/workflows/containers.yml
   ```

3. **Note the rollback target**: the running digests of `api` and `migrate`.
4. **Preflight** (read-only, prints no secret):

   ```bash
   set -o pipefail
   sudo bash deploy/siem/preflight.sh /opt/mediane 2>&1 | tee ~/preflight-$(date -u +%Y%m%dT%H%M%SZ).txt
   echo "preflight exit=${PIPESTATUS[0]}"   # 0 = no FAIL
   ```

5. **Update the checkout and pin the images**: `git pull --ff-only`, back up `deploy/.env`, set
   `BACKEND_IMAGE` and `MIGRATE_IMAGE` to `…:sha-<sha>@sha256:<digest>` (never `:main`, which moves
   with every merge).
6. **Deploy**: `bash deploy/deploy.sh` (when driven through `ssh … bash -s`, redirect its stdin from
   `/dev/null`). The script:
   - validates the Compose configuration;
   - pulls the images;
   - starts the bundled database only when `DATABASE_MODE=container`;
   - runs the one-shot `migrate` container (`prisma migrate deploy`);
   - creates or updates the read-only `mediane_monitor` role when observability is enabled;
   - starts `api` and `caddy` and waits for them to be healthy;
   - starts the observability stack and recreates the five services whose configuration files are
     bind-mounted.
7. **Verify**: `https://<api-domain>/api/v1/health` returns 200 with the database up; the Vercel
   `/api/v1/health` reaches the same backend; a sign-in from the console works; Prometheus targets
   are up; `_prisma_migrations` lists the expected migration.
8. **Watch** for 15 minutes: health checks, 5xx rate, `SecurityEventsDropped`.

With `PUSH_FCM_ENABLED=true`, `deploy.sh` also layers `compose.push.yaml`, which mounts the FCM sender
key read-only from `/etc/mediane/firebase/fcm-sender.json`; it stops before deploying when the file
or `FIREBASE_PROJECT_ID` is missing ([Firebase integration](../FIREBASE_INTEGRATION.md)).

`deploy.sh` does not reload Caddy for a Caddyfile-only change: run `caddy validate` then
`caddy reload` inside the Caddy container. It does not deploy the console and has no automatic
database rollback.

### Measured on 2026-12-05 (Historical)

Recreating `api` and `caddy` caused 7.1 s of unavailability (25 probe timeouts and three 502
responses); the rehearsal had measured 9.7 s. The 15-minute watch showed 15/15 health checks at 200
and no 5xx.

## Rollback

| Situation | Action | Limit |
| --- | --- | --- |
| Regression in the release | Set `BACKEND_IMAGE` and `MIGRATE_IMAGE` back to the noted digests, run `deploy.sh` | Does not undo a database migration or data written since |
| Faulty migration | Restore from the database provider's backup, then deploy the previous images | Data written after the backup is lost; plan a maintenance window |
| SIEM-related problem | See [siem-deployment-and-rollback.md](siem-deployment-and-rollback.md) | — |
| Push notifications misbehave | `PUSH_FCM_ENABLED=false` in `deploy/.env`, run `deploy.sh` ([Firebase integration](../FIREBASE_INTEGRATION.md#deployment)) | Registrations are still stored; nothing is sent |

Migrations are forward-only (Prisma). A release that adds a migration must be backward compatible
with the previous image when an image rollback is expected.

## Console (Vercel)

| Setting | Value |
| --- | --- |
| Framework | Next.js |
| Production branch | `main` |
| Root directory | `frontend/apps/web`, with source files outside the root directory included |
| Node.js | 24.x |
| Install command | `cd ../.. && pnpm install --frozen-lockfile`, set in `frontend/apps/web/vercel.json`, which overrides the dashboard. Never start it with `npm exec`: `devEngines` rejects npm (`EBADDEVENGINES`) |
| Build command | `cd ../.. && pnpm exec turbo run build --filter=web`, set in `frontend/apps/web/vercel.json` like the install command |
| Environment | `NEXT_PUBLIC_API_BASE_URL=/api/v1`, `API_PROXY_TARGET=https://<api-domain>` (origin only, no path) |

Both variables are build-time; redeploy after changing them. Previews must use a separate test backend;
never allow every `*.vercel.app` origin on the production API. After a console URL change, update the
backend `FRONTEND_URL`, `MOBILE_LINK_URL` and `CORS_ORIGINS`, then recreate the API.

### Demo film

"Watch demo" on the landing page plays `/media/mediane-demo.mp4`. The console forwards `/media/` to
the VPS, where Caddy serves `deploy/media/` (read-only mount, no listing). The film is public and not
in Git. To replace it, encode a web copy (H.264 720p, AAC, `-movflags +faststart`) and copy it over:

```bash
scp mediane-demo.mp4 <user>@<vps>:/opt/mediane/deploy/media/
```

A first deployment of this route recreates the Caddy container. Browsers may keep the old film for a
day (`Cache-Control: max-age=86400`).

## Clients

- **Cabin gateway (Python)**: `python -m gateway.configure --api https://<api-domain>/api/v1 --serial <serial>`
  in `AI module/dashboard_ai_models`, then enter the device signing secret at the hidden prompt. The
  destination is saved in the ignored `.gateway/dashboard.json`. Queued messages belong to their
  original API and device; never move them between deployments.
- **Mobile app**: copy `driver_health_app/env/production.example.json` to `env/production.json`, set
  the API URL, build with `flutter build apk --release --dart-define-from-file=env/production.json`.
  The App Links host comes from `android/app/build.gradle.kts` (`-P appLinkHost=…`); the signing
  fingerprint is published in `frontend/apps/web/public/.well-known/assetlinks.json`. Release steps are
  in [mobile-release.md](mobile-release.md).

## First installation (reference)

On a fresh Ubuntu host: install Docker Engine and the Compose plugin; allow only 22 (rate-limited),
80 and 443; clone into `/opt/mediane`; `cp deploy/production.env.example deploy/.env && chmod 600
deploy/.env`; fill the values (production requires `COOKIE_SECURE=true`, `SWAGGER_ENABLED=false`,
HTTPS origins and `TRUST_PROXY=1`, see [../03-backend/configuration.md](../03-backend/configuration.md));
log in to GHCR with a read-only package token if the images are private; run `deploy.sh`; create the
first administrator with `docker compose … run --rm api dist/cli.js admin:create`.

Preserve `JWT_ACCESS_SECRET`, `TOKEN_HASH_SECRET`, `MFA_ENCRYPTION_KEY` and the device-encryption
configuration when moving an existing installation: a new key makes MFA secrets and device credentials
unreadable. Enable `SAFETY_WORKER_ENABLED=true` on exactly one active backend.

## Operational checks

```bash
cd /opt/mediane/deploy
docker compose --env-file .env -f compose.prod.yaml ps
docker compose --env-file .env -f compose.prod.yaml logs --tail 100 api caddy
```

Grafana: `ssh -N -L 3101:127.0.0.1:3101 <admin-user>@<vps-public-ip>`, then `http://127.0.0.1:3101`.
