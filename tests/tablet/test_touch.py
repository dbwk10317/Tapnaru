"""손가락 여럿, 손바닥, 미끄러짐, 길게, 두 번, 되풀이. 컴퓨터가 실제로 실행한 것만 센다."""
import math
import time

import pytest

from device import until

PALM = 220      # 닿은 넓이. 유리의 27mm쯤이다.
PLAYS = {}


def case(name, want, after=900):
    def add(play): PLAYS[name] = play, want, after
    return add


@case('한 번 누른다', lambda k: [k[5]])
def _(f, at): f.tap(*at(5))


@case('둘째 손가락은 버린다', lambda k: [k[5]])
def _(f, at): f.down(*at(5)); f.wait(40); f.down(*at(6), 1); f.wait(60); f.up(1); f.wait(40); f.up()


@case('첫 손가락을 먼저 떼도 하나만 실행한다', lambda k: [k[5]])
def _(f, at): f.down(*at(5)); f.wait(40); f.down(*at(6), 1); f.wait(40); f.up(); f.wait(60); f.up(1)


@case('얹힌 손바닥은 실행하지 않는다', lambda k: [])
def _(f, at): f.down(*at(7), size=PALM); f.wait(1800); f.up()


@case('스친 손바닥도 실행하지 않는다', lambda k: [])
def _(f, at): f.down(*at(5), size=PALM); f.wait(90); f.up()


@case('닿은 뒤에 커지는 것도 손바닥이다', lambda k: [])
def _(f, at): f.down(*at(7), size=80); f.wait(60); f.size(130); f.wait(60); f.size(PALM); f.wait(700); f.up()


@case('두 점으로 나뉘어 얹힌 손', lambda k: [])
def _(f, at): f.down(*at(7), size=90); f.wait(30); f.down(*at(11), 1, 100); f.wait(900); f.up(); f.up(1)


@case('터치 칩이 손바닥이라고 알려 온 접촉', lambda k: [])
def _(f, at): f.down(*at(5)); f.wait(60); f.down(*at(6), 1); f.wait(40); f.palm(); f.wait(40); f.up(); f.wait(60); f.up(1)


@case('얹은 손바닥이 다른 누름을 막지 않는다', lambda k: [k[5]])
def _(f, at): f.down(*at(7), size=PALM); f.wait(1700); f.down(*at(5), 1); f.wait(70); f.up(1); f.wait(180); f.up()


@case('밖으로 나갔다 돌아오면 무효다', lambda k: [])
def _(f, at):
    f.down(*at(5)); f.wait(40)
    for i in range(1, 7): f.move(*at(5, i / 8)); f.wait(8)
    f.move(*at(5)); f.wait(40); f.up()


@case('칸 안에서 떨리는 것은 괜찮다', lambda k: [k[5]])
def _(f, at):
    # 손끝은 한 번에 조금씩 움직인다. 칸의 절반을 건너뛰면 안드로이드가 다음 자리를 앞서 짐작하다가 칸 밖이라고 알려 온다.
    f.down(*at(5)); f.wait(20)
    for i in range(40): f.move(*at(5, .3 * math.sin(i * .4), .25 * math.sin(i * .6))); f.wait(8)
    f.up()


@case('스무 번을 빠르게 두드린다', lambda k: [k[5]] * 20)
def _(f, at):
    for _ in range(20): f.tap(*at(5), hold=30, gap=60)


@case('길게 누르면 둘째 동작만 한다', lambda k: ['common.copy'])
def _(f, at): f.down(*at(1)); f.wait(700); f.up()


@case('짧게 누르면 첫 동작만 한다', lambda k: [k[1]])
def _(f, at): f.tap(*at(1), hold=300)


@case('두 번 누르면 둘째 동작만 한다', lambda k: ['common.paste'])
def _(f, at): f.tap(*at(2), hold=50, gap=90); f.tap(*at(2), hold=50)


@case('천천히 두 번은 첫 동작 두 번이다', lambda k: [k[2]] * 2)
def _(f, at): f.tap(*at(2), hold=50, gap=500); f.tap(*at(2), hold=50)


@case('두 번을 기다리다 다른 키를 누르면 차례대로 한다', lambda k: [k[2], k[5]])
def _(f, at): f.tap(*at(2), hold=50, gap=60); f.tap(*at(5), hold=50)


@case('누르고 있으면 되풀이한다', lambda k: lambda ran: set(ran) == {k[3]} and 10 <= len(ran) <= 13)
def _(f, at): f.down(*at(3)); f.wait(1500); f.up()


@case('되풀이하는 동안 손바닥이 닿으면 멈춘다', lambda k: lambda ran: set(ran) == {k[3]} and 3 <= len(ran) <= 6)
def _(f, at): f.down(*at(3)); f.wait(900); f.down(*at(11), 1, PALM); f.wait(1200); f.up(); f.up(1)


@case('무거운 일은 짧게 누르면 아무것도 하지 않는다', lambda k: [])
def _(f, at): f.tap(*at(4), hold=350)


