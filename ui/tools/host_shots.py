"""오프라인 체험판에서 컴퓨터 창과 등록의 보조 견본을 찍는다. 전체 여정은 journey.py --shots."""
from pathlib import Path

from playwright.sync_api import sync_playwright

UI = Path(__file__).resolve().parents[1]
COMPUTER = [
    ('overview', 'overview&theme=light&material=1', 980, 700),
    ('elsewhere', 'elsewhere&theme=dark&os=macos&material=1', 980, 700),
    ('permissions', 'permissions&theme=light&material=1&lang=en', 720, 560),
    ('qr', 'qr&theme=light&material=1', 980, 700),
    ('pair-compare', 'pair-compare&theme=dark', 980, 700),
    ('conflict', 'shortcutConflict&theme=dark&lang=en', 720, 560),
    ('links', 'links&theme=light&material=1', 1100, 800),
    ('apps', 'manyApps&theme=dark&material=1', 980, 700),
    ('shortcuts', 'manyShortcuts&theme=light&lang=en', 980, 700),
    ('monitor', 'monitor&theme=dark&os=macos&material=1', 980, 700),
    ('settings', 'settings&theme=light', 980, 700),
    ('log', 'logPreview&theme=dark', 980, 700),
    ('high-contrast', 'permissions&theme=dark&lang=en&material=1', 720, 560),
    ('confirm', 'confirm&key=F13&theme=dark&material=1', 460, 420),
    ('compare', 'compare&theme=dark&material=1', 460, 420),
    ('matched', 'matched&theme=light&material=1', 460, 420),
    ('recorder', 'captured&theme=light&os=macos&material=1', 460, 420),
    ('rejected', 'rejected&theme=dark', 460, 420),
]
SETUP = [
    ('portrait', 'first&theme=light', 800, 1280),
    ('phone', 'pair-compare&theme=dark&lang=en&scale=1.5', 390, 844),
    ('camera-denied', 'pair-failed&theme=light', 1280, 800),
    ('expired', 'pair-expired&theme=dark', 1280, 800),
    ('flat', 'pair-choose&theme=light', 1280, 800),
    ('high-contrast', 'pair-done-one&theme=dark', 1024, 640),
    ('switching', 'switching&theme=light&scale=1.5&lang=en', 1024, 640),
    ('failure', 'waiting&theme=dark', 1280, 800),
]


def capture(browser, group, name, query, width, height):
    host = group == 'computer'
    page = browser.new_page(viewport={'width': width, 'height': height}, device_scale_factor=1.5,
                            has_touch=not host, forced_colors='active' if name == 'high-contrast' else 'none',
                            contrast='more' if name == 'flat' else 'no-preference', reduced_motion='reduce',
                            color_scheme='dark' if 'theme=dark' in query else 'light')
    errors = []
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: errors.append(str(e)))
    file = 'Computer.html' if host else 'Tablet.html'
    page.goto((UI / 'dist/demo' / file).as_uri() + '?scene=' + query)
    page.evaluate('document.fonts.ready')
    if width == 460:
        height = page.locator('main.overlay').evaluate("""m=>{
          m.style.height='auto'; const h=m.scrollHeight; m.style.height=''; return h;
        }""")
        assert 0 < height <= 420
        page.set_viewport_size({'width': width, 'height': height})
    if name == 'apps':
        page.locator('.layouts input').fill('19')
    if name == 'shortcuts':
        page.locator('.shortcuts input').fill('Ctrl+Shift')
    if name == 'flat':
        assert page.locator('html.glass').count() == 0
    page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
    out = UI / 'shots' / group / (name + '.png')
    out.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=out, animations='disabled')
    page.close()
    assert not errors, (name, errors)


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        try:
            for shot in COMPUTER:
                capture(browser, 'computer', *shot)
            for shot in SETUP:
                capture(browser, 'setup', *shot)
        finally:
            browser.close()
    print(f'컴퓨터 {len(COMPUTER)}장 · 등록 보조 견본 {len(SETUP)}장')
