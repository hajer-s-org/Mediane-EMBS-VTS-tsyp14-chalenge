"""Shared pieces of the explanation layer.

Every model explainer has the same interface (see xai/registry.py):

    explain(features, context)               -> Explanation, stage "fast"
        SHAP, rule check, input range check, arbitration, caveats, plain-language text
    complete(explanation, features, context) -> Explanation, stage "full"
        adds the counterfactual and the method-agreement badge

`features` is the feature dict the detector computed for the window that fired the alarm.
The layer never looks at raw signals, so it works unchanged once GatewaySource reads real sensors.
`context` is a plain dict built by the car loop (server/car_loop.py, `_xai_context`).

An Explanation is a plain JSON-safe dict (it crosses a process boundary and the WebSocket);
`new_explanation` lists every key so the browser can rely on them.
"""
import json
import os
import time

import numpy as np

XAI_DIR = os.path.dirname(os.path.abspath(__file__))
ARTIFACTS_DIR = os.path.join(XAI_DIR, "artifacts")
NOT_BUILT = "not built yet; run build_global.py"
MODEL_NOT_PATIENT = "Explanations describe the model, not the patient."
WHAT_IF = "A what-if on the model, not medical advice."
RULE_PRECISION_NOTE = "Rule precision = agreement with the model, not clinical accuracy."
NOT_DRIVERS = ("The training data comes from clinics, home wrist recordings and ICU patients, "
               "not from drivers in a moving car.")


def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


GLOSSARY = _load_json(os.path.join(XAI_DIR, "feature_glossary.json"))
RULES = _load_json(os.path.join(XAI_DIR, "rules.json"))


# ----------------------------------------------------------------------------- artifacts (built offline)
def artifact(model, name):
    """A JSON artifact made by build_global.py, or None when it has not been built on this computer."""
    path = os.path.join(ARTIFACTS_DIR, model, name)
    return _load_json(path) if os.path.exists(path) else None


def artifact_array(model, name):
    path = os.path.join(ARTIFACTS_DIR, model, name)
    return np.load(path) if os.path.exists(path) else None


# ----------------------------------------------------------------------------- glossary
def gloss(model, feature):
    """Plain-language entry of a feature: label, unit, family, high / low wording, context."""
    e = GLOSSARY.get(model, {}).get(feature)
    return e if e else {"label": feature, "unit": "", "family": "other", "high": "", "low": ""}


def label(model, feature):
    return gloss(model, feature)["label"]


def fmt_value(v, unit=""):
    if v is None or not np.isfinite(v):
        return "missing"
    a = abs(v)
    d = 0 if a >= 100 or unit in ("bpm", "%") else 1 if a >= 10 else 2 if a >= 0.1 or a == 0 else 3
    return f"{v:.{d}f}{(' ' + unit) if unit else ''}"


# ----------------------------------------------------------------------------- strength words
# For log-odds explanations the summary tier uses words instead of numbers.
# Bands on |contribution| in log-odds (natural log): >= 1.0 strong, >= 0.3 moderate, otherwise slight.
# (1.0 log-odds multiplies the odds by e = 2.7; 0.3 multiplies them by 1.35.)
STRENGTH_BANDS = [(1.0, "strong"), (0.3, "moderate"), (0.0, "slight")]


def strength(contribution):
    a = abs(contribution)
    return next(word for lim, word in STRENGTH_BANDS if a >= lim)


