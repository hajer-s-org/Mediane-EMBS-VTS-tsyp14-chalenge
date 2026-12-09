"""The scenarios: which real recordings make each simulated drive.

Rule used everywhere: inside ONE sensor stream, a scenario never joins recordings of two
different people. The models compare "now" with the last minute (cardiac: last 16 s vs the
44 s before; seizure: heart rate vs the personal baseline), so a join would itself look
like an event. Different sensors may come from different recordings.

    scenario                ECG + PPG (wheel)              accelerometer (seat)        face + voice
    Normal driving          healthy volunteer s3           same volunteer              healthy clips
    Cardiac: ...            CinC record, 0 s -> end        healthy volunteer s14       healthy clips
    Seizure: ...            healthy volunteer s7           OSDB event + its heart rate healthy clips
    Stroke                  healthy volunteer s10          same volunteer              healthy, then post-stroke clips

Start choice and monitoring history (event scenarios only):
  * "At the event" (default): 0:00 on screen is the annotated event start. "25 s before the event":
    0:00 is LEAD_IN = 25 s before it. Every scenario exists in both versions (Scenario.start).
  * everything the recordings hold BEFORE 0:00 is the "monitoring history": at load, the car loop feeds
    it to the models at full speed (same code, same models), like a car that has been watching the
    driver for a while. Every buffer and baseline is full at 0:00; the last SHOW_HISTORY = 30 s are drawn
    in grey on the left of the charts. The history is never counted in a detection time. An alarm raised
    during it is an "unverified alarm": ICU patients often have arrhythmias that nobody annotated before
    the ICU alarm, so it is reported, not counted as a false alarm (Normal driving is the false-alarm test).
  * ventricular fibrillation (f563l): the model already alarms at 280 s of the record, before the earliest
    possible onset (290 s). Its screen starts 30 s before the ICU monitor alarm (270 s of the record) in
    both start choices, and its result is given relative to that ICU alarm (Scenario.reference), not as a
    detection time.
  * times on screen: 0 = start of the visible part, negative = monitoring history.
Normal driving keeps its 240 s from the start of the recording, without history (the false-alarm test).

If the real data of a scenario is missing, the synthetic generator (synthetic.py) replaces
it and the scenario is marked SIMULATED.
"""
import json
import os
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from . import HOWTO
from . import sources as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
PHYSIONET_DIR = os.path.join(DATA_DIR, "physionet")
OSDB_FILES = ["osdb_3min_allSeizures.json.gz", "osdb_3min_allSeizures.json"]
CLIPS_DIR = os.path.join(DATA_DIR, "stroke_clips")
OSDB_CACHE = os.path.join(DATA_DIR, "cache", "osdb_selected_events.json")

# CinC 2015 records with a TRUE alarm, all from the held-out test split of Hajer's notebook
CINC_RECORDS = {"Cardiac: ventricular tachycardia": "v255l", "Cardiac: ventricular fibrillation": "f563l",
                "Cardiac: asystole": "a446s", "Cardiac: extreme bradycardia": "b455l"}
# Asystole: a446s. 2 of the 3 held-out asystole records (a142s, a604s) are missed by the model: they end at the
# ICU alarm (300 s), so the '2 windows in a row' rule never gets its second window. a446s also ends at 300 s and
# its last window is over 0.5, but the rule is already in alarm from 250 s (P 0.89 at 280 s, before the earliest
# onset): the scenario result is ALARM BEFORE EVENT. It also has earlier alarms in its history (unverified).
# CinC 2015: the ICU monitor alarm is at 300 s of every record and "the onset of the event must be within
# 10 seconds of the alarm (i.e., between 4:50 and 5:00 of the record)". The exact onset is not annotated:
# the event start used here is the EARLIEST possible one (290 s), so detection times are upper bounds.
CINC_ONSET, CINC_ALARM = 290, 300
# healthy volunteers held out from training (PTT_TEST in Hajer's notebook), sitting
PTT_RECORDS = {"normal": "s3_sit", "seizure": "s7_sit", "stroke": "s10_sit", "cardiac": "s14_sit"}
OSDB_TYPES = {"Seizure: tonic-clonic": "Tonic-Clonic", "Seizure: aura": "Aura"}
NORMAL_DURATION = 240       # s
STROKE_DURATION, STROKE_ONSET = 150, 60       # recording built: healthy clips until ~60 s, then post-stroke clips
# start choice: where 0:00 is on screen ("lead" = s of the visible replay before the annotated event start)
STARTS = {"event": {"label": "At the event", "lead": 0},
          "before": {"label": "25 s before the event", "lead": 25}}
