"""진짜 엔진과 이어진 화면을 무작위로 만진다.

  python -X utf8 tools/storm.py              씨앗 여섯, 저마다 40초
  python -X utf8 tools/storm.py 60 120       씨앗의 수와 저마다의 시간(초)
  python -X utf8 tools/storm.py =7 60        씨앗 하나만. =7-12는 일곱째부터 열둘째까지
  --plain  그래픽 칩을 쓰지 않는 평면 화면    --at N  몇 개를 한꺼번에(기본 셋)    --trace  한 일을 모두 적는다
  --lists  판의 목록만 만진다. 손가락 넷까지 겹쳐 밀고 쉬고 이어받고 던진다

엔진과 두 컴퓨터는 android/dev가 이 PC에서 돌린다. 태블릿 앱과 같은 엔진이고 컴퓨터는 흉내 낸 것이라 이 PC에는 아무 키도 들어가지 않는다.
여러 손가락과 손바닥, 자판, 화면 읽기 프로그램, 뒤로 가기가 화면 아무 데나 닿는 동안 컴퓨터의 앱과 모드, 연결 대상, 네트워크, OBS가 함께 바뀐다.

언제나 지켜야 하는 것(storm.js가 그 자리에서 가린다)
  - 나가는 키는 손이 닿은 순간 거기 적혀 있던 바로 그 키다. 벗어난 손, 거둔 손, 잠긴 키에서는 아무것도 나가지 않는다.
  - 일하는 단추는 손가락 가운데가 닿은 단추, 틈이면 12px 안에서 가장 가까운 단추다. 손가락이 굵어도, 굴러도 옆 단추가 일하지 않는다.
  - 누를 수 있어 보이는 키와 단추를 깨끗이 눌렀으면 반드시 일한다. 다른 손이 어디에 얹혀 있든, 스크롤하고 있든 그렇다.
  - 소리와 마이크는 보고 있던 것의 반대로만 바뀐다. 사람이 시키지 않은 말은 나가지 않는다.
  - 넘치는 목록은 다른 손이 얹혀 있어도 손가락이 온 길 그대로 따라온다. 멈췄다가 놓으면 서고, 휙 놓으면 더 흐른다.
손을 떼고 몇 초마다 쉴 때 지켜야 하는 것
  - 눌린 모습이나 끌던 자취가 남지 않고, 어디에 들어가 있든 뒤로 가기로 빠져나온다.
  - 조금씩 고쳐 그려 온 화면이 같은 상태를 처음부터 그린 화면과 똑같다. 열어 둔 판도 그렇다. 잘리거나 겹친 글이 없다.
  - 컴퓨터에서 실행된 것은 모두 누른 것이고, 보냈다고 한 것은 모두 실행됐다. 바로 다시 누를 수 있다.
"""
import collections
import difflib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from playwright.sync_api import sync_playwright

UI = Path(__file__).resolve().parents[1]
ROOT = UI.parent
JAVA = Path(os.environ['JAVA_HOME']) / 'bin/java.exe' if os.environ.get('JAVA_HOME') else 'java'
SIZES = [(1280, 800), (1280, 800), (1280, 752), (1138, 711), (960, 600)]
# 화면 배율을 가장 크게 쓰는 태블릿, 나눠 쓰는 화면, 떠 있는 작은 창. 키 자리가 위아래로 흐른다.
NARROW = [(854, 534), (854, 534), (640, 800), (500, 760), (390, 700)]
APPS = {'blender': ('Blender', 'blender', ['OBJECT', 'OBJECT', 'EDIT_MESH', 'EDIT_MESH', 'SCULPT', 'EDIT_CURVE', None]), 'resolve': ('DaVinci Resolve', 'resolve', ['edit', 'edit', 'color', 'cut', 'fusion', 'fairlight', 'deliver', None]),
        'chrome': ('Chrome', 'chrome', []), 'notes': ('Notes', None, []), 'explorer': ('파일 탐색기', 'files', []), 'finder': ('Finder', 'files', [])}
RAIL = {'volume': 'host.volume', 'mute': 'host.mute', 'mic': 'host.mic', 'output': 'host.output', 'output.settings': 'host.output.open', 'capture': 'common.capture', 'pin.return': 'host.open'}
SCENES = ['대기 화면', '게임', '카메라', '화면 공유', '마무리']
# 세상에서 일어나는 일과 그 무게. 앞의 묶음은 판을 열어 둔 채로도 일어난다. 제어권이 흔들리면 판은 닫힌다.
WORLD = dict(app=30, mode=14, desk=4, typing=7, lock=5, obs=8, sound=8, usage=4, jobs=6, pref=5)
ROUTE = dict(select=12, net=4, trouble=5, screen=3, key=6, file=3)
# 판과 그것을 여는 단추
SHEETS = {'library': '[data-opens=library]', 'settings': '[data-opens=settings]', 'history': '[data-opens=history]', 'agents': '.cap.agent', 'monitor': '.metrics', 'output': '.rail .output'}
# 그 판에 적힌 것을 바꾸는 일. 판을 열어 둔 동안에는 이것이 절반이다.
ABOUT = {'library': dict(app=1), 'settings': dict(pref=1), 'agents': dict(usage=1), 'monitor': dict(jobs=1), 'output': dict(sound=1)}
# 처음부터 놓아두는 연속 동작. 한 앱 안에서 끝나는 것과 앱을 건너는 것이다.
RUNS = {11: ['blender.frame', 'wait:2000', 'blender.move'], 12: ['blender.frame', 'open:windows:resolve', 'resolve.marker', 'wait:500']}


class Wrong(Exception): pass


class Brain:
    """화면 없는 태블릿과 흉내 낸 두 컴퓨터. 부탁 한 줄에 답 한 줄이다."""

    def __init__(self):
        lib = Path(os.environ.get('DECK_BRAIN') or ROOT / 'android/dev/build/install/dev/lib')
        if not lib.is_dir(): sys.exit('흉내 낸 컴퓨터가 없습니다. scripts\\test.ps1 storm 으로 부르면 만들어 줍니다.')
        self.folder = tempfile.TemporaryDirectory(prefix='deck-storm-', ignore_cleanup_errors=True); self.log = Path(self.folder.name) / 'errors.txt'
        utf8 = [f'-D{k}=UTF-8' for k in ('file.encoding', 'stdout.encoding', 'stderr.encoding', 'stdin.encoding')]
        self.p = subprocess.Popen([JAVA, '-Xms32m', '-Xmx512m', '-XX:+UseSerialGC', '-Ddeck.local=true', *utf8, f'-Dui={UI / "dist/dev/deck"}', '-cp', f'{lib}/*', 'deck.dev.MainKt', self.folder.name, '0', 'sim'],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(self.log, 'w', encoding='utf-8'), encoding='utf-8', creationflags=subprocess.CREATE_NO_WINDOW)
        self.port = json.loads(self.p.stdout.readline())['port']
        self.say('ready'); until('엔진', lambda: self.now('setup'))

    def ask(self, do, **more):
        self.p.stdin.write(json.dumps({'do': do, **more}, ensure_ascii=False) + '\n'); self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line: raise Wrong('엔진이 꺼졌다: ' + self.log.read_text('utf-8')[-2000:])
        return json.loads(line)['r']

    def say(self, t, **more): self.ask('ui', intent={'t': t, **more})
    def now(self, part): return self.ask('state').get(part)
    def select_pc(self, os_):
        host = next((h for h in self.now('hosts') if h['os'] == os_ and h['link'] == 'up'), None)
        if host: self.say('route.pick', hostId=host['id'])

    def register(self, os_):
        step = lambda: self.now('setup')['pairing']['step']
        self.say('pair.open'); until('등록 방법 고르기', lambda: step() == 'choose')
        self.say('pair.scan'); until('카메라', lambda: step() == 'scanning')
        self.ask('scan', text=self.ask('invite', os=os_)); until('등록', lambda: step() == 'done', 20)

    def paired(self):
        self.say('pair.cancel')
        until('두 컴퓨터 연결', lambda: [h['link'] for h in self.now('hosts')] == ['up', 'up'])
        self.select_pc('windows')

    def close(self):
        try: self.p.stdin.close(); self.p.wait(10)
        except (OSError, subprocess.TimeoutExpired): self.p.kill()
        self.folder.cleanup()


