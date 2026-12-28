"""키 편집과 가져오기, 여러 동작 이어서 실행하기."""

from .common import fingers


async def edit(ctx):
    p = await ctx.fresh()
    roles=ctx.mock['roles']
    first = p.locator(f'[data-cell="{roles["taps"][0]}"]')
    box = await first.bounding_box()
    x, y = box['x']+box['width']/2, box['y']+box['height']/2
    await p.evaluate("""()=>{
          const deck=structuredClone(s.deck);
          const slot=deck.slots[roles.taps[0]-1];
          slot.hold={kind:'secondary',action:roles.extra,label:actions.find(a=>a.id===roles.extra).label};
          slot.double={action:roles.other,label:actions.find(a=>a.id===roles.other).label};
          patch({deck,edit:{...s.edit,active:true,actions}});
        }""")
    assert await p.evaluate("""()=>qa('.tabs button').length===s.deck.modes.filter(m=>m.open).length &&
          !q('.cap .key-link') && q('.app-id .linked') && qa('.cap').some(e=>e.ariaLabel.includes('앱 연동'))""")
    assert '키 편집 중' in await p.locator('.edit-alert').inner_text()
    cdp = await p.context.new_cdp_session(p)
    for kind, pts in [('Start',[dict(x=x,y=y)]),('Move',[dict(x=x+16,y=y+6)]),('End',[])]:
        await cdp.send('Input.dispatchTouchEvent',dict(type='touch'+kind,touchPoints=pts))
    await p.locator('.sheet[data-page=edit]').wait_for()
    assert await p.get_by_label('길게 누르기', exact=True).input_value() == roles['extra']
    assert await p.get_by_label('두 번 누르기', exact=True).input_value() == roles['other']
    await p.evaluate("Promise.all(document.getAnimations().map(a=>a.finished.catch(()=>{})))")
    if ctx.proofs: await p.screenshot(path=ctx.proofs/'key-options.png', animations="disabled")
    # 실제 선택 변경과 터치 전환을 함께 확인한다. CDP에서 값을 직접 주입하면
    # Chrome이 바로 뒤 탭의 pointerup 뒤에 click을 만들지 않는 경우가 있다.
    action = p.get_by_label('동작', exact=True)
    await action.focus()
    steps = await action.evaluate("""e=>{
          const items=[...e.options].filter(o=>!o.disabled);
          return items.findIndex(o=>o.value===roles.hold)-items.findIndex(o=>o.selected)
        }""")
    for _ in range(abs(steps)):
        await p.keyboard.press('ArrowDown' if steps > 0 else 'ArrowUp')
    assert await action.input_value() == roles['hold']
    assert not await p.locator('.gestures').is_visible()
    await p.get_by_role('button', name='적용', exact=True).tap()
    await p.locator('.sheet').wait_for(state='hidden')
    assert await p.evaluate("sent('edit.assign').at(-1).actionId===roles.hold && !sent('edit.gesture').length && !sent('edit.style').length")
    await p.locator(f'[data-cell="{roles["held"]}"]').focus()
    await p.keyboard.press('Enter')
    assert not await p.locator('.gestures').is_visible()
    await p.get_by_label('동작',exact=True).select_option(roles['tap'])
    await p.get_by_label('길게 누르기',exact=True).select_option('repeat')
    await p.get_by_label('두 번 누르기',exact=True).select_option(roles['extra'])
    await p.get_by_text('적용',exact=True).click()
    await p.locator('.sheet').wait_for(state='hidden')
    assert await p.evaluate("sent('edit.gesture').at(-1).hold==='repeat' && sent('edit.gesture').at(-1).double===roles.extra")
    await first.tap()
    await p.get_by_text('기본 이름 사용',exact=True).tap()
    await p.get_by_text('적용',exact=True).tap()
    await p.locator('.sheet').wait_for(state='hidden')
    assert await p.evaluate("sent('edit.style').at(-1).label==='' && !('icon' in sent('edit.style').at(-1))")
    # 기본 기호는 지금 쓰는 것이면 목록에서처럼 골라져 있고, 앱의 그림이면 그 그림이 보인다. 그대로 두면 보내지 않는다.
    # 동작이 본래 쓰는 기호(app)를 직접 고른 것도 고른 것이라, 기본 기호로 돌아갈 수 있어야 한다.
    glyph = p.get_by_role('button',name='아이콘',exact=True)
    plain = p.get_by_role('button',name='기본 아이콘',exact=True)
    art = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
    for own in ('', 'star', 'app'):
        await p.evaluate("""([own,art])=>{const deck=structuredClone(s.deck), at=roles.taps[0]-1;
              const a=actions.find(a=>a.id===deck.slots[at].actionId);
              deck.slots[at]={...deck.slots[at],icon:own||'app',picture:own?null:art,own:own?{icon:own}:undefined};
              patch({deck,edit:{...s.edit,active:true,actions:actions.map(v=>v===a?{...a,icon:'app',picture:art}:v)}})}""", [own,art])
        await first.tap()
        await p.locator('.sheet[data-page=edit]').wait_for()
        assert await p.evaluate("!!q('.edit-preview>.preview img')") == (not own)
        await glyph.tap()
        assert await plain.get_attribute('aria-pressed') == str(not own).lower()
        assert await p.locator('.glyphs [aria-pressed=true]').count() == int(bool(own))
        assert await plain.locator('img').count() == 1
        await p.locator('.glyphs button').nth(3).tap()
        assert not await p.evaluate("!!q('.edit-preview>.preview img')")
        await glyph.tap()
        assert await plain.get_attribute('aria-pressed') == 'false'
        await plain.tap()
        assert await p.evaluate("!!q('.edit-preview>.preview img')")
        n = await p.evaluate("sent('edit.style').length")
        await p.get_by_text('적용',exact=True).tap()
        await p.locator('.sheet').wait_for(state='hidden')
        if own:
            assert await p.evaluate("sent('edit.style').at(-1).icon==='' && !('label' in sent('edit.style').at(-1))")
        else:
            assert await p.evaluate("sent('edit.style').length") == n
    await first.focus()
    await p.keyboard.press('Enter')
    await p.get_by_label('바꿀 자리',exact=True).select_option(str(roles['taps'][1]))
    await p.get_by_role('button',name='자리 바꾸기',exact=True).focus()
    await p.keyboard.press('Enter')
    assert await p.evaluate("sent('edit.swap').at(-1).b===roles.taps[1] && !sent('press').length")
    await p.mouse.move(100,280)
    await p.mouse.down()
    await p.mouse.move(335,280,steps=5)
    # 움직임을 줄여도 끄는 칸은 손을 따라간다. 커지지만 않는다.
    shape = lambda: p.evaluate("(()=>{const m=new DOMMatrix(getComputedStyle(q('.moving')).transform);return [Math.round(m.e),+m.a.toFixed(2)]})()")
    for less in ({'reduced_motion':'reduce'},{'reduced_motion':'no-preference'}):
        await p.emulate_media(**less); assert await shape() == [235, 1 if less['reduced_motion'] == 'reduce' else 1.04], (less, await shape())
    await p.evaluate("patch({prefs:{...s.prefs,motion:'reduced'}})"); assert await shape() == [235, 1], await shape(); await p.evaluate("patch({prefs:s.prefs})")
    # 끄는 중에 놓을 자리의 모습이 바뀌어도 어디서 어디로 옮기는지 계속 보인다.
    await p.evaluate("""()=>{const deck=structuredClone(s.deck);
          for(const i of [0,1]) deck.slots[i].icon='app';
          patch({deck,edit:{...s.edit,active:true,actions}})}""")
    assert await p.evaluate("q('[data-cell=\"1\"]').matches('.program.moving') && q('[data-cell=\"2\"]').matches('.program.drop')")
    await p.mouse.up()
    assert await p.evaluate("!q('.moving,.drop') && sent('edit.swap').at(-1).a===1 && sent('edit.swap').at(-1).b===2")
    await p.evaluate("patch({deck:{...s.deck,blocked:true}})")
    assert await p.evaluate("q('.keys').inert && q('.app-header').inert && getComputedStyle(q('.cap')).visibility==='hidden' && q('.gate h2').innerText===s.deck.app.name.ko")
    await p.evaluate("patch({deck:s.deck,route:{...s.route,phase:'waiting',target:null,reason:{code:'host_locked'}}})")
    assert await p.evaluate("q('.keys').inert && q('.app-header').inert")
    await p.close()
    print('편집 회귀 · 손끝 16px 흔들림, 동작 ID·길게 누르기 전환, 기본 이름과 기호, 키보드·드래그 교환, 안내막 잠금 통과')


