"""Tests of the explanation layer (no browser, no dataset needed; artifacts are used when built).

Run from AI module/dashboard_ai_models:   python -m unittest tests.test_xai -v
"""
import asyncio
import json
import math
import os
import sys
import unittest
import warnings

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
warnings.filterwarnings("ignore")

from pipeline.detectors import load_bundle  # noqa: E402
from xai import registry  # noqa: E402
from xai.agreement import agreement  # noqa: E402
from xai.arbitration import arbitration  # noqa: E402
from xai.base import GLOSSARY, artifact  # noqa: E402
from xai.rules import evaluate  # noqa: E402
from xai.seizure import SeizureExplainer, SeizureTypeExplainer  # noqa: E402
from xai.shapley import exact_shapley, linear_logit  # noqa: E402


def seizure_vectors(n=6, seed=0):
    """Plausible 8-feature blocks taken from the model's own training quantiles (no dataset needed)."""
    b, _ = load_bundle("seizure")
    bins = b["model"]._bin_mapper.bin_thresholds_
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        out.append({f: float(t[rng.integers(len(t))]) for f, t in zip(b["features"], bins)})
    hi = {f: float(t[int(0.97 * len(t))]) for f, t in zip(b["features"], bins)}     # strong movement block
    hi.update(hr_rel=10.0, hr_d15=5.0)
    out.append(hi)
    return out


def type_row(seed=0):
    tb, _ = load_bundle("seizure_type")
    sc = tb["model"].named_steps["standardisation"]
    rng = np.random.default_rng(seed)
    return {f: float(m + s * rng.normal(0, 0.8)) for f, m, s in zip(tb["features"], sc.mean_, sc.scale_)}


def context(p, thr, history=None, model="Seizure", extra=None, sources=None):
    return {"alert_id": "test", "t": 100.0, "scenario": "test", "simulated": False,
            "sources": sources or {"Accelerometer": "OSDB event 1 from osdb.json.gz"},
            "result": {"p": p, "alarm": True, "threshold": thr, "rule": "rule", "status": "ALARM", "extra": extra or {}},
            "history": history or [[95.0, 0.8, False], [100.0, p, True]],
            "decision": {"state": model, "group": model, "confidence": p, "by": model, "candidates": {model: p}},
            "models": {model: {"p": p, "alarm": True, "threshold": thr}}}


class ShapleyMath(unittest.TestCase):
    def test_exact_shapley_linear_reference(self):
        """For a linear model, interventional Shapley values are w_j * (x_j - mean(background_j))."""
        rng = np.random.default_rng(3)
        w = rng.normal(size=6)
        x, bg = rng.normal(size=6), rng.normal(size=(30, 6))
        phi, base, out = exact_shapley(lambda z: z @ w, x, bg)
        np.testing.assert_allclose(phi, w * (x - bg.mean(0)), atol=1e-12)
        self.assertAlmostEqual(base + phi.sum(), out, places=12)

    def test_exact_shapley_additivity_nonlinear(self):
        rng = np.random.default_rng(4)
        f = lambda z: np.tanh(z[:, 0] * z[:, 1]) + np.maximum(z[:, 2], 0) * z[:, 3]     # noqa: E731
        x, bg = rng.normal(size=4), rng.normal(size=(20, 4))
        phi, base, out = exact_shapley(f, x, bg)
        self.assertAlmostEqual(base + phi.sum(), out, places=12)
        self.assertAlmostEqual(out, float(f(x[None])[0]), places=12)

    def test_linear_logit(self):
        phi, base, out = linear_logit([1.0, -2.0], 0.5, [0.3, 0.1])
        self.assertAlmostEqual(out, 0.5 + 0.3 - 0.2)
        self.assertAlmostEqual(base, 0.5)


