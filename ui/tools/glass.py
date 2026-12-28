"""유리 엔진을 실제 크롬에서 확인한다. 체험판을 먼저 묶어 둔다(node build.mjs).

  python -X utf8 tools/glass.py            모두 (서로 기대지 않아 한꺼번에 돈다)
  python -X utf8 tools/glass.py 끊김 크기   이름의 일부로 고르기
"""
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright

from half import shrink

URL = (Path(__file__).resolve().parents[1] / 'dist/demo/Tablet.html').as_uri()
HOOK = """(() => {
  const gl = WebGL2RenderingContext.prototype, { drawArrays, drawArraysInstanced, enable, disable, bufferSubData, texSubImage2D, getUniformLocation, uniform4f, uniform2f } = gl;
  let cut = false; window.whole = 0; window.part = 0;
  // 일부만 그릴 때의 빛은 마지막에 전체를 그린 빛과 같아야 네모의 안팎이 이어진다. 다르게 그린 횟수를 torn에 센다.
  const spots = new Map(), light = window.light = { ramps: 0 }; let kept = ''; window.torn = 0;
  const lit = first => { const now = [light.uView, light.uFlow, light.uPast, light.ramps].join(' / '); if (cut) torn += now !== kept; else if (first) kept = now; };
  gl.getUniformLocation = function (p, name) { const at = getUniformLocation.call(this, p, name); if (at && /^u(View|Flow|Past)$/.test(name)) spots.set(at, name); return at; };
  gl.uniform4f = function (at, ...v) { if (spots.has(at)) light[spots.get(at)] = v.join(); return uniform4f.call(this, at, ...v); };
  gl.uniform2f = function (at, ...v) { if (spots.has(at)) light[spots.get(at)] = v.join(); return uniform2f.call(this, at, ...v); };
  gl.texSubImage2D = function (...a) { if (a[4] === 256 && a[5] === 4) light.ramps++; return texSubImage2D.apply(this, a); };         // 앱의 색들
  gl.drawArraysInstanced = function (...a) { lit(false); return drawArraysInstanced.apply(this, a); };
  gl.enable = function (c) { if (c === this.SCISSOR_TEST) cut = true; return enable.call(this, c); };
  gl.disable = function (c) { if (c === this.SCISSOR_TEST) cut = false; return disable.call(this, c); };
  gl.drawArrays = function (...a) { window.gl = this; lit(true); cut ? part++ : whole++; return drawArrays.apply(this, a); };
  // 마지막에 그린 판들: 종류(well 0, key 1, chip 2, slab 3, pill 4, sheet 5)와 CSS 픽셀 자리
  gl.bufferSubData = function (at, from, data, start, size) { window.bodies = [...Array(size / 20)].map((_, i) => ({ kind: data[i * 20 + 5], x: data[i * 20] / devicePixelRatio, y: data[i * 20 + 1] / devicePixelRatio, w: data[i * 20 + 2] / devicePixelRatio, h: data[i * 20 + 3] / devicePixelRatio, on: data[i * 20 + 6], press: data[i * 20 + 7], fill: [...data.slice(i * 20 + 8, i * 20 + 12)] })); return bufferSubData.call(this, at, from, data, start, size); };
  // hold()부터 go()까지는 시험이 프레임을 한 장씩 넘긴다. 따로 적지 않으면 90Hz이고, 넘긴 바로 뒤의 그림을 본다.
  const { requestAnimationFrame: ask, cancelAnimationFrame: drop } = window, asked = new Map(); let queue = null, clock = 0, ahead = 0;
  window.requestAnimationFrame = f => {
    if (queue) return queue.push(f);
    const id = ask.call(window, t => { asked.delete(id); f(clock = Math.max(clock, t + ahead)); });
    asked.set(id, f);
    return id;
  };
  window.cancelAnimationFrame = id => { asked.delete(id); drop.call(window, id); };
  window.hold = () => { queue = [...asked.values()]; for (const id of [...asked.keys()]) cancelAnimationFrame(id); };
  window.go = () => { const all = queue; queue = null; ahead = Math.max(ahead, clock - performance.now()); for (const f of all) requestAnimationFrame(f); };
  window.step = async (n, ms = 1000 / 90) => { for (; n > 0; n--) { await null; const all = queue; queue = []; clock += ms; for (const f of all) f(clock); } };
  window.frames_ = n => new Promise(done => { const go = () => n-- > 0 ? requestAnimationFrame(go) : done(); go(); });
  // 마지막 확인(120ms)까지 지나고 더 그리지 않을 때
  window.calm = async () => { for (let last = -1, same = 0; same < 16;) { await frames_(1); const n = whole + part; same = n === last ? same + 1 : 0; last = n; } };
  window.grab = () => {
    const from = document.querySelector('body > canvas'), to = document.createElement('canvas');
    to.width = from.width; to.height = from.height;
    const c = to.getContext('2d', { willReadFrequently: true });
    c.drawImage(from, 0, 0);
    return c.getImageData(0, 0, to.width, to.height);
  };
  // 테마를 바꿨다 되돌리면 화면 전체를 새로 그린다
  window.redraw = async () => {
    const { dataset } = document.documentElement, own = dataset.theme, n = whole;
    dataset.theme = own === 'dark' ? 'light' : 'dark'; await frames_(3);
    dataset.theme = own; await calm();
    if (whole < n + 2) throw new Error('전체를 다시 그리지 않았다');
  };
  window.apart = (a, b) => {
    if (a.width !== b.width || a.height !== b.height) return { count: -1, size: [a.width, a.height, b.width, b.height] };
    let count = 0, most = 0, box = [1e9, 1e9, -1, -1];
    for (let i = 0; i < a.data.length; i += 4) {
      const d = Math.max(Math.abs(a.data[i] - b.data[i]), Math.abs(a.data[i + 1] - b.data[i + 1]), Math.abs(a.data[i + 2] - b.data[i + 2]));
      if (d < 2) continue;                       // 겹친 순서가 같아도 반올림은 한 단계 다를 수 있다
      const x = i / 4 % a.width, y = Math.floor(i / 4 / a.width);
      count++; most = Math.max(most, d);
      box = [Math.min(box[0], x), Math.min(box[1], y), Math.max(box[2], x), Math.max(box[3], y)];
    }
    return { count, most, box };
  };
})()"""


