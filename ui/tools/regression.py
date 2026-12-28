"""모의 네이티브 통로에 전체 상태와 부분 패치를 따로 보낸다.

  python -X utf8 tools/regression.py                 모두
  ONLY=steady,away python -X utf8 tools/regression.py    이름의 일부로 묶음 고르기
  PART=1/3 python -X utf8 tools/regression.py            셋으로 나눈 첫째만
"""
import asyncio
import base64
import difflib
import itertools
import os
import time
import traceback
from pathlib import Path
from contract_checks import contract_updates, NATIVE

UI = Path(__file__).resolve().parents[1]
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


async def regression(browser, base, mock, errors, audit, *, contract_only=False, proofs=None):
    async def fresh(host=False, clock=False, news=(), real=None):
        """상태를 다 받은 화면. news는 처음부터 달라져 있을 구획을 돌려주는 함수(글)들이다. real은 배율을 흉내 내지 않고 정말로 그 배율로 띄운 브라우저다."""
        page = await (await real.new_context(no_viewport=True)).new_page() if real else await browser.new_page(
            has_touch=not host, device_scale_factor=1 if host else 1.5, viewport=dict(width=720 if host else 1280, height=560 if host else 800))
        page.set_default_timeout(10000)       # 빠르기를 재는 시험이 아니다. PC가 바빠도 기다린다
        page.set_default_navigation_timeout(15000)
        product = 'host' if host else 'deck'
        page.on('pageerror', lambda e: errors.append((product + ' 회귀', str(e))))
        page.on('console', lambda m: errors.append((product + ' 회귀', m.text)) if m.type == 'error' else None)
        if clock:
            await page.clock.install()
        await page.add_init_script(BRIDGE)
        await page.goto(base + '/' + product + '/index.html')
        await page.evaluate("""([data,host,news])=>{
          window.s = host ? data.host : data.s; window.mock = data;
          for(const change of news) Object.assign(s, eval(change)(s));
          window.actions=data.actions; window.roles=data.roles; window.homes=data.homes;
          patch(host?{confirm:null,meta:s.meta}:{route:s.route});
          if(host){const {shortcuts,...partial}=s;patch(partial)}
          if(!sent('ready').length || q('main[data-route],.host-pane,.overlay'))throw Error('초기 부분 패치');
          patch(s);
        }""", [{k: mock[k] for k in ("s", "host", "actions", "roles", "homes", "pages")}, host, list(news)])
        await page.evaluate('document.fonts.ready')
        if not clock: await page.wait_for_timeout(300)       # 막 나타난 단추는 사람이 읽을 수 없는 동안(0.28초) 눌리지 않는다
        return page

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

    if contract_only:
        await contract_updates(fresh, audit, proofs)
        return

    async def clean(page, *where):
        # 자라나는 판을 재면 모든 단추가 작다. 끝이 있는 움직임이 다 끝난 화면을 본다.
        await page.evaluate("Promise.all(document.getAnimations().filter(a=>a.playState==='running' && a.effect.getComputedTiming().iterations!==Infinity).map(a=>a.finished.catch(()=>{})))")
        found = await page.evaluate(audit)
        assert not found, (*where, found)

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

    async def drawer():
        p = await fresh()
        touch, middle = await fingers(p)
        opened = p.locator('.drawer:not([hidden]) .rail:not([inert])')
        closed = p.locator('.drawer[hidden]')
        quiet = "()=>!events.some(e=>['press','capture','mic','mute','volume','page','home','mode','edit.begin'].includes(e.t))"
        await p.evaluate("""()=>{
          window.lockedOut=()=>q('.keys').inert && q('.viewport').inert && q('.top').inert && q('.bottom').inert
            && !q('.drawer').hidden && q('.drawer').ariaModal==='true'
            && q('.drawer').getBoundingClientRect().width===innerWidth;
          window.matte=()=>+getComputedStyle(q('.drawer-veil')).opacity;
          window.track=()=>innerWidth-q('.drawer-panel').getBoundingClientRect().left;
          window.events.length=0;
        }""")
        x, y, *_ = await middle('.drawer-edge')
        kx, ky, *_ = await middle('.cap[data-state=ready]')
        assert await p.evaluate("!q('.top').inert && !q('.rail').offsetHeight && q('.drawer-toggle').ariaExpanded==='false'")
        await touch('Start', (x, y))
        for dx in (40, 156, 246, 103):
            await touch('Move', (x - dx, y))
            await p.evaluate("new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok())))")
            got, opacity, blocked = await p.evaluate("[track(),matte(),lockedOut() && q('.rail').inert]")
            assert abs(got-dx)<1.5 and abs(opacity - dx/392)<.01 and blocked, (dx,got,opacity,blocked)
        await p.wait_for_timeout(120); await touch('End')
        await closed.wait_for(state='attached')
        assert await p.evaluate(quiet)
        await touch('Start', (x,y)); await touch('Move', (x-291,y)); await touch('Cancel')
        await closed.wait_for(state='attached')
        assert await p.evaluate("!q('.top').inert && !q('.keys').inert")
        # 빠르게 놓으면 절반 전에도 열린다. 뒤쪽 위치에 닿은 손은 닫기만 한다.
        await touch.flick(x, y, -126, 0)
        await opened.wait_for()
        assert await p.evaluate("""lockedOut() && matte()===1 && q('.drawer-toggle').ariaExpanded==='true' &&
          getComputedStyle(q('.drawer-veil')).backdropFilter.includes('blur') &&
          getComputedStyle(q('.drawer-panel')).backdropFilter.includes('blur') && getComputedStyle(q('.drawer-panel')).filter==='none'""")
        await p.evaluate("""()=>{
          patch({deck:s.deck, audio:s.audio, hosts:s.hosts, prefs:s.prefs});
          reader(q('.cap[data-state=ready]')); reader(q('.edit-button'));
          q('.tools .library').click();
        }""")
        assert await p.evaluate("lockedOut() && q('.sheet').hidden")
        await p.touchscreen.tap(kx, ky)
        assert await p.evaluate("lockedOut() && q('.rail').inert")
        await p.touchscreen.tap(kx, ky)
        await closed.wait_for(state='attached')
        assert await p.evaluate(quiet)
        await p.wait_for_timeout(65)  # 닫기 애니메이션 뒤에 별도 지연이 없어야 한다.
        await p.touchscreen.tap(kx,ky)
        assert await p.evaluate("sent('press').length===1")
        await p.evaluate("events.length=0")
        await open_drawer(p)
        x, y, *_ = await middle('.drawer-head h2')
        await touch('Start', (x,y))
        for dx in (46,132,252):
            await touch('Move', (x+dx,y))
            await p.evaluate("new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok())))")
            assert await p.evaluate("d=>lockedOut() && Math.abs(track()-(392-d))<1.5", dx), (dx, await p.evaluate("[track(),matte(),lockedOut()]"))
        await p.wait_for_timeout(110); await touch('End')
        await closed.wait_for(state='attached')
        assert await p.evaluate(quiet)
        # 키보드 순환과 터치 탐색, 애니메이션 줄이기, 직접 연 세부 창에서 복귀.
        await open_drawer(p)
        await p.locator('.metrics').tap()
        await p.locator('.sheet[data-page=monitor]').wait_for()
        await p.wait_for_timeout(110)
        await p.locator('.sheet-header .tool').tap(force=True)
        assert await p.evaluate("lockedOut() && q('.sheet').hidden")
        # 직접 닫은 상태 창에서 돌아와 다른 위치의 버튼을 누르면 첫 입력부터 동작해야 한다.
        assert await p.evaluate("()=>{reader(q('button.capture'));return sent('capture').length===1}"), '상태 창에서 돌아온 직후의 캡처'
        await p.evaluate("events.length=0")
        await close_drawer(p)
        await p.emulate_media(reduced_motion='reduce')
        await p.locator('.drawer-toggle').press('Enter')
        assert await p.evaluate("lockedOut() && document.activeElement===q('.drawer-close') && !q('.drawer').getAnimations({subtree:true}).length")
        await p.keyboard.press('Shift+Tab')
        assert await p.evaluate("document.activeElement===q('.capture')")
        await p.keyboard.press('Tab')
        await accessibility_focus(p,'button','닫기')
        await p.keyboard.press('Escape')
        assert await p.evaluate("q('.drawer').hidden && document.activeElement===q('.drawer-toggle')")
        await p.keyboard.press('Enter')
        await p.emulate_media(reduced_motion='reduce', contrast='more')
        assert await p.evaluate('''()=>{
          const panel=getComputedStyle(q('.drawer-panel'));
          return lockedOut() && panel.backdropFilter==='none' && panel.backgroundImage==='none' &&
            getComputedStyle(q('.drawer-veil')).backdropFilter==='none';
        }''')
        await p.evaluate("patch({route:{...s.route,phase:'waiting',target:null,expected:s.hosts[0].id,reason:{code:'host_locked'}}})")
        assert await p.evaluate("q('.drawer').hidden && !q('.drawer-toggle') && !q('.dashboard').hidden && !q('.viewport').inert")
        assert await p.evaluate(quiet)
        await p.close()
        print('공통 도구 회귀 · 손끝 추적, 취소, 속도, 양방향 닫기, 흐림·입력 잠금, 초점 순환, 동작 줄이기, 잠금 전환 통과')


    async def follows():
        """구획 하나만 고쳐 보낸 화면은, 고친 상태를 처음부터 그린 화면과 같아야 한다. 판을 열어 둔 채로도 그렇다."""
        shape = (UI/'tools/shape.js').read_text('utf-8')
        async def picture(p, tool):
            await p.emulate_media(reduced_motion='reduce')
            if tool in ('.rail .output', '.metrics'): await open_drawer(p)
            if tool: await p.locator(tool).first.click()
            if tool.startswith('[data-opens='):
                assert await p.locator(tool).evaluate("""b => b.ariaLabel && b.ariaExpanded === 'true' && b.ariaPressed === null &&
                    document.getElementById(b.getAttribute('aria-controls'))?.dataset.page === b.dataset.opens &&
                    document.querySelectorAll('[data-opens][aria-expanded=true]').length === 1"""), tool
            await p.evaluate("patch({monitor:s.monitor})")        # 잰 값은 몇 초가 지나면 낡은 것으로 보인다
        async def settled(p):
            await p.evaluate("Promise.all(document.getAnimations().filter(a=>a.playState==='running' && a.effect.getComputedTiming().iterations!==Infinity).map(a=>a.finished.catch(()=>{})))")
            await p.evaluate(shape); return await p.evaluate("[...shape(q('main.deck')),...shape(q('section.sheet'))]")
        reason = lambda code: "s=>({route:{...s.route,phase:'waiting',target:null,expected:s.hosts[0].id,reason:{code:'" + code + "'}}})"
        pages = lambda n: "s=>({deck:mock.pages.find(d=>d.pages===" + str(n) + " && !d.page && d.hostId===s.route.target)})"
        async def one(name, tool, *news, start=()):
            old, new = await asyncio.gather(fresh(news=start), fresh(news=(*start, news[-1])))
            await asyncio.gather(picture(old, tool), picture(new, tool))
            for change in news: await old.evaluate("news=>patch(eval(news)(s))", change)
            a, b = await settled(old), await settled(new)
            assert a == b, name + '\n' + '\n'.join(list(difflib.unified_diff(b, a, '처음부터 그린 화면', '고쳐 그려 온 화면', lineterm='', n=1))[:24])
            before = await fresh(news=start); await picture(before, tool); assert await settled(before) != b, name + ': 달라진 것이 없다'
            count = await old.evaluate("qa('.page-marks>span').filter(e=>e.getClientRects().length).length"); return [await p.close() for p in (old, new, before)] and count
        dots = await asyncio.gather(
            one('쪽이 줄어듦', '', pages(3), pages(2)), one('쪽이 늘어남', '', pages(1), pages(3)))
        assert dots == [2, 3], ('쪽을 세는 점', dots)
        await asyncio.gather(
            one('까닭만 바뀜', '', reason('host_asleep'), reason('host_locked')),
            one('이전 버전', '.bottom button:has-text("이전 버전")', "s=>({edit:{...s.edit,versions:[{...s.edit.versions[0],id:'new',summary:{ko:'방금 저장함',en:'Saved'}},...s.edit.versions]}})", start=("s=>({edit:{...s.edit,active:true}})",)),
            one('보관함의 앱', '[data-opens=library]', "s=>({library:{...s.library,apps:[{...s.library.apps[0],ref:'windows:new',name:'새로 깐 앱'},...s.library.apps]}})"),
            one('출력 장치', '.rail .output', "s=>({audio:{...s.audio,output:{...s.audio.output,switchable:true,choices:[...s.audio.output.choices,{ref:'h',name:'새 이어폰',kind:'headphones',current:false}]}}})"),
            one('기록', '[data-opens=history]', "s=>({log:[{...s.log[0],id:'new',label:{ko:'방금 한 일',en:'Just now'}},...s.log]})"),
            one('작업', '.metrics', "s=>({jobs:[{...s.jobs[0],id:'new',app:'새 프로그램',state:'done'},...s.jobs]})"),
            one('설정', '[data-opens=settings]', "s=>({prefs:{...s.prefs,legends:!s.prefs.legends,textScale:1.15}})"))
        print('따라가기 회귀 · 까닭, 쪽 수, 보관함, 출력 장치, 기록, 작업, 설정, 이전 버전을 고쳐 그린 화면과 처음부터 그린 화면 일치')

    async def host_follows():
        """컴퓨터 창도 그렇다. 여섯 화면과 작은 창에서 구획을 하나씩 고쳐 보내며, 그때마다 같은 상태를 처음부터 그린 창과 견준다."""
        shape = (UI/'tools/shape.js').read_text('utf-8')
        draw = "()=>{const out=[];let skip=-1;for(const l of shape(q('main'))){const deep=l.length-l.trimStart().length;if(skip>=0&&deep>skip)continue;skip=/^ *div\\.deadline/.test(l)?deep:-1;if(skip<0&&!/maxlength=128/.test(l))out.push(l)}return out}"      # 남은 시간과, 한 번 나온 뒤로 남는 찾기 칸은 빼고
        status, pairing, rec = (lambda x, name=name: f"s=>({{{name}:{{...s.{name},{x}}}}})" for name in ('status', 'pairing', 'meta'))
        news = ([status(x) for x in ("computer:'다른 방'", "control:'paused'", "control:'manual',reason:{code:'host_locked'}", "tablet:null", "network:'blocked'", "network:'ready'", "control:'here'", "control:'elsewhere'")]
            + ["s=>({tablets:s.tablets.slice(1)})", "s=>({tablets:[]})", "s=>({permissions:[{id:'input',state:'restart',required:true,title:{ko:'입력',en:'Input'},why:{ko:'기록에 씁니다',en:'Records'}}]})", "s=>({permissions:[]})"]
            + [pairing(x) for x in ("step:'compare',tablet:'거실',code:'482913',matched:false", "matched:true")] + [rec("lang:'en'"), rec("lang:'ko'")] + [pairing(x) for x in ("code:'000111',matched:false", "step:'failed',reason:{code:'pair_expired'}", "step:'closed',reason:null")]
            + ["s=>({apps:s.apps.slice(1).map(a=>({...a,state:'excluded'}))})", "s=>({links:s.links.map(l=>({...l,state:'failed',action:null,steps:{ko:'앱을 닫으세요',en:'Close it'}}))})", "s=>({approvals:[{id:'z',app:'Blender',label:'새 키',legend:{kind:'keys',keys:['F9']}}]})",
               "s=>({shortcuts:[{id:'y',ref:null,app:'모든 앱',label:'겹친 키',legend:{kind:'keys',keys:['F9']}},...s.shortcuts.slice(1)]})", "s=>({approvals:[]})", "s=>({shortcuts:[]})", "s=>({apps:[]})",
               "s=>({monitor:{metrics:!s.monitor.metrics,nodes:s.monitor.nodes.map(n=>({...n,state:'down'}))}})", "s=>({monitor:{...s.monitor,nodes:s.monitor.nodes.slice(1).map(n=>({...n,name:n.name+' 2'}))}})", "s=>({monitor:{...s.monitor,nodes:[]}})",
               "s=>({settings:{...s.settings,autostart:!s.settings.autostart,workFolder:null,firewall:'partly'}})", "s=>({log:s.log.slice(1)})", "s=>({log:[]})", "s=>({notice:{id:'b',tone:'warn',text:{ko:'실패했습니다',en:'Failed'}}})", "s=>({notice:null})"]
            + [rec(x) for x in ("lang:'en'", "dark:!s.meta.dark,contrast:true", "material:!s.meta.material,contrast:false", "lang:'ko'")])
        small = ["s=>({confirm:{tablet:'거실',key:'Shift',shared:true,expiresInMs:9000}})", "s=>({confirm:{tablet:'거실',key:'Enter',shared:false,expiresInMs:9000}})", "s=>({confirm:null,recorder:{app:'Blender',label:'새 키',state:'waiting',legend:null,reason:null,expiresInMs:9000}})",
                 "s=>({recorder:{...s.recorder,state:'captured',legend:{kind:'keys',keys:['Ctrl','K']}}})", "s=>({recorder:{...s.recorder,state:'rejected',reason:{code:'chord_reserved'}}})", "s=>({recorder:{...s.recorder,label:'다른 키',state:'waiting',reason:null}})", "s=>({recorder:null})", *news[11:18], rec("lang:'en'")]
        async def view(name):
            old, new = await asyncio.gather(fresh(True), fresh(True)); seen = set()
            await old.evaluate("name=>{Object.assign(s,{meta:{...s.meta,window:name==='overlay'?name:'main',view:name==='overlay'?'overview':name}});patch(s)}", name)
            for page in (old, new): await page.emulate_media(reduced_motion='reduce')
            await old.evaluate(shape)
            for change in small if name == 'overlay' else news:
                state, a = await old.evaluate("([change,draw])=>{const p=eval(change)(s);Object.assign(s,p);patch(p);return [s,eval(draw)()]}", [change, draw])
                await new.reload(); await new.evaluate(shape); b = await new.evaluate("([state,draw])=>{patch(state);return eval(draw)()}", [state, draw])
                assert a == b, name + ' ' + change + '\n' + '\n'.join(list(difflib.unified_diff(b, a, '처음부터 그린 창', '고쳐 그려 온 창', lineterm='', n=1))[:24])
                seen.add('\n'.join(a))
            await asyncio.gather(old.close(), new.close()); return len(seen)
        looks = await asyncio.gather(*map(view, ('overview', 'tablets', 'apps', 'monitor', 'settings', 'log', 'overlay')))
        assert min(looks) > 5, ('고쳐 보내도 거의 달라지지 않는 창', looks)
        print('컴퓨터 창 따라가기 회귀 · 일곱 화면의 서로 다른 모습 ' + ' + '.join(map(str, looks)) + '가지가 처음부터 그린 창과 일치')

    async def slide_positions():
        p = await fresh()
        await p.emulate_media(contrast='more',reduced_motion='reduce')
        await p.locator('html.flat').wait_for(state='attached')
        await open_drawer(p)
        await p.evaluate("""() => {
          for (const theme of ['dark','light']) {
            patch({prefs:{...s.prefs,theme}});
            for(const [volume,muted] of [[0,false],[28,false],[50,false],[100,false],[28,true]]){
              patch({audio:{...s.audio,output:{...s.audio.output,volume,muted}}});
              const bar=q('.fader').getBoundingClientRect(), level=q('.level');
              const ink=level.getBoundingClientRect();
              if(level.hidden || Math.abs(ink.right-bar.left-volume*bar.width/100)>1 ||
                 Math.abs(ink.height-bar.height)>1 || getComputedStyle(level).backgroundColor==='rgba(0, 0, 0, 0)')
                throw Error([theme,volume,muted,ink.right,bar.left].join(' '));
              if (q('.mute').ariaPressed!==String(muted)) throw Error('음소거 표시');
              const name=q('.output-name');
              if(muted && name.textContent==='USB DAC' && name.scrollHeight>name.clientHeight+1)
                throw Error(theme+' 음소거 중 USB DAC 잘림');
            }
            patch({audio:{...s.audio,output:{...s.audio.output,volume:null}}});
            for(const el of qa('.level,.actual'))
              if(getComputedStyle(el).visibility==='visible' && el.getClientRects().length)throw Error(theme+' 빈 음량의 표시점');
          }
        }""")
        # WebGL 판에서는 DOM 폭에 더해 실제로 그린 가운데 세 줄에서 가장 큰 밝기 차이를 찾는다.
        from PIL import Image
        from io import BytesIO
        from contrast import light
        import numpy as np
        await p.emulate_media(reduced_motion='reduce',contrast='no-preference')
        await p.locator('html.glass').wait_for(state='attached',timeout=5000)
        await p.evaluate("""()=>{const hide=new CSSStyleSheet();hide.replaceSync('.volume-readout,.actual{visibility:hidden!important}');document.adoptedStyleSheets.push(hide)}""")
        for theme in ['dark','light']:
            await p.evaluate("theme=>patch({prefs:{...s.prefs,theme}})", theme)
            lines={}
            for v,muted in [(0,False),(28,False),(50,False),(100,False),(28,True)]:
                await p.evaluate("""([volume,muted])=>{patch({audio:{...s.audio,output:{...s.audio.output,volume,muted}}});return new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok())))}""",[v,muted])
                picture=np.array(Image.open(BytesIO(await p.locator('.bar').screenshot(scale='css'))).convert('RGB'))
                y,x=picture.shape[0]//2,picture.shape[1]
                row=light(picture[y-1:y+2]).mean(axis=0)
                lines[v]=row
                if 0<v<100:
                    edge=int(np.argmax(np.abs(np.diff(row[5:-5]))))+6
                    assert abs(edge - v*x/100)<=1 and row[edge-4]/row[edge+4]>=1.6, (theme,v,muted,edge)
            assert lines[100][x//2]/lines[0][x//2]>=1.6, theme
        await p.close()
        print('평면과 유리 음량 막대 · 2개 화면 × 0·28·50·100%, 28% 음소거의 실제 채움 끝점 오차 1px 이내, 값 없음에서 채움 제거 통과')

    async def long_labels():
        # 사용자가 직접 적은 24자와 보조 동작, 단축키를 한꺼번에 표시해도 이웃을 침범하지 않는다.
        p = await fresh()
        await p.evaluate("""() => {
          const labels=['고도로정밀한데이터오른쪽모서리바꾸기예시문자열테스트','ExtremelyLongApplication',
            '두 손으로 바꾸는 데 필요한 아주 긴 명령 이름', 'VERY LONG WORDS VARIABLE'];
          window.longSlots=s.deck.slots.map((k,i)=>i>=labels.length?k:{...k,
            label:{ko:labels[i].slice(0,24),en:labels[i].slice(0,24)},
            legend:{kind:'keys',keys:['Ctrl','Shift','Alt','PageDown']},
            hold:{kind:'secondary',label:{ko:'사용자 정의 단축키 켜고 끄기',en:'Show custom shortcuts'},action:'x'}});
        }""")
        for w,h in [(1280,800),(1024,640),(800,1280),(390,844),(320,640)]:
            await p.set_viewport_size(dict(width=w,height=h))
            for scale in (1,1.5):
                await p.evaluate("""textScale=>patch({prefs:{...s.prefs,textScale,legends:true,motion:'reduced'},
                  deck:{...s.deck,slots:longSlots}})""",scale)
                assert not (failures:=await p.evaluate(audit)), (w,scale,failures)
                if w <= 390:
                    # 스크롤된 키와 조작부도 고정 머리띠를 누를 공간을 침범하지 않는다.
                    for y in (100, 10000, 0):
                        await p.locator('.viewport').evaluate('(e,y)=>e.scrollTop=y', y)
                        assert not (failures:=await p.evaluate(audit)), (w,scale,y,failures)
        await p.close()
        print('긴 이름 회귀 · 24자, 보조 동작과 단축키를 함께 표시해 다섯 화면과 두 배율 통과')

    async def agent_limits():
        p = await fresh(clock=True)
        await p.evaluate("patch({deck:homes.home})")
        await p.clock.fast_forward(500)
        tiles = p.locator('.cap.agent')
        assert await tiles.count() == 3
        assert await tiles.evaluate_all("""tiles => tiles.map(e => e.querySelector('.agent-name').innerText).join('/')==='Claude/Codex/Gemini'
          && new Set(tiles.map(e => e.querySelector('.agent-gauge').getBoundingClientRect().y)).size===1
          && tiles[0].ariaLabel.startsWith('Claude, 5시간 한도 36% 사용')
          && tiles[2].querySelector('.agent-face').dataset.level==='near'""")
        await tiles.first.tap()
        panel = p.locator('.sheet[data-page=agents]')
        assert await panel.is_visible() and 'Fable 1주' in await panel.inner_text()
        assert 'Gemini' in await panel.inner_text() and '남음' in await panel.inner_text()
        await p.keyboard.press('Escape')
        assert await tiles.first.evaluate("e=>e===document.activeElement")
        await p.evaluate("""() => {
          const agents=structuredClone(s.agents);
          agents[0].limits[0].used=100;
          agents[0].limits[0].leftMs=4500;
          agents[1].ageMs=null;
          agents[2].ageMs=7200000;
          patch({agents,route:{...s.route,phase:'switching',target:null,expected:'mac',epoch:2}});
        }""")
        assert await p.evaluate("""()=>q('.agent [data-level=full] .agent-value').textContent.includes(':')
          && q('.agent [data-level=unknown] .agent-value').textContent==='확인할 수 없음'
          && q('.agent .old .agent-age').textContent==='2시간 전 값' && q('.agent .old .agent-other').textContent.includes('1주 4%')
          && !q('.agent').closest('[inert]') && q('.cap:not(.agent)').inert""")
        # 컴퓨터 입력이 멈춘 동안에는 여느 단추다. 닿자마자 눌린 모습이 되고, 무엇인가를 민 바로 다음의 누름과 조금 구른 누름도 듣는다.
        touch, middle = await fingers(p); (x, y, *_), (hx, hy, *_) = await middle('.cap.agent'), await middle('.app-context')
        await touch('Start', (hx, hy))
        for i in range(1, 5): await touch('Move', (hx + 20 * i, hy))
        await touch('End'); await touch('Start', (x, y)); assert await p.evaluate("getComputedStyle(q('.cap.agent')).getPropertyValue('--press').trim()") == '1'
        await touch('Move', (x + 17, y + 4)); await touch('End'); assert await panel.is_visible() and await p.evaluate("!q('[data-touch]')"), '멈춘 동안의 사용량 칸'
        await p.keyboard.press('Escape')
        await tiles.nth(1).tap()
        assert await panel.is_visible() and await panel.locator('.line').first.locator('strong').inner_text() == '100%'
        await p.clock.fast_forward(6000)
        assert await panel.locator('.line').first.locator('strong').inner_text() == '0%'
        assert await tiles.first.evaluate("e=>e.querySelector('.agent-value').textContent==='5'")
        await p.close()
        # 컴퓨터를 기다리게 되어도 열어 둔 판은 남고, 기다리는 화면에서도 연다. 시계를 건너뛴 화면에서는 막 나타난 단추가 언제부터 듣는지 볼 수 없어 새로 연다.
        p = await fresh(); tiles, panel = p.locator('.cap.agent'), p.locator('.sheet[data-page=agents]')
        await p.evaluate("patch({deck:homes.home})"); await p.locator('.cap.agent[data-phase=ready]').first.tap()
        await p.evaluate("patch({route:{...s.route,phase:'waiting',target:null,epoch:3}})")
        assert await panel.is_visible()
        await p.keyboard.press('Escape')
        await p.locator('.gate').get_by_role('button',name='에이전트 사용량').tap()
        assert await panel.is_visible() and not await p.evaluate("sent('press').length || sent('feel').length")
        await p.keyboard.press('Escape')
        await p.evaluate("patch({route:s.route,agents:s.agents,prefs:{...s.prefs,textScale:1.5,lang:'en',motion:'reduced'}})")
        for w,h in [(1280,800), (1024,640), (800,1280), (390,844)]:
            await p.set_viewport_size(dict(width=w,height=h))
            assert not (errors := await p.evaluate(audit)), (w,h,errors)
        await tiles.first.focus()
        await p.keyboard.press('Enter')
        assert await panel.is_visible() and 'Fable Weekly' in await panel.inner_text()
        assert not await p.evaluate("sent('press').length")
        await p.close()
        print('에이전트 회귀 · 3개 눈금, 한도·만료·지난 값·미확인, 모델별 상세, 전환·대기 중 열기, 무전송·초점과 영어 150% 통과')

    async def home_deck():
        from PIL import Image
        from io import BytesIO
        import numpy as np
        # 네이티브 통로에서 의도와 무전송을 확인하고 체험판에서 그림과 실제 앱 전환을 확인한다.
        p = await fresh()
        button = p.locator('.home-button')
        assert await button.get_attribute('aria-label') == '기본 덱 펼치기'
        await button.tap()
        assert await p.evaluate("sent('home').length===1 && sent('home')[0].on")
        await p.evaluate("patch({deck:homes.home})")
        assert await p.evaluate("q('.home-button').ariaPressed==='true' && q('.home-button').ariaLabel.includes(homes.home.home.back)")
        anchor = await button.bounding_box()
        await button.press('Enter')
        assert await p.evaluate("sent('home').length===2 && !sent('home')[1].on")
        await p.evaluate("patch({deck:homes.apps})")
        assert await p.locator('.home-mark').is_visible() and not await button.is_visible()
        assert await p.locator('.home-mark').bounding_box() == anchor
        # 홈에 놓인 실행 키는 앱 그림이 오기 전에도 구별되고, 그림이 오면 같은 자리에 표시한다.
        cell = await p.evaluate("""()=>{
          const deck=structuredClone(homes.apps), key=deck.slots.find(k=>k.picture);
          Object.assign(key,{actionId:'open:windows:note',icon:'app',picture:null,label:{ko:'My Notes',en:'My Notes'}});
          patch({deck});return key.cell
        }""")
        key = p.locator(f'.cap[data-cell="{cell}"] .key-face:not([style*="opacity: 0"])')
        assert await key.locator('.monogram').inner_text() == 'MN'
        await p.evaluate("patch({deck:homes.apps})")
        assert await key.locator('img.picture').count() == 1
        await p.locator('.invitation[data-phase=ready]').tap()
        await p.locator('.sheet[data-page=library]').wait_for()
        assert await p.evaluate("!sent('press').length")
        await p.keyboard.press('Escape')
        await p.evaluate("patch({deck:homes.files,edit:{...s.edit,active:true,actions}})")
        assert await button.is_disabled()
        await p.evaluate("patch({edit:s.edit,route:{...s.route,phase:'switching',target:null}})")
        assert await button.is_disabled()
        await p.close()
        # 컴퓨터가 보내는 앱 아이콘은 가로세로 96화소다. 태블릿의 배율에서는 한 화소도 다시 셈하지 않고 그대로 나온다.
        # 배율을 흉내 내면 브라우저가 반 화소 어긋난 자리에 그린다. 정말로 1.5배인 창에서 본다.
        tab = await browser.browser_type.launch(channel='chrome', args=['--force-device-scale-factor=1.5', '--window-size=1302,898'])
        try:
            p = await fresh(real=tab); cdp = await p.context.new_cdp_session(p)
            frame = await cdp.send('Browser.getWindowForTarget'); wide, high = await p.evaluate('[innerWidth,innerHeight]')
            await cdp.send('Browser.setWindowBounds', dict(windowId=frame['windowId'], bounds=dict(width=frame['bounds']['width'] + 1280 - wide, height=frame['bounds']['height'] + 800 - high)))
            dots = np.random.default_rng(7).integers(0, 256, (96, 96, 3), dtype=np.uint8); art = BytesIO(); Image.fromarray(dots).save(art, 'PNG')
            art = 'data:image/png;base64,' + base64.b64encode(art.getvalue()).decode()
            await p.evaluate("art=>{const deck=structuredClone(homes.apps);Object.assign(deck.slots.find(x=>x.picture),{picture:art});patch({deck})}", art)
            await p.wait_for_timeout(500)
            seat = await p.evaluate("art=>{const r=qa('.key-face .picture').find(e=>e.src===art).getBoundingClientRect();return[innerWidth,innerHeight,r.x,r.y,r.width].map((n,i)=>i<2?n:n*devicePixelRatio)}", art)
            x, y = round(seat[2]), round(seat[3]); got = np.array(Image.open(BytesIO(await p.screenshot())).convert('RGB'))[y:y+96, x:x+96].astype(int)
            assert seat[:2] == [1280, 800] and got.shape == dots.shape and abs(got - dots).max() <= 1, ('앱 아이콘을 늘이거나 줄여 그렸다', seat, abs(got - dots).max())
            # 검은 선으로만 된 그림은 어두운 화면에서, 흰 선으로만 된 그림은 밝은 화면에서 밝기를 뒤집는다. 그때도 화소는 그대로다. 머리글의 작은 그림도 같다.
            line = np.random.default_rng(8).random((96, 96)) < .5
            for ink in (0, 255):
                art = BytesIO(); Image.fromarray(np.dstack([np.full((96, 96, 3), ink), line * 255]).astype(np.uint8), 'RGBA').save(art, 'PNG'); art = 'data:image/png;base64,' + base64.b64encode(art.getvalue()).decode()
                for theme, want in (('dark', 255), ('light', 0)):
                    await p.evaluate("([art,theme])=>{const deck=structuredClone(homes.apps);Object.assign(deck.slots.find(x=>x.picture),{picture:art});patch({prefs:{...s.prefs,theme},deck})}", [art, theme])
                    await p.wait_for_timeout(500)
                    got = np.array(Image.open(BytesIO(await p.screenshot())).convert('RGB'))[y:y+96, x:x+96].astype(int)
                    assert abs(got[line] - want).max() <= 2, ('선으로만 된 그림이 바탕에 묻혔다', ink, theme, got[line].min(), got[line].max())
                    assert abs(got[~line] - want).min() > 60, ('투명한 자리에 색이 번졌다', ink, theme, abs(got[~line] - want).min())
                    await p.evaluate("art=>patch({deck:{...s.deck,app:{...s.deck.app,icon:art}}})", art)
                    await p.wait_for_function("getComputedStyle(q('.app-id img.badge')).filter!=='none'===%s" % ('true' if ink != want else 'false'))
            assert await p.evaluate("getComputedStyle(q('.app-id img.badge')).filter.startsWith('invert(1)')===(q('.app-id img.badge').dataset.ink==='white')")
        finally: await tab.close()
        p = await browser.new_page(has_touch=True,viewport=dict(width=1024,height=640))
        p.set_default_timeout(3500)
        p.set_default_navigation_timeout(15000)
        for lang in ('ko','en'):
            for scene in ('apps','home','files'):
                await p.goto(f'{base}/deck/index.html?scene={scene}&lang={lang}&scale=1.5')
                await p.evaluate('document.fonts.ready'); await p.wait_for_timeout(300)
                await clean(p, scene, lang)
                if scene == 'files':
                    assert await p.locator('.home-button').is_enabled()
                    continue
                tabs = p.locator('.tabs button')
                assert await tabs.count() == len(mock['homes'][scene]['modes'])
                for i in range(await tabs.count()-1, -1, -1):
                    await tabs.nth(i).tap()
                    assert await tabs.nth(i).get_attribute('aria-pressed') == 'true'
                    await clean(p, scene, i, lang)
                program = p.locator('.program[data-phase=ready]').first
                await program.wait_for()
                assert await program.evaluate("el=>el.querySelector('.key-face img')?.naturalWidth>=96")
                await program.tap()
                await p.locator('.home-button[aria-pressed=false]').wait_for()
        await p.close()
        print('기본 덱 회귀 · 열기·복귀, 홈 위치, 편집·전환 잠금, 추가 키, 앱 그림과 실행, 파일 관리자, 150% 한영 모드 통과')

    async def results():
        p = await fresh()
        await p.wait_for_timeout(360)
        await p.evaluate("""()=>{
          for (let i=0; i<5; i++)qa('.cap')[roles.taps[i % roles.taps.length]-1].click();
          if(sent('press').length!==5)throw Error('연속 입력');
          result(5,'done'); result(1,'failed','keys_changed');
        }""")
        assert '단축키가 바뀌어' in await p.locator('.toast').inner_text()
        await p.evaluate("result(2,'unknown','no_answer'); result(3,'cancelled','mode_changed');result(4,'cancelled',null)")
        await p.wait_for_timeout(180)
        text = await p.locator('.toast').inner_text()
        assert all(x in text for x in ('3건','미확인','취소')), text
        assert '3건' in await p.locator('[aria-live=assertive]').inner_text()
        # 알림의 글은 단추가 아니다. ‘되돌리기’를 빗맞힌 손에 알림이 사라지지 않는다.
        await p.locator('.toast .message-title').tap(); assert await p.locator('.toast').is_visible()
        await p.evaluate("s.held=s.notice; patch({notice:{id:'undo',action:{id:'u',label:{ko:'되돌리기',en:'Undo'}},tone:'info',text:{ko:'등록한 앱을 뺐습니다',en:'Removed'},ttlMs:0}})")
        await p.locator('.toast .tool').tap(); await p.locator('.notice .grow').tap(); await p.wait_for_timeout(60)
        assert await p.evaluate("!sent('notice.close').length && !!q('.notice .solid').offsetWidth")
        await p.locator('.notice .solid').tap(); assert await p.evaluate("sent('notice.action').at(-1).id==='u'")
        await p.evaluate("patch({notice:s.held}); result(2,'unknown','no_answer')")
        assert '완료' in await p.locator('.result').inner_text()
        assert not await p.locator(".wiring-hint").count()
        if proofs: await p.screenshot(path=proofs/'feedback.png', animations="disabled")
        await p.locator('.toast .tool').tap()
        await p.evaluate("qa('.cap')[roles.taps.at(-1)-1].click(); result(6,'cancelled',null)")
        assert not await p.locator('.toast').is_visible()
        assert '완료' in await p.locator('.result').inner_text()
        await p.set_viewport_size(dict(width=390, height=844))
        assert '완료' in await p.locator('.history').get_attribute('aria-label')
        if proofs: await p.screenshot(path=proofs/'phone-result.png', animations="disabled")
        await p.set_viewport_size(dict(width=1280, height=800))
        await p.evaluate("""()=>{
          const deck=structuredClone(s.deck);deck.slots[0].state='locked';deck.slots[0].reason={code:'text_input'};
          patch({deck});q('.cap').click()
        }""")
        assert await p.evaluate("sent('press').length===6 && q('.toast').innerText.includes('입력하는 중')")
        assert await p.evaluate("q('.cap').ariaLabel.includes('입력하는 중') && q('.cap').ariaLabel.includes('Windows')")
        await p.close()
        print('결과 회귀 · 앞선 실패·취소·미확인 묶음, 반복 생략, 안내 동시 표시, 휴대전화, 잠금 이유 통과')

    async def edit():
        p = await fresh()
        roles=mock['roles']
        first = p.locator(f'[data-cell="{roles["taps"][0]}"]')
        box = await first.bounding_box()
        x, y = box['x']+box['width']/2, box['y']+box['height']/2
        await p.evaluate("""()=>{
          const deck=structuredClone(s.deck);
          const slot=deck.slots[roles.taps[0]-1];
          slot.hold={kind:'secondary',action:roles.extra,label:actions.find(a=>a.id===roles.extra).label};
          slot.double={action:roles.other,label:actions.find(a=>a.id===roles.other).label};
          patch({deck,edit:{...s.edit,active:true,actions}});
        }""")
        assert await p.evaluate("""()=>qa('.tabs button').length===s.deck.modes.filter(m=>m.open).length &&
          !q('.cap .key-link') && q('.app-id .linked') && qa('.cap').some(e=>e.ariaLabel.includes('앱 연동'))""")
        assert '키 편집 중' in await p.locator('.edit-alert').inner_text()
        cdp = await p.context.new_cdp_session(p)
        for kind, pts in [('Start',[dict(x=x,y=y)]),('Move',[dict(x=x+16,y=y+6)]),('End',[])]:
            await cdp.send('Input.dispatchTouchEvent',dict(type='touch'+kind,touchPoints=pts))
        await p.locator('.sheet[data-page=edit]').wait_for()
        assert await p.get_by_label('길게 누르기', exact=True).input_value() == roles['extra']
        assert await p.get_by_label('두 번 누르기', exact=True).input_value() == roles['other']
        await p.evaluate("Promise.all(document.getAnimations().map(a=>a.finished.catch(()=>{})))")
        if proofs: await p.screenshot(path=proofs/'key-options.png', animations="disabled")
        # 실제 선택 변경과 터치 전환을 함께 확인한다. CDP에서 값을 직접 주입하면
        # Chrome이 바로 뒤 탭의 pointerup 뒤에 click을 만들지 않는 경우가 있다.
        action = p.get_by_label('동작', exact=True)
        await action.focus()
        steps = await action.evaluate("""e=>{
          const items=[...e.options].filter(o=>!o.disabled);
          return items.findIndex(o=>o.value===roles.hold)-items.findIndex(o=>o.selected)
        }""")
        for _ in range(abs(steps)):
            await p.keyboard.press('ArrowDown' if steps > 0 else 'ArrowUp')
        assert await action.input_value() == roles['hold']
        assert not await p.locator('.gestures').is_visible()
        await p.get_by_role('button', name='적용', exact=True).tap()
        await p.locator('.sheet').wait_for(state='hidden')
        assert await p.evaluate("sent('edit.assign').at(-1).actionId===roles.hold && !sent('edit.gesture').length && !sent('edit.style').length")
        await p.locator(f'[data-cell="{roles["held"]}"]').focus()
        await p.keyboard.press('Enter')
        assert not await p.locator('.gestures').is_visible()
        await p.get_by_label('동작',exact=True).select_option(roles['tap'])
        await p.get_by_label('길게 누르기',exact=True).select_option('repeat')
        await p.get_by_label('두 번 누르기',exact=True).select_option(roles['extra'])
        await p.get_by_text('적용',exact=True).click()
        await p.locator('.sheet').wait_for(state='hidden')
        assert await p.evaluate("sent('edit.gesture').at(-1).hold==='repeat' && sent('edit.gesture').at(-1).double===roles.extra")
        await first.tap()
        await p.get_by_text('기본 이름으로',exact=True).tap()
        await p.get_by_text('적용',exact=True).tap()
        await p.locator('.sheet').wait_for(state='hidden')
        assert await p.evaluate("sent('edit.style').at(-1).label==='' && !('icon' in sent('edit.style').at(-1))")
        # 기본 기호는 지금 쓰는 것이면 목록에서처럼 골라져 있고, 앱의 그림이면 그 그림이 보인다. 그대로 두면 보내지 않는다.
        # 동작이 본래 쓰는 기호(app)를 직접 고른 것도 고른 것이라, 기본 기호로 돌아갈 수 있어야 한다.
        glyph = p.get_by_role('button',name='기호',exact=True)
        plain = p.get_by_role('button',name='기본 기호',exact=True)
        art = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
        for own in ('', 'star', 'app'):
            await p.evaluate("""([own,art])=>{const deck=structuredClone(s.deck), at=roles.taps[0]-1;
              const a=actions.find(a=>a.id===deck.slots[at].actionId);
              deck.slots[at]={...deck.slots[at],icon:own||'app',picture:own?null:art,own:own?{icon:own}:undefined};
              patch({deck,edit:{...s.edit,active:true,actions:actions.map(v=>v===a?{...a,icon:'app',picture:art}:v)}})}""", [own,art])
            await first.tap()
            await p.locator('.sheet[data-page=edit]').wait_for()
            assert await p.evaluate("!!q('.edit-preview>.preview img')") == (not own)
            await glyph.tap()
            assert await plain.get_attribute('aria-pressed') == str(not own).lower()
            assert await p.locator('.glyphs [aria-pressed=true]').count() == int(bool(own))
            assert await plain.locator('img').count() == 1
            await p.locator('.glyphs button').nth(3).tap()
            assert not await p.evaluate("!!q('.edit-preview>.preview img')")
            await glyph.tap()
            assert await plain.get_attribute('aria-pressed') == 'false'
            await plain.tap()
            assert await p.evaluate("!!q('.edit-preview>.preview img')")
            n = await p.evaluate("sent('edit.style').length")
            await p.get_by_text('적용',exact=True).tap()
            await p.locator('.sheet').wait_for(state='hidden')
            if own:
                assert await p.evaluate("sent('edit.style').at(-1).icon==='' && !('label' in sent('edit.style').at(-1))")
            else:
                assert await p.evaluate("sent('edit.style').length") == n
        await first.focus()
        await p.keyboard.press('Enter')
        await p.get_by_label('바꿀 자리',exact=True).select_option(str(roles['taps'][1]))
        await p.get_by_role('button',name='자리 바꾸기',exact=True).focus()
        await p.keyboard.press('Enter')
        assert await p.evaluate("sent('edit.swap').at(-1).b===roles.taps[1] && !sent('press').length")
        await p.mouse.move(100,280)
        await p.mouse.down()
        await p.mouse.move(335,280,steps=5)
        # 움직임을 줄여도 끄는 칸은 손을 따라간다. 커지지만 않는다.
        shape = lambda: p.evaluate("(()=>{const m=new DOMMatrix(getComputedStyle(q('.moving')).transform);return [Math.round(m.e),+m.a.toFixed(2)]})()")
        for less in ({'reduced_motion':'reduce'},{'reduced_motion':'no-preference'}):
            await p.emulate_media(**less); assert await shape() == [235, 1 if less['reduced_motion'] == 'reduce' else 1.04], (less, await shape())
        await p.evaluate("patch({prefs:{...s.prefs,motion:'reduced'}})"); assert await shape() == [235, 1], await shape(); await p.evaluate("patch({prefs:s.prefs})")
        # 끄는 중에 놓을 자리의 모습이 바뀌어도 어디서 어디로 옮기는지 계속 보인다.
        await p.evaluate("""()=>{const deck=structuredClone(s.deck);
          for(const i of [0,1]) deck.slots[i].icon='app';
          patch({deck,edit:{...s.edit,active:true,actions}})}""")
        assert await p.evaluate("q('[data-cell=\"1\"]').matches('.program.moving') && q('[data-cell=\"2\"]').matches('.program.drop')")
        await p.mouse.up()
        assert await p.evaluate("!q('.moving,.drop') && sent('edit.swap').at(-1).a===1 && sent('edit.swap').at(-1).b===2")
        await p.evaluate("patch({deck:{...s.deck,blocked:true}})")
        assert await p.evaluate("q('.keys').inert && q('.app-header').inert && getComputedStyle(q('.cap')).visibility==='hidden' && q('.gate h2').innerText===s.deck.app.name.ko")
        await p.evaluate("patch({deck:s.deck,route:{...s.route,phase:'waiting',target:null,reason:{code:'host_locked'}}})")
        assert await p.evaluate("q('.keys').inert && q('.app-header').inert")
        await p.close()
        print('편집 회귀 · 손끝 16px 흔들림, 동작 ID·길게 누르기 전환, 기본 이름과 기호, 키보드·드래그 교환, 안내막 잠금 통과')

    async def input_focus():
        p = await fresh()
        await p.evaluate("patch({route:{...s.route,phase:'controlling'}})")
        await p.locator('.tools .settings').tap()
        assert await p.evaluate("q('.sheet').contains(document.activeElement) && getComputedStyle(document.activeElement).outlineStyle==='none'")
        # 다른 자리를 막지 않는 판은 초점도 가두지 않는다. 상단 도구까지 키보드로 이동할 수 있다.
        await p.keyboard.press('Shift+Tab')
        assert await p.evaluate("q('.tools').contains(document.activeElement) && document.documentElement.classList.contains('keyboard')")
        await p.keyboard.press('Tab')
        assert await p.evaluate("q('.sheet-header').contains(document.activeElement) && getComputedStyle(document.activeElement).outlineStyle==='solid'")
        assert await p.evaluate("q('.key-area').inert && !q('.tools').inert && !q('.top').inert && !q('.viewport').inert && q('.sheet').ariaModal==='false'")
        name = p.locator('.sheet input').first
        await name.fill('작업실 이름')
        await p.evaluate("window.saved=q('.sheet input'); patch({hosts:s.hosts,prefs:s.prefs})")
        assert await p.evaluate("saved===document.activeElement && saved.value==='작업실 이름'")
        await accessibility_focus(p, 'textbox', await name.get_attribute('aria-label'))
        await p.get_by_text('등록 해제',exact=True).last.tap()
        await p.evaluate("patch({hosts:s.hosts})")
        assert await p.locator('.sheet .confirming').count()==1
        assert await name.input_value()=='작업실 이름'
        await p.keyboard.press('Escape')
        assert await p.evaluate("!q('main').inert && q('.tools .settings')===document.activeElement")
        await accessibility_focus(p, 'button', '설정')
        await p.locator('.tools .library').tap()
        await p.get_by_text('더 보기',exact=True).first.tap()
        await p.get_by_text('배열 영구 삭제',exact=True).first.tap()
        await p.evaluate("patch({library:s.library})")
        assert await p.locator('.advanced.confirming').count()==1
        await p.keyboard.press('Escape')
        await p.evaluate("patch({route:s.route})")
        await p.locator('.tools .settings').tap()
        await p.get_by_role('switch',name='단축키 표시').tap()
        assert await p.evaluate("sent('pref').at(-1).key==='legends' && sent('pref').at(-1).value===true")
        await p.evaluate("patch({prefs:{...s.prefs,legends:true,theme:'auto'},meta:{...s.meta,dark:true}})")
        assert await p.evaluate("document.documentElement.dataset.theme==='dark'")
        await p.evaluate("patch({meta:{...s.meta,dark:false}})")
        assert await p.evaluate("document.documentElement.dataset.theme==='light'")
        await p.keyboard.press('Escape')
        assert await p.evaluate("""()=>qa('.cap .chord').some(e=>e.getClientRects().length&&e.textContent) &&
          qa('.tabs>*').every((e,i)=>e.innerText===s.deck.modes[i].label.ko)""")
        await p.mouse.move(626,29)
        await p.mouse.down()
        await p.mouse.move(513,103,steps=7)
        await p.mouse.up()
        assert await p.evaluate("sent('page').at(-1)?.page===1 && !sent('press').length")
        # 연동 중에도 열린 탭만 단추다. 그 위에서 넘긴 손가락이 모드를 함께 펼치면 안 된다.
        await p.evaluate("""()=>{
          const modes=s.deck.modes.map((m,i)=>({...m,open:i===1}));
          patch({deck:{...s.deck,modes}});
          if(qa('.tabs button').length!==1 || !q('.tabs button').innerText.includes(modes[1].label.ko))throw Error('연동 중 열린 탭');
        }""")
        mode = p.locator('.tabs button')
        hit = await mode.bounding_box()
        x, y = hit['x'] + hit['width']/2, hit['y'] + hit['height']/2
        await p.mouse.move(x,y)
        await p.mouse.down()
        await p.mouse.move(x-90,y,steps=6)
        await p.mouse.up()
        assert await p.evaluate("sent('page').length===2 && !sent('mode').length")
        await mode.tap()
        assert await p.evaluate("sent('mode').length===1 && sent('mode')[0].id===s.deck.modes[1].id")
        await p.evaluate("""()=>{
          patch({deck:{...s.deck,app:{...s.deck.app,link:'keys'},modes:s.deck.modes.map(m=>({...m,open:true}))},route:{...s.route,phase:'switching',target:null}});
          q('.tabs button').click(); q('.pages button').click()
        }""")
        assert await p.evaluate("q('.app-header').inert && sent('mode').length===1 && sent('page').length===2")
        await p.close()
        print('태블릿 초점 회귀 · 접근성 트리, 터치와 키보드 표시, 모달 순환·복귀, 이름과 확인 줄 유지, 대각선 밀기와 전환 잠금 통과')

    async def sheet_controls():
        p = await fresh()
        await p.evaluate("""()=>{
          window.barsSafe=()=>q('.key-area').inert && q('.bottom').inert &&
            !!q('.tools').closest('[inert]')===(q('.sheet').ariaModal==='true') &&
            q('.target').getClientRects().length>0 && !!q('.top').inert===(q('.sheet').dataset.page==='edit') &&
            (q('.deck.editing') || (!q('.viewport').inert && q('.drawer').hidden && !q('.rail').getClientRects().length));
          patch({route:{...s.route,phase:'controlling'}});
        }""")
        for scene, source in [('library','.tools .library'), ('settings','.tools .settings'), ('monitor','.metrics'),
                              ('history','.tools .history'), ('output','.output')]:
            from_drawer = scene in ('monitor','output')
            if from_drawer: await open_drawer(p)
            await p.locator(source).focus()
            await p.keyboard.press('Enter')
            assert await p.evaluate("scene=>q('.sheet').dataset.page===scene && barsSafe()", scene), scene
            assert await p.evaluate("q('.target').innerText.includes('Windows') && q('.sheet').contains(document.activeElement)")
            await p.keyboard.press('Escape')
            if from_drawer:
                assert await p.evaluate("source=>document.activeElement===q(source) && q('.viewport').inert", source)
                await close_drawer(p)
                source = '.drawer-toggle'
            assert await p.evaluate("""source=>document.activeElement===q(source) && !q('.top').inert &&
              q('.target button').getClientRects().length>0 && q('.tools .history').getClientRects().length>0""", source)
        await p.evaluate("patch({route:s.route,edit:{...s.edit,active:true,actions}})")
        await p.get_by_role('button',name='이전 버전').click()
        assert await p.evaluate("q('.sheet').dataset.page==='versions' && barsSafe()")
        assert await p.evaluate("""()=>{
          patch({edit:{...s.edit,active:true,actions,versions:[...s.edit.versions,
            {...s.edit.versions[0],id:'prior',current:false}]}});
          return qa('.layout-mini .preview').length===12 && !q('.layout-mini button') &&
            qa('.version-entry').length===2 && !sent('edit.restore').length;
        }""")
        await p.get_by_role('button', name='복원', exact=True).click()
        assert await p.evaluate("q('.sheet').hidden && sent('edit.restore').at(-1).version==='prior' && !sent('edit.commit').length")
        await p.get_by_role('button',name='이전 버전').click()
        await p.keyboard.press('Escape')
        await p.locator('.cap').first.click()
        name = p.locator('.key-options input')
        await name.fill('바꿀 이름')
        assert await p.evaluate("""()=>{
          const field=document.activeElement;
          field.setSelectionRange(1,3);
          patch({audio:s.audio,monitor:s.monitor,hosts:s.hosts,edit:{...s.edit,active:true,canUndo:true,actions}});
          return barsSafe() && field===document.activeElement && field.value==='바꿀 이름' &&
            field.selectionStart===1 && field.selectionEnd===3 && !sent('edit.commit').length && !sent('edit.discard').length;
        }""")
        await p.get_by_role('button', name='적용',exact=True).click()
        assert await p.evaluate("""q('.sheet').hidden && q('.bottom .solid').getClientRects().length &&
          q('.tools .library').getClientRects().length && sent('edit.style').at(-1).label==='바꿀 이름' && !sent('edit.commit').length""")
        await p.close()
        print('시트 회귀 · 7종에서 제어 대상 유지, 막는 판에서만 도구 잠금, 계기 유지와 복귀, 미적용 이름과 선택 범위, 적용과 저장 구분 통과')

    async def catalog():
        # 앱 수십 개가 깔린 컴퓨터의 보관함. 전용 배열이 있는 앱이 먼저 오고, 묶음마다 켜진 앱이 위로 온다. 나머지 차례는 컴퓨터가 정한 그대로다.
        p = await fresh()
        await p.evaluate("""()=>{
          const app=(ref,state,support,running=false)=>({ref,name:'앱 '+ref,icon:null,state,running,support,linkState:support==='linked'?'setup':null,customKeys:0,modes:3,savedAt:null});
          window.apps=[app('a','available','template'),app('b','available','keys'),app('c','active','template'),app('d','available','template',true),app('e','available','linked',true),
            app('f','available','keys'),app('g','excluded','linked'),app('h','blocked','template'),app('i','active','linked',true),app('j','available','linked'),app('k','available','template')];
          window.groups=()=>{const out=[];for(const n of q('.app-catalog').children){if(n.matches('h3'))out.push([n.textContent]);else if(n.matches('.line'))out.at(-1).push(n.querySelector('strong').textContent.slice(2))}return out};
          patch({library:{...s.library,foreground:'f',apps}});
        }""")
        await p.locator('.tools .library').tap(); await p.wait_for_timeout(350)
        assert (got := await p.evaluate('groups()')) == [['지금 앞에 있는 앱', 'f'], ['쓰는 앱', 'i', 'c'], ['보관 중', 'g'], ['보내지 않기', 'h'], ['전용 배열이 있는 앱', 'e', 'b', 'j'], ['다른 앱', 'd', 'a', 'k']], got
        assert await p.evaluate("(()=>{for(const b of qa('.app-catalog button'))if(b.textContent==='이 앱 추가')reader(b);return sent('app.add').map(e=>e.ref).join('')})()") == 'febjdak'
        search = p.locator('.sheet-header input[type=search]')
        await search.fill('  노트  ')
        assert await p.get_by_text('일치하는 앱이 없습니다.', exact=True).count() == 1
        await p.evaluate("""()=>{window.arrived={...apps[0],name:'노트 Note',ref:'windows:note'};
          patch({library:{...s.library,apps:[...apps,arrived]}})}""")
        assert await p.locator('.app-catalog .line').count() == 1
        assert await p.locator('.app-catalog .monogram').inner_text() == '노'
        await p.evaluate("patch({library:{...s.library,apps:[...apps,{...arrived,icon:s.deck.app.icon}]}})")
        await p.wait_for_function("q('.app-catalog img.badge')?.naturalWidth>0")
        assert await search.input_value() == '  노트  ' and await search.evaluate("e=>e===document.activeElement")
        await search.fill('nOtE')
        assert await p.locator('.app-catalog strong').inner_text() == '노트 Note'
        await search.fill('')
        assert await p.locator('.app-catalog .line').count() == 12
        # 더할 앱이 한쪽뿐이면 빈 제목은 없다.
        for keep, title in (('template', '다른 앱'), ('keys', '전용 배열이 있는 앱')):
            await p.evaluate("keep=>patch({library:{...s.library,foreground:null,apps:apps.filter(a=>a.state==='available'&&a.support===keep)}})", keep)
            assert [g[0] for g in await p.evaluate('groups()')] == [title]
        await clean(p, '보관함의 묶음')
        # 목록은 더 남은 쪽의 끝에서만 흐려진다. 끝까지 가면 또렷하고, 다 보이는 짧은 목록은 흐려지지 않는다.
        melt = "new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>{const c=getComputedStyle(q('.sheet-body'));ok([c.getPropertyValue('--melt-start'),c.getPropertyValue('--melt-end'),c.maskImage!=='none'])})))"
        assert (got := await p.evaluate(melt)) == ['0px', '0px', True], got
        await p.evaluate("patch({library:{...s.library,foreground:null,apps:Array.from({length:30},(_,i)=>({...apps[0],ref:'n'+i,name:'앱 '+i}))}})")
        for at, want in (('0', ['0px', '24px']), ('10', ['10px', '24px']), ('b.scrollHeight/2', ['24px', '24px']), ('b.scrollHeight', ['24px', '0px'])):
            await p.evaluate("at=>{const b=q('.sheet-body');b.scrollTop=eval(at)}", at); got = await p.evaluate(melt); assert got[:2] == want, (at, got)
        # 자판으로 옮긴 초점은 흐려진 끝에 걸리지 않는다.
        await p.evaluate("q('.sheet-body').scrollTop=0;qa('.sheet-body .line button')[0].focus()"); spots = set()
        for _ in range(14): await p.keyboard.press('Tab'); spots.add(await p.evaluate("(()=>{const b=q('.sheet-body').getBoundingClientRect(),r=document.activeElement.getBoundingClientRect();return r.top>=b.top+23.5&&r.bottom<=b.bottom-23.5})()"))
        assert spots == {True}, '흐려진 끝의 초점'
        await p.emulate_media(forced_colors='active'); assert (await p.evaluate(melt))[2] is False, '고대비에서는 흐리지 않는다'; await p.emulate_media(forced_colors='none')
        await p.keyboard.press('Escape'); await p.wait_for_timeout(300)
        # 소리 출력을 바꿀 수 없는 컴퓨터에서도 지금 어디로 나가는지는 보인다. 누르는 것은 아니다.
        sound = "o=>patch({audio:{...s.audio,output:{...s.audio.output,choices:[],...o}}})"; seen = "[...q('.output-routes').children].map(n=>[n.localName,n.querySelector('strong')?.textContent??'',n.querySelector('.note')?.textContent??n.textContent])"
        opens = ['button', '', '컴퓨터의 소리 설정 열기']
        await open_drawer(p)
        await p.evaluate(sound, dict(switchable=False, name='EDIFIER M60', kind='speaker')); await p.locator('.rail .output').tap(); await p.wait_for_timeout(350)
        assert (got := await p.evaluate(seen)) == [['div', 'EDIFIER M60', '현재 출력'], opens], got
        tall = "q('.output-routes').firstElementChild.offsetHeight"; high = await p.evaluate(tall); await clean(p, '지금의 출력')
        await p.get_by_role('button', name='컴퓨터의 소리 설정 열기').tap(); assert await p.evaluate("sent('output.settings').length") == 1
        shape = "q('.output-routes .line .icon').innerHTML"; shapes = set()
        for kind in ('speaker', 'headphones', 'display', 'other'): await p.evaluate(sound, dict(switchable=False, name='이름', kind=kind)); shapes.add(await p.evaluate(shape))
        assert len(shapes) == 4, '출력마다 다른 기호'
        await p.evaluate(sound, dict(switchable=False, name=None, state='absent')); assert await p.evaluate(seen) == [opens], '아무 데도 나가지 않는다'
        await p.evaluate(sound, dict(switchable=True, name='가', choices=[dict(ref='1', name='가', kind='speaker', current=True), dict(ref='2', name='나', kind='display', current=False)]))
        assert await p.evaluate(seen) == [['button', '가', '현재 출력'], ['button', '나', '디스플레이']] and abs(await p.evaluate(tall) - high) <= 2, await p.evaluate(seen)
        await p.keyboard.press('Escape'); await p.wait_for_timeout(300)
        # 전체 상태에서 컴퓨터의 이름은 값과 같은 크기와 색이고, 연결 상태는 값들의 줄에 맞는다.
        await p.locator('.metrics').tap(); await p.wait_for_timeout(350); await p.evaluate("patch({monitor:s.monitor})")
        head = await p.evaluate("""(()=>{const card=q('.observations>.stack'),h=card.querySelector('h3'),state=h.closest('.pair').lastElementChild,value=[...card.querySelectorAll('.pair strong')].at(0),body=getComputedStyle(card),
          mid=n=>{const r=n.getBoundingClientRect();return r.y+r.height/2},look=getComputedStyle(h);
          return [h.textContent===s.hosts[0].name,look.fontSize===body.fontSize&&look.color===body.color,Math.abs(mid(h)-mid(state)),Math.abs(mid(h)-mid(card.querySelector('.mark'))),state.getBoundingClientRect().right-value.getBoundingClientRect().right]})()""")
        assert head[:2] == [True, True] and max(map(abs, head[2:])) <= 1, head
        await p.close()
        print('실제 자료의 판 회귀 · 전용 배열이 있는 앱 먼저, 켜진 앱 위로, 빈 묶음 없음, 목록 끝의 흐려짐, 바꿀 수 없는 출력의 이름과 기호, 전체 상태의 머리줄 통과')

    async def header_modes():
        p = await fresh()
        await p.evaluate("""()=>{
          window.frame=()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done())));
          window.arrange=(lang,textScale,mode,index,motion='reduced')=>{
            const link=mode;
            const route={...s.route,phase:'controlling'};
            const modes=s.deck.modes.map((m,i)=>({...m,open:link!=='linked'||i===2}));
            patch({prefs:{...s.prefs,lang,textScale,motion},route,
              deck:{...s.deck,modes,modeId:modes.at(index).id,app:{...s.deck.app,link}}});
          };
          window.inspectBar=()=>{
            const dots=q('.pages button'), bar=q('.tabs'), active=bar.querySelector('[aria-current=true],[aria-pressed=true]');
            const d=dots.getBoundingClientRect(), t=bar.getBoundingClientRect(), a=active.getBoundingClientRect();
            const h=q('.app-header').getBoundingClientRect(), end=bar.scrollWidth-bar.clientWidth;
            if (bar.scrollHeight>bar.clientHeight+1) return '현재 모드 밑줄 잘림';
            const visible=(x,y)=>dots.contains(document.elementFromPoint(x,y));
            const left=bar.scrollLeft>1, right=end-bar.scrollLeft>1;
            const edge=parseFloat(getComputedStyle(bar).getPropertyValue('--edge'));
            if (dots.closest('[inert]')||dots.disabled||d.width<48||d.height<48||d.left<h.left-1||d.right>h.right+1||
                !visible(d.x+3,d.y+24)||!visible(d.right-3,d.y+24)||t.right>d.left-7.9||bar.contains(dots)) return '쪽 점';
            if (a.left<t.left+(left?edge:0)-1||a.right>t.right-(right?edge:0)+1||a.width<1||
                active.scrollWidth>active.clientWidth+1||getComputedStyle(active).visibility!=='visible') return '지금 모드';
            if (bar.classList.contains('fade-left')!==left||bar.classList.contains('fade-right')!==right||
                (getComputedStyle(bar).maskImage!=='none')!==(end>1)) return '끝 흐림';
            return '';
          };
        }""")
        # 수동 선택, 연동, 연동이 없는 앱, 연동 끊김. 쪽 점의 양끝까지 실제로 누를 수 있어야 한다.
        for scale in (1,1.15,1.3,1.5):
            for lang in ('ko','en'):
                for mode in ('linked','keys','lost'):
                    issue = await p.evaluate("""async args=>{
                      for (const index of [-1,1,0]) {
                        arrange(...args,index); await frame();
                        const issue=inspectBar();
                        if (issue) return [issue,index,q('.tabs').className];
                      }
                    }""",[lang,scale,mode])
                    assert not issue, (lang,scale,mode,issue)
        await p.locator('.pages button').tap()
        assert await p.evaluate("sent('page').length===1")
        # 좁은 띠 양쪽에 모드가 남은 동안 양끝만 흐려진다. 손으로 보는 중에는 패치가 도로 끌지 않는다.
        await p.emulate_media(contrast='more')
        await p.evaluate("async()=>{arrange('en',1.5,'keys',0);await frame()}")
        box = await p.locator('.tabs').bounding_box()
        cdp = await p.context.new_cdp_session(p)
        await cdp.send('Input.dispatchTouchEvent',dict(type='touchStart',touchPoints=[
            dict(x=box['x']+box['width']/2,y=box['y']+24)]))
        assert await p.evaluate("""async()=>{
          const bar=q('.tabs'); bar.scrollLeft=(bar.scrollWidth-bar.clientWidth)/2; await frame();
          const held=bar.scrollLeft; arrange('en',1.5,'keys',-1); await frame();
          return held>1 && bar.scrollLeft===held && bar.matches('.fade-left.fade-right') && document.documentElement.matches('.flat');
        }""")
        await cdp.send('Input.dispatchTouchEvent',dict(type='touchCancel',touchPoints=[]))
        await p.wait_for_timeout(245)
        assert not await p.evaluate('inspectBar()')
        # 끝에 닿아 흐르지 않는 띠를 옆으로 민 손은 그 자리의 탭을 누르지 않는다.
        x, y = await p.evaluate("(()=>{const b=q('.tabs'),r=[...b.children].at(-2).getBoundingClientRect();b.scrollLeft=9999;return [r.x+r.width/2,r.y+24]})()")
        await p.wait_for_timeout(200); touch, middle = await fingers(p); x, y, w, _ = await middle('.tabs>:nth-last-child(2)'); end = await p.evaluate("q('.tabs').scrollLeft"); assert w > 60 and end > 20
        for i in range(5): await touch('Move' if i else 'Start', (x + 14 - 7 * i, y))
        await touch('End'); assert await p.evaluate("q('.tabs').scrollLeft") == end and not await p.evaluate("sent('mode').length"), '옆으로 민 손이 탭을 눌렀다'
        await touch('Start', (x, y)); await touch('End'); assert await p.evaluate("sent('mode').length===1"), '탭이 눌리지 않는다'
        await p.evaluate("events.length=0; arrange('en',1.5,'keys',-1)"); await p.wait_for_timeout(200)
        assert await p.evaluate("""async()=>{
          const bar=q('.tabs'); bar.scrollLeft=0; await frame(); patch({audio:s.audio}); await frame();
          return bar.scrollLeft===0 && !bar.matches('.fade-left') && bar.matches('.fade-right') && !sent('mode').length;
        }""")
        # 다른 앱의 모드가 들어오면 앞에서부터 보인다. 앞의 앱에서 밀려 있던 자리를 물려받지 않는다.
        seats = await p.evaluate("""async()=>{
          const bar=q('.tabs'), all=s.deck.modes, seats=[]; arrange('en',1.5,'keys',0); await frame();
          for (const from of [-1,0]) {
            arrange('en',1.5,'keys',from); await frame(); seats.push(bar.scrollLeft);
            const modes=all.map(m=>({...m,id:'other.'+m.id}));
            patch({deck:{...s.deck,modes,modeId:modes[1].id}}); await frame(); seats.push(bar.scrollLeft);
            patch({deck:{...s.deck,modes:all,modeId:all[0].id}}); await frame();
          }
          return seats;
        }""")
        assert seats[0]>20 and seats[2]==0 and seats[1]==seats[3], seats
        # 같은 목록에서 고를 수 있는지만 달라졌으면 보던 자리에 머문다.
        seats = await p.evaluate("""async()=>{
          const bar=q('.tabs'), room=bar.style; room.maxWidth='240px';
          arrange('en',1.5,'linked',0); await frame(); arrange('en',1.5,'linked',-1); await frame(); const seats=[bar.scrollLeft];
          patch({deck:{...s.deck,modeId:s.deck.modes.at(-1).id,modes:s.deck.modes.map((m,i)=>({...m,open:i===1}))}}); await frame(); seats.push(bar.scrollLeft);
          room.maxWidth=''; arrange('en',1.5,'keys',0); await frame();
          return seats;
        }""")
        assert seats[0]>20 and seats[0]==seats[1], seats
        # 폭을 바꾸면 손으로 고른 위치보다 현재 모드가 먼저다. 넘치지 않으면 마스크가 없다.
        for width,height in [(1024,640),(390,844),(800,1280),(1280,800)]:
            await p.set_viewport_size(dict(width=width,height=height))
            assert not await p.evaluate("async()=>{await frame();return inspectBar()}"), width
        await p.evaluate("async()=>{arrange('ko',1,'linked',0);await frame()}")
        assert await p.evaluate("getComputedStyle(q('.tabs')).maskImage==='none' && !inspectBar()")
        # 체험 단추까지 있는 가장 좁은 가로 띠에서도 연동 끊김을 앱 이름과 함께 읽는다.
        await p.set_viewport_size(dict(width=960,height=600))
        assert await p.evaluate("""async()=>{
          patch({meta:{...s.meta,mode:'demo'}});
          arrange('en',1.5,'lost',1); await frame();
          const context=q('.app-context'), title=q('.app-title');
          return q('.tools .demo') && q('.app-title .flag')?.offsetWidth && !inspectBar() &&
            getComputedStyle(title).clipPath==='none' && context.scrollWidth<=context.clientWidth+1;
        }""")
        await cdp.detach()
        await p.close()
        print('머리띠 회귀 · 네 배율·두 언어·수동과 연동 세 상태, 쪽 점 양끝, 첫·중간·끝 모드, 양끝 흐림, 손을 뗀 뒤 이동과 네 화면 통과')

    async def port_marks():
        p = await fresh()
        await p.evaluate("""()=>{
          window.twins=s.hosts.map(h=>({...h,name:'Studio',form:'laptop'}));
          window.ports=sel=>{
            const pair=qa(sel).filter(b=>b.getClientRects().length);
            return pair.length===2 && pair[0].getBoundingClientRect().x<pair[1].getBoundingClientRect().x &&
              pair.every((b,i)=>{
                const mark=b.querySelector('.mark.m'+(i+1));
                return mark?.offsetWidth>=9 && b.ariaLabel?.includes('Studio') && b.ariaLabel.includes(i+1) &&
                  (getComputedStyle(mark).borderRadius==='50%')===(i===1);
              });
          };
          window.mics='.audio-buttons>.mic,.audio-buttons>.other-mic,.observed-mics .observer';
          window.mic=q('.mic');
          patch({hosts:twins,audio:s.audio});
        }""")
        await open_drawer(p)
        assert await p.evaluate("ports(mics)")
        await close_drawer(p)
        await p.locator('.tools .library').tap()
        assert await p.evaluate("ports('.app-catalog>.segments button')")
        await p.keyboard.press('Escape')
        await p.evaluate("""()=>{
          const target=twins[1].id;
          patch({route:{...s.route,target},audio:{...s.audio,hostId:target,
            mics:s.audio.mics.map(m=>({...m,controllable:m.hostId===target}))}});
        }""")
        await open_drawer(p)
        assert await p.evaluate("ports(mics) && q('.audio-buttons').children[1]===mic && !mic.disabled")
        await p.locator('.mic').focus()
        assert await p.evaluate("""()=>{
          patch({jobs:s.jobs,hosts:twins.map(h=>({...h}))});
          return ports(mics) && q('.mic')===mic && document.activeElement===mic;
        }""")
        await p.evaluate("""()=>{
          const wait={...s.route,phase:'waiting',target:null,expected:twins[0].id};
          patch({route:{...wait,reason:{code:'host_asleep'}}});
        }""")
        await open_drawer(p)
        assert await p.evaluate("ports(mics) && ports('.ports button.host')")
        assert await p.evaluate("""()=>{
          patch({route:{...s.route,phase:'waiting',target:null,expected:twins[0].id,reason:{code:'host_locked'}}});
          return q('.drawer').hidden && !qa(mics).some(b=>b.getClientRects().length) && ports('.ports button.host')
            && q('.host.viewing .mark.m1') && !q('.dashboard').hidden;
        }""")
        await p.wait_for_timeout(300)
        await p.locator('.ports button.host:has(.mark.m2)').tap()
        assert await p.evaluate("sent('route.pick').at(-1)?.hostId===twins[1].id")
        await p.close()
        print('동명 회귀 · 컴퓨터 선택과 마이크의 도형·읽는 이름, 제어 방향과 무관한 DOM 순서, 같은 단추와 초점 유지 통과')

    async def sheet_motion():
        p = await fresh()
        await p.emulate_media(reduced_motion='no-preference')
        await p.evaluate("""()=>{
          const open=name=>q('.tools .'+name).click(), sheet=q('.sheet'), area=q('.key-area');
          open('settings');
          const close=q('.sheet-header .tool');
          open('library');
          const selected=q('.tools .library'), disc=getComputedStyle(selected,'::before');
          if (disc.backgroundColor==='rgba(0, 0, 0, 0)' || parseFloat(disc.height)<38)
            throw Error('열린 도구의 표시');
          if (sheet!==q('.sheet') || close!==q('.sheet-header .tool') || getComputedStyle(sheet).transform!=='none' ||
              sheet.getAnimations().length || q('.departure') || q('.sheet-body').getAnimations().length!==1)
            throw Error('판을 넘길 때 유리까지 다시 열림');
          const change=q('.sheet-body').getAnimations()[0];
          change.finish();
          open('library');
          const outgoing=q('.departure'), old=outgoing.getAnimations()[0], back=area.getAnimations()[0];
          if (area.inert || q('.keys').inert || getComputedStyle(area).visibility!=='visible' ||
              getComputedStyle(outgoing).pointerEvents!=='none') throw Error('닫는 동안 키가 잠김');
          old.pause(); back.pause();
          for(const ms of [0,48,90,105,135,225,300]){
            old.currentTime=back.currentTime=ms;
            const a=Number(getComputedStyle(outgoing).opacity), b=Number(getComputedStyle(area).opacity);
            if (a*b>0 || (!ms&&a<1) || (ms===300&&b<1)) throw Error(['잉크 겹침',ms,a,b].join(' '));
          }
          open('settings');
          if(q('.departure')||area.getAnimations().length)throw Error('재진입 잔상');
          open('history');open('history');
          if (!sheet.hidden || area.inert || Number(getComputedStyle(q('.departure')).opacity)>.4) throw Error('연속 입력');
        }""")
        await p.emulate_media(reduced_motion='reduce')
        assert await p.evaluate("""()=>{
          q('.tools .library').click();q('.tools .history').click();
          if(q('.sheet').getAnimations({subtree:true}).length)return false;
          q('.tools .history').click();
          return !q('.departure') && !q('.key-area').getAnimations().length;
        }""")
        await p.close()
        print('판 움직임 회귀 · 유리와 닫기 단추 유지, 일곱 시점의 겹침과 입력 복귀, 연속 전환·동작 줄이기 통과')

    async def first_frame():
        # 저장된 테마를 뒤늦게 받은 첫 화면에서도 강조 키의 배경과 글자가 같은 테마를 따른다.
        from io import BytesIO
        from PIL import Image
        p = await browser.new_page(viewport=dict(width=1280, height=800))
        await p.add_init_script(BRIDGE)
        await p.goto(base + '/deck/index.html')
        await p.locator('html.glass').wait_for(state='attached', timeout=10000)
        await p.evaluate("""data=>{const d=data.pages.find(x=>x.modeId==='edit'&&x.slots[5].icon==='paste'&&x.slots[11].icon==='save');
          patch({...data.s,prefs:{...data.s.prefs,theme:'dark'},deck:{...d,app:{...d.app,icon:null,palette:null}}})}""",
                         {'s': mock['s'], 'pages': mock['pages']})
        lead = p.locator('.keys .cap.lead[data-phase=ready]')
        await lead.wait_for(timeout=5000)
        await p.wait_for_timeout(350)
        with Image.open(BytesIO(await lead.screenshot(scale='css'))) as img:
            assert max(img.getpixel((img.width//4,img.height//4))[:3]) < 150, '단순 추천 키가 켜진 기능처럼 밝게 채워졌다'
        assert await lead.evaluate('''b=>{
          const face=b.querySelector('.key-face'), art=b.querySelector('.key-art');
          return getComputedStyle(face).color!==getComputedStyle(art).color &&
            getComputedStyle(b).getPropertyValue('--milk').trim()==='0';
        }'''), '추천 동작은 상태를 켜지 않고 기호 색으로 표시한다'
        await p.close()
        for flat in (False,True):
            p = await fresh()
            await p.emulate_media(contrast='more' if flat else 'no-preference',reduced_motion='no-preference')
            await p.locator('html.flat' if flat else 'html.glass').wait_for(state='attached')
            await p.evaluate("""()=>{
              patch({deck:{...s.deck,modes:s.deck.modes.map(m=>({...m,open:true}))}});
              window.ink=b=>[
                getComputedStyle(b).backgroundColor,getComputedStyle(b,'::before').backgroundColor,
                getComputedStyle(b,'::after').backgroundColor,
                ...[...b.children].map(n=>getComputedStyle(n).transform)
              ].join('|');
              window.watch=b=>{
                const before=ink(b);
                window.frame1=new Promise(resolve=>document.addEventListener('touchstart',()=>requestAnimationFrame(()=>{
                  resolve([b.hasAttribute('data-touch'),ink(b)!==before,
                    !b.dataset.glass||getComputedStyle(b).getPropertyValue('--press').trim()==='1']);
                }),{once:true}));
              };
            }""")
            await p.wait_for_timeout(300)
            cdp = await p.context.new_cdp_session(p)
            async def press(sel):
                b = p.locator(sel).first
                box = await b.bounding_box()
                await b.evaluate('b=>watch(b)')
                await cdp.send('Input.dispatchTouchEvent',dict(type='touchStart',touchPoints=[
                    dict(x=box['x']+box['width']/2,y=box['y']+box['height']/2)]))
                reaction = await p.evaluate('frame1')
                assert all(reaction), (flat,sel,reaction)
                await cdp.send('Input.dispatchTouchEvent',dict(type='touchCancel',touchPoints=[]))
                assert await p.evaluate("!q('[data-touch]')")
            for sel in ('.tools .settings','.tabs button','.pages button','.drawer-toggle'):
                await press(sel)
            await open_drawer(p)
            for sel in ('.rail .metrics','.rail .mute','.rail .mic','.rail .capture'):
                await press(sel)
            await close_drawer(p)
            await p.locator('.tools .library').tap()
            await p.evaluate("q('.sheet').getAnimations().forEach(a=>a.finish())")
            await press('.sheet-header .tool')
            await p.keyboard.press('Escape')
            await p.evaluate("patch({hosts:[],route:{...s.route,phase:'unpaired',epoch:10,target:null}})"); await p.wait_for_timeout(300)
            await press('.welcome .primary')
            await cdp.detach()
            await p.close()
        print('첫 접촉 회귀 · 유리와 평면에서 도구·탭·쪽 점·조작부·판·등록의 첫 프레임 변화와 취소 통과')

    async def tool_switching():
        p = await fresh()
        await p.evaluate("window.at=()=>[q('.sheet').hidden ? '' : q('.sheet').dataset.page, qa('.tools [data-opens][aria-expanded=true]').map(b=>b.dataset.opens).join()]")
        assert await p.evaluate('at()') == ['', '']
        for tool in ('settings', 'library', 'history', 'settings'):
            await p.locator('.tools .' + tool).tap()
            assert await p.evaluate('at()') == [tool, tool]
            assert await p.evaluate("q('.sheet').contains(document.activeElement) && qa('.sheet').length===1")
        await p.wait_for_timeout(300); await p.locator('.tools .settings').tap()
        assert await p.evaluate("at().join('')==='' && document.activeElement===document.body")
        # 자판으로 열었으면 닫을 때 마지막으로 누른 도구로 돌아간다.
        await p.locator('.tools .library').focus()
        await p.keyboard.press('Enter')
        await p.locator('.tools .settings').focus()
        await p.keyboard.press('Enter')
        await p.keyboard.press('Escape')
        assert await p.evaluate("at()[0]==='' && document.activeElement===q('.tools .settings')")
        # 판을 연 채 편집을 누르면 판부터 닫는다.
        await p.locator('.tools .library').tap()
        await p.locator('.tools .edit-button').tap()
        assert await p.evaluate("at()[0]==='' && sent('edit.begin').length===1 && !q('.keys').inert")
        # 안에서 한 단계 들어간 판은 Escape로 한 단계만 물린다.
        await p.locator('.tools .settings').tap()
        await p.locator('.sheet .preferences button', has_text='정보').tap()
        assert await p.evaluate("at()[0]==='about' && q('.sheet-body .previous').getClientRects().length>0")
        await p.keyboard.press('Escape')
        assert await p.evaluate("at()[0]==='settings'")
        await p.keyboard.press('Escape')
        assert await p.evaluate("at()[0]===''")
        await p.evaluate("patch({edit:{...s.edit,active:true,actions}})")
        await p.locator('.cap').first.click()
        await p.locator('.key-options input').fill('적지 않은 이름')
        for opener in ('동작 찾기', '기호'):
            await p.locator('.key-options button', has_text=opener).first.click()
            assert await p.evaluate("q('.sheet-body .previous').getClientRects().length>0")
            await p.keyboard.press('Escape')
            assert await p.evaluate("at()[0]==='edit' && q('.key-options input').value==='적지 않은 이름' && !q('.sheet-body .previous')?.getClientRects().length"), opener
        await p.keyboard.press('Escape')
        assert await p.evaluate("at()[0]==='' && !sent('edit.style').length && !sent('edit.discard').length")
        await p.close()
        print('도구 회귀 · 판을 연 채 넘기기, 다시 눌러 닫기, 눌린 표시와 초점 복귀, 편집 시작 전 닫기, Escape 한 단계씩 통과')

    async def touch_focus():
        # 손가락은 단추에 초점을 주지 않는다. 안드로이드의 웹 엔진이 그때마다 문서를 훑어 수십 ms를 멈춘다.
        p = await fresh()
        await p.evaluate("""()=>{
          window.focused=[];
          document.addEventListener('focusin',e=>{ if(e.target.matches('button,input,select')) focused.push(e.target.className+' '+(e.target.textContent||e.target.ariaLabel)); });
          for(const type of ['mousedown','click']) document.addEventListener(type,e=>{ if(e.target.closest?.('.cap')) focused.push(type+' 키'); },true);
          window.origin=()=>q('.sheet').style.transformOrigin.split(' ').map(parseFloat);
        }""")
        await p.locator(f'[data-cell="{mock["roles"]["taps"][0]}"][data-phase=ready]').tap()
        assert await p.evaluate("sent('press').length===1 && !focused.length"), await p.evaluate('focused')
        for tool in ('library', 'settings', 'history'):
            await p.locator('.tools .' + tool).tap()
            assert await p.evaluate("document.activeElement===q('.sheet') && !focused.length"), (tool, await p.evaluate('focused'))
        await p.locator('.tools .history').tap()
        # 판은 누른 단추에서 자라난다. 초점이 없어도 어느 단추가 열었는지 안다.
        seats = []
        for opener in ('.tools .library', '.metrics'):
            if opener == '.metrics': await open_drawer(p)
            before = await p.locator(opener).bounding_box()
            await p.locator(opener).tap()
            seats.append(await p.evaluate("b=>Math.abs(origin()[1]-Math.max(0,b.y+b.height/2-q('.sheet').offsetTop))", before))
            await p.locator('.sheet-header .tool').tap()
        await p.locator('.drawer-close').tap()
        await p.locator('.drawer').wait_for(state='hidden')
        await p.wait_for_timeout(300)
        assert max(seats) < 12, seats
        # 위아래로 흐르는 목록의 단추는 웹 엔진이 눌러 준다. 그때도 초점은 옮기지 않는다.
        await p.locator('.tools .settings').tap()
        for text in ('130%', '밝게', '등록 해제'):
            await p.locator('.sheet').get_by_text(text, exact=True).last.tap()
            assert await p.evaluate("document.activeElement===q('.sheet') && !focused.length"), (text, await p.evaluate('focused'))
        assert await p.evaluate("sent('pref').length===2 && !!q('.sheet .confirming')")
        await p.wait_for_timeout(300); await p.locator('.confirming').get_by_text('취소', exact=True).tap()
        assert await p.evaluate("!q('.sheet .confirming') && !focused.length")
        # 이름을 적다가 다른 단추를 누르면 칸을 떠나며 저장하고, 그 단추도 한 번에 눌린다.
        name = p.locator('.sheet input').first
        await name.tap()
        assert await p.evaluate("document.activeElement===q('.sheet input') && focused.length===1")
        await p.keyboard.insert_text('새 ')
        await p.evaluate("window.order=[];q('.sheet input').addEventListener('change',()=>order.push('저장'));q('.sheet').addEventListener('click',()=>order.push('누름'));focused.length=0")
        await p.locator('.sheet').get_by_text('어둡게', exact=True).tap()
        assert await p.evaluate("order.join()==='저장,누름' && document.activeElement===document.body && !focused.length && sent('pref').length===3"), await p.evaluate('[order,focused]')
        # 자판을 쓰기 시작하면 다시 초점이 따라다닌다.
        await p.keyboard.press('Escape')
        await p.locator('.tools .library').focus()
        await p.keyboard.press('Enter')
        # 자판으로 연 보관함에서는 바로 검색한다. 손가락으로 열 때만 위에서처럼 자판을 띄우지 않는다.
        assert await p.evaluate("q('.sheet-header input[type=search]')===document.activeElement")
        await p.keyboard.press('Tab')
        assert await p.evaluate("q('.sheet-header .tool')===document.activeElement")
        await p.keyboard.press('Escape')
        assert await p.evaluate("q('.tools .library')===document.activeElement")
        # 손가락 다음에 화면 읽기 프로그램을 켜면, 그 누름은 마우스로 오고 초점도 함께 온다.
        await open_drawer(p)
        await p.locator('.metrics').tap()
        await p.locator('.sheet-header .tool').tap()
        await p.locator('.drawer-close').tap()
        await p.locator('.drawer').wait_for(state='hidden')
        await p.wait_for_timeout(300)
        await p.evaluate("patch({meta:{...s.meta,explore:true}})")
        await p.locator('.tools .settings').click()
        assert await p.evaluate("q('.sheet').contains(document.activeElement) && document.activeElement.matches('button')")
        # 손가락으로 고치다가 자판으로 바꿔도 초점은 열린 창 안에서 돈다. 어디로 가도 창을 벗어나지 않는다.
        await p.keyboard.press('Escape')
        await p.evaluate("""()=>{
          window.ends=box=>{const all=[...q(box).querySelectorAll('button:not(:disabled),input,select')].filter(e=>e.getClientRects().length); return [all[0],all.at(-1)]};
          patch({meta:s.meta,edit:{...s.edit,active:true,actions}});
        }""")
        await p.locator('.cap').first.tap()
        await p.locator('.sheet[data-page=edit]').wait_for()
        for opener in ('동작 찾기', '기호'):
            for key, end in (('Shift+Tab', 1), ('Tab', 0)):
                await p.locator('.key-options input').first.tap()
                await p.locator('.key-options button', has_text=opener).first.tap()
                assert await p.evaluate("q('.sheet-body .previous').getClientRects().length>0 && !document.activeElement.matches('input')")
                await p.keyboard.press(key)
                assert await p.evaluate("i=>document.activeElement===ends('.sheet')[i]", end), (opener, key, await p.evaluate("document.activeElement.outerHTML.slice(0,90)"))
                await p.keyboard.press('Escape')
                assert await p.evaluate("q('.sheet').dataset.page==='edit' && !q('.sheet-body .previous')?.getClientRects().length")
        await p.keyboard.press('Escape')
        for key, end in (('Shift+Tab', 1), ('Tab', 0)):
            await p.evaluate("patch({edit:s.edit,setup:{...s.setup,pairing:{...s.setup.pairing,step:'choose'}}})")
            await p.locator('.sheet .primary').first.tap()
            await p.evaluate("patch({setup:{...s.setup,pairing:{...s.setup.pairing,step:'scanning'}}})")
            await p.locator('.scanner').wait_for()
            await p.keyboard.press(key)
            assert await p.evaluate("i=>document.activeElement===ends('.scanner')[i]", end), key
        await p.close()
        print('손가락 초점 회귀 · 키·도구·목록·확인 줄에 초점 없음, 판이 자라나는 자리, 이름 저장이 먼저, 자판과 화면 읽기 프로그램에는 초점 유지, 자판으로 바꿔도 창 안에서 돌기 통과')

    async def steady_touch():
        p = await fresh()
        touch, middle = await fingers(p)
        async def roll(selector, *moves, wait=0):
            x, y, *_ = await middle(selector)
            await touch('Start', (x, y))
            held = await p.evaluate("s=>q(s).dataset.touch", selector)
            for dx, dy in moves: await touch('Move', (x + dx, y + dy))
            if wait: await p.wait_for_timeout(wait)
            await touch('End')
            assert await p.evaluate("!q('[data-touch]')"), selector
            return held
        # 단추 안에서 구르거나 테두리를 조금 넘은 손가락은 한 번 누른 것이다.
        await open_drawer(p)
        mic, count = 'button.mic', "sent('mic').length"
        for moves in ([], [(18, 6)], [(-20, 14), (-30, 4)], [(9, -12), (28, -18)]):
            n = await p.evaluate(count)
            assert await roll(mic, *moves) == '', '닿자마자 눌린 모습'
            assert await p.evaluate(count) == n + 1, moves
        # 나갔다가 돌아온 손가락, 옆으로 민 손가락, 오래 얹힌 손바닥은 누름이 아니다.
        n = await p.evaluate(count)
        await roll(mic, (0, 90), (0, 0))
        await roll(mic, (0, 90))
        await roll(mic, wait=1650)
        assert await p.evaluate(count) == n
        await close_drawer(p)
        for tool, reached in (('.tools .settings', 'settings'), ('.tools .library', 'library')):
            await roll(tool, (16, 10), (24, 16))
            assert await p.evaluate("q('.sheet').dataset.page") == reached and await p.evaluate("!q('.sheet').hidden")
        await roll('.sheet-header button', (-14, 12))
        assert await p.evaluate("q('.sheet').hidden")
        # 쪽 단추에서 굴린 손가락은 한 쪽, 거기서 옆으로 민 손가락도 한 쪽만 넘긴다.
        await p.evaluate("patch({deck:{...s.deck,pages:3,page:0}})")
        await roll('.pages button', (20, 4))
        assert await p.evaluate("sent('page').length") == 1
        await roll('.pages button', (-30, 0), (-70, 0), (-95, 0))
        assert await p.evaluate("sent('page').length") == 2
        # 두 손가락은 저마다 누른다.
        await open_drawer(p)
        ax, ay, *_ = await middle(mic); bx, by, *_ = await middle('button.mute')
        n = await p.evaluate(count)
        await touch('Start', (ax, ay), (bx, by))
        assert await p.evaluate("qa('[data-touch]').length") == 2
        await touch('End')
        assert await p.evaluate(count) == n + 1 and await p.evaluate("sent('mute').length===1 && !q('.drawer').hidden")
        # 누르는 동안 잠기거나 갈아 끼워진 단추는 실행하지 않는다.
        x, y, *_ = await middle(mic)
        n = await p.evaluate(count)
        await touch('Start', (x, y))
        await p.evaluate("s=>{window.kept=q(s); kept.disabled=true}", mic)
        await touch('End')
        await p.evaluate('kept.disabled=false')
        await touch('Start', (x, y))
        await p.evaluate("(()=>{const old=kept, fresh=old.cloneNode(true); fresh.onclick=()=>events.push({t:'wrong'}); old.replaceWith(fresh); window.back=()=>fresh.replaceWith(old)})()")
        await touch('End')
        await p.wait_for_timeout(60)
        assert await p.evaluate(count) == n and await p.evaluate("!sent('wrong').length")
        await p.evaluate('back()')
        # 화면 읽기 프로그램이 켜져 있으면 손대지 않는다.
        await p.evaluate("patch({meta:{...s.meta,explore:true}})")
        await touch('Start', (x, y))
        assert await p.evaluate("!q('[data-touch]')")
        await touch('End')
        assert await p.evaluate(count) == n
        await p.evaluate("patch({meta:s.meta})")
        await p.close()
        print('손가락 회귀 · 구르며 누르기, 나갔다 돌아온 손가락, 밀기, 손바닥, 두 손가락, 잠기거나 바뀐 단추, 화면 읽기 통과')

    async def lists():
        # 위아래로 흐르는 목록에서도 누름은 화면이 판정한다. 브라우저는 앞의 손짓이 무엇인가를 민 것이면 0.2초쯤 뒤까지의 누름을 버린다.
        p = await fresh(); touch, middle = await fingers(p)
        await p.evaluate("addEventListener('click',e=>{if(e.isTrusted&&e.pointerType==='touch')(window.native??=[]).push(e.target.textContent)},true)")
        await p.locator('.tools .settings').tap(); await p.wait_for_timeout(400)
        assert await p.evaluate("q('.sheet-body').scrollHeight>q('.sheet-body').clientHeight+100")
        seat = lambda: p.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(q('.sheet-body').scrollTop))))")
        at = lambda text: p.evaluate("t=>{const r=qa('.sheet-body button').find(b=>b.textContent===t).getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]}", text)
        said = lambda: p.evaluate("sent('pref').map(e=>e.value)")
        held = lambda: p.evaluate("qa('[data-touch]').map(b=>b.textContent)")
        async def swipe(x, y, dx, dy, *others):
            await touch('Start', (x, y, 14, 0), *others)
            for i in range(1, 5): await touch('Move', (x + dx * i / 4, y + dy * i / 4, 14, 0), *others); await p.wait_for_timeout(12)
        # 판의 닫기 단추에서 밀어 내렸다. 흐른 것은 없다. 뒤이은 누름은 목록에서도 듣는다.
        cx, cy, *_ = await middle('.sheet:not([hidden]) .tool'); dark, light = await at('어둡게'), await at('밝게')
        for wait in (20, 80, 160):
            n = len(await said())
            await swipe(cx, cy, -20, 120); await touch('End'); await p.wait_for_timeout(wait)
            await touch('Start', dark); await p.wait_for_timeout(30); await touch('End'); await p.wait_for_timeout(30)
            assert await said() == [*(await said())[:n], 'dark'], ('민 다음의 누름', wait)
        # 0.7초 머물러도, 옆으로 조금 굴러도 누름이다. 1.5초 넘게 얹혀 있던 손은 아니다. 눌린 모습은 밀려는 손이 아닌 것이 보인 다음에 나온다.
        n = len(await said()); await p.wait_for_timeout(120)
        await touch('Start', light); early = await held(); await p.wait_for_timeout(140); assert early == [] and await held() == ['밝게'], '목록의 눌린 모습'
        await touch('Move', (light[0] + 9, light[1] + 3)); await p.wait_for_timeout(560); await touch('End')
        assert len(await said()) == n + 1 and await held() == []
        await touch('Start', light); await p.wait_for_timeout(1560); await touch('End'); assert len(await said()) == n + 1, '얹혀 있던 손'
        # 빨리 뗀 누름은 뗀 뒤에 잠깐 눌린 모습이 된다.
        await touch('Start', dark); await touch('End'); assert await held() == ['어둡게'] and len(await said()) == n + 2
        await p.wait_for_timeout(140); assert await held() == []
        # 세로로 민 손가락은 목록이 끝에 닿아 흐르지 않았어도, 단추 안에서 떼어도 누름이 아니다.
        tall = await p.evaluate("(()=>{const b=qa('.sheet-body button').map(b=>b.getBoundingClientRect()).find(r=>r.height>=48);return [b.x+b.width/2,b.y+b.height/2]})()")
        n = await p.evaluate('events.length')
        await touch('Start', (tall[0], tall[1] - 8)); await touch('Move', (tall[0], tall[1])); await touch('Move', (tall[0], tall[1] + 8)); await touch('End')
        assert await seat() == 0 and await p.evaluate('n=>events.slice(n).every(e=>e.t==="feel")', n), '끝에서 민 손'
        # 다른 손가락이 목록에 가만히 얹혀 있어도 듣는다.
        bare = await p.evaluate("(()=>{const b=q('.sheet-body').getBoundingClientRect();for(let y=b.bottom-30;y>b.top;y-=6)for(let x=b.left+30;x<b.right-30;x+=20)if([[0,0],[-20,0],[20,0],[0,-20],[0,20]].every(([i,j])=>!document.elementFromPoint(x+i,y+j)?.closest('button,input,select,label')))return [x,y]})()")
        n = len(await said()); finger = (*bare, 14, 0)
        await touch('Start', finger); await touch('Start', finger, (*light, 14, 1)); await p.wait_for_timeout(30); await touch('End', (*light, 14, 1)); await touch('End')
        assert (await said())[n:] == ['light'], '두 손'
        # 구른 손끝에 목록이 조금 따라왔다. 흐른 것이 아니므로 뒤이은 누름도 듣는다. 때를 적어 보내 PC가 바빠도 0.05초 사이다. 손 하나는 얹혀 있다.
        await p.evaluate("addEventListener('scroll',e=>{window.rolled=(performance.timeOrigin+e.timeStamp)/1000},true)"); dark = await at('어둡게')
        n = len(await said()); await touch('Start', finger); await touch('Start', finger, (*dark, 14, 1)); await touch('Move', finger, (dark[0], dark[1] - 11, 14, 1)); assert 2 < await seat() < 5, await seat()
        soon = await p.evaluate('rolled') + .02; await touch('End', (dark[0], dark[1] - 11, 14, 1), at=soon); await touch('Start', finger, (light[0], light[1] - 3, 14, 1), at=soon + .03); await touch('End', (light[0], light[1] - 3, 14, 1), at=soon + .06); await touch('End')
        assert (await said())[n:] == ['dark', 'light'], '구른 누름 다음의 누름'
        await p.evaluate("q('.sheet-body').scrollTop=0"); await p.wait_for_timeout(200)
        # 비스듬히 굴렀지만 목록은 따라오지 않았고 손가락은 아직 그 단추 위다.
        n = len(await said()); await touch('Start', (dark[0] - 9, dark[1] - 7)); await touch('Move', (dark[0] + 9, dark[1] + 7)); await touch('End')
        assert (await said())[n:] == ['dark'] and await seat() == 0, '비스듬히 구른 누름'
        # 화면이 바빠 닿았다는 소식이 늦게 왔다. 얹혀 있던 때는 적힌 시각으로 센다.
        await p.wait_for_timeout(1700); now = time.time(); await touch('Start', light, at=now - 1.6); await touch('End', at=now); assert len(await said()) == n + 1, '늦게 전해진 얹힌 손'
        # 두 손가락이 끝에서 함께 밀었다. 목록을 맡은 것은 한 손가락이지만 다른 손가락도 밀려던 것이다.
        n = await p.evaluate('events.length'); quiet = lambda: p.evaluate('n=>events.slice(n).every(e=>e.t==="feel")', n); other = tall[0], tall[1] - 12
        await touch('Start', finger); await touch('Start', finger, (*other, 14, 1))
        for i in (1, 2): await touch('Move', (bare[0], bare[1] + 12 * i, 14, 0), (*other, 14, 1))
        for i in (1, 2, 3): await touch('Move', (bare[0], bare[1] + 24, 14, 0), (other[0], other[1] + 8 * i, 14, 1))
        await touch('End', (other[0], other[1] + 24, 14, 1)); await touch('End'); assert await seat() == 0 and await quiet(), '함께 민 두 번째 손'
        # 단추에 댄 채 가만히 있는 손가락 밑에서 목록이 흘러갔다. 그 단추를 누른 것이 아니다.
        other = tall[0], tall[1] - 10; await touch('Start', finger); await touch('Start', finger, (*other, 14, 1))
        for i in range(1, 5): await touch('Move', (bare[0], bare[1] - 7 * i, 14, 0), (*other, 14, 1)); await p.wait_for_timeout(12)
        assert abs(await seat() - 20) < 1.5; await p.wait_for_timeout(120); await touch('End', (*other, 14, 1)); await touch('End'); assert await quiet(), '손가락 밑에서 흘러간 단추'
        await p.evaluate("q('.sheet-body').scrollTop=0"); await p.wait_for_timeout(200)
        # 내용만 새로 그려졌다. 흐른 것이 아니므로 곧바로 누를 수 있다.
        await p.evaluate("q('.sheet-body').scrollTop=60"); await p.wait_for_timeout(200)
        n = len(await said()); dark = await at('어둡게')
        await p.evaluate("patch({prefs:{...s.prefs,haptics:!s.prefs.haptics}})"); await touch('Start', dark); await p.wait_for_timeout(20); await touch('End')
        assert (await said())[n:] == ['dark'] and await seat() == 60, '새로 그린 목록'
        # 흐르는 목록에 댄 손가락은 목록을 멈출 뿐이다. 멈춘 다음에는 누름이다.
        await p.evaluate("q('.sheet-body').scrollTop=0"); await p.wait_for_timeout(200)
        await touch.flick(bare[0], 560, 0, -100, every=22)       # 끝까지 가지 않고 1초 가까이 흐르는 빠르기
        x, y = await p.evaluate("(()=>{const b=q('.sheet-body').getBoundingClientRect();const r=qa('.sheet-body button').map(b=>b.getBoundingClientRect()).find(r=>r.top>b.top+30&&r.bottom<b.bottom-60);return [r.x+r.width/2,r.y+r.height/2]})()")
        n = await p.evaluate('events.length'); places = [await seat() for _ in range(2)]; assert places[1] > places[0] > 40, ('목록이 흐르고 있지 않다', places)
        await touch('Start', (x, y)); await touch('End'); assert await p.evaluate('n=>events.slice(n).every(e=>e.t==="feel")', n), '흐르는 목록을 멈춘 손'
        await p.wait_for_timeout(500); rest = await seat(); await p.wait_for_timeout(200); assert await seat() == rest, '목록이 멎지 않는다'
        # 다 멎어 가던 목록도 그렇다. 한 프레임에 몇 px씩이어도 이어서 흐른 거리로 본다.
        await p.evaluate("q('.sheet-body').scrollTop=0"); await p.wait_for_timeout(200); n = len(await said())
        last = await p.evaluate("""new Promise(done=>{let n=0;(function step(){if(n++<12)q('.sheet-body').scrollTop+=5;else return done((performance.timeOrigin+performance.now())/1000);requestAnimationFrame(step)})()})""")
        dark = await at('어둡게'); await touch('Start', dark, at=last + .01); await touch('End', at=last + .04); assert await seat() == 60 and len(await said()) == n, '천천히 흐르던 목록을 멈춘 손'
        await p.wait_for_timeout(120); await touch('Start', dark); await touch('End'); assert len(await said()) == n + 1, '멈춘 다음의 누름'
        # 한 손가락이 목록을 미는 동안에도 머리띠의 단추가 듣고, 판은 그 단추에서 자라난다.
        hx, hy, *_ = await middle('.tools .history')
        await swipe(400, 300, 0, 120, ); await touch('Start', (400, 420, 14, 0), (hx, hy, 14, 1)); await p.wait_for_timeout(30); await touch('End', (hx, hy, 14, 1)); await touch('End')
        assert await p.evaluate("q('section.sheet').dataset.page") == 'history'
        await p.wait_for_timeout(400); await p.keyboard.press('Escape')
        assert not await p.evaluate("window.native?.length"), '브라우저의 click이 함께 왔다'
        await p.close()
        print('목록의 손가락 회귀 · 민 다음의 누름, 머문 누름과 구른 누름, 눌린 모습, 끝에서 밀기, 두 손, 새로 그린 목록, 흐르는 목록 멈추기, 미는 동안의 다른 단추 통과')

    async def flips():
        # 켜고 끄는 단추는 누를 때마다 할 일이 뒤집힌다. 지나간 뜻으로 누른 것과 놀라서 한 번 더 두드린 것은 실행하지 않는다.
        # 화면이 다시 그려져 막 나타난 단추도 그렇다. 앞의 화면에서부터 두드리던 손이 마이크를 도로 켜지 않는다.
        p = await browser.new_page(has_touch=True, viewport=dict(width=1280, height=800))
        await p.add_init_script(BRIDGE); await p.goto(base + '/deck/index.html')
        touch, _ = await fingers(p)
        await p.emulate_media(reduced_motion='reduce')
        x, y, drawn = await p.evaluate("s=>{patch(s);q('.drawer-toggle').click();const r=q('button.mic').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2,(performance.timeOrigin+performance.now())/1000]}", mock['s'])
        for times, late in ((0, .1), (1, .4)):        # 첫 그림이 오래 걸리는 바쁜 PC에서도 같은 때에 닿도록 때를 적어 보낸다
            await p.wait_for_timeout(max(0, (drawn + late - time.time()) * 1000)); await touch('Start', (x, y), at=drawn + late); await touch('End', at=drawn + late + .02)
            assert await p.evaluate("sent('mic').length") == times, ('막 나타난 마이크', times)
        await p.close()
        p = await fresh()
        await open_drawer(p)
        touch, middle = await fingers(p)
        await p.evaluate("""()=>{
          const {target}=s.route, audio=x=>patch({audio:{...s.audio,...x}});
          window.turns={
            mic:on=>audio({mics:s.audio.mics.map(m=>m.hostId===target?{...m,live:on}:m)}),
            mute:on=>audio({output:{...s.audio.output,muted:on}}),
            other:name=>audio(name==='mic'?{mics:s.audio.mics.map(m=>m.hostId===target?{...m,token:m.token+'+'}:m)}:{token:s.audio.token+'+'}),
            level:(name,on)=>audio({mics:s.audio.mics.map(m=>({...m,live:m.hostId!==target?!m.live:name==='mic'?on:m.live})),
              output:{...s.audio.output,volume:7,muted:name==='mute'?on:s.audio.output.muted}})};
        }""")
        for name, value in (('mic', 'live'), ('mute', 'on')):
            sent = lambda: p.evaluate("([n,v])=>[sent(n).length,sent(n).at(-1)?.[v]]", [name, value])
            answer = lambda on: p.evaluate("([n,on])=>turns[n](on)", [name, on])
            x, y, *_ = await middle('button.' + name)
            async def tap():
                await touch('Start', (x, y)); await touch('End')
            async def ready(on):
                await answer(on); await p.wait_for_timeout(320)
            # 누르는 사이에 다른 곳에서 먼저 껐다. 떼어도 도로 켜지 않는다.
            await ready(True); n = (await sent())[0]
            await touch('Start', (x, y)); assert await p.evaluate("!!q('[data-touch]')")
            await answer(False); assert await p.evaluate("!q('[data-touch]')"), '거둔 누름이 눌린 모습이다'
            await touch('End'); assert (await sent())[0] == n, name
            await ready(True); await p.mouse.move(x, y); await p.mouse.down(); await answer(False); await p.mouse.up(); assert (await sent())[0] == n, name
            # 뒤집힌 지 한참 뒤에 떼어도 그렇다. 누르기 시작한 때의 뜻으로 누른 것이다.
            await ready(True); await p.mouse.down(); await answer(False); await p.wait_for_timeout(330); await p.mouse.up(); assert (await sent())[0] == n, name + ' 오래 누른 마우스'
            # 누르는 사이에 소리 장치가 바뀌었다. 보던 것이 아닌 장치를 끄지 않는다.
            await ready(True); await touch('Start', (x, y)); await p.evaluate("n=>turns.other(n)", name); await touch('End'); assert (await sent())[0] == n, name
            await ready(True); await p.mouse.move(x, y); await p.mouse.down(); await p.evaluate("n=>turns.other(n)", name); await p.mouse.up(); assert (await sent())[0] == n, name
            # 두 번 두드렸다. 답이 늦으면 둘 다 같은 부탁이고, 그사이에 왔으면 둘째는 받지 않는다. 알아볼 만큼 지나면 다시 받는다.
            await ready(True); await tap(); await tap(); assert await sent() == [n + 2, False], name
            await answer(False); await tap(); await p.mouse.click(x, y); assert (await sent())[0] == n + 2, name + ' 두 번 두드리기'
            await p.wait_for_timeout(320); await tap(); assert await sent() == [n + 3, True], name
            # 다른 컴퓨터의 마이크나 음량이 바뀐 것은 이 단추와 상관없다. 화면 읽기 프로그램과 자판의 누름은 늘 지금의 뜻이다.
            await ready(True); await touch('Start', (x, y)); await p.evaluate("n=>turns.level(n,true)", name); await touch('End'); assert (await sent())[0] == n + 4, name
            await answer(False); await p.locator('button.' + name).press('Enter'); assert await sent() == [n + 5, True], name
        # 컴퓨터가 막 바뀐 직후의 캡처도 새 화면을 보고 누른 것이 아니다.
        x, y, *_ = await middle('button.capture')
        await p.evaluate("patch({route:{...s.route,target:s.hosts.find(h=>h.id!==s.route.target).id}})")
        await touch('Start', (x, y)); await touch('End'); assert await p.evaluate("sent('capture').length") == 0
        assert await p.locator('.drawer').is_hidden()
        await p.wait_for_timeout(320)
        await open_drawer(p)
        await p.wait_for_timeout(320); await touch('Start', (x, y)); await touch('End'); assert await p.evaluate("sent('capture').length") == 1
        await p.close()
        print('뒤집히는 단추 회귀 · 누르는 사이에 바뀐 마이크와 음소거, 두 번 두드리기, 상관없는 변화, 자판, 막 바뀐 컴퓨터 통과')

    async def pens():
        # 펜은 손가락처럼 한 번에 하나만 실행한다. 옆 단추는 아무것도 누르지 않는다. 손가락, 마우스와 번갈아 써도 서로의 누름을 건드리지 않는다.
        p = await fresh(); touch, middle = await fingers(p); cdp = await p.context.new_cdp_session(p)
        async def pen(kind, x, y, button='left', who='pen'):
            await cdp.send('Input.dispatchMouseEvent', dict(type='mouse' + kind, x=x, y=y, button=button, buttons=dict(left=1, right=2)[button] if kind == 'Pressed' else 0, clickCount=1, pointerType=who))
        async def tap(where, button='left', hold=40):
            x, y, *_ = await middle(where); await pen('Pressed', x, y, button); await p.wait_for_timeout(hold); await pen('Released', x, y, button); await p.wait_for_timeout(300)
            return await p.evaluate("events.splice(0).filter(e=>e.t!=='feel').map(e=>[e.t,e.cell??'',e.gesture??''].join(' ').trim()).join()")
        await p.evaluate("addEventListener('pointerdown',e=>(window.kinds??=[]).push(e.pointerType),true)"); await p.evaluate('events.length=0')
        for where, button, hold, does in (('[data-cell="1"]', 'left', 40, 'press 1 tap'), ('[data-cell="1"]', 'right', 40, ''), ('[data-cell="8"]', 'left', 640, 'press 8 hold'), ('[data-cell="12"]', 'left', 640, 'press 12 hold'),
                                          ('.mute', 'left', 40, 'mute'), ('.mute', 'right', 40, '')):
            if where == '.mute' and button == 'left': await tap('.drawer-toggle'); await p.locator('.rail:not([inert])').wait_for()
            assert await tap(where, button, hold) == does, (where, button, hold, does)
        await tap('.drawer-close'); await p.locator('.drawer').wait_for(state='hidden'); await p.wait_for_timeout(310)
        await tap('.tools .settings'); assert await p.evaluate("q('section.sheet').dataset.page") == 'settings'; await tap('.tools .settings'); await p.locator('.sheet').wait_for(state='hidden'); await p.wait_for_timeout(300)
        assert await p.evaluate("kinds.every(k=>k==='pen')")
        # 펜을 뗀 바로 그 자리에 손가락이 닿았다. 옛 펜과 짝짓지 않으므로 손가락이 커지면 손바닥으로 본다.
        await tap('.drawer-toggle'); await p.locator('.rail:not([inert])').wait_for()
        x, y, *_ = await middle('.capture')
        for _ in range(3): await touch('Start', (947, 40, 14)); await touch('End')       # 이 기기의 손가락 크기를 배운다
        await tap('.capture'); await touch('Start', (x, y, 14)); await touch('Move', (x + 2, y, 90)); await touch('End'); assert await p.evaluate("sent('capture').length") == 0, '펜 다음에 닿은 손바닥'
        # 마우스로 음소거를 누르고 있는 동안 소리가 뒤집혔고, 다른 손가락이 가려진 키를 눌렀다. 마우스의 누름은 여전히 뒤집히기 전의 것이다.
        x, y, *_ = await middle('.mute'); await p.wait_for_timeout(300); await pen('Pressed', x, y, who='mouse'); await p.evaluate("patch({audio:{...s.audio,output:{...s.audio.output,muted:!s.audio.output.muted}}})"); await p.wait_for_timeout(330)
        x2, y2, *_ = await middle('[data-cell="3"]'); await touch('Start', (x2, y2)); await touch('End'); await pen('Released', x, y, who='mouse'); await p.wait_for_timeout(60)
        assert await p.evaluate("events.filter(e=>e.t!=='feel').map(e=>e.t+(e.cell??'')).join()") == '', '뒤집히기 전에 누른 마우스'
        await p.close()
        print('펜 회귀 · 누름, 옆 단추, 길게 누르기, 도구 단추, 펜 다음의 손바닥, 마우스와 손가락 함께 통과')

    async def gaps():
        # 어느 단추를 눌렀는지는 닿는 순간에 정해진다. 브라우저는 뗀 자리에서 그때의 화면으로 가까운 단추를 고르므로 옆 단추나 막 온 단추가 눌릴 수 있다.
        p = await fresh()
        touch, middle = await fingers(p)
        count = lambda name: p.evaluate("t=>sent(t).length", name)
        box = lambda s: p.evaluate("s=>{const r=q(s).getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]}", s)
        held = lambda: p.evaluate("qa('[data-touch]').map(b=>b.className)")
        async def tap(x, y, size=9, *, at=None):
            await touch('Start', (x, y, size), at=at)
            look = await held()
            await touch('End', at=None if at is None else at + .04)
            await p.wait_for_timeout(110)
            return look
        # 마이크와 캡처 사이의 틈은 가까운 쪽 단추의 자리다. 닿자마자 눌린 모습이 되고 한 번 실행한다.
        await open_drawer(p)
        l, _, r, b = await box('button.mic'); x, low = (l + r) / 2, (await box('button.capture'))[1]
        assert low - b > 8, '두 단추 사이에 틈이 없다'
        for y, name in ((b + 3, 'mic'), (low - 3, 'capture')):
            n = await count(name)
            assert await tap(x, y) == [name] and await count(name) == n + 1, name
        # 막 뒤집힌 단추를 틈으로 두드려도 도로 뒤집지 않는다. 알아볼 만큼 지나면 받는다.
        n = await count('mic')
        changed = await p.evaluate("""()=>{
          patch({audio:{...s.audio,mics:s.audio.mics.map(m=>m.hostId===s.route.target?{...m,live:!m.live}:m)}});
          return (performance.timeOrigin+performance.now())/1000;
        }""")
        # 280ms 경계 양쪽의 짧은 터치다. 시험 프로세스가 밀려도 실제로 닿고 뗀 시각은 바뀌지 않는다.
        for after, expected, total in ((.1, [], n), (.4, ['mic'], n + 1)):
            at = changed + after
            await p.wait_for_timeout(max(0, (at + .04 - time.time()) * 1000))
            look = await tap(x, b + 3, at=at)
            assert (look, await count('mic')) == (expected, total), (after, look, n, await p.evaluate("sent('mic')"))
        # 상관없는 소식이 막 왔어도 틈은 그대로 듣는다.
        await p.evaluate("patch({monitor:s.monitor,jobs:s.jobs,log:s.log})"); assert await tap(x, b + 3) == ['mic'] and await count('mic') == n + 2, '소식이 온 직후의 틈'
        # 단추에서 12px 넘게 떨어지면 아무것도 누르지 않는다. 브라우저는 굵은 손가락의 과녁을 거기서도 단추로 옮긴다.
        await p.evaluate("window.addEventListener('pointerdown',e=>{window.target=e.target.className},true)")
        # 마우스를 함께 쓰는 화면에서는 브라우저가 손가락에서 만든 click도 거기로 온다.
        # 왼쪽 가장자리 밖에서 굵은 손가락을 캡처로 보정해도 어두운 막만 닫아야 한다.
        left, high, _, low = await box('button.capture')
        n = await count('capture')
        await tap(left - 16, (high + low) / 2, 28)
        await p.locator('.drawer').wait_for(state='hidden')
        assert await count('capture') == n and await p.evaluate("!sent('press').length")
        await p.wait_for_timeout(300)
        await open_drawer(p)
        # 음량 막대의 아래 끝에 닿은 굵은 손가락을 브라우저는 마이크에 준다. 가운데가 막대 안이면 막대를 잡은 것이다.
        _, _, _, low = await box('.fader')
        n, m = await count('volume'), await count('mic')
        await touch('Start', (x, low - 2, 20)); assert await held() == [] and await p.evaluate("q('.fader').matches('.dragging')"), '막대의 끝'
        assert await p.evaluate('target') == 'mic', '브라우저가 옮긴 과녁을 재현하지 못했다'
        for step in (30, 60, 90): await touch('Move', (x + step, low - 2, 20))
        await touch('End')
        assert await count('volume') > n and await p.evaluate("sent('volume').at(-1).final") and await count('mic') == m
        await close_drawer(p)
        # 머리띠의 빈 자리도 그렇다. 곁에 뜬 알림의 닫기 단추에 준 접촉으로도 쪽을 넘긴다.
        await p.evaluate("patch({deck:{...s.deck,pages:3,page:1},notice:{id:'n',tone:'info',text:{ko:'알림',en:'Notice'}}})"); await p.wait_for_timeout(60)
        _, top, right, low = await box('.notice button'); x, y = right + 2, (top + low) / 2
        await touch('Start', (x, y, 14)); assert await p.evaluate("([x,y])=>target.startsWith('tool') && q('.app-header').contains(document.elementFromPoint(x,y))", [x, y]), '브라우저가 옮긴 과녁을 재현하지 못했다'
        for step in (30, 60, 90): await touch('Move', (x - step, y, 14))
        await touch('End'); assert await p.evaluate("sent('page').map(e=>e.page).join()") == '2', '알림 곁의 머리띠에서 민 손'
        await p.evaluate("patch({deck:s.deck,notice:null})"); await p.wait_for_timeout(60)
        # 알림의 단추도 여느 단추처럼 곁까지 받는다. 글을 짚은 손은 아무것도 하지 않는다.
        await p.evaluate("patch({notice:{id:'undo',action:{id:'u',label:{ko:'되돌리기',en:'Undo'}},tone:'info',text:{ko:'등록한 앱을 뺐습니다',en:'Removed'},ttlMs:0}})"); await p.wait_for_timeout(300)
        left, top, _, low = await box('.notice .solid'); tl, tt, _, tb = await box('.notice .grow'); said = lambda: p.evaluate("[sent('notice.action').length,sent('notice.close').length].join()")
        assert await tap((tl + left) / 2 - 20, (tt + tb) / 2) == [] and await said() == '0,0', '알림의 글'
        assert await tap((left + 20), top - 5) != [] and await said() == '1,0', '알림의 단추 곁'
        await p.evaluate("patch({notice:null})"); await p.wait_for_timeout(60)
        # 넓어진 마지막 열과 가장자리 손잡이의 경계에서는 공통 명령이 새어 나가지 않는다.
        events = await p.evaluate("events.length")
        l, t, r, b = await box('[data-cell="8"]')
        assert r <= (await box('.drawer-edge'))[0] + 1
        await tap(r + 3, (t+b)/2)
        assert await p.evaluate("n=>q('.drawer').hidden && events.slice(n).every(e=>!['press','mic','mute','volume','capture'].includes(e.t))", events)
        # 위아래로 흐르는 판에서도 구른 손가락은 닿았던 단추를 누른다.
        await p.locator('.tools .settings').tap()
        await p.wait_for_timeout(400)
        assert await p.evaluate("q('.sheet-body').scrollHeight>q('.sheet-body').clientHeight+1")
        await p.evaluate("""()=>{const [light,dark]=['밝게','어둡게'].map(t=>qa('.sheet-body button').find(b=>b.textContent===t));
          window.pair={light:light.getBoundingClientRect(),dark:dark.getBoundingClientRect()}; q('.sheet-body').scrollTop=0}""")
        lr, dl, y = await p.evaluate("[pair.light.right,pair.dark.left,(pair.dark.top+pair.dark.bottom)/2]")
        assert 0 < dl - lr < 10
        async def roll(start, end):
            n = await count('pref')
            await touch('Start', (start, y)); await touch('Move', ((start + end) / 2, y)); await touch('Move', (end, y)); await touch('End')
            await p.wait_for_timeout(60)
            return await p.evaluate("n=>sent('pref').slice(n).map(e=>e.value)", n)
        assert await roll(dl + 2, lr - 1) == ['dark'], '옆 단추로 굴렀다'
        assert await roll(lr - 2, dl + 1) == ['light'], '옆 단추로 굴렀다'
        assert await roll(dl - 2, dl - 2) == ['dark'] and await roll(lr + 2, lr + 2) == ['light'], '목록의 틈'
        # 두 줄 사이에서는 가까운 줄의 단추다. 가는 손가락에 브라우저는 아무것도 고르지 않고, 굵은 손가락에는 먼 쪽을 고르기도 한다.
        cx, up, down = await p.evaluate("""()=>{const [a,b]=['115%','안 함'].map(t=>qa('.sheet-body button').find(b=>b.textContent===t).getBoundingClientRect());
          return [(Math.max(a.left,b.left)+Math.min(a.right,b.right))/2,a.bottom,b.top]}""")
        assert down - up > 14
        for size in (1, 8):
            n = await count('pref'); await tap(cx, up + (down - up) / 2 - 1, size)
            assert await p.evaluate("n=>sent('pref').slice(n).map(e=>[e.key,e.value])", n) == [['textScale', 1.15]], size
        # 단추에서 눌러 빈 곳으로 조금 굴렀다. 브라우저는 버리지만 12px까지는 누른 것이다. 더 가면 아니다.
        for far, runs in ((8, 1), (14, 0)):
            n = await count('pref')
            await touch('Start', (cx, up - 3)); await touch('Move', (cx, up + far / 2)); await touch('Move', (cx, up + far)); await touch('End'); await p.wait_for_timeout(60)
            assert await count('pref') == n + runs, far
        # 누르는 사이에 판이 바뀌어 그 자리에 다른 단추가 왔다. 닿았던 단추도 새 단추도 일하지 않는다.
        n = await count('pref')
        await touch('Start', (dl + 20, y))
        await p.evaluate("""()=>{const old=qa('.sheet-body button').find(b=>b.textContent==='어둡게'), fresh=old.cloneNode(true);
          fresh.onclick=()=>events.push({t:'wrong'}); old.replaceWith(fresh); window.back=()=>fresh.replaceWith(old)}""")
        await touch('End'); await p.wait_for_timeout(60)
        assert await count('pref') == n and not await count('wrong'), '갈아 끼운 단추'
        await p.evaluate('back()')
        # 누르는 사이에 다른 창이 판을 덮었다. 덮인 단추는 일하지 않는다.
        await touch('Start', (dl - 2, y)); await p.evaluate("q('.sheet').inert=true"); await touch('End'); await p.wait_for_timeout(60)
        assert await count('pref') == n, '덮인 단추'
        await p.evaluate("q('.sheet').inert=false")
        await tap(dl + 20, y); assert await count('pref') == n + 1
        # 흐르는 목록에 잘린 단추는 보이는 데까지가 그 단추다. 머리글을 짚은 손이 그 밑으로 들어간 단추를 누르지 않고, 곁의 '닫기'를 빼앗기지도 않는다.
        peek = """i=>{const b=qa('.sheet-body button')[i],v=q('.sheet-body'),roof=v.getBoundingClientRect().top,h=b.offsetHeight/2;v.scrollTop+=b.getBoundingClientRect().top+h-roof-3;const r=b.getBoundingClientRect();return [(r.left+r.right)/2,roof,h,r.top+h-roof]}"""
        x, roof, h, seen = await p.evaluate(peek, await p.evaluate("qa('.sheet-body button').findIndex(b=>b.textContent==='130%')")); assert h > 20 and abs(seen - 3) < 1.5, (h, seen); await p.wait_for_timeout(200)
        blank = "([x,y])=>{const at=document.elementFromPoint(x,y);return !!at?.closest('.sheet-header')&&!at.closest('button')}"
        n = await count('pref'); assert await p.evaluate(blank, [x, roof - 16]); await tap(x, roof - 16); assert await count('pref') == n, '머리글 밑으로 들어간 단추'
        # 목록 바깥 여백도 단추의 터치 영역이다. 여기서 목록 쪽으로 밀었다면 손을 떼도 누름이 아니다.
        assert await p.evaluate("([x,y])=>!document.elementFromPoint(x,y).closest('.sheet-body')", [x, roof - 8])
        await touch('Start', (x, roof - 8))
        for dy in (5, 12, 20, 31): await touch('Move', (x + dy / 2, roof - 8 + dy))
        await touch('End')
        assert await count('pref') == n, '목록 가장자리에서 민 손이 단추를 눌렀다'
        await tap(x, roof - 8); assert await count('pref') == n + 1, '보이는 데의 곁'
        await p.evaluate("q('.sheet-body').scrollTop+=6"); await p.wait_for_timeout(300); await tap(x, roof - 8); assert await count('pref') == n + 2, '가운데까지 가려진 단추의 보이는 데'
        cl, _, _, cb = await box('.sheet-header .tool'); x, y = cl - 5, min(cb - 2, roof - 14)
        i = await p.evaluate("x=>qa('.sheet-body button').findIndex(b=>{const r=b.getBoundingClientRect();return r.left<x-2&&r.right>x+2&&b.offsetHeight>40})", x); assert i >= 0
        _, _, h, seen = await p.evaluate(peek, i); assert abs(seen - 3) < 1.5 and roof + 3 - h < y and await p.evaluate(blank, [x, y]), (h, seen, y, roof); await p.wait_for_timeout(200)
        n = await p.evaluate("events.length"); await tap(x, y); assert await p.evaluate("n=>q('.sheet').hidden&&events.slice(n).every(e=>e.t==='feel')", n), '닫기의 곁'
        # 옆으로 흐르는 모드 띠의 끝에 잘린 모드와, 작은 창에서 머리띠 밑으로 들어간 조작부도 그렇다.
        await p.evaluate("patch({deck:{...s.deck,app:{...s.deck.app,link:'keys'},modes:[...Array(9)].map((_,i)=>({...s.deck.modes[0],id:'m'+i,label:{ko:'모드 '+i,en:'Mode '+i},open:true})),modeId:'m8'}})"); await p.wait_for_timeout(400)
        x, y, name, gap, cut = await p.evaluate("""()=>{const v=q('.tabs'),b=qa('.tabs button')[1],edge=v.getBoundingClientRect().left;v.scrollLeft+=b.getBoundingClientRect().left+b.offsetWidth/2-edge-3;const r=b.getBoundingClientRect(),y=r.top+r.height/2;
          const beside=qa('.app-header button').filter(b=>!v.contains(b)&&b.getBoundingClientRect().right<edge).sort((a,b)=>b.getBoundingClientRect().right-a.getBoundingClientRect().right)[0],end=beside.getBoundingClientRect().right;return [end+2,y,beside.className,edge-end,r.left<end&&r.right>edge]}"""); await p.wait_for_timeout(200)
        assert 4 < gap < 16 and cut and await p.evaluate("([x,y])=>!document.elementFromPoint(x,y).closest('button')", [x, y]), (name, gap, cut)
        n = await count('mode'); assert await tap(x, y) == [name] and await count('mode') == n, '띠 밖으로 잘린 모드'; await p.wait_for_timeout(300)
        # 잘린 모드를 누르다 띠 밖의 옆 단추로 굴러간 손도 그렇다. 보이는 데를 벗어났으니 그만둔 것이다. 살짝 넘은 것은 받는다.
        edge = x - 2 + gap; n = await count('mode'); await touch('Start', (edge + 1, y)); assert await held(), '잘린 모드의 보이는 데'
        await touch('Move', (edge - 13.5, y)); await touch('End', at=None); await p.wait_for_timeout(110); assert await count('mode') == n, '띠 밖으로 굴러간 손'
        await p.wait_for_timeout(300); await tap(edge + 1, y); assert await count('mode') == n + 1, '잘린 모드의 보이는 데'; await p.close()
        done = 0
        for size in ((854, 432), (640, 480), (500, 510)):
            p = await fresh(); touch, middle = await fingers(p); await p.set_viewport_size(dict(width=size[0], height=size[1])); await p.wait_for_timeout(350); await open_drawer(p)
            spot = await p.evaluate("""()=>{const v=q('.rail'),roof=v.getBoundingClientRect().top,all=[...document.querySelectorAll('.drawer-head button')].map(b=>b.getBoundingClientRect()).filter(r=>r.width);
              for(const b of v.querySelectorAll('button:not(.cap)')){const h=b.offsetHeight/2;if(h<19||b.disabled||b.closest('[inert]'))continue;v.scrollTop+=b.getBoundingClientRect().top+h-roof-3;const r=b.getBoundingClientRect();if(Math.abs(r.top+h-roof-3)>1.5)continue;
                for(let x=r.left+6;x<r.right-6;x+=6)if(!document.elementFromPoint(x,roof-16)?.closest('button,.rail,.drawer-veil')&&all.every(a=>Math.hypot(Math.max(a.left-x,x-a.right,0),Math.max(a.top-roof+16,roof-16-a.bottom,0))>13))return [x,roof-16,b.className]}return null}""")
            if spot:
                await p.wait_for_timeout(200); await touch('Start', (*spot[:2], 9)); await touch('End'); await p.wait_for_timeout(80); done += 1
                assert await p.evaluate("q('.sheet').hidden&&events.every(e=>['ready','drawn','feel'].includes(e.t))"), ('머리띠 밑으로 들어간 조작부', size, spot)
            await close_drawer(p)
            # 키도 그렇다. 손가락의 가운데가 머리띠에 있으면 그 밑으로 들어간 키를 누른 것이 아니다.
            spot = await p.evaluate("""()=>{const v=q('.viewport'),roof=v.getBoundingClientRect().top,b=q('.cap[data-phase=ready]');v.scrollTop=0;v.scrollTop+=b.getBoundingClientRect().top+b.offsetHeight/2-roof;const r=b.getBoundingClientRect();
              for(let x=r.left+20;x<r.right-20;x+=6)if(!document.elementFromPoint(x,roof-4)?.closest('button,.viewport'))return [x,roof,r.top+r.height/2-roof];return null}""")
            if not spot and await p.evaluate("q('.viewport').scrollHeight<=q('.viewport').clientHeight+1"): await p.close(); continue
            assert spot and abs(spot[2]) < 1.5, (size, spot); x, roof, _ = spot; await p.wait_for_timeout(350); n = await p.evaluate("sent('press').length")
            await touch('Start', (x, roof - 4, 20)); await touch('End'); await p.wait_for_timeout(350); assert await p.evaluate("sent('press').length") == n, ('머리띠를 짚은 손이 그 밑의 키를 눌렀다', size, spot)
            await touch('Start', (x, roof + 12, 12)); await touch('End'); await p.wait_for_timeout(60); assert await p.evaluate("sent('press').length") == n + 1, ('보이는 데를 짚었는데 눌리지 않는다', size, spot)
            await p.close()
        assert done, '반쯤 가려지는 조작부가 없다'
        p = await fresh(); touch, middle = await fingers(p); await p.evaluate("window.addEventListener('pointerdown',e=>{window.target=e.target.className},true)")
        # 소리 장치가 바뀌는 사이에 닿아 있던 손가락은 새 장치를 조작하지 않는다.
        await open_drawer(p)
        x, y, *_ = await middle('button.mute')
        n = await count('mute')
        await touch('Start', (x, y))
        other = await p.evaluate("patch({audio:{...s.audio,token:'other'}}),(performance.timeOrigin+performance.now())/1000")
        await touch('End', at=other + .02); await touch('Start', (x, y), at=other + .1); await touch('End', at=other + .15); await p.wait_for_timeout(40)
        assert await count('mute') == n, '바뀐 소리 장치'
        await p.wait_for_timeout(300); await tap(x, y); assert await count('mute') == n + 1
        # 마우스는 가리킨 것만 누른다.
        l, _, r, b = await box('button.mic')
        n = await count('mic')
        await p.mouse.click((l + r) / 2, b + 3)
        assert await count('mic') == n
        # 고치는 동안의 칸은 브라우저의 click으로 연다. 틈에 댄 손가락을 브라우저가 옆 칸으로 옮긴 것은 받지 않는다.
        await p.evaluate("patch({edit:{...s.edit,active:true,actions}})"); await p.wait_for_timeout(320)
        (_, top, left, low), (right, *_) = await box('[data-cell="6"]'), await box('[data-cell="7"]')
        await tap((left + right) / 2, (top + low) / 2, 14); assert await p.evaluate("target.includes('cap') && q('.sheet').hidden"), '틈에 댄 손가락이 옆 칸을 열었다'
        for x, y in ((right + 20, (top + low) / 2), (right + 3, top + 3)):       # 칸의 둥근 모서리 밖도 그 칸이다
            await tap(x, y, 14); assert await p.evaluate("q('.sheet').dataset.page==='edit' && !q('.sheet').hidden"), ('칸이 열리지 않는다', x, y); await p.keyboard.press('Escape'); await p.wait_for_timeout(350)
        await p.mouse.move(left - 60, (top + low) / 2); await p.mouse.down(); await p.mouse.move(right + 3, top + 3, steps=5); await p.mouse.up()
        assert await p.evaluate("sent('edit.swap').map(e=>[e.a,e.b])") == [[6, 7]], '칸을 다른 칸의 모서리에 놓았다'
        await p.close()
        print('틈 회귀 · 가까운 단추, 뒤집힌 직후, 먼 자리, 키 곁, 목록에서 옆 단추나 빈 곳으로 구르기와 두 줄 사이, 갈아 끼운 단추와 덮인 단추, 바뀐 소리 장치, 마우스 통과')

    async def direction():
        # 명시된 대상만 표시한다. 직전 컴퓨터에서 다음 대상을 추정하지 않는다.
        p = await fresh()
        async def seen(**route):
            await p.evaluate("r=>patch({route:{...s.route,target:null,epoch:s.route.epoch+1,...r}})", route)
            return await p.evaluate("""()=>{const pill=q('.ports .pill'), ports=q('.ports');
              return [pill.hidden?null:ports.classList.contains('right')?'mac':'win', ...qa('.ports .control').map(e=>e.textContent)]}""")
        words = await p.evaluate("""()=>{patch({route:{...s.route,phase:'waiting',target:null,expected:null,from:null}});return q('.ports .control').textContent}""")
        moving = (await seen(phase='switching', expected='mac', from_=None))[2]
        assert words != moving
        for phase in ('switching', 'delayed'):
            to_mac, to_win = await seen(phase=phase, expected='mac', **{'from': 'mac'}), await seen(phase=phase, expected='win', **{'from': 'mac'})
            assert to_mac[0] == 'mac' and to_win[0] == 'win' and to_mac[1:] == to_win[:0:-1], (phase, to_mac, to_win)
            assert (await seen(phase=phase, expected=None, **{'from': 'win'}))[0] is None, phase
            assert await seen(phase=phase, expected=None, **{'from': None}) == [None, words, words], phase
        # 앞에서 무엇을 보였는지와 상관없이 같은 상태는 같은 모습이다.
        await p.evaluate("patch({route:{...s.route,target:'mac'}})")
        assert await seen(phase='switching', expected=None, **{'from': None}) == [None, words, words]
        await p.close()
        print('방향 회귀 · 명시된 대상, 모를 때, 앞 화면과 상관없는 모습 통과')

    async def press_rules():
        p = await fresh()
        touch, middle = await fingers(p)
        count = lambda name: p.evaluate("t=>sent(t).length", name)
        # 두 손가락으로 짚은 단추는 한 번만 실행한다. 함께 대도, 하나씩 대고 하나씩 떼도 같다.
        await open_drawer(p)
        x, y, *_ = await middle('button.capture')
        await touch('Start', (x - 20, y), (x + 20, y)); await touch('End')
        assert await count('capture') == 1
        await touch('Start', (x - 20, y)); await touch('Start', (x - 20, y), (x + 20, y))
        await touch('Move', (x - 20, y)); assert await p.evaluate("!!q('button.capture[data-touch]')")
        await touch('End')
        assert await count('capture') == 2 and await p.evaluate("!q('[data-touch]')")
        await close_drawer(p)
        # 두 번 누르기가 있는 키를 한 번 누르고 곧바로 판을 연다. 기다리던 누름은 판과 함께 사라지지 않는다.
        cap = await p.evaluate("`[data-cell=\"${roles.taps[0]}\"]`")
        await p.evaluate("patch({deck:{...s.deck,slots:s.deck.slots.map(x=>x.cell===roles.taps[0]?{...x,double:{action:x.actionId,label:x.label}}:x)}})")
        await p.locator(cap + '[data-phase=ready]').wait_for()
        x, y, *_ = await middle(cap); ox, oy, *_ = await middle('.tools .settings')
        # 280ms 뒤 찾아올 수 있는 다음 CDP 왕복 대신, 손을 떼는 사건을 덱이 처리한 직후에 센다.
        await p.evaluate("addEventListener('pointerup',()=>{window.onLift=sent('press').length},{once:true})")
        await touch('Start', (x, y)); await touch('End')
        assert await p.evaluate("window.onLift") == 0
        await touch('Start', (ox, oy)); await touch('End'); await p.locator('.sheet[data-page=settings]').wait_for()
        assert await p.evaluate("sent('press').map(e=>e.gesture).join()") == 'tap', '판을 열자 기다리던 누름이 사라졌다'
        await p.keyboard.press('Escape'); await p.locator('.sheet').wait_for(state='hidden'); await p.wait_for_timeout(320)
        assert await count('press') == 1
        # 넘쳐서 옆으로 흐르는 모드 띠에서도 구르며 누르면 눌린다. 띠를 밀면 누름이 아니다.
        await p.evaluate("""()=>patch({prefs:{...s.prefs,lang:'en',textScale:1.5,motion:'reduced'},route:{...s.route,phase:'controlling'},
          deck:{...s.deck,modes:s.deck.modes.map(m=>({...m,open:true})),modeId:s.deck.modes[0].id,app:{...s.deck.app,link:'keys'}}})""")
        await p.wait_for_timeout(300)
        assert await p.evaluate("q('.tabs').scrollWidth>q('.tabs').clientWidth+20 && q('.tabs').matches('.fade-right')")
        # 띠가 원점으로 돌아온 뒤에 좌표를 잰다. 마지막 scroll부터 100ms 동안은 멈추려는 손으로 본다.
        async def settle_tabs():
            await p.evaluate("""()=>new Promise(done=>{
              const bar=q('.tabs');
              let timer;
              const finish=()=>{bar.removeEventListener('scroll',wait);done()};
              const wait=()=>{clearTimeout(timer);timer=setTimeout(finish,140)};
              bar.addEventListener('scroll',wait);
              bar.scrollLeft=0;
              wait();
            })""")
        for moves in ([(10, 4), (18, 6)], [(-9, 3), (-18, 5)], [(4, 14)]):
            n = await count('mode')
            await settle_tabs()
            x, y, *_ = await middle('.tabs button')
            # 한 번에 80ms 안에 구른 손끝. 자동화 도구가 멈춘 시간을 손을 얹고 있던 시간으로 세지 않는다.
            await p.wait_for_timeout(80)
            start = time.time() - .08
            await touch('Start', (x, y), at=start)
            assert await p.evaluate("q('.tabs button').hasAttribute('data-touch')"), (moves, x, y, await p.evaluate("q('.tabs').scrollLeft"))
            for i, (dx, dy) in enumerate(moves, 1):
                await touch('Move', (x + dx, y + dy), at=start + .02 * i)
            await touch('End', at=start + .08)
            assert await count('mode') == n + 1, (moves, n, await p.evaluate("[q('.tabs').scrollLeft, sent('mode')]"))
        n = await count('mode')
        await settle_tabs()
        await touch('Start', (x, y))
        for k in range(1, 5):
            await touch('Move', (x - 10 * k, y)); await p.wait_for_timeout(16)
        await p.wait_for_timeout(40)
        assert await p.evaluate("q('.tabs').scrollLeft>=12 && !q('[data-touch]')")
        await touch('End'); await p.wait_for_timeout(60)
        assert await count('mode') == n
        # 흐르는 띠를 멈추려고 댄 손가락은 맡지 않는다.
        await p.wait_for_timeout(160)
        flown = await p.evaluate("new Promise(done=>{const t=q('.tabs');t.addEventListener('scroll',e=>done((performance.timeOrigin+e.timeStamp)/1000),{once:true});t.scrollLeft+=20})")
        await touch('Start', (x, y), at=flown + .03)
        assert await p.evaluate("!q('[data-touch]')")
        await touch('Cancel')
        # 조금만 넘치면 조금만 흐려진다.
        assert await p.evaluate("""async()=>{
          const bar=q('.tabs'); bar.scrollLeft=bar.scrollWidth-bar.clientWidth-4;
          await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
          const css=getComputedStyle(bar);
          return bar.matches('.fade-left.fade-right') && css.getPropertyValue('--right').trim()==='4px' && css.getPropertyValue('--left').trim()==='32px';
        }""")
        # 누르는 동안 앱이나 컴퓨터가 바뀌면 그 단추는 다른 것을 뜻한다. 앱과 상관없는 도구는 그대로 눌린다.
        await p.evaluate("""()=>{
          window.base=()=>patch({prefs:s.prefs,route:s.route,audio:s.audio,deck:{...s.deck,pages:3,page:0}});
          window.shift={
            none:()=>{}, app:()=>patch({deck:{...s.deck,pages:3,app:{...s.deck.app,ref:'windows:other'}}}),
            led:()=>patch({deck:{...s.deck,pages:3,cause:'followed',modeId:s.deck.modes[1].id}}),
            asked:()=>patch({deck:{...s.deck,pages:3,cause:'asked',modeId:s.deck.modes[1].id}}),
            pc:()=>patch({route:{...s.route,target:s.hosts.find(h=>h.id!==s.route.target).id,epoch:s.route.epoch+1},audio:s.audio}),
          };
        }""")
        for selector, name, runs in (('.home-button', 'home', 'none asked'), ('.pages button', 'page', 'none asked'), ('.edit-button', 'edit.begin', 'none asked'),
                                     ('button.mute', 'mute', 'none app led asked'), ('button.capture', 'capture', 'none app led asked')):
            for change in ('none', 'app', 'led', 'asked', 'pc'):
                # 앞의 바퀴에서 대상이 바뀌었다 돌아왔다. 막 바뀐 단추는 잠깐 받지 않는다(flips와 appearing에서 따로 본다).
                await p.evaluate('base()'); await p.wait_for_timeout(300)
                if selector.startswith('button.') and await p.locator('.drawer').is_hidden(): await open_drawer(p)
                n = await count(name)
                x, y, *_ = await middle(selector)
                await touch('Start', (x, y))
                assert await p.evaluate("!!q('[data-touch]')"), (selector, change)
                await p.evaluate('c=>shift[c]()', change)
                assert await p.evaluate("!!q('[data-touch]')") == (change in runs), (selector, change)
                await touch('End'); await p.wait_for_timeout(20)
                assert await count(name) == n + (change in runs), (selector, change)
        await p.evaluate('base()')
        await p.wait_for_timeout(330)
        x, y, *_ = await middle('.tools .settings')
        await touch('Start', (x, y)); await p.evaluate('shift.app()'); await touch('End')
        assert await p.evaluate("q('.sheet').dataset.page==='settings' && !q('.sheet').hidden")
        await p.keyboard.press('Escape')
        # 판의 내용이 새로 와도 누르고 있던 단추는 눌린다. 손을 떼면 새 내용으로 바뀐다.
        await p.evaluate('base()')
        await open_drawer(p)
        choice = '.sheet .output-routes button:not(:disabled)'
        for by in ('finger', 'mouse', 'cancel'):
            await p.wait_for_timeout(300)
            await p.locator('.rail .output').tap()
            await p.locator('.sheet[data-page=output]').wait_for()
            await p.wait_for_timeout(320)
            n = await count('output')
            x, y, *_ = await middle(choice)
            await p.evaluate("c=>{window.kept=q(c)}", choice)
            if by == 'mouse': await p.mouse.move(x, y); await p.mouse.down()
            else: await touch('Start', (x, y))
            for volume in (33, 34):
                await p.evaluate("volume=>patch({audio:{...s.audio,output:{...s.audio.output,volume}}})", volume)
            assert await p.evaluate('kept.isConnected'), by
            if by == 'mouse': await p.mouse.up()
            else: await touch('Cancel' if by == 'cancel' else 'End')
            assert await count('output') == n + (by != 'cancel'), by
            # 닫히는 판은 흐려지는 동안(0.1초)만 옛 내용을 들고 있다.
            for _ in range(20):
                await p.wait_for_timeout(25)
                if not await p.evaluate('kept.isConnected'): break
            assert not await p.evaluate('kept.isConnected'), by
            if by == 'cancel':
                assert await p.locator(choice).count()
                await p.keyboard.press('Escape')
            assert await p.evaluate("q('.sheet').hidden"), by
        await p.close()
        # 컴퓨터 창의 마우스도 같다.
        p = await fresh(True)
        await p.evaluate("patch({meta:{...s.meta,view:'settings'}})")
        await p.wait_for_timeout(300)
        b = p.locator('.host-view button', has_text='고르기').first
        if not await b.count(): b = p.locator('.host-view .line button').nth(1)
        await b.hover(); await p.mouse.down()
        await p.evaluate("()=>{window.kept=document.activeElement; events.length=0; patch({settings:{...s.settings,autostart:!s.settings.autostart}})}")
        assert await p.evaluate("document.activeElement===kept && kept.isConnected && kept.matches('button')")
        await p.mouse.up()
        assert await p.evaluate("events.length===1"), await p.evaluate('JSON.stringify(events)')
        await p.wait_for_timeout(40)
        assert await p.evaluate("q('.host-view [role=switch]').ariaChecked===String(!s.settings.autostart) && !kept.isConnected")
        await p.close()
        print('누름 회귀 · 한 단추 두 손가락, 흐르는 모드 띠, 조금 넘친 흐림, 누르는 동안 바뀐 앱·모드·컴퓨터, 새로 온 판에서 손가락·마우스 누름 통과')

    async def palms():
        # 손가락은 지름 40px(약 7mm), 손바닥은 150px(약 28mm)로 댄다.
        FINGER, PALM = 20, 75
        p = await fresh()
        touch, middle = await fingers(p)
        count = lambda name: p.evaluate("t=>sent(t).length", name)
        toast = lambda: p.evaluate("q('.toast').hidden ? '' : q('.toast').textContent")
        held, tapped = await p.evaluate("[roles.held,roles.taps[0]].map(c=>`[data-cell=\"${c}\"]`)")
        await p.locator(held + '[data-phase=ready]').wait_for()        # 막 나타난 키는 사람이 읽을 수 없는 동안(0.28초) 눌리지 않는다
        kx, ky, *_ = await middle(held); tx, ty, *_ = await middle(tapped)
        await open_drawer(p)
        mx, my, *_ = await middle('button.mic')
        # 배우기 전에도 짧은 누름은 받는다. 세 번이면 이 기기의 손가락 크기를 안다.
        for i in range(3):
            await touch('Start', (mx, my, FINGER)); await touch('End')
            assert await count('mic') == i + 1
        await close_drawer(p)
        async def rest(*frames, ms=640):
            for f in frames: await touch(*f)
            await p.wait_for_timeout(ms)
        # 손가락 하나로 길게 누르면 실행한다.
        await rest(('Start', (kx, ky, FINGER))); await touch('End')
        assert await p.evaluate("sent('press').at(-1).gesture") == 'hold'
        n = await count('press')
        # 얹힌 손바닥은 눌린 모습도 없고 실행도 없다. 그동안 다른 손가락은 누를 수 있다.
        await rest(('Start', (kx, ky, PALM)))
        assert await p.evaluate("!q('[data-pressed]')") and await count('press') == n
        await touch('Start', (kx, ky, PALM), (tx, ty, FINGER)); await touch('End', (tx, ty, FINGER, 1))
        assert await count('press') == n + 1, '손바닥이 다른 손가락을 막았다'
        await touch('End')
        # 누르는 동안 손바닥만큼 커지면 거둔다.
        await touch('Start', (kx, ky, FINGER)); assert await p.evaluate("!!q('[data-pressed]')")
        await rest(('Move', (kx + 1, ky, PALM)))
        assert await p.evaluate("!q('[data-pressed]')") and '손바닥' in await toast(), await toast()
        await touch('Move', (kx, ky, FINGER)); await touch('End')
        # 여러 점으로 나뉘어 닿은 손. 다른 키, 조작부, 키 사이의 틈 어디에 닿아도 길게 누르기는 없다.
        gap = await p.evaluate("(()=>{const a=q('[data-cell=\"1\"]').getBoundingClientRect(), b=q('[data-cell=\"2\"]').getBoundingClientRect(); return [(a.right+b.left)/2,a.top+a.height/2]})()")
        assert await p.evaluate("([x,y])=>!document.elementFromPoint(x,y).closest('button')", gap)
        mx, my, *_ = await middle('.drawer-toggle')
        for x, y in ((tx, ty), (mx, my), gap):
            await p.evaluate("q('.toast .tool')?.click()")
            await rest(('Start', (kx, ky, FINGER)), ('Start', (kx, ky, FINGER), (x, y, FINGER)))
            assert await count('press') == n + 1 and '다른 곳' in await toast(), (x, y, await toast())
            await touch('Cancel')
        # 잠깐 스친 손가락은 길게 누르기를 막지 않는다.
        await rest(('Start', (kx, ky, FINGER)), ('Start', (kx, ky, FINGER), (*gap, FINGER)), ('End', (*gap, FINGER, 1)))
        await touch('End')
        assert await count('press') == n + 2
        # 보통 단추, 음량 막대, 쪽을 넘기는 손짓도 손바닥에는 움직이지 않는다.
        await open_drawer(p)
        mx, my, *_ = await middle('button.mic')
        n = await count('mic')
        await touch('Start', (mx, my, PALM)); assert await p.evaluate("!q('[data-touch]')"); await touch('End')
        await touch('Start', (mx, my, FINGER)); assert await p.evaluate("!!q('[data-touch]')")
        await touch('Move', (mx + 1, my, PALM)); await touch('End')      # 크롬의 흉내는 크기만 바뀐 것을 전하지 않는다
        assert await count('mic') == n and await p.evaluate("!q('[data-touch]')")
        x, y, w, _ = await middle('.fader')
        await touch('Start', (x, y, PALM)); await touch('Move', (x + 40, y, PALM)); await touch('End')
        assert await count('volume') == 0
        await touch('Start', (x, y, FINGER)); await touch('Move', (x + 10, y, FINGER)); await touch('Move', (x + 40, y, FINGER))
        moved = await count('volume')
        await touch('Move', (x + 60, y, PALM)); await touch('Move', (x + 90, y, PALM)); await touch('End'); await p.wait_for_timeout(60)
        assert moved and await count('volume') == moved and await p.evaluate("!q('.fader.dragging')")
        await close_drawer(p)
        await p.evaluate("patch({deck:{...s.deck,pages:3,page:0}})")
        x, y, *_ = await middle('.pages button')
        for size, pages in ((PALM, 0), (FINGER, 1)):
            await touch('Start', (x, y, size))
            for dx in (-30, -70, -95): await touch('Move', (x + dx, y, size))
            await touch('End')
            assert await count('page') == pages, size
        # 넘기는 사이에 장면 그림이 왔어도 그대로 넘긴다. 앱이 바뀌었으면 넘기지 않는다.
        for change, pages in (('revision:9', 2), ("revision:10,app:{...s.deck.app,ref:'windows:other'}", 2)):
            await p.evaluate("patch({deck:{...s.deck,pages:3,page:0}})")
            await touch('Start', (x, y, FINGER)); await touch('Move', (x - 70, y, FINGER))
            await p.evaluate("patch({deck:{...s.deck,pages:3,page:0,%s}})" % change)
            await touch('Move', (x - 95, y, FINGER)); await touch('End')
            assert await count('page') == pages, change
        await p.evaluate("patch({deck:{...s.deck,pages:3,page:0}})")
        # 위아래로 흐르는 목록의 단추는 브라우저가 누른다. 손바닥이 낸 누름만 거둔다.
        await p.locator('.tools .settings').tap()
        await p.evaluate("()=>{window.clicks=0; q('.sheet-body').addEventListener('click',()=>clicks++)}")
        assert await p.evaluate("q('.sheet-body').scrollHeight>q('.sheet-body').clientHeight+1")
        x, y, *_ = await middle('.sheet-body button')
        for size, clicks in ((PALM, 0), (FINGER, 1)):
            await touch('Start', (x, y, size)); await p.wait_for_timeout(50); await touch('End'); await p.wait_for_timeout(120)
            assert await p.evaluate('clicks') == clicks, size
        await p.close()
        print('손바닥 회귀 · 크기, 자라난 접촉, 나뉘어 닿은 손, 스친 손가락, 단추·음량·쪽 넘기기·목록 통과')

    async def resting():
        # 어디에 얹힌 손이든 조금 움직인 다음에도 다른 손가락의 키가 들어야 한다. 정말 흐르는 상자는 손으로 흘러야 한다.
        DRAWER = ('.metrics', '.metric-head strong', '.job-button', '.job-text strong', '.fader', '.output', '.mute', '.mic', '.mic-name strong', '.capture')
        PLACES = DRAWER + ('.drawer-toggle', '.app-header', '.app-context', '.app-id', '.tabs', '.pages button', '.ports', '.host-label', '.host:last-of-type .host-label', '.tools', '.notice .grow', None)
        async def held(width, height, scale, noticed):
            p = await fresh()
            await p.set_viewport_size(dict(width=width, height=height))
            touch, middle = await fingers(p)
            await p.evaluate("([textScale,noticed])=>patch({prefs:{...s.prefs,textScale},notice:noticed?{id:'n',tone:'info',text:{ko:'한 줄 알림',en:'One line'}}:null})", [scale, noticed])
            cap = await p.evaluate("`[data-cell=\"${roles.taps[0]}\"]`")
            await p.locator(cap + '[data-phase=ready]').wait_for(); await p.wait_for_timeout(300)      # 글자가 커지면 칸도 자리를 옮긴다
            kx, ky, *_ = await middle(cap)
            tried = 0
            for place in PLACES:
                if place in DRAWER and await p.locator('.drawer').is_hidden(): await open_drawer(p)
                if place not in DRAWER and await p.locator('.drawer').is_visible(): await close_drawer(p)
                spot = [width - 6, height / 2] if place is None else await p.evaluate("""([s,cap])=>{
                  const e=q(s), r=e?.getBoundingClientRect(); if(!r?.width || !r.height) return null;
                  const x=r.x+Math.min(r.width/2,60), y=r.y+r.height/2, at=document.elementFromPoint(x,y);
                  return e.contains(at) || at?.contains(e) ? [x,y] : null}""", [place, cap])
                if not spot: continue
                x, y = spot
                await p.evaluate('events.length=0')
                await touch('Start', (x, y, 14, 0))
                for d in (6, 14, 24, 34): await touch('Move', (x + d / 2, y + d, 14, 0))
                await touch('Start', (x + 17, y + 34, 14, 0), (kx, ky, 14, 1))
                await p.wait_for_timeout(40)
                await touch('End', (kx, ky, 14, 1)); await p.wait_for_timeout(20)
                if place in DRAWER:
                    assert not await p.evaluate("sent('press').length"), ('공통 도구 뒤 키 실행', place)
                else:
                    await soon(p, "sent('press').length===1", (width, height, scale, place, '얹힌 손이 움직인 다음 키가 듣지 않는다'))
                await touch('End')
                await p.wait_for_timeout(340)                  # 음소거와 마이크는 상태가 그대로라 다시 눌러도 된다
                if await p.locator('.sheet:not([hidden])').count(): await p.keyboard.press('Escape'); await p.wait_for_timeout(300)
                await p.locator(cap + '[data-phase=ready]').wait_for()
                tried += 1
            assert tried >= (8 if noticed else 14), (width, height, tried)
            assert not (found := await p.evaluate(audit)), (width, height, scale, found)
            await p.close()
        async def flowing():
            p = await fresh(); touch, middle = await fingers(p)
            # 관성으로 움직일 여백을 남긴다. 탭이 끝에 닿으면 멎는 것이 정상이다.
            async def drag(x, y, dx, dy, *others):
                await touch('Start', (x, y, 14, 0), *others)
                for i in range(1, 9): await touch('Move', (x + dx * i / 8, y + dy * i / 8, 14, 0), *others); await p.wait_for_timeout(16)
                await p.wait_for_timeout(80)                    # 손을 멈췄다가 놓으면 미끄러지지 않는다
            # 넘치는 모드 띠는 손을 따라 흐른다. 한 손이 띠를 미는 동안에도 다른 손의 키가 그대로 듣는다. 손바닥은 그때도 누름이 아니다.
            await open_drawer(p)
            mx, my, *_ = await middle('button.mic')
            for _ in range(3): await touch('Start', (mx, my, 20, 0)); await touch('End')       # 이 기기의 손가락 크기를 배운다
            await close_drawer(p)
            await p.evaluate("patch({prefs:{...s.prefs,lang:'en',textScale:1.5},route:{...s.route,phase:'controlling'},deck:{...s.deck,modes:s.deck.modes.map(m=>({...m,label:{...m.label,en:m.label.en+' mode'}})),modeId:s.deck.modes[0].id,app:{...s.deck.app,link:'keys'}}})")
            await p.locator('.tabs.fade-right').wait_for()
            cap = await p.evaluate("`[data-cell=\"${roles.taps[0]}\"]`"); await p.locator(cap + '[data-phase=ready]').wait_for()
            # 움직임은 다음 그림에 맞춰 화면에 닿는다. 두 장을 기다렸다가 읽는다.
            seat = lambda: p.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(q('.tabs').scrollLeft))))")
            x, y, w, _ = await middle('.tabs'); kx, ky, *_ = await middle(cap)
            await p.evaluate('events.length=0')
            key = (kx, ky, 14, 1)
            await touch('Start', key); await drag(x + w / 3, y, -w / 2, 0, key); await touch('End', key)
            assert await seat() > 20, '넘치는 띠가 손을 따라 흐르지 않는다'
            assert await p.evaluate("s.deck.pages>1 && sent('press').length===1 && !sent('mode').length && !sent('page').length"), '띠를 미는 동안 눌려 있던 키'
            at = (x - w / 6, y, 14, 0)
            await touch('Start', at, key); await touch('End', key)
            assert await p.evaluate("sent('press').length") == 2, '띠에 손이 있는 동안 누른 키'

            before = await seat(); await touch('End'); await p.wait_for_timeout(60)
            assert await seat() == before, '멈췄다가 놓은 띠가 미끄러진다'
            # 끝까지 민 띠를 더 밀었다가 돌아오면 곧바로 따라온다. 손끝이 구르는 정도로는 움직이지 않는다.
            limit = await p.evaluate("q('.tabs').scrollWidth-q('.tabs').clientWidth")
            far = x + w / 2 - 12
            await touch('Start', (far, y, 14, 0))
            for d in (60, limit, limit + 90): await touch('Move', (far - d, y, 14, 0))
            assert abs(await seat() - limit) < 1
            await touch('Move', (far - limit - 70, y, 14, 0)); assert abs(await seat() - (limit - 20)) < 1.5, (await seat(), limit)
            await touch('Cancel')
            await touch('Start', (x, y, 14, 0)); await touch('Move', (x + 7, y, 14, 0)); assert abs(await seat() - (limit - 20)) < 1.5
            await touch('Cancel')
            # 휙 놓으면 미끄러지다 스스로 멎고, 손을 대면 그 자리에 선다. 손의 빠르기를 잇는 것이라 움직임을 줄였어도 그대로다.
            async def flick(dx):
                # 놓은 곳부터 잰다. 두 프레임 뒤에는 이미 끝에 닿을 수 있다.
                await p.evaluate("addEventListener('touchend',()=>window.atRelease=q('.tabs').scrollLeft,{capture:true,once:true})")
                await touch.flick(x, y, dx, 0, steps=4, every=10)
                return await p.evaluate('window.atRelease')
            await p.evaluate("q('.tabs').scrollLeft=0")
            left = await flick(-40); await p.wait_for_timeout(120)
            assert await seat() > left + 3, ('미끄러지지 않는다', left, await seat())
            await touch('Start', (x, y, 14, 0)); held = await seat(); await p.wait_for_timeout(120)
            assert await seat() == held and not await p.evaluate("sent('mode').length"), '손을 대도 멎지 않는다'
            await touch('End'); await p.wait_for_timeout(150)
            await p.emulate_media(reduced_motion='reduce'); await p.evaluate("q('.tabs').scrollLeft=0")
            left = await flick(-40); await p.wait_for_timeout(120)
            assert await seat() > left + 3 > 3
            await p.emulate_media(reduced_motion='no-preference')
            # 손 하나가 공통 도구의 제목에 놓여 있을 때 다른 손으로 마이크와 음량을 조절한다.
            await open_drawer(p)
            mx, my, *_ = await middle('button.mic'); vx, vy, *_ = await middle('.fader')
            ax, ay, *_ = await middle('.drawer-head h2')
            at = (ax, ay, 14, 0)
            await touch('Start', at)
            for size, times in ((75, 0), (20, 1)):
                await touch('Start', at, (mx, my, size, 1)); assert await p.evaluate("!!q('.mic[data-touch]')") == bool(times), size
                await touch('End', (mx, my, size, 1)); await p.wait_for_timeout(30)
                assert await p.evaluate("sent('mic').length") == times, ('공통 도구에 손을 댄 동안의 마이크', size)
            await touch('Start', at, (vx, vy, 14, 1))
            for d in (6, 20, 40): await touch('Move', at, (vx + d, vy, 14, 1))
            await touch('End', (vx + 40, vy, 14, 1)); await p.wait_for_timeout(40)
            assert await p.evaluate("sent('volume').length>0"), '제목에 손이 있는 동안 끈 음량'
            await touch('End')
            await close_drawer(p)
            # 뗐다는 소식을 놓쳤거나 부드러운 흐름이 끊겨도 고른 모드는 보이는 자리로 온다.
            shown = "(()=>{const a=q('.tabs').getBoundingClientRect(),b=q('.tabs :is([aria-pressed=true],[aria-current=true])').getBoundingClientRect();return b.left>=a.left-1&&b.right<=a.right+1})()"
            mode = "at=>patch({deck:{...s.deck,modeId:s.deck.modes.at(at).id,cause:'followed',app:{...s.deck.app,link:'keys'}}})"
            await p.evaluate(mode, 0); await p.wait_for_timeout(400); await p.evaluate("q('.tabs').scrollLeft=0")
            await p.evaluate("()=>{const t=q('.tabs>*');t.dispatchEvent(new TouchEvent('touchstart',{bubbles:true,changedTouches:[new Touch({identifier:77,target:t,clientX:1,clientY:1})]}))}")
            await touch('Start', (kx, ky, 14, 0)); await touch('End'); await p.evaluate(mode, -1); await p.wait_for_timeout(900)
            assert await p.evaluate(shown), '놓친 손 때문에 띠가 따라오지 않는다'
            await p.evaluate(mode, 0); await p.wait_for_timeout(900); assert await p.evaluate(shown)
            await p.evaluate(mode, -1); await p.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>{q('.tabs').scrollTo({left:0,behavior:'instant'});done()})))")
            await p.wait_for_timeout(900); assert await p.evaluate(shown), '끊긴 흐름이 제자리에 서지 않는다'
            # 두 줄을 넘는 알림은 손으로 밀어 읽는다. 짧은 알림이 오면 다시 손짓을 맡지 않는다.
            say = "text=>patch({notice:{id:'n'+text.length,tone:'info',text:{ko:text,en:text}}})"
            await p.evaluate(say, '아주 긴 알림입니다. ' * 30)
            over = lambda selector, by='Height': p.wait_for_function("([s,by])=>{const e=q(s);return e&&e['scroll'+by]>e['client'+by]+1}", arg=[selector, by])
            await over('.notice .grow')
            x, y, *_ = await middle('.notice .grow')
            await drag(x, y, 0, -60); await touch('End')
            assert await p.evaluate("q('.notice .grow').scrollTop") > 10, '긴 알림이 흐르지 않는다'
            await p.evaluate(say, '짧다'); await p.wait_for_timeout(60)
            assert await p.evaluate("q('.notice .grow').scrollTop===0 && q('.notice .grow').scrollHeight<=q('.notice .grow').clientHeight+1")
            await p.evaluate("patch({...s,notice:null})")
            # 좁은 화면의 키는 위아래로 흐른다. 다 들어가는 세로 화면에서는 흐르지 않는다.
            await p.set_viewport_size(dict(width=390, height=700))
            await over('.viewport')
            x, y, *_ = await middle('.cap')
            await p.evaluate('events.length=0')
            await drag(x, y + 200, 0, -160); await touch('End'); await p.wait_for_timeout(200)
            assert await p.evaluate("q('.viewport').scrollTop>40 && !sent('press').length"), '좁은 화면이 흐르지 않는다'
            await p.set_viewport_size(dict(width=800, height=1280)); await p.wait_for_timeout(100)
            assert await p.evaluate("q('.viewport').scrollHeight<=q('.viewport').clientHeight+1")
            # 낮은 화면의 편집 판
            await p.set_viewport_size(dict(width=1280, height=432))
            await p.evaluate("patch({edit:{...s.edit,active:true}})")
            if await p.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>{const b=q('.bottom');done(b.scrollHeight>b.clientHeight+1)})))"):
                x, y, *_ = await middle('.bottom')
                await drag(x, y, 0, -80); await touch('End')
                assert await p.evaluate("q('.bottom').scrollTop") > 10, '편집 판이 흐르지 않는다'
            await p.close()
        await asyncio.gather(held(1280, 800, 1, False), held(1280, 800, 1.5, False), held(960, 600, 1, False), held(800, 1280, 1, False), held(1280, 800, 1, True), flowing())

    async def scrolls():
        # 넘치는 상자는 화면이 직접 민다(flow.ts). 다른 손이 어디에 얹혀 있어도 목록은 똑같이 따라온다.
        p = await fresh(); touch, middle = await fingers(p)
        seat = lambda box='.sheet-body': p.evaluate("s=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(q(s).scrollTop))))", box)
        put = lambda to: p.evaluate("to=>new Promise(done=>{q('.sheet-body').scrollTop=to;setTimeout(done,180)})", to)
        async def drag(x, y, dx, dy, *others, steps=8, size=14, rest=80, wait=8):
            await touch('Start', *others, (x, y, size, 0))
            for i in range(1, steps + 1): await touch('Move', *others, (x + dx * i / steps, y + dy * i / steps, size, 0)); await p.wait_for_timeout(wait)
            if rest: await p.wait_for_timeout(rest)
        cap = await p.evaluate("`[data-cell=\"${roles.taps[0]}\"]`"); await p.locator(cap + '[data-phase=ready]').wait_for()
        await open_drawer(p)
        mic = (await middle('button.mic'))[:2]
        for _ in range(3): await touch('Start', (*mic, 20)); await touch('End')   # 이 기기의 손가락 크기를 배운다
        await close_drawer(p)
        spots = dict(없음=None, 머리띠=(await middle('.app-context'))[:2], 오른쪽위=(1273, 150), 아래=(640, 797), 바깥=(3, 300))
        await p.locator('.tools .library').tap(); await p.wait_for_timeout(350)
        x, y, w, h = await middle('.sheet-body'); spots['같은 목록'] = (x - w / 2 + 30, y + h / 2 - 40)
        limit = await p.evaluate("q('.sheet-body').scrollHeight-q('.sheet-body').clientHeight"); assert limit > 400, limit
        n = await p.evaluate('events.length')
        for name, at in spots.items():
            for first in (True, False) if at else (True,):
                await put(0); hand = () if not at else ((*at, 14, 1),)
                if at and first: await touch('Start', *hand); await p.wait_for_timeout(30)
                if at and not first: await touch('Start', (x, y, 14, 0)); await touch('Start', (x, y, 14, 0), *hand)
                await drag(x, y, 0, -160, *hand)
                assert abs(await seat() - 152) < 1.5, ('얹힌 손과 목록', name, first, await seat())
                await touch('End')
        # 손바닥은 밀지 못한다. 밀다가 손바닥으로 자라난 접촉도 거기까지다.
        await put(0); await drag(x, y, 0, -160, size=75); await touch('End'); assert await seat() == 0, '손바닥이 목록을 밀었다'
        await drag(x, y, 0, -60, size=10); there = await seat(); assert there > 40
        for i in range(1, 6): await touch('Move', (x, y - 60 - 20 * i, 80, 0))
        await touch('End'); await p.wait_for_timeout(120); assert await seat() == there, '자라난 손바닥이 목록을 밀었다'
        assert await p.evaluate('n=>events.slice(n).every(e=>["feel","mic"].includes(e.t))', n), await p.evaluate('n=>JSON.stringify(events.slice(n))', n)
        # 두 손가락이 함께 밀면 먼저 움직인 손가락을 따른다. 그 손이 떠나면 다른 손이 민다.
        await put(0); await touch('Start', (x, y, 14, 0)); await touch('Start', (x, y, 14, 0), (x + 80, y, 14, 1))
        for i in range(1, 6): await touch('Move', (x, y - 20 * i, 14, 0), (x + 80, y - 20 * i, 14, 1))
        assert abs(await seat() - 92) < 1.5, ('두 손가락이 두 배로 밀었다', await seat())
        await p.wait_for_timeout(80); await touch('End', (x, y - 100, 14, 0))
        for i in range(6, 9): await touch('Move', (x + 80, y - 20 * i, 14, 1))
        assert abs(await seat() - 152) < 1.5, await seat()
        await touch('End')
        # 번갈아 미는 두 손. 밀던 손가락이 쉬면 다른 손가락이 이어받고, 그 손이 쉬면 먼저 손이 되찾는다. 떨리기만 하는 손은 쉬는 손이다.
        await put(0); await drag(x, y, 0, -60, rest=0); assert abs(await seat() - 52) < 1.5
        for i in range(8): await p.wait_for_timeout(20); await touch('Move', (x, y - 60 - i % 2, 14, 0))
        await touch('Start', (x, y - 60, 14, 0), (x + 80, y + 60, 14, 1))
        for i in range(1, 6): await touch('Move', (x, y - 60 - i % 2, 14, 0), (x + 80, y + 60 - 20 * i, 14, 1)); await p.wait_for_timeout(8)
        assert abs(await seat() - 144) < 2.5, ('쉬는 손가락이 목록을 붙들었다', await seat())
        await p.wait_for_timeout(160)
        for i in range(1, 3): await touch('Move', (x, y - 60 - 20 * i, 14, 0), (x + 80, y - 40, 14, 1)); await p.wait_for_timeout(8)
        assert abs(await seat() - 184) < 2.5, ('먼저 손이 되찾지 못했다', await seat())
        for i in range(1, 4): await touch('Move', (x, y - 100 - 10 * i, 14, 0), (x + 80, y - 40 - 10 * i, 14, 1)); await p.wait_for_timeout(8)
        assert abs(await seat() - 214) < 2.5, ('내준 손가락이 함께 밀었다', await seat())
        await p.wait_for_timeout(80); await touch('End'); await p.wait_for_timeout(120); assert abs(await seat() - 214) < 2.5, '멈춘 손이 목록을 미끄러뜨렸다'
        # 멈췄다 떨어진 손은 목록을 붙들고 있지 않다. 곧바로 닿은 손이 이어 민다.
        await put(0); await p.wait_for_timeout(120); begin = time.time() - .2; await touch('Start', (x, y, 14, 0), at=begin)
        for i in range(1, 5): await touch('Move', (x, y - 15 * i, 14, 0), at=begin + .01 * i)
        await touch('End', at=begin + .09); await touch('Start', (x, y + 60, 14, 0), at=begin + .092)
        for i in range(1, 5): await touch('Move', (x, y + 60 - 20 * i, 14, 0), at=begin + .092 + .008 * i)
        assert abs(await seat() - 124) < 1.5, ('떠난 손이 목록을 붙들고 있다', await seat()); await p.wait_for_timeout(80); await touch('End')
        # 함께 쉬다가 함께 움직여도 한 손가락만 따른다.
        await put(0); await touch('Start', (x, y, 14, 0), (x + 80, y, 14, 1))
        for i in range(1, 4): await touch('Move', (x, y - 20 * i, 14, 0), (x + 80, y - 20 * i, 14, 1)); await p.wait_for_timeout(8)
        await p.wait_for_timeout(160); there = await seat()
        for i in range(1, 9): await touch('Move', (x, y - 60 - 3 * i, 14, 0), (x + 80, y - 60 - 3 * i, 14, 1)); await seat()
        assert abs(await seat() - there - 24) < 1.5, ('함께 움직인 두 손가락', await seat() - there); await p.wait_for_timeout(80); await touch('End')
        # 더 많이 움직인 방향의 상자만 흐른다. 옆으로 민 손에 목록이 따라오지 않는다.
        await put(0); await drag(x, y, -120, -30); assert await seat() == 0; await touch('End')
        # 놓으면 미끄러지다가 끝에서 정확히 선다. 끝에서 더 밀었다가 돌아오면 곧바로 따라온다. 내용이 새로 그려져도 튀지 않는다.
        await put(0); await touch.flick(x, y, 0, -110); places = []
        for i in range(12):
            if i == 4: await p.evaluate("patch({library:s.library})")
            places.append(await seat())
        assert places == sorted(places) and places[-1] > places[0] + 20, ('미끄러짐', places)
        await p.wait_for_timeout(1500); rest = await seat(); await p.wait_for_timeout(100); assert await seat() == rest, '멎지 않는다'
        # 거둔 접촉은 던진 것이 아니다. 미끄러지는 동안 화면이 자리를 옮기면 거기서 선다.
        await put(0); await touch('Start', (x, y, 14, 0))
        for i in range(1, 6): await touch('Move', (x, y - 22 * i, 14, 0)); await p.wait_for_timeout(8)
        await touch('Cancel'); there = await seat(); await p.wait_for_timeout(150); assert await seat() == there, '거둔 접촉이 목록을 미끄러뜨렸다'
        await put(0); await touch.flick(x, y, 0, -110); await seat(); await p.evaluate("q('.sheet-body').scrollTop=30"); await p.wait_for_timeout(120); assert abs(await seat() - 30) < 1, '옮겨 놓은 자리에서 계속 미끄러졌다'
        await put(limit - 60); await touch.flick(x, y, 0, -160); await p.wait_for_timeout(300); assert abs(await seat() - limit) < 1, '끝에서 서지 않는다'
        # 밀다가 잠깐 쉬고 한 번 더 움직인 다음 놓으면 그 자리에 선다. 쉬기 앞의 빠르기는 세지 않는다.
        await put(0); begin = time.time() - .3; await touch('Start', (x, y, 14, 0), at=begin)
        for at, far in ((10, 10), (20, 20), (30, 30), (40, 40), (50, 50), (110, 110)): await touch('Move', (x, y - far, 14, 0), at=begin + at / 1000); await p.wait_for_timeout(18)
        await touch('End', at=begin + .114); there = await seat(); assert abs(there - 102) < 1.5; await p.wait_for_timeout(120); assert await seat() == there, '쉬기 앞의 빠르기로 미끄러졌다'
        await drag(x, y, 0, -70, rest=40); end = await seat(); await touch('Move', (x, y - 40, 14, 0)); assert abs(end - 30 - await seat()) < 1.5, '끝에서 돌아오는 손'
        await touch('End'); await p.wait_for_timeout(500)
        # 태블릿 앱이 적어 둔 손가락의 길이 있으면 그것으로 빠르기를 잰다. 뗀 때부터의 ms와 기기의 px이다. 모르는 손가락이면 화면이 본 것으로 잰다.
        for speed, low, high in (('-1200', 250, 285), ('0', 0, 0), ('null', 20, 900)):
            await put(0); await p.evaluate("""speed=>{window.asked=[];window.deckFast={trail:(finger,lasted,x,y)=>{asked.push([finger,lasted,x,y]);
              return finger===0&&speed!==null?[-50,-40,-30,-20,-10,0].map(at=>[at,at*90,at*speed/1000*devicePixelRatio].join(' ')).join(' '):''}}}""", None if speed == 'null' else int(speed))
            await touch.flick(x, y, 0, -60); await p.wait_for_timeout(1000); far = await seat() - 52; assert low - 1.5 <= far <= high + 1.5, ('앱이 적은 길', speed, far)
            asked = await p.evaluate('asked'); assert len(asked) == 1 and asked[0][0] == 0 and 50 <= asked[0][1] <= 90, ('앱에 물은 손가락과 머문 시간', asked)
            assert abs(asked[0][2] - x * 1.5) < .1 and abs(asked[0][3] - y * 1.5) < .1, ('앱에 알린 닿은 자리(기기의 px)', asked, x, y)
        await p.evaluate('delete window.deckFast')
        # 자리를 다른 까닭으로 옮겨 놓았으면 손은 거기서 이어 간다.
        await put(100); await drag(x, y, 0, -40, rest=40); await p.evaluate("q('.sheet-body').scrollTop=300"); await touch('Move', (x, y - 60, 14, 0))
        assert abs(await seat() - 320) < 1.5, await seat()
        await p.wait_for_timeout(80); await touch('End')
        # 떼었다는 소식을 놓친 손이 목록을 붙들고 있지 않는다.
        await put(0)
        await p.evaluate("""([x,y])=>{const target=document.elementFromPoint(x,y),say=(type,y)=>{const t=new Touch({identifier:0,target,clientX:x,clientY:y});
          target.dispatchEvent(new TouchEvent(type,{bubbles:true,cancelable:true,touches:[t],changedTouches:[t]}))};say('touchstart',y);say('touchmove',y-30)}""", [x, y])
        assert await seat() > 10
        await put(0); await drag(x, y, 0, -160); assert abs(await seat() - 152) < 1.5, ('놓친 손', await seat()); await touch('End')
        await p.keyboard.press('Escape'); await p.wait_for_timeout(300)

        # 글 상자. 흐르던 목록을 멈춘 손과 목록을 민 손은 글 상자를 열지 않는다. 긴 글은 옆으로 흐른다.
        await p.locator('.tools .settings').tap(); await p.wait_for_timeout(350); await put(9999)
        await p.evaluate("()=>{const i=q('.sheet-body input');i.value='긴 이름 '.repeat(40)}")
        ix, iy, iw, _ = await middle('.sheet-body input'); typing = "document.activeElement===q('.sheet-body input')"
        await drag(ix, iy, 0, 90); assert await seat() < await p.evaluate("q('.sheet-body').scrollHeight-q('.sheet-body').clientHeight") - 60; await touch('End')
        await p.wait_for_timeout(60); assert not await p.evaluate(typing), '목록을 민 손이 글 상자를 열었다'
        await put(9999)
        rolled = await p.evaluate("""()=>new Promise(done=>{
          const b=q('.sheet-body');
          b.addEventListener('scroll', e=>done((performance.timeOrigin+e.timeStamp)/1000), {once:true});
          b.scrollTop-=40;
        })""")
        ix, iy, *_ = await middle('.sheet-body input')
        await touch('Start', (ix, iy), at=rolled + .03); await touch('End', at=rolled + .07)
        await p.wait_for_timeout(60); assert not await p.evaluate(typing), '목록을 멈춘 손이 글 상자를 열었다'
        await p.wait_for_timeout(160); await touch('Start', (ix, iy)); await touch('End'); await p.wait_for_timeout(60); assert await p.evaluate(typing), '글 상자가 열리지 않는다'
        await p.wait_for_timeout(120); await p.evaluate("q('.sheet-body input').scrollLeft=200")
        await drag(ix, iy, -90, 0); assert abs(await p.evaluate("q('.sheet-body input').scrollLeft") - 282) < 2, '긴 글이 손을 따라 흐르지 않는다'
        await touch('End'); await p.close()

        # 좁은 화면에서는 키가 놓인 판이 흐른다. 민 손, 멈춘 손은 키를 누르지 않고 조금 구른 손은 누른다.
        p = await fresh(); touch, middle = await fingers(p)
        await p.evaluate("patch({deck:{...s.deck,pages:3,page:0}})"); await p.set_viewport_size(dict(width=390, height=700)); await p.wait_for_timeout(350)
        press = lambda: p.evaluate("sent('press').length")
        keys = await p.evaluate("roles.taps.map(c=>`[data-cell=\"${c}\"]`)")
        async def show(cap): await p.evaluate("s=>new Promise(done=>{q(s).scrollIntoView({block:'center'});setTimeout(done,180)})", cap); return (await middle(cap))[:2]
        cap = keys[2]; kx, ky = await show(cap); before = await seat('.viewport')
        await drag(kx, ky, 0, -40); await touch('End'); await p.wait_for_timeout(60)
        assert await press() == 0 and abs(await seat('.viewport') - before - 32) < 1.5 and not await p.evaluate("q('[data-pressed]')"), '키에서 시작해 판을 밀었다'
        kx, ky = await show(cap); await drag(kx, ky, 0, 10, rest=0); await touch('End'); assert await press() == 1, '조금 구른 손의 키'
        await p.wait_for_timeout(200); assert abs(await seat('.viewport') - before) < 4, '누른 손이 판을 미끄러뜨렸다'
        # 다른 손이 얹혀 있으면 구르는 대로 알려 온다. 판이 조금 따라왔어도 누른 것이고, 놓은 뒤에 미끄러지지 않는다.
        hand = (*(await middle('.app-context'))[:2], 14, 1); kx, ky = await show(cap)
        await touch('Start', hand); await p.wait_for_timeout(80); begin = time.time() - .06; await touch('Start', hand, (kx, ky, 14, 0), at=begin)
        for i in range(1, 4): await touch('Move', hand, (kx, ky - 3.5 * i, 14, 0), at=begin + .012 * i); await p.wait_for_timeout(18)
        await touch('End', (kx, ky - 10.5, 14, 0), at=begin + .04); assert await press() == 2, '두 손일 때 조금 구른 손의 키'
        await p.wait_for_timeout(200); assert abs(await seat('.viewport') - before) < 4, ('누른 손이 판을 미끄러뜨렸다', await seat('.viewport') - before); await touch('End')
        kx, ky = await show(cap); await touch.flick(kx, ky, 0, -60)
        places = [await seat('.viewport') for _ in range(2)]; assert places[1] > places[0], '미끄러지지 않는다'
        spot = await p.evaluate("(()=>{const b=q('.viewport').getBoundingClientRect(),r=qa('.cap[data-phase=ready]').map(c=>c.getBoundingClientRect()).find(r=>r.top>b.top+20&&r.bottom<b.bottom-60);return [r.x+r.width/2,r.y+r.height/2]})()")
        await touch('Start', spot); assert not await p.evaluate("q('[data-pressed]')"); await touch('End'); held = await seat('.viewport'); await p.wait_for_timeout(120)
        assert await press() == 2 and await seat('.viewport') == held, '흐르는 판을 멈춘 손이 키를 눌렀다'
        await touch('Start', spot); await touch('End'); assert await press() == 3 or await p.evaluate("([x,y])=>!document.elementFromPoint(x,y).closest('.cap')", spot), '멈춘 다음의 키'
        # 고치는 동안에도 위아래로 민 손은 판을 민다. 칸은 잠깐 누르고 있거나 옆으로 끌면 집히고, 판이 흘러도 손가락 밑에 남는다.
        await p.evaluate("patch({edit:{...s.edit,active:true,actions}})"); await p.wait_for_timeout(200)
        board = lambda: seat('.viewport'); swaps = lambda: p.evaluate("JSON.stringify(sent('edit.swap').map(e=>[e.a,e.b]))"); shut = lambda: p.evaluate("q('.sheet').hidden")
        async def top(to=0): await p.evaluate("to=>new Promise(done=>{q('.viewport').scrollTop=to;setTimeout(done,180)})", to); return (await middle('[data-cell="1"]'))[:2]
        async def held():
            # 집은 칸과 그 한가운데
            await seat(); return await p.evaluate("(()=>{const c=q('.cap.moving');if(!c)return null;const b=c.getBoundingClientRect();return [+c.dataset.cell,b.x+b.width/2,b.y+b.height/2]})()")
        async def near(cell, x, y, why): got = await held(); assert got and got[0] == cell and abs(got[1] - x) < 2 and abs(got[2] - y) < 2, (why, got, (cell, x, y))
        kx, ky = await top(); await drag(kx, ky, 0, -60); assert await held() is None and abs(await board() - 52) < 1.5, ('칸에서 판을 밀 수 없다', await board())
        await p.wait_for_timeout(320); assert await held() is None, '판을 밀던 손이 칸을 집었다'
        await touch('End'); kx, ky = await top(); await drag(kx, ky, 0, 40); await p.wait_for_timeout(320); assert await board() == 0 and await held() is None, '끝에서 더 밀던 손이 칸을 집었다'
        await touch('End'); kx, ky = await top(); await touch.flick(kx, ky + 30, 0, -70); going = [await board() for _ in range(2)]; assert going[1] > going[0], '고치는 판이 미끄러지지 않는다'
        await touch('Start', (kx, 380)); await touch('End'); await p.wait_for_timeout(60); assert await shut() and await swaps() == '[]', '판을 밀거나 멈춘 손이 칸을 골랐다'
        kx, ky = await top(); feels = await p.evaluate("sent('feel').length"); await touch('Start', (kx, ky)); await p.wait_for_timeout(150); assert await held() is None; await p.wait_for_timeout(220); await near(1, kx, ky, '눌러도 집히지 않는다')
        assert await p.evaluate("sent('feel').length") == feels + 1, '집은 것을 손끝에 알리지 않는다'
        for dy in (20, 60, 100): await touch('Move', (kx, ky + dy))
        await near(1, kx, ky + 100, '집은 칸이 따라오지 않는다'); assert await board() == 0; await touch('End'); assert await swaps() == '[[1,3]]' and await shut()
        kx, ky = await top()
        await touch('Start', (kx, ky))
        for i in range(1, 6): await touch('Move', (kx + 40 * i, ky + 2 * i))
        await near(1, kx + 200, ky + 10, '옆으로 끌어도 집히지 않는다'); assert await board() == 0; await touch('End'); assert await swaps() == '[[1,3],[1,2]]'
        # 집은 채 판의 끝으로 가져가면 판이 끝까지 흐르고 거기에 놓을 수 있다. 되돌아오면 거꾸로 흐른다.
        kx, ky = await top(); edge = await p.evaluate("q('.viewport').getBoundingClientRect().bottom") - 8; far = await p.evaluate("q('.viewport').scrollHeight-q('.viewport').clientHeight")
        await touch('Start', (kx, ky)); await p.wait_for_timeout(360); await touch('Move', (kx, ky + 60)); await touch('Move', (kx, edge)); last = 0
        for _ in range(60):
            await near(1, kx, edge, '흐르는 판이 집은 칸을 데려갔다'); now = await board(); assert now >= last; last = now
            if now > far - 1: break
            await p.wait_for_timeout(60)
        assert last > far - 1, ('집은 칸으로 판의 끝까지 갈 수 없다', last, far); assert await p.evaluate("q('.drop')?.dataset.cell") == '11'
        await p.wait_for_timeout(150); assert await board() < far + 1, ('판이 끝을 지나 흐른다', await board(), far)
        await touch('Move', (kx, edge - 100)); await p.wait_for_timeout(60); there = await board(); await p.wait_for_timeout(120); assert await board() == there, '가운데로 돌아와도 판이 흐른다'
        await touch('Move', (kx, edge)); await touch('End'); assert await swaps() == '[[1,3],[1,2],[1,11]]' and await held() is None
        # 집은 칸은 판을 밀지 않는다. 끝에서 멀리 벗어난 손가락도 판을 흐르게 하지 않고, 끝으로 돌아오면 흐른다.
        kx, ky = await p.evaluate("()=>new Promise(done=>{const v=q('.viewport'),c=q('[data-cell=\"5\"]');c.scrollIntoView({block:'center'});setTimeout(()=>{const b=c.getBoundingClientRect();done([b.x+b.width/2,b.y+b.height/2])},180)})")
        roof, there = await p.evaluate("q('.viewport').getBoundingClientRect().top"), await board(); assert roof > 70 and ky - roof > 110 and there > 60, (roof, ky, there)
        await touch('Start', (kx, ky)); await p.wait_for_timeout(360); await near(5, kx, ky, '판의 가운데에서 집은 칸')
        for dy in (20, 45, -20, -45, 0): await touch('Move', (kx, ky + dy)); assert await board() == there, ('집은 칸이 판을 밀었다', dy, there, await board())
        await touch('Move', (kx, roof - 60)); await p.wait_for_timeout(200); assert await board() == there, ('끝에서 벗어난 손이 판을 흐르게 한다', there, await board())
        await touch('Move', (kx, roof - 30)); await p.wait_for_timeout(200); assert await board() < there - 10, '끝으로 돌아온 칸'; await touch('Cancel')
        # 끝에 대고 있어도 다른 손이 미는 동안에는 그 손을 따르고, 그 손이 쉬면 다시 흐른다. 놓으면 선다.
        kx, ky = await top(); hold = (kx, edge, 14, 0); ox = await p.evaluate("(()=>{const b=q('[data-cell=\"2\"]').getBoundingClientRect();return b.x+b.width/2})()")
        await touch('Start', (kx, ky, 14, 0)); await p.wait_for_timeout(360); await touch('Move', (kx, ky + 60, 14, 0)); await touch('Move', hold); await p.wait_for_timeout(400); assert await board() > 60
        await touch('Start', hold, (ox, ky, 14, 1)); marks = []
        for i in range(1, 9):
            await touch('Move', hold, (ox, ky + 12.5 * i, 14, 1)); await p.wait_for_timeout(8)
            if i in (2, 8): marks.append(await board())
        assert abs(marks[0] - marks[1] - 75) < 4, ('흐르는 판을 다른 손으로 밀 수 없다', marks); await p.wait_for_timeout(350); assert await board() > marks[1] + 20, '손이 쉬어도 판이 다시 흐르지 않는다'
        await touch('End'); await p.wait_for_timeout(60); there = await board(); await p.wait_for_timeout(150); assert await board() == there, '놓은 뒤에도 판이 흐른다'
        await p.evaluate("events.splice(0,events.length,...events.filter(e=>e.t!=='edit.swap'),...[[1,3],[1,2],[1,11]].map(([a,b])=>({t:'edit.swap',a,b})))")
        # 집은 손가락이 손바닥으로 자라면 도로 놓는다. 판이 흘러 손가락이 칸 사이에 왔으면 놓아도 아무 일이 없다.
        kx, ky = await top(); await touch('Start', (kx, ky, 14, 0)); await p.wait_for_timeout(360); await touch('Move', (kx, ky + 90, 14, 0)); assert await held(); await touch('Move', (kx, ky + 100, 80, 0)); assert await held() is None, '손바닥이 칸을 들고 있다'; await touch('End')
        kx, ky = await top(); low = await p.evaluate("q('[data-cell=\"1\"]').getBoundingClientRect().bottom") - 3; await touch('Start', (kx, low)); await p.wait_for_timeout(360); await p.evaluate("q('.viewport').scrollTop=8"); await near(1, kx, ky, '옮겨 놓은 판이 집은 칸을 데려갔다')
        await touch('End'); await p.wait_for_timeout(60); assert await shut() and await swaps() == '[[1,3],[1,2],[1,11]]', ('칸 사이에 놓은 칸', await swaps())
        # 집고 있는 동안 다른 손으로 판을 밀어도 된다. 다른 칸까지 갔다가 제자리로 돌아온 칸과 오래 얹힌 손은 아무것도 하지 않는다.
        kx, ky = await top(); other = await p.evaluate("(()=>{const b=q('[data-cell=\"4\"]').getBoundingClientRect();return [b.x+b.width/2,b.y+20]})()"); hold = (kx, ky, 14, 0)
        await touch('Start', hold); await p.wait_for_timeout(360)
        await touch('Start', hold, (*other, 14, 1))
        for i in range(1, 9): await touch('Move', hold, (other[0], other[1] - 20 * i, 14, 1)); await p.wait_for_timeout(8)
        assert abs(await board() - 152) < 2.5, ('집은 동안 다른 손으로 밀 수 없다', await board()); await near(1, kx, ky, '다른 손이 민 판이 집은 칸을 데려갔다')
        await p.wait_for_timeout(120); await touch('End', (other[0], other[1] - 160, 14, 1)); await p.evaluate("q('.viewport').scrollTop=0"); await near(1, kx, ky, '옮겨 놓은 판이 집은 칸을 데려갔다')
        await touch('End'); await p.wait_for_timeout(60); assert await shut() and await swaps() == '[[1,3],[1,2],[1,11]]', ('제자리로 돌아온 칸', await swaps())
        # 다른 손이 밀고 있는 판에 닿은 손. 닿은 뒤로 칸이 흘러갔으면 떼어도 고르지 않고, 머물러도 집지 않는다.
        for stay in (0, 400):
            (kx, ky), (ox, oy, *_) = await top(), await middle('[data-cell="4"]'); await touch('Start', (ox, oy, 14, 1))
            for i in range(1, 4): await touch('Move', (ox, oy - 6 * i, 14, 1)); await p.wait_for_timeout(8)
            await touch('Start', (ox, oy - 18, 14, 1), (kx, ky, 14, 0))
            for i in range(1, 5): await touch('Move', (ox, oy - 18 - 6 * i, 14, 1), (kx, ky, 14, 0)); await p.wait_for_timeout(8)
            await p.wait_for_timeout(stay); assert await held() is None and await board() > 25, ('흘러간 칸을 집었다', await board())
            await touch('End', (kx, ky, 14, 0)); assert await shut() and await held() is None, ('흘러간 칸을 골랐다', stay); await p.wait_for_timeout(120); await touch('End')
        kx, ky = await top(); await touch('Start', (kx, ky)); await p.wait_for_timeout(1600); await touch('End'); assert await shut(), '오래 얹힌 손이 칸을 골랐다'
        # 멀리 끌었다가 제자리로 돌아온 칸은 다른 칸에 닿지 않았어도 도로 놓은 것이다.
        size = await p.evaluate("q('[data-cell=\"1\"]').getBoundingClientRect().height"); assert size / 2 > 60, size
        await touch('Start', (kx, ky)); await p.wait_for_timeout(340)
        for dy in (20, 52, 20, 0): await touch('Move', (kx, ky + dy)); await seat(); assert not await p.evaluate("q('.drop')")
        await touch('End'); await p.wait_for_timeout(60); assert await shut() and await swaps() == '[[1,3],[1,2],[1,11]]', '멀리 끌었다가 도로 놓은 칸을 골랐다'
        # 칸 사이의 틈을 스친 다른 손끝은 기다리던 손을 밀어내지 않는다. 집히기도 하고, 떼면 고르기도 한다.
        gap = await p.evaluate("(()=>{const a=q('[data-cell=\"1\"]').getBoundingClientRect(),b=q('[data-cell=\"3\"]').getBoundingClientRect();return [a.left+20,(a.bottom+b.top)/2]})()"); assert await p.evaluate("([x,y])=>document.elementFromPoint(x,y)===q('.keys')", gap)
        for wait in (300, 0):
            await touch('Start', (kx, ky, 14, 0)); await p.wait_for_timeout(60); await touch('Start', (kx, ky, 14, 0), (*gap, 14, 1)); await p.wait_for_timeout(30); await touch('End', (*gap, 14, 1)); await p.wait_for_timeout(wait)
            if wait: await near(1, kx, ky, '틈을 스친 손이 집으려던 칸을 놓치게 했다'); await touch('Cancel')
            else: await touch('End'); await p.wait_for_timeout(60); assert await p.evaluate("q('.sheet').dataset.page==='edit'&&!q('.sheet').hidden"), '틈을 스친 손이 고르던 칸을 놓치게 했다'; await p.keyboard.press('Escape'); await p.wait_for_timeout(350)
        # 머리띠의 줄 수가 달라져 칸 자리가 통째로 오르내려도 집은 칸은 손가락 밑에 남는다. 놓이는 칸은 그때 손가락 밑에 있는 칸이다.
        low = "patch({deck:{...s.deck,modes:[],pages:1}})"; kx, ky = await top(); await touch('Start', (kx, ky)); await p.wait_for_timeout(340); await touch('Move', (kx, ky + 30)); await near(1, kx, ky + 30, '집은 칸')
        roof = await p.evaluate("q('.keys').getBoundingClientRect().top"); await p.evaluate(low); await seat(); by = roof - await p.evaluate("q('.keys').getBoundingClientRect().top"); assert by > 24, by; await near(1, kx, ky + 30, '낮아진 머리띠가 집은 칸을 데려갔다')
        await p.evaluate("patch({deck:s.deck})"); await seat(); await near(1, kx, ky + 30, '높아진 머리띠가 집은 칸을 데려갔다'); await touch('Cancel')
        # 머리띠 위에서 놓으면 그 밑에 제자리가 있어도 아무 일이 없다.
        await p.wait_for_timeout(300); up = await p.evaluate("q('[data-cell=\"1\"]').getBoundingClientRect().top"); await touch('Start', (kx, up + 10)); await p.wait_for_timeout(340); await p.evaluate("q('.viewport').scrollTop=50"); await seat(); assert await held()
        await touch('Move', (kx, up - 22)); await touch('End')      # 끝에 머물면 판이 흘러 제자리가 내려온다. 그 전에 뗀다.
        there, over = await p.evaluate("([x,y])=>[q('.viewport').scrollTop,!q('.viewport').contains(document.elementFromPoint(x,y))]", [kx, up - 22]); assert there > 26 and over, ('머리띠 밑의 제자리', there, over)
        await p.wait_for_timeout(60); assert await shut() and await swaps() == '[[1,3],[1,2],[1,11]]', '머리띠 위에 놓은 칸을 골랐다'
        # 손가락이 든 칸을 마우스의 누름이 떨어뜨리지 않는다.
        kx, ky = await top(); mx, my, *_ = await middle('[data-cell="4"]'); await touch('Start', (kx, ky)); await p.wait_for_timeout(340); await touch('Move', (kx, ky + 20)); await p.mouse.click(mx, my); await near(1, kx, ky + 20, '마우스가 든 칸을 떨어뜨렸다')
        await touch('Cancel'); assert await shut() and await swaps() == '[[1,3],[1,2],[1,11]]'; kx, ky = await top()
        await touch('Start', (kx, ky)); await p.wait_for_timeout(60); await touch('End'); assert await p.evaluate("q('.sheet').dataset.page==='edit'&&!q('.sheet').hidden"), '칸을 고를 수 없다'
        feels = await p.evaluate("sent('feel').length"); await p.wait_for_timeout(330); assert await held() is None and await p.evaluate("sent('feel').length") == feels, '이미 뗀 손이 칸을 집었다'
        await p.close()
        # 마우스는 휠로 밀 수 있으므로 어디로 끌어도 칸을 집는다.
        p = await fresh(); await p.evaluate("patch({edit:{...s.edit,active:true,actions}})"); await p.set_viewport_size(dict(width=390, height=700)); await p.wait_for_timeout(350)
        a, b = await p.locator('[data-cell="1"]').bounding_box(), await p.locator('[data-cell="3"]').bounding_box(); await p.mouse.move(a['x'] + 60, a['y'] + 60); await p.mouse.down()
        await p.mouse.move(b['x'] + 60, b['y'] + 60, steps=5); await p.mouse.up(); assert await p.evaluate("JSON.stringify(sent('edit.swap').map(e=>[e.a,e.b]))") == '[[1,3]]'
        # 움직였다는 소식 없이 다른 칸에서 떼었다고 온 단추는 아무것도 옮기지 않는다.
        raw = await p.context.new_cdp_session(p)
        for kind, at in (('mousePressed', a), ('mouseReleased', b)): await raw.send('Input.dispatchMouseEvent', dict(type=kind, x=at['x'] + 60, y=at['y'] + 60, button='left', clickCount=1))
        assert await p.evaluate("sent('edit.swap').length===1&&q('.sheet').hidden"), '집지 않은 칸이 옮겨졌다'
        await p.mouse.wheel(0, 200); await p.wait_for_timeout(200); assert await p.evaluate("q('.viewport').scrollTop") > 100
        await p.close()

        # 가려진 설정은 열리지 않는다. 다른 손이 공통 도구 안에 있어도 음량을 끌 수 있다. 조작부를 덮는 판이 오면 거기서 끝난다.
        p = await fresh(); touch, middle = await fingers(p)
        await open_drawer(p)
        vx, vy, *_ = await middle('.fader'); sx, sy, *_ = await middle('.drawer-head h2'); count = lambda: p.evaluate("sent('volume').length")
        at = [vx, vy, 14, 0]; await touch('Start', at)
        async def pull(to):
            for i in range(1, 4): await touch('Move', (at[0] + (to - at[0]) * i / 3, vy, 14, 0)); await p.wait_for_timeout(20)
            at[0] = to
        await pull(vx + 30); n = await count(); assert n
        await touch('Start', tuple(at), (sx, sy, 14, 1)); await touch('End', (sx, sy, 14, 1)); assert await p.evaluate("q('.sheet').hidden && !q('.drawer').hidden")
        await pull(vx + 60); assert await count() > n and await p.evaluate("!!q('.fader.dragging')"), '다른 손에 끌던 음량이 끊겼다'
        n = await count(); await pull(vx + 20); assert await count() > n, '다른 손을 떼자 끌던 음량이 끊겼다'
        await touch('End'); assert await p.evaluate("sent('volume').at(-1).final===true&&!q('.fader.dragging')")
        await p.wait_for_timeout(300); at[0] = vx; await touch('Start', at); await pull(vx + 30)
        await p.evaluate("data=>patch({incoming:data})", mock['preview']); n = await count()
        assert await p.evaluate("!!q('.rail').closest('[inert]')&&!q('.fader.dragging')"); await pull(vx + 60); await touch('End'); assert await count() == n, '덮인 음량 막대가 움직였다'
        # 넓은 창에서는 막대가 흐르는 자리 안에 있지 않다. 비스듬히 끌어도 음량이다.
        await p.evaluate("patch({incoming:null})"); await p.wait_for_timeout(350); await open_drawer(p); await touch('Start', (vx, vy, 14))
        for d in ((6, 12), (24, 30), (40, 34)): await touch('Move', (vx + d[0], vy + d[1], 14)); await p.wait_for_timeout(12)
        await touch('End'); assert await count() > n, '넓은 창에서 비스듬히 끈 음량'
        await p.close()

        # 작은 창에서는 음량 막대도 흐르는 자리 안에 있다. 처음 간 쪽으로 가른다. 위아래로 밀면 자리가 따라오고 음량은 그대로다. 옆으로 밀면 음량만 바뀐다.
        p = await fresh(); touch, middle = await fingers(p); await p.set_viewport_size(dict(width=854, height=318)); await p.wait_for_timeout(350)
        await open_drawer(p)
        count = lambda: p.evaluate("sent('volume').length"); held = lambda: p.evaluate("!!q('.fader.dragging')")
        board = lambda: p.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(q('.rail').scrollTop))))")
        async def bar(): await p.evaluate("new Promise(done=>{q('.fader').scrollIntoView({block:'center'});setTimeout(done,350)})"); return (await middle('.fader'))[:2]
        async def haul(x, y, *way, others=()):
            for dx, dy in way: await touch('Move', *others, (x + dx, y + dy, 14, 0)); await p.wait_for_timeout(12)
        up = ((2, -9), (5, -20), (9, -40), (14, -70), (24, -100)); slant = ((9, -11), (20, -26), (34, -44), (50, -64), (70, -100)); aside = ((9, 3), (20, 6), (40, 12), (60, 30), (60, 70))
        end = await p.evaluate("q('.rail').scrollHeight-q('.rail').clientHeight")
        for way in (up, slant):
            x, y = await bar(); there = await board(); assert end > there + 20 and there > 120
            await touch('Start', (x, y, 14, 0)); assert await held(); await haul(x, y, *way); assert not await held(), '민 손이 음량 막대를 붙들고 있다'
            assert abs(await board() - min(end, there + 92)) < 1.5, ('막대 위에서 민 자리', there, await board(), end)
            await p.wait_for_timeout(80); await touch('End'); assert await count() == 0, '자리를 미는 손이 음량을 바꿨다'
        x, y = await bar(); there = await board(); await touch('Start', (x, y, 14, 0)); await haul(x, y, *aside); assert await held()
        await touch('End'); assert await count() > 1 and await p.evaluate("sent('volume').at(-1).final"), '옆으로 끈 음량'; assert await board() == there, '음량을 끄는 손이 자리를 밀었다'
        # 끌고 있는 동안 다른 손으로 자리를 밀 수 있다. 얹혀만 있는 동안 다른 손이 막대를 밀어 갔으면 그 손은 음량을 바꾸지 않는다.
        x, y = await bar(); there = await board(); other = (x - 95, y - 65); await touch('Start', (x, y, 14, 0)); await haul(x, y, *aside[:3]); n = await count()
        await touch('Start', (x + 40, y + 12, 14, 0), (*other, 14, 1))
        for i in range(1, 7): await touch('Move', (x + 40 + 5 * i, y + 12, 14, 0), (other[0], other[1] + 15 * i, 14, 1)); await p.wait_for_timeout(12)
        assert abs(await board() - there + 82) < 1.5 and await count() > n, ('음량을 끄는 동안 다른 손이 민 자리', there, await board(), n, await count()); await p.wait_for_timeout(80); await touch('End')
        x, y = await bar(); n = await count(); await touch('Start', (x, y, 14, 0)); await touch('Start', (x, y, 14, 0), (*other, 14, 1))
        for i in range(1, 7): await touch('Move', (x, y, 14, 0), (other[0], other[1] + 15 * i, 14, 1)); await p.wait_for_timeout(12)
        for d in (9, 24, 50): await touch('Move', (x + d, y, 14, 0), (other[0], other[1] + 90, 14, 1)); await p.wait_for_timeout(12)
        await p.wait_for_timeout(80); await touch('End'); assert await count() == n, '밀려간 막대를 끌었다'
        # 흐르던 자리를 멈추려고 댄 손은 음량을 바꾸지 않는다. 그대로 자리를 밀 수는 있다.
        for way, moves in ((aside[:4], 0), (up, 92)):
            x, y = await bar(); flown = await p.evaluate("new Promise(done=>{const v=q('.rail');v.scrollTop-=20;v.addEventListener('scroll',e=>done(performance.timeOrigin+e.timeStamp),{once:true})})")
            there = await board(); await touch('Start', (x, y + 20, 14, 0), at=flown / 1000 + .03); assert not await held(), ('흐르던 자리를 멈춘 손이 막대를 잡았다', flown, await p.evaluate('performance.timeOrigin+performance.now()'), time.time() * 1000)
            await haul(x, y + 20, *way); assert abs(await board() - min(end, there + moves)) < 1.5, ('멈춘 손이 민 자리', there, await board(), moves)
            await p.wait_for_timeout(80); await touch('End'); assert await count() == n, '흐르던 자리를 멈춘 손이 음량을 바꿨다'
        # 조절할 수 없는 막대 위에서도 자리를 민다.
        await p.evaluate("patch({audio:{...s.audio,output:{...s.audio.output,canVolume:false}}})"); x, y = await bar(); there = await board(); await touch('Start', (x, y, 14, 0)); await haul(x, y, *up); assert abs(await board() - min(end, there + 92)) < 1.5; await p.wait_for_timeout(80); await touch('End'); assert await count() == n
        await p.close()
        print('목록의 흐름 회귀 · 얹힌 손 여섯 자리, 손바닥, 함께 또는 번갈아 미는 두 손가락, 방향, 미끄러짐과 끝, 옮겨진 자리, 놓친 손, 글 상자, 좁은 화면의 키와 편집, 불러오기 중 음량 취소, 작은 창에서 막대 위로 민 손과 끈 손 통과')

    async def reach():
        # 작은 창에서 넘치는 상자는 보이는 어디를 잡고 밀어도 따라온다. 잡을 수 없는 곳이 있으면 그 너머의 것에 손이 닿지 않는다. 차례를 바꾸는 손잡이만 제 할 일이 있다.
        async def sized(w, h):
            p = await fresh(); touch, _ = await fingers(p); await p.set_viewport_size(dict(width=w, height=h)); await p.wait_for_timeout(300); done = 0
            async def pull(what):
                """상자마다 처음과 가운데와 끝에서 잡는다. 앞에서 잡아 본 단추는 다시 잡지 않는다. 음량 막대는 빠뜨리지 않는다."""
                nonlocal done
                boxes = await p.evaluate("""()=>{window.tried=new Set;window.boxes=qa('*').filter(el=>{const r=el.getBoundingClientRect();return !el.closest('.departure,[inert]')&&el.scrollHeight>el.clientHeight+1&&/auto|scroll/.test(getComputedStyle(el).overflowY)
                  &&Math.min(innerWidth,r.right)-Math.max(0,r.left)>12&&Math.min(innerHeight,r.bottom)-Math.max(0,r.top)>12});return boxes.length}""")
                for i, part in itertools.product(range(boxes), (0, .5, 1)):
                    place, end, points = await p.evaluate("""([i,part])=>{const el=boxes[i],end=el.scrollHeight-el.clientHeight;el.scrollTop=end*part;
                      const r=el.getBoundingClientRect(),[l,t,g,b]=[Math.max(0,r.left),Math.max(0,r.top),Math.min(innerWidth,r.right),Math.min(innerHeight,r.bottom)];
                      const good=([x,y])=>{const at=document.elementFromPoint(x,y);return at&&el.contains(at)&&!at.closest('.step-grip')};
                      const must=(part?[]:[[l+6,(t+b)/2],[g-6,(t+b)/2],[(l+g)/2,t+8],[(l+g)/2,b-8]]).filter(good),more=[];
                      for(const c of el.querySelectorAll('button,input,select,.fader')){const q=c.getBoundingClientRect(),at=[(Math.max(q.left,l)+Math.min(q.right,g))/2,(Math.max(q.top,t)+Math.min(q.bottom,b))/2];
                        if(tried.has(c)||q.right<l+4||q.left>g-4||q.bottom<t+4||q.top>b-4||!good(at))continue;tried.add(c);(c.matches('.fader')?must:more).push(at)}
                      const every=Math.max(1,more.length/8);return [el.scrollTop,end,[...must,...more.filter((_,n)=>!n||Math.floor(n/every)!==Math.floor((n-1)/every))]]}""", [i, part])
                    assert points or part, (w, h, what, i, '잡을 데가 없다')
                    for x, y in points:
                        up = y > 90 if part < 1 else y > h - 70; start = min(place, max(end - 60, 0)) if up else max(place, min(60, end))
                        was = await p.evaluate("([i,at])=>(boxes[i].scrollTop=at,boxes[i].scrollTop)", [i, start])
                        await touch('Start', (x, y, 12)); await touch('Move', (x, y - 60 if up else y + 60, 12))
                        now = await p.evaluate("i=>new Promise(d=>requestAnimationFrame(()=>requestAnimationFrame(()=>d(boxes[i].scrollTop))))", i); await touch('End'); done += 1
                        assert (now - was) * (1 if up else -1) > min(end - was if up else was, 50) - 2, (w, h, what, part, round(x), round(y), was, now, end)
                return boxes
            await pull('덱')
            await p.set_viewport_size(dict(width=w,height=min(440,h)))
            await p.wait_for_timeout(320)
            await open_drawer(p)
            assert await pull('공통 도구') and await p.evaluate("tried.has(q('.fader')) && tried.has(q('.capture'))"), '끝까지 보지 않았다'
            await close_drawer(p)
            await p.set_viewport_size(dict(width=w,height=h))
            await p.wait_for_timeout(320)
            for tool in ('library', 'settings'):
                await p.locator(f'[data-opens={tool}]').evaluate('b=>b.click()'); await p.wait_for_timeout(300); assert await pull(tool); await p.keyboard.press('Escape'); await p.wait_for_timeout(200)
            await p.evaluate("patch({edit:{...s.edit,active:true,actions}})"); await p.wait_for_timeout(300); assert await pull('편집'); await p.evaluate("q('[data-cell=\"2\"]').click()"); await p.wait_for_timeout(300); await pull('키 편집')
            did = await p.evaluate("events.map(e=>e.t).filter(t=>!['ready','drawn','feel'].includes(t)).join()"); assert not did, ('민 손이 누르기도 했다', did)
            await p.close(); return done
        print('손이 닿는 자리 회귀 · 손짓 ' + ' + '.join(map(str, await asyncio.gather(sized(390, 700), sized(854, 534)))) + ' 통과')

    async def doubled():
        # 두 번 두드리는 손은 흔하다. 첫 누름이 화면을 바꿔 놓았으면 둘째부터는 그 자리에 온 것을 누르지 않는다. 그대로 남아 있는 단추는 거듭 누른 것이다.
        p = await fresh(); touch, middle = await fingers(p)
        count = lambda name: p.evaluate("t=>sent(t).length", name)
        page = lambda: p.evaluate("q('.sheet').hidden?'':q('.sheet').dataset.page")
        async def tap(x, y, times=1, gap=70, step=2, begin=None):
            # 검사하는 PC가 바빠도 두드리는 빠르기는 같도록 때를 적어 보낸다. step은 둘째부터 옆으로 옮겨 짚는 거리다. 뗀 때를 돌려준다.
            begin = begin or time.time()
            for i in range(times):
                if i: await p.wait_for_timeout(gap)
                now = begin + i * (gap + 20) / 1000; await touch('Start', (x + step * i, y, 14), at=now); await p.wait_for_timeout(20); await touch('End', at=now + .02)
            return now + .02
        async def settings(): await p.locator('.tools .settings').tap(); await p.wait_for_timeout(350); assert await page() == 'settings'
        # 프레임 사이 칸을 벗어났다가 돌아오면 브라우저가 합쳐 보낸 중간 좌표만으로도 취소한다.
        x, y, width, _ = await middle('[data-cell="9"]')
        await p.evaluate("""width => addEventListener('pointermove', e => {
          const outside = new PointerEvent('pointermove', {clientX:e.clientX+width, clientY:e.clientY, pointerId:e.pointerId});
          Object.defineProperty(e, 'getCoalescedEvents', {value: () => [outside,e]});
          window.batched = true;
        }, {capture:true, once:true})""", width)
        await touch('Start', (x, y, 14)); await touch('Move', (x + 24, y, 14)); await touch('End')
        assert await p.evaluate('window.batched') and await count('press') == 0, '프레임 사이 칸을 벗어난 손'
        # '닫기' 밑에는 키가 있다. 몇 번을 두드려도, 도구로 연 판이든 무엇이든, 그 키는 눌리지 않는다.
        await settings(); x, y, *_ = await middle('.sheet-header .tool')
        for times in (2, 3, 4):
            if times > 2: await settings()
            await tap(x, y, times); assert await page() == '' and await count('press') == 0, ('닫기를 두드린 손이 키를 눌렀다', times)
            assert await p.evaluate("([x,y])=>document.elementFromPoint(x,y).closest('.cap')?.dataset.cell", [x, y]) == '4'
        # 둘째가 미끄러져 딴 데서 떨어졌어도 셋째는 그때부터 센다.
        await settings(); first = await tap(x, y); await p.wait_for_timeout(60)
        await touch('Start', (x, y, 14), at=first+.06)
        for i in (1, 2, 3): await touch('Move', (x - 30 * i, y, 14), at=first+.06+i*.02); await p.wait_for_timeout(20)
        await touch('End', at=first+.14); await p.wait_for_timeout(180); await tap(x, y, begin=first+.32); assert await page() == '' and await count('press') == 0, '미끄러진 둘째 다음의 셋째'
        await p.wait_for_timeout(300); await tap(x, y); assert await count('press') == 1, '두드리기를 마친 다음의 키'
        # 키의 둥근 모서리 밖은 브라우저에게는 빈 데지만 그 키의 자리다. 거기를 빠르게 거듭 눌러도 누를 때마다 일한다.
        l, t = await p.evaluate("()=>{const r=q('[data-cell=\"9\"]').getBoundingClientRect();return [r.left+3,r.top+3]}"); assert await p.evaluate("([x,y])=>document.elementFromPoint(x,y).matches('.keys')&&document.elementFromPoint(x+4,y).matches('.keys')", [l, t])
        n = await count('press'); await tap(l, t, 3); assert await count('press') == n + 3, '모서리를 거듭 누른 키'; await p.wait_for_timeout(300)
        # 다른 손은 기다리지 않는다. 판을 닫자마자 다른 자리의 키와 조작부를 누를 수 있다.
        (kx, ky, *_), (mx, my, *_) = await middle('[data-cell="9"]'), await middle('.tools .library')
        for at, name in (((kx, ky), 'press'), ((mx, my), 'library')):
            await settings(); n = await count(name); await tap(x, y); await tap(*at)
            if name == 'library':
                assert await page() == 'library'
                await p.keyboard.press('Escape')
            else:
                assert await page() == '' and await count(name) == n + 1, ('판을 닫은 다음의 다른 손', name)
            await p.wait_for_timeout(300)
        # 편집을 마치면 마지막 열의 키가 넓어진다. 느긋하게 세 번 두드리는 손도 있다. 둘째를 거른 까닭이
        # 무엇이든(막 나타난 자리여도) 셋째는 둘째가 떨어진 때부터 센다.
        for label, name, gaps in (('저장', 'edit.commit', (20, 60)), ('변경 취소', 'edit.discard', (120, 200))):
            await p.evaluate("patch({edit:{...s.edit,active:true,actions}})"); await p.wait_for_timeout(300)
            x, y = await p.evaluate("t=>{const r=qa('.bottom button').find(b=>b.textContent===t).getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]}", label)
            end = await tap(x, y); assert await count(name) == 1; await p.evaluate("patch({edit:s.edit})"); assert await p.evaluate("q('.drawer').hidden && !!q('.drawer-toggle')"), label; prior = await count('press')
            for gap in gaps: await p.wait_for_timeout(gap); end = await tap(x, y, begin=end + gap / 1000)
            assert await count('capture') == 0 and await count('press') == prior and await count(name) == 1, (label, '두드린 손이 화면을 찍었다'); await p.wait_for_timeout(300)
        await open_drawer(p)
        await p.locator('button.capture').tap()
        assert await count('capture') == 1
        await close_drawer(p)
        # 묻는 줄은 누른 단추의 자리에 뜬다. 두드린 손도, 마우스의 두 번 누르기도 '예'가 되지 않는다.
        await settings(); at = "t=>{const b=qa('.sheet-body button').findLast(b=>b.textContent===t);b.scrollIntoView({block:'center'});const r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]}"
        for how in ('손가락', '마우스'):
            x, y = await p.evaluate(at, '등록 해제'); await p.wait_for_timeout(200)
            if how == '손가락': await tap(x, y, 3)
            else: await p.mouse.click(x, y, click_count=3, delay=20)
            assert await p.evaluate("!!q('.sheet .confirming')") and await count('host.forget') == 0, how
            # 뜬 줄의 '예'를 바로 눌러도 그렇다. 알아볼 만큼 지나면 받는다.
            await p.wait_for_timeout(300); x, y = await p.evaluate(at, '취소'); await tap(x, y); assert await p.evaluate("!q('.sheet .confirming')"), how; await p.wait_for_timeout(300)
        # 켜고 끄는 단추를 두 번 두드렸다. 답이 온 뒤의 둘째는 도로 끄지 않는다.
        x, y = await p.evaluate("(()=>{const b=q('.sheet-body [role=switch]');b.scrollIntoView({block:'center'});const r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()"); await p.wait_for_timeout(200)
        n = await count('pref'); await tap(x, y); await soon(p, "sent('pref').length===%d" % (n + 1), '스위치가 듣지 않는다'); key = await p.evaluate("sent('pref').at(-1).key")
        await p.evaluate("key=>patch({prefs:{...s.prefs,[key]:!s.prefs[key]}})", key); await tap(x, y); assert await count('pref') == n + 1, '두 번 두드린 스위치가 도로 뒤집혔다'
        await p.wait_for_timeout(300); await tap(x, y); assert await count('pref') == n + 2
        await p.keyboard.press('Escape'); await p.wait_for_timeout(300)
        # 도구를 두 번 두드리면 열린 채로 남고, 알아본 다음에 누르면 닫힌다. 홈도 같다.
        x, y, *_ = await middle('.tools .library'); await tap(x, y, 2); assert await page() == 'library', '두 번 두드린 도구가 판을 도로 닫았다'
        await p.wait_for_timeout(300); await tap(x, y); assert await page() == ''; await p.wait_for_timeout(300)
        # 빗나간 누름을 바로잡는 손은 두드리는 손이 아니다. 곁에 나란히 있던 단추를 똑바로 짚으면 바로 듣는다. 틈에 댄 손과 그사이 모습이 바뀐 단추는 그렇지 않다.
        (lx, y, lw, _), (hx, *_) = await middle('.tools .library'), await middle('.tools .history'); a, b = lx + lw / 2 - 6, hx - lw / 2 + 6; assert 12 < b - a < 30
        await tap(a, y, 2, step=(b - a) / 2); assert await page() == 'library', '도구 사이의 틈을 두드린 손'; await p.wait_for_timeout(300); await tap(a, y); assert await page() == ''; await p.wait_for_timeout(300)
        await tap(a, y, 2, step=b - a); assert await page() == 'history', '빗나간 도구를 바로잡은 손'; await p.wait_for_timeout(300); await tap(b, y); assert await page() == ''; await p.wait_for_timeout(300)
        # 첫 누름의 답이 와서 다시 그려진 목록에서도, 모드 띠에서도 그렇다.
        await p.evaluate("patch({prefs:{...s.prefs,theme:'auto'}})"); await settings(); await p.evaluate("q('.sheet-body').scrollTop=0"); await p.wait_for_timeout(200)
        a, b, y = await p.evaluate("(()=>{const [a,b]=['밝게','어둡게'].map(t=>qa('.sheet-body button').find(b=>b.textContent===t).getBoundingClientRect());return [a.right-6,b.left+6,a.top+a.height/2]})()"); n = await count('pref')
        await p.evaluate("window.old=qa('.sheet-body button').find(b=>b.textContent==='어둡게')"); await tap(a, y); await p.evaluate("patch({prefs:{...s.prefs,theme:'light'}})"); assert await p.evaluate("!old.isConnected"); await tap(b, y)
        assert await p.evaluate("n=>sent('pref').slice(n).map(e=>e.value).join()", n) == 'light,dark', '다시 그린 목록에서 바로잡은 손'
        # 첫 누름이 곁의 단추까지 뒤집었으면 그 단추도 앞의 그 단추가 아니다.
        await p.evaluate("patch({prefs:{...s.prefs,theme:'dark'}})"); await p.wait_for_timeout(300); n = await count('pref'); begin = time.time(); await tap(a, y); await p.evaluate("patch({prefs:{...s.prefs,theme:'light'}})"); await tap(b, y)
        assert await p.evaluate("n=>sent('pref').slice(n).map(e=>e.value).join()", n) == 'light' or time.time() - begin > .28, '첫 누름이 뒤집은 곁의 단추'; await p.wait_for_timeout(300)
        await p.evaluate("patch({prefs:s.prefs})"); await p.keyboard.press('Escape'); await p.wait_for_timeout(300)
        opened = "patch({deck:{...s.deck,cause:'asked',app:{...s.deck.app,link:'keys'},modes:s.deck.modes.slice(0,4).map(m=>({...m,open:true})),modeId:s.deck.modes[%d].id}})"; await p.evaluate(opened % 0); await p.wait_for_timeout(300)
        a, b, y = await p.evaluate("(()=>{const [a,b]=qa('.tabs button').slice(1,3).map(b=>b.getBoundingClientRect());return [a.right-6,b.left+6,a.top+a.height/2]})()"); assert b - a < 46
        await tap(a, y); await p.evaluate(opened % 1); await tap(b, y); assert await p.evaluate("sent('mode').map(e=>e.id).join()===[1,2].map(i=>s.deck.modes[i].id).join()"), ('빗나간 모드를 바로잡은 손', await p.evaluate("JSON.stringify(sent('mode'))"))
        # 첫 누름에 그 탭이 걷혀 곁의 탭이 그 자리로 왔으면, 똑바로 짚었어도 두드린 손이다.
        await p.evaluate(opened % 3); await p.wait_for_timeout(300); n = await count('mode'); x = await p.evaluate("qa('.tabs button')[1].getBoundingClientRect().left+20"); first = await p.evaluate("s.deck.modes[0].id")
        await tap(x, y); await p.evaluate((opened % 3).replace('modes.slice(0,4)', 'modes.slice(0,4).filter((_,i)=>i!==1)')); assert await p.evaluate("([x,y])=>document.elementFromPoint(x,y).closest('button')===qa('.tabs button')[0]", [x + 2, y])
        await tap(x + 2, y); assert await count('mode') == n + 1, '두드린 손이 그 자리로 온 모드를 골랐다'; await p.wait_for_timeout(300); await tap(x, y); assert await p.evaluate("sent('mode').at(-1).id") == first
        await p.evaluate("patch({deck:s.deck})"); await p.wait_for_timeout(300)
        x, y, *_ = await middle('.home-button')
        end = await tap(x, y)
        assert await count('home') == 1
        await p.evaluate("patch({deck:{...s.deck,home:homes.home.home,cause:'asked'}})")
        assert (await middle('.home-button'))[0] == x and await p.evaluate("q('.home-button').ariaPressed") == 'true'
        # 렌더링과 위치 확인에 걸린 시간은 두 번째 접촉의 시각에 포함하지 않는다.
        await tap(x, y, begin=end+.07)
        assert await count('home') == 1, '두 번 두드린 홈이 도로 닫혔다'
        await p.wait_for_timeout(300); await tap(x, y); assert await count('home') == 2; await p.evaluate("patch({deck:s.deck})"); await p.wait_for_timeout(300)
        # 쪽 점과 되돌리기는 그대로 남는다. 빠르게 두드린 만큼 다 듣는다.
        x, y, *_ = await middle('.pages button')
        for i in (1, 2, 0): await tap(x, y); await p.evaluate("page=>patch({deck:{...s.deck,page,cause:'asked'}})", i); await p.wait_for_timeout(50)
        assert await count('page') == 3, '빠르게 두드린 쪽 점'
        await p.evaluate("patch({edit:{...s.edit,active:true,canUndo:true,actions}})"); await p.wait_for_timeout(300)
        x, y = await p.evaluate("(()=>{const r=q('.bottom .tool').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()")
        for i in range(4): await tap(x, y); await p.evaluate("i=>patch({edit:{...s.edit,active:true,canUndo:true,canRedo:i>0,actions},deck:{...s.deck,revision:90+i}})", i); await p.wait_for_timeout(40)
        assert await count('edit.undo') == 4, '빠르게 두드린 되돌리기'
        # 고치는 판의 닫기를 두드린 손은 그 밑의 칸을 고르지 않는다.
        await p.wait_for_timeout(300); beneath = 0
        for cell in (1, 3, 4, 8):
            x, y, *_ = await middle(f'[data-cell="{cell}"]'); await tap(x, y); assert await page() == 'edit'; await p.wait_for_timeout(350)
            x, y, *_ = await middle('.sheet-header .tool'); await tap(x, y, 2); assert await page() == '', ('닫기를 두드린 손이 칸을 골랐다', cell)
            beneath += await p.evaluate("([x,y])=>!!document.elementFromPoint(x,y).closest('.cap')", [x, y]); await p.wait_for_timeout(300)
        assert beneath, '닫기 밑에 칸이 없다'
        # 작은 창에서는 고치는 판이 고른 칸 위에 뜬다. 칸을 두드린 손은 그 판의 것을 누르지 않는다.
        await p.set_viewport_size(dict(width=854, height=534)); await p.wait_for_timeout(350)
        spots = await p.evaluate("""()=>{const out=[],middle=b=>{const r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]};
          for(const cap of qa('.cap[data-cell]')){cap.click();const all=[...q('.sheet').querySelectorAll('button:not(:disabled),input,select')].map(b=>[middle(b),b.localName]).filter(([[x,y]])=>document.elementFromPoint(x,y)?.closest('.sheet'));
            document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));
            for(const [[x,y],kind] of all)if(document.elementFromPoint(x,y)?.closest('.cap')===cap)out.push([x,y,kind,cap.dataset.cell])}
          return out}"""); assert {'button'} < {s[2] for s in spots}, spots
        await p.wait_for_timeout(350); picked = [next(s for s in spots if s[2] == kind) for kind in sorted({s[2] for s in spots})] + spots[-1:]
        for x, y, kind, cell in picked:
            await p.evaluate("events.length=0"); await tap(x, y, 3)
            assert await page() == 'edit' and await p.evaluate("events.every(e=>e.t==='feel')&&!document.activeElement.matches('input,select')&&q('.edit-mode button').ariaPressed!=='false'"), ('칸을 두드린 손이 뜬 판의 것을 눌렀다', kind, cell, await p.evaluate('JSON.stringify(events)'))
            await p.wait_for_timeout(300); await p.keyboard.press('Escape'); await p.wait_for_timeout(300)
        await p.close()
        # 판을 여는 키도 그렇다. 앱 고르는 판을 연 키를 두드린 손이 그 자리에 온 줄의 단추를 누르지 않는다.
        p = await fresh(); touch, middle = await fingers(p); await p.locator('.tools .library').tap(); await p.wait_for_timeout(350)
        spots = await p.evaluate("""()=>[...q('.sheet').querySelectorAll('button:not(:disabled)')].map(b=>{const r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2,b.textContent]}).filter(([x,y])=>document.elementFromPoint(x,y)?.closest('.sheet'))""")
        await p.keyboard.press('Escape'); await p.wait_for_timeout(300)
        spots = await p.evaluate("""spots=>spots.map(s=>{const cap=document.elementFromPoint(s[0],s[1])?.closest('.cap'),r=cap?.getBoundingClientRect();
          return r&&s[0]>r.left+8&&s[0]<r.right-8&&s[1]>r.top+8&&s[1]<r.bottom-8?[...s,+cap.dataset.cell]:0}).filter(Boolean)""", spots); assert len(spots) > 4, spots
        for x, y, label, cell in (spots[0], spots[len(spots) // 2], spots[-1]):
            await p.evaluate("c=>patch({deck:{...s.deck,slots:s.deck.slots.map(v=>v.cell===c?{...v,actionId:'deck.add',token:'add',meaning:'add',state:'ready',reason:null,gesture:'tap',hold:null,double:null}:v)}})", cell)
            await p.wait_for_timeout(350); before = await p.evaluate("(()=>{events.length=0;return q('.sheet-body').innerHTML.length})()"); await tap(x, y, 3)
            assert await page() == 'library' and await p.evaluate("events.length>0&&events.every(e=>e.t==='feel')&&!q('.sheet .confirming')&&!q('.sheet [aria-expanded=true]')&&q('.sheet .segments button').ariaPressed==='true'"), ('판을 연 키를 두드린 손', label, cell, await p.evaluate('JSON.stringify(events)'))
            await p.wait_for_timeout(300); await p.keyboard.press('Escape'); await p.evaluate("patch({deck:s.deck})"); await p.wait_for_timeout(300)
        await p.close()
        print('두 번 두드린 손 회귀 · 닫기 밑의 키와 칸, 다른 자리의 다른 손, 저장과 변경 취소 밑의 캡처, 묻는 줄, 스위치, 도구와 홈, 바로잡은 옆 단추, 거듭 누르는 쪽 점과 되돌리기, 작은 창의 칸, 판을 여는 키 통과')

    async def appearing():
        # 스스로 나타났거나 바뀐 것은 사람이 알아볼 수 없는 0.28초 동안 받지 않는다. 손가락, 마우스, 화면 읽기 프로그램이 모두 그렇다.
        p = await fresh(); touch, middle = await fingers(p)
        count = lambda name: p.evaluate("t=>sent(t).length", name)
        async def late(change, target, name, page=p, mine=True):
            """change를 보내자마자 target을 누른 것은 버리고, 알아볼 만큼 지난 것은 받는다."""
            n, m = await page.evaluate("([change,target,name])=>{(0,eval)('()=>{'+change+'}')();const at=(0,eval)(target);if(!at)throw Error('없음 '+target);const n=sent(name).length;reader(at);return [n,sent(name).length]}", [change, target, name])
            assert n == m, ('막 나타난 것을 눌렀다', change, target)
            await page.wait_for_timeout(300)
            if mine: assert await page.evaluate("([target,name])=>{reader((0,eval)(target));return sent(name).length}", [target, name]) == n + 1, ('알아본 다음의 누름', change, target)
        button = lambda text, box='body': "[...document.querySelectorAll(%r+' button')].find(b=>(b.ariaLabel||b.textContent).includes(%r))" % (box, text)
        # 엔진이 부른 판, 그 판이 스스로 닫힌 다음의 키와 (작은 창에서는 판이 덮었던) 조작부
        await p.evaluate("data=>{window.file=data}", mock['preview'])
        await late("patch({incoming:file})", "q('.import-apply')", 'import.apply')
        await late("patch({incoming:null})", "q('[data-cell=\"1\"]')", 'press')
        await late("patch({incoming:file})", button('닫기', '.sheet'), 'import.cancel')
        # 보고 있던 판이 부른 판으로 갈렸다. 같은 자리의 '닫기'가 이제 다른 일을 한다.
        await p.evaluate("patch({incoming:null})"); await p.wait_for_timeout(300); await p.locator('.tools .settings').tap(); await p.wait_for_timeout(300)
        await late("patch({incoming:file})", button('닫기', '.sheet'), 'import.cancel')
        # 창 크기를 바꿀 때의 보호 시간과 판이 닫힐 때의 보호 시간을 따로 검사한다.
        await p.set_viewport_size(dict(width=390, height=700))
        await p.locator('.top').wait_for(state='hidden')
        await p.wait_for_timeout(380)
        assert await p.evaluate("q('.sheet').offsetHeight>innerHeight*.90")
        await late("patch({incoming:null})", "q('.edit-button')", 'edit.begin'); await p.set_viewport_size(dict(width=1280, height=800))
        # 넓은 화면에서는 일반 판이 상단 도구를 덮지 않는다. 그대로 있던 것은 바로 듣는다.
        await p.evaluate("patch({incoming:null})"); await p.locator('.tools .settings').tap(); await p.wait_for_timeout(300)
        assert await p.evaluate("()=>{patch({route:{...s.route,phase:'switching',target:null,expected:s.hosts[1].id,epoch:40}});return q('.sheet').hidden}")
        await p.evaluate("patch({route:{...s.route,epoch:41}})"); await p.wait_for_timeout(300)
        # 손가락이 닿은 때로 센다. 늦게 전해졌어도 0.28초 안에 닿았으면 받지 않는다.
        x, y, *_ = await middle('.home-button')
        for after, ok in ((.02, 0), (.265, 0), (.295, 1)):
            begin = await p.evaluate("patch({notice:null,deck:{...s.deck,app:{...s.deck.app,ref:'windows:'+Math.random()}}}),(performance.timeOrigin+performance.now())/1000")
            await p.wait_for_timeout(330); n = await count('home'); await touch('Start', (x, y, 14), at=begin + after); await touch('End', at=begin + after + .02); assert await count('home') == n + ok, ('막 바뀐 머리띠', after)
        # 받지 않을 단추는 눌린 모습도 되지 않는다.
        await p.evaluate("patch({deck:{...s.deck,app:{...s.deck.app,ref:'windows:look'}}})"); await touch('Start', (x, y, 14)); assert await p.evaluate("!q('[data-touch]')"), '받지 않을 단추가 눌린 모습이다'; await touch('End')
        await p.evaluate("patch({deck:s.deck})"); await p.wait_for_timeout(300)
        # 사용자가 눌러서 바꾼 머리띠는 바로 듣는다. 컴퓨터가 옮긴 모드는 그렇지 않다.
        assert await p.evaluate("()=>{const n=sent('home').length;patch({deck:{...s.deck,cause:'asked',app:{...s.deck.app,ref:'windows:asked'}}});reader(q('.home-button'));return sent('home').length-n}") == 1
        await p.evaluate("patch({deck:s.deck})"); await p.wait_for_timeout(300); await late("patch({deck:{...s.deck,cause:'followed',modeId:s.deck.modes[1].id}})", "q('.home-button')", 'home')
        # 모드 탭은 어느 모드에 있든 같은 일을 한다. 컴퓨터가 모드를 옮겼어도 제자리에 있는 탭은 바로 듣는다. 앱이 바뀌었으면 이름이 같아도 다른 탭이다.
        tabbed = "patch({deck:{...s.deck,cause:'followed',app:{...s.deck.app,ref:'%s',link:'keys'},modes:s.deck.modes.slice(0,4).map(m=>({...m,open:true})),modeId:s.deck.modes[%d].id}})"
        await p.evaluate(tabbed % ('windows:one', 0)); await p.wait_for_timeout(300); assert await p.evaluate("change=>{const n=sent('mode').length,b=qa('.tabs button')[2];(0,eval)(change);reader(b);return b.isConnected&&sent('mode').length-n}", tabbed % ('windows:one', 1)) == 1, '컴퓨터가 모드를 옮긴 다음의 탭'
        await p.wait_for_timeout(300); await late(tabbed % ('windows:two', 1), "qa('.tabs button')[2]", 'mode'); await p.evaluate("patch({deck:s.deck})"); await p.wait_for_timeout(300)
        # 등록하지 않은 앱이 다른 등록하지 않은 앱으로 바뀌었다. 이름이 같아도 '덱에 추가'는 다른 앱을 등록하는 일이다.
        stranger = "patch({deck:{...s.deck,app:null,unregistered:{name:'새 앱',appRef:'windows:%s'}}})"; await p.evaluate(stranger % 'one'); await p.wait_for_timeout(300)
        await late(stranger % 'two', "q('.app-actions .solid')", 'app.add'); assert await p.evaluate("sent('app.add').at(-1).ref==='windows:two'"); await p.evaluate("patch({deck:s.deck})"); await p.wait_for_timeout(300)
        # 작은 창에서는 머리띠가 낮아지면 키 자리가 통째로 올라온다. 사용자가 눌러서 바뀐 덱이면 옮겨 온 키도 바로 듣는다.
        await p.set_viewport_size(dict(width=500, height=760)); await p.wait_for_timeout(350); press = "()=>{const k=q('[data-cell=\"1\"]'),at=k.getBoundingClientRect().top,n=sent('press').length;patch({deck:{...s.deck,modes:[],pages:1,cause:'%s'}});reader(k);return [at-k.getBoundingClientRect().top>24,sent('press').length-n]}"
        for cause, runs in (('followed', 0), ('asked', 1)):
            assert await p.evaluate(press % cause) == [True, runs], ('낮아진 머리띠 밑의 키', cause); await p.wait_for_timeout(300); await p.evaluate("patch({deck:s.deck})"); await p.wait_for_timeout(300)
        await p.set_viewport_size(dict(width=1280, height=800)); await p.wait_for_timeout(350)
        # 알림, 기다리는 화면, 그 화면이 걷힌 자리의 키
        await late("patch({notice:{id:'n1',action:{id:'u',label:{ko:'되돌리기',en:'Undo'}},tone:'info',text:{ko:'뺐습니다',en:'Removed'},ttlMs:0}})", "q('.notice .solid')", 'notice.action')
        assert await p.evaluate("()=>{const n=sent('notice.action').length;patch({notice:{id:'n1',action:{id:'u',label:{ko:'되돌리기',en:'Undo'}},tone:'info',text:{ko:'앱을 뺐습니다',en:'Removed'},ttlMs:0}});reader(q('.notice .solid'));return sent('notice.action').length-n}") == 1, '글만 고친 같은 알림'
        gone = "patch({notice:null,route:{...s.route,phase:'waiting',target:null,expected:null,epoch:50,reason:{code:'target_unreachable'}}})"
        await late(gone, "q('.gate button')", 'route.refresh')
        await late("patch({route:{...s.route,epoch:51}})", "q('[data-cell=\"6\"]')", 'press')
        # 편집을 시작하고 마칠 때 자리를 바꾸는 것들
        await late("patch({edit:{...s.edit,active:true,actions}})", button('저장', '.bottom'), 'edit.commit')
        await late("patch({edit:s.edit})", "q('.edit-button')", 'edit.begin')
        await p.evaluate("patch({edit:{...s.edit,active:true,actions}})"); await late("patch({edit:s.edit})", "q('[data-cell=\"1\"]')", 'press')
        # 묻는 줄의 '예', 줄의 차례가 바뀐 목록. 내용만 새로 그린 목록은 바로 듣는다.
        await p.locator('.tools .settings').tap(); await p.wait_for_timeout(300)
        await late(button('등록 해제', '.sheet') + ".click()", button('예', '.sheet .confirming'), 'host.forget')
        await p.locator('.tools .library').tap(); await p.wait_for_timeout(300)
        turned = "i=>{patch({library:{...s.library,apps:[...s.library.apps].reverse()}});const more=qa('.sheet-body [aria-expanded]')[i];reader(more);return more.ariaExpanded}"
        labels = "qa('.sheet-body button').map(b=>b.ariaLabel||b.textContent).join()"; before = await p.evaluate(labels)
        assert await p.evaluate(turned, 2) == 'false' and await p.evaluate(labels) == before, '차례가 바뀐 목록. 줄마다 단추의 이름은 같다'
        assert await p.evaluate(turned, 1) == 'true', '차례가 바뀐 목록에서도 제자리에 있던 줄'
        await p.evaluate("reader(qa('.sheet-body [aria-expanded]')[1])"); await p.wait_for_timeout(300)
        assert await p.evaluate(turned, 2) == 'true', '내용만 새로 그린 목록'
        await p.evaluate("patch({library:s.library})"); await p.keyboard.press('Escape'); await p.wait_for_timeout(300)
        # 실행 중인 키가 덱에서 사라지면 머리띠에 '중단'이 온다.
        running = "patch({run:{id:'r1',hostId:s.route.target,cell:%s,state:'running',step:0,steps:[{id:'a',label:{ko:'하나',en:'One'}},{id:'b',label:{ko:'둘',en:'Two'}}],label:{ko:'이어서',en:'Go on'},reason:null,leftMs:null}})"
        await late(running % 'null', "q('.run-dock .run-stop')", 'run.stop'); await p.evaluate("patch({run:null})")
        # 카메라 안내, 등록의 단계, 막 찾은 컴퓨터, 등록을 마친 다음의 화면
        step = "patch({setup:{...s.setup,pairing:{...s.setup.pairing,step:'%s',code:'012345',hostName:'작업실',nearby:[{name:'작업실 1',os:'windows',key:'k%d'}]}}})"
        await late(step % ('choose', 1), "q('.choose .primary')", 'pair.scan')
        await late(step % ('choose', 2), "q('.nearby-host')", 'pair.nearby')
        await late(step % ('scanning', 1), "q('.scanner button')", 'pair.cancel')
        await late(step % ('compare', 1), "q('.comparison .primary')", 'pair.accept')
        # 다른 컴퓨터의 번호가 곧바로 이어 왔다. 앞 번호에 답하려던 손이 새 컴퓨터를 들이지 않는다.
        await late((step % ('compare', 1)).replace('012345', '543210').replace("hostName:'작업실'", "hostName:'다른 방'"), "q('.comparison .primary')", 'pair.accept')
        await late("patch({setup:s.setup})", "q('[data-cell=\"1\"]')", 'press')
        await p.evaluate(step % ('scanning', 1)); await p.wait_for_timeout(300); await late("patch({setup:s.setup})", "q('.edit-button')", 'edit.begin')
        await p.close()
        # 컴퓨터 창에 뜬 물음. 다른 일을 하던 마우스가 대신 답하지 않는다.
        host = await fresh(True); await host.evaluate("patch({meta:{...s.meta,window:'overlay'},confirm:null,recorder:null,pairing:{...s.pairing,step:'idle'}})"); await host.wait_for_timeout(300)
        ask = "patch({confirm:{tablet:'Galaxy Tab',key:'Tab',shared:false,expiresInMs:18000}})"
        for tablet, key in (('Galaxy Tab', 'Tab'), ('Galaxy Tab', 'Enter'), ('다른 태블릿', 'Enter')):
            await late(ask.replace('Galaxy Tab', tablet).replace("'Tab'", "'" + key + "'"), "[...document.querySelectorAll('.overlay button')].at(-1)", 'confirm.deny', host)
        # 스위치를 두 번 누른 마우스. 첫 누름의 답이 그사이에 와서 켜짐이 뒤집혔으면 도로 뒤집지 않는다.
        await host.evaluate("patch({meta:{...s.meta,window:'main',view:'settings'},confirm:null})"); await host.wait_for_timeout(300)
        await late("patch({settings:{...s.settings,autostart:!s.settings.autostart}})", "q('.host-view [role=switch]')", 'setting', host)
        # 앞의 권한을 마치자 다음 권한이 왔다. 이름이 같은 '설정 열기'가 다른 설정을 연다. 기록 창에 새로 누른 조합이 왔을 때의 '저장'도 그렇다.
        need = "patch({meta:{...s.meta,view:'overview'},status:{...s.status,network:'ready'},permissions:[{id:'%s',state:'needed',required:true,title:{ko:'권한',en:'Grant'},why:{ko:'입력에 씁니다',en:'For input'}}]})"
        await host.evaluate(need % 'input'); await host.wait_for_timeout(300); await late(need % 'accessibility', "q('.permission .solid')", 'permission.open', host); assert await host.evaluate("sent('permission.open').at(-1).id==='accessibility'")
        rec = "patch({meta:{...s.meta,window:'overlay'},recorder:{app:'Blender',label:'새 키',state:'captured',legend:{kind:'keys',keys:['Ctrl','%s']},reason:null,expiresInMs:20000}})"
        await host.evaluate(rec % 'K'); await host.wait_for_timeout(300); await late(rec % 'L', "q('.prompt .expires')", 'recorder.accept', host)
        assert await host.evaluate("change=>{const n=sent('recorder.accept').length;(0,eval)(change);reader(q('.prompt .expires'));return sent('recorder.accept').length-n}", rec % 'L') == 1, '같은 조합을 다시 받은 저장'
        await host.evaluate("patch({meta:{...s.meta,window:'main',view:'overview'},recorder:null})"); await host.wait_for_timeout(300)
        # 메뉴는 붙은 숫자가 달라져도 그대로 있던 것이다. 메뉴에서 고른 화면은 바로 듣고, 화면 안의 단추가 데려간 화면은 그렇지 않다. 마우스가 아직 거기 있다.
        menu = lambda i: "document.querySelectorAll('main nav button')[%d]" % i
        assert await host.evaluate("menu=>{const b=(0,eval)(menu),n=sent('view').length;patch({approvals:[...s.approvals,{id:'more',app:'Blender',label:'키',legend:{kind:'keys',keys:['F9']}}]});reader((0,eval)(menu));return [b.isConnected,sent('view').length-n]}", menu(2)) == [False, 1], '숫자가 바뀐 메뉴'
        go = "([press,view,target,name])=>{reader((0,eval)(press));patch({meta:{...s.meta,view}});const at=(0,eval)(target);if(!at)throw Error('없음 '+target);const n=sent(name).length;reader(at);return sent(name).length-n}"
        assert await host.evaluate(go, [menu(4), 'settings', "q('.host-view [role=switch]')", 'setting']) == 1, '메뉴에서 고른 화면'
        await host.evaluate("patch({meta:{...s.meta,view:'overview'},permissions:[],status:{...s.status,tablet:null},pairing:{...s.pairing,step:'closed'}})"); await host.wait_for_timeout(300)
        assert await host.evaluate(go, [button('등록', '.host-status'), 'tablets', "q('.registration .solid')", 'pair.open']) == 0, '화면 안의 단추가 데려간 화면'
        # 스스로 닫힌 물음 밑의 단추. 지우려던 단축키가 다른 곳에서 먼저 지워졌다.
        await host.evaluate("patch({meta:{...s.meta,view:'apps'},approvals:[]})"); await host.wait_for_timeout(300); await host.evaluate("reader(q('.shortcut button'))"); await host.wait_for_timeout(300)
        closed = await host.evaluate("""()=>{const id=q('.shortcut button').dataset.id,open=q('dialog').open,n=sent('view').length;patch({shortcuts:s.shortcuts.filter(v=>v.id!==id)});const b=q('.shortcut button');const shut=!q('dialog').open;
          reader(b);reader(document.querySelectorAll('main nav button')[0]);return [open,shut,q('dialog').open,sent('view').length-n]}""")
        assert closed == [True, True, False, 0], ('저절로 닫힌 물음 밑의 단추', closed); await host.wait_for_timeout(300); assert await host.evaluate("()=>{const n=sent('view').length;reader(document.querySelectorAll('main nav button')[0]);return sent('view').length-n}") == 1; assert await host.evaluate("(reader(q('.shortcut button')),q('dialog').open)"); await host.keyboard.press('Escape')
        # 시간이 다한 QR이 걷히면 그 밑의 목록이 올라온다.
        await host.evaluate("patch({meta:{...s.meta,view:'tablets'},pairing:{...s.pairing,step:'open',expiresInMs:900}})"); assert await host.evaluate("!!q('.qr')")
        moved, asked = await host.evaluate("""()=>new Promise(done=>{const b=[...q('.registered').querySelectorAll('button')].at(-1),y=b.getBoundingClientRect().top;
          new MutationObserver((_,all)=>{if(q('.qr'))return;all.disconnect();reader(b);done([y-b.getBoundingClientRect().top,!!q('.confirming')])}).observe(q('main'),{childList:true,subtree:true})})""")
        assert moved > 12 and not asked, ('시간이 다한 QR이 걷힌 자리의 단추', moved, asked); await host.wait_for_timeout(300); assert await host.evaluate("(reader([...q('.registered').querySelectorAll('button')].at(-1)),!!q('.confirming'))")
        await host.close()
        print('막 나타난 것 회귀 · 부른 판과 닫힌 자리, 머리띠, 알림, 기다리는 화면, 편집의 처음과 끝, 묻는 줄, 바뀐 목록, 중단, 카메라와 등록, 컴퓨터 창의 물음과 다음 권한과 메뉴와 만료, 닿은 때로 세기 통과')

    async def shifted():
        # 작은 창에서는 머리띠의 줄 수에 따라 키 자리가 통째로 오르내린다. 칸의 크기도, 흐른 거리도 그대로여서 그런 소식은 따로 오지 않는다.
        p = await fresh(); touch, middle = await fingers(p); await p.set_viewport_size(dict(width=500, height=760)); await p.wait_for_timeout(350)
        top = lambda cell: p.evaluate("c=>q('[data-cell=\"'+c+'\"]').getBoundingClientRect().top", cell)
        pressed = lambda: p.evaluate("sent('press').map(e=>e.cell).join()")
        short, tall = "patch({deck:{...s.deck,modes:[],pages:1}})", "patch({deck:s.deck})"
        before = await top(1); await p.evaluate(short); by = before - await top(1); assert by > 24, ('머리띠가 낮아지지 않았다', by)
        # 옮겨 간 자리의 키가 눌린다. 옮기기 전에 그 자리에 있던 키가 아니다. 다음 프레임을 기다리지 않아도 그렇다.
        await p.wait_for_timeout(300); x, y, _, h = await middle('[data-cell="3"]'); low = y - h / 2 + 4
        await touch('Start', (x, low, 14)); await p.wait_for_timeout(30); await touch('End'); await p.wait_for_timeout(20); assert await pressed() == '3', ('옮겨 간 자리의 키', await pressed())
        await p.evaluate(tall); await p.wait_for_timeout(300)
        hit = await p.evaluate("([x,y,change])=>{(0,eval)(change);const at=document.elementFromPoint(x,y).closest('.cap'),o={bubbles:true,cancelable:true,clientX:x,clientY:y,pointerId:77,pointerType:'touch',isPrimary:true,width:14,height:14,button:0};at.dispatchEvent(new PointerEvent('pointerdown',o));const held=q('[data-pressed]')?.dataset.cell??'';at.dispatchEvent(new PointerEvent('pointerup',o));return [at.dataset.cell,held]}", [x, low, short])
        assert hit[0] == '3' and hit[1] in ('', '3'), ('막 옮겨 간 자리에 닿은 손', hit)
        # 누르고 있는 손가락 밑에서 키가 옮겨 가면 그 누름은 거둔다.
        await p.evaluate(tall); await p.wait_for_timeout(320); n = await pressed(); x, y, *_ = await middle('[data-cell="3"]')
        await touch('Start', (x, y, 14)); await p.wait_for_timeout(40); assert await p.evaluate("q('[data-pressed]')?.dataset.cell") == '3'
        await p.evaluate(short); await p.wait_for_timeout(50); assert await p.evaluate("!q('[data-pressed]')"), '옮겨 간 키가 눌린 채로 남았다'
        await touch('End'); await p.wait_for_timeout(20); assert await pressed() == n, ('손가락 밑에서 옮겨 간 키를 눌렀다', await pressed())
        # 까닭을 알리지 않고 옮겨졌어도 닿을 때 잰 자리로 판정한다.
        await p.evaluate(tall); await p.wait_for_timeout(320); await p.evaluate("q('.keys').style.translate='0 70px'"); x, y, _, h = await middle('[data-cell="1"]')
        await touch('Start', (x, y + h / 2 - 6, 14)); await p.wait_for_timeout(30); await touch('End'); await p.wait_for_timeout(20); assert await pressed() == n + ',1', ('소식 없이 옮겨 간 키', await pressed())
        await p.close()
        print('옮겨 간 키 자리 회귀 · 낮아진 머리띠 다음의 누름, 같은 프레임의 누름, 누르고 있는 동안, 소식 없이 옮겨 간 자리 통과')

    async def uncovered():
        # 화면이 스스로 바뀔 때는 새로 뜬 것만이 아니라 걷힌 자리에서 드러난 것, 밀려 온 것, 이름은 같아도 다른 것의 단추까지 모두 새것이다.
        # 제자리에 있던 것은 바로 듣는다.
        async def rush(p, change, target, works, *, fresh=True):
            """change를 보내자마자 target을 누른다. works는 누름이 들었는지를 세는 식이다."""
            n, m = await p.evaluate("([change,target,works])=>{(0,eval)('()=>{'+change+'}')();const at=(0,eval)(target);if(!at||!at.getClientRects().length)throw Error('없음 '+target);const n=(0,eval)(works);reader(at);return [n,(0,eval)(works)]}", [change, target, works])
            assert (n == m) == fresh, ('막 드러난 것을 눌렀다' if fresh else '제자리에 있던 것이 듣지 않는다', change, target)
            if not fresh: return
            await p.wait_for_timeout(300)
            n, m = await p.evaluate("([target,works])=>{const n=(0,eval)(works);reader((0,eval)(target));return [n,(0,eval)(works)]}", [target, works])
            assert n != m, ('알아본 다음의 누름', change, target)
        count = lambda name: "sent('%s').length" % name
        opened, notice = "q('.sheet').hidden?'':q('.sheet').dataset.page", "notice:{id:'%s',action:{id:'u',label:{ko:'되돌리기',en:'Undo'}},tone:'info',text:{ko:'%s',en:'Removed'},ttlMs:0}"
        p = await fresh(); touch, middle = await fingers(p)
        await p.evaluate("data=>{window.file=data}", mock['preview'])

        # 첫 그림. 덱이 사용자가 넘긴 것으로 적혀 와도 이 화면에서는 방금 나타났다.
        await p.reload()
        first = await p.evaluate("""data=>{window.s=data.s;window.file=data.preview;window.actions=data.actions;patch({...s,deck:{...s.deck,cause:'asked'}});
          const key=q('[data-cell="1"]');reader(key);reader(q('.tools .library'));reader(q('button.capture'));return [events.filter(e=>/press|capture/.test(e.t)).length,q('.sheet').hidden,key.dataset.phase]}""", {k: mock[k] for k in ('s', 'preview', 'actions')})
        assert first == [0, True, 'settling'], ('첫 그림의 누름', first)
        await p.wait_for_timeout(300); assert await p.evaluate("(reader(q('[data-cell=\"1\"]')),sent('press').length)") == 1
        touch, middle = await fingers(p)

        # 판이 스스로 닫히면 그 자리의 것이 드러나고, 판 안에 있던 알림은 머리띠로 옮겨 간다. 보이지 않는 조작부의 지난 누름도 받지 않는다.
        await p.evaluate("patch({incoming:file," + notice % ('n1', '뺐습니다') + "})"); await p.wait_for_timeout(300)
        await rush(p, "patch({incoming:null})", "q('.notice .solid')", count('notice.action'))
        await p.evaluate("patch({incoming:file})"); await p.wait_for_timeout(300)
        assert await p.locator('.edit-button').is_visible()
        await rush(p, "patch({incoming:null})", "q('.edit-button')", count('edit.begin'), fresh=False)
        assert await p.evaluate("reader(q('button.capture')); !sent('capture').length")
        await p.evaluate("patch({notice:null,incoming:file})"); await p.set_viewport_size(dict(width=700, height=500)); await p.wait_for_timeout(350)
        await rush(p, "patch({incoming:null})", "q('.edit-button')", count('edit.begin'))
        await p.set_viewport_size(dict(width=640, height=800)); await p.locator('.tools .settings').tap(); await p.wait_for_timeout(350)
        await rush(p, "patch({deck:{...s.deck,modes:[],pages:1}})", "q('.sheet-header .tool')", opened)
        assert await p.evaluate("q('.sheet').hidden"), '작은 창에서 밀려 온 닫기'
        await p.evaluate("patch({deck:s.deck})"); await p.set_viewport_size(dict(width=1280, height=800)); await p.wait_for_timeout(350)

        # 글만 고친 같은 알림은 그대로다. 하지만 처음 뜬 때부터 센다. 알림이 떠도 제자리에 있는 도구는 바로 듣는다.
        await rush(p, "patch({" + notice % ('n2', '뺐습니다') + "});patch({" + notice % ('n2', '앱을 뺐습니다') + "})", "q('.notice .solid')", count('notice.action'))
        await rush(p, "patch({" + notice % ('n3', '또 뺐습니다') + "})", "q('.notice .solid')", count('notice.action'))
        await rush(p, "patch({" + notice % ('n4', '더 뺐습니다') + "})", "q('.tools .history')", opened, fresh=False)
        await p.keyboard.press('Escape'); await p.evaluate("patch({notice:null})"); await p.wait_for_timeout(300)

        # 판 밑의 알림이 걷히면 목록이 그만큼 아래로 늘어난다. 잘려 있다가 드러난 단추는 막 나타난 것이고, 보이고 있던 단추는 그대로 있던 것이다.
        await p.locator('.tools .settings').tap(); await p.wait_for_timeout(300)
        for over, new in ((4, True), (-20, True), (-60, False)):
            await p.evaluate("patch({" + notice % ('n5', '뺐습니다') + "})"); await p.wait_for_timeout(300)
            got = await p.evaluate("over=>{const v=q('.sheet-body'),b=qa('.sheet-body [role=switch]').at(-1),edge=v.getBoundingClientRect().bottom;v.scrollTop+=b.getBoundingClientRect().top-edge-over;const r=b.getBoundingClientRect();return [r.top-edge,r.height]}", over)
            assert abs(got[0] - over) < 1 and 30 < got[1] < 50, got; await p.wait_for_timeout(200)
            await rush(p, "patch({notice:null})", "qa('.sheet-body [role=switch]').at(-1)", count('pref'), fresh=new)
        await p.keyboard.press('Escape'); await p.wait_for_timeout(300)

        # 잠깐 뜬 안내가 저절로 걷힌 자리의 모드. 안내의 닫기도 막 떴을 때는 받지 않는다.
        await p.evaluate("patch({deck:{...s.deck,app:{...s.deck.app,link:'keys'},modes:s.deck.modes.map(m=>({...m,open:true})),modeId:s.deck.modes[0].id}})"); await p.wait_for_timeout(300)
        n, shown = await p.evaluate("()=>{const key=q('[data-cell=\"12\"]');reader(key);const close=q('.toast .tool');reader(close);return [sent('press').length,!q('.toast').hidden]}")
        assert shown, '막 뜬 안내의 닫기'
        m = await p.evaluate("""()=>new Promise(done=>{const n=sent('mode').length;new MutationObserver((_,all)=>{all.disconnect();reader(qa('.tabs button')[1]);done(sent('mode').length-n)}).observe(q('.toast'),{attributes:true,attributeFilter:['hidden']})})""")
        assert m == 0, '안내가 저절로 걷힌 자리의 모드'
        await p.wait_for_timeout(300); assert await p.evaluate("(()=>{const n=sent('mode').length;reader(qa('.tabs button')[1]);return sent('mode').length-n})()") == 1
        await p.evaluate("patch({deck:s.deck})"); await p.wait_for_timeout(300)

        # 사라진 쪽 단추의 가장자리. 그것을 누르려던 손을 곁의 도구가 받지 않는다. 사라진 것을 본 다음에는 곁의 도구를 누른 것이다.
        x, y, w, _ = await middle('.pages button'); edge = x + w / 2 + 3
        for wait in (0, 300):
            await p.evaluate("patch({deck:s.deck})"); await p.wait_for_timeout(300); await p.evaluate("patch({deck:{...s.deck,modes:[],pages:1}})"); await p.wait_for_timeout(wait)
            assert await p.evaluate("([x,y])=>!document.elementFromPoint(x,y).closest('button')", [edge, y]); await touch('Start', (edge, y, 14)); await p.wait_for_timeout(20); await touch('End'); await p.wait_for_timeout(40)
            assert await p.evaluate(opened) == ('library' if wait else ''), ('사라진 단추의 곁', wait)
        await p.keyboard.press('Escape'); await p.evaluate("patch({deck:s.deck})"); await p.wait_for_timeout(300)
        # 고정 단추가 저절로 사라졌다. 그 곁의 홈을 제대로 짚은 손은 홈을 누른 것이다.
        x, y, w, _ = await middle('.home-button'); n = await p.evaluate(count('home')); edge = x + w / 2 - 2; assert await p.evaluate("q('.app-actions button').getBoundingClientRect().left") - edge < 11
        await p.evaluate("patch({library:{...s.library,foreground:null}})"); assert await p.evaluate("!q('.app-actions button')") and (await middle('.home-button'))[0] == x
        await touch('Start', (edge, y, 14)); await p.wait_for_timeout(20); await touch('End'); await p.wait_for_timeout(40); assert await p.evaluate(count('home')) == n + 1, '제대로 짚은 홈'
        await p.evaluate("patch({library:s.library})"); await p.wait_for_timeout(300)
        # 잠긴 키 가장자리에서는 손잡이를 건드려도 도구와 키가 열리지 않는다.
        jobs = await p.evaluate("()=>{const c=qa('.cap')[7].getBoundingClientRect();return [c.right+4,c.top+c.height/2]}")
        async def beside(): await touch('Start', (*jobs[:2], 14)); await p.wait_for_timeout(20); await touch('End'); await p.wait_for_timeout(40); return await p.evaluate(opened)
        assert await beside() == '', '키와 작업 단추 사이'
        for wait in (0, 300):
            await p.evaluate("patch({route:{...s.route,phase:'switching',target:null,expected:s.hosts[0].id,epoch:s.route.epoch+1}})"); assert await p.evaluate("!!q('[data-cell=\"8\"]').closest('[inert]')&&getComputedStyle(q('[data-cell=\"8\"]')).visibility==='visible'")
            await p.wait_for_timeout(wait); assert not await beside() and await p.locator('.drawer').is_hidden(), ('막 잠긴 키의 곁', wait)
            await p.keyboard.press('Escape'); await p.evaluate("patch({route:s.route})"); await p.wait_for_timeout(300)

        # 가장 크게 본 화면에서는 판이 머리띠까지 덮는다. 안내가 떠 있어도 판을 닫으면 머리띠가 그대로 돌아오고, 손수 닫았으므로 바로 듣는다.
        await p.set_viewport_size(dict(width=854, height=534)); await p.wait_for_timeout(350)
        await p.evaluate("reader(q('[data-cell=\"12\"]'))"); await p.wait_for_timeout(300); parts = "[...q('.app-context').children].map(e=>e.hasAttribute('data-obscured')).join()"; before = await p.evaluate(parts)
        assert await p.evaluate("!q('.toast').hidden") and 'true' in before; await p.evaluate("reader(q('.tools .history'))"); await p.wait_for_timeout(350); assert await p.evaluate("!q('.top').getClientRects().length") and await p.evaluate(parts) == before, '판에 덮인 머리띠'
        await p.keyboard.press('Escape'); await p.wait_for_timeout(100); n = await p.evaluate(count('home')); await p.evaluate("reader(q('.home-button'))"); assert await p.evaluate(count('home')) == n + 1, '손수 닫은 판 밑의 홈'
        # 더 좁은 창에서는 안내가 머리띠의 단추를 가린다. 저절로 걷히면 막 돌아온 단추다.
        await p.evaluate("q('.toast .tool').click()"); await p.set_viewport_size(dict(width=500, height=760)); await p.wait_for_timeout(350); await p.evaluate("reader(q('[data-cell=\"12\"]'))"); await p.wait_for_timeout(300)
        assert await p.evaluate("q('.home-button').hasAttribute('data-obscured')&&getComputedStyle(q('.home-button')).visibility==='hidden'")
        n = await p.evaluate("""()=>new Promise(done=>{const b=q('.home-button'),n=sent('home').length;
          new MutationObserver((_,all)=>{all.disconnect();reader(b);done(sent('home').length-n)}).observe(b,{attributes:true,attributeFilter:['data-obscured']});patch({route:{...s.route,epoch:s.route.epoch+1}})})""")
        assert n == 0, '안내가 걷힌 자리의 홈'; await p.wait_for_timeout(300); assert await p.evaluate("(()=>{const n=sent('home').length;reader(q('.home-button'));return sent('home').length-n})()") == 1
        await p.evaluate("patch({route:s.route})"); await p.set_viewport_size(dict(width=1280, height=800)); await p.wait_for_timeout(350)

        # 컴퓨터가 바뀌면 조작부를 접는다. 이전 마이크나 캡처를 누르던 손을 새 대상으로 넘기지 않는다.
        await open_drawer(p)
        x, y, *_ = await middle('button.capture')
        n = await p.evaluate(count('capture'))
        await touch('Start', (x, y, 14))
        await p.evaluate("patch({route:{...s.route,phase:'switching',target:null,expected:null,epoch:60}})")
        await touch('End')
        assert await p.evaluate(count('capture')) == n and await p.locator('.drawer').is_hidden()
        await p.evaluate("patch({route:{...s.route,epoch:62}})"); await p.wait_for_timeout(300)
        await open_drawer(p)
        await p.locator('.job-button').tap()
        assert await p.evaluate(opened) == 'monitor'
        await p.keyboard.press('Escape')
        await p.wait_for_timeout(300)

        # 다른 장치의 음량 막대. 막 바뀐 막대를 잡은 손은 값을 바꾸지 않는다.
        x, y, w, _ = await middle('.fader')
        for token, wait in (('other', False), ('third', True)):
            await p.evaluate("token=>patch({audio:{...s.audio,token}})", token)
            if wait: await p.wait_for_timeout(300)
            n = await p.evaluate(count('volume'))
            await touch('Start', (x, y, 14))
            for i in range(1, 6): await touch('Move', (x + i * 12, y, 14))
            await touch('End'); await p.wait_for_timeout(60)
            assert (await p.evaluate(count('volume')) > n) == wait, ('막 바뀐 음량 막대', token)
        await p.evaluate("patch({audio:s.audio})")

        # 윗줄의 글이 길어져 밀려 내려온 줄. 이름과 차례는 그대로여도 손이 가던 자리에는 다른 줄이 있다. 그 위의 줄은 바로 듣는다.
        await close_drawer(p)
        await p.locator('.tools .library').tap(); await p.wait_for_timeout(300)
        longer = "patch({library:{...s.library,apps:s.library.apps.map(a=>a.name==='Chrome'?{...a,name:'아주 길어서 두 줄로 넘어가는 이름을 가진 앱 '.repeat(4)}:a)}})"
        more = "qa('.sheet-body [aria-expanded]')[%d]"
        places = await p.evaluate("change=>{const at=()=>qa('.sheet-body [aria-expanded]').map(b=>b.getBoundingClientRect().top),a=at();(0,eval)(change);const b=at();patch({library:s.library});return b.map((v,i)=>v-a[i])}", longer)
        assert places[0] == 0 and min(places[2:]) >= 12, ('밀려난 줄', places)
        await p.wait_for_timeout(300)
        await rush(p, longer, more % 0, more % 0 + '.ariaExpanded', fresh=False); await p.evaluate("reader(%s)" % (more % 0))
        await p.evaluate("patch({library:s.library})"); await p.wait_for_timeout(300)
        await rush(p, longer, more % 3, more % 3 + '.ariaExpanded')
        await p.evaluate("patch({library:s.library})"); await p.keyboard.press('Escape'); await p.wait_for_timeout(300)

        # 기록을 마친 판이 저절로 닫힌 자리의 칸. 마우스와 화면 읽기 프로그램의 누름도 그렇다.
        recording = "patch({edit:{...s.edit,active:true,actions,recording:%s}})"
        await p.evaluate(recording % "{cell:3,hostId:s.route.target,state:'waiting',legend:null,reason:null}"); await p.wait_for_timeout(350)
        assert await p.evaluate(opened) == 'recording'
        await rush(p, recording % 'null', "q('[data-cell=\"1\"]')", opened)
        await p.keyboard.press('Escape'); await p.evaluate("patch({edit:s.edit})"); await p.wait_for_timeout(300)

        # 자판이 뜨고 지거나 창의 크기가 달라진 순간
        await rush(p, "window.dispatchEvent(new Event('resize'))", "q('[data-cell=\"1\"]')", count('press'))
        await p.close()

        # 컴퓨터 창. 앞 태블릿의 번호를 확인하던 마우스가 다음 태블릿을 들이지 않는다.
        host = await fresh(True)
        compare = "patch({meta:{...s.meta,window:'overlay'},confirm:null,recorder:null,pairing:{...s.pairing,step:'compare',tablet:'%s',code:'%s',matched:false}})"
        yes = "[...document.querySelectorAll('.overlay button')].find(b=>b.matches('.primary,.solid'))"
        await host.evaluate(compare % ('거실', '111111')); await host.wait_for_timeout(300)
        await rush(host, compare % ('거실', '111111'), yes, count('pair.match'), fresh=False)
        await rush(host, compare % ('안방', '222222'), yes, count('pair.match'))
        await host.close()
        print('드러난 자리 회귀 · 첫 그림, 스스로 닫힌 판의 자리와 옮겨 간 알림, 작은 창의 도구와 닫기, 저절로 걷힌 안내와 그 자리의 머리띠, 사라진 단추의 곁, 다른 컴퓨터의 조작부와 음량, 밀려난 줄, 기록을 마친 칸, 창의 크기, 다음 태블릿의 번호 통과')

    async def kept():
        # 단추를 누르고 있는 동안 온 새 목록은 떼어 일을 다 한 다음에 그린다. 그때 밀려난 줄은 막 나타난 것이다. 얹혀 있는 손은 기다리지 않는다.
        p = await fresh(); touch, _ = await fingers(p); await p.locator('.tools .library').tap(); await p.wait_for_timeout(350)
        longer = "patch({library:{...s.library,apps:s.library.apps.map(a=>a.name==='Chrome'?{...a,name:'아주 길어서 두 줄로 넘어가는 이름을 가진 앱 '.repeat(4)}:a)}})"
        more = lambda i: p.evaluate("i=>{const r=qa('.sheet-body [aria-expanded]')[i].getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2,14]}", i)
        opened = lambda i: p.evaluate("i=>qa('.sheet-body [aria-expanded]')[i].ariaExpanded==='true'", i); drawn = lambda: p.evaluate("q('.sheet-body').textContent.includes('두 줄로')")
        async def press(i): await touch('Start', await more(i)); await p.wait_for_timeout(20); await touch('End')
        was = (await more(3))[1]; await touch('Start', await more(0)); await p.evaluate(longer); await p.wait_for_timeout(120); assert not await drawn(), '누르고 있는 목록을 갈아 끼웠다'
        await touch('End'); assert await opened(0) and await drawn(), '떼어도 새 목록이 그려지지 않는다'
        assert (await more(3))[1] > was + 12; await press(3); assert not await opened(3), '막 밀려 내려온 줄을 눌렀다'
        await p.wait_for_timeout(300); await press(3); assert await opened(3)
        await p.wait_for_timeout(300); await touch('Start', await more(0)); await p.evaluate("patch({library:s.library})"); await p.wait_for_timeout(300); assert await drawn(); await p.wait_for_timeout(1500)
        assert not await drawn(), '얹혀 있는 손이 목록을 붙들고 있다'; await touch('End'); assert await opened(0), '오래 얹혀 있던 손이 줄을 접었다'
        await p.close()
        print('누르고 있는 목록 회귀 · 떼어 일을 마친 다음의 새 목록, 그때 밀려난 줄, 얹혀 있는 손 통과')

    async def fields():
        # 글 상자와 고르는 상자. 브라우저는 다른 손이 화면에 얹혀 있으면 누름을 만들지 않고, 손바닥이 스쳐도 자판을 연다.
        p = await fresh(); touch, middle = await fingers(p)
        await p.evaluate("""()=>{
          window.lists=[]; HTMLSelectElement.prototype.showPicker=function(){lists.push(document.activeElement===this)};
          patch({edit:{...s.edit,active:true,actions}});
        }"""); await p.wait_for_timeout(300)
        x, y, *_ = await middle('button.edit-button')
        for _ in range(3): await touch('Start', (x, y, 20)); await touch('End')           # 이 기기의 손가락 크기를 배운다. 고치는 동안 잠긴 단추다
        await p.locator('[data-cell="2"]').tap(); await p.wait_for_timeout(350); assert await p.evaluate("q('.sheet').dataset.page") == 'edit'
        rest, box = (1274, 796, 14, 0), '.key-options input'
        assert await p.evaluate("([x,y])=>!document.elementFromPoint(x,y)?.closest('button,input,select,.sheet')", rest[:2]) and await p.locator(box).input_value()
        typing = "document.activeElement===q('.key-options input')"
        async def leave(): await p.evaluate('document.activeElement.blur()'); await p.wait_for_timeout(300)
        async def tap(x, y, *others, size=14, to=None):
            await touch('Start', *others, (x, y, size, 1)); await p.wait_for_timeout(30)
            if to: await touch('Move', *others, (*to, size, 1))
            await touch('End', (*(to or (x, y)), size, 1)); await p.wait_for_timeout(60)
        x, y, w, h = await middle(box)
        # 혼자 제대로 짚으면 브라우저가 연다. 커서는 짚은 자리로 간다.
        await tap(x - w / 2 + 6, y); assert await p.evaluate(typing) and await p.evaluate("q('.key-options input').selectionStart") == 0; await leave()
        # 태블릿을 쥔 손이 얹혀 있어도, 테두리를 살짝 벗어나도 열린다. 커서는 글 끝에 온다.
        await touch('Start', rest); await p.wait_for_timeout(60)
        for spot, others in (((x, y), (rest,)), ((x, y - h / 2 - 3), (rest,)), ((x, y - h / 2 - 3), ())):
            if not others: await touch('End')
            await tap(*spot, *others); assert await p.evaluate(typing), ('글 상자가 열리지 않는다', spot, len(others))
            assert await p.evaluate("q('.key-options input').selectionStart===q('.key-options input').value.length"); await leave()
        # 짚고 있는 동안 다른 손이 닿아도 열린다. 브라우저는 그때부터 누름으로 보지 않는다.
        await touch('Start', (x, y, 14, 1)); await p.wait_for_timeout(20); await touch('Start', (x, y, 14, 1), rest); await p.wait_for_timeout(20); await touch('End', (x, y, 14, 1)); await p.wait_for_timeout(60)
        assert await p.evaluate(typing), '짚는 동안 다른 손이 닿은 글 상자'; await touch('End'); await leave()
        # 가는 손끝이 테두리에서 11px 벗어난 것은 브라우저가 옮겨 주지 않는다.
        await tap(x - w / 2 - 11, y, size=1); assert await p.evaluate(typing), '글 상자의 곁'; await leave()
        # 손바닥, 밖으로 나간 손, 오래 얹힌 손은 열지 않는다. 닿은 뒤에 손바닥으로 자란 손도 그렇다.
        await tap(x, y, size=75); assert not await p.evaluate(typing), '손바닥이 자판을 열었다'
        await touch('Start', (x, y, 14, 1)); await p.wait_for_timeout(30); await touch('Move', (x + 1, y, 75, 1)); await touch('End'); await p.wait_for_timeout(60); assert not await p.evaluate(typing), '자라난 손바닥이 자판을 열었다'
        await touch('Start', rest); await p.wait_for_timeout(60)
        await tap(x, y, rest, to=(x, y + h / 2 + 40)); assert not await p.evaluate(typing), '나간 손이 글 상자를 열었다'
        await touch('Start', rest, (x, y, 14, 1)); await p.wait_for_timeout(1560); await touch('End', (x, y, 14, 1)); await p.wait_for_timeout(60); assert not await p.evaluate(typing), '오래 얹힌 손이 글 상자를 열었다'
        # 길게 눌러 글자를 고른 손은 떼면서 고른 것을 지우지 않는다. 얹힌 손이 있어도, 테두리를 살짝 벗어나 떼어도 그렇다. 그대로 끌면 고른 데가 늘어날 뿐 글이 흐르지 않는다.
        pick, grown = "(()=>{const i=q('.key-options input');i.focus();i.setSelectionRange(0,2)})()", "(()=>{const i=q('.key-options input');return [i.selectionStart,i.selectionEnd,document.activeElement===i,i.scrollLeft].join()})()"
        await touch('End'); kept = await p.locator(box).input_value()
        for to, others in (((x, y), (rest,)), ((x, y - h / 2 - 6), ()), ((x, y - h / 2 - 6), (rest,))):
            if others: await touch('Start', rest); await p.wait_for_timeout(60)
            await touch('Start', *others, (x, y, 14, 1)); await p.wait_for_timeout(620); await p.evaluate(pick)
            if to != (x, y): await touch('Move', *others, (x, y - 8, 14, 1)); await touch('Move', *others, (*to, 14, 1))
            await touch('End'); await p.wait_for_timeout(80); assert await p.evaluate(grown) == '0,2,true,0', ('고른 글자를 지웠다', to, len(others), await p.evaluate(grown)); await leave()
        await p.evaluate("q('.key-options input').value='긴 이름 '.repeat(40)"); await touch('Start', (x, y, 14, 1)); await p.wait_for_timeout(620); await p.evaluate(pick); await p.evaluate("q('.key-options input').scrollLeft=0")
        for d in (20, 50, 90): await touch('Move', (x - d, y, 14, 1)); await p.wait_for_timeout(16)
        await p.wait_for_timeout(80); await touch('End'); assert await p.evaluate(grown) == '0,2,true,0', ('글자를 고르던 손이 글을 밀었다', await p.evaluate(grown)); await leave()
        # 이미 골라져 있던 글을 짧게 짚은 손은 여느 누름이다.
        await p.evaluate("v=>{q('.key-options input').value=v}", kept); await p.evaluate(pick); await touch('Start', rest); await p.wait_for_timeout(60); await tap(x, y, rest); assert await p.evaluate(grown) == f'{len(kept)},{len(kept)},true,0', '골라 둔 글을 짚은 손'; await leave()
        # 고르는 상자는 초점을 주고 목록을 편다.
        sx, sy, *_ = await middle('.key-options select'); await tap(sx, sy, rest); assert await p.evaluate("JSON.stringify(lists)") == '[true]' and await p.evaluate("document.activeElement===q('.key-options select')"), '고르는 상자가 열리지 않는다'; await leave()
        # 얹힌 손이 있어도 글 상자에서 시작해 목록을 민 손은 열지 않는다.
        for i in range(8): await touch('Start' if not i else 'Move', rest, (x, y - 6 * i, 14, 1)); await p.wait_for_timeout(10)
        await p.wait_for_timeout(80); await touch('End'); await p.wait_for_timeout(60); assert not await p.evaluate(typing)
        # 적던 이름은 다른 단추를 누를 때 그대로 남는다.
        await touch('Start', rest); await p.evaluate("q('.sheet-body').scrollTop=0"); await p.wait_for_timeout(200); x, y, *_ = await middle(box); await tap(x, y, rest); await p.keyboard.insert_text(' 더'); await touch('End')
        name = await p.locator(box).input_value(); assert name.endswith(' 더'), name
        await p.locator('.sheet-header .edit-apply').tap(); assert await p.evaluate("sent('edit.style').at(-1).label") == name
        await p.close()
        print('글 상자 회귀 · 혼자 짚기, 얹힌 손과 함께, 테두리 곁, 손바닥, 나간 손과 오래 얹힌 손, 길게 눌러 고른 글자, 고르는 상자, 목록을 민 손, 적은 이름 통과')

    async def hands():
        # 손이 여럿일 때의 나머지 규칙
        p = await fresh(); touch, middle = await fingers(p)
        count = lambda name: p.evaluate("t=>sent(t).length", name)
        held, tapped = await p.evaluate("[roles.held,roles.taps[0]].map(c=>`[data-cell=\"${c}\"]`)"); await p.locator(held + '[data-phase=ready]').wait_for()
        await open_drawer(p)
        (hx, hy, *_), (kx, ky, *_), (mx, my, *_) = await middle(held), await middle(tapped), await middle('button.mic')
        for _ in range(3): await touch('Start', (mx, my, 20)); await touch('End')
        await close_drawer(p)
        # 운영체제가 거둔 손바닥은 없는 손바닥이다. 뒤이은 길게 누르기를 막지 않는다. 다른 손이 얹혀 있어 '첫 손가락'이 오지 않아도 그렇다.
        rest = (1274, 796, 14, 0); await touch('Start', rest); await p.wait_for_timeout(1560)
        ghost = "type=>q('.top').dispatchEvent(new PointerEvent(type,{bubbles:true,pointerType:'touch',pointerId:900,width:150,height:150,clientX:600,clientY:4}))"
        for ends, times in (('', 0), ('pointercancel', 1), ('pointerup', 2)):
            await p.evaluate(ghost, 'pointerdown')
            if ends: await p.evaluate(ghost, ends)
            await touch('Start', rest, (hx, hy, 14, 1)); await p.wait_for_timeout(600); await touch('End', (hx, hy, 14, 1)); assert await count('press') == times, ('손바닥이 떠난 다음의 길게 누르기', ends)
            await p.evaluate(ghost, 'pointercancel')
        await touch('End')
        # 자판으로 한 번 누른 다음 손가락으로 끝까지 눌렀다. 다시 자판으로 누르면 처음부터 센다.
        n = await count('press'); await p.locator(held).press('Enter'); assert await count('press') == n
        await touch('Start', (hx, hy, 14)); await p.wait_for_timeout(600); await touch('End'); assert await count('press') == n + 1
        await p.locator(held).press('Enter'); assert await count('press') == n + 1, '끝난 길게 누르기가 자판의 한 번을 두 번으로 만들었다'
        await p.keyboard.press('Escape'); await p.evaluate('document.activeElement.blur()')
        # 쪽 점에서 시작해 어느 쪽으로 밀어도 넘어간다. 넘기고 있는 손짓을 나중에 닿은 손이 빼앗지 않는다.
        x, y, *_ = await middle('.pages button'); await p.evaluate("patch({deck:{...s.deck,pages:3,page:1}})")
        for way, to in ((-1, 2), (1, 0)):
            await touch('Start', (x, y, 14))
            for d in (20, 50, 80): await touch('Move', (x + way * d, y, 14)); await p.wait_for_timeout(10)
            await touch('End'); assert await p.evaluate("sent('page').at(-1).page") == to, ('쪽 점에서 민 손', way)
        cx, cy, w, _ = await middle('.app-header'); a, n = (cx + 60, cy), await count('page')
        await touch('Start', (*a, 14, 0)); await touch('Move', (a[0] - 12, cy, 14, 0))
        for i in range(1, 7): await touch('Start' if i == 1 else 'Move', (a[0] - 12 - 14 * i, cy, 14, 0), (cx - 150, cy, 14, 1)); await p.wait_for_timeout(12)
        await touch('End', (a[0] - 96, cy, 14, 0)); assert await count('page') == n + 1, '나중에 닿은 손이 넘기던 손짓을 빼앗았다'; await touch('End')
        # 음량은 끌기 시작할 때 보이던 값에서 떠난다. 얹혀만 있던 손은 그사이 컴퓨터에서 바뀐 값을 되돌리지 않는다.
        await open_drawer(p)
        vx, vy, w, _ = await middle('.fader'); n = await count('volume')
        await touch('Start', (vx, vy, 14)); await p.evaluate("patch({audio:{...s.audio,output:{...s.audio.output,volume:20}}})"); await touch('End'); assert await count('volume') == n, '얹었다 뗀 손이 음량을 보냈다'
        await p.evaluate("patch({audio:s.audio})"); await touch('Start', (vx, vy, 14)); await p.evaluate("patch({audio:{...s.audio,output:{...s.audio.output,volume:20}}})")
        for d in (6, 20, 40): await touch('Move', (vx + d, vy, 14)); await p.wait_for_timeout(40)
        await touch('End'); value = await p.evaluate("sent('volume').at(-1).value"); assert abs(value - 20 - 34 / w * 100) < 2.5, ('얹힌 동안 바뀐 음량', value)
        await close_drawer(p)
        # 누르고 있는 단추는 다른 소식이 와도 그대로다. 앞에서 띄운 도움말이 알림을 가리지 않게 먼저 닫는다.
        await p.evaluate("q('.toast .tool').click(); patch({audio:s.audio,notice:{id:'keep',action:{id:'u',label:{ko:'되돌리기',en:'Undo'}},tone:'info',text:{ko:'뺐습니다',en:'Removed'},ttlMs:0}})"); await p.wait_for_timeout(300)
        news = "patch({route:s.route}); patch({log:[{...s.log[0],id:'new'},...s.log]}); patch({hosts:s.hosts,monitor:s.monitor}); patch({jobs:s.jobs})"
        x, y, *_ = await middle('.notice .solid'); await touch('Start', (x, y, 14)); await p.evaluate(news); await touch('End'); assert await count('notice.action') == 1, '누르고 있던 알림의 단추'
        await p.evaluate("patch({notice:null,edit:{...s.edit,active:true,actions}})"); await p.wait_for_timeout(300)
        x, y = await p.evaluate("(()=>{const r=qa('.bottom button').find(b=>b.textContent==='저장').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()")
        await touch('Start', (x, y, 14)); await p.evaluate(news); await p.evaluate("patch({edit:{...s.edit,active:true,canUndo:true,dirty:true,actions}})"); await touch('End'); assert await count('edit.commit') == 1, '누르고 있던 저장'
        # 고칠 칸을 두 번 두드려도 열린 판의 단추를 누르지 않는다.
        for cell in range(1, 13):
            x, y, *_ = await middle(f'[data-cell="{cell}"]'); await p.evaluate("events.length=0")
            for _ in range(3): await touch('Start', (x, y, 14)); await p.wait_for_timeout(20); await touch('End'); await p.wait_for_timeout(50)
            assert await p.evaluate("q('.sheet').dataset.page==='edit'&&!q('.sheet').hidden&&!events.some(e=>e.t!=='feel')&&!document.activeElement.matches('input,select')"), ('두 번 두드린 칸', cell, await p.evaluate('JSON.stringify(events)'))
            await p.wait_for_timeout(300); await p.keyboard.press('Escape'); await p.wait_for_timeout(60)
        await p.close()

        # 좁은 화면의 덱. 가만히 누르고 있는 키 밑에서 판이 흘러가거나, 다른 손이 미는 판을 함께 민 손은 키를 누르지 않는다.
        p = await fresh(); touch, middle = await fingers(p); press = lambda: p.evaluate("sent('press').length"); board = lambda: p.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(q('.viewport').scrollTop))))")
        await p.set_viewport_size(dict(width=390, height=700)); await p.wait_for_timeout(350); (ax, ay, *_), (bx, by, *_) = await middle('[data-cell="1"]'), await middle('[data-cell="2"]')
        await touch('Start', (ax, ay, 14, 0)); await touch('Start', (ax, ay, 14, 0), (bx, by, 14, 1))
        for i in range(1, 8): await touch('Move', (ax, ay, 14, 0), (bx, by - 6 * i, 14, 1)); await p.wait_for_timeout(10)
        assert await board() > 25 and not await p.evaluate("q('[data-pressed]')"), '흘러간 키가 눌려 있다'; await p.wait_for_timeout(100); await touch('End'); assert await press() == 0, '손가락 밑에서 흘러간 키'
        # 판이 거의 흐르지 않는 동안에도 분명히 민 손가락은 누르는 손이 아니다.
        await p.evaluate("q('.viewport').scrollTop=30"); await p.wait_for_timeout(200); (ax, ay, *_), (bx, by, *_) = await middle('[data-cell="1"]'), await middle('[data-cell="2"]')
        await touch('Start', (bx, by, 14, 1))
        for i in range(1, 4): await touch('Move', (bx, by - 6 * i, 14, 1)); await p.wait_for_timeout(10)
        there = await board(); await touch('Start', (bx, by - 18, 14, 1), (ax, ay, 14, 0)); assert await p.evaluate("q('[data-pressed]')?.dataset.cell") == '1', '판을 미는 손 곁의 키'
        for i in range(1, 9): await touch('Move', (bx, by - 18 + 5 * (i % 2), 14, 1), (ax, ay + 2 * i, 14, 0)); await p.wait_for_timeout(10)
        assert abs(await board() - there) < 11; await touch('End', (ax, ay + 16, 14, 0)); await touch('End'); await p.wait_for_timeout(60); assert await press() == 0, '다른 손이 잡은 판을 민 손이 키를 눌렀다'
        # 처음부터 판의 끝에 있던 칸은 집기만 해서는 판을 흐르게 하지 않는다. 그쪽으로 더 가져가면 흐른다.
        await p.evaluate("patch({edit:{...s.edit,active:true,actions}})"); await p.wait_for_timeout(300)
        x, y = await p.evaluate("""()=>{const v=q('.viewport'),b=v.getBoundingClientRect(),c=q('[data-cell="5"]'); v.scrollTop+=c.getBoundingClientRect().top+20-(b.bottom-24); const r=c.getBoundingClientRect(); return [r.x+r.width/2,b.bottom-20]}""")
        await p.wait_for_timeout(200); there = await board(); await touch('Start', (x, y)); await p.wait_for_timeout(700); assert await p.evaluate("q('.cap.moving')?.dataset.cell") == '5' and await board() == there, '집기만 했는데 판이 흐른다'
        # 다른 손이 얹혀 있으면 손끝의 떨림도 모두 알려 온다. 떨림은 가져가는 것이 아니다.
        thumb = (*(await middle('.app-context'))[:2], 14, 1); await touch('Start', (x, y, 14, 0), thumb)
        for i in range(8): await touch('Move', (x + i % 2, y + 3 * (i % 2), 14, 0), thumb); await p.wait_for_timeout(16)
        await p.wait_for_timeout(150); assert await board() == there, ('떨리는 손이 판을 흐르게 했다', there, await board())
        await touch('Move', (x, y + 10, 14, 0), thumb); await p.wait_for_timeout(200); assert await board() > there + 5, '끝으로 가져간 칸이 판을 흐르게 하지 않는다'; await touch('Cancel')
        await p.close()
        print('여러 손 회귀 · 거둔 손바닥, 자판 확인과 길게 누르기, 쪽 점에서 밀기, 뺏기지 않는 손짓, 얹힌 동안 바뀐 음량, 누르고 있는 단추, 두 번 두드린 칸, 흘러간 키, 함께 민 손, 끝에서 집은 칸 통과')

    async def outside_focus():
        p = await fresh()
        # 공통 도구의 초점은 소식이 와도 남고, 세부 판을 닫으면 그 판을 연 단추에 돌아온다.
        await open_drawer(p)
        fader = "document.activeElement===q('.fader input')"
        await p.locator('.fader input').focus()
        await p.keyboard.press('ArrowUp')
        await p.evaluate("patch({monitor:s.monitor}); patch({hosts:s.hosts}); patch({jobs:s.jobs})")
        assert await p.evaluate(fader)
        for trigger, page in (('.metrics','monitor'), ('.rail .output','output')):
            await p.locator(trigger).press('Enter')
            await p.locator(f'.sheet[data-page={page}]').wait_for()
            assert await p.evaluate("q('.drawer').hidden && q('.sheet').contains(document.activeElement)")
            for volume in (41, 42): await p.evaluate("volume=>patch({audio:{...s.audio,output:{...s.audio.output,volume}}})", volume)
            assert await p.evaluate("q('.sheet').contains(document.activeElement)")
            await p.keyboard.press('Escape')
            assert await p.evaluate("s=>q('.sheet').hidden && !q('.drawer').hidden && document.activeElement===q(s)", trigger)
        await close_drawer(p)
        # 판 안에서 사라진 초점은 판으로 돌아온다.
        await p.locator('.tools .history').tap()
        await p.evaluate("document.activeElement.blur(); patch({log:s.log})")
        assert await p.evaluate("q('.sheet').contains(document.activeElement)")
        await p.keyboard.press('Escape')
        assert await p.evaluate("document.activeElement===q('.tools .history')")
        # 다른 컴퓨터의 앱을 보다가 바로 다른 판으로 넘겨도 보관함은 제어 중인 컴퓨터로 돌아온다.
        assert await p.evaluate("!!q('.app-actions [aria-pressed]')")
        await p.locator('.tools .library').tap()
        await p.evaluate("()=>{const other=s.hosts.find(h=>h.id!==s.route.target).id; patch({library:{...s.library,hostId:other}}); events.length=0}")
        assert await p.evaluate("!q('.app-actions [aria-pressed]')")
        await p.locator('.tools .settings').tap()
        assert await p.evaluate("q('.sheet').dataset.page==='settings' && sent('library.host').length===1 && sent('library.host')[0].hostId===s.route.target")
        await p.evaluate("patch({library:s.library})")
        assert await p.evaluate("!!q('.app-actions [aria-pressed]')")
        await p.keyboard.press('Escape')
        # 연 곳이 잠겨 돌아갈 수 없으면 눌러 볼 수 있는 첫 도구로 간다. 문서 밖으로 사라지지 않는다.
        await p.evaluate("patch({deck:homes.apps})")
        await p.keyboard.press('Tab')
        cell = p.locator('.invitation[data-phase=ready]')
        await cell.focus(); await p.keyboard.press('Enter')
        await p.locator('.sheet[data-page=library]').wait_for()
        await p.evaluate("patch({route:{...s.route,phase:'switching',target:null,epoch:s.route.epoch+1}})")
        assert await p.evaluate("""()=>{
          const at=document.activeElement;
          return q('.sheet').hidden && q('.app-header').inert && at.matches('button') && !at.closest('[inert],[hidden]') && at.getClientRects().length>0;
        }"""), await p.evaluate("document.activeElement.outerHTML.slice(0,120)")
        await p.close()
        print('초점 회귀 · 판 밖의 음량 막대 유지, 판 안의 초점 복구, 보관함에서 바로 넘기기, 연 곳이 잠겼을 때 첫 도구 통과')

    async def lingering():
        # 목록을 밀던 손이 화면에 남은 채 판이 닫혀도 다른 손의 키, 음량, 단추, 쪽 넘기기가 그대로 듣고 손바닥은 가려진다.
        p = await fresh(); touch, middle = await fingers(p)
        count = lambda name: p.evaluate("t=>sent(t).length", name)
        pages = "patch({route:{...s.route,phase:'controlling'},deck:{...s.deck,pages:3,page:0,app:{...s.deck.app,link:'keys'}}})"
        await p.evaluate(pages)
        held, tapped = await p.evaluate("[roles.held,roles.taps[0]].map(c=>`[data-cell=\"${c}\"]`)")
        await p.locator(held + '[data-phase=ready]').wait_for()
        await open_drawer(p)
        spots = {name: (await middle(at))[:2] for name, at in dict(tap=tapped, hold=held, mic='button.mic', bar='.fader', tab='.tabs>*', page='.pages button').items()}
        for _ in range(3): await touch('Start', (*spots['mic'], 20)); await touch('End')        # 이 기기의 손가락 크기를 배운다
        await close_drawer(p)
        async def scrolled():
            await p.locator('.tools .settings').tap()
            x, y, *_ = await middle('.sheet-body')
            await touch('Start', (x, y, 14, 0))
            for i in range(1, 7): await touch('Move', (x, y - 20 * i, 14, 0)); await p.wait_for_timeout(16)
            await p.wait_for_function("q('.sheet-body').scrollTop>20")
            await p.keyboard.press('Escape'); await p.locator('.sheet').wait_for(state='hidden')
            await p.locator(held + '[data-phase=ready]').wait_for()
            return x, y - 120, 14, 0
        rest = await scrolled()
        await p.evaluate("events.length=0")
        async def other(name, *steps, size=14, wait=0, end='End'):
            x, y = spots[name]
            await touch('Start', rest, (x, y, size, 1))
            for dx in steps: await touch('Move', rest, (x + dx, y, size, 1))
            if wait: await p.wait_for_timeout(wait)
            await touch(end, (x + (steps or (0,))[-1], y, size, 1)); await p.wait_for_timeout(40)
        await other('tap'); await other('tap')
        assert await count('press') == 2, ('목록을 밀던 손이 남은 동안의 키', await count('press'))
        await other('tap', 12, 200); assert await count('press') == 2, '벗어난 손의 키'
        await p.locator('.drawer-toggle').press('Enter')
        await p.locator('.rail:visible:not([inert])').wait_for()
        await p.wait_for_timeout(310)
        await other('mic', size=75); assert await count('mic') == 0, '손바닥의 마이크'
        await other('mic'); assert await count('mic') == 1
        await other('bar', 6, 20, 40); assert await p.evaluate("sent('volume').at(-1).final===true && !q('.fader.dragging')"), '음량'
        await close_drawer(p)
        await other('page', -30, -70, -95); assert await p.evaluate("sent('page').length===1 && sent('page')[0].page===1")
        # 닿아 있던 것이 문서에서 빠져도 뗀 것을 안다. 모르면 뒤이은 길게 누르기를 막는다. 밀던 손은 1.5초가 지나면 세지 않는다.
        await p.wait_for_timeout(1200)
        await touch('Start', rest, (*spots['tab'], 14, 1))
        await p.evaluate("()=>{window.tab=q('.tabs>*'); patch({deck:{...s.deck,modes:s.deck.modes.map(m=>({...m,id:m.id+'2'})),modeId:s.deck.modeId+'2'}})}")
        assert await p.evaluate('!tab.isConnected')
        await touch('End', (*spots['tab'], 14, 1))
        await p.locator(held + '[data-phase=ready]').wait_for()
        await other('hold', wait=600); assert await p.evaluate("sent('press').at(-1).gesture") == 'hold', await p.evaluate("q('.toast').textContent")
        # 모두 뗀 다음에도 한 번 누르면 한 번이다.
        await touch('End'); n = await count('press')
        await touch('Start', (*spots['tap'], 14, 0)); await touch('End'); await p.wait_for_timeout(40)
        assert await count('press') == n + 1
        # 방금 목록을 밀고 아직 화면에 있는 손도 얹힌 손이다. 그동안 길게 누르기는 실행하지 않는다.
        rest = await scrolled(); await other('hold', wait=600)
        assert await count('press') == n + 1 and '다른 곳' in await p.evaluate("q('.toast').textContent")
        await touch('End')
        # 떼었다는 소식을 놓친 손바닥이 있었어도 첫 손가락부터 길게 누를 수 있다.
        await p.evaluate("q('.top').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,pointerType:'touch',pointerId:900,width:150,height:150,clientX:600,clientY:20}))")
        await touch('Start', (*spots['hold'], 14, 0)); await p.wait_for_timeout(600); await touch('End')
        assert await count('press') == n + 2 and await p.evaluate("sent('press').at(-1).gesture") == 'hold', '없는 손바닥이 길게 누르기를 막는다'
        await p.close()

        # 가만히 얹힌 손이 먼저 잡고 있어도 나중에 닿은 손가락이 음량을 끌고, 쪽을 넘기고, 편집 중인 칸을 옮긴다.
        p = await fresh(); touch, middle = await fingers(p)
        await p.evaluate(pages)
        await open_drawer(p)
        x, y, w, _ = await middle('.fader')
        thumb = (x + w / 2 - 12, y, 14, 0)
        await touch('Start', thumb); await touch('Start', thumb, (x - 40, y, 14, 1))
        for dx in (6, 20, 60): await touch('Move', thumb, (x - 40 + dx, y, 14, 1))
        moved = await p.evaluate("sent('volume').at(-1)?.value"); assert moved, '얹힌 엄지가 음량 막대를 붙들었다'
        await touch('End', (x + 20, y, 14, 1)); n = await p.evaluate("sent('volume').length")
        for dx in (6, 20, 40): await touch('Move', (thumb[0] - dx, *thumb[1:]))
        await touch('End'); assert await p.evaluate("sent('volume').length") == n, '물러난 엄지가 음량을 바꿨다'
        await close_drawer(p)
        x, y, w, h = await middle('.app-header'); a = (x + w / 2 - 80, y, 14)
        for thumb in ((1274, 400, 14, 0), (x - 30, y, 14, 0)):      # 화면 테두리와 바로 그 머리띠
            await p.evaluate("events.length=0"); await p.evaluate(pages)
            await touch('Start', thumb); await touch('Start', thumb, (*a, 1))
            for dx in (20, 60, 95): await touch('Move', thumb, (a[0] - dx, y, 14, 1))
            await touch('End', (a[0] - 95, y, 14, 1)); await touch('End')
            assert await p.evaluate("sent('page').length") == 1, ('얹힌 손이 쪽 넘기기를 막았다', thumb)
        await p.evaluate("patch({edit:{...s.edit,active:true}})"); thumb = (1274, 400, 14, 0)
        (ax, ay, *_), (bx, by, *_) = await middle('[data-cell="1"]'), await middle('[data-cell="6"]')
        await touch('Start', thumb); await touch('Start', thumb, (ax, ay, 14, 1))
        for part in (.2, .6, 1): await touch('Move', thumb, (ax + (bx - ax) * part, ay + (by - ay) * part, 14, 1))
        # 끌고 있는 동안 다른 칸에 닿은 손가락은 아무것도 하지 않는다.
        (cx, cy, *_), here = await middle('[data-cell="3"]'), (bx, by, 14, 1)
        await touch('Start', thumb, here, (cx, cy, 14, 2)); await touch('End', (cx, cy, 14, 2))
        await touch('End', here); await p.wait_for_timeout(40)
        assert await p.evaluate("JSON.stringify(sent('edit.swap'))") == '[{"t":"edit.swap","a":1,"b":6}]' and await p.evaluate("q('.sheet').hidden")
        await touch('Start', thumb, (ax, ay, 14, 1)); await touch('End', (ax, ay, 14, 1))
        assert await p.evaluate("q('.sheet').dataset.page") == 'edit'
        await touch('End'); await p.keyboard.press('Escape'); await p.wait_for_timeout(350)
        # 칸을 끌던 손이 떼었다는 소식을 놓쳤어도 다음 손이 칸을 고른다.
        await touch('Start', (ax, ay, 14, 0)); await touch('Move', (ax + 40, ay, 14, 0)); assert await p.evaluate("q('.cap.moving')?.dataset.cell") == '1'
        await p.evaluate("window.lost=new AbortController(),['pointerup','lostpointercapture'].forEach(t=>window.addEventListener(t,e=>e.stopImmediatePropagation(),{capture:true,signal:lost.signal}))")
        await touch('End'); await p.evaluate('lost.abort()'); assert await p.evaluate("q('.cap.moving')?.dataset.cell") == '1'
        await touch('Start', (bx, by, 14, 0)); await touch('End'); assert await p.evaluate("q('.sheet').dataset.page==='edit'&&!q('.sheet').hidden&&!q('.cap.moving')&&sent('edit.swap').length===1"), '떼었다는 소식을 놓친 손이 칸을 붙들고 있다'
        await p.close()
        print('남은 손 회귀 · 목록을 밀던 손이 남은 동안의 키·단추·음량·쪽·손바닥·길게 누르기, 사라진 자리에서 뗀 손, 얹힌 엄지와 음량·쪽·편집 통과')

    async def called_sheets():
        # 연결이 깜빡여도 하던 일이 닫히지 않는다. 컴퓨터를 옮기면 닫히지만 배열을 고치던 판은 그때도 남는다.
        p = await fresh()
        page = "q('.sheet').hidden?'':q('.sheet').dataset.page"
        async def route(**k): await p.evaluate("k=>patch({route:window.at={...(window.at??s.route),...k}})", k)
        here, there = await p.evaluate("[s.route.target,s.hosts.find(h=>h.id!==s.route.target).id]")
        async def blink(epoch):
            for k in (dict(phase='delayed'), dict(phase='lost', target=None), dict(phase='controlling', target=here, epoch=epoch)):
                await route(**k); await p.evaluate("patch({monitor:s.monitor})")
        await p.evaluate("q('.tools .settings').click()")
        await blink(501)
        assert await p.evaluate(page) == 'settings', '깜빡인 연결에 설정이 닫혔다'
        await route(phase='switching', target=None, expected=there)
        assert await p.evaluate(page) == '', '컴퓨터를 옮기는데 설정이 덱을 가린다'
        await route(phase='controlling', target=there, expected=None, epoch=502)
        # 기록은 컴퓨터가 끝냈다고 할 때까지 보인다. 그동안 온 파일이 끝나면 돌아온다. 취소도 엔진의 답을 듣고 닫는다.
        rec = "state=>patch({edit:{...s.edit,active:true,recording:state&&{cell:3,hostId:s.hosts[0].id,state,legend:null,reason:null}}})"
        await p.evaluate(rec, 'waiting')
        for k in (dict(phase='delayed'), dict(phase='switching', target=None, expected=here), dict(phase='controlling', target=here, expected=None, epoch=503)):
            await route(**k); assert await p.evaluate(page) == 'recording', ('기록하는 동안', k)
        await p.evaluate("data=>patch({incoming:data})", mock['preview']); assert await p.evaluate(page) == 'incoming'
        await p.evaluate("patch({incoming:null})"); assert await p.evaluate(page) == 'recording', '파일을 닫자 기록이 사라졌다'
        await p.locator('.sheet').get_by_text('취소', exact=True).click()
        await p.evaluate("patch({monitor:s.monitor})")
        assert await p.evaluate("sent('edit.record.cancel').length===1") and await p.evaluate(page) == 'recording'
        await p.evaluate(rec, None); assert await p.evaluate(page) == ''
        # 이름을 적던 판은 연결이 깜빡이거나 컴퓨터를 옮겨도 적던 것과 함께 남는다.
        await p.evaluate("q('.cap').click()"); assert await p.evaluate(page) == 'edit'
        name = p.locator('.sheet input[type=text], .sheet input:not([type])').first; await name.fill('적던 이름')
        await blink(504); await route(phase='switching', target=None, expected=there); await route(phase='controlling', target=there, expected=None, epoch=505)
        assert await p.evaluate(page) == 'edit' and await name.input_value() == '적던 이름', '적던 이름이 사라졌다'
        await p.evaluate("patch({edit:{...s.edit,active:false}})"); assert await p.evaluate(page) == ''
        await p.close()
        print('부른 판 회귀 · 깜빡인 연결에 남는 설정, 옮기면 닫힘, 기록과 겹친 파일, 답을 듣고 닫는 취소, 적던 이름 유지 통과')

    async def away():
        p = await fresh()
        await p.evaluate("patch({deck:{...s.deck,pinned:true,cause:'asked',away:{name:'Google Chrome',canReturn:true},slots:s.deck.slots.map(k=>({...k,state:k.state==='empty'?'empty':'locked',reason:{code:'away'}}))}})")
        head = await p.locator('.app-header').inner_text()
        assert 'Google Chrome' in head and '고정 해제' in head, head
        assert await p.evaluate("!q('.app-header').inert && !q('.app-actions').inert && !q('.navigation').getClientRects().length")
        await clean(p)
        await p.get_by_role('button', name='고정 해제', exact=True).tap()
        assert await p.evaluate("JSON.stringify(sent('pin'))") == '[{"t":"pin","on":false}]'
        await p.locator('.home-button').tap()
        assert await p.evaluate("sent('home').length===1 && sent('home')[0].on===true")
        await p.locator('.app-actions .solid').tap()
        assert await p.evaluate("sent('pin.return').length===1 && !sent('press').length")
        # 앞의 앱과 상관없는 키는 그동안에도 듣는다. 잠긴 키는 누르면 까닭을 말하고 아무것도 보내지 않는다.
        await p.evaluate("""patch({deck:{...s.deck,pinned:true,cause:'asked',away:{name:'Google Chrome',canReturn:true},slots:s.deck.slots.map(k=>
          k.cell===6?{...k,actionId:'common.play',label:{ko:'재생·일시정지',en:'Play/Pause'},gesture:'tap',hold:null,double:null}:{...k,state:'locked',reason:{code:'away',params:{app:'Blender'}}})}})""")
        await p.wait_for_timeout(500)
        assert await p.evaluate("!q('.keys').inert && !q('.keys.paused') && q('[data-cell=\"6\"]').ariaDisabled==='false' && q('[data-cell=\"5\"]').ariaDisabled==='true'")
        await clean(p)
        await p.locator('[data-cell="5"]').tap(force=True)
        assert await p.evaluate("!sent('press').length && q('.toast').textContent.includes('Blender')"), await p.evaluate("q('.toast').textContent")
        await p.wait_for_timeout(500)
        await p.locator('[data-cell="6"]').tap()
        assert await p.evaluate("sent('press').length===1 && sent('press')[0].cell===6 && sent('press')[0].gesture==='tap'")
        # 이름을 모르는 앱이 앞에 있어도 풀 수 있다.
        await p.evaluate("patch({deck:{...s.deck,pinned:true,away:{name:'',canReturn:false}}})")
        await p.get_by_role('button', name='고정 해제', exact=True).tap()
        assert await p.evaluate("sent('pin').length===2")
        await p.evaluate("patch({deck:s.deck})")
        assert await p.evaluate("q('.navigation').getClientRects().length>0")
        await p.close()
        print('고정 회귀 · 다른 앱이 앞에 있을 때 고정 해제, 기본 덱, 돌아가기, 앱과 상관없는 키, 이름을 모르는 앱, 탭 숨김과 복귀 통과')

    async def approval_focus():
        p = await fresh(True)
        await p.evaluate("""()=>{
          window.asks=[1,2,3].map(i=>({id:'q'+i,app:'Blender',label:'키 '+i,legend:{kind:'keys',keys:['Ctrl',String(i)]}}));
          window.ask=ids=>patch({approvals:asks.filter(a=>ids.includes(a.id))});
          patch({meta:{...s.meta,view:'apps'}}); ask(['q1','q2','q3']);
        }""")
        await p.get_by_role('button', name='승인', exact=True).first.focus()
        await p.keyboard.down('Enter')
        assert await p.evaluate("JSON.stringify(sent('approval').map(e=>e.id))") == '["q1"]'
        await p.evaluate("ask(['q2','q3'])")
        # 줄에 초점이 있고, 누르고 있는 Enter는 다음 줄을 승인하지 않는다.
        assert await p.evaluate("document.activeElement.matches('.approval-row') && document.activeElement.ariaLabel.startsWith('키 2')")
        for _ in range(3): await p.keyboard.down('Enter')
        await p.keyboard.up('Enter')
        await p.keyboard.press('Enter')
        assert await p.evaluate("sent('approval').length") == 1
        await p.keyboard.press('Tab')
        await p.keyboard.press('Enter')
        assert await p.evaluate("JSON.stringify(sent('approval').at(-1))") == '{"t":"approval","id":"q2","allow":false}'
        # 상태만 다시 오면 초점은 그 자리의 같은 단추에 남는다.
        await p.get_by_role('button', name='승인', exact=True).last.focus()
        await p.evaluate("ask(['q2','q3']); patch({apps:s.apps})")
        assert await p.evaluate("document.activeElement.innerText==='승인' && document.activeElement.closest('.approval-row').ariaLabel.startsWith('키 3')")
        await p.evaluate("ask(['q2'])")
        assert await p.evaluate("document.activeElement.matches('.approval-row') && document.activeElement.ariaLabel.startsWith('키 2')")
        await p.evaluate("ask([])")
        assert await p.evaluate("document.activeElement!==document.body && document.activeElement.innerText.includes('연동')")
        await p.close()
        print('승인 회귀 · 사라진 줄 다음 줄로 초점, 누르고 있는 Enter 한 번만, 상태를 다시 받아도 같은 단추, 마지막 승인 뒤 제목 통과')

    async def expiry():
        # 체험판도 진짜 프로그램처럼 시간이 다하면 창을 닫고, 까닭과 다음 할 일을 보인다.
        async def demo(scene):
            page = await browser.new_page(viewport=dict(width=980, height=700))
            page.set_default_timeout(3000)
            page.on('pageerror', lambda e: errors.append(('만료 회귀', str(e))))
            await page.clock.install()
            await page.goto(base + '/demo/Computer.html?scene=' + scene)
            await page.clock.run_for(300)
            return page
        for scene in ('confirm', 'recorder', 'captured', 'compare'):
            page = await demo(scene)
            await page.locator('main.overlay').wait_for()
            seconds = int(await page.locator('.deadline').evaluate('e=>parseInt(e.textContent)'))
            assert 5 < seconds <= 120, (scene, seconds)
            await page.clock.run_for((seconds - 2) * 1000)
            assert await page.locator('main.overlay').count() == 1, scene
            await page.clock.run_for(3000)
            assert await page.locator('main.overlay').count() == 0, scene
            assert await page.locator('.host-notice').is_visible(), scene
            await page.close()
        page = await demo('qr')
        await page.clock.run_for(121_000)
        assert await page.locator('.qr').count() == 0
        text = await page.locator('.host-view').inner_text()
        assert '만료' in text or '시간' in text, text
        assert await page.evaluate("[...document.querySelectorAll('.deadline')].every(e=>!e.textContent)")
        first = page.locator('.registration button').first
        assert await first.evaluate("b=>b.matches('.solid') && b.innerText.includes('QR')")
        await first.evaluate('b=>b.click()')
        await page.clock.run_for(400)
        assert await page.locator('.registration .qr').is_visible()
        assert await page.locator('.registration .deadline').evaluate('e=>parseInt(e.innerText)>=119')
        await page.close()
        page = await demo('pair-compare')
        await page.locator('.registration button:not(.solid)').first.evaluate('b=>b.click()')
        await page.clock.run_for(400)
        assert not await page.locator('.registration .solid,.registration .qr').count()
        assert await page.locator('.registration button').inner_text() == '닫기'
        await page.close()
        print('만료 회귀 · 확인·기록·기록함·비교 창 만료, 만료된 QR을 새 코드로 교체, 명시적 거절 뒤 닫기 통과')

    async def try_layouts():
        p = await fresh()
        await p.evaluate("""()=>{
          const prefs={...s.prefs,theme:'dark',motion:'reduced',textScale:1.3};
          patch({prefs,library:{...s.library,apps:[]}});s.prefs=prefs;
        }""")
        await p.locator('[data-opens=library]').tap()
        search = p.locator('.sheet input[type=search]')
        await search.fill('포토샵')
        await p.locator('.catalog-open').tap()
        assert await p.evaluate("q('.sheet').ariaModal==='true' && q('.viewport').inert && q('.top').inert")
        assert not await p.locator('.rail .mic').is_visible()
        assert await search.input_value() == '포토샵'
        assert await p.locator('[data-preview]').count() == 1
        assert await p.locator('[data-preview=photoshop]').is_visible()
        await search.fill('')
        assert await p.evaluate("""()=>{
          const refs=qa('[data-preview]').map(b=>b.dataset.preview), decks=mock.pages.filter(d=>d.hostId==='win'&&d.shape);
          return refs.length>=26 && refs.length===new Set(refs).size && decks.every(d=>refs.includes(d.app.ref));
        }""")
        for typed, app in [('엣지', 'chrome'), ('웨일', 'chrome'), ('Whale', 'chrome'), ('탐색기', 'files'), ('브이에스 코드', 'vscode')]:
            await search.fill(typed)
            assert await p.locator('[data-preview]').count() == 1
            assert await p.locator(f'[data-preview={app}]').is_visible()
        await search.fill('줌')
        await p.locator('[data-preview=zoom]').tap()
        await p.locator('.eight .cap').first.wait_for()
        await p.wait_for_timeout(400)
        assert await p.locator('.exit-demo').is_visible()
        # 웹 체험판에 없는 종료 버튼도 놓인 실제 앱 머리띠다.
        for width, height in [(960,580), (800,1280), (390,844), (1280,800)]:
            await p.set_viewport_size(dict(width=width,height=height))
            assert await p.evaluate('''()=>{
              const demo=q('.tools .demo'), exit=q('.exit-demo'), text=demo.querySelector('span');
              const range=document.createRange(); range.selectNodeContents(text);
              const r=demo.getBoundingClientRect(), x=exit.getBoundingClientRect(), s=range.getBoundingClientRect();
              return text.textContent==='체험 중' && range.getClientRects().length===1 &&
                r.left<=s.left && s.right<=r.right && s.top>=r.top && s.bottom<=r.bottom &&
                r.right+7.9<=x.left && r.y===x.y && x.right<=innerWidth && x.height>=48 &&
                q('.tools').scrollWidth<=q('.tools').clientWidth+1;
            }'''), (width,height)
        assert 'PC 마이크' in await p.locator('.rail .mic').inner_text()
        assert await p.evaluate("document.documentElement.dataset.motion==='reduced'")
        await p.locator('.keys .cap').first.tap()
        await p.evaluate("patch({deck:s.deck,route:s.route})")
        await p.wait_for_timeout(300)
        assert await p.locator('.eight').is_visible()
        assert await p.evaluate("!sent('app.open').length && !sent('app.add').length && !sent('press').length")
        await p.locator('.exit-demo').tap()
        assert await p.evaluate("sent('ready').length===2 && q('main').inert")
        await p.evaluate("patch(s)")
        await p.wait_for_timeout(400)
        assert not await p.locator('.exit-demo').count()
        await p.locator('.keys .cap[data-state=ready]').first.tap()
        assert await p.evaluate("sent('press').length===1")
        await p.close()
        print('배열 체험 회귀 · 미설치 앱, 한글 검색, 실제 PC 전송 차단, 체험 종료 뒤 새 상태와 입력 복귀 통과')

    async def deck_shapes():
        p = await fresh()
        await p.evaluate("""()=>{
          window.choose=(name,shape,more={})=>{
            const d=mock.pages.find(d=>d.hostId==='win'&&d.app?.ref===name&&d.shape===shape);
            if(!d)throw Error(name+' '+shape);
            s.deck={...d,cause:'followed',revision:s.deck.revision+1,app:{...d.app,ref:'windows:'+name}};
            patch({deck:s.deck,jobs:[],prefs:{...s.prefs,motion:'reduced',...more}});
          };
          window.countRows=()=>{
            const rows=new Map();
            for(const k of qa('.keys .cap'))if(k.offsetWidth){
              const b=k.getBoundingClientRect();
              if(Math.min(b.width,b.height)<48||!k.contains(document.elementFromPoint(b.left+b.width/2,b.top+b.height/2)))return [-1];
              rows.set(b.top,1+(rows.get(b.top)||0));
            }
            return [...rows.values()];
          }
        }""")
        for ref, shape, rows in [('chrome','navigation',[3,5,4]),('zoom','focus',[2,3,3]),('teams','focus',[2,5,5]),
                                 ('vscode','list',[2]*6),('obs','scenes',[3,3,6]),('resolve','timeline',[4,4,4]),
                                 ('spotify','player',[6,6])]:
            await p.evaluate("([n,k])=>choose(n,k)",[ref,shape])
            await p.wait_for_timeout(360)
            actual = await p.evaluate('countRows()')
            assert actual == rows,(ref,shape,rows,actual)
            # 1~12번 칸의 손가락 좌표, 이름표와 토큰은 모양이 달라져도 같은 동작이다.
            idx = await p.evaluate("""()=>s.deck.slots.findLastIndex(k=>k.state==='ready'&&k.gesture==='tap'&&!k.double)""")
            assert idx>=0,ref
            before = await p.evaluate("sent('press').length")
            await p.locator(f'.keys .cap[data-cell="{idx+1}"][data-phase=ready]').tap()
            await soon(p, f"sent('press').length==={before+1}", ref)
            assert await p.evaluate("i=>sent('press').at(-1).cell===i+1&&sent('press').at(-1).token===s.deck.slots[i].token",idx),ref
        # 같은 보조 동작을 다른 손짓에 할당해도 이전에 저장된 표시와 뒤섞이지 않는다.
        await p.evaluate("choose('vscode','list')")
        for gesture, expected in [('hold', '길게'), ('double', '두 번'), ('hold', '길게')]:
            prefix = await p.evaluate("""kind=>{
              const slots=s.deck.slots.slice(), extra={label:{ko:'찾기',en:'Find'},action:slots[1].actionId};
              slots[0]={...slots[0],gesture:'tap',hold:kind==='hold'?{...extra,kind:'secondary'}:null,
                  double:kind==='double'?extra:null,token:kind};
              patch({deck:s.deck={...s.deck,revision:s.deck.revision+1,slots}});
              const face=qa('.keys [data-cell="1"] .key-face').find(el=>el.style.opacity!=='0');
              return getComputedStyle(face.querySelector('.detail'),'::before').content;
            }""", gesture)
            assert expected in prefix, (gesture, prefix)
        await p.evaluate("choose('zoom','focus')")
        await p.wait_for_timeout(350)
        await p.evaluate("""()=>{
          const slots=s.deck.slots.slice();slots[11]={...slots[2],cell:12,token:'custom12'};
          patch({deck:s.deck={...s.deck,revision:s.deck.revision+1,slots}});
        }""")
        await p.wait_for_timeout(350)
        assert await p.evaluate("countRows()") == [2,5,5]
        await p.locator('.keys .cap[data-cell="12"][data-phase=ready]').tap()
        assert await p.evaluate("sent('press').at(-1).token==='custom12'")
        await p.evaluate("choose('chrome','navigation',{keyLayout:'grid'})")
        assert await p.evaluate("!q('.key-area').dataset.shape")
        for scale in (1.3,1.5):
            for ref,shape,rows in [('spotify','player',[6,6]),('zoom','focus',[2,3,3]),('chrome','navigation',[3,5,4])]:
                await p.evaluate("([r,s,t])=>choose(r,s,{textScale:t})",[ref,shape,scale])
                await p.wait_for_function("s=>q('.key-area').dataset.shape===s",arg=shape)
                assert await p.evaluate("countRows()") == rows,(ref,scale)
        await p.set_viewport_size(dict(width=880,height=640))
        await p.wait_for_function("!q('.key-area').dataset.shape")
        await p.set_viewport_size(dict(width=1280,height=800))
        await p.wait_for_function("q('.key-area').dataset.shape==='navigation'")
        await p.close()
        print('앱별 배열 회귀 · 행별 밀도, 터치와 토큰, 빈칸 편집, 격자·큰 글씨·작은 창 전환 통과')

    async def lock_dashboard():
        p = await fresh()
        await p.locator('[data-opens=history]').tap()
        await p.locator('.sheet[data-page=history]').wait_for()
        await p.evaluate("""()=>{
          window.locked={...s.route,target:null,phase:'waiting',reason:{code:'host_locked'},expected:'win'};
          window.sample=structuredClone(s.monitor);
          Object.assign(sample.hosts.win,{cpu:0,gpu:95,temp:59,ramUsed:0,ramTotal:64,vramUsed:4,vramTotal:8,diskUsed:0,
            history:{cpu:[20,30,null,90,0],gpu:[95,95,95,95,95]}});
          patch({route:locked,monitor:sample});
        }""")
        assert await p.evaluate("""()=>{
          const text=q('.dashboard').innerText;
          return q('.keys').inert && q('.app-header').inert && !q('.gate').getClientRects().length &&
            !q('.rail').getClientRects().length && !q('.dashboard button') && !q('.app-header').getClientRects().length &&
            q('.dashboard .cpu .reading').textContent==='0%' && q('.gpu .reading').textContent==='95%' &&
            q('.gpu .heat').textContent.includes('59') && q('.ram .dial').textContent==='0%' &&
            q('.vram .dial').textContent==='50%' && q('.disk .dial').textContent==='0%' &&
            q('.cpu .graph path:last-child').getAttribute('d').split('M').length===3 &&
            !text.includes('Blender') && q('.lock-status').innerText.includes('잠금');
        }""")
        assert await p.evaluate("q('.sheet').hidden && !q('.departure') && !q('[data-opens=history]')")
        await p.evaluate("patch({route:s.route})")
        await p.locator('[data-opens=library]').tap()
        await p.locator('.sheet[data-page=library]').wait_for()
        await p.evaluate("patch({route:locked})")
        assert await p.evaluate("q('.sheet').hidden && !q('.departure') && !q('[data-opens=library]')")
        # 대시보드 수치는 눌러도 입력이 아니다. 신호 지연과 시스템 설정 변경을 따로 확인한다.
        await p.locator('.cpu .graph').tap()
        await p.evaluate("sample.hosts.win.ageMs=2950;patch({monitor:sample})")
        await p.locator('.dashboard.stale').wait_for(timeout=2000)
        assert await p.evaluate("sent('press').length===0 && sent('capture').length===0 && q('.reading-age').innerText.includes('지연')")
        await p.evaluate("patch({monitor:{hosts:{},nodes:[]}})")
        assert await p.locator('.no-readings').is_visible() and not await p.locator('.trends').is_visible()
        await p.evaluate("patch({prefs:{...s.prefs,lang:'en'},route:{...locked,expected:'mac'},monitor:s.monitor})")
        assert await p.locator('.cpu').is_visible() and not await p.locator('.gpu').is_visible()
        assert await p.locator('.lock-status').inner_text() == 'Screen locked'
        await p.evaluate("patch({route:{...locked,reason:{code:'host_paused'}}})")
        assert await p.locator('.gate h2').is_visible() and not await p.locator('.dashboard').is_visible()
        await p.evaluate("patch({route:s.route})")
        assert not await p.locator('.rail').is_visible() and await p.locator('.drawer-toggle').is_visible() and await p.locator('.app-header').is_visible()
        await p.wait_for_timeout(300)
        await p.locator('.keys .cap[data-state=ready]').first.tap()
        assert await p.evaluate("sent('press').length===1")
        await p.close()
        print('잠금 회귀 · 두 부하의 분리, 0과 미지원·지연·중단, 기기 선택, 잠금 해제 후 키 복귀 통과')

    async def app_audio():
        p = await fresh()
        await p.evaluate("""() => {
          const song = {gen:7,title:'Example',artist:'Test',playing:true,previous:true,toggle:true,next:true};
          const mixer = ['Browser','Game','Game'].map((name,i) => ({ref:'ch'+i,name,volume:30+i,muted:false}));
          window.focusApp = (name,spotify=song,railView='auto') => {
            const deck = mock.pages.find(d=>d.hostId===s.route.target && d.app?.ref===name);
            s.deck = {...deck,revision:s.deck.revision+1,app:{...deck.app,ref:'windows:'+name}};
            s.audio = {...s.audio,spotify,mixer};
            patch({deck:s.deck,jobs:[],prefs:{...s.prefs,railView},audio:s.audio});
          };
          focusApp('spotify')
        }""")
        await p.wait_for_timeout(350)
        play = p.locator('.transport button').nth(1)
        assert await play.is_visible() and 'Example' in await p.locator('.now-playing').inner_text()
        assert not await p.locator('.cover.timed').count()
        await p.evaluate("patch({audio:{...s.audio,spotify:{...s.audio.spotify,elapsedSec:72,durationSec:288}}})")
        assert '01:12 / 04:48' in await p.locator('.now-playing .service').inner_text()
        assert await p.locator('.cover.timed').evaluate("e=>e.style.getPropertyValue('--played')==='0.25turn'")
        assert await p.locator('.record').evaluate("e=>getComputedStyle(e).animationPlayState==='running'")
        await p.emulate_media(reduced_motion="reduce")
        assert await p.locator('.record').evaluate("e=>getComputedStyle(e).animationName==='none'")
        await p.emulate_media(reduced_motion="no-preference")
        await play.tap()
        assert await p.evaluate("sent('spotify').length===1 && sent('spotify').every(e=>e.gen===7 && e.token===s.audio.token && e.command==='play' && e.on===false)")
        # 재생 세션이 바뀌는 동안 누른 키를 새 플레이어에 보내지 않는다.
        await play.hover(); await p.mouse.down()
        await p.evaluate("patch({audio:{...s.audio,spotify:{...s.audio.spotify,gen:8}}})")
        await p.mouse.up()
        assert await p.evaluate("sent('spotify').length===1")
        await p.evaluate("patch({audio:{...s.audio,spotify:{...s.audio.spotify,playing:false,elapsedSec:30,durationSec:2}}})")
        assert not await p.locator('.cover.timed').count()
        assert await p.locator('.record').evaluate("e=>getComputedStyle(e).animationPlayState==='paused'")
        # 한 세션만 있을 때 전용 음량이 보인다. 재생 명령이나 시스템 음량과 독립적이다.
        own = p.locator('.player-mix .mixer-row')
        assert not await own.count()
        await p.evaluate("""()=>{
          const track = {name:'Spotify',ref:'track',volume:53,muted:false};
          window.sessionAudio = (...channels)=>patch({audio:{...s.audio,mixer:channels}});
          window.track = track;
          sessionAudio(...s.audio.mixer,track);
        }""")
        slider = own.locator('input')
        await p.wait_for_timeout(300)
        assert await slider.input_value() == '53'
        await slider.press('ArrowRight')
        await own.locator('button').tap()
        assert await p.evaluate("""()=>{
          const [v]=sent('channel.volume'), [m]=sent('channel.mute');
          return v?.token===s.audio.token && v.ref==='track' && v.value===54 &&
            m?.token===s.audio.token && m.ref==='track' && m.on && !sent('volume').length && !sent('mute').length;
        }""")
        await p.evaluate("sessionAudio({...track,volume:68,muted:true})")
        assert await slider.input_value() == '68' and await own.locator('button').get_attribute('aria-pressed') == 'true'
        await own.locator('button').hover(); await p.mouse.down()
        await p.evaluate("sessionAudio({...track,ref:'replacement'})")
        await p.mouse.up()
        await p.evaluate("sessionAudio(track,{...track,name:'SPOTIFY',ref:'other'})")
        assert not await own.count() and await p.evaluate("sent('channel.mute').length===1 && sent('channel.volume').length===1")
        await p.evaluate("events.length=0")
        await p.evaluate("focusApp('spotify',null)")
        assert await play.is_disabled() and 'Example' not in await p.locator('.now-playing').inner_text()
        await p.evaluate("focusApp('spotify',undefined,'performance')")
        # 오른쪽을 성능 화면으로 지정해도 음악 전용 배치의 본문에는 재생기가 남는다.
        await open_drawer(p)
        assert await p.locator('.key-area .transport').is_visible() and await p.locator('.metrics').is_visible()
        assert await p.locator('.transport').count() == 1
        await p.evaluate("patch({prefs:{...s.prefs,railView:'performance',keyLayout:'grid'}})")
        assert not await play.is_visible() and await p.locator('.metrics').is_visible()
        await p.evaluate("focusApp('chrome',null)")
        await p.wait_for_timeout(350)
        await p.locator('.mix-card').tap()
        rows = p.locator('.mixer-row')
        await rows.first.wait_for()
        assert await rows.count()==3 and await rows.locator('strong').all_text_contents()==['Browser','Game 1','Game 2']
        await p.wait_for_timeout(350)
        await rows.first.locator('input').press('ArrowRight')
        await rows.last.locator('button').tap()
        assert await p.evaluate("""()=>{
          const [v]=sent('channel.volume'), [m]=sent('channel.mute');
          return v?.token===s.audio.token && v.ref==='ch0' && v.value===31 && m?.token===s.audio.token && m.ref==='ch2' && m.on
            && !sent('volume').length && !sent('mute').length;
        }""")
        await p.close()
        print('앱별 소리 회귀 · Spotify 세션 변경과 정지, 성능 고정, 같은 이름의 앱 음량과 음소거 분리 통과')

    async def rail():
        p = await fresh()
        await open_drawer(p)
        await p.evaluate("window.orig=qa('.rail button,.rail .mic-name,.rail .graph,.rail .job,.rail .output-name,.rail .meter,.rail .percent-readout')")
        box=await p.locator('.mic-name strong').first.bounding_box()
        await p.mouse.move(box['x']+10,box['y']+5)
        await p.mouse.down()
        await p.evaluate("patch({audio:s.audio,monitor:s.monitor,jobs:s.jobs})")
        await p.mouse.up()
        assert await p.evaluate("sent('mic').length===1 && orig.every(x=>x.isConnected)")
        # 누르는 사이에 마이크가 다른 것으로 바뀌었으면 버린다. 출력만 바뀐 것은 이 단추와 상관없다.
        await p.mouse.down()
        await p.evaluate("patch({audio:{...s.audio,mics:s.audio.mics.map(m=>({...m,token:m.token+'+'}))}})")
        await p.mouse.up()
        assert await p.evaluate("sent('mic').length===1")
        await p.evaluate("patch({audio:s.audio})"); await p.wait_for_timeout(300); await p.mouse.down()
        await p.evaluate("patch({audio:{...s.audio,token:'changed'}})")
        await p.mouse.up()
        assert await p.evaluate("sent('mic').length===2")
        await p.evaluate("""()=>{
          patch({audio:{...s.audio,output:{...s.audio.output,state:'unsupported',reason:{code:'output_no_volume'}}},
            jobs:[{...s.jobs[0],unit:'percent',done:45,total:100}]});
        }""")
        assert await p.evaluate("q('.output').disabled && q('.output-reason').innerText.includes('조절') && !q('.job').innerText.includes('45 / 100')")
        await p.evaluate("patch({route:{...s.route,phase:'waiting',reason:{code:'host_locked'},target:null,expected:null}})")
        assert await p.evaluate("""()=>{
          const rows=qa('.observer');
          return rows.length===2 && rows.every(el=>el.getBoundingClientRect().height===rows[0].getBoundingClientRect().height)
            && !q('.mic').getClientRects().length && !q('.meter').getClientRects().length && qa('.comparison').length===2
        }""")
        await p.evaluate("patch({audio:s.audio,jobs:s.jobs,route:s.route})")
        await open_drawer(p)
        for lang in ['ko','en']:
            for scale in [1,1.15,1.3,1.5]:
                await p.evaluate("""([textScale,lang])=>{
                  patch({prefs:{...s.prefs,lang,textScale},audio:{...s.audio,output:{...s.audio.output,
                    name:'DELL U3223QE (NVIDIA High Definition Audio)',muted:true}}})
                }""",[scale,lang])
                await p.evaluate("document.fonts.ready")
                issues = await p.evaluate(audit)
                errors.extend((f'장치 이름 {scale} {lang}', issue) for issue in issues)
                geo = await p.evaluate("""()=>{
                  const rect=s=>q(s).getBoundingClientRect();
                  const area=rect('.rail'), end=rect('.other-mic').bottom;
                  q('.keys').scrollTop=700;
                  return [area.top===rect('.rail').top, end<=area.bottom, area.bottom<=innerHeight,
                    rect('.mic').bottom<=area.bottom && rect('.capture').bottom<=area.bottom,
                    q('.rail').scrollHeight<=q('.rail').clientHeight+1,
                    rect('.output-name').height<=2*parseFloat(getComputedStyle(q('.output-name')).lineHeight)+1,
                    rect('.meter').bottom<=rect('.metric-bottom').top && rect('.metric-bottom').bottom<=rect('.job-button').top,
                    q('.keys').scrollTop===0 && getComputedStyle(q('.keys')).gridTemplateColumns.split(' ').length===4];
                }""")
                assert all(geo), (scale,lang,geo)
                await p.evaluate("q('.keys').scrollTop=0")
                if lang=='ko' and scale==1.3:
                    if proofs: await p.screenshot(path=proofs/'long-output.png', animations="disabled")
        await p.evaluate("""()=>{
          const monitor=structuredClone(s.monitor);
          monitor.hosts.win.ageMs=2650;
          monitor.nodes[0].ageMs=44650;
          patch({monitor,prefs:s.prefs,audio:s.audio});
        }""")
        await p.locator('.metrics').tap()
        await p.locator('.observations .stale').first.wait_for()
        assert await p.locator('.remote .lag').is_visible()
        assert await p.locator('.observations .age').first.inner_text()!='2초 전'
        await p.locator('.sheet-header button').hover()
        await p.mouse.down()
        await p.evaluate("patch({monitor:s.monitor})")
        await p.mouse.up()
        await p.locator('.sheet').wait_for(state='hidden')
        await p.close()
        print('조작부 회귀 · 누른 채 패치, 식별자 변경 차단, 출력 사유, 긴 장치명 두 언어·네 배율, 3초·45초 경과 통과')

    async def desktop():
        p = await fresh(True)
        await p.wait_for_timeout(1150)
        seconds = 'e=>parseInt(e.textContent)'
        old = await p.locator('.deadline').evaluate(seconds)
        await p.evaluate("patch({confirm:null,recorder:null,tablets:s.tablets}); patch({pairing:s.pairing})")
        assert await p.locator('.deadline').evaluate(seconds) <= old < 120
        await p.get_by_text('등록 해제',exact=True).first.click()
        await p.evaluate("patch({tablets:s.tablets})")
        assert await p.locator('.confirming').count()==1
        for view, section in [('settings','settings'),('monitor','monitor')]:
            await p.evaluate("view=>patch({meta:{...s.meta,view}})",view)
            await p.locator('input').first.fill('바꾸는 이름')
            await p.evaluate("key=>{window.saved=q('input');patch({status:s.status,[key]:s[key]})}",section)
            assert await p.evaluate("saved===document.activeElement && saved.value==='바꾸는 이름'")
            if view=='settings':
                await p.locator('.host-view .row button').last.click()
                await p.evaluate("patch({settings:s.settings,status:s.status})")
                assert await p.locator('.confirming').count()==1
        await p.set_viewport_size(dict(width=460,height=420))
        await p.evaluate("""()=>{
          window.rec={app:'Blender',label:'추가',state:'waiting',reason:null,legend:null,expiresInMs:30000};
          patch({meta:{...s.meta,window:'overlay'},recorder:rec})
        }""")
        assert await p.evaluate("document.activeElement===q('.prompt button')")
        await p.keyboard.press('Tab')
        await p.evaluate("patch({recorder:{...rec,state:'captured',legend:{kind:'keys',keys:['Ctrl','D']}}})")
        assert await p.evaluate("document.activeElement===qa('.prompt button')[1]")
        await accessibility_focus(p, 'button', '다시 기록')
        await p.evaluate("""patch({recorder:{...rec,state:'captured',legend:{
          kind:'keys',keys:['Ctrl','Shift','Alt','Backspace']}}})""")
        assert await p.locator('.combination').evaluate("""n=>n.innerText==='Ctrl+Shift+Alt+Backspace' &&
          n.offsetHeight<=Math.ceil(parseFloat(getComputedStyle(n).lineHeight))""")
        await p.keyboard.press('Escape')
        assert await p.evaluate("sent('recorder.cancel').length===1")
        await p.evaluate("patch({recorder:null,confirm:{tablet:'Galaxy Tab A11+',key:'Tab',shared:true,expiresInMs:18000}})")
        assert await p.evaluate("q('.device').innerText==='Galaxy Tab A11+' && q('.instruction').innerText==='공유 키보드로 Tab 키를 누르세요'")
        await p.keyboard.press('Escape')
        await p.evaluate("patch({confirm:null,pairing:{...s.pairing,step:'compare',code:'482913',tablet:'Galaxy Tab A11+',expiresInMs:25000}})")
        await p.keyboard.press('Escape')
        assert await p.evaluate("sent('confirm.deny').length===1 && sent('pair.match').at(-1).same===false")
        # 체험판의 배경색을 쓰지 않는 네이티브 통로에서 창과 덮개의 알파를 직접 확인한다.
        from io import BytesIO
        from PIL import Image
        for kind, width, height in [('overlay',460,420), ('main',720,560)]:
            await p.set_viewport_size(dict(width=width,height=height))
            for material, contrast in [(True, False), (False, False), (True, True)]:
                await p.evaluate("""([kind,material,contrast])=>patch({
                  meta:{...s.meta,window:kind,view:'monitor',material,contrast}
                })""",[kind,material,contrast])
                image=Image.open(BytesIO(await p.screenshot(omit_background=True))).convert('RGBA')
                assert image.getpixel((3,3))[3] == (0 if material and not contrast else 255)
                if kind=='main':
                    assert image.getpixel((width-4,3))[3]==255
        await p.evaluate("patch({monitor:{...s.monitor,metrics:true}})")
        switch=p.get_by_role('switch')
        assert '에이전트 사용량' in await switch.inner_text()
        await switch.press('Space')
        assert await p.evaluate("sent('monitor.metrics')")==[dict(t='monitor.metrics',on=False)]
        await p.evaluate("patch({monitor:{...s.monitor,metrics:false}})")
        assert await switch.get_attribute('aria-checked')=='false' and await switch.evaluate('n=>n===document.activeElement')
        assert '조회하지 않습니다' in await p.locator('.metrics-setting .note').inner_text()
        await p.close()
        print('컴퓨터 회귀 · 초기 부분 패치, 만료 역행 방지, 이름·등록 해제·종료 확인 유지, 오버레이 접근성 초점·Escape, 창 재질과 상태 조회 끄기 통과')

    async def host_actions():
        page = await fresh(True)
        phrases = {k: v for k, v in NATIVE.items() if k.startswith('blender') or k == 'resolveScript'}
        await page.evaluate("""phrases=>{
          window.nativeText=phrases;
          window.linkState=(action,steps=null,state='not_found')=>patch({links:[
            {...s.links[0],action,state,steps}, {...s.links[1],action:'disable',state:'installed',steps:nativeText.resolveScript}
          ]});
          patch({meta:{...s.meta,view:'apps'},approvals:[]});
        }""", phrases)
        for lang in ('ko', 'en'):
            await page.evaluate("lang=>patch({meta:{...s.meta,view:'apps',lang}})", lang)
            for action, ko, en in [
                ('install','애드온 설치','Install add-on'),('update','애드온 업데이트','Update add-on'),('remove','애드온 제거','Remove add-on'),
                ('enable','켜기','Turn on'),('disable','끄기','Turn off'),('cancel','그만두기','Cancel'),
            ]:
                await page.evaluate('action=>linkState(action)', action)
                button = page.locator('.integration').first.locator('button')
                assert await button.inner_text() == (ko if lang == 'ko' else en)
                await button.press('Enter')
                assert await page.evaluate("sent('link').at(-1)") == dict(t='link', id='blender', action=action)
            for width, height in [(720, 560), (1100, 800)]:
                await page.set_viewport_size(dict(width=width, height=height))
                await page.evaluate("""()=>{
                  const first=()=>q('.integration'), height=()=>first().offsetHeight;
                  linkState('install',null,'not_installed');
                  const initial=height();
                  linkState(null,nativeText.blenderInstalling,'not_installed');
                  if(first().querySelector('button')||height()!==initial)throw Error('설치 중 단추 또는 높이');
                  linkState('remove',null,'installed');
                  if(height()!==initial)throw Error('설치 후 높이');
                  for(const [key,text] of Object.entries(nativeText)){
                    linkState('cancel',text);
                    const nodes=qa('.integration .note');
                    if(nodes.length!==2 || nodes.some(n=>n.offsetHeight>Math.ceil(parseFloat(getComputedStyle(n).lineHeight)*2)))
                      throw Error(key+' 안내가 두 줄을 넘었습니다');
                  }
                }""")
                assert not await page.evaluate(audit)
        await page.close()
        print('앱 연동 회귀 · 6개 동작과 null, 상태 독립성, 설치 전후 높이, 실제 안내 두 언어와 두 폭 통과')

    async def first_pairing():
        # 개요의 등록 단추는 알림 영역 메뉴처럼 한 번에 QR까지 간다. 이미 보이는 QR과 숫자 비교는 새로 시작하지 않는다.
        page = await fresh(True)
        for step, opens in [('closed', True), ('failed', True), ('done', True), ('open', False), ('compare', False)]:
            await page.evaluate("""step=>{
              patch({meta:{...s.meta,view:'overview'},status:{...s.status,tablet:null,control:'none'},tablets:[],permissions:[]});
              patch({pairing:{step,qr:null,expiresInMs:null,tablet:null,code:step==='compare'?'482913':null,matched:false,reason:step==='failed'?{code:'pair_expired'}:null}});
              events.length=0;
            }""", step)
            await page.get_by_role('button', name='태블릿 등록').press('Enter')
            assert await page.evaluate("events.map(e=>e.t+(e.view?' '+e.view:''))") == ['view tablets'] + ['pair.open'] * opens, step
        # 연결 상태와 무관하게 주변 장치 확인 단계가 없다.
        await page.evaluate("patch({meta:{...s.meta,view:'overview'},pairing:s.pairing,permissions:[],status:{...s.status,tablet:null,control:'none'}})")
        assert await page.get_by_role('button', name='태블릿 등록', exact=True).is_visible()
        await page.evaluate("patch({status:{...s.status,control:'here'}})")
        assert '전환 확인' not in await page.locator('main').inner_text()
        assert await page.get_by_role('button', name='앱 관리', exact=True).is_visible()
        assert not await page.evaluate(audit)
        await page.evaluate("patch({status:s.status})")
        assert not await page.locator('.equipment').count()
        await page.close()
        print('첫 등록 회귀 · 개요에서 등록 시작, QR과 번호 비교 유지, 등록 후 앱 관리 통과')

    async def firewall():
        p = await fresh(True)
        await p.evaluate("""texts=>{
          for(const [lang,labels] of [['ko',['허용됨','일부 네트워크에서만 허용됨','차단됨','확인 불가']],
                                    ['en',['Allowed','Allowed on some networks','Blocked','Unknown']]]){
            patch({meta:{...s.meta,lang,view:'settings',os:'windows'}});
            ['open','partly','blocked',null].forEach((firewall,i)=>{
              patch({settings:{...s.settings,firewall}});
              if(!qa('.host-view .line').some(e=>e.innerText.split('\\n').at(-1)===labels[i]))throw Error(labels[i]);
            });
            patch({meta:{...s.meta,lang,view:'settings',os:'macos'},settings:s.settings});
            if(/방화벽|Firewall/.test(q('.host-view').innerText))throw Error('Mac 방화벽');
            patch({meta:{...s.meta,lang,view:'overview',os:'windows'},status:{...s.status,tablet:{name:'Tab',link:'down'},control:'none'},
              permissions:[{id:'firewall',required:false,title:texts.firewallTitle,why:texts.firewallPartly,state:'missing'}]});
            if(q('.permission .note').textContent!==texts.firewallPartly[lang])throw Error('방화벽 설명');
            q('.permission .solid').click();
            if(sent('permission.open').at(-1)?.id!=='firewall')throw Error('방화벽 허용하기');
          }
        }""", {key:NATIVE[key] for key in ('firewallTitle','firewallPartly')})
        await p.close()
        print('방화벽 회귀 · 허용·일부 허용·차단·확인 불가, Mac 숨김, 선택 안내와 허용 요청 통과')

    async def web_form():
        page = await fresh(True)
        for view in ('settings', 'monitor'):
            await page.evaluate('view=>patch({meta:{...s.meta, view}})', view)
            name = page.locator('input').first
            await name.fill('가' * 40)
            assert await name.input_value() == '가' * 32
            if view == 'settings':
                await page.keyboard.press('Enter')
                assert await page.evaluate("sent('computer.rename').at(-1).name") == '가' * 32
        await page.locator('.web-add').press('Enter')
        address = page.locator('#web-address')
        await accessibility_focus(page, 'textbox', '지켜볼 장비나 서비스의 주소')
        await address.fill('nas.local')
        await page.keyboard.press('Home')
        await page.evaluate("""()=>{
          window.inp=q('#web-address'); window.ended=0;
          inp.addEventListener('compositionend',()=>ended++);
          window.updateNodes=n=>patch({monitor:{...s.monitor,nodes:Array.from({length:n},(_,i)=>({
            ...s.monitor.nodes[0], id:'node'+i, state:'warn'
          }))}});
        }""")
        cdp = await page.context.new_cdp_session(page)
        await cdp.send('Input.imeSetComposition', dict(text='ㅎ', selectionStart=1, selectionEnd=1))
        await page.evaluate('updateNodes(18)')
        await cdp.send('Input.imeSetComposition', dict(text='한', selectionStart=1, selectionEnd=1))
        assert await page.evaluate("""()=>{
          const pane=q('.host-pane');
          if(pane.scrollHeight<=pane.clientHeight)throw Error('장비 목록이 스크롤되지 않음');
          pane.scrollTop=87;
          for(let i=0;i<8;i++)updateNodes(16+i);
          return inp===document.activeElement && inp.selectionStart===1 && inp.selectionEnd===1 &&
            inp.value==='한nas.local' && ended===0 && pane.scrollTop===87;
        }""")
        await cdp.send('Input.insertText',dict(text='한'))
        await cdp.detach()
        assert await page.evaluate("ended===1 && inp.value==='한nas.local'")
        await page.evaluate("inp.setSelectionRange(1,4);updateNodes(1)")
        assert await page.evaluate("inp.selectionStart===1 && inp.selectionEnd===4")
        for bad in ('', 'ftp://nas', 'http://id:bad@nas', 'nas local', 'http://nas/' + 'x' * 400):
            await address.fill(bad)
            await page.keyboard.press('Enter')
            assert await page.evaluate("""inp===document.activeElement && !sent('node.add').length &&
              inp.getAttribute('aria-invalid')==='true' && q('#web-error').textContent.includes('https')""")
        await page.keyboard.press('Escape')
        assert await page.evaluate("!inp.isConnected && q('.web-add')===document.activeElement")
        await page.keyboard.press('Enter')
        await address.fill(' 192.168.0.10 ')
        await page.evaluate("updateNodes(32)")
        await page.keyboard.press('Enter')
        assert await page.evaluate("""q('.web-form .solid').disabled && !sent('node.add').length &&
          q('.host-view [role=status]').textContent.includes('32')""")
        await page.evaluate('updateNodes(1)')
        await page.keyboard.press('Enter')
        assert await page.evaluate("sent('node.add')") == [dict(t='node.add',kind='web',url='http://192.168.0.10/')]
        assert await page.evaluate("!q('.web-form') && qa('.node-list input').length===1 && document.activeElement===q('.web-add')")
        await page.evaluate("updateNodes(32)")
        assert await page.evaluate("qa('.host-view .pair button:disabled').length===2")
        assert not await page.evaluate(audit)
        await page.evaluate("updateNodes(2)"); await page.wait_for_timeout(300)
        await page.locator('.node-list button').first.hover()
        await page.mouse.down()
        await page.evaluate("patch({monitor:{...s.monitor,nodes:[0,1].map(i=>({...s.monitor.nodes[0],id:'node'+i,state:'down'}))}})")
        await page.mouse.up()
        assert await page.evaluate("sent('node.rename').length===1 && q('.reading').innerText==='연결 끊김'")
        await page.locator('.host-view .pair button').first.press('Enter')
        assert await page.evaluate("sent('node.add').at(-1)") == dict(t='node.add',kind='folder')
        await page.close()
        print('웹 장비 회귀 · 이름 32자, 한글 조합과 선택, 스크롤, 잘못된 주소 5개, Enter와 Escape, 32개 제한과 상태 수신 전 목록 유지 통과')

    async def export_preview():
        page = await fresh(True)
        await page.evaluate("""()=>{
          window.entries=Array.from({length:50},(_,i)=>({...s.log[1],id:String(i),at:Date.now()-i*1000}));
          patch({meta:{...s.meta,view:'log',product:'Test Deck'},log:entries});
        }""")
        button = page.locator('.log-toolbar button')
        await button.press('Enter')
        await accessibility_focus(page, 'textbox', '저장할 기록')
        snapshot = await page.evaluate("""()=>{
          const t=window.preview=q('.log-preview textarea');
          if(t.selectionStart!==t.selectionEnd || !t.readOnly || getComputedStyle(t).userSelect!=='text')
            throw Error('미리보기 선택 상태');
          if(t.scrollHeight<=t.clientHeight)throw Error('기록 본문이 스크롤되지 않음');
          t.scrollTop=250; t.setSelectionRange(3,16);
          window.y=t.scrollTop;
          return {t:'log.export',name:q('.log-preview strong').innerText,text:t.value};
        }""")
        assert snapshot['name'].startswith('Test Deck 기록 ') and snapshot['name'].endswith('.txt')
        assert len(snapshot['text'].splitlines()) == 51
        await page.evaluate("""()=>{
          const pane=q('.host-pane');
          if(pane.scrollHeight<=pane.clientHeight)throw Error('기록 목록이 스크롤되지 않음');
          pane.scrollTop=240;
          const change={...s.log[0],text:{ko:'새 항목',en:'New entry'}};
          patch({log:[change,...entries.slice(0,49)]});
          if(preview!==document.activeElement||y<=0||preview.scrollTop!==y||pane.scrollTop!==240||
             preview.selectionStart!==3||preview.selectionEnd!==16||sent('log.export').length)
            throw Error('갱신 중 미리보기 초점, 선택, 위치');
        }""")
        assert await page.locator('.log-preview textarea').input_value() == snapshot['text']
        await page.keyboard.press('Tab')
        await page.keyboard.press('Tab')
        assert await page.evaluate("document.activeElement===q('.log-preview .solid')")
        await page.keyboard.press('Enter')
        assert await page.evaluate("sent('log.export')") == [snapshot]
        assert await page.evaluate("!q('dialog').open && document.activeElement===q('.log-toolbar button')")
        await page.keyboard.press('Enter')
        assert '새 항목' in await page.locator('.log-preview textarea').input_value()
        await page.keyboard.press('Escape')
        assert await page.evaluate("!q('dialog').open && document.activeElement===q('.log-toolbar button') && sent('log.export').length===1")
        await page.close()
        print('내보내기 회귀 · 50건 고정, 선택과 두 스크롤 유지, 저장 이름과 본문 일치, 다시 열기와 초점 복귀 통과')

    async def theme_choices():
        p = await fresh()
        await p.locator('.tools .settings').click()
        for key, name in [('solid', '단색'), ('frost', '실버'), ('glass', '유리')]:
            await p.get_by_role('button', name=name, exact=True).click()
            assert await p.evaluate("sent('pref').at(-1)") == dict(t='pref', key='skin', value=key)
            await p.evaluate("skin=>patch({prefs:{...s.prefs,skin}})", key)
            assert await p.evaluate("document.documentElement.dataset.skin") == key
            assert await p.locator('body > canvas').count() == (0 if key=='solid' else 1)
            if key == 'solid':
                assert await p.evaluate("document.documentElement.classList.contains('flat')")
        dim = p.get_by_role('group', name='연결 중 화면 어둡게 하기', exact=True)
        for mins in (5, 15, 30, 0):
            choice = dim.get_by_role('button', name=f'{mins} 분' if mins else '안 함', exact=True)
            await choice.click()
            assert await p.evaluate("sent('pref').at(-1)") == dict(t='pref', key='dimAfterMin', value=mins)
            await p.evaluate("dimAfterMin=>patch({prefs:{...s.prefs,dimAfterMin}})", mins)
            assert await choice.get_attribute('aria-pressed') == 'true'
        await p.close()
        p = await fresh(True)
        await p.evaluate("patch({meta:{...s.meta,view:'settings'},settings:{...s.settings,appearance:'system'}})")
        field = p.get_by_role('combobox', name='테마', exact=True)
        for mode in ('dark', 'light', 'system'):
            await field.select_option(mode)
            assert await p.evaluate("sent('setting').at(-1)") == dict(t='setting', key='appearance', value=mode)
        tray = p.get_by_role('switch', name='창이 열려 있을 때도 트레이에 표시', exact=True)
        await tray.click()
        assert await p.evaluate("sent('setting').at(-1)") == dict(t='setting', key='showInTray', value=False)
        await p.close()
        print('태블릿 테마와 자동 밝기 낮춤, Windows 창 테마와 트레이 설정 통과')

    async def app_search():
        page = await fresh(True)
        await page.set_viewport_size(dict(width=720,height=560))
        await page.evaluate("""()=>{
          window.apps=Array.from({length:200},(_,i)=>({...s.apps[0],ref:'app-'+i,name:'작업 '+i}));
          patch({meta:{...s.meta,view:'apps'},apps});
          const pane=q('.host-pane');
          if(pane.scrollHeight<=pane.clientHeight)throw Error('앱 목록이 스크롤되지 않음');
          pane.scrollTop=1200;
          const top=pane.scrollTop, first=q('.layout-list select');
          patch({apps});
          if(!top || pane.scrollTop!==top || !first.isConnected)throw Error('같은 앱 목록의 스크롤과 포커스');
        }""")
        find=page.locator('.layouts input')
        await find.fill('작업 198')
        await page.evaluate("""()=>{
          const current=q('.layouts input');
          current.setSelectionRange(1,4);
          patch({apps:[...apps].reverse(),approvals:[]});
          if(current!==document.activeElement || current.selectionStart!==1 || current.selectionEnd!==4)
            throw Error('검색 중인 앱 목록 갱신');
        }""")
        matches=page.locator('.layout-list .line:not([hidden]) select')
        assert await matches.count()==1
        await matches.select_option('blocked')
        assert await page.evaluate("sent('app.state')") == [dict(t='app.state',ref='app-198',state='blocked')]
        await find.fill('없는 이름')
        assert await matches.count()==0 and await page.get_by_text('일치하는 앱이 없습니다.').is_visible()
        await find.fill('')
        assert await matches.count()==200
        await page.evaluate("patch({apps:[...apps,{...apps[0],ref:'extra',name:'정리 도구',state:'available'}]})")
        await find.fill('정리 도구')
        await page.get_by_role('button', name='추가 · 정리 도구', exact=True).click()
        assert await page.evaluate("sent('app.state').at(-1)") == dict(t='app.state',ref='extra',state='active')
        await page.evaluate("patch({apps:[...apps,{...apps[0],ref:'extra',name:'정리 도구',state:'active'}]})")
        assert await matches.count()==1 and await matches.input_value()=='active' and await find.input_value()=='정리 도구'
        await page.close()
        print('앱 200개 · 스크롤과 검색 유지, 순서 변경, 선택 범위, 차단 대상과 검색 결과 없음 통과')

    async def shortcuts():
        page = await fresh(True)
        await page.evaluate("""()=>{
          window.custom=Array.from({length:200},(_,i)=>({...s.shortcuts[i%s.shortcuts.length],id:'k'+i,label:'키 '+i}));
          patch({meta:{...s.meta,view:'apps'},shortcuts:custom});
          if(qa('.shortcut-group').length!==5||qa('.shortcut').length!==200||!q('.unavailable'))throw Error('단축키 묶음');
          window.buttons=qa('.shortcut button');
        }""")
        search = page.locator('.shortcuts input')
        await search.fill('키 198')
        await page.evaluate('patch({shortcuts:custom,links:s.links,apps:s.apps,approvals:[]})')
        assert await page.evaluate("""document.activeElement===q('.shortcuts input') && buttons.every(b=>b.isConnected)
          && qa('.shortcut:not([hidden])').length===1""")
        await search.fill('')
        samples = await page.evaluate("""async()=>{
          const pane=q('.host-pane'), start=q('.shortcuts').offsetTop;
          if(pane.scrollHeight<=pane.clientHeight)throw Error('단축키 목록이 스크롤되지 않음');
          const results=[];
          for(let i=0;i<25;i++){
            await new Promise(requestAnimationFrame);
            const t=performance.now();
            pane.scrollTop=start+i*340;
            const top=pane.scrollTop;
            patch({shortcuts:custom});
            if(pane.scrollTop!==top || !buttons[i].isConnected)throw Error('목록 교체 또는 스크롤 이동');
            results.push(performance.now()-t);
          }
          return results.slice(5);
        }""")
        print(f'단축키 200개 · 스크롤과 같은 목록 재수신 20회, 레이아웃까지 p95 {sorted(samples)[18]:.2f} ms')
        await page.locator('.shortcut button').nth(117).press('Enter')
        await accessibility_focus(page, 'button', '취소')
        assert '태블릿' in await page.locator('dialog[open] .note').last.inner_text()
        assert await page.evaluate("""()=>{
          const pane=q('.host-pane');
          if(pane.scrollHeight<=pane.clientHeight)throw Error('단축키 목록이 스크롤되지 않음');
          const y=pane.scrollTop;
          window.which=buttons[117].dataset.id;
          window.dialog=q('dialog[open]');
          const focus=document.activeElement;
          patch({shortcuts:custom,links:s.links,apps:s.apps});
          return dialog===q('dialog[open]') && document.activeElement===focus && y>0 && y===pane.scrollTop && !sent('shortcut.remove').length;
        }""")
        await page.keyboard.press('Escape')
        assert await page.evaluate("document.activeElement===buttons[117] && !sent('shortcut.remove').length")
        await page.keyboard.press('Enter')
        await page.keyboard.press('Tab')
        await page.evaluate("patch({shortcuts:custom.map(k=>k.id==='k199'?{...k,label:'새 이름'}:k)})")
        assert await page.evaluate("dialog.open && document.activeElement===q('dialog .danger')")
        await page.keyboard.press('Enter')
        assert await page.evaluate("""sent('shortcut.remove').length===1 && sent('shortcut.remove')[0].id===which &&
          qa('.shortcut').length===200 && !dialog.open && document.activeElement.dataset.id===which""")
        await page.evaluate("patch({shortcuts:custom.filter(k=>k.id!==which)})")
        assert await page.locator('.shortcut').count() == 199
        await page.locator('.shortcut button').first.press('Enter')
        await page.evaluate("patch({shortcuts:[]})")
        assert await page.evaluate("!q('dialog').open && sent('shortcut.remove').length===1 && q('.shortcuts>.note').innerText.includes('태블릿')")
        await page.close()
        print('단축키 회귀 · 200개와 공통 포함 5개 묶음, 검색, 보낼 수 없는 키, 확인·초점·스크롤 유지, 취소와 삭제 ID, 대상 소멸 통과')

    async def match_feedback():
        for surface in ('tablet', 'overlay', 'main'):
            host = surface != 'tablet'
            p = await fresh(host)
            if surface == 'overlay':
                await p.set_viewport_size(dict(width=460,height=420))
            for lang in ('ko', 'en'):
                await p.evaluate("""([surface,lang])=>{
                  const host=surface!=='tablet';
                  window.confirmation=accepted=>{
                    const common={step:'compare',code:'012345'};
                    if(host) patch({...s,meta:{...s.meta,window:surface,lang},
                      notice:surface==='main'?{id:'info',tone:'info',text:{ko:'기존 알림',en:'Previous notice'}}:null,
                      pairing:{...s.pairing,...common,tablet:'Galaxy Tab',matched:accepted,expiresInMs:20000}});
                    else patch({...s,prefs:{...s.prefs,lang},setup:{...s.setup,pairing:{...s.setup.pairing,...common,
                      hostId:'mac',hostOs:'macos',hostName:'Studio',accepted}}});
                  };
                  confirmation(false);events.length=0;
                  window.no=q('.compare button,.comparison button');
                  window.yes=q('.compare .solid,.comparison .primary');
                  window.number=q('.code');
                  window.announcer=q(host ? 'body>.sr[aria-live]' : '.wizard [role=status]');
                  window.initial=announcer.textContent;
                }""",[surface,lang])
                await p.evaluate('document.fonts.ready')
                assert await p.evaluate("!yes.disabled && number.innerText==='012 345' && number.ariaLabel==='0 1 2 3 4 5'"), (surface, lang, await p.evaluate('[yes.disabled, number.innerText, number.ariaLabel]'))
                if not host:
                    assert await p.locator('.pair-host [data-id=laptop]').count() == 1
                await p.locator('.compare .solid,.comparison .primary').hover(); await p.wait_for_timeout(300)
                await p.mouse.down()
                assert await p.evaluate("""()=>{
                  confirmation(false);
                  return yes===document.activeElement && yes.matches(':active') && announcer.textContent===initial;
                }"""), surface
                await p.mouse.up()
                assert await p.evaluate("sent('pair.accept').length===1 || (sent('pair.match').length===1 && sent('pair.match')[0].same)")
                await p.evaluate("confirmation(true)")
                destination = ('태블릿' if host else '컴퓨터') if lang=='ko' else ('tablet' if host else 'computer')
                assert await p.evaluate("""where=>{
                  const instruction=q('.other-device')?.innerText;
                  return instruction?.includes(where) && announcer.isConnected && announcer.textContent!==initial &&
                    announcer.textContent.includes(instruction) && number===q('.code') && no.isConnected && !no.disabled &&
                    !yes.isConnected && qa('.comparison button,.compare button').length===1 && q('.confirmed')===document.activeElement;
                }""",destination), (surface,lang)
                await p.keyboard.press('Enter')
                assert await p.evaluate("""()=>{
                  const focus=document.activeElement, watch=new MutationObserver(()=>{});
                  watch.observe(announcer,{childList:true,characterData:true,subtree:true});
                  confirmation(true);confirmation(true);
                  const quiet=!watch.takeRecords().length;watch.disconnect();
                  return quiet && focus===document.activeElement && focus===q('.confirmed') &&
                    events.filter(e=>e.t.startsWith('pair.')).length===1;
                }"""), (surface,lang)
                await p.evaluate('no.focus();confirmation(true)')
                assert await p.evaluate("no===document.activeElement")
                await accessibility_focus(p,'button','다릅니다' if lang=='ko' else 'Different')
                await p.keyboard.press('Enter')
                assert await p.evaluate("sent('pair.cancel').length===1 || sent('pair.match').at(-1).same===false")
            await p.close()
        print('양쪽 확인 회귀 · 한국어·영어로 태블릿과 컴퓨터 두 창에서 누른 단추, 번호 유지, 다음 안내와 읽기, 재수신 초점과 거절 통과')

    async def enrollment():
        p = await fresh()
        await p.evaluate("""()=>{
          window.pair=(step,extra={})=>patch({setup:{...s.setup,pairing:{...s.setup.pairing,step,...extra}}});
          window.changeList=nearby=>pair('choose',{nearby});
          window.machines=Array.from({length:25},(_,i)=>({name:'작업실 '+i,os:'windows',key:'desk-'+i}));
          window.unpaired={...s.route,phase:'unpaired',epoch:10,target:null};
          patch({hosts:[],route:unpaired,meta:{...s.meta,product:'Deck A'}});
        }""")
        assert await p.evaluate("""q('.welcome').innerText.includes('Deck A') &&
          qa('.welcome .phrase').some(e=>e.textContent==='‘태블릿 등록’을' && e.querySelector('strong')?.textContent==='태블릿 등록' &&
            e.getBoundingClientRect().height<=Math.ceil(parseFloat(getComputedStyle(e).lineHeight))) &&
          ['.top','.bottom','.viewport'].every(k=>q(k).inert && !q(k).getClientRects().length)"""), await p.evaluate("[q('.welcome').innerText,qa('.welcome .phrase').map(e=>[e.textContent,e.getClientRects().length])]")
        for lang in ('ko','en'):
            await p.evaluate("""lang=>patch({meta:{...s.meta,product:'Tapnaru Studio'},prefs:{...s.prefs,lang,textScale:1.5}})""",lang)
            for w,h in [(390,844),(800,1280),(1024,640),(1280,800)]:
                await p.set_viewport_size(dict(width=w,height=h))
                assert await p.evaluate("""()=>['.welcome .setup-title','.welcome .note'].every(sel=>{
                  const n=q(sel);
                  return n.offsetHeight<=Math.ceil(2*parseFloat(getComputedStyle(n).lineHeight));
                })"""), (lang,w,h,await p.evaluate("qa('.welcome .setup-title,.welcome .note').map(e=>[e.textContent,e.offsetHeight,getComputedStyle(e).lineHeight])"))
        await p.evaluate("patch({meta:{...s.meta,product:'Deck A'},prefs:s.prefs})")
        await p.locator('.welcome .primary').tap()
        assert await p.evaluate("sent('pair.scan').length===1 && !sent('pair.open').length")
        await p.evaluate("events.length=0")
        await p.locator('.welcome .nearby-action').tap()
        assert await p.evaluate("sent('pair.open').length===1")
        await p.evaluate('changeList([])')
        assert await p.locator('.searching').is_visible()
        await p.locator('.choose .primary').focus()
        assert await p.evaluate("""()=>{
          const scan=document.activeElement;
          changeList(machines);
          return document.activeElement===scan && !q('.searching').getClientRects().length;
        }""")
        item = p.get_by_role('button', name='작업실 12', exact=True)
        await item.scroll_into_view_if_needed()
        await item.focus()
        await p.evaluate("""()=>{
          const list=q('.nearby-list');
          if(list.scrollHeight<=list.clientHeight)throw Error('근처 컴퓨터 목록이 스크롤되지 않음');
          window.held=document.activeElement;window.place=list.scrollTop;
          changeList([...machines].reverse().slice(1));
          patch({hosts:[],route:unpaired,prefs:s.prefs,meta:{...s.meta,product:'Deck A'}});
        }""")
        assert await p.evaluate("held===document.activeElement && place>0 && place===q('.nearby-list').scrollTop")
        box = await item.bounding_box()
        await p.mouse.move(box['x']+35, box['y']+23); await p.wait_for_timeout(300)
        await p.mouse.down()
        assert await p.evaluate("""()=>{
          changeList(machines.slice(1));
          return held===document.activeElement && held.matches(':active') && q('.nearby-list').scrollTop===place;
        }""")
        await p.mouse.up()
        assert await p.evaluate("""sent('pair.nearby').length===1 && sent('pair.nearby')[0].key==='desk-12' &&
          held===document.activeElement && place===q('.nearby-list').scrollTop""")
        # 누른 컴퓨터가 사라져도 손가락 아래의 다음 컴퓨터에 등록 요청을 보내지 않는다.
        await item.hover(); await p.wait_for_timeout(300)
        await p.mouse.down()
        await p.evaluate("changeList(machines.filter(v=>v.key!=='desk-12'))")
        await p.mouse.up()
        assert await p.evaluate("sent('pair.nearby').length===1 && !held.isConnected && document.activeElement===q('.choose .primary')")
        # 화면 읽기 프로그램으로 누른 뒤에도 목록은 굳지 않는다.
        await p.evaluate('changeList(machines)'); await p.wait_for_timeout(300)
        assert await p.evaluate("""()=>{
          reader(qa('.nearby-host').find(e=>e.innerText==='작업실 3'));
          changeList([{name:'방금 켠 컴퓨터',os:'windows',key:'desk-new'}]);
          reader(q('.nearby-host'));      // 방금 올라온 줄은 아직 누르지 못한다
          return sent('pair.nearby').at(-1).key==='desk-3' && sent('pair.nearby').length===2 && qa('.nearby-host').length===1 && q('.nearby-host').innerText==='방금 켠 컴퓨터';
        }""")
        await p.evaluate("pair('connecting',{hostName:'Studio',hostOs:'windows'})")
        assert '연결 중' in await p.locator('.wizard [role=status]').text_content()
        assert await p.locator('.connection-line [data-id=desktop]').count() == 1
        await p.evaluate("pair('connecting',{hostName:'Studio',hostOs:'macos'})")
        assert await p.locator('.connection-line [data-id=laptop]').count() == 1
        for code in (None, '', '12345', '123x56'):
            await p.evaluate("code=>pair('compare',{code})", code)
            assert await p.locator('.comparison .primary').is_disabled()
        await p.evaluate("pair('compare',{code:'012345',hostName:'작업실'})")
        assert await p.locator('.comparison .code').inner_text() == '012 345'
        assert await p.evaluate("document.activeElement===q('.comparison button') && !sent('pair.accept').length")
        await p.evaluate("patch({meta:{...s.meta,product:'Deck A',explore:true}})")
        await p.locator('.comparison .primary').tap()
        assert await p.evaluate("!sent('pair.accept').length")
        await p.locator('.comparison .primary').click()
        assert await p.evaluate("sent('pair.accept').length===1")
        await p.evaluate("patch({meta:{...s.meta,product:'Deck A',explore:false}})")
        await p.locator('.comparison button').first.tap()
        await p.locator('.comparison .primary').tap()
        assert await p.evaluate("sent('pair.cancel').length===1 && sent('pair.accept').length===2")
        await p.evaluate("patch({hosts:s.hosts.slice(0,1)});pair('done',{hostName:'Windows'})")
        assert (await p.locator('.setup-area').inner_text()).count('Windows') == 1
        await p.evaluate("pair('done',{hostId:'win',reason:{code:'observe_only',params:{host:'Windows'}}})")
        assert (await p.locator('.setup-area').inner_text()).count('Windows') == 1
        assert '상태만 보기' in await p.locator('.paired-host').inner_text()
        await p.locator('.paired .primary').tap()
        assert await p.locator('.paired button').count() == 1
        assert await p.evaluate("sent('pair.cancel').length===2")
        await p.evaluate("""()=>{
          patch({hosts:s.hosts.map(h=>({...h,name:'Studio'}))});
          window.sameName=hostId=>pair('done',{hostId,hostName:'Studio',reason:{code:'observe_only',params:{host:'Studio'}}});
        }""")
        for host_id, expected in [('mac',[False,True]), ('win',[True,False]), (None,[False,False])]:
            assert await p.evaluate("""id=>{
              sameName(id);return qa('.paired-host').map(h=>h.innerText.includes('상태만 보기'));
            }""",host_id) == expected
        await p.evaluate("patch({hosts:s.hosts});pair('done',{hostName:'MacBook'})")
        assert await p.locator('.paired-host strong').all_text_contents() == ['Windows','MacBook']
        await p.locator('.paired .primary').tap()
        assert await p.evaluate("events.at(-1).t") == 'pair.cancel'
        await p.evaluate("pair('failed',{reason:{code:'camera_denied'}})")
        await p.locator('.pair-failure .primary').tap()
        await p.locator('.pair-failure button').last.tap()
        await p.evaluate("pair('failed',{reason:{code:'pair_unreachable'}})")
        await p.locator('.pair-failure .primary').tap()
        assert await p.evaluate("events.slice(-3).map(v=>v.t)") == ['pair.open','pair.scan','pair.open']
        await p.keyboard.press('Escape')
        assert await p.evaluate("!document.documentElement.classList.contains('keyboard') && events.at(-1).t==='pair.cancel'")
        await p.close()
        print('등록 회귀 · 첫 등록과 체험, 0~25대 목록, 누름·초점·스크롤 및 대상 소멸, 번호 검증과 거절, 탐색 터치 차단, 1·2대 완료와 보기 전용, 권한 거부와 재시도 통과')

    async def switches():
        p = await fresh()
        # 두 대를 등록했을 때 상단 두 버튼으로 고른다. 이미 쓰는 컴퓨터를 눌러도 다시 요청하지 않는다.
        assert await p.locator('.ports button.host').count() == 2
        await p.locator('.ports .active').tap()
        assert await p.evaluate("!sent('route.pick').length")
        second = p.locator('.ports button.host').nth(1)
        await second.tap()
        assert await p.evaluate("sent('route.pick').at(-1)?.hostId===s.hosts[1].id")
        await p.evaluate("""()=>{window.pickOther=patches=>patch({hosts:s.hosts.map((h,i)=>i?{...h,...patches}:h)});
          pickOther({link:'down',control:false})}""")
        assert await second.is_disabled()
        await p.evaluate("pickOther({link:'up',control:false})")
        assert await second.is_disabled()
        await p.evaluate("pickOther({link:'up',control:true})")
        assert await second.is_enabled()
        await p.evaluate("patch({route:{...s.route,target:null,expected:s.hosts[1].id,phase:'switching'}})")
        assert not await p.locator('.ports .active').count()
        assert not await p.locator('.gate').is_visible()
        await p.evaluate("""()=>{const target=s.hosts[1].id;patch({route:{...s.route,target,phase:'controlling'},
          deck:{...s.deck,hostId:target,revision:s.deck.revision+1}})}""")
        assert await second.get_attribute('aria-pressed') == 'true'
        assert not await p.locator('.gate').is_visible()
        await p.evaluate("patch({hosts:[s.hosts[0]],route:s.route,deck:s.deck})")
        assert not await p.locator('.ports button.host').count()
        await p.close()
        print('컴퓨터 선택 · 단일 연결, 같은 기기, 오프라인, 보기 전용, 직접 선택 통과')

    async def message_space():
        p = await fresh()
        await p.emulate_media(reduced_motion='reduce')
        await p.evaluate(r"""()=>{
          window.frame=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
          const box=e=>e.getBoundingClientRect(), visible=e=>e.offsetWidth && getComputedStyle(e).visibility==='visible';
          window.positions=()=>JSON.stringify(qa('.cap,.target,.mic,.fader,.output').map(box));
          window.message=(text,tone='warn')=>patch({notice:text?{id:'n',tone,text,ttlMs:0,action:null}:null});
          window.lines={ko:'‘편집 시작’ 2단계에서 멈췄습니다\nDaVinci Resolve 창이 앞으로 오지 않았습니다',
            en:'“Start Editing” stopped at step 2\nDaVinci Resolve did not come to the front.'};
          window.checkBar=async (selector,before)=>{
            await frame();
            const bar=q(selector), rect=box(bar), top=bar.querySelector('.message-title'), more=bar.querySelector('.message-detail');
            if(!visible(bar) || positions()!==before || rect.bottom>box(q('.cap')).top)throw Error('알림과 조작부 위치');
            if(!more || +getComputedStyle(top).fontWeight<=+getComputedStyle(more).fontWeight ||
                getComputedStyle(top).color===getComputedStyle(more).color || box(top).bottom>box(more).top+1 ||
                more.parentNode.scrollHeight>more.parentNode.clientHeight+1)
              throw Error([innerWidth,bar.innerText,'결과와 사유 구분 또는 잘림'].join(' '));
            const context=box(q('.app-context'));
            for(const e of qa('.app-context>*').filter(visible)){
              const r=box(e);
              if(r.right>Math.min(context.right,rect.left-8)+.1 || r.left<context.left-.1)
                throw Error('알림 가장자리의 조각 '+e.className);
            }
            if(visible(q('.app-id'))!==(box(q('.app-id')).right+8<=rect.left &&
               box(q('.app-id')).right<=context.right))throw Error('앱 이름을 둘 자리');
          };
        }""")
        for width,height in [(1280,800),(1280,752),(1024,640),(800,1280)]:
            await p.set_viewport_size(dict(width=width,height=height))
            await p.evaluate("""async()=>{
              for(const lang of ['ko','en'])for(const textScale of [1,1.15,1.3,1.5]){
                const names={ko:'DaVinci Resolve',en:'DaVinci Resolve'};
                const deck=lang==='ko'?{...s.deck,app:{...s.deck.app,name:names}}:
                  {...s.deck,app:null,unregistered:{name:names.en,appRef:'example'}};
                patch({prefs:{...s.prefs,theme:lang==='ko'?'light':'dark',lang,textScale},deck,notice:null});
                const before=positions();
                message(lines); await checkBar('.notice',before);
                message(null); await frame();
                if(q('[data-obscured]') || positions()!==before)throw Error('알림 뒤 복귀');
              }
            }""")
        await p.set_viewport_size(dict(width=1280,height=800))
        await p.evaluate("""async()=>{
          patch({deck:s.deck,prefs:s.prefs}); await frame();
          const before=positions();
          message({ko:'한 줄 알림',en:'One line'},'info');
          if(q('.notice .message-detail') || q('.notice').innerText!=='한 줄 알림')throw Error('한 줄 알림');
          qa('.cap')[roles.taps[0]-1].click(); result(sent('press').at(-1).ref,'cancelled','run_busy');
          await checkBar('.toast',before);
          if(getComputedStyle(q('.notice')).visibility!=='hidden')throw Error('겹친 알림');
          q('.toast .tool').click(); message(lines); await checkBar('.notice',before);
          q('.tools .settings').click();
          if(!q('.sheet-notice .message-detail') || q('.sheet-notice .grow').textContent!==lines.ko)throw Error('판의 알림');
        }""")
        await p.close()
        print('알림 회귀 · 결과와 사유의 위계, 한 줄·두 줄·겹침, 앱 이름과 단추의 경계, 키와 소리·마이크 위치 통과')

    async def edit_columns():
        p = await fresh()
        await p.emulate_media(reduced_motion='reduce',contrast='more')
        await p.evaluate("""()=>patch({edit:{...s.edit,active:true,actions}})""")
        for width,height in [(1280,800),(1280,752),(1024,640),(800,1280)]:
            await p.set_viewport_size(dict(width=width,height=height))
            await p.evaluate("""()=>{
              const rect=e=>e.getBoundingClientRect();
              for(const lang of ['ko','en'])for(const textScale of [1,1.15,1.3,1.5]){
                patch({prefs:{...s.prefs,lang,textScale,theme:lang==='ko'?'light':'dark',motion:'reduced'}});
                for(const cell of [roles.taps[0],3,6,12]){
                  qa('.cap')[cell-1].click();
                  const fail=what=>{throw Error([what,innerWidth,innerHeight,lang,textScale,cell].join(' '))};
                  const panel=q('.sheet-body'), apply=q('.sheet-header .edit-apply'), close=q('.sheet-header .tool');
                  if(!apply || !close || apply.hidden || apply.disabled || qa('.sheet-header button').length!==2)fail('주 단추');
                  const a=rect(apply), c=rect(close), h=rect(q('.sheet-header'));
                  if(a.width<48 || a.height<48 || a.top<h.top || a.top<0 || a.bottom>h.bottom || a.bottom>rect(panel).top ||
                    a.right+8>c.left || a.left<0 || c.right>innerWidth || Math.abs((a.top+a.bottom)-(c.top+c.bottom))>1)
                    fail('머리글 적용 위치');
                  const fields=qa('.key-options input,.key-options select').filter(e=>e.offsetWidth);
                  if(fields.length<2 || fields.some(f=>Math.abs(rect(f).x-rect(fields[0]).x)>.1))fail('입력 칸 시작선');
                  for(const f of fields.filter(e=>e.localName==='select')){
                    const arrow=f.nextElementSibling;
                    if(getComputedStyle(f).appearance!=='none' || !arrow?.matches('.icon') ||
                      getComputedStyle(arrow).pointerEvents!=='none' || rect(f).right-rect(arrow).right<12 ||
                      Math.abs(rect(f).top+rect(f).bottom-rect(arrow).top-rect(arrow).bottom)>1)fail('목록 화살표');
                  }
                  for(const y of [panel.scrollHeight,0]){
                    panel.scrollTop=y;
                    if(rect(apply).x!==a.x || rect(apply).y!==a.y || !apply.contains(document.elementFromPoint(a.x+12,a.y+24)))
                      fail('스크롤 중 적용');
                  }
                  if(innerWidth===1280 && innerHeight===800 && cell===6 && rect(q('.form-actions')).bottom>rect(panel).bottom)
                    fail('기본 판의 보조 단추');
                  close.click();
                }
              }
              if(sent('edit.assign').length || sent('edit.style').length || sent('edit.gesture').length)throw Error('닫을 때 변경됨');
            }""")
        await p.set_viewport_size(dict(width=1280,height=800))
        await p.evaluate("""card=>{
          const deck=structuredClone(s.deck);
          deck.slots[10]=card;
          patch({deck,prefs:{...s.prefs,lang:'en',textScale:1.5}});
          qa('.cap')[10].click();
          const controls=qa('.step-misc button,.step-misc select').map(e=>e.getBoundingClientRect());
          if(controls.length!==3 || !q('.step-misc select+.icon') || controls.some(r=>Math.abs(r.y-controls[0].y)>2 ||
             r.bottom>q('.sheet-body').getBoundingClientRect().bottom))throw Error('연속 동작의 자리 바꾸기와 비우기');
        }""",mock['sequence'][0])
        await p.close()
        print('키 편집 회귀 · 네 화면 크기, 한영 네 배율, 스크롤 전후 적용, 입력 시작선과 화살표, 닫기 통과')

    async def live_choices():
        # 판을 열어 둔 사이에 OBS의 장면이 늘고 준다. 목록은 따라가고, 고르던 것과 적던 글은 남는다.
        p = await fresh()
        await p.evaluate("""()=>{
          window.base=actions.filter(a=>a.only!=='step'), model=base.find(a=>a.gesture==='tap'&&a.state==='ready');
          window.tell=names=>patch({edit:{...s.edit,active:true,actions:[...actions,...names.map(n=>({...model,id:'obs.scene:'+n,icon:'scene',label:{ko:'장면 '+n,en:'Scene '+n}}))]}});
          window.menus=()=>qa('.key-options select'); window.has=(i,n)=>[...menus()[i].options].some(o=>o.value==='obs.scene:'+n);
          tell(['a']); qa('.cap')[roles.taps[0]-1].click();
        }""")
        placed = await p.evaluate("[menus()[0].value,q('.key-options input').value]")
        await p.locator('.key-options select').nth(0).select_option('obs.scene:a')
        await p.locator('.key-options input').fill('내 장면')
        await p.evaluate("window.kept=menus()[0]; tell(['a','b'])")
        assert await p.evaluate("kept===menus()[0] && kept.value==='obs.scene:a' && [0,1,2].every(i=>has(i,'b')) && q('.key-options input').value==='내 장면' && q('.edit-preview strong').textContent==='내 장면'")
        # 다른 칸의 이름이 달라지면 바꿀 자리에도 새 이름이 적힌다. 고른 칸은 그대로다.
        seat = p.get_by_label('바꿀 자리', exact=True)
        async def renamed(cell, name):
            await seat.select_option(str(cell))
            await p.evaluate("([cell,name])=>{const deck=structuredClone(s.deck); deck.slots[cell-1].label={ko:name,en:name}; s.deck=deck; patch({deck})}", [cell, name])
            return await seat.evaluate('m=>m.selectedOptions[0].textContent') == f'{cell:02} · {name}'
        assert await renamed(await p.evaluate('roles.taps[1]'), '새 이름')
        # 고르던 장면이 없어지면 이 칸에 놓인 동작으로 돌아간다.
        await p.evaluate("tell(['b'])")
        assert await p.evaluate("[menus()[0].value,q('.key-options input').value]") == placed
        await p.locator('.key-options select').nth(2).select_option('obs.scene:b')
        await p.evaluate("tell(['b','c'])")
        assert await p.evaluate("menus()[2].value==='obs.scene:b' && has(2,'c')")
        await p.evaluate("tell(['c'])")
        assert await p.evaluate("menus()[2].value==='none' && !has(2,'b')")
        # 찾던 글, 보던 자리, 누르고 있는 단추도 그대로다.
        await p.locator('.browse').click()
        await p.evaluate("q('.sheet-body').scrollTop=120")
        await p.evaluate("tell(['c','d'])")
        assert await p.evaluate("q('.sheet-body').scrollTop===120 && qa('.action-pick').some(b=>b.textContent.includes('장면 d'))")
        await p.locator('.key-options input').fill('장면')
        await p.evaluate("tell(['c','d','e'])")
        assert await p.evaluate("q('.key-options input').value==='장면' && qa('.action-pick').length===3")
        await p.wait_for_timeout(300)          # 방금 달라진 목록이다. 막 나타난 것은 누를 수 없다
        await p.evaluate("window.pressing=qa('.action-pick').find(b=>b.textContent.includes('장면 e')), window.point=pressing.getBoundingClientRect()")
        x, y = await p.evaluate("[point.x+20,point.y+20]")
        cdp = await p.context.new_cdp_session(p)
        await cdp.send('Input.dispatchTouchEvent',dict(type='touchStart',touchPoints=[dict(x=x,y=y)]))
        await p.evaluate("tell(['d','e'])")
        assert await p.evaluate("pressing.isConnected && qa('.action-pick').length===3")
        await cdp.send('Input.dispatchTouchEvent',dict(type='touchEnd',touchPoints=[]))
        await p.wait_for_timeout(120)
        assert await p.evaluate("menus()[0].value==='obs.scene:e' && q('.key-options input').value==='장면 e' && !has(0,'c')")
        await p.locator('.edit-apply').click()
        assert await p.evaluate("JSON.stringify(sent('edit.assign').at(-1).actionId)==='\"obs.scene:e\"' && sent('edit.assign').length===1")
        # 연속 동작의 단계를 고르는 중에도 같다. 펼쳐 둔 값의 줄도 그대로 있다.
        await p.evaluate("""({sequence,stepActions})=>{
          window.actions=stepActions;
          const deck=structuredClone(s.deck); deck.slots[10]=sequence[0]; s.deck=deck; patch({deck}); tell(['a']);
          qa('.cap')[10].click(); q('.step-add').click(); q('.step-set').click();
        }""",{k:mock[k] for k in ('sequence','stepActions')})
        await p.evaluate("tell(['a','b'])")
        assert await p.evaluate("qa('.action-pick').filter(b=>b.textContent.includes('장면 ')).length===2 && q('.step-set').ariaExpanded==='true' && !q('.step-values').hidden")
        await p.locator('.step-picker input').fill('장면')
        await p.evaluate("tell(['b'])")
        assert await p.evaluate("qa('.action-pick').length===1 && q('.step-picker input').value==='장면'")
        await clean(p)
        await p.keyboard.press('Escape'); assert await renamed(5, '또 다른 이름')
        await cdp.detach()
        await p.close()
        print('살아 있는 목록 회귀 · 판을 열어 둔 사이에 늘고 준 동작, 고르던 것과 적던 이름, 없어진 것, 보던 자리, 누르던 단추, 연속 동작의 단계 통과')

    async def keyboard_height():
        p = await fresh()
        for lang in ('ko','en'):
            for scale in (1,1.15,1.3,1.5):
                for edit in (True,False):
                    await p.set_viewport_size(dict(width=1280,height=800))
                    await p.evaluate("""([lang,textScale,active])=>{
                      window.prefs={...s.prefs,lang,textScale,motion:'reduced'};
                      patch({prefs,edit:{...s.edit,active,actions}});
                    }""",[lang,scale,edit])
                    await p.locator('.cap' if edit else '.tools .settings').first.tap()
                    field = p.locator('.sheet input').first
                    await field.tap()
                    await field.fill('단축키 이름')
                    await p.evaluate("window.saved=q('.sheet input');saved.setSelectionRange(2,4)")
                    await p.set_viewport_size(dict(width=1280,height=432))
                    await p.evaluate("patch({meta:s.meta,prefs,hosts:s.hosts})")
                    await p.wait_for_function("""()=>{
                      const f=saved.getBoundingClientRect(), list=q('.sheet-body'), box=list.getBoundingClientRect();
                      // 더 남은 쪽의 끝은 24px에 걸쳐 흐려진다. 적는 칸은 그 안쪽에 있다.
                      const start=Math.min(24,list.scrollTop)-.6, end=Math.min(24,list.scrollHeight-list.clientHeight-list.scrollTop)-.6;
                      return document.activeElement===saved && saved.value==='단축키 이름' && saved.selectionStart===2 &&
                        saved.selectionEnd===4 && f.top>=box.top+Math.max(5,start) && f.bottom<=box.bottom-Math.max(5,end) &&
                        [f.top+1,f.bottom-1].every(y=>document.elementFromPoint(f.x+10,y)===saved);
                    }""")
                    assert await p.evaluate("""!q('.key-area').getClientRects().length &&
                      !q('.bottom').getClientRects().length && !q('.keyboard')""")
                    await clean(p, lang, scale, edit)
                    if edit:
                        assert await p.evaluate("""()=>{
                          const b=q('.sheet-header .edit-apply'), r=b.getBoundingClientRect();
                          return r.top>=0 && r.bottom<saved.getBoundingClientRect().top && r.height>=48 &&
                            b.contains(document.elementFromPoint(r.left+20,r.top+24));
                        }"""), (lang,scale)
                        await p.locator('.form-actions button').first.tap()
                        assert await p.evaluate("sent('edit.record').at(-1).label==='단축키 이름'")
                    await p.keyboard.press('Escape')
                    assert await p.evaluate("!document.documentElement.classList.contains('keyboard') && q('.sheet').hidden")
        await p.close()
        print('화면 자판 회귀 · 1280×800 → 1280×432, 두 언어와 100·115·130·150%에서 편집·단축키·컴퓨터 이름, 초점과 선택 범위, Escape 통과')

    async def volume_input():
        p = await fresh(clock=True)
        await open_drawer(p)
        slider = p.get_by_role('slider', name='음량', exact=True)
        assert await slider.evaluate("""r=>{
          const parent=q('.fader'),outer=parent.getBoundingClientRect(),box=r.getBoundingClientRect();
          return r.type==='range' && r.min==='0' && r.max==='100' && r.step==='1' && r.valueAsNumber===64 &&
            r.getAttribute('aria-valuetext')==='64%' && getComputedStyle(r).pointerEvents==='none' &&
            getComputedStyle(r).opacity==='0' && ['x','y','width','height'].every(k=>outer[k]===box[k]) &&
            parent.getAttributeNames().every(a=>!a.startsWith('aria-') && !['role','tabindex'].includes(a));
        }""")
        await p.locator('.output').focus()
        await p.keyboard.press('Tab')
        await accessibility_focus(p, 'slider', '음량')
        assert await p.evaluate("getComputedStyle(q('.fader')).outlineWidth==='3px'")
        if proofs: await p.screenshot(path=proofs/'volume-focus.png', animations="disabled")
        await p.clock.pause_at(await p.evaluate('Date.now()') + 1000)     # 답이 없으면 0.6초 뒤에 돌아간다. 누르는 동안에는 때가 흐르지 않는다
        for key, expected in [('ArrowRight',65), ('ArrowUp',66), ('ArrowLeft',65), ('ArrowDown',64),
                              ('PageUp',74), ('PageDown',64), ('End',100), ('Home',0)]:
            await p.evaluate("events.length=0")
            await p.keyboard.press(key)
            assert await p.evaluate("""value=>{
              const sentValues=sent('volume');
              return sentValues.length===2 && !sentValues[0].final && sentValues[1].final &&
                sentValues.every(e=>e.value===value && e.token===s.audio.token) && q('.volume-number').innerText===value+'%' &&
                q('.fader input').valueAsNumber===value && q('.fader input').getAttribute('aria-valuetext')===value+'%';
            }""", expected), (key,await p.evaluate("events"))
        await p.clock.fast_forward(650)
        assert await slider.input_value() == '64' and await p.locator('.volume-number').inner_text() == '64%'
        await p.evaluate("""()=>{
          window.adjust=n=>{
            const r=q('.fader input');r.valueAsNumber=n;r.dispatchEvent(new Event('input',{bubbles:true}));
          };
          events.length=0;
          patch({audio:{...s.audio,token:null}});
          adjust(88);
        }""")
        assert await slider.input_value()=='64' and not await p.evaluate("sent('volume').length")
        for volume, expected in [(37, '37%'), (None, '확인 불가')]:
            await p.evaluate("""volume=>{
              patch({audio:{...s.audio,output:{...s.audio.output,canVolume:false,volume}}});adjust(12);
            }""", volume)
            assert await slider.is_disabled() and await slider.input_value()==str(volume or 0)
            assert await slider.get_attribute('aria-valuetext')==expected and not await p.evaluate("sent('volume').length")
        await p.evaluate("patch({audio:s.audio});adjust(69)")
        assert await p.evaluate("sent('volume').length===2 && sent('volume').at(-1).final && sent('volume').at(-1).value===69")
        await p.close()
        print('음량 회귀 · 기본 range의 이름·위치·초점선, 키 8개, 600ms 미응답과 시작 실패 시 복귀, 잠금 및 값 없음 통과')

    async def explored():
        # 화면 읽기 프로그램은 누를 수 없는 것에 초점이 있으면 그 한가운데를 손가락으로 대신 짚는다.
        # 그 접촉은 아무 일도 하지 않고 초점도 옮기지 않아야 한다. 사용자가 고른 것은 마우스의 누름으로 온다.
        p = await fresh()
        await p.evaluate("patch({meta:{...s.meta,product:'Deck A',explore:true}});q('.tools .settings').focus();events.length=0")
        roles=mock['roles']
        tap, hold = f'[data-cell="{roles["taps"][0]}"]', f'[data-cell="{roles["held"]}"]'
        for place in ('.app-header h1,.app-header h2', tap, hold, '.drawer-toggle', '.pages button', '.tools .library'):
            await p.locator(place).first.tap()
            assert await p.evaluate("!events.length && document.activeElement===q('.tools .settings') && q('.sheet').hidden"), (place, await p.evaluate("events"))
        await p.locator(tap).click()
        assert await p.evaluate("sent('press').length===1")
        await p.locator(hold).click()
        assert await p.evaluate("sent('press').length===1 && !q('.hint,.toast')?.hidden")
        await p.locator(hold).click()
        assert await p.evaluate("sent('press').length===2")
        # 진짜 접근성 누름의 차례로도 같다. 거듭 눌러도 한 번에 하나씩이고, 길게 누르기는 확인을 건너뛰는 길이 되지 않는다.
        await p.wait_for_timeout(100)
        counts = await p.evaluate("""([tap,hold])=>{
          const n=()=>sent('press').length, counts=[], answer=()=>sent('press').forEach(e=>result(e.ref,'done'));
          answer();
          for(const [key,long] of [[tap],[tap],[hold,true],[hold],[hold]]){ reader(q(key),long); counts.push(n()); answer(); }
          return counts.join();
        }""", [tap, hold])
        assert counts == '3,4,4,4,5', counts
        await p.locator('.drawer-toggle').click()
        await p.locator('.rail:visible:not([inert])').wait_for()
        for place in ('.fader input', '.metrics'):
            await p.locator(place).first.tap()
            assert await p.evaluate("!sent('volume').length && q('.sheet').hidden && !q('.drawer').hidden")
        slider = p.locator('.fader input[type=range]')
        await slider.focus()
        await slider.evaluate("""r=>{
          window.mouseEvents=[];
          for(const type of ['pointerdown','mousedown','click'])r.addEventListener(type,e=>{
            mouseEvents.push([e.type,e.pointerType,e.defaultPrevented]);
          });
        }""")
        assert await slider.evaluate("r=>getComputedStyle(r).pointerEvents==='auto'")
        await slider.click()
        assert await p.evaluate("""mouseEvents.map(e=>e[0]).join()==='pointerdown,mousedown,click' &&
          mouseEvents[0][1]==='mouse' && mouseEvents[1][2] && !sent('volume').length &&
          q('.volume-number').innerText==='64%' && document.activeElement===q('.fader input') &&
          document.activeElement.valueAsNumber===64""")
        await p.keyboard.press('ArrowRight')
        assert await p.evaluate("sent('volume').length===2 && sent('volume').at(-1).value===65 && sent('volume').at(-1).final")
        await p.evaluate("patch({edit:{...s.edit,active:true}});events.length=0")
        await p.locator(tap).tap()
        assert await p.evaluate("!events.length && q('.sheet').hidden")
        await p.locator(tap).click()
        assert await p.evaluate("!q('.sheet').hidden")
        await p.keyboard.press('Escape')
        await p.evaluate("patch({edit:s.edit,meta:{...s.meta,product:'Deck A',explore:false}});events.length=0")
        assert await slider.evaluate("r=>getComputedStyle(r).pointerEvents==='none'")
        await p.wait_for_timeout(300)
        await p.locator(tap).tap()
        await open_drawer(p)
        await p.locator('.metrics').tap()
        assert await p.evaluate("sent('press').length===1 && !q('.sheet').hidden")
        await p.close()
        print('화면 읽기 회귀 · 대신 짚은 접촉은 키, 음량, 쪽, 시트, 편집에서 모두 무시, 초점 유지, 고른 키는 한 번에, 길게 누르는 키는 두 번에 실행')

    async def early_scan():
        # 앱을 켜자마자 카메라 단계여도 첫 화면 신호가 늦지 않는다. 시계를 멈춰 1.2초 대비책이 대신 보내지 못하게 한다.
        page = await browser.new_page(viewport=dict(width=1280, height=800), device_scale_factor=1.5)
        page.on('pageerror', lambda e: errors.append(('첫 신호 회귀', str(e))))
        await page.clock.install()
        await page.add_init_script(BRIDGE)
        await page.goto(base + '/deck/index.html')
        await page.evaluate("s=>{window.s=s;patch({...s,setup:{...s.setup,pairing:{...s.setup.pairing,step:'scanning'}}})}", mock['s'])
        for step in range(60):
            await page.clock.run_for(16)
            await page.wait_for_timeout(20)
            if await page.evaluate("sent('drawn').length"): break
        assert await page.evaluate("sent('drawn').length===1 && !!q('.scanner')"), '카메라 단계에서 첫 화면 신호가 없다'
        await page.clock.run_for(3000)
        assert await page.evaluate("sent('drawn').length") == 1
        await page.close()
        print(f'첫 신호 회귀 · 카메라 단계로 시작해도 {(step + 1) * 16}ms 안에 한 번만 통과')

    async def scanning():
        page = await fresh()
        async def center_alpha():
            # 원본 페이지 중앙의 한 점만 읽어 실제 합성 결과까지 확인한다.
            pixel = await page.screenshot(omit_background=True, clip=dict(x=640, y=400, width=1, height=1),scale="css")
            return await page.evaluate("""async bytes=>{
              const png=new Blob([new Uint8Array(bytes)],{type:'image/png'});
              const pixel=await createImageBitmap(png);
              const ctx=new OffscreenCanvas(1,1).getContext('2d');
              ctx.drawImage(pixel,0,0);return ctx.getImageData(0,0,1,1).data[3];
            }""",list(pixel))
        await page.evaluate("""()=>{
          window.step=step=>patch({setup:{...s.setup,pairing:{...s.setup.pairing,step}}});
          window.background=()=>getComputedStyle(document.documentElement).backgroundColor;
          window.before=background();
          step('choose');step('scanning');
        }""")
        assert await page.evaluate("""()=>{
          const transparent='rgba(0, 0, 0, 0)';
          return before!==transparent && background()===transparent && getComputedStyle(document.body).backgroundColor===transparent &&
            q('main').inert && q('main').hidden && q('.sheet').hidden && !q('.sample-camera') &&
            q('.scanner button')===document.activeElement && qa('.scanner button').length===2 && !q('.sheet').getClientRects().length;
        }""")
        assert await center_alpha() == 0
        await page.keyboard.press('Tab')
        assert await page.evaluate("""()=>{
          const focus=document.activeElement, watch=new MutationObserver(()=>{});
          watch.observe(q('.scanner'),{attributes:true,childList:true,subtree:true,characterData:true});
          for(let i=0;i<8;i++){step('scanning');patch({audio:s.audio,monitor:s.monitor,jobs:s.jobs});}
          const quiet=watch.takeRecords().length===0;watch.disconnect();
          patch({prefs:{...s.prefs,motion:'reduced'}});
          return quiet && focus===document.activeElement && q('.scanner .solid')===focus &&
            q('.scanner').getAnimations({subtree:true}).length===0;
        }""")
        await page.keyboard.press('Enter')
        assert await page.evaluate("sent('pair.open').length===1 && !sent('pair.cancel').length")
        assert await page.evaluate("""async()=>{
          step('choose');
          const restored=()=>background()===before && !q('.scanner') && !q('main').hidden && !q('main').inert && !q('.sheet').hidden;
          const now=restored(); await new Promise(requestAnimationFrame);return now && restored();
        }""")
        assert await center_alpha() == 255
        await page.evaluate("step('scanning')")
        await page.keyboard.press('Escape')
        await page.locator('.scanner button').first.tap()
        assert await page.evaluate("sent('pair.cancel').length===2")
        for lang in ['ko','en']:
            for theme in ['light','dark']:
                await page.evaluate("""([lang,theme])=>{
                  step('idle');patch({prefs:{...s.prefs,lang,theme,motion:'reduced'}});
                  window.before=background();step('scanning');
                }""",[lang,theme])
                for width,height in [(1280,800),(800,1280),(390,844),(844,390),(320,568),(720,560)]:
                    await page.set_viewport_size(dict(width=width,height=height))
                    for scale in (1,1.5):
                        await page.evaluate("""([lang,theme,textScale])=>patch({prefs:{
                          ...s.prefs,lang,theme,motion:'reduced',textScale}})""", [lang,theme,scale])
                        assert not await page.evaluate(audit)
                        assert await page.evaluate("""q('.scanner').scrollHeight<=innerHeight &&
                          qa('.scan-info,.scan-actions,.scanner button').every(n=>{
                            const c=getComputedStyle(n);
                            const canvas=document.createElement('canvas'), ctx=canvas.getContext('2d');
                            ctx.fillStyle=c.backgroundColor; ctx.fillRect(0,0,1,1);
                            return ctx.getImageData(0,0,1,1).data[3]===255 && c.backdropFilter==='none';
                          })"""), (width,height,lang,theme,scale)
                assert await page.evaluate("step('connecting');background()===before && !q('.scanner') && !q('.sheet').hidden")
        await page.evaluate("step('idle')")
        assert await page.evaluate("!q('.deck').inert && q('.sheet').hidden && !q('.keys').inert")
        await page.close()
        print('스캔 회귀 · 중앙 알파 0과 255, 콘솔 잠금과 무변경, 동작 줄이기, 키보드와 터치, 즉시 복원, 안내판 72조합 통과')

    async def live_tiles():
        """등록된 일반 앱에도 섞일 수 있다. 상태·그림·작업 패치를 따로 보낸다."""
        p = await fresh()
        await p.evaluate("""() => {
          const canvas=document.createElement('canvas'), pen=canvas.getContext('2d');
          canvas.width=512; canvas.height=288;
          window.photo=color=>{pen.fillStyle=color;pen.fillRect(0,0,512,288);return canvas.toDataURL('image/jpeg')};
          const dark=photo('#162231');
          window.liveDeck={...s.deck,cause:'asked',slots:s.deck.slots.map((item,i)=>({
            ...item,actionId:'sample.'+i,meaning:'slot/'+i,token:'t'+i,icon:'scene',view:dark,
            label:{ko:'장면 '+(i+1),en:'Scene '+(i+1)},picture:null,emphasis:false,lit:i===0?'on':i===1?'next':null,
            state:'ready',reason:null,gesture:'tap',hold:null,double:null,legend:{kind:'linked'}
          }))};
          window.applyLive=(i,patches)=>{
            if(i>=0)Object.assign(liveDeck.slots[i],patches);
            liveDeck.revision++;
            patch({deck:liveDeck});
          };
          window.caps=qa('.cap'); applyLive(-1);
        }""")
        await p.locator('.still').nth(11).wait_for()
        await p.locator('.cap[data-phase=ready]').nth(11).wait_for()
        await clean(p)
        assert await p.evaluate("""() => {
          const originals=qa('.still');
          Object.assign(liveDeck.slots[0],{lit:'next',meaning:'other',token:'a'});
          applyLive(1,{lit:'on',meaning:'another',token:'b'});
          return qa('.still').every((img,i)=>img===originals[i]) &&
            caps[0].ariaLabel.includes('다음') && caps[1].ariaLabel.includes('현재') &&
            q('[data-lit=next]').closest('.cap')===caps[0] && q('[data-lit=on]').closest('.cap')===caps[1] &&
            caps.every((c,i)=>c===qa('.cap')[i] && c.dataset.phase==='ready') && qa('.still').length===12;
        }""")
        assert await p.evaluate("""()=>{
          const signal=caps[0].querySelector('.signal-frame');
          applyLive(0,{lit:null});
          if(!signal.offsetWidth || getComputedStyle(signal).visibility!=='hidden')return false;
          applyLive(0,{lit:'next'});
          return signal===q('[data-lit=next]') && getComputedStyle(signal).visibility==='visible';
        }""")
        # 이전 사진을 유지한 채 새 장면이 풀린다. 뒤늦은 실패가 더 새 사진을 지우면 안 된다.
        assert await p.evaluate("""() => {
          window.old=q('.still'); old.setAttribute('data-old','');
          const decode=HTMLImageElement.prototype.decode;
          HTMLImageElement.prototype.decode=function(){
            HTMLImageElement.prototype.decode=decode;
            return new Promise((_,reject)=>window.failOld=reject);
          };
          applyLive(0,{view:photo('red')});
          window.newest=photo('green');
          applyLive(0,{view:newest});
          return q('.still')===old;
        }""")
        await p.locator('[data-old]').wait_for(state='detached')
        assert await p.evaluate("q('.still').src===newest")
        await p.evaluate("failOld()")
        assert await p.evaluate("q('.still').src===newest && qa('.still').length===12")
        await p.evaluate("applyLive(0,{view:'data:image/jpeg;base64,AAAA'})")
        await p.locator('.cap[data-cell="1"] .still').wait_for(state='detached')
        assert await p.evaluate("""() => {
          const visible=k=>[...k.querySelectorAll('.key-face')].find(c=>+getComputedStyle(c).opacity>0);
          const glyph=k=>visible(k).querySelector('.key-art').offsetWidth>0;
          applyLive(1,{view:null});
          applyLive(2,{state:'locked',reason:{code:'host_locked'}});
          return caps.slice(0,3).every(k=>!k.querySelector('.still') && glyph(k)) &&
            caps[2].ariaDisabled==='true' && !!caps[0].querySelector('[data-lit=next]');
        }""")
        assert await p.evaluate("""() => {
          applyLive(3,{icon:'stop',lit:'on',view:null,emphasis:true,gesture:'hold'});
          applyLive(4,{icon:'replay',lit:'on',view:null});
          applyLive(5,{icon:'record',lit:null,view:null,emphasis:true});
          return caps[3].matches('.output-on:not(.lead)') &&
            caps[4].matches('.powered:not(.output-on)') && caps[5].matches('.lead:not(.powered)') &&
            caps[3].querySelector('.signal').offsetWidth>0;
        }""")
        assert await p.evaluate("""() => {
          patch({edit:{...s.edit,active:true},deck:liveDeck});
          return !q('.still,[data-lit]') && caps.every(k=>k.isConnected);
        }""")
        await p.evaluate("patch(s)")
        # 첫 시계가 멎었어도 둘째 시계는 흘러간다. 누르는 자리도 그대로다.
        await p.evaluate("""() => {
          window.rec={...s.jobs[0],id:'a',kind:'record',total:null,done:null,etaMs:null,elapsedMs:5210000,state:'paused'};
          window.stream={...rec,id:'b',kind:'stream',state:'running',elapsedMs:135000};
          patch({jobs:[rec,stream]});
          window.jobNode=q('.job-button');
          window.readTimes=()=>qa('.output-clock>strong').map(n=>n.innerText);
          window.time0=readTimes();
        }""")
        assert await p.evaluate("time0[0]==='01:26:50' && !q('.job-count').innerText && qa('.output-clock').length===2")
        # 500ms 간격 갱신이 패치 수신 직전에 있었어도 한 초 이상 진행한다.
        await p.wait_for_timeout(1700)
        assert await p.evaluate("readTimes()[1]!==time0[1]")
        assert await p.evaluate("readTimes()[0]===time0[0]")
        await clean(p)
        await p.evaluate("""patch({jobs:[{...rec,state:'failed',hostId:s.hosts[0].id}, {...stream,hostId:s.hosts[1].id}]})""")
        assert await p.evaluate("""q('.job-button')===jobNode && q('.output-clock[data-status=failed]') && jobNode.ariaLabel.includes('실패')
          && qa('.job-button .clock-host').every((n,i)=>n.innerText.includes(s.hosts[1-i].name))""")
        await clean(p)
        # 방송이 끊겨 다시 붙는 동안에도 시간은 흐르고 그렇다고 보인다. 지난 녹화보다 앞에 놓인다.
        await p.evaluate("""() => {
          patch({jobs:[{...rec,state:'failed'}, {...stream,state:'reconnecting'}]}); window.time0=readTimes();
          window.reds=['reconnecting','failed'].map(s=>getComputedStyle(q('.output-clock[data-status='+s+'] .icon')).color);
        }""")
        await p.wait_for_timeout(1700)
        assert await p.evaluate("""q('.output-clock').dataset.status==='reconnecting' && q('.output-clock .clock-state').innerText==='재연결 중'
          && readTimes()[0]!==time0[0] && readTimes()[1]===time0[1] && jobNode.ariaLabel.includes('재연결 중') && reds[0]!==reds[1]""")
        await clean(p)
        await p.close()
        print('장면 회귀 · 사진 12장, 한 번에 전환, 지연·실패·잠김·편집, 강조와 켜짐, 두 시계와 두 컴퓨터 통과')

    async def work_rows():
        """진행 중인 작업은 어떤 크기, 글자, 언어, 상태에서도 제자리 안에 다 보인다."""
        p = await fresh()
        await p.emulate_media(reduced_motion='reduce')
        await p.evaluate("""()=>{
          const [desk,book]=s.hosts.map(h=>h.id), job=s.jobs[0];
          const make=(hostId,kind,state,elapsedMs,more={})=>({...job,id:hostId+kind+state+elapsedMs,app:'OBS Studio',hostId,kind,state,elapsedMs,done:null,total:null,etaMs:null,...more});
          const states=['running','paused','reconnecting','failed','done','cancelled','stale','queued'], times=[754000,9002000];
          window.lists=[];
          for(const a of states)for(const time of times){
            lists.push([make(desk,'record',a,time)]);
            for(const b of ['running','paused','reconnecting','failed']){
              lists.push([make(desk,'record',a,time),make(desk,'stream',b,times[1])]);
              lists.push([make(book,'stream',a,time),make(desk,'record',b,times[1])]);
              lists.push([make(book,'stream',a,time),make(desk,'record',b,time),make(desk,'render','queued',null)]);
            }
          }
          for(const kind of ['render','export'])for(const a of states)if(a!=='reconnecting')for(const unit of ['frame','percent'])
            lists.push([make(book,kind,a,times[1],{app:'DaVinci Resolve',unit,done:unit==='frame'?12840:41,total:unit==='frame'?14400:100,etaMs:9002000}),make(desk,'render','running',times[0])]);
          lists.push([make(book,'render','running',times[1],{app:'DaVinci Resolve',unit:'frame',done:128400,total:172800,etaMs:90020000})]);
          window.crowded=()=>{
            const bad=[];
            for(const e of qa('.job-button,.job-button *')){
              if(!e.getClientRects().length||e.localName==='svg'||e.closest('svg')||e.matches('.clock-host,.clock-host *'))continue;
              if(e.scrollWidth>e.clientWidth+1&&e.clientWidth)bad.push((e.className||e.localName)+' '+e.innerText.replace(/\\s+/g,' ')+' '+(e.scrollWidth-e.clientWidth));
            }
            const box=q('.job-button').getBoundingClientRect(), rows=qa('.output-clock,.job').filter(e=>e.getClientRects().length);
            for(const e of rows){
              const parts=[...e.children].filter(c=>c.getClientRects().length).map(c=>c.getBoundingClientRect());
              const over=Math.max(...parts.flatMap(r=>[r.right-box.right,box.left-r.left])), below=Math.max(...parts.flatMap(r=>[r.bottom-box.bottom,box.top-r.top]));
              if(over>.6||below>.6)bad.push((over>.6?'옆 '+Math.round(over):'위아래 '+Math.round(below))+' '+e.innerText.replace(/\\s+/g,' '));
              if(e.matches('.output-clock'))for(let i=1;i<parts.length;i++)if(parts[i].left<parts[i-1].right-.6)bad.push('겹침 '+e.innerText.replace(/\\s+/g,' '));
            }
            // 자리가 모자라면 낱말째 감춘다. 반만 보이는 낱말이 없고 시간은 늘 보인다.
            for(const e of qa('.job-button :is(.clock-host,.job-detail,.job-time)')){
              const at=e.getBoundingClientRect(), words=[...e.children].filter(c=>c.getClientRects().length&&c.textContent).map(c=>c.getBoundingClientRect());
              const shown=words.filter(r=>r.bottom>at.top+1&&r.top<at.bottom-1);
              if(shown.some(r=>r.top<at.top-3||r.bottom>at.bottom+3||r.left<at.left-1||r.right>at.right+1))bad.push('반쪽 낱말 '+e.innerText);
              if(!e.matches('.clock-host')&&words.length&&!shown.includes(words.at(-1)))bad.push('시간 없음 '+e.innerText);
            }
            return bad;
          };
        }""")
        found = {}
        for size in [(1280, 800), (1280, 752), (1138, 711), (1024, 640), (960, 600)]:
            await p.set_viewport_size(dict(width=size[0], height=size[1]))
            for name, n in (await p.evaluate("""async()=>{
              const all={};
              for(const textScale of [1,1.15,1.3,1.5])for(const lang of ['ko','en']){
                patch({prefs:{...s.prefs,textScale,lang}}); await new Promise(requestAnimationFrame);
                for(const jobs of lists){ patch({jobs}); for(const b of crowded()){ const k=[textScale,lang,b].join(' '); all[k]=(all[k]??0)+1; } }
              }
              return all;
            }""")).items(): found[f'{size[0]}×{size[1]} {name}'] = n
        assert not found, f'{len(found)}가지\n' + '\n'.join(list(found)[:int(os.environ.get('SHOW', 24))])
        # 어느 컴퓨터도 제어하지 않을 때는 두 컴퓨터의 값을 나란히 보인다. 값이 늦으면 나이가 곁에 붙는다.
        await p.evaluate("patch({jobs:s.jobs,route:{...s.route,phase:'waiting',reason:{code:'host_locked'},target:null,expected:null}})")
        for size in [(1280, 800), (1280, 752), (1138, 711), (1024, 640), (960, 600)]:
            await p.set_viewport_size(dict(width=size[0], height=size[1]))
            for name in await p.evaluate("""async()=>{
              const bad=new Set(), [desk,book]=s.hosts.map(h=>h.id), one=s.monitor.hosts[desk];
              for(const textScale of [1,1.15,1.3,1.5])for(const lang of ['ko','en']){
                patch({prefs:{...s.prefs,textScale,lang}}); await new Promise(requestAnimationFrame);
                for(const [cpu,ageMs] of [[7,500],[44,3500],[100,3500],[100,47000],[100,760000],[88,7300000],[100,93600000]]){
                  patch({monitor:{...s.monitor,hosts:{[desk]:{...one,lead:'cpu',cpu,ageMs},[book]:{...one,lead:'gpu',gpu:cpu,ageMs:500}}}});
                  const box=q('.metrics').getBoundingClientRect(), say=(why,e)=>bad.add([textScale,lang,cpu,ageMs,why,e.innerText.replace(/\\s+/g,' ')].join(' '));
                  if(q('.metrics').scrollWidth>q('.metrics').clientWidth+1||q('.rail').scrollWidth>q('.rail').clientWidth+1)say('넘침',q('.metrics'));
                  for(const row of qa('.comparison .metric-head')){
                    const words=[...row.querySelectorAll(':scope>:not(.clock-host)')].filter(e=>e.textContent), host=row.querySelector('.clock-host'), name=host.querySelector('strong').getBoundingClientRect(), at=host.getBoundingClientRect();
                    for(const e of words){ const r=e.getBoundingClientRect(); if(r.right>box.right+.6||r.left<at.right-.6||e.scrollWidth>e.clientWidth+1)say('잘린 값',e); }
                    if(name.top<at.bottom-1&&(name.right>at.right+1||name.bottom>at.bottom+3))say('반쪽 이름',row);
                    if(host.querySelector('.mark').getBoundingClientRect().right>at.right+.6)say('가려진 표식',row);
                    if(Math.abs(Math.max(...words.map(e=>e.getBoundingClientRect().right))-row.getBoundingClientRect().right)>1)say('오른쪽에 맞지 않는 값',row);
                  }
                }
              }
              return [...bad];
            }"""): found[f'{size[0]}×{size[1]} {name}'] = 1
        assert not found, f'{len(found)}가지\n' + '\n'.join(list(found)[:int(os.environ.get('SHOW', 24))])
        await p.close()
        print('작업 자리 회귀 · 크기 5 × 글자 4 × 언어 2, 녹화·방송·렌더의 모든 상태와 한 시간이 넘은 시계, 두 컴퓨터를 나란히 볼 때의 나이 통과')

    async def sequences():
        p = await fresh(clock=True)
        await p.emulate_media(reduced_motion='reduce')
        await p.evaluate("""({sequence,stepActions})=>{
          window.cards=sequence;
          window.stepActions=stepActions;
          window.original=qa('.cap');
          window.boxes=()=>qa('.cap').map(b=>JSON.stringify(b.getBoundingClientRect()));
          window.before=boxes();
          window.setDeck=(extra={})=>{
            const d=structuredClone(s.deck);
            d.cause='asked'; d.slots.splice(10,2,...structuredClone(cards));
            Object.assign(d.slots[11],extra);
            return d;
          };
          window.sequenceState={id:'r',hostId:s.deck.hostId,cell:12,steps:cards[1].steps,step:1,
            label:cards[1].label,icon:'sequence',picture:null,tone:1,state:'running',reason:null,leftMs:2400};
          window.runningDeck=setDeck({token:'stop',meaning:'stop',gesture:'tap'});
          patch({meta:{...s.meta,explore:true},deck:setDeck()});
        }""", {k:mock[k] for k in ('sequence','stepActions')})
        assert await p.evaluate("""()=>original[11].ariaLabel.includes('길게') && original[10].ariaLabel.includes('4단계')""")
        await p.clock.run_for(250)
        await p.evaluate("reader(original[11])")
        assert await p.evaluate("!sent('press').length && !q('.toast').hidden")
        await p.evaluate("reader(original[11])")
        assert await p.evaluate("sent('press').at(-1)?.gesture==='hold'")
        await p.evaluate("""()=>{
          patch({deck:runningDeck,run:sequenceState});
          window.say=q('main>.sr[role=status]').textContent;
          window.seconds=()=>Number(q('.run-time strong').textContent);
        }""")
        assert await p.evaluate("seconds()>=2 && original[11].ariaLabel.includes('멈추기') && q('.run-head strong').innerText==='2 / 3'")
        await p.clock.run_for(650)
        assert await p.evaluate("seconds()>0 && seconds()<2 && q('.run-panel').innerText.includes('3초 기다리기')")
        assert await p.evaluate("""()=>document.getElementById(original[11].getAttribute('aria-describedby')).textContent
          .includes(q('.run-time strong').textContent+'초 남음') && q('main>.sr[role=status]').textContent===say""")
        await p.evaluate("patch({run:{...sequenceState,leftMs:4200}})")
        assert await p.evaluate("seconds()>3.8")
        await p.evaluate("reader(original[11])")
        assert await p.evaluate("sent('press').at(-1)?.token==='stop' && !sent('run.stop').length")
        await p.evaluate("patch({run:{...sequenceState,step:2,leftMs:null}})")
        assert await p.evaluate("q('main>.sr[role=status]').textContent===say && q('.run-time').hidden")
        await p.evaluate("""()=>{
          window.away={...sequenceState,cell:null};
          original[11].focus();
          patch({deck:s.deck,run:away});
        }""")
        assert await p.evaluate("""()=>original.every((e,i)=>e===qa('.cap')[i] && before[i]===boxes()[i]) &&
          q('.target').offsetHeight && q('.drawer').hidden && q('.drawer-toggle').disabled && q('.top .run-stop') &&
          q('.run-stop').offsetWidth>=56 && q('.run-stop').offsetHeight>=56 && !q('.run-face') &&
          document.activeElement===q('.run-stop') && !original[11].hasAttribute('aria-describedby')""")
        await p.clock.run_for(300)
        await p.evaluate("""()=>{
          reader(original[roles.taps[0]-1]);
          result(sent('press').at(-1).ref,'cancelled','run_busy');
        }""")
        assert await p.evaluate("!sent('run.stop').length && q('.toast').innerText.includes('끝나지') && q('.run-stop').offsetWidth")
        await p.evaluate("reader(q('.run-stop'))")
        assert await p.evaluate("sent('run.stop').length===1")
        await p.evaluate("""()=>{
          patch({run:{...away,state:'stopped',reason:{code:'run_window'},leftMs:null},
            notice:{id:'stop',text:{ko:'창이 바뀌었습니다',en:'Window changed'},ttlMs:0,tone:'warn',action:null}});
        }""")
        assert await p.evaluate("""q('.run-stop').hidden && !q('.run-dock').innerText.includes('창이 바뀌었습니다') &&
          q('.run-dock').innerText.includes('1단계 완료') && q('.toast').hidden && q('.notice').innerText.includes('창이 바뀌었습니다')""")
        await p.evaluate("patch({deck:setDeck(),run:{...sequenceState,state:'done',step:3,leftMs:null},notice:null})")
        assert await p.evaluate("original[11].innerText.includes('완료') && q('.run-dock').hidden")
        await p.evaluate("patch({run:null})")
        assert await p.evaluate("!q('.run-face') && original[11].ariaLabel.includes('길게') && !q('.drawer-toggle').disabled && q('.drawer-toggle').offsetHeight")
        # 앱을 여는 동안에는 긴 대기 사유와 멈춤 안내가 같은 키 안에서 겹치지 않아야 한다.
        await p.set_viewport_size(dict(width=1024,height=640))
        await p.evaluate("""()=>patch({
          prefs:{...s.prefs,lang:'en',textScale:1.5},
          run:{...sequenceState,cell:11,steps:cards[0].steps,label:cards[0].label,step:0,leftMs:null,
            reason:{code:'run_opening',params:{app:'DaVinci Resolve'}}}
        })""")
        assert await p.evaluate("""()=>{
          const box=s=>q(s).getBoundingClientRect();
          return q('.run-title').textContent==='Waiting for DaVinci Resolve' && !q('.run-detail').innerText &&
            box('.run-head').bottom<=box('.run-title').top && box('.run-title').bottom<=box('.run-command').top;
        }""")
        await p.set_viewport_size(dict(width=1280,height=800))
        await p.evaluate("patch({prefs:s.prefs,run:null})")
        await p.evaluate("""()=>{
          window.editState={...s.edit,active:true,actions:stepActions};
          window.editDeck=setDeck(); Object.assign(editDeck.slots[9],{actionId:null,state:'empty',label:{ko:'',en:''}});
          window.setList=(steps,more={})=>{
            const slot=editDeck.slots[10]=structuredClone(cards[0]);
            slot.steps=steps.map(id=>({...stepActions.find(a=>a.id===id),view:null}));
            Object.assign(slot,more);
            patch({deck:editDeck,edit:{...editState,canUndo:true}});
          };
          window.ids=()=>sent('edit.steps').at(-1)?.steps.join('|');
          patch({deck:editDeck,meta:{...s.meta,explore:false},edit:editState});
        }""")
        await p.locator('[data-cell="10"]').focus()
        await p.keyboard.press('Enter')
        assert await p.evaluate("""!qa('.sheet select option').some(o=>stepActions.some(a=>a.id===o.value && a.only==='step'))""")
        await p.locator('.browse').click()
        assert not await p.locator('.edit-apply').is_visible()
        assert not await p.locator('.actions').get_by_text('3초 기다리기',exact=True).count()
        await p.keyboard.press('Escape')
        assert await p.locator('.edit-apply').is_visible()
        await p.get_by_role('button', name='연속 동작', exact=True).click()
        assert not await p.locator('.edit-apply').is_visible()
        assert await p.evaluate("!sent('edit.steps').length && !q('.gestures')")
        await p.locator('.step-add').click()
        assert await p.evaluate("""qa('.step-set').length===2 && qa('.step-presets .step-values').map(v=>v.children.length).join()==='9,11' &&
          !qa('.action-pick').some(b=>stepActions.some(a=>a.id===b.dataset.action && a.only==='key'))""")
        # 펼치려고 누르고 있는 동안 고를 것이 달라져도, 떼면 그 줄이 펼쳐진 채로 새 목록이 온다.
        touch, middle = await fingers(p); x, y, *_ = await middle('.step-set'); await p.wait_for_timeout(300); await touch('Start', (x, y, 14))
        await p.evaluate("()=>{window.fewer=stepActions.filter(a=>a.id!=='wait:60000');patch({edit:{...editState,actions:fewer}})}"); await p.wait_for_timeout(120)
        assert await p.evaluate("qa('.step-values')[0].children.length===9"), '누르고 있는 목록을 갈아 끼웠다'; await touch('End'); await p.wait_for_timeout(60)
        assert await p.evaluate("qa('.step-values')[0].children.length===8&&q('.step-set').ariaExpanded==='true'&&!q('.step-values').hidden"), '누르던 손이 펼친 줄이 도로 접혔다'
        await p.evaluate("patch({edit:editState})"); await p.wait_for_timeout(300); assert await p.evaluate("q('.step-set').ariaExpanded==='true'")
        await p.locator('[data-value="wait:3000"]').click()
        assert await p.evaluate("ids()==='wait:3000' && sent('edit.steps')[0].cell===10")
        await p.evaluate("""()=>{
          window.shown=()=>qa('.cap').filter(b=>getComputedStyle(b.querySelector('.key-face')).visibility==='visible').map(b=>b.dataset.cell).join();
          Object.assign(editDeck.slots[9],cards[1],{cell:10,steps:[cards[1].steps[1]]});patch({deck:editDeck})}""")
        # 고치던 키는 하는 일의 종류가 바뀌어도 화면에 남고, 다른 키는 가린 채로 있다.
        assert await p.evaluate("shown()==='10' && q('.selected')===original[9]")
        await p.locator('.step-edit').first.focus()
        await p.keyboard.press('Space')
        await p.locator('[data-value="wait:60000"]').click()
        assert await p.evaluate("ids()==='wait:60000'")
        await p.keyboard.press('Escape')
        await p.evaluate("""()=>{
          Object.assign(editDeck.slots[0],{actionId:'obs.record',label:{ko:'녹화',en:'Record'}});
          patch({deck:editDeck}); original[0].click(); q('.edit-mode button+button').click();
        }""")
        assert await p.evaluate("ids()==='obs.record=on'")
        await p.keyboard.press('Escape')
        await p.locator('[data-cell="11"]').tap()
        assert await p.evaluate("qa('.step-item').length===4 && !q('.gestures')")
        await p.locator('.step-edit').nth(1).click()
        await p.locator('.step-up').press('Enter')
        assert await p.evaluate("ids()==='common.folder|open:resolve|host.output:USB DAC|common.last'")
        await p.evaluate("setList(sent('edit.steps').at(-1).steps)")
        assert await p.evaluate("document.activeElement===q('.step-edit')")
        await p.locator('.step-tools .danger').click()
        assert await p.evaluate("ids()==='open:resolve|host.output:USB DAC|common.last'")
        await p.evaluate("setList(sent('edit.steps').at(-1).steps)")
        touch, middle = await fingers(p)
        x,y,*_ = await middle('.step-grip')
        _,end,*_ = await middle('.step-item:last-child .step-grip')
        await touch('Start',(x,y))
        await touch('Move',(x,end))
        await touch('End')
        assert await p.evaluate("ids()==='host.output:USB DAC|common.last|open:resolve'")
        # 손잡이의 끝을 굵은 손가락으로 잡아도 끌린다. 브라우저는 그 접촉을 옆 단추에 준다.
        n = await p.evaluate("sent('edit.steps').length"); left = await p.evaluate("q('.step-grip').getBoundingClientRect().left") + 2
        await touch('Start', (left, y, 14))
        for i in (1, 2): await touch('Move', (left, y + (end - y) * i / 2, 14))
        await touch('End'); assert await p.evaluate("sent('edit.steps').length") == n + 1, '손잡이의 끝'
        # 얹힌 손이 있어도 끌린다. 하나를 끄는 동안 다른 손잡이는 잡히지 않는다.
        await p.wait_for_timeout(300); n = await p.evaluate("sent('edit.steps').length")
        thumb, one, two = (*(await middle('.sheet-header'))[:2], 14, 0), (x, end, 14, 1), (await middle('.step-item:nth-child(2) .step-grip'))[:2]
        await touch('Start', thumb); await touch('Start', thumb, (x, y, 14, 1)); await touch('Move', thumb, one)
        await touch('Start', thumb, one, (*two, 14, 2)); await touch('Move', thumb, one, (two[0], y, 14, 2)); await touch('End', (two[0], y, 14, 2))
        await touch('End', one); await touch('End')
        assert await p.evaluate("sent('edit.steps').length") == n + 1 and await p.evaluate("ids()==='host.output:USB DAC|common.last|open:resolve'")
        # 손잡이에 얹혀만 있는 손은 다른 손잡이를 막지 않는다. 떼어도 아무것도 옮기지 않는다.
        one, two = (*(await middle('.step-grip'))[:2], 14, 0), (await middle('.step-item:last-child .step-grip'))[:2]
        await touch('Start', one); await touch('Start', one, (*two, 14, 1))
        for i in (1, 2, 3): await touch('Move', one, (two[0], two[1] + (one[1] - two[1]) * i / 3, 14, 1))
        await touch('End', (two[0], one[1], 14, 1)); await touch('End')
        assert await p.evaluate("sent('edit.steps').length") == n + 2 and await p.evaluate("ids()==='common.last|open:resolve|host.output:USB DAC'"), '손잡이에 얹힌 손이 다른 손잡이를 막았다'
        await p.evaluate("""()=>{
          setList(['resolve.marker','open:resolve']);
          editDeck.slots[10].steps[0].reason={code:'step_order',params:{app:'Resolve'}};
          patch({deck:editDeck});
        }""")
        assert await p.evaluate("q('.step-item .step-issue').textContent.includes('Resolve')")
        await p.locator('.step-history button').first.click()
        assert await p.evaluate("sent('edit.undo').length===1")
        await p.evaluate("setList(Array(10).fill('host.volume:40'))")
        assert await p.evaluate("q('.step-add').disabled && q('.step-add').innerText.includes('10 / 10')")
        # 넘치는 목록에서 손잡이를 끄는 손은 차례만 옮긴다. 목록이 함께 흐르지 않는다.
        assert await p.evaluate("()=>{const b=q('.sheet-body');setList(Array.from({length:10},(_,i)=>'host.volume:'+(i===3?0:40)));b.scrollTop=60;return b.scrollTop===60}"); await p.wait_for_timeout(300)
        x, y, *_ = await middle('.step-item:nth-child(4) .step-grip'); _, end, *_ = await middle('.step-item:nth-child(6) .step-grip')
        await touch('Start', (x, y))
        for i in range(1, 5): await touch('Move', (x, y + (end - y) * i / 4))
        assert await p.evaluate("q('.sheet-body').scrollTop") == 60, '손잡이를 끄는 손이 목록을 밀었다'
        await touch('End'); assert await p.evaluate("ids().split('|').indexOf('host.volume:0')") == 5
        # 손잡이를 목록 끝으로 가져가면 목록이 끝까지 흐르고, 끄는 줄은 손가락 밑에 남는다. 다른 손으로 밀어도 그렇다.
        fill = "()=>{const b=q('.sheet-body');setList(Array.from({length:10},(_,i)=>'host.volume:'+(i===1?0:40)));b.scrollTop=0;return [b.getBoundingClientRect().bottom-8,b.scrollHeight-b.clientHeight]}"
        seat = lambda: p.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(q('.sheet-body').scrollTop))))")
        edge, far = await p.evaluate(fill); assert far > 200, far; await p.wait_for_timeout(300); x, y, *_ = await middle('.step-item:nth-child(2) .step-grip')
        thumb = (*(await middle('.step-item:nth-child(3) .step-edit'))[:2], 14, 1); await touch('Start', (x, y, 14, 0)); await touch('Start', (x, y, 14, 0), thumb)
        for i in range(1, 6): await touch('Move', (x, y, 14, 0), (thumb[0], thumb[1] - 12 * i, 14, 1)); await p.wait_for_timeout(8)
        assert await seat() > 40 and not await p.evaluate("q('.step-drag,.step-drop')||q('.step-item:nth-child(2)').style.getPropertyValue('--shift-step')"), '손잡이에 얹힌 손이 줄을 옮겼다'; await p.wait_for_timeout(120); await touch('End', (thumb[0], thumb[1] - 60, 14, 1))
        # 손가락 밑에는 이제 다른 줄이 있다. 그대로 끌어도 닿았던 줄이 딸려 오지 않는다.
        n = await p.evaluate("sent('edit.steps').length")
        for d in (20, 60, 90): await touch('Move', (x, y + d, 14, 0)); await p.wait_for_timeout(8)
        assert not await p.evaluate("q('.step-drag,.step-drop')"), '흘러간 줄이 집혔다'; await touch('End'); assert await p.evaluate("sent('edit.steps').length") == n, '흘러간 줄을 옮겼다'
        # 집은 다음에는 다른 손으로 밀어도 줄이 손가락 밑에 남는다.
        await p.evaluate(fill); await p.wait_for_timeout(300); await touch('Start', (x, y, 14, 0)); hold = (x, y + 20, 14, 0); await touch('Move', hold); await touch('Start', hold, thumb)
        for i in range(1, 6): await touch('Move', hold, (thumb[0], thumb[1] - 12 * i, 14, 1)); await p.wait_for_timeout(8)
        assert await seat() > 40; at = (await middle('.step-item:nth-child(2) .step-grip'))[1]; assert abs(at - y - 20) < 2, ('다른 손이 민 목록이 끄는 줄을 데려갔다', at, y + 20)
        await p.wait_for_timeout(120); await touch('End', (thumb[0], thumb[1] - 60, 14, 1)); await touch('Move', (x, edge, 14, 0)); now = 0
        for _ in range(60):
            now = await seat(); at = (await middle('.step-item:nth-child(2) .step-grip'))[1]; assert abs(at - edge) < 2, ('흐르는 목록이 끄는 줄을 데려갔다', at, edge)
            if now > far - 1: break
            await p.wait_for_timeout(50)
        assert now > far - 1, ('끄는 줄로 목록의 끝까지 갈 수 없다', now, far); await p.wait_for_timeout(150); assert await seat() < far + 1, '목록이 끝을 지나 흐른다'
        await touch('End'); assert await p.evaluate("ids().split('|').indexOf('host.volume:0')") == 9
        # 테두리를 조금 지나서 떼어도 놓일 자리가 보이는 동안에는 거기 놓인다. 더 나가면 놓일 자리도 사라지고 줄은 제자리다.
        low, side = await p.evaluate("(()=>{const b=q('.sheet-body').getBoundingClientRect();return [b.bottom,b.left]})()")
        for spots, lands in ((((x, low + 30),), 9), (((side - 30, None),), 3), (((side - 30, None), (side - 60, None)), None), (((x, low + 30), (x, low + 52)), None)):
            await p.evaluate(fill); await p.wait_for_timeout(300); (x, y, *_), (_, there, *_) = await middle('.step-item:nth-child(2) .step-grip'), await middle('.step-item:nth-child(4) .step-grip'); n = await p.evaluate("sent('edit.steps').length")
            await touch('Start', (x, y)); await touch('Move', (x, y + 20))
            for sx, sy in spots:
                await touch('Move', (sx, sy or there))
                for _ in range(60):
                    if not sy or await seat() > far - 1: break
                    await p.wait_for_timeout(50)
            await seat(); mark = await p.evaluate("(()=>{const m=q('.step-drop');return m?+m.dataset.index:null})()"); assert mark == lands, ('놓일 자리', spots, mark, lands)
            await touch('End'); assert await p.evaluate("sent('edit.steps').length") == n + (lands is not None), spots
            if lands is not None: assert await p.evaluate("ids().split('|').indexOf('host.volume:0')") == lands, spots
        # 손가락이 끄는 줄을 마우스의 누름이 놓치게 하지 않는다.
        await p.evaluate(fill); await p.wait_for_timeout(300); (x, y, *_), (mx, my, *_), (_, end, *_) = await middle('.step-item:nth-child(2) .step-grip'), await middle('.step-item:nth-child(5) .step-grip'), await middle('.step-item:nth-child(4) .step-grip')
        n = await p.evaluate("sent('edit.steps').length"); await touch('Start', (x, y)); await touch('Move', (x, y + 20)); await p.mouse.move(mx, my); await p.mouse.down(); await p.mouse.move(mx, my + 30); await p.mouse.up()
        assert await p.evaluate("q('.step-drag')?.dataset.index==='1'&&qa('.step-drag').length===1"), '마우스가 손가락의 줄을 빼앗았다'
        await touch('Move', (x, end)); await touch('End'); assert await p.evaluate("sent('edit.steps').length") == n + 1 and await p.evaluate("ids().split('|').indexOf('host.volume:0')") == 3
        # 끄는 동안 목록이 새로 그려지면 흐르던 것도 그친다. 막 나타난 줄은 바로 집히지 않는다.
        await p.evaluate("setList(['host.volume:0'])"); await p.wait_for_timeout(300)
        edge, far = await p.evaluate(fill); x, y, *_ = await middle('.step-item:nth-child(2) .step-grip')
        await touch('Start', (x, y)); await touch('Move', (x, y + 20)); await touch('Move', (x, y + 60)); assert not await p.evaluate("q('.step-drag')"), '막 나타난 줄이 집혔다'; await touch('End')
        await p.wait_for_timeout(300); x, y, *_ = await middle('.step-item:nth-child(2) .step-grip')
        await touch('Start', (x, y)); await touch('Move', (x, y + 20)); await touch('Move', (x, edge)); await p.wait_for_timeout(120); assert await seat() > 0
        await p.evaluate("setList(Array(10).fill('host.volume:40'))"); there = await seat(); await p.wait_for_timeout(150); assert await seat() == there, '사라진 줄이 목록을 흐르게 한다'; await touch('End')
        # 짧은 목록에서 줄을 옮긴 다음 목록이 길어졌다. 옮기던 때의 끝이 남아 있지 않다.
        await p.evaluate("setList(['host.volume:0','host.volume:40'])"); await p.wait_for_timeout(300); (x, y, *_), (_, end, *_) = await middle('.step-grip'), await middle('.step-item:last-child .step-grip')
        await touch('Start', (x, y)); await touch('Move', (x, (y + end) / 2)); await touch('Move', (x, end)); await touch('End'); assert await p.evaluate("ids()==='host.volume:40|host.volume:0'")
        await p.evaluate(fill); await p.wait_for_timeout(300); x, y, *_ = await middle('.step-item:nth-child(3) .step-edit'); await touch('Start', (x, y, 14))
        for i in range(1, 7): await touch('Move', (x, y - 20 * i, 14)); await p.wait_for_timeout(8)
        assert abs(await seat() - 112) < 1.5, ('짧던 때의 끝이 남았다', await seat()); await p.wait_for_timeout(80); await touch('End')
        # 끌던 손가락이 손바닥으로 자라면 줄을 도로 놓는다.
        await p.evaluate("q('.sheet-body').scrollTop=0"); await p.wait_for_timeout(200); x, y, *_ = await middle('.sheet-header')
        for _ in range(3): await touch('Start', (x - 60, y, 20)); await touch('End')      # 이 기기의 손가락 크기를 배운다
        n = await p.evaluate("sent('edit.steps').length"); (x, y, *_), (_, end, *_) = await middle('.step-item:nth-child(2) .step-grip'), await middle('.step-item:nth-child(4) .step-grip')
        await touch('Start', (x, y, 20)); await touch('Move', (x, y + 20, 20)); await touch('Move', (x, end - 4, 20)); await seat(); assert await p.evaluate("!!q('.step-drag')")
        await touch('Move', (x, end, 80)); await seat(); assert not await p.evaluate("q('.step-drag,.step-drop')"), '손바닥이 줄을 끌고 있다'; await touch('End'); assert await p.evaluate("sent('edit.steps').length") == n, '손바닥이 줄을 옮겼다'
        await p.evaluate("setList(Array(10).fill('host.volume:40'))")
        await p.locator('.step-edit').first.click()
        await p.locator('[data-value="host.volume:0"]').click()
        assert await p.evaluate("ids().startsWith('host.volume:0|host.volume:40') && sent('edit.steps').at(-1).steps.length===10")
        await p.evaluate("setList(['host.volume:0'])")
        await p.locator('.style-steps').click()
        await p.locator('.sequence-options .line button').first.click()
        assert not await p.locator('.edit-apply').is_visible()
        await p.keyboard.press('Escape')
        assert await p.locator('.sheet-header .edit-apply').is_visible()
        await p.locator('.sequence-options input').fill('수정 중')
        await p.evaluate("patch({edit:editState,deck:editDeck})")
        await p.locator('.sheet-header .edit-apply').click()
        assert await p.evaluate("sent('edit.style').at(-1).label==='수정 중' && !sent('edit.gesture').length")
        assert not await p.locator('.edit-apply').is_visible()
        # 기호 고르기의 '이전'을 두드린 손은 그 앞의 판까지 나가지 않는다. 같은 자리에 이름이 같은 다른 '이전'이 온다.
        await p.evaluate("setList(['host.volume:0'])"); await p.locator('.style-steps').click(); await p.locator('.sequence-options .line button').first.click(); await p.wait_for_timeout(300)
        x, y, *_ = await middle('.sequence-options .previous'); inside = "[!!q('.sequence-options .previous'),!!q('.sequence-options input'),!!q('.step-list')].join()"; back = "([x,y])=>!!document.elementFromPoint(x,y).closest('.previous')"
        for _ in range(3): await touch('Start', (x, y, 14)); await p.wait_for_timeout(20); await touch('End'); assert await p.evaluate(back, [x, y]) and await p.evaluate(inside) == 'true,true,false', ('이전을 두드린 손이 두 단계를 나갔다', await p.evaluate(inside)); await p.wait_for_timeout(50)
        await p.wait_for_timeout(300); await touch('Start', (x, y, 14)); await p.wait_for_timeout(20); await touch('End'); assert await p.evaluate(inside) == 'false,false,true', await p.evaluate(inside)
        # 직접 고른 기호는 연속 동작이 본래 쓰는 것이라도 기본 기호로 되돌릴 수 있다.
        plain = p.get_by_role('button',name='기본 기호',exact=True)
        for own in ('star', 'sequence'):
            await p.evaluate("own=>setList(['host.volume:0'],{icon:own,own:{icon:own}})", own)
            await p.locator('.style-steps').click()
            await p.locator('.sequence-options .line button').first.click()
            assert await plain.get_attribute('aria-pressed') == 'false'
            await plain.click()
            await p.locator('.sheet-header .edit-apply').click()
            assert await p.evaluate("sent('edit.style').at(-1).icon==='' && !('label' in sent('edit.style').at(-1))")
        await p.locator('.step-edit').first.click()
        await p.locator('.step-tools .danger').click()
        assert await p.evaluate("ids()==='' && !sent('edit.assign').length")
        await p.evaluate("""()=>{Object.assign(editDeck.slots[10],{actionId:null,steps:null,state:'empty',icon:'',label:{ko:'',en:''}});patch({deck:editDeck})}""")
        assert await p.evaluate("shown()==='11' && original[10].matches('.vacant.selected')")
        await p.close()
        print('연속 동작 회귀 · 누름과 중단, 남은 시간, 고정 격자, 단계 전용 목록, 터치와 키보드로 편집, 목록 끝으로 끌기, 열 단계 한도 통과')

    async def import_preview():
        p = await fresh()
        await p.emulate_media(reduced_motion='reduce')
        await p.evaluate("""data=>{
          window.file=data;
          window.choose=()=>qa('.import-option').map(b=>b.ariaChecked==='true');
          window.answer=()=>sent('import.apply').at(-1);
          patch({incoming:file});
        }""",mock['preview'])
        assert await p.evaluate("""()=>q('.sheet').ariaModal==='true' && choose().join()==='false,true,true,true' &&
          qa('.import-layout').length===3 && qa('.import-keys li:not(.import-rest)').length===20 &&
          qa('.import-rest').every((v,i)=>v.innerText.includes([1,5][i])) && q('.import-replace') && q('.import-add') &&
          q('.import-shortcuts').innerText.includes('Ctrl+Shift+Y') && q('.import-summary').innerText.includes('Affinity') &&
          q('.import-summary').innerText.includes('이미 같습니다') && q('.import-settings').innerText.includes('115%')""")
        await clean(p)
        await p.locator('.import-option').nth(0).press('Space')
        await p.locator('.import-option').nth(1).tap()
        await p.locator('.import-settings .import-option').tap()
        await p.evaluate("patch({incoming:{...file,layouts:[file.layouts[1],file.layouts[0]]}})")
        assert await p.evaluate("choose().join()==='false,true,false' && !sent('import.apply').length")
        await p.locator('.import-apply').tap()
        assert await p.evaluate("answer().layouts.join()===file.layouts[0].id && !answer().prefs && !sent('import.cancel').length")
        await p.evaluate("patch({incoming:null,notice:{id:'undo',action:{id:'u',label:{ko:'되돌리기',en:'Undo'}},tone:'info',text:{ko:'가져옴',en:'Imported'},ttlMs:0}})")
        await p.locator('.notice .solid').tap()
        assert await p.evaluate("sent('notice.action').at(-1).id==='u' && q('.sheet').hidden")
        await p.evaluate("patch({incoming:file,notice:null})")
        assert await p.evaluate("choose().join()==='false,true,true,true'")
        await p.evaluate("qa('.import-option').filter(b=>b.ariaChecked==='true').forEach(b=>b.click())")
        assert await p.locator('.import-apply').is_disabled()
        await p.locator('.import-settings .import-option').click()
        await p.locator('.import-apply').click()
        assert await p.evaluate("answer().prefs && !answer().layouts.length")
        await p.evaluate("patch({incoming:null})")
        # 판 곁을 짚은 손과 얹었다 뗀 손은 고르던 것을 닫지 않는다. 다른 판과 같다.
        await p.evaluate("patch({incoming:file})")
        touch, _ = await fingers(p)
        for x, y in ((1100,400), (1022,508), (700,30), (20,790)):
            for radius, rest in ((14, 60), (50, 600)):
                await touch('Start', (x, y, radius)); await p.wait_for_timeout(rest); await touch('End')
            await p.mouse.click(x, y)
        await p.wait_for_timeout(60)
        assert await p.evaluate("!sent('import.cancel').length && !q('.sheet').hidden && !sent('volume').length && !sent('capture').length && !sent('mute').length"), '판 곁에 닿은 손이 일했다'
        for i,how in enumerate(['back','close']):
            await p.evaluate("""kind=>{
              const empty={layouts:[],prefs:{},left:[],same:0};
              patch({incoming:kind===0?{...empty,same:3}:{...empty,left:file.left}});
            }""",i)
            assert await p.locator('.sheet button:visible').count()==1
            assert ('3개' if i==0 else 'Affinity') in await p.locator('.sheet-body').inner_text()
            if how=='back':
                await p.keyboard.press('Escape')
            else:
                await p.locator('.sheet-header .tool').tap()
            assert await p.evaluate("sent('import.cancel').length") == i+1
            await p.evaluate("patch({incoming:null})")
        assert await p.evaluate("sent('import.apply').length===2 && !sent('volume').length")
        await p.close()
        print('가져오기 회귀 · 덮어쓰기 선택, 키와 설정 미리보기, 재연결, 선택한 배열과 설정만 넣기, 두 가지 취소와 되돌리기, 판 곁에 얹힌 손 통과')

    wanted = [w for w in os.environ.get('ONLY', '').split(',') if w]

    part, parts = map(int, os.environ.get('PART', '1/1').split('/'))
    turn, broken, checked = itertools.count(), [], []
    # 각 묶음이 새 탭을 연다. 수십 개를 한꺼번에 열면 짧은 터치가 긴 누름이 된다.
    slots = asyncio.Semaphore(4)

    async def attempt(group):
        try:
            async with slots:
                await group()
                checked.append(group.__name__)
        except Exception:
            broken.append(group.__name__)
            print(f'실패 · {group.__name__}\n{traceback.format_exc()}')

    async def run(*groups):
        mine = [g for g in groups if next(turn) % parts == part - 1]
        await asyncio.gather(*(attempt(g) for g in mine if not wanted or any(w in g.__name__ for w in wanted)))

    async def contract():
        await contract_updates(fresh, audit, proofs)

    await run(drawer, results, edit, input_focus, rail, try_layouts, deck_shapes, lock_dashboard, app_audio, desktop, home_deck, agent_limits)
    await run(host_actions, first_pairing, web_form, export_preview, app_search, shortcuts, scanning, early_scan, theme_choices)
    await run(enrollment, switches, keyboard_height, explored, long_labels)
    await run(match_feedback, sheet_controls, volume_input, slide_positions, follows, host_follows)
    await run(tool_switching, touch_focus, steady_touch, lists, flips, doubled, appearing, shifted, uncovered, kept, fields, hands, pens, reach, gaps, press_rules, palms, resting, lingering, scrolls, outside_focus, called_sheets, away, approval_focus, expiry)
    await run(catalog, header_modes, direction, port_marks, sheet_motion, first_frame, live_tiles)
    await run(sequences, import_preview, edit_columns, live_choices, message_space, firewall, work_rows)
    await run(contract)
    # 하나가 어긋나도 나머지를 마저 본 뒤에 함께 알린다.
    assert not broken, '어긋난 묶음: ' + ', '.join(broken)
    assert checked, '조건에 맞는 회귀 시험이 없습니다.'
    print(f'회귀 {len(checked)}묶음 통과')


if __name__ == '__main__':
    from verify import main
    asyncio.run(main('regression'))
