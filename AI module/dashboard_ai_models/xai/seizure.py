"""Explainers for the seizure models.

SeizureExplainer      Ghaya's HistGradientBoosting (8 features, one 5-s block). SHAP = exact interventional
                      Shapley values on the probability scale (256 coalitions) against the study's 50
                      background blocks, like `shap.Explainer(..., algorithm="exact")` in seizure_xai_GHAYA.
SeizureTypeExplainer  Kenza's logistic regression (convulsive vs Aura), shown as a sub-panel. SHAP = exact
                      closed form in logit units after the pipeline's own impute -> scale -> select steps.
"""
import numpy as np
import pandas as pd

from pipeline.detectors import load_bundle

from . import narrative as N
from .agreement import agreement
from .arbitration import arbitration
from .base import (NOT_BUILT, WHAT_IF, Timer, artifact, artifact_array, contributions_table, family_shares,
                   gloss, new_explanation)
from .counterfactual import greedy_tree
from .ranges import percentile_flags, zscore_flags
from .rules import evaluate
from .shapley import exact_shapley, linear_logit, sigmoid

KEY = "seizure"
PDP_FEATURES = ["acc_std_m15"]
# "movement only" caveat (documented in README.md): movement-intensity features give at least 80 % of the
# positive push AND the heart-rate features add at most +0.01 (or there is no heart rate).
MOVEMENT_ONLY_SHARE = 0.80
HR_SUPPORT_MIN = 0.01
CF_TOP_K, CF_MAX_CHANGES, CF_BUDGET_S = 8, 6, 1.5


def _vec(features, names):
    out = []
    for n in names:
        v = features.get(n)
        out.append(np.nan if v is None else float(v))
    return np.array(out, float)