class Page:
    def __init__(self, browser, query='', size=(1280, 800), scale=1.5, before='', **more):
        self.errors = []
        self.context = browser.new_context(viewport=dict(width=size[0], height=size[1]), device_scale_factor=scale, has_touch=True, **more)
        self.page = self.context.new_page()
        self.page.set_default_timeout(10000)
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))
        self.page.on('console', lambda m: self.errors.append(m.text) if m.type == 'error' else None)
        self.page.add_init_script(HOOK + before)
        self.page.goto(URL + '?' + query)
        self.page.evaluate('document.fonts.ready')
        self.cdp = self.context.new_cdp_session(self.page)
        self.js = self.page.evaluate

    def glass(self):
        self.page.locator('html.glass').wait_for(state='attached')      # 체험판의 보안 정책이 wait_for_function을 막는다
        self.js('calm()')
        return self

    def touch(self, kind, *points):
        self.cdp.send('Input.dispatchTouchEvent', dict(type=kind, touchPoints=[dict(x=x, y=y) for x, y in points]))

    def middle(self, selector, i=0, at=(.5, .5)):
        b = self.page.locator(selector).nth(i).bounding_box()
        return b['x'] + b['width'] * at[0], b['y'] + b['height'] * at[1]

    def close(self):
        torn = self.js('torn')
        self.context.close()
        assert not self.errors, self.errors
        assert torn == 0, f'일부만 그릴 때 {torn}번은 둘레와 다른 빛으로 그렸다'


def same(diff, what):
    assert diff['count'] == 0, f'{what}: {diff}'


def quiet(browser):
    """쉬는 화면은 한 장도 그리지 않는다. 초마다 바뀌는 수치와 글자도 유리를 깨우지 않는다."""
    for query in ('scene=controlling&theme=dark', 'scene=home&theme=light'):
        p = Page(browser, query).glass()
        n = p.js('whole + part')
        p.page.wait_for_timeout(2500)
        more = p.js('whole + part') - n
        assert more == 0, f'{query}: 쉬는 2.5초 동안 {more}번 그렸다'
        p.close()


def partial(theme, seed):
    def run(browser):
        """달라진 곳만 다시 그린 그림이 전체를 새로 그린 그림과 같다."""
        rng = random.Random(seed)
        p = Page(browser, f'scene=controlling&theme={theme}').glass()
        page, js = p.page, p.js
        done = []

        def key(hold):
            i = rng.randrange(page.locator('.cap').count())
            spot = p.middle('.cap', i, (rng.uniform(.1, .9), rng.uniform(.1, .9)))
            p.touch('touchStart', spot)
            page.wait_for_timeout(hold)
            p.touch('touchCancel' if rng.random() < .3 else 'touchEnd')

        def volume():
            page.locator('.drawer-toggle').evaluate('b=>b.click()')
            page.locator('.rail:not([inert])').wait_for()
            x, y = p.middle('.bar', 0, (rng.uniform(.15, .3), .5))
            p.touch('touchStart', (x, y))
            for k in range(6):
                p.touch('touchMove', (x + 22 * k, y))
                page.wait_for_timeout(16)
            p.touch('touchEnd')
            page.keyboard.press('Escape')
            page.locator('.drawer').wait_for(state='hidden')

        def sheet():
            page.locator('.tools .settings').click()
            page.wait_for_timeout(rng.choice([40, 420]))
            page.keyboard.press('Escape')

        acts = dict(press=lambda: key(rng.choice([0, 20, 90])), hold=lambda: key(620), volume=volume, sheet=sheet)
        for _ in range(14):
            name = rng.choices(list(acts), [6, 2, 2, 1])[0]
            acts[name]()
            js('calm()')
            js('window.kept = grab()')
            js('redraw()')
            done.append(name)
            same(js('apart(kept, grab())'), f'{theme} {done}')
        assert js('part') > 60, '일부만 다시 그린 일이 너무 적어 확인이 되지 않는다'
        p.close()
    run.__doc__ = partial.__doc__
    return run


