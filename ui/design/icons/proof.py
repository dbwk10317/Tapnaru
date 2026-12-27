"""13개 원본을 로컬 브라우저에서 출력 크기로 확인한다. 옆의 네 기호는 이 견본 안에서만 쓴다."""
from base64 import b64encode
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image
from playwright.sync_api import sync_playwright

UI = Path(__file__).resolve().parents[2]
DESIGN = UI / 'design'
TRAY = [('control', '제어 중'), ('idle', '대기'), ('paused', '일시 정지')]
SIZES = (16, 20, 24, 32, 48)


def uri(blob, kind='image/svg+xml'):
    return f'data:{kind};base64,' + b64encode(blob).decode()


def image(src, n, css=''):
    return f'<img class="{css}" width="{n}" height="{n}" src="{src}">'


def item(name, n, css=''):
    return image(uri((DESIGN / (name + '.svg')).read_bytes()), n, css)


def neighbor(index, n):
    # 다른 제품이나 회사 로고를 참조하지 않은 정물과 도형.
    colors = [('ffbd94', 'be4949'), ('b89cf8', '6552bc'), ('f9df8b', 'e0993b'), ('7292c3', '294577')]
    art = [
        '<path d="M15 41L42 14L49 21L22 48L13 50Z" fill="#ffede4"/><path d="M15 41L22 48L13 50Z" fill="#893439"/><path d="M36 20L43 27" stroke="#b45c60" stroke-width="3"/>',
        '<path d="M12 39L34 30L52 38L30 47Z" fill="#d6cdff"/><path d="M12 30L34 21L52 29L30 38Z" fill="#ffffff"/><circle cx="44" cy="17" r="4.5" fill="#fee7ca"/>',
        '<path d="M16 24H48L51 48H13Z" fill="#fff3cf"/><path d="M24 27V21A8 8 0 1 1 40 21V27" stroke="#a06637" stroke-width="4" fill="none" stroke-linecap="round"/><circle cx="32" cy="36" r="4.5" fill="#df9052"/>',
        '<path d="M13 32L26 19L39 32L26 45Z" fill="#d1f2fe"/><path d="M30 32L41 21L52 32L41 43Z" fill="#fff"/><path d="M30 32L35 27L40 32L35 37Z" fill="#79a0d5"/>',
    ]
    top, low = colors[index]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
           f'<linearGradient id="g" x2=".26" y2="1"><stop stop-color="#{top}"/><stop offset="1" stop-color="#{low}"/></linearGradient>'
           f'<rect width="64" height="64" rx="16" fill="url(#g)"/>{art[index]}</svg>')
    return image(uri(svg.encode()), n)


def adaptive(shape, name):
    layers = item('android-monochrome', 108, 'mono') if shape == 'one' else (
        item('android-background', 108) + item('android-foreground', 108))
    return f'<figure><div class="crop {shape}">{layers}</div>{name}</figure>'


def sheet(mode, samples):
    field = '<div class="row field">' + ''.join(neighbor(i, 56) for i in (0, 1))
    field += item('macos', 70) + ''.join(neighbor(i, 56) for i in (2, 3)) + '</div>'
    launch = ''.join(f'<figure>{item("windows-"+str(n),n)}{n}</figure>' for n in SIZES)
    pixels = ''.join(f'<figure>{image(samples[n], n*4, "pixels")}{n} × 4</figure>' for n in (16, 20, 24))
    masks = ''.join(adaptive(cls, label) for cls, label in [
        ('round', '원'), ('soft', '둥근 네모'), ('drop', '물방울'), ('one', '단색')])
    tray = ''.join(f'<figure><div class="pair">{item("tray-"+key,16,"mono")}'
                   f'{item("tray-"+key,48,"mono")}</div>{name}</figure>' for key, name in TRAY)
    return f"""
    <section class="{mode}">
     <div class="left">
      <h2>Tapnaru</h2>
      {item('windows-256',256)}
      <p>Windows · 256 px</p>
      <div class="row taskbar">{neighbor(2,24)}{neighbor(1,24)}{item('windows-24',24)}{neighbor(3,24)}{neighbor(0,24)}</div>
     </div>
     <div class="middle">
      <h2>macOS</h2>
      {field}
      <h2>Windows</h2>
      <div class="row launch">{launch}</div>
      <div class="row pixels">{pixels}</div>
     </div>
     <div class="right">
      <h2>Android</h2>
      <div class="row android">{masks}</div>
      <h2>알림 영역 · 메뉴 막대</h2>
      <div class="row tray">{tray}</div>
     </div>
    </section>"""


