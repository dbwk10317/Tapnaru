"""화면이나 앱이 죽고, 와이파이가 끊기고, 화면의 배율과 크기가 바뀐 뒤에 스스로 돌아온다."""
import re
import time

import pytest

from device import APP, bring, menu, sh, until

LOOK = '''(()=>{const c=document.querySelector('body > canvas'),k=document.querySelector('[data-cell="5"]').getBoundingClientRect(),r=document.documentElement;
return {ratio:devicePixelRatio,wide:innerWidth,high:innerHeight,glass:c&&[c.width,c.height],key:[k.x,k.y,k.right,k.bottom],over:r.scrollWidth>innerWidth||r.scrollHeight>innerHeight,
last:document.querySelector('[data-cell="12"]').getBoundingClientRect().bottom,rail:document.querySelector('.capture').getBoundingClientRect().bottom,flows:[...document.querySelectorAll('.viewport')].some(e=>e.scrollHeight>e.clientHeight+1)}})()'''
clock = lambda: int(sh('date +%s%3N'))
painted = "performance.timeOrigin+(performance.getEntriesByType('paint').at(-1)?.startTime??NaN)"


def works(app, pcs, cell=5):
    """연결한 Windows의 현재 앱과 키가 보이면 한 번 눌러 그 컴퓨터만 한 번 실행한다."""
    ready = f"""(() => {{
        const {{route, deck, hosts}} = lab.now;
        const key = document.querySelector('[data-cell="{cell}"]');
        return route.phase === 'controlling' && route.target === deck.hostId &&
            hosts.some(h => h.id === route.target && h.os === 'windows') &&
            !!document.querySelector('.app-dock [aria-current="true"]') &&
            key?.dataset.phase === 'ready' && !key.closest('[inert]');
    }})()"""
    until('현재 앱과 키 준비', lambda: app.js(ready), 8)
    before, other = len(pcs.sent()), pcs.sent('macos')
    app.key(cell)
    until('실행', lambda: len(pcs.sent()) > before, 5)
    time.sleep(.4)
    assert len(pcs.sent()) == before + 1
    assert pcs.sent('macos') == other


def test_painter_dies(deck, pcs, figure):
    """그리는 프로세스가 죽으면 앱이 곧바로 다시 그린다. 앱과 연결은 그대로다."""
    pid = deck.pid; took = []
    for _ in range(3):
        since = clock(); renderer = sh("ps -A -o PID,RSS,NAME | grep -i sandboxed | sort -k2 -rn | head -1").split()[0]; sh(f'kill -9 {renderer}')
        time.sleep(2); deck.connect(); took.append(until('첫 그림', lambda: deck.js(painted), 5) - since)
    deck.ready(); assert deck.pid == pid; works(deck, pcs); assert figure('그리는 프로세스가 죽음 → 다시 그림', took)[2] < 1500


def screen_state():
    info = sh("dumpsys window | grep -E 'mCurrentFocus=|mHoldScreenWindow='")
    def owns(key):
        return any(APP in line for line in info.splitlines() if key in line)
    if 'mCurrentFocus=' in info and 'mHoldScreenWindow=' in info:
        return owns('mCurrentFocus='), owns('mHoldScreenWindow=')


def await_display(what, expected):
    last = []
    def ready():
        state = screen_state()
        if not last or state != last[-1]: last.append(state)
        return state == expected
    try: until(what, ready)
    except AssertionError as e:
        top = sh('dumpsys activity activities | grep -m1 topResumedActivity')
        raise AssertionError(f'{what}: {last}, {top}') from e


def test_screen(deck):
    """화면을 켜 두는 창의 주인을 Android에서 직접 확인한다."""
    assert deck.now('prefs')['dimAfterMin'] == 0
    # WebView에 개발자 도구가 붙어 있어도 화면이 켜진다. 검사 중에는 그 연결을 끊는다.
    deck.disconnect()
    try:
        try:
            sh('input keyevent KEYCODE_HOME')
            await_display('백그라운드에서 해제', (False, False))
        finally:
            sh(f'am start -W -n {APP}/deck.app.MainActivity')
        await_display('복귀하면 다시 켜 두기', (True, True))
    finally:
        deck.connect()
    deck.ready()


def test_wifi(deck, pcs, figure):
    try:
        sh('svc wifi disable')
        try:
            until('끊긴 것을 앎', lambda: deck.phase != 'controlling', 10)
            before = len(pcs.sent()); deck.key(5); time.sleep(.5); assert len(pcs.sent()) == before
            deck.disconnect()
            until('모든 연결이 끊기면 화면 유지 해제', lambda: screen_state() == (True, False), 10)
        finally:
            since = clock(); sh('svc wifi enable')
        until('재연결 시 화면 유지', lambda: screen_state() == (True, True), 40)
    finally:
        deck.connect()
    deck.ready(40); figure.note(f'와이파이를 켬 → 다시 제어: {(clock() - since) / 1000:.1f}초(와이파이가 붙는 시간 포함)')
    works(deck, pcs)