def sizes(browser):
    """창 크기와 배율을 바꾸면 처음부터 그 크기로 연 화면과 같다. 자르는 자리도 새로 찾는다."""
    for scene in ('controlling', 'home'):
        fresh = Page(browser, f'scene={scene}&theme=light').glass()
        fresh.js('redraw()')
        turned = Page(browser, f'scene={scene}&theme=light', size=(390, 844)).glass()
        turned.page.set_viewport_size(dict(width=1280, height=800))
        turned.js('calm()')
        a, b = (x.page.locator('body > canvas').evaluate('(c) => { const d = grab().data; let s = 0, h = 0; for (let i = 0; i < d.length; i++) h = (Math.imul(h, 31) + d[i]) | 0; return [c.width, c.height, h]; }') for x in (fresh, turned))
        assert a == b, f'{scene}: 바로 연 화면 {a}, 크기를 바꾼 화면 {b}'
        fresh.close(); turned.close()
    for scale in (1, 1.25, 1.5, 2):
        p = Page(browser, 'scene=controlling', scale=scale).glass()
        assert p.js("(c => [c.width, c.height])(document.querySelector('body > canvas'))") == [round(1280 * scale), round(800 * scale)], scale
        p.close()


def lost(browser):
    """그래픽 칩이 끊기면 평면으로 바뀌고, 돌아오면 같은 유리로 이어진다."""
    p = Page(browser, 'scene=controlling&theme=dark').glass()
    p.js("window.kept = grab(); window.power = gl.getExtension('WEBGL_lose_context')")
    for _ in range(3):
        p.js('power.loseContext()')
        p.page.locator('html.flat:not(.glass)').wait_for(state='attached')
        x, y = p.middle('.cap', 5)
        p.touch('touchStart', (x, y)); p.touch('touchEnd')          # 평면에서도 누를 수 있다
        p.js('power.restoreContext()')
        p.glass()
        same(p.js('apart(kept, grab())'), '되살린 그림')
    p.close()


def plain(browser):
    """높은 대비를 원하거나 WebGL 2가 없으면 평면으로 남는다. 설정을 끄면 유리가 켜진다."""
    look = "(() => [document.documentElement.classList.contains('glass'), document.documentElement.classList.contains('flat'), !!document.querySelector('body > canvas')])()"
    p = Page(browser, 'scene=controlling', forced_colors='active')
    p.page.wait_for_timeout(500)
    assert p.js(look) == [False, True, False], p.js(look)
    p.page.emulate_media(forced_colors='none')
    p.glass()
    p.page.emulate_media(forced_colors='active')
    p.page.wait_for_timeout(100)
    assert p.js(look) == [False, True, False], p.js(look)
    p.close()
    p = Page(browser, 'scene=controlling', before=";(() => { const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (k, ...o) { return k === 'webgl2' ? null : g.call(this, k, ...o); }; })()")
    p.page.wait_for_timeout(500)
    assert p.js(look)[:2] == [False, True], p.js(look)
    p.close()


def still(browser):
    """움직임을 줄이면 중간 모습 없이 끝 모습만 한 번씩 그린다."""
    p = Page(browser, 'scene=controlling&theme=dark', reduced_motion='reduce').glass()
    for i in (1, 5, 9):
        x, y = p.middle('.cap', i)
        for act in ('touchStart', 'touchEnd'):
            n = p.js('whole + part')
            p.touch(act, *([(x, y)] if act == 'touchStart' else []))
            p.page.wait_for_timeout(60)
            more = p.js('whole + part') - n
            assert more <= 2, f'{act}: {more}번 그렸다'
        p.js('calm()')
    n = p.js('whole + part')
    p.page.locator('.tools .settings').click()
    p.js('calm()')
    assert p.js('whole + part') - n <= 4, p.js('whole + part') - n
    p.close()


def release(browser):
    """단추 밖에서 떼거나 접촉이 끊겨도 눌린 모습이 남지 않는다."""
    p = Page(browser, 'scene=controlling&theme=dark').glass()
    p.js('window.kept = grab()')
    # 캡처, 음소거, 마이크는 독립된 합성층 안에 있다. 실제 배경과 그 아래 유리를 함께 비교한다.
    p.page.locator('.drawer-toggle').click()
    p.page.locator('.rail:not([inert])').wait_for()
    for selector in ('button.capture', 'button.mute', 'button.mic'):
        x, y = p.middle(selector)
        background = lambda: p.page.locator(selector).evaluate('b=>getComputedStyle(b).backgroundColor')
        before = background()
        p.page.mouse.move(x, y); p.page.mouse.down()
        p.js('frames_(4)')
        assert background() != before, f'{selector}: 마우스로 누른 모습이 없다'
        p.page.mouse.move(640, 620, steps=3); p.page.mouse.up(); p.page.mouse.move(2, 2)
        p.js('calm()')
        assert background() == before
        same(p.js('apart(kept, grab())'), f'{selector} 마우스를 밖에서 뗌')
        for end in ('touchEnd', 'touchCancel'):
            p.touch('touchStart', (x, y))
            p.js('frames_(3)')
            assert background() != before, f'{selector}: 손가락으로 누른 모습이 없다'
            p.touch('touchMove', (x - 30, y + 60)); p.touch('touchMove', (x - 200, y + 200)); p.touch(end)
            p.js('calm()')
            assert background() == before
            same(p.js('apart(kept, grab())'), f'{selector} 손가락 {end}')
    p.close()


