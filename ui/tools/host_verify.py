"""체험판의 모든 장면과 창 크기를 검사하고, 글자와 기호 뒤의 실제 픽셀을 읽는다."""
import asyncio
import base64
import time
from pathlib import Path

from playwright.async_api import async_playwright

from contrast import RESTORE, pixels

UI = Path(__file__).resolve().parents[1]
DEMO = (UI / 'dist/demo/Computer.html').as_uri()
OVERLAYS = {'confirm', 'recorder', 'captured', 'rejected', 'compare', 'matched'}
SIZES = [(720, 560), (980, 700), (1100, 800)]

# 모달이나 작은 창에서도 원래 체험판 선택기의 핸들은 계속 쓸 수 있다.
PICK = """(p,id)=>{
  document.querySelector('dialog[open]')?.close();
  p.value=id; p.dispatchEvent(new Event('change'));
}"""
CHECK = r"""(p,scenes)=>{
  const errors=[], choose=""" + PICK + """;
  const sizes={};
  for(const id of scenes){
    choose(p,id);
    const root=document.querySelector('main'), overlay=root.matches('.overlay');
    const err=(n,x)=>errors.push([id,x,n.localName+'.'+n.className,n.textContent.trim().slice(0,34)]);
    if(overlay!==(innerWidth===460))throw Error(id+' wrong window');
    if(overlay){
      root.style.height='auto';
      const h=sizes[id]=root.scrollHeight;
      root.style.height='';
      if(!h||h>420||root.scrollHeight>innerHeight+1)err(root,'overlay '+h);
    }
    const status=root.querySelector('.host-status');
    if(status){
      const control={overview:'here',chosenApps:'here',newVersion:'here',paused:'paused',elsewhere:'elsewhere'}[id]||'none';
      if(status.dataset.control!==control)err(status,'wrong control state');
      // 등록할 때는 QR로, 등록한 뒤에는 앱 관리로 바로 간다.
      if(root.querySelector('.equipment')||/전환 확인|Test switching/.test(root.textContent))err(root,'obsolete setup step');
      if(id==='unpaired'){
        if(!/태블릿 등록|Pair tablet/.test(status.querySelector('button')?.textContent) ||
           !/QR/.test(status.querySelector('.source')?.textContent))err(status,'pairing shortcut');
      } else if(![...root.querySelectorAll('button')].some(b=>/앱 관리|Manage apps/.test(b.textContent)))err(root,'missing app management');
      if(root.querySelectorAll('.permission').length!==Number(['permissions','chosenApps','firewall','firewallPartly','offline'].includes(id)))
        err(root,'incorrect priority');
      if(id==='firewallPartly'){
        const notice=root.querySelector('.permission');
        if(!/선택|Optional/.test(notice?.querySelector('h3')?.textContent) ||
          !/허용하기|Allow/.test(notice?.querySelector('.solid')?.textContent) ||
          !/연결 끊김|Offline/.test(status.querySelector('.source')?.textContent))
          err(root,'optional firewall permission and disconnected tablet');
      }
      const pane=root.querySelector('.host-pane');
      if(pane.scrollHeight>pane.clientHeight+1)err(pane,'overview cropped '+(pane.scrollHeight-pane.clientHeight));
    }
    const buttons=[], modal=root.querySelector('dialog[open]');
    for(const n of [root,...root.querySelectorAll('*')]){
      if(!(n instanceof HTMLElement)||n.matches('option')||n.closest('.sr')||!n.getClientRects().length)continue;
      const r=n.getBoundingClientRect(), style=getComputedStyle(n);
      if((r.left<-.6||r.right>innerWidth+.6)&&r.width)err(n,'horizontal '+Math.round(r.right));
      if(n.clientWidth&&!n.matches('input,textarea,select')&&n.scrollWidth>n.clientWidth+1)
        err(n,'overflow '+n.scrollWidth+'/'+n.clientWidth);
      if(n.clientHeight&&n.scrollHeight>n.clientHeight+1&&/^(hidden|clip)$/.test(style.overflowY))
        err(n,'clipped vertically');
      if(n.matches('button,input,select,textarea')){
        const min=n.closest('main.host,main.overlay')?32:48;
        if(Math.min(r.height,r.width)<min-.05)err(n,'target '+r.width+'x'+r.height);
        if(n.closest('dialog')===modal)buttons.push([n,r,n.closest('.host-pane')]);
      }
      if(n.matches('input,select,textarea')||Array.from(n.childNodes).some(c=>c.nodeType===3&&c.textContent.trim())){
        if(parseFloat(style.fontSize)<14.99)err(n,'font '+style.fontSize);
        if(n.closest('nav button')&&r.height>parseFloat(style.lineHeight)*1.5)err(n,'wrapped navigation label');
      }
    }
    buttons.sort((a,b)=>a[1].top-b[1].top);
    for(let i=0;i<buttons.length;i++){
      const [n,r,pane]=buttons[i];
      for(let j=i+1;j<buttons.length;j++){
        const [m,b,other]=buttons[j];
        if(b.top-r.bottom>=7.9)break;
        if(pane===other&&Math.max(b.left-r.right,r.left-b.right)<7.9)
          err(n,'gap with '+m.textContent.slice(0,16));
      }
    }
  }
  return {errors,sizes};
}"""

