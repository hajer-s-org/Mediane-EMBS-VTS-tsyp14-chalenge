"""Builds xai/artifacts/ on this computer: reference data for SHAP backgrounds, PDP curves, counterfactual
values, global importance and the re-check of the study's rules.

    python xai/build_global.py                 build every part whose data is present and not built yet
    python xai/build_global.py seizure --force rebuild one part

The artifacts are derived from datasets shared on request under their own terms (OSDB, NeuroFace,
CinC / VTaC), so xai/artifacts/ is in .gitignore and is NEVER committed. The dashboard starts without
them: SHAP then uses an approximate base, and the PDP / rule re-check parts say "not built yet".

Parts: seizure (OSDB), seizure_type (OSDB, rebuilt inputs). cardiac and stroke come next.
Each part also writes validation.json, used to fill xai/VALIDATION.md (study vs production model).
"""
import argparse
import datetime
import json
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
warnings.filterwarnings("ignore")

from pipeline import HOWTO  # noqa: E402
from pipeline import seizure_features as sf  # noqa: E402
from pipeline import sources as S  # noqa: E402
from pipeline.detectors import load_bundle  # noqa: E402
from pipeline.scenarios import DATA_DIR, OSDB_FILES  # noqa: E402
from xai.base import ARTIFACTS_DIR, RULES, gloss  # noqa: E402
from xai.counterfactual import greedy_tree  # noqa: E402
from xai.rules import rule_holds  # noqa: E402
from xai.shapley import exact_shapley, linear_logit  # noqa: E402

SEED = 0
PDP_POINTS, PDP_PCT = 30, (2, 98)         # 30 points from the 2nd to the 98th percentile
PCTS = [0.5, 1, 2, 10, 25, 50, 75, 90, 98, 99, 99.5]


def _out(part):
    d = os.path.join(ARTIFACTS_DIR, part)
    os.makedirs(d, exist_ok=True)
    return d


