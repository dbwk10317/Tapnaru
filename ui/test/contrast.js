// 합성된 배경은 Chromium에서 글자와 기호만 감춘 뒤 같은 좌표에서 채취한다.
() => {
  const boxes = [], issues = [], cache = new Map(), css = e => getComputedStyle(e);
  const ctx = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
  function color(value) {
    if (!cache.has(value)) {
      ctx.clearRect(0, 0, 1, 1);
      ctx.fillStyle = value;
      ctx.fillRect(0, 0, 1, 1);
      cache.set(value, [...ctx.getImageData(0, 0, 1, 1).data]);
    }
    return cache.get(value);
  }
  const caps = document.querySelectorAll('.cap'), edges = [], levels = [];
  const glass = document.documentElement.classList.contains('glass');
  if (caps.length !== 12) issues.push('키 개수 ' + caps.length);
  const sheet = document.querySelector('.sheet:not([hidden])'), gate = document.querySelector('.gate:not([hidden])');
  const drawer = document.querySelector('.drawer:not([hidden])');
  if (drawer) {
    if (!document.querySelector('.top[inert]') || !document.querySelector('.viewport[inert]') ||
        !document.querySelector('.keys[inert]') || drawer.querySelector('.rail')?.inert)
      issues.push('공통 도구가 덱을 잠그지 않음');
    const veil = css(drawer.querySelector('.drawer-veil'));
    if (veil.opacity !== '1' || !veil.backdropFilter.includes('blur') && !matchMedia('(prefers-reduced-transparency:reduce),(prefers-contrast:more),(forced-colors:active)').matches)
      issues.push('공통 도구 배경 흐림 없음');
  }
  for (const cap of caps) {
    if (drawer) continue;
    const on = +css(cap).getPropertyValue('--on');
    if (sheet || gate) {
      if (on && !cap.matches('.selected')) issues.push('판 밑에 남은 유리 ' + cap.dataset.cell);
      continue;
    }
    if (!cap.getClientRects().length || css(cap).visibility !== 'visible') continue;
    const editing = !!cap.closest('.editing');
    const empty = cap.dataset.state === 'empty';
    const waiting = !!cap.closest('.pending') || cap.dataset.phase === 'settling';
    const enabled = cap.dataset.state === 'ready' && !cap.closest('[inert]') && (cap.matches('.agent') || !cap.closest('.paused'));
    const ready = enabled && cap.dataset.phase === 'ready' && !waiting;
    const visibleGrid = !cap.closest('.covered,.open,.paused,.pending');
    const locked = !empty && cap.dataset.state !== 'ready';
    const expected = editing || ready ? 1 : enabled && waiting ? .5 :
      visibleGrid && locked ? .52 : visibleGrid && empty && !cap.closest('.unknown-app') ? .27 : 0;
    if (cap.dataset.glass !== 'key' || on !== expected)
      issues.push('입력 상태와 면 불일치 ' + cap.dataset.cell + ' ' + on + '/' + expected);
    if (glass) {
      const r = cap.getBoundingClientRect();
      if (ready && r.left >= 3 && r.right + 3 < innerWidth && r.top >= 3 && r.bottom + 3 < innerHeight)
        edges.push([cap.dataset.cell,r.x,r.y,r.width,r.height,parseFloat(css(cap).borderTopLeftRadius),
          cap.matches('.powered') && +css(cap).getPropertyValue('--milk') === 1]);
    } else {
      const surface = getComputedStyle(cap, '::before');
      if (Math.abs(+surface.opacity - expected) > .01 || expected && surface.content === 'none')
        issues.push('입력 상태와 평면 불일치 ' + cap.dataset.cell + ' ' + surface.opacity + '/' + expected);
    }
    if (empty && editing !== (css(cap.querySelector('.key-face')).visibility === 'visible'))
      issues.push('빈 칸 내용 불일치 ' + cap.dataset.cell);
  }
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  function add(e, r, value, foreground) {
    if (drawer && !drawer.contains(e)) return;
    if (sheet && e.closest('.key-area') || gate && e.closest('.key-area') && !e.closest('.gate')) return;
    if (e.closest('[hidden],.sr,script,style,select,option,defs') || css(e).visibility !== 'visible') return;
    let {left:x, top:y, right, bottom} = r;
    const numbers = e.closest('.volume-readout');
    if (numbers) {
      const fill = numbers.parentElement.querySelector('.level').getBoundingClientRect();
      const edge = numbers.parentElement.querySelector('.level').hidden ? numbers.getBoundingClientRect().left : fill.right;
      if (numbers.classList.contains('poured')) right = Math.min(edge, right);
      else x = Math.max(x, edge);
    }
    let alpha = 1;
    for (let el=e; el; el=el.parentElement) {
      const st = css(el);
      if (!(alpha *= +st.opacity)) return;
      if (st.overflowX !== 'visible' || st.overflowY !== 'visible') {
        const b = el.getBoundingClientRect();
        x=Math.max(x,b.left); y=Math.max(y,b.top); right=Math.min(right,b.right); bottom=Math.min(bottom,b.bottom);
      }
    }
    if (x >= innerWidth || y >= innerHeight || right <= Math.max(0,x) || bottom <= Math.max(0,y)) return;
    const top = document.elementFromPoint((x+right)/2,(y+bottom)/2);
    if (top?.closest('.toast,.notice,.sheet,.gate') && !e.closest('.toast,.notice,.sheet,.gate')) return;
    boxes.push([value, Math.floor(x), Math.floor(y), Math.ceil(right), Math.ceil(bottom), foreground, alpha]);
  }
  for(let n=walker.nextNode(); n; n=walker.nextNode()) {
    const e=n.parentElement;
    if (!n.data.trim() || !e?.getClientRects().length) continue;
    range.selectNodeContents(n);
    for (const r of range.getClientRects()) add(e, r, (e.className || e.localName)+' '+n.data.slice(0,24), color(css(e).color));
  }
  for (const e of document.querySelectorAll('svg.icon')) {
    if (e.getClientRects().length) add(e,e.getBoundingClientRect(),e.getAttribute('class') + ' ' + (e.closest('.cap')?.dataset.cell ?? '') + ' ' + (e.dataset.id ?? e.querySelector('use')?.getAttribute('href')?.slice(10) ?? ''),null);
  }
  for (const bar of document.querySelectorAll('.fader:not(.fixed) .bar')) {
    if (!bar.getClientRects().length) continue;
    const r=bar.getBoundingClientRect(), edge=bar.querySelector('.level').getBoundingClientRect().right;
    if (r.left+8 < edge && edge < r.right-8 && r.bottom <= innerHeight) levels.push([edge, r.top + r.height/2]);
  }
  return {issues, boxes, edges, levels, glass, width:innerWidth, height:innerHeight};
}
