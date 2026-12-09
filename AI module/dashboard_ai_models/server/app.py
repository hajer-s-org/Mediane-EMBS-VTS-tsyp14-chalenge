"""Web server: serves the page and streams the car loop to the browser over a WebSocket.

At start-up it loads the data (all scenarios) and the 4 models (in their helper processes).
The browser sends only 3 commands: play one scenario, play all scenarios (both with the start choice:
"event" = 0:00 at the event start, "before" = 25 s before it), stop.
The monitoring history of every scenario is loaded from data/cache/monitoring_history/ (or computed and saved
there if missing or out of date) in the background right after start-up.
"""
import asyncio
import json
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from pipeline import HOWTO
from pipeline.scenarios import DEFAULT_START, ROOT, STARTS, build_scenarios, missing_data
from .car_loop import CarLoop, clean
from .model_workers import start_workers
from .xai_workers import start_xai

STATIC = os.path.join(ROOT, "static")
clients = set()                       # one message queue per open browser tab


def encode(msg):
    return json.dumps(clean(msg), allow_nan=False, separators=(",", ":"))


async def broadcast(msg):
    text = encode(msg)
    for q in list(clients):
        if q.full():                  # a tab that cannot keep up loses its oldest message
            q.get_nowait()
        q.put_nowait(text)


@asynccontextmanager
async def lifespan(app):
    print("Loading the data of every scenario ...")
    scenarios = await asyncio.to_thread(build_scenarios, lambda m: print("  ", m))
    for s in scenarios:
        if s.start == DEFAULT_START:
            print(f"   {s.name:36s} {s.duration:5.0f} s  {'SIMULATED' if s.simulated else 'real recordings'}")
    no_data = missing_data()
    if no_data:
        print(f"   Optional data missing (the dashboard runs; see {HOWTO}, step 4):")
        for what, unlocks, how in no_data:
            print(f"     - {what}: {unlocks}. Get it: {how}")
    print("Loading the 4 models (one helper process per model) ...")
    try:
        workers, infos = await start_workers()
    except Exception as e:            # the helper process printed the real error above
        print(f"\nCabinGuard cannot start: a model failed to load ({type(e).__name__}: {e}).\n"
              f"The first error printed above names the cause. Most often: wrong scikit-learn / lightgbm version,\n"
              f"fix with  pip install -r requirements.txt  ({HOWTO}, 'Troubleshooting').\n", flush=True)
        raise
    for i in infos:
        print(f"   {i['model']:8s} {', '.join(i['files'])}")
    print("Starting the explanation layer (2 helper processes) ...")
    xai, xai_info = await start_xai()
    if xai is None:
        print(f"   XAI off: {xai_info['reason']}")
    else:
        missing = [k for k, v in xai_info["built"].items() if not v and k in ("seizure", "seizure_type")]
        print(f"   explained live: {', '.join(xai_info['explained'])}"
              + (f" | reference data not built for {', '.join(missing)}: run `python xai/build_global.py` "
                 f"({HOWTO}, step 5)" if missing else ""))
    app.state.loop = CarLoop(scenarios, workers, broadcast, infos, xai=xai, xai_info=xai_info)
    # each scenario's monitoring history, computed once in the background (a Play pressed meanwhile waits a few s)
    prepare = asyncio.create_task(_prepare(app.state.loop))
    print("Ready.")
    yield
    prepare.cancel()
    await app.state.loop.stop()
    for w in workers.values():
        w.close()
    if xai is not None:
        xai.close()


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"), headers={"Cache-Control": "no-store"})


async def _prepare(loop):
    count = await loop.prepare_histories()
    if count:
        print("   monitoring history: " + ", ".join(f"{n} {where}" for where, n in sorted(count.items()))
              + " (saved in data/cache/monitoring_history/)", flush=True)


async def _sender(ws, q):
    while True:
        await ws.send_text(await q.get())


@app.websocket("/ws")
async def websocket(ws: WebSocket):
    await ws.accept()
    loop = app.state.loop
    q = asyncio.Queue(maxsize=600)
    await ws.send_text(encode(loop.hello()))
    for m in loop.snapshot():
        q.put_nowait(encode(m))
    clients.add(q)
    sender = asyncio.create_task(_sender(ws, q))
    try:
        while True:
            cmd = json.loads(await ws.receive_text())
            start = cmd.get("start") if cmd.get("start") in STARTS else DEFAULT_START
            if cmd.get("cmd") == "play" and cmd.get("scenario") in loop.order:
                loop.play([cmd["scenario"]], start)
            elif cmd.get("cmd") == "play_all":
                loop.play(loop.order, start)
            elif cmd.get("cmd") == "stop":
                await loop.stop()
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        clients.discard(q)
        sender.cancel()
