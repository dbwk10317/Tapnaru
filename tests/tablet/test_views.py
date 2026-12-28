"""실제 APK, 가상 태블릿과 모의 PC. 시험용 창에만 누름을 보낸다."""
import time

import pytest

from device import until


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
