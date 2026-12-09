# CabinGuard: live in-car detection dashboard

The dashboard behaves like the system running in the car. When the server starts, it loads
the 4 real models and the recordings. Then it streams the sensor data **row by row at the
real sampling rate**, the way the car sensors would send it. The only choice on the page is
the **scenario** (or **Play all scenarios**). Everything else runs by itself:

1. live signals: ECG and PPG (steering wheel), accelerometer (seat), face points (camera)
2. the **features** of each model, computed live, with their history (sparklines)
3. each model's probability vs its threshold, and its alarm state
4. the final decision (Normal / Cardiac / Seizure + type / Stroke), with a timeline and an event log
5. the pipeline steps (sensors -> preprocessing -> features -> model -> decision) with their time in ms
6. **"Why this alert?"**: for each new alert, why the model raised it (explainable AI layer, `xai/`)
7. optional, once a cabin unit is set up (step 6): each confirmed alarm goes to the backend as a
   signed **REPLAY** detection for the chosen driver (recorded in the driver's history, never an
   emergency), and the **robot car** pulls over

Design, gateway rules and monitoring: [cabin unit](../../docs/08-ai/README.md).

## How to run the dashboard

These steps take a teammate from an empty computer to a running dashboard. Git only holds the
code and the 4 model files: the data, the Python environment and the XAI reference files are
**not** in git (see `.gitignore`), so step 4 and step 5 add them by hand.

Steps 1 to 5 and 7 are enough to watch the scenarios. Step 6 (backend, driver, robot car) is only
needed to send the detections to the backend or to drive the robot car.

Commands are the same on every system unless a step shows two versions:
**Windows** commands are for **PowerShell**, **macOS / Linux** commands are for the Terminal.

### 1. Prerequisites

* **Python 3.10 to 3.13** (we test with 3.13). **Not 3.14 or newer**: scikit-learn 1.6.1 has no
  ready-made package for it, so `pip install` tries to compile it and fails. The team's validated
  environment is **Python 3.12 on Windows** with `requirements.lock` (every package pinned, see step 3).
* **Git**.
* **Disk space**: about 1 GB (Python environment about 600 MB, data about 200 MB, code with its
  git history about 100 MB). Making the stroke clips yourself (step 4c) needs about 160 MB more
  for the NeuroFace files and about 100 MB for MediaPipe.
* **Internet**, for the install and the PhysioNet download.
* A browser (Chrome, Edge or Firefox).

Windows (PowerShell):
```powershell
winget install -e --id Python.Python.3.13
winget install -e --id Git.Git
# close PowerShell, open a new one, then check:
py -3.13 --version
git --version
```

