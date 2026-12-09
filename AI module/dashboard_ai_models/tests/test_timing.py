"""Tests of the detection timing: start choice, monitoring history (unverified alarms, grey tail, saved on
disk), event start, confirmed alarm, the ICU-alarm reference of ventricular fibrillation.

The car loop runs with scripted fake models (no dataset, no model file, no helper process), so the
times are known in advance.
Run from AI module/dashboard_ai_models:   python -m unittest tests.test_timing -v
"""
import asyncio
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from pipeline.scenarios import DEFAULT_START, LEAD_IN, SHOW_HISTORY, STARTS, TARGETS, Scenario  # noqa: E402
from pipeline.sources import RecordingPlayer  # noqa: E402
from server import history_store  # noqa: E402
from server.car_loop import CarLoop, detection_times  # noqa: E402

THR = 0.7


class FakeWorker:
    """Same interface as server.model_workers.ModelWorker. Seizure-like rule: alarm after 2 blocks > THR.
    `script` gives the probability of the n-th call (1, 2, ...)."""

    def __init__(self, script=None, unit="block"):
        self.script, self.unit = script or (lambda n: 0.1), unit
        self.calls, self.run = 0, 0

    async def step(self, *args, record=True):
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


def scenario(history=20.0, duration=40.0, event=(25.0, 40.0), start=DEFAULT_START, reference=None):
    total = history + duration
    z250, z25 = np.zeros(int(total * 250)), np.full(int(total * 25), 1000.0)
    return Scenario("Test seizure", "Seizure", duration, event, "test", {}, [], False,
                    lambda: RecordingPlayer(z250, z250, z25, None, (), {}, total), history=history, start=start,
                    reference=reference)


def seizure_script(n):
    # blocks end at 5 n s of the recording = 5 n - 20 s on screen (history = 20 s)
    # calls 2-3 (-10, -5 s): an alarm in the monitoring history; calls 10-11 (30, 35 s): the detection
    return 0.9 if n in (2, 3, 10, 11) else 0.1


def make_loop(sc, script=seizure_script, store=False, more=()):
    workers = {"Seizure": FakeWorker(script), "Cardiac": FakeWorker(unit="window"), "Stroke": FakeWorker(unit="clip")}
    msgs = []

    async def send(m):
        msgs.append(m)
    return CarLoop([sc, *more], workers, send, [], store=store), workers, msgs


class TestDetectionTimes(unittest.TestCase):
    def test_times_and_target(self):
        sc = scenario()
        d = detection_times(sc, 30.0, 35.0)
        self.assertEqual(d["from_event"], 10.0)                   # alarm - annotated event start
        self.assertEqual(d["confirm"], 5.0)                       # alarm - first window over the threshold
        self.assertEqual(d["target"], TARGETS["Seizure"])
        self.assertTrue(d["within_target"])
        self.assertFalse(detection_times(sc, 30.0, 40.0)["within_target"])      # 15 s > 10 s

    def test_start_choices(self):
        self.assertEqual(DEFAULT_START, "event")
        self.assertEqual(STARTS["event"]["lead"], 0)             # 0:00 at the annotated event start
        self.assertEqual(STARTS["before"]["lead"], 25)           # 0:00 25 s before it
        self.assertEqual(LEAD_IN, 25)
        self.assertEqual(SHOW_HISTORY, 30)

    def test_reference_scenario(self):
        # ventricular fibrillation: the result is relative to the ICU alarm, never compared with the target
        sc = scenario(reference=(30.0, "the ICU monitor's alarm"))
        d = detection_times(sc, None, 10.0)
        self.assertEqual(d["from_reference"], -20.0)
        self.assertEqual(d["play_to_alarm"], 10.0)
        self.assertIsNone(d["target"])
        self.assertIsNone(d["within_target"])


