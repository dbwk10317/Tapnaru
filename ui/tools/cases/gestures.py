"""터치와 키보드 초점, 스크롤과 펜."""
import time

from .common import close_drawer, fingers, open_drawer


async def touch_focus(ctx):
    # 손가락은 단추에 초점을 주지 않는다. 안드로이드의 웹 엔진이 그때마다 문서를 훑어 수십 ms를 멈춘다.
    p = await ctx.fresh()
    await p.evaluate("""()=>{
          window.focused=[];
          document.addEventListener('focusin',e=>{ if(e.target.matches('button,input,select')) focused.push(e.target.className+' '+(e.target.textContent||e.target.ariaLabel)); });
          for(const type of ['mousedown','click']) document.addEventListener(type,e=>{ if(e.target.closest?.('.cap')) focused.push(type+' 키'); },true);
          window.origin=()=>q('.sheet').style.transformOrigin.split(' ').map(parseFloat);
        }""")
    await p.locator(f'[data-cell="{ctx.mock["roles"]["taps"][0]}"][data-phase=ready]').tap()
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
    for text in ('130%', '성능', '등록 해제'):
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
    await p.locator('.sheet').get_by_text('소리', exact=True).tap()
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
    for opener in ('동작 찾기', '아이콘'):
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


async def steady_touch(ctx):
    p = await ctx.fresh()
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


async def pens(ctx):
    # 펜은 손가락처럼 한 번에 하나만 실행한다. 옆 단추는 아무것도 누르지 않는다. 손가락, 마우스와 번갈아 써도 서로의 누름을 건드리지 않는다.
    p = await ctx.fresh(); touch, middle = await fingers(p); cdp = await p.context.new_cdp_session(p)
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


