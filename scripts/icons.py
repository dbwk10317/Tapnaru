"""ui/design의 SVG에서 프로그램 아이콘을 만든다.

    tools/python/.venv 의 python scripts/icons.py

결과(원본이 바뀌었을 때만 다시 만든다. 결과물은 저장소에 둔다)
    windows/Deck.App/Assets/app.ico        실행 파일 아이콘. 크기마다 따로 그린 원본을 쓴다.
    windows/Deck.App/Assets/tray-*.bin     알림 영역 아이콘의 알파값. 색은 프로그램이 작업 표시줄에 맞춰 입힌다.
    macos/Resources/AppIcon.iconset/       macOS의 iconutil이 icns로 묶는다.
    macos/Resources/Menu*.png              메뉴 막대의 틀 그림(@1x, @2x)
    android/app/src/main/res/drawable/     적응형 아이콘의 뒤, 앞, 단색 층
"""
import io, re, struct, sys
import xml.etree.ElementTree as Tree
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parent.parent
design = root / 'ui' / 'design'
TRAY = [16, 20, 24, 28, 32, 40, 48]


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='chrome')
        page = browser.new_page()

        def draw(name, size):
            """SVG를 size×size로 그린다."""
            page.set_viewport_size({'width': size, 'height': size})
            page.set_content(f'<style>*{{margin:0;padding:0}}html,body{{background:transparent}}svg{{display:block;width:{size}px;height:{size}px}}</style>{(design / name).read_text(encoding="utf-8")}')
            return Image.open(io.BytesIO(page.screenshot(omit_background=True, clip={'x': 0, 'y': 0, 'width': size, 'height': size}))).convert('RGBA')

        windows(draw)
        apple(draw)
        browser.close()
    android()


def windows(draw):
    out = root / 'windows' / 'Deck.App' / 'Assets'
    out.mkdir(parents=True, exist_ok=True)
    # 32픽셀까지는 옛 셸이 읽는 비트맵으로, 큰 것은 PNG로 담는다.
    images = []
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        own = [n for n in (16, 20, 24, 32, 48, 256) if n >= size][0]
        im = draw(f'windows-{own}.svg', size)
        images.append((size, png(im) if size > 48 else dib(im)))
    head = struct.pack('<HHH', 0, 1, len(images)); at = len(head) + 16 * len(images); table = b''
    for size, data in images:
        table += struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32, len(data), at); at += len(data)
    (out / 'app.ico').write_bytes(head + table + b''.join(d for _, d in images))
    for name in ('idle', 'control', 'paused'):
        (out / f'tray-{name}.bin').write_bytes(bytes([len(TRAY), *TRAY]) + b''.join(draw(f'tray-{name}.svg', n).getchannel('A').tobytes() for n in TRAY))


def png(im):
    b = io.BytesIO(); im.save(b, 'PNG', optimize=True); return b.getvalue()


def dib(im):
    w, h = im.size; px = im.load()
    rows = b''.join(bytes(v for x in range(w) for v in (px[x, y][2], px[x, y][1], px[x, y][0], px[x, y][3])) for y in range(h - 1, -1, -1))
    stride = (w + 31) // 32 * 4
    mask = b''.join(bytes(sum((px[x + k, y][3] < 128) << (7 - k) for k in range(8) if x + k < w) for x in range(0, w, 8)).ljust(stride, b'\0') for y in range(h - 1, -1, -1))
    return struct.pack('<IiiHHIIiiII', 40, w, h * 2, 1, 32, 0, len(rows) + len(mask), 0, 0, 0, 0) + rows + mask


def apple(draw):
    out = root / 'macos' / 'Resources'
    icons = out / 'AppIcon.iconset'; icons.mkdir(parents=True, exist_ok=True)
    for size in (16, 32, 128, 256, 512):
        draw('macos.svg', size).save(icons / f'icon_{size}x{size}.png', optimize=True)
        draw('macos.svg', size * 2).save(icons / f'icon_{size}x{size}@2x.png', optimize=True)
    for name in ('idle', 'control', 'paused'):
        for scale in (1, 2):
            draw(f'tray-{name}.svg', 16 * scale).save(out / f'Menu{name.capitalize()}{"@2x" if scale == 2 else ""}.png', optimize=True)


