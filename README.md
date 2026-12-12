<div align="center">

<img src="docs/assets/readme/logo.png" alt="Mediane" width="420" />

### In-cabin detection of driver medical emergencies, with a secure and fail-safe vehicle response

Built for the **IEEE EMBS / VTS TSYP14 CabinGuard-ADI** technical challenge

[![CI](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/ci.yml)
[![Security](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/security.yml/badge.svg?branch=main)](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/security.yml)
[![Containers](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/containers.yml/badge.svg?branch=main)](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/containers.yml)
[![DAST](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/dast.yml/badge.svg?branch=main)](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/dast.yml)

[**Website**](https://mediane-yb3b-eight.vercel.app/) ·
[**Demo film**](https://mediane-yb3b-eight.vercel.app/media/mediane-demo.mp4) ·
[**Android app**](https://mediane-yb3b-eight.vercel.app/mobile-download) ·
[**Documentation**](docs/README.md) ·
[**Security report**](docs/CYBERSECURITY.md)

</div>

---

## Contents

- [Project overview](#project-overview)
- [Demo and screenshots](#demo-and-screenshots)
- [Key features](#key-features)
- [Artificial intelligence](#-artificial-intelligence-in-cabin-medical-event-detection)
- [IoT and vehicle](#-iot-and-vehicle-secure-fail-safe-safe-stop)
- [Project status](#project-status)
- [System architecture](#system-architecture)
- [Technology stack](#technology-stack)
- [Repository structure](#repository-structure)
- [Getting started](#getting-started)
- [AI dashboard setup](#ai-dashboard-setup)
- [DevSecOps pipeline](#devsecops-pipeline)
- [Security and privacy](#security-and-privacy)
- [Testing and validation](#testing-and-validation)
- [Deployment](#deployment)
- [Observability and SOC](#observability-and-soc)
- [Documentation](#documentation)
- [Roadmap and limitations](#roadmap-and-limitations)
- [Contributing, team and license](#contributing-team-and-license)

## Project overview

A driver who suddenly loses the capacity to drive, through a seizure, a cardiac arrhythmia or arrest,
or a stroke, endangers themselves and everyone around them. The CabinGuard-ADI challenge asks for an
in-cabin system that recognises such a deterioration **early and with few false alarms**, and links
that decision to a **secure, minimum-risk vehicle response** and a **privacy-preserving emergency
message**.

Mediane answers it end to end:

1. A **cabin unit** runs research models on cardiac, movement and face/voice signals.
2. On a detection, the **backend** opens an incident, and the **driver app** gives the driver a short
   window to answer ("I'm fine" or "Get help").
3. Without an answer, **emergency contacts** receive a minimal SMS and e-mail, and the **family** is
   notified in the app.
4. A **robot car prototype** pulls over to the roadside and stops safely.

| Intended users | What they get |
| --- | --- |
| **Drivers** | Monitoring status, incident countdown, SOS button, event history, car pairing |
| **Families** | A private family group, live safety status, alerts when an incident opens |
| **Emergency contacts** | A short SMS and e-mail with only what they need to act |
| **Administrators and fleet operators** | A web console for drivers, cabin units, incidents and security |

## Demo and screenshots

> 🎬 **[Watch the 3-minute demo film](https://mediane-yb3b-eight.vercel.app/media/mediane-demo.mp4)**, or press
> **Watch demo** on the [website](https://mediane-yb3b-eight.vercel.app/).

### Web platform

<p align="center">
  <img src="docs/assets/readme/web-landing.webp" alt="Mediane website, hero section" width="100%" />
</p>

<p align="center">
  <img src="docs/assets/readme/web-mfa.webp" alt="Console: authenticator (TOTP) setup" width="80%" /><br/>
  <sub>Console multi-factor authentication setup (QR code and secret blurred).</sub>
</p>

### AI dashboard (cabin unit)

<table>
  <tr>
    <td width="50%"><img src="docs/assets/readme/ai-dashboard-normal.webp" alt="AI dashboard, normal driving" /></td>
    <td width="50%"><img src="docs/assets/readme/ai-dashboard-alarm.webp" alt="AI dashboard, convulsive seizure detected" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Normal driving: every model below its threshold.</sub></td>
    <td align="center"><sub>Convulsive seizure detected, with per-stage latencies.</sub></td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/assets/readme/ai-dashboard-signals.webp" alt="Live signals, features and detection thresholds" /></td>
  </tr>
  <tr>
    <td colspan="2" align="center"><sub>Live ECG, PPG, accelerometer and face landmarks, the features computed from them, and each model against its rule.</sub></td>
  </tr>
</table>

### Driver app and robot car

<table>
  <tr>
    <td align="center" width="22%"><img src="docs/assets/readme/mobile-home.webp" alt="Driver app home" width="200" /><br/><sub>Home and SOS</sub></td>
    <td align="center" width="22%"><img src="docs/assets/readme/mobile-family.webp" alt="Driver app family" width="200" /><br/><sub>Family</sub></td>
    <td align="center" width="56%"><img src="docs/assets/readme/robot-car.webp" alt="Robot car prototype" /><br/><sub>Robot car: roadside check and pull-over</sub></td>
  </tr>
</table>

## Key features

| | Feature | How it works |
| --- | --- | --- |
| 🫀 | **Medical-event detection** | Cardiac (VT, VF, asystole, extreme bradycardia) with LightGBM on steering-wheel ECG and PPG; seizure and its type from accelerometer and heart rate; stroke from face landmarks and voice. An explainable "Why this alert?" panel describes each alarm. |
| ⏱️ | **Driver response** | The app shows a countdown: the driver confirms they are fine or asks for help. Silence escalates. An SOS button raises an emergency at any time. |
| 🚨 | **Emergency alerts** | Contacts get SMS (TextBee) and e-mail with a minimal message; families get Firebase push and in-app alerts. Every step is audited. |
| 👨‍👩‍👧 | **Family monitoring** | Invite codes, join requests, sharing preferences and a live safety summary for each member. |
| 🚗 | **Safe-stop prototype** | Two ESP32 boards: a sensor and gateway ECU with three ultrasonic sensors and a drive ECU that pulls over, with fail-safes on every lost link. |
| 🛡️ | **Security by design** | Signed device requests, rotating sessions, TOTP MFA, signed container images, SIEM detection. |

## 🧠 Artificial intelligence: in-cabin medical-event detection

Four models watch three emergencies in parallel, each in its own process, and every alarm comes with
an explanation a clinician can read.

### AI at a glance

| | Result | How it was measured |
| --- | --- | --- |
| 🎯 **Cardiac detection on real emergencies** | **95.1 %** detected (137 of 144), **97.5 %** of real ventricular tachycardias (117 of 120) | 144 held-out ICU emergencies never used in training (CinC 2015 test split and VTaC test split), `check_cardiac_heldout.py` |
| 🎲 **Robust to timing** | **90.6 %** detected, **85.3 %** within 20 s, **median 9 s** after the event start | Same 144 records with the 10-s analysis grid shifted 0–9 s: 1,440 runs |
| ⏱️ **Time to alarm** | **10 s** for VT, extreme bradycardia and tonic-clonic seizure, **14.3 s** for stroke, **15 s** for aura | Replay at real speed, `check_scenarios.py`; 10 s is the floor set by the alarm rules |
| 🫀 **Ahead of the ICU monitor** | Ventricular fibrillation flagged **20 s before** the ICU monitor's own alarm | CinC 2015 record `f563l` |
| ✅ **No false alarm** | **0 alarms** in 4 minutes of normal driving signals | Healthy-volunteer scenario |
| ⚡ **Inference speed** | Model call **9 ms** (cardiac), **4 ms** (seizure), **1.2 ms** (stroke); alarm on screen **50–300 ms** after the deciding window | `measure_model_time.py`, one CPU thread; WebSocket client at 1× |
| 📈 **Reported AUC** (training notebooks) | Cardiac **0.991** and **0.941**, seizure **0.851**, stroke **0.94** | Team notebooks and Phase 1 paper; not re-run in this repository |

### The models

| Emergency | Sensors | Features | Model | Runs every | Alarm rule |
| --- | --- | --- | --- | --- | --- |
| **Cardiac**: VT, VF, asystole, extreme bradycardia | Steering-wheel ECG and PPG, 250 Hz | 85 (filters and beat detection, last 60 s) | 5 LightGBM models, averaged | 10 s | One window ≥ 0.50, or 2 in a row ≥ 0.06 |
| **Seizure**, and its type (convulsive or aura) | Seat accelerometer 25 Hz and heart rate | 8, with a 15-s history (gravity removal, FFT band energy) | HistGradientBoosting, plus a logistic-regression type classifier | 5 s | P > 0.70 for 2 blocks in a row |
| **Stroke** | Camera face landmarks (MediaPipe) and voice | 37 face and 26 voice | 2 logistic regressions, fused 0.7 face + 0.3 voice | Each clip | Fused score ≥ 0.50 |

Final decision: among the models in alarm, the highest probability wins; near-ties go to cardiac,
then seizure, then stroke. Thresholds are the ones saved in the model files and are never tuned by the
dashboard.

```mermaid
flowchart LR
  SRC["Sensors every 200 ms<br/>ECG · PPG 250 Hz · accelerometer 25 Hz · face and voice"] --> LOOP["Car loop"]
  LOOP -->|every 5 s| SZ["Seizure worker"]
  LOOP -->|every 10 s| CA["Cardiac worker"]
  LOOP -->|each clip| ST["Stroke worker"]
  SZ --> DEC{"Decision"}
  CA --> DEC
  ST --> DEC
  DEC --> XAI["Why this alert?<br/>2 explanation workers"]
  DEC --> UI["Live dashboard<br/>WebSocket"]
  DEC --> GW["Signed gateway<br/>SQLite outbox → HTTPS + HMAC"]
  DEC --> CAR["Robot car<br/>USB serial 0 / 1 / R"]
  GW --> API["Backend: incident and alerts"]
```

### Explainable AI: "Why this alert?"

Every new alert is explained in two extra helper processes (a fast stage within 0.3 s, then a full
stage), so explanation never delays detection:

- **Exact Shapley values** (256 coalitions) show which features pushed the probability up or down;
- **rules** state the alarm in plain words, for example "movement variability > 31 mg and 3–8 Hz energy
  > 55 % → seizure" (97.7 % agreement with the model);
- **counterfactuals** show the smallest change that would cancel the alarm: on 150 detected seizure
  blocks, **150 of 150** flip, with 1.0 feature changed on average;
- a **feature glossary** turns each feature into a measurement a clinician understands.

The explanation layer was recomputed on the production model files and reproduces the team's XAI study:
mean |SHAP| for movement intensity **0.218** against 0.22 in the study, feature-family shares
**68 / 18 / 13 %** (intensity, heart rate, rhythm), and the "no seizure" rule at **99.6 %** agreement
([XAI validation](AI%20module/dashboard_ai_models/xai/VALIDATION.md)).

### Trustworthy by design

| Safeguard | Implementation |
| --- | --- |
| Model integrity | SHA-256 allow-list in `models/manifest.json`, checked when the dashboard loads a model and again by the backend, which rejects any detection whose model, hash and event type do not match |
| Signed detections | Each alarm episode is sent with an exact-byte HMAC and a fresh nonce, over HTTPS to the paired unit only |
| Resilience | Bounded SQLite outbox, retried with backoff and kept across restarts; quarantined if the pairing changes |
| Privacy | Raw samples and normal windows never leave the car: only alarm episodes are sent |
| Safety | Replayed detections are recorded as `REPLAY`; a live detection is actionable only within 60 s on the currently paired unit |
| Monitoring | Prometheus metrics for inference time, predictions, worker availability and failed integrity checks |

Limits, stated plainly: the models were trained on public recordings outside a car, live in-car
acquisition is not wired yet, and the seizure and stroke demonstrations replay data seen in training
([model validation](docs/08-ai/model-validation.md), [cabin unit](docs/08-ai/README.md)).

## 📡 IoT and vehicle: secure, fail-safe safe stop

When the driver cannot drive, the car must get off the road on its own, and nothing on the way may
be spoofed. The robot car prototype implements that chain on two ESP32 boards.

### IoT at a glance

| | |
| --- | --- |
| 🔁 **50 ms** | Sensor frames from the gateway ECU to the drive ECU (three distances and the command) |
| 📶 **100 ms** | Status frames back: state, speed, steering, faults and events |
| 🛑 **300 ms** | Without a valid sensor frame, the car stops in its lane |
| 💓 **1,000 ms** | Without the keep-alive from the cabin unit, the car warns, then pulls over |
| ⌛ **30 s** | A backend command older than this is never delivered |
| 🔐 **3 layers** | HMAC-signed HTTPS to the backend, TLS verified on the board, CRC-8 and counter checks between the boards |

### The safe-stop robot

<p align="center">
  <img src="docs/assets/readme/robot-exploded-view.webp" alt="Exploded view of the Mediane safe-stop robot: body shell, two ESP32 boards, L298N motor driver, steering servo, three ultrasonic sensors, two DC motors and aluminium chassis" width="900" />
  <br/><sub>Exploded view of the prototype (illustration; the body shell is a design concept)</sub>
</p>

The robot is a small car that does what a real vehicle would have to do when its driver collapses:
check the roadside, move to the curb, straighten and stop. Its design splits **sensing and
connectivity** from **actuation**, so the board that moves the wheels never touches a network.

| # | Component | Role in the car |
| --- | --- | --- |
| 01 | Concept body shell | Car-shaped cover over the electronics |
| 02 | Sensor and gateway ESP32 | Reads the three sensors, takes commands from the cabin unit (USB) and the backend (Wi-Fi), Wi-Fi setup over BLE, only way into the car |
| 03 | Drive ESP32 | Runs the pull-over state machine and drives the motors, servo and LEDs; no laptop or Internet link |
| 04 | L298N motor driver | Speed (PWM) and direction for both wheels |
| 05 | Steering servo | Steers towards the curb and straightens again (50 Hz PWM) |
| 06 | Ultrasonic sensors ×3 | Front, right and rear distances up to about 2 m; a sensor is marked faulty after 10 missed echoes in a row |
| 07 | DC motors ×2 | Left and right drive wheels |
| 08 | Aluminium chassis | Carries the boards, motors and wiring |
| | Red and green LEDs | Car state at a glance: green blinking when waiting, green when driving, red blinking during the pull-over, red when parked |

### Hardware architecture

```mermaid
flowchart LR
  CAB["Cabin unit<br/>AI dashboard on the laptop"]
  CLOUD[("Backend API")]
  PHONE["Driver app"]
  subgraph Robot["Safe-stop robot · aluminium chassis"]
    subgraph US["Ultrasonic sensors ×3 · 5 V"]
      SF["Front<br/>TRIG 5 · ECHO 18"]
      SR["Right<br/>TRIG 19 · ECHO 21"]
      SB["Rear<br/>TRIG 22 · ECHO 23"]
    end
    GW["Sensor and gateway ESP32<br/>Wi-Fi · BLE · ESP-NOW"]
    DE["Drive ESP32<br/>pull-over state machine"]
    DRV["L298N motor driver"]
    MR["DC motor<br/>right wheel"]
    ML["DC motor<br/>left wheel"]
    SV["Steering servo<br/>pin 13 · 5 V"]
    LED["Status LEDs<br/>red 18 · green 19"]
  end
  CAB -->|"USB serial: 0 / 1 / R"| GW
  GW -->|"HTTPS, HMAC car key"| CLOUD
  PHONE -->|"BLE with PIN: Wi-Fi setup"| GW
  SF & SR & SB -->|"ECHO through 1 kΩ / 2 kΩ divider"| GW
  GW <-->|"ESP-NOW: sensors 50 ms / state 100 ms"| DE
  DE -->|"ENA 25 · IN1 32 · IN2 33"| DRV
  DE -->|"ENB 26 · IN3 27 · IN4 4"| DRV
  DRV --> MR
  DRV --> ML
  DE -->|"50 Hz PWM"| SV
  DE -->|"220 Ω"| LED
```

The sensors and the servo run on 5 V with a common ground; each 5 V ECHO line goes through a divider
before it reaches the 3.3 V ESP32 input. The L298N enable jumpers are removed so the drive ESP32 sets
the speed of each wheel with its own PWM channel. Wiring and pin maps are in
[`firmware/sensor_ecu`](firmware/sensor_ecu/sensor_ecu.ino) and
[`firmware/drive_ecu`](firmware/drive_ecu/drive_ecu.ino).

### Connectivity architecture

```mermaid
flowchart LR
  subgraph Laptop["Cabin unit"]
    AI["AI dashboard and gateway"]
  end
  subgraph Car["Robot car"]
    GW["Sensor and gateway ECU<br/>ESP32 · 3 ultrasonic sensors · BLE · Wi-Fi"]
    DE["Drive ECU<br/>ESP32 · motors · steering servo · LEDs"]
  end
  API[("Backend API")]
  APP["Mobile app"]
  AI -->|"USB serial: 0 / 1 / R"| GW
  AI -->|"HTTPS, HMAC unit key"| API
  GW -->|"HTTPS, HMAC car key, signed replies"| API
  GW -->|"ESP-NOW every 50 ms"| DE
  DE -->|"ESP-NOW every 100 ms"| GW
  APP -->|"BLE with PIN: Wi-Fi setup"| GW
  APP -->|HTTPS| API
```

Two independent command paths reach the car: the **cable** from the cabin unit (`0` normal and
keep-alive, `1` emergency, `R` reset), and the **backend over Wi-Fi**, where the gateway reports the car
state about once a second and receives the next command in a signed reply. The drive ECU is never
connected to the laptop or the Internet: the gateway is the only way in, and it passes only those
three commands.

### Fail-safe behaviour

| Condition | Reaction of the drive ECU |
| --- | --- |
| Emergency command | Hazard lights, check the roadside, move to the curb, straighten, stop: `PARKED` |
| Keep-alive lost for 1 s while driving | Warning, then pull-over |
| No valid sensor frame for 300 ms, or a sensor fault | Stop in lane |
| Obstacle ahead | Brake hard; drive again once it clears |
| Roadside blocked for 10 s during the pull-over | Stop in lane |
| Reset while not parked, or start without sensors | Refused, and the event is reported |

Every event is sent back to the gateway, shown on the dashboard and recorded in the car timeline the
driver sees in the app.

### Embedded security

| Function | Implementation |
| --- | --- |
| Frames between the boards | Magic byte, CRC-8 and a counter that must move forward by 1 to 50: corrupted, frozen and replayed frames are rejected; unknown commands are ignored |
| Device authentication | Every request to the backend is HMAC-signed with the car key and a nonce; replies are signed too |
| TLS on the board | HTTPS only, server certificate and host name checked against stored roots; `test_tls` proves wrong hosts, unknown authorities and expired certificates are refused |
| Provisioning | API URL, serial, car key and root certificates written over USB and kept in flash |
| Wi-Fi setup | BLE from the app, encrypted and MITM-protected pairing with a PIN printed on the robot |
| Robust networking | NTP with a verified-HTTPS fallback, backoff from 3 s to 60 s with jitter, `Retry-After` honoured, last command ID kept in flash against duplicates |

Bench-test sketches cover ESP-NOW, motors, front following, pull-over, right-side detection, TLS and
ultrasonic sensors (`firmware/test_*`). Next steps: the three-ECU CAN design with AUTOSAR SecOC from
Phase 1 (the ESP-NOW checks detect faults but are not cryptographic authentication), secure boot and
flash encryption ([IoT and vehicle](docs/07-iot-and-vehicle/README.md)).

## Project status

Production services, released apps, research models and prototypes are kept clearly apart:

| Component | Status | Notes |
| --- | --- | --- |
| Backend API (NestJS) | 🟢 **Production** | VPS, Docker Compose behind Caddy, PostgreSQL on Supabase |
| Web console and website (Next.js) | 🟢 **Production** | Vercel |
| Driver app (Flutter, Android) | 🟢 **Released**: 1.4.0 | Signed APK with its SHA-256 on the [download page](https://mediane-yb3b-eight.vercel.app/mobile-download) |
| Observability and SIEM | 🟢 **Production** | Prometheus, Loki, Grafana on the VPS; Wazuh manager on a separate SOC VM |
| Cabin unit and AI models (Python) | 🟡 **Research models** | Laptop demonstration that replays public datasets; accuracy on real drivers **not established** |
| Robot car (two ESP32) | 🟠 **Bench prototype** | ESP-NOW link between the boards; not a vehicle integration |

> [!IMPORTANT]
> Detections from the replay dashboard are stored as `REPLAY` and, by default, never open an
> emergency incident. For the TSYP14 challenge, production runs with a demonstration switch
> (`SAFETY_DEMO_REPLAY_ACTIONABLE`) that lets a replay open a real incident for consenting
> participants; it is marked `demoReplay` in the audit trail and is turned off after the challenge.
> No medical certification or regulatory compliance is claimed. See the
> [honest status](docs/01-project/README.md#honest-status).

## System architecture

```mermaid
flowchart LR
  ADMIN([Administrator]) -->|browser| CONSOLE
  DRIVER([Driver]) -->|Android app| APP
  FAMILY([Family]) -->|app, e-mail| APP
  CONTACTS([Emergency contacts]) -.->|SMS| SMS[TextBee]

  subgraph Edge["In the car (demonstration)"]
    CABIN["Cabin unit<br/>Python · 4 AI models"]
    CAR["Robot car<br/>2 × ESP32"]
  end

  subgraph Cloud["Mediane platform"]
    CONSOLE["Web console<br/>Next.js · Vercel"]
    API["Backend API<br/>NestJS · VPS"]
    DB[("PostgreSQL<br/>Supabase")]
    OBS["Observability<br/>Prometheus · Loki · Grafana"]
  end

  APP["Driver app<br/>Flutter"]
  SOC["SOC<br/>Wazuh manager VM"]

  CONSOLE -->|same-origin /api/v1 rewrite| API
  APP -->|HTTPS, Bearer token| API
  CABIN -->|HTTPS, HMAC unit key| API
  CAR -->|HTTPS, HMAC car key| API
  CABIN -->|USB serial| CAR
  API --> DB
  API --> SMS
  API -->|SMTP| MAIL[E-mail]
  API -->|FCM| APP
  API --> OBS
  API -.->|Wazuh agent over Tailscale| SOC
```

Details: [architecture](docs/02-architecture/README.md), [IoT and vehicle](docs/07-iot-and-vehicle/README.md),
[business workflows](docs/09-business-workflows/README.md).

## Technology stack

| Component | Technologies |
| --- | --- |
| **Backend** | ![NestJS](https://img.shields.io/badge/NestJS_11-E0234E?logo=nestjs&logoColor=white) ![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white) ![Prisma](https://img.shields.io/badge/Prisma_7-2D3748?logo=prisma&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white) ![Supabase](https://img.shields.io/badge/Supabase-3FCF8E?logo=supabase&logoColor=white) |
| **Web** | ![Next.js](https://img.shields.io/badge/Next.js_16-000000?logo=nextdotjs&logoColor=white) ![React](https://img.shields.io/badge/React_19-61DAFB?logo=react&logoColor=black) ![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS_4-06B6D4?logo=tailwindcss&logoColor=white) ![pnpm](https://img.shields.io/badge/pnpm-F69220?logo=pnpm&logoColor=white) ![Turborepo](https://img.shields.io/badge/Turborepo-EF4444?logo=turborepo&logoColor=white) ![Vercel](https://img.shields.io/badge/Vercel-000000?logo=vercel&logoColor=white) |
| **Mobile** | ![Flutter](https://img.shields.io/badge/Flutter-02569B?logo=flutter&logoColor=white) ![Dart](https://img.shields.io/badge/Dart-0175C2?logo=dart&logoColor=white) ![Riverpod](https://img.shields.io/badge/Riverpod-00B4AB) ![Firebase](https://img.shields.io/badge/Firebase_Messaging-FFCA28?logo=firebase&logoColor=black) ![Android](https://img.shields.io/badge/Android-34A853?logo=android&logoColor=white) |
| **AI and cabin unit** | ![Python](https://img.shields.io/badge/Python_3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white) ![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white) ![LightGBM](https://img.shields.io/badge/LightGBM-02569B) ![NumPy](https://img.shields.io/badge/NumPy-013243?logo=numpy&logoColor=white) |
| **Embedded** | ![Espressif](https://img.shields.io/badge/ESP32-E7352C?logo=espressif&logoColor=white) ![Arduino](https://img.shields.io/badge/Arduino-00878F?logo=arduino&logoColor=white) ESP-NOW |
| **Infrastructure** | ![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white) ![Caddy](https://img.shields.io/badge/Caddy-1F88C0?logo=caddy&logoColor=white) ![Ubuntu](https://img.shields.io/badge/Ubuntu-E95420?logo=ubuntu&logoColor=white) ![Tailscale](https://img.shields.io/badge/Tailscale-242424?logo=tailscale&logoColor=white) |
| **Observability and SOC** | ![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?logo=prometheus&logoColor=white) ![Grafana](https://img.shields.io/badge/Grafana-F46800?logo=grafana&logoColor=white) ![Loki](https://img.shields.io/badge/Loki-F46800?logo=grafana&logoColor=white) ![Wazuh](https://img.shields.io/badge/Wazuh-3595F9) |
| **DevSecOps** | ![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?logo=githubactions&logoColor=white) ![CodeQL](https://img.shields.io/badge/CodeQL-2F363D?logo=github&logoColor=white) ![Semgrep](https://img.shields.io/badge/Semgrep-2D3C4F?logo=semgrep&logoColor=white) ![Trivy](https://img.shields.io/badge/Trivy-1904DA?logo=aqua&logoColor=white) ![Gitleaks](https://img.shields.io/badge/Gitleaks-DD3A0A) ![OWASP ZAP](https://img.shields.io/badge/OWASP_ZAP-00549E?logo=owasp&logoColor=white) ![Sigstore](https://img.shields.io/badge/Sigstore_cosign-2E2E2E?logo=sigstore&logoColor=white) |

## Repository structure

```text
backend/               NestJS API: Prisma schema and migrations, admin CLI, unit and e2e tests
frontend/              pnpm + Turborepo workspace: apps/web (website and console) and shared packages
driver_health_app/     Flutter driver app (Android)
AI module/             Cabin unit: AI dashboard, models, explainability (XAI) and signed gateway
firmware/              ESP32 sketches: sensor and gateway ECU, drive ECU, bench tests
deploy/                Production Compose files, Caddy, deploy.sh, SIEM overlay, Wazuh rules
observability/         Prometheus, Alertmanager, Loki, Alloy and Grafana configuration
docker/                Local PostgreSQL, Redis, Mailpit and observability for development
design/mobile-app/     Mobile app mockups
docs/                  Engineering documentation (20 sections) and generated references
.github/               CI, Security, Containers and DAST workflows, Dependabot
```

## Getting started

### Prerequisites

| Tool | Version |
| --- | --- |
| Node.js | 24 |
| pnpm | 12.4.2 (through `corepack`) |
| Docker | with Compose |
| Flutter | Dart `^3.13.4` |
| Python | 3.12 (cabin unit) |

### Install, configure and run

```bash
# 1. Configuration: copy the examples, then replace every placeholder secret
cp docker/.env.example docker/.env
cp backend/.env.example backend/.env
cp frontend/apps/web/.env.example frontend/apps/web/.env.local

# 2. Local services: PostgreSQL, Redis, Mailpit
docker compose --env-file docker/.env -f docker/compose.yaml up -d

# 3. Backend API on http://localhost:4000
cd backend && npm ci && npm run prisma:migrate:deploy && npm run start:dev
npm run cli -- admin:create                    # first administrator

# 4. Website and console on http://localhost:3000
cd frontend && corepack enable && pnpm install --frozen-lockfile && pnpm dev

# 5. Driver app
cd driver_health_app && flutter pub get && flutter run
```

Generate secrets with `node -e "console.log(require('crypto').randomBytes(48).toString('base64url'))"`.
Use separate values for `JWT_ACCESS_SECRET`, `TOKEN_HASH_SECRET` and `MFA_ENCRYPTION_KEY`, and keep
`MFA_ENCRYPTION_KEY` stable. See [backend configuration](docs/03-backend/configuration.md).

## AI dashboard setup

The cabin unit lives in [`AI module/dashboard_ai_models/`](AI%20module/dashboard_ai_models/): the four
models, the "Why this alert?" panel, the signed gateway to the backend, driver selection and the
robot-car link.

- **Step-by-step guide** from a fresh computer to a running dashboard:
  [How to run the dashboard](AI%20module/dashboard_ai_models/README.md#how-to-run-the-dashboard).
- **Datasets** (not in Git, licensed): PhysioNet CinC 2015 and PTT volunteers (cardiac), the Open Seizure
  Database (seizure), NeuroFace (stroke). Without them the dashboard falls back to clearly labelled
  `SIMULATED` signals.
- **Models** are allow-listed by hash in `models/manifest.json` and checked by the backend
  ([model validation](docs/08-ai/model-validation.md), [cabin unit design](docs/08-ai/README.md)).

## DevSecOps pipeline

<p align="center">
  <img src="docs/assets/readme/devsecops-pipeline.webp" alt="Mediane DevSecOps pipeline" width="100%" />
</p>

| Workflow | Runs on | What it does | Latest runs |
| --- | --- | --- | --- |
| **CI** | Every pull request and push to `main` | Backend lint, types, unit tests, build and PostgreSQL e2e; web lint, types, build and Playwright e2e; Flutter format, analyze and tests; observability config checks | [![CI](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/ci.yml) |
| **Security** | Pull requests, `main`, weekly | Gitleaks, CodeQL, Semgrep, Trivy (dependencies and IaC), dependency and licence review, pre-commit hygiene; SARIF reports | [![Security](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/security.yml/badge.svg?branch=main)](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/security.yml) |
| **Containers** | Backend or frontend changes, daily re-scan | Builds backend, migrate and web images, scans them, publishes to GHCR with an SPDX SBOM and build provenance, signs them with cosign (keyless) | [![Containers](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/containers.yml/badge.svg?branch=main)](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/containers.yml) |
| **DAST** | Nightly and on demand | OWASP ZAP against an isolated API and web stack with ephemeral secrets, driven by the OpenAPI spec | [![DAST](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/dast.yml/badge.svg?branch=main)](https://github.com/hajer-s-org/Mediane-EMBS-VTS-tsyp14-chalenge/actions/workflows/dast.yml) |

`SECURITY_GATE_MODE` switches the scanners between audit and enforce. Details:
[DevSecOps](docs/13-devsecops/README.md), [security scanning](docs/13-devsecops/security-scanning.md),
[supply chain](docs/13-devsecops/supply-chain-security.md).

## Security and privacy

| Area | Controls |
| --- | --- |
| **Authentication** | Argon2id passwords, account lockout, rotating refresh tokens with reuse detection, channel binding (web and mobile), TOTP multi-factor authentication with recovery codes |
| **API** | CSRF protection, strict cookies, input validation, 18 rate-limit policies, a production configuration guard, uniform errors, redacted logs |
| **Devices** | Cabin units and cars sign each request with HMAC-SHA256 and a single-use nonce; unit secrets are encrypted at rest; the car has its own key; replies are signed; boards verify TLS |
| **Data protection** | Minimal emergency messages, family sharing controlled by the driver, health data kept out of logs, signed file URLs |
| **Platform** | Distroless non-root containers, images signed and pinned by digest, key-only SSH, fail2ban, UFW, structured security events sent to the SIEM |

Full picture: [consolidated cybersecurity report](docs/CYBERSECURITY.md),
[threat model](docs/10-cybersecurity/threat-model.md), [risk register](docs/10-cybersecurity/risk-register.md),
[privacy and compliance](docs/11-privacy-and-compliance/README.md).

> **Reporting a vulnerability:** do not open a public issue. Use **Security → Report a vulnerability**
> on this repository, as described in [SECURITY.md](SECURITY.md).

## Testing and validation

```bash
cd backend && npm run lint && npm test && npm run test:e2e        # e2e needs TEST_DATABASE_URL
cd frontend && pnpm lint && pnpm typecheck && pnpm build
cd driver_health_app && dart format --set-exit-if-changed . && flutter analyze && flutter test
cd "AI module/dashboard_ai_models" && python -m unittest discover -s tests -v
node docs/tools/generate-reference.mjs --check                   # generated docs up to date
```

Evidence: [test inventory](docs/16-testing-and-validation/README.md),
[SIEM detection testing](docs/16-testing-and-validation/siem-detection-testing.md),
[security test report](docs/19-project-assurance/security-test-report.md),
[challenge evidence matrix](docs/19-project-assurance/challenge-evidence-matrix.md).

> [!WARNING]
> **Model limitations.** The detectors are research models trained and evaluated on public
> recordings. Their accuracy on real drivers in real cars is not established, and the stored synthetic
> baseline does not pass its quality gate. See [model validation](docs/08-ai/model-validation.md).

## Deployment

### Production topology

```mermaid
flowchart LR
  subgraph Clients
    WEB["Admin web<br/>Next.js · Vercel"]
    MOB["Mobile app<br/>Flutter"]
    IOT["IoT devices<br/>cabin unit · ESP32 robot car"]
  end

  subgraph VPS["Production VPS · 2 vCPU · 4 GB RAM · Ubuntu 24.04"]
    CADDY["Caddy reverse proxy<br/>TLS termination · sanitized access logs"]
    API["NestJS backend<br/>IAM · business logic · device authentication"]
    OBS["Observability<br/>Prometheus · Alertmanager · Loki · Alloy · Grafana"]
    AGENT["Wazuh agent<br/>security events · access logs · FIM · SCA"]
    CADDY --> API
    API -.->|metrics and logs| OBS
    API -.->|security.jsonl| AGENT
    CADDY -.->|access.jsonl| AGENT
  end

  DB[("Supabase<br/>managed PostgreSQL<br/>TLS verify-full")]

  subgraph SOC["Isolated SOC VM"]
    MGR["Wazuh manager"]
    IDX["Wazuh indexer"]
    DASH["Wazuh dashboard"]
    MGR --> IDX --> DASH
  end

  WEB -->|HTTPS / TLS| CADDY
  MOB -->|HTTPS / TLS| CADDY
  IOT -->|HTTPS / TLS · HMAC| CADDY
  API -->|TLS| DB
  AGENT -->|Tailscale| MGR
```

Only Caddy publishes ports (80 and 443). The API, the monitoring stack and the Wazuh agent run in
hardened containers or on the host with no public port; Grafana is reached through an SSH tunnel and
the SOC only through Tailscale.

### Release paths

| Target | How |
| --- | --- |
| **Website and console** | Vercel builds `frontend/apps/web` on every push; install and build commands are pinned in [`vercel.json`](frontend/apps/web/vercel.json) |
| **Backend** | A merge to `main` publishes signed images to GHCR; on the VPS, `deploy/deploy.sh` applies Prisma migrations to Supabase and restarts the API behind Caddy, with images pinned by digest |
| **Android app** | Signed APK published as a GitHub Release, with its SHA-256 on the download page |

Step by step: [deployment runbook](docs/17-operations/deployment-runbook.md),
[mobile release](docs/17-operations/mobile-release.md),
[backup and recovery](docs/17-operations/backup-and-recovery.md).

## Observability and SOC

| Tool | Role |
| --- | --- |
| **Prometheus** and **Alertmanager** | API, host, database and uptime metrics; security alerts by e-mail |
| **Loki** and **Alloy** | Container logs collected and searchable |
| **Grafana** | Dashboards, reached only through an SSH tunnel |
| **Wazuh** | The agent on the VPS sends API security events and Caddy access logs to a manager on a separate SOC VM over Tailscale, with custom detection rules |

### Wazuh SIEM in detail

**Log sources.** The API writes structured security events (`mediane.security/1` schema) to
`/var/log/mediane/api/security.jsonl`; Caddy writes a second, sanitized access log (no query strings,
invitation codes or storage object names) to `/var/log/mediane/caddy/access.jsonl`. Both streams carry
the agent label `mediane_stream` (`api-security` or `caddy-access`). The agent belongs to the
`mediane-prod` group, whose configuration is managed centrally on the manager.

**Detection rules.** 56 custom Mediane rules (IDs 100000–120000, 8 of them correlation rules), with 74
synthetic tests passing. Event severity maps to rule levels: `info` 3, `low` 5, `medium` 8, `high` 12,
`critical` 14.

| Rule | Level | Detects | Trigger |
| --- | --- | --- | --- |
| 100180 | 10 | Repeated authentication failures (MITRE T1110) | 5 failures in 60 s from one source IP |
| 100181 | 12 | Repeated IoT replay attempts | 3 replays in 60 s for one device |
| 100182 | 10 | Repeated MFA failures | 5 failures in 120 s for one account |
| 100183 | 10 | Repeated IoT authentication failures | 10 failures in 60 s from one source IP |
| 100184 | 10 | Repeated HTTP access denials | 10 denials in 300 s for one account |
| 100185 | 10 | Repeated failed medical-data reads (IDOR pattern) | 5 failures in 300 s for one account |
| 100186 | 10 | Repeated scanner paths (`/.env`, `/.git`, `/wp-login.php`…) | 4 requests in 60 s from one client |
| 100187 | 10 | Repeated missing family invitation codes | 5 misses in 300 s from one client |

**Endpoint security.** File integrity monitoring watches the deployment files (`Caddyfile`,
`compose.prod.yaml`, `.env`), Docker secret files, SSH, sudoers, UFW, fail2ban, Docker and systemd
configuration, in real time where it matters, with `report_changes="no"` so that alerts carry hashes and
permissions but never secret contents. Security configuration assessment runs the CIS Ubuntu 24.04
benchmark, and syscollector feeds vulnerability detection. Active Response is disabled by design
([ADR-0012](docs/18-architecture-decisions/ADR-0012-active-response-disabled.md)).

**Validation.** An end-to-end campaign on 2026-12-06 confirmed that the manager received every API
event with its expected rule, including correlation rules 100180 and 100186.

<p align="center">
  <img src="docs/assets/readme/wazuh-agent.webp" alt="Wazuh agent overview for the production VPS" width="100%" /><br/>
  <sub>Production VPS agent: inventory, events, MITRE ATT&amp;CK tactics, compliance, vulnerability detection and CIS assessment.</sub>
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/assets/readme/wazuh-detections.webp" alt="Wazuh detections by domain" /></td>
    <td width="50%"><img src="docs/assets/readme/wazuh-alerts.webp" alt="Wazuh top rules and priority alert queue" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Detections by domain: identity, IoT authentication and replay, API and Caddy, medical privacy.</sub></td>
    <td align="center"><sub>Detection domains, top rules and the priority alert queue (level 8 and above) from the 2026-12-06 campaign.</sub></td>
  </tr>
</table>

Details: [observability](docs/14-observability/README.md), [SIEM and SOC](docs/15-siem-and-soc/README.md),
[detection engineering](docs/15-siem-and-soc/detection-engineering.md),
[endpoint security](docs/15-siem-and-soc/endpoint-security.md).

## Documentation

Start at **[docs/README.md](docs/README.md)**.

| Topic | Documents |
| --- | --- |
| Architecture | [Overview](docs/02-architecture/README.md), [decisions](docs/18-architecture-decisions) |
| Backend | [API reference](docs/03-backend/api-reference.md), [authentication](docs/03-backend/authentication-and-authorization.md), [data dictionary](docs/04-database/data-dictionary.md) |
| Security | [Cybersecurity report](docs/CYBERSECURITY.md), [threat model](docs/10-cybersecurity/threat-model.md), [controls matrix](docs/10-cybersecurity/security-controls-matrix.md) |
| Operations | [Deployment runbook](docs/17-operations/deployment-runbook.md), [SIEM deployment](docs/17-operations/siem-deployment-and-rollback.md) |
| Clients | [Web](docs/05-frontend/README.md), [mobile](docs/06-mobile/README.md), [IoT and vehicle](docs/07-iot-and-vehicle/README.md), [AI](docs/08-ai/README.md) |

## Roadmap and limitations

### Current limitations

- Sensors are replayed from public datasets; live in-car acquisition is not implemented yet.
- The three-ECU CAN design with SecOC from Phase 1 is not implemented; the robot car uses ESP-NOW, and
  messages between the boards are integrity-checked, not cryptographically authenticated.
- MFA is optional for administrators, `main` has no branch protection, there is no automated
  off-host backup, and the platform runs on a single VPS and a single SOC VM.

### Planned improvements

- [ ] Live sensor acquisition in a real cabin, then clinical-grade validation of the models
- [ ] Authenticated vehicle bus (AUTOSAR SecOC) and secure boot on the boards
- [ ] Automated off-host backups and a high-availability SOC

Tracked with owners in the [risk register](docs/10-cybersecurity/risk-register.md).

## Contributing, team and license

**Contributing.** Branch from `main` and open a pull request; every check must pass. Read the section
of `docs/` that covers the code you change and update it in the same pull request
([code to documentation map](docs/reference/code-to-documentation-map.md)). Never commit secrets,
`.env` files, licensed datasets or personal and medical data. The short rules are in
[AGENTS.md](AGENTS.md).

**Team.** Built for TSYP14 by the Mediane team, with contributions from
[@mehdi-lakhzouri](https://github.com/mehdi-lakhzouri), [@hejerayadi](https://github.com/hejerayadi)
and [@AbdessettarBenHassen](https://github.com/AbdessettarBenHassen).

**License.** Released under the [MIT License](LICENSE). Third-party datasets keep their own licenses
and are not redistributed here.

<div align="center"><sub>IEEE EMBS · IEEE VTS · TSYP14 CabinGuard-ADI challenge</sub></div>
