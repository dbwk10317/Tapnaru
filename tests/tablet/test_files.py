"""배열과 설정을 파일로 내보내고 들여온다. 파일을 고르는 창은 안드로이드의 것이다."""
import json
import re
import tempfile
import time
from pathlib import Path

import pytest

from device import ROOT, adb, bring, menu, sh, until

FOLDER = '/sdcard/Download'
REASONS = json.loads((ROOT / 'contract/reasons.json').read_text('utf-8'))['codes']


def picker(text):
    """안드로이드의 창에서 그 글을 찾아 누른다."""
    def find():
        ui = adb('exec-out', 'uiautomator', 'dump', '/dev/tty')
        return re.search(rf'<node[^>]*(?:text|content-desc)="(?:{text})"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', ui)
    x1, y1, x2, y2 = map(int, until(f"고르는 창의 '{text}'", find, 12, .3).groups()); sh(f'input tap {(x1 + x2) // 2} {(y1 + y2) // 2}')


def put(name, text):
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / name; file.write_text(text if isinstance(text, str) else json.dumps(text, ensure_ascii=False), 'utf-8'); adb('push', str(file), f'{FOLDER}/{name}')
    # 전체 저장소 스캔은 창이 열린 뒤에 끝날 수 있다. 방금 쓴 파일만 색인하고 확인한다.
    sh(f'content call --uri content://media --method scan_file --arg {FOLDER}/{name}')
    until('다운로드 목록에 반영', lambda: name in sh('content query --uri content://media/external/file --projection _display_name'), 10, .2)


def bring_in(app, name): menu(app, '가져오기'); picker(re.escape(name))


@pytest.fixture(scope='module')
def file(app, pcs):
    """8번에 연속 동작이 있는 Blender 배열을 내보낸 파일"""
    sh('rm -f ' + ' '.join(f'{FOLDER}/{name}.json' for name in ['deck-profile','same','new','odd','import_invalid','import_newer']))
    bring(app, pcs, 'blender', 'OBJECT')
    app.say('edit.begin'); app.say('edit.steps', cell=8, steps=['blender.frame', 'wait:3000', 'blender.front']); app.say('edit.commit'); until('저장', lambda: not app.now('edit')['active'] and app.slot(8)['actionId'] == 'deck.steps')
    menu(app, '내보내기'); picker('SAVE|Save|저장'); until('내보냄', lambda: 'deck-profile.json' in sh(f'ls {FOLDER}'))
    text = until('다 적음', lambda: sh(f'cat {FOLDER}/deck-profile.json')); app.back(); time.sleep(.4)
    return json.loads(text)


def test_exported(file):
    """기기의 이름이나 주소는 파일에 들어 있지 않다."""
    text = json.dumps(file, ensure_ascii=False); assert file['kind'] == 'deck-profile' and any(a['pack'] == 'blender' for a in file['apps'])
    assert not re.search(r'작업실|MacBook|10\.0\.2\.|host-desk|host-book', text), text


def test_same(file, deck):
    """방금 내보낸 것을 들여오면 바꿀 것이 없다고 말한다."""
    put('same.json', {**file, 'prefs': None}); bring_in(deck, 'same.json'); seen = until('미리보기', lambda: deck.now('incoming'))
    assert seen['layouts'] == [] and seen['same'] == len(file['apps']); deck.press('닫기', '.sheet'); until('닫기', lambda: deck.now('incoming') is None)


def test_choose_and_undo(file, deck, pcs):
    """고친 배열은 골라야만 덮어쓰고, 되돌리면 모두 앞의 모습이 된다."""
    bring(deck, pcs, 'blender', 'OBJECT'); new = json.loads(json.dumps(file)); app = next(a for a in new['apps'] if a['pack'] == 'blender'); new['apps'] = [app]
    app['cells']['object/0/8']['label'] = '점검 둘'; app['cells']['object/0/1'] = {'action': 'blender.save', 'label': None, 'icon': None, 'hold': None, 'double': None, 'name': None}; new['prefs']['theme'] = 'dark'
    new['prefs']['skin'] = 'frost'
    now = lambda: (deck.slot(1)['label']['ko'], deck.slot(8)['label']['ko'], deck.now('prefs')['theme'], deck.now('prefs')['skin']); before = now()
    put('new.json', new); bring_in(deck, 'new.json'); seen = until('미리보기', lambda: deck.now('incoming')); assert seen['layouts'][0]['replaces'] and seen['layouts'][0]['changed'] == 2 and now() == before
    assert seen['prefs']['skin'] == 'silver'  # 구버전 이름을 읽고 새 테마로 표시한다.
    time.sleep(.5); deck.tap("document.querySelector('.sheet .import-layout button')"); deck.press('2개 가져오기', '.sheet'); until('넣음', lambda: deck.now('incoming') is None); time.sleep(.3); assert now() == ('저장', '점검 둘', 'dark', 'silver')
    deck.press('되돌리기'); time.sleep(.5); assert now() == before


@pytest.mark.parametrize('text, code', [('{oops', 'import_invalid'), ({'kind': 'deck-profile', 'format': 99, 'apps': []}, 'import_newer')])
def test_refused(text, code, deck, file):
    """파일마다 새 경고가 정확해야 한다. 파일 선택기에서 돌아와 제어를 되찾아도 배열과 설정은 그대로다."""
    name = code + '.json'
    put(name, text)
    def layout():
        return [(s['actionId'], s['label']) for s in deck.now('deck')['slots']]

    previous = (deck.now('notice') or {}).get('id')
    before = layout(), deck.now('prefs')
    bring_in(deck, name)

    def warning():
        n = deck.now('notice')
        return n and n['id'] != previous and n['tone'] == 'warn' and n['text']['ko']

    assert until('파일 경고', warning) == REASONS[code]['short']['ko']
    assert deck.now('incoming') is None
    deck.ready()
    assert (layout(), deck.now('prefs')) == before
