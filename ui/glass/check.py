"""체험판의 글자를 지우고 각 글자 상자에서 대비가 가장 낮은 1%를 잰다."""
import argparse
from base64 import b64encode
from io import BytesIO
import math
from pathlib import Path
import sys
from time import perf_counter

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

from pack import GRID, ROOT, SPAN, bitmap

sys.path.insert(0, str(ROOT / 'tools'))
from contrast import LOCATE, MASK, RESTORE, light, rim_share


SHOTS = ROOT / 'shots/glass'
SCENES = {
    'amber': 'controlling', 'coral': 'slides', 'rose': 'finalcut', 'violet': 'resolve',
    'blue': 'files', 'cyan': 'vscode', 'green': 'chrome', 'silver': 'home',
}
NAMES = dict(zip(SCENES, ('호박', '산호', '장미', '보라', '파랑', '청록', '초록', '은빛')))
FRAMES = '() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))'


def check_map(demo):
    data = (ROOT / 'src/glass/light.webp').read_bytes()
    if len(data) > 1_200_000 or data[12:16] != b'VP8L':
        raise ValueError('1.2 MB 이내의 무손실 WebP가 필요합니다.')
    rgb = np.asarray(Image.open(BytesIO(data)))
    values = rgb[..., 0].astype('uint16') * 256 + rgb[..., 1]
    if rgb[..., 2].any() or not np.array_equal(values, np.rint(bitmap() * 65535)):
        raise ValueError('원본과 다릅니다. glass/pack.py를 다시 실행하세요.')
    if b64encode(data) not in demo.read_bytes():
        raise ValueError('현재 지도가 체험판에 들어 있지 않습니다. 체험판을 다시 빌드하세요.')
    print(f'{values.shape[1]}×{values.shape[0]} · {len(data):,} B · 16비트 일치')
    w, h = GRID['width'], GRID['height']
    plane = cv2.resize(values.astype('f') / 65535, (round(w * SPAN), round(h * SPAN)))
    shifts = []
    for dx in (-60, -30, 0, 30, 60):
        for dy in (-45, -22, 0, 22, 45):
            x, y = round(w * (SPAN - 1) / 2) + dx, round(h * (SPAN - 1) / 2) + dy
            crop = plane[y:y+h, x:x+w]
            areas = [crop[:276, :370], crop[:276, -370:], crop[-276:, :370], crop[-276:, -370:],
                     crop[262:538, 455:825]]
            shifts.append(np.ptp([a.mean() for a in areas]))
    print(f'네 모서리와 중심의 평균 밝기 차이 · 기본 {shifts[12]:.3f} · 이동 25곳 최대 {max(shifts):.3f}')


def open_scene(page, url, scene, theme, palette):
    page.goto(f'{url}?scene={scene}&theme={theme}')
    page.evaluate('document.fonts.ready')
    page.locator('html.glass').wait_for(state='attached')
    if scene != 'pending':
        page.locator('.cap[data-phase=settling]').first.wait_for(state='detached')
    if scene == 'both':
        page.locator('.drawer-toggle').click()
        page.locator('.rail:not([inert])').wait_for()
    page.evaluate(FRAMES)
    actual = page.evaluate('({ ...document.documentElement.dataset })')
    if actual.get('theme') != theme or palette and actual.get('palette') != palette:
        raise ValueError(f'{scene}에서 {theme} {palette}를 확인하지 못함. {actual}')


def lowest_percent(image, box):
    _, left, top, right, bottom, ink, alpha = box
    pixels = image[max(0, top):bottom, max(0, left):right].reshape(-1, 3)
    surface = light(pixels)
    alpha *= ink[3] / 255
    txt = light(ink[:3]) if alpha == 1 else light(np.rint(
        np.array(ink[:3]) * alpha + pixels * (1 - alpha)).astype('uint8'))
    contrast = np.maximum(txt / surface, surface / txt)
    n = math.ceil(contrast.size / 100)
    return float(np.partition(contrast, n - 1)[:n].mean())