def hidden(browser):
    """안내가 탭을 가리는 동안 알약만 남지 않는다. 가림이 걷히면 다시 그린다."""
    p = Page(browser, 'scene=manualTabs&theme=light').glass()
    p.js("window.kept = grab(); window.head = document.querySelector('.navigation')")
    assert p.js('bodies.filter(b => b.kind === 4).length') >= 2, '알약이 있는 화면이 아니다'
    p.js("head.style.visibility = 'hidden'; calm()")
    p.js("window.bare = grab(); head.style.display = 'none'; calm()")
    same(p.js('apart(bare, grab())'), '가린 탭과 없는 탭')
    p.js("head.style.display = head.style.visibility = ''; calm()")
    same(p.js('apart(kept, grab())'), '가림이 걷힌 탭')
    p.close()


def notice(browser):
    """안내가 모드를 가리고 걷히는 첫 프레임부터 알약이 글자를 따라간다. 떼었다 붙인 알약도 돌아온다."""
    p = Page(browser, 'scene=manualTabs&theme=dark').glass()
    alpha = """window.lit = () => { const at = document.querySelector('.tabs .tab-pill').getBoundingClientRect(), i = bodies.findIndex(b => b.kind === 4 && Math.abs(b.x - at.x) < 3); return i < 0 ? 0 : bodies[i].on; };"""
    p.js(alpha + "window.kept = grab(); window.bar = document.querySelector('.notice');")
    assert p.js('lit()') == 1, '알약이 있는 화면이 아니다'
    for text in ('첫 안내', '다음 안내'):
        # 안내가 뜨면 알약은 0.15초 안에 비킨다.
        fade = p.js("""(async (text) => {
          bar.append(Object.assign(document.createElement('span'), { textContent: text }));
          const seen = [];
          for (let i = 0; i < 14; i++) { await frames_(1); await new Promise(done => setTimeout(done)); seen.push(lit()); }
          await calm();
          return [seen[1], seen[8], seen[12], lit()];
        })(%r)""" % text)
        assert fade[0] < 1 and fade[1] < .05 and fade[3] == 0, f'안내가 떠도 남은 알약 {fade}'
        # 걷히는 바로 그 프레임에 글자 밑에 알약이 있다.
        back = p.js("""(async () => {
          bar.replaceChildren();
          await frames_(1); await new Promise(done => setTimeout(done));
          const first = lit();
          await calm();
          return [first, lit()];
        })()""")
        assert back[0] >= .94 and back[1] == 1, f'걷힌 첫 프레임의 알약 {back}'
        same(p.js('apart(kept, grab())'), '안내가 걷힌 화면')
    # 녹는 중에 같은 요소가 돌아온다.
    back = p.js("""(async () => {
      const pill = document.querySelector('.tabs .tab-pill'), home = pill.parentElement, next = pill.nextSibling;
      pill.remove(); await frames_(3); home.insertBefore(pill, next);
      await frames_(2); await new Promise(done => setTimeout(done));
      const soon = lit();
      await calm();
      return soon;
    })()""")
    assert back > .5, f'떼었다 붙인 알약이 바로 돌아오지 않는다 {back}'
    same(p.js('apart(kept, grab())'), '떼었다 붙인 알약')
    p.close()


def landing(browser):
    """등록 화면의 자리 표시가 머리띠로 날아가는 동안 알약과 이름이 함께 움직인다."""
    p = Page(browser, 'scene=pair-done&theme=dark').glass()
    seen = p.js("""(async () => {
      const go = [...document.querySelectorAll('.setup-area button, .sheet button')].filter(b => b.offsetWidth).at(-1);
      const out = []; let first = null;
      go.click();
      for (let i = 0; i < 40; i++) {
        await frames_(1); await new Promise(done => setTimeout(done));
        const ports = document.querySelector('.top .ports'), pill = ports?.querySelector('.pill');
        if (!pill || !ports.getAnimations().length) continue;
        const at = pill.getBoundingClientRect();
        const near = Math.min(...bodies.filter(b => b.kind === 4).map(b => Math.hypot(b.x - at.x, b.y - at.y)));
        first ??= at.y; out.push([Math.round(at.y), Math.round(near * 10) / 10]);
      }
      return out;
    })()""")
    assert len(seen) >= 6 and seen[0][0] - seen[-1][0] > 60, f'날아가는 동안 본 프레임이 적다 {seen}'
    assert max(d for _, d in seen) < 1.5, f'알약이 뒤처졌다 {seen}'
    p.close()


