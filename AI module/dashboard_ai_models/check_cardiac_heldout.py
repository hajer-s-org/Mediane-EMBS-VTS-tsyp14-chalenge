"""Cardiac detection time on EVERY held-out real emergency, not only the 4 demo records.

Held-out = never used to train the cardiac model or to choose anything (Hajer's notebook, section 5):
  * CinC 2015 test split: 20 % of the 627 alarms with a PPG, stratified by alarm type x label,
    random_state=42. Rebuilt here with the notebook's own rule; its real emergencies
    (asystole, extreme bradycardia, VT, VF) are evaluated (24 records).
  * VTaC v1.0 official test split: its real VT alarms that have a PPG.

Each record is played like the dashboard plays it after its monitoring history: the CardiacDetector of
the dashboard (same features, same model file, same hybrid rule: one window >= 0.5 or two in a row >= 0.06)
runs every 10 s on the last 60 s, from the start of the record (first window at 60 s) to its end.
The windows end on the record's 10-s grid (..., 290, 300, 310 s), the grid of the notebook's test.

Event start: both datasets put the ICU alarm at 300 s. CinC 2015 says the event started within the
10 s before the alarm (290-300 s); VTaC does not say (we use the same 290-300 s). So two numbers:
  "from 290 s" = from the earliest possible start (an upper bound of the real detection time),
  "from 300 s" = from the ICU monitor's alarm.
An alarm raised on a window ending at or before 290 s is an EARLIER alarm, "unverified": the minutes
before a real emergency are not annotated, and ICU patients often have arrhythmias before the alarm, so it
can be a real arrhythmia or a false alarm.

MAIN results: the unaligned grid. In a car the 10-s grid is not aligned with the event, so the grid is
moved by 0..9 s (10 phases) and every record is counted once per phase: median, share confirmed within
20 s of the event start, worst case. SECONDARY: the grid aligned with the alarm (windows end at 290, 300 s),
as in the notebook's test.

Run:  python check_cardiac_heldout.py                 downloads the test records once (about 120 MB), then
                                                      evaluates the 10 grid phases (a few minutes)
      python check_cardiac_heldout.py --aligned-only  the aligned grid only (10 times faster)
      python check_cardiac_heldout.py --from-csv      print the results saved by the last run again
      python check_cardiac_heldout.py --no-vtac       CinC only
The data goes to data/heldout/ (never committed).
"""
import argparse
import os
import sys
import time
import urllib.request
import warnings
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
FS = 250
ONSET_EARLIEST, ALARM = 290, 300
EVENTS = ["Asystole", "Bradycardia", "Ventricular_Tachycardia", "Ventricular_Flutter_Fib"]
CINC_URL = "https://physionet.org/files/challenge-2015/1.0.0/training"
VTAC_URL = "https://physionet.org/files/vtac/1.0"
HELD = os.path.join("data", "heldout")
CINC_DIR, VTAC_DIR = os.path.join(HELD, "cinc2015"), os.path.join(HELD, "vtac")


def download(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return True
    for k in range(5):
        try:
            urllib.request.urlretrieve(url, path + ".part")
            os.replace(path + ".part", path)
            return True
        except OSError:
            time.sleep(1 + 2 * k)
    return False


# ----------------------------------------------------------------------------- CinC 2015 test split
def cinc_test_events():
    """The notebook's frozen CinC test split, rebuilt from RECORDS, ALARMS and the headers."""
    import wfdb
    from sklearn.model_selection import train_test_split
    os.makedirs(CINC_DIR, exist_ok=True)
    for f in ("RECORDS", "ALARMS"):
        download(f"{CINC_URL}/{f}", os.path.join(CINC_DIR, f))
    recs = open(os.path.join(CINC_DIR, "RECORDS")).read().split()
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda r: download(f"{CINC_URL}/{r}.hea", os.path.join(CINC_DIR, f"{r}.hea")), recs))
    alarms = pd.read_csv(os.path.join(CINC_DIR, "ALARMS"), header=None, names=["record", "alarm", "label"])
    # same order and filter as features_cinc in the notebook: records with a PPG, in RECORDS order
    prim = pd.DataFrame({"record": [r for r in recs if "PLETH" in wfdb.rdheader(os.path.join(CINC_DIR, r)).sig_name]})
    prim = prim.merge(alarms, on="record", how="left")
    prim["strat"] = prim.alarm + "_" + prim.label.astype(str)
    _, test = train_test_split(prim.record, test_size=0.2, stratify=prim.strat, random_state=42)
    t = prim[prim.record.isin(set(test))]
    print(f"CinC 2015: {len(prim)} alarms with a PPG, {len(t)} in the test split "
          f"(the notebook: 627 and 126); demo records in it: "
          f"{', '.join(r for r in ['v255l', 'f563l', 'a446s', 'b455l'] if r in set(test))}")
    ev = t[(t.label == 1) & t.alarm.isin(EVENTS)]
    with ThreadPoolExecutor(6) as ex:
        ok = list(ex.map(lambda r: download(f"{CINC_URL}/{r}.mat", os.path.join(CINC_DIR, f"{r}.mat")), ev.record))
    return [("CinC", r, a, os.path.join(CINC_DIR, r)) for (r, a), good in zip(zip(ev.record, ev.alarm), ok) if good]


