"""단일 파일 체험판에서 실제 버튼과 폼, 키보드로 이어지는 과정을 확인한다."""
import asyncio
from pathlib import Path
import hands

UI = Path(__file__).resolve().parents[1]


async def journey(browser, errors, proofs=None):
    async def new_page(host=False):
        page = await browser.new_page(has_touch=not host, device_scale_factor=1.5 if not host else 1,
                                      viewport=dict(width=720 if host else 1280, height=560 if host else 800))
        page.set_default_timeout(3200)
        page.on('pageerror', lambda e: errors.append((page.url, str(e))))
        page.on('console', lambda m: errors.append((page.url, m.text)) if m.type == 'error' else None)
        return page

    async def scene(page, name, host=False):
        file = 'Computer.html' if host else 'Tablet.html'
        await page.goto((UI / 'dist/demo' / file).as_uri() + '?scene=' + name)
        await page.evaluate('document.fonts.ready')

    async def tablet():
        page = await new_page()
        async def tap(label):
            control = page.get_by_role('button', name=label, exact=True)
            if await control.count():
                await control.first.tap()
            else:
                await page.get_by_text(label, exact=True).first.tap()
        await scene(page, 'manualTabs')
        await page.wait_for_timeout(330)
        await tap('키 편집')
        caps=page.locator('.cap')
        # 앞면이 바뀌어도 버튼은 재사용한다. 투명해진 이전 각인은 검사 대상이 아니다.
        async def active_label(cap):
            labels = await cap.evaluate("""n=>Array.from(n.querySelectorAll('.key-face'))
              .filter(v=>getComputedStyle(v).opacity==='1').map(v=>v.querySelector('.label').innerText)""")
            assert len(labels) == 1, labels
            return labels[0]
        await caps.first.tap()
        await page.get_by_label('이름',exact=True).fill('테스트')
        await tap('적용')
        assert await active_label(caps.first) == '테스트'
        await page.locator('footer').get_by_label('되돌리기').tap()
        assert await active_label(caps.first) == '이동'
        await page.locator('footer').get_by_label('다시 실행').tap()
        assert await active_label(caps.first) == '테스트'
        await tap('메시 편집')
        assert await page.locator('main.editing').count() == 1
        await tap('오브젝트')
        await caps.first.drag_to(caps.nth(1))
        assert await active_label(caps.nth(1)) == '테스트'
        await tap('저장')
        await tap('앱 보관함')
        current_app = page.locator('.app-catalog .line').first
        more = current_app.get_by_role('button', name='더 보기', exact=True)
        exclude = current_app.get_by_role('button', name='보관', exact=True)
        await more.tap()
        await exclude.tap()
        await page.locator('.sheet-notice').get_by_text('되돌리기',exact=True).tap()
        # 보관 상태가 바뀌면 새 행의 더 보기는 다시 닫혀 있다.
        await more.tap()
        assert await exclude.is_visible()
        await page.locator('.sheet-header button').last.tap()
        await page.locator('.ports button.host').nth(1).tap()
        await page.locator('.ports .active').filter(has_text='MacBook').wait_for()
        await page.wait_for_timeout(300)
        await page.locator('.drawer-toggle').tap()
        await page.locator('.rail:not([inert])').wait_for()
        assert await page.locator('.volume-number').inner_text() == '28%'
        await scene(page,'late')
        await page.wait_for_timeout(300)
        await page.locator('.drawer-toggle').tap()
        await page.locator('.rail:not([inert])').wait_for()
        assert await page.get_by_role('slider', name='음량').is_disabled()
        await page.locator('.output').tap()
        await tap('Studio Pro')
        assert await page.locator('.output-name').inner_text() == 'Studio Pro'
        assert await page.locator('.volume-number').inner_text() == '64%'
        await scene(page,'controlling')
        await page.locator('.ports button.host').nth(1).tap()
        await page.locator('.ports button.host[aria-pressed=true]').filter(has_text='MacBook').wait_for()
        assert await page.locator('[data-route=controlling]').count()==1
        await scene(page,'states')
        await hands.looked(page)
        # aria-disabled인 키에서도 사용자가 만진 좌표로 잠금 이유를 읽을 수 있어야 한다.
        await page.touchscreen.tap(125,254)
        assert await page.locator('.toast').is_visible()
        await scene(page,'unregistered')
        await tap('이 앱 추가')
        assert not await page.get_by_text('이 앱 추가',exact=True).count()
        # 이름을 정해 둔 연속 동작은 단계를 지워도 그 이름이 남는다. 기본 이름으로 돌리면 남은 단계를 따른다.
        await scene(page,'sequence-edit')
        steps=page.locator('[data-cell="11"]')
        named=await active_label(steps)
        await steps.tap()
        await page.locator('.step-edit').last.tap()
        await page.locator('.step-tools .danger').tap()
        assert await page.locator('.step-item').count() == 3 and await active_label(steps) == named
        await page.locator('.style-steps').tap()
        await tap('기본 이름으로')
        await tap('적용')
        assert await active_label(steps) == 'DaVinci Resolve 외 2개' != named
        await scene(page,'away')
        await tap('돌아가기')
        assert not await page.get_by_text('돌아가기',exact=True).count()
        async def capture(name, delay=370):
            if proofs:
                await page.wait_for_timeout(delay)
                await page.screenshot(path=proofs / (name + '.png'))
        await scene(page,'unpaired&theme=dark')
        assert await page.locator('.sample-key[data-glass=key]').count() == 12
        await capture('01-first')
        await tap('QR 코드 스캔')
        assert await page.locator('.scanner .sample-monitor').is_visible()
        await capture('03-scan')
        await tap('가까운 컴퓨터에서 고르기')
        assert not await page.locator('.scanner').count()
        await tap('취소')
        paired = 0
        for label in ['가까운 컴퓨터 찾기','Windows','같습니다','마치기','설정','컴퓨터 등록','MacBook','같습니다']:
            await tap(label)
            if label in ('Windows','MacBook'):
                await capture('04-connecting' if not paired else '09-connecting', 170)
                await page.locator('.comparison .primary').wait_for()
                await capture('05-compare' if not paired else '10-compare')
            if label == '컴퓨터 등록':
                await capture('08-second')
                assert await page.locator('.position-prompt .mark').inner_text() == '2'
            if label == '같습니다':
                assert await page.locator('.comparison .confirmed').is_visible()
                assert '컴퓨터' in await page.locator('.comparison h2').inner_text()
                assert await page.locator('.comparison .code').inner_text() == '482 913'
                await capture('06-accepted' if not paired else '11-accepted')
                # 상대 기기의 의도적인 2.2초 지연과 동시 화면 캡처를 기다린다.
                await page.locator('.paired').wait_for(timeout=6000)
                await capture('07-first-paired' if not paired else '12-paired')
                paired += 1
        await tap('마치기')
        assert await page.locator('[data-route=controlling]').count()==1
        await page.locator('.wizard').wait_for(state='detached')
        await capture('13-home', 650)
        # 체험판의 CSP 안에서도 동작하도록 문자열 평가 없이 다음 프레임에서 직접 잰다.
        assert await page.locator('.top .ports').evaluate("""async ports=>{
          const end=performance.now()+2000;
          while(ports.style.transform && performance.now()<end)await new Promise(requestAnimationFrame);
          return ports.isConnected && !ports.style.transform && !ports.style.transformOrigin;
        }""")
        await scene(page, 'first&theme=light')
        await page.locator('.sample-keys').tap()
        await page.locator('.wizard').wait_for(state='detached')
        await page.close()
        print('단일 파일 태블릿 · 편집 및 자리 교환, 제외 복원, 컴퓨터 선택, 출력 변경, 앱 추가와 복귀, QR 스캔과 목록 복귀, 2대 등록 통과')

    async def desktop():
        page = await new_page(True)
        async def click(label):
            await page.get_by_text(label,exact=True).first.click()
        await scene(page,'overview',True)
        await click('앱 관리')
        assert await page.locator('.layouts').evaluate('n=>n.getBoundingClientRect().top < innerHeight / 2')
        await click('개요')
        await click('태블릿 입력 잠시 멈추기')
        await click('태블릿 입력 다시 받기')
        await click('태블릿')
        await page.locator('.host-pane button.solid').first.click()
        code = page.locator('.qr')
        assert await code.get_attribute('viewBox')=='-4 -4 29 29'
        await click('체험판에서 연결하기')
        assert await page.locator('.code').inner_text()=='482 913'
        await click('같습니다')
        assert await page.locator('.host-pane .confirmed').is_visible()
        assert '태블릿' in await page.locator('.compare h3').inner_text()
        await page.get_by_text('등록 완료', exact=True).wait_for(timeout=6000)
        await click('앱')
        await click('모두 거절')
        await page.get_by_text('모두 거절',exact=True).wait_for(state='detached')
        await click('상태 표시')
        await click('폴더 추가')
        assert await page.locator('input').count()==2
        await page.get_by_role('button',name='웹 장비 추가',exact=True).click()
        await page.keyboard.type('nas.local:8080')
        await page.keyboard.press('Enter')
        assert await page.locator('.node-list input').last.input_value()=='nas.local:8080'
        await scene(page, 'shortcutConflict', True)
        assert await page.locator('.collision').count() == 1
        await page.locator('.approval-row button').first.click()
        assert not await page.locator('.collision').count()
        await scene(page,'linkSetup',True)
        await click('애드온 설치')
        assert not await page.locator('.integration').first.locator('button').count()
        await click('켜기')
        await click('끄기')
        await page.get_by_role('button',name='애드온 제거',exact=True).wait_for(timeout=5000)
        await scene(page,'myShortcuts',True)
        remove=page.locator('.shortcut button')
        count=await remove.count()
        await remove.first.click()
        await page.locator('dialog .danger').click()
        assert await remove.count()==count-1
        await click('기록')
        await click('기록 내보내기')
        file=await page.locator('.log-preview strong').inner_text()
        await click('저장')
        assert file in await page.locator('.host-notice').inner_text()
        await scene(page,'recorder',True)
        await page.keyboard.press('Control+Shift+L')
        assert await page.locator('.combination').inner_text()=='Ctrl+Shift+L'
        await click('다시 기록')
        await page.keyboard.press('Delete')
        assert await page.locator('.expires').is_disabled()
        await click('다시 기록')
        await page.keyboard.press('Control+K')
        await click('저장')
        await scene(page,'confirm',True)
        assert '공유 키보드로 Shift 키를 누르세요' in await page.locator('.instruction').inner_text()
        await page.keyboard.press('Shift')
        assert await page.locator('main.host').count()==1
        assert '태블릿 입력을 받기 시작했습니다' in await page.locator('.host-notice').inner_text()
        await scene(page, 'compare', True)
        await click('같습니다')
        assert await page.locator('.overlay .confirmed').is_visible()
        await click('다릅니다')
        await page.wait_for_timeout(2350)
        assert '거절됨' in await page.locator('.host-notice').inner_text()
        await page.close()
        print('단일 파일 컴퓨터 · 일시 정지, QR 여백과 번호 비교, 승인 거절, 폴더와 웹, 설치와 켜기·끄기, 단축키 삭제와 기록, 내보내기, Shift 확인 통과')

    await asyncio.gather(tablet(),desktop())

async def standalone(proofs=None):
    if proofs:
        proofs.mkdir(exist_ok=True, parents=True)
    from playwright.async_api import async_playwright
    errors = []
    async with async_playwright() as api:
        browser = await api.chromium.launch(channel='chrome', headless=True)
        try:
            await journey(browser, errors, proofs)
        finally:
            await browser.close()
    if errors:
        raise SystemExit(str(errors[:8]))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--shots', action='store_true', help='첫 화면부터 본 화면까지 같은 세션에서 저장')
    asyncio.run(standalone(UI / 'shots/setup' if parser.parse_args().shots else None))
