"""배치가 바뀔 때의 터치와 실수 방지."""
import asyncio
import difflib
import time

from .common import BRIDGE, UI, close_drawer, fingers, open_drawer, soon


async def follows(ctx):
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
        old, new = await asyncio.gather(ctx.fresh(news=start), ctx.fresh(news=(*start, news[-1])))
        await asyncio.gather(picture(old, tool), picture(new, tool))
        for change in news: await old.evaluate("news=>patch(eval(news)(s))", change)
        a, b = await settled(old), await settled(new)
        assert a == b, name + '\n' + '\n'.join(list(difflib.unified_diff(b, a, '처음부터 그린 화면', '고쳐 그려 온 화면', lineterm='', n=1))[:24])
        before = await ctx.fresh(news=start); await picture(before, tool); assert await settled(before) != b, name + ': 달라진 것이 없다'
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


async def host_follows(ctx):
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
        old, new = await asyncio.gather(ctx.fresh(True), ctx.fresh(True)); seen = set()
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


async def flips(ctx):
    # 켜고 끄는 단추는 누를 때마다 할 일이 뒤집힌다. 지나간 뜻으로 누른 것과 놀라서 한 번 더 두드린 것은 실행하지 않는다.
    # 화면이 다시 그려져 막 나타난 단추도 그렇다. 앞의 화면에서부터 두드리던 손이 마이크를 도로 켜지 않는다.
    p = await ctx.browser.new_page(has_touch=True, viewport=dict(width=1280, height=800))
    await p.add_init_script(BRIDGE); await p.goto(ctx.base + '/deck/index.html')
    touch, _ = await fingers(p)
    await p.emulate_media(reduced_motion='reduce')
    x, y, drawn = await p.evaluate("s=>{patch(s);q('.drawer-toggle').click();const r=q('button.mic').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2,(performance.timeOrigin+performance.now())/1000]}", ctx.mock['s'])
    for times, late in ((0, .1), (1, .4)):        # 첫 그림이 오래 걸리는 바쁜 PC에서도 같은 때에 닿도록 때를 적어 보낸다
        await p.wait_for_timeout(max(0, (drawn + late - time.time()) * 1000)); await touch('Start', (x, y), at=drawn + late); await touch('End', at=drawn + late + .02)
        assert await p.evaluate("sent('mic').length") == times, ('막 나타난 마이크', times)
    await p.close()
    p = await ctx.fresh()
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