async def lists(ctx):
    # 위아래로 흐르는 목록에서도 누름은 화면이 판정한다. 브라우저는 앞의 손짓이 무엇인가를 민 것이면 0.2초쯤 뒤까지의 누름을 버린다.
    p = await ctx.fresh(); touch, middle = await fingers(p)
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
    cx, cy, *_ = await middle('.sheet:not([hidden]) .tool'); audio, metrics = await at('소리'), await at('성능')
    for wait in (20, 80, 160):
        n = len(await said())
        await swipe(cx, cy, -20, 120); await touch('End'); await p.wait_for_timeout(wait)
        await touch('Start', audio); await p.wait_for_timeout(30); await touch('End'); await p.wait_for_timeout(30)
        assert await said() == [*(await said())[:n], 'tools'], ('민 다음의 누름', wait)
    # 0.7초 머물러도, 옆으로 조금 굴러도 누름이다. 1.5초 넘게 얹혀 있던 손은 아니다. 눌린 모습은 밀려는 손이 아닌 것이 보인 다음에 나온다.
    n = len(await said()); await p.wait_for_timeout(120)
    await touch('Start', metrics); early = await held(); await p.wait_for_timeout(140); assert early == [] and await held() == ['성능'], '목록의 눌린 모습'
    await touch('Move', (metrics[0] + 9, metrics[1] + 3)); await p.wait_for_timeout(560); await touch('End')
    assert len(await said()) == n + 1 and await held() == []
    await touch('Start', metrics); await p.wait_for_timeout(1560); await touch('End'); assert len(await said()) == n + 1, '얹혀 있던 손'
    # 빨리 뗀 누름은 뗀 뒤에 잠깐 눌린 모습이 된다.
    await touch('Start', audio); await touch('End'); assert await held() == ['소리'] and len(await said()) == n + 2
    await p.wait_for_timeout(140); assert await held() == []
    # 세로로 민 손가락은 목록이 끝에 닿아 흐르지 않았어도, 단추 안에서 떼어도 누름이 아니다.
    tall = await p.evaluate("(()=>{const b=qa('.sheet-body button').map(b=>b.getBoundingClientRect()).find(r=>r.height>=48);return [b.x+b.width/2,b.y+b.height/2]})()")
    n = await p.evaluate('events.length')
    await touch('Start', (tall[0], tall[1] - 8)); await touch('Move', (tall[0], tall[1])); await touch('Move', (tall[0], tall[1] + 8)); await touch('End')
    assert await seat() == 0 and await p.evaluate('n=>events.slice(n).every(e=>e.t==="feel")', n), '끝에서 민 손'
    # 다른 손가락이 목록에 가만히 얹혀 있어도 듣는다.
    bare = await p.evaluate("(()=>{const b=q('.sheet-body').getBoundingClientRect();for(let y=b.bottom-30;y>b.top;y-=6)for(let x=b.left+30;x<b.right-30;x+=20)if([[0,0],[-20,0],[20,0],[0,-20],[0,20]].every(([i,j])=>!document.elementFromPoint(x+i,y+j)?.closest('button,input,select,label')))return [x,y]})()")
    n = len(await said()); finger = (*bare, 14, 0)
    await touch('Start', finger); await touch('Start', finger, (*metrics, 14, 1)); await p.wait_for_timeout(30); await touch('End', (*metrics, 14, 1)); await touch('End')
    assert (await said())[n:] == ['performance'], '두 손'
    # 구른 손끝에 목록이 조금 따라왔다. 흐른 것이 아니므로 뒤이은 누름도 듣는다. 때를 적어 보내 PC가 바빠도 0.05초 사이다. 손 하나는 얹혀 있다.
    await p.evaluate("addEventListener('scroll',e=>{window.rolled=(performance.timeOrigin+e.timeStamp)/1000},true)"); audio = await at('소리')
    n = len(await said()); await touch('Start', finger); await touch('Start', finger, (*audio, 14, 1)); await touch('Move', finger, (audio[0], audio[1] - 11, 14, 1)); assert 2 < await seat() < 5, await seat()
    soon = await p.evaluate('rolled') + .02; await touch('End', (audio[0], audio[1] - 11, 14, 1), at=soon); await touch('Start', finger, (metrics[0], metrics[1] - 3, 14, 1), at=soon + .03); await touch('End', (metrics[0], metrics[1] - 3, 14, 1), at=soon + .06); await touch('End')
    assert (await said())[n:] == ['tools', 'performance'], '구른 누름 다음의 누름'
    await p.evaluate("q('.sheet-body').scrollTop=0"); await p.wait_for_timeout(200)
    # 비스듬히 굴렀지만 목록은 따라오지 않았고 손가락은 아직 그 단추 위다.
    n = len(await said()); await touch('Start', (audio[0] - 9, audio[1] - 7)); await touch('Move', (audio[0] + 9, audio[1] + 7)); await touch('End')
    assert (await said())[n:] == ['tools'] and await seat() == 0, '비스듬히 구른 누름'
    # 화면이 바빠 닿았다는 소식이 늦게 왔다. 얹혀 있던 때는 적힌 시각으로 센다.
    await p.wait_for_timeout(1700); now = time.time(); await touch('Start', metrics, at=now - 1.6); await touch('End', at=now); assert len(await said()) == n + 1, '늦게 전해진 얹힌 손'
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
    n = len(await said()); audio = await at('소리')
    await p.evaluate("patch({prefs:{...s.prefs,haptics:!s.prefs.haptics}})"); await touch('Start', audio); await p.wait_for_timeout(20); await touch('End')
    assert (await said())[n:] == ['tools'] and await seat() == 60, '새로 그린 목록'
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
    audio = await at('소리'); await touch('Start', audio, at=last + .01); await touch('End', at=last + .04); assert await seat() == 60 and len(await said()) == n, '천천히 흐르던 목록을 멈춘 손'
    await p.wait_for_timeout(120); await touch('Start', audio); await touch('End'); assert len(await said()) == n + 1, '멈춘 다음의 누름'
    # 한 손가락이 목록을 미는 동안에도 머리띠의 단추가 듣고, 판은 그 단추에서 자라난다.
    hx, hy, *_ = await middle('.tools .history')
    await swipe(400, 300, 0, 120, ); await touch('Start', (400, 420, 14, 0), (hx, hy, 14, 1)); await p.wait_for_timeout(30); await touch('End', (hx, hy, 14, 1)); await touch('End')
    assert await p.evaluate("q('section.sheet').dataset.page") == 'history'
    await p.wait_for_timeout(400); await p.keyboard.press('Escape')
    assert not await p.evaluate("window.native?.length"), '브라우저의 click이 함께 왔다'
    await p.close()
    print('목록의 손가락 회귀 · 민 다음의 누름, 머문 누름과 구른 누름, 눌린 모습, 끝에서 밀기, 두 손, 새로 그린 목록, 흐르는 목록 멈추기, 미는 동안의 다른 단추 통과')


