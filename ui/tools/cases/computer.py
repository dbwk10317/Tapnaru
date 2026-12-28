"""컴퓨터 창, 허용 목록과 연동."""

from contract_checks import NATIVE

from .common import accessibility_focus


async def desktop(ctx):
    p = await ctx.fresh(True)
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
            alpha = image.getpixel((3,3))[3]
            if material and not contrast:
                # 실제 창에서는 왼쪽에만 반투명한 테마색을 얹는다. 확인 창은 원래 재질을 유지한다.
                assert (0 < alpha <= 128 if kind=='main' else alpha==0), (kind, alpha)
            else:
                assert alpha == 255, (kind, alpha)
            if kind=='main':
                assert image.getpixel((width-4,3))[3]==255
    await p.evaluate("patch({monitor:{...s.monitor,metrics:true}})")
    switch=p.get_by_role('switch')
    assert '컴퓨터 성능·온도와 AI 사용량 공유' == (await switch.inner_text()).strip()
    await switch.press('Space')
    assert await p.evaluate("sent('monitor.metrics')")==[dict(t='monitor.metrics',on=False)]
    await p.evaluate("patch({monitor:{...s.monitor,metrics:false}})")
    assert await switch.get_attribute('aria-checked')=='false' and await switch.evaluate('n=>n===document.activeElement')
    assert '수집하지 않습니다' in await p.locator('.metrics-setting .note').inner_text()
    await p.set_viewport_size(dict(width=640, height=520))
    await p.evaluate("""()=>{
          const apps=window.overviewApps=['Resolve','Stopped','Hidden','Blocked','Very long application name for testing labels on narrow displays','Orca','Demo','Last']
            .map((name,i)=>({...s.apps[0],ref:'app'+i,name,running:i!==1,state:i===2?'excluded':i===3?'blocked':'active'}));
          patch({meta:{...s.meta,view:'overview',lang:'en'},status:{...s.status,tablet:{name:'Demo',link:'up'}},apps});
        }""")
    assert await p.locator('.app-preview .app-name').all_text_contents() == ['Resolve','Very long application name for testing labels on narrow displays','Orca','Demo']
    assert await p.locator('.extra-apps').inner_text() == '+1'
    assert await p.locator('.overview-apps').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
    await p.evaluate("patch({apps:overviewApps.map(a=>({...a,running:false}))})")
    assert 'Stopped' in await p.locator('.app-preview').inner_text()
    await p.close()
    print('컴퓨터 회귀 · 초기 부분 패치, 만료 역행 방지, 이름·등록 해제·종료 확인 유지, 오버레이 접근성 초점·Escape, 창 재질과 상태 조회 끄기 통과')


async def host_usage(ctx):
    p = await ctx.fresh(host=True, clock=True)
    bar = p.locator('.host-usage')
    await p.evaluate("""() => {
        window.view = view => patch({meta:{...s.meta, view}});
        window.up = { ...s.status, tablet:{name:'Tablet', link:'up'} };
        window.list = mock.s.agents.map(({id,ageMs,limits}) => ({id, ageMs, limits})).reverse();
        patch({meta:{...s.meta,view:'overview'}, status:up, agents:list, monitor:{...s.monitor,metrics:true}});
    }""")
    assert await bar.locator('strong').all_text_contents() == ['Claude', 'Codex', 'Gemini']
    assert await bar.locator('.agent-percent').all_text_contents() == ['36%', '62%', '84%']
    await p.evaluate("patch({status:{...up,tablet:null}})")
    assert await bar.is_hidden()
    await p.evaluate("patch({status:up,monitor:{...s.monitor,metrics:false}})")
    assert await bar.is_hidden() and await bar.text_content() == ''
    await p.evaluate("patch({monitor:{...s.monitor,metrics:true}})")
    assert await bar.is_hidden()
    await p.evaluate("""patch({agents:[{id:'claude',ageMs:1799500,
        limits:[{used:100, minutes:300, model:null, leftMs:1500}]}]})""")
    assert '100%' in await bar.inner_text()
    await p.clock.fast_forward(800)
    assert await bar.locator('.agent-past').is_visible()
    await p.evaluate("view('settings')")
    assert await bar.is_hidden()
    await p.clock.fast_forward(1000)
    await p.evaluate("view('overview')")
    assert await bar.locator('.agent-percent').inner_text() == '0%'
    await p.evaluate("patch({agents:[]})")
    assert await bar.is_hidden()
    await p.close()
    print('컴퓨터 상단 사용량 · 출처, 순서, 시간 경과, 공유 해제와 화면 복귀 통과')


async def host_actions(ctx):
    page = await ctx.fresh(True)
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
            ('enable','켜기','Turn on'),('disable','끄기','Turn off'),('cancel','취소','Cancel'),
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
            assert not await page.evaluate(ctx.audit)
    await page.close()
    print('앱 연동 회귀 · 6개 동작과 null, 상태 독립성, 설치 전후 높이, 실제 안내 두 언어와 두 폭 통과')


async def firewall(ctx):
    p = await ctx.fresh(True)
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


async def web_form(ctx):
    page = await ctx.fresh(True)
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
    await accessibility_focus(page, 'textbox', '상태를 확인할 장치 또는 서비스 주소')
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
              inp.getAttribute('aria-invalid')==='true' && q('#web-error').textContent.includes('HTTPS')""")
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
    assert not await page.evaluate(ctx.audit)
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


async def switches(ctx):
    p = await ctx.fresh()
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


async def export_preview(ctx):
    page = await ctx.fresh(True)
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