def load_cinc(path):
    import wfdb
    from pipeline.sources import lead_for_car
    r = wfdb.rdrecord(path)
    names, sig = list(r.sig_name), r.p_signal.astype(float)
    ecg, lead = lead_for_car(sig, names)
    return ecg, sig[:, names.index("PLETH")], lead


# ----------------------------------------------------------------------------- VTaC test split
def vtac_test_events():
    os.makedirs(os.path.join(VTAC_DIR, "hea"), exist_ok=True)
    os.makedirs(os.path.join(VTAC_DIR, "sig"), exist_ok=True)
    for f in ("RECORDS", "event_labels.csv", "benchmark_data_split.csv"):
        download(f"{VTAC_URL}/{f}", os.path.join(VTAC_DIR, f))
    meta = pd.read_csv(os.path.join(VTAC_DIR, "event_labels.csv")).merge(
        pd.read_csv(os.path.join(VTAC_DIR, "benchmark_data_split.csv")), on=["record", "event"])
    meta["label"] = (meta.decision.astype(str).str.lower() == "true").astype(int)
    paths = {os.path.basename(r): r for r in open(os.path.join(VTAC_DIR, "RECORDS")).read().split()}
    ev = meta[(meta.split == "test") & (meta.label == 1)].event.tolist()

    def fetch(e):
        hea = os.path.join(VTAC_DIR, "hea", f"{e}.hea")
        if not download(f"{VTAC_URL}/{paths[e]}.hea", hea):
            return None
        lines = [x for x in open(hea).read().splitlines() if x and not x.startswith("#")]
        nsig, n = int(lines[0].split()[1]), int(lines[0].split()[3])
        if "PLETH" not in [x.split()[-1] for x in lines[1:1 + nsig]]:
            return "no PPG"
        out = os.path.join(VTAC_DIR, "sig", f"{e}.npy")
        if not os.path.exists(out):                   # the whole record (6 min, format 16), one request
            for k in range(5):
                try:
                    data = urllib.request.urlopen(f"{VTAC_URL}/{paths[e]}.dat", timeout=120).read()
                    np.save(out, np.frombuffer(data[:n * nsig * 2], dtype="<i2").reshape(-1, nsig))
                    break
                except OSError:
                    time.sleep(1 + 2 * k)
        return out if os.path.exists(out) else None

    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(fetch, ev))
    print(f"VTaC: {len(ev)} real VT alarms in the test split, {sum(g == 'no PPG' for g in got)} without a PPG "
          f"(not usable), {sum(g is None for g in got)} failed downloads")
    return [("VTaC", e, "Ventricular_Tachycardia", os.path.join(VTAC_DIR, "hea", f"{e}.hea"))
            for e, g in zip(ev, got) if g not in (None, "no PPG")]


def load_vtac(hea):
    from pipeline.cardiac_features import load_vtac_window
    from pipeline.sources import lead_for_car
    e = os.path.splitext(os.path.basename(hea))[0]
    sig, names = load_vtac_window(hea, os.path.join(VTAC_DIR, "sig", f"{e}.npy"))
    ecg, lead = lead_for_car(sig, names)
    return ecg, sig[:, names.index("PLETH")], lead


