"""두 컴퓨터를 뜻하는 유리 네모와 우윳빛 원. 모든 좌표와 빛의 경로는 여기서 만든다."""
import re
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]


def fmt(value):
    return f'{value:.4f}'.rstrip('0').rstrip('.')


def box(x, y, n, radius, softness=.6):
    """모서리를 네 개의 연속 곡선으로 접는다. 양 끝의 접선은 옆면과 평행하다."""
    r, p, q, end, bottom = radius, radius * (1 - softness), n - radius, x + n, y + n
    return (f'M{x+r} {y}L{x+q} {y}C{end-p} {y} {end} {y+p} {end} {y+r}'
            f'L{end} {y+q}C{end} {bottom-p} {end-p} {bottom} {x+q} {bottom}'
            f'L{x+r} {bottom}C{x+p} {bottom} {x} {bottom-p} {x} {y+q}'
            f'L{x} {y+r}C{x} {y+p} {x+p} {y} {x+r} {y}Z')


def disc(x, y, r):
    k = r * .55228475
    return (f'M{x} {y-r}C{x+k} {y-r} {x+r} {y-k} {x+r} {y}C{x+r} {y+k} {x+k} {y+r} {x} {y+r}'
            f'C{x-k} {y+r} {x-r} {y+k} {x-r} {y}C{x-r} {y-k} {x-k} {y-r} {x} {y-r}Z')


class Art:
    """Android에는 투영을 끝낸 절대 좌표의 경로와 userSpaceOnUse 그라데이션만 건넨다."""
    def __init__(self, name, n, scale=1, offset=0):
        self.name, self.n, self.scale, self.offset = name, n, scale, offset
        self.defs, self.layers = [], []

    def point(self, v):
        return fmt(self.offset + float(v) * self.scale)

    def coordinates(self, path):
        return re.sub(r'-?\d*\.?\d+(?:e[+-]?\d+)?', lambda m: self.point(m[0]), path)

    def paint(self, key, coords, values):
        radial = len(coords) == 3
        tag = 'radialGradient' if radial else 'linearGradient'
        attrs = ('cx', 'cy', 'r') if radial else ('x1', 'y1', 'x2', 'y2')
        params = ' '.join(f'{k}="{fmt(v*self.scale) if k=="r" else self.point(v)}"' for k, v in zip(attrs, coords))
        stops = []
        for at, color, *alpha in values:
            opacity = f' stop-opacity="{alpha[0]}"' if alpha else ''
            stops.append(f'<stop offset="{at}" stop-color="#{color}"{opacity}/>')
        self.defs.append(f'<{tag} id="{key}" gradientUnits="userSpaceOnUse" {params}>' + ''.join(stops) + f'</{tag}>')
        return f'url(#{key})'

    def path(self, fill, path, attrs=''):
        self.layers.append(f'<path fill="{fill}" d="{self.coordinates(path)}"{attrs}/>')

    def save(self):
        n = self.n
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{n}" height="{n}" viewBox="0 0 {n} {n}">']
        if self.defs:
            parts += ['<defs>', *self.defs, '</defs>']
        parts += self.layers + ['</svg>']
        (DESIGN / (self.name + '.svg')).write_text('\n'.join(parts) + '\n', encoding='utf8')


FIELD = 'M-25 -25L125 -25L125 125L-25 125Z'


def cloth(a):
    # 겹친 주름의 골과 마루. 한 겹의 바깥쪽은 다음 겹의 색으로 완만히 사라진다.
    g = a.paint
    a.path(g('water', (9, 0, 92, 97), [(0, '9bede0'), (.22, '317d86'), (.39, '0f4557'),
          (.61, '28757c'), (.8, '145c6b'), (1, '4ca5a7')]), FIELD)
    a.path(g('north', (-20, -23, 117), [(0, '8be1d5'), (.38, '89dbcd', .76),
          (.56, '267e84', .64), (.69, '0f4353', .93), (.82, '0b3a4b', .66), (1, '184c56', 0)]), FIELD)
    a.path(g('valley', (115, 120, 125), [(0, '89ddcd', .15), (.36, '63cdbe', .36), (.45, '1f8388'),
          (.57, '104a58'), (.66, '0b3b4b', .91), (.74, '328e92', .63),
          (.83, '60cab7', .8), (.94, '8adfd1', .19), (1, '8adfd1', 0)]), FIELD)
    a.path(g('tide', (113, 19, 102), [(0, '207483'), (.31, '146470', .74), (.5, '0b3745', .51),
          (.7, '18616c', .23), (.83, '75d6c3', .13), (1, '65cbd2', 0)]), FIELD)
    a.path(g('curl', (20, 15, 122), [(0, '15485e', 0), (.61, '17505b', 0), (.75, '32898d', .4),
          (.88, '76ded0', .94), (.923, 'a7eede'), (.99, '3ca1a3'), (1, '3ba8aa')]), FIELD)
    a.path(g('skyline', (34, 26, 78), [(0, 'a5f1de', .37), (.46, 'bfede3', .21),
          (.7, 'd7fff7', .08), (1, 'd8fff4', 0)]),
          'M-25 66C25 59 34 -3 107 4L125 -25L-25 -25Z')