DEFAULT_START = "event"
LEAD_IN = STARTS["before"]["lead"]
SHOW_HISTORY = 30           # s of the monitoring history drawn in grey left of 0:00 when Play is pressed
VF_NAME = "Cardiac: ventricular fibrillation"
VF_SCREEN_FROM = CINC_ALARM - 30              # 270 s of the record, in both start choices
TICK = 0.2
# the presentation (slide 23): time from the event start to the confirmed alarm
TARGETS = {"Cardiac": {"seconds": 20, "text": "10-20 s"}, "Seizure": {"seconds": 10, "text": "10 s"},
           "Stroke": {"seconds": 30, "text": "30 s"}}
ANNOTATION = {
    "Cardiac": "CinC 2015: the ICU monitor alarm is at 300 s of the record and the arrhythmia started within the "
               "10 s before it (290-300 s); the exact onset is not annotated. The event start shown is the earliest "
               "possible one (290 s), so the times measured from it are upper bounds (up to 10 s too long).",
    "Seizure": "OSDB seizureTimes (seizure start and end entered by a person, multiples of 10 s), applied to the "
               "5-s blocks: the event start is the start of the first 5-s block inside them. Precise to about 5-10 s.",
    "Stroke": "The replay switches from healthy to post-stroke NeuroFace clips here (people after a stroke: not a "
              "stroke onset filmed live). Precise to the clip start.",
}


@dataclass
class Scenario:
    name: str
    expected: str                       # Normal / Cardiac / Seizure / Stroke
    duration: float                     # s on screen (the visible part)
    event: tuple = None                 # (start, end) in s from the visible start, None = no event
    event_text: str = ""
    sources: dict = field(default_factory=dict)     # sensor group -> where the data comes from
    notes: list = field(default_factory=list)       # shown on screen
    simulated: bool = False
    make_source: Callable = None        # returns a fresh SensorSource for one playback (history + visible part)
    history: float = 0.0                # s of real data fed at full speed before the visible start
    annotation: str = ""                # where the event start comes from, and how precise it is
    marks: list = field(default_factory=list)       # other annotated times to show: [(t, label)]
    start: str = DEFAULT_START          # start choice (a key of STARTS)
    reference: tuple = None             # (t, label): the result is given relative to this time instead of the
                                        # event start (ventricular fibrillation: the ICU monitor alarm)
    live: bool = False                  # live data from the sensor gateway: no annotated event, no monitoring
                                        # history, one start choice (see live_scenario)

    @property
    def key(self):
        return (self.name, self.start)

    def info(self):
        return {"name": self.name, "expected": self.expected, "duration": self.duration,
                "event": list(self.event) if self.event else None, "event_text": self.event_text,
                "sources": self.sources, "notes": self.notes, "simulated": self.simulated,
                "history": self.history, "shown_history": min(self.history, SHOW_HISTORY),
                "annotation": self.annotation, "marks": [list(m) for m in self.marks],
                "target": TARGETS.get(self.expected), "start": self.start,
                "start_text": STARTS[self.start]["label"],
                "reference": list(self.reference) if self.reference else None, "live": self.live}


def live_scenario(duration=3600.0, **connection_settings):
    """Live data from the sensor gateway (pipeline/sources.py, GatewaySource). Nobody annotates when an event
    starts, and there is no recording before Play, so: no event start, no monitoring history (history = 0)
    and a single start choice. The page hides the Start choice, the "event starts" marker and the detection
    time, and shows each model warming up until its first full input (60 s of ECG + PPG, 5 s of movement,
    the first face + voice clip). Add it to build_scenarios() once GatewaySource.read() is written."""
    labels = {"ECG + PPG": "sensor gateway (live)", "Accelerometer": "sensor gateway (live)",
              "Face + voice": "sensor gateway (live)"}
    return Scenario("Live (sensor gateway)", "Normal", duration, None, "live data: no annotated event", labels,
                    ["Live data: no annotated event start and no monitoring history. Each model starts once its "
                     "first full input has arrived."],
                    False, lambda: S.GatewaySource(**connection_settings), live=True)


