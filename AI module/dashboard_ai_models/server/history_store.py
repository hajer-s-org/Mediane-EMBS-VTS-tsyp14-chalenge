"""The monitoring history of each scenario, saved on disk so every scenario is ready right after a restart.

What is saved (one file per scenario and history length, in data/cache/monitoring_history/, gitignored with
the rest of data/): the model answers during the history and the models' memory at its end (alarm counters,
seizure history). Replaying them gives exactly what computing them again would give: same data, same models,
same code.

A saved file is used only if its fingerprint still matches. The fingerprint changes, and the history is
computed again automatically, when any of these change:
  * the data: size and modification time of every file in data/physionet/, data/stroke_clips/ and the OSDB file;
  * the models: size and modification time of every file in models/, and the scikit-learn / lightgbm / numpy versions;
  * the code that makes the history: every .py file in pipeline/, server/car_loop.py, server/model_workers.py
    and this file (their content);
  * the scenario definition: its description (Scenario.info(), without the start choice) and history length.
Delete the folder to force a rebuild (it is rebuilt at the next start, in about 40 s).
"""
import functools
import glob
import hashlib
import json
import os
import pickle

from pipeline.scenarios import CLIPS_DIR, DATA_DIR, OSDB_FILES, PHYSIONET_DIR, ROOT

STORE_DIR = os.path.join(DATA_DIR, "cache", "monitoring_history")
FORMAT = 1                      # change it if the saved content changes shape


def _stat(path):
    st = os.stat(path)
    return f"{os.path.relpath(path, ROOT)}|{st.st_size}|{st.st_mtime_ns}"


def _files(folder):
    out = []
    for base, _, names in os.walk(folder):
        out += [os.path.join(base, n) for n in names]
    return sorted(out)


@functools.lru_cache(maxsize=1)
def _common():
    """Fingerprint of everything shared by the scenarios (data, models, code, library versions), once per process."""
    h = hashlib.sha256(f"format {FORMAT}".encode())
    data = _files(PHYSIONET_DIR) + _files(CLIPS_DIR) + [os.path.join(DATA_DIR, f) for f in OSDB_FILES]
    for p in data + _files(os.path.join(ROOT, "models")):
        if os.path.isfile(p):
            h.update(_stat(p).encode())
    code = sorted(glob.glob(os.path.join(ROOT, "pipeline", "*.py"))) + [
        os.path.join(ROOT, "server", f) for f in ("car_loop.py", "model_workers.py", "history_store.py")]
    for p in code:
        with open(p, "rb") as f:
            h.update(os.path.basename(p).encode() + f.read())
    import lightgbm
    import numpy
    import sklearn
    h.update(f"{sklearn.__version__} {lightgbm.__version__} {numpy.__version__}".encode())
    return h.hexdigest()


def fingerprint(sc):
    info = {k: v for k, v in sc.info().items() if k not in ("start", "start_text")}
    return hashlib.sha256((_common() + json.dumps(info, sort_keys=True, default=str)).encode()).hexdigest()


def path_for(sc):
    slug = "".join(ch if ch.isalnum() else "_" for ch in sc.name.lower()).strip("_")
    return os.path.join(STORE_DIR, f"{slug}__{sc.history:.1f}s.pkl")


def load(sc):
    """The saved history of this scenario, or None if there is none or it is out of date."""
    path = path_for(sc)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "rb") as f:            # a file this program wrote itself (data/cache/, never shared)
            saved = pickle.load(f)
    except Exception:                          # unreadable (e.g. interrupted write): computed again
        return None
    if saved.get("fingerprint") != fingerprint(sc):
        return None
    return saved["entry"]


def save(sc, entry):
    os.makedirs(STORE_DIR, exist_ok=True)
    path = path_for(sc)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        pickle.dump({"fingerprint": fingerprint(sc), "scenario": sc.name, "history": sc.history, "entry": entry}, f)
    os.replace(tmp, path)