def mark(a):
    g = a.paint
    # 적응형 앞판은 반투명한 그림자까지 안전 원에서 끝나게 한다.
    adaptive = a.name == 'android-foreground'
    # 투명한 네모의 두께는 서로 다른 곡률의 다섯 겹으로 남긴다. 굴절된 골은 뒤의 주름과 어긋난다.
    a.path(g('under', (41, 46, 35 if adaptive else 39), [(0, '052b39', .78), (.72, '093643', .54),
          (.92, '07313b', .16), (1, '07313b', 0)]), FIELD)
    a.path(g('depth', (21, 22, 51, 71), [(0, '12707a'), (.33, '114e5a'), (.92, '123d48'), (1, '296b71')]),
           box(15.1, 16.4, 53.2, 15.9))
    a.path(g('facet', (20, 17, 56, 68), [(0, 'fbfffe'), (.15, 'cdfff7'), (.3, '80d0cc'), (.48, '459a9f'),
          (.69, '85c7c7'), (.85, 'dbffff'), (1, 'b4f9e9')]), box(15, 15, 53.4, 16))
    a.path(g('shoulder', (18, 67, 47, 14), [(0, '93ffed'), (.2, '459b9f'), (.34, '0c6671'),
          (.65, '135a69'), (.87, '70c3bc'), (1, 'c0fff2')]), box(15.85, 15.9, 51.7, 15.2))
    a.path(g('glass', (34, 16, 51, 64), [(0, '84cdc7'), (.17, '40959a'), (.42, '19616c'),
          (.69, '287d86'), (1, '8bdacd')]), box(17.65, 17.65, 48.05, 13.7))
    a.path(g('refraction', (25, 30, 53, 77), [(0, '14485b', .34), (.3, '215f6b', .85),
          (.68, '2b9499'), (1, 'b9fff6')]),
          'M17.65 44C28 43 40 21 65.7 30L65.7 52C65.7 62 62 65.7 52 65.7L31.35 65.7C21.5 65.7 17.65 62 17.65 52Z')
    a.path(g('bend', (44, 43, 53, 66), [(0, '5ee1d2', .24), (.57, '57c6bd', .54), (1, 'defef4', .7)]),
          'M18.6 58.8C31 55 47 26 65.7 34L65.7 52C65.7 62 62 65.7 52 65.7L31.35 65.7Q21 65.7 18.6 58.8Z')
    a.path(g('sky', (22, 17, 39), [(0, 'f7fffd', .81), (.5, 'b6ede9', .15), (1, 'bbece7', 0)]),
          'M17.65 44L17.65 31.35Q17.65 17.65 31.35 17.65L52 17.65C59 17.65 63 19.5 64.9 25C48 22 35 34 17.65 44Z')
    a.path(g('reflection', (52, 48, 27), [(0, 'dcfff8'), (.6, '95f5e1', .46), (1, 'b2f9ed', 0)]), FIELD)
    a.path(g('flash', (20, 19, 21), [(0, 'ffffff'), (.62, 'ffffff', .77), (1, 'f0ffff', 0)]),
           'M15 40L15 31C15 21.4 21.4 15 31 15L45 15Q34 15.8 31 15.8C21.9 15.8 15.85 21.9 15.85 31Z')
    a.path(g('glint', (29, 16, 17, 56), [(0, 'f4fffe', .83), (.6, 'e6fffd', .18), (1, 'e6fffd', .82)]),
           'M17.2 34L17.2 51Q17.2 65.95 31 66L41 66Q32 65.15 30 65.15Q18.1 65.15 18.1 51Z')
    # 전면 원의 낮은 그림자와 바닥에서 올라오는 푸른 반사. 중심은 종이처럼 밝게 남긴다.
    a.path(g('aura', (62.5, 64, 26 if adaptive else 32), [(0, '042e39', .68), (.72, '072d36', .47),
          (.86, '083a47', .27), (1, '073e49', 0)]), FIELD)
    # 유리 안으로 반사된 원의 밝은 선. 원 밖에서 옅어져 네모에 묻어난다.
    a.path(g('bounce', (43.5, 43.5, 18.5), [(0, 'dbfff7', .44), (.6, '87eadd', .17), (1, 'bdfbf2', 0)]),
          'M32 63C32 44 44 32 63 32L63 63Z')
    a.path(g('lip', (42, 39, 79, 86), [(0, 'ffffff'), (.38, 'dafff8'), (.82, '76c5c6'), (1, 'b8f8e7')]),
           disc(62.6, 62.9, 23.3))
    a.path(g('porcelain', (53, 46, 42), [(0, 'ffffff'), (.48, 'f8fffe'), (.7, 'eafffa'), (.88, 'c8f8ef'),
          (.95, 'b2e7df'), (1, 'e8fffb')]), disc(62.6, 62.3, 22.85))
    a.path(g('softbox', (52, 39, 77, 69), [(0, 'ffffff'), (.57, 'ffffff', .46), (1, 'fbffff', 0)]),
           'M39.7 62.4C39.7 49.55 49.9 39.4 62.6 39.4C73.5 39.4 82.4 46.6 84.9 56.6C78 54 63 54.8 51 63Q43 69 40.5 68Q39.7 65 39.7 62.4Z')
    a.path('#ffffff','M40.3 58.3C42.2 46.9 51.5 39.45 62.7 39.45C70 39.45 77.9 43 82 50.3Q73.8 40.5 62.75 40.7C52.1 40.7 44.2 47.2 40.3 58.3Z')


