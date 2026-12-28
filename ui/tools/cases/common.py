"""브라우저와 새 탭, 가상 손가락 등 회귀 시험에서 함께 쓰는 도구."""
import time
from pathlib import Path

UI = Path(__file__).resolve().parents[2]
BRIDGE = """
window.events=[];
const port = {postMessage(text){events.push(JSON.parse(text))}};
window.deckNative=port;
window.webkit={messageHandlers:{host:port}};
window.receive=m=>window.hostReceive ? hostReceive(JSON.stringify(m)) : deckNative.onmessage({data: JSON.stringify(m)});
window.patch=p=>{window.told=performance.now(); receive({m:'state',patch:p})};
// 목록이 흐른 자리에 묶인 움직임(끝의 흐려짐)은 끝나는 때가 없다. 시험이 기다리고 세는 것은 시간에 따라 도는 움직임뿐이다.
for(const {prototype} of [Document,Element]){ const all=prototype.getAnimations; prototype.getAnimations=function(o){ return all.call(this,o).filter(a=>a.timeline===document.timeline) } }
window.result=(ref,result,code)=>receive({m:'result',ref,result,reason:code?{code}:null});
window.sent=t=>events.filter(e=>e.t===t);
window.q=s=>document.querySelector(s);
window.qa=s=>[...document.querySelectorAll(s)];
// 화면 읽기 프로그램의 누름은 손가락도 마우스도 없이 사건으로만 온다. Chrome이 내는 차례 그대로이고, 잡아 둘 접촉이 없어 lostpointercapture는 오지 않는다.
window.reader=(at,long)=>{
  const box=at.getBoundingClientRect(), clientX=box.x+box.width/2, clientY=box.y+box.height/2;
  const say=(C,type,more={})=>at.dispatchEvent(new C(type,{bubbles:true,cancelable:true,composed:true,view:window,clientX,clientY,button:0,pointerId:1,pointerType:'mouse',isPrimary:true,...more}));
  if(long){ say(PointerEvent,'contextmenu',{button:-1}); return; }
  say(PointerEvent,'pointerdown',{buttons:1}); say(MouseEvent,'mousedown',{buttons:1}); say(PointerEvent,'pointerup'); say(MouseEvent,'mouseup'); say(PointerEvent,'click',{detail:1});
};
"""


class Session:
    def __init__(self, browser, base, mock, errors, audit, proofs):
        self.browser = browser
        self.base = base
        self.mock = mock
        self.errors = errors
        self.audit = audit
        self.proofs = proofs

    async def fresh(self, host=False, clock=False, news=(), real=None):
        """상태를 다 받은 화면. news는 처음부터 달라져 있을 구획을 돌려주는 함수(글)들이다. real은 배율을 흉내 내지 않고 정말로 그 배율로 띄운 브라우저다."""
        page = await (await real.new_context(no_viewport=True)).new_page() if real else await self.browser.new_page(
            has_touch=not host, device_scale_factor=1 if host else 1.5, viewport=dict(width=720 if host else 1280, height=560 if host else 800))
        page.set_default_timeout(10000)       # 빠르기를 재는 시험이 아니다. PC가 바빠도 기다린다
        page.set_default_navigation_timeout(15000)
        product = 'host' if host else 'deck'
        page.on('pageerror', lambda e: self.errors.append((product + ' 회귀', str(e))))
        page.on('console', lambda m: self.errors.append((product + ' 회귀', m.text)) if m.type == 'error' else None)
        if clock:
            await page.clock.install()
        await page.add_init_script(BRIDGE)
        await page.goto(self.base + '/' + product + '/index.html')
        await page.evaluate("""([data,host,news])=>{
          window.s = host ? data.host : data.s; window.mock = data;
          for(const change of news) Object.assign(s, eval(change)(s));
          window.actions=data.actions; window.roles=data.roles; window.homes=data.homes;
          patch(host?{confirm:null,meta:s.meta}:{route:s.route});
          if(host){const {shortcuts,...partial}=s;patch(partial)}
          if(!sent('ready').length || q('main[data-route],.host-pane,.overlay'))throw Error('초기 부분 패치');
          patch(s);
        }""", [{k: self.mock[k] for k in ("s", "host", "actions", "roles", "homes", "pages")}, host, list(news)])
        await page.evaluate('document.fonts.ready')
        if not clock: await page.wait_for_timeout(300)       # 막 나타난 단추는 사람이 읽을 수 없는 동안(0.28초) 눌리지 않는다
        return page

    async def clean(self, page, *where):
        # 자라나는 판을 재면 모든 단추가 작다. 끝이 있는 움직임이 다 끝난 화면을 본다.
        await page.evaluate("Promise.all(document.getAnimations().filter(a=>a.playState==='running' && a.effect.getComputedTiming().iterations!==Infinity).map(a=>a.finished.catch(()=>{})))")
        found = await page.evaluate(self.audit)
        assert not found, (*where, found)


