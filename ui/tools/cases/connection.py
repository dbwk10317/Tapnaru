"""등록, 스캔, 인증과 연결 상태."""

from .common import BRIDGE, accessibility_focus


async def first_pairing(ctx):
    # 개요의 등록 단추는 알림 영역 메뉴처럼 한 번에 QR까지 간다. 이미 보이는 QR과 숫자 비교는 새로 시작하지 않는다.
    page = await ctx.fresh(True)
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
    assert not await page.evaluate(ctx.audit)
    await page.evaluate("patch({status:s.status})")
    assert not await page.locator('.equipment').count()
    await page.close()
    print('첫 등록 회귀 · 개요에서 등록 시작, QR과 번호 비교 유지, 등록 후 앱 관리 통과')


async def enrollment(ctx):
    p = await ctx.fresh()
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


async def scanning(ctx):
    page = await ctx.fresh()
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
                    assert not await page.evaluate(ctx.audit)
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


async def early_scan(ctx):
    # 앱을 켜자마자 카메라 단계여도 첫 화면 신호가 늦지 않는다. 시계를 멈춰 1.2초 대비책이 대신 보내지 못하게 한다.
    page = await ctx.browser.new_page(viewport=dict(width=1280, height=800), device_scale_factor=1.5)
    page.on('pageerror', lambda e: ctx.errors.append(('첫 신호 회귀', str(e))))
    await page.clock.install()
    await page.add_init_script(BRIDGE)
    await page.goto(ctx.base + '/deck/index.html')
    await page.evaluate("s=>{window.s=s;patch({...s,setup:{...s.setup,pairing:{...s.setup.pairing,step:'scanning'}}})}", ctx.mock['s'])
    for step in range(60):
        await page.clock.run_for(16)
        await page.wait_for_timeout(20)
        if await page.evaluate("sent('drawn').length"): break
    assert await page.evaluate("sent('drawn').length===1 && !!q('.scanner')"), '카메라 단계에서 첫 화면 신호가 없다'
    await page.clock.run_for(3000)
    assert await page.evaluate("sent('drawn').length") == 1
    await page.close()
    print(f'첫 신호 회귀 · 카메라 단계로 시작해도 {(step + 1) * 16}ms 안에 한 번만 통과')


async def match_feedback(ctx):
    for surface in ('tablet', 'overlay', 'main'):
        host = surface != 'tablet'
        p = await ctx.fresh(host)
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
            await accessibility_focus(p,'button','다릅니다' if lang=='ko' else 'Don’t match')
            await p.keyboard.press('Enter')
            assert await p.evaluate("sent('pair.cancel').length===1 || sent('pair.match').at(-1).same===false")
        await p.close()
    print('양쪽 확인 회귀 · 한국어·영어로 태블릿과 컴퓨터 두 창에서 누른 단추, 번호 유지, 다음 안내와 읽기, 재수신 초점과 거절 통과')


async def approval_focus(ctx):
    p = await ctx.fresh(True)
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


async def expiry(ctx):
    # 체험판도 진짜 프로그램처럼 시간이 다하면 창을 닫고, 까닭과 다음 할 일을 보인다.
    async def demo(scene):
        page = await ctx.browser.new_page(viewport=dict(width=980, height=700))
        page.set_default_timeout(3000)
        page.on('pageerror', lambda e: ctx.errors.append(('만료 회귀', str(e))))
        await page.clock.install()
        await page.goto(ctx.base + '/demo/Computer.html?scene=' + scene)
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
