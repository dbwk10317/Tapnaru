"""연속 동작을 손가락으로 만들고, 돌리고, 여러 방법으로 멈춘다."""
import time

import pytest

from device import bring, sh, until

STEPS = ['blender.frame', 'wait:3000', 'blender.front']


@pytest.fixture
def blender(deck, pcs):
    bring(deck, pcs, 'blender', 'OBJECT'); deck.js('lab.said.length=0')
    return deck


@pytest.fixture
def made(blender):
    """8번이 연속 동작인 배열. 9번은 창과 상관없는 연속 동작이다."""
    if blender.slot(8)['actionId'] != 'deck.steps' or blender.slot(9)['actionId'] != 'deck.steps':
        blender.say('edit.begin'); until('편집', lambda: blender.now('edit')['active'])
        blender.say('edit.steps', cell=8, steps=STEPS); blender.say('edit.steps', cell=9, steps=['host.volume:30', 'wait:5000', 'host.volume:50'])
        blender.say('edit.commit'); until('저장', lambda: not blender.now('edit')['active'])
        until('누를 수 있음', lambda: blender.js("document.querySelectorAll('[data-cell][data-phase=ready]').length>8")); time.sleep(.5)
    return blender


def ends(app, limit=8):
    """돌던 것이 끝나거나 멈춘 상태와 까닭"""
    run = until('끝', lambda: (r := app.now('run')) and r['state'] != 'running' and r, limit)
    return run['state'], (run['reason'] or {}).get('code')


def test_make(blender, pcs):
    """키 편집에서 연속 동작으로 바꾸고, 기다리기와 동작을 더하고, 저장해 끝까지 돌린다."""
    a = blender
    if a.slot(8)['actionId'] == 'deck.steps': a.say('edit.begin'); a.say('edit.reset'); a.say('edit.commit'); time.sleep(1)
    first = a.slot(8)['actionId']; assert first == STEPS[0]
    a.press('키 편집'); until('편집', lambda: a.now('edit')['active']); time.sleep(.3)
    a.key(8); until('고치는 판', lambda: a.sheet() == 'edit'); time.sleep(.4)
    a.press('연속 동작', '.sheet'); until('첫 단계', lambda: a.slot(8)['actionId'] == 'deck.steps')
    # 고치던 키는 화면에 남아 바뀌는 모습을 보인다.
    assert a.js("[...document.querySelectorAll('.cap')].filter(b=>getComputedStyle(b.querySelector('.key-face')).visibility==='visible').map(b=>b.dataset.cell).join()") == '8'
    a.press('단계 추가', '.sheet'); time.sleep(.4); a.press('기다리기', '.sheet'); time.sleep(.3); a.press('3초', '.sheet'); until('둘째 단계', lambda: len(a.slot(8)['steps']) == 2)
    a.press('단계 추가', '.sheet'); time.sleep(.4)
    pick = "[...document.querySelectorAll('.sheet [data-action]')].find(b=>b.dataset.action==='blender.front')"
    a.js(f"{pick}.scrollIntoView({{block:'center'}})"); time.sleep(.3); a.tap(pick); until('셋째 단계', lambda: len(a.slot(8)['steps']) == 3)
    assert [s['id'] for s in a.slot(8)['steps']] == STEPS
    time.sleep(.4); a.back(); until('판 닫기', lambda: not a.sheet()); a.press('저장'); until('저장', lambda: not a.now('edit')['active']); time.sleep(1)
    before = len(pcs.sent()); a.js('lab.said.length=0'); a.key(8)
    assert ends(a) == ('done', None) and pcs.sent()[before:] == ['blender.frame', 'blender.front']
    at = a.js("lab.said.filter(m=>m.m==='state'&&m.patch.run).map(m=>[m.at,m.patch.run.step])")
    waited = next(t for t, step in at if step == 2) - next(t for t, step in at if step == 1)
    assert 2900 <= waited <= 3200, waited


