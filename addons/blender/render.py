# SPDX-License-Identifier: GPL-3.0-or-later
"""마지막 렌더링의 진행. 블렌더는 처리기를 렌더링하는 스레드에서도 부른다. 여기서는 값만 적고 블렌더의 자료를 고치지 않는다."""
import time

import bpy
from bpy.app.handlers import persistent

_now = {'id': 0, 'state': None, 'done': None, 'total': None}
_began = _ended = 0.0


def report():
    """달라졌을 때만 보내면 되는 값. 렌더링한 적이 없으면 None"""
    return dict(_now) if _now['state'] else None


def times():
    """렌더링한 시간과, 끝난 뒤로 지난 시간(ms)"""
    now = time.monotonic()
    end = now if _now['state'] == 'running' else _ended
    return {'elapsed': int((end - _began) * 1000), 'age': int((now - end) * 1000)}


@persistent
def _init(_scene, *_):
    global _now, _began
    _began = time.monotonic()
    _now = {'id': _now['id'] + 1, 'state': 'running', 'done': None, 'total': None}


@persistent
def _write(scene, *_):
    # 파일로 남기는 것은 애니메이션뿐이다. 한 장짜리는 끝날 때까지 경과 시간만 안다.
    global _now
    step = max(1, scene.frame_step)
    _now = {**_now, 'done': (scene.frame_current - scene.frame_start) // step + 1, 'total': (scene.frame_end - scene.frame_start) // step + 1}


def _end(state):
    global _now, _ended
    _ended = time.monotonic()
    _now = {**_now, 'state': state}


@persistent
def _complete(_scene, *_):
    _end('done')


@persistent
def _cancel(_scene, *_):
    _end('cancelled')


_HOOKS = {'render_init': _init, 'render_write': _write, 'render_complete': _complete, 'render_cancel': _cancel}


def register():
    for name, work in _HOOKS.items():
        getattr(bpy.app.handlers, name).append(work)


def unregister():
    for name, work in _HOOKS.items():
        hooks = getattr(bpy.app.handlers, name)
        if work in hooks:
            hooks.remove(work)
