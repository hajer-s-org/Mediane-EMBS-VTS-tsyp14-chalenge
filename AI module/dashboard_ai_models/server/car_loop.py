"""The car loop: plays the sensor data at its real rate and runs each model at its own pace.

Every 200 ms (one "tick"):
  1. read 0.2 s from the sensor source: 50 ECG + 50 PPG values (250 Hz), 5 accelerometer values (25 Hz)
  2. send these samples to the browser (live signals)
  3. start a model when its input is ready (in its helper process, so the stream never waits):
       seizure : every 5 s, on the 125 new accelerometer values + the heart rate
       cardiac : every 10 s, on the last 60 s of ECG + PPG (once 60 s are buffered)
       stroke  : at the end of every face + voice clip
  4. when a model answers: send its features and output, and update the final decision
  5. when the decision becomes an emergency (or the winning model changes during one), start the
     "Why this alert?" explanation in the XAI helper processes, without waiting for it

`realtime=False` (used by check_scenarios.py) runs the very same code without waiting.

Monitoring history (event scenarios, see pipeline/scenarios.py): before 0:00 on screen, the recordings
before the visible start go through the same tick code at full speed (`_history`), so every buffer and
baseline is full at 0:00. Times are in signal seconds: 0 = visible start (= Play), negative = history.
The 10-s cardiac grid and the 5-s seizure blocks are counted from the start of the recording, as before.
Detection times never include the history; an alarm raised during it is reported as an "unverified alarm"
(not a false alarm: the minutes before an ICU alarm are not annotated). The history is computed once and
saved on disk (server/history_store.py), so it is ready right after a restart; its last 30 s of signals
are sent with it, to be drawn in grey left of 0:00.

Safety: the monitoring history replays recorded data at full speed, so nothing it raises may act outside
the page. Its decisions never reach the robot car (`robot.on_decision` is only called outside the
history), its alarms are never explained by the XAI layer, its model calls are not counted in the
Prometheus detection metrics (`step(..., record=False)`), and every message it produces carries
`history: True`, which the gateway (gateway/dashboard.py, gateway/replay.py) drops before its outbox.
Tested in tests/test_history_safety.py.

Alert identity: a new alert_id when the decision goes from Normal to an emergency, or when the winning
model changes during an emergency. A continuing alarm of the same model keeps its alert_id and is not
explained again. The explanation is computed on the winning model's latest result: the window that fired
the alarm (for seizure, the block that completed the 2-block rule).
"""
import asyncio
import copy
import math
import time

import numpy as np

from pipeline.engine import decide, hr_from_ppg
from pipeline.scenarios import DEFAULT_START, SHOW_HISTORY, STARTS, TARGETS
from pipeline.sources import FS_ACC, FS_CARD

from . import history_store, observability

TICK = 0.2                      # s of data per step
CARDIAC_EVERY = 50              # ticks (10 s)
BLOCK = 5 * FS_ACC              # 125 accelerometer values = one seizure block
MODELS = ("Cardiac", "Seizure", "Stroke")
XAI_KEEP = 20                   # explanations kept so past alerts can be reopened
_run_counter = [0]


