"""tools/mock.mjs의 실제 배열을 모의 네이티브 통로에 넣어 유리의 움직임을 본다."""
import argparse
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

from check import LOCATE, MASK, RESTORE, ROOT, SHOTS, lowest_percent
from regression import BRIDGE


def lead_ratio(page):
    """앱을 넘길 때 강조 키의 채움과 잉크가 같은 프레임에 바뀌는지 본다."""
    box = page.locator('.cap.lead').bounding_box()
    data = page.evaluate(LOCATE)
    names = [b for b in data['boxes'] if b[0].startswith('label ') and
             box['x'] <= b[1] < box['x'] + box['width'] and box['y'] <= b[2] < box['y'] + box['height']]
    if not names:
        raise ValueError('강조 키의 이름을 찾지 못했습니다.')
    page.evaluate(MASK)
    try:
        image = np.asarray(Image.open(BytesIO(page.screenshot(scale='css'))).convert('RGB'))
    finally:
        page.evaluate(RESTORE)
    return min(lowest_percent(image, name) for name in names)


def sequence(page, url, mock, theme):
    state = mock['s']
    state['prefs']['theme'] = theme
    first, second = [host['id'] for host in state['hosts']]

    def deck(host, palette):
        item = next(p for p in mock['pages'] if p['hostId'] == host and p['app']['palette'] == palette)
        return dict(item, cause='followed')

    def capture(ms, expected):
        # 브라우저의 CSS 애니메이션은 모의 시계와 별도로 진행된다.
        start_time = perf_counter()
        page.clock.run_for(ms)
        page.wait_for_timeout(max(0, ms - (perf_counter() - start_time) * 1000))
        phase, on = page.evaluate("""() => [q('.deck').dataset.route,
            Math.max(...qa('.cap').map(k => +getComputedStyle(k).getPropertyValue('--on')))]""")
        if on != expected:
            raise ValueError(f'유리 상태 {phase} · 기대 {expected}, 실제 {on}')
        return Image.open(BytesIO(page.screenshot(scale='css'))).convert('RGB')

    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    page.clock.install(time=now)
    page.clock.pause_at(now + timedelta(seconds=2))
    page.add_init_script(BRIDGE)
    page.goto(url)
    page.evaluate('patch', state)
    page.evaluate('document.fonts.ready')
    page.wait_for_timeout(240)
    start = capture(700, 1)
    if not page.evaluate("document.documentElement.classList.contains('glass')"):
        raise ValueError('유리가 꺼져 있습니다.')
    cell = mock['roles']['taps'][0]
    rect = page.locator(f'.cap[data-cell="{cell}"]').bounding_box()
    page.mouse.move(rect['x'] + rect['width'] * .67, rect['y'] + rect['height'] * .58)
    page.mouse.down()
    held = capture(32, 1)
    if not page.locator('.cap[data-pressed]').count():
        raise ValueError('누름을 인식하지 못했습니다.')
    page.mouse.move(1, 1)
    page.mouse.up()
    release = capture(72, 1)
    rest = capture(590, 1)

    hold = page.locator(f'.cap[data-cell="{mock["roles"]["held"]}"]')
    long_rect = hold.bounding_box()
    page.mouse.move(long_rect['x'] + long_rect['width'] * .54, long_rect['y'] + long_rect['height'] * .42)
    page.mouse.down()
    pour = [capture(t, 1) for t in (95, 155, 175)]
    if hold.get_attribute('data-pressed') != 'hold':
        raise ValueError('길게 누르기를 인식하지 못했습니다.')
    # 기호와 이름이 닿지 않는 키 왼쪽에서 아래로부터 실제로 차오르는지 확인한다.
    x, y = round(long_rect['x'] + 32), round(long_rect['y'] + .52 * long_rect['height'])
    samples = [np.asarray(im.crop((x-5, y-5, x+5, y+5))).mean(axis=(0, 1)) for im in pour]
    if np.max(np.abs(samples[2] - samples[0])) < 10:
        raise ValueError('길게 누를 때 채움이 보이지 않습니다.')
    page.mouse.move(1, 1)
    page.mouse.up()
    capture(560, 1)

    # 280ms의 타이머와 다음 페인트 사이의 중간 DOM을 강제로 찍지 않도록
    # Playwright의 16ms 프레임 경계에 전환을 맞춘다.
    page.clock.run_for(16 - int(page.evaluate('performance.now()')) % 16)
    page.evaluate('patch', {'deck': deck(first, 'violet')})
    ratios = []
    page.clock.run_for(16)
    ratios.append(lead_ratio(page))
    early = capture(64, .5)
    ratios.append(lead_ratio(page))
    middle = capture(160, .5)
    ratios.append(lead_ratio(page))
    page.clock.run_for(48)
    ratios.append(lead_ratio(page))
    page.clock.run_for(48)
    ratios.append(lead_ratio(page))
    arrived = capture(432, 1)
    ratios.append(lead_ratio(page))
    print(theme, '전환 후 16, 80, 240, 288, 336, 768 ms의 강조 이름 대비', np.round(ratios, 2))

    route = state['route']
    page.evaluate('patch', {'route': dict(route, phase='switching', target=None, expected=second, epoch=2)})
    melt = capture(106, 0)
    off = capture(870, 0)
    page.evaluate('patch', {'route': dict(route, target=second, epoch=3), 'deck': deck(second, 'rose')})
    form = capture(154, .5)
    end = capture(610, 1)
    page.locator('.tools .settings').evaluate('button => button.click()')
    opening = capture(96, 0)
    sheet = capture(550, 0)
    if not page.locator('.sheet').is_visible():
        raise ValueError('설정 판이 열리지 않았습니다.')
    page.keyboard.press('Escape')
    closed = capture(540, 1)
    long_focus = (round(long_rect['x'] - 156), round(long_rect['y'] - 78))
    focus = (round(rect['x'] - 20), round(rect['y'] - 78))
    return min(ratios), [
        (['누르기 전', '누르는 중', '손을 뗀 직후', '복원'], [start, held, release, rest], focus),
        (['길게 누르기 전', '95 ms', '250 ms', '425 ms'], [rest, *pour], long_focus),
        (['앱 전환 전', '새 배열', '빛이 바뀌는 중', '전환 후'], [rest, early, middle, arrived], (0, 0)),
        (['유리가 걷히는 중', '이동 중', '다시 맺히는 중', '도착'], [melt, off, form, end], (0, 0)),
        (['설정 열기 전', '판이 맺히는 중', '설정', '설정 닫기'], [end, opening, sheet, closed], (470, 33)),
    ]