def riding(browser):
    """홈이 통째로 움직이거나 커지는 동안 알약은 홈 안의 제자리에 붙어 있다."""
    p = Page(browser, 'scene=manualTabs&theme=dark').glass()
    worst = p.js("""(async () => {
      const well = document.querySelector('.tabs'), pill = well.querySelector('.tab-pill');
      let worst = 0;
      for (const from of ['translateX(-180px)', 'translateX(120px) scale(.8)', 'scale(1.15)']) {
        well.toggleAttribute('data-ride');          // 화면에서도 움직임은 늘 상태가 바뀌며 시작된다
        const run = well.animate([{ transform: from }, { transform: 'none' }], { duration: 260, easing: 'ease-out' });
        let seen = 0;
        while (run.playState !== 'finished') {
          await frames_(1);
          await new Promise(done => setTimeout(done));      // 엔진이 이 프레임을 그린 다음에 견준다
          const at = pill.getBoundingClientRect();
          const drawn = bodies.filter(b => b.kind === 4).map(b => Math.max(Math.abs(b.x - at.x), Math.abs(b.w - at.width)));
          worst = Math.max(worst, Math.min(...drawn)); seen++;
        }
        if (seen < 6) throw new Error('움직이는 동안 본 프레임이 적다 ' + seen);
        await calm();
      }
      return worst;
    })()""")
    assert worst < 1, f'알약이 홈에서 {worst:.1f}px 떨어졌다'
    p.close()


def ratio(browser):
    """다른 모니터로 옮겨 배율만 달라져도 처음부터 그 배율로 연 화면과 같다."""
    moved = Page(browser, 'scene=controlling&theme=light', scale=1.5).glass()
    for scale in (2, 1, 1.25):
        moved.cdp.send('Emulation.setDeviceMetricsOverride', dict(width=1280, height=800, deviceScaleFactor=scale, mobile=False))
        # 모의 배율은 알림을 보내지 않는다. 다음에 무엇이든 바뀌는 순간 스스로 알아차려야 한다.
        moved.js("document.documentElement.dataset.nudge = Math.random(); calm()")
        fresh = Page(browser, 'scene=controlling&theme=light', scale=scale).glass()
        fresh.js('redraw()')
        a, b = (x.js("(() => { const d = grab(); let h = 0; for (let i = 0; i < d.data.length; i++) h = (Math.imul(h, 31) + d.data[i]) | 0; return [d.width, d.height, h]; })()") for x in (fresh, moved))
        assert a == b, f'{scale}배: 바로 연 화면 {a}, 옮긴 화면 {b}'
        fresh.close()
    moved.close()


def returning(browser):
    """화면이 가려진 사이 그림을 잃었어도 돌아오면 전부 다시 그린다."""
    p = Page(browser, 'scene=controlling&theme=dark').glass()
    p.js("window.kept = grab(); gl.disable(gl.SCISSOR_TEST); gl.clearColor(1, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT)")
    assert p.js('apart(kept, grab())')['count'] > 1e5
    p.js("document.dispatchEvent(new Event('visibilitychange')); calm()")
    same(p.js('apart(kept, grab())'), '돌아온 화면')
    p.close()


def flowing(browser):
    """앱의 빛이 옮겨 가는 동안 화면 전체는 가끔만 그린다. 그래픽 칩이 밀려도 누른 모습은 기다리지 않고, 끝 모습은 늘 같다."""
    # 시험 PC의 화면이 몇 Hz이든 태블릿처럼 한 프레임이 11.1ms인 시계를 준다.
    clock = """;(() => { const raf = window.requestAnimationFrame; let seen = -1, t = 0;
      window.requestAnimationFrame = f => raf.call(window, at => { if (at !== seen) { seen = at; t = t ? t + 1000 / 90 : at; } f(t); });
      const gl = WebGL2RenderingContext.prototype, { uniform4f } = gl;
      window.ways = [];                         // 그린 그림마다 색이 바뀐 정도(uFlow의 첫 값)
      gl.uniform4f = function (at, x, y, z, w) {
        if (Math.abs(y - .9) < 1e-6 && z < .01) ways.push(x);
        return uniform4f.call(this, at, x, y, z, w);
      }; })()"""
    slow = ';WebGL2RenderingContext.prototype.getSyncParameter = function () { return this.UNSIGNALED; }'
    for name, before, least, most in (('빠른 칩', clock, .42, .58), ('밀린 칩', clock + slow, .08, .16)):
        p = Page(browser, 'scene=controlling&theme=dark', before=before).glass()
        p.js("window.kept = grab(); document.documentElement.dataset.palette = 'violet'; calm()")
        p.js("document.documentElement.dataset.palette = 'amber'; window.at = [whole, part]")
        frames = p.js("""(async () => { let n = 0; for (let last = -1, same = 0; same < 16; n++) { await frames_(1); same = whole === last ? same + 1 : 0; last = whole; } return n - 16; })()""")
        drawn = p.js('whole - at[0]')
        assert frames > 50 and least < drawn / frames < most, f'{name}: 빛이 흐른 {frames}프레임에 화면 전체를 {drawn}번 그렸다'
        assert p.js('part === at[1]'), f'{name}: 움직인 판이 없는데 {p.js("part - at[1]")}번 더 그렸다'
        # 흐르는 도중에 앱이 또 바뀌면 새 물결은 어느 프레임에서든 처음부터 떠난다.
        starts = p.js("""(async () => { const out = [];
          for (const [i, palette] of ['blue', 'rose', 'green'].entries()) {
            const n = ways.length;
            document.documentElement.dataset.palette = palette;
            await frames_(1); await new Promise(done => setTimeout(done));
            out.push(ways[n] ?? -1); await frames_(7 + i % 2);
          }
          return out; })()""")
        assert all(0 <= s < .02 for s in starts), f'{name}: 색이 건너뛰었다 {starts}'
        # 어느 프레임에서 멎든 마지막에는 제자리를 그린다. 벽지에서 보는 자리(uView)는 앱마다 다르다.
        spots = set()
        for palette in ('blue', 'rose', 'amber'):
            p.js(f"document.documentElement.dataset.palette = '{palette}'; calm()")
            end = p.js('[ways.at(-1), light.uView]')
            p.js("document.dispatchEvent(new Event('visibilitychange')); calm()")
            assert end == [1, p.js('light.uView')], f'{name}: 끝 모습을 그리지 않았다 {end} {p.js("light.uView")}'
            spots.add(end[1])
        assert len(spots) == 3 and None not in spots, f'{name}: 앱이 바뀌어도 벽지가 그대로다 {spots}'
        # 흐르는 도중에 누르고 뗀다.
        x, y = p.middle('.cap', 5)
        p.js("document.documentElement.dataset.palette = 'cyan'; frames_(12)")
        p.touch('touchStart', (x, y))
        seen = p.js("""(async () => { for (let i = 1; i < 9; i++) { await frames_(1); await new Promise(done => setTimeout(done)); if (bodies.some(b => b.press > .9)) return i; } return 0; })()""")
        assert 0 < seen <= 2, f'{name}: 누른 모습이 {seen}번째 프레임에 보였다'
        p.touch('touchCancel')
        p.js('calm()')
        p.js('window.last = grab()')
        p.js('redraw()')
        same(p.js('apart(last, grab())'), f'{name}: 다 흐른 뒤')
        p.close()


