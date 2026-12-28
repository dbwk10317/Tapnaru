"""Tapnaru 사용 설명서. 프로젝트 루트에서 python -X utf8 docs/guide/build.py 로 다시 만든다.

설치된 도구만 사용한다. 체험판과 팩은 읽기 전용이다. 작업 파일은 임시 폴더에 두고 검사를 마친 파일만 배포 위치에 쓴다.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timedelta, timezone
from html import escape
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from fontTools import subset
from fontTools.ttLib import TTFont
import pikepdf
from PIL import Image
from playwright.sync_api import sync_playwright

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent.parent
PRODUCT = json.loads((ROOT / 'contract/product.json').read_text('utf-8'))
NAME, VERSION = PRODUCT['name'], PRODUCT['version']
_work = tempfile.TemporaryDirectory(prefix='tapnaru-guide-', ignore_cleanup_errors=True)
TMP = Path(_work.name)
DEMO = ROOT / 'ui/dist/demo'
FONTS = ROOT / 'assets/fonts'
SCALE = 1.5
TABLET = (1280, 800)
HOST = (800, 610)
# 피사체 사이의 위치는 화면의 실제 레이아웃에서 구한다.
MARKS = ['.target-holder', '.app-id', '.home-button', '.app-actions button',
         '.mode-window', '.pages', '.keys', '.tools .library', '.tools .history',
         '.tools .edit-button', '.tools .settings', '.tools .drawer-toggle', '.app-dock']
MUTE_DEMO = '.demo,.exit-demo,.host-demo,.setup-demo,.scan-demo,.qr-layout .expires'
RECT = """sels => Object.fromEntries(sels.map(s => {
  const rr = [...document.querySelectorAll(s)].map(e=>e.getBoundingClientRect())
    .filter(r=>r.width && r.height);
  if(!rr.length) return [s,null];
  return [s,['left','top','right','bottom'].map((k,i)=>Math.round(
    (i<2?Math.min:Math.max)(...rr.map(r=>r[k]))))];
}))"""


def read(p):
    return Path(p).read_text(encoding='utf-8')


def put(p, content):
    Path(p).write_text(content, encoding='utf-8')


def require(test, why):
    if not test:
        raise ValueError(why)


def datalink(mime, data):
    return 'data:' + mime + ';base64,' + base64.b64encode(data).decode('ascii')


def png(scene, theme='light'):
    return TMP / f'{scene}-{theme}.png'


def capture(browser, names, theme='light'):
    """실제 장면만 띄운다. 시계와 그래프를 모든 그림에서 같은 시각에 멈춘다."""
    page = browser.new_page(device_scale_factor=SCALE, viewport=dict(width=1280, height=800),
                            locale='ko-KR', timezone_id='Asia/Seoul', color_scheme=theme)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    now = datetime(2026, 12, 25, 1, 24, tzinfo=timezone.utc)
    page.clock.install(time=now)
    page.clock.pause_at(now + timedelta(seconds=2))
    for name in names:
        host = name.startswith('pc-')
        scene = 'chrome' if name == 'quick-controls' else name.removeprefix('pc-')
        file = DEMO / ('Computer.html' if host else 'Tablet.html')
        w, h = (460, 310) if name in ('pc-captured', 'pc-compare') else HOST if host else TABLET
        page.set_viewport_size(dict(width=w, height=h))
        skin = ('aurora' if name in ('home', 'pc-overview') else 'silver') if theme == 'light' else 'space'
        # 첫 설치 안내에는 등록 후에 공유하는 AI 사용량을 넣지 않는다.
        extra = '&agents=off' if name == 'pc-firewall' else ''
        page.goto(f'{file.as_uri()}?scene={scene}&skin={skin}&theme={theme}&lang=ko&single=1{extra}')
        page.locator(MUTE_DEMO).evaluate_all("els=>els.forEach(e=>e.style.display='none')")
        page.evaluate('document.fonts.ready')
        page.wait_for_timeout(125)
        page.clock.run_for(850)
        if name == 'quick-controls':
            page.locator('.drawer-toggle').evaluate('b=>b.click()')
            page.clock.run_for(480)
            page.locator('.drawer .rail:not([inert]) .mix-card').wait_for(timeout=3000)
            require('Spotify' in page.locator('.mix-card').inner_text(), '앱별 음량')
        if name == 'library':
            page.get_by_role('button', name='더 보기', exact=True).first.evaluate('e => e.click()')
            page.clock.run_for(300)
        if name == 'sequence-edit':
            page.locator('.cap[data-cell="11"]').click()
            page.clock.run_for(700)
            page.wait_for_timeout(600)      # 창이 열리는 움직임은 멈춰 둔 시계를 따르지 않는다.
            page.clock.run_for(100)
        if not host and scene != 'scan' and not page.locator('html.glass').count():
            page.wait_for_timeout(300)
            page.clock.run_for(125)
        if not host and scene != 'scan':
            require(page.locator('html.glass').count(), f'유리 효과를 확인할 수 없음 / {name}')
        text = page.locator('body').inner_text()
        badge = page.locator(MUTE_DEMO).evaluate_all("els=>els.some(e=>e.getClientRects().length)")
        require(text.strip() and not badge and not errors, (name, errors, text[:140]))
        if name == 'controlling':
            boxes = page.evaluate(RECT, MARKS)
            require(all(boxes.values()), boxes)
            put(TMP / f'marks-{theme}.json', json.dumps(list(boxes.values())))
            if theme == 'light':
                models = page.evaluate("""() => Object.fromEntries(
                  [...document.querySelectorAll('[id^=sd-model-], [id^=sd-gap-]')]
                  .map(e=>[e.id,e.outerHTML]))""")
                put(TMP / 'symbols.json', json.dumps(models, ensure_ascii=False))
        rects = page.evaluate(RECT, [
            '.permission', '.registration', '.prompt', '.host-status', '.host-pane', '.host-view',
            '.setup-actions', '.comparison', '.choose', '.sheet',
            '.cap[data-cell="8"]', '.cap[data-cell="12"]', '.run-dock', '.step-list', '.advanced.open', '.app-id', '.top .app-actions',
        ])
        put(TMP / f'{name}-{theme}.json', json.dumps(dict(text=text, rects=rects), ensure_ascii=False))
        page.screenshot(path=png(name,theme))
        print(f'  {name} / {theme}', flush=True)
    page.close()


# 필요한 확대 부분은 CSS px로 기록한다. 기기 이름과 설정을 바꾸지 않는다.
CROPS = {
    'scan': (115, 46, 1165, 753),
    'typing': (245, 0, 970, 304),
    'pc-links': (0, 0, 800, 423),
}


def original(name):
    return {'night':'controlling', 'focus':'controlling', 'stop':'obs',
            'series-steps':'sequence-edit', 'series-run':'sequence-run', 'series-away':'sequence-elsewhere',
            'pc-pause':'pc-overview'}.get(name,name)


def crop_box(name, meta):
    rect = meta['rects']
    panels = {'pc-firewall':'.permission', 'pc-permissions':'.permission',
              'pc-qr':'.registration', 'pc-unpaired':'.host-status', 'pc-pause':'.host-status'}
    if name in panels:
        left,_,right,_ = rect['.host-pane']
        _,top,_,bottom = rect[panels[name]]
        return left,top-12 if name=='pc-qr' else 0,right,bottom+12
    if name == 'pc-captured':
        _,t,_,b = rect['.prompt']
        return 0,t-26,460,b+25
    if name in ('pair-choose','pair-compare'):
        if name=='pair-choose':
            _,t,_,b = rect['.choose']
            return 248,t-29,1032,b+22
        _,t,_,b = rect['.comparison']
        return 232,t-55,1048,b+69
    if name in ('settings','agents'):
        l,t,r,b = rect['.sheet']
        return (l+4,t+8,r-5,b-19) if name=='settings' else (l-11,t-10,r+10,b+12)
    if name == 'library':
        l,t,r,b = rect['.advanced.open']
        return l-35,t-114,r+35,b+16
    if name == 'unregistered':
        l = rect['.app-id'][0]
        _,t,r,b = rect['.top .app-actions']
        return l-12,t-12,r+18,b+10
    if name in ('series-steps','import'):
        l,t,r,b = rect['.sheet']
        return l-8,t-8,r+8,(rect['.step-list'][3]+84 if name=='series-steps' else b+8)
    if name == 'series-run':
        l,t,r,b = rect['.cap[data-cell="12"]']
        require('눌러서 멈추기' in meta['text'],name)
        return l-6,t-6,r+6,b+6
    if name == 'series-away':
        l,t,r,b = rect['.run-dock']
        return l-6,t-8,r+6,b+8
    if name in ('focus','stop'):
        l,t,r,b = rect['.cap[data-cell="8"]']
        require(('선택 항목 보기' if name == 'focus' else '녹화 중지') in meta['text'],name)
        return l-6,t-6,r+6,b+6
    return CROPS.get(name)


def still(name, theme):
    im = Image.open(png(original(name), theme)).convert('RGB')
    meta = json.loads(read(TMP / f'{original(name)}-{theme}.json'))
    area = crop_box(name,meta)
    if area:
        l,t,r,b = (round(p*SCALE) for p in area)
        require(0<=l<r<=im.width and 0<=t<b<=im.height,('그림 범위',name,area))
        im = im.crop((l,t,r,b))
    return im


def picture(name, alt):
    darkonly = name == 'night'

    def uri(im):
        buf = BytesIO()
        if name.startswith('pc-') or name == 'scan':
            im.save(buf, 'PNG', optimize=True)
            return datalink('image/png', buf.getvalue())
        im.save(buf, 'JPEG', quality=87, subsampling=0, optimize=True)
        return datalink('image/jpeg', buf.getvalue())

    im = still(name, 'dark' if darkonly else 'light')
    source = ''
    if not darkonly:
        dark = uri(still(name, 'dark'))
        source = f'<source media="screen and (prefers-color-scheme:dark)" srcset="{dark}">'
    return (f'<picture>{source}<img alt="{escape(alt,quote=True)}" width="{im.width}" '
            f'height="{im.height}" src="{uri(im)}"></picture>')


def shot(name, alt):
    return (f'<button type="button" class="shot s-{name}" aria-label="{escape(alt)} 확대">'
            f'{picture(name,alt)}</button>')


def diagram():
    """영역 가장자리와 번호 사이를 세로 또는 가로로 잇는다."""
    boxes = json.loads(read(TMP / 'marks-light.json'))
    require(boxes == json.loads(read(TMP / 'marks-dark.json')), '두 테마의 화면 좌표가 다릅니다.')
    lines = []
    for index, (l,t,r,b) in enumerate(boxes,1):
        if index == len(MARKS):
            u, x = -64, l - 5
            y = v = (t + b) / 2
            path = f'M{u} {v}H{x}'
        elif index != 7:
            x = (l+r)/2
            u = 996 + (index-8)*70 if index >= 8 else x + {2:-20, 3:-18, 4:18}.get(index, 0)
            v, y = -70, t-6
            path = f'M{u} {v}L{x} -4V{y}'
            if index in (1, 5):
                path += f'M{l+15} {y+6}v-6H{r-15}v6'
        else:
            y = v = (t+b)/2
            u, x = -64, l - 5
            path = f'M{u} {v}H{x}M{x+6} {t+16}h-6V{b-16}h6'
        lines.append(f'<path d="{path}"/><circle cx="{x}" cy="{y}" r="5"/>'
                     f'<circle cx="{u}" cy="{v}" r="30"/><text x="{u}" y="{v+12}">{index}</text>')
    return ('<button type="button" class="map" aria-label="열세 곳에 번호가 표시된 덱 화면 확대">'
            + picture('controlling','Blender의 오브젝트 키, 위쪽 도구와 하단의 실행 중인 앱')
            + '<svg viewBox="-100 -110 1480 910" aria-hidden="true">' + ''.join(lines) + '</svg></button>')


def markup(content):
    # 짧은 화면 이름 다음에 조사가 한 글자만 다음 줄에 남지 않도록 한다.
    content = re.sub(r'(‘[^‘’<>]{1,9}’(?:에서|으로|하면|[은는이가을를로와과]))',
                     r'<span class="nobr">\1</span>',content)
    content = content.replace('{{map}}',diagram())
    return re.sub(r'\{\{img ([-\w]+)\|([^}]+)\}\}', lambda m: shot(*m.groups()), content)


class Text(HTMLParser):
    def __init__(self, doc):
        super().__init__()
        self.parts = []
        self.feed(doc)
        self.value = ''.join(self.parts)

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        self.parts.extend(v for k, v in attrs if k in ('alt','aria-label','data-label'))


def fonts(body):
    """배포 파일의 글자만 담은 세 굵기의 WOFF. 본문에 SIL OFL 전문을 함께 둔다."""
    chars = set(Text(body).value + '0123456789차례닫기확대축소원래 크기화면에 맞추기그림 보기복사복사됨명령 선택')
    styles = []
    for weight, suffix in [(400,'Regular'), (600,'SemiBold'), (700,'Bold')]:
        face = TTFont(FONTS / f'Pretendard-{suffix}.otf', recalcTimestamp=False)
        live = set(map(chr,face.getBestCmap()))
        require(not chars - live - set('\t\n\r'), ('글꼴에서 빠진 문자',chars-live-set('\t\n\r')))
        opts = subset.Options()
        opts.name_IDs = [0,1,2,3,4,5,6,13,14,16,17]
        sub = subset.Subsetter(options=opts)
        sub.populate(text=''.join(sorted(chars & live)))
        sub.subset(face)
        # OFL의 예약 이름은 원본의 것이다. 문서 속 축소본만 개명하고 저작권과 라이선스는 보존한다.
        family = 'Tapnaru Guide Sans'
        full = f'{family} {suffix}'
        postscript = f'TapnaruGuideSans-{suffix}'
        for record in face['name'].names:
            if record.nameID in (1, 3, 4, 6, 16):
                new = record.toUnicode().replace('Pretendard', 'TapnaruGuideSans' if record.nameID in (3, 6) else family)
                record.string = new.encode(record.getEncoding())
        cff = face['CFF '].cff
        cff.fontNames[0] = postscript
        top = cff.topDictIndex[0]
        top.FamilyName, top.FullName = family, full
        for fd in top.FDArray:
            fd.FontName = postscript
        face.flavor = 'woff'
        buf = BytesIO()
        face.save(buf)
        data = datalink('font/woff',buf.getvalue())
        styles.append('@font-face{font-family:Tapnaru Guide Sans;font-weight:'+str(weight)+
                      ';font-display:swap;src:url('+data+') format("woff")}')
    return '\n'.join(styles)


def print_plan():
    # 앱을 추가할 때는 계약의 목록만 바꾼다. 인쇄판은 Windows에서 쓰는 배열만 센다.
    packs = {}
    for name in json.loads(read(ROOT / 'contract/packs.json')):
        pack = json.loads(read(ROOT / 'contract/packs' / (name + '.json')))
        if pack['modes'] and (name == 'common' or pack['match'].get('windows') or pack['match'].get('window')):
            packs[name] = pack
    counts = {k: sum(len(m['pages']) for m in p['modes']) for k,p in packs.items()}
    # 첫 장은 찾아보기와 실제 체험 화면이다. 한 앱의 배열은 붙여 둔다.
    pages = [[], [('common', counts.pop('common'))]]
    while counts:
        name = max(counts, key=counts.get)
        n = counts.pop(name)
        while n > 6:
            pages.append([(name,6)])
            n -= 6
        if n <= 0:
            continue
        page = [(name,n)]
        if n == 4:
            # 한 쪽짜리 팩이 마지막 장에 혼자 남지 않도록 빈 줄에 붙인다.
            extra = next((k for k in reversed(counts) if counts[k] == 1), None)
            if extra:
                page.append((extra, counts.pop(extra)))
        if n <= 2:
            # 마지막 한 줄과 함께 들어가는 팩을 고른다. 작은 팩만 있으면 두 줄을 채운다.
            other = next((k for k in reversed(counts) if counts[k] == 4), None)
            if other:
                page.append((other,counts.pop(other)))
            else:
                for key in sorted(counts, key=counts.get, reverse=True):
                    if counts[key] <= 2 and n + counts[key] <= 4:
                        n += counts[key]
                        page.append((key,counts.pop(key)))
        pages.append(page)
    return packs, pages


PACKS, PLAN = print_plan()


def atlas(first):
    """실제 팩, 토큰, 체험판의 SVG 정의를 쓴다. 기호의 빈 곳에 쓰이는 clipPath도 포함한다."""
    source = PACKS
    tokens = read(ROOT / 'ui/src/tokens.css')
    colors = dict(re.findall(r'\[data-palette=(\w+)\]\s*\{--accent-ink:(#[a-fA-F0-9]+)',tokens))
    nights = dict(re.findall(r'\[data-theme=dark\]\[data-palette=(\w+)\]\s*\{--hue:(#[a-fA-F0-9]+)',tokens))
    models = json.loads(read(TMP / 'symbols.json'))
    used, grids, pages, spots = set(), {}, [], {}
    names = {k:p['name']['ko'] for k,p in source.items()}
    stats = dict(cells=0, pairs=0, leads=0, empty=0)
    for n, groups in enumerate(PLAN,first):
        for name,_ in groups:
            spots.setdefault(name, n)

    def action(pack, key):
        if '.' in key:
            owner,key = key.split('.',1)
            pack = source[owner]
        return pack['actions'][key]

    def key_html(pack, val, lead):
        stats['cells'] += 1
        if not val:
            stats['empty'] += 1
            return '<div class="cell empty" aria-label="빈칸"></div>'
        key = val.partition('|')[0]
        small = ''
        if key.startswith('agent:'):
            label = key.split(':')[1].capitalize()
            icon = 'usage'
        elif key.startswith('program:'):
            label = '앱 ' + key.split(':')[1]
            icon = 'app'
        else:
            ref,_,num = key.partition(':')
            a = action(pack,ref)
            label = a['label']['ko'] + (' '+num if num else '')
            icon = a['icon']
            if a.get('pair'):
                stats['pairs'] += 1
                small = action(pack,a['pair'])['label']['ko']
            elif a.get('gesture') == 'hold':
                small = '길게 눌러 실행'
        used.add(icon)
        stats['leads'] += lead
        kind = 'cell lead' if lead else 'cell'
        second = f'<small>{escape(small)}</small>' if small else ''
        return (f'<div class="{kind}"><svg aria-hidden="true" viewBox="-4 -4 108 108">'
                f'<use href="#sd-model-{icon}"/></svg><b>{escape(label)}</b>{second}</div>')

    for name, pack in source.items():
        grids[name] = []
        for mode in pack['modes']:
            for number, group in enumerate(mode['pages'], 1):
                cells = group['cells']
                require(len(cells) == 12, (name,mode['id'],number))
                keys = ''.join(key_html(pack, cell, group.get('lead') == i)
                               for i,cell in enumerate(cells,1))
                title = escape(mode['label']['ko'])
                page_no = f'<span>{number}쪽</span>' if len(mode['pages']) > 1 else ''
                grids[name].append(f'<figure class="grid"><figcaption>{title}{page_no}</figcaption>'
                                   f'<div class="cells">{keys}</div></figure>')
    jumps = ''.join(f'<a href="#pack-{k}">{escape(names[k])}<span>{n}</span></a>'
                    for k,n in spots.items())
    index = ('<section id="layouts"><h2><span class="no">부록</span>앱별 배열</h2>'
             '<p>아래 표는 편집할 때의 순서입니다. 작은 글씨는 길게 누를 때의 동작입니다. '
             '<a class="spec" href="docs/Keys.md">동작과 단축키 전체</a></p>'
             f'<nav class="pack-index" aria-label="앱별 차례">{jumps}</nav>' + shot('catalog', '앱 보관함에서 전용 배열 체험하기') + '</section>')
    visited = set()
    for i,groups in enumerate(PLAN):
        plate = index if i == 0 else ''
        count = sum(n for _,n in groups)
        for name, n in groups:
            cont = name in visited
            attr = ' class="pack more"' if cont else f' class="pack" id="pack-{name}"'
            title = escape(names[name])
            tag = 'div' if cont else 'h3'
            tone = source[name]['palette']
            tiles, grids[name] = grids[name][:n],grids[name][n:]
            require(len(tiles)==n, ('부록 쪽수',name,n))
            plate += (f'<div{attr} style="--day:{colors[tone]};--night:{nights[tone]}">'
                      f'<{tag} class="app-title">{title}</{tag}>'
                      f'<div class="boards">{"".join(tiles)}</div></div>')
            visited.add(name)
        # 여섯 판을 넣는 면은 공통 세로 간격을 사용한다.
        size = 'index' if i == 0 else 'single' if len(groups)==1 else 'mixed'
        if size == 'mixed' and count <= 4:
            size += ' compact'
        pages.append((f'atlas {size} count-{count}',plate))
    require(not any(grids.values()) and stats['cells']==sum(n for page in PLAN for _,n in page)*12,('부록 누락',stats))
    defs = []
    for icon in sorted(used):
        if 'sd-gap-'+icon in models:
            defs.append(models['sd-gap-'+icon])
        defs.append(models['sd-model-'+icon])
    bank = '<svg class="bank" width="0" height="0" aria-hidden="true"><defs>'+''.join(defs)+'</defs></svg>'
    print('부록',len(source),'팩',stats,len(used),'아이콘',flush=True)
    return pages, bank


def document():
    manuscript = read(SRC / 'content.html').replace('{{version}}', VERSION).replace('{{product}}', NAME)
    # 부록에 실제로 실리는 Windows 전용 배열을 본문에서도 안내한다.
    names = {'files': '파일 탐색기', 'chrome': 'Chrome 계열'}
    apps = (names.get(k, p['name']['ko']) for k, p in PACKS.items() if k != 'common')
    manuscript = manuscript.replace('{{windows-apps}}', escape(', '.join(apps)))
    sheets = manuscript.strip().split('<!-- sheet -->')
    contents, pages = [], []
    for i,src in enumerate(sheets,1):
        for anchor,title in re.findall(r'<section id="([^"]+)">\s*<h2>([^<]+)</h2>', src):
            number = f'{len(contents)+1:02d}'
            contents.append((anchor,number,title,i))
            src = src.replace(f'<h2>{title}</h2>',f'<h2><span class="no">{number}</span>{title}</h2>')
        pages.append(('',src.strip()))
    require(len(contents)==19, '본문 장 수를 점검하세요.')
    appendix, bank = atlas(len(pages)+1)
    contents.append(('layouts','부록','앱별 배열',len(pages)+1))
    pages.extend(appendix)
    links = [f'<a href="#{k}"><span>{num}</span>{title}<b>{n}</b></a>'
             for k,num,title,n in contents]
    half = (len(links)+1)//2
    toc = ('<nav class="paper-toc" aria-label="차례"><b>차례</b><div>'+
           ''.join(links[:half])+'</div><div>'+''.join(links[half:])+'</div></nav>')
    menu = (f'<div class="bar"><a href="#cover">{NAME}</a><span id="where">{VERSION}</span>'
            '<button type="button" aria-controls="contents" aria-expanded="false">차례</button></div>'
            '<nav id="contents" aria-label="차례"><a href="#cover" class="start">차례</a>'
            + ''.join(links) + '</nav>')
    body = ''
    for i,(kind,leaf) in enumerate(pages,1):
        footer = '' if i==1 else (f'<footer><a href="#cover">{NAME}　사용 설명서</a>'
                                   f'<a href="#{"layouts" if kind else "cover"}">'
                                   f'{"앱별 배열" if kind else "차례"}</a><span>{i}</span></footer>')
        body += f'<div class="leaf {kind}">{leaf.replace("{{toc}}",toc)}{footer}</div>\n'
    dialog = ('<dialog aria-label="그림 보기"><div class="controls">'
              '<button type="button" id="fit">원래 크기</button>'
              '<button type="button" id="close">닫기</button></div>'
              '<div class="viewport"></div></dialog>')
    body = bank+'<div class="book">'+menu+'<main>'+body+'</main></div>'+dialog
    body = markup(body)
    css = fonts(body) + read(SRC / 'style.css')
    credits = read(ROOT / 'LICENSE') + '\n' + read(FONTS / 'LICENSE.txt')
    require('-->' not in credits, '라이선스에 HTML 주석을 닫는 문자열이 있습니다.')
    html = ('<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="color-scheme" content="light dark">'
            f'<title>{NAME} 사용 설명서</title>\n<!--\n'+credits+
            '\n-->\n<style>'+css+'</style></head><body>'+body+'<script>'+read(SRC/'reader.js')+
            '</script></body></html>')
    put(TMP/'Guide.html',html)
    return len(pages),contents


README_SHOTS = {
    'hero': ('spotify', 'dark'),
    'home': ('home', 'light'),
    'obs': ('obs', 'light'),
    'controls': ('quick-controls', 'dark'),
    'locked': ('waiting', 'dark'),
    'computer': ('pc-overview', 'light'),
}


def readme(browser):
    """README의 모든 그림은 예시 데이터를 넣은 앱 화면이다. 바깥 여백은 투명하게 둔다."""
    page = browser.new_page()
    for asset, (scene, theme) in README_SHOTS.items():
        raw = Image.open(png(scene, theme)).convert('RGB')
        w = 1200 if asset == 'computer' else 1280
        h = round(raw.height*w/raw.width)
        raw = raw.resize((w,h),Image.Resampling.LANCZOS)
        data = BytesIO()
        raw.save(data,'PNG',compress_level=1)
        url = datalink('image/png',data.getvalue())
        page.set_viewport_size(dict(width=w,height=h))
        rad = 18 if asset=='computer' else 27
        page.set_content(f'<!doctype html><style>body{{margin:0}} div{{width:{w}px;}}'
                         f'img{{display:block;border-radius:{rad}px}}</style><div><img src="{url}"></div>')
        img = Image.open(BytesIO(page.screenshot(omit_background=True))).convert('RGBA')
        dest = TMP / f'readme-{asset}.png'
        # 유리의 미세한 노이즈만 줄인다. 파일에 팔레트나 손실 압축 그림을 넣지 않는다.
        for step in (1,2,3,4,5,6,8):
            lut = [min(255,round(i/step)*step) for i in range(256)]
            reduced = img.point(lut*3+list(range(256)))
            reduced.save(dest, 'PNG', optimize=True)
            if dest.stat().st_size < 700_000:
                break
        print(dest.name, img.size, 'step',step,dest.stat().st_size,flush=True)
        require(dest.stat().st_size < 700_000, f'{asset} 그림 용량 초과')
    page.close()


# 그림과 달리 문서의 글자는 CSS의 최종 색(혼합색, 반투명 배경 포함)을
# sRGB로 변환해 검사한다. 번호의 배경인 SVG 원은 별도 처리한다.
CHECK_DOM = r"""gridCount => {
  const all = s=>[...document.querySelectorAll(s)];
  const problems = [], files=[], ids=new Set(), view=innerWidth;
  for (const el of all('[id]')) {
    if(ids.has(el.id)) problems.push('id 중복 '+el.id);
    ids.add(el.id);
  }
  for (const el of all('a[href], use[href]')) {
    const name=el.getAttribute('href');
    if (name.startsWith('#')) {
      if(!ids.has(name.slice(1))) problems.push('잘못된 링크 '+name);
    } else files.push(name);
  }
  for (const im of document.images) {
    if (!im.complete || !im.naturalWidth || !im.alt || !im.currentSrc.startsWith('data:image/'))
      problems.push('그림 '+im.alt);
  }
  for (const el of all('.cell use')) {
    if(!el.getBBox().width) problems.push('기호 '+el.getAttribute('href'));
  }
  const grids=all('.cells');
  if (grids.length!==gridCount || grids.some(el=>el.children.length!==12 ||
      new Set([...el.children].map(c=>c.offsetLeft)).size!==4 ||
      new Set([...el.children].map(c=>c.offsetTop)).size!==3)) problems.push('4열 3행 배열');
  if (!document.fonts.check('400 17px Tapnaru Guide Sans','한글') ||
      [...document.fonts].some(f=>f.status!=='loaded')) problems.push('글꼴');
  const canvas=document.createElement('canvas');
  canvas.width=canvas.height=1;
  const ctx=canvas.getContext('2d',{willReadFrequently:true}), cache=new Map();
  function rgba(css) {
    if(!cache.has(css)) {
      ctx.clearRect(0,0,1,1); ctx.fillStyle=css; ctx.fillRect(0,0,1,1);
      cache.set(css,[...ctx.getImageData(0,0,1,1).data]);
    }
    return cache.get(css);
  }
  function over(f,b) {
    const a=f[3]/255;
    return [0,1,2].map(i=>f[i]*a+b[i]*(1-a)).concat(255);
  }
  const paints=new Map();
  function ground(e) {
    if (!e) return [255,255,255,255];
    if(!paints.has(e)) paints.set(e,over(rgba(getComputedStyle(e).backgroundColor),ground(e.parentElement)));
    return paints.get(e);
  }
  function lum(c) {
    const f = x=>x<=.04045 ? x/12.92 : ((x+.055)/1.055)**2.4;
    return [.2126,.7152,.0722].reduce((s,v,i)=>s+v*f(c[i]/255),0);
  }
  let min=99, count=0;
  function ratio(el,s,ink,bg) {
    let a=lum(over(rgba(ink),bg)), b=lum(bg);
    const value=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
    count++; min=Math.min(min,value);
    if(value<4.5) problems.push('글자 대비 '+value.toFixed(2)+' '+el.textContent.trim().slice(0,32));
  }
  for (const e of all('body *:not(script):not(style)')) {
    if(e.closest('.bank')) continue;
    const rect=e.getBoundingClientRect();
    if (!rect.width || !rect.height) continue;
    const s=getComputedStyle(e);
    if(s.visibility!=='visible') continue;
    if (!matchMedia('print').matches && (rect.left < -1 || rect.right>view+1))
      problems.push('화면 밖 '+e.tagName+'/'+e.className+' '+Math.round(rect.right));
    if (e.clientWidth && e.scrollWidth>e.clientWidth+1 && !e.closest('svg') && e.id!=='where')
      problems.push('가로 넘침 '+e.tagName+'/'+e.className+' '+(e.scrollWidth-e.clientWidth));
    if (e.matches('.cell') && e.scrollHeight>e.clientHeight+1) problems.push('키 밖 '+e.innerText);
    if ([...e.childNodes].some(n=>n.nodeType===3 && n.textContent.trim())) {
      const svg=e.matches('svg text');
      let bg=ground(e);
      if(e.matches('.map text')) bg=rgba(getComputedStyle(e.previousElementSibling).fill);
      ratio(e,s,svg ? s.fill : s.color,bg);
    }
    if(e.matches('li,td')) {
      const before=getComputedStyle(e,'::before');
      if(!['none','normal','""'].includes(before.content)) ratio(e,before,before.color,over(rgba(before.backgroundColor),ground(e)));
    }
  }
  if(document.documentElement.scrollWidth>view+1) problems.push('문서 가로 넘침');
  if (matchMedia('print').matches) {
    for(const [i,p] of all('.leaf').entries()) {
      const bottom=p.querySelector('footer')?.getBoundingClientRect().top || p.getBoundingClientRect().bottom;
      const edge=Math.max(...[...p.querySelectorAll('section,.grid')].map(x=>x.getBoundingClientRect().bottom));
      if(edge>bottom-30) problems.push((i+1)+'쪽 아래 여백 부족 '+Math.round(bottom-edge));
    }
  }
  return {problems:problems.slice(0,10),files,minimum:min.toFixed(2),count};
}"""


def check_document(browser, target, render=True):
    """복사한 단일 파일을 오프라인으로 열어 두 테마와 인쇄용 판을 검사한다."""
    ctx = browser.new_context(locale='ko-KR', offline=True, color_scheme='light')
    page = ctx.new_page()
    errors = []
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.on('request',lambda r: errors.append(r.url[:120]) if r.url.startswith(('http:', 'https:')) else None)
    page.goto(target.as_uri())

    def audit(label):
        page.evaluate('document.fonts.ready')
        # 테마 변경 직후 picture의 이전 이미지가 취소될 수 있다.
        page.evaluate('new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))')
        page.evaluate('Promise.all([...document.images].map(i=>i.decode()))')
        page.evaluate('new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))')
        report = page.evaluate(CHECK_DOM,sum(n for page in PLAN for _,n in page))
        require(not errors and not report['problems'], (label,errors,report['problems']))
        require(report['files']==['docs/Keys.md'] and all((ROOT/f).is_file() for f in report['files']),
                ('외부 링크',report['files']))
        print(f"  {label}: 글자 {report['count']}곳, 최저 {report['minimum']}:1", flush=True)

    for theme in ('dark','light'):
        page.emulate_media(media='screen',color_scheme=theme)
        for width in (390,820,1280,1600):
            page.set_viewport_size(dict(width=width,height=800))
            audit(f'{width} / {theme}')
    page.set_viewport_size(dict(width=390,height=840))
    page.locator('.bar button').click()
    audit('휴대전화 차례')
    page.locator('#contents a[href="#pair"]').click()
    page.wait_for_selector('#contents a[href="#pair"][aria-current]',state='attached')
    page.locator('.s-pair-compare').click()
    page.wait_for_selector('dialog[open] .viewport img')
    page.locator('#fit').click()
    require(page.locator('.viewport.full').count(),'그림 확대 실패')
    page.keyboard.press('Escape')
    page.wait_for_selector('dialog',state='hidden')
    page.locator('.bar a').click()
    page.evaluate('window.scrollTo(0,0)')
    page.set_viewport_size(dict(width=1280,height=800))
    page.locator('#contents a[href="#screen"]').click()
    page.wait_for_selector('#contents a[href="#screen"][aria-current]')
    page.locator('button.map').click()
    page.wait_for_selector('dialog[open] .map svg')
    page.locator('#close').click()
    # URL의 fragment가 인쇄용 링크나 첫 페이지에 남지 않게 새로 연다.
    page.goto(target.as_uri())
    page.set_viewport_size(dict(width=795,height=1123))
    page.emulate_media(media='print', color_scheme='light')
    audit('A4')
    if render:
        page.pdf(path=TMP/'chrome.pdf', print_background=True, prefer_css_page_size=True,
                 tagged=True, outline=True, display_header_footer=False)
    ctx.close()


def finish_pdf(contents):
    """Chrome이 로컬 링크를 절대 경로로 바꾸므로 출판물 기준의 상대 링크를 복구한다."""
    with pikepdf.open(TMP/'chrome.pdf') as pdf:
        pdf.docinfo['/Creator'] = NAME
        pdf.docinfo['/Title'] = f'{NAME} 사용 설명서'
        pdf.Root.Lang = pikepdf.String('ko-KR')
        for p in pdf.pages:
            for a in p.get('/Annots',[]):
                if '/A' in a and '/URI' in a.A:
                    require(str(a.A.URI).endswith('/docs/Keys.md'), '예상하지 않은 PDF 외부 링크')
                    a.A.URI = pikepdf.String('docs/Keys.md')
        dests = pdf.Root.Dests
        # 제목 위 여백을 남기고 넘긴다. 한 면의 두 번째 장도 해당 제목으로 간다.
        for name, dest in dests.items():
            if str(dest[1])=='/XYZ':
                dest[2] = 0
                dest[3] = min(float(dest[0].MediaBox[3]),float(dest[3])+30)
        def item(label,key):
            return pikepdf.OutlineItem(label,destination=dests['/'+key])
        with pdf.open_outline() as outline:
            root = [item('차례','cover')]
            for key,number,title,_ in contents:
                root.append(item(f'{number}  {title}',key))
            data = PACKS
            for name in dict.fromkeys(k for page in PLAN for k,_ in page):
                root[-1].children.append(item(data[name]['name']['ko'],'pack-'+name))
            outline.root[:] = root
        pdf.save(TMP/'Guide.pdf',compress_streams=True,object_stream_mode=pikepdf.ObjectStreamMode.generate)


def check_pdf(path, expected, contents):
    with pikepdf.open(path) as pdf:
        require(len(pdf.pages)==expected, ('인쇄 쪽 나눔',len(pdf.pages),expected))
        refs = {p.objgen:i for i,p in enumerate(pdf.pages,1)}
        destinations = {k:refs[v[0].objgen] for k,v in pdf.Root.Dests.items()}
        for key,_,title,num in contents:
            require(destinations['/'+key]==num,('차례 쪽',title,num))
        first = {}
        for num,groups in enumerate(PLAN,expected-len(PLAN)+1):
            for key,_ in groups:
                first.setdefault(key,num)
                require(destinations['/pack-'+key] == first[key],('부록 시작 쪽',key))
        with pdf.open_outline() as outline:
            require(len(outline.root)==len(contents)+1 and len(outline.root[-1].children)==len(PACKS),
                    '책갈피 확인 실패')
        jumps,refs_external=0,0
        for i,p in enumerate(pdf.pages,1):
            w,h = map(float,p.MediaBox[2:])
            require(abs(w-595.28)<1.5 and abs(h-841.89)<1.5,('A4 크기',w,h))
            for a in p.get('/Annots',[]):
                if '/Dest' in a:
                    require(str(a.Dest) in destinations,('PDF 연결',i,a.Dest))
                    jumps += 1
                elif '/A' in a:
                    require(str(a.A.get('/URI'))=='docs/Keys.md',('PDF 외부 연결',i))
                    refs_external += 1
        require(jumps>=len(contents)+len(PACKS) and refs_external, '빠진 PDF 링크')
        require(len(pdf.pages[0].Annots)==len(contents),'표지의 차례가 모두 연결되지 않았습니다.')

    def inspect(tool,*options):
        exe = shutil.which(tool)
        require(exe, f'Poppler의 {tool}을 찾을 수 없습니다. PATH에 Poppler 실행 폴더를 추가하세요.')
        return subprocess.check_output([exe, *options], encoding='utf-8',
                                       creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))

    faces = inspect('pdffonts',path).splitlines()[2:]
    require(faces and all('TapnaruGuideSans-' in line and line.split()[-5:-2]==['yes']*3 for line in faces),
            ('PDF 글꼴, 부분 포함 또는 유니코드 문자표',faces))
    text = inspect('pdftotext','-layout','-enc','UTF-8',path,'-')
    lines = text.split('\f')
    for k,_,title,i in contents:
        require(title.replace(' ','') in re.sub(r'\s','',''.join(lines[i-1])),('PDF 제목',title))
    for phrase in (f'{NAME}-{VERSION}-Tablet.apk',
                   f'{NAME}-{VERSION}-Windows.exe','음악과 앱별 음량','태블릿 입력 일시 정지'):
        require(phrase in text, ('문자 추출',phrase))
    require('체험 중' not in text and not re.search(r'[A-Za-z]:[/\\]|file:///',text),'PDF 경로 또는 체험 표시')
    print('PDF',expected,'쪽',jumps,'내부 링크, 외부 링크',refs_external,'글꼴',len(faces),'개 포함',flush=True)


def main():
    parser = argparse.ArgumentParser(description='Tapnaru의 HTML과 PDF 설명서를 만든다.')
    parser.add_argument('--readme', action='store_true', help='예시 데이터로 README의 화면 여섯 장을 갱신한다.')
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome',headless=True)
        names = sorted(set(original(n) for n in re.findall(r'\{\{img ([-\w]+)\|',read(SRC/'content.html'))))
        for theme in ('light','dark'):
            extra = {n for n, t in README_SHOTS.values() if t == theme} if args.readme else set()
            capture(browser, sorted(set(names) | extra | {'catalog'}), theme)
        if args.readme:
            readme(browser)
        expected,contents = document()
        check_document(browser,TMP/'Guide.html')
        browser.close()
    finish_pdf(contents)
    check_pdf(TMP/'Guide.pdf',expected,contents)
    outputs = {TMP / f'Guide.{ext}':ROOT / f'Guide.{ext}' for ext in ['html','pdf']}
    if args.readme:
        outputs.update({TMP / ('readme-'+k+'.png'):ROOT/'docs/images'/('readme-'+k+'.png')
                        for k in README_SHOTS})
    for path in outputs:
        limit = {'.html':12_000_000,'.pdf':20_000_000,'.png':700_000}[path.suffix]
        require(0 < path.stat().st_size < limit, ('용량 초과',path.name))
        if path.suffix=='.png':
            with Image.open(path) as im:
                im.verify()
    for src,dst in outputs.items():
        shutil.copyfile(src,dst)
        require(src.read_bytes()==dst.read_bytes(),dst.name)
        print(f'{dst.name}  {dst.stat().st_size:,} bytes')


if __name__ == '__main__':
    main()
