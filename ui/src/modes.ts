const reduced = () => document.documentElement.dataset.motion === 'reduced' || matchMedia('(prefers-reduced-motion:reduce)').matches;

// 모드와 앱 도구만 흐른다. 쪽 점은 두 스크롤 영역 밖에 남는다.
export function modeStrip(tabs: HTMLElement, context: HTMLElement) {
  const fade = 32;
  let pending = false, fresh = false, frame = 0, settling = 0, arrival = 0;
  // 가려진 만큼만 흐린다. 몇 픽셀만 넘칠 때 다 보이는 이름까지 흐려지지 않는다.
  function edges(el: HTMLElement) {
    const left = el.scrollLeft, right = el.scrollWidth - el.clientWidth - left;
    for (const [side, hidden] of [['left', left], ['right', right]] as const) {
      const width = Math.min(fade, Math.ceil(hidden)) + 'px';
      el.classList.toggle('fade-' + side, hidden > 1);
      if (hidden > 1 && el.style.getPropertyValue('--' + side) !== width) el.style.setProperty('--' + side, width);
    }
  }
  function reveal(el: HTMLElement, target: Element | null, smooth: boolean) {
    if (!target || !el.clientWidth || el.scrollWidth <= el.clientWidth + 1) return;
    const windowBox = el.getBoundingClientRect(), box = target.getBoundingClientRect();
    const gap = Math.min(fade, Math.max(0, (windowBox.width - box.width) / 2));
    const left = box.left - windowBox.left - gap, right = box.right - windowBox.right + gap;
    const by = left < 0 ? left : right > 0 ? right : 0;
    el.scrollTo({ left: el.scrollLeft + by, behavior: by && smooth && !reduced() ? 'smooth' : 'instant' });
    edges(el);
  }
  function follow(smooth: boolean) {
    if (fingers.size || settling) { pending = true; return; }
    pending = false;
    const selected = tabs.querySelector<HTMLElement>('[aria-current=true],[aria-pressed=true]');
    const edge = Math.min(fade, Math.max(0, Math.floor((tabs.clientWidth - (selected?.offsetWidth ?? 0)) / 2)));
    if (tabs.style.getPropertyValue('--edge') !== edge + 'px') tabs.style.setProperty('--edge', edge + 'px');
    // 앞의 앱에서 밀려 있던 자리를 물려받으면 같은 앱인데도 올 때마다 자리가 다르다. 새 목록은 처음부터 편다.
    if (fresh) tabs.scrollTo({ left: 0, behavior: 'instant' });
    fresh = false;
    reveal(tabs, selected, smooth);
    // 부드러운 흐름은 다른 일에 끊기면 그 자리에 선다. 다 흘렀을 때 한 번 더 본다.
    clearTimeout(arrival);
    if (smooth) arrival = window.setTimeout(() => { if (!fingers.size && !settling) follow(false); }, 700);
  }
  // 손가락을 뗀 뒤의 관성 스크롤도 끝날 때까지 외부에서 넘어온 모드는 기다린다.
  function released() {
    clearTimeout(settling);
    settling = window.setTimeout(() => { settling = 0; if (pending) follow(true); }, 130);
  }
  const fingers = new Set<number>();
  tabs.addEventListener('touchstart', e => {
    clearTimeout(arrival);
    for (const t of e.changedTouches) fingers.add(t.identifier);
    // 모드 목록이 통째로 교체돼도 끝나는 사건은 처음 닿은 요소가 받는다.
    const target = e.target!, hold = new AbortController();
    const up = (event: Event) => {
      const end = event as TouchEvent;
      for (const t of end.changedTouches) fingers.delete(t.identifier);
      if (!end.targetTouches.length) hold.abort();
      if (!fingers.size) released();
    };
    for (const type of ['touchend', 'touchcancel'])
      target.addEventListener(type, up, { passive: true, signal: hold.signal });
  }, { passive: true });
  // 떼었다는 소식을 놓친 손이 남으면 띠가 다시는 따라오지 않는다. 화면에 다른 손이 하나도 없으면 여기에도 없다.
  for (const type of ['touchstart', 'touchend', 'touchcancel'] as const) window.addEventListener(type, e => {
    if (fingers.size && e.touches.length === (type === 'touchstart' ? e.changedTouches.length : 0)) { fingers.clear(); released(); }
  }, { capture: true, passive: true });
  tabs.addEventListener('wheel', () => { clearTimeout(arrival); released(); }, { passive: true });
  for (const el of [tabs, context]) {
    el.addEventListener('scroll', () => {
      edges(el);
      if (el === tabs && settling) released();
    }, { passive: true });
    el.addEventListener('focusin', e => {
      if (e.target instanceof Element && document.documentElement.classList.contains('keyboard'))
        reveal(el, e.target, false);
    });
  }
  const resize = new ResizeObserver(() => { edges(context); edges(tabs); follow(false); });
  for (const el of [tabs, context, ...context.children]) resize.observe(el);
  /** 지금 모드가 보이게 한다. other는 다른 모드들이 들어왔다는 뜻이다. 고를 수 있는지나 언어만 달라졌으면 보던 자리에 머문다. */
  return (other: boolean, smooth: boolean) => {
    fresh ||= other;
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => { edges(context); edges(tabs); follow(smooth); });
  };
}