def coarse(browser):
    """휴대 기기의 칩은 빛과 색을 16비트 실수로 셈한다. 모든 셈을 그만큼 깎아 그려도 어느 화소도 두 단계 넘게 달라지지 않는다."""
    swap = """;(() => { const gl = WebGL2RenderingContext.prototype, { shaderSource } = gl; window.sources = new Set(); window.other = {}; window.used = 0;
      gl.shaderSource = function (shader, text) { sources.add(text); used += text in other; return shaderSource.call(this, shader, other[text] ?? text); }; })()"""
    # 깎는 도구부터 본다. 배열에서 꺼낸 값과, 16비트로 셈하는 값과 만나는 상수도 깎여야 한다. 정수를 바꾼 것도 그렇다.
    small = shrink('#version 300 es\nprecision mediump float;\nuniform vec4 uK[2];\nout vec4 paint;\nvoid main() { float x = uK[1].x; paint = vec4(x < 1e5 ? 1e5 : x + float(100000)); }')[0]
    assert 'H(uK[1]).x' in small and small.count('H(1e5)') == 2 and 'H(float(100000))' in small, small
    for theme in ('dark', 'light'):
        p = Page(browser, f'scene=controlling&theme={theme}', before=swap).glass()
        x, y = p.middle('.cap', 5, (.3, .4))

        def looks():
            yield '쉼'
            # 물결 셋이 서로 뒤쫓는 한가운데. 칩이 밀리면 전체 그리기를 미루므로, 견줄 프레임에서는 꼭 그리게 한다.
            p.js("""async () => { const { dataset } = document.documentElement; window.own = dataset.palette; dataset.palette = 'blue'; await calm(); hold();
              for (const palette of ['amber', 'violet', 'green']) { dataset.palette = palette; await step(14); }
              document.dispatchEvent(new Event('visibilitychange')); await step(1); }""")
            yield '흐름'
            p.js("(async () => { go(); document.documentElement.dataset.palette = own; await calm(); })()")
            p.touch('touchStart', (x, y)); p.js('frames_(40)')
            yield '누름'
            p.touch('touchCancel'); p.js('calm()')
            p.page.locator('.tools .settings').click(); p.js('calm()')
            yield '설정'
            p.page.keyboard.press('Escape'); p.js('calm()')

        p.js("window.kept = {}; window.power = gl.getExtension('WEBGL_lose_context')")
        for look in looks(): p.js('look => { kept[look] = grab(); }', look)
        for text in p.js('[...sources]'):
            if 'out vec4 paint' not in text: continue
            half, cuts = shrink(text)
            assert cuts > 40, f'깎은 자리가 {cuts}곳뿐이다'
            p.js('([text, half]) => { other[text] = half; }', [text, half])
        p.js('power.loseContext()')
        p.page.locator('html.flat:not(.glass)').wait_for(state='attached')
        p.js('power.restoreContext()')
        p.glass()
        assert p.js('used') == 2, '깎은 셰이더로 그리지 않았다'
        for look in looks():
            d = p.js('look => apart(kept[look], grab())', look)
            assert d['count'] < 1000 and d['most'] <= 2, f'{theme} {look}: {d}'
        p.close()