def clean(o):
    """Makes a message JSON-safe: numpy -> Python, NaN / infinity -> null, floats rounded."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    if isinstance(o, (bool, np.bool_)):
        return bool(o)
    if isinstance(o, (int, np.integer)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        f = float(o)
        return round(f, 4) if math.isfinite(f) else None
    return o


def group(state):
    return state.split(" ")[0]            # "Seizure (convulsive)" -> "Seizure"


def _stats(values):
    if not values:
        return None
    v = np.asarray(values, float)
    return {"n": int(len(v)), "p50": round(float(np.median(v)), 2), "p95": round(float(np.percentile(v, 95)), 2),
            "max": round(float(v.max()), 2)}


def public(expl):
    """The explanation as sent to the browser (keys starting with '_' stay on the server)."""
    return {k: v for k, v in expl.items() if not k.startswith("_")}


async def _quiet(msg):
    return None


def detection_times(sc, first_over, alarm_at):
    """Detection times of a scenario, in signal seconds (the monitoring history is never counted):
      play_to_alarm = confirmed alarm - 0:00 (Play)
      from_event    = confirmed alarm - annotated event start   (compared with the slide's target)
      confirm       = confirmed alarm - first window over the threshold after the event start (the rule's wait)
    Scenarios with a reference (ventricular fibrillation): the result is `from_reference` = confirmed alarm -
    the reference time (the ICU monitor alarm; < 0 = before it), and is not compared with the target."""
    start, target = sc.event[0], TARGETS.get(sc.expected)
    from_event = round(alarm_at - start, 1)
    out = {"model": sc.expected, "event_start": start, "first_over": first_over, "alarm_at": alarm_at,
           "play_to_alarm": round(alarm_at, 1), "from_event": from_event,
           "confirm": None if first_over is None else round(alarm_at - first_over, 1),
           "target": target, "within_target": bool(target and from_event <= target["seconds"]),
           "reference": None, "from_reference": None}
    if sc.reference:
        out.update(reference=sc.reference[1], from_reference=round(alarm_at - sc.reference[0], 1),
                   target=None, within_target=None)
    return out


def reference_text(dt, label):
    """'Alarm 20 s before the ICU monitor's alarm'."""
    if abs(dt) < 0.05:
        return f"Alarm at the same time as {label}"
    return f"Alarm {abs(dt):.0f} s {'before' if dt < 0 else 'after'} {label}"


def counted_from(sc):
    """Where a scenario's detection is counted from: the event start, or 0:00 for a reference scenario."""
    return 0.0 if sc.reference else sc.event[0]


def last_face(clip):
    """The last image of a camera clip with all 68 face points: {"clip": name, "t_rel": s into the clip,
    "pts": 68 x [x, y]}, or None. Shown on the page when a stroke alert is opened (never sent to the model)."""
    pts = clip.get("pts68")
    if pts is None:
        return None
    ok = np.nonzero(np.isfinite(np.asarray(pts, float)).all(axis=(1, 2)))[0]
    if not len(ok):
        return None
    k = int(ok[-1])
    return {"clip": clip.get("label"), "t_rel": float(clip["t_rel"][k]),
            "pts": np.round(np.asarray(pts[k], float), 2).tolist()}


class Drive:
    """Everything about one scenario playback: signal buffers, model results, decision, log."""

    def __init__(self, scenario):
        self.sc = scenario
        self.ecg, self.ppg = np.zeros(0), np.zeros(0)
        self.acc = []                                    # accelerometer values not yet in a block
        self.last = {m: None for m in MODELS}            # latest result of each model
        self.state = "Normal"
        self.timeline = [(-scenario.history, "Normal")]  # (time, state) at each change; < 0 = monitoring history
        self.first_over = None                           # first window of the expected model over its threshold,
                                                         # after the event start
        self.detected = None                             # confirmed expected alarm, at/after the event start
        self.log = []                                    # state changes
        self.history = {m: [] for m in MODELS}           # (time, p, alarm) of each run
        self.messages = []                               # model + decision messages (for late browsers)
        self.t = 0.0
        _run_counter[0] += 1
        self.run_id = f"r{_run_counter[0]}"
        self.alert_id, self.n_alerts = None, 0           # current alert (None while Normal)
        self.xai = {}                                    # alert_id -> latest explanation sent
        self.xai_tasks = []
        self.tick_ms, self.late_ms = [], []              # loop timing (measures that XAI never slows it)
        self.model_ms = {m: [] for m in MODELS}          # time from job start to model answer
        self.fed = set()                                 # models that have had their first full input
        self.warmup = None                               # last warm-up status sent (live data)


def warmup_status(dv):
    """Live data (no monitoring history): what each model still needs before its first full input.
    {} once every model has had one."""
    out = {}
    if "Cardiac" not in dv.fed:
        out["Cardiac"] = f"warming up, 60 s of signal needed ({min(len(dv.ecg) // FS_CARD, 60)}/60 s)"
    if "Seizure" not in dv.fed:
        out["Seizure"] = f"warming up, 5 s of movement needed ({min(len(dv.acc) // FS_ACC, 5)}/5 s)"
    if "Stroke" not in dv.fed:
        out["Stroke"] = "warming up, waiting for the first face + voice clip"
    return out


class CarLoop:
    def __init__(self, scenarios, workers, send, model_info, xai=None, xai_info=None, robot=None, store=True):
        self.robot = robot                               # link to the robot car (None in check mode)
        # (name, start choice) -> scenario; an object without a start choice counts as the default one
        self.scenarios = {(s.name, getattr(s, "start", DEFAULT_START)): s for s in scenarios}
        self.order = list(dict.fromkeys(s.name for s in scenarios))  # names, in order
        self.workers, self.send, self.model_info = workers, send, model_info
        self.xai, self.xai_info = xai, xai_info or {"enabled": False}
        self.task, self.drive, self.playlist, self.results = None, None, [], []
        self.lock = asyncio.Lock()                   # one drive (or history preparation) uses the models at a time
        self.history_cache = {}                      # (name, history s) -> monitoring history answers + model memory
        self.store = store                           # False: never read or write the saved histories (tests)

    def get(self, name, start=DEFAULT_START):
        """The scenario `name` in the start choice `start` (the default choice if unknown)."""
        return self.scenarios.get((name, start)) or self.scenarios[(name, DEFAULT_START)]

    # ------------------------------------------------------------------ control
    def hello(self):
        return {"type": "hello", "scenarios": [self.get(n).info() for n in self.order],
                "starts": [{"key": k, "label": v["label"]} for k, v in STARTS.items()], "default_start": DEFAULT_START,
                "models": self.model_info, "playing": self.task is not None and not self.task.done(),
                "xai": self.xai_info}

    def snapshot(self):
        """Messages a browser opened in the middle of a scenario needs to catch up."""
        dv = self.drive
        if dv is None or self.task is None or self.task.done():
            return []
        return [self._scenario_msg(dv.sc)] + dv.messages

    def play(self, names, start=DEFAULT_START):
        if self.task and not self.task.done():
            self.task.cancel()
        self.task = asyncio.create_task(self._play(names, start))

    async def stop(self):
        if self.task and not self.task.done():
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        self.drive = None
        await self.send({"type": "idle", "results": self.results, "stopped": True})

    async def _play(self, names, start=DEFAULT_START):
        self.playlist, self.results = list(names), []
        try:
            for i, name in enumerate(names):
                if i:
                    await self.send({"type": "status", "text": f"Next scenario: {name}", "seconds": 4})
                    await asyncio.sleep(4)
                self.results.append(await self.run(self.get(name, start), True, i, len(names)))
        except Exception as exc:
            await self.send({"type": "error", "text": f"Scenario failed: {type(exc).__name__}: {exc}"})
        finally:
            await self.send({"type": "idle", "results": self.results, "stopped": False})

    # ------------------------------------------------------------------ one scenario
    def _scenario_msg(self, sc):
        i = self.playlist.index(sc.name) if sc.name in self.playlist else 0
        return {"type": "scenario", **sc.info(), "index": i, "total": max(len(self.playlist), 1)}

    async def run(self, sc, realtime=True, index=0, total=1):
        if self.lock.locked():
            await self.send({"type": "status", "text": "Preparing the monitoring history of the scenarios (a few s) ...",
                             "seconds": 6})
        async with self.lock:                         # the helper processes serve one drive at a time
            return await self._run(sc, realtime)

    async def _run(self, sc, realtime):
        observability.reset_episodes()                # a new scenario starts with every detector out of alarm
        src = sc.make_source()
        dv = self.drive = Drive(sc)
        if not self.playlist:
            self.playlist = [sc.name]
        await self.send(self._scenario_msg(sc))
        n_hist = round(sc.history / TICK)
        if n_hist:
            await self._history(dv, src, n_hist)
        else:
            await asyncio.gather(*(w.reset() for w in self.workers.values()))
        clock = asyncio.get_running_loop().time
        next_wall = clock()
        pending = []
        for k in range(n_hist + 1, n_hist + round(sc.duration / TICK) + 1):
            t0 = time.perf_counter()
            d = await asyncio.to_thread(src.read, TICK) if src.realtime else src.read(TICK)
            t = dv.t = round(k * TICK - sc.history, 1)
            self._buffer(dv, d)
            sensors_ms = round(1000 * (time.perf_counter() - t0), 2)
            ev = sc.event
            await self.send({"type": "signal", "t": t, "ecg": d["ecg"], "ppg": d["ppg"], "acc": d["acc"],
                             # the player stamps images in recording time (history included): the page
                             # draws them in screen time (0 = Play), like the other signals
                             "face": [[round(ft - sc.history, 3), pts, label] for ft, pts, label in d["face"]],
                             "event": bool(ev and ev[0] <= t <= ev[1] + TICK)})
            jobs, waiting = self._jobs(dv, d, k)
            if waiting:
                await self.send({"type": "waiting", "model": "Cardiac", "t": t, "text": waiting})
            dv.fed.update(name for name, _, _ in jobs)
            if getattr(sc, "live", False):             # live data: warm-up status until each model's first input
                status = warmup_status(dv)
                if status != dv.warmup:
                    dv.warmup = status
                    await self.send({"type": "warmup", "t": t, "models": status})
            for name, args, extra in jobs:
                await self.send({"type": "job", "model": name, "t": t})
                job = self._job(dv, name, args, extra, t, sensors_ms)
                if realtime:
                    pending.append(asyncio.create_task(job))
                else:
                    await job                      # check mode: same order every time
            dv.tick_ms.append(1000 * (time.perf_counter() - t0))
            if realtime and not src.realtime:
                next_wall += TICK
                dv.late_ms.append(1000 * max(0.0, clock() - next_wall))     # > 0: the loop is behind schedule
                await asyncio.sleep(max(0.0, next_wall - clock()))
        await asyncio.gather(*pending)
        await asyncio.gather(*dv.xai_tasks)            # explanations finish after detection, never before it
        summary = self.summarize(dv)
        await self.send({"type": "end", "summary": summary})
        return summary

    # ------------------------------------------------------------------ one tick: buffers and model inputs
    @staticmethod
    def _buffer(dv, d):
        dv.ecg = np.concatenate([dv.ecg, d["ecg"]])[-60 * FS_CARD:]
        dv.ppg = np.concatenate([dv.ppg, d["ppg"]])[-60 * FS_CARD:]
        dv.acc.extend(np.asarray(d["acc"], float).tolist())

    @staticmethod
    def _jobs(dv, d, k):
        """The model inputs that are complete at tick k (k counts from the start of the recording, so the
        10-s cardiac grid and the 5-s seizure blocks stay where they are in the recording)."""
        jobs, waiting = [], None
        if len(dv.acc) >= BLOCK:
            block, dv.acc = np.asarray(dv.acc[:BLOCK]), dv.acc[BLOCK:]
            if d["hr"] is None:
                hr, hr_src = hr_from_ppg(dv.ppg[-10 * FS_CARD:]), "wheel PPG (last 10 s)"
            else:
                hr, hr_src = d["hr"], "sensor in the dataset (OSDB watch)"
            jobs.append(("Seizure", (block, hr), {"hr_source": hr_src}))
        if k % CARDIAC_EVERY == 0 and len(dv.ecg) >= 60 * FS_CARD:
            jobs.append(("Cardiac", (dv.ecg.copy(), dv.ppg.copy()), {}))
        elif k % CARDIAC_EVERY == 0:
            waiting = f"buffering 60 s of ECG + PPG ({len(dv.ecg) // FS_CARD}/60 s)"
        if d["clip"] is not None:
            c = d["clip"]
            clip = {key: c.get(key) for key in ("pts", "blend", "t", "audio", "sr", "label", "voice")}
            jobs.append(("Stroke", (clip,), {"healthy_recording": c.get("healthy"), "_face": last_face(c)}))
        return jobs, waiting

    # ------------------------------------------------------------------ monitoring history
    async def _history(self, dv, src, n_hist):
        """Feeds the recordings before the visible start to the models at full speed (same tick code, same
        models), so every buffer and baseline is full at 0:00. Computed once per scenario: the model answers
        and the models' memory at the end are kept (in memory and on disk, see history_store.py), and replayed /
        restored at the next Play (the answers are the same: same data, same models, same code). Alarms raised
        here are reported as unverified alarms. The last SHOW_HISTORY s of signals go with the 'done' message."""
        sc, t_start = dv.sc, time.perf_counter()
        send = self._sender(dv)
        key = (sc.name, sc.history)
        cache = self.history_cache.get(key)
        source = "memory"
        if cache is None and self.store:
            cache = await asyncio.to_thread(history_store.load, sc)
            source = "disk"
            if cache is not None:
                self.history_cache[key] = cache
        await send({"type": "history", "stage": "start", "seconds": sc.history, "cached": cache is not None})
        if cache is None:
            await asyncio.gather(*(w.reset() for w in self.workers.values()))
        queued = []                                   # (task or cached answer, model, extra, t), in time order
        replay = None if cache is None else {m: list(v) for m, v in cache["results"].items()}
        tail = {"ecg": [], "ppg": [], "acc": []}       # the last SHOW_HISTORY s of signals, drawn in grey
        for k in range(1, n_hist + 1):
            d = src.read(TICK)
            t = dv.t = round(k * TICK - sc.history, 1)
            self._buffer(dv, d)
            if t > -SHOW_HISTORY + 1e-6:
                for s in tail:
                    tail[s].append(np.asarray(d[s], float))
            for name, args, extra in self._jobs(dv, d, k)[0]:
                if replay is not None:
                    queued.append((copy.deepcopy(replay[name].pop(0)), name, extra, t))
                else:                                 # the 3 helper processes compute in parallel
                    queued.append((asyncio.ensure_future(self.workers[name].step(*args, record=False)), name, extra, t))
        record = {m: [] for m in MODELS}
        for job, name, extra, t in queued:            # handled in time order, as during a drive
            r = job if replay is not None else await job
            if replay is None:
                record[name].append(copy.deepcopy(r))
            await self._handle(dv, name, r, extra, t, None, history=True)
        if cache is None:
            states = await asyncio.gather(*(self.workers[m].snapshot() for m in MODELS))
            cache = self.history_cache[key] = {"results": record, "states": dict(zip(MODELS, states))}
            source = "computed"
            if self.store:
                await asyncio.to_thread(history_store.save, sc, cache)
        else:
            await asyncio.gather(*(self.workers[m].restore(cache["states"][m]) for m in MODELS))
        alarms = [c for c in dv.log if c["t"] < 0 and c["to"] != "Normal" and group(c["to"]) != group(c["from"])]
        msg = {"type": "history", "stage": "done", "seconds": sc.history, "state": dv.state,
               "alarms": [{"t": c["t"], "state": c["to"]} for c in alarms],
               "runs": {m: len(dv.history[m]) for m in MODELS}, "compute_s": round(time.perf_counter() - t_start, 2),
               "source": source}
        dv.messages.append(msg)
        shown = {s: np.concatenate(v) if v else np.zeros(0) for s, v in tail.items()}
        await send({**msg, "tail": {"t_end": 0.0, "seconds": min(sc.history, SHOW_HISTORY), **shown}})

    def _sender(self, dv):
        """Messages go to the browser only for the drive on screen (not for a history being prepared)."""
        return self.send if dv is self.drive else _quiet

    async def prepare_histories(self):
        """Loads (from disk) or computes every scenario's monitoring history once, in the background after
        start-up, so that the first Play starts at once. A Play pressed meanwhile waits for the scenario being
        prepared. Returns how many came from where: {"disk": n, "computed": n}."""
        count = {}
        for sc in self.scenarios.values():
            if sc.history and (sc.name, sc.history) not in self.history_cache:
                async with self.lock:
                    if (sc.name, sc.history) in self.history_cache:
                        continue
                    # a Drive that is not self.drive: nothing is sent to the browser
                    dv = Drive(sc)
                    await self._history(dv, sc.make_source(), round(sc.history / TICK))
                    where = dv.messages[-1]["source"]
                    count[where] = count.get(where, 0) + 1
        return count

    # ------------------------------------------------------------------ one model answer
    async def _job(self, dv, name, args, extra, t, sensors_ms):
        t_job = time.perf_counter()
        try:
            r = await self.workers[name].step(*args)
        except Exception as e:                       # show the problem, keep the drive going
            await self.send({"type": "error", "text": f"{name} model failed at {t:.0f} s: {type(e).__name__}: {e}"})
            return
        if dv is not self.drive:                     # the scenario was changed meanwhile
            return
        dv.model_ms[name].append(1000 * (time.perf_counter() - t_job))
        await self._handle(dv, name, r, extra, t, sensors_ms)

    async def _handle(self, dv, name, r, extra, t, sensors_ms, history=False):
        t0 = time.perf_counter()
        r["extra"].update(extra)
        dv.last[name] = r
        dv.history[name].append((t, r["p"], r["alarm"]))
        sc = dv.sc
        if (not history and name == sc.expected and sc.event and t > counted_from(sc) and r["over"]
                and dv.first_over is None):
            dv.first_over = t                         # first window over the threshold that saw the event
        dec = decide(dv.last)
        change = None
        new_alert = None
        if dec["state"] != dv.state:
            change = {"t": t, "from": dv.state, "to": dec["state"], "by": dec["by"], "confidence": dec["confidence"],
                      "history": history}
            if dec["group"] == "Normal":
                dv.alert_id = None
            elif group(change["from"]) != dec["group"]:  # Normal -> emergency, or another model wins
                dv.n_alerts += 1
                dv.alert_id = new_alert = f"{dv.run_id}-a{dv.n_alerts}"
            change["alert_id"] = dv.alert_id
            dv.log.append(change)
            dv.state = dec["state"]
            dv.timeline.append((t, dec["state"]))
            if self.robot and not history:            # the monitoring history never moves the robot car
                self.robot.on_decision(dec, t)
        ms = dict(r["ms"], sensors=sensors_ms, decision=round(1000 * (time.perf_counter() - t0), 2))
        browser_extra = {k: v for k, v in r["extra"].items() if k != "type_features" and not k.startswith("_")}
        decision = {"type": "decision", "t": t, **dec, "change": change, "alert_id": dv.alert_id, "history": history}
        if new_alert and not history and dec["by"] == "Stroke" and dv.last["Stroke"]:
            decision["trigger_face"] = dv.last["Stroke"]["extra"].get("_face")   # the clip behind the alert
        msgs = [{"type": "model", "model": name, "t": t, "ms": ms, "extra": browser_extra, "history": history,
                 **{k: r[k] for k in ("p", "alarm", "threshold", "rule", "status", "key", "features", "over", "confirm")}},
                decision]
        det = self._detection(dv, change) if change and not history else None
        if det:
            msgs.append(det)
        dv.messages += msgs
        send = self._sender(dv)
        for m in msgs:
            await send(m)
        # explained in the XAI processes, never awaited here (alarms of the monitoring history are not explained)
        if new_alert and self.xai is not None and not history:
            dv.xai_tasks.append(asyncio.create_task(self._explain(dv, new_alert, dec, t)))

    @staticmethod
    def _detection(dv, change):
        """The expected alarm starts at or after the annotated event start (or after 0:00 for a scenario with
        a reference): the detection message (once)."""
        sc = dv.sc
        if (not sc.event or dv.detected is not None or change["t"] < counted_from(sc)
                or group(change["to"]) != sc.expected or group(change["from"]) == sc.expected):
            return None
        dv.detected = change["t"]
        return {"type": "detection", **detection_times(sc, dv.first_over, change["t"])}

    # ------------------------------------------------------------------ "Why this alert?"
    def _xai_context(self, dv, alert_id, dec, t):
        """Plain snapshot of the alert: the winning model's result for the window that fired it, its recent
        history (for the rule trace), every model's latest score (for the arbitration) and the data source."""
        model = dec["by"]
        r = dv.last[model]
        return {"alert_id": alert_id, "model": model, "t": t, "scenario": dv.sc.name,
                "sources": dict(dv.sc.sources), "simulated": dv.sc.simulated,
                "result": {"p": r["p"], "alarm": r["alarm"], "threshold": r["threshold"], "rule": r["rule"],
                           "status": r["status"], "extra": dict(r["extra"])},
                "history": [list(h) for h in dv.history[model][-12:]],
                "decision": {k: dec[k] for k in ("state", "group", "confidence", "by", "candidates")},
                "models": {m: None if dv.last[m] is None else
                           {"p": dv.last[m]["p"], "alarm": dv.last[m]["alarm"], "threshold": dv.last[m]["threshold"]}
                           for m in MODELS}}

    async def _explain(self, dv, alert_id, dec, t):
        model = dec["by"]
        features = dict(dv.last[model]["features"])
        ctx = self._xai_context(dv, alert_id, dec, t)
        t0 = time.perf_counter()
        try:
            fast = await self.xai.explain_fast(model, features, ctx)
            fast["timing_ms"]["since_alert"] = round(1000 * (time.perf_counter() - t0), 1)
            await self._send_xai(dv, fast)
            full = await self.xai.explain_full(model, features, ctx, fast)
            full["timing_ms"]["since_alert"] = round(1000 * (time.perf_counter() - t0), 1)
            full["timing_ms"]["fast_since_alert"] = fast["timing_ms"]["since_alert"]
            await self._send_xai(dv, full)
        except Exception as e:                       # an explanation problem never stops the drive
            await self.send({"type": "error", "text": f"XAI for {model} at {t:.0f} s failed: {type(e).__name__}: {e}"})

    async def _send_xai(self, dv, expl):
        msg = clean(public(expl))
        dv.xai[expl["alert_id"]] = msg
        while len(dv.xai) > XAI_KEEP:
            dv.xai.pop(next(iter(dv.xai)))
        if dv is self.drive:
            dv.messages.append(msg)
            await self.send(msg)

    # ------------------------------------------------------------------ result of one scenario
    def summarize(self, dv):
        """Expected event vs what the system decided (used for the check table and the page)."""
        sc = dv.sc
        start = sc.event[0] if sc.event else None
        segs = []                                        # (from, to, state) periods of the final decision
        for i, (a, s) in enumerate(dv.timeline):
            b = dv.timeline[i + 1][0] if i + 1 < len(dv.timeline) else sc.duration
            if b > a or i == len(dv.timeline) - 1:       # skip states replaced within the same tick
                segs.append((a, b, s))
        detected = None
        if start is not None:
            for a, b, s in segs:
                if group(s) == sc.expected and b >= counted_from(sc):
                    detected = a
                    break
        alarms, prev = [], "Normal"                      # alarm onsets (into a new group), except the detection
        for a, b, s in segs:
            if s != "Normal" and group(s) != group(prev) and not (detected is not None and a == detected):
                alarms.append((a, s))
            prev = s
        unverified = [(a, s) for a, s in alarms if a < 0]               # during the monitoring history
        other = [(a, s) for a, s in alarms if a >= 0]
        target = TARGETS.get(sc.expected)
        reference = None
        if getattr(sc, "live", False):                  # nobody annotated the live data: no verdict
            verdict = "LIVE (no annotated event)"
        elif start is None:
            verdict = "PASS" if not alarms else "FAIL (false alarm)"
        elif detected is None:
            verdict = "MISSED"
        elif sc.reference:                               # not a detection time: relative to the ICU alarm
            reference = round(detected - sc.reference[0], 1)
            verdict = reference_text(reference, sc.reference[1])
        elif detected < start:
            verdict = "ALARM BEFORE EVENT"            # already on at the event start: not a detection
        else:
            verdict = "PASS" if detected - start <= target["seconds"] else "FAIL (slower than the target)"
        counted = detected is not None and detected >= counted_from(sc)
        times = detection_times(sc, dv.first_over, detected) if counted else None
        peaks = {}
        for m in MODELS:
            h = dv.history[m]
            before = [p for t, p, _ in h if start is None or t < start]
            after = [p for t, p, _ in h if start is not None and t >= start]
            peaks[m] = {"runs": len(h), "alarms": sum(a for _, _, a in h),
                        "max_before": max(before) if before else None, "max_after": max(after) if after else None}
        xai = []
        for aid, e in dv.xai.items():
            held = [r for r in e["rules"]["items"] if r["holds"]]
            xai.append({"alert_id": aid, "t": e["t"], "model": e["model"], "stage": e["stage"],
                        "top3": [(c["label"], c["contribution"], c["strength"]) for c in e["shap"]["contributions"][:3]],
                        "units": e["shap"]["units"], "rules": [(r["id"], r["outcome"]) for r in held],
                        "counterfactual": e["counterfactual"].get("status"), "agreement": e["agreement"]["label"],
                        "sub": None if not e.get("sub") else {"type": e["sub"]["type"], "p_aura": e["sub"]["p_aura"]},
                        "fast_ms": e["timing_ms"].get("fast_since_alert", e["timing_ms"].get("since_alert")),
                        "full_ms": e["timing_ms"].get("since_alert") if e["stage"] == "full" else None,
                        "compute_ms": {k: e["timing_ms"].get(k) for k in ("shap", "fast_total", "counterfactual", "full_total")}})
        timing = {"tick_ms": _stats(dv.tick_ms), "late_ms": _stats(dv.late_ms),
                  "model_ms": {m: _stats(v) for m, v in dv.model_ms.items()}}
        return {"scenario": sc.name, "start": sc.start, "start_text": STARTS[sc.start]["label"],
                "expected": sc.expected, "event_start": start, "final": dv.state,
                "detected_at": detected, "delay": None if detected is None else round(detected - start, 1),
                "play_to_alarm": None if detected is None else round(detected, 1),
                "reference": list(sc.reference) if sc.reference else None, "from_reference": reference,
                "first_over": dv.first_over, "confirm": times["confirm"] if times else None,
                "target": None if sc.reference else target, "verdict": verdict, "history": sc.history,
                "unverified_alarms": unverified, "other_alarms": other, "log": dv.log, "models": peaks, "simulated": sc.simulated,
                "duration": sc.duration, "xai": xai, "timing": timing, "live": getattr(sc, "live", False)}
