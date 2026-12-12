---
title: Android release and distribution
document_id: MED-OPS-002
last_reviewed: 2026-12-06
verified_against_commit: 741523d
implementation_status: implemented
deployment_status: production (GitHub Release + console download page)
validation_scope: release metadata in the repository; GitHub Release mobile-v1.2.0 observed
classification: public-sanitized
---

# Android release and distribution

The Android app is distributed outside an app store: a signed APK attached to a GitHub Release, with
its SHA-256 published on the console's `/mobile-download` page. Publishing the hash on another host
means a tampered download cannot also change the value people compare it with.

## Current release (Repository, Observed)

| Item | Value |
| --- | --- |
| Version | 1.2.0 (versionCode 3), `pubspec.yaml` `version: 1.2.0+3` |
| Published | 2026-12-03, GitHub Release `mobile-v1.2.0`, asset `mediane-1.2.0.apk` |
| Minimum Android | 7.0 (API 24) |
| APK SHA-256 and signer certificate SHA-256 | In `frontend/apps/web/app/(marketing)/mobile-download/release.ts` |

The same release key signs every update. Losing it means users must uninstall the app to install
the next version. The key and its `key.properties` are kept outside the repository by the release
owner (`android/key.properties` is ignored by Git).

## Procedure

1. Bump `version:` in `driver_health_app/pubspec.yaml` (the build number must grow).
   For sign-in layout changes, check portrait and landscape layouts, keyboard scrolling, and the
   empty password placeholder before packaging the APK.
2. Build against the production API:

   ```bash
   flutter build apk --release --dart-define=APP_ENV=production --dart-define=API_BASE_URL=https://<api-domain>/api/v1
   ```

   `APP_ENV=production` refuses a non-HTTPS API URL at startup. Release builds refuse cleartext HTTP
   unless built with `-P allowCleartext=true`, which is reserved for LAN demos and never used for a
   published APK.
3. Compute `sha256sum` of the APK and of the signing certificate (`apksigner verify --print-certs`).
4. Create the GitHub Release `mobile-v<version>` with the asset `mediane-<version>.apk`.
5. Update `release.ts` (version, versionCode, date, URL, size, SHA-256) and deploy the console.
6. Set `MOBILE_LATEST_VERSION` in the VPS `deploy/.env`, and `MOBILE_MINIMUM_SUPPORTED_VERSION` when
   older versions must stop working, then recreate the API. Both are returned by the mobile bootstrap
   endpoint.

At startup the app compares its version with `minimumSupportedVersion` and shows a mandatory-update
screen when it is older. `latestVersion` is parsed but not used by the app (no optional-update prompt).

## Not in place

- No store distribution and no automatic update: users download the new APK from the page.
- Push notifications (FCM, since 1.3.0) are supplementary: SMS and e-mail stay the out-of-app channels
  for emergencies ([Firebase integration](../FIREBASE_INTEGRATION.md)). The Firebase client
  configuration (`android/app/google-services.json`, `lib/firebase_options.dart`) holds identifiers,
  not secrets; add every new signing key's SHA-1/SHA-256 to the Firebase Android app.
- No iOS distribution build is documented.