macOS ([Homebrew](https://brew.sh)); `libomp` is needed by LightGBM on macOS:
```bash
brew install python@3.13 git libomp
python3.13 --version
git --version
```

Linux (Debian / Ubuntu):
```bash
sudo apt install git python3 python3-venv
python3 --version        # must say 3.10, 3.11, 3.12 or 3.13
```
If your Linux has Python 3.14 or newer, install 3.13 next to it (for example with `pyenv`).

### 2. Get the code

You need access to the GitHub repository (Git asks you to sign in the first time).
```bash
git clone https://github.com/hejerayadi/EMBs-x-VTS-CabinGuard-ADI.git
cd EMBs-x-VTS-CabinGuard-ADI
git checkout xai_integration
cd "AI module/dashboard_ai_models"
```
The branch **`xai_integration`** has everything: the gateway, driver selection and robot car of
`main`, plus the "Why this alert?" panel, the Start choice and the monitoring history. Once it is
merged into `main`, use `main` instead (skip `git checkout`).

**Every command below is run in the folder `AI module/dashboard_ai_models`.**

### 3. Create the Python environment

Windows (PowerShell):
```powershell
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS / Linux:
```bash
python3.13 -m venv .venv          # Linux with Python 3.10-3.13 as python3: python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

The install takes about 5 minutes. When the environment is active, the prompt starts with `(.venv)`.
**Every later command needs it**: in a new terminal, go to the folder and run the activate line
again (second line above). Then check the two pinned versions:
```bash
python -c "import sklearn, lightgbm; print(sklearn.__version__, lightgbm.__version__)"
```
It must print `1.6.1 4.6.0`.

`requirements.txt` gives the packages and the two pinned versions. `requirements.lock` pins every
package to the exact versions of the team's validated environment (Python 3.12, Windows): with
Python 3.12 you can use `pip install -r requirements.lock` instead.

**Why these exact versions:** the 4 model files in `models/` are scikit-learn and LightGBM objects
saved with pickle on Colab, with **scikit-learn 1.6.1** and **LightGBM 4.6.0**. A pickled model
only loads reliably with the version that saved it: with scikit-learn 1.9 the seizure model does
not load at all, and other versions may load it but give different numbers. `run.py` checks both
versions and stops with a message if they differ. Never upgrade them in this environment.

### 4. Add the files that are not in git

The dashboard **always starts**, even with no data at all: each scenario whose data is missing
plays simulated signals instead, with a yellow **SIMULATED** badge, and the terminal lists the
missing files at start-up. Add the files below to play the real recordings.

Where everything goes (★ = not in git, you add it):
```
AI module/dashboard_ai_models/
├── .venv/                                   ★ made in step 3
├── .gateway/                                ★ step 6 only; SECRETS, never shared or committed
│   ├── units/                               ★ one file per cabin unit: API address, serial, unit secret, driver
│   ├── active.json                          ★ the unit chosen on the page (kept across restarts)
│   ├── console.json                         ★ the last administrator API address (no password, no session)
│   ├── dashboard-<unit>.sqlite              ★ the page's outbox: detections waiting to be delivered
│   └── outbox-<unit>.sqlite                 ★ the same for python -m gateway.replay
├── __pycache__/ (in every folder)           ★ made by Python
├── data/                                    ★ this whole folder
│   ├── osdb_3min_allSeizures.json.gz        ★ 4b (team Drive)
│   ├── cache/
│   │   ├── osdb_selected_events.json        ★ made automatically at the first start
│   │   └── monitoring_history/              ★ made automatically after the first start (saved histories)
│   ├── physionet/                           ★ 4a (python get_data.py)
│   │   ├── cinc2015/
│   │   │   ├── ALARMS
│   │   │   ├── a446s.hea   a446s.mat
│   │   │   ├── b455l.hea   b455l.mat
│   │   │   ├── f563l.hea   f563l.mat
│   │   │   └── v255l.hea   v255l.mat
│   │   └── ptt/
│   │       ├── s3_sit.hea   s3_sit.dat
│   │       ├── s7_sit.hea   s7_sit.dat
│   │       ├── s10_sit.hea  s10_sit.dat
│   │       └── s14_sit.hea  s14_sit.dat
│   └── stroke_clips/                        ★ 4c (python make_clips.py)
│       ├── N001_02_NSM_KISS.npz   N001_02_NSM_SPREAD.npz   N001_02_BBP_NORMAL.wav
│       ├── N002_02_NSM_KISS.npz   N002_02_NSM_SPREAD.npz   N002_02_BBP_NORMAL.wav
│       ├── OP01_02_NSM_KISS.npz   OP01_02_NSM_SPREAD.npz   OP01_02_BBP_NORMAL.wav
│       └── OP02_02_NSM_KISS.npz   OP02_02_NSM_SPREAD.npz   OP02_02_BBP_NORMAL.wav
├── models/
│   ├── cardiac_arrest_HAJER.pkl, seizure_detection_GHAYA.pkl,
│   │   seizure_type_KENZA.pkl, stroke_detection_DAOUSSAR.pkl      (in git)
│   └── face_landmarker.task                 ★ downloaded by make_clips.py (4c)
└── xai/
    └── artifacts/                           ★ step 5 (python xai/build_global.py)
        ├── seizure/        background.npy, pdp.json, reference.json, ... (7 files)
        └── seizure_type/   reference.json, global_shap.json, ... (4 files)
```

| File | Where to get it | Needed to start? | What it unlocks |
|---|---|---|---|
| `data/physionet/` (17 files above) | `python get_data.py` downloads them from physionet.org (open data, about 30 MB) | No | Real ECG + PPG in **every** scenario (each scenario uses one healthy volunteer `s..._sit`; the 4 cardiac scenarios also use the ICU records). Without them, every scenario is simulated. `ALARMS` is downloaded too but not read. |
| `data/osdb_3min_allSeizures.json.gz` (34 MB) | Team Drive, shared AI folder: `AI/datasets/seizure dataset (release from github)/osdb_3min_allSeizures.json.gz` (the path used in `seizure_detection_model_GHAYA.ipynb`, cell 0) | No | Real movement in the 2 **seizure** scenarios, and the seizure XAI files of step 5 |
| `data/stroke_clips/` (12 files above, about 100 MB) | Made by `python make_clips.py` from the NeuroFace dataset (team Drive: `AI/datasets/NeuroFace Stroke dataset`), see 4c | No | The **stroke** scenario (real faces + voices) and the face camera drawing in every scenario |
| `data/cache/osdb_selected_events.json` | Made automatically at the first start | No | Faster start-up |
| `data/cache/monitoring_history/` | Made automatically after the first start (about 40 s), then reused | No | Every scenario ready right after a restart (see [Start choice, monitoring history and detection times](#start-choice-monitoring-history-and-detection-times)) |
| `models/face_landmarker.task` (4 MB) | Downloaded automatically by `make_clips.py` (MediaPipe face model) | No | Only `make_clips.py` uses it |
| `xai/artifacts/` | Built by `python xai/build_global.py` (step 5) | No | The full "Why this alert?" evidence (see step 5) |
| `.gateway/` | Made by `python -m gateway.configure` or by the page's driver list (step 6) | No | Sending detections to the backend, the driver list and the robot car through the backend. Holds the **unit secrets**: it stays on this computer |
| `.venv/`, `__pycache__/` | Made by Python (step 3, and at every start) | Yes (`.venv`) | - |

> **Licences: never commit the data.** OSDB and NeuroFace are shared **on request, under their
> own terms** (NeuroFace has a EULA). Never commit them or anything made from them: `data/`,
> the clips, `xai/artifacts/`, or a `.zip` / `.rar` of the data. `.gitignore` already blocks
> them: never force them in with `git add -f`, and never upload them anywhere public.
> The same for `.gateway/`: it holds the unit secrets (step 6).

**Shortcut:** if a teammate already runs the dashboard, they can give you their whole `data/`
folder (by Drive or USB, never by git). Put it at `AI module/dashboard_ai_models/data/` and skip to
step 5.

#### 4a. PhysioNet recordings (cardiac + healthy volunteers)

```bash
python get_data.py
```
About 30 MB, less than a minute. Files already on disk are skipped, so if the download stops,
just run it again.

#### 4b. Open Seizure Database file (seizure scenarios)

Download `osdb_3min_allSeizures.json.gz` from the team Drive (path in the table above) and put it
**directly** in `data/` (not in a subfolder, and keep the `.gz`: do not unzip it). If `data/`
does not exist yet, create it first:

Windows (PowerShell): `New-Item -ItemType Directory -Force data`
macOS / Linux: `mkdir -p data`

#### 4c. Face + voice clips (stroke scenario)

The clips are made from the raw NeuroFace videos with MediaPipe, exactly like Daoussar's notebook.

1. From the team Drive folder `AI/datasets/NeuroFace Stroke dataset`, download these 12 files
   (about 160 MB) into a folder of your choice (here `neuroface`), keeping the folders
   `Healthy controls` / `Stroke` and their `Videos` / `Audios` subfolders (extra subfolders
   inside them are fine; the whole dataset, 2.3 GB, also works):
   ```
   neuroface/
   ├── Healthy controls/
   │   ├── Videos/   N001_02_NSM_KISS_color.avi   N001_02_NSM_SPREAD_color.avi
   │   │             N002_02_NSM_KISS_color.avi   N002_02_NSM_SPREAD_color.avi
   │   └── Audios/   N001_02_BBP_NORMAL.wav   N002_02_BBP_NORMAL.wav
   └── Stroke/
       ├── Videos/   OP01_02_NSM_KISS_color.avi   OP01_02_NSM_SPREAD_color.avi
       │             OP02_02_NSM_KISS_color.avi   OP02_02_NSM_SPREAD_color.avi
       └── Audios/   OP01_02_BBP_NORMAL.WAV   OP02_02_BBP_NORMAL.wav
   ```
2. Install MediaPipe and OpenCV in the environment (only needed for this step, so they are not
   in `requirements.txt`; they do not change the pinned versions):
   ```bash
   pip install mediapipe opencv-python
   ```
3. Make the clips (give the folder that contains `Healthy controls` and `Stroke`):

   Windows (PowerShell): `python make_clips.py "C:\Users\<you>\Downloads\neuroface"`
   macOS / Linux: `python make_clips.py ~/Downloads/neuroface`

   The first run downloads `models/face_landmarker.task`. Then it writes the 8 `.npz` face clips
   and copies the 4 `.wav` voice files into `data/stroke_clips/` (1 to 2 minutes). MediaPipe
   first prints a few `WARNING` / `INFO` lines: they are normal. By a fixed
   rule it takes the first 2 healthy people (N001, N002) and the first 2 post-stroke people
   (OP01, OP02); `--people 3` takes more.

### 5. Build the XAI reference files

```bash
python xai/build_global.py
```
This builds `xai/artifacts/` from the OSDB file (4b), so do 4b first. Today it builds the two
seizure parts (`seizure`, `seizure_type`) in about 2 minutes. Parts already built are skipped
(`--force` rebuilds them). **Restart the dashboard afterwards**: the files are read at start-up.

The cardiac and stroke parts will be added with their explainers. The stroke part rebuilds the
NeuroFace features: about 15 minutes the first time, then cached in `data/cache/`.

**If you skip this step**, the dashboard still starts and still explains every seizure alert, and
the terminal says `reference data not built for seizure, seizure_type: run python xai/build_global.py`.
In the panel, the contributions use an approximate baseline (marked "approximate base"), and the
counterfactual (the "what-if"), the partial-dependence curve, our re-check of the study's rules and
the global importance say **"not built yet; run build_global.py"**.

### 6. Connect the backend, a driver and the robot car (optional)

Skip this step to only watch the scenarios: without it the page says `Mode local : l’envoi vers le
conducteur n’est pas configuré.` and everything else works. The backend must run (root README, "Run locally", or the team's server).

**What is sent, and what never is.** Each confirmed alarm of a Play goes to the backend as a
**REPLAY** detection: it appears in the driver's history and never opens an emergency (`REPLAY`
events are recorded only). The **monitoring history is never sent**: its alarms (before 0:00) never
reach the backend, the robot car, the explanation layer or the detection counters
(`tests/test_history_safety.py` checks it).

#### 6a. Add a cabin unit (once per unit)

In the web console, create the cabin unit and pair it with a test driver; copy the **unit secret**
shown once at creation. Then:
```bash
python -m gateway.configure --api https://<api-domain>/api/v1 --serial <unit serial> --driver "<name shown in the list>"
```
It asks for the secret (hidden input; or set `CABINGUARD_DEVICE_SECRET` first) and checks it with the
backend. The unit is saved in `.gateway/units/` and becomes the active one. The API must be
**HTTPS**; plain HTTP is only accepted for a development API on this computer, or on your own
network with `--allow-insecure`.

Instead of a saved unit, the three environment variables `CABINGUARD_API_URL`,
`CABINGUARD_DEVICE_SERIAL` and `CABINGUARD_DEVICE_SECRET` can give one fixed unit (the page then
cannot switch driver).

#### 6b. Choose the driver on the page

At the top of the page, the **Démo connectée** panel shows the connection and the detections
delivered. To pick another driver: open **Liste des conducteurs**, sign in with an administrator
account of the web console (and the authenticator code); the password is never saved and the
session stays in memory until the dashboard stops. Choose the driver in **Envoyer à**. The first time
a unit is used, paste its secret (**Secret du boîtier**): it is saved in `.gateway/units/`, never sent
to the browser.

#### 6c. Robot car

The **Vehicle** panel picks the robot: an ESP32 on a USB port (found automatically), **cloud**
(through the backend, needs 6a), **fake** (simulated, no hardware) or **off**. The start-up choice can
be set before `python run.py`:

Windows (PowerShell): `$env:ROBOT_PORT = "fake"` (or `COM5`, `cloud`, `off`; default `auto`)
macOS / Linux: `export ROBOT_PORT=fake`

When the decision becomes an emergency, the driver has `ROBOT_CANCEL_S` seconds (default 5) to hold
**False alarm (hold 2 s)**; otherwise the car pulls over. **Reset** works once the car is parked.

For the **cloud** link, give the car's gateway ESP32 its backend connection once, over USB, with the
car stopped:
```bash
python -m gateway.provision_car                # first ESP32 found (or --port COM5)
python -m gateway.provision_car --erase        # forget the backend connection
```
The car never receives the unit secret, only a key derived from it (sent to the ESP32, not written
on this computer).

#### 6d. Certificates and keys

| What | Where it lives | In git? |
|---|---|---|
| Unit secrets | `.gateway/units/` (or `CABINGUARD_DEVICE_SECRET`) | **Never** (`.gitignore`) |
| Car key | Derived from the unit secret by `provision_car`, stored only in the ESP32 | Never on disk |
| Administrator password and session | Typed on the page, kept in memory until the dashboard stops | Never on disk |
| Certificates checked by the dashboard (HTTPS to the API) | The system's trusted roots; nothing to install | - |
| Root certificates for the car | Taken by `provision_car` from `certifi` or the system (ISRG Root X1, plus X2 if found) and sent to the ESP32. For an API with another certificate authority: `--ca-file <root.pem>` (keep that file outside the repository) | No file in the repository |

The page itself is served on `http://127.0.0.1:8000`. If you serve it through an HTTPS proxy on the
same computer, it switches to `wss://` by itself (the explanations and timing messages use the same
connection).

#### 6e. Monitoring (optional)

`http://127.0.0.1:8000/metrics` serves Prometheus metrics (model times, predictions, detections,
errors, worker availability). `MEDIANE_AI_LOG_FILE=<file>` adds JSON logs for Loki (`*.log` is
ignored by git). The monitoring history is not counted in them.

### 7. Start the dashboard

```bash
python run.py
```
The terminal shows what is loaded (10 to 30 s; the first start is the slowest), then `Ready.`, and the browser opens
**http://127.0.0.1:8000** (if it does not, open that address yourself). After `Ready.`, the server
loads each scenario's **monitoring history** from `data/cache/monitoring_history/` in the background
(under a second). The very first time, or after the data, the models or the scenario code changed, it
computes them again instead (about 40 s) and saves them; the terminal then says
`monitoring history: ... computed`. A Play pressed during that time waits a few seconds ("Preparing
the monitoring history ..."). See [Start choice, monitoring history and detection
times](#start-choice-monitoring-history-and-detection-times).
On the page:

1. Pick a scenario in the drop-down at the top (for example `Seizure: tonic-clonic`) and press
   **▶ Play**. **Play all scenarios** plays them one after the other; **■ Stop** stops.
   **Start** (next to the scenario) chooses where 0:00 is: **At the event** (default: Play = the
   annotated event start, the alarm comes about 10-15 s after Play) or **25 s before the event**
   (you see 25 s of normal signal first). In both, the charts already show the last 30 s of the
   monitoring history **in grey**, left of 0:00.
2. You see the live sensors (left), the features (middle), each model against its threshold and
   the **Probability over the drive** chart (right), and the **FINAL DECISION** banner on top.
   On the chart, the dashed white line **event starts** is the event start written in the dataset
   (simulation only), and a coloured line marks the **confirmed alarm**. Under the decision, while
   a model is over its threshold, a line shows the alarm rule's progress (for example
   `Seizure: block 1 of 2 above 0.70`). Then: `Detected 10.0 s after the event started · confirmed
   in 5.0 s after the first block over the threshold (target 10 s: met)`. Ventricular fibrillation
   says instead `Alarm 20 s before the ICU monitor's alarm` (see below). Under it, `Monitoring
   history: 3 earlier alarms, unverified` counts the alarms raised before 0:00.
3. When the decision goes from Normal to an emergency, the **"Why this alert?"** panel (next to
   the FINAL DECISION banner, left of the event log) lights up for a few seconds. It shows the
   model, the time, a data note, an agreement badge ("pending" first, then for example
   "methods agree" a moment later), one sentence, and the 3 main reasons:
   orange ↑ pushes towards the alarm, blue ↓ towards normal.
4. **Evidence** and **About this model** open the details on the right; **Close** closes them.
5. **To see an older alert again:** click its ⓘ marker on the timeline of the "Probability over
   the drive" chart, or its **ⓘ why?** button in the Event log. For a **stroke** alert, the
   **Face points, camera** panel then shows the last image of the clip that triggered it, labelled
   with the clip name and `clip that triggered the alert`; **back to live** (or the next alert)
   returns to the replay. Seizure and cardiac alerts do not use the face, so the panel keeps
   showing the replay.

The **Face points, camera** panel follows the replay: the healthy (or, in the stroke scenario,
post-stroke) NeuroFace clips play back to back, 7.6 to 22.6 s each, with 0.5 s between two
recordings. That gap is part of the clip timing the stroke model sees (a clip is scored when it
ends), so it is not shortened; the page keeps the last image up to 1 s, so `between two clips`
only shows if a clip is missing.

For now, seizure alerts are fully explained; cardiac and stroke alerts only show which model won
and why (their explainers come next). To stop the server, press **Ctrl+C** in the terminal.

With step 6 done, the **Démo connectée** panel at the top shows the driver and the detections
delivered, and the **Vehicle** panel shows the command sent to the robot car and its state.

**Live data** (once the sensor gateway is connected, see "Next week: the gateway"): nobody
annotates when an event starts and there is no recording before Play, so the page hides the Start
choice, the **event starts** line and the "Detected ... after the event started" text. The alarm
rule's progress line stays, and until each model has its first full input it says so, for example
`Cardiac: warming up, 60 s of signal needed (12/60 s)`, `Seizure: warming up, 5 s of movement
needed`, `Stroke: warming up, waiting for the first face + voice clip`.

### 8. Optional tools

**Check every scenario without the browser.** Plays the scenarios at full speed through the same
code as the dashboard (monitoring history included), in both start choices, and prints, for each
scenario: the event start, the first window over the threshold, the confirmed alarm, **Play -> alarm**,
**event start -> alarm**, the confirmation time, the slide's target, PASS / FAIL, the **unverified
alarms** of the monitoring history and any other alarm; then the "Why this alert?" summary of each
alert and the timings. The thresholds come from the model files; they are never tuned here.
```bash
python check_scenarios.py                                            # every scenario, both start choices (about 2 min)
python check_scenarios.py --start event                              # one start choice only (event or before)
python check_scenarios.py --only "Seizure: aura"                     # only some scenarios (exact names, in quotes)
python check_scenarios.py --realtime --only "Seizure: tonic-clonic"  # at the real rate: shows if the loop runs late
python check_scenarios.py --fresh                                    # compute the monitoring histories again (not the saved ones)
```
Scenario names: `Normal driving`, `Cardiac: ventricular tachycardia`, `Cardiac: ventricular
fibrillation`, `Cardiac: asystole`, `Cardiac: extreme bradycardia`, `Seizure: tonic-clonic`,
`Seizure: aura`, `Stroke`.

**Switch the explanation layer off** (`CABINGUARD_XAI=0`), for example to compare timings:

Windows (PowerShell):
```powershell
$env:CABINGUARD_XAI = "0"; python run.py
Remove-Item Env:CABINGUARD_XAI          # back on (or open a new terminal)
```
macOS / Linux:
```bash
CABINGUARD_XAI=0 python run.py
```
It works the same way for `check_scenarios.py`. Detection does not change.

**Cardiac detection time on every held-out real emergency** (not only the 4 demo records):
```bash
python check_cardiac_heldout.py                  # downloads the test records once (about 120 MB, into data/heldout/), then the 10 grid positions (about 20 min)
python check_cardiac_heldout.py --aligned-only   # only the grid aligned with the alarm (about 3 min)
python check_cardiac_heldout.py --from-csv       # print the last results again (no computing)
```

**Model time alone** (only the call to the saved model, one CPU thread), to compare with the slide:
```bash
python measure_model_time.py
python measure_model_time.py --video "<folder>/N001_02_NSM_KISS_color.avi"   # + MediaPipe per image
```

**Unit tests** (no browser, no data, no backend needed): explanation layer, detection timing,
monitoring-history safety and live data, gateway, driver list, robot link, TLS, metrics:
```bash
python -m unittest discover -s tests -v
```
The last line must say `OK`. Some tests are skipped when an optional part is missing (step 5, or
OpenSSL 3.4 or newer on the PATH for 4 TLS tests).

### 9. Troubleshooting

| What you see | Fix |
|---|---|
| `pip install` fails on scikit-learn (`Failed to build`, `metadata-generation-failed`, a message about a C compiler, Microsoft Visual C++ or meson) | Your Python is 3.14 or newer. Install Python 3.13 (step 1), delete the `.venv` folder, and redo step 3. |
| `CabinGuard cannot start: the models need the pinned library versions` | The environment is not active, or something changed scikit-learn / lightgbm. Activate it (step 3, second line), then `pip install -r requirements.txt`. |
| `Unapproved model artifact: <file>` | A file in `models/` differs from the hash in `models/manifest.json`. Restore the approved files: `git checkout -- models`. Never edit the manifest to make it pass. |
| The page says `Mode local : ...` or `API inaccessible` | Only needed to send detections: do step 6a, check the API address and that the backend runs. |
| `CabinGuard cannot start: a model failed to load` (often with `InconsistentVersionWarning`, `ModuleNotFoundError` or `AttributeError` above it) | Same fix as the line above. If the versions are right, run `git status`: if a `.pkl` file in `models/` shows as changed, `git checkout -- models` restores the 4 model files. |
| `ModuleNotFoundError: No module named 'fastapi'` (or `numpy`, `uvicorn`, ...) | The environment is not active: run the activate line of step 3. |
| PowerShell: `running scripts is disabled on this system` when activating | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, answer `Y`, then activate again. |
| macOS: `Library not loaded: ... libomp.dylib` | `brew install libomp` |
| A scenario shows a yellow **SIMULATED** badge; the terminal says `Optional data missing` and names the file | A data file is missing or misplaced: step 4. Check the exact name and folder in the tree (for example not `data/data/...`), then restart the dashboard. |
| `CabinGuard cannot start: port 8000 is already in use` | Another dashboard is still running: press Ctrl+C in its terminal. Or start on another port: `python run.py --port 8001`, then open http://127.0.0.1:8001. To find the program using the port: Windows `netstat -ano \| findstr :8000` then `taskkill /PID <number> /F`; macOS / Linux `lsof -i :8000` then `kill <PID>`. |
| The panel says **"not built yet; run build_global.py"** | Do step 5, then restart the dashboard (Ctrl+C, `python run.py`). |
| `build_global.py` says `data/osdb_3min_allSeizures.json.gz is missing ... skipped` | Do step 4b first, then run it again. |
| `get_data.py` says `Download failed` | Check the internet connection (or proxy) and run it again: finished files are skipped. |
| `make_clips.py`: `No module named 'mediapipe'` (or `'cv2'`) | `pip install mediapipe opencv-python` with the environment active. |
| `make_clips.py`: `Folder not found: ...Healthy controls` | Give the folder that **contains** `Healthy controls` and `Stroke` (step 4c). |
| The page stays on `connecting...` or stops moving | The server stopped: read the terminal, start `python run.py` again, then reload the page. |

## The scenarios

Inside one sensor, a scenario never joins two people's recordings. The models compare
"now" with the last minute, so a join would itself look like an event.

Times "event / before" = the two start choices (**At the event** / **25 s before the event**).

| Scenario | ECG + PPG (wheel) | Accelerometer (seat) | Face + voice | Event start (simulation only) | Monitoring history (event / before) | On screen (event / before) |
|---|---|---|---|---|---|---|
| Normal driving | PTT `s3_sit` (healthy volunteer) | same volunteer | healthy clips | none | none | 4:00 (both) |
| Cardiac: VT / asystole / extreme bradycardia | CinC 2015 `v255l` / `a446s` / `b455l`, the whole record | PTT `s14_sit` | healthy clips | 290 s of the record, the earliest onset allowed by CinC (0:00 / 0:25 on screen; the ICU alarm is 10 s later) | 0-290 s / 0-265 s of the record | 0:40 / 1:05 (asystole 0:10 / 0:35: the record ends at the ICU alarm) |
| Cardiac: VF (exception) | CinC 2015 `f563l` | PTT `s14_sit` | healthy clips | 290 s (0:20 on screen); ICU alarm at 0:30 | 0-270 s in both | 1:00 in both |
| Seizure: tonic-clonic / aura | PTT `s7_sit` | one OSDB event + its heart rate | healthy clips | first 5-s block inside OSDB `seizureTimes` | the OSDB event before it: 145 / 120 s and 65 / 40 s | 0:45 / 1:10 and 1:15 / 1:40 |
| Stroke | PTT `s10_sit` | same volunteer | healthy clips, then post-stroke clips | first post-stroke clip | 66 / 41 s of healthy clips and signals | 1:24 / 1:49 |

* The CinC records come from the held-out test split of the cardiac notebook (never used
  for training). So do the PTT volunteers (s3, s7, s10, s14). Most CinC records have no
  lead I: lead II is used, and the page says so.
* The OSDB event of each type is picked by a fixed rule in `pipeline/scenarios.py`: the first
  one in the file with at least 60 s before the seizure, a seizure of at least 20 s, and a
  heart rate in at least 80 % of the blocks.
* Accelerometer format: the PTT header says "g", but the values are m/s² (about 9.8 at rest).
  They are divided by 9.81, x1000 -> milli-g, resampled to 25 Hz, then converted to the
  magnitude, like OSDB.

## Start choice, monitoring history and detection times

All times are **signal seconds**: the replay runs at real speed (1x), and 0:00 on screen is the moment
you press Play.

**Why the alarm used to take 1-2 minutes after Play.** Almost all of it was replay before the event:
the replay started at the beginning of each recording, so the event came 65 to 145 s after Play. The
models themselves were not slow.

**Start choice** (the **Start** drop-down, `STARTS` in `pipeline/scenarios.py`):
* **At the event** (default): 0:00 is the annotated event start. The alarm comes about 10 s after Play
  for tonic-clonic, VT and extreme bradycardia, about 14 s for stroke (the model needs the whole first
  post-stroke clip) and 15 s for aura. 10 s is the floor set by the alarm rules: 2 seizure blocks of 5 s,
  or the cardiac window that ends 10 s after the event start. The rules, thresholds and models are not changed.
* **25 s before the event**: 0:00 is 25 s before the annotated event start, so you see normal signal
  first. Same detection times from the event start, 25 s later after Play.
* Normal driving has no event: the same 4 minutes in both choices, without monitoring history. It is the
  false-alarm test.

**Ventricular fibrillation is an exception.** On `f563l` the cardiac model is already in alarm at 280 s
of the record, 10 s before the earliest possible onset (290 s) that CinC allows. Measured from the event
start, that would be a negative "detection time", which means nothing. So, in **both** start choices,
the scenario starts 30 s before the ICU monitor's alarm (270 s of the record), and its result is given
relative to that ICU alarm, not as a detection time: **"Alarm 20 s before the ICU monitor's alarm"**
(10 s after Play). It shows that the model reacted to the ECG before the ICU monitor did; it is not
a test of the 10-20 s target.

**Asystole (`a446s`).** The 3 held-out asystole records all end at the ICU alarm (300 s). On 2 of them
(`a142s`, `a604s`) the model misses the event: only the window ending at 300 s sees it, so the
"2 windows in a row" rule never gets its second window, and that one window stays under 0.5. On `a446s`
the last window is over 0.5, which is enough on its own. **But** on `a446s` the rule is already in
alarm from 250 s of the record (P 0.89 at 280 s, before the earliest onset), so the alarm is already on
at 0:00: the result is **ALARM BEFORE EVENT**, not a detection time. `a446s` also had earlier alarms in
its monitoring history (70 s, 110-140 s, 210 s of the record), unverified like the others.

**Monitoring history (fed before 0:00).** Everything the recordings hold before 0:00 is fed to the
models at load, at full speed, through the same code (`_history` in `server/car_loop.py`), like a car
that has been watching the driver for a while: the 60-s ECG + PPG buffer, the 15-s seizure features and
the heart-rate baseline are full at 0:00. The 10-s cardiac grid and the 5-s seizure blocks stay where
they are in the recording, so the model outputs are exactly those of a replay from the start. On Play,
the **last 30 s of the history are drawn in grey** left of 0:00 (signals, probabilities, decision
band). The history is never counted in a detection time.

**Unverified alarms.** An alarm raised during the monitoring history is called an **unverified alarm**,
not a false alarm: the minutes before an ICU alarm are not annotated, and ICU patients often have
arrhythmias before the alarm, so nobody can say whether it was right. The page shows the count under
the decision, for example `Monitoring history: 3 earlier alarms, unverified`; the log lists them, and
they are not explained by the XAI panel. **Normal driving** (a healthy volunteer) stays the false-alarm test.

**Saved history.** Each scenario's history (the model answers and the models' memory at 0:00) is saved
in `data/cache/monitoring_history/` (`server/history_store.py`; gitignored, like all of `data/`), so
every scenario is ready right after a restart. It is computed again automatically (about 40 s, in the
background) when any of these change: the data files (size or date), the model files or the
scikit-learn / lightgbm / numpy versions, the code that makes the history (`pipeline/*.py`,
`server/car_loop.py`, `server/model_workers.py`, `server/history_store.py`), or a scenario's
definition. A replayed history gives the same answers as a fresh one (tested). To force a rebuild,
delete that folder.

**Where the event start comes from (simulation only).**
* Cardiac (CinC 2015): the ICU monitor alarm is at 300 s of every record, and "the onset of the event
  must be within 10 seconds of the alarm". The exact onset is not annotated: the dashboard uses
  **290 s**, the earliest possible one, so cardiac times are **upper bounds** (the real time is up to
  10 s shorter). The ICU alarm is shown as a second, grey marker.
* Seizure (OSDB): `seizureTimes`, entered by a person (multiples of 10 s), applied to the 5-s blocks:
  the event start is the start of the first block inside them. Precise to about 5-10 s.
* Stroke: the moment the replay switches from healthy to post-stroke NeuroFace clips (people after a
  stroke, not a stroke onset filmed live).

### Timing table (`python check_scenarios.py`)

| Scenario | Before (old replay): Play -> alarm | Play -> alarm: at the event / 25 s before | Event start -> alarm | Confirmation (rule's wait) | Target (slide 23) | Result | Unverified alarms in the history (at the event / 25 s before) |
|---|---|---|---|---|---|---|---|
| Normal driving | no alarm | no alarm in 4:00 | - | - | no alarm | PASS (no false alarm) | none (no history) |
| Cardiac: VT (`v255l`) | 120 s | **10 s** / 35 s | **10 s** (0 s after the ICU alarm) | 0 s (one window >= 0.5) | 10-20 s | PASS | 3 (-3:00, -2:10, -1:10) / 3 (-2:35, -1:45, -0:45) |
| Cardiac: VF (`f563l`) | 100 s | **10 s** / 10 s (same start: 30 s before the ICU alarm) | not a detection time | 0 s | not compared | **Alarm 20 s before the ICU monitor's alarm** | none |
| Cardiac: asystole (`a446s`) | - (was `a142s`: missed) | already on at 0:00 (since -0:40 / -0:15) | - | - | 10-20 s | ALARM BEFORE EVENT (on since 250 s of the record) | 3 (-3:40, -3:00, -1:20) / 3 (-3:15, -2:35, -0:55) |
| Cardiac: extreme bradycardia (`b455l`) | 120 s | **10 s** / 35 s | **10 s** (0 s after the ICU alarm) | 0 s | 10-20 s | PASS | none |
| Seizure: tonic-clonic | 155 s | **10 s** / 35 s | **10 s** | 5 s (2 blocks) | 10 s | PASS | none |
| Seizure: aura | 80 s | **15 s** / 40 s | **15 s** | 5 s (2 blocks) | 10 s | FAIL: the first aura block scores 0.69 (< 0.70), so the 2 blocks end 5 s later | none |
| Stroke | 80 s | **14.4 s** / 39.4 s | **14.3 s** (one clip: the model needs the whole clip) | 0 s (one clip) | 30 s | PASS | none |

**Measured through the real server at 1x** (WebSocket client, wall clock from pressing Play to the
detection message; the saved history loads in 0.1-0.6 s):

| Scenario | Play -> alarm on screen, At the event | 25 s before the event | System delay after the window that fires |
|---|---|---|---|
| Cardiac: VT | 10.5 s | 35.6 s | 260-300 ms |
| Cardiac: VF | 10.6 s (20 s before the ICU alarm) | 10.6 s (same start) | 260-290 ms |
| Cardiac: asystole | already in alarm at 0:00 | already in alarm at 0:00 | - |
| Cardiac: extreme bradycardia | 10.7 s | 35.6 s | 240 ms |
| Seizure: tonic-clonic | 10.0 s | 35.0 s | 50-60 ms |
| Seizure: aura | 15.0 s | 40.0 s | 60 ms |
| Stroke | 14.4 s | 39.4 s | 60-75 ms |
| Normal driving | no alarm in 4:00 | (same scenario) | - |

The cardiac system delay is mostly its features (about 260 ms) in the helper process. The "Why this
alert?" panel opens with the alarm (fast stage 0-0.3 s after it). No queue builds up: each model
finishes long before its next input.

### Cardiac on every held-out real emergency (`python check_cardiac_heldout.py`)

144 real emergencies never used for training: 24 from the CinC 2015 test split of Hajer's notebook
(rebuilt with its own rule: 627 alarms with PPG, 126 in test) and 120 real VTs from the VTaC test
split (17 more have no PPG). Each record is played from its start, a window every 10 s. Times from
290 s (earliest onset); in brackets, from the ICU alarm. "Within 20 s" counts a missed event as not within.

**Main result: grid not aligned with the event.** In a car, the 10-s grid of the cardiac model has
no reason to be aligned with the event, so the grid is moved by 0, 1, ..., 9 s and every record is
counted once per position (144 x 10 = 1440 runs):

| Held-out set (10 grid positions) | Runs | Detected | Within 20 s of the event start | Event start -> alarm: median | Worst case |
|---|---|---|---|---|---|
| **All held-out** | **1440** | **90.6 %** | **85.3 %** | **9 s (-1 s)** | **65 s (55 s)** |
| VTaC test (real VT) | 1200 | 95.6 % | 89.3 % | 10 s (0 s) | 65 s (55 s) |
| CinC test, 330-s records | 80 | 95.0 % | 95.0 % | 11 s (1 s) | 20 s (10 s) |
| CinC test, 300-s records (they end at the ICU alarm) | 160 | 50.6 % | 50.6 % | 7 s (-3 s) | 10 s (0 s) |

Secondary: grid aligned with the ICU alarm (windows end at ..., 290, 300, 310 s), as in the notebook's test:

| Held-out set (aligned grid) | n | Detected | Within 20 s | Median | Worst case | An alarm earlier in the record (before 290 s) |
|---|---|---|---|---|---|---|
| CinC test | 24 | 20 (4 missed, all in 300-s records that end at the alarm) | 83 % | 10 s (0 s) | 20 s (10 s) | 14 of 24 |
| VTaC test (VT) | 120 | 117 (97.5 %, as in the notebook) | 95 % | 10 s (0 s) | 50 s (40 s) | 80 of 120 |
| All held-out | 144 | 137 (95.1 %) | 93.1 % | 10 s (0 s) | 50 s (40 s) | 94 of 144 |

The median meets the slide's 10-20 s, but not every event does. The "earlier alarm" column counts
records where the rule fired at least once in the minutes before 290 s. These ICU minutes are not
annotated: they are **unverified alarms**, not counted as false alarms (before a real emergency the
patient is often already deteriorating). Note: "detected" means an alarm on a window after 290 s; on
some records (for example `a446s`) the rule was already on before 290 s and simply stayed on.

### Model time alone (`python measure_model_time.py`)

Only the call to the saved model, on inputs prepared beforehand, one CPU thread (this laptop):

| Model | Model alone | Slide 23 | What the slide's number is |
|---|---|---|---|
| Cardiac: 5 LightGBM averaged | 9 ms | 90 ms | features + model per 10-s step (notebook, Colab); features alone take about 260 ms here |
| Seizure: HistGradientBoosting | 4 ms | 5 ms | the model (type model, only during a seizure: 4 ms more) |
| Stroke: face model / voice model | 1.2 ms / 1.2 ms per clip (0.01 ms per image) | 16 ms per frame | MediaPipe face points per image (Daoussar's notebook); 21 ms per image here. The dashboard does not run MediaPipe live: the points are extracted beforehand by `make_clips.py` |

On the page, the pipeline strip's times are measured inside each model's helper process for its
latest run: "model" = building the model's input row + the call to the saved model + the alarm rule
(seizure: + the seizure-type model during a seizure); preprocessing and features are shown
separately; sending data between processes is not included.

## How it works

```
 SensorSource.read(0.2 s)          every 200 ms (server/car_loop.py)
   ECG, PPG 250 Hz | acc 25 Hz | hr | clip
        |
        |-- to the browser (WebSocket) ........................ live signals
        |
        |-- every 5 s   -> seizure model  (helper process 1) -.
        |-- every 10 s  -> cardiac model  (helper process 2) --+-> decision -> browser
        '-- each clip   -> stroke model   (helper process 3) -'
```

* Each model runs in its **own helper process** (`server/model_workers.py`). The cardiac
  features take about 200 ms, as long as one streaming step. In a separate process they
  never delay the stream, so the page never freezes.
* Heart rate for the seizure model: from the dataset when it has one (OSDB watch),
  otherwise from the steering-wheel PPG (`hr_from_ppg`). There is no wearable in the car.
* Explanations (`server/xai_workers.py`, `xai/`): each **new** alert is explained in 2 more helper
  processes, a fast stage then a full stage, sent to the page as they finish. They never delay
  detection; `CABINGUARD_XAI=0` switches them off.
* Final decision (`pipeline/engine.py`): among the models in alarm, the highest probability
  wins. Near-ties (< 0.02) go to Cardiac > Seizure > Stroke. No alarm -> Normal.

## Next week: the gateway

Open `pipeline/sources.py`, class `GatewaySource`. Only its `read(seconds)` must be written.
It must **wait** until `seconds` of data have arrived, then return:

```python
{"ecg": [...250 * seconds values...],   # 250 Hz
 "ppg": [...250 * seconds values...],   # 250 Hz
 "acc": [...25 * seconds values...],    # 25 Hz, magnitude in milli-g (1000 = gravity)
 "hr": None,                            # None: the heart rate is computed from the PPG
 "clip": None,                          # or a face + voice clip when the camera has one
 "face": []}                            # face points for the screen (optional)
```
Then add `live_scenario(...)` (already written in `pipeline/scenarios.py`) to the list returned by
`build_scenarios()`. It has no event start, no monitoring history and a single start choice; the page
shows the warm-up status (step 7). Nothing else changes: same features, models, decision and screen.
The gateway still marks the detections `REPLAY`: sending live ones (`SENSOR`) is a separate change,
with the backend's rules for live events.

## Files

```
run.py                      starts the server and opens the browser
check_scenarios.py          plays every scenario at full speed and prints the results table
check_cardiac_heldout.py    cardiac detection time on every held-out real emergency (CinC + VTaC test splits)
measure_model_time.py       time of each saved model alone (to compare with the presentation)
get_data.py                 downloads the PhysioNet recordings
make_clips.py               makes the face + voice clips from the raw NeuroFace videos
server/app.py               web server + WebSocket
server/car_loop.py          the car loop (200 ms steps, models at their own pace, decision)
server/model_workers.py     one helper process per model
server/history_store.py     saves each scenario's monitoring history in data/cache/monitoring_history/
server/xai_workers.py       the 2 helper processes of the explanation layer
server/preflight.py         start-up checks (library versions, free port)
server/robot_link.py        the robot car: USB serial, cloud (through the backend) or simulated
server/observability.py     Prometheus metrics (/metrics) and JSON logs
gateway/                    signed detections to the backend: configure, units, outbox, client (HTTPS),
                            dashboard link, admin console (driver list), replay tool, provision_car
pipeline/sources.py         SensorSource, RecordingPlayer, GatewaySource, dataset loaders
pipeline/scenarios.py       which recordings make each scenario
pipeline/detectors.py       the 4 models: loading, features -> probability -> alarm rule
pipeline/engine.py          final decision + heart rate from the PPG
pipeline/cardiac_features.py, seizure_features.py, stroke_features.py
                            feature code copied from the notebooks (do not change)
pipeline/synthetic.py       simulated signals (only when real data is missing)
static/                     the page (index.html, style.css, app.js, charts.js, xai.js)
xai/                        the explanation layer: explainers, glossary, rules, build_global.py,
                            KNOWN_ISSUES.md, VALIDATION.md (artifacts/ is built locally, not in git)
tests/test_xai.py           unit tests of the explanation layer
tests/test_timing.py        unit tests of the detection timing (start choice, monitoring history, saved history,
                            event start, confirmed alarm, the ICU-alarm reference of ventricular fibrillation)
tests/test_history_safety.py  the monitoring history never reaches the robot car, the gateway, XAI or the
                            metrics; live data (warm-up, no event start); wss:// over https://
tests/test_face_panel.py    face images in screen time; the stroke alert's triggering clip; stroke input unchanged
tests/test_*.py (others)    gateway, driver list, robot link, TLS, metrics, car provisioning
models/                     the 4 model files from the notebooks, manifest.json (approved SHA-256)
requirements.lock           exact versions of the validated environment (Python 3.12, Windows)
old/                        the previous Streamlit app (not maintained)
```

## Limits (to say honestly)

* The seizure detection model (Ghaya) and the stroke model (Daoussar) were trained on
  **all** their data. The OSDB event and the NeuroFace clips replayed here were part of
  their training, so those scenarios are a demo, not a test. The cardiac scenarios use
  held-out records.
* Seizure type (Kenza): the 7 values per 5 s block are a reconstruction. The script that
  made the training values (`code_modeles_v2`) is not available, so they are **not verified**.
  The page shows this warning.
* The healthy volunteers were sitting, not driving. Their accelerometer is a fingertip sensor,
  while OSDB comes from a wrist watch. The ICU patients are not drivers either.
* Asystole: 2 of the 3 held-out asystole records are missed (they end at the ICU alarm, so the
  '2 windows in a row' rule never gets its second window). The demo record `a446s` is caught, but its
  alarm is already on 40 s before the earliest onset: ALARM BEFORE EVENT. The VF record (`f563l`) is
  in alarm 10 s before the earliest onset: its result is given relative to the ICU alarm (20 s
  before it), not as a detection time. See the timing tables above.
* The alarms of the monitoring history are unverified: nobody annotated those ICU minutes.
* The event start of every scenario comes from the dataset's annotation (simulation only), with the
  precision given above. Cardiac times are measured from the earliest possible onset (upper bounds).
* Seizure: the aura scenario is confirmed 15 s after the event start, above the slide's 10 s.
  Ghaya's notebook reports a median of 14 s from seizure start to alarm on patients never seen.
* The model probabilities are not calibrated on the same scale, so "highest probability wins"
  is a simple rule, not a statistical comparison.