def measure(page, save, report=None):
    info = page.evaluate(LOCATE)
    if not info['glass']:
        raise ValueError('유리가 꺼져 있습니다.')
    if save:
        save.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=save)
    page.evaluate(MASK)
    try:
        image = np.asarray(Image.open(BytesIO(page.screenshot(scale='css'))).convert('RGB'))
    finally:
        page.evaluate(RESTORE)
    main, live = page.evaluate("""() => {
        const ctx = document.createElement('canvas').getContext('2d');
        const ink = ['--ink','--milk-ink','--pill-ink','--slab-ink'].map(k => {
            ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue(k);
            ctx.fillRect(0,0,1,1);
            return [...ctx.getImageData(0,0,1,1).data];
        });
        const live = [...document.querySelectorAll('.mic[data-status=live]:enabled')].map(e => {
            const {left, top, right, bottom} = e.getBoundingClientRect();
            return [left, top, right, bottom];
        });
        return [ink, live];
    }""")
    issues = info['issues'].copy()
    ratios = {7: [], 4.5: []}
    for box in info['boxes']:
        name, left, top, right, bottom, ink, alpha = box
        if ink is None:
            continue
        # 켜진 마이크는 상태 전용 잉크를 쓴다. 밝은 화면에서는 강조 키와 같은 흰색이다.
        state = any(x < (left + right)/2 < r and y < (top + bottom)/2 < b for x, y, r, b in live)
        goal = 7 if ink in main and alpha == 1 and not state else 4.5
        value = lowest_percent(image, box)
        ratios[goal].append(value)
        if value < goal:
            issues.append(f'{name} {value:.2f} < {goal}')
    if not any(ratios.values()):
        raise ValueError('측정한 글자가 없습니다.')
    rims = []
    for cell, *edge in info['edges']:
        share = rim_share(image, *edge)
        rims.append(share)
        if share < .60:
            issues.append(f'{cell}번 테 ΔL* ≥ 10인 구간 {share:.1%}')
    tracks = []
    for x, y in info['levels']:
        a, b = (light(image[round(y), round(x + k)]) for k in (-4, 4))
        tracks.append(max(a / b, b / a))
        if tracks[-1] < 1.6:
            issues.append(f'음량 채움과 바탕 {max(a/b, b/a):.2f} < 1.6')
    if page.locator('.drawer:not([hidden])').count() and not tracks:
        issues.append('공통 도구 음량 막대를 측정하지 못했습니다.')
    if report is not None:
        # 행마다 키 개수가 다르다. 바로 아래 행과 맞닿는 틈의 중앙을 잰다.
        ordinary = page.evaluate("""() => [...document.querySelectorAll('.cap:not(.agent)')].map(e => e.dataset.cell)""")
        names, seams = [], []
        edges = info['edges']
        for cell, x, y, w, h, *_ in edges:
            if str(cell) not in ordinary:
                continue
            left, right = round(x + w * .21), round(x + w * .79)
            line = image[round(y + h * .61):round(y + h * .80), left:right]
            names.append(light(line).mean() - .05)
            below = [top for _, _, top, *_ in edges if top > y + h]
            if below:
                middle = round((y + h + min(below)) / 2)
                seams.append(light(image[middle-1:middle+1, left:right]).mean() - .05)
        report.extend([np.mean(entries) if entries else None for entries in (names, seams, tracks)])
    return ratios, rims, issues


