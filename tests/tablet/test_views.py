"""실제 APK, 가상 태블릿과 모의 PC. 시험용 창에만 누름을 보낸다."""
import time

import pytest

from device import until


def test_quick_controls(deck, pcs, finger):
    """오른쪽에서 당기는 동안과 놓은 뒤 모두 뒤의 키가 잠긴다. 닫는 탭은 명령으로 쓰지 않는다."""
    q = lambda expr: deck.js("(()=>{const q=s=>document.querySelector(s);return " + expr + "})()")
    hidden = lambda: q("q('.drawer').hidden && !q('.viewport').inert")
    active = lambda: q("!q('.drawer').hidden && !q('.rail').inert && q('.top').inert && q('.keys').inert")
    x, y, *_ = deck.spot("document.querySelector('.drawer-edge')")
    kx, ky, *_ = deck.cap(5)
    before = pcs.sent()
    assert hidden() and q("!q('.rail').offsetWidth && q('.key-area').clientWidth===q('.stage').clientWidth")

    def slide(f, start, amount, height):
        f.down(start, height)
        for step in range(1, 11):
            f.wait(20); f.move(start + amount * step / 10, height)
        f.wait(120); f.up()

    finger.play(lambda f: slide(f, x, -180, y), 410)
    assert hidden() and pcs.sent() == before
    finger.play(lambda f: slide(f, x, -470, y), 450)
    until('오른쪽에서 공통 도구 열림', active, 4)
    assert q("getComputedStyle(q('.drawer-veil')).backdropFilter.includes('blur') && !!q('.capture').offsetHeight")
    finger.play(lambda f: f.tap(kx, ky), 440)
    assert hidden() and pcs.sent() == before

    deck.press('공통 도구')
    until('메뉴로 열림', active)
    cx, cy, *_ = deck.spot("document.querySelector('.drawer-head h2')")
    finger.play(lambda f: slide(f, cx, 365, cy), 480)
    assert hidden() and pcs.sent() == before
    deck.press('공통 도구')
    until('메뉴로 다시 열림', active)
    deck.back()
    until('뒤로 닫힘', hidden)
    assert pcs.sent() == before


def test_dashboard(deck, pcs):
    before = pcs.sent()
    try:
        pcs.ask('pc', os='windows', screen='locked')
        until('잠금 대시보드', lambda: deck.js("document.querySelector('.dashboard .cpu')?.offsetWidth > 0"))
        assert deck.now('route')['reason']['code'] == 'host_locked'
        assert deck.js("document.querySelector('.keys').inert && !document.querySelector('.rail').offsetWidth")
        assert not deck.js("document.querySelector('.dashboard .gpu').offsetWidth")
        deck.tap("document.querySelector('.dashboard .cpu')")
        time.sleep(.35)
        assert pcs.sent() == before
    finally:
        pcs.ask('pc', os='windows', screen='ready')
        deck.ready()
    until('잠금 해제', lambda: deck.js("!document.querySelector('.dashboard').offsetWidth && !!document.querySelector('.keys').offsetWidth"))


@pytest.mark.parametrize('exe,pack,name,shape,count,cell', [
    ('zoom', 'zoom', 'Zoom Workplace', 'focus', 8, 1),
    ('adobe premiere pro', 'premiere', 'Premiere Pro', 'timeline', 12, 12),
    ('code', 'vscode', 'VS Code', 'list', 12, 1),
])
def test_layout(deck, pcs, exe, pack, name, shape, count, cell):
    ref = 'windows:' + exe
    pcs.ask('app', os='windows', ref=ref, name=name, pack=pack, install=True)
    until('설치 목록과 앞에 있는 앱', lambda: any(a['ref'] == ref for a in deck.now('library')['apps'])
          and (deck.now('deck')['app'] or {}).get('ref') == ref)
    deck.say('app.add', hostId=deck.now('deck')['hostId'], ref=ref)
    until('앱별 배치', lambda: deck.js(f"""!!document.querySelector('[data-shape="{shape}"] [data-cell="{cell}"][data-phase=ready]')"""))
    assert deck.js("[...document.querySelectorAll('.keys .cap')].filter(k=>k.offsetWidth>0).length") == count
    key = deck.slot(cell)
    assert key['gesture'] == 'tap'
    n = len(pcs.sent())
    deck.key(cell)
    until('앱에 한 번 실행', lambda: len(pcs.sent()) > n)
    assert pcs.sent()[n:] == [key['actionId']]


@pytest.mark.parametrize('pack_id,name,shape', [('photoshop', 'Photoshop', None), ('spotify', 'Spotify', 'player')])
def test_preview_isolated(deck, pcs, pack_id, name, shape):
    before = pcs.sent()
    scale = deck.now('prefs')['textScale']
    try:
        deck.say('pref', key='textScale', value=1.3)
        until('큰 글씨', lambda: deck.now('prefs')['textScale'] == 1.3)
        deck.press('앱 보관함', '.tools')
        deck.press('앱별 키 배열 둘러보기', '.sheet')
        preview = f"""document.querySelector('[data-preview="{pack_id}"]')"""
        until('체험할 앱 목록', lambda: deck.js('!!' + preview))
        deck.js(preview + '.scrollIntoView({block:"center",behavior:"instant"})')
        deck.press(name, '.catalog-list')
        until('실기에서 체험 모드', lambda: deck.js("!!document.querySelector('.exit-demo')"))
        try:
            time.sleep(.45)
            assert deck.js('''(()=>{
              const label=document.querySelector('.tools .demo span'), text=document.createRange();
              text.selectNodeContents(label);
              const r=text.getBoundingClientRect(), b=label.closest('button').getBoundingClientRect();
              const x=document.querySelector('.exit-demo').getBoundingClientRect();
              return text.getClientRects().length===1 && r.left>=b.left && r.right<=b.right &&
                b.right+7.9<=x.left && b.y===x.y && x.right<=innerWidth && x.width>=48;
            })()''')
            if shape:
                assert deck.js("document.documentElement.classList.contains('large')")
                assert deck.js("document.querySelector('.key-area').dataset.shape") == shape
            deck.key(3)
            time.sleep(.25)
            assert pcs.sent() == before
        finally:
            deck.press('체험 끝내기', '.tools')
        until('실제 키 복귀', lambda: deck.js("!document.querySelector('.exit-demo') && !document.querySelector('main').inert && document.querySelector('.app-header').innerText.includes('Resolve')"))
    finally:
        deck.say('pref', key='textScale', value=scale)
        until('글자 크기 복구', lambda: deck.now('prefs')['textScale'] == scale)
