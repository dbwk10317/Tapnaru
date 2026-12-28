"""키 배치, 모드, 글자와 색상."""
import json

from .common import UI, close_drawer, fingers, open_drawer, soon


async def try_layouts(ctx):
    p = await ctx.fresh()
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
    assert '컴퓨터 마이크' in await p.locator('.rail .mic').inner_text()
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


async def deck_shapes(ctx):
    p = await ctx.fresh()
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


async def header_modes(ctx):
    p = await ctx.fresh()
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


async def direction(ctx):
    # 명시된 대상만 표시한다. 직전 컴퓨터에서 다음 대상을 추정하지 않는다.
    p = await ctx.fresh()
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


async def port_marks(ctx):
    p = await ctx.fresh()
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


async def long_labels(ctx):
    # 사용자가 직접 적은 24자와 보조 동작, 단축키를 한꺼번에 표시해도 이웃을 침범하지 않는다.
    p = await ctx.fresh()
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
            assert not (failures:=await p.evaluate(ctx.audit)), (w,scale,failures)
            if w <= 390:
                # 스크롤된 키와 조작부도 고정 머리띠를 누를 공간을 침범하지 않는다.
                for y in (100, 10000, 0):
                    await p.locator('.viewport').evaluate('(e,y)=>e.scrollTop=y', y)
                    assert not (failures:=await p.evaluate(ctx.audit)), (w,scale,y,failures)
    await p.close()
    print('긴 이름 회귀 · 24자, 보조 동작과 단축키를 함께 표시해 다섯 화면과 두 배율 통과')


async def message_space(ctx):
    p = await ctx.fresh()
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


async def keyboard_height(ctx):
    p = await ctx.fresh()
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
                await ctx.clean(p, lang, scale, edit)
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


async def color_roles(ctx):
    p = await ctx.fresh()
    registry = json.loads((UI.parent / 'contract/presentation.json').read_text(encoding='utf8'))
    scores = await p.evaluate((UI / 'test/roles.js').read_text(encoding='utf8'), registry)
    await p.close()
    assert not scores['failures'], scores['failures']
    print(f"역할별 색 대비 {scores['pairs']}쌍 · 최소 {min(scores['minimum'].values()):.2f} 대 1")


async def theme_choices(ctx):
    p = await ctx.fresh()
    await p.locator('.tools .settings').click()
    theme = p.locator('select[data-pref=skin]')
    registry = json.loads((UI.parent / 'contract/presentation.json').read_text('utf-8'))
    skins = registry['skins']
    assert await theme.locator('option').all_text_contents() == [skin['label']['ko'] for skin in skins.values()]
    choices = list(registry['languages'].values())
    assert await p.locator('select[data-pref=lang] option').all_text_contents() == choices
    for key, spec in skins.items():
        await theme.select_option(key)
        assert await p.evaluate("sent('pref').at(-1)") == dict(t='pref', key='skin', value=key)
        await p.evaluate("skin=>patch({prefs:{...s.prefs,skin,theme:'preset'}})", key)
        assert await p.evaluate("document.documentElement.dataset.skin") == key
        assert await p.evaluate("document.documentElement.dataset.theme") == ('dark' if spec['dark'] else 'light')
        assert await p.locator('body > canvas').count() == 1
    await p.get_by_role('switch', name='하단에 실행 중인 앱 표시').click()
    assert await p.evaluate("sent('pref').at(-1)") == dict(t='pref', key='dock', value=False)
    dim = p.get_by_role('group', name='연결 중 화면을 어둡게 할 시간', exact=True)
    for mins in (5, 15, 30, 0):
        choice = dim.get_by_role('button', name=f'{mins} 분' if mins else '안 함', exact=True)
        await choice.click()
        assert await p.evaluate("sent('pref').at(-1)") == dict(t='pref', key='dimAfterMin', value=mins)
        await p.evaluate("dimAfterMin=>patch({prefs:{...s.prefs,dimAfterMin}})", mins)
        assert await choice.get_attribute('aria-pressed') == 'true'
    await p.close()
    p = await ctx.fresh(True)
    await p.evaluate("patch({meta:{...s.meta,view:'settings'},settings:{...s.settings,skin:'space',appearance:'system'}})")
    assert await p.locator('select[data-pref=lang] option').all_text_contents() == ['시스템 설정', *choices]
    assert await p.locator('select[data-pref=skin] option').all_text_contents() == ['태블릿과 동기화', *[s['label']['ko'] for s in skins.values()]]
    field = p.locator('select[data-pref=theme]')
    for mode in ('dark', 'light', 'system'):
        await field.select_option(mode)
        assert await p.evaluate("sent('setting').at(-1)") == dict(t='setting', key='appearance', value=mode)
    tray = p.get_by_role('switch', name='창이 열려 있을 때도 트레이에 표시', exact=True)
    await tray.click()
    assert await p.evaluate("sent('setting').at(-1)") == dict(t='setting', key='showInTray', value=False)
    await p.close()
    print('태블릿 테마와 자동 밝기 낮춤, Windows 창 테마와 트레이 설정 통과')
