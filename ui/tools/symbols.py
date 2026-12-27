"""실제 기호를 Chrome에서 그리고 108단위 판에서 무게와 틈을 측정한다."""
import argparse
import base64
from io import BytesIO
import os
from pathlib import Path
import shutil
import subprocess
import sys

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
NODE = os.environ.get("SYMBOLS_NODE") or shutil.which("node") or "node"
GLASS = Path(os.environ.get("SYMBOLS_GLASS", ROOT.parents[1] / "temp/tapnaru/glass"))
ESBUILD = """const r=require('esbuild').buildSync({entryPoints:['tools/symbols.js'],
  bundle:true,write:false,format:'iife',charset:'utf8'})
process.stdout.write(r.outputFiles[0].contents)"""
CSS = """
:root{--rim-dark-ink:#fff;--rim-light-ink:color-mix(in srgb,#096843 70%,#16151c)}
*{box-sizing:border-box}
body{margin:0;font:600 16px/20px P;letter-spacing:-.3px}
main{width:max-content}
.dark{background-color:#332d62;color:#fff;--rim:url(#sd-rim-dark);--pane:url(#sd-pane-dark);--sheen:rgba(255,255,255,.17)}
.light{background-color:#ebf6f1;color:#16151c;--rim:url(#sd-rim-light);--pane:url(#sd-pane-light);--sheen:rgba(255,255,255,.62)}
section{display:grid;grid-template-columns:repeat(9,120px)}
article{display:flex;align-items:center;justify-content:center;height:106px}
.icon{width:72px;height:72px;stroke-linejoin:round;stroke-linecap:round;stroke-width:2}
.large section{grid-template-columns:repeat(9,264px)}
.large article{height:256px}
.small section{grid-template-columns:repeat(9,154px)}
.small article{height:76px;gap:12px}
.compare{background:#332d62;display:grid;grid-template-columns:repeat(4,420px);gap:6px;padding:6px}
.compare section{display:flex}
.compare aside{grid-column:span 2;display:grid;place-items:center;font-size:24px;color:#fff;background:#28234d}
.compare article{width:210px;height:182px}
.families{display:flex}
.families section{grid-template-columns:repeat(4,108px)}
.tools article,.all article,.new article{height:132px;gap:10px;flex-direction:column}
.new section{width:1296px;display:flex}
.new article{flex:1;min-width:0;height:138px;font-size:17px;line-height:22px}
.tools section,.all section{grid-template-columns:repeat(10,144px)}
.tools article{height:80px}
.sample{display:grid;grid-template-columns:repeat(6,172px);padding:24px;font-size:21px;line-height:28px}
.sample.dark,.sample.pairs{background:#242428;color:#f7f7fa;--rim:url(#sd-rim-dark);--pane:url(#sd-pane-dark);--sheen:rgba(255,255,255,.17)}
.sample.light,.sample.silhouettes{background:#fff;color:#1b1c20}
.sample article{height:156px;flex-direction:column;gap:12px}
.sample.silhouettes article{display:grid;grid-template-columns:84px 28px;align-content:center}
.sample.silhouettes .icon:first-child{--pane:currentColor;--rim:currentColor;--sheen:currentColor}
.sample.silhouettes .icon:nth-child(2){--rim:url(#sd-rim-light);--pane:url(#sd-pane-light)}
.sample.silhouettes span{grid-column:span 2;text-align:center}
.sample.pairs{grid-template-columns:repeat(3,172px)}
.sample.pairs article:nth-child(odd):nth-child(-n+7){grid-column-start:1}
.sample.pairs article:nth-child(-n+6){transform:translateX(86px)}
.masks{display:grid;grid-template-columns:repeat(20,28px);background:#000;color:#fff;--pane:#004d00;--rim:#00aa00;--sheen:#007700}
.masks .icon{width:28px;height:28px}
.bench{display:flex}
.bench .icon{width:112px;height:112px}
"""


def data(path):
    return base64.b64encode(path.read_bytes()).decode()


def panels():
    css = CSS + "@font-face{font-family:P;src:url(data:font/otf;base64," + data(ROOT.parent / "assets/fonts/Pretendard-SemiBold.otf") + ");font-weight:600}"
    for token, name in (("article.dark", "p-violet-dark"), ("article.light", "p-green-light"), (".original", "g1")):
        path = GLASS / (name + ".png")
        if path.is_file():
            css += token + "{background-image:url(data:image/png;base64," + data(path) + ")}"
    return css


