"""동시에 누르기, 오래 누르기와 손바닥 인식."""
import asyncio
import time

from .common import close_drawer, fingers, open_drawer, soon


async def press_rules(ctx):
    p = await ctx.fresh()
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
    p = await ctx.fresh(True)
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


async def palms(ctx):
    # 손가락은 지름 40px(약 7mm), 손바닥은 150px(약 28mm)로 댄다.
    FINGER, PALM = 20, 75
    p = await ctx.fresh()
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
        assert await count('press') == n + 1 and '여러 곳' in await toast(), (x, y, await toast())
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
    await p.locator('.sheet-body [role=group] button').first.scroll_into_view_if_needed()
    await p.wait_for_timeout(300)
    x, y, *_ = await middle('.sheet-body [role=group] button')
    for size, clicks in ((PALM, 0), (FINGER, 1)):
        await touch('Start', (x, y, size)); await p.wait_for_timeout(50); await touch('End'); await p.wait_for_timeout(120)
        assert await p.evaluate('clicks') == clicks, size
    await p.close()
    print('손바닥 회귀 · 크기, 자라난 접촉, 나뉘어 닿은 손, 스친 손가락, 단추·음량·쪽 넘기기·목록 통과')


async def resting(ctx):
    # 어디에 얹힌 손이든 조금 움직인 다음에도 다른 손가락의 키가 들어야 한다. 정말 흐르는 상자는 손으로 흘러야 한다.
    DRAWER = ('.metrics', '.metric-head strong', '.job-button', '.job-text strong', '.fader', '.output', '.mute', '.mic', '.mic-name strong', '.capture')
    PLACES = DRAWER + ('.drawer-toggle', '.app-header', '.app-context', '.app-id', '.tabs', '.pages button', '.ports', '.host-label', '.host:last-of-type .host-label', '.tools', '.notice .grow', None)
    async def held(width, height, scale, noticed):
        p = await ctx.fresh()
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
        assert not (found := await p.evaluate(ctx.audit)), (width, height, scale, found)
        await p.close()
    async def flowing():
        p = await ctx.fresh(); touch, middle = await fingers(p)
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


async def hands(ctx):
    # 손이 여럿일 때의 나머지 규칙
    p = await ctx.fresh(); touch, middle = await fingers(p)
    count = lambda name: p.evaluate("t=>sent(t).length", name)
    held = await p.evaluate('`[data-cell="${roles.held}"]`')
    await p.locator(held + '[data-phase=ready]').wait_for()
    await open_drawer(p)
    (hx, hy, *_), (mx, my, *_) = await middle(held), await middle('button.mic')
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
    p = await ctx.fresh(); touch, middle = await fingers(p); press = lambda: p.evaluate("sent('press').length"); board = lambda: p.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(q('.viewport').scrollTop))))")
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


async def lingering(ctx):
    # 목록을 밀던 손이 화면에 남은 채 판이 닫혀도 다른 손의 키, 음량, 단추, 쪽 넘기기가 그대로 듣고 손바닥은 가려진다.
    p = await ctx.fresh(); touch, middle = await fingers(p)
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
    assert await count('press') == n + 1 and '여러 곳' in await p.evaluate("q('.toast').textContent")
    await touch('End')
    # 떼었다는 소식을 놓친 손바닥이 있었어도 첫 손가락부터 길게 누를 수 있다.
    await p.evaluate("q('.top').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,pointerType:'touch',pointerId:900,width:150,height:150,clientX:600,clientY:20}))")
    await touch('Start', (*spots['hold'], 14, 0)); await p.wait_for_timeout(600); await touch('End')
    assert await count('press') == n + 2 and await p.evaluate("sent('press').at(-1).gesture") == 'hold', '없는 손바닥이 길게 누르기를 막는다'
    await p.close()

    # 가만히 얹힌 손이 먼저 잡고 있어도 나중에 닿은 손가락이 음량을 끌고, 쪽을 넘기고, 편집 중인 칸을 옮긴다.
    p = await ctx.fresh(); touch, middle = await fingers(p)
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
