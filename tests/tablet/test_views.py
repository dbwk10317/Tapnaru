"""실제 APK, 가상 태블릿과 모의 PC. 시험용 창에만 누름을 보낸다."""
import time

import pytest

from device import bring, sh, until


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
        deck.press('앱별 키 배치 둘러보기', '.sheet')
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


def test_dock(deck, pcs):
    """실제로 누른 독 아이콘은 등록된 창 한 개만 앞으로 가져온다."""
    bring(deck, pcs, 'blender', 'OBJECT')
    bring(deck, pcs, 'resolve', 'edit')
    target = deck.now('route')['target']
    before, other = pcs.sent(), pcs.sent('macos')
    current = lambda: deck.js("document.querySelector('.app-dock [aria-current=true]')?.title")
    until('독에 현재 앱 표시', lambda: current() == 'DaVinci Resolve')
    deck.press('Blender 창으로 전환', '.app-dock')
    until('컴퓨터의 새 창 확인', lambda: current() == 'Blender' and not deck.now('deck')['pending'])
    assert deck.now('deck')['app']['ref'] == 'windows:blender'
    assert deck.now('route')['target'] == target
    assert pcs.sent() == [*before, 'host.focus'] and pcs.sent('macos') == other
    # 현재 앱은 홈에서 그 덱으로 돌아오기만 한다. 창 전환 명령을 두 번 보내지 않는다.
    deck.say('home', on=True)
    until('홈', lambda: deck.now('deck')['home'])
    deck.press('Blender, 현재 앱', '.app-dock')
    until('현재 앱의 덱으로 복귀', lambda: not deck.now('deck')['home'] and
          (deck.now('deck')['app'] or {}).get('ref') == 'windows:blender')
    assert pcs.sent() == [*before, 'host.focus'] and pcs.sent('macos') == other
    deck.press('설정', '.tools')
    deck.press('하단에 실행 중인 앱 표시', '.sheet')
    until('독 숨김', lambda: not deck.now('prefs')['dock'] and deck.js("document.querySelector('.app-dock').hidden"))
    deck.press('하단에 실행 중인 앱 표시', '.sheet')
    until('독 복귀', lambda: current() == 'Blender')
    deck.back()


def test_native_choices(deck):
    """WebView의 시스템 선택 창에서 실제 항목을 누른다. 화면 글자와 저장된 값 모두 확인한다."""
    def choose(key, label, value):
        menu = f"document.querySelector('select[data-pref={key}]')"
        # Android 36 태블릿에서는 항목이 select 바로 아래의 별도 창에 뜬다.
        # WebView의 DOM과 UI Automator 양쪽에서 이 목록의 행은 보이지 않는다.
        labels = deck.js(f'[...{menu}.options].map(o => o.label)')
        x, y, _, height = deck.spot(menu)
        deck.tap(menu)
        time.sleep(.4)
        sh(f'input tap {round(x)} {round(y + (labels.index(label) + 1) * height)}')
        until(label + ' 적용', lambda: deck.now('prefs')[key] == value and deck.js(menu + '.value') == value)
        time.sleep(.4)

    deck.press('설정', '.tools')
    time.sleep(.5)
    try:
        choose('lang', 'English', 'en')
        assert deck.js('document.documentElement.lang') == 'en'
        choose('skin', 'Aurora Glass', 'aurora')
        assert deck.js('document.documentElement.dataset.theme') == 'light'
        choose('skin', 'Silver Glass', 'silver')
        choose('lang', '한국어', 'ko')
        choose('skin', '스페이스 글라스', 'space')
        assert deck.js('document.documentElement.dataset.theme') == 'dark'
    finally:
        deck.say('pref', key='lang', value='ko')
        deck.say('pref', key='skin', value='space')
        deck.back()


def test_agent_usage(deck, pcs):
    """실제 APK에서 앱을 바꾸면 해당 컴퓨터가 보낸 한도만 보여야 한다."""
    def report(os_, values):
        pcs.ask('usage', os=os_, agents=[
            {'id': name, 'ageMs': 0, 'limits': [
                {'minutes': 300, 'used': percent, 'leftMs': 600_000, 'model': None},
            ]}
            for name, percent in values.items()
        ])

    def front(pack, title):
        ref = 'windows:trial-' + pack
        pcs.ask('app', os='windows', ref=ref, name=title, pack=pack, install=True)
        until(title, lambda: any(a['ref'] == ref for a in deck.now('library')['apps'])
              and (deck.now('deck')['app'] or {}).get('ref') == ref)
        if (deck.now('deck').get('unregistered') or {}).get('appRef') == ref:
            deck.say('app.add', hostId=deck.now('deck')['hostId'], ref=ref)
        until(title + ' 사용 준비', lambda: not deck.now('deck').get('unregistered'))

    def readings():
        return deck.js("""[...document.querySelectorAll('.agent-bar:not([hidden]) .agent-stat')]
            .map(el=>[el.querySelector('strong').textContent,el.querySelector('.agent-percent')?.textContent ?? ''])""")

    before = pcs.sent(), pcs.sent('macos')
    try:
        report('macos', {'claude': 92})
        report('windows', {'claude': 36, 'codex': 62, 'gemini': 84})
        front('orca', 'Orca')
        until('Orca의 세 한도', lambda: readings() == [['Claude', '36%'], ['Codex', '62%'], ['Gemini', '84%']])
        time.sleep(.35)
        deck.tap("document.querySelector('.agent-bar')")
        until('사용량 상세', lambda: deck.sheet() == 'agents')
        deck.back()
        until('키로 돌아가기', lambda: not deck.sheet())
        for name, source, percent in [('ChatGPT', 'Codex', '62%'), ('Gemini', 'Gemini', '84%'),
                                      ('Antigravity', 'Gemini', '84%'), ('Claude', 'Claude', '36%')]:
            front(name.lower(), name)
            until(name + '의 사용량', lambda: readings() == [[source, percent]])
        report('windows', {})
        until('다른 컴퓨터 값은 숨김', lambda: readings() == [['Claude', '']])
        pcs.front('resolve', 'edit')
        until('다른 앱에서 사용량 행 제거', lambda: not readings())
        assert before == (pcs.sent(), pcs.sent('macos'))
    finally:
        report('windows', {})
        report('macos', {})