def until(what, done, limit=15.0, step=.04):
    end = time.monotonic() + limit
    while True:
        if value := done(): return value
        if time.monotonic() > end: raise Wrong(f'{what}: {limit:g}초를 기다려도 되지 않았다')
        time.sleep(step)


class Storm:
    def __init__(self, seed, seconds, plain, trace):
        self.seed, self.seconds, self.plain = seed, seconds, plain; self.r = random.Random(seed * 7919); self.said = []; self.trace = trace
        self.count = collections.Counter(); self.points = {}; self.hands = []; self.world = {'windows': None, 'macos': None}
        self.sizes = NARROW if seed % 4 == 3 else SIZES; self.size = self.sizes[0]       # 넷에 하나는 작은 창에서 쓴다
        self.explored = seed % 5 == 4       # 다섯 씨앗에 하나는 화면 읽기 프로그램으로 쓴다
        self.grip = self.r.uniform(5, 21)   # 사람마다 손가락 굵기가 다르다(반지름 px). 굵을수록 브라우저가 과녁을 멀리 옮긴다
        self.start = time.monotonic()

    def note(self, text):
        self.said.append(f'{time.monotonic() - self.start:7.2f}  {text}')
        if self.trace: print(self.seed, self.said[-1], flush=True)

    # ── 화면 ──
    def open(self, browser):
        self.context = browser.new_context(has_touch=True, device_scale_factor=1.5, viewport=dict(width=1280, height=800), color_scheme='dark')
        self.failed = []
        for script in ('storm.js', 'shape.js'): self.context.add_init_script(path=str(Path(__file__).with_name(script)))
        self.url = f'http://127.0.0.1:{self.brain.port}/index.html?dev={self.brain.port}'
        self.page = self.visit(); self.cdp = self.context.new_cdp_session(self.page)
        self.audit = (UI / 'tools/audit.js').read_text('utf-8')

    def visit(self):
        page = self.context.new_page(); page.set_default_timeout(8000)
        page.on('pageerror', lambda e: self.failed.append('오류 ' + str(e))); page.on('console', lambda m: self.failed.append('오류 ' + m.text) if m.type == 'error' else None)
        page.on('requestfailed', lambda r: self.failed.append(f'받지 못함 {r.url[-60:]}') if not page.is_closed() else None)
        self.fit(page); page.goto(self.url); page.wait_for_selector('.cap[data-phase]', state='attached'); page.evaluate('document.fonts.ready.then(()=>1)')
        return page

    def fit(self, page): page.set_viewport_size(dict(width=self.size[0], height=self.size[1]))
    def js(self, code, *a): return self.page.evaluate(code, *a)
    def part(self, name):
        if (it := self.js('n => lab.now[n]', name)) is None: raise Wrong(f'화면이 떠났다: {self.page.url}')
        return it

    # ── 손가락 ──
    def touch(self, kind, points): self.cdp.send('Input.dispatchTouchEvent', dict(type='touch' + kind, touchPoints=[dict(x=round(x, 1), y=round(y, 1), id=n, radiusX=r, radiusY=r) for n, (x, y, r) in points.items()]))
    def down(self, x, y, r=None):
        r = r or self.grip * self.r.uniform(.85, 1.2)
        n = next(n for n in range(9) if n not in self.points); self.points[n] = (x, y, r); self.touch('Start', self.points)
        return n
    def move(self, n, x, y, r=None):
        x, y = min(max(x, 0), self.size[0] - 1), min(max(y, 0), self.size[1] - 1)       # 손가락은 유리 밖으로 나가지 않는다
        if n in self.points: self.points[n] = (x, y, r or self.points[n][2]); self.touch('Move', self.points)
    def up(self, n):
        if n in self.points: p = self.points.pop(n); self.touch('End', {n: p} if self.points else {})
    def lift(self):
        if self.points: self.points.clear(); self.touch('End', {})
    def cancel(self):
        if self.points: self.points.clear(); self.touch('Cancel', {})

    def within(self, s): r = self.r; return s['x'] + s['w'] * r.uniform(.15, .85), s['y'] + s['h'] * r.uniform(.15, .85)

    # 손짓 하나는 제너레이터다. 쉴 시간(초)을 낸다. 그래서 여러 손짓이 겹칠 수 있다.
    def tap(self, x, y, hold, r=None):
        n = self.down(x, y, r); yield hold
        if self.r.random() < .3: self.move(n, x + self.r.uniform(-7, 7), y + self.r.uniform(-7, 7)); yield .02
        self.up(n)
    def twice(self, x, y, gap):
        yield from self.tap(x, y, .05); yield gap; yield from self.tap(x + 2, y + 1, .05)
    def slide(self, x, y, to, steps, pause=.02, back=False, rest=.0):
        n = self.down(x, y); yield .04 + rest
        for i in range(1, steps + 1): self.move(n, x + (to[0] - x) * i / steps, y + (to[1] - y) * i / steps); yield pause
        if back: self.move(n, x, y); yield .05
        self.up(n)
    def flick(self, x, y, far):
        yield from self.slide(x, y, (x, y + far), self.r.randint(4, 6), .006)
        if self.r.random() < .6: yield self.r.uniform(.03, .4); yield from self.tap(x, y, .05)       # 흐르는 것을 멈춘다
    def palm(self, x, y):
        n = self.down(x, y, self.r.uniform(8, 20)); yield .04
        self.move(n, x + 1, y + 1, self.r.uniform(32, 70)); yield self.r.uniform(.05, .5); self.up(n)

    def gesture(self):
        r = self.r; spots = self.js('lab.spots()'); kinds = collections.defaultdict(list)
        for s in spots: kinds[s['kind']].append(s)
        weigh = dict(cap=46, fader=7, header=5, nav=10, rail=12, top=8, sheet=40, gate=16, scan=12, grip=26); have = [k for k in weigh if kinds[k]]
        if r.random() < .06 or not have: s = dict(kind='빈 데', name='', x=r.uniform(0, self.size[0] - 80), y=r.uniform(0, self.size[1] - 60), w=8, h=8, cell=0, field=False, flows=False)
        else:
            # 하고 있는 연속 동작을 다시 누르면 멈춘다. 그 사이는 짧으므로 일부러 고른다.
            doing, steps = ([s for s in kinds['cap'] if s[k]] for k in ('run', 'steps'))
            s = r.choice(doing if doing and r.random() < .5 else steps if steps and r.random() < .15 else kinds[r.choices(have, [weigh[k] for k in have])[0]])
        x, y = self.within(s); what = f"{s['kind']} {s['name'][:26]}"; dice = r.random(); editing = self.part('edit')['active'] and s['kind'] == 'cap'
        self.count['손짓'] += 1
        if s['kind'] != '빈 데' and r.random() < .16:       # 테두리 안팎과 단추 사이의 틈
            d = r.uniform(-9, 15); side = r.randrange(4); self.count['틈'] += 1; what += f' 테두리 {d:+.0f}'
            if side < 2: x = s['x'] - d if side else s['x'] + s['w'] + d
            else: y = s['y'] - d if side == 2 else s['y'] + s['h'] + d
            x, y = min(max(x, 0), self.size[0] - 1), min(max(y, 0), self.size[1] - 1)
        if s['kind'] == 'fader' and s['flows'] and dice < .45: d = r.uniform(-260, 260); self.note(f'막대 위에서 판을 민다 {d:.0f}'); self.count['막대 위에서 밈'] += 1; return self.slide(x, y, (x + r.uniform(-40, 40), y + d), r.randint(4, 14), r.uniform(.008, .03), back=r.random() < .3)
        if s['kind'] == 'fader': to = (s['x'] + s['w'] * r.uniform(-.1, 1.1), y + r.uniform(-30, 30)); self.note(f'음량을 끈다 {to[0]:.0f}'); return self.slide(x, y, to, r.randint(2, 14), r.uniform(.008, .06))
        if s['kind'] == 'header' or s['kind'] == 'nav' and dice < .25: d = r.choice([-1, 1]) * r.uniform(30, 300); self.note(f'옆으로 민다 {d:.0f}'); return self.slide(x, y, (x + d, y + r.uniform(-12, 12)), r.randint(3, 10))
        if s['kind'] == 'grip' and dice < .8: d = r.choice([r.choice(kinds['grip'])['y'] + 20 - y, r.uniform(-300, 300)]); self.note(f'손잡이를 끈다 {d:.0f}'); self.count['손잡이'] += 1; return self.slide(x, y, (x + r.uniform(-20, 20), y + d), r.randint(3, 14), r.uniform(.008, .03), back=r.random() < .2, rest=r.choice([0, 0, .2]))
        if editing and dice < .4 and len(kinds['cap']) > 1: t = r.choice(kinds['cap']); self.note(f"칸을 옮긴다 {s['cell']} → {t['cell']}"); return self.slide(x, y, self.within(t), r.randint(4, 12), rest=r.choice([0, 0, .1, .3, .4, .5]))
        if s['kind'] == 'sheet' and dice < .16 or s['flows'] and dice < .1: d = r.uniform(-260, 260); self.note(f'판을 민다 {d:.0f}'); return self.slide(x, y, (x + r.uniform(-20, 20), y + d), r.randint(4, 14), r.uniform(.008, .03), back=r.random() < .3)
        if s['kind'] == 'sheet' and dice < .24 or s['flows'] and dice < .18: d = r.choice([-1, -1, 1]) * r.uniform(60, 240); self.note(f'판을 휙 민다 {d:.0f}'); return self.flick(x, y, d)
        if dice < .62: self.note('누른다 ' + what); return self.tap(x, y, r.uniform(.02, .13))
        if dice < .74: self.note('길게 누른다 ' + what); return self.tap(x, y, r.uniform(.5, 1.0))
        if dice < .76: self.note('얹는다 ' + what); return self.tap(x, y, r.uniform(1.55, 2.4))
        if dice < .86: self.note('두 번 누른다 ' + what); return self.twice(x, y, r.uniform(.05, .3))
        if dice < .92: self.note('벗어났다 ' + what); return self.slide(x, y, (x + r.choice([-1, 1]) * r.uniform(20, 320), y + r.uniform(-120, 120)), r.randint(2, 8), back=r.random() < .5)
        if dice < .96: self.note('손바닥 ' + what); return self.palm(x, y)
        self.note('구른다 ' + what); return self.slide(x, y, (x + r.uniform(-11, 11), y + r.uniform(-11, 11)), 4)

    def keyboard(self):
        r = self.r; k = self.page.keyboard; self.count['자판'] += 1
        if self.js("document.activeElement?.matches('input:not([type=range])')") and r.random() < .7:
            text = r.choice(['메모', 'Save as', '아주 긴 이름을 붙여 본다', 'x', '녹화']); self.note(f'적는다 {text}')
            if r.random() < .5: k.press('Control+A')
            k.insert_text(text); return
        key = r.choices(['Tab', 'Shift+Tab', 'Enter', 'Space', 'ArrowLeft', 'ArrowRight', 'ArrowDown', 'ContextMenu', 'Escape'], [30, 6, 22, 14, 5, 5, 4, 4, 6])[0]; times = r.randint(1, 5) if 'Tab' in key else 1
        self.note(f'자판 {key}×{times}')
        for _ in range(times): k.press(key)

    def back(self):
        self.note('뒤로'); self.count['뒤로'] += 1
        self.js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}))")

    def reader(self):
        """화면 읽기 프로그램의 누름. 손가락도 마우스도 없이 사건으로만 온다. Chrome이 내는 차례 그대로다."""
        r = self.r; spots = [s for s in self.js('lab.spots()') if s['kind'] not in ('header',)]
        if not spots: return
        s = r.choice(spots); long = r.random() < .15; self.count['화면 읽기'] += 1; self.note(f"화면 읽기{' 길게' if long else ''} {s['kind']} {s['name'][:26]}")
        self.js('''([x,y,long])=>{ const at=document.elementFromPoint(x,y)?.closest('button,select,input')??document.elementFromPoint(x,y); if(!at)return;
          const box=at.getBoundingClientRect(), clientX=box.x+box.width/2, clientY=box.y+box.height/2;
          const say=(C,type,more={})=>at.dispatchEvent(new C(type,{bubbles:true,cancelable:true,composed:true,view:window,clientX,clientY,button:0,pointerId:1,pointerType:'mouse',isPrimary:true,...more}));
          if(long){ say(PointerEvent,'contextmenu',{button:-1}); return; }
          at.focus?.(); say(PointerEvent,'pointerdown',{buttons:1}); say(MouseEvent,'mousedown',{buttons:1}); say(PointerEvent,'pointerup'); say(MouseEvent,'mouseup'); say(PointerEvent,'click',{detail:1}); }''',
                [s['x'] + s['w'] / 2, s['y'] + s['h'] / 2, long])

    # ── 세상 ──
    def event(self, only=None):
        r = self.r; ask = self.brain.ask; route = self.brain.now('route') or {}; hosts = {h['id']: h['os'] for h in self.brain.now('hosts') or []}
        mine = hosts.get(route.get('target') or route.get('expected')) or 'windows'; os_ = mine if r.random() < .8 else 'macos' if mine == 'windows' else 'windows'; self.count['세상'] += 1
        setup = (self.brain.now('setup') or {}).get('pairing', {}).get('step') == 'choose'
        kinds = only or WORLD | ROUTE; kind = 'found' if setup and not only and r.random() < .5 else r.choices(list(kinds), list(kinds.values()))[0]
        if kind == 'app':
            name = r.choice([n for n in APPS if n != ('finder' if os_ == 'windows' else 'explorer')]); title, pack, modes = APPS[name]; mode = r.choice(modes) if modes else None; link = r.choice(['on', 'on', 'on', 'none']) if modes else 'none'; window = r.choice(['a', 'b', None])
            self.world[os_] = (name, window); self.note(f'앞에 온 앱 {os_} {name} {window} {link} {mode}')
            ask('app', os=os_, ref=f'{os_}:{name}', name=title, **({'pack': pack} if pack else {}), link=link, **({'mode': mode} if mode and link == 'on' else {}), **({'window': window} if window else {}))
        elif kind == 'mode':
            name, window = self.world[os_] or (None, None)
            if name and window and APPS[name][2]:
                mode = r.choice(APPS[name][2]); self.note(f'모드 {os_} {name} {mode}')
                ask('app', os=os_, ref=f'{os_}:{name}', name=APPS[name][0], pack=APPS[name][1], link='on', window=window, **({'mode': mode} if mode else {}))
        elif kind == 'desk': self.note(f'바탕 화면 {os_}'); self.world[os_] = None; ask('pc', os=os_, front=None)
        elif kind == 'typing': on = r.random() < .5; self.note(f'글자 {os_} {on}'); ask('pc', os=os_, text=on, ime=r.random() < .3, held=['Shift'] if r.random() < .2 else [])
        elif kind == 'lock': lock = r.choice([None, 'dialog_open', 'elevated_window']); self.note(f'막힘 {os_} {lock}'); ask('pc', os=os_, lock=lock)
        elif kind == 'select':
            to = r.choice(['windows', 'macos']); self.note(f'컴퓨터 선택 → {to}')
            self.later(r.choice([.1, .35, .35, .9, 3.5]), lambda: self.brain.select_pc(to))
        elif kind == 'obs':
            on = r.random() < .8; names = r.sample(SCENES, r.randint(1, 5)); self.note(f'OBS {os_} {on} {len(names)}장면'); ask('obs', os=os_, scenes=names, running=on)
        elif kind == 'sound':
            what = r.choice([dict(volume=r.randint(0, 100)), dict(volume=r.choice([0, 100])), dict(muted=r.random() < .5), dict(muted=r.random() < .5), dict(mic=r.random() < .5), dict(mic=r.random() < .5), dict(silent=r.random() < .4), dict(switchable=r.random() < .6), dict(headset=r.random() < .6), dict(output=r.choice('is'))])
            self.note(f'그 컴퓨터에서 바꾼 소리 {os_} {what}'); ask('sound', os=os_, **what)
        elif kind == 'usage':
            limit = lambda minutes, model=None: dict(minutes=minutes, model=model, used=r.choice([0, 3, 45, 79, 80, 99, 100, 100, r.randint(0, 100)]), leftMs=r.choice([None, 1, 1, 1]) and r.randint(9, minutes) * 60_000)
            agents = [dict(id=i, ageMs=r.choice([None, 20_000, 20_000, 20_000, 1_900_000, 9_000_000]), limits=[limit(300), limit(10_080), *([limit(10_080, 'Opus')] if r.random() < .3 else [])][r.random() < .2:]) for i in ('claude', 'codex', 'gemini') if r.random() < .9]
            self.note(f'사용량 {os_} ' + ' '.join(f"{a['id']}:{[l['used'] for l in a['limits']]}" for a in agents)); ask('usage', os=os_, agents=agents)
        elif kind == 'jobs':
            jobs = [dict(id=f'work{n}', app=r.choice(['Blender', 'DaVinci Resolve', '이름이 아주 긴 프로그램 2027']), kind=r.choice(['render', 'export', 'record', 'stream', 'other']), state=r.choice(['queued', 'running', 'running', 'running', 'reconnecting', 'paused', 'done', 'cancelled', 'failed', 'stale']),
                         total=(total := r.choice([None, 1, 100, 250])), done=None if total is None else r.randint(0, total), unit='percent' if total == 100 else 'frame', elapsedMs=r.choice([None, 4000, 754_000, 9_000_000]), ageMs=0) for n in r.sample(range(4), r.randint(0, 4))]
            self.note(f'하는 일 {os_} ' + ' '.join(f"{j['id']}:{j['state']} {j['done']}/{j['total']}" for j in jobs)); ask('jobs', os=os_, jobs=jobs)
        elif kind == 'pref':
            key, value = r.choice([('textScale', r.choice([1, 1.15, 1.3, 1.5])), ('lang', r.choice(['ko', 'en'])), ('theme', r.choice(['auto', 'light', 'dark'])), ('legends', r.random() < .5), ('motion', r.choice(['system', 'reduced'])), ('haptics', r.random() < .5)])
            self.note(f'설정 {key} {value}'); self.brain.say('pref', key=key, value=value)
        elif kind == 'net': self.note('네트워크가 끊겼다'); ask('net', on=False); self.later(r.uniform(.1, 4), lambda: (self.note('네트워크가 돌아왔다'), ask('net', on=True)))
        elif kind == 'trouble': what = r.choice(['refuse', 'stuck', 'slow']); on = r.random() < .6; self.note(f'말썽 {os_} {what} {on}'); ask('pc', os=os_, **{what: on})
        elif kind == 'screen': self.note(f'화면 {os_} 잠김'); ask('pc', os=os_, screen=r.choice(['locked', 'asleep'])); self.later(r.uniform(.3, 3), lambda: ask('pc', os=os_, screen='ready'))
        elif kind == 'key':
            if (self.brain.now('edit') or {}).get('recording'): chord = r.choice(['Ctrl+Alt+K', 'Shift+F7', 'Ctrl+Shift+9', None, 'Win+L']) if os_ == 'windows' else r.choice(['Cmd+Alt+K', 'Shift+F7', None]); self.note(f'기록 {chord}'); ask('recorded', os=os_, chord=chord)
        elif kind == 'found': self.note(f'가까이에서 찾은 컴퓨터 {os_}'); ask('found', text=ask('invite', os=os_))
        elif kind == 'file':
            found = sorted(Path(self.brain.folder.name).glob('*.json'))
            if found: self.note('파일을 골랐다'); ask('import', text=found[-1].read_text('utf-8'))
            else: self.brain.say('export')

    def later(self, wait, work): self.hands.append([time.monotonic() + wait, iter([work])])

    # ── 돌리기 ──
    def step(self):
        """때가 된 손짓을 한 걸음 나아가게 하고, 다음 일까지 남은 시간을 준다."""
        now = time.monotonic()
        for hand in list(self.hands):
            if hand[0] > now: continue
            try:
                value = next(hand[1])
                if callable(value): self.hands.remove(hand); value()
                else: hand[0] = time.monotonic() + value
            except StopIteration: self.hands.remove(hand)
        return min([h[0] for h in self.hands], default=now + 9) - time.monotonic()

    def blow(self, seconds):
        r = self.r; end = time.monotonic() + seconds; following = 0
        while time.monotonic() < end:
            left = self.step(); now = time.monotonic()
            if now >= following:
                dice = r.random(); busy = len(self.points)
                if dice < .16: self.event()
                elif self.explored: self.reader() if dice < .85 else self.keyboard() if dice < .93 else self.back()
                elif dice < .23 and not busy: self.keyboard()
                elif dice < .26: self.back()
                elif dice < .275: self.note('접촉을 거뒀다'); self.cancel()
                elif dice < .285: self.size = r.choice(self.sizes); self.note('크기 {}×{}'.format(*self.size)); self.fit(self.page)
                elif dice < .295: self.note('창이 가려졌다'); self.js("window.dispatchEvent(new Event('blur'))")
                elif dice < .33 and self.js('lab.now.edit?.active') and not self.js(self.WHERE): cell = r.choice(list(RUNS)); self.note(f'{cell}번 칸의 편집 판을 연다'); self.js(self.CELL, cell)
                elif dice < .33 and not self.js(self.WHERE):
                    name = r.choice(['library', 'settings', 'history', 'drawer'])
                    self.note(f'{name} 판을 연다')
                    self.js(self.OPEN, '.drawer-toggle' if name == 'drawer' else SHEETS[name])
                elif busy < 3: self.hands.append([now, self.gesture()])
                # 대개는 앞의 손짓이 끝난 뒤에 다음 것을 하고, 가끔은 겹친다.
                following = time.monotonic() + (r.uniform(0, .12) if r.random() < .3 else r.uniform(.05, .5))
            elif self.points and r.random() > .1: following = max(following, now + min(max(left, 0), .1))
            time.sleep(max(0, min(left, following - time.monotonic(), .05)))
            self.check()

    def check(self):
        bad = self.js('lab.bad.concat(lab.errors.map(e=>"오류 "+e))') + self.failed
        if bad: raise Wrong('\n      '.join(dict.fromkeys(bad)))

    # ── 쉬기 ──
    def finish_preview(self):
        if not self.js('lab.preview()'): return
        self.note('체험 끝내기')
        for _ in range(7):
            if self.js(self.OPEN, '.exit-demo,.setup-demo button'): break
            self.back(); time.sleep(.35)
        until('체험 뒤 전체 상태로 복귀', lambda: self.js("!lab.preview() && !document.querySelector('main.deck').inert"), 4)
        self.count['체험 복귀'] += 1

    def rest(self):
        ask = self.brain.ask; self.note('── 쉰다')
        while self.points or self.hands: time.sleep(max(0, min(self.step(), .05)))
        self.finish_preview()
        ask('net', on=True)
        for o in ('windows', 'macos'): ask('pc', os=o, text=False, ime=False, held=[], lock=None, refuse=False, stuck=False, slow=False, screen='ready')
        time.sleep(.05)
        until('누름의 흔적', lambda: self.js('lab.leftovers()') == [], 2)
        self.count['쉼'] += 1
        if self.r.random() < .4: self.here()
        self.leave(); self.home(); self.finish(); self.check(); self.quiet(self.page); self.layout('덱')
        self.r.choices([self.compare, self.kept, self.editing], [4, 4, 2])[0](); self.again(); self.executed()

    def drags(self):
        for what, n in self.js('lab.drags').items(): self.count[what.replace('volume', '음량 끌기').replace('page', '쪽 넘기기').replace('list', '목록')] = n

    def finish(self):
        """하던 연속 동작을 끝까지 기다리거나 멈춘다. 끝난 모습도 잠깐 보였다가 사라진다."""
        run = lambda: self.brain.now('run')
        if (run() or {}).get('state') == 'running' and self.r.random() < .5: self.note('연속 동작을 멈춘다'); self.brain.say('run.stop')
        until('연속 동작이 끝남', lambda: not run(), 75)

    HERE = {'setup', 'recording', 'incoming', '카메라'}       # 엔진이 여는 판. 새 화면에도 똑같이 열린다.
    WHERE = "(()=>{const s=document.querySelector('section.sheet');return document.querySelector('.scanner')?'카메라':s&&!s.hidden?s.dataset.page:document.querySelector('.drawer:not([hidden])')?'drawer':''})()"

    def quiet(self, page):
        """알림은 스스로 사라질 때까지 기다리지 않고 닫는다. 움직이던 것이 모두 멎기를 기다린다."""
        for _ in range(3): page.evaluate("for(const b of document.querySelectorAll('.toast:not([hidden]) .tool,.notice .tool,.sheet-notice .tool'))b.click()"); time.sleep(.05)
        until('화면이 자리를 잡음', lambda: page.evaluate('lab.settled()'), 6)

    def here(self):
        """덱으로 돌아오지 않고 지금 있는 자리에서 견준다. 고치는 중이거나, 등록하는 중이거나, 제어하는 컴퓨터가 없는 자리들이다. 사정이 멈추기를 기다린다."""
        self.finish()
        for _ in range(4):
            if self.js(self.WHERE) in (*self.HERE, '') or self.js(self.STEPS): break
            self.back(); time.sleep(.2)
        r = self.r; ask = self.brain.ask
        # 사정은 잇달아 달라지기도 한다. 같은 단계에 머무는 채 까닭만 바뀐 것도 화면이 따라가야 한다.
        for still in r.sample(['그대로', '대상 변경', '네트워크 없음', '글자', '대화상자', '바탕 화면', '잠긴 화면'], r.choice([1, 1, 2, 3])):
            os_ = r.choice(['windows', 'macos']); self.note(f'여기서 견준다: {still} {os_}')
            if still == '대상 변경': self.brain.select_pc(os_)
            elif still == '네트워크 없음': ask('net', on=False)
            elif still == '글자': ask('pc', os=os_, text=True)
            elif still == '대화상자': ask('pc', os=os_, lock='dialog_open')
            elif still == '바탕 화면': ask('pc', os=os_, front=None); self.world[os_] = None
            elif still == '잠긴 화면': ask('pc', os=os_, screen='locked')
            time.sleep(r.choice([.05, .4, 1.2]))
        self.still()
        where = f"{still}, {self.brain.now('route')['phase']}{', 편집' if self.brain.now('edit')['active'] else ''}{', ' + w if (w := self.js(self.WHERE)) else ''}"
        # 연속 동작을 고치던 판은 엔진의 배열을 그대로 그린 것이라 새 화면에서 같은 칸을 열면 같아야 한다. 동작 하나를 고치던 판에는 적던 글이 있다.
        while self.js(self.WHERE) == 'edit' and not self.js(self.STEPS): self.back(); time.sleep(.2)
        cell = self.js(self.STEPS); self.quiet(self.page); self.check(); self.layout(where)
        # 가져오기 미리보기에서 켜고 끈 항목은 사람이 고른 것이다. 새 화면에도 똑같이 고른다.
        chosen = self.js("[...document.querySelectorAll('.import-option')].map(b=>b.ariaChecked)")
        self.compare(where, (lambda p: p.evaluate(self.CELL, cell)) if cell else (lambda p: p.evaluate("all=>[...document.querySelectorAll('.import-option')].forEach((b,i)=>{if(b.ariaChecked!==all[i])b.click()})", chosen)) if chosen else None); self.count['있던 자리에서 견줌'] += 1
        ask('net', on=True)
        for o in ('windows', 'macos'): ask('pc', os=o, text=False, lock=None, screen='ready')

    # 키를 덮은 화면에서는 칸을 누를 수 없다. 덮이기 전에 연 판만 남아 있다.
    CELL = "c=>{const k=document.querySelector('[data-cell=\"'+c+'\"]');if(k.closest('[inert]'))return false;k.click();return true}"
    # 연속 동작을 고치는 판의 첫 모습이면 그 칸의 번호
    STEPS = "(()=>{const c=+(document.querySelector('.cap.selected')?.dataset.cell??0),b=document.querySelector('.sheet:not([hidden]) .sequence-options');return b?.querySelector('.step-add')&&!b.querySelector('[aria-expanded=true]')&&lab.now.deck.slots[c-1]?.steps?c:0})()"

    def still(self):
        """제어권과 배열이 1.2초 동안 그대로면 세상이 멈춘 것이다."""
        def view(): now = self.brain.ask('state'); return json.dumps([[now['route'][k] for k in ('phase', 'target', 'expected', 'reason')], now['deck'], now['setup']['pairing']['step'], now.get('run'), now['edit'], now['prefs']])
        last, since, end = view(), time.monotonic(), time.monotonic() + 9
        while time.monotonic() - since < 1.2 and time.monotonic() < end:
            time.sleep(.1)
            if (now := view()) != last: last, since = now, time.monotonic()

    def kept(self):
        """판을 열어 둔 채 세상만 바꾼다. 열어 둔 판도 처음부터 연 것과 같아야 한다."""
        name = self.r.choice(list(SHEETS))
        if not self.js(self.OPEN, SHEETS[name]): return self.compare()
        self.note(f'{name} 판을 열어 둔다'); until(f'{name} 판', lambda: self.js(self.WHERE) == name, 1)
        for _ in range(self.r.randint(2, 6)):
            if self.r.random() < .25: self.sway(['net'])
            else: self.event(ABOUT.get(name, WORLD) if self.r.random() < .5 else WORLD)
            time.sleep(self.r.choice([.03, .2, .6]))
        self.still(); self.quiet(self.page); self.check(); now = self.js(self.WHERE)
        # 소리를 고를 수 없게 되면 그 판은 닫힌다.
        if now != name and not (name == 'output' and now in ('', 'drawer')): raise Wrong(f'열어 둔 {name} 판이 {now or "닫힌 화면"}(으)로 바뀌었다')
        if now == name: self.layout(f'열어 둔 {name}'); self.compare(f'열어 둔 {name}', lambda p: p.evaluate(self.OPEN, SHEETS[name])); self.count['열어 둔 판을 견줌'] += 1
        self.leave()
        for o in ('windows', 'macos'): self.brain.ask('pc', os=o, text=False, ime=False, held=[], lock=None)
        self.home(); self.finish()

    def sway(self, kinds):
        """판을 열어 둔 동안 이음이 끊겼다 돌아온다. 편집 중에 컴퓨터를 바꾸려 해도 판은 유지된다."""
        r = self.r; ask = self.brain.ask; kind = r.choice(kinds); wait = r.choice([.1, .4, 1.2, 3.4]); at = {h['id']: h['os'] for h in self.brain.now('hosts')}.get(self.brain.now('route').get('target')) or 'windows'; self.note(f'흔들린다 {kind} {at} {wait}')
        if kind == 'net': ask('net', on=False); time.sleep(wait); ask('net', on=True)
        else:
            self.brain.select_pc('macos' if at == 'windows' else 'windows')
            time.sleep(wait)
            if kind == 'return': self.brain.select_pc(at)
        self.count['흔들림'] += 1

    def editing(self):
        """배열을 고치는 동안 세상이 바뀐다. 열어 둔 편집 판이 따라간 것이 처음부터 연 것과 같아야 한다."""
        r = self.r; say = self.brain.say; say('edit.begin'); until('편집', lambda: self.part('edit')['active'], 4)
        def change(cell, kinds):
            actions = self.brain.now('edit')['actions']; keys = [a['id'] for a in actions if a.get('only') != 'step']; steps = [a['id'] for a in actions if a.get('only') != 'key']; t = r.choice(kinds)
            more = {'assign': lambda: dict(cell=cell, actionId=r.choice([*keys, None])), 'style': lambda: dict(cell=cell, label=r.choice(['', '내 이름', '두 줄이 될 만큼 긴 이름']), icon=r.choice([*sorted({a['icon'] for a in actions}), ''])), 'swap': lambda: dict(a=cell, b=r.randint(1, 12)), 'undo': dict, 'redo': dict,
                    'gesture': lambda: dict(cell=cell, hold=r.choice(['none', 'repeat', *r.sample(keys, 3)]), double=r.choice([None, *r.sample(keys, 2)])), 'steps': lambda: dict(cell=cell, steps=r.sample(steps, r.randint(1, 6)))}[t]()
            self.note(f'edit.{t} {more}'); say('edit.' + t, **more); time.sleep(r.choice([.03, .15]))
        for _ in range(r.randint(1, 7)): change(r.randint(1, 12), ['assign', 'assign', 'style', 'swap', 'undo', 'redo', 'gesture', 'gesture', 'steps'])
        cell = r.randint(1, 12); self.note(f'{cell}번 칸의 편집 판을 열어 둔다'); until('편집에 닿음', lambda: self.js("lab.now.edit.active&&document.querySelector('main.deck').matches('.editing')"), 2); self.js(self.CELL, cell); until('편집 판', lambda: self.js(self.WHERE) == 'edit', 2); run = self.js(self.STEPS)
        for _ in range(r.randint(1, 5)):
            if run and r.random() < .5: change(cell, ['steps', 'steps', 'style'])
            elif r.random() < .25: self.sway(['net', 'return', 'move'])
            else: self.event(dict(obs=1) if r.random() < .3 else {k: n for k, n in WORLD.items() if k != 'pref'}); time.sleep(r.choice([.03, .2]))       # 장면의 목록은 고를 것의 목록이다
        self.still(); self.quiet(self.page); self.check()
        if (now := self.js(self.WHERE)) != 'edit': raise Wrong(f'열어 둔 편집 판이 {now or "닫힌 화면"}(으)로 바뀌었다')
        self.layout('열어 둔 편집 판'); self.compare('열어 둔 편집 판', lambda p: p.evaluate(self.CELL, cell)); self.count['편집 판을 견줌'] += 1
        say('edit.discard'); until('편집을 버림', lambda: not self.part('edit')['active'] and self.js(self.WHERE) == '', 4)
        for o in ('windows', 'macos'): self.brain.ask('pc', os=o, text=False, ime=False, held=[], lock=None)
        self.home(); self.finish()

    def leave(self):
        """어디에 들어가 있든 뒤로 가기만으로 덱에 돌아온다. 고치던 중이면 저장하거나 버린다."""
        for _ in range(7):
            where = self.js(self.WHERE)
            if not where: break
            self.back(); time.sleep(.35 if where == 'drawer' else .25)
        else: raise Wrong(f'뒤로 가기로 빠져나오지 못했다: {where}')
        if self.part('edit')['active']:
            name = self.r.choice(['solid', '']); self.note('저장' if name else '버림')
            self.js("solid=>{const all=[...document.querySelectorAll('footer button')];(solid?all.at(-1):all.at(-2)).click()}", bool(name)); until('편집을 끝냄', lambda: not self.part('edit')['active'], 4)

    def home(self):
        """지운 컴퓨터는 다시 등록하고, 한 컴퓨터를 제어하는 자리로 돌아온다."""
        have = {h['os'] for h in self.brain.now('hosts')}
        for os_ in ('windows', 'macos'):
            if os_ not in have: self.note(f'{os_}를 다시 등록한다'); self.brain.register(os_); self.brain.say('pair.cancel'); self.count['다시 등록'] += 1
        until('두 컴퓨터 연결', lambda: [h['link'] for h in self.brain.now('hosts')] == ['up', 'up'])
        os_ = self.r.choice(['windows', 'macos']); self.brain.select_pc(os_); id_ = next(h['id'] for h in self.brain.now('hosts') if h['os'] == os_)
        until(f'{os_}로 돌아오기', lambda: (n := self.brain.now('route'))['phase'] == 'controlling' and n['target'] == id_, 20)
        blocked = self.brain.now('deck')
        if blocked['blocked']: self.brain.say('app.restore', hostId=blocked['hostId'], ref=(blocked['app'] or {}).get('ref') or blocked['unregistered']['appRef']); until('막은 앱을 풀기', lambda: not self.brain.now('deck')['blocked'], 4)
        until('화면에 닿음', lambda: self.js("!lab.now.deck.pending&&lab.now.route.phase==='controlling'&&!!lab.now.deck.app"), 6)

    def layout(self, where):
        # 줄은 부드럽게 흘러 제자리를 찾는다. 잠깐은 기다린다. 바쁜 PC에서 그림이 밀렸을 수 있으므로 그려진 것을 보고 잰다.
        drawn = 'new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))'
        for _ in range(30):
            self.js(drawn)
            if not (found := self.js('lab.strips()')): break
            time.sleep(.05)
        if found:
            seat = '(()=>{const e=document.querySelector(".tabs");return [e.scrollLeft,e.scrollWidth,e.clientWidth].map(Math.round)})()'
            was = self.js(seat); self.page.set_viewport_size(dict(width=self.size[0] - 8, height=self.size[1])); time.sleep(.4); found.append(f'줄의 자리 {was}, 창을 줄이면 {self.js(seat)}')
        if found := found or self.js(self.audit): raise Wrong(f'{where}의 배치: ' + ' / '.join(found[:6]))

    OPEN = """async selector => {
        const find = s => document.querySelector(s);
        const enabled = b => b && !b.disabled && !b.closest('[inert],[hidden]') && b.getClientRects().length;
        const b = find(selector);
        if (b?.closest('.rail') && find('.drawer').hidden) {
          const menu = find('.drawer-toggle');
          if (!enabled(menu)) return false;
          menu.click();
          await Promise.allSettled(find('.drawer-panel').getAnimations().map(a => a.finished));
          await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
          if (!enabled(b)) {
            if (!find('.drawer').hidden) find('.drawer-close').click();
            return false;
          }
        }
        if (!enabled(b)) return false;
        b.click();
        return true;
    }"""

    def compare(self, here='', open_=None):
        """같은 상태를 처음부터 그린 화면과 견준다. 그동안 이 화면은 아무 말도 듣지 못하게 한다. 새 화면이 열리면 엔진이 모두에게 전체 상태를 다시 보내기 때문이다."""
        self.js('lab.kept=[]'); other = self.visit(); both = (self.page, other)
        try:
            self.quiet(other)
            if open_ and open_(other) is False: return      # 앞에 온 앱이 달라져 새 화면에는 그 판을 여는 단추가 없다
            self.quiet(other)
            self.same(other, here or '덱', "document.querySelector('.scanner')??document.querySelector('main.deck')"); self.count['새 화면과 견줌'] += 1
            if self.js(self.WHERE): return
            sheet = self.r.choice(list(SHEETS)); opened = [p.evaluate(self.OPEN, SHEETS[sheet]) for p in both]
            if opened[0] != opened[1]: raise Wrong(f'한 화면에서만 열린다: {sheet} {opened}')
            if opened[0]:
                for p in both: until('판이 자리를 잡음', lambda: p.evaluate('lab.settled()'), 4)
                self.same(other, f'{here} {sheet}'.strip(), "document.querySelector('section.sheet')"); self.layout(f'{here} {sheet}'.strip())
                self.back()
                until('판을 닫음', lambda: self.js("document.querySelector('section.sheet').hidden"), 2)
                if self.js(self.WHERE) == 'drawer':
                    self.back()
                    until('공통 도구를 닫음', lambda: not self.js(self.WHERE), 2)
        finally:
            other.close(); self.js('lab.listen()')
        self.count['요소'] = max(self.count['요소'], self.js("document.querySelectorAll('*').length")); self.count['듣는지 본 누름'] = self.js('lab.due')
        self.drags()

    def same(self, other, where, root):
        self.js('lab.gauge()'); a, b = (p.evaluate(f'shape({root})') for p in (self.page, other))
        if a != b:
            lines = [l for l in difflib.unified_diff(b, a, '처음부터 그린 화면', '고쳐 그려 온 화면', lineterm='', n=1)]
            raise Wrong(f'{where}: 처음부터 그린 화면과 다르다\n      ' + '\n      '.join(lines[:24]))

    def reach(self, cell):
        """칸이 보일 때까지 사람처럼 키 자리를 손으로 민다. 좁은 화면에서도 어느 칸에나 갈 수 있어야 한다."""
        for _ in range(16):
            spot = next((s for s in self.js('lab.spots()') if s['cell'] == cell), None)
            # 가운데가 겨우 걸친 칸은 조금 비껴 누르면 다른 데에 닿는다. 가운데 언저리까지 보이도록 민다.
            clear = self.js('''c=>{const a=document.querySelector('.viewport').getBoundingClientRect(),b=document.querySelector('[data-cell="'+c+'"]').getBoundingClientRect();return b.y+b.height*.38>a.y&&b.y+b.height*.62<a.bottom}''', cell)
            if spot and clear: return spot
            way = self.js('''c=>{const v=document.querySelector('.viewport'),a=v.getBoundingClientRect(),b=document.querySelector('[data-cell="'+c+'"]').getBoundingClientRect(),y=a.y+a.height/2;
              return v.scrollHeight>v.clientHeight+1?[a.x+a.width*.4,y,Math.sign(b.y+b.height/2-y)*a.height*.4]:null}''', cell)
            if not way: break
            x, y, far = way; n = self.down(x, y); time.sleep(.03); self.count['칸을 찾아 밈'] += 1
            for i in range(1, 9): self.move(n, x, y - far * i / 8); time.sleep(.016)
            time.sleep(.12); self.up(n); time.sleep(.2)
        raise Wrong(f'{cell}번 칸이 가려져 있다')

    def again(self):
        """쉬고 난 뒤에는 키가 바로 듣는다."""
        ready = [s for s in self.part('deck')['slots'] if s['state'] == 'ready' and s['gesture'] == 'tap' and not (s['actionId'] or '').startswith(('agent:', 'deck.'))]
        if not ready or self.explored: return
        slot = self.r.choice(ready); self.lift(); until('키가 열림', lambda: self.js("c=>document.querySelector('[data-cell=\"'+c+'\"]').dataset.phase==='ready'", slot['cell']), 3)
        if self.js('visualViewport.scale') != 1: raise Wrong('화면이 확대됐다')
        time.sleep(.3)          # 막 드러난 키는 0.28초 동안 받지 않는다. 사람도 그보다 빨리 누르지 못한다
        s = self.reach(slot['cell']); part = .08 if s['flows'] else .35; before = self.js('lab.presses.length'); x, y = (s[a] + s[b] * self.r.uniform(.5 - part, .5 + part) for a, b in ('xw', 'yh')); self.note(f"다시 누른다 {slot['label']['ko']}"); n = self.down(x, y); time.sleep(.07); self.up(n)
        try: until(f"쉰 뒤에 누른 키({slot['label']['ko']})가 나감", lambda: self.js('lab.presses.length') > before, 1.5)
        except Wrong as e: raise Wrong(f"{e} · {self.js('document.querySelector(".toast:not([hidden])")?.textContent')} · {' · '.join(self.js('lab.trail')[-40:])}") from e
        until('결과가 옴', lambda: self.js("()=>{const p=lab.presses.at(-1);return lab.results[p.ref]&&lab.results[p.ref].result!=='pending'}"), 65 if slot.get('steps') else 5)

    def executed(self):
        """컴퓨터에서 실행된 것과 누른 것을 센다."""
        until('결과가 모두 옴', lambda: self.js("lab.presses.every(p=>lab.results[p.ref]&&lab.results[p.ref].result!=='pending')"), 65)
        asked = collections.Counter(); kept = collections.Counter(); tally = self.js('lab.tally')
        def base(id_):
            if id_.startswith('open:'): return 'host.open', id_[5:]
            name, _, ref = id_.partition(':'); return name.split('=')[0], ref if name.startswith('obs.') else ''
        for p, end in self.js("lab.presses.map(p=>[p,lab.results[p.ref].result])"):
            for id_ in p['steps'] or [p['action']]: asked[(p['host'], *base(id_))] += 1
            if not p['steps'] and end in ('sent', 'done'): kept[(p['host'], *base(p['action']))] += 1
        self.count['누름'] = sum(asked.values()); self.count['실행'] = sum(kept.values()); self.count['하는 키를 누름'] = sum(n for t, n in tally.items() if t.startswith('run ')); ran = collections.Counter(); most = collections.Counter()
        for os_, host in (('windows', 'host-desk'), ('macos', 'host-book')):
            for e in self.brain.ask('sent', os=os_):
                action = e['action']
                specific = action in ('host.open', 'host.focus') or action.startswith('obs.')
                ran[(host, action, (e.get('ref') or '') if specific else '')] += 1
        # 키가 아닌 단추로 시킨 것. 그때 제어하던 컴퓨터에서만 실행된다.
        for host, action, ref in self.js('lab.appRequests'):
            asked[(host, action, ref)] += 1
            if action == 'host.focus': self.count['독에서 창 전환'] += 1
        for order, n in self.js('lab.orders').items():
            t, host = order.split(' ')
            if t in RAIL: most[(host, RAIL[t])] += n
        for (host, action, _), n in asked.items(): most[(host, action)] += n
        for k, n in ran.items():
            if n > asked[k] and not (k[1] in RAIL.values() and sum(v for (h, a, _), v in ran.items() if (h, a) == k[:2]) <= most[k[:2]]): raise Wrong(f'누르지 않은 것이 실행됐다: {k} {n}번, 누른 것은 {asked[k]}번, 단추로는 {most[k[:2]]}번')
        for k, n in kept.items():
            if ran[k] < n: raise Wrong(f'보냈다고 했는데 실행되지 않았다: {k} {ran[k]}번, 보냈다고 한 것은 {n}번')

    def run(self, browser):
        self.brain = Brain()
        try:
            for os_ in ('windows', 'macos'): self.brain.register(os_)
            self.brain.paired(); self.world_begin(); self.open(browser); self.note('시작')
            if self.explored: self.brain.ask('explore', on=True)
            end = time.monotonic() + self.seconds
            while time.monotonic() < end: self.blow(self.r.uniform(3, 8)); self.rest()
            # 흉내 낸 컴퓨터가 끊긴 접속을 적은 줄은 뺀다. 네트워크를 흔들면 묻기 전에 끊긴 접속이 생긴다.
            self.check(); errors = re.sub(r".*MockWebServer\$SocketHandler handle\n.*didn't make a request\n?", '', self.brain.log.read_text('utf-8')).strip()
            if errors: raise Wrong('엔진의 예외: ' + errors[:1500])
            return None
        except Exception as e:
            kind = '' if isinstance(e, Wrong) else ''.join(traceback.format_exception(e)[-6:]) + ' '
            try: self.page.screenshot(path=UI / f'shots/storm-{self.seed}.png')
            except Exception: pass
            return f'씨앗 {self.seed}: {kind}{e}\n    ' + '\n    '.join(self.said[-26:])
        finally:
            self.brain.close()
            if hasattr(self, 'context'): self.context.close()

    def world_begin(self):
        for os_ in ('windows', 'macos'):
            self.world[os_] = ('blender', 'a'); self.brain.ask('app', os=os_, ref=f'{os_}:blender', name='Blender', pack='blender', link='on', mode='OBJECT', window='a'); time.sleep(.1)
            for name in ('blender', 'resolve'): self.brain.say('app.add', hostId={'windows': 'host-desk', 'macos': 'host-book'}[os_], ref=f'{os_}:{name}')
        if self.seed % 3: self.brain.ask('obs', os='windows', scenes=SCENES[:3], running=True); time.sleep(.2); self.brain.say('app.add', hostId='host-desk', ref='windows:obs64')
        until('Blender 배열', lambda: (d := self.brain.now('deck'))['app'] and d['app']['ref'] == 'windows:blender' and not d['pending'] and self.brain.now('route')['phase'] == 'controlling')
        self.brain.say('edit.begin')
        for cell, steps in RUNS.items(): self.brain.say('edit.steps', cell=cell, steps=steps)
        self.brain.say('edit.commit'); until('연속 동작', lambda: [[s['id'] for s in self.brain.now('deck')['slots'][c - 1].get('steps') or []] for c in RUNS] == list(RUNS.values()), 4)


