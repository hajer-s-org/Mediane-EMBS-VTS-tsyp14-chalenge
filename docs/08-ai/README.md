---
title: AI detection module and cabin unit
document_id: MED-AI-001
last_reviewed: 2026-12-09
verified_against_commit: 741523d
implementation_status: research prototype (four exported models, replay dashboard, signed gateway)
deployment_status: team laptop only; removed from the VPS deployment by commit f368fc7 (2026-12-03)
validation_scope: source code, Python unit tests, historical synthetic baseline of 2026-11-16
classification: public-sanitized
---

# AI detection module and cabin unit

`AI module/dashboard_ai_models` is the cabin unit of the demonstrator. It runs on a team laptop and
does three things:

1. replays recorded physiological signals through the four research models, at the real sampling
   rate, and shows signals, features, probabilities and the decision in a local web page;
2. sends alarm episodes to the backend as **signed, versioned detections** (the `gateway` package);
3. drives the robot car over USB serial or through the backend ([embedded units](../07-iot-and-vehicle/README.md)).

> **No clinical claim.** These are research models trained by the team on public datasets. Their
> accuracy on real drivers is not established, and every detection sent by the dashboard is recorded
> as `REPLAY`, which can never open an emergency incident ([model validation](model-validation.md)).

## Models

| Detector | File in `models/` | Input | Run every | Sent to the backend |
| --- | --- | --- | --- | --- |
| Cardiac (LightGBM) | `cardiac_arrest_HAJER.pkl` | ECG and PPG from the steering wheel, 250 Hz | 10 s | Yes, as `CARDIAC_EMERGENCY` |
| Seizure detection | `seizure_detection_GHAYA.pkl` | Seat accelerometer magnitude, 25 Hz, and heart rate | 5 s | Yes, as `SEIZURE` |
| Seizure type | `seizure_type_KENZA.pkl` | Seven accelerometer values per 5 s block | With a seizure alarm | No (shown on the dashboard only) |
| Stroke (face + voice) | `stroke_detection_DAOUSSAR.pkl` | Face landmarks (MediaPipe) and a voice recording | Each clip | Yes, as `STROKE` |

`models/manifest.json` lists the SHA-256 of each file. `pipeline/detectors.py` refuses to load a file
whose hash differs. The backend keeps its own copy of the three approved hashes
(`backend/src/modules/safety/domain/ai-model-manifest.ts`) and rejects any detection whose model hash,
model name and event type do not match.