# ----------------------------------------------------------------------------- one record
def run_record(item, phases):
    """Every window of the record for each grid phase -> list of result rows."""
    from pipeline.detectors import CardiacDetector
    source, rec, alarm_type, path = item
    ecg, ppg, lead = (load_cinc if source == "CinC" else load_vtac)(path)
    end = int(min(len(ecg), len(ppg)) // FS)
    rows = []
    for ph in phases:
        det = CardiacDetector()                        # fresh memory: the car starts monitoring at 0 s
        wins = []
        for e in range(60 + ph, end + 1, 10):
            r = det.step(ecg[(e - 60) * FS:e * FS], ppg[(e - 60) * FS:e * FS])
            wins.append((e, r["p"], r["alarm"]))
        thr = det.thr
        before = [e for e, _, a in wins if a and e <= ONSET_EARLIEST]
        after = [(e, p, a) for e, p, a in wins if e > ONSET_EARLIEST]
        over = next((e for e, p, _ in after if p >= thr), None)
        alarm = next((e for e, _, a in after if a), None)
        rows.append({"source": source, "record": rec, "type": alarm_type.replace("Ventricular_", "V").replace("_", " "),
                     "lead": lead, "end": end, "phase": ph, "first_over": over, "alarm_at": alarm,
                     "from_290": None if alarm is None else alarm - ONSET_EARLIEST,
                     "from_300": None if alarm is None else alarm - ALARM,
                     "confirm": None if alarm is None or over is None else alarm - over,
                     "alarm_before_event": before[0] if before else None,
                     "p_after": " ".join(f"{e}:{p:.2f}{'!' if a else ''}" for e, p, a in after)})
    return rows


def _init():
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    warnings.filterwarnings("ignore")


def summary(df, label):
    det = df[df.alarm_at.notna()]
    within = int((det.from_290 <= 20).sum())
    s = (f"   {label:28s} n={len(df):5d} | detected {100 * len(det) / len(df):5.1f} % | within 20 s of the event start "
         f"{100 * within / len(df):5.1f} %")
    if len(det):
        s += (f" | event start -> alarm: median {det.from_290.median():3.0f} s, worst {det.from_290.max():3.0f} s"
              f" (from the ICU alarm: median {det.from_300.median():3.0f}, worst {det.from_300.max():3.0f})"
              f" | confirmation median {det.confirm.median():.0f} s, worst {det.confirm.max():.0f} s")
    s += f" | earlier alarm (unverified) in {100 * df.alarm_before_event.notna().mean():.0f} %"
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aligned-only", action="store_true", help="only the grid aligned with the alarm (faster)")
    ap.add_argument("--phases", action="store_true", help=argparse.SUPPRESS)      # the default now (kept for old commands)
    ap.add_argument("--from-csv", action="store_true", help="print the results saved by the last run")
    ap.add_argument("--no-vtac", action="store_true", help="CinC test split only")
    args = ap.parse_args()
    out = os.path.join(HELD, "cardiac_heldout_results.csv")
    if args.from_csv:
        if not os.path.exists(out):
            sys.exit(f"No saved results ({out}): run python check_cardiac_heldout.py first.")
        df = pd.read_csv(out)
        if args.no_vtac:
            df = df[df.source == "CinC"]
    else:
        items = cinc_test_events() + ([] if args.no_vtac else vtac_test_events())
        phases = [0] if args.aligned_only else list(range(10))
        print(f"\nEvaluating {len(items)} real emergencies x {len(phases)} grid phase(s) ...")
        t0 = time.perf_counter()
        with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2), initializer=_init) as ex:
            rows = [r for rs in ex.map(run_record, items, [phases] * len(items)) for r in rs]
        df = pd.DataFrame(rows)
        print(f"done in {time.perf_counter() - t0:.0f} s")
        df.to_csv(out, index=False)

    al = df[df.phase == 0]
    groups = lambda d: [("all held-out", d), ("VTaC test (real VT)", d[d.source == "VTaC"]),      # noqa: E731
                        ("CinC test, all", d[d.source == "CinC"]),
                        ("CinC test, 330-s records", d[(d.source == "CinC") & (d.end > 300)]),
                        ("CinC test, 300-s records", d[(d.source == "CinC") & (d.end <= 300)])]
    print("\nRESULTS (signal seconds; event start = 290 s, the earliest possible onset; target on the slide: "
          "confirmed in 10-20 s)")
    if df.phase.nunique() > 1:
        print(f"\nMAIN: grid NOT aligned with the event (as in a car): the 10-s grid moved by 0..9 s, each record "
              f"counted {df.phase.nunique()} times")
        for label, d in groups(df):
            if len(d):
                print(summary(d, label))
    else:
        print("\n(MAIN results need the 10 grid phases: run without --aligned-only)")
    print("\nSECONDARY: grid aligned with the alarm (windows end at ..., 290, 300, 310 s), as in the notebook's test")
    for label, d in groups(al):
        if len(d):
            print(summary(d, label))

    print("\nPER RECORD (grid aligned with the alarm: windows end at ..., 290, 300, 310 s)")
    print(f"   {'record':16s} {'type':26s} {'end':>4s} {'1st over':>8s} {'alarm':>6s} {'from 290':>8s} {'from 300':>8s} "
          f"{'confirm':>7s} {'earlier (unverified)':>20s}   windows after 290 s (p, ! = emergency)")
    for r in al.sort_values(["source", "type", "record"]).itertuples():
        f = lambda v: "-" if v is None or pd.isna(v) else f"{v:.0f}"      # noqa: E731
        print(f"   {r.source + ' ' + r.record:16s} {r.type:26s} {r.end:4d} {f(r.first_over):>8s} "
              f"{('MISSED' if pd.isna(r.alarm_at) else f(r.alarm_at)):>6s} {f(r.from_290):>8s} {f(r.from_300):>8s} "
              f"{f(r.confirm):>7s} {('at ' + f(r.alarm_before_event) + ' s') if pd.notna(r.alarm_before_event) else 'no':>20s}   {r.p_after}")
    print(f"\nRows saved in {out}")
    print("within 20 s = share of ALL records (a missed event counts as not within). Earlier alarm (unverified) = an")
    print("alarm on a window ending at or before 290 s: not annotated, can be a real arrhythmia or a false alarm.")
    print("300-s CinC records end AT the alarm: only the window ending at 300 s sees the event, so the")
    print("'2 in a row' half of the rule cannot fire there (a missed event can still be a real miss).")


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.getcwd())
    from server.preflight import version_message, version_problems
    if version_problems():
        sys.exit("The models need the pinned library versions.\n" + version_message(version_problems()))
    main()