def contact_sheet(readings):
    board = Image.new('RGB', (2400, 1900), '#f3f4f7')
    draw = ImageDraw.Draw(board)
    fonts = ROOT.parent / 'assets/fonts'
    title = ImageFont.truetype(str(fonts / 'Pretendard-SemiBold.otf'), 44)
    name = ImageFont.truetype(str(fonts / 'Pretendard-SemiBold.otf'), 26)
    detail = ImageFont.truetype(str(fonts / 'Pretendard-Regular.otf'), 22)
    draw.text((36, 26), '여덟 가지 빛과 유리', font=title, fill='#191c2b')
    draw.text((36, 94), '각 쌍의 왼쪽은 어두운 화면, 오른쪽은 밝은 화면입니다. 각 글자 상자에서 대비가 가장 낮은 1%의 평균을 구해 최솟값을 적었습니다.',
              font=detail, fill='#464d62')
    for index, (key, label) in enumerate(NAMES.items()):
        origin = 36 + (index // 4) * 1176
        y = 163 + (index % 4) * 430
        for i, theme in enumerate(('dark', 'light')):
            x = origin + i * 582
            draw.text((x, y), label, font=name, fill='#202338')
            ratios, _ = readings[theme, key]
            values = ['%.2f' % min(r) if r else '—' for r in ratios.values()]
            draw.text((x + 562, y + 5), f'기본 {values[0]}   보조 {values[1]}', font=detail,
                      fill='#464d62', anchor='rt')
            with Image.open(SHOTS / theme / f'{key}.png') as shot:
                board.paste(shot.resize((568, 355), Image.Resampling.LANCZOS), (x, y + 43))
    board.save(SHOTS / 'actual.png')

    # 320px까지 줄여도 잠긴 키와 준비된 키가 구별되는지 본다.
    small = Image.new('RGB', (1360, 482), '#f3f4f7')
    draw = ImageDraw.Draw(small)
    labels = [('amber', '준비'), ('pending', '배열 교체 중'), ('lockedKeys', '잠김'), ('switching', '컴퓨터 이동 중')]
    for i, (key, label) in enumerate(labels):
        x = 16 + i * 336
        draw.text((x, 12), label, font=detail, fill='#202338')
        for j, theme in enumerate(('dark', 'light')):
            with Image.open(SHOTS / theme / f'{key}.png') as shot:
                small.paste(shot.resize((320, 200), Image.Resampling.LANCZOS), (x, 50 + 216 * j))
    small.save(SHOTS / 'glance.png')


def run(demo, shots):
    cv2.setNumThreads(2)
    check_map(demo)
    problems = []
    results = {}
    print('화면   앱·상태       기본    보조      테    키 Y   틈 Y   음량비')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        page = browser.new_page(viewport=dict(width=1280, height=800), device_scale_factor=1.5,
                                has_touch=True, offline=True, reduced_motion='reduce')
        page.set_default_timeout(4000)
        page.on('pageerror', lambda e: problems.append(str(e)))
        page.on('console', lambda m: problems.append(m.text) if m.type == 'error' else None)
        for theme in ('dark', 'light'):
            for key, scene in [*SCENES.items(), (None, 'both'), (None, 'lockedKeys'), (None, 'switching'), (None, 'pending')]:
                open_scene(page, demo.as_uri(), scene, theme, key)
                name = key or scene
                report = []
                ratios, rims, issues = measure(page, SHOTS / theme / f'{name}.png' if shots else None, report)
                results[theme, name] = ratios, rims
                problems.extend(f'{theme} {name} · {issue}' for issue in issues)
                pair = '  '.join(f'{min(v):5.2f}' if v else '    —' for v in ratios.values())
                rim = f'{min(rims):6.1%}' if rims else '     —'
                details = ' '.join(f'{v:6.3f}' if v is not None else '     —' for v in report)
                print(f'{theme:5} {name:11} {pair}  {rim} {details}')
        browser.close()
    measured = [r for ratios, _ in results.values() for rr in ratios.values() for r in rr]
    print(f'{len(results)}개 화면, 글자 상자 {len(measured)}개, 테 {sum(len(r) for _, r in results.values())}개')
    if not any(rims for _, rims in results.values()):
        problems.append('유리 테를 한 곳도 측정하지 못했습니다.')
    if problems:
        raise SystemExit('\n'.join(problems))
    if shots:
        contact_sheet(results)


if __name__ == '__main__':
    start = perf_counter()
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--demo', type=Path, default=ROOT / 'dist/demo/Tablet.html')
    cli.add_argument('--shots', action='store_true', help='실제 해상도의 화면을 shots/glass에 저장한다.')
    args = cli.parse_args()
    run(args.demo.resolve(), args.shots)
    print(f'통과 · {perf_counter() - start:.1f}초')