def _save(part, name, obj):
    with open(os.path.join(_out(part), name), "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)


def _built(part):
    return os.path.exists(os.path.join(ARTIFACTS_DIR, part, "reference.json"))


def _osdb_path():
    return next((os.path.join(DATA_DIR, f) for f in OSDB_FILES if os.path.exists(os.path.join(DATA_DIR, f))), None)


def _meta(**kw):
    return {"built": datetime.datetime.now().isoformat(timespec="seconds"), **kw}


# ----------------------------------------------------------------------------- seizure detection (Ghaya)
def osdb_block_table(events):
    """Every 5-s block of every OSDB event with the model's 8 features, like the study notebook
    (duplicates removed, sorted by event then time, causal features computed per event)."""
    b, _ = load_bundle("seizure")
    rows = []
    for ev in events:
        hist = []
        for t, acc, hr, ictal in S.osdb_blocks(ev):
            f = sf.accel_features(acc)
            f["hr"] = hr
            hist.append(f)
            full = sf.causal_features(hist[-120:])
            rows.append({"event": ev["id"], "user": ev["userId"], "t": t, "ictal": int(ictal),
                         **{c: full[c] for c in b["features"]}})
    return pd.DataFrame(rows).sort_values(["event", "t"], kind="stable").reset_index(drop=True)


def build_seizure(events):
    t0 = time.perf_counter()
    b, _ = load_bundle("seizure")
    m, F, thr = b["model"], list(b["features"]), float(b["threshold"])
    predict = lambda z: m.predict_proba(pd.DataFrame(z, columns=F))[:, 1]       # noqa: E731
    df = osdb_block_table(events)
    xe = df[df[F].notna().all(axis=1)].reset_index(drop=True)                    # the study's complete blocks
    X = xe[F].to_numpy(float)
    ye = xe["ictal"].to_numpy()
    proba = predict(X)
    dec = proba > thr
    print(f"   seizure: {len(df)} blocks, {len(xe)} with all 8 features ({df.event.nunique()} events, "
          f"{df.user.nunique()} patients)")

    # background (the study: Xe.sample(50, random_state=0)) -> SHAP base
    bg = xe[F].sample(50, random_state=SEED).to_numpy(float)
    base = float(predict(bg).mean())
    np.save(os.path.join(_out("seizure"), "background.npy"), bg)

    # reference percentiles (all blocks, per feature) + counterfactual grid and SD (complete blocks, as the study)
    pct = {f: {str(p): float(np.nanpercentile(df[f], p)) for p in PCTS} for f in F}
    rng = {f: [pct[f]["0.5"], pct[f]["99.5"]] for f in F}
    grid = {f: sorted(set(np.round(np.percentile(xe[f], np.linspace(1, 99, 41)), 6).tolist())) for f in F}
    sd = {f: float(xe[f].std()) for f in F}

    # PDP: 30 points from the 2nd to the 98th percentile, averaged over 3,000 reference blocks (seed 0)
    sub = xe[F].sample(min(3000, len(xe)), random_state=SEED).to_numpy(float)
    pdp = {}
    for j, f in enumerate(F):
        lo, hi = np.percentile(sub[:, j], PDP_PCT)
        xs = np.linspace(lo, hi, PDP_POINTS)
        ys = []
        for v in xs:
            z = sub.copy()
            z[:, j] = v
            ys.append(float(predict(z).mean()))
        pdp[f] = {"x": xs.tolist(), "y": ys, "n": len(sub), "threshold": thr, "units": "probability",
                  "grid": f"{PDP_POINTS} points, 2nd-98th percentile, mean over {len(sub)} blocks",
                  "label": gloss("seizure", f)["label"], "unit": gloss("seizure", f).get("unit", "")}

    # global SHAP: the study's 2 example blocks + 300 random blocks (seed 0)
    i_seiz = int(np.argmin(np.where(ye == 1, np.abs(proba - 0.9), 9)))
    i_non = int(np.argmin(np.where(ye == 0, np.abs(proba - 0.1), 9)))
    idx = [i_seiz, i_non] + list(np.random.RandomState(SEED).choice(len(xe), 300, replace=False))
    phis = np.array([exact_shapley(predict, X[i], bg)[0] for i in idx])
    mean_abs = dict(zip(F, np.abs(phis).mean(0).tolist()))
    fam = {}
    for f, v in mean_abs.items():
        fam[gloss("seizure", f)["family"]] = fam.get(gloss("seizure", f)["family"], 0.0) + v
    tot = sum(fam.values())
    global_shap = {"units": "probability", "base": base, "n": len(idx), "mean_abs": mean_abs,
                   "family_share": {k: v / tot for k, v in fam.items()},
                   "method": "exact Shapley, 50 background blocks; the study's 2 example blocks + 300 random blocks"}

    # rules: agreement with the production decision and coverage on the complete blocks
    check = {}
    for r in RULES["seizure"]:
        hold = np.array([rule_holds(r, dict(zip(F, row)))[0] for row in X])
        check[r["id"]] = {"coverage": float(hold.mean()),
                          "agreement": float((dec[hold] == r["outcome_alarm"]).mean()) if hold.any() else None,
                          "n": int(len(X)), "n_holds": int(hold.sum())}

    # counterfactual summary: 150 detected seizure blocks (seed 0), like the study
    det = np.where((ye == 1) & dec)[0]
    pick = np.random.RandomState(SEED).choice(det, 150, replace=False)
    order = list(range(len(F)))
    res = [greedy_tree(predict, X[i], F, "seizure", order, grid, sd, lambda pr: pr <= thr, max_changes=6,
                       budget_s=5.0) for i in pick]
    ok = [r for r in res if r["status"] == "found"]
    freq = {f: sum(any(c["feature"] == f for c in r["changes"]) for r in ok) / max(len(ok), 1) for f in F}
    cf = {"n": len(res), "found": len(ok), "share_changing": freq,
          "mean_changes": float(np.mean([r["n_changes"] for r in ok])) if ok else None,
          "median_ms": float(np.median([r["ms"] for r in res]))}

    _save("seizure", "pdp.json", pdp)
    _save("seizure", "global_shap.json", global_shap)
    _save("seizure", "rules_check.json", check)
    _save("seizure", "cf_summary.json", cf)
    _save("seizure", "validation.json", {
        "n_blocks": len(df), "n_complete": len(xe), "base": base,
        "pdp_acc_std_m15": {"low": pdp["acc_std_m15"]["y"][0], "high": pdp["acc_std_m15"]["y"][-1],
                            "x_low": pdp["acc_std_m15"]["x"][0], "x_high": pdp["acc_std_m15"]["x"][-1],
                            "crosses_thr_at": next((x for x, y in zip(pdp["acc_std_m15"]["x"], pdp["acc_std_m15"]["y"])
                                                    if y > thr), None)}})
    _save("seizure", "reference.json", _meta(
        features=F, n_blocks=len(df), n_complete=len(xe), percentiles=pct, range=rng, cf_grid=grid, sd=sd,
        base=base, source=os.path.basename(_osdb_path() or "")))
    print(f"   seizure: base {base:.3f}; global mean|SHAP| " +
          ", ".join(f"{f} {v:.3f}" for f, v in sorted(mean_abs.items(), key=lambda a: -a[1])) +
          f"; CF found {len(ok)}/{len(res)}; done in {time.perf_counter() - t0:.0f} s")


# ----------------------------------------------------------------------------- seizure type (Kenza)
def rebuilt_seizures(events):
    """One row of 51 rebuilt inputs per OSDB seizure (Tonic-Clonic, Other, Aura), with the dashboard's
    reconstruction (pipeline/seizure_features.py), + the raw 5-s blocks for the band-power check."""
    rows, labels, wins = [], [], []
    for ev in events:
        if ev.get("subType") not in ("Tonic-Clonic", "Other", "Aura"):
            continue
        blocks = [acc for t, acc, hr, ictal in S.osdb_blocks(ev) if ictal]
        kw = [sf.kenza_window_features(acc, hr) for t, acc, hr, ictal in S.osdb_blocks(ev) if ictal]
        if not kw:
            continue
        rows.append(sf.resume_crise(kw).iloc[0])
        labels.append(int(ev["subType"] == "Aura"))
        wins.append((ev["id"], blocks))
    return pd.DataFrame(rows).reset_index(drop=True), np.array(labels), wins


def band_power_check(wins, mu, sd):
    """The 3-8 Hz power shift: the six statistics of log(1 + band power) per seizure, rebuilt as now and with
    the two suspected causes (PSD normalised with fs = 25 Hz, or a mean instead of a sum over the band bins)."""
    fs = 25

    def band(x, how):
        x = np.asarray(x, float)
        x = x - x.mean()
        s = np.abs(np.fft.rfft(x)) ** 2 / len(x)
        f = np.fft.rfftfreq(len(x), 1 / fs)
        sel = (f >= 3) & (f < 8)
        return {"current (sum of |X|^2 / N)": s[sel].sum(), "PSD normalised with fs = 25 Hz": s[sel].sum() / fs,
                "mean over the band bins": s[sel].mean()}[how]
    hows = ["current (sum of |X|^2 / N)", "PSD normalised with fs = 25 Hz", "mean over the band bins"]
    stats = {"mean": np.mean, "std": lambda v: float(np.std(v, ddof=1)) if len(v) > 1 else 0.0, "min": np.min,
             "max": np.max, "median": np.median, "q10": lambda v: np.quantile(v, .1), "q90": lambda v: np.quantile(v, .9)}
    n_bins = int(((np.fft.rfftfreq(125, 1 / fs) >= 3) & (np.fft.rfftfreq(125, 1 / fs) < 8)).sum())
    out = {"n_band_bins": n_bins, "hypotheses": {}}
    for how in hows:
        per = {s: [] for s in stats}
        for _, blocks in wins:
            v = np.log1p([band(x, how) for x in blocks])
            for s, g in stats.items():
                per[s].append(g(v))
        out["hypotheses"][how] = {s: {"rebuilt_mean": float(np.mean(per[s])), "training_mean": mu[f"acc_puissance_3_8Hz_{s}"],
                                      "shift_log": float(np.mean(per[s]) - mu[f"acc_puissance_3_8Hz_{s}"]),
                                      "shift_sd": float((np.mean(per[s]) - mu[f"acc_puissance_3_8Hz_{s}"]) / sd[f"acc_puissance_3_8Hz_{s}"])}
                                  for s in stats}
    return out


def build_seizure_type(events):
    from sklearn.metrics import roc_auc_score
    t0 = time.perf_counter()
    tb, _ = load_bundle("seizure_type")
    pipe, F = tb["model"], list(tb["features"])
    st = pipe.named_steps
    imp, sc, sel, lr = st["imputation"], st["standardisation"], st["selection"], st["modele"]
    X, y, wins = rebuilt_seizures(events)
    X = X[F]
    mu, sdv = dict(zip(F, sc.mean_.tolist())), dict(zip(F, sc.scale_.tolist()))
    xi = pd.DataFrame(imp.transform(X), columns=F)
    gaps = {f: float((xi[f].mean() - mu[f]) / sdv[f]) for f in F}
    p = pipe.predict_proba(X)[:, 1]
    z = sc.transform(xi.to_numpy())
    zs = z[:, sel.support_]
    sel_names = [f for f, s in zip(F, sel.support_) if s]
    phis = np.array([linear_logit(lr.coef_[0], lr.intercept_[0], row)[0] for row in zs])
    r = RULES["seizure_type"][0]
    space = z if r.get("space") == "scaled" else X.to_numpy(float)
    hold = np.array([rule_holds(r, dict(zip(F, row)))[0] for row in space])
    hold_other = np.array([rule_holds(r, dict(zip(F, row)))[0] for row in (X.to_numpy(float) if r.get("space") == "scaled" else z)])
    pred_conv = p < 0.5
    diag = {"n_seizures": int(len(X)), "n_aura": int(y.sum()), "n_patients_note": "Kenza: 469 seizures, 63 Aura, 31 patients",
            "gap_sd": gaps, "median_abs_gap_sd": float(np.median(np.abs(list(gaps.values())))),
            "predicted_aura": int((p >= 0.5).sum()), "auc_in_sample": float(roc_auc_score(y, p)),
            "mean_logit": float(np.mean(np.log(p / (1 - p)))), "intercept": float(lr.intercept_[0]),
            "band_power": band_power_check(wins, mu, sdv)}
    check = {r["id"]: {"coverage": float(hold.mean()), "n": int(len(z)), "n_holds": int(hold.sum()),
                       "agreement": float(pred_conv[hold].mean()) if hold.any() else None,
                       "true_convulsive": float((y[hold] == 0).mean()) if hold.any() else None,
                       "space": r.get("space"), "coverage_in_other_space": float(hold_other.mean()),
                       "note": "on the dashboard's REBUILT inputs (not the real training table)"}}
    g = {"units": "log-odds of Aura", "base": float(lr.intercept_[0]), "n": int(len(zs)),
         "mean_abs": dict(zip(sel_names, np.abs(phis).mean(0).tolist())),
         "coef": dict(zip(sel_names, lr.coef_[0].tolist())),
         "method": "exact linear SHAP on the rebuilt OSDB seizures (affected by the 3-8 Hz known issue)"}
    _save("seizure_type", "diagnostics.json", diag)
    _save("seizure_type", "rules_check.json", check)
    _save("seizure_type", "global_shap.json", g)
    _save("seizure_type", "reference.json", _meta(n_seizures=int(len(X)), source=os.path.basename(_osdb_path() or "")))
    print(f"   seizure_type: {len(X)} rebuilt seizures ({int(y.sum())} Aura); predicted Aura {diag['predicted_aura']}; "
          f"T1 coverage {check['T1']['coverage']:.3f}; done in {time.perf_counter() - t0:.0f} s")


# ----------------------------------------------------------------------------- main
PARTS = {"seizure": build_seizure, "seizure_type": build_seizure_type}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("parts", nargs="*", default=list(PARTS), help=f"parts to build ({', '.join(PARTS)})")
    ap.add_argument("--force", action="store_true", help="rebuild even if already built")
    args = ap.parse_args(argv)
    todo = [p for p in args.parts if args.force or not _built(p)]
    for p in args.parts:
        if p not in todo:
            print(f"{p}: already built (use --force to rebuild)")
    if not todo:
        return
    path = _osdb_path()
    events = None
    if any(p in ("seizure", "seizure_type") for p in todo):
        if path is None:
            print(f"seizure parts: data/{OSDB_FILES[0]} is missing ({HOWTO}, step 4): skipped")
            todo = [p for p in todo if p not in ("seizure", "seizure_type")]
        else:
            print(f"Loading {os.path.basename(path)} ...")
            events = S.load_osdb(path)
    if not todo:
        print("Nothing built.")
        return
    for p in todo:
        print(f"Building {p} ...")
        PARTS[p](events)
    print(f"Artifacts in {ARTIFACTS_DIR} (not committed).")


if __name__ == "__main__":
    os.chdir(ROOT)
    main()
