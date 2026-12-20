"""Isolated test only. A disposable Camofox default and a synthetic Android target."""
import json
import os
import subprocess
import sys
import threading
import time

import uvicorn

sys.path.insert(0, '/plugin/tests')
from probe import home, load, rpc, name
import bridge
from android import Screen
from bots.desktop import screen_registry
from tests.bots.desktop.test_bot_desktop_screen_provider import _register
from hermes_cli.web_server import app

assert str(home) == '/work/a'
manager = load()
assert rpc('stop')['running'] is False
bridge.tab = bridge.tab_id()
assert bridge.requests.post(f'{bridge.base}/tabs/{bridge.tab}/activate', json={'userId':'bench'},timeout=5).json()['ok']
bridge.dom('''(()=>{document.body.innerHTML='<h1 style="font:48px sans-serif">Camofox · test tab</h1>';document.body.style='background:#1349ab;color:white;display:grid;place-items:center;min-height:100vh;margin:0';document.documentElement.style.background='#1349ab';return true})()''')


class Additional(Screen):
    def serves(self, profile_key):
        return False  # do not compete with the default

    def watch_targets(self, profile_key):
        if profile_key != str(home):
            return {}
        return {'test': ('Android · fixture', 'v1', phone.open_rfb)}


phone=Screen(home,'/tmp/fixture','fixture')
phone.start(wait_seconds=1)
extra=Additional(home,'/tmp/fixture','fixture')
handle = _register(extra)
default = screen_registry.active()
assert default is not None and default.name == name
app.state.bound_host='127.0.0.1'
server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=8769,access_log=False,log_level='error',lifespan='off',ws='websockets-sansio'))
thread=threading.Thread(target=server.run,daemon=True)
thread.start()
try:
    for _ in range(100):
        if server.started: break
        time.sleep(.05)
    with subprocess.Popen(['node','view.mjs'],cwd='/work/ui',env=dict(os.environ,TMPDIR='/tmp'),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as ui:
        seen=[]
        assert ui.stdout and ui.stdin
        for line in ui.stdout:
            if line.strip()=='PASS': break
            method,args=json.loads(line)
            assert method in {'display.status','display.start','display.observe','display.lease.acquire','display.lease.release','display.watchList','display.watchObserve'}
            seen.append(method)
            print(json.dumps(rpc(method.removeprefix('display.'),**args)),file=ui.stdin,flush=True)
        assert ui.wait(timeout=10)==0,seen
        assert seen.count('display.watchObserve')==2 and seen.count('display.observe')>=2, seen
        assert seen.count('display.lease.acquire')==seen.count('display.lease.release')==1
        assert rpc('status')['lease']['holder']=='agent' and bridge.tab_id()==bridge.tab
        print('PASS same tab, default control and watch-only selector:',seen)
finally:
    handle.dispose();phone.stop();manager.unload()
    server.should_exit=True;thread.join(5)
