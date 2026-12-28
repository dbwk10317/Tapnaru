"""목록을 미는 손과 그 곁의 다른 손. 스크롤은 화면이 직접 하므로(ui/src/flow.ts) 안드로이드의 목록과 같은 느낌인지도 여기서 잰다."""
import math
import time
import xml.etree.ElementTree as ET

import pytest

from device import APP, SCALE, adb, sh, until

TOP = "document.querySelector('.sheet-body').scrollTop"
X, LOW = 960, 960        # 판의 목록 안. 유리의 px이다.


def test_toolbar_names(deck):
    """웹 화면에 붙인 버튼 이름이 Android 접근성 트리에도 남아야 한다."""
    def labels():
        xml = adb('exec-out', 'uiautomator', 'dump', '/dev/tty')
        if '<?xml' not in xml or '</hierarchy>' not in xml:
            return False
        ui = ET.fromstring(xml[xml.index('<?xml'):xml.index('</hierarchy>')+len('</hierarchy>')])
        names = {n.get('text') or n.get('content-desc') for n in ui.iter('node')
                 if n.get('package') == APP and n.get('clickable') == 'true'}
        # 실행 기록이 생기면 버튼 이름 뒤에 방금 실행한 내용도 함께 읽는다.
        result = deck.js("document.querySelector('.tools .history .result').textContent")
        history = '최근 기록' + (' · ' + result if result else '')
        return {'앱 보관함', history, '키 편집', '설정', '공통 도구'} <= names
    until('도구 버튼 다섯 개의 접근성 이름', labels, 16, .3)


@pytest.fixture
def settings(deck):
    """설정을 열어 둔 자리. 길게 흐르는 모습까지 보게 단추 120개를 덧붙인다. 목록 어디에 닿아도 단추 위다."""
    until('설정 단추', lambda: deck.sees('설정'), 5); deck.tap(deck.find('설정')); until('설정', lambda: deck.sheet() == 'settings', 5)
    deck.js("""(b=>{for(let i=0;i<120;i++){const s=document.createElement('button');s.textContent=i;s.dataset.testRow=i;s.style.cssText='display:block;width:100%;height:50px';b.append(s)}
b.scrollTop=0;window.clicks=0;b.onclick=()=>clicks++})(document.querySelector('.sheet-body'))"""); time.sleep(.4)
    return deck


def pull(f, far, speed=700, slot=0, x=X, y=LOW, every=8):
    """far(css px)만큼 고르게 민다. 위로 밀면 양수다. 떼지는 않는다."""
    n = max(2, round(abs(far) / speed * 1000 / every)); f.down(x, y, slot); f.wait(every)
    for i in range(1, n + 1):
        f.move(x, y - far * SCALE * i / n, slot)
        if i < n: f.wait(every)


def test_pull_from_edge(settings, finger):
    """목록 바로 위에서 시작하는 짧은 누름과 목록 안으로 미는 손을 구분한다."""
    x, y = settings.js("""(() => {
      const list=document.querySelector('.sheet-body'), top=list.getBoundingClientRect().top;
      const b=list.querySelector(':scope > button');
      list.scrollTop+=b.getBoundingClientRect().top-top+2;
      const r=b.getBoundingClientRect();
      return [(r.left+r.right)/2,top-8]
    })()""")
    time.sleep(.4)
    finger.play(lambda f: f.tap(x * SCALE, y * SCALE), 380)
    assert settings.js('clicks') == 1, '가장자리에서 바로 누른 단추'
    finger.play(lambda f: (pull(f, -31, speed=150, x=x*SCALE, y=y*SCALE), f.wait(30), f.up()), 380)
    assert settings.js('clicks') == 1, '목록 안으로 민 손이 단추를 눌렀다'


def thrown(speed):
    """이 빠르기(px/s)로 던진 안드로이드의 목록이 미끄러지는 거리(OverScroller). 1px은 1/160인치, 마찰은 0.015다."""
    rate = math.log(.78) / math.log(.9); drag = .015 * 9.80665 * 39.37 * 160 * .84
    return drag * math.exp(rate / (rate - 1) * math.log(.35 * speed / drag))


