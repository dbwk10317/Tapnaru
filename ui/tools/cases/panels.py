"""대화상자와 열고 닫는 도중의 초점."""

from .common import BRIDGE, accessibility_focus, close_drawer, open_drawer


async def input_focus(ctx):
    p = await ctx.fresh()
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
    await p.get_by_text('키 배치 영구 삭제',exact=True).first.tap()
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


async def sheet_controls(ctx):
    p = await ctx.fresh()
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


async def sheet_motion(ctx):
    p = await ctx.fresh()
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


async def first_frame(ctx):
    # 저장된 테마를 뒤늦게 받은 첫 화면에서도 강조 키의 배경과 글자가 같은 테마를 따른다.
    from io import BytesIO
    from PIL import Image
    p = await ctx.browser.new_page(viewport=dict(width=1280, height=800))
    await p.add_init_script(BRIDGE)
    await p.goto(ctx.base + '/deck/index.html')
    await p.locator('html.glass').wait_for(state='attached', timeout=10000)
    await p.evaluate("""data=>{const d=data.pages.find(x=>x.modeId==='edit'&&x.slots[5].icon==='paste'&&x.slots[11].icon==='save');
          patch({...data.s,prefs:{...data.s.prefs,theme:'dark'},deck:{...d,app:{...d.app,icon:null,palette:null}}})}""",
                     {'s': ctx.mock['s'], 'pages': ctx.mock['pages']})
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
        p = await ctx.fresh()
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


async def tool_switching(ctx):
    p = await ctx.fresh()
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
    for opener in ('동작 찾기', '아이콘'):
        await p.locator('.key-options button', has_text=opener).first.click()
        assert await p.evaluate("q('.sheet-body .previous').getClientRects().length>0")
        await p.keyboard.press('Escape')
        assert await p.evaluate("at()[0]==='edit' && q('.key-options input').value==='적지 않은 이름' && !q('.sheet-body .previous')?.getClientRects().length"), opener
    await p.keyboard.press('Escape')
    assert await p.evaluate("at()[0]==='' && !sent('edit.style').length && !sent('edit.discard').length")
    await p.close()
    print('도구 회귀 · 판을 연 채 넘기기, 다시 눌러 닫기, 눌린 표시와 초점 복귀, 편집 시작 전 닫기, Escape 한 단계씩 통과')


async def outside_focus(ctx):
    p = await ctx.fresh()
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


async def called_sheets(ctx):
    # 연결이 깜빡여도 하던 일이 닫히지 않는다. 컴퓨터를 옮기면 닫히지만 배열을 고치던 판은 그때도 남는다.
    p = await ctx.fresh()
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
    await p.evaluate("data=>patch({incoming:data})", ctx.mock['preview']); assert await p.evaluate(page) == 'incoming'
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


async def away(ctx):
    p = await ctx.fresh()
    await p.evaluate("patch({deck:{...s.deck,pinned:true,cause:'asked',away:{name:'Google Chrome',canReturn:true},slots:s.deck.slots.map(k=>({...k,state:k.state==='empty'?'empty':'locked',reason:{code:'away'}}))}})")
    head = await p.locator('.app-header').inner_text()
    assert 'Google Chrome' in head and '고정 해제' in head, head
    assert await p.evaluate("!q('.app-header').inert && !q('.app-actions').inert && !q('.navigation').getClientRects().length")
    await ctx.clean(p)
    await p.get_by_role('button', name='고정 해제', exact=True).tap()
    assert await p.evaluate("JSON.stringify(sent('pin'))") == '[{"t":"pin","on":false}]'
    await p.locator('.home-button').tap()
    assert await p.evaluate("sent('home').length===1 && sent('home')[0].on===true")
    await p.locator('.app-actions .solid').tap()
    assert await p.evaluate("sent('pin.return').length===1 && !sent('press').length")
    # 앞의 앱과 상관없는 키는 그동안에도 듣는다. 잠긴 키는 누르면 까닭을 말하고 아무것도 보내지 않는다.
    await p.evaluate("""patch({deck:{...s.deck,pinned:true,cause:'asked',away:{name:'Google Chrome',canReturn:true},slots:s.deck.slots.map(k=>
          k.cell===6?{...k,actionId:'common.play',label:{ko:'재생·일시 정지',en:'Play/Pause'},gesture:'tap',hold:null,double:null}:{...k,state:'locked',reason:{code:'away',params:{app:'Blender'}}})}})""")
    await p.wait_for_timeout(500)
    assert await p.evaluate("!q('.keys').inert && !q('.keys.paused') && q('[data-cell=\"6\"]').ariaDisabled==='false' && q('[data-cell=\"5\"]').ariaDisabled==='true'")
    await ctx.clean(p)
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


async def results(ctx):
    p = await ctx.fresh()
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
    if ctx.proofs: await p.screenshot(path=ctx.proofs/'feedback.png', animations="disabled")
    await p.locator('.toast .tool').tap()
    await p.evaluate("qa('.cap')[roles.taps.at(-1)-1].click(); result(6,'cancelled',null)")
    assert not await p.locator('.toast').is_visible()
    assert '완료' in await p.locator('.result').inner_text()
    await p.set_viewport_size(dict(width=390, height=844))
    assert '완료' in await p.locator('.history').get_attribute('aria-label')
    if ctx.proofs: await p.screenshot(path=ctx.proofs/'phone-result.png', animations="disabled")
    await p.set_viewport_size(dict(width=1280, height=800))
    await p.evaluate("""()=>{
          const deck=structuredClone(s.deck);deck.slots[0].state='locked';deck.slots[0].reason={code:'text_input'};
          patch({deck});q('.cap').click()
        }""")
    assert await p.evaluate("sent('press').length===6 && q('.toast').innerText.includes('텍스트 입력 중')")
    assert await p.evaluate("q('.cap').ariaLabel.includes('텍스트 입력 중') && q('.cap').ariaLabel.includes('Windows')")
    await p.close()
    print('결과 회귀 · 앞선 실패·취소·미확인 묶음, 반복 생략, 안내 동시 표시, 휴대전화, 잠금 이유 통과')