class TestHistory(unittest.TestCase):
    def run_once(self, loop, sc):
        return asyncio.run(loop.run(sc, realtime=False))

    def test_history_alarm_is_unverified_and_not_counted(self):
        sc = scenario()
        loop, _, msgs = make_loop(sc)
        s = self.run_once(loop, sc)
        self.assertEqual(s["unverified_alarms"], [(-5.0, "Seizure")])    # reported, with its time in the history
        self.assertEqual(s["other_alarms"], [])
        self.assertEqual(s["play_to_alarm"], 35.0)
        self.assertEqual(s["detected_at"], 35.0)
        self.assertEqual(s["first_over"], 30.0)
        self.assertEqual(s["delay"], 10.0)
        self.assertEqual(s["confirm"], 5.0)
        self.assertEqual(s["verdict"], "PASS")
        det = [m for m in msgs if m["type"] == "detection"]
        self.assertEqual(len(det), 1)
        self.assertEqual(det[0]["alarm_at"], 35.0)
        # live signals start after 0:00; the history's last seconds come once, with the 'done' message (grey)
        self.assertTrue(all(m["t"] > 0 for m in msgs if m["type"] == "signal"))
        self.assertTrue(all(m["history"] for m in msgs if m["type"] == "model" and m["t"] < 0))
        done = [m for m in msgs if m["type"] == "history" and m["stage"] == "done"][0]
        self.assertEqual(done["alarms"], [{"t": -5.0, "state": "Seizure"}])
        self.assertEqual(done["tail"]["seconds"], 20.0)                  # history (20 s) shorter than 30 s
        self.assertEqual(len(done["tail"]["ecg"]), 20 * 250)
        self.assertEqual(len(done["tail"]["acc"]), 20 * 25)

    def test_tail_is_the_last_30_s(self):
        sc = scenario(history=50.0, event=(5.0, 40.0))
        loop, _, msgs = make_loop(sc, lambda n: 0.1)
        self.run_once(loop, sc)
        done = [m for m in msgs if m["type"] == "history" and m["stage"] == "done"][0]
        self.assertEqual(done["tail"]["seconds"], 30.0)
        self.assertEqual(len(done["tail"]["ecg"]), 30 * 250)

    def test_start_choice_picks_the_version(self):
        a, b = scenario(start="event"), scenario(history=0.0, duration=65.0, event=(45.0, 65.0), start="before")
        loop, _, _ = make_loop(a, more=[b])
        self.assertEqual(loop.order, ["Test seizure"])
        self.assertIs(loop.get("Test seizure", "before"), b)
        self.assertIs(loop.get("Test seizure", "event"), a)
        self.assertIs(loop.get("Test seizure", "unknown"), a)             # unknown choice: the default one

    def test_reference_result(self):
        # alarm at 15 s on screen (calls 6, 7 of a 20-s history), reference at 30 s: 15 s before it
        sc = scenario(event=(20.0, 40.0), reference=(30.0, "the ICU monitor's alarm"))
        loop, _, msgs = make_loop(sc, lambda n: 0.9 if n >= 6 else 0.1)
        s = self.run_once(loop, sc)
        self.assertEqual(s["detected_at"], 15.0)
        self.assertEqual(s["from_reference"], -15.0)
        self.assertEqual(s["verdict"], "Alarm 15 s before the ICU monitor's alarm")
        det = [m for m in msgs if m["type"] == "detection"]
        self.assertEqual(len(det), 1)
        self.assertEqual(det[0]["from_reference"], -15.0)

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
        for k in ("unverified_alarms", "detected_at", "first_over", "confirm", "verdict"):
            self.assertEqual(first[k], second[k], k)
        self.assertEqual(workers["Seizure"].calls, calls_total)     # only the visible part was computed again
        self.assertTrue([m for m in msgs if m["type"] == "history" and m.get("cached")])


class TestSavedHistory(unittest.TestCase):
    """The monitoring history saved on disk: used after a restart, rebuilt when the scenario changes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(history_store, "STORE_DIR", self.tmp.name)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_saved_then_loaded_after_a_restart(self):
        sc = scenario()
        loop, workers, _ = make_loop(sc, store=True)
        first = asyncio.run(loop.run(sc, realtime=False))
        self.assertTrue(os.path.exists(history_store.path_for(sc)))
        # a new loop = a restart: nothing in memory, the history comes from the disk
        loop2, workers2, msgs2 = make_loop(sc, store=True)
        second = asyncio.run(loop2.run(sc, realtime=False))
        done = [m for m in msgs2 if m["type"] == "history" and m["stage"] == "done"][0]
        self.assertEqual(done["source"], "disk")
        for k in ("unverified_alarms", "detected_at", "first_over", "confirm", "verdict"):
            self.assertEqual(first[k], second[k], k)
        self.assertEqual(workers2["Seizure"].calls - workers["Seizure"].calls, 0)   # memory restored, same count

    def test_changed_scenario_is_rebuilt(self):
        sc = scenario()
        loop, _, _ = make_loop(sc, store=True)
        asyncio.run(loop.run(sc, realtime=False))
        self.assertIsNotNone(history_store.load(sc))
        changed = scenario(event=(26.0, 40.0))                  # another scenario definition, same history length
        self.assertIsNone(history_store.load(changed))          # out of date: computed again
        self.assertIsNotNone(history_store.load(scenario(start="before")))   # the start choice alone changes nothing


if __name__ == "__main__":
    unittest.main()