@case('무거운 일은 0.5초를 채워야 한다', lambda k: [k[4]])
def _(f, at): f.down(*at(4)); f.wait(650); f.up()


@case('무거운 일을 채우는 순간 다른 손가락이 닿아 있으면 하지 않는다', lambda k: [])
def _(f, at): f.down(*at(4)); f.wait(200); f.down(*at(5), 1); f.wait(450); f.up(); f.up(1)


@case('무거운 일을 채우는 동안 스친 손가락은 괜찮다', lambda k: [k[4]])
def _(f, at): f.down(*at(4)); f.wait(150); f.down(*at(5), 1); f.wait(60); f.up(1); f.wait(450); f.up()


@pytest.fixture
def keys(deck):
    """1번은 길게, 2번은 두 번, 3번은 되풀이, 4번은 길게 눌러야 하는 무거운 일로 바꾼 배열. 칸마다의 동작을 준다."""
    if deck.slot(4)['gesture'] != 'hold':
        deck.say('edit.begin'); until('편집', lambda: deck.now('edit')['active'])
        for cell, hold, double in ((1, 'common.copy', None), (2, 'none', 'common.paste'), (3, 'repeat', None)): deck.say('edit.gesture', cell=cell, hold=hold, double=double)
        heavy = next(a['id'] for a in deck.now('edit')['actions'] if a['gesture'] == 'hold' and a['id'].startswith('resolve.'))
        deck.say('edit.assign', cell=4, actionId=heavy); deck.say('edit.commit'); until('저장', lambda: not deck.now('edit')['active'] and deck.slot(4)['gesture'] == 'hold'); time.sleep(1)
    return {s['cell']: s['actionId'] for s in deck.now('deck')['slots']}


@pytest.mark.parametrize('name', PLAYS)
def test_key(name, keys, deck, pcs, finger):
    play, want, after = PLAYS[name]; want = want(keys); before = len(pcs.sent())
    spots = {c: deck.cap(c) for c in range(1, 13)}
    at = lambda cell, dx=0, dy=0: (spots[cell][0] + dx * spots[cell][2], spots[cell][1] + dy * spots[cell][3])
    finger.play(lambda f: play(f, at), after); ran = pcs.sent()[before:]
    assert want(ran) if callable(want) else ran == want, ran


@pytest.mark.parametrize('where', ['button.mic', '.fader'], ids=['마이크', '음량'])
def test_palm_elsewhere(where, deck, finger):
    """키가 아닌 곳에 얹힌 손바닥이 마이크를 끄거나 음량을 바꾸지 않는다."""
    now = lambda: (deck.now('audio')['output'].get('volume'), [m['live'] for m in deck.now('audio')['mics']])
    deck.press('공통 도구')
    until('공통 도구', lambda: deck.js("!!document.querySelector('.rail:not([inert])')?.offsetWidth"))
    x, y, _, _ = deck.spot(f"document.querySelector('{where}')"); before = now()

    def rest(f):
        f.down(x, y, size=PALM)
        for i in range(1, 9): f.wait(16); f.move(x + (i * 12 if where == '.fader' else 0), y)
        f.up()
    finger.play(rest, 700)
    assert now() == before
    deck.back(); time.sleep(.5)


@pytest.mark.parametrize('dx, dy, opens', [(0, 0, True), (15, 0, True), (0, 24, True), (-90, 0, False)], ids=['곧은 누름', '10px 구른 손끝', '16px 내려간 손끝', '60px 미끄러진 손끝'])
def test_button(dx, dy, opens, deck, finger):
    """보통 단추. 구른 손끝은 받아 주고 미끄러진 손끝은 버린다. 어느 쪽이든 눌린 모습이 남지 않는다."""
    x, y, _, _ = deck.spot(deck.find('설정'))

    def roll(f):
        f.down(x, y); f.wait(15)
        for i in range(1, 7): f.move(x + dx * i / 6, y + dy * i / 6); f.wait(8)
        f.up()
    finger.play(roll, 450)
    assert bool(deck.sheet()) == opens
    assert deck.js("[...document.querySelectorAll('button')].filter(b=>b.matches(':active,[data-touch]')).length") == 0


def test_button_mashed(deck, finger):
    """같은 자리를 연타하면 바뀐 단추는 실행하지 않는다. 반응 보호 시간이 지난 뒤의 누름은 매번 받는다."""
    x, y, _, _ = deck.spot(deck.find('설정')); deck.js("window.clicks=0;addEventListener('click',()=>clicks++,true)")

    def mash(f):
        for _ in range(12): f.tap(x, y, hold=40, gap=110)
    finger.play(mash, 700)
    assert deck.sheet() == 'settings' and deck.js('clicks') == 1
    finger.play(lambda f: [f.tap(x, y, hold=40, gap=360) for _ in range(11)], 700)
    assert not deck.sheet() and deck.js('clicks') == 12