class Lists(Storm):
    """목록만 만지는 소란. 여러 손이 한 목록을 두고 겹칠 때 목록이 누구를 따르는지는 storm.js가 따로 셈한다."""

    def __init__(self, *a): super().__init__(*a); self.explored = False

    def drag(self, x, y, far, steps, pause, rest, back):
        r = self.r; n = self.down(x, y); aside = r.uniform(-20, 20); yield r.uniform(0, .05)
        for i in range(1, steps + 1): self.move(n, x + aside * i / steps, y + far * i / steps); yield pause
        for _ in range(int(rest / .05)): self.move(n, x + aside + r.uniform(-1, 1), y + far + r.uniform(-1, 1)); yield .05       # 쉬는 손끝도 떨린다
        for i in range(1, 6) if back else (): self.move(n, x + aside, y + far - far * .6 * i / 5); yield pause
        self.up(n)

    def gesture(self):
        r = self.r
        if self.js(self.WHERE) not in SHEETS: self.js(self.OPEN, SHEETS[r.choice(['library', 'settings', 'history'])]); time.sleep(.1)
        spots = self.js('lab.spots()'); mine = [s for s in spots if s['kind'] == 'sheet']; s = r.choice(mine if mine and r.random() < .92 else spots)
        x, y = self.within(s); dice = r.random(); self.count['손짓'] += 1; what = f"{x:.0f},{y:.0f} {s['kind']} {s['name'][:20]}"
        if dice < .42: far = r.uniform(-260, 260); self.note(f'민다 {far:.0f} {what}'); return self.drag(x, y, far, r.randint(3, 20), r.uniform(.006, .03), r.choice([0, 0, .1, .2, .5, .9]), r.random() < .3)
        if dice < .62: far = r.choice([-1, -1, 1]) * r.uniform(60, 240); self.note(f'휙 {far:.0f} {what}'); return self.flick(x, y, far)
        if dice < .70: self.note(f'옆으로 {what}'); return self.slide(x, y, (x + r.choice([-1, 1]) * r.uniform(30, 300), y + r.uniform(-80, 80)), r.randint(3, 12))
        if dice < .84: self.note(f'얹는다 {what}'); return self.drag(x, y, 0, 1, .05, r.uniform(.3, 1.8), False)
        if dice < .89: self.note(f'손바닥 {what}'); return self.palm(x, y)
        self.note(f'누른다 {what}'); return self.tap(x, y, r.uniform(.02, .13))

    def blow(self, seconds):
        r = self.r; end = time.monotonic() + seconds; following = 0
        while time.monotonic() < end:
            left = self.step(); now = time.monotonic()
            if now >= following:
                if r.random() < .06: self.event(dict(usage=4, jobs=6, sound=4))
                elif len(self.points) < 4: self.hands.append([now, self.gesture()])
                following = time.monotonic() + (r.uniform(0, .1) if r.random() < .5 else r.uniform(.1, .5))
            time.sleep(max(0, min(left, following - time.monotonic(), .02)))
            self.check()

    def rest(self):
        self.note('── 쉰다')
        while self.points or self.hands: time.sleep(max(0, min(self.step(), .05)))
        self.finish_preview()
        time.sleep(.3); self.check(); self.count['쉼'] += 1; self.drags()
        if self.r.random() < .3: self.leave(); self.home(); self.check()


