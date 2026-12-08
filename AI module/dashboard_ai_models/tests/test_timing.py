"""Tests of the detection timing: monitoring history, event start, confirmed alarm, cached history.

The car loop runs with scripted fake models (no dataset, no model file, no helper process), so the
times are known in advance.
Run from AI module/dashboard_ai_models:   python -m unittest tests.test_timing -v
"""
import asyncio
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from pipeline.scenarios import LEAD_IN, TARGETS, Scenario  # noqa: E402
from pipeline.sources import RecordingPlayer  # noqa: E402
from server.car_loop import CarLoop, detection_times  # noqa: E402

THR = 0.7


class FakeWorker:
    """Same interface as server.model_workers.ModelWorker. Seizure-like rule: alarm after 2 blocks > THR.
    `script` gives the probability of the n-th call (1, 2, ...)."""

    def __init__(self, script=None, unit="block"):
        self.script, self.unit = script or (lambda n: 0.1), unit
        self.calls, self.run = 0, 0

    async def step(self, *args):
        self.calls += 1
        p = self.script(self.calls)
        self.run = self.run + 1 if p > THR else 0
        alarm = self.run >= 2
        return {"p": p, "alarm": alarm, "threshold": THR, "rule": "test", "status": "", "key": [], "features": {},
                "ms": {}, "extra": {}, "over": p > THR,
                "confirm": {"have": self.run, "need": 2, "unit": self.unit, "threshold": THR, "cmp": ">"}}

    async def reset(self):
        self.calls, self.run = 0, 0

    async def snapshot(self):
        return {"calls": self.calls, "run": self.run}

    async def restore(self, s):
        self.calls, self.run = s["calls"], s["run"]


def scenario(history=20.0, duration=40.0, event=(25.0, 40.0)):
    total = history + duration
    z250, z25 = np.zeros(int(total * 250)), np.full(int(total * 25), 1000.0)
    return Scenario("Test seizure", "Seizure", duration, event, "test", {}, [], False,
                    lambda: RecordingPlayer(z250, z250, z25, None, (), {}, total), history=history)


def seizure_script(n):
    # blocks end at 5 n s of the recording = 5 n - 20 s on screen (history = 20 s)
    # calls 2-3 (-10, -5 s): an alarm in the monitoring history; calls 10-11 (30, 35 s): the detection
    return 0.9 if n in (2, 3, 10, 11) else 0.1


def make_loop(sc, script=seizure_script):
    workers = {"Seizure": FakeWorker(script), "Cardiac": FakeWorker(unit="window"), "Stroke": FakeWorker(unit="clip")}
    msgs = []

    async def send(m):
        msgs.append(m)
    return CarLoop([sc], workers, send, []), workers, msgs


class TestDetectionTimes(unittest.TestCase):
    def test_times_and_target(self):
        sc = scenario()
        d = detection_times(sc, 30.0, 35.0)
        self.assertEqual(d["from_event"], 10.0)                   # alarm - annotated event start
        self.assertEqual(d["confirm"], 5.0)                       # alarm - first window over the threshold
        self.assertEqual(d["target"], TARGETS["Seizure"])
        self.assertTrue(d["within_target"])
        self.assertFalse(detection_times(sc, 30.0, 40.0)["within_target"])      # 15 s > 10 s

    def test_lead_in_constant(self):
        self.assertGreaterEqual(LEAD_IN, 20)
        self.assertLessEqual(LEAD_IN, 30)


class TestHistory(unittest.TestCase):
    def run_once(self, loop, sc):
        return asyncio.run(loop.run(sc, realtime=False))

    def test_history_alarm_is_a_false_alarm_and_not_counted(self):
        sc = scenario()
        loop, _, msgs = make_loop(sc)
        s = self.run_once(loop, sc)
        self.assertEqual(s["history_alarms"], [(-5.0, "Seizure")])       # reported, with its time in the history
        self.assertEqual(s["detected_at"], 35.0)
        self.assertEqual(s["first_over"], 30.0)
        self.assertEqual(s["delay"], 10.0)
        self.assertEqual(s["confirm"], 5.0)
        self.assertEqual(s["verdict"], "PASS")
        det = [m for m in msgs if m["type"] == "detection"]
        self.assertEqual(len(det), 1)
        self.assertEqual(det[0]["alarm_at"], 35.0)
        # no signal is sent for the history; history model messages are flagged
        self.assertTrue(all(m["t"] > 0 for m in msgs if m["type"] == "signal"))
        self.assertTrue(all(m["history"] for m in msgs if m["type"] == "model" and m["t"] < 0))
        done = [m for m in msgs if m["type"] == "history" and m["stage"] == "done"][0]
        self.assertEqual(done["alarms"], [{"t": -5.0, "state": "Seizure"}])

    def test_alarm_before_event(self):
        sc = scenario()                         # alarm on from 15 s on screen (calls 6, 7), still on at 25 s
        loop, _, msgs = make_loop(sc, lambda n: 0.9 if n >= 6 else 0.1)
        s = self.run_once(loop, sc)
        self.assertEqual(s["verdict"], "ALARM BEFORE EVENT")
        self.assertEqual(s["detected_at"], 15.0)
        self.assertFalse([m for m in msgs if m["type"] == "detection"])

    def test_missed(self):
        sc = scenario()
        loop, _, _ = make_loop(sc, lambda n: 0.1)
        self.assertEqual(self.run_once(loop, sc)["verdict"], "MISSED")

    def test_cached_history_gives_the_same_result(self):
        sc = scenario()
        loop, workers, msgs = make_loop(sc)
        first = self.run_once(loop, sc)
        calls_total = workers["Seizure"].calls
        msgs.clear()
        second = self.run_once(loop, sc)                     # history from the cache, memory restored
        for k in ("history_alarms", "detected_at", "first_over", "confirm", "verdict"):
            self.assertEqual(first[k], second[k], k)
        self.assertEqual(workers["Seizure"].calls, calls_total)     # only the visible part was computed again
        self.assertTrue([m for m in msgs if m["type"] == "history" and m.get("cached")])


if __name__ == "__main__":
    unittest.main()