def chasing(browser):
    """빛이 흐르는 도중에 앱이 또 바뀌어도 색이 건너뛰지 않는다. 앞의 물결은 마저 가고 새 물결이 그 뒤를 따른다. 얼마나 자주 바뀌든 끝에는 지금 앱의 색이다."""
    slow = ';WebGL2RenderingContext.prototype.getSyncParameter = function () { return this.UNSIGNALED; }'
    for theme, before, plans in (('dark', '', ((3,), (22,), (12, 12), (25, 30), (8, 8, 8, 8), (20, 20, 20, 30))), ('light', '', ((9,), (12, 12))), ('dark', slow, ((22,), (12, 12)))):
        p = Page(browser, f'scene=controlling&theme={theme}', before=before).glass()
        # 앱의 색으로 채운 곳(켜진 키, 알약, 음량)은 그 위의 글자와 함께 한순간에 바뀐다. 나머지는 모두 견준다.
        p.js("""() => { window.leap = (a, b) => {
          const r = devicePixelRatio, skip = bodies.filter(b => b.kind === 3 || b.kind === 4 || b.fill.some(v => v > 0)).map(b => [b.x - 4, b.y - 4, b.x + b.w + 4, b.y + b.h + 4].map(v => v * r));
          let most = 0, seen = 0;
          for (let y = 0; y < a.height; y += 3) for (let x = 0; x < a.width; x += 3) {
            if (skip.some(s => x > s[0] && y > s[1] && x < s[2] && y < s[3])) continue;
            const i = (y * a.width + x) * 4; seen++;
            most = Math.max(most, Math.abs(a.data[i] - b.data[i]), Math.abs(a.data[i + 1] - b.data[i + 1]), Math.abs(a.data[i + 2] - b.data[i + 2]));
          }
          return { most, share: seen * 9 / a.width / a.height }; }; }""")
        p.js('hold()')
        for gaps in plans:
            found = p.js("""async gaps => {
              const { dataset } = document.documentElement, shots = [];
              for (const again of [false, true]) {
                dataset.palette = 'blue'; await step(220);
                for (const [i, gap] of gaps.entries()) { dataset.palette = ['amber', 'violet', 'rose', 'cyan'][i]; await step(gap); }
                // 한 번은 색을 또 바꾸고, 한 번은 화면 전체를 새로 그리기만 한다.
                if (again) dataset.palette = 'green'; else document.dispatchEvent(new Event('visibilitychange'));
                await step(1); shots.push(grab());
              }
              return leap(...shots); }""", list(gaps))
            assert found['most'] <= 2 and found['share'] > .6, f'{theme} {gaps}: 색이 건너뛰었다 {found}'
        ends = p.js("""async () => {
          const { dataset } = document.documentElement, own = dataset.motion, out = [];
          const settled = async palette => { dataset.palette = palette; await step(240); return grab(); };
          // 넷이 넘게 밀리다가 앞의 색으로 돌아간다. / 흐르는 도중에 움직임 줄이기를 켰다가 끄면서 바꾼다.
          for (const last of ['rose', 'coral']) {
            dataset.palette = 'blue'; await step(220);
            for (const palette of ['amber', 'violet', 'rose', 'cyan', 'green']) { dataset.palette = palette; await step(6); }
            if (last === 'coral') { dataset.motion = 'reduced'; await step(1); if (own === undefined) delete dataset.motion; else dataset.motion = own; }
            const shown = await settled(last);
            await settled('blue'); out.push([last, apart(shown, await settled(last))]);
          }
          // 가던 물결 셋이 긴 프레임 하나에 함께 끝나도, 차례를 기다리던 색은 떠난다.
          await settled('blue');
          for (const palette of ['amber', 'violet', 'rose', 'cyan']) { dataset.palette = palette; await step(1, 1); }
          await step(40, 100);
          const shown = grab();
          await settled('blue'); out.push(['기다리던 cyan', apart(shown, await settled('cyan'))]);
          return out; }""") if not before and theme == 'dark' else []
        for last, diff in ends: same(diff, f'빨리 바꾼 끝의 색 {last}')
        if before:
            # 밀린 칩에서 기다리던 물결이 떠나는 동안 키를 누르고 뗀다. 그 사이에는 키만 그린다.
            n = p.js("(async () => { document.documentElement.dataset.palette = 'blue'; await step(220); return part; })()")
            p.js("(async () => { for (const palette of ['amber', 'violet', 'rose', 'cyan']) { document.documentElement.dataset.palette = palette; await step(6); } await step(50); })()")
            for _ in range(3):
                p.touch('touchStart', p.middle('.cap', 5)); p.js('step(6)'); p.touch('touchCancel'); p.js('step(12)')
            assert p.js('part') > n + 30, '키만 그린 프레임이 적다'
        p.close()


