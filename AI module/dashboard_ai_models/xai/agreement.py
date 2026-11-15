"""Method-agreement badge: do SHAP, the matched rules and the counterfactual point at the same features?

Definition (simple on purpose, documented in README.md):
  * SHAP top 3 = the 3 features with the largest |SHAP| for this alert.
  * Only methods that produced a result count: a rule that holds, a counterfactual that was found.
    Missing evidence is NOT disagreement.
  * "disagree"         : a rule that holds predicts the opposite decision, or no available method shares a
                         feature with the SHAP top 3
  * "agree"            : every available method shares at least one feature with the SHAP top 3
  * "partial"          : some do, some do not
  * "limited evidence" : only SHAP is available (no rule holds, counterfactual skipped or not found)
  * "pending"          : the counterfactual (full stage) has not arrived yet
Then, if any input is outside the training range, the badge is lowered to "read with caution"
(unless it already says "disagree").
"""

LABELS = {"pending": "pending", "limited": "limited evidence", "agree": "methods agree",
          "partial": "partial agreement", "disagree": "methods disagree, read with caution",
          "caution": "read with caution"}


def agreement(top3, decision_alarm, rules, counterfactual, range_flags, stage):
    if stage == "fast" and counterfactual.get("status") == "pending":
        return {"status": "pending", "label": LABELS["pending"], "detail": "waiting for the counterfactual",
                "methods": []}
    top = set(top3)
    held = [r for r in rules if r["holds"]]
    opposite = [r for r in held if r["outcome_alarm"] != decision_alarm]
    methods = []
    same = [r for r in held if r["outcome_alarm"] == decision_alarm]
    if same:
        feats = set().union(*(set(r["features"]) for r in same))
        methods.append({"method": "rule " + ", ".join(r["id"] for r in same), "features": sorted(feats),
                        "overlap": sorted(feats & top)})
    if counterfactual.get("status") == "found":
        feats = {c["feature"] for c in counterfactual.get("changes", [])}
        methods.append({"method": "counterfactual", "features": sorted(feats), "overlap": sorted(feats & top)})
    if opposite:
        status = "disagree"
        detail = "a matching rule predicts the opposite decision: " + "; ".join(f"{r['id']} ({r['outcome']})" for r in opposite)
    elif not methods:
        status = "limited"
        detail = "only SHAP is available (no rule holds; " + (
            "no counterfactual found within budget)" if counterfactual.get("status") == "not_found"
            else "counterfactual skipped)")
    else:
        hits = [bool(m["overlap"]) for m in methods]
        status = "agree" if all(hits) else "partial" if any(hits) else "disagree"
        detail = "; ".join(f"{m['method']}: {', '.join(m['overlap']) if m['overlap'] else 'no shared feature'}"
                           for m in methods) + " (shared with the SHAP top 3)"
    if range_flags and status != "disagree":
        detail = f"{LABELS[status]}, but {len(range_flags)} input(s) outside the training range; " + detail
        status = "caution"
    return {"status": status, "label": LABELS[status], "detail": detail, "methods": methods,
            "top3": list(top3)}