def one(job):
    seed, seconds, plain, trace, lists = job
    # 옆으로 밀어 앞 쪽으로 돌아가기와 벌려서 키우기는 브라우저의 손짓이다. 태블릿의 웹뷰에는 없다.
    args = ['--disable-features=OverscrollHistoryNavigation', '--overscroll-history-navigation=0', '--disable-pinch', *(['--disable-gpu', '--disable-3d-apis'] if plain else [])]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', args=args)
        s = (Lists if lists else Storm)(seed, seconds, plain, trace)
        try: return seed, s.run(browser), s.count
        finally: browser.close()


def main():
    args = sys.argv[1:]; plain, trace, lists = (f'--{k}' in args for k in ('plain', 'trace', 'lists')); at = 3
    if '--at' in args: i = args.index('--at'); at = int(args[i + 1]); del args[i:i + 2]
    args = [a for a in args if not a.startswith('--')]
    seconds = float(args[1]) if len(args) > 1 else 40
    first, _, last = args[0][1:].partition('-') if args and args[0].startswith('=') else ('1', '', args[0] if args else '6')
    seeds = range(int(first), int(last or first) + 1)
    (UI / 'shots').mkdir(exist_ok=True); began = time.monotonic(); total = collections.Counter(); failures = []
    with ProcessPoolExecutor(min(at, len(seeds))) as pool:
        for seed, failure, count in pool.map(one, [(s, seconds, plain, trace, lists) for s in seeds]):
            for k, n in count.items(): total[k] = max(total[k], n) if k == '요소' else total[k] + n
            if failure: failures.append(failure); print(failure, flush=True)
    print(f'화면 소란 {len(seeds)}회 · {time.monotonic() - began:.0f}초 · ' + ' · '.join(f'{k} {n}' for k, n in total.items()))
    print('모두 지켰다' if not failures else f'어긋난 씨앗 {len(failures)}개')
    sys.exit(bool(failures))


if __name__ == '__main__': main()
