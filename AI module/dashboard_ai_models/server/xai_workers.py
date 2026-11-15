"""Two helper processes for the "Why this alert?" explanations, separate from the model workers.

    fast : SHAP, rule check, range check, arbitration, text -> first "xai" message (stage "fast")
    full : counterfactual + method-agreement badge           -> second "xai" message (stage "full")

Why separate processes: an explanation never runs in the 200 ms loop or in a model's helper process, so it
cannot delay the stream or any model's next prediction. Why two: a slow counterfactual (time budget 1.5 s)
never delays the fast explanation of the next alert. Each process loads the same model files (read-only).

CABINGUARD_XAI=0 turns the layer off (used to measure that detection timings do not change).
"""
import asyncio
import os
from concurrent.futures import ProcessPoolExecutor


def enabled():
    return os.environ.get("CABINGUARD_XAI", "1").strip() != "0"


# ---- inside a helper process
def _init():
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    import warnings
    warnings.filterwarnings("ignore")


def _warm_up():
    """Load every explainer now (model files + artifacts), not at the first alert."""
    from xai import registry
    for m in registry.FACTORIES:
        registry.get(m)
    return registry.info()


def _fast(model, features, context):
    from xai import registry
    return registry.explain_fast(model, features, context)


def _full(model, features, context, fast):
    from xai import registry
    return registry.explain_full(model, features, context, fast)


# ---- in the server process
class XaiWorkers:
    def __init__(self):
        self.fast = ProcessPoolExecutor(max_workers=1, initializer=_init)
        self.full = ProcessPoolExecutor(max_workers=1, initializer=_init)

    async def _call(self, pool, fn, *args):
        return await asyncio.get_running_loop().run_in_executor(pool, fn, *args)

    async def warm_up(self):
        info, _ = await asyncio.gather(self._call(self.fast, _warm_up), self._call(self.full, _warm_up))
        return info

    async def explain_fast(self, model, features, context):
        return await self._call(self.fast, _fast, model, features, context)

    async def explain_full(self, model, features, context, fast):
        return await self._call(self.full, _full, model, features, context, fast)

    def close(self):
        for p in (self.fast, self.full):
            p.shutdown(wait=False, cancel_futures=True)


async def start_xai():
    """Returns (workers or None, info for the browser)."""
    if not enabled():
        return None, {"enabled": False, "reason": "turned off (CABINGUARD_XAI=0)"}
    w = XaiWorkers()
    info = await w.warm_up()
    return w, info