def proof(rows, theme):
    board = Image.new('RGB', (2048, 368 * len(rows) + 8), '#f2f3f6')
    text = ImageDraw.Draw(board)
    font = ImageFont.truetype(str(ROOT.parent / 'assets/fonts/Pretendard-SemiBold.otf'), 22)
    for row, (labels, screens, (left, top)) in enumerate(rows):
        x, y = max(0, min(790, left)), max(0, min(490, top))
        for col, (label, frame) in enumerate(zip(labels, screens)):
            origin = (20 + 506 * col, 12 + row * 368)
            text.text(origin, label, fill='#242634', font=font)
            if row < 2:
                view = frame.crop((x, y, x + 490, y + 310))
            else:
                view = frame.resize((490, 306), Image.Resampling.LANCZOS)
            board.paste(view, (origin[0], origin[1] + 37))
    SHOTS.mkdir(parents=True, exist_ok=True)
    board.save(SHOTS / f'motion-{theme}.png')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--demo', type=Path, default=ROOT / 'dist/demo/Tablet.html')
    args = cli.parse_args()
    mock = json.load(sys.stdin)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        lows = []
        for theme in ('dark', 'light'):
            page = browser.new_page(viewport=dict(width=1280, height=800), device_scale_factor=1.5,
                                    has_touch=True, offline=True)
            ratio, rows = sequence(page, args.demo.resolve().as_uri(), mock, theme)
            lows.append(ratio)
            proof(rows, theme)
            page.close()
            print(theme, '누름 · 앱 전환 · 컴퓨터 전환 기록')
        browser.close()
        if min(lows) < 7:
            raise SystemExit(f'전환 중 강조 이름 대비 {min(lows):.2f} < 7')