async def edit_columns(ctx):
    p = await ctx.fresh()
    await p.emulate_media(reduced_motion='reduce',contrast='more')
    await p.evaluate("""()=>patch({edit:{...s.edit,active:true,actions}})""")
    for width,height in [(1280,800),(1280,752),(1024,640),(800,1280)]:
        await p.set_viewport_size(dict(width=width,height=height))
        await p.evaluate("""()=>{
              const rect=e=>e.getBoundingClientRect();
              for(const lang of ['ko','en'])for(const textScale of [1,1.15,1.3,1.5]){
                patch({prefs:{...s.prefs,lang,textScale,theme:lang==='ko'?'light':'dark',motion:'reduced'}});
                for(const cell of [roles.taps[0],3,6,12]){
                  qa('.cap')[cell-1].click();
                  const fail=what=>{throw Error([what,innerWidth,innerHeight,lang,textScale,cell].join(' '))};
                  const panel=q('.sheet-body'), apply=q('.sheet-header .edit-apply'), close=q('.sheet-header .tool');
                  if(!apply || !close || apply.hidden || apply.disabled || qa('.sheet-header button').length!==2)fail('주 단추');
                  const a=rect(apply), c=rect(close), h=rect(q('.sheet-header'));
                  if(a.width<48 || a.height<48 || a.top<h.top || a.top<0 || a.bottom>h.bottom || a.bottom>rect(panel).top ||
                    a.right+8>c.left || a.left<0 || c.right>innerWidth || Math.abs((a.top+a.bottom)-(c.top+c.bottom))>1)
                    fail('머리글 적용 위치');
                  const fields=qa('.key-options input,.key-options select').filter(e=>e.offsetWidth);
                  if(fields.length<2 || fields.some(f=>Math.abs(rect(f).x-rect(fields[0]).x)>.1))fail('입력 칸 시작선');
                  for(const f of fields.filter(e=>e.localName==='select')){
                    const arrow=f.nextElementSibling;
                    if(getComputedStyle(f).appearance!=='none' || !arrow?.matches('.icon') ||
                      getComputedStyle(arrow).pointerEvents!=='none' || rect(f).right-rect(arrow).right<12 ||
                      Math.abs(rect(f).top+rect(f).bottom-rect(arrow).top-rect(arrow).bottom)>1)fail('목록 화살표');
                  }
                  for(const y of [panel.scrollHeight,0]){
                    panel.scrollTop=y;
                    if(rect(apply).x!==a.x || rect(apply).y!==a.y || !apply.contains(document.elementFromPoint(a.x+12,a.y+24)))
                      fail('스크롤 중 적용');
                  }
                  if(innerWidth===1280 && innerHeight===800 && cell===6 && rect(q('.form-actions')).bottom>rect(panel).bottom)
                    fail('기본 판의 보조 단추');
                  close.click();
                }
              }
              if(sent('edit.assign').length || sent('edit.style').length || sent('edit.gesture').length)throw Error('닫을 때 변경됨');
            }""")
    await p.set_viewport_size(dict(width=1280,height=800))
    await p.evaluate("""card=>{
          const deck=structuredClone(s.deck);
          deck.slots[10]=card;
          patch({deck,prefs:{...s.prefs,lang:'en',textScale:1.5}});
          qa('.cap')[10].click();
          const controls=qa('.step-misc button,.step-misc select').map(e=>e.getBoundingClientRect());
          if(controls.length!==3 || !q('.step-misc select+.icon') || controls.some(r=>Math.abs(r.y-controls[0].y)>2 ||
             r.bottom>q('.sheet-body').getBoundingClientRect().bottom))throw Error('연속 동작의 자리 바꾸기와 비우기');
        }""",ctx.mock['sequence'][0])
    await p.close()
    print('키 편집 회귀 · 네 화면 크기, 한영 네 배율, 스크롤 전후 적용, 입력 시작선과 화살표, 닫기 통과')