def inspect(page):
    # 배포 도구와 같이 SVG를 문서에 바로 넣어 실제 알파·경계와 그라데이션 이름 충돌을 확인한다.
    def raster(name, n, *extra):
        page.set_viewport_size({'width': n, 'height': n})
        roots = []
        for key in (name, *extra):
            data = (DESIGN / (key + '.svg')).read_text(encoding='utf8')
            root = ET.fromstring(data)
            size = int(root.attrib['width'])
            assert size == int(root.attrib['height']) and root.attrib['viewBox'] == f'0 0 {size} {size}'
            assert size == n or key.startswith('android-') and size == 108
            if key.startswith('android-'):
                assert all(e.tag.rsplit('}', 1)[-1] in {'svg', 'path', 'defs', 'linearGradient', 'radialGradient', 'stop'}
                           for e in root.iter())
            roots.append(data)
        page.set_content('<style>*{margin:0}svg{position:absolute;inset:0;width:100%;height:100%}</style>'+''.join(roots))
        assert page.evaluate("""()=>{const ids=[...document.querySelectorAll('[id]')].map(n=>n.id);
            return new Set(ids).size===ids.length}""")
        shot = page.screenshot(omit_background=True)
        return Image.open(BytesIO(shot)).convert('RGBA'), shot

    for key in ('foreground', 'monochrome'):
        im, _ = raster(f'android-{key}', 432)
        alpha = im.getchannel('A')
        assert alpha.getbbox() and alpha.getextrema()[1] == 255
        for y in range(432):
            for x in range(432):
                if (x-215.5)**2+(y-215.5)**2 > 132**2:
                    assert not alpha.getpixel((x, y)), (key, x, y)
    im, _ = raster('android-background', 108, 'android-foreground')
    assert im.getchannel('A').getextrema() == (255,255)
    inks = []
    for state, _ in TRAY:
        im, _ = raster('tray-' + state, 16)
        assert all(low == high == 0 for low, high in im.getextrema()[:3])
        silhouette = {i for i, a in enumerate(im.getchannel('A').tobytes()) if a >= 128}
        assert len(silhouette) > 50 and all(len(silhouette ^ other) >= 15 for other in inks)
        inks.append(silhouette)
    raster('macos', 1024)
    samples = {}
    for size in (*SIZES, 256):
        im, data = raster(f'windows-{size}', size)
        assert im.getchannel('A').getextrema() == (0, 255)
        samples[size] = uri(data, 'image/png')
    return samples


def proof():
    font = uri((UI.parent / 'assets/fonts/Pretendard-SemiBold.otf').read_bytes(), 'font/otf')
    body = """<!doctype html><meta charset="utf-8"><style>
      @font-face{font-family:Pretendard;src:url(FONT)}
      *{box-sizing:border-box}
      body,h2,figure,p{margin:0}
      body{font:16px/1.28 Pretendard,sans-serif}
      section{height:480px;display:grid;grid-template-columns:288px 440px 436px;justify-content:space-between;padding:42px 70px}
      .dark{background:#151b1e;color:#e8eeee;--detail:#b8c6c9}
      .light{background:#eff2f3;color:#1b262a;--detail:#475a60}
      h2{font-size:20px;font-weight:400;letter-spacing:-.02em}
      p,figure{color:var(--detail)}
      .left{display:flex;flex-direction:column;align-items:center;justify-content:space-between;padding-bottom:8px}
      .left h2{font-size:24px}
      .taskbar{width:202px}
      .middle{display:grid;grid-template-rows:44px 74px 60px 73px 145px}
      .middle h2:nth-of-type(2){align-self:center}
      .right{display:grid;grid-template-rows:44px 134px 104px 114px}
      .right h2:nth-of-type(2){align-self:end;padding-bottom:24px}
      .row,.pair{display:flex;align-items:center;justify-content:space-between}
      .pair{gap:20px}.tray{align-items:flex-start}
      .row.launch,.row.pixels{align-items:flex-end}
      .row.pixels{padding-inline:32px}
      figure{display:grid;justify-items:center;gap:10px}
      .tray figure{gap:20px}
      .pixels img{image-rendering:pixelated}
      .dark .mono{filter:invert(1)}
      .crop{position:relative;width:72px;height:72px;overflow:hidden}
      .crop img{position:absolute;top:-18px;left:-18px}
      .round{border-radius:50%}.soft{border-radius:22px}.drop{border-radius:50% 50% 13% 50%}
      </style>""".replace('FONT', font)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        try:
            page = browser.new_page(device_scale_factor=1)
            samples = inspect(page)
            page.set_viewport_size({'width': 1440, 'height': 960})
            page.set_content(body + sheet('dark', samples) + sheet('light', samples))
            page.evaluate('document.fonts.ready')
            page.evaluate("Promise.all([...document.images].map(img=>img.decode()))")
            assert page.evaluate('document.body.scrollHeight===960 && document.body.scrollWidth===1440')
            page.screenshot(path=DESIGN / 'icons/proof.png')
        finally:
            browser.close()


if __name__ == '__main__':
    proof()
    print('아이콘 13개 · 안전 원과 알파, 16px 실루엣, 견본 1440×960 확인')
