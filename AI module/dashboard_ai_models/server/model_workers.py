"""Each model runs in its own helper process.

Why: computing the cardiac features takes about 200 ms, as long as one streaming step.
In a separate process a model never delays the live stream (the page never freezes),
and the 3 models can compute at the same time on different CPU cores.

Each helper process keeps ONE detector (with its memory: alarm counters, seizure history),
and handles the calls one after the other, in the order they were sent.
"""
import asyncio
import os
import time
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

from . import observability

MODELS = ("Cardiac", "Seizure", "Stroke")

# ---- inside the helper process
_kind = None
_detector = None


def _init(kind):
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    import warnings
    warnings.filterwarnings("ignore")
    global _kind
    _kind = kind
    # The models are loaded by the first call (_warm_up), not here: an error
    # raised in an initializer only breaks the pool, and its cause (such as a
    # failed integrity check) would never reach the server process.


def _reset():
    """New detector = empty memory, at the start of each scenario.
    Returns the seconds spent loading and verifying the model files."""
    global _detector
    from pipeline.detectors import DETECTORS
    t0 = time.perf_counter()
    _detector = DETECTORS[_kind]()
    return time.perf_counter() - t0


def _step(*args):
    return _detector.step(*args)


def _snapshot():
    """The detector's memory (alarm counters, seizure history), saved after a monitoring history."""
    return _detector.get_state()


def _restore(state):
    """New detector with the memory saved by _snapshot (a Play that starts after a monitoring history)."""
    _reset()
    _detector.set_state(state)
    return True


def _warm_up():
    """Loads the models, then makes the first MFCC call, which compiles code
    (several seconds): done at start-up, not during the demo."""
    import numpy as np
    load_s = _reset()
    if _kind == "Stroke":
        from pipeline import stroke_features as stf
        stf.f_mfcc(0.1 * np.random.default_rng(0).standard_normal(16000), 16000)
    d = _detector
    files = [d.file] + ([d.type_file] if hasattr(d, "type_file") else [])
    return {"model": _kind, "files": files, "rule": d.rule, "threshold": d.thr,
            "pid": os.getpid(), "load_s": load_s}


# ---- in the server process
class ModelWorker:
    def __init__(self, kind):
        self.kind = kind
        self.pid = None
        self.broken = False
        self.pool = ProcessPoolExecutor(max_workers=1, initializer=_init, initargs=(kind,))

    async def _call(self, fn, *args):
        try:
            return await asyncio.get_running_loop().run_in_executor(self.pool, fn, *args)
        except BrokenProcessPool:
            self.broken = True
            raise

    async def step(self, *args, record=True):
        """record=False: a step of the monitoring history (recorded data fed at full speed before 0:00):
        not counted in the Prometheus predictions / detections, never logged as an alarm episode."""
        try:
            result = await self._call(_step, *args)
        except Exception as error:
            observability.record_error(self.kind, error)
            raise
        if record:
            # Compute time reported by the worker, without the time spent queued.
            seconds = sum(v for v in result.get("ms", {}).values() if v is not None) / 1000
            observability.record_step(self.kind, result, seconds)
        return result

    async def reset(self):
        try:
            load_s = await self._call(_reset)
        except Exception as error:
            observability.record_load_failure(self.kind, error)
            self.broken = True
            raise
        observability.record_load(self.kind, load_s)
        return load_s

    async def snapshot(self):
        return await self._call(_snapshot)

    async def restore(self, state):
        return await self._call(_restore, state)

    async def warm_up(self):
        try:
            info = await self._call(_warm_up)
        except Exception as error:
            observability.record_load_failure(self.kind, error)
            self.broken = True
            raise
        self.pid = info["pid"]
        observability.record_load(self.kind, info["load_s"])
        return info

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)


async def start_workers():
    """Starts the 3 helper processes, loads the models, returns (workers, model info)."""
    workers = {k: ModelWorker(k) for k in MODELS}
    observability.WORKERS.track(workers)
    infos = await asyncio.gather(*(w.warm_up() for w in workers.values()))
    from pipeline.detectors import MODELS_DIR
    manifest = os.path.join(MODELS_DIR, "manifest.json")
    for info in infos:
        observability.record_model_files(info["model"], info["files"], manifest)
        observability.log.info("model loaded", extra={"model": info["model"]})
    # The page only needs the model description, not process details.
    return workers, [{k: v for k, v in i.items() if k not in ("pid", "load_s")} for i in infos]