@pytest.mark.parametrize('speed, far', [(500, 120), (1200, 200), (2600, 260), (5000, 300)])
def test_thrown(speed, far, settings, finger, figure):
    """휙 놓은 목록은 안드로이드의 목록만큼 흐른다. 같은 손짓이면 늘 같은 만큼 흐른다."""
    went = []
    for _ in range(4):
        settings.js(TOP + '=0'); time.sleep(.2)
        finger.play(lambda f: (pull(f, far, speed), f.wait(1), f.up()), 2300); went.append(settings.js(TOP) - (far - 8))
    real = far / (max(2, round(far / speed * 125)) * .008); want = thrown(real)      # 8ms마다 한 걸음으로 옮긴 손가락의 정말 빠르기
    figure.note(f'{speed}px/s로 던진 목록이 더 흐른 거리: {min(went):.0f}~{max(went):.0f}px, 안드로이드의 셈 {want:.0f}px')
    assert all(.72 * want < w < 1.35 * want for w in went), (went, want)


def test_stopped(settings, finger):
    """멈췄다가 놓으면 그 자리에 선다."""
    finger.play(lambda f: (pull(f, 160, 500), f.wait(120), f.up()), 600)
    assert abs(settings.js(TOP) - 152) < 3


@pytest.mark.parametrize('where', ["document.querySelector('.app-context')", "document.querySelector('.drawer-toggle')", None], ids=['머리띠', '공통 도구', '화면 끝'])
def test_beside(where, settings, finger):
    """다른 손가락이 어디에 얹혀 있어도 목록은 똑같이 따라온다."""
    x, y = settings.spot(where)[:2] if where else (4, 700); live = settings.now('audio')['mics']

    def both(f): f.down(x, y); f.wait(1700); pull(f, 160, 500, 1); f.wait(120); f.up(1); f.wait(60); f.up()
    finger.play(both, 500)
    assert abs(settings.js(TOP) - 152) < 3 and settings.now('audio')['mics'] == live


def stops_at_release(settings, finger, gesture):
    # 웹뷰는 프레임마다 위치를 합친다. 취소 직전 실제 화면 위치를 기준으로 관성이 남지 않았는지 잰다.
    settings.js("""(()=>{
      const list=document.querySelector('.sheet-body');
      window.atRelease=null;
      const save=()=>window.atRelease??=list.scrollTop;
      for(const name of ['touchcancel','touchend']) list.addEventListener(name,save,{once:true,capture:true});
    })()""")
    finger.play(gesture, 700)
    start, end = settings.js('[atRelease,' + TOP + ']')
    assert start is not None and abs(start - 252) < 2600 / 60, (start, end)
    assert abs(end - start) < 1 and settings.js('clicks') == 0, (start, end)


def test_stopped_beside(settings, finger):
    """다른 손가락이 꿈틀거리는 동안에 멈췄다 놓아도 그 자리에 선다. 안드로이드의 셈법은 이때 거꾸로 가던 손으로 보기도 한다."""
    x, y = settings.spot("document.querySelector('.app-context')")[:2]

    def both(f):
        f.down(x, y); f.wait(30); pull(f, 260, 2600, 1)
        for i in range(8): f.wait(8); f.move(x + i % 2 * 3, y)
        f.up(1); f.wait(60); f.up()
    stops_at_release(settings, finger, both)


@pytest.mark.parametrize('beside', [False, True], ids=['혼자', '다른 손과'])
def test_palm(beside, settings, finger):
    """밀던 접촉을 터치 칩이 손바닥이라고 하면 목록은 거기에 선다. 던진 것처럼 흐르지 않는다."""
    x, y = settings.spot("document.querySelector('.app-context')")[:2]

    def slide(f):
        if beside: f.down(x, y); f.wait(30)
        pull(f, 260, 2600, 1); f.wait(4); f.palm(1); f.wait(200); f.up(1)
        if beside: f.wait(30); f.up()
    stops_at_release(settings, finger, slide)


def test_by_turns(settings, finger):
    """두 손으로 번갈아 밀어도 이어진다. 밀고 쉬는 손가락이 목록을 붙들지 않는다."""
    def turns(f): pull(f, 100, 500); f.wait(180); pull(f, 100, 500, 1, X + 200); f.wait(120); f.up(1); f.wait(60); f.up()
    finger.play(turns, 500)
    assert abs(settings.js(TOP) - 184) < 5


