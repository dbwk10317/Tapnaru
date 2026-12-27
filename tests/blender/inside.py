# SPDX-License-Identifier: GPL-3.0-or-later
"""시험하는 블렌더 안에서 돈다. 밖에서 보낸 파이썬 식을 주 스레드에서 셈해 돌려준다. 애드온과는 다른 줄이다."""
import json
import os
import queue
import socket
import sys
import threading
import traceback

import bpy

_inbox = queue.SimpleQueue()
_line = socket.create_connection(('127.0.0.1', int(os.environ['DECK_TEST'])))
_names = {'bpy': bpy}
_kept = None


def window(): return next(w for w in bpy.context.window_manager.windows if not w.screen.is_temporary)
def area(kind='VIEW_3D'): return max((a for a in window().screen.areas if a.type == kind), key=lambda a: a.width * a.height)


def event(kind, value='PRESS', at=None, **more):
    """사용자의 입력을 흉내 낸다. at은 3D 화면 안의 비율"""
    a = area()
    x, y = at or (.5, .5)
    window().event_simulate(type=kind, value=value, x=int(a.x + a.width * x), y=int(a.y + a.height * y), **more)


def tap(kind, **more):
    event(kind, 'PRESS', **more)
    event(kind, 'RELEASE', **more)


def _read():
    try:
        for line in _line.makefile('rb'):
            _inbox.put(json.loads(line))
    finally:
        os._exit(0)         # 시험이 끝났다.


def _tick():
    while not _inbox.empty():
        code = _inbox.get()
        try:
            try:
                r = eval(code, _names)
            except SyntaxError:
                r = exec(code, _names)
        except Exception:
            r = {'error': traceback.format_exc()}
        _line.sendall(json.dumps(r, default=str).encode() + b'\n')
    return 0.0


_names.update(window=window, area=area, event=event, tap=tap, sys=sys)
threading.Thread(target=_read, daemon=True).start()
bpy.app.timers.register(_tick, persistent=True)