# CSS의 부모색을 대입하지 않는다. 글자·기호만 숨긴 두 번째 화면의 같은 획 위치를 읽는다.
MASK = """() => {
  const hide=new CSSStyleSheet();
  hide.replaceSync('*,:is(input,textarea)::placeholder{-webkit-text-fill-color:transparent!important;caret-color:transparent!important;text-shadow:none!important;forced-color-adjust:none!important} svg.icon{visibility:hidden!important}');
  document.adoptedStyleSheets.push(hide);
}"""
BOXES = """() => {
  const boxes=[], range=new Range(), scope=document.querySelector('dialog[open]')||document.querySelector('main'),
    walker=document.createTreeWalker(scope,NodeFilter.SHOW_TEXT);
  const canvas=document.createElement('canvas'), c=canvas.getContext('2d',{willReadFrequently:true});
  function ink(n,pseudo){
    c.clearRect(0,0,1,1); c.fillStyle=getComputedStyle(n,pseudo).color; c.fillRect(0,0,1,1);
    return [...c.getImageData(0,0,1,1).data];
  }
  function box(n,r,label,color){
    if(!r.width||!r.height||r.left<0||r.right>innerWidth+1||r.top<0||r.bottom>innerHeight)return;
    const top=document.elementFromPoint((r.left+r.right)*.5,(r.top+r.bottom)*.5);
    if(top?.closest('nav,.host-title,.host-pane,button,dialog')!==n.closest('nav,.host-title,.host-pane,button,dialog'))return;
    boxes.push([label,Math.floor(r.left),Math.floor(r.top),Math.ceil(r.right),Math.ceil(r.bottom),color,1]);
  }
  for(let t=walker.nextNode();t;t=walker.nextNode()){
    const n=t.parentElement;
    if(!t.data.trim()||n.closest('svg,style,script,option,textarea,[hidden],.sr')||!n.getClientRects().length)continue;
    range.selectNodeContents(t);
    for(const r of range.getClientRects())if(r.top>=0&&r.bottom<=innerHeight)box(n,r,t.data.slice(0,25),ink(n));
  }
  for(const n of scope.querySelectorAll('input,select,textarea')){
    const r=n.getBoundingClientRect();
    if(!r.width||r.top<0||r.bottom>innerHeight)continue;
    const value=n.selectedOptions?.[0]?.textContent||n.value;
    box(n,new DOMRect(r.left+6,r.top+3,r.width-28,r.height-6),(value||n.placeholder||'input').slice(0,25),
      ink(n,value?null:'::placeholder'));
  }
  for(const n of scope.querySelectorAll('svg.icon'))box(n,n.getBoundingClientRect(),n.dataset.id||'icon',null);
  return {boxes,issues:[],width:innerWidth,height:innerHeight};
}"""


