"""실제 계약의 다국어 문구와 네이티브가 보내는 부분 상태를 대조한다."""
import asyncio
import json
from pathlib import Path

UI = Path(__file__).resolve().parents[1]
CONTRACT = UI.parent / 'contract'
CODES = json.loads((CONTRACT / 'reasons.json').read_text(encoding='utf8'))['codes']
NATIVE = json.loads((CONTRACT / 'native-text.json').read_text(encoding='utf8'))['text']


def reason(code, lang, **params):
    entry = CODES[code]
    return '. '.join(part[lang].format(**params) for part in (entry['short'], entry['long']) if part)


async def fit_overlay(page):
    # Windows가 실제 창을 맞추는 방식이다. 높이를 복원해도 다시 스크롤이 생기면 안 된다.
    height = await page.locator('main').evaluate("""m=>{
      m.style.height='auto';
      const h=m.scrollHeight;
      m.style.height='';
      return h;
    }""")
    assert 0 < height <= 420, ('작은 창 높이', height)
    await page.set_viewport_size(dict(width=460, height=height))
    assert await page.locator('main').evaluate("""m=>m.scrollHeight<=innerHeight+1 &&
      [...m.querySelectorAll('button')].every(b=>b.getBoundingClientRect().bottom<=innerHeight+1)""")


async def restart(page, host):
    label = NATIVE['restarted'] if host else CODES['restarted']['short']
    bar = page.locator('.host-notice' if host else '.notice')
    notice = dict(id='again', tone='warn', text=label)
    if not host:
        notice.update(action=None, ttlMs=0)
    await page.evaluate("notice=>patch({notice})", notice)
    await page.clock.fast_forward(60000)
    await page.evaluate("patch(window.hostReceive ? {status:s.status} : {route:s.route})")
    assert label['ko'] in await bar.inner_text()
    assert not await page.evaluate("sent('notice.close').length")
    await bar.get_by_role('button', name='닫기', exact=True).click()
    assert await page.evaluate("sent('notice.close').map(e=>e.id)") == ['again']
    # 글은 단추가 아니다. 곁의 단추를 빗맞힌 손에 알림이 사라지지 않는다.
    await bar.locator('.grow').click()
    assert await page.evaluate("sent('notice.close').length") == 1
    await page.evaluate("patch({notice:null})")
    assert not await bar.is_visible() or label['ko'] not in await bar.inner_text()


async def deck_reasons(page, proofs):
    await restart(page, False)
    codes = ['app_busy', 'cal_asleep', 'cal_link_lost', 'released', 'replaced', 'restarted', 'observe_only']
    await page.evaluate("""codes=>{
      const log=codes.map((code,i)=>({id:String(i),at:Date.now(),app:null,label:s.deck.slots[0].label,
        result:'cancelled',hostId:'mac',reason:{code,params:{host:'MacBook'}}}));
      patch({meta:{...s.meta,product:'Test Deck'},log});
      q('.tools .history').click();
    }""", codes)
    for lang in ['ko', 'en']:
        await page.evaluate("lang=>patch({prefs:{...s.prefs,lang}})", lang)
        expected = [reason(code, lang, host='MacBook', product='Test Deck') for code in codes]
        assert await page.locator('.log-line .note').all_text_contents() == expected
    await page.keyboard.press('Escape')
    await page.evaluate("""()=>{
      const slots=s.deck.slots.map((slot,i)=>i ? slot : {...slot,state:'locked',reason:{code:'app_busy'}});
      patch({prefs:s.prefs,deck:{...s.deck,slots}});
    }""")
    assert reason('app_busy', 'ko') in await page.locator('.cap').first.get_attribute('aria-label')
    await page.evaluate("""()=>{
      window.waiting={...s.route,phase:'waiting',target:null,expected:'mac',epoch:2};
      patch({deck:s.deck,log:[],monitor:s.monitor,audio:s.audio,
        route:{...waiting,reason:{code:'observe_only',params:{host:'MacBook',product:'Override'}}}});
    }""")
    assert 'Test Deck' in await page.locator('.gate .note').first.inner_text()
    await page.evaluate("""()=>{
      const current={...waiting,reason:{code:'host_locked',params:{host:'MacBook'}}};
      patch({route:current});
      const buttons=qa('.ports button.host');
      if(!buttons.length || buttons.length!==s.hosts.length)throw Error('컴퓨터 선택');
      const b=buttons.find(node=>!node.disabled);
      b.focus();
      patch({route:{...current,elapsedMs:1200}});
      if(b!==document.activeElement || !b.isConnected)throw Error('대기 중 초점 유지');
    }""")
    assert not await page.locator('.gate .confirmation').count()
    assert await page.locator('.lock-status').is_visible()
    assert await page.locator('.dashboard .cpu').is_visible()
    assert not await page.locator('.dashboard .gpu').is_visible()
    assert not await page.locator('.gate').is_visible()
    await page.close()