def _floor_tick(x):
    return round(int(x / TICK + 1e-6) * TICK, 1)


def _both_starts(make):
    """The scenario in each start choice: make(lead) builds it for one lead-in (s before the event start)."""
    out = []
    for key, s in STARTS.items():
        sc = make(s["lead"])
        sc.start = key
        out.append(sc)
    return out


def schedule(clips, start, until):
    """Clips back to back (cycling through the list) from `start` until `until` seconds."""
    out, t, i = [], start, 0
    while clips and t < until:
        c = clips[i % len(clips)]
        out.append((t, c))
        t += c["duration"] + 0.5                 # half a second between two recordings
        i += 1
    return out


# ----------------------------------------------------------------------------- data loading
def _ptt(key):
    path = os.path.join(PHYSIONET_DIR, "ptt", PTT_RECORDS[key])
    return S.load_ptt(path) if os.path.exists(path + ".dat") else None


def _osdb_events():
    """The two OSDB events used (one per type). Picked by a fixed rule, never by the model output:
    the first event of the type (file order) with >= 60 s before the seizure, a seizure of >= 20 s
    and a heart rate in >= 80 % of the blocks. Cached in data/cache/ after the first load."""
    path = next((os.path.join(DATA_DIR, f) for f in OSDB_FILES if os.path.exists(os.path.join(DATA_DIR, f))), None)
    if path is None:
        return {}, None
    if os.path.exists(OSDB_CACHE) and os.path.getmtime(OSDB_CACHE) > os.path.getmtime(path):
        with open(OSDB_CACHE, encoding="utf-8") as f:
            return json.load(f), os.path.basename(path)
    events = S.load_osdb(path)
    chosen = {}
    for name, subtype in OSDB_TYPES.items():
        cands = [e for e in events if (e.get("subType") or "") == subtype]
        for ev in cands:
            rows = S.osdb_blocks(ev)
            ictal = [i for i, r in enumerate(rows) if r[3]]
            if ictal and ictal[0] >= 12 and len(ictal) >= 4 and np.mean([np.isfinite(r[2]) for r in rows]) >= 0.8:
                chosen[name] = ev
                break
        else:
            chosen.update({name: ev for ev in cands[:1] if any(r[3] for r in S.osdb_blocks(ev))})
    os.makedirs(os.path.dirname(OSDB_CACHE), exist_ok=True)
    with open(OSDB_CACHE, "w", encoding="utf-8") as f:
        json.dump(chosen, f)
    return chosen, os.path.basename(path)


def _clips():
    healthy, stroke = [], []
    for npz, wav in S.find_clips(CLIPS_DIR) if os.path.isdir(CLIPS_DIR) else []:
        c = S.load_clip(npz, wav)
        (healthy if c["healthy"] else stroke).append(c)
    return healthy, stroke


def missing_data():
    """The optional data that is not on this computer, as (file or folder, what it unlocks, how to get it).
    The dashboard starts without it (those scenarios use simulated signals). See README.md, step 4."""
    out = []
    phys = [os.path.join("cinc2015", f"{r}.{e}") for r in CINC_RECORDS.values() for e in ("hea", "mat")]
    phys += [os.path.join("ptt", f"{r}.{e}") for r in PTT_RECORDS.values() for e in ("hea", "dat")]
    lost = [p for p in phys if not os.path.exists(os.path.join(PHYSIONET_DIR, p))]
    if lost:
        out.append((f"data/physionet/ ({len(lost)} of {len(phys)} PhysioNet files)",
                    "real ECG + PPG in every scenario", "python get_data.py"))
    if not any(os.path.exists(os.path.join(DATA_DIR, f)) for f in OSDB_FILES):
        out.append((f"data/{OSDB_FILES[0]}", "real movement in the 2 seizure scenarios, seizure XAI reference data",
                    "copy it from the team Drive"))
    names = [os.path.basename(p).upper() for p, _ in (S.find_clips(CLIPS_DIR) if os.path.isdir(CLIPS_DIR) else [])]
    if not any(n.startswith("N") for n in names) or all(n.startswith("N") for n in names):
        out.append(("data/stroke_clips/ (healthy N... + post-stroke OP... clips)",
                    "the stroke scenario and the face camera", "python make_clips.py, or copy the clips"))
    return out