class SeizureExplanations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ex = SeizureExplainer()

    def test_additivity_and_consistency(self):
        """Seizure SHAP (probability): base + sum(contributions) = model output = production score."""
        for f in seizure_vectors():
            x = np.array([f[n] for n in self.ex.names])
            p = float(self.ex.predict(x[None])[0])
            e = self.ex.explain(f, context(p, self.ex.thr))
            s = e["shap"]
            total = s["base"] + sum(c["contribution"] for c in s["contributions"]) + s["other_sum"]
            self.assertAlmostEqual(total, s["output"], places=9)
            self.assertLess(s["additivity_error"], 1e-9)
            self.assertAlmostEqual(s["output"], p, places=9)
            self.assertEqual(s["units"], "probability")
            json.dumps(registry.explain_fast("Seizure", f, context(p, self.ex.thr)), allow_nan=True, default=str)

    def test_missing_heart_rate(self):
        f = seizure_vectors()[-1]
        f["hr_rel"] = f["hr_d15"] = float("nan")
        p = float(self.ex.predict(np.array([[f[n] for n in self.ex.names]]))[0])
        e = self.ex.explain(f, context(p, self.ex.thr))
        self.assertLess(e["shap"]["additivity_error"], 1e-9)
        if p > self.ex.thr:
            self.assertIn("movement_only", [c["id"] for c in e["caveats"]])

    def test_trigger_trace(self):
        f = seizure_vectors()[-1]
        p = float(self.ex.predict(np.array([[f[n] for n in self.ex.names]]))[0])
        e = self.ex.explain(f, context(p, self.ex.thr, history=[[90.0, 0.2, False], [95.0, 0.81, False], [100.0, p, True]]))
        self.assertIn("0.81", e["trigger"]["short"])
        self.assertEqual(e["trigger"]["previous"]["p"], 0.81)

    def test_full_stage_counterfactual(self):
        if artifact("seizure", "reference.json") is None:
            self.skipTest("reference data not built (python xai/build_global.py)")
        f = seizure_vectors()[-1]
        p = float(self.ex.predict(np.array([[f[n] for n in self.ex.names]]))[0])
        self.assertGreater(p, self.ex.thr)
        e = registry.explain_full("Seizure", f, context(p, self.ex.thr), registry.explain_fast("Seizure", f, context(p, self.ex.thr)))
        cf = e["counterfactual"]
        self.assertIn(cf["status"], ("found", "not_found"))
        if cf["status"] == "found":
            self.assertLessEqual(cf["p_after"], self.ex.thr)
            self.assertLessEqual(len(cf["changes"]), 6)
        self.assertNotEqual(e["agreement"]["status"], "pending")
        self.assertNotIn("_phi", e)


