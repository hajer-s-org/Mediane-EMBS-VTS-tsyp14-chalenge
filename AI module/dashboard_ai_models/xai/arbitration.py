"""Engine-level explanation: which models were alarming, who won the final decision and why.

Mirrors pipeline/engine.py `decide` (highest probability among alarming models; near-ties < 0.02
go to Cardiac > Seizure > Stroke). It only DESCRIBES the decision the engine already made.
"""
from pipeline.engine import TIE_ORDER

NOTE = ("The models' scores are not calibrated to a common scale, so 'highest score wins' is a simple "
        "rule, not a statistical comparison.")
TIE = 0.02


def arbitration(context):
    models = context.get("models", {})
    alarming = []
    for name in TIE_ORDER:
        r = models.get(name)
        if r and r["alarm"]:
            alarming.append({"model": name, "score": r["p"], "threshold": r["threshold"],
                             "margin": r["p"] - r["threshold"]})
    winner = context["decision"]["by"]
    if not alarming:
        return {"alarming": [], "winner": winner, "reason": "no model in alarm", "note": NOTE}
    top = max(a["score"] for a in alarming)
    near = [a["model"] for a in alarming if a["score"] >= top - TIE]
    if len(alarming) == 1:
        reason = f"{winner} is the only model in alarm"
    elif len(near) > 1:
        reason = (f"near-tie ({', '.join(near)} within {TIE} of each other): priority "
                  f"{' > '.join(TIE_ORDER)} gives {winner}")
    else:
        reason = f"{winner} has the highest score among the models in alarm"
    return {"alarming": alarming, "winner": winner, "reason": reason, "note": NOTE}