async def host_copy(page, audit, proofs):
    await restart(page, True)
    for lang in ['ko', 'en']:
        await page.evaluate("""lang=>{
          window.info={...s.meta,lang,view:'overview',product:'Test Deck'};
          window.statusView={...s.status,control:'elsewhere',reason:{code:'observe_only',params:{host:'Windows'}}};
          patch({meta:info,status:statusView});
        }""", lang)
        assert await page.locator('.host-status h2').inner_text() == NATIVE['tipElsewhere'][lang]
        note = page.locator('.host-status .note')
        assert await note.inner_text() == reason('observe_only', lang, host='Windows', product='Test Deck')
        await page.evaluate("patch({meta:{...info,product:'Updated'}})")
        assert 'Updated' in await note.inner_text()
        await page.evaluate("patch({status:{...statusView,reason:{code:'qr_invalid',params:{product:'Override'}}}})")
        # 상대가 보내는 매개변수로 이 기기의 제품명을 바꿀 수 없다.
        assert await note.inner_text() == reason('qr_invalid', lang, product='Updated')
        assert not await page.evaluate(audit)
    await page.set_viewport_size(dict(width=460, height=420))
    for lang, expected in [('ko', '이 컴퓨터의 키보드로 Shift 키를 누르세요'),
                           ('en', "Press Shift on this computer’s keyboard")]:
        await page.evaluate("""lang=>patch({meta:{...s.meta,window:'overlay',lang},
          confirm:{tablet:'Galaxy Tab A11+',key:'Shift',expiresInMs:20000,shared:false}})""", lang)
        await fit_overlay(page)
        assert await page.locator('.instruction').text_content() == expected
        assert not await page.evaluate(audit)
        if lang == 'ko':
            if proofs: await page.screenshot(path=proofs/'host-confirm-local.png')
    await page.evaluate("""patch({confirm:null,pairing:{...s.pairing,step:'done',qr:null,expiresInMs:null}})""")
    await fit_overlay(page)
    assert page.viewport_size['height'] < 250
    await page.close()


