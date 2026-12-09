"""Safety of the monitoring history: recorded data replayed at full speed before 0:00.

An alarm raised in the history must never move the robot car, never reach the gateway (outbox -> backend ->
SMS / e-mail when replays are made actionable for a demonstration), never be explained by the XAI layer and
never be counted in the Prometheus detection metrics. Alarms after 0:00 (Play) still go everywhere.

Also: live data (no event start, warm-up status) and the page's WebSocket scheme (https -> wss).
The scenario is the one of tests/test_timing.py: an alarm in the history at -5 s, the real detection at 35 s.
The models are scripted fakes (no dataset, no model file, no helper process); the gateway, its outbox, the car
loop and the replay tool are the real ones, with a fake API.
Run from AI module/dashboard_ai_models:   python -m unittest tests.test_history_safety -v
"""
import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

from gateway import replay  # noqa: E402
from gateway.dashboard import DashboardGateway  # noqa: E402
from gateway.outbox import Outbox  # noqa: E402
from pipeline.scenarios import Scenario, live_scenario  # noqa: E402
from server import observability  # noqa: E402
from server.car_loop import CarLoop, warmup_status, Drive  # noqa: E402
from server.model_workers import ModelWorker  # noqa: E402
from test_dashboard_gateway import DemoApi  # noqa: E402
from test_timing import FakeWorker, scenario, seizure_script  # noqa: E402

MANIFEST = {model: {'sha256': 'a' * 64} for model in ('Cardiac', 'Seizure', 'Stroke')}


class Worker(FakeWorker):
    def close(self):
        pass


def workers():
    return {"Seizure": Worker(seizure_script), "Cardiac": Worker(unit="window"), "Stroke": Worker(unit="clip")}


class RobotSpy:
    def __init__(self):
        self.decisions = []

    def on_decision(self, dec, t):
        self.decisions.append((t, dec["state"]))


class XaiSpy:
    def __init__(self):
        self.asked = []

    async def explain_fast(self, model, features, ctx):
        self.asked.append(model)
        raise RuntimeError("spy: no explanation computed")


class CarLoopTests(unittest.IsolatedAsyncioTestCase):
    """Dashboard path: car loop -> robot car, XAI, gateway (outbox to the backend)."""

    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.api = DemoApi()
        self.box = Outbox(Path(self.folder.name) / 'queue.sqlite')
        self.gateway = DashboardGateway(
            {'api': 'https://api.example.com/api/v1', 'serial': 'CG-DEMO',
             'associationId': 'pair-a', 'secret': 'never-in-browser'}, self.ignore,
            client=self.api, outbox=self.box, manifest=MANIFEST)
        await self.gateway.start()
        self.queued = []                          # the message being observed each time the outbox is asked
        real = self.box.observe

        def spy(key, alarm, payload):
            self.queued.append((self.current, alarm))
            return real(key, alarm, payload)
        self.box.observe = spy
        self.messages = []

    async def asyncTearDown(self):
        await self.gateway.close()
        self.folder.cleanup()

    async def ignore(self, message):
        pass

    async def publish(self, message):             # as server/app.py: gateway first, then the browsers
        self.current = message
        await self.gateway.observe(message)
        self.messages.append(message)

    async def play_twice(self, robot, xai):
        sc = scenario()
        loop = CarLoop([sc], workers(), self.publish, [], xai=xai, robot=robot, store=False)
        first = await loop.run(sc, realtime=False)
        second = await loop.run(sc, realtime=False)    # history replayed from the cache this time
        return first, second

    async def test_history_alarm_never_leaves_the_dashboard(self):
        robot, xai = RobotSpy(), XaiSpy()
        first, second = await self.play_twice(robot, xai)
        for s in (first, second):
            self.assertEqual(s["unverified_alarms"], [(-5.0, "Seizure")])   # the history did raise an alarm
            self.assertEqual(s["detected_at"], 35.0)
        history = [m for m in self.messages if m.get("history")]
        self.assertTrue(any(m["type"] == "model" and m["alarm"] for m in history))
        # robot car: only decisions after 0:00, and the real detection does reach it (twice: two Plays)
        self.assertTrue(robot.decisions)
        self.assertTrue(all(t >= 0 for t, _ in robot.decisions), robot.decisions)
        self.assertEqual([t for t, s in robot.decisions if s != "Normal"], [35.0, 35.0])
        # gateway: the outbox never saw a message of the history; one event per Play (the detection at 35 s)
        self.assertTrue(self.queued)
        self.assertFalse([m for m, _ in self.queued if m.get("history")])
        self.assertTrue(all(m["t"] >= 0 for m, _ in self.queued))
        self.assertEqual(sum(1 for m, alarm in self.queued if alarm and m["t"] == 35.0), 2)
        # XAI: asked only for the alarm after 0:00
        self.assertEqual(xai.asked, ["Seizure", "Seizure"])

    async def test_gateway_drops_a_history_message(self):
        await self.gateway.observe({'type': 'scenario'})
        self.current = {'history': True}
        await self.gateway.observe({'type': 'model', 'model': 'Seizure', 'p': 0.99, 'alarm': True, 'history': True})
        self.assertEqual(self.queued, [])
        self.assertEqual(self.box.depth, 0)
        self.current = {'t': 1.0}
        await self.gateway.observe({'type': 'model', 'model': 'Seizure', 'p': 0.99, 'alarm': True, 'history': False})
        self.assertEqual(self.box.depth, 1)                                 # a live alarm still goes out


