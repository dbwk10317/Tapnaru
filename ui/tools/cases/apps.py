"""앱 목록, 독, 사용량, 검색과 바로 가기."""
import base64

from .common import accessibility_focus, close_drawer, fingers, open_drawer


async def home_deck(ctx):
    from PIL import Image
    from io import BytesIO
    import numpy as np
    # 네이티브 통로에서 의도와 무전송을 확인하고 체험판에서 그림과 실제 앱 전환을 확인한다.
    p = await ctx.fresh()
    button = p.locator('.home-button')
    assert await button.get_attribute('aria-label') == '기본 덱 열기'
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
    tab = await ctx.browser.browser_type.launch(channel='chrome', args=['--force-device-scale-factor=1.5', '--window-size=1302,898'])
    try:
        p = await ctx.fresh(real=tab); cdp = await p.context.new_cdp_session(p)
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
    p = await ctx.browser.new_page(has_touch=True,viewport=dict(width=1024,height=640))
    p.set_default_timeout(3500)
    p.set_default_navigation_timeout(15000)
    for lang in ('ko','en'):
        for scene in ('apps','home','files'):
            await p.goto(f'{ctx.base}/deck/index.html?scene={scene}&lang={lang}&scale=1.5')
            await p.evaluate('document.fonts.ready'); await p.wait_for_timeout(300)
            await ctx.clean(p, scene, lang)
            if scene == 'files':
                assert await p.locator('.home-button').is_enabled()
                continue
            tabs = p.locator('.tabs button')
            assert await tabs.count() == len(ctx.mock['homes'][scene]['modes'])
            for i in range(await tabs.count()-1, -1, -1):
                await tabs.nth(i).tap()
                assert await tabs.nth(i).get_attribute('aria-pressed') == 'true'
                await ctx.clean(p, scene, i, lang)
            program = p.locator('.program[data-phase=ready]').first
            await program.wait_for()
            assert await program.evaluate("el=>el.querySelector('.key-face img')?.naturalWidth>=96")
            await program.tap()
            await p.locator('.home-button[aria-pressed=false]').wait_for()
    await p.close()
    print('기본 덱 회귀 · 열기·복귀, 홈 위치, 편집·전환 잠금, 추가 키, 앱 그림과 실행, 파일 관리자, 150% 한영 모드 통과')


async def agent_bar(ctx):
    p = await ctx.fresh()
    bar = p.locator('.agent-bar')
    await p.evaluate("""() => {
        window.ai = pack => patch({deck: {...s.deck, app: {...s.deck.app, ref:'opaque-id', pack}}});
        window.originalAgents = structuredClone(s.agents);
        ai('orca');
    }""")
    await bar.wait_for()
    assert await bar.locator('strong').all_text_contents() == ['Claude', 'Codex', 'Gemini']
    assert await bar.locator('.agent-percent').all_text_contents() == ['36%', '62%', '84%']
    assert await bar.get_attribute('aria-description')
    await p.wait_for_timeout(320)
    await bar.tap()
    panel = p.locator('.sheet[data-page=agents]')
    assert await panel.is_visible() and 'Fable' in await panel.inner_text()
    # 사용량 값이 바뀌지 않아도 앱이 바뀌면 순서가, 연결 대상이 바뀌면 출처가 달라진다.
    await p.evaluate("patch({agents:originalAgents.map(a=>({...a,hostId:s.route.target}))})")
    first = panel.locator('.agent-heading h3').first
    assert await first.text_content() == 'Claude'
    await p.evaluate("ai('chatgpt')")
    assert await first.text_content() == 'Codex'
    await p.evaluate("patch({route:{...s.route,phase:'switching',target:null}})")
    assert '에서 확인' in await panel.inner_text()
    await p.evaluate("patch({route:s.route})")
    assert '에서 확인' not in await panel.inner_text() and await first.text_content() == 'Codex'
    await p.keyboard.press('Escape')
    assert await bar.evaluate('el => document.activeElement === el')
    await p.evaluate("ai('chatgpt')")
    assert await bar.locator('strong').all_text_contents() == ['Codex']
    await p.evaluate("patch({agents:originalAgents.map(a=>({...a,hostId:'other'}))})")
    assert await bar.locator('.agent-missing').is_visible() and '%' not in await bar.inner_text()
    await p.evaluate("patch({agents:originalAgents});ai('claude')")
    assert '5%' in await bar.inner_text()
    await p.evaluate("patch({agents:originalAgents.map(a=>({...a,ageMs:7200000}))})")
    assert '2시간 전' in await bar.inner_text()
    await p.evaluate("ai('antigravity')")
    assert await bar.locator('strong').all_text_contents() == ['Gemini']
    await p.evaluate("ai('orca')")
    await open_drawer(p)
    assert await bar.evaluate("e=>!!e.closest('[inert]')")
    await close_drawer(p)
    await p.evaluate("patch({prefs:{...s.prefs,lang:'en',textScale:1.5}})")
    for width, height in [(1280,800), (960,600), (800,1280), (360,780)]:
        await p.set_viewport_size(dict(width=width, height=height))
        await p.evaluate("document.fonts.ready")
        assert await bar.evaluate("""e => {
            const r=e.getBoundingClientRect();
            return r.bottom<=q('.keys').getBoundingClientRect().top && [...e.querySelectorAll('.agent-stat')].every(item =>
                item.scrollWidth <= item.clientWidth + 1 && item.getBoundingClientRect().height <= r.height);
        }"""), width
    await p.evaluate("patch({route:{...s.route,phase:'switching'}})")
    assert await bar.is_hidden()
    await p.evaluate("patch({route:s.route});ai('chrome')")
    assert await bar.is_hidden()
    assert await p.evaluate("!sent('press').length && !sent('app.focus').length")
    await p.close()
    print('AI 앱 사용량 · 앱과 컴퓨터 구별, 상세 보기, 지난 값, 큰 글씨와 전환 중 숨김 통과')


