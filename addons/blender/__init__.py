# SPDX-License-Identifier: GPL-3.0-or-later
"""태블릿의 버튼을 블렌더 안에서 바로 실행하고, 지금 모드와 렌더링 진행을 알린다."""
import sys
import time
import tomllib
import traceback
from pathlib import Path

import bpy

from . import acts, render
from .wire import Line

FAST, NEAR, FAR = 0.0, 0.05, 0.25       # 앞에 있을 때, 태블릿만 붙어 있을 때, 아무도 없을 때 살피는 간격(초)
KEYS_EVERY = 10.0                       # 키맵을 다시 읽는 간격
VERSION = tomllib.loads((Path(__file__).parent / 'blender_manifest.toml').read_text(encoding='utf-8'))['version']


class Link:
    """프로그램이 부탁한 동작을 실행하고 달라진 것을 알린다. 모두 블렌더의 주 스레드에서 돈다."""

    def __init__(self):
        self.line = Line({'app': '.'.join(map(str, bpy.app.version)), 'addon': VERSION})
        self._reset()

    def _reset(self):
        self.on = self.ahead = False
        self.frame = self.child = self.nth = None       # 앞에 있는 창을 가리키는 값(wire.py의 watch)
        self.mode = self.job = self.keys = None
        self.keys_at = 0.0
        self.asked = []                     # 아직 하지 않은 부탁
        self.seen = None                    # 지난 박자에 고른 것과 모드

    def tick(self):
        for m in self.line.received():
            self._hear(m)
        if not self.line.up:
            return FAR
        self._tell()
        # 사용자가 방금 다른 것을 골랐거나 모드를 바꿨으면 블렌더가 그 뒷일을 마칠 때까지 한 박자 기다린다.
        # 창이 둘 이상일 때 그 사이에 화면을 바꾸면 블렌더가 넘어진다(5.3.1, WM_toolsystem_do_msg_notify_tag_refresh).
        seen, self.seen = self.seen, self._look()
        while self.asked and seen == self.seen:
            self._run(self.asked.pop(0))
            seen = self._look()
        return (FAST if self.ahead else NEAR) if self.on else FAR

    def _window(self):
        """앞에 있는 창과, 그 창에서 3D 화면을 볼 수 있는가. 창이 여럿인데 어느 것이 앞인지 모르면 뒤의 값이 None이다."""
        windows = list(bpy.context.window_manager.windows)
        main = [w for w in windows if not w.screen.is_temporary]
        if not main:
            return None, False
        if len(windows) == 1 or not self.ahead:
            return main[0], True
        front = self._front(windows)
        if front is None:                   # 모드는 어느 창이든 같을 때만 안다.
            return main[0] if len({acts.mode_of(w) for w in main}) == 1 else None, None
        return (front, True) if front in main else (main[0], False)

    def _front(self, windows):
        """왼쪽과 크기가 같은 창 가운데 위에서 nth번째"""
        same = [w for w in windows if self._fits(w) and (self.child is None or (w.parent is not None) == self.child)]
        i, n = self.nth or (0, 0)
        return sorted(same, key=lambda w: -w.y)[i] if 0 <= i < n == len(same) else None

    def _fits(self, w):
        x, width, height = self.frame or (0, 0, 0)
        if sys.platform != 'darwin':
            return [w.x, w.width, w.height] == [x, width, height]
        # 맥이 알려 주는 창에는 제목 막대가 들어 있고 끝수가 있다.
        return abs(w.x - x) <= 1 and abs(w.width - width) <= 1 and -1 <= height - w.height <= 60

    def _look(self):
        window, _ = self._window()
        ob = window.view_layer.objects.active if window else None
        return ob and ob.session_uid, ob and ob.mode, window and window.screen.session_uid

    def _hear(self, m):
        kind = m.get('t')
        if kind in ('up', 'down'):
            self._reset()
        elif kind == 'watch':
            self.on, self.ahead = bool(m.get('on')), bool(m.get('ahead'))
            self.frame, self.child, self.nth = m.get('frame'), m.get('child'), m.get('nth')
        elif kind == 'run':
            self.asked.append(m)

    def _run(self, m):
        # 블렌더가 바빠서 늦어진 부탁은 버린다. 사용자는 이미 다른 일을 하고 있다.
        if time.time() * 1000 > m['by']:
            why = 'expired'
        else:
            self.line.send({'t': 'start', 'id': m['id']})
            window, visible = self._window()
            # 어느 창인지 모르면 단축키로 보내라고 한다. 키는 운영체제가 앞에 있는 창에 넣어 준다.
            why = 'key' if visible is None else acts.run(m['action'], window, visible) if window else 'wrong_area'
        self._tell()                        # 달라진 모드를 결과보다 먼저 알린다.
        self.line.send({'t': 'result', 'id': m['id'], 'why': why})

    def _tell(self):
        window, _ = self._window()
        mode = acts.mode_of(window) if window else None
        if mode != self.mode:
            self.mode, self.keys_at = mode, 0.0
            self.line.send({'t': 'state', 'mode': mode})
        if (job := render.report()) != self.job:
            self.job = job
            self.line.send({'t': 'job', **job, **render.times()})
        now = time.monotonic()
        if self.on and now >= self.keys_at:
            self.keys_at = now + KEYS_EVERY
            if (keys := acts.keys(mode)) != self.keys:
                self.keys = keys
                self.line.send({'t': 'keys', 'keys': keys})


_link = None


def _tick():
    link = _link
    if link is None:
        return None
    try:
        return link.tick()
    except Exception:                       # 여기서 넘어지면 블렌더가 다시 부르지 않는다.
        traceback.print_exc()
        return 1.0


class Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    def draw(self, _context):
        up = _link is not None and _link.line.up
        korean = bpy.app.translations.locale == 'ko_KR'
        text = ('Deck 프로그램과 이어져 있습니다' if up else '이 컴퓨터의 Deck 프로그램을 기다립니다') if korean else \
               ('Connected to the Deck program' if up else 'Waiting for the Deck program on this computer')
        self.layout.label(text=text, icon='LINKED' if up else 'UNLINKED', translate=False)


_CLASSES = (acts.DECK_OT_pointer, Preferences)


def register():
    global _link
    for c in _CLASSES:
        bpy.utils.register_class(c)
    if bpy.app.background:                  # 화면 없이 렌더링만 하는 블렌더에는 태블릿이 할 일이 없다.
        return
    render.register()
    _link = Link()
    bpy.app.timers.register(_tick, first_interval=FAR, persistent=True)


def unregister():
    global _link
    if _link is not None:
        _link.line.close()
        _link = None
        render.unregister()
        if bpy.app.timers.is_registered(_tick):
            bpy.app.timers.unregister(_tick)
    for c in reversed(_CLASSES):
        bpy.utils.unregister_class(c)