def _names(clips):
    names = sorted({c["label"] for c in clips})
    return ", ".join(names[:3]) + (" ..." if len(names) > 3 else "")


def _clip_label(clips):
    return f"NeuroFace {_names(clips)}" if clips else "no clips in data/stroke_clips (camera off)"


def _player(ecg, ppg, acc, hr=None, clips=(), labels=None, duration=None):
    return lambda: S.RecordingPlayer(ecg, ppg, acc, hr, clips, labels, duration)


# ----------------------------------------------------------------------------- simulated fallback
def _simulated(name, syn_name, expected, onset, duration, note):
    """All sensors from synthetic.py (used only when the real data of a scenario is missing), in both start choices."""
    from .synthetic import SyntheticSensors
    syn = SyntheticSensors(syn_name, onset_s=onset, clip_every_s=20, seed=7)
    parts, clips = [], []
    for _ in range(int(np.ceil(duration / 5))):
        d = syn.read(5)
        parts.append(d)
        c = d["clip"]
        if c is not None:
            c.update(t_rel=c["t"] - c["t"][0], pts68=c["pts"], duration=float(c["t"][-1] - c["t"][0] + 1 / 15),
                     person="SYN", healthy=c["label"].endswith("0.0)"), voice="synthetic voice")
            clips.append((d["t_end"] - c["duration"], c))
    ecg = np.concatenate([d["ecg"] for d in parts])
    ppg = np.concatenate([d["ppg"] for d in parts])
    acc = np.concatenate([d["acc"] for d in parts]) * 1000           # g -> milli-g
    src = {k: "SIMULATED (synthetic.py)" for k in ["ECG + PPG", "Accelerometer", "Face + voice"]}

    def make(lead):
        hist = 0.0 if expected == "Normal" else _floor_tick(max(0.0, onset - lead))
        event = None if expected == "Normal" else (round(onset - hist, 2), round(duration - hist, 2))
        return Scenario(name, expected, _floor_tick(duration - hist), event,
                        f"simulated event at {onset - hist:.0f} s" if event else "no event: must stay Normal",
                        src, [note], True, _player(ecg, ppg, acc, None, clips, src, duration), history=hist,
                        annotation="Simulated signals: the event starts exactly where the generator starts it."
                        if event else "")
    return _both_starts(make)


