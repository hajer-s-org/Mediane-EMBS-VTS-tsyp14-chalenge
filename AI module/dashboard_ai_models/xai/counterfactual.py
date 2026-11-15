"""Bounded counterfactual search for tree models ("what is the smallest change that flips this window?").

Same idea as the study's seizure notebook (section 4), with the dashboard's limits:
  * candidates : the top-k features by |SHAP| for this alert (missing values are never filled in)
  * values     : percentiles 1 .. 99 of the reference data (41 values), so every value tried was seen in training
  * cost       : |change| in reference standard deviations
  * greedy     : at each step take the cheapest single change that reaches the target; if none does, take the
                 change that moves the score most towards the target, then continue (at most `max_changes`)
  * pruning    : each kept change is first undone if it is not needed, then pulled back towards the original
                 value by bisection while the target still holds
  * budget     : stops after `budget_s` seconds and says so ("no flip found within budget")
It is a what-if on the model, not medical advice: features are correlated, so a combination of values may
not occur in reality.
"""
import time

import numpy as np

from .base import WHAT_IF, gloss


def greedy_tree(predict, x, names, model_key, candidates, grid, sd, target, max_changes=6, budget_s=1.5):
    """predict: (n, M) -> (n,) score. target: (score array) -> bool array (decision flipped)."""
    t0 = time.perf_counter()
    x0 = np.asarray(x, float)
    cur = x0.copy()
    changed, n_eval, reached, out_of_time = [], 0, False, False
    p0 = float(predict(x0[None])[0])
    toward_low = bool(target(np.array([-np.inf]))[0])          # does a lower score reach the target?
    for _ in range(max_changes):
        if time.perf_counter() - t0 > budget_s:
            out_of_time = True
            break
        cands, meta = [], []
        for j in candidates:
            if j in changed or not np.isfinite(cur[j]):
                continue
            for v in grid[names[j]]:
                c = cur.copy()
                c[j] = v
                cands.append(c)
                meta.append((j, float(v)))
        if not cands:
            break
        pr = np.asarray(predict(np.array(cands)), float)
        n_eval += len(cands)
        cost = np.array([abs(v - cur[j]) / (sd[names[j]] or 1.0) for j, v in meta])
        ok = target(pr)
        if ok.any():
            k = int(np.argmin(np.where(ok, cost, np.inf)))
            cur[meta[k][0]] = meta[k][1]
            changed.append(meta[k][0])
            reached = True
            break
        k = int(np.argmin(pr) if toward_low else np.argmax(pr))
        cur[meta[k][0]] = meta[k][1]
        changed.append(meta[k][0])

    if reached:                                                  # pruning: keep only what is needed
        for j in list(changed):
            t = cur.copy()
            t[j] = x0[j]
            n_eval += 1
            if target(predict(t[None]))[0]:
                cur = t
                changed.remove(j)
                continue
            a, b = x0[j], cur[j]
            for _ in range(12):
                m = (a + b) / 2
                t = cur.copy()
                t[j] = m
                n_eval += 1
                if target(predict(t[None]))[0]:
                    b = m
                else:
                    a = m
            cur[j] = b
    p1 = float(predict(cur[None])[0])
    found = bool(target(np.array([p1]))[0])
    changes = []
    for j in changed:
        g = gloss(model_key, names[j])
        changes.append({"feature": names[j], "label": g["label"], "unit": g.get("unit", ""),
                        "from": float(x0[j]), "to": float(cur[j]),
                        "delta_sd": float((cur[j] - x0[j]) / (sd[names[j]] or 1.0))})
    status = "found" if found else "not_found"
    text = None if found else (
        "no flip found within budget" + (" (time budget reached)" if out_of_time else f" (at most {max_changes} changes)"))
    return {"status": status, "changes": changes, "p_before": p0, "p_after": p1, "n_changes": len(changes),
            "n_evaluated": n_eval, "ms": round(1000 * (time.perf_counter() - t0), 1), "text": text,
            "note": WHAT_IF, "method": f"greedy over the top {len(candidates)} SHAP features, values = "
                                      f"reference percentiles 1-99, at most {max_changes} changes, "
                                      f"budget {budget_s:.1f} s"}