def turning(browser):
    """밝기를 바꾼 화면은 처음부터 그렇게 연 화면과 같다. 앞의 밝기에서 뜬 색은 한 프레임도 남지 않는다."""
    look = '() => { const { data } = grab(), out = []; for (let i = 0; i < data.length; i += 4 * 97) out.push(data[i], data[i + 1], data[i + 2]); return out; }'
    born, turned = {}, {}
    for theme, other in (('dark', 'light'), ('light', 'dark')):
        p = Page(browser, f'scene=controlling&theme={theme}').glass()
        born[theme] = p.js(look)
        p.js(f"document.documentElement.dataset.theme = '{other}'; calm()")
        turned[other] = p.js(look)
        # 물결이 지나는 도중에 밝기와 앱이 함께 바뀌면 그 물결까지 거두고 새 색을 바로 놓는다.
        flows = p.js("""async theme => {
          const { dataset } = document.documentElement, ways = () => [light.uFlow.split(',')[0], light.uPast].join(); hold();
          dataset.palette = 'rose'; await step(12); const before = ways();
          dataset.theme = theme; dataset.palette = 'amber'; await step(1); return [before, ways()]; }""", theme)
        assert flows[0] != '1,1,1' and flows[1] == '1,1,1', f'{other}에서 {theme}: 앞의 밝기에서 뜬 색이 남았다 {flows}'
        p.close()
    for theme, shot in born.items():
        off = max(abs(a - b) for a, b in zip(shot, turned[theme]))
        assert len(shot) == len(turned[theme]) > 20000 and off <= 2, f'{theme}: 바꾼 화면이 처음부터 그런 화면과 {off}단계 다르다'


def camera(browser):
    """QR을 찍는 동안은 뒤의 카메라 화면을 가리지 않는다."""
    p = Page(browser, 'scene=scan')
    p.page.locator('html.scanning').wait_for(state='attached')
    p.page.wait_for_timeout(600)
    canvas = p.js("(c => c ? getComputedStyle(c).visibility : 'none')(document.querySelector('body > canvas'))")
    assert canvas in ('hidden', 'none'), canvas
    p.close()


def scenes(browser):
    """사진은 처음 자리에서 바꾸지 않는다. 알림과 두 테는 손을 뗀 첫 프레임에 함께 옮긴다."""
    p = Page(browser, 'scene=obs-studio&theme=dark').glass()
    p.page.locator('.still').nth(4).wait_for()
    p.js("""() => {
      window.caps=[...document.querySelectorAll('.cap')];
      window.original=caps.map(k=>k.querySelector('.still'));
      window.stateAtFrame=()=>[...document.querySelectorAll('.scene:has([data-lit])')].map(k=>[
        k.dataset.cell,!!k.querySelector('[data-lit=on]'),k.querySelector('.signal').innerText,
        getComputedStyle(k.querySelector('.signal-frame')).boxShadow!=='none']);
      addEventListener('pointerup',()=> {
        const t=performance.now();
        requestAnimationFrame(()=>{window.firstLights=stateAtFrame(); window.ms=performance.now()-t;});
      }, {capture:true,once:true});
    }""")
    p.touch('touchStart', p.middle('.scene:has([data-lit=next])'))
    p.js('frames_(3)')
    assert p.js("document.querySelector('.scene:has([data-lit=next])').dataset.pressed==='tap' && bodies.some(b=>b.press>0)")
    p.touch('touchEnd')
    p.js('frames_(2)')
    assert p.js('firstLights') == [['2',False,'다음',True],['4',True,'현재',True]], p.js('firstLights')
    assert p.js('ms') < 100, p.js('ms')
    assert p.js("caps.every((k,i)=>original[i]===k.querySelector('.still'))")
    p.js('calm()')
    p.touch('touchStart', p.middle('.output-on'))
    p.js('frames_(2)')
    assert p.js("""() => {
      const k=document.querySelector('.output-on');
      return k.dataset.pressed==='hold' && getComputedStyle(k,'::after').animationName==='charge';
    }""")
    p.touch('touchCancel')
    p.page.emulate_media(contrast='more',reduced_motion='reduce')
    p.page.locator('html.flat').wait_for(state='attached')
    assert p.js('stateAtFrame()') == p.js('firstLights')
    assert p.js("""() => {
      const k=document.querySelector('.output-on'), sample=document.createElement('span');
      sample.style.background='var(--live-fill)'; k.append(sample);
      return getComputedStyle(k,'::before').backgroundColor===getComputedStyle(sample).backgroundColor;
    }""")
    p.close()


CHECKS = {'쉼': quiet, '일부 어두움': partial('dark', 7), '일부 밝음': partial('light', 8), '크기': sizes, '끊김': lost, '평면': plain, '줄임': still, '카메라': camera,
          '밖에서 뗌': release, '가린 알약': hidden, '안내와 알약': notice, '등록에서 덱으로': landing, '움직이는 홈': riding, '배율': ratio, '돌아옴': returning, '장면 전환': scenes, '흐르는 빛': flowing, '뒤쫓는 빛': chasing, '밝기 바꿈': turning, '반정밀도': coarse}


def one(item):
    name, check = item
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='chrome')
        try:
            check(browser)
            return name, None
        except Exception as e:
            return name, str(e)[:900]
        finally:
            browser.close()


if __name__ == '__main__':
    wanted = [(n, c) for n, c in CHECKS.items() if not sys.argv[1:] or any(a in n for a in sys.argv[1:])]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(one, wanted))
    for name, error in results:
        print(('통과' if error is None else '실패'), name, '' if error is None else '\n  ' + error)
    sys.exit(any(e for _, e in results))
