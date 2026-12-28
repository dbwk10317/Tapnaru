"""터치 영역의 크기와 간격."""
import asyncio
import itertools
import time

from .common import close_drawer, fingers, open_drawer


async def gaps(ctx):
    # 어느 단추를 눌렀는지는 닿는 순간에 정해진다. 브라우저는 뗀 자리에서 그때의 화면으로 가까운 단추를 고르므로 옆 단추나 막 온 단추가 눌릴 수 있다.
    p = await ctx.fresh()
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
    await p.evaluate("""()=>{const [metrics,audio]=['성능','소리'].map(t=>qa('.sheet-body button').find(b=>b.textContent===t));
          window.pair={metrics:metrics.getBoundingClientRect(),audio:audio.getBoundingClientRect()}; q('.sheet-body').scrollTop=0}""")
    lr, dl, y = await p.evaluate("[pair.metrics.right,pair.audio.left,(pair.audio.top+pair.audio.bottom)/2]")
    assert 0 < dl - lr < 10
    async def roll(start, end):
        n = await count('pref')
        await touch('Start', (start, y)); await touch('Move', ((start + end) / 2, y)); await touch('Move', (end, y)); await touch('End')
        await p.wait_for_timeout(60)
        return await p.evaluate("n=>sent('pref').slice(n).map(e=>e.value)", n)
    assert await roll(dl + 2, lr - 1) == ['tools'], '옆 단추로 굴렀다'
    assert await roll(lr - 2, dl + 1) == ['performance'], '옆 단추로 굴렀다'
    assert await roll(dl - 2, dl - 2) == ['tools'] and await roll(lr + 2, lr + 2) == ['performance'], '목록의 틈'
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
    await p.evaluate("""()=>{const old=qa('.sheet-body button').find(b=>b.textContent==='소리'), fresh=old.cloneNode(true);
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
        p = await ctx.fresh(); touch, middle = await fingers(p); await p.set_viewport_size(dict(width=size[0], height=size[1])); await p.wait_for_timeout(350); await open_drawer(p)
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
    p = await ctx.fresh(); touch, middle = await fingers(p); await p.evaluate("window.addEventListener('pointerdown',e=>{window.target=e.target.className},true)")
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


async def reach(ctx):
    # 작은 창에서 넘치는 상자는 보이는 어디를 잡고 밀어도 따라온다. 잡을 수 없는 곳이 있으면 그 너머의 것에 손이 닿지 않는다. 차례를 바꾸는 손잡이만 제 할 일이 있다.
    async def sized(w, h):
        p = await ctx.fresh(); touch, _ = await fingers(p); await p.set_viewport_size(dict(width=w, height=h)); await p.wait_for_timeout(300); done = 0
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