# ----------------------------------------------------------------------------- the scenarios
def _cardiac(name, rec, c, motion, healthy, cam_normal, lead):
    """One CinC record (the whole record, 0 s -> end), with 0:00 on screen `lead` s before the earliest onset.
    Ventricular fibrillation: 0:00 at 270 s of the record whatever the choice, result relative to the ICU alarm."""
    total = _floor_tick(c["length"])
    vf = name == VF_NAME
    hist = VF_SCREEN_FROM if vf else CINC_ONSET - lead
    d = _floor_tick(total - hist)
    onset, alarm = CINC_ONSET - hist, CINC_ALARM - hist
    src = {"ECG + PPG": f"CinC 2015 {rec}, 0-{total:.0f} s ({c['lead']}, PLETH); on screen from {hist:.0f} s",
           "Accelerometer": f"PTT {PTT_RECORDS['cardiac']} (healthy volunteer, fingertip sensor, converted to milli-g)",
           "Face + voice": cam_normal}
    notes = [f"ICU patient, true {c['alarm_type'].replace('_', ' ')} alarm at 300 s of the record (here at "
             f"{alarm:.0f} s); the arrhythmia started within the 10 s before it ({onset:.0f}-{alarm:.0f} s here). "
             "Record from the held-out test split: never used to train the cardiac model.",
             f"Monitoring history: the first {hist:.0f} s of the record (same ICU patient) are fed to the models "
             "before 0:00. Alarms raised there are unverified: the minutes before an ICU alarm are not annotated, "
             "and ICU patients often have arrhythmias before it."]
    if vf:
        notes.append("Exception: the cardiac model already alarms at 280 s of this record, before the earliest "
                     "possible onset (290 s). The screen starts 30 s before the ICU monitor's alarm (270 s of the "
                     "record) in both start choices, and the result is given relative to that ICU alarm, not as a "
                     "detection time.")
    if name == "Cardiac: asystole":
        notes.append("Why this record: 2 of the 3 held-out asystole records are missed by the model, because they "
                     "end at the ICU alarm (300 s) and the '2 windows in a row' rule never gets its second window. "
                     "This one also ends at 300 s, and its last window is over 0.5. But the rule is already in alarm "
                     "from 250 s of the record (P 0.89 at 280 s, before the earliest possible onset at 290 s), so the "
                     "alarm is already on at 0:00: result ALARM BEFORE EVENT. It also had earlier alarms (70 s, "
                     "110-140 s, 210 s), all unverified.")
    if not c["lead"].startswith("lead I"):
        notes.append(f"ECG: {c['lead']}; the car will use lead I. The cardiac model was trained on every lead.")
    if total <= CINC_ALARM + 1:
        notes.append("The recording stops at the ICU alarm: only the window ending at the alarm sees the event, "
                     "so the '2 windows in a row' half of the rule cannot fire.")
    return Scenario(name, "Cardiac", d, (onset, d), f"arrhythmia starts {onset:.0f}-{alarm:.0f} s", src,
                    notes, False, _player(c["ecg"], c["ppg"], motion["acc"], None, schedule(healthy, 2, total),
                                          src, total),
                    history=hist, annotation=ANNOTATION["Cardiac"], marks=[(alarm, "ICU monitor alarm")],
                    reference=(alarm, "the ICU monitor's alarm") if vf else None)


def _seizure(name, o, osdb_file, p, healthy, cam_normal, lead):
    total = _floor_tick(len(o["acc"]) / S.FS_ACC)
    hist = max(0, o["seizure"][0] - lead)             # a multiple of 5 s: the 5-s blocks stay as in OSDB
    d = _floor_tick(total - hist)
    s0, s1 = o["seizure"][0] - hist, o["seizure"][1] - hist
    src = {"ECG + PPG": f"PTT {PTT_RECORDS['seizure']} (healthy volunteer, sitting)",
           "Accelerometer": f"{o['label']} from {osdb_file}, with its heart rate; on screen from {hist:.0f} s",
           "Face + voice": cam_normal}
    notes = [f"Seizure from {s0:.0f} to {s1:.0f} s (OSDB seizureTimes). The seizure "
             "detection model was trained on ALL OSDB events, this one included: demo, not a test.",
             f"Monitoring history: the first {hist:.0f} s of the OSDB event (before the seizure) are fed to the "
             "models before 0:00, so the 15-s features and the heart-rate baseline are as in the notebook.",
             "Heart rate for the seizure model: from the OSDB watch (the ECG/PPG shown are a healthy volunteer).",
             "Seizure type: the 7 values per block are a reconstruction (code_modeles_v2 not available)."]
    return Scenario(name, "Seizure", d, (s0, s1), f"seizure {s0:.0f}-{s1:.0f} s", src, notes, False,
                    _player(p["ecg"], p["ppg"], o["acc"], o["hr"], schedule(healthy, 2, total), src, total),
                    history=hist, annotation=ANNOTATION["Seizure"])


def _stroke(p, healthy, stroke_clips, lead):
    total = STROKE_DURATION
    first = schedule(healthy, 2, STROKE_ONSET)
    onset = first[-1][0] + first[-1][1]["duration"] + 0.5 if first else STROKE_ONSET
    cams = first + schedule(stroke_clips, onset, total)
    hist = _floor_tick(onset - lead)
    d, on = _floor_tick(total - hist), round(onset - hist, 2)
    src = {"ECG + PPG": f"PTT {PTT_RECORDS['stroke']} (healthy volunteer, sitting)",
           "Accelerometer": f"PTT {PTT_RECORDS['stroke']} (same volunteer, fingertip sensor, converted to milli-g)",
           "Face + voice": f"NeuroFace healthy {_names(healthy)}, then post-stroke {_names(stroke_clips)}"}
    notes = [f"Healthy clips first, post-stroke clips from {on:.0f} s. The stroke model answers at the end of each "
             "clip (it uses the whole clip, as in training), so the first answer on a post-stroke clip comes one "
             "clip length after the switch.",
             f"Monitoring history: {hist:.0f} s of healthy clips and volunteer signals are fed to the models before 0:00.",
             "The stroke model was trained on all NeuroFace people, these included: demo, not a test."]
    return Scenario("Stroke", "Stroke", d, (on, d), f"post-stroke clips from {on:.0f} s", src, notes,
                    False, _player(p["ecg"], p["ppg"], p["acc"], None, cams, src, total),
                    history=hist, annotation=ANNOTATION["Stroke"])


