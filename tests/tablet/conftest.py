"""앱을 새로 넣고, 흉내 낸 두 컴퓨터를 QR로 등록하고, 상단에서 컴퓨터를 선택한 자리에서 시험을 시작한다."""
import time
from tempfile import TemporaryDirectory
from pathlib import Path

import pytest

import device
from device import App, Computers, Finger, ROOT, bring, until

FIGURES = []        # 잰 값. 끝에 모아 보여 준다.


def pytest_addoption(parser):
    parser.addoption('--apk', help='넣을 앱. 적지 않으면 dist의 것')
    parser.addoption('--keep', action='store_true', help='끝난 뒤에도 가상 태블릿을 켜 둔다')


def pytest_terminal_summary(terminalreporter):
    if FIGURES: terminalreporter.section('잰 값')
    for line in FIGURES: terminalreporter.write_line(line)


@pytest.fixture(scope='session')
def figure():
    """잰 값들의 가운데, 95%, 가장 늦은 값을 적고 셋을 돌려준다(ms)."""
    def add(name, values):
        v = sorted(values); three = v[len(v) // 2], v[min(len(v) - 1, int(len(v) * .95))], v[-1]
        FIGURES.append(f'{name}: 가운데 {three[0]:.1f} · 95% {three[1]:.1f} · 가장 늦음 {three[2]:.1f} ms ({len(v)}번)')
        return three
    add.note = FIGURES.append
    return add


@pytest.fixture(scope='session')
def tablet(request):
    mine = device.boot()
    try:
        device.settle()
        with TemporaryDirectory(prefix='deck-qr-') as folder:
            yield folder
    finally:
        if mine and not request.config.getoption('--keep'): device.off()


@pytest.fixture(scope='session')
def pcs():
    computers = Computers()
    yield computers
    computers.close()


@pytest.fixture(scope='session')
def app(tablet, pcs, request, figure):
    a = App(); found = sorted((ROOT / 'dist').glob('*-Tablet.apk'), key=lambda f: f.stat().st_mtime)
    apk = Path(request.config.getoption('--apk') or (found or [''])[-1]); assert apk.is_file(), '앱이 없습니다. scripts\\build.ps1로 먼저 만드세요.'
    request.addfinalizer(a.disconnect)
    a.install(apk); a.clear(); a.start()
    pairing = lambda: a.now('setup')['pairing']['step']
    for n, os_ in enumerate(('windows', 'macos')):
        if n:
            a.press('설정', '.tools'); a.press('컴퓨터 등록', '.sheet')
            until('등록 방법 고르기', lambda: pairing() == 'choose')
        device.poster(pcs.invite(os_), tablet)
        a.press('QR 코드 스캔'); since = time.monotonic()
        until(f'{n + 1}번째 등록', lambda: pairing() == 'done', 45)
        figure.note(f'{n + 1}번째 컴퓨터를 카메라로 등록: {time.monotonic() - since:.1f}초')
        until('연결 완료', lambda: len(a.now('hosts')) == n+1 and all(h['link'] == 'up' for h in a.now('hosts')))
        a.press('마치기', '.paired')
        until('등록 닫기', lambda: pairing() == 'idle')
        a.ready()
    until('두 컴퓨터 연결', lambda: [h['link'] for h in a.now('hosts')] == ['up', 'up'])
    for os_ in ('windows','macos','windows'):
        a.select_pc(os_)
    yield a
    assert a.js('lab.errors') == []


@pytest.fixture(scope='session')
def finger(tablet):
    f = Finger()
    yield f
    f.close()


@pytest.fixture
def deck(app, pcs):
    """Windows를 제어하고 있고, 아무 판도 열려 있지 않고, Resolve가 앞에 있는 자리."""
    if app.now('edit')['active']: app.say('edit.discard')
    if app.now('incoming'): app.say('import.cancel')
    for _ in range(3):
        if app.sheet() or app.js("!!document.querySelector('.drawer:not([hidden])')"):
            app.back(); time.sleep(.4)
        else: break
    app.select_pc('windows')
    bring(app, pcs, 'resolve', 'edit')
    return app
