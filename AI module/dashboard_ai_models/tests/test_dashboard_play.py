"""Exercise a browser Play command through the WebSocket and signed-gateway hook."""
import asyncio
import importlib
import json
import socket
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import uvicorn
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from gateway.client import DeliveryError
from gateway.outbox import Outbox
from gateway.units import unit_key
from server.car_loop import CarLoop
from test_dashboard_gateway import DemoApi


class Playback:
    def __init__(self, scenarios, workers, send, infos, robot=None, **_):
        self.send = send
        self.scenarios = {'Stroke': None}
        self.order = ['Stroke']
        self.task = None

    def hello(self):
        return {'type': 'hello', 'scenarios': [], 'models': [], 'playing': False}

    def snapshot(self):
        return []

    async def prepare_histories(self):
        return {}

    def play(self, names, start=None):
        async def run():
            await self.send({'type': 'scenario', 'name': names[0]})
            await self.send({'type': 'model', 'model': 'Stroke', 'p': 0.98, 'alarm': True})
        self.task = asyncio.create_task(run())

    async def stop(self):
        if self.task:
            await self.task
        await self.send({'type': 'idle'})


class FakeConsole:
    """The administrator session: two drivers, one of them new to this computer."""
    def __init__(self, api):
        self.base, self.email = api.rstrip('/'), None

    def login(self, email, password):
        if password != 'right':
            from gateway.admin_console import ConsoleError
            raise ConsoleError('Email, mot de passe ou code incorrect.', 401)
        self.email = email
        return True

    def drivers(self):
        return [{'serial': 'CG-TWO', 'label': 'Two', 'driver': 'Bilel', 'email': 'b@x.test', 'setup': 'CONNECTED'},
                {'serial': 'CG-NEW', 'label': 'New', 'driver': 'Nour', 'email': 'n@x.test', 'setup': 'NETWORK_PENDING'}]

    def logout(self):
        self.email = None


class RefusingApi:
    def request(self, method, route, payload=None):
        raise DeliveryError(401)


class DashboardPlayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.api = DemoApi()
        self.other = DemoApi()
        self.other.association = 'pair-b'
        self.fresh = DemoApi()
        self.fresh.association = 'pair-new'
        apis = {'CG-DEMO': self.api, 'CG-TWO': self.other, 'CG-NEW': self.fresh}

        def device_client(api, serial, secret, **_):
            return RefusingApi() if secret == 'wrong-secret' else apis[serial]
        self.box = Outbox(Path(self.folder.name) / 'queue.sqlite')
        boxes = {}

        def outbox(path):
            # The first unit keeps self.box; every other unit gets its own queue.
            if path.name not in boxes:
                boxes[path.name] = Outbox(Path(self.folder.name) / path.name) if boxes else self.box
            return boxes[path.name]

        self.module = importlib.import_module('server.app')
        config = {'api': 'https://api.example.com/api/v1', 'serial': 'CG-DEMO',
                  'secret': 'private-test-secret', 'associationId': 'pair-a', 'driver': 'Amira'}
        second = {'api': 'https://api.example.com/api/v1', 'serial': 'CG-TWO',
                  'secret': 'second-test-secret', 'associationId': 'pair-b', 'driver': 'Bilel'}
        self.keys = [unit_key(config), unit_key(second)]
        self.activated = []
        self.stored = dict(zip(self.keys, (config, second)))

        def save(unit):
            self.stored[unit_key(unit)] = unit
            return unit_key(unit)
        manifest = {model: {'sha256': 'a' * 64} for model in ('Cardiac', 'Seizure', 'Stroke')}
        self.patches = [
            patch.object(self.module, 'verified_manifest', return_value=manifest),
            patch.object(self.module, 'build_scenarios', return_value=[]),
            patch.object(self.module, 'start_workers', new=AsyncMock(return_value=({}, []))),
            patch.object(self.module, 'start_xai', new=AsyncMock(return_value=(None, {'enabled': False, 'reason': 'test'}))),
            patch.object(self.module, 'CarLoop', Playback),
            patch.dict('os.environ', {'ROBOT_PORT': 'off'}),
            patch.object(self.module, 'load_config', return_value=config),
            patch.object(self.module, 'list_units', side_effect=lambda: dict(self.stored)),
            patch.object(self.module, 'save_unit', side_effect=save),
            patch.object(self.module, 'AdminConsole', FakeConsole),
            patch.object(self.module, 'DeviceClient', side_effect=device_client),
            patch.object(self.module, 'console_api', return_value=None),
            patch.object(self.module, 'remember_console_api'),
            patch.object(self.module, 'set_active', side_effect=self.activated.append),
            patch('gateway.dashboard.verified_manifest', return_value=manifest),
            patch('gateway.dashboard.DeviceClient', side_effect=device_client),
            patch('gateway.dashboard.Outbox', side_effect=outbox),
        ]
        for item in self.patches:
            item.start()
        self.module.console.update(client=None, drivers=[], error=None, mfa=False)
        self.listener = socket.socket()
        self.listener.bind(('127.0.0.1', 0))
        self.listener.setblocking(False)
        self.address = f'127.0.0.1:{self.listener.getsockname()[1]}'
        self.server = uvicorn.Server(uvicorn.Config(self.module.app, log_level='error', lifespan='on'))
        self.task = asyncio.create_task(self.server.serve(sockets=[self.listener]))
        for _ in range(100):
            if self.server.started:
                break
            if self.task.done():
                await self.task
            await asyncio.sleep(0.02)
        self.assertTrue(self.server.started)

    async def asyncTearDown(self):
        self.server.should_exit = True
        await asyncio.wait_for(self.task, 5)
        self.listener.close()
        for item in reversed(self.patches):
            item.stop()
        self.folder.cleanup()

    async def opened(self, ws):
        """Reads the greeting: hello, gateway, then the driver list."""
        self.assertEqual(json.loads(await ws.recv())['type'], 'hello')
        self.assertTrue(json.loads(await ws.recv())['connected'])
        units = json.loads(await ws.recv())
        self.assertEqual(units['type'], 'units')
        return units

    async def next_of(self, ws, kind, check=lambda m: True):
        async def wait():
            while True:
                message = json.loads(await ws.recv())
                self.assertNotIn('test-secret', json.dumps(message))
                if message['type'] == kind and check(message):
                    return message
        return await asyncio.wait_for(wait(), 5)

    async def test_browser_play_delivers_and_reports_receipt(self):
        async with connect(f'ws://{self.address}/ws', origin=f'http://{self.address}') as ws:
            await self.opened(ws)
            await ws.send(json.dumps({'cmd': 'play', 'scenario': 'Stroke'}))
            async def receive_delivery():
                while True:
                    message = json.loads(await ws.recv())
                    self.assertNotIn('private-test-secret', json.dumps(message))
                    if message['type'] == 'gateway' and message['sent'] == 1:
                        return message
            receipt = await asyncio.wait_for(receive_delivery(), 5)
            self.assertEqual(receipt['pending'], 0)
            self.assertEqual(self.api.events[0]['ai']['inputKind'], 'REPLAY')
            self.assertEqual(self.api.events[0]['ai']['associationId'], 'pair-a')
            await ws.send(json.dumps({'cmd': 'stop'}))

    async def test_page_lists_the_drivers_without_their_secrets(self):
        async with connect(f'ws://{self.address}/ws', origin=f'http://{self.address}') as ws:
            units = await self.opened(ws)
        self.assertEqual(units['active'], self.keys[0])
        self.assertFalse(units['locked'])
        self.assertEqual([(u['driver'], u['serial']) for u in units['units']],
                         [('Amira', 'CG-DEMO'), ('Bilel', 'CG-TWO')])
        self.assertNotIn('test-secret', json.dumps(units))

    async def test_chosen_driver_receives_the_next_detections(self):
        async with connect(f'ws://{self.address}/ws', origin=f'http://{self.address}') as ws:
            await self.opened(ws)
            await ws.send(json.dumps({'cmd': 'select_unit', 'unit': self.keys[1]}))
            units = await self.next_of(ws, 'units')
            self.assertEqual(units['active'], self.keys[1])
            self.assertEqual(self.activated, [self.keys[1]])
            await ws.send(json.dumps({'cmd': 'play', 'scenario': 'Stroke'}))
            await self.next_of(ws, 'gateway', lambda m: m['serial'] == 'CG-TWO' and m['sent'] == 1)
            await ws.send(json.dumps({'cmd': 'stop'}))
        self.assertEqual(self.api.events, [])
        self.assertEqual(self.other.events[0]['ai']['associationId'], 'pair-b')

    async def test_driver_cannot_change_during_playback_or_to_an_unknown_unit(self):
        async with connect(f'ws://{self.address}/ws', origin=f'http://{self.address}') as ws:
            await self.opened(ws)
            await ws.send(json.dumps({'cmd': 'select_unit', 'unit': 'not-a-unit'}))
            self.assertIn('inconnu', (await self.next_of(ws, 'error'))['text'])
            loop = self.module.app.state.loop
            loop.task = asyncio.create_task(asyncio.sleep(30))   # a scenario still playing
            try:
                await ws.send(json.dumps({'cmd': 'select_unit', 'unit': self.keys[1]}))
                self.assertIn('Arrêtez', (await self.next_of(ws, 'error'))['text'])
                self.assertEqual((await self.next_of(ws, 'units'))['active'], self.keys[0])
            finally:
                loop.task.cancel()
                loop.task = None
        self.assertEqual(self.activated, [])

    async def test_signed_in_admin_lists_drivers_and_pastes_a_new_secret_once(self):
        new_key = unit_key({'api': 'https://api.example.com/api/v1', 'serial': 'CG-NEW'})
        async with connect(f'ws://{self.address}/ws', origin=f'http://{self.address}') as ws:
            await self.opened(ws)
            await ws.send(json.dumps({'cmd': 'console_login', 'api': 'https://api.example.com/api/v1',
                                      'email': 'admin@x.test', 'password': 'wrong'}))
            refused = await self.next_of(ws, 'units')
            self.assertFalse(refused['console']['signedIn'])
            self.assertIn('mot de passe', refused['console']['error'])

            await ws.send(json.dumps({'cmd': 'console_login', 'api': 'https://api.example.com/api/v1',
                                      'email': 'admin@x.test', 'password': 'right'}))
            listed = await self.next_of(ws, 'units')
            self.assertNotIn('right', json.dumps(listed))
            self.assertTrue(listed['console']['signedIn'])
            by_serial = {u['serial']: u for u in listed['units']}
            self.assertEqual(sorted(by_serial), ['CG-DEMO', 'CG-NEW', 'CG-TWO'])
            self.assertTrue(by_serial['CG-TWO']['configured'])     # listed and already stored here
            self.assertFalse(by_serial['CG-NEW']['configured'])

            await ws.send(json.dumps({'cmd': 'select_unit', 'unit': new_key}))
            self.assertIn('Collez', (await self.next_of(ws, 'error'))['text'])
            await ws.send(json.dumps({'cmd': 'add_unit', 'unit': new_key, 'secret': 'wrong-secret'}))
            self.assertIn('refusé', (await self.next_of(ws, 'error'))['text'])
            self.assertNotIn(new_key, self.stored)

            await ws.send(json.dumps({'cmd': 'add_unit', 'unit': new_key, 'secret': 'nour-test-secret'}))
            chosen = await self.next_of(ws, 'units', lambda m: m['active'] == new_key)
            self.assertTrue({u['serial']: u for u in chosen['units']}['CG-NEW']['configured'])
            self.assertEqual(self.stored[new_key]['associationId'], 'pair-new')
            self.assertEqual(self.stored[new_key]['driver'], 'Nour')
            await ws.send(json.dumps({'cmd': 'play', 'scenario': 'Stroke'}))
            await self.next_of(ws, 'gateway', lambda m: m['serial'] == 'CG-NEW' and m['sent'] == 1)
            await ws.send(json.dumps({'cmd': 'stop'}))

            await ws.send(json.dumps({'cmd': 'console_logout'}))
            out = await self.next_of(ws, 'units', lambda m: not m['console']['signedIn'])
            self.assertEqual(sorted(u['serial'] for u in out['units']), ['CG-DEMO', 'CG-NEW', 'CG-TWO'])
        self.assertEqual(self.fresh.events[0]['ai']['associationId'], 'pair-new')

    async def test_unrelated_website_cannot_trigger_demo(self):
        with self.assertRaises(InvalidStatus):
            async with connect(f'ws://{self.address}/ws', origin='https://unrelated.example'):
                pass
        self.assertEqual(self.api.events, [])


class PlaybackFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_source_failure_reaches_browser_and_finishes_playback(self):
        messages = []

        async def send(message):
            messages.append(message)

        def unavailable_source():
            raise RuntimeError('Recording unavailable')

        loop = CarLoop([SimpleNamespace(name='Broken', make_source=unavailable_source)], {}, send, [])
        await loop._play(['Broken'])
        self.assertEqual([m['type'] for m in messages], ['error', 'idle'])
        self.assertIn('Recording unavailable', messages[0]['text'])


if __name__ == '__main__':
    unittest.main()
