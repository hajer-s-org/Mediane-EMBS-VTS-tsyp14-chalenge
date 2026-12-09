"""Face panel ("Face points, camera").

The player stamps camera images in recording time (monitoring history included); the page draws them in
screen time (0 = Play). Before the fix, with a monitoring history every image was "in the future" on the
page, which then always said "between two clips". A stroke alert also carries the last image of the clip
that triggered it, shown when the alert is clicked; the stroke model's input does not change.

The models are scripted fakes (no dataset, no model file, no helper process).
Run from AI module/dashboard_ai_models:   python -m unittest tests.test_face_panel -v
"""
import asyncio
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

from pipeline.scenarios import Scenario  # noqa: E402
from pipeline.sources import RecordingPlayer  # noqa: E402
from server.car_loop import TICK, CarLoop, last_face  # noqa: E402
from test_timing import FakeWorker  # noqa: E402

HISTORY, DURATION = 20.0, 40.0
CLIP_S, EVERY = 4.0, 5.0                      # 4-s clips every 5 s (1-s gaps), from 1 s of the recording
MODEL_INPUT = {"pts", "blend", "t", "audio", "sr", "label", "voice"}


def clip(i):
    t_rel = np.arange(0, CLIP_S, 0.1)
    pts = np.full((len(t_rel), 68, 2), float(i))
    pts[:, :, 1] += np.arange(len(t_rel))[:, None]           # each image of a clip is different
    pts[-1, 5] = np.nan                                       # last image incomplete: the one before it is used
    return {"duration": CLIP_S, "t_rel": t_rel, "pts68": pts, "label": f"CLIP{i}", "healthy": i < 9,
            "pts": pts, "t": t_rel, "voice": None}


def stroke_scenario():
    total = HISTORY + DURATION
    z250, z25 = np.zeros(int(total * 250)), np.full(int(total * 25), 1000.0)
    clips = [(1.0 + EVERY * i, clip(i)) for i in range(int(total // EVERY))]
    return Scenario("Test stroke", "Stroke", DURATION, (15.0, DURATION), "test", {}, [], False,
                    lambda: RecordingPlayer(z250, z250, z25, None, clips, {}, total), history=HISTORY)


class Recorder(FakeWorker):
    def __init__(self, script=None, unit="block"):
        super().__init__(script, unit)
        self.inputs = []

    async def step(self, *args, record=True):
        self.inputs.append(args)
        return await super().step(*args, record=record)


def stroke_script(n):
    # clip n ends at 5 n s of the recording = 5 n - 20 s on screen
    # calls 2-3: an alarm in the monitoring history (-5 s); calls 8-9: the stroke alert at 25 s (clip CLIP8)
    return 0.9 if n in (2, 3, 8, 9) else 0.1


def play():
    sc = stroke_scenario()
    stroke = Recorder(stroke_script, unit="clip")
    workers = {"Stroke": stroke, "Seizure": FakeWorker(), "Cardiac": FakeWorker(unit="window")}
    msgs = []

    async def send(m):
        msgs.append(m)
    summary = asyncio.run(CarLoop([sc], workers, send, [], store=False).run(sc, realtime=False))
    return summary, msgs, stroke


class FacePanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary, cls.msgs, cls.stroke = play()

    def test_images_are_in_screen_time(self):
        signals = [m for m in self.msgs if m["type"] == "signal"]
        images = [f for m in signals for f in m["face"]]
        self.assertTrue(images)
        for m in signals:                                     # each image belongs to the tick that carries it
            for ft, _, _ in m["face"]:
                self.assertGreaterEqual(ft, round(m["t"] - TICK, 6) - 1e-6)
                self.assertLess(ft, m["t"] + 1e-6)
        # the only gaps are between two clips: 1 s, plus the incomplete last image (3.9 s), never drawn
        times = sorted(f[0] for f in images)
        self.assertAlmostEqual(max(np.diff(times)), 1.2)
        self.assertEqual(times[0], 1.0)                      # CLIP4 starts at 21 s of the recording = 1 s after Play

    def test_stroke_alert_carries_the_clip_that_triggered_it(self):
        alerts = [m for m in self.msgs if m["type"] == "decision" and m["change"] and m["change"]["alert_id"]
                  and not m["history"]]
        self.assertEqual([m["t"] for m in alerts], [25.0])
        face = alerts[0]["trigger_face"]
        self.assertEqual(face["clip"], "CLIP8")               # recording 41-45 s = screen 21-25 s
        self.assertAlmostEqual(face["t_rel"], 3.8)            # the last complete image (3.9 s has a missing point)
        self.assertEqual(len(face["pts"]), 68)
        self.assertEqual(face["pts"][0], [8.0, 8.0 + 38])
        self.assertEqual(self.summary["detected_at"], 25.0)

    def test_history_alarm_and_model_messages_carry_no_face(self):
        history_alerts = [m for m in self.msgs if m["type"] == "decision" and m["history"] and m["change"]]
        self.assertTrue(history_alerts)
        self.assertFalse([m for m in history_alerts if "trigger_face" in m])
        self.assertFalse([m for m in self.msgs if m["type"] == "model" and "_face" in m["extra"]])

    def test_stroke_model_input_is_unchanged(self):
        self.assertTrue(self.stroke.inputs)
        for (c,) in self.stroke.inputs:
            self.assertEqual(set(c), MODEL_INPUT)             # no face image added for the page

    def test_last_face(self):
        self.assertIsNone(last_face({"label": "x"}))
        empty = clip(1)
        empty["pts68"] = np.full_like(empty["pts68"], np.nan)
        self.assertIsNone(last_face(empty))


class SeizureAlertTests(unittest.TestCase):
    def test_a_seizure_alert_has_no_face(self):
        from test_timing import make_loop, scenario
        sc = scenario()
        loop, _, msgs = make_loop(sc)
        asyncio.run(loop.run(sc, realtime=False))
        alerts = [m for m in msgs if m["type"] == "decision" and m["change"] and m["change"]["alert_id"]]
        self.assertTrue(alerts)
        self.assertFalse([m for m in alerts if "trigger_face" in m])


if __name__ == "__main__":
    unittest.main()
