"""픽셀로 읽은 실제 배경과 글자색을 비교한다. 글자와 기호의 전경을 한 번에 숨긴다."""
from io import BytesIO
from functools import lru_cache
import re
import json
from pathlib import Path
import numpy as np
from PIL import Image

LOCATE = (Path(__file__).resolve().parents[1] / 'test/contrast.js').read_text(encoding='utf8')
# 반투명 판과 반사광은 기호의 획 뒤에 실제로 남는 바탕이다. 윤곽과 동작을 뜻하는 잉크만 숨긴다.
MASK = """() => {
  const hide = new CSSStyleSheet();
  hide.replaceSync('*{-webkit-text-fill-color:transparent!important;text-shadow:none!important} svg.icon{color:transparent!important;--rim:transparent!important}.actual{visibility:hidden!important}');
  document.adoptedStyleSheets.push(hide);
}"""
RESTORE = "() => document.adoptedStyleSheets.pop() && true"
_channels = np.arange(256) / 255
_table = np.where(_channels <= .04045, _channels/12.92, ((_channels+.055)/1.055)**2.4)
_weights = np.array([.2126,.7152,.0722])


def light(rgb):
    return _table[rgb] @ _weights + .05


def lab(rgb):
    # D65 sRGB의 상대 휘도에서 CIE L*로 변환한다.
    y = light(rgb) - .05
    return np.where(y > (6 / 29)**3, 116 * np.cbrt(y) - 16, y * (29 / 3)**3)


_look = Path(__file__).resolve().parents[1] / 'src/glass/look.ts'
_corner = re.search(r'export const CORNER\s*=\s*([0-9.]+)', _look.read_text(encoding='utf8')) if _look.is_file() else None
_power = float(_corner[1]) if _corner else 2


@lru_cache(maxsize=128)
def corner_points(radius):
    # 셰이더의 초타원을 호의 길이로 등분하고 각 점의 바깥 법선을 구한다.
    angle = np.linspace(0, np.pi/2, 513)
    u, v = np.cos(angle)**(2/_power), np.sin(angle)**(2/_power)
    length = np.r_[0., np.cumsum(np.hypot(np.diff(u), np.diff(v)))] * radius
    count = max(1, round(length[-1]))
    at = (np.arange(count)+.5)*length[-1]/count
    u, v = np.interp(at, length, u), np.interp(at, length, v)
    x, y = u**(_power-1), v**(_power-1)
    norm = np.hypot(x, y)
    return u*radius, v*radius, x/norm, y/norm


def rim_share(image, x, y, w, h, radius, filled=False):
    """둘레의 직선과 네 호를 같은 밀도로 잰다. 앤티앨리어싱된 1px 테와 법선 바깥 3px를 비교한다."""
    straight = []
    for length, cx, cy, nx, ny in [(w, x+w/2, y, 0, -1), (w, x+w/2, y+h, 0, 1),
                                    (h, x, y+h/2, -1, 0), (h, x+w, y+h/2, 1, 0)]:
        t = np.arange(-length/2+radius+.5, length/2-radius, 1)
        straight.append(np.array([cx+ny*t, cy+nx*t, t*0+nx, t*0+ny]))
    u, v, nx, ny = corner_points(radius)
    for sx,sy in [(-1,-1), (1,-1), (1,1), (-1,1)]:
        cx, cy = x+(radius if sx<0 else w-radius), y+(radius if sy<0 else h-radius)
        straight.append(np.array([cx+sx*u, cy+sy*v, sx*nx, sy*ny]))
    px, py, nx, ny = np.concatenate(straight,axis=1)

    def sample(offset):
        return lab(image[(py+ny*offset).astype(int), (px+nx*offset).astype(int)])

    # 불이 들어온 우윳빛 면은 밝은 테마에서 앱 색으로 어두워진다. 투명 키는 밝은 테,
    # 채운 키는 안쪽의 면과 바깥의 벽지 차이를 같은 ΔL* 10, 둘레 60%로 잰다.
    if filled:
        return (np.abs(sample(-5) - sample(3)) >= 10).mean()
    rim = np.maximum.reduce([sample(t) for t in (-1.5, -.5, .5)])
    return (rim - sample(3) >= 10).mean()