async def apps_and_audio(page, audit, proofs):
    await page.evaluate("""()=>{
      const pin=()=>q('.app-actions .tool');
      const active=pin();
      active.click();
      for(const app of [null,{...s.deck.app,ref:'*'},{...s.deck.app,ref:'common'}]){
        patch({deck:{...s.deck,app}});
        if(pin())throw Error('공통 배열 고정');
      }
      patch({deck:s.deck});
      for(const change of [{foreground:null},{hostId:'mac'},{apps:[]},
        {apps:s.library.apps.map(a=>({...a,state:'excluded'}))}]){
        patch({library:{...s.library,...change}});
        active.click();
        if(pin()||sent('pin').length!==1)throw Error('등록 상태가 다른 앱 고정');
      }
      patch({library:{...s.library,apps:s.library.apps.map(a=>({...a,linkState:null,savedAt:null}))}});
      if(!pin())throw Error('고정 복원');
      q('.tools .library').click();
    }""")
    support = page.locator('.sheet .line .note').first
    assert await support.inner_text() == '앱 연동'
    await page.evaluate("patch({prefs:{...s.prefs,lang:'en'}})")
    assert await support.inner_text() == 'App integration'
    await page.evaluate("patch({library:{...s.library,hostId:'mac'}})")
    await page.keyboard.press('Escape')
    assert await page.evaluate("sent('library.host').at(-1).hostId==='win'")
    await page.evaluate("""()=>{
      window.sound=output=>patch({audio:{...s.audio,token:'next',output}});
      window.connecting={...s.audio.output,state:'connecting',name:null,volume:null,muted:null,
        canVolume:false,canMute:false,choices:s.audio.output.choices.slice(1),reason:{code:'speaker_connecting'}};
      window.absent={...connecting,state:'absent',reason:{code:'speaker_absent'}};
      patch({library:s.library,prefs:s.prefs});
      sound(connecting);
    }""")
    await page.locator('.drawer-toggle').tap()
    await page.locator('.rail:visible:not([inert])').wait_for()
    assert await page.locator('.output-name').inner_text() == reason('speaker_connecting', 'ko')
    for state in ['connecting', 'absent']:
        await page.evaluate("state=>sound(window[state])", state)
        assert await page.evaluate("""q('.mute').disabled && q('.fader input[type=range]').disabled &&
          q('.fader input').valueAsNumber===0 && q('.volume-number').innerText==='—'""")
        # 비활성으로 표시한 곳에도 실제 터치 좌표를 보내 입력 차단을 확인한다.
        await page.locator('.fader').tap(force=True)
        assert not await page.evaluate("sent('volume').length")
        if state == 'absent':
            assert await page.locator('.output-reason').inner_text() == reason('speaker_absent', 'ko')
            if proofs: await page.screenshot(path=proofs/'speaker-absent.png', animations='disabled')
        assert not await page.evaluate(audit)
        await page.locator('.output').tap()
        await page.get_by_role('button', name='Studio Pro').tap()
        assert await page.evaluate("sent('output').at(-1)") == {'t':'output', 'ref':'head', 'token':'next'}
    assert await page.evaluate("sent('output').length") == 2
    await page.wait_for_timeout(300)
    await page.evaluate("sound({...s.audio.output,name:'Studio Pro',shared:false,reason:absent.reason})")
    assert await page.locator('.output-name').inner_text() == 'Studio Pro'
    assert await page.locator('.output-reason').inner_text() == reason('speaker_absent', 'ko')
    await page.locator('.output').tap()
    await page.evaluate("sound({...absent,choices:[]})")
    assert await page.locator('.output').is_disabled() and not await page.locator('.sheet').is_visible()
    await page.wait_for_timeout(300)
    await page.evaluate("sound({...absent,switchable:false})")
    await page.locator('.output').tap()
    await page.locator('.sheet-body').get_by_text('컴퓨터의 소리 설정 열기', exact=True).tap()
    assert await page.evaluate("sent('output.settings').length") == 1
    await page.keyboard.press('Escape')
    await page.set_viewport_size(dict(width=1024, height=640))
    for lang in ['ko', 'en']:
        for scale in [1.3, 1.5]:
            for output in ['connecting', 'absent', 'mutedOutput']:
                await page.evaluate("""([lang,textScale,output])=>{
                  patch({prefs:{...s.prefs,lang,textScale},monitor:s.monitor});
                  const mutedOutput={...s.audio.output,muted:true,reason:absent.reason,
                    name:'DELL U3223QE (NVIDIA High Definition Audio)'};
                  sound(output==='mutedOutput' ? mutedOutput : window[output]);
                }""", [lang, scale, output])
                issues = await page.evaluate(audit)
                assert not issues, (lang, scale, output, issues)
                assert await page.evaluate("""()=>{
                  const rect=x=>q(x).getBoundingClientRect();
                  return rect('.metric-head').top>=rect('.rail').top &&
                    rect('.metric-bottom').bottom<=rect('.job-button').top;
                }"""), (lang, scale, output)
    await page.close()


async def contract_updates(fresh, audit, proofs):
    deck, host, rail = await asyncio.gather(fresh(clock=True), fresh(True, clock=True), fresh())
    await asyncio.gather(deck_reasons(deck, proofs), host_copy(host, audit, proofs), apps_and_audio(rail, audit, proofs))
    print('계약 회귀 · 제품명과 우선값, 새 사유 7개, 재시작 알림 유지, 직접 선택·키보드 구분·창 높이, 제어 상태, 고정·연동·출력과 1024×640 확대 통과')


if __name__ == '__main__':
    from verify import main
    asyncio.run(main('contract'))
