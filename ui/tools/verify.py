"""빌드한 WebView를 Chrome에서 검사한다. API 모의 상태와 브라우저 체험판을 각각 사용한다."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import asyncio
import functools
import base64
import http.server
import itertools
import json
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import threading
import time
import host_verify
from contrast import LOCATE, MASK, RESTORE, pixels

from playwright.async_api import async_playwright
from contract_checks import fit_overlay
from journey import journey
from regression import regression

UI = Path(__file__).resolve().parents[1]
GRID = json.loads((UI / 'design/grid.json').read_text(encoding='utf8'))
AUDIT = (UI / "tools/audit.js").read_text(encoding="utf8")
THEMES = ["light", "dark"]
LANGS = ["ko", "en"]
SIZES = [(1180, 738), (1024, 640), (1366, 768), (1920, 1200), (800, 1280), (390, 844)]
DECK_SHOTS = {
    (scene, "dark", "ko"): scene for scene in (
        "apps", "home", "files", "controlling", "mesh", "sculpt", "resolve", "unregistered",
        "waiting", "switching", "disconnected", "delayed", "blocked", "states", "monitor",
        "edit", "settings", "library", "history", "lock", "blank", "versions", "terminal",
        "key-options", "agents", "output", "lockedKeys", "chrome", "spotify"
    )
}
HOST_SHOTS = {"overview", "elsewhere", "permissions", "compare", "matched", "pair-compare", "pair-matched", "recorder", "confirm", "qr", "apps", "log", "monitor", "settings", "tablets", "captured", "rejected"}
NEW_HOST = {
    "links": ("host-links", "light", 720),
    "webAdd": ("host-web", "dark", 720),
    "logPreview": ("host-export", "light", 1100),
    "myShortcuts": ("host-shortcuts", "dark", 1100),
}
OVERLAYS = {"confirm", "compare", "matched", "recorder", "captured", "rejected"}
ERRORS = []
GEOMETRY = {}
MINIMUM = {}


class FixtureServer(http.server.ThreadingHTTPServer):
    request_queue_size = 64


class Server(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # 한 번의 검수에서는 이미 빌드한 같은 글꼴과 재료를 되읽는다.
        self.send_header("Cache-Control", "public,max-age=600")
        super().end_headers()

    def log_message(self, *_):
        pass


def scene_list(path: str, group='scenes'):
    source = (UI / "src/sim" / path).read_text(encoding="utf8")
    values = re.search(r"export const " + group + r"\s*=\s*\[([^\]]+)", source)
    return re.findall(r"""['"]([^'"]+)['"]""", values[1])


async def check_surface(browser, base: str, host: bool, proofs: Path | None, setup_dir: Path | None, part=(1, 1)):
    queue = asyncio.Queue()
    scenes = scene_list("host.ts" if host else "fixtures.ts")
    setup = [] if host else scene_list("fixtures.ts", "setupScenes")
    scenes.extend(name for name in setup if name not in scenes)
    if not host:
        # 처음부터 시트나 키보드 초점을 지정하는 체험판 주소는 일반 상태 목록과 분리한다.
        extra = ("key-options", "agents", "home&agents=full", "home&agents=unknown", "home&agents=stale",
                 "home&agents=off", "home&agents=two", "output", "versions", "quick-controls", "volume", "volume-explore",
                 "terminal", "console", "chromium", "hwp", "hancell", "affinity", "krita", "outlook",
                 "sequence-run", "sequence-done", "sequence-stopped", "sequence-elsewhere", "sequence-elsewhere-done",
                 "sequence-elsewhere-stopped", "sequence-long", "sequence-locked", "sequence-edit", "sequence-new",
                 "import", "import-same", "import-none", "catalog", "zoom", "vscode", "teams", "lightroom", "premiere")
        scenes.extend(name for name in extra if name not in scenes)
    for scene, theme, lang in itertools.product(scenes, THEMES, LANGS):
        width, height = ((460, 420) if scene in OVERLAYS else (720, 560)) if host else (1280, 800)
        key = (scene, theme, lang)
        shot = None
        if host and lang == "ko" and theme == ("dark" if scene in ("apps", "qr", "recorder") else "light") and scene in HOST_SHOTS:
            shot = "host-" + scene
        if not host:
            shot = DECK_SHOTS.get(key)
        queue.put_nowait((scene, theme, lang, width, height, 1, shot))
    if not host:
        if setup_dir:
            for scene, theme, lang, (h, scale) in itertools.product(setup, THEMES, LANGS, [(432, 1), (432, 1.5), (800, 1.5)]):
                queue.put_nowait((scene, theme, lang, 1280, h, scale, None))
        for (w,h), theme, lang in itertools.product([(720,560), (1100,800), (800,1280), (390,844)], THEMES, LANGS):
            queue.put_nowait(("scan", theme, lang, w, h, 1, None))
        for theme, scale, (w,h,lang) in itertools.product(THEMES, [1,1.5], [(1280,800,"ko"), (390,844,"en")]):
            if w == 1280 and scale == 1:
                continue
            queue.put_nowait(("waiting", theme, lang, w, h, scale, None))
        for scene, lang in itertools.product(["apps","home","files","home&agents=full","agents"], LANGS):
            queue.put_nowait((scene, "dark", lang, 1024, 640, 1.5, None))
        for theme, lang, (width,height) in itertools.product(THEMES, LANGS, [(1280,800),(1024,640),(390,844)]):
            queue.put_nowait(('obs-studio', theme, lang, width, height, 1.5, None))
        for scene in ('obs-one','obs-paused','obs-retry','obs-many','obs-behind','obs-closed','obs-off','obs-studio'):
            for width, height in [(320,568),(960,580),(1024,640)]:
                if width == 1024 and scene == 'obs-studio':
                    continue
                queue.put_nowait((scene, 'dark', 'en', width, height, 1.5, None))
        for scene, lang in itertools.product(('chrome', 'spotify', 'vscode', 'obs', 'zoom', 'teams', 'waiting', 'catalog'), LANGS):
            queue.put_nowait((scene, 'light', lang, 960, 600, 1.15, None))
            queue.put_nowait((scene, 'light', lang, 960, 580, 1.5, None))
            if scene != 'chrome':
                queue.put_nowait((scene, 'dark', lang, 1280, 800, 1.3, None))
        for scene, lang, (w,h) in itertools.product(('chrome','spotify','controlling'), LANGS, [(1280,800),(1024,640),(960,580),(800,1280),(390,844)]):
            queue.put_nowait((scene + '&drawer=1', "dark", lang, w, h, 1.5, None))
        for scene, theme, lang in itertools.product(('chrome','obs-studio','spotify','vscode'), THEMES, LANGS):
            queue.put_nowait((scene + '&drawer=1', theme, lang, 1280, 800, 1.3, None))
        for width, height in SIZES:
            for scene in ["controlling", "states", "long", "waiting", "mesh"]:
                queue.put_nowait((scene, "dark", "en", width, height, 1, {800: 'portrait',390:'phone'}.get(width) if scene == 'controlling' else None))
        for scale, scene, lang in itertools.product([1.15, 1.3, 1.5], ["long", "states", "mesh", "chrome", "settings", "apps", "home", "files"], LANGS):
            queue.put_nowait((scene, "dark", lang, 1280, 800, scale, "upsized" if (scene,lang,scale)==("long","en",1.5) else None))
    else:
        for scene in scenes:
            if scene in OVERLAYS:
                continue
            if scene in NEW_HOST or scene in ("linkFailed", "manyShortcuts"):
                for theme, lang in itertools.product(THEMES, LANGS):
                    queue.put_nowait((scene, theme, lang, 1100, 800, 1, None))
            else:
                queue.put_nowait((scene, "dark", "en", 1100, 800, 1, None))
    # 나누어 맡을 때는 n장에 한 장씩 가져간다. 오래 걸리는 화면이 한쪽에 몰리지 않는다.
    mine, of = part
    jobs = [queue.get_nowait() for _ in range(queue.qsize())]
    for job in jobs[mine - 1::of]:
        queue.put_nowait(job)
    total = queue.qsize()
    product = "host" if host else "deck"

    async def work(engine):
        ctx = await engine.new_context(has_touch=not host, device_scale_factor=1 if host else 1.5)
        # 정지 화면에서는 재질이 움직이는 중간을 재지 않는다. 실제 움직임은 interaction에서 따로 누른다.
        page = await ctx.new_page()
        if not host:
            await page.emulate_media(reduced_motion='reduce')
        cdp = await ctx.new_cdp_session(page)
        async def capture():
            png = await cdp.send('Page.captureScreenshot', {'format':'png', 'captureBeyondViewport':False,
                'optimizeForSpeed':True})
            return base64.b64decode(png['data'])
        page.on("pageerror", lambda exc: ERRORS.append((page.url, str(exc))))
        page.on("console", lambda msg: ERRORS.append((page.url, msg.text[:190])) if msg.type == "error" else None)
        while not queue.empty():
            scene, theme, lang, w, h, scale, shot = queue.get_nowait()
            desc = f"{product} {scene} {theme} {lang} {w}x{h} ×{scale}"
            await page.set_viewport_size({"width": w, "height": h})
            model = "Deck" if not host and scene == "first" else "Tapnaru Studio"
            # 정확한 1280×800 격자는 독을 켜고 끈 두 경우 모두 확인한다.
            basic = not host and scene == "controlling" and w == 1280 and scale == 1
            if basic:
                await page.goto(f"{base}/{product}/index.html?scene={scene}&theme={theme}&lang={lang}&scale={scale}&product={model}&dock=0")
                await page.locator('.cap').first.wait_for()
                assert not await page.locator('.app-dock').is_visible()
                await page.evaluate("""grid=>{
                  const caps=[...document.querySelectorAll('.cap')];
                  if(caps.length!==grid.keys.length)throw Error('missing buttons');
                  caps.forEach((el,i)=>{
                    const r=el.getBoundingClientRect(), box=grid.keys[i], art=el.querySelector('.key-art').getBoundingClientRect();
                    if(r.x!==box.x || r.y!==box.y || r.width!==box.w || r.height!==box.h || art.width!==72 || art.height!==72 ||
                       parseFloat(getComputedStyle(el).borderTopLeftRadius)!==box.r ||
                       el.querySelector('.label').getBoundingClientRect().top-art.bottom!==18 ||
                       [art.x,art.y].some(n=>Math.abs(n*grid.dpr-Math.round(n*grid.dpr))>.02))throw Error('독을 끈 격자 '+i);
                  });
                }""", GRID)
            await page.goto(f"{base}/{product}/index.html?scene={scene}&theme={theme}&lang={lang}&scale={scale}&product={model}")
            await page.evaluate("document.fonts.ready")
            if not host and scene.endswith('&drawer=1'):
                scene = scene.split('&')[0]
                await page.locator('.drawer-toggle').click()
                await page.locator('.rail:not([inert])').wait_for()
            if not host and scene in ('sequence-edit','sequence-new'):
                await page.locator('[data-cell="11"]' if scene == 'sequence-edit' else '[data-cell="10"]').evaluate('e=>e.click()')
                if scene == 'sequence-new':
                    await page.locator('.edit-mode .segments button').last.evaluate('e=>e.click()')
                    await page.locator('.step-add').evaluate('e=>e.click()')
                    await page.locator('.step-set').first.evaluate('e=>e.click()')
            if not await page.locator("main").count():
                ERRORS.append((desc, "초기 화면 없음"))
                continue
            if host and scene in OVERLAYS:
                await fit_overlay(page)
            if not host and (scene == 'obs' or scene.startswith('obs-')):
                expected = {'obs-one': 1, 'obs-closed': 0, 'obs-off': 0}.get(scene, 5)
                if expected:
                    await page.locator('.key-face[data-view] .still').nth(expected-1).wait_for(state='attached', timeout=5000)
                assert await page.locator('.still').count() == expected, desc
                assert await page.locator('.scene [data-lit=on]').count() == int(bool(expected)), desc
                assert await page.locator('.scene [data-lit=next]').count() == int(scene == 'obs-studio'), desc
                clocks = 2 if scene in ('obs-studio','obs-retry') else int(bool(expected) and scene not in ('obs-idle','obs-one'))
                assert await page.locator('.job-button:not([hidden]) .output-clocks:not([hidden]) .output-clock:not([hidden])').count() == clocks, desc
                active = page.locator('[data-shape=scenes] .scene [data-lit=on] .scene-clock:visible')
                adaptive = w >= 960 and h >= 580 and w >= h
                assert await active.count() == (clocks if adaptive else 0), desc
                if adaptive and scene in ('obs-retry', 'obs-paused'):
                    state = 'paused' if scene == 'obs-paused' else 'reconnecting'
                    assert await page.locator(f'.scene-clock[data-state={state}]:visible').count() == 1, desc
            await page.evaluate("() => document.getAnimations().forEach(a=>{if(isFinite(a.effect?.getComputedTiming().endTime))a.finish()})")
            for issue in await page.evaluate(AUDIT):
                ERRORS.append((desc, issue))
            if not host and scale == 1 and w == 1280 and scene == "controlling":
                boxes = await page.locator(".cap").evaluate_all("els=>els.map(e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height]})")
                assert len(boxes) == 12
                GEOMETRY[(theme, lang)] = boxes
                assert not await page.locator('.rail').is_visible()
                await page.locator('.drawer-toggle').click()
                await page.locator('.rail:not([inert])').wait_for()
                await page.evaluate("""grid=>{
                  const same=(e,box,radius=box.r)=>{
                    const r=e.getBoundingClientRect(), style=getComputedStyle(e);
                    if (r.x!==box.x || r.y!==box.y || r.width!==box.w || r.height!==box.h ||
                        radius && Math.min(r.width/2,r.height/2,parseFloat(style.borderTopLeftRadius))!==radius)
                      throw Error("격자와 화면의 좌표·반지름 불일치 " + e.className + " " + JSON.stringify(r));
                  };
                  same(document.querySelector('.top'),grid.header,0);
                  same(document.querySelector('.ports'),grid.target);
                  const dock = document.querySelector('.app-dock'), box = dock.getBoundingClientRect();
                  const saved = grid.dock.h + grid.dock.gap;
                  if (!dock.inert || box.y!==grid.dock.y || box.height!==grid.dock.h || box.x+box.width/2!==grid.width/2 ||
                      !dock.querySelector('button') || dock.querySelector('button').offsetWidth!==grid.dock.hit)
                    throw Error('독의 위치와 크기 ' + JSON.stringify(box));
                  same(document.querySelector('.key-area'),{...grid.sheet,h:grid.sheet.h-saved},0);
                  document.querySelectorAll('.cap').forEach((el,i)=>{
                    const cell=grid.keys[i]; same(el,{...cell,y:cell.y-Math.floor(i/4)*saved/3,h:cell.h-saved/3});
                    const art=el.querySelector('.key-art').getBoundingClientRect();
                    const label=el.querySelector('.label').getBoundingClientRect();
                    if (art.width!==grid.dock.art || art.height!==grid.dock.art || label.top-art.bottom!==grid.dock.labelGap ||
                        [art.x,art.y].some(n=>Math.abs(n*grid.dpr-Math.round(n*grid.dpr))>.02))
                      throw Error('독을 켠 기호, 물리 화소 정렬, 이름과의 간격 확인 '+i);
                  });
                  same(document.querySelector('.drawer-panel'),grid.drawer);
                  const rail={metrics:'.metrics',job:'.job-button',sound:'.sound-row',volume:'.bar',
                    mic1:'.mic',mic2:'.other-mic',capture:'.capture'};
                  for(const [name,selector] of Object.entries(rail))same(document.querySelector(selector),grid.rail[name]);
                }""", GRID)
                await page.keyboard.press("Escape")
                await page.locator(".drawer").wait_for(state="hidden")
            if scale >= 1.3 and not host and scene not in setup and scene not in ('waiting', 'lock', 'catalog') and w >= 960 and w > h >= 580:
                shape = await page.locator(".key-area").get_attribute("data-shape")
                expected = {'chrome':'navigation', 'files':'navigation', 'long':'timeline', 'spotify':'player',
                            'vscode':'list', 'zoom':'focus', 'teams':'focus'}.get(scene)
                if scene.startswith('obs') and scene != 'obs-off':
                    expected = 'scenes'
                assert shape == expected, (desc, shape, expected)
                if not shape:
                    assert await page.locator(".keys").evaluate("e=>getComputedStyle(e).gridTemplateColumns.split(' ').length") == 4, desc
            if not host and scene in ('waiting', 'lock'):
                assert await page.locator('.dashboard').is_visible() and not await page.locator('.keys').is_visible(), desc
            if w == 390 and scene == 'controlling' and not host:
                assert await page.locator(".keys").evaluate("e=>getComputedStyle(e).gridTemplateColumns.split(' ').length") == 2
            if host and scene in NEW_HOST:
                label, color, size = NEW_HOST[scene]
                if lang == 'ko' and color == theme and size == w:
                    shot = label
            if scene == 'scan':
                assert await page.evaluate("""() => {
                  const r = s => document.querySelector(s).getBoundingClientRect();
                  const frame = r('.scan-frame'), qr = r('.sample-monitor .qr');
                  const clear = innerHeight <= 500 ?
                    r('.scan-info').right < frame.left && r('.scan-foot').left > frame.right :
                    r('.scan-info').bottom < frame.top && r('.scan-foot').top > frame.bottom;
                  return clear &&
                    qr.left > frame.left && qr.right < frame.right && qr.top > frame.top && qr.bottom < frame.bottom &&
                    r('.scan-foot').bottom <= innerHeight && document.querySelector('.scanner').scrollHeight <= innerHeight;
                }"""), desc
            if proofs and ((host and scene in (*NEW_HOST, 'linkFailed', 'manyShortcuts')) or (not host and scene == 'scan')):
                await page.screenshot(path=proofs / f'{scene}-{w}-{theme}-{lang}.png', animations="disabled", scale="css")
            if scene in setup and w == 1280:
                assert await page.locator('.scanner,.wizard').is_visible(), desc
                if scene != 'scan':
                    assert await page.locator('.sheet-body').evaluate('e=>e.scrollHeight <= e.clientHeight + 1'), desc
                if setup_dir:
                    await page.screenshot(path=setup_dir / f'{scene}-{w}x{h}-{scale}-{theme}-{lang}.png', animations="disabled")
            if not host:
                if scene == 'pending':
                    await page.locator('.keys.pending').wait_for(state='attached')
                elif scene not in setup:
                    await page.locator('.cap[data-phase=settling]').first.wait_for(state='detached', timeout=3000)
                if scene != 'scan':
                    await page.locator('html.glass').wait_for(state='attached', timeout=5000)
                await page.evaluate("() => {document.getAnimations().forEach(a=>a.timeline===document.timeline&&isFinite(a.effect?.getComputedTiming().endTime)&&a.finish());return new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok()))) }")
                if proofs and shot:
                    await page.screenshot(path=proofs / (shot + ".png"), animations="disabled")
                info = await page.evaluate(LOCATE)
                normal = await capture()
                await page.evaluate(MASK)
                plain = await capture()
                await page.evaluate(RESTORE)
                issues, low = await asyncio.to_thread(pixels, info, normal, plain)
                for issue in issues:
                    ERRORS.append((desc, issue))
                MINIMUM[theme] = min(MINIMUM.get(theme,(22.,'','')),(*low,desc))
            elif proofs and shot:
                await page.screenshot(path=proofs / (shot + ".png"), animations="disabled")
        await ctx.close()

    if host:
        await asyncio.gather(*(work(browser) for _ in range(5)))
    else:
        # 무손실 두 장을 한 통로에 몰아 넣으면 입력 시험까지 밀린다.
        # 기본 Chrome과 추가 Chrome 한 개만 쓰고 감속 시험 전에는 촬영을 모두 끝낸다.
        async def photographs():
            async with async_playwright() as driver:
                engine = await driver.chromium.launch(channel="chrome",headless=True)
                try:
                    await asyncio.gather(*(work(engine) for _ in range(3)))
                finally:
                    await engine.close()
        await asyncio.gather(photographs(), *(work(browser) for _ in range(3)))
    if GEOMETRY:
        cut = (GRID['dock']['h'] + GRID['dock']['gap']) / 3
        cells = [[key['x'],key['y'] - i // 4 * cut,key['w'],key['h'] - cut] for i,key in enumerate(GRID['keys'])]
        assert all(boxes == cells for boxes in GEOMETRY.values()), "독을 켠 키 좌표가 4열 3행 기준에서 벗어남"
    for key, (level, label, desc) in MINIMUM.items():
        print(f"{key} 최저 글자 대비 {level:.2f}:1 · {label} · {desc}")
    print(f"{product} {total}화면 검사, 누적 오류 {len(ERRORS)}건", flush=True)


async def finish_review(browser, base, directory):
    """실기에서 지적된 화면과 두 제품명의 줄바꿈을 같은 배율로 나란히 본다."""
    directory.mkdir(parents=True, exist_ok=True)
    setup = scene_list("fixtures.ts", "setupScenes")
    sheets = ["key-options", "agents", "versions", "output", "settings", "library", "monitor", "history"]
    queue = asyncio.Queue()
    for theme, lang, scale in itertools.product(THEMES, LANGS, [1, 1.5]):
        for scene in [*setup, *sheets, "volume", "volume-explore", "late"]:
            queue.put_nowait(("deck", scene, "Deck", 1280, 800, theme, lang, scale))
        for scene in ["compare", "matched"]:
            queue.put_nowait(("host", scene, "Deck", 460, 420, theme, lang, scale))
        for scene, (w,h) in itertools.product(["pair-compare", "pair-matched"], [(720,560), (1100,800), (1280,800)]):
            queue.put_nowait(("host", scene, "Deck", w, h, theme, lang, scale))
    for scene, model, lang, scale in itertools.product(setup, ["Deck", "Tapnaru Studio"], LANGS, [1, 1.15, 1.3, 1.5]):
        if model == "Deck" and scale in (1, 1.5):
            continue
        queue.put_nowait(("deck", scene, model, 1280, 800, "light", lang, scale))
    total = queue.qsize()

    async def work():
        page = await browser.new_page(device_scale_factor=1.5, has_touch=True)
        page.on("pageerror", lambda e: ERRORS.append((page.url, str(e))))
        page.on("console", lambda m: ERRORS.append((page.url, m.text)) if m.type == "error" else None)
        while not queue.empty():
            surface, scene, model, w, h, theme, lang, scale = queue.get_nowait()
            name = f"{surface}-{scene}-{w}-{model}-{theme}-{lang}-{scale}"
            await page.set_viewport_size(dict(width=w, height=h))
            await page.goto(f"{base}/{surface}/index.html?scene={scene}&theme={theme}&lang={lang}&scale={scale}&product={model}")
            await page.evaluate("document.fonts.ready")
            if surface == "host":
                if scene in OVERLAYS:
                    await fit_overlay(page)
                assert await page.locator(".compare").is_visible(), name
            elif scene in setup:
                assert await page.locator(".scanner,.wizard").evaluate("e=>e.getBoundingClientRect().bottom<=innerHeight+1"), name
            elif scene in sheets:
                assert await page.locator(".sheet").is_visible() and not await page.locator(".bottom").is_visible(), name
            elif scene.startswith("volume"):
                await page.keyboard.press("ArrowRight")
                assert await page.locator(".fader input:focus").input_value() == "65", name
            for issue in await page.evaluate(AUDIT):
                ERRORS.append((name, issue))
            await page.screenshot(path=directory / (name + ".png"), animations="disabled")
        await page.close()

    await asyncio.gather(*(work() for _ in range(5)))
    print(f"등록·시트·음량과 컴퓨터 두 창 {total}장 · 등록 {len(setup)}장면 × 제품명 2개 × 언어 2개 × 글자 4단계 포함 · 누적 오류 {len(ERRORS)}건", flush=True)


async def fixtures(browser):
    # 고정된 테스트 모듈도 브라우저에서 실행해 네이티브 모의 상태에 실제 PNG를 싣는다.
    source = subprocess.check_output([shutil.which("node") or "node",
        '--input-type=module', '-e', """
        import {buildSync} from 'esbuild';
        const bundle = buildSync({entryPoints:['tools/mock.mjs'],format:'esm',bundle:true,write:false,target:'chrome120'});
        process.stdout.write(bundle.outputFiles[0].text);
        """], cwd=UI).decode('utf8')
    page = await browser.new_page()
    try:
        await page.add_script_tag(content=source, type='module')
        await page.wait_for_function('!!window.deckFixtures')
        mock = await page.evaluate('window.deckFixtures')
        assert mock['s']['deck']['app']['icon'].startswith('data:image/png;base64,')
        assert any(k['picture'] for k in mock['homes']['apps']['slots'])
        return mock
    finally:
        await page.close()


async def interaction(browser, base, mock):
    ctx = await browser.new_context(has_touch=True, device_scale_factor=1.5, viewport={"width": 1280, "height": 800})
    page = await ctx.new_page()
    page.on("pageerror", lambda e: ERRORS.append(("touch", str(e))))
    page.on("console", lambda m: ERRORS.append(("touch", m.text)) if m.type == "error" else None)
    await page.add_init_script("""
        window.events=[];
        window.deckNative={postMessage(text){events.push(JSON.parse(text))}};
        window.patch=p=>deckNative.onmessage({data:JSON.stringify({m:'state',patch:p})});
        window.fired=()=>events.filter(e=>e.t==='press');
        window.delays=[];window.pressFrames=[];
        let start;
        document.addEventListener('pointerdown',()=>{
          start=performance.now();
          const down=start;
          requestAnimationFrame(()=>{
            const held=document.querySelector('[data-pressed]');
            if(held && getComputedStyle(held).getPropertyValue('--press').trim()==='1' && getComputedStyle([...held.querySelectorAll('.key-face')].find(face=>face.style.opacity!=='0')).transform!=='none')pressFrames.push(performance.now()-down);
          });
        },true);
        new MutationObserver(list=>{
          for(const m of list) if(m.target.hasAttribute('data-pressed'))delays.push(performance.now()-start);
        }).observe(document,{subtree:true,attributes:true,attributeFilter:['data-pressed']});
    """)
    await page.goto(base + "/deck/index.html")
    await page.evaluate("data=>{window.mock=data;patch(data.s)}", mock)
    await page.evaluate("document.fonts.ready")
    await page.wait_for_timeout(330)
    cdp = await ctx.new_cdp_session(page)

    async def touch(kind, *points):
        await cdp.send("Input.dispatchTouchEvent", {"type": "touch"+kind, "touchPoints": [dict(x=x,y=y,id=i+1) for i,(x,y) in enumerate(points)]})

    a, b, hold = await page.evaluate("""() => [...mock.roles.taps.slice(0,2), mock.roles.held].map(cell=>{
      const r=document.querySelector('[data-cell="'+cell+'"]').getBoundingClientRect();
      return [r.x+r.width/2,r.y+r.height/2]
    })""")
    await touch("Start", a)
    assert await page.locator("[data-pressed=tap]").count() == 1
    await touch("End")
    assert await page.evaluate("fired().length===1 && fired()[0].cell===mock.roles.taps[0]")
    await touch("Start", hold)
    await page.wait_for_timeout(120)
    await touch("End")
    assert await page.evaluate("fired().length===1")
    await touch("Start", hold)
    await page.wait_for_timeout(530)
    await touch("End")
    assert await page.evaluate("fired().length===2 && fired()[1].gesture==='hold'")
    await touch("Start", a)
    await touch("Move", b)
    await touch("Move", a)
    await touch("End")
    assert await page.evaluate("fired().length===2")
    await touch("Start", a)
    await touch("Start", a,b)
    await touch("End")
    assert await page.evaluate("fired().length===3 && fired()[2].cell===mock.roles.taps[0]")
    await touch("Start", a)
    await page.evaluate("patch({deck:mock.decks[1]})")
    await touch("End")
    assert await page.evaluate("fired().length===3")
    await page.locator(".drawer-toggle").tap()
    await page.locator(".rail:not([inert])").wait_for()
    slider = await page.locator(".fader").bounding_box()
    x,y = slider["x"],slider["y"]+20
    await touch("Start",(x+30,y))
    assert await page.evaluate("!events.some(e=>e.t==='volume')"), "잡기만 했는데 음량 변경"
    await touch("Move",(x+55,y))
    await touch("Move",(x+105,y))
    await page.locator(".actual").wait_for(state="visible", timeout=1000)
    assert await page.locator(".actual").is_visible()
    assert await page.evaluate("events.find(e=>e.t==='volume').value>64")
    # 두 evaluate 사이에 이전 대상의 33ms 전송 타이머가 실행될 수 있다.
    # 전환 직전 개수와 전환을 한 작업에서 처리해 전환 도중과 이후의 전송을 모두 검출한다.
    before = await page.evaluate("""() => {
      const count = events.filter(e=>e.t==='volume').length;
      patch({route:{...mock.s.route,phase:'switching',target:null,expected:'mac',epoch:2},
             audio:{...mock.s.audio,token:'other',hostId:null,output:{...mock.s.audio.output,volume:null}}});
      return count;
    }""")
    assert before > 0
    assert await page.locator(".volume-number").inner_text() == "—"
    await touch("Move",(x+140,y))
    await touch("End")
    assert await page.evaluate("events.filter(e=>e.t==='volume').length") == before
    print("터치 통과 · 탭 / 짧게 뗌 / 500ms / 이탈 / 두 손가락 / 배열 교체 / 음량 전환")
    await page.evaluate("patch(mock.s)")
    await page.wait_for_timeout(340)
    await cdp.send("Emulation.setCPUThrottlingRate", {"rate": 6})
    await page.evaluate("pressFrames.length=0")
    await touch("Start",a)
    await page.wait_for_timeout(90)
    assert await page.evaluate('pressFrames.length===1 && delays.at(-1)<1000/60'), '첫 프레임 누름 표시 실패'
    await touch("End")
    print(f"누름 표시 6배 감속 · 속성 {await page.evaluate('delays.at(-1)'):.2f} ms · 첫 프레임 스타일 확인 {await page.evaluate('pressFrames.at(-1)'):.2f} ms")
    values = await page.evaluate("""async () => {
      const cells=[...document.querySelectorAll('[data-cell]')], times=[];
      const packets=Array.from({length:35},(_,i)=>JSON.stringify({m:'state',patch:{deck:{...mock.decks[(i+1)%3],revision:i+5}}}));
      for(const data of packets){
        await new Promise(requestAnimationFrame);
        const t=performance.now();
        deckNative.onmessage({data});
        document.body.getBoundingClientRect();
        times.push(performance.now()-t);
      }
      if(!cells.every((e,i)=>document.querySelectorAll('[data-cell]')[i]===e))throw Error('키 노드 교체');
      return times;
    }""")
    measured = values[5:]
    print(f"배열 교체 6배 감속 · 준비 5회, 측정 30회 · 중앙 {statistics.median(measured):.2f} ms · p95 {sorted(measured)[28]:.2f} ms · 최대 {max(measured):.2f} ms")
    print("측정값", [round(n,2) for n in measured])
    if max(measured)>16:
        ERRORS.append(("6배 감속",f"{sum(v>16 for v in measured)}회 16ms 초과"))
    # 실기와 같은 짧은 로컬 주소 12개. 그림 풀기를 기다리지 않고 메시지 수신부터
    # 레이아웃까지 재며 사진이 없는 키로 도중에 돌아가거나 눌림 노드가 바뀌면 실패한다.
    await cdp.send("Emulation.setCPUThrottlingRate", {"rate":1})
    shots = await page.evaluate("""() => {
      const c=document.createElement('canvas'); c.width=512; c.height=288;
      const ctx=c.getContext('2d');
      return Array.from({length:12},(_,i)=>{
        ctx.fillStyle='hsl('+(30*i)+' 64% 38%)';ctx.fillRect(0,0,512,288);
        return c.toDataURL('image/jpeg').split(',')[1];
      });
    }""")
    async def still(route):
        i = int(route.request.url.split('/')[-1].split('.')[0])
        await route.fulfill(content_type='image/jpeg', body=base64.b64decode(shots[i]))
    await page.route('**/shot/*.jpg', still)
    await page.evaluate("""() => {
      const d=mock.pages.find(d=>d.app.ref==='obs'&&d.modeId==='live'&&!d.page);
      window.imageDeck=i=>({...d,revision:101+i,cause:'asked',slots:d.slots.map((slot,n)=>{
        const id=(n+i%3)%12, label='Scene '+(id+1);
        return {...d.slots[0],cell:n+1,token:'shot/'+i+'/'+n,meaning:'photo/'+id,actionId:'scene:'+id,
          label:{ko:label,en:label},view:'shot/'+id+'.jpg',lit:n===i%12?'on':n===(i+1)%12?'next':null};
      })});
      patch({deck:imageDeck(0)});
    }""")
    await page.locator('.still').nth(11).wait_for()
    await cdp.send("Emulation.setCPUThrottlingRate", {"rate":6})
    timings = await page.evaluate("""async () => {
      const keys=[...document.querySelectorAll('.cap')], times=[];
      const packets=Array.from({length:35},(_,i)=>JSON.stringify({m:'state',patch:{deck:imageDeck(i+1)}}));
      for(const [i,data] of packets.entries()){
        await new Promise(requestAnimationFrame);
        const t=performance.now();
        deckNative.onmessage({data});
        document.body.getBoundingClientRect();
        times.push(performance.now()-t);
        if(!keys[(i+1)%12].querySelector('[data-lit=on]') || !keys[(i+2)%12].querySelector('[data-lit=next]'))
          throw Error('장면 표식이 한 프레임 뒤에 바뀌었다');
      }
      if(!keys.every((e,i)=>document.querySelectorAll('.cap')[i]===e))throw Error('장면 키 노드 교체');
      return times;
    }""")
    measured = timings[5:]
    print(f"장면 12장 배열 교체 6배 감속 · 준비 5회, 측정 30회 · 중앙 {statistics.median(measured):.2f} ms · p95 {sorted(measured)[28]:.2f} ms · 최대 {max(measured):.2f} ms")
    if max(measured)>16:
        ERRORS.append(("장면 12장 6배 감속",f"{sum(v>16 for v in measured)}회 16ms 초과"))
    await page.locator('.still').nth(11).wait_for()
    assert await page.evaluate("""() => [...document.querySelectorAll('.cap')].every((key,n)=>{
      const active=[...key.querySelectorAll('.key-face')].filter(face=>+getComputedStyle(face).opacity>0);
      return active.length===1 && active[0].querySelector('.still')?.getAttribute('src')===imageDeck(35).slots[n].view;
    })"""), '배열 교체 뒤 장면 사진 누락 또는 예전 장면'
    await page.unroute('**/shot/*.jpg', still)
    await cdp.send("Emulation.setCPUThrottlingRate", {"rate":1})
    await page.evaluate("patch(mock.s)")
    await page.wait_for_timeout(50)
    errors = await page.evaluate("() => { const audit = " + AUDIT + """;
      const issues=[];
      for(const scale of [1,1.15,1.3,1.5]){
        for(const lang of ['ko','en']){
          patch({prefs:{...mock.s.prefs,lang,textScale:scale,legends:true}});
          for(const deck of mock.pages) {
            patch({deck,route:{...mock.s.route,target:deck.hostId}});
            document.getAnimations().forEach(a=>{if(isFinite(a.effect?.getComputedTiming().endTime))a.finish()});
            for(const msg of audit())issues.push([deck.app.ref+' '+deck.modeId+' '+deck.page+' '+lang+' '+scale,msg]);
          }
        }
      }
      return issues;
    }""")
    ERRORS.extend(errors)
    print(f"전체 팩 {len(mock['pages'])}개 배열 × 2개 언어 × 4개 배율과 단축키, 오류 {len(errors)}건")
    await page.evaluate("""() => {
      patch(mock.s);
      const observer = new MutationObserver(()=>{});
      observer.observe(document.querySelector('.keys'),{subtree:true,childList:true,attributes:true,characterData:true});
      patch({monitor:mock.s.monitor});
      if(observer.takeRecords().length)throw Error('부하 갱신이 앱 키를 다시 그렸습니다');
      observer.disconnect();
      patch({prefs:{...mock.s.prefs,motion:'reduced'}});
    }""")
    await page.wait_for_timeout(320)
    await touch("Start",a)
    assert await page.locator(".cap[data-pressed]").evaluate("e=>getComputedStyle(e,'::after').transform==='none' && parseFloat(getComputedStyle(e,'::after').outlineWidth)>=2.5")
    await touch("End")
    print("부하 패치 시 키 DOM 유지, 움직임 줄이기에서 위치 고정 통과")
    # 느린 지표·대상 변경과 별도로 체험판을 나갈 때는 새 ready의 전체 상태만 허용한다.
    await page.evaluate("""() => {
      patch({...mock.s, hosts:[], route:{...mock.s.route,phase:'unpaired',target:null,epoch:70}});
      window.mark=events.length;
    }""")
    await page.get_by_text('체험하기',exact=True).tap(timeout=2500)
    await page.wait_for_timeout(330)
    await page.locator('.cap[data-state=ready]').first.tap()
    assert await page.evaluate("events.length===mark"), "체험 명령이 네이티브로 유출됨"
    await page.get_by_role('button',name='체험 끝내기',exact=True).tap(timeout=2500)
    assert await page.evaluate("events.at(-1).t==='ready' && document.querySelector('main').inert")
    await page.evaluate("patch(mock.s)")
    assert not await page.locator('main').evaluate("e=>e.inert")
    print("네이티브 모의 브리지 · 체험 중 명령 격리와 복귀 전 잠금 통과")
    await ctx.close()


async def main(only: str, proofs: Path | None = None, setup_dir: Path | None = None, finish_dir: Path | None = None, part=(1, 1)):
    if proofs:
        proofs.mkdir(parents=True, exist_ok=True)
    if setup_dir:
        setup_dir.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    handler=functools.partial(Server,directory=str(UI / "dist"))
    with ExitStack() as resources:
        server=resources.enter_context(FixtureServer(("127.0.0.1",0),handler))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        resources.callback(server.shutdown)
        base=f"http://127.0.0.1:{server.server_port}"
        async with async_playwright() as pw:
            browser=await pw.chromium.launch(channel="chrome",headless=True)
            async def desktop():

                if proofs:
                    await check_surface(browser,base,True,proofs,None)
                failures = []
                checked = await asyncio.gather(*(host_verify.inspect(browser, t, lang, forced, failures)
                    for t, lang, forced in itertools.product(["dark","light"], LANGS, [False,True])))
                print("컴퓨터 창",sum(n for n,_ in checked),"건 검사")
                ERRORS.extend(("컴퓨터 창",str(msg)) for msg in failures)
            # 페이지마다 저장소와 입력이 분리된다. 마지막 CPU 감속 측정은 다른 검사가 끝난 뒤에만 한다.
            checks = []
            data = await fixtures(browser) if only in ["all","regression","contract","touch"] else None
            if only in ["all","deck"]:
                checks.append(check_surface(browser,base,False,proofs,setup_dir,part))
            if only in ["all","host"]:
                checks.append(desktop())
            if only in ["all","journey"]:
                checks.append(journey(browser, ERRORS))
            if only in ["all","regression","contract"]:
                checks.append(regression(browser,base,data,ERRORS,AUDIT, contract_only=only=="contract", proofs=proofs))
            await asyncio.gather(*checks)
            if finish_dir:
                await finish_review(browser, base, finish_dir)
            if only in ["all","touch"]:
                await interaction(browser,base,data)
            await browser.close()
    uniques={}
    for source,issue in ERRORS:
        uniques.setdefault(issue,source)
    for issue,source in uniques.items():
        print(source,issue)
    print(f"검수 {time.monotonic()-start:.1f}초 · 오류 {len(ERRORS)}건")
    if ERRORS:
        raise SystemExit(1)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--only",choices=("all","deck","host","touch","journey","regression","contract"),default="all")
    parser.add_argument("--proof-dir", type=Path, help="대표 화면과 언어, 테마, 창 크기별 캡처 폴더. 생략하면 파일을 쓰지 않는다")
    parser.add_argument("--setup-dir", type=Path, help="등록과 전환 확인의 언어, 테마, 높이, 글자 크기별 캡처 폴더")
    parser.add_argument("--finish-dir", type=Path, help="두 제품명, 시트, 음량, 번호 확인 두 창의 1.5배 캡처 폴더")
    parser.add_argument("--part", type=lambda s: tuple(map(int, s.split("/"))), default=(1, 1), help="deck 화면을 나눈 것 가운데 하나. 1/2와 2/2를 함께 돌리면 절반의 시간에 끝난다")
    args = parser.parse_args()
    asyncio.run(main(args.only, args.proof_dir, args.setup_dir, args.finish_dir, args.part))