async def scrolls(ctx):
    # 넘치는 상자는 화면이 직접 민다(flow.ts). 다른 손이 어디에 얹혀 있어도 목록은 똑같이 따라온다.
    p = await ctx.fresh(); touch, middle = await fingers(p)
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
    p = await ctx.fresh(); touch, middle = await fingers(p)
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
    p = await ctx.fresh(); await p.evaluate("patch({edit:{...s.edit,active:true,actions}})"); await p.set_viewport_size(dict(width=390, height=700)); await p.wait_for_timeout(350)
    a, b = await p.locator('[data-cell="1"]').bounding_box(), await p.locator('[data-cell="3"]').bounding_box(); await p.mouse.move(a['x'] + 60, a['y'] + 60); await p.mouse.down()
    await p.mouse.move(b['x'] + 60, b['y'] + 60, steps=5); await p.mouse.up(); assert await p.evaluate("JSON.stringify(sent('edit.swap').map(e=>[e.a,e.b]))") == '[[1,3]]'
    # 움직였다는 소식 없이 다른 칸에서 떼었다고 온 단추는 아무것도 옮기지 않는다.
    raw = await p.context.new_cdp_session(p)
    for kind, at in (('mousePressed', a), ('mouseReleased', b)): await raw.send('Input.dispatchMouseEvent', dict(type=kind, x=at['x'] + 60, y=at['y'] + 60, button='left', clickCount=1))
    assert await p.evaluate("sent('edit.swap').length===1&&q('.sheet').hidden"), '집지 않은 칸이 옮겨졌다'
    await p.mouse.wheel(0, 200); await p.wait_for_timeout(200); assert await p.evaluate("q('.viewport').scrollTop") > 100
    await p.close()

    # 가려진 설정은 열리지 않는다. 다른 손이 공통 도구 안에 있어도 음량을 끌 수 있다. 조작부를 덮는 판이 오면 거기서 끝난다.
    p = await ctx.fresh(); touch, middle = await fingers(p)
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
    await p.evaluate("data=>patch({incoming:data})", ctx.mock['preview']); n = await count()
    assert await p.evaluate("!!q('.rail').closest('[inert]')&&!q('.fader.dragging')"); await pull(vx + 60); await touch('End'); assert await count() == n, '덮인 음량 막대가 움직였다'
    # 넓은 창에서는 막대가 흐르는 자리 안에 있지 않다. 비스듬히 끌어도 음량이다.
    await p.evaluate("patch({incoming:null})"); await p.wait_for_timeout(350); await open_drawer(p); await touch('Start', (vx, vy, 14))
    for d in ((6, 12), (24, 30), (40, 34)): await touch('Move', (vx + d[0], vy + d[1], 14)); await p.wait_for_timeout(12)
    await touch('End'); assert await count() > n, '넓은 창에서 비스듬히 끈 음량'
    await p.close()

    # 작은 창에서는 음량 막대도 흐르는 자리 안에 있다. 처음 간 쪽으로 가른다. 위아래로 밀면 자리가 따라오고 음량은 그대로다. 옆으로 밀면 음량만 바뀐다.
    p = await ctx.fresh(); touch, middle = await fingers(p); await p.set_viewport_size(dict(width=854, height=318)); await p.wait_for_timeout(350)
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


async def explored(ctx):
    # 화면 읽기 프로그램은 누를 수 없는 것에 초점이 있으면 그 한가운데를 손가락으로 대신 짚는다.
    # 그 접촉은 아무 일도 하지 않고 초점도 옮기지 않아야 한다. 사용자가 고른 것은 마우스의 누름으로 온다.
    p = await ctx.fresh()
    await p.evaluate("patch({meta:{...s.meta,product:'Deck A',explore:true}});q('.tools .settings').focus();events.length=0")
    roles=ctx.mock['roles']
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