STOPS = {
    '다시 누른다': (lambda a, pcs: a.key(8), 'run_stopped', []),
    '앞의 창으로 가는 다른 키를 누른다': (lambda a, pcs: a.key(1), 'run_key', ['blender.move']),
    '다른 앱이 앞에 온다': (lambda a, pcs: pcs.front('chrome'), 'run_window', []),
    '다른 컴퓨터를 고른다': (lambda a, pcs: a.select_pc('macos'), 'prior_release', []),
    '화면을 끈다': (lambda a, pcs: sh('input keyevent 26'), 'released', []),
    '키 편집에 들어간다': (lambda a, pcs: a.press('키 편집'), 'run_stopped', []),
}


@pytest.mark.parametrize('how', STOPS)
def test_stop(how, made, pcs):
    """기다리는 도중에 멈춘다. 남은 단계는 나가지 않는다."""
    act, why, more = STOPS[how]; before = len(pcs.sent()); made.key(8); until('기다리기', lambda: (made.now('run') or {}).get('step') == 1); time.sleep(.8)
    try:
        act(made, pcs); assert ends(made) == ('stopped', why)
        time.sleep(2.8); assert pcs.sent()[before:] == ['blender.frame', *more]
    finally: sh('input keyevent 224; wm dismiss-keyguard')


def test_other_window(made, pcs):
    """같은 앱의 다른 창으로 옮겨 가면 남은 단계를 보내지 않는다. 앱이 새로 띄운 창이면 이어 간다."""
    def start():
        pcs.front('blender', 'OBJECT', window='가'); time.sleep(1.5); before = len(pcs.sent())
        made.key(8); until('기다리기', lambda: (made.now('run') or {}).get('step') == 1); time.sleep(.8); return before
    pcs.front('blender', 'OBJECT', window='나'); time.sleep(.5); before = start(); pcs.front('blender', 'OBJECT', window='나')
    assert ends(made) == ('stopped', 'run_window'); time.sleep(2.8); assert pcs.sent()[before:] == ['blender.frame']
    before = start(); pcs.front('blender', 'OBJECT', window='다'); assert ends(made) == ('done', None) and pcs.sent()[before:] == ['blender.frame', 'blender.front']


def test_double_tap(made, pcs, finger):
    """손이 튀어 두 번 눌려도 갓 시작한 것이 멈추지 않는다."""
    before = len(pcs.sent()); x, y, _, _ = made.cap(8)
    finger.play(lambda f: (f.tap(x, y, hold=50, gap=120), f.tap(x, y, hold=50)), 200); until('기다리기', lambda: (made.now('run') or {}).get('step') == 1)
    assert ends(made) == ('done', None) and pcs.sent()[before:] == ['blender.frame', 'blender.front']


def test_killed(made, pcs):
    """앱이 죽으면 거기서 끝난다. 다시 떠도 이어서 하지 않는다."""
    before = len(pcs.sent()); made.key(8); until('기다리기', lambda: (made.now('run') or {}).get('step') == 1); sh(f'kill -9 {made.pid}'); time.sleep(1)
    made.start(); made.ready(); time.sleep(3.5)
    assert made.now('run') is None and pcs.sent()[before:] == ['blender.frame'] and made.slot(8)['actionId'] == 'deck.steps'


def test_elsewhere(made, pcs):
    """다른 배열을 보는 동안에도 지금 단계가 보이고 멈출 수 있다. 다른 연속 동작은 시작하지 않는다."""
    made.key(9); until('기다리기', lambda: (made.now('run') or {}).get('step') == 1); time.sleep(.5)
    made.key(8); time.sleep(.4); assert (made.now('run') or {}).get('cell') == 9 and made.js("lab.said.some(m=>m.m==='result'&&m.reason?.code==='run_busy')")
    made.say('page', page=1); until('다른 쪽', lambda: made.now('deck')['page'] == 1); time.sleep(.4)
    made.press('멈추기'); assert ends(made) == ('stopped', 'run_stopped')
