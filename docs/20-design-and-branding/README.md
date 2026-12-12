---
title: Design and branding
document_id: MED-DSN-001
last_reviewed: 2026-12-06
verified_against_commit: 741523d
implementation_status: brand applied in the app and the console; mockups are concept material
deployment_status: production (app 1.2.0, console)
validation_scope: tracked mockups, local design folder (not versioned), app theme code, console layout
classification: public-sanitized
---

# Design and branding

## Name

The product was renamed from **CabinGuard** to **Mediane** on 2026-11-16 (commit `5ebecf3`) across
all surfaces. Technical identifiers keep the former name: the Android package
`com.cabinguard.mobile`, image names (`cabinguard-backend`, `cabinguard-web`) and some code
identifiers. Changing them would break installed apps, App Links and deployments.

## Assets (`design/`)

`.gitignore` excludes `/design/` and `/marketing/` ("local design explorations and marketing-video
source/assets are not shipped"). Only the 24 mobile mockups below are tracked; every other folder exists
on the team's machines only.

| Folder | Content | In Git | Status |
| --- | --- | --- | --- |
| `design/mobile-app` | 24 PNG mockups (853 × 1844), screens 01 to 24 of the authentication, family and dashboard flows | Yes | Concept, see below |
| `design/brand/source` | Mediane wordmark on dark and on light, blue app icon | No | Current |
| `design/brand` | Former CabinGuard mark and app icon master | No | Historical |
| `design/brand/previews` | Mobile and web previews | No | Current previews |
| `design/architecture` | Two 1920 × 1080 architecture images, prompts, logo references | No | **Outdated**: inspected on 2026-12-01, they still show the AI service and PostgreSQL on the VPS |
| `design/promo`, `marketing/` | Promotional video and audio sources | No | Marketing material |

The app and console use their own copies of the brand assets (`driver_health_app/assets`,
`frontend/apps/web/public`), which are versioned.

The mockups and architecture images were generated with an image model from written prompts
(recorded in the local `design/architecture/generation-prompts.txt`). Logos of third-party
technologies in those images are rendered reproductions, not the original vector artwork.

### Mobile mockups versus the implementation

The mockups were made before or alongside the backend. Where they differ, the implementation is the
reference:

| Mockup | Implementation |
| --- | --- |
| Register screen and sign-up OTP | No self-registration: accounts come from an administrator invitation |
| Family of eight members | At most 10 members |
| Accept or decline a family invitation | A driver sends a join request with a code or QR code; the owner approves |
| Screens 13 to 24 (password change, profile, contacts, photo, authenticator, recovery codes, family) | Implemented with their backend operations ([mobile app](../06-mobile/README.md)) |

Design direction kept from the mockup notes: decorative road and vehicle artwork, native controls, a
single accessible field behind the six OTP cells, explicit loading and error states, and a
confirmation gesture for SOS.

## Mobile visual system (`driver_health_app/lib/core/theme`)

| Token | Value |
| --- | --- |
| Navy 950 / 900 / 800 | `#031222` / `#071B30` / `#0D2947` |
| Cobalt | `#1268F3` |
| Cyan | `#16D9FF` |
| Mint | `#2EE6B8` |
| Coral | `#FF626B` |
| Amber | `#FFB020` |
| Ice | `#EAF4FF` |
| Slate | `#9EB3CC` |

Typography, bundled in the app (SIL Open Font License, nothing fetched at run time):

| Role | Typeface | Rule |
| --- | --- | --- |
| Interface text, alerts, instructions, SOS | Atkinson Hyperlegible Next | Designed so similar characters (I, l, 1, O, 0) cannot be confused |
| Codes to copy or type (recovery codes, authenticator keys) | Atkinson Hyperlegible Mono | — |
| Large titles of non-critical screens, greetings | Instrument Serif Italic | Never for alerts, instructions or SOS |

The sign-in layout centers the brand, form and security footer as a group, with scrolling when
space is limited. Both sign-in fields have a visible label and placeholder; the password placeholder
reads “Enter your password”. Other authentication panels retain their existing lower placement.

## Web console

Fonts Geist, Geist Mono and Manrope (`next/font`), Tailwind CSS 4 and shared components in
`frontend/packages/ui`. English is the default language; French is available
([web console](../05-frontend/README.md)).