def build_scenarios(log=print):
    """Loads every recording once and returns the scenarios, each in both start choices (STARTS), in this order:
    [A at the event, A 25 s before, B at the event, B 25 s before, ...]. Look one up by Scenario.key."""
    healthy, stroke_clips = _clips()
    cam_normal = _clip_label(healthy)
    log(f"face + voice clips: {len(healthy)} healthy, {len(stroke_clips)} post-stroke")
    out = []

    # --- normal driving (no event: the start choice changes nothing)
    p = _ptt("normal")
    if p is not None:
        d = NORMAL_DURATION
        src = {"ECG + PPG": f"PTT {PTT_RECORDS['normal']} (healthy volunteer, sitting)",
               "Accelerometer": f"PTT {PTT_RECORDS['normal']} (same volunteer, fingertip sensor, converted to milli-g)",
               "Face + voice": cam_normal}
        out += _both_starts(lambda lead: Scenario(
            "Normal driving", "Normal", d, None, "no event: must stay Normal", src,
            ["Healthy volunteer held out from the cardiac model's training. Sitting, not driving.",
             "No event and no monitoring history: 4 minutes from the start of the recording, the same in both "
             "start choices. This is the false-alarm test."],
            False, _player(p["ecg"], p["ppg"], p["acc"], None, schedule(healthy, 2, d), src, d)))
    else:
        out += _simulated("Normal driving", "Normal driving", "Normal", 10 ** 6, NORMAL_DURATION,
                          f"Run python get_data.py to use real recordings ({HOWTO}, step 4).")

    # --- cardiac
    motion = _ptt("cardiac")
    for name, rec in CINC_RECORDS.items():
        path = os.path.join(PHYSIONET_DIR, "cinc2015", rec)
        if not os.path.exists(path + ".mat") or motion is None:
            syn = {"ventricular tachycardia": "Cardiac: ventricular tachycardia (VT)",
                   "ventricular fibrillation": "Cardiac: ventricular fibrillation (VF)",
                   "asystole": "Cardiac: asystole", "extreme bradycardia": "Cardiac: extreme bradycardia"}[name.split(": ")[1]]
            out += _simulated(name, syn, "Cardiac", 120, 150,
                              f"Run python get_data.py to use real recordings ({HOWTO}, step 4).")
            continue
        c = S.load_cinc(path, 0)                          # the whole record: 0 s -> end
        out += _both_starts(lambda lead: _cardiac(name, rec, c, motion, healthy, cam_normal, lead))

    # --- seizure
    events, osdb_file = _osdb_events()
    p = _ptt("seizure")
    for name, subtype in OSDB_TYPES.items():
        ev = events.get(name)
        if ev is None or p is None:
            out += _simulated(name, name, "Seizure", 60, 180,
                              f"No OSDB file in data/ (osdb_3min_allSeizures.json.gz): simulated movement ({HOWTO}, step 4).")
            continue
        o = S.osdb_stream(ev)
        out += _both_starts(lambda lead: _seizure(name, o, osdb_file, p, healthy, cam_normal, lead))

    # --- stroke
    p = _ptt("stroke")
    if p is None or not healthy or not stroke_clips:
        out += _simulated("Stroke", "Stroke: facial droop + slurred speech", "Stroke", STROKE_ONSET, STROKE_DURATION,
                          f"No healthy + post-stroke clips in data/stroke_clips: simulated face and voice ({HOWTO}, step 4).")
    else:
        out += _both_starts(lambda lead: _stroke(p, healthy, stroke_clips, lead))
    return out
