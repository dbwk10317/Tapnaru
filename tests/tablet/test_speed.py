"""손가락이 닿은 때부터 눌린 모습과 결과까지, 앱이 바뀐 때부터 새 배열까지를 앱 안의 시계로 잰다. 진짜 태블릿은 더 느리다."""
import random
import time

from device import bring

TOUCH = '''(()=>{window.felt=[];if(window.feeling)return;window.feeling=1;
const drawn=o=>requestAnimationFrame(()=>{const c=new MessageChannel();c.port1.onmessage=()=>o.drawn=performance.now();c.port2.postMessage(0)});
addEventListener('pointerdown',e=>{const o={down:e.timeStamp,known:performance.now()};felt.push(o);drawn(o)},true);addEventListener('pointerup',e=>{const o=felt.at(-1);if(o)o.up=e.timeStamp},true)})()'''
DECK = '''(()=>{window.decks=[];window.opened=0;if(window.watching)return;window.watching=1;
deckNative.addEventListener('message',e=>{const m=JSON.parse(e.data);if(m.m!=='state'||!m.patch.deck||m.patch.deck.pending)return;const o={at:performance.now(),ref:m.patch.deck.app?.ref};decks.push(o);
requestAnimationFrame(()=>{const c=new MessageChannel();c.port1.onmessage=()=>o.drawn=performance.now();c.port2.postMessage(0)})});
new MutationObserver(()=>{if(document.querySelectorAll('[data-cell][data-phase=ready]').length>8)opened=performance.now()}).observe(document.body,{subtree:true,attributes:true,attributeFilter:['data-phase']})})()'''


def test_press(deck, pcs, finger, figure):
    bring(deck, pcs, 'chrome'); time.sleep(1); deck.js(TOUCH)
    cells = [s['cell'] for s in deck.now('deck')['slots'] if s['state'] == 'ready' and s['gesture'] == 'tap']; spots = {c: deck.cap(c)[:2] for c in cells}
    before = len(pcs.sent()); deck.js('felt.length=0;lab.said.length=0')

    def tap(f):
        for i in range(60): f.tap(*spots[cells[i % len(cells)]])
    finger.play(tap, 600); assert len(pcs.sent()) - before == 60
    felt = [o for o in deck.js('felt') if 'up' in o]; results = deck.js("lab.said.filter(m=>m.m==='result').map(m=>m.at)"); assert len(felt) == 60 == len(results)
    figure('손가락이 닿음 → 화면이 앎', [o['known'] - o['down'] for o in felt])
    assert figure('손가락이 닿음 → 눌린 모습', [o['drawn'] - o['down'] for o in felt])[1] < 80
    assert figure('손가락을 뗌 → 결과가 화면에', [r - o['up'] for o, r in zip(felt, results)])[1] < 50


def test_switch(deck, pcs, figure):
    apps = [('resolve', ('edit', 'color')), ('blender', ('OBJECT', 'EDIT_MESH', 'SCULPT')), ('chrome', (None,)), ('notes', (None,))]
    for name, modes in apps[:3]: bring(deck, pcs, name, modes[0])
    deck.js(DECK); pick = random.Random(3); last = None; shown, ready = [], []
    for _ in range(40):
        name, modes = last = pick.choice([a for a in apps if a is not last]); deck.js('decks.length=0;opened=0'); since = deck.js('performance.now()'); pcs.front(name, pick.choice(modes)); time.sleep(.75)
        new = next(o for o in deck.js('decks') if o['ref'] == f'windows:{name}'); shown.append(new['drawn'] - since); ready.append(deck.js('opened') - since)
    assert figure('앱이 바뀜 → 새 배열이 보임', shown)[1] < 250
    # 새 배열은 손이 옛 배열을 누르던 중일 수 있어 0.28초를 더 쉰다.
    assert figure('앱이 바뀜 → 새 키를 누를 수 있음', ready)[1] < 250 + 280
    # 마구 바꾼 뒤에는 마지막 것이 남는다.
    for _ in range(200): name, modes = pick.choice(apps); mode = pick.choice(modes); pcs.front(name, mode)
    time.sleep(1.2); now = deck.now('deck'); assert now['app']['ref'] == f'windows:{name}' and not now['pending']