def test_caught(settings, finger):
    """흐르던 목록을 멈추려고 댄 손은 아무것도 누르지 않는다. 멈춘 뒤에 누르면 바로 듣는다."""
    # 실제 설정 행 수나 언어에 상관없이 멈춘 곳이 항상 누를 수 있는 단추다.
    settings.js("(b=>b.replaceChildren(...b.querySelectorAll('[data-test-row]')))(document.querySelector('.sheet-body'))")
    finger.play(lambda f: (pull(f, 260, 2600), f.wait(1), f.up(), f.wait(180), f.tap(X, 700, hold=60)), 0); rest = settings.js(TOP); time.sleep(.3)
    assert settings.js(f"!!document.elementFromPoint({X / SCALE},{700 / SCALE})?.closest('button[data-test-row]')")
    assert rest > 400 and settings.js(TOP) == rest and settings.js('clicks') == 0, (rest, settings.js(TOP), settings.js('clicks'))
    finger.play(lambda f: f.tap(X, 700, hold=60), 100)
    assert settings.js('clicks') == 1


def test_left_behind(settings, pcs, finger):
    """목록을 밀던 손가락이 화면에 남은 채 판이 닫혀도 다른 손의 키와 음량이 그대로 듣는다."""
    volume = lambda: settings.now('audio')['output']['volume']; before, old = len(pcs.sent()), volume()
    finger.play(lambda f: pull(f, 120, 500), 100); settings.back(); until('닫힘', lambda: not settings.sheet(), 5); time.sleep(.5)
    x, y, *_ = settings.cap(5)
    tx, ty, *_ = settings.spot("document.querySelector('.drawer-toggle')")

    def open_tools(f):
        f.down(x, y, 1); f.wait(70); f.up(1); f.wait(320)
        f.down(tx, ty, 1); f.wait(80); f.up(1)
    finger.play(open_tools, 420)
    until('공통 도구', lambda: settings.js("!!document.querySelector('.rail:not([inert])')?.offsetWidth"))
    fx, fy, wide, _ = settings.spot("document.querySelector('.fader')"); step = wide * (.02 if old < 50 else -.02)

    def other(f):
        f.down(fx, fy, 1)
        for i in range(1, 11): f.wait(12); f.move(fx + step * i, fy, 1)
        f.up(1); f.wait(60); f.up()
    finger.play(other, 500)
    assert pcs.sent()[before:][0] == settings.slot(5)['actionId'] and abs(volume() - old) > 8, (pcs.sent()[before:], old, volume())


def test_after_slide(deck, finger):
    """아무것도 흐르지 않은 밀기 바로 뒤의 누름도 듣는다. 브라우저의 손짓 판정은 0.2초쯤의 누름을 삼킨다."""
    x, y, _, _ = deck.spot(deck.find('설정')); hx, hy = deck.spot("document.querySelector('.app-context')")[:2]

    def quick(f):
        f.down(hx, hy); f.wait(8)
        for i in range(1, 9): f.move(hx + 14 * i, hy); f.wait(8)
        f.up(); f.wait(70); f.tap(x, y, hold=50)
    finger.play(quick, 500)
    assert deck.sheet() == 'settings'


# ── 글 상자 ──────────────────────────────────────────────────────────────
KEYBOARD = lambda: 'mInputShown=true' in sh('dumpsys input_method')
FIELD = "document.activeElement.localName"


@pytest.fixture
def fields(settings):
    """목록 어디에 닿아도 글 상자인 자리"""
    settings.js("""(b=>{
        for(const s of b.querySelectorAll(':scope > button[style]')){
            const i=document.createElement('input');
            i.className='test-field'; i.value='글 상자를 길게 눌러 선택';
            i.style.cssText=s.style.cssText+';text-align:center';s.replaceWith(i)
        }
        b.querySelectorAll('.test-field')[6].scrollIntoView({block:'center',behavior:'instant'})
    })(document.querySelector('.sheet-body'))"""); time.sleep(.5)
    yield settings
    if KEYBOARD(): settings.back(); until('글자판이 내려감', lambda: not KEYBOARD(), 5)
    settings.js('document.activeElement.blur()')