async def agent_limits(ctx):
    p = await ctx.fresh(clock=True)
    await p.evaluate("patch({deck:homes.home})")
    await p.clock.fast_forward(500)
    tiles = p.locator('.cap.agent')
    assert await tiles.count() == 3
    assert await tiles.evaluate_all("""tiles => tiles.map(e => e.querySelector('.agent-name').innerText).join('/')==='Claude/Codex/Gemini'
          && new Set(tiles.map(e => e.querySelector('.agent-gauge').getBoundingClientRect().y)).size===1
          && tiles[0].ariaLabel.startsWith('Claude, 36%, 5시간') && tiles[0].ariaLabel.includes('1주 5%')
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
          && q('.agent .old .agent-age').textContent==='2시간 전' && q('.agent .old .agent-other').textContent.includes('1주 4%')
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
    p = await ctx.fresh(); tiles, panel = p.locator('.cap.agent'), p.locator('.sheet[data-page=agents]')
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
        assert not (errors := await p.evaluate(ctx.audit)), (w,h,errors)
    await tiles.first.focus()
    await p.keyboard.press('Enter')
    assert await panel.is_visible() and 'Fable Weekly' in await panel.inner_text()
    assert not await p.evaluate("sent('press').length")
    await p.close()
    print('에이전트 회귀 · 3개 눈금, 한도·만료·지난 값·미확인, 모델별 상세, 전환·대기 중 열기, 무전송·초점과 영어 150% 통과')


async def catalog(ctx):
    # 앱 수십 개가 깔린 컴퓨터의 보관함. 전용 배열이 있는 앱이 먼저 오고, 묶음마다 켜진 앱이 위로 온다. 나머지 차례는 컴퓨터가 정한 그대로다.
    p = await ctx.fresh()
    await p.evaluate("""()=>{
          const app=(ref,state,support,running=false)=>({ref,name:'앱 '+ref,icon:null,state,running,support,linkState:support==='linked'?'setup':null,customKeys:0,modes:3,savedAt:null});
          window.apps=[app('a','available','template'),app('b','available','keys'),app('c','active','template'),app('d','available','template',true),app('e','available','linked',true),
            app('f','available','keys'),app('g','excluded','linked'),app('h','blocked','template'),app('i','active','linked',true),app('j','available','linked'),app('k','available','template')];
          window.groups=()=>{const out=[];for(const n of q('.app-catalog').children){if(n.matches('h3'))out.push([n.textContent]);else if(n.matches('.line'))out.at(-1).push(n.querySelector('strong').textContent.slice(2))}return out};
          patch({library:{...s.library,foreground:'f',apps}});
        }""")
    await p.locator('.tools .library').tap(); await p.wait_for_timeout(350)
    assert (got := await p.evaluate('groups()')) == [['현재 앱', 'f'], ['등록한 앱', 'i', 'c'], ['보관한 앱', 'g'], ['입력 차단', 'h'], ['전용 키 배치가 있는 앱', 'e', 'b', 'j'], ['다른 앱', 'd', 'a', 'k']], got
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
    for keep, title in (('template', '다른 앱'), ('keys', '전용 키 배치가 있는 앱')):
        await p.evaluate("keep=>patch({library:{...s.library,foreground:null,apps:apps.filter(a=>a.state==='available'&&a.support===keep)}})", keep)
        assert [g[0] for g in await p.evaluate('groups()')] == [title]
    await ctx.clean(p, '보관함의 묶음')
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
    tall = "q('.output-routes').firstElementChild.offsetHeight"; high = await p.evaluate(tall); await ctx.clean(p, '지금의 출력')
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


async def app_dock(ctx):
    p = await ctx.fresh()
    touch, middle = await fingers(p)
    await p.evaluate("""()=>{
          const apps=Array.from({length:16},(_,i)=>({ref:'windows:a'+i,name:'App '+i,icon:null}));
          window.docked={...s.library,dock:{apps,foreground:apps[0].ref,hostId:s.route.target}};
          window.bar=q('.app-dock'); window.buttons=()=>qa('.app-dock button');
          window.isInside=b=>{const a=b.getBoundingClientRect(),r=bar.getBoundingClientRect();return a.left>=r.left && a.right<=r.right};
          patch({prefs:{...s.prefs,dock:true},library:{...s.library,dock:null},
            setup:{...s.setup,pairing:{...s.setup.pairing,step:'done'}}});
        }""")
    # 등록 완료 뒤 앱 목록이 늦게 도착해도 마치기 단추가 손가락 밑에서 움직이면 안 된다.
    finish = p.locator('.paired .primary')
    await finish.wait_for()
    before = await finish.bounding_box()
    await p.evaluate("patch({library:docked})")
    assert await finish.bounding_box() == before
    assert await p.evaluate("bar.offsetHeight === 0")
    await p.evaluate("patch({setup:s.setup})")
    await p.wait_for_timeout(380)
    assert await p.evaluate("!bar.hidden && buttons().length===16 && buttons()[0].ariaCurrent==='true'")
    await p.locator('.app-dock button').nth(1).tap()
    assert await p.evaluate("""()=>{const a=sent('app.focus');return a.length===1 && a[0].ref==='windows:a1'
          && a[0].epoch===s.route.epoch && a[0].hostId===s.route.target && !sent('press').length}""")
    await p.evaluate("""()=>{
          window.old=buttons().slice();
          patch({library:{...docked,dock:{...docked.dock,apps:[...docked.dock.apps].reverse(),foreground:'windows:a1'}}});
        }""")
    assert await p.evaluate("buttons().every((b,i)=>old[i]===b) && buttons()[1].ariaCurrent==='true'")
    # 손이 닿은 채 창이 닫혀 자리가 바뀌었다. 다른 앱을 앞에 띄우지 않는다.
    x,y,*_ = await middle('.app-dock button')
    await touch('Start',(x,y,12))
    await p.evaluate("patch({library:{...docked,dock:{...docked.dock,apps:docked.dock.apps.slice(1)}}})")
    await touch('End')
    assert await p.evaluate("!old[0].isConnected && sent('app.focus').length===1")
    await p.evaluate("patch({library:docked})")
    await open_drawer(p)
    assert await p.evaluate("bar.inert")
    await close_drawer(p)
    await p.set_viewport_size(dict(width=390,height=844))
    await p.wait_for_timeout(360)
    await p.evaluate("bar.scrollLeft=0")
    x,y,w,h=await middle('.app-dock')
    assert await p.evaluate("bar.scrollWidth>bar.clientWidth && !bar.inert")
    await touch.flick(x+w*.29,y,-w*.62,0,9,27)
    await p.wait_for_timeout(420)
    assert await p.evaluate("bar.scrollLeft>80 && sent('app.focus').length===1 && !sent('press').length")
    await p.evaluate("patch({library:{...docked,dock:{...docked.dock,foreground:'windows:a0'}}})")
    assert await p.evaluate("bar.scrollLeft>80"), '갱신마다 처음으로 돌아왔다'
    await p.evaluate("patch({library:{...docked,dock:{...docked.dock,foreground:'windows:a15'}}})")
    assert await p.evaluate("isInside(q('.app-dock [aria-current]'))"), '현재 앱이 잘렸다'
    await p.evaluate("patch({deck:{...s.deck,pending:true}})")
    assert await p.evaluate("buttons().every(b=>b.disabled)")
    await p.evaluate("patch({deck:s.deck,route:{...s.route,target:null,phase:'switching',epoch:s.route.epoch+1}})")
    assert await p.evaluate("bar.hidden && !buttons().length")
    await p.evaluate("patch({route:s.route,library:{...docked,dock:{...docked.dock,hostId:'stale'}}})")
    assert await p.evaluate("bar.hidden")
    await p.evaluate("patch({library:docked,prefs:{...s.prefs,lang:'en'}})")
    assert await p.evaluate("bar.ariaLabel==='Running apps' && buttons()[1].ariaLabel==='Switch to App 1'")
    await p.evaluate("patch({prefs:{...s.prefs,dock:false}})")
    assert await p.evaluate("bar.hidden && !buttons().length && !getComputedStyle(q('.deck')).getPropertyValue('--dock-space')")
    await p.close()
    # 재연결 뒤 앱 목록이 늦게 오면 키가 위로 움직인다. 손을 거르는 동안은 누를 수 있는 것처럼 보이지 않아야 한다.
    p = await ctx.fresh()
    touch, middle = await fingers(p)
    await p.evaluate("""patch({prefs:{...s.prefs,dock:true},library:{...s.library,dock:null}})""")
    await p.wait_for_timeout(330)
    key = '[data-cell="5"]'
    before = await middle(key)
    assert await p.locator(key).get_attribute('data-phase') == 'ready'
    await p.evaluate("""patch({library:{...s.library,dock:{hostId:s.route.target,foreground:null,
        apps:[{ref:'windows:late',name:'Late',icon:null}]}}})""")
    x,y,*_ = await middle(key)
    assert y < before[1] - 10, (y,before)
    phase = await p.locator(key).get_attribute('data-phase')
    await touch('Start',(x,y))
    await touch('End')
    assert await p.evaluate("!sent('press').length")
    assert phase == 'settling', phase
    await p.locator(key+'[data-phase=ready]').wait_for(timeout=1000)
    await touch('Start',(x,y))
    await touch('End')
    await p.wait_for_timeout(350)
    assert await p.evaluate("sent('press').length===1 && sent('press')[0].cell===5")
    await p.close()
    print('실행 앱 독 · 전환, 순서 유지, 누른 창 종료, 좁은 화면에서 밀기, 현재 앱 표시, 기기 전환과 설정 통과')


async def app_search(ctx):
    page = await ctx.fresh(True)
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


async def shortcuts(ctx):
    page = await ctx.fresh(True)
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


async def live_tiles(ctx):
    """등록된 일반 앱에도 섞일 수 있다. 상태·그림·작업 패치를 따로 보낸다."""
    p = await ctx.fresh()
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
    await ctx.clean(p)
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
    await ctx.clean(p)
    await p.evaluate("""patch({jobs:[{...rec,state:'failed',hostId:s.hosts[0].id}, {...stream,hostId:s.hosts[1].id}]})""")
    assert await p.evaluate("""q('.job-button')===jobNode && q('.output-clock[data-status=failed]') && jobNode.ariaLabel.includes('실패')
          && qa('.job-button .clock-host').every((n,i)=>n.innerText.includes(s.hosts[1-i].name))""")
    await ctx.clean(p)
    # 방송이 끊겨 다시 붙는 동안에도 시간은 흐르고 그렇다고 보인다. 지난 녹화보다 앞에 놓인다.
    await p.evaluate("""() => {
          patch({jobs:[{...rec,state:'failed'}, {...stream,state:'reconnecting'}]}); window.time0=readTimes();
          window.reds=['reconnecting','failed'].map(s=>getComputedStyle(q('.output-clock[data-status='+s+'] .icon')).color);
        }""")
    await p.wait_for_timeout(1700)
    assert await p.evaluate("""q('.output-clock').dataset.status==='reconnecting' && q('.output-clock .clock-state').innerText==='재연결 중'
          && readTimes()[0]!==time0[0] && readTimes()[1]===time0[1] && jobNode.ariaLabel.includes('재연결 중') && reds[0]!==reds[1]""")
    await ctx.clean(p)
    await p.close()
    print('장면 회귀 · 사진 12장, 한 번에 전환, 지연·실패·잠김·편집, 강조와 켜짐, 두 시계와 두 컴퓨터 통과')