def test_app_dies(deck, pcs, figure):
    """접속 순서가 바뀌어도 마지막으로 고른 컴퓨터를 복원한 뒤에만 키를 누른다."""
    took = []
    target = deck.now('route')['target']
    other = pcs.sent('macos')
    for _ in range(3):
        sh(f'kill -9 {deck.pid}')
        time.sleep(1.2)
        since = clock()
        deck.start()
        deck.ready()
        took.append(until('첫 그림', lambda: deck.js(painted), 5) - since)
        assert deck.now('route')['target'] == target
        works(deck, pcs)
        assert pcs.sent('macos') == other
    figure('죽은 앱을 다시 엶 → 첫 그림', took)


def test_density(deck, pcs):
    """켜진 채로 배율을 바꿔도 화면이 잘리거나 작아지지 않는다."""
    try:
        for d in (200, 280, 320, 360, 240):
            sh(f'wm density {d}'); time.sleep(.6); deck.connect(); deck.ready(); time.sleep(1); look = deck.js(LOOK)
            assert abs(look['ratio'] - d / 160) < .01 and not look['over'] and look['key'][0] >= 0 and look['key'][2] <= look['wide'], (d, look)
            # 좁은 창에서는 키만 흐른다. 공통 도구는 어느 배율에도 별도 창으로 올라온다.
            assert not look['rail']
            if look['wide'] >= 960: assert not look['flows'] and look['last'] <= look['high'], (d, look)
            deck.press('공통 도구')
            until('공통 도구', lambda: deck.js("!!document.querySelector('.rail:not([inert])')?.offsetWidth"))
            assert deck.js("""(()=>{const q=s=>document.querySelector(s), r=q('.drawer-panel').getBoundingClientRect();
              const b=q('.capture'); b.scrollIntoView({block:'end'});
              return r.left>0 && r.right<=innerWidth && r.bottom<=innerHeight && q('.viewport').inert &&
                     b.getBoundingClientRect().bottom<=innerHeight && !!b.offsetWidth;})()"""), d
            deck.back()
            until('덱', lambda: deck.js("document.querySelector('.drawer').hidden"))
            # 배율이 나누어떨어지지 않으면 CSS px가 반올림되어 유리가 한두 화소 크다.
            assert look['glass'] is None or all(0 <= a - b <= 3 for a, b in zip(look['glass'], (1920, 1200))), (d, look)
    finally: sh('wm density reset'); time.sleep(1.5); deck.connect(); deck.ready()
    time.sleep(.8); works(deck, pcs)


@pytest.mark.parametrize('size, density', [('1200x1200', 240), ('960x1200', 240), ('2560x1600', 320), ('1920x1080', 320)])
def test_size(size, density, deck):
    """화면을 나누거나 외부 모니터로 옮길 때의 크기. 앱은 다시 뜨지 않는다."""
    pid = deck.pid
    try:
        sh(f'wm size {size}; wm density {density}'); time.sleep(1.6); deck.connect(); deck.ready(); time.sleep(.6); look = deck.js(LOOK)
        assert deck.pid == pid and not look['over'] and look['key'][0] >= 0 and look['key'][2] <= look['wide'], look
    finally: sh('wm size reset; wm density reset'); time.sleep(1.6); deck.connect(); deck.ready()


def test_pinned(deck, pcs):
    """안드로이드의 ‘앱 고정’을 켜 두고도 그대로 조작한다. 고정한 동안에는 알림이 화면에 뜨지 않고, 뒤로 가기를 눌러도 나가지지 않는다."""
    state = lambda: sh("dumpsys activity | grep -o 'mLockTaskModeState=[A-Z]*'").partition('=')[2]
    shut = lambda: int(re.search(r'mDisabled1=0x([0-9a-f]+)', sh('dumpsys statusbar'))[1], 16) & 0x50000 == 0x50000      # 알림창과 뜨는 알림
    front = lambda: sh('dumpsys activity activities | grep -m1 topResumedActivity')
    try:
        sh(f"am task lock {re.search(r' t([0-9]+)', front())[1]}")
        try: until('고정', lambda: state() == 'PINNED' and shut(), 8)
        except AssertionError as e:
            raise AssertionError((state(), shut(), front(), sh('dumpsys statusbar | grep mDisabled1 | head -3'))) from e
        time.sleep(.6); works(deck, pcs)
        bring(deck, pcs, 'resolve', 'edit'); bring(deck, pcs, 'blender', 'OBJECT'); deck.back(); time.sleep(.6); assert APP in front(); works(deck, pcs)
        menu(deck, '내보내기')
        # topResumedActivity는 창 전환 도중 먼저 바뀐다. 파일 선택기가 실제 입력을 받은 뒤 취소한다.
        focus = lambda: sh('dumpsys window | grep mCurrentFocus')
        until('파일을 고르는 창', lambda: 'documentsui' in focus(), 8)
        time.sleep(.5)
        for _ in range(3):
            if 'documentsui' not in focus(): break
            deck.back(); time.sleep(.5)
        until('돌아옴', lambda: APP in focus() and APP in front(), 8)
        if deck.sheet(): deck.back(); time.sleep(.4)
    finally: sh('am task lock stop')
    until('풀림', lambda: state() == 'NONE' and not shut(), 8); deck.ready(); works(deck, pcs)