async def live_choices(ctx):
    # 판을 열어 둔 사이에 OBS의 장면이 늘고 준다. 목록은 따라가고, 고르던 것과 적던 글은 남는다.
    p = await ctx.fresh()
    await p.evaluate("""()=>{
          window.base=actions.filter(a=>a.only!=='step'), model=base.find(a=>a.gesture==='tap'&&a.state==='ready');
          window.tell=names=>patch({edit:{...s.edit,active:true,actions:[...actions,...names.map(n=>({...model,id:'obs.scene:'+n,icon:'scene',label:{ko:'장면 '+n,en:'Scene '+n}}))]}});
          window.menus=()=>qa('.key-options select'); window.has=(i,n)=>[...menus()[i].options].some(o=>o.value==='obs.scene:'+n);
          tell(['a']); qa('.cap')[roles.taps[0]-1].click();
        }""")
    placed = await p.evaluate("[menus()[0].value,q('.key-options input').value]")
    await p.locator('.key-options select').nth(0).select_option('obs.scene:a')
    await p.locator('.key-options input').fill('내 장면')
    await p.evaluate("window.kept=menus()[0]; tell(['a','b'])")
    assert await p.evaluate("kept===menus()[0] && kept.value==='obs.scene:a' && [0,1,2].every(i=>has(i,'b')) && q('.key-options input').value==='내 장면' && q('.edit-preview strong').textContent==='내 장면'")
    # 다른 칸의 이름이 달라지면 바꿀 자리에도 새 이름이 적힌다. 고른 칸은 그대로다.
    seat = p.get_by_label('바꿀 자리', exact=True)
    async def renamed(cell, name):
        await seat.select_option(str(cell))
        await p.evaluate("([cell,name])=>{const deck=structuredClone(s.deck); deck.slots[cell-1].label={ko:name,en:name}; s.deck=deck; patch({deck})}", [cell, name])
        return await seat.evaluate('m=>m.selectedOptions[0].textContent') == f'{cell:02} · {name}'
    assert await renamed(await p.evaluate('roles.taps[1]'), '새 이름')
    # 고르던 장면이 없어지면 이 칸에 놓인 동작으로 돌아간다.
    await p.evaluate("tell(['b'])")
    assert await p.evaluate("[menus()[0].value,q('.key-options input').value]") == placed
    await p.locator('.key-options select').nth(2).select_option('obs.scene:b')
    await p.evaluate("tell(['b','c'])")
    assert await p.evaluate("menus()[2].value==='obs.scene:b' && has(2,'c')")
    await p.evaluate("tell(['c'])")
    assert await p.evaluate("menus()[2].value==='none' && !has(2,'b')")
    # 찾던 글, 보던 자리, 누르고 있는 단추도 그대로다.
    await p.locator('.browse').click()
    await p.evaluate("q('.sheet-body').scrollTop=120")
    await p.evaluate("tell(['c','d'])")
    assert await p.evaluate("q('.sheet-body').scrollTop===120 && qa('.action-pick').some(b=>b.textContent.includes('장면 d'))")
    await p.locator('.key-options input').fill('장면')
    await p.evaluate("tell(['c','d','e'])")
    assert await p.evaluate("q('.key-options input').value==='장면' && qa('.action-pick').length===3")
    await p.wait_for_timeout(300)          # 방금 달라진 목록이다. 막 나타난 것은 누를 수 없다
    await p.evaluate("window.pressing=qa('.action-pick').find(b=>b.textContent.includes('장면 e')), window.point=pressing.getBoundingClientRect()")
    x, y = await p.evaluate("[point.x+20,point.y+20]")
    cdp = await p.context.new_cdp_session(p)
    await cdp.send('Input.dispatchTouchEvent',dict(type='touchStart',touchPoints=[dict(x=x,y=y)]))
    await p.evaluate("tell(['d','e'])")
    assert await p.evaluate("pressing.isConnected && qa('.action-pick').length===3")
    await cdp.send('Input.dispatchTouchEvent',dict(type='touchEnd',touchPoints=[]))
    await p.wait_for_timeout(120)
    assert await p.evaluate("menus()[0].value==='obs.scene:e' && q('.key-options input').value==='장면 e' && !has(0,'c')")
    await p.locator('.edit-apply').click()
    assert await p.evaluate("JSON.stringify(sent('edit.assign').at(-1).actionId)==='\"obs.scene:e\"' && sent('edit.assign').length===1")
    # 연속 동작의 단계를 고르는 중에도 같다. 펼쳐 둔 값의 줄도 그대로 있다.
    await p.evaluate("""({sequence,stepActions})=>{
          window.actions=stepActions;
          const deck=structuredClone(s.deck); deck.slots[10]=sequence[0]; s.deck=deck; patch({deck}); tell(['a']);
          qa('.cap')[10].click(); q('.step-add').click(); q('.step-set').click();
        }""",{k:ctx.mock[k] for k in ('sequence','stepActions')})
    await p.evaluate("tell(['a','b'])")
    assert await p.evaluate("qa('.action-pick').filter(b=>b.textContent.includes('장면 ')).length===2 && q('.step-set').ariaExpanded==='true' && !q('.step-values').hidden")
    await p.locator('.step-picker input').fill('장면')
    await p.evaluate("tell(['b'])")
    assert await p.evaluate("qa('.action-pick').length===1 && q('.step-picker input').value==='장면'")
    await ctx.clean(p)
    await p.keyboard.press('Escape'); assert await renamed(5, '또 다른 이름')
    await cdp.detach()
    await p.close()
    print('살아 있는 목록 회귀 · 판을 열어 둔 사이에 늘고 준 동작, 고르던 것과 적던 이름, 없어진 것, 보던 자리, 누르던 단추, 연속 동작의 단계 통과')


