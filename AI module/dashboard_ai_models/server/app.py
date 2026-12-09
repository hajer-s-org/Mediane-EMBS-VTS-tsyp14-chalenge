"""Web server: serves the page and streams the car loop to the browser over a WebSocket.

At start-up it loads the data (all scenarios) and the 4 models (in their helper processes).
The browser commands: play one scenario, play all scenarios (both with the start choice: "event" = 0:00
at the event start, "before" = 25 s before it), stop; the robot car (start, cancel, reset, port); the
driver who receives the detections (administrator session, unit selection).
The monitoring history of every scenario is loaded from data/cache/monitoring_history/ (or computed and saved
there if missing or out of date) in the background right after start-up.
"""
import asyncio
import json
import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from gateway.dashboard import DashboardGateway, load_config
from gateway.admin_console import AdminConsole, ConsoleError
from gateway.client import DeviceClient, DeliveryError
from gateway.units import (console_api, list_units, public, remember_console_api,
                           save_unit, set_active, unit_key)
from gateway.replay import verified_manifest
from pipeline import HOWTO
from pipeline.scenarios import DEFAULT_START, ROOT, STARTS, build_scenarios, missing_data
from .car_loop import CarLoop, clean
from . import observability
from .model_workers import start_workers
from .robot_link import RobotLink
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
    # Validate exported artifacts before model workers unpickle them.
    observability.configure_logging()
    manifest = verified_manifest()
    config = load_config()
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
    app.state.manifest = manifest
    gateway = app.state.gateway = DashboardGateway(config, broadcast, manifest=manifest)
    await gateway.start()
    robot = app.state.robot = RobotLink(broadcast, cloud=cloud_of(config))
    robot.start()
    print(f"Robot link: {robot.selected} (can be changed on the page)")

    async def publish(message):
        # The gateway changes with the chosen driver. It drops the messages of the monitoring history
        # (history: True) itself: recorded data fed before 0:00 never becomes a detection.
        await app.state.gateway.observe(message)
        await broadcast(message)

    app.state.loop = CarLoop(scenarios, workers, publish, infos, xai=xai, xai_info=xai_info, robot=robot)
    app.state.controls = asyncio.Lock()
    # each scenario's monitoring history, loaded from disk or computed once, in the background
    # (a Play pressed meanwhile waits a few s)
    prepare = asyncio.create_task(_prepare(app.state.loop))
    print("Ready.")
    try:
        yield
    finally:
        prepare.cancel()
        await robot.stop()
        await app.state.loop.stop()
        await app.state.gateway.close()
        for w in workers.values():
            w.close()
        if xai is not None:
            xai.close()


def cloud_of(config):
    return config if config.get('serial') and config.get('secret') else None


# Set by environment variables, the unit cannot be changed from the page.
ENV_UNIT = ('CABINGUARD_API_URL', 'CABINGUARD_DEVICE_SERIAL', 'CABINGUARD_DEVICE_SECRET')


# Administrator session used to list the drivers (in memory only, see gateway/admin_console.py).
console = {'client': None, 'drivers': [], 'error': None, 'mfa': False}


def console_entries():
    """Drivers of the signed-in API, keyed like the keyring so both lists merge."""
    client = console['client']
    if client is None:
        return {}
    return {unit_key({'api': client.base, 'serial': d['serial']}): {**d, 'api': client.base}
            for d in console['drivers']}


def units_message(gateway):
    """The driver list for the page: name, serial and API of each unit, never a secret.

    Drivers listed by the API come first; `configured` says whether this computer
    already holds their unit's secret. Units configured here but not listed follow.
    """
    units = list_units()
    config = gateway.config
    active = unit_key(config) if config.get('api') and config.get('serial') else None
    entries = []
    listed = console_entries()
    for key, d in listed.items():
        entries.append({'key': key, 'api': d['api'], 'serial': d['serial'], 'driver': d['driver'],
                        'email': d['email'], 'setup': d['setup'], 'configured': key in units})
    for key, unit in units.items():
        if key not in listed:
            entries.append({**public(key, unit), 'configured': True})
    client = console['client']
    default_api = console_api() or (config.get('api') if config.get('api') else None)
    return {'type': 'units', 'active': active, 'locked': any(os.environ.get(n) for n in ENV_UNIT),
            'units': entries,
            'console': {'signedIn': bool(client and client.email and not console['mfa']),
                        'mfa': console['mfa'], 'email': client.email if client else None,
                        'api': client.base if client else default_api, 'error': console['error']}}


async def console_command(cmd):
    """Sign-in, authenticator code, refresh and sign-out of the administrator session."""
    kind = cmd.get('cmd')
    console['error'] = None
    try:
        if kind == 'console_login':
            api = str(cmd.get('api') or '').strip()
            client = AdminConsole(api)
            console.update(client=client, drivers=[], mfa=False)
            done = await asyncio.to_thread(client.login, str(cmd.get('email') or '').strip(),
                                           str(cmd.get('password') or ''))
            remember_console_api(client.base)
            if not done:
                console['mfa'] = True
                return
        elif kind == 'console_mfa':
            if console['client'] is None:
                raise ConsoleError('Reconnectez-vous.')
            await asyncio.to_thread(console['client'].complete_mfa, str(cmd.get('code') or '').strip())
            console['mfa'] = False
        elif kind == 'console_logout':
            if console['client'] is not None:
                await asyncio.to_thread(console['client'].logout)
            console.update(client=None, drivers=[], mfa=False)
            return
        if console['client'] is not None and not console['mfa']:
            console['drivers'] = await asyncio.to_thread(console['client'].drivers)
    except (ConsoleError, ValueError) as exc:
        console['error'] = str(exc)
        if getattr(exc, 'status', None) == 401 and kind != 'console_mfa':
            console.update(client=None, drivers=[], mfa=False)