@pytest.mark.parametrize('beside', [False, True], ids=['혼자', '다른 손과'])
def test_field(beside, fields, finger):
    """글 상자를 짚으면 글자판이 올라온다. 다른 손이 화면에 얹혀 있어도 그렇다."""
    x, y = fields.spot("document.querySelector('.app-context')")[:2]
    tx, ty = fields.spot("document.querySelectorAll('.test-field')[6]")[:2]

    def tap(f):
        if beside: f.down(x, y); f.wait(1700)
        f.down(tx, ty, 1); f.wait(60); f.up(1); f.wait(60)
        if beside: f.up()
    finger.play(tap, 200)
    until('글자판', KEYBOARD, 4); assert fields.js("document.activeElement===document.querySelectorAll('.test-field')[6]")


def test_field_held(fields, finger):
    """글 상자를 길게 누르면 글자를 고른다. 이것은 안드로이드에 맡긴 그대로다."""
    tx, ty = fields.spot("document.querySelectorAll('.test-field')[6]")[:2]
    finger.play(lambda f: f.tap(tx, ty, hold=900), 500)
    assert fields.js("document.activeElement===document.querySelectorAll('.test-field')[6]") and fields.js('document.activeElement.selectionEnd > document.activeElement.selectionStart')


def test_field_under_flow(fields, finger):
    """흐르던 목록을 멈추려고 댄 손은 그 밑의 글 상자를 열지 않는다. 오래 대고 있어도 그렇다."""
    for hold in (60, 900):
        fields.js(TOP + '=0'); time.sleep(.3)
        finger.play(lambda f: (pull(f, 260, 2600), f.wait(1), f.up(), f.wait(180), f.tap(X, 700, hold=hold)), 500)
        assert fields.js(TOP) > 300 and fields.js(FIELD) != 'input' and not KEYBOARD(), (hold, fields.js(TOP), fields.js(FIELD))


# ── 작은 자리에서 고치기 ──────────────────────────────────────────────────
def test_edit_magnified(deck, finger):
    """화면을 가장 크게 볼 때도 열두 칸을 모두 고칠 수 있다. 칸을 두 번 두드려도 막 열린 판의 고르는 상자가 펼쳐지지 않고, 짚으면 펼쳐진다."""
    box = "(e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom].map(v=>v*devicePixelRatio)})(document.querySelector('%s'))"; windows = lambda: int(sh('dumpsys window windows | grep -c "Window #"'))
    try:
        sh('wm density 360'); time.sleep(.6); deck.connect(); deck.ready(); time.sleep(1)
        deck.tap("document.querySelector('.edit-button')"); until('편집', lambda: deck.now('edit')['active'], 5); time.sleep(.5); alone = windows()
        left, top, right, low = deck.js(box % '.viewport'); assert deck.js(box % '[data-cell="12"]')[3] > low
        for _ in range(3): finger.play(lambda f: (f.down((left + right) / 2, low - 90), [(f.wait(8), f.move((left + right) / 2, low - 90 - 12 * i)) for i in range(1, 26)], f.wait(120), f.up()), 300)
        assert deck.js(box % '[data-cell="12"]')[3] <= low + 1 and not deck.sheet(), '아래쪽 칸까지 갈 수 없다'
        l, t, r, b = deck.js(box % '[data-cell="11"]'); finger.play(lambda f: (f.tap((l + r) / 2, (t + b) / 2, hold=45, gap=75), f.tap((l + r) / 2 + 3, (t + b) / 2, hold=45)), 700)
        assert deck.sheet() == 'edit' and windows() == alone and deck.js(FIELD) not in ('select', 'input') and not KEYBOARD(), (deck.sheet(), windows(), alone, deck.js(FIELD))
        # 한 번 제대로 짚으면 펼쳐진다. 다른 손이 화면 끝에 얹혀 있어도 그렇다.
        l, t, r, b = deck.js(box % '.sheet select')
        for beside in (False, True):
            finger.play(lambda f: (beside and (f.down(6, 700, 1), f.wait(60)), f.tap((l + r) / 2, (t + b) / 2, hold=60), beside and f.up(1)), 200); until('고르는 상자', lambda: windows() > alone, 4)
            sh('input keyevent 4'); until('접힘', lambda: windows() == alone, 4); assert deck.sheet() == 'edit'
        deck.back(); until('닫힘', lambda: not deck.sheet(), 5); deck.say('edit.discard'); until('편집 끝', lambda: not deck.now('edit')['active'], 5)
    finally: sh('wm density reset'); time.sleep(1.5); deck.connect(); deck.ready()