class SeizureType(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ex = SeizureTypeExplainer()

    def _check(self, row):
        t = self.ex.explain(row)
        total = t["base"] + sum(c["contribution"] for c in t["contributions"]) + t["other_sum"]
        self.assertAlmostEqual(total, t["output"], places=9)
        self.assertAlmostEqual(1 / (1 + math.exp(-t["output"])), t["p_aura"], places=9)
        return t

    def test_additivity(self):
        for s in range(5):
            self._check(type_row(s))

    def test_missing_values(self):
        row = type_row(1)
        for k in ("hr_mean", "hr_max", "hr_q90", "hr_hausse"):
            row[k] = float("nan")
        t = self._check(row)
        self.assertTrue(set(t["imputed"]) >= {"hr_mean", "hr_max", "hr_q90", "hr_hausse"})
        self.assertIn("imputed", [c["id"] for c in t["caveats"]])
        self.assertIn("known_issue", [c["id"] for c in t["caveats"]])     # always shown

    def test_range_flags(self):
        row = type_row(2)
        row["acc_puissance_3_8Hz_q10"] = 30.0                           # far outside training
        t = self.ex.explain(row)
        self.assertIn("acc_puissance_3_8Hz_q10", [f["feature"] for f in t["range_flags"]])


class Rules(unittest.TestCase):
    def test_seizure_rules(self):
        r = {x["id"]: x for x in evaluate("seizure", {"acc_std_m15": 52.0, "p_3_8_m15": 0.6, "acc_std_d15": 3.0})}
        self.assertFalse(r["R1"]["holds"])
        self.assertTrue(r["R2"]["holds"])
        self.assertFalse(r["R3"]["holds"])
        r = {x["id"]: x for x in evaluate("seizure", {"acc_std_m15": 5.0})}
        self.assertTrue(r["R1"]["holds"])
        r = {x["id"]: x for x in evaluate("seizure", {"acc_std_m15": float("nan"), "p_3_8_m15": 0.9})}
        self.assertFalse(r["R2"]["holds"])                               # missing value: cannot hold

    def test_seizure_type_rule_raw_space(self):
        r = evaluate("seizure_type", {"acc_puissance_3_8Hz_std": 2.5, "acc_ecart_type_mean": 4.6},
                     scaled={"acc_puissance_3_8Hz_std": 0.1, "acc_ecart_type_mean": 0.1})[0]
        self.assertTrue(r["holds"])                                      # log(1 + x) values, not z-scores


class Glossary(unittest.TestCase):
    def test_every_explained_feature_has_a_label(self):
        models = {"seizure": load_bundle("seizure")[0]["features"], "seizure_type": load_bundle("seizure_type")[0]["features"]}
        for key, feats in models.items():
            for f in feats:
                g = GLOSSARY[key].get(f)
                self.assertIsNotNone(g, f"{key}/{f} missing from feature_glossary.json")
                for field in ("label", "unit", "family"):
                    self.assertIn(field, g, f"{key}/{f} has no {field}")


class Badge(unittest.TestCase):
    R_SAME = {"id": "R2", "holds": True, "outcome_alarm": True, "outcome": "seizure", "features": ["acc_std_m15", "p_3_8_m15"]}
    R_OPP = {"id": "R1", "holds": True, "outcome_alarm": False, "outcome": "no seizure", "features": ["acc_std_m15"]}
    R_OFF = {"id": "R3", "holds": True, "outcome_alarm": True, "outcome": "seizure", "features": ["acc_std_d15"]}
    TOP = ["acc_std_m15", "hr_rel", "p_3_8_m15"]

    def cf(self, feats):
        return {"status": "found", "changes": [{"feature": f} for f in feats]}

    def test_cases(self):
        self.assertEqual(agreement(self.TOP, True, [], {"status": "pending"}, [], "fast")["status"], "pending")
        self.assertEqual(agreement(self.TOP, True, [], {"status": "skipped"}, [], "full")["status"], "limited")
        self.assertEqual(agreement(self.TOP, True, [], {"status": "not_found"}, [], "full")["status"], "limited")
        self.assertEqual(agreement(self.TOP, True, [self.R_SAME], self.cf(["acc_std_m15"]), [], "full")["status"], "agree")
        self.assertEqual(agreement(self.TOP, True, [self.R_OFF], self.cf(["acc_std_m15"]), [], "full")["status"], "partial")
        self.assertEqual(agreement(self.TOP, True, [self.R_OFF], self.cf(["domfreq"]), [], "full")["status"], "disagree")
        self.assertEqual(agreement(self.TOP, True, [self.R_OPP], self.cf(["acc_std_m15"]), [], "full")["status"], "disagree")
        flags = [{"feature": "acc_std_m15"}]
        self.assertEqual(agreement(self.TOP, True, [self.R_SAME], self.cf(["acc_std_m15"]), flags, "full")["status"], "caution")
        self.assertEqual(agreement(self.TOP, True, [self.R_OPP], {"status": "skipped"}, flags, "full")["status"], "disagree")


class Arbitration(unittest.TestCase):
    def test_near_tie_priority(self):
        ctx = {"decision": {"by": "Cardiac"},
               "models": {"Cardiac": {"p": 0.80, "alarm": True, "threshold": 0.06},
                          "Seizure": {"p": 0.81, "alarm": True, "threshold": 0.70}, "Stroke": None}}
        a = arbitration(ctx)
        self.assertIn("near-tie", a["reason"])
        self.assertEqual(len(a["alarming"]), 2)
        self.assertIn("not calibrated", a["note"])


class AlertIdentity(unittest.TestCase):
    """New alert_id: Normal -> emergency, or another model wins; same model keeps its alert_id."""

    def test_sequence(self):
        from server.car_loop import CarLoop, Drive

        class Sc:
            name, sources, simulated, event, expected, history = "test", {}, False, None, "Normal", 0.0

        class Worker:
            def __init__(self, script):
                self.script = list(script)

            async def step(self, *a):
                p, alarm, stype = self.script.pop(0)
                return {"p": p, "alarm": alarm, "threshold": 0.5, "rule": "", "status": "", "key": [], "features": {},
                        "ms": {}, "extra": {"type": stype}, "over": alarm,
                        "confirm": {"have": int(alarm), "need": 1, "unit": "block", "threshold": 0.5, "cmp": ">"}}

        sent = []

        async def send(m):
            sent.append(m)

        async def run():
            seiz = Worker([(0.9, True, "convulsive"), (0.9, True, "Aura"), (0.1, False, None), (0.9, True, "Aura"), (0.1, False, None)])
            card = Worker([(0.95, True, None)])
            loop = CarLoop([], {"Seizure": seiz, "Cardiac": card}, send, [], xai=None)
            dv = loop.drive = Drive(Sc())
            ids = []
            for name, t in [("Seizure", 5), ("Seizure", 10), ("Seizure", 15), ("Seizure", 20), ("Cardiac", 25), ("Seizure", 30)]:
                await loop._job(dv, name, (), {}, t, 0.0)
                ids.append([m for m in sent if m["type"] == "decision"][-1]["alert_id"])
            return ids

        ids = asyncio.run(run())
        a1, a1b, none, a2, a3, a3b = ids
        self.assertIsNotNone(a1)
        self.assertEqual(a1, a1b)               # Seizure (convulsive) -> Seizure (Aura): same alert
        self.assertIsNone(none)                 # back to Normal
        self.assertNotEqual(a2, a1)             # a new emergency
        self.assertNotEqual(a3, a2)             # Cardiac wins during the seizure: new alert
        self.assertEqual(a3, a3b)               # seizure ends, cardiac still wins: same alert


if __name__ == "__main__":
    unittest.main()