async def paint_check(page, session, picker, scene, stamp, errors, height=None):
    await picker.evaluate(PICK, scene)
    if height:
        await page.set_viewport_size({'width': 460, 'height': min(height, 420)})
        if not await page.locator('main').evaluate("""m=>m.scrollHeight<=innerHeight+1 &&
              [...m.querySelectorAll('button')].every(b=>b.getBoundingClientRect().bottom<=innerHeight+1)"""):
            errors.append(f'{stamp} {scene} overlay resized {height}')
    info = await page.evaluate(BOXES)
    assert info['boxes'], (stamp, scene)

    async def capture():
        png = await session.send('Page.captureScreenshot', {'format': 'png', 'optimizeForSpeed': True})
        return base64.b64decode(png['data'])

    normal = await capture()
    await page.evaluate(MASK)
    plain = await capture()
    await page.evaluate(RESTORE)
    # 전체 검증에서는 터치와 등록 관측도 같은 이벤트 루프를 쓴다.
    issues, low = await asyncio.to_thread(pixels, info, normal, plain)
    if low[0] == 22:
        errors.append(f'{stamp} {scene} no text pixels')
    errors.extend(f'{stamp} {scene} {issue}' for issue in issues)
    return low[0], f'{stamp} {scene} {low[1]}'


async def inspect(browser, theme, lang, forced, errors):
    page = await browser.new_page(forced_colors='active' if forced else 'none', reduced_motion='reduce',
                                  color_scheme=theme, viewport={'width': 980, 'height': 700})
    session = await page.context.new_cdp_session(page)
    stamp = f'{theme} {lang}' + (' HC' if forced else '')
    page.on('pageerror', lambda e: errors.append(f'{stamp} {e}'))
    page.on('console', lambda m: errors.append(f'{stamp} {m.text[:160]}') if m.type == 'error' else None)
    total, lows = 0, []
    for material in (0, 1):
        await page.goto(f'{DEMO}?theme={theme}&lang={lang}&material={material}')
        await page.evaluate('document.fonts.ready')
        scenes = await page.locator('.host-demo option').evaluate_all('a=>a.map(o=>o.value).filter(Boolean)')
        assert {'overview', 'unpaired', 'manyShortcuts', 'manyApps'} | OVERLAYS <= set(scenes)
        picker = await page.locator('.host-demo').element_handle()
        for w, h in SIZES + [(460, 420)]:
            case = f'{stamp} material={material} {w}'
            await page.set_viewport_size({'width': w, 'height': h})
            check = [s for s in scenes if (s in OVERLAYS) == (w == 460)]
            data = await picker.evaluate(CHECK, check)
            for issue in data['errors']:
                errors.append(f'{case} {issue}')
            total += len(check)
            for scene in check:
                lows.append(await paint_check(page, session, picker, scene, case, errors, data['sizes'].get(scene)))
    await page.close()
    return total, min(lows)


async def main():
    started = time.monotonic()
    errors = []
    async with async_playwright() as api:
        browser = await api.chromium.launch(channel='chrome', headless=True)
        try:
            results = await asyncio.gather(*(inspect(browser, theme, lang, forced, errors)
                for theme in ('light', 'dark') for lang in ('ko', 'en') for forced in (False, True)))
        finally:
            await browser.close()
    low, label = min(l for _, l in results)
    print(f'컴퓨터 창 {sum(n for n, _ in results)}건 · 글자 대비 최저 {low:.2f} {label} · {time.monotonic()-started:.1f}초')
    if errors:
        for err in list(dict.fromkeys(errors))[:25]:
            print(err)
        raise SystemExit(f'{len(errors)}건 실패')


if __name__ == '__main__':
    asyncio.run(main())