def android():
    # 지원하는 가장 낮은 판(34)부터 적응형 아이콘을 쓴다. 벡터 한 벌이면 모든 화면에 맞는다.
    res = root / 'android' / 'app' / 'src' / 'main' / 'res'
    for layer, name in (('background', 'back'), ('foreground', 'front'), ('monochrome', 'mono')):
        (res / 'drawable' / f'icon_{name}.xml').write_text(vector(f'android-{layer}.svg'), encoding='utf-8', newline='\n')


def vector(name):
    """SVG를 안드로이드 벡터 그림으로 옮긴다. 채운 길과 한 가지 색, 선형·방사형 색만 다룬다. 다른 것이 있으면 멈춘다."""
    svg = Tree.parse(design / name).getroot(); ns = '{http://www.w3.org/2000/svg}'
    shades = {g.get('id'): g for g in svg.iter() if g.tag in (ns + 'linearGradient', ns + 'radialGradient')}
    known = {'svg', 'defs', 'linearGradient', 'radialGradient', 'stop', 'path'}
    odd = {e.tag.removeprefix(ns) for e in svg.iter()} - known
    if odd or svg.get('viewBox') != '0 0 108 108': raise SystemExit(f'{name}: 옮길 줄 모르는 것이 있다 {odd}')
    rows = []
    for p in svg.iter(ns + 'path'):
        if set(p.keys()) != {'fill', 'd'}: raise SystemExit(f'{name}: 옮길 줄 모르는 속성이 있다 {p.keys()}')
        fill = p.get('fill'); data = f'android:pathData="{p.get("d")}"'
        if not fill.startswith('url('): rows.append(f'    <path android:fillColor="{fill.upper()}" {data} />'); continue
        g = shades[fill[5:-1]]; line = g.tag.endswith('linearGradient')
        if g.get('gradientUnits') != 'userSpaceOnUse' or g.get('gradientTransform'): raise SystemExit(f'{name}: 옮길 줄 모르는 색이 있다')
        at = dict(startX='x1', startY='y1', endX='x2', endY='y2') if line else dict(centerX='cx', centerY='cy', gradientRadius='r')
        where = ' '.join(f'android:{k}="{g.get(v)}"' for k, v in at.items())
        items = ''.join(f'\n                <item android:offset="{o:g}" android:color="#{a:02X}{r:02X}{gr:02X}{b:02X}" />' for o, (r, gr, b, a) in stops(g, ns))
        rows.append(f'    <path {data}>\n        <aapt:attr name="android:fillColor">\n            <gradient android:type="{"linear" if line else "radial"}" {where}>{items}\n            </gradient>\n        </aapt:attr>\n    </path>')
    aapt = '\n    xmlns:aapt="http://schemas.android.com/aapt"' if shades else ''
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!-- scripts/icons.py가 ui/design/{name}에서 만든다. -->
<vector xmlns:android="http://schemas.android.com/apk/res/android"{aapt}
    android:width="108dp"
    android:height="108dp"
    android:viewportWidth="108"
    android:viewportHeight="108">
""" + '\n'.join(rows) + '\n</vector>\n'


def stops(gradient, ns):
    """색의 마디. SVG는 색과 투명도를 따로 잇고 안드로이드는 곱한 값을 잇는다. 둘 다 바뀌는 사이는 잘게 나눠 같은 색이 되게 한다."""
    marks = []
    for s in gradient.iter(ns + 'stop'):
        colour = re.fullmatch('#([0-9a-fA-F]{6})', s.get('stop-color'))[1]
        marks.append((float(s.get('offset')), [int(colour[i:i + 2], 16) for i in (0, 2, 4)] + [float(s.get('stop-opacity', 1)) * 255]))
    out = []
    for i, (o, c) in enumerate(marks):
        if i and c[3] != marks[i - 1][1][3] and c[:3] != marks[i - 1][1][:3]:
            before, b = marks[i - 1]
            out += [(round(before + (o - before) * t / 6, 4), [x + (y - x) * t / 6 for x, y in zip(b, c)]) for t in range(1, 6)]
        out.append((o, c))
    return [(o, tuple(round(v) for v in c)) for o, c in out]


if __name__ == '__main__':
    sys.exit(main())
