---
title: Driver mobile app (Flutter)
document_id: MED-MOB-001
last_reviewed: 2026-12-06
verified_against_commit: 741523d
implementation_status: implemented (Android released; iOS not distributed)
deployment_status: production (APK 1.3.0 via GitHub Release)
validation_scope: source code; CI format, analyze and 162 tests
classification: public-sanitized
---

# Driver mobile app (Flutter)

`driver_health_app` is the drivers' client: onboarding, safety status and incidents, SOS, family,
robot car, notifications and account security. Package ID `com.cabinguard.mobile`, version 1.3.0+4.

## Stack

| Concern | Choice |
| --- | --- |
| Framework | Flutter (Dart), Android minSdk 24 |
| State and DI | Riverpod |
| Navigation | `go_router` with guarded routes and deep links (`app_links`) |
| HTTP | Dio with the API envelope and Bearer sessions |
| Secrets | `flutter_secure_storage` (Android Keystore; iOS Keychain `first_unlock_this_device`) |
| Device features | `local_auth` (biometric unlock), `flutter_blue_plus` (car pairing), `mobile_scanner` (family QR codes), `image_picker`, `connectivity_plus`, `share_plus` |
| Models | Freezed and JSON Serializable |

## Code organisation

`lib/app` (application widget, router, guards), `lib/core` (configuration, networking, session,
storage, security, theme, errors) and `lib/features/<feature>/{data,domain,application,presentation}`
for: `startup`, `auth`, `account_activation`, `password_recovery`, `driver_profile`, `home`,
`safety`, `family`, `car`, `notifications`, `security`, `foundation`.

## Screens (`lib/app/router/app_routes.dart`)

| Area | Routes |
| --- | --- |
| Start-up | Splash, maintenance, mandatory update, offline, unavailable |
| Authentication | Login, login verification (MFA), forgot and reset password, accept invitation, session ended, unlock |
| Onboarding | Secure account (password change), authenticator setup and recovery codes, profile, emergency contacts |
| Safety | Home dashboard, history and event detail, incident detail, SOS |
| Family | Family, join (code or QR scan), invite, requests, sharing settings, member detail |
| Car | Car status, BLE pairing, Wi-Fi network setup |
| Account | Profile and details, contacts, photo, security (sessions, authenticator, recovery codes), notifications and preferences |

## Sign-in layout (Repository)

The sign-in screen centers its brand header, form panel and security footer as one group within
the safe viewport. It scrolls when the keyboard or larger text reduces the available space. The
password field shows an “Enter your password” placeholder and retains its visibility toggle.

## Navigation rules

| Rule | Implementation |
| --- | --- |
| One Back rule | `context.popOrGo(parent)` (`back_navigation.dart`) returns to the previous screen, or to the logical parent when the screen was opened from a link: Car → Profile, member → Family, event → History |
| Unsaved changes | Family sharing and notification settings wrap their form in `UnsavedChangesGuard`. The toolbar Back and the system Back gesture both ask “Save changes / Discard / Keep editing”. The Save button is pinned above the keyboard (`ContentPage.bottomBar`) |
| Home status card | With monitoring, the driver card opens My car and names the action (“Review monitoring”, “View connection”, “Finish car setup”); the header avatar opens Profile |
| Family shortcuts | Invite · Requests (count) · Sharing sit under the family summary; the Family tab shows a badge for waiting join requests |
| Mandatory update | “Download update” opens `/mobile-download` on the site that serves the terms; “I’ve updated — check again” retries start-up; “Get help” opens the support URL |
| Profile | Help & support, privacy policy and terms (bootstrap URLs) open in the browser; the app version is shown; Sign out asks for confirmation |

## Data refresh

The app polls the API while it is open. Since 1.3.0, Firebase Cloud Messaging tells it about new
notifications in the background; the push carries only a category and an opaque id, and the app
reads the content from the API ([Firebase integration](../FIREBASE_INTEGRATION.md)).

| Data | Interval |
| --- | --- |
| Active incident | 2 s |
| Remote car state | 2 s (retry after 5 s) |
| Home dashboard | 15 s, 5 s while an incident is active |
| Access token | Refreshed 30 s before expiry |

## Local security

| Control | Implementation |
| --- | --- |
| Tokens at rest | Secure storage only, never in shared preferences |
| App lock | Optional biometric unlock (`app_lock.dart`, `biometric_authenticator.dart`), feature-flagged by the API bootstrap |
| Screen capture | `FLAG_SECURE` on screens that show secrets (`secret_screen_guard.dart`) |
| Transport | `APP_ENV=production` refuses a non-HTTPS API at start-up; cleartext HTTP is allowed only in debug builds or with the explicit `-P allowCleartext=true` build flag |
| Version enforcement | Mandatory-update screen below `minimumSupportedVersion` |
| Car pairing | BLE characteristics require an encrypted, MITM-protected link with the PIN shown on the robot |

## Android permissions

`INTERNET`, `POST_NOTIFICATIONS` (asked after sign-in, Android 13+), `CAMERA` (QR codes, profile photo), `USE_BIOMETRIC`, `BLUETOOTH_SCAN` with
`neverForLocation`, `BLUETOOTH_CONNECT`; legacy Bluetooth and location permissions are limited to
Android 11 and below (`maxSdkVersion="30"`).

## Build, run, release

```bash
flutter pub get && dart run build_runner build --delete-conflicting-outputs
flutter run --dart-define=APP_ENV=development --dart-define=API_BASE_URL=http://10.0.2.2:4000/api/v1
```

Per-machine build settings live in ignored `env/*.json` files copied from the tracked
`*.example.json`. Release: [mobile-release.md](../17-operations/mobile-release.md).

## Tests

`flutter test` (162 tests in CI on `741523d`), `flutter analyze`, `dart format`. No integration test
runs in CI.