# ----------------------------------------------------------------------------- data note
def data_note(model, sources, simulated=False):
    """Is the replayed data part of this model's training data? Shown on every explanation."""
    group = {"Cardiac": "ECG + PPG", "Seizure": "Accelerometer", "Stroke": "Face + voice"}[model]
    src = (sources or {}).get(group, "")
    s = src.lower()
    if simulated or "simulated" in s:
        return {"kind": "simulated", "text": "simulated signals",
                "detail": "This scenario uses simulated signals (real data missing): the explanation shows "
                          "how the model reacts, not how it behaves on real data."}
    if "gateway" in s:
        return {"kind": "live", "text": "live sensors", "detail": "Live sensor data from the gateway."}
    if model == "Seizure" and "osdb" in s:
        return {"kind": "training", "text": "demo on training data",
                "detail": "This OSDB recording was used to train the seizure model, so its explanation "
                          "will look cleaner than it would on new data."}
    if model == "Stroke" and "neuroface" in s:
        return {"kind": "training", "text": "demo on training data",
                "detail": "These NeuroFace clips were used to train the stroke model, so its explanation "
                          "will look cleaner than it would on new data."}
    if model == "Cardiac" and ("cinc" in s or "ptt" in s):
        return {"kind": "held-out", "text": "held-out data",
                "detail": "This recording comes from the held-out test split of the cardiac notebook "
                          "(never used for training)."}
    return {"kind": "unknown", "text": "data not used in training",
            "detail": f"{group}: {src}. Not part of this model's training data."}


# ----------------------------------------------------------------------------- the explanation dict
def new_explanation(model, context, units):
    r = context["result"]
    return {
        "type": "xai", "stage": "fast", "alert_id": context["alert_id"], "model": model,
        "t": context["t"], "scenario": context.get("scenario"),
        "data_note": data_note(model, context.get("sources"), context.get("simulated")),
        "decision": {"score": r["p"], "threshold": r["threshold"], "rule": r["rule"], "alarm": r["alarm"]},
        "trigger": None,             # which part of the alarm rule fired, with the scores
        "arbitration": None,         # which models were alarming, who won and why
        "shap": {"units": units, "base": None, "output": None, "contributions": [], "other_sum": 0.0,
                 "other_n": 0, "additivity_error": None},
        "family_shares": [],
        "rules": {"available": True, "items": [], "note": RULE_PRECISION_NOTE},
        "counterfactual": {"status": "pending", "note": WHAT_IF},
        "pdp": [],
        "fusion": None,              # stroke only
        "sub": None,                 # seizure type, under a seizure alert
        "range_flags": [],
        "agreement": {"status": "pending", "label": "pending", "detail": "waiting for the counterfactual"},
        "caveats": [],
        "narrative": {"headline": "", "text": ""},
        "summary": {"chips": [], "numbers": units == "probability", "main_caveat": None},
        "timing_ms": {},
        "notes": [MODEL_NOT_PATIENT],
    }


def contributions_table(model, names, values, phis, top=8):
    """Rows sorted by |contribution|: the top `top`, plus the sum of the others."""
    order = np.argsort(-np.abs(phis))
    rows = []
    for i in order[:top]:
        g = gloss(model, names[i])
        v = values[i]
        rows.append({"feature": names[i], "label": g["label"], "family": g.get("family", "other"),
                     "unit": g.get("unit", ""), "value": None if v is None or not np.isfinite(v) else float(v),
                     "contribution": float(phis[i]), "strength": strength(phis[i])})
    rest = order[top:]
    return rows, float(np.sum(phis[rest])) if len(rest) else 0.0, int(len(rest))


def family_shares(model, names, phis):
    """Share of the total |SHAP| per feature family, with the signed sum (towards emergency > 0)."""
    tot = float(np.sum(np.abs(phis))) or 1.0
    fam = {}
    for n, p in zip(names, phis):
        f = gloss(model, n).get("family", "other")
        a = fam.setdefault(f, {"family": f, "share": 0.0, "sum": 0.0, "n": 0})
        a["share"] += abs(p) / tot
        a["sum"] += float(p)
        a["n"] += 1
    return sorted(fam.values(), key=lambda a: -a["share"])


class Timer:
    """with Timer(expl, "shap"): ... -> expl["timing_ms"]["shap"] in ms."""

    def __init__(self, expl, key):
        self.expl, self.key = expl, key

    def __enter__(self):
        self.t0 = time.perf_counter()

    def __exit__(self, *exc):
        self.expl["timing_ms"][self.key] = round(1000 * (time.perf_counter() - self.t0), 2)
