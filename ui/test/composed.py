"""빌드 여부에 의존하지 않고 입력받은 코드의 실제 렌더링 스타일을 검사한다."""
from pathlib import Path
import base64
import json
import sys

from playwright.sync_api import sync_playwright

sources = json.load(sys.stdin)
# 배포 체험판처럼 같은 문서에 지도를 싣는다. file://의 그림을 canvas에서 꺼내면 출처 제한이 걸린다.
asset = 'glass/light.webp'
image = base64.b64encode((Path('src') / asset).read_bytes()).decode('ascii')
sources['js'] = sources['js'].replace(asset, 'data:image/webp;base64,'+image)
sys.path.insert(0, str(Path("tools").resolve()))
from contrast import LOCATE, MASK, RESTORE, pixels
errors, minima = [], {}
scenes = ["controlling", "typing", "states", "away", "edit", "switching", "delayed", "pending", "lockedKeys", "chrome", "home", "manualTabs"]
surfaces = 0
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    ctx = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1.5, has_touch=True, reduced_motion='reduce')
    page = ctx.new_page()
    # 재는 값이 아니라 멈춘 화면을 알아채는 한계다. 컴퓨터가 바빠도 넘지 않게 넉넉히 둔다.
    page.set_default_timeout(15000)
    for flat, scene in [(flat,scene) for flat in (True,False) for scene in scenes]:
        page.emulate_media(contrast='more' if flat else 'no-preference')
        page.goto(Path("src/deck.html").resolve().as_uri())
        page.add_style_tag(content=sources["css"].replace("fonts/Pretendard-", Path("../assets/fonts").resolve().as_uri() + "/Pretendard-"))
        # 브라우저에 외부 요청을 만들지 않는다. 실제 장면마다 새 문서와 체험 엔진을 연다.
        page.evaluate("name=>{window.scene=name}", scene)
        page.add_script_tag(content="(()=>{const location={search:'?scene='+window.scene};" + sources["js"] + "})();")
        if scene == "pending":
            page.wait_for_selector(".keys.pending")
        else:
            page.wait_for_function("!document.querySelector('.cap[data-phase=settling]')")
        page.locator('html.flat' if flat else 'html.glass').wait_for(state='attached', timeout=15000)
        for theme in ["light", "dark"]:
            page.evaluate("v=>document.documentElement.dataset.theme=v", theme)
            page.evaluate('document.fonts.ready')
            page.evaluate("() => document.getAnimations().forEach(a=>{if(isFinite(a.effect?.getComputedTiming().endTime))a.finish()})")
            page.evaluate("()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok())))")
            info = page.evaluate(LOCATE)
            assert info['glass'] != flat, (scene,theme,flat)
            normal = page.screenshot(scale="css", animations="disabled")
            page.evaluate(MASK)
            plain = page.screenshot(scale="css", animations="disabled")
            page.evaluate(RESTORE)
            issues, low = pixels(info, normal, plain)
            minima[theme] = min(minima.get(theme, (22., "", "")), (*low, scene))
            if issues:
                errors.append((scene, theme, '평면' if flat else '유리', issues))
            surfaces += 1
        page.goto("about:blank")
    browser.close()
print(json.dumps({"surfaces": surfaces, "minima": minima, "errors": errors}, ensure_ascii=False))
if errors:
    sys.exit(1)
