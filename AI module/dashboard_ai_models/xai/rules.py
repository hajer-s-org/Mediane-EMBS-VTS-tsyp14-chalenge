"""Live matching of the study's Anchors rules (xai/rules.json) against one feature vector.

A rule "holds" when every condition is true. A condition on a missing value cannot be checked, so the
rule does not hold (and the condition says why). Precision / coverage come from rules.json (the study)
and from xai/artifacts/<model>/rules_check.json (our re-check with build_global.py), when built.
"""
import numpy as np

from .base import NOT_BUILT, RULES, artifact, gloss

OPS = {"<=": lambda a, b: a <= b, "<": lambda a, b: a < b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}


def rule_holds(rule, values):
    """values: feature -> value in the rule's space (raw or scaled). Returns (holds, conditions)."""
    conds, ok_all = [], True
    for c in rule["conditions"]:
        v = values.get(c["feature"])
        ok = v is not None and np.isfinite(v) and bool(OPS[c["op"]](float(v), c["value"]))
        conds.append({"feature": c["feature"], "op": c["op"], "value": c["value"],
                      "actual": None if v is None or not np.isfinite(v) else float(v), "ok": bool(ok)})
        ok_all = ok_all and bool(ok)
    return bool(ok_all), conds


def evaluate(model_key, values, scaled=None):
    """All rules of one model, matched or not, with study and re-check numbers.
    values: raw feature values; scaled: values after the model's own scaler (for rules with space 'scaled')."""
    check = artifact(model_key, "rules_check.json") or {}
    items = []
    for rule in RULES.get(model_key, []):
        holds, conds = rule_holds(rule, scaled if rule.get("space") == "scaled" and scaled is not None else values)
        items.append({"id": rule["id"], "text": rule["text"], "outcome": rule["outcome"],
                      "outcome_alarm": rule["outcome_alarm"], "holds": holds, "conditions": conds,
                      "features": [c["feature"] for c in rule["conditions"]],
                      "labels": [gloss(model_key, c["feature"])["label"] for c in rule["conditions"]],
                      "space": rule.get("space", "raw"), "study": rule.get("study", {}),
                      "recomputed": check.get(rule["id"]), "recomputed_note": None if check else NOT_BUILT,
                      "source": rule.get("source", ""), "mapping_note": rule.get("mapping_note")})
    return items