async def doubled(ctx):
    # 두 번 두드리는 손은 흔하다. 첫 누름이 화면을 바꿔 놓았으면 둘째부터는 그 자리에 온 것을 누르지 않는다. 그대로 남아 있는 단추는 거듭 누른 것이다.
    p = await ctx.fresh(); touch, middle = await fingers(p)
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
    for label, name, gaps in (('저장', 'edit.commit', (20, 60)), ('변경 사항 취소', 'edit.discard', (120, 200))):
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
    await p.evaluate("patch({prefs:{...s.prefs,railView:'auto'}})"); await settings(); await p.evaluate("q('.sheet-body').scrollTop=0"); await p.wait_for_timeout(200)
    a, b, y = await p.evaluate("(()=>{const [a,b]=['성능','소리'].map(t=>qa('.sheet-body button').find(b=>b.textContent===t).getBoundingClientRect());return [a.right-6,b.left+6,a.top+a.height/2]})()"); n = await count('pref')
    await p.evaluate("window.old=qa('.sheet-body button').find(b=>b.textContent==='소리')"); await tap(a, y); await p.evaluate("patch({prefs:{...s.prefs,railView:'performance'}})"); assert await p.evaluate("!old.isConnected"); await tap(b, y)
    assert await p.evaluate("n=>sent('pref').slice(n).map(e=>e.value).join()", n) == 'performance,tools', '다시 그린 목록에서 바로잡은 손'
    # 첫 누름이 곁의 단추까지 뒤집었으면 그 단추도 앞의 그 단추가 아니다.
    await p.evaluate("patch({prefs:{...s.prefs,railView:'tools'}})"); await p.wait_for_timeout(300); n = await count('pref'); begin = time.time(); await tap(a, y); await p.evaluate("patch({prefs:{...s.prefs,railView:'performance'}})"); await tap(b, y)
    assert await p.evaluate("n=>sent('pref').slice(n).map(e=>e.value).join()", n) == 'performance' or time.time() - begin > .28, '첫 누름이 뒤집은 곁의 단추'; await p.wait_for_timeout(300)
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
    second_end = await tap(x, y, begin=end + .07)
    assert await count('home') == 1, '두 번 두드린 홈이 도로 닫혔다'
    # 둘째 접촉은 가상 시각을 썼다. 빠른 PC에서는 그 시각이 실제 시계보다 앞설 수 있다.
    await p.wait_for_timeout(300)
    await tap(x, y, begin=max(time.time(), second_end + .300))
    assert await count('home') == 2, '연타가 끝난 다음의 홈'
    await p.evaluate("patch({deck:s.deck})")
    await p.wait_for_timeout(300)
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
    p = await ctx.fresh(); touch, middle = await fingers(p); await p.locator('.tools .library').tap(); await p.wait_for_timeout(350)
    spots = await p.evaluate("""()=>[...q('.sheet').querySelectorAll('button:not(:disabled)')].map(b=>{const r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2,b.textContent]}).filter(([x,y])=>document.elementFromPoint(x,y)?.closest('.sheet'))""")
    await p.keyboard.press('Escape'); await p.wait_for_timeout(300)
    spots = await p.evaluate("""spots=>spots.map(s=>{const cap=document.elementFromPoint(s[0],s[1])?.closest('.cap'),r=cap?.getBoundingClientRect();
          return r&&s[0]>r.left+8&&s[0]<r.right-8&&s[1]>r.top+8&&s[1]<r.bottom-8?[...s,+cap.dataset.cell]:0}).filter(Boolean)""", spots); assert len(spots) > 4, spots
    for x, y, label, cell in (spots[0], spots[len(spots) // 2], spots[-1]):
        await p.evaluate("c=>patch({deck:{...s.deck,slots:s.deck.slots.map(v=>v.cell===c?{...v,actionId:'deck.add',token:'add',meaning:'add',state:'ready',reason:null,gesture:'tap',hold:null,double:null}:v)}})", cell)
        await p.wait_for_timeout(350); await p.evaluate("events.length=0"); await tap(x, y, 3)
        assert await page() == 'library' and await p.evaluate("events.length>0&&events.every(e=>e.t==='feel')&&!q('.sheet .confirming')&&!q('.sheet [aria-expanded=true]')&&q('.sheet .segments button').ariaPressed==='true'"), ('판을 연 키를 두드린 손', label, cell, await p.evaluate('JSON.stringify(events)'))
        await p.wait_for_timeout(300); await p.keyboard.press('Escape'); await p.evaluate("patch({deck:s.deck})"); await p.wait_for_timeout(300)
    await p.close()
    print('두 번 두드린 손 회귀 · 닫기 밑의 키와 칸, 다른 자리의 다른 손, 저장과 변경 취소 밑의 캡처, 묻는 줄, 스위치, 도구와 홈, 바로잡은 옆 단추, 거듭 누르는 쪽 점과 되돌리기, 작은 창의 칸, 판을 여는 키 통과')


async def appearing(ctx):
    # 스스로 나타났거나 바뀐 것은 사람이 알아볼 수 없는 0.28초 동안 받지 않는다. 손가락, 마우스, 화면 읽기 프로그램이 모두 그렇다.
    p = await ctx.fresh(); touch, middle = await fingers(p)
    count = lambda name: p.evaluate("t=>sent(t).length", name)
    async def late(change, target, name, page=p, mine=True):
        """change를 보내자마자 target을 누른 것은 버리고, 알아볼 만큼 지난 것은 받는다."""
        n, m = await page.evaluate("([change,target,name])=>{(0,eval)('()=>{'+change+'}')();const at=(0,eval)(target);if(!at)throw Error('없음 '+target);const n=sent(name).length;reader(at);return [n,sent(name).length]}", [change, target, name])
        assert n == m, ('막 나타난 것을 눌렀다', change, target)
        await page.wait_for_timeout(300)
        if mine: assert await page.evaluate("([target,name])=>{reader((0,eval)(target));return sent(name).length}", [target, name]) == n + 1, ('알아본 다음의 누름', change, target)
    button = lambda text, box='body': "[...document.querySelectorAll(%r+' button')].find(b=>(b.ariaLabel||b.textContent).includes(%r))" % (box, text)
    # 엔진이 부른 판, 그 판이 스스로 닫힌 다음의 키와 (작은 창에서는 판이 덮었던) 조작부
    await p.evaluate("data=>{window.file=data}", ctx.mock['preview'])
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
    # 맨 앞의 두 줄은 그대로 두고 그 아래의 등록 앱 두 개만 차례를 바꾼다.
    await p.evaluate("""()=>{
          const {apps,foreground}=s.library, others=apps.filter(a=>a.ref!==foreground && a.state==='active').slice(0,3);
          window.list={...s.library,apps:[apps.find(a=>a.ref===foreground),...others.map(a=>({...a,running:true}))]};
          patch({library:list});
        }""")
    await p.wait_for_timeout(300)
    turned = "i=>{const [fg,first,a,b]=list.apps;patch({library:{...list,apps:[fg,first,b,a]}});const more=qa('.sheet-body [aria-expanded]')[i];reader(more);return more.ariaExpanded}"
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
    host = await ctx.fresh(True); await host.evaluate("patch({meta:{...s.meta,window:'overlay'},confirm:null,recorder:null,pairing:{...s.pairing,step:'idle'}})"); await host.wait_for_timeout(300)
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


async def shifted(ctx):
    # 작은 창에서는 머리띠의 줄 수에 따라 키 자리가 통째로 오르내린다. 칸의 크기도, 흐른 거리도 그대로여서 그런 소식은 따로 오지 않는다.
    p = await ctx.fresh(); touch, middle = await fingers(p); await p.set_viewport_size(dict(width=500, height=760)); await p.wait_for_timeout(350)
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


async def uncovered(ctx):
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
    p = await ctx.fresh(); touch, middle = await fingers(p)
    await p.evaluate("data=>{window.file=data}", ctx.mock['preview'])

    # 첫 그림. 덱이 사용자가 넘긴 것으로 적혀 와도 이 화면에서는 방금 나타났다.
    await p.reload()
    first = await p.evaluate("""data=>{window.s=data.s;window.file=data.preview;window.actions=data.actions;patch({...s,deck:{...s.deck,cause:'asked'}});
          const key=q('[data-cell="1"]');reader(key);reader(q('.tools .library'));reader(q('button.capture'));return [events.filter(e=>/press|capture/.test(e.t)).length,q('.sheet').hidden,key.dataset.phase]}""", {k: ctx.mock[k] for k in ('s', 'preview', 'actions')})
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
    moved = next((i for i,d in enumerate(places) if d >= 12), None)
    assert places[0] == 0 and moved is not None and min(places[moved:]) >= 12, ('밀려난 줄', places)
    await p.wait_for_timeout(300)
    await rush(p, longer, more % 0, more % 0 + '.ariaExpanded', fresh=False); await p.evaluate("reader(%s)" % (more % 0))
    await p.evaluate("patch({library:s.library})"); await p.wait_for_timeout(300)
    await rush(p, longer, more % moved, more % moved + '.ariaExpanded')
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
    host = await ctx.fresh(True)
    compare = "patch({meta:{...s.meta,window:'overlay'},confirm:null,recorder:null,pairing:{...s.pairing,step:'compare',tablet:'%s',code:'%s',matched:false}})"
    yes = "[...document.querySelectorAll('.overlay button')].find(b=>b.matches('.primary,.solid'))"
    await host.evaluate(compare % ('거실', '111111')); await host.wait_for_timeout(300)
    await rush(host, compare % ('거실', '111111'), yes, count('pair.match'), fresh=False)
    await rush(host, compare % ('안방', '222222'), yes, count('pair.match'))
    await host.close()
    print('드러난 자리 회귀 · 첫 그림, 스스로 닫힌 판의 자리와 옮겨 간 알림, 작은 창의 도구와 닫기, 저절로 걷힌 안내와 그 자리의 머리띠, 사라진 단추의 곁, 다른 컴퓨터의 조작부와 음량, 밀려난 줄, 기록을 마친 칸, 창의 크기, 다음 태블릿의 번호 통과')


async def kept(ctx):
    # 단추를 누르고 있는 동안 온 새 목록은 떼어 일을 다 한 다음에 그린다. 그때 밀려난 줄은 막 나타난 것이다. 얹혀 있는 손은 기다리지 않는다.
    p = await ctx.fresh(); touch, _ = await fingers(p); await p.locator('.tools .library').tap(); await p.wait_for_timeout(350)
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


async def fields(ctx):
    # 글 상자와 고르는 상자. 브라우저는 다른 손이 화면에 얹혀 있으면 누름을 만들지 않고, 손바닥이 스쳐도 자판을 연다.
    p = await ctx.fresh(); touch, middle = await fingers(p)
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
