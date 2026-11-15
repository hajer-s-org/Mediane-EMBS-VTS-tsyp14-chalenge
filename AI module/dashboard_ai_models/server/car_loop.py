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

Alert identity: a new alert_id when the decision goes from Normal to an emergency, or when the winning
model changes during an emergency. A continuing alarm of the same model keeps its alert_id and is not
explained again. The explanation is computed on the winning model's latest result: the window that fired
the alarm (for seizure, the block that completed the 2-block rule).
"""
import asyncio
import math
import time

import numpy as np

from pipeline.engine import decide, hr_from_ppg
from pipeline.sources import FS_ACC, FS_CARD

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


class Drive:
    """Everything about one scenario playback: signal buffers, model results, decision, log."""

    def __init__(self, scenario):
        self.sc = scenario
        self.ecg, self.ppg = np.zeros(0), np.zeros(0)
        self.acc = []                                    # accelerometer values not yet in a block
        self.last = {m: None for m in MODELS}            # latest result of each model
        self.state = "Normal"
        self.timeline = [(0.0, "Normal")]                # (time, state) at each change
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


class CarLoop:
    def __init__(self, scenarios, workers, send, model_info, xai=None, xai_info=None):
        self.scenarios = {s.name: s for s in scenarios}
        self.order = [s.name for s in scenarios]
        self.workers, self.send, self.model_info = workers, send, model_info
        self.xai, self.xai_info = xai, xai_info or {"enabled": False}
        self.task, self.drive, self.playlist, self.results = None, None, [], []

    # ------------------------------------------------------------------ control
    def hello(self):
        return {"type": "hello", "scenarios": [s.info() for s in self.scenarios.values()],
                "models": self.model_info, "playing": self.task is not None and not self.task.done(),
                "xai": self.xai_info}

    def snapshot(self):
        """Messages a browser opened in the middle of a scenario needs to catch up."""
        dv = self.drive
        if dv is None or self.task is None or self.task.done():
            return []
        return [self._scenario_msg(dv.sc)] + dv.messages

    def play(self, names):
        if self.task and not self.task.done():
            self.task.cancel()
        self.task = asyncio.create_task(self._play(names))

    async def stop(self):
        if self.task and not self.task.done():
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        self.drive = None
        await self.send({"type": "idle", "results": self.results, "stopped": True})

    async def _play(self, names):
        self.playlist, self.results = list(names), []
        for i, name in enumerate(names):
            if i:
                await self.send({"type": "status", "text": f"Next scenario: {name}", "seconds": 4})
                await asyncio.sleep(4)
            self.results.append(await self.run(self.scenarios[name], True, i, len(names)))
        await self.send({"type": "idle", "results": self.results, "stopped": False})

    # ------------------------------------------------------------------ one scenario
    def _scenario_msg(self, sc):
        i = self.playlist.index(sc.name) if sc.name in self.playlist else 0
        return {"type": "scenario", **sc.info(), "index": i, "total": max(len(self.playlist), 1)}

    async def run(self, sc, realtime=True, index=0, total=1):
        await asyncio.gather(*(w.reset() for w in self.workers.values()))
        src = sc.make_source()
        dv = self.drive = Drive(sc)
        if not self.playlist:
            self.playlist = [sc.name]
        await self.send(self._scenario_msg(sc))
        clock = asyncio.get_running_loop().time
        next_wall = clock()
        pending = []
        n = round(sc.duration / TICK)
        for k in range(1, n + 1):
            t0 = time.perf_counter()
            d = await asyncio.to_thread(src.read, TICK) if src.realtime else src.read(TICK)
            t = dv.t = round(k * TICK, 1)
            dv.ecg = np.concatenate([dv.ecg, d["ecg"]])[-60 * FS_CARD:]
            dv.ppg = np.concatenate([dv.ppg, d["ppg"]])[-60 * FS_CARD:]
            dv.acc.extend(np.asarray(d["acc"], float).tolist())
            sensors_ms = round(1000 * (time.perf_counter() - t0), 2)
            ev = sc.event
            await self.send({"type": "signal", "t": t, "ecg": d["ecg"], "ppg": d["ppg"], "acc": d["acc"],
                             "face": [[ft, pts, label] for ft, pts, label in d["face"]],
                             "event": bool(ev and ev[0] <= t <= ev[1] + TICK)})

            jobs = []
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
                await self.send({"type": "waiting", "model": "Cardiac", "t": t,
                                 "text": f"buffering 60 s of ECG + PPG ({len(dv.ecg) // FS_CARD}/60 s)"})
            if d["clip"] is not None:
                c = d["clip"]
                clip = {key: c.get(key) for key in ("pts", "blend", "t", "audio", "sr", "label", "voice")}
                jobs.append(("Stroke", (clip,), {"healthy_recording": c.get("healthy")}))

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
        t0 = time.perf_counter()
        r["extra"].update(extra)
        dv.last[name] = r
        dv.history[name].append((t, r["p"], r["alarm"]))
        dec = decide(dv.last)
        change = None
        new_alert = None
        if dec["state"] != dv.state:
            change = {"t": t, "from": dv.state, "to": dec["state"], "by": dec["by"], "confidence": dec["confidence"]}
            if dec["group"] == "Normal":
                dv.alert_id = None
            elif group(change["from"]) != dec["group"]:  # Normal -> emergency, or another model wins
                dv.n_alerts += 1
                dv.alert_id = new_alert = f"{dv.run_id}-a{dv.n_alerts}"
            change["alert_id"] = dv.alert_id
            dv.log.append(change)
            dv.state = dec["state"]
            dv.timeline.append((t, dec["state"]))
        ms = dict(r["ms"], sensors=sensors_ms, decision=round(1000 * (time.perf_counter() - t0), 2))
        browser_extra = {k: v for k, v in r["extra"].items() if k != "type_features"}
        msgs = [{"type": "model", "model": name, "t": t, "ms": ms, "extra": browser_extra,
                 **{k: r[k] for k in ("p", "alarm", "threshold", "rule", "status", "key", "features")}},
                {"type": "decision", "t": t, **dec, "change": change, "alert_id": dv.alert_id}]
        dv.messages += msgs
        for m in msgs:
            await self.send(m)
        if new_alert and self.xai is not None:      # explained in the XAI processes, never awaited here
            dv.xai_tasks.append(asyncio.create_task(self._explain(dv, new_alert, dec, t)))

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
                if group(s) == sc.expected and b >= start:
                    detected = a
                    break
        other = [(a, s) for a, b, s in segs if s != "Normal" and not (detected is not None and a == detected)]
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
        return {"scenario": sc.name, "expected": sc.expected, "event_start": start, "final": dv.state,
                "detected_at": detected, "delay": None if detected is None else round(detected - start, 1),
                "other_alarms": other, "log": dv.log, "models": peaks, "simulated": sc.simulated,
                "duration": sc.duration, "xai": xai, "timing": timing}