class ReplayToolTests(unittest.TestCase):
    """python -m gateway.replay: the other path to the backend. Plays only the default start choice and
    never sends the history's alarm."""

    def test_replay_sends_only_the_visible_detection(self):
        api = DemoApi()
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(replay, 'verified_manifest', return_value=MANIFEST), \
                mock.patch.object(replay, 'DeviceClient', return_value=api), \
                mock.patch('pipeline.scenarios.build_scenarios', return_value=[scenario(), scenario(start="before")]), \
                mock.patch('server.model_workers.start_workers', new=mock.AsyncMock(return_value=(workers(), []))), \
                mock.patch('server.history_store.load', return_value=None), \
                mock.patch('server.history_store.save'):
            args = SimpleNamespace(api='https://api.example.com/api/v1', serial='CG-DEMO', allow_insecure=False,
                                   outbox=Path(folder) / 'outbox.sqlite', scenario='all', fast=True)
            asyncio.run(replay.play(args))
        events = api.events
        self.assertEqual(len(events), 1, events)                  # the detection at 35 s, once
        self.assertEqual(events[0]['type'], 'SEIZURE')
        self.assertEqual(events[0]['ai']['inputKind'], 'REPLAY')


class MetricsTests(unittest.IsolatedAsyncioTestCase):
    """Prometheus / logs (Loki): a history step is not a prediction and its alarm is not an alarm episode."""

    def count(self, name, model="Seizure"):
        labels = {"model": model}
        if name == "mediane_ai_detections_total":
            labels["event"] = "seizure"
        return observability.REGISTRY.get_sample_value(name, labels) or 0.0

    async def test_history_step_is_not_counted(self):
        worker = ModelWorker.__new__(ModelWorker)      # no helper process: the model call is replaced
        worker.kind = "Seizure"
        alarm = {"p": 0.95, "alarm": True, "ms": {}}
        quiet = {"p": 0.10, "alarm": False, "ms": {}}
        observability.reset_episodes()
        before = self.count("mediane_ai_detections_total"), self.count("mediane_ai_predictions_total")
        with mock.patch.object(ModelWorker, "_call", new=mock.AsyncMock(return_value=alarm)):
            await worker.step(record=False)
        self.assertEqual((self.count("mediane_ai_detections_total"), self.count("mediane_ai_predictions_total")), before)
        with mock.patch.object(ModelWorker, "_call", new=mock.AsyncMock(return_value=quiet)):
            await worker.step()
        with mock.patch.object(ModelWorker, "_call", new=mock.AsyncMock(return_value=alarm)):
            await worker.step()
        self.assertEqual(self.count("mediane_ai_detections_total"), before[0] + 1)   # a visible alarm counts


class LiveDataTests(unittest.TestCase):
    """Live data from the sensor gateway: no event start, no history, one start choice, warm-up status."""

    def test_live_scenario(self):
        sc = live_scenario()
        info = sc.info()
        self.assertTrue(info["live"])
        self.assertIsNone(info["event"])
        self.assertEqual(info["history"], 0)
        self.assertEqual(sc.start, "event")                      # a single start choice
        self.assertFalse(scenario().info()["live"])

    def test_warmup_until_first_full_input(self):
        dv = Drive(live_scenario())
        status = warmup_status(dv)
        self.assertEqual(status["Cardiac"], "warming up, 60 s of signal needed (0/60 s)")
        self.assertEqual(status["Seizure"], "warming up, 5 s of movement needed (0/5 s)")
        self.assertEqual(status["Stroke"], "warming up, waiting for the first face + voice clip")
        dv.fed.update(("Seizure", "Stroke"))
        self.assertEqual(list(warmup_status(dv)), ["Cardiac"])
        dv.fed.add("Cardiac")
        self.assertEqual(warmup_status(dv), {})

    def test_live_drive_sends_warmup_and_no_detection(self):
        import numpy as np
        from pipeline.sources import RecordingPlayer
        z250, z25 = np.zeros(12 * 250), np.full(12 * 25, 1000.0)
        sc = Scenario("Live test", "Normal", 12.0, None, "live", {}, [], False,
                      lambda: RecordingPlayer(z250, z250, z25, None, (), {}, 12.0), live=True)
        msgs = []

        async def send(m):
            msgs.append(m)
        loop = CarLoop([sc], workers(), send, [], store=False)
        s = asyncio.run(loop.run(sc, realtime=False))
        warm = [m["models"] for m in msgs if m["type"] == "warmup"]
        self.assertEqual(warm[0]["Cardiac"], "warming up, 60 s of signal needed (0/60 s)")
        self.assertIn("Seizure", warm[0])
        self.assertNotIn("Seizure", warm[-1])                    # the first 5-s block ran at 5 s
        self.assertIn("Cardiac", warm[-1])                       # 12 s < 60 s: still warming up
        self.assertFalse([m for m in msgs if m["type"] == "detection"])
        self.assertTrue(s["live"])
        self.assertEqual(s["verdict"], "LIVE (no annotated event)")


class PageTransportTests(unittest.TestCase):
    """The XAI and timing messages ride the page's only WebSocket, which follows the page's protocol:
    wss:// when the dashboard is served over https://, ws:// over http://. Nothing hard-coded."""

    def test_no_hard_coded_websocket_scheme(self):
        import re
        for name in ("app.js", "xai.js", "charts.js"):
            with open(os.path.join(ROOT, "static", name), encoding="utf-8") as f:
                code = f.read()
            self.assertNotRegex(code, r"[\"'`]wss?://", name)
            sockets = re.findall(r"new WebSocket\((.*?)\);", code)
            if name == "app.js":
                self.assertEqual(sockets, ['`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`'])
            else:
                self.assertEqual(sockets, [], name)          # no second connection


if __name__ == "__main__":
    unittest.main()