class SeizureExplainer:
    model = "Seizure"

    def __init__(self):
        b, self.file = load_bundle("seizure")
        self.m, self.names = b["model"], list(b["features"])
        self.thr, self.n_consec = float(b["threshold"]), int(b["n_consec"])
        self.ref = artifact(KEY, "reference.json")
        self.pdp = artifact(KEY, "pdp.json")
        bins = self.m._bin_mapper.bin_thresholds_          # the model's own training quantiles (fallback only)
        bg = artifact_array(KEY, "background.npy")
        if bg is None:
            self.bg = np.array([[t[len(t) // 2] for t in bins]])
            self.bg_note = ("approximate base: reference data " + NOT_BUILT +
                            " (single median row taken from the model's own bins)")
        else:
            self.bg = bg
            self.bg_note = f"exact, against {len(bg)} reference blocks (the study's background)"
        if self.ref:
            self.bounds = {f: self.ref["range"][f] for f in self.names}
            self.bounds_src = "training (0.5th-99.5th percentile)"
        else:
            self.bounds = {f: [float(t[0]), float(t[-1])] for f, t in zip(self.names, bins)}
            self.bounds_src = "approximate training (model bins)"
        self.type = SeizureTypeExplainer()

    def predict(self, z):
        return self.m.predict_proba(pd.DataFrame(z, columns=self.names))[:, 1]

    # ------------------------------------------------------------------ fast stage
    def explain(self, features, context):
        e = new_explanation(self.model, context, "probability")
        x = _vec(features, self.names)
        with Timer(e, "shap"):
            phi, base, out = exact_shapley(self.predict, x, self.bg)
        rows, other, n_other = contributions_table(KEY, self.names, x, phi, top=8)
        p_prod = float(context["result"]["p"])
        e["shap"].update(base=base, output=out, contributions=rows, other_sum=other, other_n=n_other,
                         additivity_error=abs(base + float(phi.sum()) - out), production_score=p_prod,
                         consistency_error=abs(out - p_prod), background=self.bg_note,
                         units_text="probability points of 'seizure'")
        e["family_shares"] = family_shares(KEY, self.names, phi)
        e["trigger"] = self._trigger(context)
        e["arbitration"] = arbitration(context)
        values = dict(zip(self.names, x))
        with Timer(e, "rules"):
            e["rules"]["items"] = evaluate(KEY, values)
        e["range_flags"] = percentile_flags(KEY, values, self.bounds, self.bounds_src)
        e["pdp"] = [self._pdp_mark(f, values[f]) for f in PDP_FEATURES]
        e["caveats"] = self._caveats(e, phi, x)
        e["summary"]["main_caveat"] = next((c for c in e["caveats"] if c["level"] == "main"), None)
        e["summary"]["chips"] = N.chips(KEY, rows, numbers=True)
        head, text = N.seizure_text(e, self.ref["percentiles"] if self.ref else None)
        e["narrative"] = {"headline": head, "text": text}
        tf = context["result"]["extra"].get("type_features")
        if tf:
            with Timer(e, "seizure_type"):
                e["sub"] = self.type.explain(tf, context)
        e["_phi"] = phi.tolist()                        # for the full stage; never sent to the browser
        return e

    def _trigger(self, context):
        hist = [tuple(h) for h in context["history"]]
        t, p = hist[-1][0], hist[-1][1]
        run = 0
        for h in reversed(hist):
            if h[1] <= self.thr:
                break
            run += 1
        prev = hist[-2] if len(hist) > 1 else None
        rule = f"seizure if P > {self.thr:.2f} on {self.n_consec} consecutive 5-s blocks"
        if prev is not None and run == self.n_consec:
            short = f"the score stayed above {self.thr:.2f} for {run} blocks ({prev[1]:.2f}, then {p:.2f})"
        else:
            short = f"the score has been above {self.thr:.2f} for {run} blocks (this block {p:.2f})"
        text = (f"{rule}. This block ({N.fmt_time(t)}) scored {p:.2f}"
                + (f"; the previous block ({N.fmt_time(prev[0])}) scored {prev[1]:.2f}" if prev else "") + ".")
        return {"part": f"{self.n_consec} consecutive blocks > {self.thr:.2f}", "rule": rule, "short": short,
                "text": text, "current": {"t": t, "p": p},
                "previous": {"t": prev[0], "p": prev[1]} if prev else None, "run": run}

    def _pdp_mark(self, f, v):
        g = gloss(KEY, f)
        mark = {"feature": f, "label": g["label"], "unit": g.get("unit", ""), "current_value": None if not np.isfinite(v) else float(v),
                "curve": f"{KEY}/{f}", "threshold": self.thr, "units": "probability"}
        if not self.pdp or f not in self.pdp:
            return {**mark, "available": False, "note": NOT_BUILT}
        c = self.pdp[f]
        inside = np.isfinite(v) and c["x"][0] <= v <= c["x"][-1]
        return {**mark, "available": True, "inside_grid": bool(inside),
                "y_at_current": float(np.interp(v, c["x"], c["y"])) if np.isfinite(v) else None}

    def _caveats(self, e, phi, x):
        fam = [gloss(KEY, f)["family"] for f in self.names]
        pos = float(np.clip(phi, 0, None).sum())
        mi_pos = float(sum(max(p, 0.0) for p, f in zip(phi, fam) if f == "movement intensity"))
        hr_idx = [j for j, f in enumerate(fam) if f == "heart rate"]
        hr_sum = float(sum(phi[j] for j in hr_idx))
        hr_missing = all(not np.isfinite(x[j]) for j in hr_idx)
        out = []
        if e["range_flags"]:
            out.append({"id": "range", "level": "main",
                        "short": f"{len(e['range_flags'])} input(s) outside the training range.",
                        "text": "Inputs outside the training range: " + "; ".join(f["text"] for f in e["range_flags"])
                                + ". The model was never trained on such values."})
        if pos > 0 and mi_pos >= MOVEMENT_ONLY_SHARE * pos and (hr_sum <= HR_SUPPORT_MIN or hr_missing):
            out.append({"id": "movement_only", "level": "main",
                        "short": "this alarm rests almost only on movement intensity, and the heart rate does not support it.",
                        "text": (f"Movement-intensity features give {100 * mi_pos / pos:.0f}% of the push towards 'seizure' and "
                                 + ("there is no heart rate" if hr_missing else f"the heart rate adds only {hr_sum:+.2f}")
                                 + ". Strong movement that is not a seizure (rough road, steering) could look the same; "
                                   "this has not been tested yet.")})
        out.append({"id": "movement_detector", "level": "main",
                    "short": "this model mainly reacts to movement intensity.",
                    "text": "In the study, movement intensity carried about 68% of the model's influence (heart rate 18%, "
                            "rhythm 13%): it behaves mainly like a movement-intensity detector."})
        dn = e["data_note"]
        if dn["kind"] in ("training", "simulated"):
            out.append({"id": "data", "level": "info", "short": dn["text"], "text": dn["detail"]})
        out.append({"id": "wrist", "level": "info", "short": "trained on wrist-watch data",
                    "text": "Trained on Open Seizure Database wrist-watch recordings, not on a seat sensor: the dashboard "
                            "keeps the car's sensor names, but the training data comes from a wrist."})
        return out

    # ------------------------------------------------------------------ full stage
    def complete(self, e, features, context):
        x = _vec(features, self.names)
        phi = np.array(e.pop("_phi", [0.0] * len(self.names)))
        if not self.ref:
            cf = {"status": "skipped", "text": "reference data " + NOT_BUILT, "note": WHAT_IF, "changes": []}
        else:
            order = [int(j) for j in np.argsort(-np.abs(phi))[:CF_TOP_K]]
            above = float(context["result"]["p"]) > self.thr
            target = (lambda pr: pr <= self.thr) if above else (lambda pr: pr > self.thr)
            cf = greedy_tree(self.predict, x, self.names, KEY, order, self.ref["cf_grid"], self.ref["sd"], target,
                             max_changes=CF_MAX_CHANGES, budget_s=CF_BUDGET_S)
            cf["target"] = f"this block's score {'at or below' if above else 'above'} {self.thr:.2f}"
        e["counterfactual"] = cf
        e["stage"] = "full"
        e["timing_ms"]["counterfactual"] = cf.get("ms")
        top3 = [r["feature"] for r in e["shap"]["contributions"][:3]]
        e["agreement"] = agreement(top3, True, e["rules"]["items"], cf, e["range_flags"], "full")
        return e


# ----------------------------------------------------------------------------- seizure type (Kenza)
TYPE_KEY = "seizure_type"
TYPE_ALWAYS = [
    {"id": "not_verified", "level": "main", "short": "inputs rebuilt by hand and not verified.",
     "text": "The 51 inputs are rebuilt from the 5-s blocks by the dashboard: the script that made the training "
             "values (code_modeles_v2) is not available, so they are not verified."},
    {"id": "known_issue", "level": "main", "short": "3-8 Hz power inputs about 28x too large (known issue).",
     "text": "Known issue: the six rebuilt '3-8 Hz movement power' inputs (mean, min, max, median, 10th and 90th "
             "percentiles) are about 28 times larger than in training (+3.3 log units, about 2 training SDs). "
             "This pushes the result away from 'Aura'. See xai/KNOWN_ISSUES.md; not fixed on this branch."},
    {"id": "modest", "level": "info", "short": "modest model",
     "text": "Modest model: AUC 0.633 in the study's run (0.713 in the official nested validation), trained on only "
             "63 Aura seizures out of 469."},
    {"id": "correlated", "level": "info", "short": "read mean and median power together",
     "text": "Mean and median power features are strongly correlated and the model gives some of them opposite "
             "weights: read them together, not one by one."},
]


class SeizureTypeExplainer:
    model = "seizure_type"

    def __init__(self):
        tb, self.file = load_bundle("seizure_type")
        self.pipe, self.names = tb["model"], list(tb["features"])
        self.classes = list(tb.get("classes", ["convulsive", "Aura"]))
        st = self.pipe.named_steps
        self.imp, self.sc, self.sel, self.lr = st["imputation"], st["standardisation"], st["selection"], st["modele"]
        self.support = np.asarray(self.sel.support_, bool)
        self.sel_names = [n for n, s in zip(self.names, self.support) if s]

    def explain(self, type_features, context=None):
        x = _vec(type_features, self.names)
        df = pd.DataFrame([x], columns=self.names)
        z_all = self.sc.transform(self.imp.transform(df))[0]          # the scaler was fitted on arrays (inside the Pipeline)
        zs = z_all[self.support]
        phi, base, out = linear_logit(self.lr.coef_[0], self.lr.intercept_[0], zs)
        p_model = float(self.pipe.predict_proba(df)[0, 1])
        xs = x[self.support]
        rows, other, n_other = contributions_table(TYPE_KEY, self.sel_names, xs, phi, top=8)
        for r in rows:
            r["imputed"] = r["value"] is None
        k = int(p_model >= 0.5)
        flags = zscore_flags(TYPE_KEY, self.sel_names, xs, zs)
        caveats = [dict(c) for c in TYPE_ALWAYS]
        if flags:
            caveats.insert(0, {"id": "range", "level": "main", "short": f"{len(flags)} input(s) far outside the training range (|z| > 3).",
                               "text": "Inputs far outside the training range: " + "; ".join(f["text"] for f in flags) + "."})
        missing = [n for n, v in zip(self.sel_names, xs) if not np.isfinite(v)]
        if missing:
            caveats.append({"id": "imputed", "level": "info", "short": f"{len(missing)} missing input(s) filled with the training median",
                            "text": "Missing inputs replaced by the training median (the model's own imputer): " + ", ".join(missing) + "."})
        fams = family_shares(TYPE_KEY, self.sel_names, phi)
        top = rows[0] if rows else None
        text = (f"Type: {self.classes[k]} (P(Aura) = {100 * p_model:.1f}%)."
                + (f" Strongest push: {top['label'][0].lower() + top['label'][1:]} ({top['strength']}, towards "
                   f"{'Aura' if top['contribution'] > 0 else 'convulsive'})." if top else "")
                + " Inputs rebuilt by hand and not verified.")
        return {"model": TYPE_KEY, "type": self.classes[k], "p_aura": p_model, "classes": self.classes,
                "units": "log-odds of Aura (logit)", "base": base, "output": out, "contributions": rows,
                "other_sum": other, "other_n": n_other, "families": fams,
                "additivity_error": abs(base + float(phi.sum()) - out),
                "consistency_error": abs(float(sigmoid(out)) - p_model),
                "n_inputs": len(self.names), "n_used": int(self.support.sum()),
                "rules": evaluate(TYPE_KEY, dict(zip(self.names, x)), scaled=dict(zip(self.names, z_all))),
                "range_flags": flags,
                "caveats": caveats, "imputed": missing, "narrative": text,
                "positive_means": "towards Aura", "negative_means": "towards convulsive"}