def measurements(page, initial, group):
    import numpy as np
    from PIL import Image
    from scipy.ndimage import distance_transform_edt

    def read(uri):
        return np.asarray(Image.open(BytesIO(base64.b64decode(uri.split(",")[-1]))).convert("RGBA"))

    weights, centers, gaps, errors, counts = [], [], [], [], []
    print("기호                   무게   중심 차이 x,y    범위 x,y..x,y      요소    틈")
    for name in group or page.evaluate("initial=>entries(initial)", initial):
        row = page.evaluate("id=>measure(id)", name)
        raster = read(row["mass"]).astype(float) / 255
        mass = raster[:,:,0] * raster[:,:,3]
        y, x = np.where(mass > .16)
        w = mass.sum()
        pos = (np.arange(mass.shape[0]) + .5) / 4 - 60
        dx, dy = (mass.sum(axis=k) @ pos / w for k in (0,1))
        box = [round(float(v)/4-10,1) for v in (x.min(), y.min(), x.max()+1, y.max()+1)]
        gap = "-"
        if row["gap"]:
            pair = read(row["gap"])
            back = (pair[:,:,0] > 127) & (pair[:,:,3] > 127)
            front = (pair[:,:,1] > 127) & (pair[:,:,3] > 127)
            if not back.any() or not front.any():
                errors.append(f"{name} 겹친 조각이 보이지 않음")
            else:
                distance = (distance_transform_edt(~back)[front].min()-1)/4
                gaps.append(distance)
                gap = f"{distance:.2f}"
                if distance < 4:
                    errors.append(f"{name} 좁은 틈 {gap}")
        weights.append(w / 16)
        centers.append(np.hypot(dx, dy))
        counts.append(row["parts"])
        if centers[-1] > 2:
            errors.append(f"{name} 중심 거리 {centers[-1]:.3f}")
        if row["axes"]:
            errors.append(f"{name} 소수점 경계 " + " ".join(row["axes"]))
        if counts[-1] > 10:
            errors.append(f"{name} 요소 {counts[-1]}")
        print(f"{name:21s} {w/16:5.0f} {dx:+6.2f} {dy:+6.2f} {str(box):28s} {row['parts']:2d}   {gap}")

    print(f"{len(weights)}개, 무게 최소·중앙·최대 {min(weights):.0f} · {np.median(weights):.0f} · {max(weights):.0f}, "
          f"최대 중심 거리 {max(centers):.3f}, 최대 요소 {max(counts)}개")
    if gaps:
        print(f"겹침 {len(gaps)}개, 가장 좁은 틈 {min(gaps):.2f}")
    if errors:
        raise ValueError("\n".join(errors))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--masks", action="store_true", help="28×28 농도 표본을 표준 출력에 쓴다")
    parser.add_argument("--measure", action="store_true", help="무게·중심·범위·요소 수·겹침 간격을 잰다")
    parser.add_argument("--bench", action="store_true")
    parser.add_argument("--review", action="store_true", help="dist에 작업용 사본을 둔다")
    parser.add_argument("--first", action="store_true", help="첫 판만 그린다")
    parser.add_argument("--group", nargs="+", help="볼 기호를 이름으로 고른다")
    parser.add_argument("--only", nargs="+", help="보고 싶은 판 이름")
    args = parser.parse_args()
    js = subprocess.check_output([NODE, "-e", ESBUILD], cwd=ROOT).decode()
    css = CSS if args.masks else panels()
    out = ROOT / ("dist" if args.review else "shots/symbols")
    if not args.masks:
        out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        errors = []
        page = browser.new_page(viewport=dict(width=2500,height=1200),device_scale_factor=1 if args.masks else 1.5)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.set_content('<!doctype html><meta charset=utf-8><style>' + css + '</style><main></main>')
        page.add_script_tag(content=js)
        grid = page.locator("main")
        if args.masks:
            from PIL import Image
            count = page.evaluate("masks()")
            samples = Image.open(BytesIO(grid.screenshot())).convert("RGB")
            browser.close()
            if errors:
                raise RuntimeError(errors[:5])
            for i in range(count):
                x, y = (i % 20) * 28, (i // 20) * 28
                tile = samples.crop((x, y, x + 28, y + 28))
                for channel in ("G", "R"):
                    sys.stdout.buffer.write(tile.getchannel(channel).tobytes())
            return
        if args.measure:
            measurements(page, args.first, args.group)
        sheets = ["actual", "large", "small"]
        if (GLASS / "g1.png").is_file():
            sheets += ["compare"]
        if not args.first:
            sheets += ["tools", "families", "all", "new", "dark", "light", "silhouettes", "pairs"]
        for kind in args.only or sheets:
            if kind == "none":
                continue
            ratio = 1 if kind in ("compare","all","tools","dark","light","silhouettes","pairs") else 1.5

            count = page.evaluate("show", dict(kind=kind,group=args.group))
            page.evaluate("document.fonts.ready")
            if page.locator("article").evaluate_all(
                    "nodes=>nodes.some(el=>el.scrollWidth>el.clientWidth || el.scrollHeight>el.clientHeight)"):
                raise RuntimeError(f"{kind} 견본 넘침")
            print(kind, count)
            grid.screenshot(path=out / f"{kind}.png", scale="css" if ratio == 1 else "device", animations="disabled")
        if args.bench:
            # 앞선 측정과 같은 1× 화면에서 12개를 한꺼번에 바꾼다.
            page = browser.new_page(viewport=dict(width=2048, height=1000))
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.set_content('<!doctype html><style>' + CSS + '</style><main></main>')
            page.add_script_tag(content=js)
            session = page.context.new_cdp_session(page)
            session.send("Emulation.setCPUThrottlingRate", dict(rate=6))
            runs = page.evaluate("initial=>bench(initial)", args.first)
            for label, values in zip(["update", "update + forced layout"], zip(*runs)):
                ordered = sorted(values)
                print(label, "p50 %.2f p95 %.2f max %.2f ms" %
                      (ordered[len(values)//2], ordered[int(len(values)*.95)], ordered[-1]))
        browser.close()
        if errors:
            raise RuntimeError(errors[:5])


if __name__ == "__main__":
    main()
