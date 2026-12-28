"""공통 도구, 소리와 잠금 화면."""
import os

from .common import accessibility_focus, close_drawer, fingers, open_drawer


async def drawer(ctx):
    p = await ctx.fresh()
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


async def slide_positions(ctx):
    p = await ctx.fresh()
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


async def lock_dashboard(ctx):
    p = await ctx.fresh()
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
            !text.includes('Blender') && q('.lock-status').innerText.includes('화면 잠김');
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


async def app_audio(ctx):
    p = await ctx.fresh()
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


async def rail(ctx):
    p = await ctx.fresh()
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
            issues = await p.evaluate(ctx.audit)
            ctx.errors.extend((f'장치 이름 {scale} {lang}', issue) for issue in issues)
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
                if ctx.proofs: await p.screenshot(path=ctx.proofs/'long-output.png', animations="disabled")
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


async def volume_input(ctx):
    p = await ctx.fresh(clock=True)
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
    if ctx.proofs: await p.screenshot(path=ctx.proofs/'volume-focus.png', animations="disabled")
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


async def work_rows(ctx):
    """진행 중인 작업은 어떤 크기, 글자, 언어, 상태에서도 제자리 안에 다 보인다."""
    p = await ctx.fresh()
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