def large(name, size, side):
    a = Art(name, size, side / 100, (size - side) / 2)
    # 독자적인 모서리, 824 × 824의 원판과 그 바깥 두 그림자.
    outline = a.coordinates('M50 0C77 0 83.5 0 91.8 8.2C100 16.5 100 23 100 50C100 77 100 83.5 91.8 91.8C83.5 100 77 100 50 100C23 100 16.5 100 8.2 91.8C0 83.5 0 77 0 50C0 23 0 16.5 8.2 8.2C16.5 0 23 0 50 0Z')
    a.defs.append(f'<clipPath id="border"><path d="{outline}"/></clipPath>')
    if name == 'macos':
        for id, dy, blur, alpha in [('air', 23, 25, .19), ('near', 6, 7, .16)]:
            a.defs.append(f'<filter id="{id}" x="0" y="0" width="1024" height="1024" filterUnits="userSpaceOnUse"><feGaussianBlur stdDeviation="{blur}"/></filter>')
            a.layers.append(f'<path d="{outline}" fill="#041a1c" transform="translate(0 {dy})" opacity="{alpha}" filter="url(#{id})"/>')
    a.layers.append('<g clip-path="url(#border)">')
    cloth(a)
    mark(a)
    # 반사 테를 안쪽으로만 준다.
    rim = a.paint('outside', (4, 1, 75, 99), [(0, 'ebfff9', .86), (.36, 'd2fff9', .26), (.66, '123f4c', .35), (1, 'd6fff8', .52)])
    a.layers.append(f'<path d="{outline}" fill="none" stroke="{rim}" stroke-width="{fmt(a.scale * .96)}"/></g>')
    a.save()


def adaptive():
    bg = Art('android-background', 108, .72, 18)
    cloth(bg)
    bg.save()
    fg = Art('android-foreground', 108, .72, 18)
    mark(fg)
    fg.save()
    mono = Art('android-monochrome', 108, .72, 18)
    mono.path('#000000', 'M35 68L31 68C19.4 68 15 63.5 15 52L15 31C15 19.5 19.5 15 31 15L52 15C63.5 15 68 19.5 68 31L68 35L61 34.5L61 31Q61 22 52 22L31 22Q22 22 22 31L22 52Q22 61 31 61L34.5 61Z')
    mono.path('#000000', disc(62.6, 62.6, 23.2))
    mono.save()

