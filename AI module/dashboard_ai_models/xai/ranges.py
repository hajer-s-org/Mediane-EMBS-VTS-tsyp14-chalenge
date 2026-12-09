"""Input range check: flags inputs far outside what the model saw in training.

* logistic models : |z| > 3, with the mean and SD stored in the model's own StandardScaler
* tree models     : outside the 0.5th - 99.5th percentiles of the reference data (built by build_global.py)

A flagged input lowers the agreement badge to "read with caution". This matters most once
GatewaySource feeds real car sensors (a different sensor or unit would show up here first).
"""
import numpy as np

from .base import fmt_value, gloss

Z_LIMIT = 3.0
PCT_LO, PCT_HI = 0.5, 99.5


def zscore_flags(model_key, names, raw, z, limit=Z_LIMIT):
    out = []
    for n, v, zz in zip(names, raw, z):
        if zz is None or not np.isfinite(zz) or abs(zz) <= limit:
            continue
        g = gloss(model_key, n)
        out.append({"feature": n, "label": g["label"], "value": None if not np.isfinite(v) else float(v),
                    "z": float(zz), "direction": "above" if zz > 0 else "below",
                    "text": f"{g['label']} = {fmt_value(v, g.get('unit', ''))} is {abs(zz):.1f} training SDs "
                            f"{'above' if zz > 0 else 'below'} the training mean"})
    return out


def percentile_flags(model_key, values, bounds, source):
    """values: feature -> value. bounds: feature -> [lo, hi] (0.5th, 99.5th percentiles)."""
    out = []
    for n, (lo, hi) in bounds.items():
        v = values.get(n)
        if v is None or not np.isfinite(v) or lo <= v <= hi:
            continue
        g = gloss(model_key, n)
        unit = g.get("unit", "")
        side = "above" if v > hi else "below"
        out.append({"feature": n, "label": g["label"], "value": float(v), "low": lo, "high": hi, "direction": side,
                    "text": f"{g['label']} = {fmt_value(v, unit)} is {side} the {source} range "
                            f"[{fmt_value(lo, unit)}, {fmt_value(hi, unit)}]"})
    return out