async def sequences(ctx):
    p = await ctx.fresh(clock=True)
    await p.emulate_media(reduced_motion='reduce')
    await p.evaluate("""({sequence,stepActions})=>{
          window.cards=sequence;
          window.stepActions=stepActions;
          window.original=qa('.cap');
          window.boxes=()=>qa('.cap').map(b=>JSON.stringify(b.getBoundingClientRect()));
          window.before=boxes();
          window.setDeck=(extra={})=>{
            const d=structuredClone(s.deck);
            d.cause='asked'; d.slots.splice(10,2,...structuredClone(cards));
            Object.assign(d.slots[11],extra);
            return d;
          };
          window.sequenceState={id:'r',hostId:s.deck.hostId,cell:12,steps:cards[1].steps,step:1,
            label:cards[1].label,icon:'sequence',picture:null,tone:1,state:'running',reason:null,leftMs:2400};
          window.runningDeck=setDeck({token:'stop',meaning:'stop',gesture:'tap'});
          patch({meta:{...s.meta,explore:true},deck:setDeck()});
        }""", {k:ctx.mock[k] for k in ('sequence','stepActions')})
    assert await p.evaluate("""()=>original[11].ariaLabel.includes('길게') && original[10].ariaLabel.includes('4단계')""")
    await p.clock.run_for(250)
    await p.evaluate("reader(original[11])")
    assert await p.evaluate("!sent('press').length && !q('.toast').hidden")
    await p.evaluate("reader(original[11])")
    assert await p.evaluate("sent('press').at(-1)?.gesture==='hold'")
    await p.evaluate("""()=>{
          patch({deck:runningDeck,run:sequenceState});
          window.say=q('main>.sr[role=status]').textContent;
          window.seconds=()=>Number(q('.run-time strong').textContent);
        }""")
    assert await p.evaluate("seconds()>=2 && original[11].ariaLabel.includes('멈추기') && q('.run-head strong').innerText==='2 / 3'")
    await p.clock.run_for(650)
    assert await p.evaluate("seconds()>0 && seconds()<2 && q('.run-panel').innerText.includes('3초 기다리기')")
    assert await p.evaluate("""()=>document.getElementById(original[11].getAttribute('aria-describedby')).textContent
          .includes(q('.run-time strong').textContent+'초 남음') && q('main>.sr[role=status]').textContent===say""")
    await p.evaluate("patch({run:{...sequenceState,leftMs:4200}})")
    assert await p.evaluate("seconds()>3.8")
    await p.evaluate("reader(original[11])")
    assert await p.evaluate("sent('press').at(-1)?.token==='stop' && !sent('run.stop').length")
    await p.evaluate("patch({run:{...sequenceState,step:2,leftMs:null}})")
    assert await p.evaluate("q('main>.sr[role=status]').textContent===say && q('.run-time').hidden")
    await p.evaluate("""()=>{
          window.away={...sequenceState,cell:null};
          original[11].focus();
          patch({deck:s.deck,run:away});
        }""")
    assert await p.evaluate("""()=>original.every((e,i)=>e===qa('.cap')[i] && before[i]===boxes()[i]) &&
          q('.target').offsetHeight && q('.drawer').hidden && q('.drawer-toggle').disabled && q('.top .run-stop') &&
          q('.run-stop').offsetWidth>=56 && q('.run-stop').offsetHeight>=56 && !q('.run-face') &&
          document.activeElement===q('.run-stop') && !original[11].hasAttribute('aria-describedby')""")
    await p.clock.run_for(300)
    await p.evaluate("""()=>{
          reader(original[roles.taps[0]-1]);
          result(sent('press').at(-1).ref,'cancelled','run_busy');
        }""")
    assert await p.evaluate("!sent('run.stop').length && q('.toast').innerText.includes('실행 중입니다') && q('.run-stop').offsetWidth")
    await p.evaluate("reader(q('.run-stop'))")
    assert await p.evaluate("sent('run.stop').length===1")
    await p.evaluate("""()=>{
          patch({run:{...away,state:'stopped',reason:{code:'run_window'},leftMs:null},
            notice:{id:'stop',text:{ko:'창이 바뀌었습니다',en:'Window changed'},ttlMs:0,tone:'warn',action:null}});
        }""")
    assert await p.evaluate("""q('.run-stop').hidden && !q('.run-dock').innerText.includes('창이 바뀌었습니다') &&
          q('.run-dock').innerText.includes('1단계 완료') && q('.toast').hidden && q('.notice').innerText.includes('창이 바뀌었습니다')""")
    await p.evaluate("patch({deck:setDeck(),run:{...sequenceState,state:'done',step:3,leftMs:null},notice:null})")
    assert await p.evaluate("original[11].innerText.includes('완료') && q('.run-dock').hidden")
    await p.evaluate("patch({run:null})")
    assert await p.evaluate("!q('.run-face') && original[11].ariaLabel.includes('길게') && !q('.drawer-toggle').disabled && q('.drawer-toggle').offsetHeight")
    # 앱을 여는 동안에는 긴 대기 사유와 멈춤 안내가 같은 키 안에서 겹치지 않아야 한다.
    await p.set_viewport_size(dict(width=1024,height=640))
    await p.evaluate("""()=>patch({
          prefs:{...s.prefs,lang:'en',textScale:1.5},
          run:{...sequenceState,cell:11,steps:cards[0].steps,label:cards[0].label,step:0,leftMs:null,
            reason:{code:'run_opening',params:{app:'DaVinci Resolve'}}}
        })""")
    assert await p.evaluate("""()=>{
          const box=s=>q(s).getBoundingClientRect();
          return q('.run-title').textContent==='Waiting for DaVinci Resolve' && !q('.run-detail').innerText &&
            box('.run-head').bottom<=box('.run-title').top && box('.run-title').bottom<=box('.run-command').top;
        }""")
    await p.set_viewport_size(dict(width=1280,height=800))
    await p.evaluate("patch({prefs:s.prefs,run:null})")
    await p.evaluate("""()=>{
          window.editState={...s.edit,active:true,actions:stepActions};
          window.editDeck=setDeck(); Object.assign(editDeck.slots[9],{actionId:null,state:'empty',label:{ko:'',en:''}});
          window.setList=(steps,more={})=>{
            const slot=editDeck.slots[10]=structuredClone(cards[0]);
            slot.steps=steps.map(id=>({...stepActions.find(a=>a.id===id),view:null}));
            Object.assign(slot,more);
            patch({deck:editDeck,edit:{...editState,canUndo:true}});
          };
          window.ids=()=>sent('edit.steps').at(-1)?.steps.join('|');
          patch({deck:editDeck,meta:{...s.meta,explore:false},edit:editState});
        }""")
    await p.locator('[data-cell="10"]').focus()
    await p.keyboard.press('Enter')
    assert await p.evaluate("""!qa('.sheet select option').some(o=>stepActions.some(a=>a.id===o.value && a.only==='step'))""")
    await p.locator('.browse').click()
    assert not await p.locator('.edit-apply').is_visible()
    assert not await p.locator('.actions').get_by_text('3초 기다리기',exact=True).count()
    await p.keyboard.press('Escape')
    assert await p.locator('.edit-apply').is_visible()
    await p.get_by_role('button', name='연속 동작', exact=True).click()
    assert not await p.locator('.edit-apply').is_visible()
    assert await p.evaluate("!sent('edit.steps').length && !q('.gestures')")
    await p.locator('.step-add').click()
    assert await p.evaluate("""qa('.step-set').length===2 && qa('.step-presets .step-values').map(v=>v.children.length).join()==='9,11' &&
          !qa('.action-pick').some(b=>stepActions.some(a=>a.id===b.dataset.action && a.only==='key'))""")
    # 펼치려고 누르고 있는 동안 고를 것이 달라져도, 떼면 그 줄이 펼쳐진 채로 새 목록이 온다.
    touch, middle = await fingers(p); x, y, *_ = await middle('.step-set'); await p.wait_for_timeout(300); await touch('Start', (x, y, 14))
    await p.evaluate("()=>{window.fewer=stepActions.filter(a=>a.id!=='wait:60000');patch({edit:{...editState,actions:fewer}})}"); await p.wait_for_timeout(120)
    assert await p.evaluate("qa('.step-values')[0].children.length===9"), '누르고 있는 목록을 갈아 끼웠다'; await touch('End'); await p.wait_for_timeout(60)
    assert await p.evaluate("qa('.step-values')[0].children.length===8&&q('.step-set').ariaExpanded==='true'&&!q('.step-values').hidden"), '누르던 손이 펼친 줄이 도로 접혔다'
    await p.evaluate("patch({edit:editState})"); await p.wait_for_timeout(300); assert await p.evaluate("q('.step-set').ariaExpanded==='true'")
    await p.locator('[data-value="wait:3000"]').click()
    assert await p.evaluate("ids()==='wait:3000' && sent('edit.steps')[0].cell===10")
    await p.evaluate("""()=>{
          window.shown=()=>qa('.cap').filter(b=>getComputedStyle(b.querySelector('.key-face')).visibility==='visible').map(b=>b.dataset.cell).join();
          Object.assign(editDeck.slots[9],cards[1],{cell:10,steps:[cards[1].steps[1]]});patch({deck:editDeck})}""")
    # 고치던 키는 하는 일의 종류가 바뀌어도 화면에 남고, 다른 키는 가린 채로 있다.
    assert await p.evaluate("shown()==='10' && q('.selected')===original[9]")
    await p.locator('.step-edit').first.focus()
    await p.keyboard.press('Space')
    await p.locator('[data-value="wait:60000"]').click()
    assert await p.evaluate("ids()==='wait:60000'")
    await p.keyboard.press('Escape')
    await p.evaluate("""()=>{
          Object.assign(editDeck.slots[0],{actionId:'obs.record',label:{ko:'녹화',en:'Record'}});
          patch({deck:editDeck}); original[0].click(); q('.edit-mode button+button').click();
        }""")
    assert await p.evaluate("ids()==='obs.record=on'")
    await p.keyboard.press('Escape')
    await p.locator('[data-cell="11"]').tap()
    assert await p.evaluate("qa('.step-item').length===4 && !q('.gestures')")
    await p.locator('.step-edit').nth(1).click()
    await p.locator('.step-up').press('Enter')
    assert await p.evaluate("ids()==='common.folder|open:resolve|host.output:USB DAC|common.last'")
    await p.evaluate("setList(sent('edit.steps').at(-1).steps)")
    assert await p.evaluate("document.activeElement===q('.step-edit')")
    await p.locator('.step-tools .danger').click()
    assert await p.evaluate("ids()==='open:resolve|host.output:USB DAC|common.last'")
    await p.evaluate("setList(sent('edit.steps').at(-1).steps)")
    touch, middle = await fingers(p)
    x,y,*_ = await middle('.step-grip')
    _,end,*_ = await middle('.step-item:last-child .step-grip')
    await touch('Start',(x,y))
    await touch('Move',(x,end))
    await touch('End')
    assert await p.evaluate("ids()==='host.output:USB DAC|common.last|open:resolve'")
    # 손잡이의 끝을 굵은 손가락으로 잡아도 끌린다. 브라우저는 그 접촉을 옆 단추에 준다.
    n = await p.evaluate("sent('edit.steps').length"); left = await p.evaluate("q('.step-grip').getBoundingClientRect().left") + 2
    await touch('Start', (left, y, 14))
    for i in (1, 2): await touch('Move', (left, y + (end - y) * i / 2, 14))
    await touch('End'); assert await p.evaluate("sent('edit.steps').length") == n + 1, '손잡이의 끝'
    # 얹힌 손이 있어도 끌린다. 하나를 끄는 동안 다른 손잡이는 잡히지 않는다.
    await p.wait_for_timeout(300); n = await p.evaluate("sent('edit.steps').length")
    thumb, one, two = (*(await middle('.sheet-header'))[:2], 14, 0), (x, end, 14, 1), (await middle('.step-item:nth-child(2) .step-grip'))[:2]
    await touch('Start', thumb); await touch('Start', thumb, (x, y, 14, 1)); await touch('Move', thumb, one)
    await touch('Start', thumb, one, (*two, 14, 2)); await touch('Move', thumb, one, (two[0], y, 14, 2)); await touch('End', (two[0], y, 14, 2))
    await touch('End', one); await touch('End')
    assert await p.evaluate("sent('edit.steps').length") == n + 1 and await p.evaluate("ids()==='host.output:USB DAC|common.last|open:resolve'")
    # 손잡이에 얹혀만 있는 손은 다른 손잡이를 막지 않는다. 떼어도 아무것도 옮기지 않는다.
    one, two = (*(await middle('.step-grip'))[:2], 14, 0), (await middle('.step-item:last-child .step-grip'))[:2]
    await touch('Start', one); await touch('Start', one, (*two, 14, 1))
    for i in (1, 2, 3): await touch('Move', one, (two[0], two[1] + (one[1] - two[1]) * i / 3, 14, 1))
    await touch('End', (two[0], one[1], 14, 1)); await touch('End')
    assert await p.evaluate("sent('edit.steps').length") == n + 2 and await p.evaluate("ids()==='common.last|open:resolve|host.output:USB DAC'"), '손잡이에 얹힌 손이 다른 손잡이를 막았다'
    await p.evaluate("""()=>{
          setList(['resolve.marker','open:resolve']);
          editDeck.slots[10].steps[0].reason={code:'step_order',params:{app:'Resolve'}};
          patch({deck:editDeck});
        }""")
    assert await p.evaluate("q('.step-item .step-issue').textContent.includes('Resolve')")
    await p.locator('.step-history button').first.click()
    assert await p.evaluate("sent('edit.undo').length===1")
    await p.evaluate("setList(Array(10).fill('host.volume:40'))")
    assert await p.evaluate("q('.step-add').disabled && q('.step-add').innerText.includes('10 / 10')")
    # 넘치는 목록에서 손잡이를 끄는 손은 차례만 옮긴다. 목록이 함께 흐르지 않는다.
    assert await p.evaluate("()=>{const b=q('.sheet-body');setList(Array.from({length:10},(_,i)=>'host.volume:'+(i===3?0:40)));b.scrollTop=60;return b.scrollTop===60}"); await p.wait_for_timeout(300)
    x, y, *_ = await middle('.step-item:nth-child(4) .step-grip'); _, end, *_ = await middle('.step-item:nth-child(6) .step-grip')
    await touch('Start', (x, y))
    for i in range(1, 5): await touch('Move', (x, y + (end - y) * i / 4))
    assert await p.evaluate("q('.sheet-body').scrollTop") == 60, '손잡이를 끄는 손이 목록을 밀었다'
    await touch('End'); assert await p.evaluate("ids().split('|').indexOf('host.volume:0')") == 5
    # 손잡이를 목록 끝으로 가져가면 목록이 끝까지 흐르고, 끄는 줄은 손가락 밑에 남는다. 다른 손으로 밀어도 그렇다.
    fill = "()=>{const b=q('.sheet-body');setList(Array.from({length:10},(_,i)=>'host.volume:'+(i===1?0:40)));b.scrollTop=0;return [b.getBoundingClientRect().bottom-8,b.scrollHeight-b.clientHeight]}"
    seat = lambda: p.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(q('.sheet-body').scrollTop))))")
    edge, far = await p.evaluate(fill); assert far > 200, far; await p.wait_for_timeout(300); x, y, *_ = await middle('.step-item:nth-child(2) .step-grip')
    thumb = (*(await middle('.step-item:nth-child(3) .step-edit'))[:2], 14, 1); await touch('Start', (x, y, 14, 0)); await touch('Start', (x, y, 14, 0), thumb)
    for i in range(1, 6): await touch('Move', (x, y, 14, 0), (thumb[0], thumb[1] - 12 * i, 14, 1)); await p.wait_for_timeout(8)
    assert await seat() > 40 and not await p.evaluate("q('.step-drag,.step-drop')||q('.step-item:nth-child(2)').style.getPropertyValue('--shift-step')"), '손잡이에 얹힌 손이 줄을 옮겼다'; await p.wait_for_timeout(120); await touch('End', (thumb[0], thumb[1] - 60, 14, 1))
    # 손가락 밑에는 이제 다른 줄이 있다. 그대로 끌어도 닿았던 줄이 딸려 오지 않는다.
    n = await p.evaluate("sent('edit.steps').length")
    for d in (20, 60, 90): await touch('Move', (x, y + d, 14, 0)); await p.wait_for_timeout(8)
    assert not await p.evaluate("q('.step-drag,.step-drop')"), '흘러간 줄이 집혔다'; await touch('End'); assert await p.evaluate("sent('edit.steps').length") == n, '흘러간 줄을 옮겼다'
    # 집은 다음에는 다른 손으로 밀어도 줄이 손가락 밑에 남는다.
    await p.evaluate(fill); await p.wait_for_timeout(300); await touch('Start', (x, y, 14, 0)); hold = (x, y + 20, 14, 0); await touch('Move', hold); await touch('Start', hold, thumb)
    for i in range(1, 6): await touch('Move', hold, (thumb[0], thumb[1] - 12 * i, 14, 1)); await p.wait_for_timeout(8)
    assert await seat() > 40; at = (await middle('.step-item:nth-child(2) .step-grip'))[1]; assert abs(at - y - 20) < 2, ('다른 손이 민 목록이 끄는 줄을 데려갔다', at, y + 20)
    await p.wait_for_timeout(120); await touch('End', (thumb[0], thumb[1] - 60, 14, 1)); await touch('Move', (x, edge, 14, 0)); now = 0
    for _ in range(60):
        now = await seat(); at = (await middle('.step-item:nth-child(2) .step-grip'))[1]; assert abs(at - edge) < 2, ('흐르는 목록이 끄는 줄을 데려갔다', at, edge)
        if now > far - 1: break
        await p.wait_for_timeout(50)
    assert now > far - 1, ('끄는 줄로 목록의 끝까지 갈 수 없다', now, far); await p.wait_for_timeout(150); assert await seat() < far + 1, '목록이 끝을 지나 흐른다'
    await touch('End'); assert await p.evaluate("ids().split('|').indexOf('host.volume:0')") == 9
    # 테두리를 조금 지나서 떼어도 놓일 자리가 보이는 동안에는 거기 놓인다. 더 나가면 놓일 자리도 사라지고 줄은 제자리다.
    low, side = await p.evaluate("(()=>{const b=q('.sheet-body').getBoundingClientRect();return [b.bottom,b.left]})()")
    for spots, lands in ((((x, low + 30),), 9), (((side - 30, None),), 3), (((side - 30, None), (side - 60, None)), None), (((x, low + 30), (x, low + 52)), None)):
        await p.evaluate(fill); await p.wait_for_timeout(300); (x, y, *_), (_, there, *_) = await middle('.step-item:nth-child(2) .step-grip'), await middle('.step-item:nth-child(4) .step-grip'); n = await p.evaluate("sent('edit.steps').length")
        await touch('Start', (x, y)); await touch('Move', (x, y + 20))
        for sx, sy in spots:
            await touch('Move', (sx, sy or there))
            for _ in range(60):
                if not sy or await seat() > far - 1: break
                await p.wait_for_timeout(50)
        await seat(); mark = await p.evaluate("(()=>{const m=q('.step-drop');return m?+m.dataset.index:null})()"); assert mark == lands, ('놓일 자리', spots, mark, lands)
        await touch('End'); assert await p.evaluate("sent('edit.steps').length") == n + (lands is not None), spots
        if lands is not None: assert await p.evaluate("ids().split('|').indexOf('host.volume:0')") == lands, spots
    # 손가락이 끄는 줄을 마우스의 누름이 놓치게 하지 않는다.
    await p.evaluate(fill); await p.wait_for_timeout(300); (x, y, *_), (mx, my, *_), (_, end, *_) = await middle('.step-item:nth-child(2) .step-grip'), await middle('.step-item:nth-child(5) .step-grip'), await middle('.step-item:nth-child(4) .step-grip')
    n = await p.evaluate("sent('edit.steps').length"); await touch('Start', (x, y)); await touch('Move', (x, y + 20)); await p.mouse.move(mx, my); await p.mouse.down(); await p.mouse.move(mx, my + 30); await p.mouse.up()
    assert await p.evaluate("q('.step-drag')?.dataset.index==='1'&&qa('.step-drag').length===1"), '마우스가 손가락의 줄을 빼앗았다'
    await touch('Move', (x, end)); await touch('End'); assert await p.evaluate("sent('edit.steps').length") == n + 1 and await p.evaluate("ids().split('|').indexOf('host.volume:0')") == 3
    # 끄는 동안 목록이 새로 그려지면 흐르던 것도 그친다. 막 나타난 줄은 바로 집히지 않는다.
    await p.evaluate("setList(['host.volume:0'])"); await p.wait_for_timeout(300)
    edge, far = await p.evaluate(fill); x, y, *_ = await middle('.step-item:nth-child(2) .step-grip')
    await touch('Start', (x, y)); await touch('Move', (x, y + 20)); await touch('Move', (x, y + 60)); assert not await p.evaluate("q('.step-drag')"), '막 나타난 줄이 집혔다'; await touch('End')
    await p.wait_for_timeout(300); x, y, *_ = await middle('.step-item:nth-child(2) .step-grip')
    await touch('Start', (x, y)); await touch('Move', (x, y + 20)); await touch('Move', (x, edge)); await p.wait_for_timeout(120); assert await seat() > 0
    await p.evaluate("setList(Array(10).fill('host.volume:40'))"); there = await seat(); await p.wait_for_timeout(150); assert await seat() == there, '사라진 줄이 목록을 흐르게 한다'; await touch('End')
    # 짧은 목록에서 줄을 옮긴 다음 목록이 길어졌다. 옮기던 때의 끝이 남아 있지 않다.
    await p.evaluate("setList(['host.volume:0','host.volume:40'])"); await p.wait_for_timeout(300); (x, y, *_), (_, end, *_) = await middle('.step-grip'), await middle('.step-item:last-child .step-grip')
    await touch('Start', (x, y)); await touch('Move', (x, (y + end) / 2)); await touch('Move', (x, end)); await touch('End'); assert await p.evaluate("ids()==='host.volume:40|host.volume:0'")
    await p.evaluate(fill); await p.wait_for_timeout(300); x, y, *_ = await middle('.step-item:nth-child(3) .step-edit'); await touch('Start', (x, y, 14))
    for i in range(1, 7): await touch('Move', (x, y - 20 * i, 14)); await p.wait_for_timeout(8)
    assert abs(await seat() - 112) < 1.5, ('짧던 때의 끝이 남았다', await seat()); await p.wait_for_timeout(80); await touch('End')
    # 끌던 손가락이 손바닥으로 자라면 줄을 도로 놓는다.
    await p.evaluate("q('.sheet-body').scrollTop=0"); await p.wait_for_timeout(200); x, y, *_ = await middle('.sheet-header')
    for _ in range(3): await touch('Start', (x - 60, y, 20)); await touch('End')      # 이 기기의 손가락 크기를 배운다
    n = await p.evaluate("sent('edit.steps').length"); (x, y, *_), (_, end, *_) = await middle('.step-item:nth-child(2) .step-grip'), await middle('.step-item:nth-child(4) .step-grip')
    await touch('Start', (x, y, 20)); await touch('Move', (x, y + 20, 20)); await touch('Move', (x, end - 4, 20)); await seat(); assert await p.evaluate("!!q('.step-drag')")
    await touch('Move', (x, end, 80)); await seat(); assert not await p.evaluate("q('.step-drag,.step-drop')"), '손바닥이 줄을 끌고 있다'; await touch('End'); assert await p.evaluate("sent('edit.steps').length") == n, '손바닥이 줄을 옮겼다'
    await p.evaluate("setList(Array(10).fill('host.volume:40'))")
    await p.locator('.step-edit').first.click()
    await p.locator('[data-value="host.volume:0"]').click()
    assert await p.evaluate("ids().startsWith('host.volume:0|host.volume:40') && sent('edit.steps').at(-1).steps.length===10")
    await p.evaluate("setList(['host.volume:0'])")
    await p.locator('.style-steps').click()
    await p.locator('.sequence-options .line button').first.click()
    assert not await p.locator('.edit-apply').is_visible()
    await p.keyboard.press('Escape')
    assert await p.locator('.sheet-header .edit-apply').is_visible()
    await p.locator('.sequence-options input').fill('수정 중')
    await p.evaluate("patch({edit:editState,deck:editDeck})")
    await p.locator('.sheet-header .edit-apply').click()
    assert await p.evaluate("sent('edit.style').at(-1).label==='수정 중' && !sent('edit.gesture').length")
    assert not await p.locator('.edit-apply').is_visible()
    # 기호 고르기의 '이전'을 두드린 손은 그 앞의 판까지 나가지 않는다. 같은 자리에 이름이 같은 다른 '이전'이 온다.
    await p.evaluate("setList(['host.volume:0'])"); await p.locator('.style-steps').click(); await p.locator('.sequence-options .line button').first.click(); await p.wait_for_timeout(300)
    x, y, *_ = await middle('.sequence-options .previous'); inside = "[!!q('.sequence-options .previous'),!!q('.sequence-options input'),!!q('.step-list')].join()"; back = "([x,y])=>!!document.elementFromPoint(x,y).closest('.previous')"
    for _ in range(3): await touch('Start', (x, y, 14)); await p.wait_for_timeout(20); await touch('End'); assert await p.evaluate(back, [x, y]) and await p.evaluate(inside) == 'true,true,false', ('이전을 두드린 손이 두 단계를 나갔다', await p.evaluate(inside)); await p.wait_for_timeout(50)
    await p.wait_for_timeout(300); await touch('Start', (x, y, 14)); await p.wait_for_timeout(20); await touch('End'); assert await p.evaluate(inside) == 'false,false,true', await p.evaluate(inside)
    # 직접 고른 기호는 연속 동작이 본래 쓰는 것이라도 기본 기호로 되돌릴 수 있다.
    plain = p.get_by_role('button',name='기본 아이콘',exact=True)
    for own in ('star', 'sequence'):
        await p.evaluate("own=>setList(['host.volume:0'],{icon:own,own:{icon:own}})", own)
        await p.locator('.style-steps').click()
        await p.locator('.sequence-options .line button').first.click()
        assert await plain.get_attribute('aria-pressed') == 'false'
        await plain.click()
        await p.locator('.sheet-header .edit-apply').click()
        assert await p.evaluate("sent('edit.style').at(-1).icon==='' && !('label' in sent('edit.style').at(-1))")
    await p.locator('.step-edit').first.click()
    await p.locator('.step-tools .danger').click()
    assert await p.evaluate("ids()==='' && !sent('edit.assign').length")
    await p.evaluate("""()=>{Object.assign(editDeck.slots[10],{actionId:null,steps:null,state:'empty',icon:'',label:{ko:'',en:''}});patch({deck:editDeck})}""")
    assert await p.evaluate("shown()==='11' && original[10].matches('.vacant.selected')")
    await p.close()
    print('연속 동작 회귀 · 누름과 중단, 남은 시간, 고정 격자, 단계 전용 목록, 터치와 키보드로 편집, 목록 끝으로 끌기, 열 단계 한도 통과')