# 16, 20, 24에서는 면이 만나는 칸과 주름 꼭대기를 픽셀 격자에 직접 놓는다.
# 둥근모서리, 바깥 네모의 시작·폭·모서리, 안쪽 여백, 원의 중심과 반지름, 아래쪽 주름.
SMALL = {
    16: (4.4, 3, 8, 2.6, 1.2, 10.5, 3.5, 'M0 15C7 12 9 5 16 4L16 16L0 16Z'),
    20: (5.5, 3, 11, 3.4, 1.6, 12.5, 4.5, 'M0 18C8 17 11 5 20 5L20 20L0 20Z'),
    24: (6.6, 4, 12, 3.75, 1.75, 15, 5.75, 'M0 20C9 20 15 5 24 6L24 24L0 24Z'),
    32: (8.8, 5, 17, 5.25, 1.85, 20, 7.5, 'M0 28C11 29 19 6 32 8L32 32L0 32Z'),
    48: (13, 7, 26, 7.8, 2.2, 30, 11.25, 'M0 42C15 40 30 9 48 12L48 48L0 48Z'),
}


def small(n):
    corner, x, w, r, pad, mid, radius, fold = SMALL[n]
    a = Art(f'windows-{n}', n)
    outline = a.coordinates(box(0, 0, n, corner, .71))
    a.defs.append(f'<clipPath id="trim"><path d="{outline}"/></clipPath>')
    a.layers.append('<g clip-path="url(#trim)">')
    a.path(a.paint('teal', (.1*n, 0, .52*n, n), [(0, '87e0d3'), (.38, '18626b'), (.75, '0b424e'), (1, '176773')]), FIELD)
    a.path(a.paint('fold', (mid, x, n, n), [(0, '2b7981'), (.35, '105561'), (.59, '12636e'),
           (.87, '63d4c9'), (1, '228a90')]), fold)
    a.path(a.paint('glass', (x, x, x+w, x+w), [(0, 'ffffff'), (.24, 'e2fff9'), (.56, '93e4dc'),
           (1, '69c8c6')]), box(x, x, w, r))
    a.path(a.paint('refract', (x+pad, x, x+w*.6, x+w), [(0, '72c2bd'), (.41, '226b76'),
           (.75, '154f5f'), (1, '55bcb6')]), box(x+pad, x+pad, w-2*pad, r-pad*.86))
    if n >= 32:
        a.path(a.paint('arc', (x, x, x+w, x+w), [(0, 'e0fffa', .5), (1, '93e5da', 0)]),
               f'M{x+pad} {x+w*.72}Q{x+w*.51} {x+w*.62} {x+w-pad} {x+w*.43}Q{x+w*.51} {x+w*.27} {x+pad} {x+w*.72}Z')
    a.path(a.paint('cast', (mid, mid+.6, radius*1.37),
           [(0, '00282f', .8), (.73, '002632', .54), (1, '012e39', 0)]), FIELD)
    a.path(a.paint('milk', (mid, mid-radius, mid, mid+radius),
           [(0, 'ffffff'), (.58, 'fafffe'), (.9, 'd6fff6'), (1, 'a8e5dd')]), disc(mid, mid, radius))
    a.layers.append('</g>')
    a.save()


def tray():
    # 1px 그늘 대신 빈칸을 둔다. 흰색과 검은색 모두 같은 알파를 쓴다.
    open_square = ('M5 11L4 11Q0 11 0 7L0 4Q0 0 4 0L7 0Q11 0 11 4L11 5L9 5L9 4'
                   'Q9 2 7 2L4 2Q2 2 2 4L2 7Q2 9 4 9L5 9Z')
    for name in ('control', 'idle', 'paused'):
        a = Art('tray-' + name, 16)
        a.path('#000000', open_square)
        if name == 'paused':
            a.path('#000000', 'M7 7L10 7L10 16L7 16ZM13 7L16 7L16 16L13 16Z')
        else:
            hole = disc(11.5, 11.5, 2.5) if name == 'idle' else ''
            a.path('#000000', disc(11.5, 11.5, 4.5) + hole, ' fill-rule="evenodd"')
        a.save()


if __name__ == '__main__':
    large('macos', 1024, 824)
    large('windows-256', 256, 250)
    for size in SMALL:
        small(size)
    adaptive()
    tray()