def pixels(info, front, back):
    """글자마다 획이 닿는 자리의 최저값. 기호는 외곽 앤티앨리어싱을 제외한 면을 검사한다."""
    fg = np.asarray(Image.open(BytesIO(front)).convert('RGB'))
    bg = np.asarray(Image.open(BytesIO(back)).convert('RGB'))
    assert fg.shape == bg.shape
    if 'width' in info:
        assert fg.shape == (info['height'], info['width'], 3), (fg.shape, info['height'], info['width'])
    minimum = (22., '')
    issues = set(info['issues'])
    for cell, *geometry in info.get('edges', []):
        share = rim_share(bg, *geometry)
        if share < .60:
            issues.add(f'{cell}번 유리 둘레 ΔL* 10 이상 {share:.1%}')
    for x, y in info.get('levels', []):
        filled, empty = [light(bg[round(y), round(x+offset)]) for offset in (-4,4)]
        ratio = max(filled/empty, empty/filled)
        # 음량은 막대 위에 숫자로도 명시한다. 경계 1.6:1과 별도로 양쪽 글자의 대비를 각각 잰다.
        if ratio < 1.6:
            issues.add(f'음량 채움과 남은 부분 {ratio:.2f}:1')
    for label, x, y, right, bottom, ink, opacity in info['boxes']:
        rect = np.s_[max(0,y):bottom, max(0,x):right]
        a, b = fg[rect], bg[rect]
        changed = np.max(np.abs(a.astype(np.int16) - b), axis=2) >= 18
        if not changed.any():
            # 예를 들어 스크롤 영역의 끝에서 잘린 공백, 불투명한 판 뒤의 글자
            continue
        b = b[changed]
        surface = light(b)
        if ink is not None:
            alpha = opacity * ink[3] / 255
            face = light(ink[:3]) if alpha == 1 else light(np.rint(np.array(ink[:3])*alpha + b*(1-alpha)).astype('uint8'))
            value = np.maximum(face/surface, surface/face).min()
            minimum = min(minimum, (float(value), label))
            if value < 4.5:
                issues.add(f'{label} {value:.2f}:1')
        else:
            face = light(a[changed])
            ratios = np.maximum(face/surface, surface/face)
            # 밝은 점 하나만으로 통과하지 못하게, 획 면적의 1/4 이상이 실제 대비 3:1을 내야 한다.
            if (ratios >= 3).mean() < .25:
                issues.add(f'{label} 기호 {np.quantile(ratios,.75):.2f}:1')
    return sorted(issues), minimum


async def stills(browser):
    """실제 JPEG의 극단 두 색, 9:16·21:9 비율과 긴 이름. 영상 대신 한 장만 써도 읽혀야 한다."""
    demo = (Path(__file__).resolve().parents[1] / 'dist/demo/Tablet.html').as_uri()
    words = json.loads((Path(__file__).resolve().parents[2] / 'contract/ui-text.json').read_text('utf-8'))
    names = [words[k]['en'] for k in ('obsScene1', 'obsScene2', 'obsScene3', 'obsScene4', 'obsScene5', 'litCurrent', 'litNext')]
    page = await browser.new_page(viewport={'width': 1280, 'height': 800}, device_scale_factor=1.5)
    low = (22., '')
    try:
        for theme in ('dark', 'light'):
            for flat in (False, True):
                await page.emulate_media(contrast='more' if flat else 'no-preference', reduced_motion='reduce')
                await page.goto(f'{demo}?scene=obs-studio&theme={theme}&lang=en&scale=1.5')
                await page.evaluate('document.fonts.ready')
                await page.locator('html.' + ('flat' if flat else 'glass') + ' .still').nth(4).wait_for()
                await page.locator('.cap[data-phase=settling]').first.wait_for(state='detached')
                for color in ('white', 'black'):
                    await page.evaluate("""async color=>{
                      await Promise.all([...document.querySelectorAll('img.still')].map(async (image,i)=>{
                        const c=document.createElement('canvas');
                        c.width=i%2?210:90; c.height=i%2?90:160;
                        const ctx=c.getContext('2d');
                        ctx.fillStyle=color; ctx.fillRect(0,0,c.width,c.height);
                        image.src=c.toDataURL('image/jpeg');
                        await image.decode();
                        if(getComputedStyle(image).objectFit!=='cover')throw Error('비율 변형');
                        const cap=image.closest('button'), r=cap.getBoundingClientRect(), b=image.getBoundingClientRect();
                        if(b.width<r.width-8 || b.height<r.height-8)throw Error('사진이 키에 맞지 않음');
                      }));
                    }""", color)
                    info = await page.evaluate(LOCATE)
                    assert sum(b[0].startswith('signal ') for b in info['boxes']) == 3
                    front = await page.screenshot(scale='css')
                    await page.evaluate(MASK)
                    back = await page.screenshot(scale='css')
                    await page.evaluate(RESTORE)
                    issues, _ = pixels(info, front, back)
                    assert not issues, (theme, flat, color, issues)
                    # 이름과 현재·다음 표식만 따로 잰다. 가려져서 표본이 사라져도 실패시킨다.
                    for label in names:
                        boxes = [b for b in info['boxes'] if label in b[0]]
                        assert boxes, label
                        _, measured = pixels(dict(boxes=boxes, issues=[]), front, back)
                        assert 4.5 <= measured[0] < 22, (theme, flat, color, label, measured)
                        low = min(low, measured)
    finally:
        await page.close()
    print(f'장면 JPEG · 흰색과 검정, 세로와 초광폭, 유리와 평면, 양쪽 테마 150% · 최저 {low[0]:.2f}:1 {low[1]}')


if __name__ == '__main__':
    import asyncio
    from playwright.async_api import async_playwright

    async def main():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(channel='chrome', headless=True)
            try:
                await stills(browser)
            finally:
                await browser.close()

    asyncio.run(main())
