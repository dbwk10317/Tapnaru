"""두 앱의 오프라인 체험 화면을 WCAG A·AA 규칙으로 검사한다."""
from pathlib import Path

from playwright.sync_api import sync_playwright

UI = Path(__file__).resolve().parents[1]
SCENES = {
    "Tablet": "home chrome quick-controls spotify controlling obs waiting lock first settings edit library agents catalog history orca chatgpt claude gemini antigravity",
    "Computer": "overview settings links apps pair-compare monitor tablets log unpaired",
}
CHECK = """async () => {
  const results = await axe.run(document, {
    runOnly: {type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]},
    resultTypes: ["violations", "incomplete"]
  });
  return {
    failures: results.violations.flatMap(rule => rule.nodes.map(node =>
      [rule.id, node.target.join(" "), node.failureSummary, rule.helpUrl].join(" "))),
    review: results.incomplete.map(rule => rule.id)
  };
}"""


def check_transparency(page, tablet):
    """바탕의 재질을 줄이는 시스템 설정은 열려 있는 창에도 즉시 반영한다."""
    cdp = page.context.new_cdp_session(page)
    try:
        cdp.send("Emulation.setEmulatedMedia", {"features": [
            {"name": "prefers-reduced-transparency", "value": "reduce"}
        ]})
        if tablet:
            page.locator("html.flat .app-dock:visible").wait_for()
            dock = page.locator(".app-dock")
            assert dock.evaluate("el => getComputedStyle(el).backdropFilter === 'none'")
            assert dock.evaluate("el => getComputedStyle(el).backgroundColor.startsWith('rgb(')")
        else:
            page.locator(".host").wait_for()
            assert page.locator(".host").evaluate("el => getComputedStyle(el).backgroundColor.startsWith('rgb(')")
    finally:
        cdp.send("Emulation.setEmulatedMedia", {"features": []})
        cdp.detach()


def check_usage_layout(page):
    """사용량과 독에 공간을 내준 키도 두 줄짜리 이름과 단축키가 잘리지 않아야 한다."""
    audit = (UI / "tools/audit.js").read_text(encoding="utf-8")
    url = (UI / "dist/demo/Tablet.html").as_uri()
    samples = [
        ("chatgpt", "en", 960, 600, "auto", 0),
        ("gemini", "ko", 1024, 580, "auto", 1),
        ("orca", "en", 960, 562, "grid", 1),
        ("orca", "ko", 360, 780, "auto", 0),
    ]
    for scene, lang, w, h, layout, legends in samples:
        page.set_viewport_size({"width": w, "height": h})
        page.goto(f"{url}?scene={scene}&lang={lang}&scale=1.5&layout={layout}&legends={legends}&agents=stale&single=1")
        page.locator(".agent-bar:visible").wait_for()
        page.evaluate("document.fonts.ready")
        page.evaluate("() => new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(ok)))")
        problems = page.evaluate(audit)
        assert not problems, (scene, lang, w, h, problems)
        assert page.locator(".agent-bar").evaluate("""bar =>
            bar.getBoundingClientRect().bottom <= document.querySelector('.keys').getBoundingClientRect().top &&
            [...bar.querySelectorAll('.agent-stat')].every(el => el.scrollWidth <= el.clientWidth + 1)
        """), (scene, lang, w, h)


def main():
    axe = (UI / "node_modules/axe-core/axe.min.js").read_text(encoding="utf-8")
    failures, review, count = [], set(), 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(offline=True, has_touch=True, reduced_motion="reduce")
        page.set_default_timeout(5000)
        page.on("pageerror", lambda error: failures.append(str(error)))
        for app, scenes in SCENES.items():
            url = (UI / "dist/demo" / f"{app}.html").as_uri()
            tablet = app == "Tablet"
            page.set_viewport_size({"width": 1280, "height": 800} if tablet else {"width": 800, "height": 610})
            for i, scene in enumerate(scenes.split()):
                skin, lang = ("aurora", "silver", "space")[i % 3], ("ko", "en")[i % 2]
                material = "&material=1" if scene == "overview" else ""
                page.goto(f"{url}?scene={scene}&skin={skin}&lang={lang}&single=1{material}")
                page.locator("button:visible").first.wait_for()
                page.evaluate("document.fonts.ready")
                page.evaluate("""() => Promise.all(document.getAnimations()
                    .filter(a => Number.isFinite(a.effect.getComputedTiming().endTime))
                    .map(a => a.finished.catch(() => {})))""")
                assert page.locator("html").get_attribute("lang") == lang, (app, scene, lang)
                page.evaluate("() => {" + axe + "\n}")
                result = page.evaluate(CHECK)
                failures.extend(f"{app}/{scene}/{lang} {msg}" for msg in result["failures"])
                review.update(result["review"])
                if scene in ('home', 'overview'):
                    check_transparency(page, tablet)
                count += 1
        check_usage_layout(page)
        browser.close()
    assert not failures, "\n".join(failures)
    # 반투명 배경처럼 계산할 수 없는 항목은 통과로 세지 않는다. 대비는 별도로 픽셀을 잰다.
    print(f"접근성 {count}화면 · 위반 0건 · 별도 확인 {', '.join(sorted(review)) or '없음'}")


if __name__ == "__main__":
    main()