async def add_unit(key, secret):
    """Stores the pasted secret of a listed driver's unit, once the API accepts it."""
    driver = console_entries().get(key)
    if driver is None:
        return 'Conducteur introuvable. Rafraîchissez la liste.'
    secret = secret.strip()
    try:
        client = DeviceClient(driver['api'], driver['serial'], secret)
        session = await asyncio.to_thread(client.request, 'GET', '/device/ai/session')
    except ValueError:
        return 'Ce n’est pas un secret de boîtier (43 caractères base64url).'
    except DeliveryError as exc:
        return (f'Secret refusé par l’API pour {driver["serial"]}.' if exc.status in (401, 403)
                else f'API injoignable (HTTP {exc.status or "hors ligne"}).')
    if not session.get('paired') or not session.get('associationId'):
        return f'{driver["serial"]} n’est plus associé à un conducteur.'
    save_unit({'api': driver['api'], 'serial': driver['serial'], 'secret': secret,
               'associationId': session['associationId'], 'driver': driver['driver']})
    return await select_unit(key)


async def select_unit(key):
    """Publishes for another configured unit from now on."""
    if any(os.environ.get(n) for n in ENV_UNIT):
        return 'Boîtier fixé par les variables d’environnement CABINGUARD_*.'
    loop, robot = app.state.loop, app.state.robot
    if loop.task is not None and not loop.task.done():
        return 'Arrêtez la lecture avant de changer de conducteur.'
    if robot.mode in ('warning', 'emergency'):
        return 'Impossible de changer de conducteur pendant une alerte.'
    config = list_units().get(key)
    if config is None:
        if key in console_entries():
            return 'Collez d’abord le secret du boîtier de ce conducteur.'
        return 'Boîtier inconnu. Ajoutez-le avec python -m gateway.configure.'
    old = app.state.gateway
    if old.config.get('api') and old.config.get('serial') and unit_key(old.config) == key:
        return None
    await old.close()
    gateway = app.state.gateway = DashboardGateway(dict(config), broadcast, manifest=app.state.manifest)
    await gateway.start()
    await robot.set_cloud(cloud_of(config))
    set_active(key)
    return None


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/metrics", include_in_schema=False)
def metrics():
    """Prometheus scrape endpoint. The server listens on 127.0.0.1 only (run.py);
    a deployed service must keep this port on an internal network."""
    return Response(observability.metrics_payload(),
                    media_type="text/plain; version=0.0.4; charset=utf-8")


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
    host = ws.headers.get('host', '')
    origin = ws.headers.get('origin')
    if urlsplit('http://' + host).hostname not in ('127.0.0.1', 'localhost', '::1') or (
        origin and origin not in ('http://' + host, 'https://' + host)
    ):
        await ws.close(code=1008)
        return
    await ws.accept()
    loop = app.state.loop
    q = asyncio.Queue(maxsize=600)
    await ws.send_text(encode(loop.hello()))
    await ws.send_text(encode(app.state.gateway.snapshot()))
    await ws.send_text(encode(units_message(app.state.gateway)))
    await ws.send_text(encode(app.state.robot.snapshot()))
    for m in loop.snapshot():
        q.put_nowait(encode(m))
    clients.add(q)
    sender = asyncio.create_task(_sender(ws, q))
    try:
        while True:
            cmd = json.loads(await ws.receive_text())
            start = cmd.get("start") if cmd.get("start") in STARTS else DEFAULT_START
            async with app.state.controls:
                if cmd.get("cmd") == "play" and cmd.get("scenario") in loop.order:
                    if await app.state.gateway.prepare():
                        await loop.stop()
                        loop.play([cmd["scenario"]], start)
                elif cmd.get("cmd") == "play_all":
                    if await app.state.gateway.prepare():
                        await loop.stop()
                        loop.play(loop.order, start)
                elif cmd.get("cmd") == "stop":
                    await loop.stop()
                elif cmd.get("cmd") in ("robot_start", "robot_cancel", "robot_reset"):
                    await app.state.robot.command(cmd["cmd"][len("robot_"):])
                elif cmd.get("cmd") in ("select_unit", "add_unit"):
                    unit = str(cmd.get("unit") or "")
                    problem = (await add_unit(unit, str(cmd.get("secret") or "")) if cmd["cmd"] == "add_unit"
                               else await select_unit(unit))
                    if problem:
                        await ws.send_text(encode({"type": "error", "text": problem}))
                    await broadcast(units_message(app.state.gateway))
                elif cmd.get("cmd") in ("console_login", "console_mfa", "console_refresh", "console_logout"):
                    await console_command(cmd)
                    await broadcast(units_message(app.state.gateway))
                elif cmd.get("cmd") == "robot_port":
                    await app.state.robot.select(cmd.get("port"))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        clients.discard(q)
        sender.cancel()