async def open_drawer(p):
    await p.locator('.drawer-toggle').tap()
    await p.locator('.rail:visible:not([inert])').wait_for()
    await p.wait_for_timeout(290)
    assert await p.evaluate("q('.viewport').inert && q('.top').inert && q('.keys').inert")


async def close_drawer(p):
    await p.keyboard.press('Escape')
    await p.locator('.drawer').wait_for(state='hidden')
    await p.wait_for_timeout(290)
    assert await p.evaluate("!q('.viewport').inert && !q('.top').inert")


async def soon(page, expression, why):
    """누름의 결과가 나올 때까지 기다린다. PC가 바쁘면 손을 뗀 소식이 늦게 닿는다."""
    try: await page.wait_for_function(expression, timeout=3000)
    except Exception: raise AssertionError(why) from None


async def accessibility_focus(page, role, name):
    cdp = await page.context.new_cdp_session(page)
    try:
        nodes = (await cdp.send('Accessibility.getFullAXTree'))['nodes']
        focused = [(n['role']['value'], n.get('name', {}).get('value', '')) for n in nodes
                   if not n.get('ignored') and any(item['name'] == 'focused' and item['value']['value']
                                                   for item in n.get('properties', []))]
        assert (role, name) in focused, (role, name, focused)
    finally:
        await cdp.detach()


async def fingers(page):
    """손가락들을 보내는 함수와 요소의 가운데를 찾는 함수"""
    cdp = await page.context.new_cdp_session(page)
    async def touch(kind, *points, at=None):
        # 점은 (x, y[, 반지름[, 번호]])다. End에 점을 주면 그 번호의 손가락만 떼고, 주지 않으면 모두 뗀다. at은 닿은 때(time.time)다.
        # 앞의 사건보다 이른 at은 브라우저가 앞의 사건과 같은 때로 바꾼다.
        await cdp.send('Input.dispatchTouchEvent', dict(type='touch' + kind, **(dict(timestamp=at) if at else {}), touchPoints=[
            dict(x=p[0], y=p[1], id=p[3] if len(p) > 3 else i, **(dict(radiusX=p[2], radiusY=p[2]) if len(p) > 2 else {})) for i, p in enumerate(points)]))
    async def middle(selector):
        b = await page.locator(selector).first.bounding_box()
        return b['x'] + b['width']/2, b['y'] + b['height']/2, b['width'], b['height']
    async def flick(x, y, dx, dy, steps=5, every=12):
        """휙 밀고 놓는다. 검사하는 PC가 바빠도 손의 빠르기는 같도록 사건마다 때를 적어 보낸다."""
        begin = time.time() - every * steps / 1000
        await touch('Start', (x, y, 14, 0), at=begin)
        for i in range(1, steps + 1): await touch('Move', (x + dx * i / steps, y + dy * i / steps, 14, 0), at=begin + every * i / 1000)
        await touch('End', at=begin + every * steps / 1000 + .004)
    touch.flick = flick
    return touch, middle
