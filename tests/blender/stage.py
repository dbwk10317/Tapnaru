# SPDX-License-Identifier: GPL-3.0-or-later
"""진짜 블렌더를 임시 설정으로 켜고 애드온의 상대 노릇을 한다."""
import base64
import hashlib
import hmac
import json
import os
import queue
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE.parent.parent / 'addons' / 'blender'
BLENDER = os.environ.get('BLENDER', r'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe')


def proof(key, who, first, second):
    return base64.urlsafe_b64encode(hmac.new(key.encode(), '\n'.join(('deck.link.1', who, first, second)).encode(), hashlib.sha256).digest()).rstrip(b'=').decode()


def install(folder):
    """애드온을 묶어 임시 설정에 설치한다. 사용자의 설정은 건드리지 않는다."""
    folder = Path(folder); shutil.rmtree(folder, ignore_errors=True); (folder / 'user').mkdir(parents=True)
    env = {**os.environ, 'BLENDER_USER_RESOURCES': str(folder / 'user')}
    def run(*args):
        r = subprocess.run([BLENDER, *args], env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout
    package = folder / 'deck_link.zip'
    run('--command', 'extension', 'build', '--source-dir', str(SOURCE), '--output-filepath', str(package))
    run('--command', 'extension', 'install-file', '-r', 'user_default', '-e', str(package))
    run('-b', '--python-expr', 'import bpy; bpy.context.preferences.view.show_splash=False; bpy.ops.wm.save_userpref()')
    return package


class Line:
    def __init__(self, s):
        self.s, self.got = s, queue.Queue()
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.lines = s.makefile('rb')
    def start(self): threading.Thread(target=self._read, daemon=True).start()
    def _read(self):
        try:
            for line in self.lines: self.got.put((time.perf_counter(), json.loads(line)))
        except (OSError, ValueError): pass
        self.got.put((time.perf_counter(), None))
    def one(self): return json.loads(self.lines.readline())
    def send(self, m): self.s.sendall(json.dumps(m).encode() + b'\n')


class Stage:
    """켜 둔 블렌더 하나"""
    def __init__(self, folder, simulate=True, args=()):
        self.folder = Path(folder); self.key = secrets.token_urlsafe(24); self.told = []; self.ids = 0
        self.door = socket.create_server(('127.0.0.1', 0)); self.test = socket.create_server(('127.0.0.1', 0))
        self.link = self.folder / 'link.json'; self.write()
        env = {**os.environ, 'BLENDER_USER_RESOURCES': str(self.folder / 'user'), 'DECK_LINK': str(self.link), 'DECK_TEST': str(self.test.getsockname()[1])}
        self.process = subprocess.Popen([BLENDER, '--window-geometry', '100', '100', '1280', '800', *(['--enable-event-simulate'] if simulate else []), *args, '-P', str(HERE / 'inside.py')], env=env,
                                        stdout=open(self.folder / 'blender.txt', 'w', encoding='utf-8'), stderr=subprocess.STDOUT)
        self.test.settimeout(30); self.inner = Line(self.test.accept()[0]); self.inner.start()
        self.join()
    def write(self, port=None): self.link.write_text(json.dumps({'port': port or self.door.getsockname()[1], 'key': self.key}), encoding='utf-8')
    def join(self, key=None):
        """애드온이 이어 오기를 기다려 인사한다."""
        self.door.settimeout(15); line = Line(self.door.accept()[0]); mine = secrets.token_urlsafe(12)
        line.send({'t': 'hello', 'v': 1, 'n': mine}); self.hello = line.one()
        assert self.hello['proof'] == proof(self.key, 'addon', mine, self.hello['n']), '애드온이 열쇠를 안다'
        line.send({'t': 'ready', 'proof': proof(key or self.key, 'host', self.hello['n'], mine)})
        self.line = line; line.start()
    def watch(self, on=True, ahead=True, frame=None, child=False, nth=(0, 1)):
        """frame은 앞에 있는 창의 [왼쪽, 너비, 높이], nth는 그것이 같은 창 가운데 위에서 몇 번째인지와 그 수"""
        self.line.send({'t': 'watch', 'on': on, 'ahead': ahead, 'frame': frame, 'child': child if frame else None, 'nth': nth and list(nth) if frame else None})
    def eval(self, code):
        self.inner.send(code); _, r = self.inner.got.get(timeout=30)
        if isinstance(r, dict) and 'error' in r: raise RuntimeError(r['error'])
        return r
    def wait(self, kind, limit=5, **want):
        """그 말이 올 때까지 기다린다. 지나간 말은 told에 남는다."""
        end = time.monotonic() + limit
        while True:
            left = end - time.monotonic()
            if left <= 0: raise TimeoutError(f'{kind} {want}: {self.told[-5:]}')
            try: at, m = self.line.got.get(timeout=left)
            except queue.Empty: continue
            self.told.append(m)
            if m is None: raise EOFError('끊겼다')
            if m['t'] == kind and all(m.get(k) == v for k, v in want.items()): self.at = at; return m
    def reach(self, mode, limit=5):
        """애드온이 마지막으로 알린 모드가 이것이 될 때까지 기다린다."""
        if next((m['mode'] for m in reversed(self.told) if m and m['t'] == 'state'), None) != mode: self.wait('state', limit, mode=mode)
    def cut(self):
        """프로그램이 갑자기 꺼진 것처럼 줄을 끊는다."""
        self.line.s.shutdown(socket.SHUT_RDWR)
    def run(self, action, by=1000, limit=5):
        """동작을 부탁하고 결과를 기다린다. 하지 않은 까닭을 돌려준다."""
        self.ids += 1; self.from_ = time.perf_counter()
        self.line.send({'t': 'run', 'id': self.ids, 'action': action, 'by': time.time() * 1000 + by})
        why = self.wait('result', limit, id=self.ids)['why']; self.took = (self.at - self.from_) * 1000
        return why
    @property
    def alive(self): return self.process.poll() is None
    def close(self):
        for s in (self.inner.s, self.line.s): s.close()
        try: self.process.wait(10)
        except subprocess.TimeoutExpired: self.process.kill()
        self.door.close(); self.test.close()