The model files are Python pickles: loading one runs code. The hash check protects against an
accidental swap, not against someone who can change both the file and the manifest beside it
([R-34](../10-cybersecurity/risk-register.md#application)).

## Pipeline

```mermaid
flowchart LR
  SRC["SensorSource.read(0.2 s)<br/>ECG, PPG 250 Hz · acc 25 Hz · clip"] --> LOOP[server/car_loop.py<br/>every 200 ms]
  LOOP -- WebSocket --> UI[Local page<br/>127.0.0.1:8000]
  LOOP -- every 5 s --> SZ[Seizure worker]
  LOOP -- every 10 s --> CA[Cardiac worker]
  LOOP -- each clip --> ST[Stroke worker]
  SZ & CA & ST --> DEC[pipeline/engine.py<br/>decision]
  DEC --> UI
  DEC --> GW[gateway: episodes → SQLite outbox → signed HTTPS]
  DEC --> CAR[server/robot_link.py<br/>USB serial 0 / 1 / R]
```

- Each model runs in its own helper process (`server/model_workers.py`), so a 200 ms feature
  computation never stalls the stream.
- Heart rate for the seizure model comes from the dataset when it has one, otherwise from the
  steering-wheel PPG. There is no wearable.
- Final decision: among the models in alarm, the highest probability wins; near-ties (< 0.02) go to
  Cardiac, then Seizure, then Stroke. The probabilities are not calibrated on a common scale, so this
  is a simple rule, not a statistical comparison.
- Thresholds are the ones saved in the model files. They are never tuned by the dashboard.
- The physical sensor source (`GatewaySource.read()` in `pipeline/sources.py`) is **not implemented**:
  every scenario replays recordings, or simulated signals when the datasets are missing.

## Scenarios and data

| Scenario | ECG + PPG | Accelerometer | Face + voice | Labelled event |
| --- | --- | --- | --- | --- |
| Normal driving | PTT `s3_sit` (healthy volunteer) | Same volunteer | Healthy clips | None |
| Cardiac: VT, VF, asystole, extreme bradycardia | CinC 2015 `v255l`, `f563l`, `a446s`, `b455l` | PTT `s14_sit` | Healthy clips | Earliest possible onset, 10 s before the true ICU alarm (300 s of the record) |
| Seizure: tonic-clonic, aura | PTT `s7_sit` | One Open Seizure Database event and its heart rate | Healthy clips | OSDB seizure times |
| Stroke | PTT `s10_sit` | Same volunteer | Healthy, then post-stroke clips | First post-stroke clip |

`get_data.py` downloads the PhysioNet recordings. The Open Seizure Database file and the NeuroFace
clips are copied by hand into the ignored `data/` folder; NeuroFace is licensed and must never be
published. When a scenario's data is missing, it runs on simulated signals (`pipeline/synthetic.py`)
and the page shows a **SIMULATED** badge.

Start choice and monitoring history: Play (0:00) is at the labelled event start by default, or 25 s
before it. The minutes of real recording before 0:00 are fed to the models at full speed (the
**monitoring history**) so every buffer is full at 0:00; it is saved in the ignored
`data/cache/monitoring_history/`. Its alarms are reported as unverified and **never leave the
dashboard**: they are not sent to the gateway or by `gateway.replay`, do not move the robot car, are
not explained by the XAI layer and are not counted in the metrics (`tests/test_history_safety.py`).
Detection times and the asystole and ventricular fibrillation exceptions: [module README](../../AI%20module/dashboard_ai_models/README.md#start-choice-monitoring-history-and-detection-times).

Live data (`live_scenario()` in `pipeline/scenarios.py`, used once `GatewaySource.read()` exists) has
no event start, no history and no Start choice; the page shows each model warming up until its first
full input.

Known limits, stated in the code and the former module README:

- the seizure and stroke models were trained on all their data, and the replayed OSDB event and
  NeuroFace clips were part of that training: those scenarios are a demonstration, not a test;
- the seven seizure-type values per block are a reconstruction of a script that is not available,
  so they are **not verified**, and the page says so;
- the healthy volunteers were sitting, not driving; their accelerometer is a fingertip sensor while
  OSDB comes from a wrist watch; ICU patients are not drivers;
- the CinC asystole records stop at the ICU alarm: 2 of the 3 held-out ones are missed, and the demo
  record `a446s` is already in alarm before the earliest onset (ALARM BEFORE EVENT).

## Gateway (signed detections)

| Function | Implementation |
| --- | --- |
| Signing | Exact-byte HMAC with the unit secret, fresh nonce per request (`gateway/client.py`) |
| Destination | HTTPS required; the association ID returned by `GET /device/ai/session` is pinned |
| Episodes | Each detector sends its own alarm episode; three clear windows re-arm it. Raw samples and normal windows stay local |
| Queue | Bounded SQLite outbox (`gateway/outbox.py`), retried with backoff; kept across restarts |
| Pairing change | Delivery stops and the queue is quarantined; data is never re-assigned silently |
| Heartbeat | `POST /device/ai/heartbeat` with detector readiness and queue depth; stopping playback marks the detectors unavailable |
| Units | `python -m gateway.configure` or the dashboard's driver list stores each unit's secret in the ignored `.gateway/units/` folder; the administrator session used to list drivers lives in memory only |
| Car provisioning | `python -m gateway.provision_car` writes the car key and root certificates to the gateway ECU over USB |

Backend rules (`ai-gateway.service.ts`, `ai-detection.ts`):

- schema, model, model hash, event type, score and input window are validated;
- an event ID can be retried; a different payload under the same ID is a conflict;
- `REPLAY` and `DELAYED` events are recorded only; a `SENSOR` event is actionable only within
  `AI_MAX_LIVE_AGE_MS` (60 s) on the currently paired unit;
- the administrator view (`/dashboard/health`) shows runtime status only, never scores or readings.

See the [API reference](../03-backend/api-reference.md) for `/device/ai/session`, `/device/ai/heartbeat`
and `/device/ai/events`.

## Run

Full setup on a new computer, including every file that is not in git (datasets, XAI reference
files, `.gateway/` unit secrets, certificates): [How to run the dashboard](../../AI%20module/dashboard_ai_models/README.md#how-to-run-the-dashboard).

```bash
cd "AI module/dashboard_ai_models"
python -m venv .venv && .venv/Scripts/activate   # Linux, macOS: source .venv/bin/activate
pip install -r requirements.lock                 # validated Python 3.12 Windows environment
python get_data.py                               # PhysioNet recordings
python xai/build_global.py                       # XAI reference files (needs the OSDB file)
python run.py                                    # http://127.0.0.1:8000
```

`scikit-learn==1.6.1` and `lightgbm==4.6.0` are the versions used to save the models; newer
scikit-learn versions cannot load the seizure model. To export new models from the notebooks, see
[model-export-from-notebooks.md](model-export-from-notebooks.md).

## Observability

`GET http://127.0.0.1:8000/metrics` serves Prometheus metrics (inference and load times,
predictions, detections, errors, worker availability, CPU and memory, model versions, failed
integrity checks). `MEDIANE_AI_LOG_FILE` adds JSON logs for the local Loki. The production
Prometheus has no `ai` job: the AI service is not deployed on the VPS
([observability](../14-observability/README.md)).

## Tests

`python -m unittest discover -s tests -v`: admin console, dashboard gateway and playback, gateway
signing and outbox, observability, car provisioning, robot link, TLS, units, explanation layer
(`test_xai`), detection timing (`test_timing`), and monitoring-history safety, live data and the
page's `wss://` over HTTPS (`test_history_safety`), and the face panel (`test_face_panel`). `python check_scenarios.py` plays every scenario
in both start choices and applies the quality gate. These tests do not run
in CI. Model quality is covered by [model-validation.md](model-validation.md).
