"""기준 태블릿의 실제 렌더. 조작 화면과 비교 화면을 같은 시각에 기록한다."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from sys import argv
from playwright.sync_api import sync_playwright

UI = Path(__file__).resolve().parents[1]
url = (UI / 'dist/demo/Tablet.html').as_uri()
first = dict(blender='controlling', resolve='resolve', chrome='chrome', home='home',
             home_full='home&agents=full', home_unknown='home&agents=unknown', home_stale='home&agents=stale', agents='agents',
             switching='switching', locked='lockedKeys', waiting='lock',
             legends='controlling&legends=1')

def capture(browser, theme, items, now, flat=False):
    folder = UI / 'shots' / ('flat' if flat else '') / theme
    folder.mkdir(parents=True,exist_ok=True)
    page = browser.new_page(viewport=dict(width=1280,height=800), device_scale_factor=1.5, has_touch=True)
    if flat: page.emulate_media(contrast='more')
    # 밝기·재질에 따라 캡처 시간이 달라도 첫 1초의 같은 부하 자료와 같은 시계를 비교한다.
    page.clock.install(time=now)
    page.clock.pause_at(now+timedelta(seconds=2))
    page.on('pageerror',lambda e: print('ERROR',e))
    page.on('console',lambda m: print(m.text) if m.type=='error' else None)
    for name,scene in items.items():
        page.goto(f'{url}?theme={theme}&scene={scene}')
        page.evaluate('document.fonts.ready')
        page.wait_for_timeout(150)
        page.clock.run_for(850)
        if not flat and not page.locator('html.glass').count():
            page.wait_for_timeout(250)
            page.clock.run_for(100)
        assert not page.locator('.cap[data-phase=settling]').count(), (name, theme, '입력 대기 중')
        state = page.evaluate("document.documentElement.classList.contains('glass')")
        assert state != flat, (name, theme, '예상한 재질이 아님')
        page.screenshot(path=folder / (name + '.png'))
    page.close()

if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome')
        now=datetime.now(timezone.utc).replace(second=0,microsecond=0)
        for flat in [True] if '--flat' in argv else [False, True]:
            for theme in ('dark','light'):
                capture(browser, theme, {n:first.get(n,n) for n in argv[1:] if n!='--flat'} or first, now, flat)
        browser.close()