async def import_preview(ctx):
    p = await ctx.fresh()
    await p.emulate_media(reduced_motion='reduce')
    await p.evaluate("""data=>{
          window.file=data;
          window.choose=()=>qa('.import-option').map(b=>b.ariaChecked==='true');
          window.answer=()=>sent('import.apply').at(-1);
          patch({incoming:file});
        }""",ctx.mock['preview'])
    assert await p.evaluate("""()=>q('.sheet').ariaModal==='true' && choose().join()==='false,true,true,true' &&
          qa('.import-layout').length===3 && qa('.import-keys li:not(.import-rest)').length===20 &&
          qa('.import-rest').every((v,i)=>v.innerText.includes([1,5][i])) && q('.import-replace') && q('.import-add') &&
          q('.import-shortcuts').innerText.includes('Ctrl+Shift+Y') && q('.import-summary').innerText.includes('Affinity') &&
          q('.import-summary').innerText.includes('이미 일치합니다') && q('.import-settings').innerText.includes('115%')""")
    await ctx.clean(p)
    await p.locator('.import-option').nth(0).press('Space')
    await p.locator('.import-option').nth(1).tap()
    await p.locator('.import-settings .import-option').tap()
    await p.evaluate("patch({incoming:{...file,layouts:[file.layouts[1],file.layouts[0]]}})")
    assert await p.evaluate("choose().join()==='false,true,false' && !sent('import.apply').length")
    await p.locator('.import-apply').tap()
    assert await p.evaluate("answer().layouts.join()===file.layouts[0].id && !answer().prefs && !sent('import.cancel').length")
    await p.evaluate("patch({incoming:null,notice:{id:'undo',action:{id:'u',label:{ko:'되돌리기',en:'Undo'}},tone:'info',text:{ko:'가져옴',en:'Imported'},ttlMs:0}})")
    await p.locator('.notice .solid').tap()
    assert await p.evaluate("sent('notice.action').at(-1).id==='u' && q('.sheet').hidden")
    await p.evaluate("patch({incoming:file,notice:null})")
    assert await p.evaluate("choose().join()==='false,true,true,true'")
    await p.evaluate("qa('.import-option').filter(b=>b.ariaChecked==='true').forEach(b=>b.click())")
    assert await p.locator('.import-apply').is_disabled()
    await p.locator('.import-settings .import-option').click()
    await p.locator('.import-apply').click()
    assert await p.evaluate("answer().prefs && !answer().layouts.length")
    await p.evaluate("patch({incoming:null})")
    # 판 곁을 짚은 손과 얹었다 뗀 손은 고르던 것을 닫지 않는다. 다른 판과 같다.
    await p.evaluate("patch({incoming:file})")
    touch, _ = await fingers(p)
    for x, y in ((1100,400), (1022,508), (700,30), (20,790)):
        for radius, rest in ((14, 60), (50, 600)):
            await touch('Start', (x, y, radius)); await p.wait_for_timeout(rest); await touch('End')
        await p.mouse.click(x, y)
    await p.wait_for_timeout(60)
    assert await p.evaluate("!sent('import.cancel').length && !q('.sheet').hidden && !sent('volume').length && !sent('capture').length && !sent('mute').length"), '판 곁에 닿은 손이 일했다'
    for i,how in enumerate(['back','close']):
        await p.evaluate("""kind=>{
              const empty={layouts:[],prefs:{},left:[],same:0};
              patch({incoming:kind===0?{...empty,same:3}:{...empty,left:file.left}});
            }""",i)
        assert await p.locator('.sheet button:visible').count()==1
        assert ('3개' if i==0 else 'Affinity') in await p.locator('.sheet-body').inner_text()
        if how=='back':
            await p.keyboard.press('Escape')
        else:
            await p.locator('.sheet-header .tool').tap()
        assert await p.evaluate("sent('import.cancel').length") == i+1
        await p.evaluate("patch({incoming:null})")
    assert await p.evaluate("sent('import.apply').length===2 && !sent('volume').length")
    await p.close()
    print('가져오기 회귀 · 덮어쓰기 선택, 키와 설정 미리보기, 재연결, 선택한 배열과 설정만 넣기, 두 가지 취소와 되돌리기, 판 곁에 얹힌 손 통과')
