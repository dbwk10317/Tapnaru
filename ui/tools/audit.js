() => {
  const out = new Set();
  const describe = e => (e.getAttribute('class') || e.localName) + ' ' + (e.innerText || e.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 34);
  const rect = e => e.getBoundingClientRect();
  const visible = e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && !e.closest('[hidden],.sr,.departure');
  const overlap = (a, b, pad = 0) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > -pad + .5 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > -pad + .5;
  const issue = (k, e) => out.add(k + ' ' + describe(e));
  const drawer = document.querySelector('.drawer:not([hidden])');
  const layer = drawer || document.querySelector('.sheet:not([hidden])');
  const gate = document.querySelector('.gate:not([hidden])');
  function inView(e) {
    if (!visible(e) || drawer && !drawer.contains(e)) return false;
    const face = e.closest('.key-face');
    if (face && +getComputedStyle(face).opacity === 0) return false;
    if (layer && e.closest('.key-area')) return false;
    if (layer && e.closest('.viewport')?.inert) return false;
    if (gate && e.closest('.key-area') && !e.closest('.gate')) return false;
    return true;
  }
  // 스크롤 영역 밖으로 나간 부분은 다른 영역을 누를 수 없다. 같은 영역의 이웃은 전체 경계로 비교한다.
  const scrollRoot = e => e.closest('.sheet-body,.gate,.rail,.keys,.app-dock,.tabs,.app-context,.app-header,.viewport,.host-pane,.content');
  function hitBox(e) {
    const r = rect(e);
    let {top,bottom,left,right} = r;
    for (let p = e.parentElement; p; p = p.parentElement) {
      if (!['auto', 'scroll', 'hidden'].includes(getComputedStyle(p).overflowY)) continue;
      const b = rect(p); left = Math.max(left, b.left); right = Math.min(right, b.right); top = Math.max(top, b.top); bottom = Math.min(bottom, b.bottom);
    }
    return bottom > top && right > left ? { left, right, top, bottom } : null;
  }
  for (const bar of document.querySelectorAll('.app-dock')) if (inView(bar)) {
    const r = rect(bar);
    if (r.left < -.6 || r.right > innerWidth + .6 || r.bottom > innerHeight + .6) issue('독 경계',bar);
    if (bar.scrollWidth > bar.clientWidth + 1 && !['auto','scroll'].includes(getComputedStyle(bar).overflowX)) issue('독 밀기 차단',bar);
  }
  const actions = [...document.querySelectorAll('button,select,input,[role="slider"]')].filter(inView);
  for (const [i, e] of actions.entries()) {
    const a = rect(e);
    const minimum = e.closest('main.host,main.overlay') ? 32 : 48;
    if (a.width < minimum - .05 || a.height < minimum - .05) issue(minimum + 'px 미달 ' + a.width + '×' + a.height, e);
    if ((a.left < -.6 || a.right > innerWidth + .6) && !e.closest('.app-header') && !e.closest('.app-dock')) issue('가로 경계', e);
    for (const f of actions.slice(i + 1)) {
      if (e.closest('[inert]') || f.closest('[inert]')) continue;
      const same = scrollRoot(e) === scrollRoot(f);
      const x = same ? a : hitBox(e), b = same ? rect(f) : hitBox(f);
      if (x && b && overlap(x, b, 8))
        issue('간격 ' + describe(f) + ' ↔', e);
    }
  }
  for (const e of document.querySelectorAll('body,main,header,footer,.drawer,.drawer-panel,.drawer-head,.viewport,.app-header,.app-context,.tabs,.stage,.sheet,.sheet-body,.rail,.gate,.cap,.content,.host-pane,.overlay,.line,.stack,button,h1,h2,h3,strong,p,span,input,select')) {
    if (!inView(e) || !e.clientWidth) continue;
    if (e.matches('.tools .demo span')) {
      const range = document.createRange();
      range.selectNodeContents(e);
      const a = range.getBoundingClientRect(), b = rect(e.closest('button'));
      if (range.getClientRects().length !== 1 || a.left < b.left - .5 || a.right > b.right + .5 || a.top < b.top - .5 || a.bottom > b.bottom + .5)
        issue('체험 표시 줄바꿈 또는 잘림', e);
    }
    if (e.matches('.output-name') && ['1','2'].includes(getComputedStyle(e).webkitLineClamp)) {
      if (!e.closest('button').getAttribute('aria-label')?.includes(e.textContent)) issue('출력 장치 전체 이름 없음', e);
      if (rect(e).height > parseFloat(getComputedStyle(e).lineHeight) * 2 + 1) issue('출력 이름 2줄 초과', e);
      continue;
    }
    // 자리가 모자라면 낱말을 통째로 감추는 줄이다. 반만 보이는 낱말이 있으면 안 되고, 마지막 낱말은 늘 보여야 한다.
    if (e.matches('.clock-host,.job-detail,.job-time')) {
      const box = rect(e), words = [...e.children].filter(c => c.getClientRects().length && c.textContent).map(rect);
      const shown = words.filter(r => r.bottom > box.top + 1 && r.top < box.bottom - 1);
      if (shown.some(r => r.top < box.top - 3 || r.bottom > box.bottom + 3 || r.left < box.left - 1 || r.right > box.right + 1)) issue('낱말 반만 보임', e);
      if (!e.matches('.clock-host') && words.length && !shown.includes(words.at(-1))) issue('시간 안 보임', e);
      continue;
    }
    if (e.matches('.rail') && innerWidth > 960 && innerWidth > innerHeight && e.scrollHeight > e.clientHeight + 1) issue('조작부 아래로 잘림', e);
    // 움직이는 키의 외접 상자와 음량 막대의 바깥 부분은 실제 접촉 영역에서 제외한다.
    if (e.scrollWidth > e.clientWidth + 1 && !e.matches('input,select,.cap,.deck .bar') &&
        !['auto','scroll'].includes(getComputedStyle(e).overflowX)) issue('가로 넘침 ' + (e.scrollWidth - e.clientWidth), e);
    if (e.scrollHeight > e.clientHeight + 1 && ['hidden', 'clip'].includes(getComputedStyle(e).overflowY)) issue('세로 잘림 ' + (e.scrollHeight - e.clientHeight), e);
  }
  for (const root of document.querySelectorAll('.top,.drawer-head,.app-header,.navigation,.rail,.sound,.audio-buttons,.job,.output-clock,.output-clocks,.sheet-header,.metric-head,.sound-row,.host-label')) {
    if (!inView(root)) continue;
    const parts=[...root.children].filter(e=>inView(e) && !e.matches('.notice,.toast,.sr') && cssDisplay(e)!=='contents');
    for (const [i,e] of parts.entries()) {
      const r=rect(e);
      if(!r.width || !r.height) continue;
      for(const f of parts.slice(i+1)){
        if(!rect(f).height || !rect(f).width) continue;
        if(overlap(r,rect(f))) issue('영역 겹침 '+describe(f)+' ↔',e);
      }
    }
  }
  function cssDisplay(e) { return getComputedStyle(e).display; }
  for (const cap of document.querySelectorAll('.cap')) {
    if (!inView(cap)) continue;
    const r = rect(cap);
    const items = [...cap.querySelectorAll('.key-art,.label,.chord,.detail,.agent-top,.agent-reading,.agent-gauge,.agent-cycle,.agent-other,.signal')]
      .filter(e => inView(e) && +getComputedStyle(e).opacity > 0 && rect(e).height > 0 && rect(e).width > 0);
    for (const [i, e] of items.entries()) {
      const a = rect(e);
      if (a.left < r.left || a.top < r.top || a.right > r.right || a.bottom > r.bottom) issue('키 바깥', cap);
      for (const f of items.slice(i + 1)) {
        if (overlap(a, rect(f))) issue('키 내용 겹침 ' + e.getAttribute('class') + ' ' + f.getAttribute('class'), cap);
      }
    }
  }
  // 앱 이름이나 명령의 위치가 바뀌더라도 기본 덱과 프로그램 타일의 의미를 검증한다.
  const scene = new URLSearchParams(location.search).get('scene');
  const deck = document.querySelector('.deck');
  if (deck && !layer && ['apps','home','files'].includes(scene)) {
    const home = deck.querySelector('.home-button'), marker = deck.querySelector('.home-mark');
    if (scene === 'apps' && (!inView(marker) || inView(home))) issue('기본 덱의 현재 위치',marker);
    if (scene === 'home' && (!inView(home) || home.ariaPressed !== 'true')) issue('기본 덱 돌아가기',home);
    if (scene === 'files' && (!inView(home) || home.ariaPressed !== 'false')) issue('파일 관리자 덱',home);
    if (deck.querySelectorAll('.invitation').length > 1) issue('프로그램 추가 중복',deck);
    for (const tile of deck.querySelectorAll('.program .key-face')) {
      if (!inView(tile)) continue;
      const icon=tile.querySelector('img') || tile.querySelector('.sculpt');
      if (!icon || !visible(icon) || !rect(icon).width || !rect(icon).height) issue('프로그램 그림 누락',tile);
    }
  }
  // 브라우저가 한 손가락의 움직임을 스크롤로 가져가면, 모두 뗄 때까지 새로 닿는 손가락은 키에 닿지 않는다(pointerdown이 오지 않는다).
  // 키를 쓰는 화면에서는 정말로 흐르는 상자만 손짓을 맡을 수 있다. 상자를 만나면 부모가 막은 손짓도 다시 살아난다.
  function lent(e, x, y, flowX, flowY) {
    const css = getComputedStyle(e), scrolls = v => v === 'auto' || v === 'scroll';
    if (css.display === 'none') return;
    if (scrolls(css.overflowX) || scrolls(css.overflowY)) {
      x = y = true;
      flowX ||= scrolls(css.overflowX) && e.scrollWidth > e.clientWidth + 1;
      flowY ||= scrolls(css.overflowY) && e.scrollHeight > e.clientHeight + 1;
    }
    const action = css.touchAction;
    if (!['auto', 'manipulation'].includes(action) && (css.display !== 'inline' || e.matches('svg,img,canvas,input'))) {
      x &&= /pan-(x|left|right)/.test(action);
      y &&= /pan-(y|up|down)/.test(action);
    }
    if ((x && !flowX || y && !flowY) && visible(e) && rect(e).width && rect(e).height)
      return issue('흐르지 않는데 손짓을 맡김 ' + (x && !flowX ? '가로' : '') + (y && !flowY ? '세로' : ''), e);
    for (const child of e.children) lent(child, x, y, flowX, flowY);
  }
  if (deck && !layer && !gate && !deck.closest('[inert]')) lent(document.body, true, true, false, false);
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  for (const unit of document.querySelectorAll('.phrase')) {
    if (inView(unit) && rect(unit).height > parseFloat(getComputedStyle(unit).lineHeight) * 1.5)
      issue('한 낱말이 두 줄에 걸림', unit);
  }
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const e = n.parentElement;
    if (!e || !n.textContent.trim() || e.closest('option,select,script,style,.output-name') || !inView(e)) continue;
    range.selectNodeContents(n);
    const r = range.getBoundingClientRect();
    if (e.matches('.mark')) {
      const box = rect(e);
      const dx = (r.left + r.right - box.left - box.right) / 2;
      const dy = (r.top + r.bottom - box.top - box.bottom) / 2;
      if (Math.abs(dx) > 1 || Math.abs(dy) > 1) issue('표식 중심 이탈 ' + dx.toFixed(2) + ', ' + dy.toFixed(2), e);
    }
    if ((r.left < -.6 || r.right > innerWidth + .6) && !e.closest('.app-header,.host-label,.output-text')) issue('글자 잘림', e);
    let parent = e;
    while (parent && parent !== document.body) {
      const style = getComputedStyle(parent);
      if (parent.matches('.cap') && (r.left < rect(parent).left - .6 || r.right > rect(parent).right + .6 || r.top < rect(parent).top - .6 || r.bottom > rect(parent).bottom + .6)) issue('키 글자 잘림', e);
      if ((style.overflowY === 'hidden' || style.overflowY === 'clip') && !parent.matches('.clock-host,.job-detail,.job-time')) {
        const box = rect(parent);
        if (r.bottom > box.bottom + 1 || r.top < box.top - 1) issue('숨겨진 텍스트', e);
      }
      if (style.overflowY === 'auto' || style.overflowY === 'scroll') break;
      parent = parent.parentElement;
    }
  }
  return [...out];
}
