"""Deterministic, template-based text for the "Why this alert?" panel (no language model).

Every sentence is filled from the explanation dict, so the same alert always gives the same text.
Wording for a feature value comes from the glossary ("high" / "low"), chosen by comparing the value
with the reference percentiles (built by build_global.py); without them, only the label is used.
"""
import numpy as np

from .base import fmt_value, gloss


def lc(s):
    """Lower-case the first letter only ('Share of ... 3-8 Hz' -> 'share of ... 3-8 Hz'; 'PPG ...' kept)."""
    return s if not s or s[:2].isupper() else s[0].lower() + s[1:]


def fmt_time(t):
    t = max(0, int(round(t)))
    return f"{t // 60}:{t % 60:02d}"


def value_words(model_key, feature, value, pct=None):
    """'very strong movement' / 'little movement' / None, from the value's place in the reference data."""
    g = gloss(model_key, feature)
    pct = (pct or {}).get(feature)
    if value is None or not np.isfinite(value) or not pct or not g.get("high"):
        return None
    if value >= pct["90"]:
        return f"very {g['high']}" if not g["high"].startswith("very") else g["high"]
    if value >= pct["50"]:
        return g["high"]
    if value <= pct["10"]:
        return f"very {g['low']}" if not g["low"].startswith(("little", "very")) else g["low"]
    return g["low"]


def reason_phrase(model_key, row, pct=None, numbers=True):
    """One reason: 'very strong movement (movement intensity (15 s) 52 mg; calm is below 8.6 mg) added +0.15'."""
    g = gloss(model_key, row["feature"])
    words = value_words(model_key, row["feature"], row["value"], pct)
    detail = f"{lc(g['label'])} {fmt_value(row['value'], g.get('unit', ''))}"
    if g.get("context"):
        detail += f"; {g['context']}"
    head = f"{words} ({detail})" if words else detail
    head = head[0].upper() + head[1:]
    c = row["contribution"]
    if numbers:
        return f"{head} added {c:+.2f}"
    adverb = {"strong": "strongly", "moderate": "moderately", "slight": "slightly"}[row["strength"]]
    return f"{head} pushed {adverb} towards {'emergency' if c > 0 else 'normal'}"


def chips(model_key, rows, numbers):
    """Top 3 reasons as chips: arrow up = towards emergency, down = towards normal."""
    out = []
    for r in rows[:3]:
        g = gloss(model_key, r["feature"])
        out.append({"feature": r["feature"], "label": g["label"], "value": fmt_value(r["value"], g.get("unit", "")),
                    "direction": "up" if r["contribution"] > 0 else "down",
                    "text": f"{r['contribution']:+.2f}" if numbers else r["strength"],
                    "strength": r["strength"]})
    return out


def rule_sentence(rules, decision_alarm):
    held = [r for r in rules if r["holds"]]
    same = [r for r in held if r["outcome_alarm"] == decision_alarm]
    opposite = [r for r in held if r["outcome_alarm"] != decision_alarm]

    def agree_txt(r):
        rc = r.get("recomputed") or {}
        a = rc.get("agreement", r["study"].get("agreement", r["study"].get("anchors_precision")))
        return f" ({100 * a:.0f}% agreement)" if a is not None else ""
    if opposite:
        r = opposite[0]
        return f'But the rule "{r["text"]}"{agree_txt(r)} also holds: the methods disagree.'
    if same:
        r = same[0]
        return f'This matches the rule "{r["text"]}"{agree_txt(r)}.'
    return "No rule from the study matches this window."


def seizure_text(expl, pct):
    trig = expl["trigger"]
    head = f"Seizure alarm: {trig['short']}."
    rows = [r for r in expl["shap"]["contributions"] if r["contribution"] > 0][:2]
    parts = [head]
    if rows:
        p = reason_phrase("seizure", rows[0], pct)
        parts.append(f"Main reason: {p[0].lower() + p[1:]}.")
        head = f"{head[:-1]}, mainly because of {lc(rows[0]['label'])} ({rows[0]['contribution']:+.2f})."
    if len(rows) > 1:
        parts.append(reason_phrase("seizure", rows[1], pct) + ".")
    parts.append(rule_sentence(expl["rules"]["items"], True))
    mc = expl["summary"]["main_caveat"]
    if mc:
        parts.append(f"Caution: {mc['short']}")
    return head, " ".join(parts)
