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
**http://127.0.0.1:8000** (if it does not, open that address yourself). On the page:

1. Pick a scenario in the drop-down at the top (for example `Seizure: tonic-clonic`) and press
   **▶ Play**. **Play all scenarios** plays them one after the other; **■ Stop** stops.
2. You see the live sensors (left), the features (middle), each model against its threshold and
   the **Probability over the drive** chart (right), and the **FINAL DECISION** banner on top.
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
code as the dashboard and prints the results (detection delay, false alarms, the "Why this
alert?" summary of each alert, timings). The thresholds come from the model files; they are
never tuned here.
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

**Unit tests** of the explanation layer (no browser, no data needed):
```bash
python -m unittest tests.test_xai -v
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

| Scenario | ECG + PPG (wheel) | Accelerometer (seat) | Face + voice | Event |
|---|---|---|---|---|
| Normal driving | PTT `s3_sit` (healthy volunteer) | same volunteer | healthy clips | none |
| Cardiac: VT / VF / asystole / extreme bradycardia | CinC 2015 `v255l` / `f563l` / `a142s` / `b455l`, from 180 s to the end | PTT `s14_sit` | healthy clips | true ICU alarm (at 2:00) |
| Seizure: tonic-clonic / aura | PTT `s7_sit` | one OSDB event + its heart rate | healthy clips | OSDB `seizureTimes` |
| Stroke | PTT `s10_sit` | same volunteer | healthy clips, then post-stroke clips | first post-stroke clip |

* The CinC records come from the held-out test split of the cardiac notebook (never used
  for training). So do the PTT volunteers (s3, s7, s10, s14). Most CinC records have no
  lead I: lead II is used, and the page says so.
* The OSDB event of each type is picked by a fixed rule in `pipeline/scenarios.py`: the first
  one in the file with at least 60 s before the seizure, a seizure of at least 20 s, and a
  heart rate in at least 80 % of the blocks.
* Accelerometer format: the PTT header says "g", but the values are m/s² (about 9.8 at rest).
  They are divided by 9.81, x1000 -> milli-g, resampled to 25 Hz, then converted to the
  magnitude, like OSDB.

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
* The CinC asystole record stops at the alarm: only one model window sees the event.
* The model probabilities are not calibrated on the same scale, so "highest probability wins"
  is a simple rule, not a statistical comparison.
