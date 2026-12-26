import asyncio
import json
import socket

from bots.desktop import screen_registry, lease
from tests.bots.desktop import test_bot_desktop_screen_provider as fixtures
from tests.bots.desktop.test_bot_desktop_screen_provider import FakeScreen, _register
from tui_gateway import server

home = fixtures.home
webapp = fixtures.webapp


def rpc(method, **args):
    assert 'display.' + method in server._methods
    return server._methods['display.' + method](1, args)


class Extra(FakeScreen):
    authorized: str
    revision = '1'

    def watch_targets(self, profile_key):
        if profile_key == self.authorized:
            return {'phone': ('Android', self.revision, self.open_phone)}
        return {}

    async def open_phone(self):
        a, self.peer = socket.socketpair()
        self.peer.settimeout(2)
        self.peer.sendall(b'RFB 003.008\n')
        return await asyncio.open_connection(sock=a)


def ticket():
    data = server.dispatch({'jsonrpc':'2.0','id':1,'method':'display.watchObserve','params':{'target_id':'fake-screen/phone'}})['result']
    assert 'viewer_id' not in data
    return data['path'] + '?display_ticket=' + data['ticket']


def test_watch(home, webapp):
    import pytest
    _, client = webapp
    extra = Extra(serves=())
    extra.authorized = home
    handle = _register(extra)
    lease.acquire('holder', profile_key=home)
    try:
        url = ticket()
        with client.websocket_connect(url) as ws:
            assert ws.receive_bytes() == b'RFB 003.008\n'
            hello = b'RFB 003.008\n\1\1'
            update = b'\3' + bytes(9)
            forbidden = b'\4'+bytes(7)+b'\5'+bytes(5)+b'\6'+bytes(7)+b'\xfb'+bytes(7)
            ws.send_bytes(hello + forbidden[:4])
            ws.send_bytes(forbidden[4:] + update)
            assert extra.peer.recv(24, socket.MSG_WAITALL) == hello + update
            with pytest.raises(TimeoutError):
                extra.peer.settimeout(.1)
                extra.peer.recv(1)
            extra.revision = 'rotated'
            assert ws.receive()['code'] == 4001
        extra.peer.close()
        assert lease.viewer_may_send_input('holder', profile_key=home)
        with client.websocket_connect(url) as ws:
            assert ws.receive()['code'] == 4401
        stale = ticket()
        extra.revision = 'new'
        with client.websocket_connect(stale) as ws:
            assert ws.receive()['code'] == 4001
        stale = ticket()
    finally:
        handle.dispose()
        lease.release('holder', profile_key=home)
    replacement = _register(extra)
    try:
        with client.websocket_connect(stale) as ws:
            assert ws.receive()['code'] == 4001
    finally:
        replacement.dispose()


def test_named_requests_never_mutate_default(home):
    lease.acquire('holder', profile_key=home)
    try:
        for op in ('status', 'thumbnail', 'start', 'stop', 'observe', 'lease.acquire', 'lease.release', 'install', 'switchSandboxImage'):
            assert 'error' in rpc(op, target_id='fake-screen/phone', force=True)
        assert lease.viewer_may_send_input('holder', profile_key=home)
    finally:
        lease.release('holder', profile_key=home)


def test_shared_default_does_not_control_watch(home, webapp, tmp_path):
    _, client = webapp
    other = str(tmp_path / 'other-profile')
    extra = Extra(serves=())
    extra.authorized = home
    handle = _register(extra)
    try:
        for profile in (home, other):
            lease.bind_screen('shared', 'shared:desktop', profile_key=profile)
        lease.acquire('a', profile_key=home)
        bad = server.dispatch({'jsonrpc':'2.0','method':'display.watchObserve','id':2,
                               'params':{'target_id':'fake-screen/phone','viewer_id':'a'}})
        assert 'error' in bad
        with client.websocket_connect(ticket()) as ws:
            assert ws.receive_bytes() == b'RFB 003.008\n'
            hello = b'RFB 003.008\n\1\1'
            key = b'\4' + bytes(7)
            update = b'\3' + bytes(9)
            ws.send_bytes(hello + key + update)
            assert extra.peer.recv(24, socket.MSG_WAITALL) == hello + update
            held = lease.acquire('b', profile_key=other)
            assert lease.viewer_may_send_input('b', profile_key=home)
            ws.send_bytes(key + update)
            assert extra.peer.recv(10, socket.MSG_WAITALL) == update
        extra.peer.close()
        assert lease.get(profile_key=home).epoch == held.epoch
        assert lease.viewer_may_send_input('b', profile_key=home)
    finally:
        lease.release('b', profile_key=other)
        lease.release('a', profile_key=home)
        handle.dispose()


def test_relay():
    from hermes_cli.web_server_display_relay import DisplayAdmissions
    admissions = DisplayAdmissions()
    relay = admissions.watch('https://example.org', 'browser')
    relay.request(json.dumps({'id': 1, 'method': 'display.watchObserve'}))
    relay.reply(json.dumps({'id': 1, 'result': {'ticket': 'test', 'path': '/api/display/ws'}}))
    assert admissions.get('test') is not None


def test_scope(home):
    from agent.runtime_scope import bind_profile_scope
    from pathlib import Path
    assert rpc('watchList')['result']['targets'] == []
    extra = Extra(serves=())
    extra.authorized = home
    handle = _register(extra)
    try:
        assert screen_registry.active() is None
        assert rpc('watchList')['result']['targets'] == [{'id': 'fake-screen/phone', 'label': 'Android'}]
        assert 'error' in rpc('watchObserve', target_id='missing')
        with bind_profile_scope(Path(home).parent / 'other', hydrate_secrets=False):
            assert 'error' in rpc('watchObserve', target_id='fake-screen/phone')
        assert rpc('watchList')['result']['targets']
    finally:
        handle.dispose()
    assert rpc('watchList')['result']['targets'] == []
