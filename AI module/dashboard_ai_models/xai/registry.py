"""One entry point per stage, used by the XAI helper processes (server/xai_workers.py).

    explain_fast(model, features, context) -> Explanation (stage "fast")
    explain_full(model, features, context, fast) -> Explanation (stage "full")
    info() -> model cards, PDP curves and artifact status, sent once to the browser

Explainers are created on first use and kept (each loads its model file once).
"""
import importlib
import time

from . import cards
from .agreement import agreement
from .arbitration import arbitration
from .base import ARTIFACTS_DIR, artifact, new_explanation

FACTORIES = {"Seizure": "xai.seizure:SeizureExplainer"}
_cache = {}


def get(model):
    if model not in FACTORIES:
        return None
    if model not in _cache:
        mod, cls = FACTORIES[model].split(":")
        _cache[model] = getattr(importlib.import_module(mod), cls)()
    return _cache[model]


def _placeholder(model, context):
    """Models whose explainer is not written yet: decision + arbitration only, said plainly."""
    e = new_explanation(model, context, "log-odds")
    e["arbitration"] = arbitration(context)
    e["counterfactual"] = {"status": "skipped", "text": "explainer for this model not built yet", "changes": []}
    e["rules"]["available"] = False
    e["narrative"] = {"headline": f"{model} alarm (score {context['result']['p']:.2f}).",
                      "text": f"{model} alarm. The explanation for this model is not built yet."}
    e["caveats"] = [{"id": "todo", "level": "main", "short": "explainer for this model not built yet.",
                     "text": "The 'Why this alert?' explainer for this model is not built yet."}]
    e["summary"]["main_caveat"] = e["caveats"][0]
    e["placeholder"] = True
    return e


def explain_fast(model, features, context):
    t0 = time.perf_counter()
    ex = get(model)
    e = _placeholder(model, context) if ex is None else ex.explain(features, context)
    e["timing_ms"]["fast_total"] = round(1000 * (time.perf_counter() - t0), 2)
    return e


def explain_full(model, features, context, fast):
    t0 = time.perf_counter()
    ex = get(model)
    if ex is None:
        e = dict(fast)
        e["stage"] = "full"
        e["agreement"] = agreement([], True, [], e["counterfactual"], [], "full")
    else:
        e = ex.complete(dict(fast), features, context)
    e["timing_ms"]["full_total"] = round(1000 * (time.perf_counter() - t0), 2)
    return e


def info():
    pdp = {}
    for key, feats in {"seizure": ["acc_std_m15"]}.items():
        curves = artifact(key, "pdp.json") or {}
        for f in feats:
            if f in curves:
                pdp[f"{key}/{f}"] = curves[f]
    built = {k: artifact(k, "reference.json") is not None for k in ("seizure", "seizure_type", "cardiac", "stroke")}
    return {"enabled": True, "models": {m: cards.card(m) for m in ("Seizure", "seizure_type", "Cardiac", "Stroke")},
            "pdp": pdp, "built": built, "artifacts_dir": ARTIFACTS_DIR, "explained": sorted(FACTORIES)}
