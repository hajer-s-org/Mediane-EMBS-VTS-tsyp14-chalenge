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

## How to run the dashboard

These steps take a teammate from an empty computer to a running dashboard. Git only holds the
code and the 4 model files: the data, the Python environment and the XAI reference files are
**not** in git (see `.gitignore`), so step 4 and step 5 add them by hand.

Commands are the same on every system unless a step shows two versions:
**Windows** commands are for **PowerShell**, **macOS / Linux** commands are for the Terminal.

### 1. Prerequisites

* **Python 3.10 to 3.13** (we test with 3.13). **Not 3.14 or newer**: scikit-learn 1.6.1 has no
  ready-made package for it, so `pip install` tries to compile it and fails.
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
git checkout xai-layer
cd "AI module/dashboard_ai_models"
```
The dashboard with the "Why this alert?" panel is on the branch **`xai-layer`** (`ai-features`
has the dashboard without the panel, `main` has neither). Once `xai-layer` is merged, check out
the branch it was merged into instead.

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
├── data/                                    ★ this whole folder
│   ├── osdb_3min_allSeizures.json.gz        ★ 4b (team Drive)
│   ├── cache/
│   │   └── osdb_selected_events.json        ★ made automatically at the first start
│   ├── physionet/                           ★ 4a (python get_data.py)
│   │   ├── cinc2015/
│   │   │   ├── ALARMS
│   │   │   ├── a142s.hea   a142s.mat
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
| `models/face_landmarker.task` (4 MB) | Downloaded automatically by `make_clips.py` (MediaPipe face model) | No | Only `make_clips.py` uses it |
| `xai/artifacts/` | Built by `python xai/build_global.py` (step 5) | No | The full "Why this alert?" evidence (see step 5) |

> **Licences: never commit the data.** OSDB and NeuroFace are shared **on request, under their
> own terms** (NeuroFace has a EULA). Never commit them or anything made from them: `data/`,
> the clips, `xai/artifacts/`, or a `.zip` / `.rar` of the data. `.gitignore` already blocks
> them: never force them in with `git add -f`, and never upload them anywhere public.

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

### 6. Start the dashboard

```bash
python run.py
```
The terminal shows what is loaded (10 to 30 s; the first start is the slowest), then `Ready.`, and the browser opens
**http://127.0.0.1:8000** (if it does not, open that address yourself). After `Ready.`, the server
also prepares each scenario's **monitoring history** in the background (about 40 s, once; see
[Lead-in, monitoring history and detection times](#lead-in-monitoring-history-and-detection-times)).
A Play pressed during that time waits a few seconds ("Preparing the monitoring history ...").
On the page:

1. Pick a scenario in the drop-down at the top (for example `Seizure: tonic-clonic`) and press
   **▶ Play**. **Play all scenarios** plays them one after the other; **■ Stop** stops.
   Every event scenario starts **25 s before its event**: the alarm comes 35 to 40 s after Play.
2. You see the live sensors (left), the features (middle), each model against its threshold and
   the **Probability over the drive** chart (right), and the **FINAL DECISION** banner on top.
   On the chart, the dashed white line **event starts** is the event start written in the dataset
   (simulation only), and a coloured line marks the **confirmed alarm**. Under the decision, while
   a model is over its threshold, a line shows the alarm rule's progress (for example
   `Seizure: block 1 of 2 above 0.70`). Then: `Detected 10.0 s after the event started · confirmed
   in 5.0 s after the first block over the threshold (target 10 s: met)`.
3. When the decision goes from Normal to an emergency, the **"Why this alert?"** panel (next to
   the FINAL DECISION banner, left of the event log) lights up for a few seconds. It shows the
   model, the time, a data note, an agreement badge ("pending" first, then for example
   "methods agree" a moment later), one sentence, and the 3 main reasons:
   orange ↑ pushes towards the alarm, blue ↓ towards normal.
4. **Evidence** and **About this model** open the details on the right; **Close** closes them.
5. **To see an older alert again:** click its ⓘ marker on the timeline of the "Probability over
   the drive" chart, or its **ⓘ why?** button in the Event log.

For now, seizure alerts are fully explained; cardiac and stroke alerts only show which model won
and why (their explainers come next). To stop the server, press **Ctrl+C** in the terminal.

### 7. Optional tools

**Check every scenario without the browser.** Plays the scenarios at full speed through the same
code as the dashboard (monitoring history included) and prints, for each scenario: the event start,
the first window over the threshold, the confirmed alarm, event start -> alarm, the confirmation
time, the slide's target, PASS / FAIL, and the false alarms (also those of the monitoring history);
then the "Why this alert?" summary of each alert and the timings. The thresholds come from the
model files; they are never tuned here.
```bash
python check_scenarios.py                                            # every scenario (about a minute)
python check_scenarios.py --only "Seizure: aura"                     # only some scenarios (exact names, in quotes)
python check_scenarios.py --realtime --only "Seizure: tonic-clonic"  # at the real rate: shows if the loop runs late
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
python check_cardiac_heldout.py            # downloads the test records once (about 120 MB, into data/heldout/), about 3 min
python check_cardiac_heldout.py --phases   # + the 10 positions of the 10-s grid (about 20 min)
```

**Model time alone** (only the call to the saved model, one CPU thread), to compare with the slide:
```bash
python measure_model_time.py
python measure_model_time.py --video "<folder>/N001_02_NSM_KISS_color.avi"   # + MediaPipe per image
```

**Unit tests** of the explanation layer and of the detection timing (no browser, no data needed):
```bash
python -m unittest tests.test_xai tests.test_timing -v
```
The last line must say `OK`. Without step 5, one test is skipped.

### 8. Troubleshooting

| What you see | Fix |
|---|---|
| `pip install` fails on scikit-learn (`Failed to build`, `metadata-generation-failed`, a message about a C compiler, Microsoft Visual C++ or meson) | Your Python is 3.14 or newer. Install Python 3.13 (step 1), delete the `.venv` folder, and redo step 3. |
| `CabinGuard cannot start: the models need the pinned library versions` | The environment is not active, or something changed scikit-learn / lightgbm. Activate it (step 3, second line), then `pip install -r requirements.txt`. |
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

| Scenario | ECG + PPG (wheel) | Accelerometer (seat) | Face + voice | Event start (at 0:25 on screen) | Monitoring history | On screen |
|---|---|---|---|---|---|---|
| Normal driving | PTT `s3_sit` (healthy volunteer) | same volunteer | healthy clips | none | none | 4:00 |
| Cardiac: VT / VF / asystole / extreme bradycardia | CinC 2015 `v255l` / `f563l` / `a142s` / `b455l`, the whole record | PTT `s14_sit` | healthy clips | 290 s of the record: the earliest onset allowed by CinC (the ICU alarm is at 300 s = 0:35) | 0-265 s of the record | 1:05 (asystole 0:35: the record ends at the alarm) |
| Seizure: tonic-clonic / aura | PTT `s7_sit` | one OSDB event + its heart rate | healthy clips | first 5-s block inside OSDB `seizureTimes` | the OSDB event before it (120 s / 40 s) | 1:10 / 1:40 |
| Stroke | PTT `s10_sit` | same volunteer | healthy clips, then post-stroke clips | first post-stroke clip | 41 s of healthy clips and signals | 1:49 |

* The CinC records come from the held-out test split of the cardiac notebook (never used
  for training). So do the PTT volunteers (s3, s7, s10, s14). Most CinC records have no
  lead I: lead II is used, and the page says so.
* The OSDB event of each type is picked by a fixed rule in `pipeline/scenarios.py`: the first
  one in the file with at least 60 s before the seizure, a seizure of at least 20 s, and a
  heart rate in at least 80 % of the blocks.
* Accelerometer format: the PTT header says "g", but the values are m/s² (about 9.8 at rest).
  They are divided by 9.81, x1000 -> milli-g, resampled to 25 Hz, then converted to the
  magnitude, like OSDB.

## Lead-in, monitoring history and detection times

**Why the alarm used to take 1-2 minutes after Play.** Almost all of it was replay before the
event: the replay started at the beginning of each recording (cardiac at 180 s of the record,
seizure and stroke at 0 s), so the event came 65 to 145 s after Play. The models themselves were
not slow. All times below are **signal seconds** (the replay runs at real speed, 1x).

**Lead-in (on screen).** Every event scenario now starts **25 s before the annotated event start**
(`LEAD_IN` in `pipeline/scenarios.py`). Normal driving keeps its 4 minutes: it is the false-alarm test.

**Monitoring history (not on screen).** Everything the recordings hold before that is fed to the
models at load, at full speed, through the same code (`_history` in `server/car_loop.py`), like a
car that has been watching the driver for a while: the 60-s ECG + PPG buffer, the 15-s seizure
features and the heart-rate baseline are full at 0:00. The 10-s cardiac grid and the 5-s seizure
blocks stay where they are in the recording, so the model outputs are exactly those of the old
replay. The history is never counted in a detection time. If it raises an alarm, the log and the
chart say so, and it is reported as a **false alarm** (it is not explained by the XAI panel).
It is computed once per scenario, in the background after start-up (about 40 s); each Play
then replays its answers and restores the models' memory (tested identical to a fresh run).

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

| Scenario | Before: Play -> alarm | Event start (screen) | 1st window over threshold | Confirmed alarm | Event start -> alarm | Confirmation (rule's wait) | Target (slide 23) | Result |
|---|---|---|---|---|---|---|---|---|
| Normal driving | no alarm | - | - | - | - | - | no alarm | PASS (no false alarm in 4:00) |
| Cardiac: VT (`v255l`) | 120 s | 25 s | 35 s (P 0.96) | 35 s | **10 s** (0 s after the ICU alarm) | 0 s (one window >= 0.5) | 10-20 s | PASS; 3 alarms in the history (-2:35, -1:45, -0:45), counted as false alarms |
| Cardiac: VF (`f563l`) | 100 s | 25 s | 35 s | already on at 15 s | - | - | 10-20 s | ALARM BEFORE EVENT (on 10 s before the earliest onset, 20 s before the ICU alarm) |
| Cardiac: asystole (`a142s`) | missed | 25 s | 35 s (P 0.24) | - | - | - | 10-20 s | MISSED (the record ends at the ICU alarm: one window only, P 0.24 < 0.5) |
| Cardiac: extreme bradycardia (`b455l`) | 120 s | 25 s | 35 s (P 0.79) | 35 s | **10 s** (0 s after the ICU alarm) | 0 s | 10-20 s | PASS |
| Seizure: tonic-clonic | 155 s | 25 s | 30 s | 35 s | **10 s** | 5 s (2 blocks) | 10 s | PASS |
| Seizure: aura | 80 s | 25 s | 35 s | 40 s | **15 s** | 5 s (2 blocks) | 10 s | FAIL: the first aura block scores 0.69 (< 0.70), so the 2 blocks end 5 s later |
| Stroke | 80 s | 25.1 s | 39.4 s | 39.4 s | **14.3 s** (one clip: the model needs the whole clip) | 0 s (one clip) | 30 s | PASS |

Measured through the real server at 1x: Play -> confirmed alarm on screen 35 to 40 s; the system
delay after the window that fires (helper process + messages) is 45-80 ms for seizure and stroke
and 270-310 ms for cardiac (its features take about 260 ms). No queue builds up: each model
finishes long before its next input.

### Cardiac on every held-out real emergency (`python check_cardiac_heldout.py`)

144 real emergencies never used for training: 24 from the CinC 2015 test split of Hajer's notebook
(rebuilt with its own rule: 627 alarms with PPG, 126 in test) and 120 real VTs from the VTaC test
split (17 more have no PPG). Each record is played from its start, windows every 10 s ending on the
alarm's grid (..., 290, 300, 310 s), as in the notebook's test. Times from 290 s (earliest onset);
in brackets, from the ICU alarm.

| Held-out set | n | Detected | Event start -> alarm: median | worst | within 20 s | An alarm earlier in the record (before 290 s) |
|---|---|---|---|---|---|---|
| CinC test | 24 | 20 (4 missed, all in 300-s records that end at the alarm) | 10 s (0 s) | 20 s (10 s) | 83 % | 14 of 24 |
| VTaC test (VT) | 120 | 117 (97.5 %, as in the notebook) | 10 s (0 s) | 50 s (40 s) | 95 % | 80 of 120 |
| **All held-out** | **144** | **137 (95 %)** | **10 s (0 s)** | **50 s (40 s)** | **93 %** | **94 of 144** |
| All held-out, grid at any of 10 positions (a car is not aligned with the event) | 1440 | 91 % | 9 s (-1 s) | 65 s (55 s) | 85 % | - |

The median meets the slide's 10-20 s, but not every event does. The "earlier alarm" column counts
records where the rule fired at least once in the minutes before 290 s. These ICU minutes are not
annotated: before a real emergency the patient is often already deteriorating, but by our rule
these count as false alarms.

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
Then add a scenario in `pipeline/scenarios.py` whose `make_source` returns `GatewaySource(...)`.
Nothing else changes: same features, models, decision and screen.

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
server/xai_workers.py       the 2 helper processes of the explanation layer
server/preflight.py         start-up checks (library versions, free port)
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
tests/test_timing.py        unit tests of the detection timing (monitoring history, event start, confirmed alarm)
models/                     the 4 model files from the notebooks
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
* The CinC asystole record (`a142s`) stops at the ICU alarm: only one model window sees the event,
  so the scenario is MISSED. The VF record (`f563l`) is already in alarm 10 s before the earliest
  onset: counted as an alarm before the event. See the timing tables above.
* The event start of every scenario comes from the dataset's annotation (simulation only), with the
  precision given above. Cardiac times are measured from the earliest possible onset (upper bounds).
* Seizure: the aura scenario is confirmed 15 s after the event start, above the slide's 10 s.
  Ghaya's notebook reports a median of 14 s from seizure start to alarm on patients never seen.
* The model probabilities are not calibrated on the same scale, so "highest probability wins"
  is a simple rule, not a statistical comparison.
