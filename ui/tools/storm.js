// 화면보다 먼저 들어가 엔진과 오가는 말과 손의 움직임을 적고, 화면이 내보내는 의도마다 그럴 까닭이 있었는지 가린다. storm.py가 넣는다.
(() => {
  const EDGE = 13.5;             // finger.ts의 EDGE(12)에 반올림을 더한 것. 이보다 멀리 닿았거나 나갔으면 그 단추를 누른 것이 아니다.
  const REACT = 279;             // guard.ts의 reactMs(280). 이보다 빨리 닿은 손은 바뀐 것을 보고 누른 것일 수 없다.
  const lab = window.lab = { now: {}, bad: [], acts: [], results: {}, errors: [], kept: null, presses: [], appRequests: [], tally: {}, orders: {}, due: 0, drags: {} };
  const bad = (why, ...what) => { if (lab.bad.length < 30) lab.bad.push(why + what.map(w => ' ' + (typeof w === 'string' ? w : JSON.stringify(w))).join('').slice(0, 2600)); };
  addEventListener('error', e => { if (e.message) lab.errors.push(e.message); });
  addEventListener('unhandledrejection', e => lab.errors.push(String(e.reason?.stack ?? e.reason)));

  /** 마지막에 일어난 일. 듣지 않은 누름의 까닭을 찾을 때 본다. */
  let paged = 0, last = '';
  const visits = [], turn = p => { last = p; paged = performance.now(); visits.push([paged, p]); if (visits.length > 40) visits.shift(); };
  const trail = lab.trail = [], mark = (...what) => { const p = page(); if (p !== last) turn(p); trail.push(Math.round(performance.now()) + ' ' + what.join(' ')); if (trail.length > 90) trail.splice(0, 40); };

  // 모의 앱 체험은 별도 통로에서 돌아간다. 실제 연결에는 어떤 조작도 나가지 않아야 한다.
  lab.preview = () => !!document.querySelector('.exit-demo,.setup-demo button');
  // ── 엔진과 오가는 말 ──
  const Line = window.WebSocket;
  window.WebSocket = class extends Line {
    constructor(...where) {
      super(...where);
      // 화면보다 먼저 듣는다. 그래서 화면이 무엇을 하든 여기의 상태는 화면이 아는 것과 같다.
      this.addEventListener('message', e => {
        if (lab.kept) { lab.kept.push(e.data); e.stopImmediatePropagation(); return; }
        const m = JSON.parse(e.data);
        if (m.m !== 'state') { lab.results[m.ref] = m; return; }
        remember(m.patch);
        Object.assign(lab.now, m.patch); mark('상태', Object.keys(m.patch).join(','));
        if (m.patch.library) for (const { ref } of m.patch.library.apps) known.add(ref);
        if (m.patch.deck?.unregistered) known.add(m.patch.deck.unregistered.appRef);
        const list = JSON.stringify([lab.now.deck?.modeId, lab.now.deck?.modes]);
        if (list !== modes) { modes = list; slid = false; }
        const { deck, route, audio } = lab.now;
        for (const { cell, token, meaning } of deck?.slots ?? []) {
          turned(cell, meaning, deck.cause === 'asked');
          if (tokens[cell] !== token) { tokens[cell] = token; ready[cell] = performance.now(); }
        }
        // 누르고 있는 동안 다른 키가 다녀간 칸이다. 처음 키가 돌아왔어도 그 누름은 거둔 것이 옳다.
        if (m.patch.deck) for (const a of lab.acts) if (a.slot && !a.up && deck.slots[a.cell - 1].token !== a.slot.token) a.turned = true;
        if (audio) { turned('mute', [audio.token, audio.output.muted]); turned('capture', route.target); for (const m of audio.mics) turned(m.token, m.live); }
        patched = performance.now();
        const next = scene();
        if (next !== scenery) { scenery = next; stirred = patched; }
        if (m.patch.deck) setTimeout(pressing);
      });
      lab.line = this;
    }
    send(text) { const i = JSON.parse(text); mark('보냄', i.t, i.kind ?? i.cell ?? ''); judge(i); sent[i.t] = { ...i, at: performance.now() }; super.send(text); }
  };
  const sent = {};               // 말마다 마지막으로 보낸 것
  const known = new Set();       // 지금까지 목록에 나온 앱. 누르는 사이 다른 손이 다른 컴퓨터의 목록으로 넘겨도 보이던 앱을 더한다.

  /** 듣지 않던 동안 온 말을 차례대로 다시 들려준다. */
  /** 그동안 온 말 가운데 잰 값만 먼저 들려준다. 3초 넘게 듣지 못한 화면은 값이 낡았다고 그린다. */
  lab.gauge = () => {
    const kept = lab.kept, last = kept?.map(data => JSON.parse(data)).findLast(m => m.m === 'state' && m.patch.monitor); if (!last) return;
    lab.kept = null; lab.line.dispatchEvent(new MessageEvent('message', { data: JSON.stringify({ ...last, patch: { monitor: last.patch.monitor } }) })); lab.kept = kept;
  };
  lab.listen = () => { const all = lab.kept ?? []; lab.kept = null; for (const data of all) lab.line.dispatchEvent(new MessageEvent('message', { data })); };

  // 화면이 무엇의 것인지가 달라졌거나 창이 가려졌으면, 누르던 것이 일하지 않아도 옳다. 마지막으로 그런 때와 무엇이든 바뀐 때다.
  let scenery = '', stirred = 0, patched = 0, scrolled = 0, sized = 0;
  const scene = () => { const { route: r, deck: d, audio: a, edit, meta } = lab.now; return JSON.stringify([r?.target, r?.phase, d?.hostId, d?.app?.ref, !!d?.home, d?.modeId, d?.pending, d?.blocked, d?.away, a?.token, a?.output.muted, a?.output.state, a?.output.canVolume, a?.output.volume === null, a?.mics.map(m => [m.token, m.live]), edit?.active, meta?.explore]); };

  /** 눌린 모습은 닿을 때의 그 키에만 남는다. 바뀐 칸에 남으면 누르지 않은 것을 누르고 있는 것으로 보인다. */
  function pressing() {
    if (lab.preview()) return;
    for (const cap of document.querySelectorAll('.cap[data-pressed]')) {
      const a = lab.acts.findLast(a => a.cap === cap && !a.up), now = lab.now.deck.slots[cap.dataset.cell - 1];
      if (a?.slot && a.slot.token !== now.token) bad('바뀐 칸이 눌린 모습으로 남았다:', cap.dataset.cell + '번 칸', a.slot.actionId ?? '빈 칸', now.actionId ?? '빈 칸');
    }
  }

  /** 칸과 단추마다 뜻이 마지막으로 달라진 때. 손수 넘긴 배열(asked)은 이미 보고 있던 것이라 셈하지 않는다. */
  const turns = {};
  const turned = (what, meaning, asked = false) => { const now = JSON.stringify(meaning); if (turns[what]?.meaning !== now) turns[what] = { meaning: now, at: asked ? -Infinity : performance.now() }; };
  /** 칸마다 지금의 키로 열린 때. 그 전에 닿은 손이 늦게 전해지면 화면은 받지 않는다. */
  const ready = {}, tokens = {};
  addEventListener('DOMContentLoaded', () => new MutationObserver(list => { for (const { target: e } of list) if (e.dataset.cell) { ready[e.dataset.cell] = e.dataset.phase === 'ready' ? performance.now() : Infinity; } else if (e.matches('.toast')) mark('알림', e.hidden ? '닫힘' : e.textContent); else if (e.matches('section.sheet,.drawer')) { turn(page()); if (window.event ? window.event.type !== 'message' : performance.now() < poked + 60) { turnedBy = performance.now(); for (const v of views) v.own = true; } } }).observe(document, { subtree: true, attributes: true, attributeFilter: ['data-phase', 'data-page', 'hidden'] }));
  // 안내는 손의 답으로도 뜨고 걷히고 글이 바뀐다. 그때 닫기가 옮겨 가고 밑에 있던 것이 드러난다.
  let toasted = -Infinity;
  addEventListener('DOMContentLoaded', () => new MutationObserver(list => { if (list.some(({ target: e }) => (e.nodeType === 1 ? e : e.parentElement)?.closest('.toast'))) toasted = performance.now(); }).observe(document, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['hidden'] }));
  // 손이 단추를 누르고 있어 미뤄 둔 목록은 소식과 상관없는 때에 새로 그려진다. 그 앞의 모습은 여기 없다.
  let relisted = -Infinity;
  addEventListener('DOMContentLoaded', () => new MutationObserver(list => { if (performance.now() > patched + 8 && list.some(({ target: e }) => e.nodeType === 1 && e.closest('.sheet-body'))) relisted = performance.now(); }).observe(document, { subtree: true, childList: true }));
  const early = (a, what) => a?.kind === 'touch' && a.at - (a.turns[what]?.at ?? -Infinity) < REACT && Math.round(a.at - a.turns[what].at) + 'ms';

  // ── 막 나타난 것과 두 번 두드린 손 ──
  // 소식을 그리기 직전마다 그때 보이던 단추들의 자리와 이름을 적어 둔다. 닿은 자리에 조금 전에는 다른 것이 있었고 그사이 사람이 바꾼 것이
  // 없으면, 그 손은 앞의 화면을 보고 뻗은 손이다. 화면이 무엇을 막 나타난 것으로 치는지(fresh.ts)는 보지 않고 따로 셈한다.
  let views = [], turnedBy = -Infinity, poked = -Infinity;       // 손으로 판을 넘긴 때와 무엇이든 누른 때
  for (const type of ['click', 'pointerup', 'touchend', 'keydown']) addEventListener(type, () => { poked = performance.now(); }, { capture: true, passive: true });
  const digits = t => t.replace(/\d+/g, '#').replace(/\s+/g, ' ').trim().slice(0, 60);
  /** 판을 여닫기만 하는 것. 적힌 값이 달라져도 하는 일은 같다. */
  const OPENERS = ['[data-opens]', '.drawer-toggle', '.drawer-close', '.metrics', '.job-button', '.output', '.toast .tool'];
  const dockIds = new WeakMap();
  let nextDockId = 0;
  const REGIONS = '.toast,.notice,.sheet-notice,.scanner,.sheet,.gate,.bottom,.run-dock,.app-dock,.rail,.drawer-head,.keys,.app-header,.top', region = b => b.closest(REGIONS)?.classList[0] ?? '';
  const setup = ({ pairing: p }) => JSON.stringify([p.step, p.hostId, p.code, p.reason]);
  /** 단추가 하는 일의 이름. '더 보기'처럼 줄마다 같은 이름은 줄의 이름을 붙이고, 알림과 등록은 몇 번째 것인지도 붙인다. */
  function sense(b) {
    if (b.matches('.cap')) return '칸' + b.dataset.cell + (lab.now.edit?.active ? ' 고치기' : '');
    // 같은 아이콘이 '현재 앱'으로 바뀌어도 대상은 같다. 동명 앱이나 교체된 단추는 구별한다.
    if (b.matches('.app-dock button')) {
      if (!dockIds.has(b)) dockIds.set(b, ++nextDockId);
      return 'dock ' + dockIds.get(b) + ' ' + b.title;
    }
    const plain = OPENERS.find(s => b.matches(s)); if (plain) return plain + (b.dataset.opens ?? '');
    if (b.matches('.mic')) return 'mic ' + digits(b.textContent);       // 이름표에는 잠긴 까닭도 붙는다. 잠금이 풀린 것은 새로 나타난 것이 아니다
    const sheet = b.closest('.sheet')?.dataset.page ?? ''; let row = b.closest('.segments')?.parentElement ?? b.parentElement;
    while (row && !row.matches('.sheet-header,.sheet-body,.viewport,body') && !row.querySelector('strong')) row = row.parentElement;
    const names = !row || row.matches('.sheet-header,.sheet-body,.viewport,body') || b.closest('.segments') && !row.matches('.line') ? [] : row.querySelectorAll('strong');
    return [digits(b.getAttribute('aria-label') || b.textContent || b.className), names.length === 1 ? digits(names[0].textContent) : '', sheet, b.closest('.notice,.sheet-notice') ? lab.now.notice?.id : sheet === 'setup' ? setup(lab.now.setup) : ''].join(' · ');
  }
  const look = () => [...document.querySelectorAll('button')].map(b => {
    const all = b.getBoundingClientRect(), box = b.closest('.tabs,.sheet-body,.viewport,.rail,.app-dock')?.getBoundingClientRect() ?? all;
    // 흐르는 상자에 반쯤 잘린 것은 남은 자리만 본다.
    const r = { left: Math.max(all.left, box.left), top: Math.max(all.top, box.top), right: Math.min(all.right, box.right), bottom: Math.min(all.bottom, box.bottom) };
    const hit = r.right > r.left && r.bottom > r.top && getComputedStyle(b).visibility === 'visible' && document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2);
    // 잠긴 자리의 단추는 짚어도 나오지 않지만, 덮이지 않았으면 보이고 있던 것이다.
    return { region: region(b), name: sense(b), on: b.ariaChecked, x: r.left, y: r.top, r: r.right, b: r.bottom, seen: !!hit && !b.closest('.departure') && (b.contains(hit) || !!b.closest('[inert]') && !hit.closest('.sheet,.scanner,.toast,.notice,.gate,.drawer')) };
  });
  function remember(patch) {
    const at = performance.now();
    // 사람이 고른 언어와 글자 크기, 고친 배열의 답, 손으로 연 판이 자라나는 동안의 모습. 알고 바꾼 것이라 막 나타난 것으로 치지 않는다.
    const own = !!patch.prefs || at < turnedBy + 400 || Object.values(sent).some(i => i.t.startsWith('edit.') && at < i.at + 400);
    views = views.filter(v => v.at > at - 400);
    const asked = patch.deck?.cause === 'asked'; if (asked) for (const v of views) v.asked = true;       // 그 앞의 모습과 달라진 것도 이 답 때문이다
    if (document.querySelector('.cap')) views.push({ at, all: look(), own, asked });
  }
  // 사람이 바꾼 화면은 앞의 것과 견주어 막 나타났다고 하지 않는다. 그곳이 막 달라졌는지(loose)를 볼 때는 함께 본다.
  for (const type of ['click', 'keydown', 'input', 'scroll', 'resize', 'wheel']) addEventListener(type, () => { for (const v of views) v.own = true; }, { capture: true, passive: true });
  function pick(all, x, y) {
    let best = null, least = EDGE, size = 0;
    for (const s of all) if (s.seen) { const d = Math.hypot(Math.max(s.x - x, x - s.r, 0), Math.max(s.y - y, y - s.b, 0)), area = (s.r - s.x) * (s.b - s.y); if (d < least || d === least && area < size) { best = s; least = d; size = area; } }
    return best;
  }
  /** 닿은 자리에 0.28초 안에는 다른 것이 있었는가. 있었으면 무엇이었는지. 손수 넘긴 배열의 머리띠와 칸은 이미 보고 있던 것이다. */
  function novel(b, x, y, at) {
    const now = sense(b), mine = ['app-header', 'keys'].includes(region(b));
    // 손끝이 테두리를 넘는 정도(12px)로 자리가 달라진 것은 제자리에 있던 것이다.
    const { left, top } = part(b), near = (s, r) => Math.abs(s.x - r.x) < EDGE && Math.abs(s.y - r.y) < EDGE, stayed = v => v.all.some(s => s.seen && s.name === now && near(s, { x: left, y: top }));
    // 그때 더 가까웠던 것도 지금 제자리에 있으면 틈의 한가운데를 짚은 것이다.
    let here; const still = s => !s || (here ??= look()).some(n => n.seen && n.name === s.name && near(n, s));
    for (const v of views) if (!v.own && !(v.asked && mine) && v.at > at - REACT) { const was = pick(v.all, x, y), name = was?.name ?? '빈 데'; if (name !== now && !(stayed(v) && still(was))) return [name, '→', now, Math.round(at - v.at) + 'ms'].join(' '); }
    return '';
  }
  /** 그 단추가 놓인 곳의 단추들이 조금 전에 스스로 달라졌거나 옮겨 갔는가. 화면은 그곳을 통째로 잠깐 받지 않아도 된다. */
  function loose(b, at) {
    const where = region(b); if (at < toasted + 300 && b.closest('.toast,.notice,.app-header,.top') || at < relisted + 300 && b.closest('.sheet-body')) return true;
    const mine = all => all.filter(s => s.region === where), now = mine(look());
    return views.some(v => { if (v.at < at - 320) return false; const was = mine(v.all); return was.length !== now.length || was.some((s, i) => s.name !== now[i].name || s.on !== now[i].on || s.seen !== now[i].seen || Math.hypot(s.x - now[i].x, s.y - now[i].y) > 8); });
  }
  /** 마지막으로 일한 누름. 그 자리를 곧바로 또 두드렸는데 눌렀던 것이 사라졌거나 켜짐이 뒤집혔으면, 둘째는 버려져야 한다. */
  let tapped = null;
  const state = b => [b.ariaPressed, b.ariaChecked, b.ariaExpanded].join(), guise = b => [b.closest('.sheet')?.dataset.page ?? '', b.className, state(b), b.getAttribute('aria-label') ?? b.textContent].join('/');      // 판마다 같은 자리에 '닫기'가 있다
  const worked = (a, b) => {
    if (a.kind !== 'touch' || !b) return;
    const near = [...document.querySelectorAll('button')].filter(n => n !== b && far(n, a.x, a.y) < 48).map(n => ({ name: sense(n), guise: guise(n), r: part(n) }));
    tapped = { a, x: a.x, y: a.y, at: a.up ?? performance.now(), b, state: state(b), guise: guise(b), name: sense(b), near };
  };
  function echo(a) {
    if (!tapped || a.kind !== 'touch') return '';
    const away = Math.hypot(a.x - tapped.x, a.y - tapped.y), late = a.at - tapped.at; if (away > 48 || late > 284) return '';
    const hit = document.elementFromPoint(tapped.x, tapped.y)?.closest('button') ?? pick(look().map((s, i) => ({ ...s, el: i })), tapped.x, tapped.y), b = hit instanceof Element ? hit : hit && document.querySelectorAll('button')[hit.el];
    if (b && (b === tapped.b ? state(b) === tapped.state : guise(b) === tapped.guise)) return '';
    const between = lab.acts.some(o => o !== tapped.a && !o.echo && o.at > tapped.at && o.at < a.at);
    // 곁에 그 모습으로 있던 단추를 똑바로 짚은 손은 빗나간 누름을 바로잡은 것일 수 있다.
    const c = document.elementFromPoint(a.x, a.y)?.closest('button'), name = c && sense(c);
    const beside = c && name !== tapped.name && tapped.near.some(n => n.name === name && n.guise === guise(c) && a.x >= n.r.left && a.x < n.r.right && a.y >= n.r.top && a.y < n.r.bottom);
    if (beside) lab.drags['바로잡은 손'] = (lab.drags['바로잡은 손'] ?? 0) + 1;
    return away < 44 && late < 275 && !between && !beside && !tapped.vague ? '둘째' : '둘째일 수도';
  }

  // ── 손 ──
  const tx = t => t ? t[lab.now.prefs.lang] : '';
  /** 칸에 적혀 있는 이름. 하고 있거나 막 끝난 연속 동작은 이름 위에 진행을 덮어 보인다. */
  const face = cap => [...cap.querySelectorAll('.key-face:not(.run-face)')].filter(f => f.style.opacity !== '0').map(f => f.querySelector('.label')?.textContent ?? '').join('|');
  /** 흐르는 상자에 잘리지 않고 보이는 데. 머리글 밑으로 들어간 데를 짚은 것은 그 단추를 짚은 것이 아니다. */
  function part(el) {
    let { left, top, right, bottom } = el.getBoundingClientRect();
    for (const axis of ['x', 'y']) for (let p = flows(el.parentElement, axis); p; p = flows(p.parentElement, axis)) {
      const r = p.getBoundingClientRect(); left = Math.max(left, r.left); top = Math.max(top, r.top); right = Math.min(right, r.right); bottom = Math.min(bottom, r.bottom);
    }
    return { left, top, right, bottom };
  }
  /** 점에서 요소의 보이는 데까지의 거리 */
  const far = (el, x, y) => { const r = part(el); return Math.hypot(Math.max(r.left - x, x - r.right, 0), Math.max(r.top - y, y - r.bottom, 0)); };
  const open = b => { const r = part(b); return r.right > r.left && r.bottom > r.top && b.contains(document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2)); };
  function act(kind, target, e) {
    // 웹 엔진은 굵은 손가락의 target을 옆 단추로 옮긴다. 사람이 누른 것은 손가락 가운데에 있는 것이다. 자판의 누름에는 자리가 없다.
    const el = kind === 'touch' ? document.elementFromPoint(e.clientX, e.clientY) ?? target : target;
    // 키의 둥근 모서리 밖은 그림으로는 빈 데지만 그 칸의 자리다. 화면과 똑같이 네모로 잰다(touch.ts의 at).
    const at = c => { const r = c.getBoundingClientRect(); return e.clientX >= r.x && e.clientX < r.right && e.clientY >= r.y && e.clientY < r.bottom; };
    const s = lab.now, cap = el.closest?.('[data-cell]') ?? (el.closest?.('.keys') ? [...document.querySelectorAll('.keys>.cap')].find(at) : null), button = el.closest?.('button,.fader,input,select');
    const a = { kind, preview: lab.preview(), id: e.pointerId, at: e.timeStamp, x: e.clientX, y: e.clientY, audio: s.audio, route: s.route, deck: s.deck, turns: { ...turns }, name: button ? (button.getAttribute('aria-label') || button.textContent || button.className).slice(0, 60) : '' };
    if (cap) { a.cell = +cap.dataset.cell; a.cap = cap; a.slot = s.deck?.slots[a.cell - 1]; a.face = face(cap); a.text = tx(a.slot?.label); a.run = cap.dataset.run; a.edit = s.edit?.active; }
    else a.button = button;
    // 단추 사이의 틈에 닿았다. 가장 가까운 단추를 누른 것이다. 거리가 비슷한 둘은 어느 쪽이든 된다.
    if (kind === 'touch' && !cap && !button && !el.closest('.keys,label,.drawer-edge,.drawer-veil')) {
      const near = [...document.querySelectorAll('button,.fader,input,select')].map(b => [far(b, a.x, a.y), b]).filter(([d, b]) => d < EDGE * 1.42 && open(b)), least = Math.min(...near.map(([d]) => d));
      a.beside = near.filter(([d]) => d < least + 1.5).map(([, b]) => b);
    }
    a.where = el.className || el.localName;
    const others = lab.acts.filter(o => o.kind !== 'key' && !o.up && !o.gone && !o.lost), b = a.button ?? (a.beside?.length === 1 && far(a.beside[0], a.x, a.y) < 10.5 ? a.beside[0] : null);
    // 누를 수 있어 보이는 키와 단추. 깨끗이 눌렀다 떼면 반드시 일해야 한다.
    // 칸의 테두리에서 1px 안쪽부터만 본다. 테두리에서는 브라우저가 그 칸이라고 해도 네모 밖일 수 있다.
    a.echo = echo(a);
    if (kind !== 'key') { const seat = b ?? cap; a.novel = new Map((a.beside ?? [a.button ?? cap]).filter(e => e?.matches?.('button')).map(e => [e, novel(e, a.x, a.y, a.at)])); a.loose = !!seat?.matches('button') && loose(seat, a.at); }
    if (cap) {
      const clear = far(cap, a.x, a.y) === 0 && [-1, 1].every(d => far(cap, a.x + d, a.y + d) === 0) && cap.dataset.phase === 'ready' && a.at > (ready[a.cell] ?? 0) && a.slot?.state === 'ready' && !a.edit;
      a.ready = clear && a.slot.gesture === 'tap' && !others.some(o => o.cap);
      a.leads = a.slot?.actionId?.startsWith('agent:') ? 'agents' : a.slot?.actionId === 'deck.add' ? 'library' : '';
      // 길게 누르기는 화면에 닿은 것이 그 손가락뿐일 때만 일한다.
      a.holds = clear && kind === 'touch' && !a.leads && !others.length && (a.slot.gesture === 'hold' || !!a.slot.hold);
    }
    else if (b?.localName === 'button' && !b.matches('.cap') && usable(b)) { a.press = b; a.spot = b.getBoundingClientRect(); a.ready = !lab.acts.some(o => o.kind === 'touch' && !o.over && !o.lost && (o.press === b || o.button === b || o.beside?.includes(b))); }
    // 고치는 동안 깨끗이 누른 칸은 편집 판을 연다.
    if (a.preview) { a.holds = a.ready = false; }
    if (!a.preview && cap && a.edit && kind === 'touch') a.opens = !page() && !document.querySelector('.cap.moving') && !lab.acts.some(o => o.cap && !o.over && !o.lost);
    a.list = !!(b ?? cap) && !!flows(b ?? cap, 'y'); a.strip = !!b && !!flows(b, 'x');
    if (kind === 'touch' && !el.closest('.step-grip')) { a.box = flows(el, 'y'); a.side = flows(el, 'x'); }
    if (!a.preview && kind === 'touch' && !s.meta?.explore) {
      if (el.closest('.fader') && !el.matches('input') && !el.closest('.fader').querySelector('input').disabled) { a.drag = 'volume'; a.top = el.closest('.fader').getBoundingClientRect().top; }
      else if (el.closest('.app-header') && !el.closest('.fade-left,.fade-right') && (!el.closest('button') || el.closest('.navigation')) && turnable()) a.drag = 'page';
      a.told = sent.volume?.at ?? -Infinity;
    }
    a.sure = a.at > scrolled + 130 && a.at > stirred + 300 && !others.some(o => o.drag === 'volume');       // 음량 막대가 반드시 잡히는 손
    a.size = Math.max(e.width ?? 0, e.height ?? 0); a.page = page(); a.body = !!a.page && a.page !== 'setup' && !!b?.closest('.sheet-body'); a.swayed = swayed;
    if (others.length) for (const o of [a, ...others]) o.crowd = true;
    lab.acts.push(a);
    if (lab.acts.length > 400) lab.acts.splice(0, 200);
  }
  /** 쪽을 넘길 수 있는가. 쪽 단추가 보이고 눌리면 그렇다. */
  const turnable = () => { const b = document.querySelector('.pages button'); return lab.now.deck?.pages > 1 && !!b?.getClientRects().length && usable(b); };
  /** 열려 있는 판. 누르는 동안 판이 열리거나 닫히면 밑에 있던 누름은 거둔다. */
  function page() { const s = document.querySelector('section.sheet'); return s && !s.hidden ? s.dataset.page : document.querySelector('.drawer:not([hidden])') ? 'drawer' : ''; }
  const usable = b => b.isConnected && !b.disabled && !b.closest('[inert],[hidden],.departure');
  const live = id => lab.acts.findLast(a => a.id === id && a.kind !== 'key' && !a.up && !a.gone);
  const outside = (el, x, y, edge = EDGE, r = part(el)) => x < r.left - edge || x > r.right + edge || y < r.top - edge || y > r.bottom + edge;
  const on = (type, fn) => addEventListener(type, fn, { capture: true, passive: true });
  for (const type of ['pointerdown', 'pointerup', 'pointercancel', 'touchstart', 'touchend', 'touchcancel', 'blur', 'scroll']) on(type, e => mark(type, e.pointerId ?? [...e.changedTouches ?? []].map(t => t.identifier), Math.round(performance.now() - e.timeStamp) + '늦음', e.target.className?.slice?.(0, 16) ?? ''));
  on('pointerdown', e => act(e.pointerType, e.target, e));
  function move(a, x, y, size) {
    a.now = [x, y]; a.size = Math.max(a.size, size); a.roll = Math.max(a.roll ?? 0, Math.hypot(x - a.x, y - a.y)); a.aside = Math.max(a.aside ?? 0, Math.abs(x - a.x)); a.tall = Math.max(a.tall ?? 0, Math.abs(y - a.y));
    if (Math.abs(y - a.y) > 13 && Math.abs(y - a.y) > Math.abs(x - a.x)) a.hauled = true;      // 비스듬히 구른 손은 목록을 민 것이 아니다. 더 간 쪽이 민 쪽이다
    for (const seat of a.cap ? [a.cap] : a.beside ?? [a.button]) if (seat?.getClientRects().length && outside(seat, x, y)) (a.left ??= new Set()).add(seat);      // 판에 가려 잠깐 사라진 단추에서는 벗어난 것이 아니다
    if ([a.cap ?? a.button ?? a.beside?.[0]].some(seat => seat && outside(seat, x, y, EDGE - 3))) a.brink = true;      // 나갔다고 보아도, 아니라고 보아도 되는 자리
    // 흐르는 자리(작은 창) 안의 음량 막대는 처음 간 쪽으로 갈린다. 위아래로 먼저 갔으면(tugged) 자리를 미는 손이다.
    const wide = Math.abs(x - a.x), tall = Math.abs(y - a.y), split = a.drag === 'volume' && a.list;
    if (split && a.base === undefined && tall >= 12 && tall >= wide) a.tugged = true;
    if (a.base === undefined) { if (!a.tugged && (split ? wide >= SLOP && wide > tall : wide >= 4)) { a.base = x; a.drift = Math.abs((document.querySelector('.fader')?.getBoundingClientRect().top ?? 0) - a.top); } } else a.pulled = Math.abs(x - a.base) > Math.abs(a.pulled ?? 0) ? x - a.base : a.pulled;       // 떨림을 넘은 자리부터 민 만큼(slide.ts)
  }
  const lift = (a, x, y, at) => { a.up = at; a.now = [x, y]; if (tapped && (tapped.a === a || a.echo)) { tapped.at = at; if (a.echo === '둘째일 수도') tapped.vague = true; } if (due(a)) answer(a); if (a.holds) held_down(a); if (a.drag) dragged(a); if (a.opens) opened(a); };
  /** 혼자 반 초를 넘겨 누른 손. 뗄 때까지 길게 누르기나 되풀이가 나갔어야 한다. */
  function held_down(a) {
    const long = a.up - a.at, same = () => lab.now.deck.slots[a.cell - 1].token === a.slot.token;
    if (a.crowd || a.turned || a.lost || a.gone || a.brink || a.loose || a.echo || a.size > 60 || long < 620 || long > 1400 || performance.now() - a.at > 1450 || a.at <= stirred || a.at <= sized + 300 || a.page !== page() || a.at <= paged || lab.now.meta.explore) return;
    if (a.list && (a.tall > 11 || a.at <= scrolled + 130) || !a.fired && !same()) return;
    tally('길게 누른 키');
    if (!a.fired) bad('길게 누른 키가 듣지 않았다:', a.cell + '번 칸', a.slot.actionId, a.slot.gesture, a.slot.hold?.kind ?? '', Math.round(long) + 'ms', '크기 ' + Math.round(a.size), document.querySelector('.toast:not([hidden])')?.textContent ?? '', hands(performance.now()), trail.filter(t => parseInt(t) > a.at - 400).join(' · '));
  }
  /** 고치는 동안의 칸. 굴러가지 않고 곧 뗀 손은 그 칸의 편집 판을 연다. */
  function opened(a) {
    const still = () => lab.now.edit?.active && !a.turned && a.at > stirred + 300 && a.at > paged && lab.now.deck.slots[a.cell - 1].token === a.slot.token;
    if (a.lost || a.gone || a.size > 60 || (a.roll ?? 0) > 9 || a.up - a.at > 1300 || performance.now() - a.at > 1400 || a.at <= scrolled + 130 || a.cap.closest('[inert]') || a.kind !== 'touch' || lab.now.meta.explore || a.echo || a.loose || !still()) return;
    const crowd = () => lab.acts.some(o => o !== a && o.cap && (o.up ?? Infinity) > a.at); if (crowd()) return;
    tally('칸 고르기'); setTimeout(() => { if (paged < a.at && still() && !crowd()) bad('누른 칸의 편집 판이 열리지 않았다:', a.cell + '번 칸', Math.round(a.up - a.at) + 'ms', '굴러간 거리 ' + Math.round(a.roll ?? 0), hands(performance.now()), trail.filter(t => parseInt(t) > a.at - 60).join(' · ')); }, 120);
  }
  /** 음량 막대를 끌었거나 머리띠를 옆으로 민 손. 그사이 아무것도 바뀌지 않았고 같은 자리에 다른 손이 없었으면 반드시 들어야 한다. */
  function dragged(a) {
    const s = lab.now, what = a.drag, way = what === 'volume' ? a.pulled ?? 0 : a.now[0] - a.x;
    if (a.lost || a.gone || a.size > 60 || a.at <= stirred + 300 || what === 'volume' && a.list && !(a.sure && a.drift < 10) || lab.acts.some(o => o !== a && o.drag === what && (o.up ?? Infinity) > a.at)) { if (a.gone && !a.lost && a.at > stirred) lab.drags['끊긴 ' + what] = (lab.drags['끊긴 ' + what] ?? 0) + 1; return; }
    if (what === 'volume') {
      const at = a.audio.output.volume, share = Math.abs(way) / document.querySelector('.fader').offsetWidth * 100;
      // 방금 놓은 값에서 이어 끌면 어디서 떠났는지 여기서는 모른다.
      if (!(share >= 4) || (way > 0 ? 100 - at : at) < 4 || a.at - a.told < 2500) return;       // 판이 막대를 가렸으면 너비가 0이다
    } else {
      if (a.at <= paged) return;                       // 미는 동안 판이 열려 머리띠를 덮었다
      const next = s.deck.page - Math.sign(way);
      if (Math.abs(way) < 48 || s.deck.page !== a.deck.page || next < 0 || next >= s.deck.pages || !turnable()) return;
    }
    lab.drags[what] = (lab.drags[what] ?? 0) + 1;
    const was = stirred, from = trail.filter(t => parseInt(t) > a.at - 60);
    setTimeout(() => {
      if (sent[what]?.at >= a.at || stirred !== was) return;
      bad(what === 'volume' ? '끈 음량이 듣지 않았다:' : '민 쪽이 넘어가지 않았다:', [Math.round(a.x) + ',' + Math.round(a.y), '민 거리 ' + Math.round(way), a.page, page()], hands(performance.now()), from.join(' · '));
    }, 60);
  }
  on('pointermove', e => { const a = live(e.pointerId); if (a) move(a, e.clientX, e.clientY, Math.max(e.width, e.height)); });
  on('pointerup', e => { const a = live(e.pointerId); if (a) lift(a, e.clientX, e.clientY, e.timeStamp); });
  // 스크롤은 화면이 직접 한다(flow.ts). 브라우저가 손짓을 가로채 누름을 거두거나 새 손가락을 숨기는 일은 없어야 한다.
  on('pointercancel', e => { const a = live(e.pointerId); if (!a) return; a.gone = true; setTimeout(() => { if (!a.lost) bad('브라우저가 닿아 있는 손을 거뒀다:', hands(performance.now())); }, 60); });
  const finger = t => lab.acts.findLast(a => a.finger === t.identifier);
  const touching = {
    touchmove: e => { for (const t of e.changedTouches) { const a = finger(t); if (a) follow(a, t.clientX, t.clientY, e.timeStamp); } },
    touchend: e => { for (const t of e.changedTouches) { const a = finger(t); if (a) { a.over = true; if (a.pull) let_go(a, e.timeStamp); } } },
    touchcancel: e => { for (const t of e.changedTouches) { const a = finger(t); if (a) { if (a.pull) list(a.box).owner = null; a.lost = a.over = true; a.pull = null; } } },
  };
  for (const type in touching) on(type, touching[type]);
  // 닿았던 요소가 문서에서 빠지면(판을 닫으면) 그 손의 사건은 창까지 오지 않고 그 요소에서만 들린다.
  const orphan = e => { if (e.currentTarget === e.target && !e.target.isConnected) touching[e.type](e); };
  on('touchstart', e => { for (const t of e.changedTouches) {
    for (const type in touching) t.target.addEventListener(type, orphan, { capture: true, passive: true });
    const a = lab.acts.findLast(a => a.kind === 'touch' && a.x === t.clientX && a.y === t.clientY && a.finger === undefined && !a.up);
    if (a) a.finger = t.identifier; else bad('누름을 알리지 않은 손이 닿았다:', Math.round(t.clientX) + ',' + Math.round(t.clientY));
    for (const o of lab.acts) if (o.rest && o.box && a?.box === o.box) o.rest = null;     // 흐르던 것을 다른 손이 멈췄다
  } });
  for (const type of ['keydown', 'focusin', 'wheel', 'click', 'input']) on(type, () => { jolt = performance.now(); if (type !== 'focusin') swayed = jolt; });
  on('scroll', () => { scrolled = performance.now(); });

  // ── 목록 ──
  // 손가락이 온 길로 목록이 있어야 할 자리를 따로 셈해, 움직일 때마다 실제 자리와 견준다. 손이 아닌 까닭으로 옮겨 갈 수 있던
  // 동안(새 내용, 초점)은 견주지 않고 거기서 다시 센다. 목록은 한 번에 한 손을 따른다. 그 손이 쉬면 움직이는 다른 손이 이어받는다.
  // 어느 손의 것인지 말하기 어려운 사이가 있었으면, 그때 닿아 있던 손이 다 떠날 때까지 셈하지 않는다.
  let jolt = 0, swayed = 0;        // 사람이 무엇이든 한 때와, 초점만 옮긴 것을 뺀 때
  const SLOP = 8, lists = new WeakMap(), tally = what => { lab.drags[what] = (lab.drags[what] ?? 0) + 1; };
  const list = box => lists.get(box) ?? lists.set(box, { owner: null, murk: [] }).get(box);
  const seat = (box, want) => Math.max(0, Math.min(box.scrollHeight - box.clientHeight, want));
  // 집은 것을 끝으로 가져가면 목록이 스스로 흐른다.
  const steady = a => a.box.isConnected && Math.max(jolt, patched, paged) < a.pull.at && !a.box.querySelector('.cap.moving,.step-drag');
  function follow(a, x, y, at) {
    const was = a.path ?? { x: a.x, y: a.y, at: a.at }; a.path = { x, y, at };
    if (Math.abs(y - (a.stir?.y ?? a.y)) >= 4) a.stir = { at, y };
    const box = a.box; (lab.moves ??= []).push([Math.round(at), a.finger, Math.round(x) + ',' + Math.round(y), box ? Math.round(box.scrollTop * 10) / 10 : '-', a.pull ? a.pull.want === null ? '?' : Math.round(a.pull.want * 10) / 10 : ''].join(' ')); if (lab.moves.length > 40) lab.moves.shift();
    const dx = x - a.x, dy = y - a.y, tall = Math.abs(dy) > Math.abs(dx), far = Math.abs(tall ? dy : dx);
    // 칸을 집은 손은 목록을 밀지 않는다. 오래 누르면 집히는 순간이 언제인지는 화면이 안다.
    if (a.cap?.matches('.moving')) { if (a.pull && list(box).owner === a) list(box).owner = null; a.box = a.pull = null; return; }
    // 고치는 칸에 머물던 손은 칸을 집은 손이다. 그사이 다른 손이 쪽을 넘겨 칸을 도로 놓았어도 그 손으로 목록을 밀지는 않는다.
    if (!a.pull && a.cap && lab.now.edit.active && at - a.at > 280) { a.box = null; return; }
    // 골라 둔 글자가 있는 글 상자에서 쉬다가 끄는 손은 고른 데를 늘리는 손이다.
    if (!a.pull && at - a.at > 280 && a.button?.matches('input') && a.button === document.activeElement && a.button.selectionStart !== a.button.selectionEnd) { a.box = null; return; }
    if (!box?.isConnected) return;
    const l = list(box);
    if ((l.murk = l.murk.filter(o => !o.over)).length) { if (!l.murk.includes(a)) l.murk.push(a); return; }
    const lose = () => { l.murk = lab.acts.filter(o => o.finger !== undefined && !o.over && o.box === box); for (const o of l.murk) o.pull = null; l.owner = null; tally('list 모름'); };
    // 음량을 끌기 시작한 손은 자리를 밀지 않는다. 막대를 잡지 못했을 수도 있는 손이면 누가 미는지 말할 수 없다.
    if (a.drag === 'volume' && a.base !== undefined) {
      if (!a.sure || !(a.drift < 10) || a.size > 60 || lab.acts.some(o => o !== a && o.drag === 'volume' && (o.up ?? Infinity) > a.at)) return lose();
      if (l.owner === a) l.owner = null;
      a.box = a.pull = null; tally('음량과 갈린 손'); return;
    }
    if (a.size > 60) { if (a.pull || far >= SLOP) lose(); return; }                 // 손바닥인지 굵은 손가락인지는 화면이 배운 크기에 달렸다
    if (!a.pull) {
      if (far < SLOP) return;
      if (!tall) { if (a.side) a.box = null; return; }
      const held = l.owner?.over === undefined ? l.owner : null, idle = held && at - held.stir.at;
      if (held && idle < 70) return;
      if (held && (idle < 140 || at - a.stir.at > 50)) return lose();
      const step = was.y - y;
      // 이어받는 걸음에는 앞 손의 떨림이 섞인다. 그때는 다음 걸음부터 센다.
      a.pull = { want: held ? null : seat(box, box.scrollTop + Math.sign(step) * Math.min(Math.abs(step), far - SLOP)), far: 0, trail: [[at, y]], at: performance.now() };
      if (held) { held.pull = null; tally('list 이어받은'); }
      l.owner = a;
      return;
    }
    // 판 아래의 안내가 스스로 사라지면 목록이 길어 보이는 만큼 끝이 당겨진다. 끝에 있던 목록은 새 끝에 선다.
    const p = a.pull; if (p.want !== null) p.want = seat(box, p.want);
    const off = Math.abs(box.scrollTop - (p.want ?? box.scrollTop)); tally('list 걸음');
    if (p.want === null || !steady(a)) p.want = box.scrollTop;
    else if (off > 1.6) { bad('목록이 손가락을 따라오지 않았다:', [box.className, '있어야 할 ' + Math.round(p.want), '있는 ' + Math.round(box.scrollTop), '끝 ' + (box.scrollHeight - box.clientHeight)], hands(performance.now()), trail.slice(-12).join(' · '), lab.moves.slice(-26).join(' · ')); lose(); return; }
    const to = seat(box, p.want + was.y - y);
    p.far += Math.abs(to - p.want); p.want = to; p.at = performance.now(); p.trail.push([at, y]); if (p.trail.length > 6) p.trail.shift();
  }
  /** 놓은 목록. 멈췄다가 놓았으면 그 자리에 서고, 휙 놓았으면 가던 쪽으로 더 흐른다. 화면의 끝에 닿아 느려진 손과, PC가 바빠 띄엄띄엄 전해진 손은 어느 쪽이든 된다. */
  function let_go(a, at) {
    const { box, pull: p } = a, [t0, y0] = p.trail[0], [t1, y1] = p.trail.at(-1), speed = t1 > t0 ? (y0 - y1) / (t1 - t0) : 0, paused = at - t1 > 60, [t, y] = p.trail.at(-2) ?? p.trail[0];
    if (list(box).owner === a) list(box).owner = null;
    if (p.far > 20) tally('list');
    if (p.want === null || !steady(a) || performance.now() - at > 30 || lab.acts.some(o => o !== a && o.finger !== undefined && !o.over && o.box === box)) return;
    const from = p.want, room = Math.abs(seat(box, from + Math.sign(speed) * 1000) - from), brisk = !paused && at - t1 < 25 && t1 - t0 > 15 && Math.abs(speed) > .5 && (y - y1) / speed > (t1 - t) * .4 && p.trail.every(([t, y], i) => !i || t - p.trail[i - 1][0] < 34 && (p.trail[i - 1][1] - y) * speed > 0) && Math.abs(a.path.y - a.y) > 24 && room > 40;
    if (!paused && !brisk) return;
    a.rest = true; const left = performance.now(), then = trail.slice(-8), moved = lab.moves.slice(-16);
    setTimeout(() => {
      if (!a.rest || !box.isConnected || Math.max(jolt, patched, paged) > left || performance.now() - left > 400) return;
      const gone = box.scrollTop - from; tally(paused ? 'list 선' : 'list 미끄러진');
      if (paused ? Math.abs(gone) > 1.6 : gone * Math.sign(speed) < 4) bad(paused ? '멈췄다가 놓은 목록이 움직였다:' : '휙 놓은 목록이 미끄러지지 않았다:', [Math.round(from), Math.round(box.scrollTop), Math.round(speed * 1000) + 'px/s'], hands(performance.now()), then.join(' · '), moved.join(' · '));
    }, 160);
  }
  on('blur', e => { if (e.target === window) stirred = performance.now(); });
  on('resize', () => { stirred = sized = performance.now(); mark('크기', innerWidth, innerHeight); });      // 키가 손가락 밑에서 옮겨 간다
  // 자판과 화면 읽기 프로그램의 누름은 click이나 contextmenu로만 온다.
  on('click', e => { if (e.detail === 0) { act('key', e.target, e); const a = lab.acts.at(-1); if (a.cap && due(a)) answer(a); } });
  // 화면이 창에서 먼저 거둔 click은 여기까지 오지 않는다.
  document.addEventListener('click', e => {
    const b = e.target.closest?.('button'); mark('click', b ? b.className + ' ' + b.textContent.slice(0, 12) : e.target.className);
    // 손을 뗀 뒤 click이 오기 전에 판이 새로 그려졌으면 그 자리에 온 같은 단추가 일한다.
    if (b) for (const a of lab.acts) if (a.press === b || a.press && a.up && !a.press.isConnected && a.press.textContent === b.textContent && far(b, a.x, a.y) < EDGE) a.clicked = true;
    // 이 누름을 낸 손은 그 단추에 닿았던 손 가운데 가장 나중에 뗀 것이다.
    const a = b && e.detail && lab.acts.filter(a => a.kind !== 'key' && a.up !== undefined && (a.button === b || a.cap === b || a.beside?.includes(b))).reduce((m, a) => !m || a.up >= m.up ? a : m, null); if (!a) return;
    if (a.novel?.get(b)) bad('막 나타난 단추가 일했다:', a.novel.get(b), hands(performance.now()), trail.filter(t => parseInt(t) > a.at - 500).join(' · '));
    if (a.echo === '둘째') bad('두 번 두드린 손의 둘째가 일했다:', sense(b), hands(performance.now()), trail.filter(t => parseInt(t) > a.at - 500).join(' · '));
    worked(a, b);
  }, { capture: true, passive: true });

  // ── 듣는가 ──
  /** 손을 떼는 순간에 본다. 이 손은 반드시 일을 시켜야 하는가. 조금이라도 거둘 까닭이 있었으면 아니다. */
  function due(a) {
    const s = lab.now, long = (a.up ?? a.at) - a.at;
    // 손을 뗐다는 소식이 1.4초 넘게 늦으면(PC가 아주 바쁠 때) 화면은 그사이 얹힌 손으로 보고 거둔다. 거뒀다고 알린다.
    if (!a.ready || a.turned || a.echo || a.loose || a.lost || a.page !== page() || a.at <= paged || a.size > 60 || performance.now() - a.at > 1400 || a.at <= stirred + (a.cap ? 0 : 300) || a.at <= sized + 300 || a.kind === 'touch' && s.meta.explore) return false;
    if (a.cap && a.list && (a.tall > 11 || a.at <= scrolled + 130)) return false;       // 작은 창에서 키 자리를 밀거나 멈춘 손
    if (a.cap) {
      const slot = s.deck.slots[a.cell - 1];
      return !a.brink && !a.gone && slot.token === a.slot.token && slot.state === 'ready' && !(slot.hold && long > 480);
    }
    const b = a.press, r = part(b), [x, y] = a.now, reach = EDGE - 3; if (a.brink) return false;
    if (b.closest('.confirming') && a.at < a.swayed + 320) return false;
    // 글자 크기가 바뀌어 누르고 있던 단추가 손 밑에서 옮겨 갔다. 거둬도 된다.
    const spot = b.isConnected && b.getBoundingClientRect(); if (spot && Math.hypot(spot.left - a.spot.left, spot.top - a.spot.top, spot.width - a.spot.width) > 8) return false;
    // 판의 목록은 단추를 누르고 있는 동안 새 내용을 그리지 않는다. 다른 손이 판을 바꾼 때가 아니면 누르던 단추는 그대로 있어야 한다.
    if (a.body) { if (swayed > a.at) return false; if (!b.isConnected) return true; } else if (loose(b, a.at)) return false;
    if (!usable(b) || (a.aside ?? 0) > 44 || x < r.left - reach || x > r.right + reach || y < r.top - reach || y > r.bottom + reach || a.left?.has(b)) return false;
    return !(a.list && a.tall > 11) && !(a.strip && a.aside > 19) && a.at > scrolled + 130;       // 흐르던 것을 멈추려고 댄 손과 민 손은 누름이 아니다
  }
  /** 두 번 누르기를 기다리는 키도 이만큼이면 나간다. */
  function answer(a) {
    lab.due++;
    const b = a.press, seen = b && [b.className, b.textContent.slice(0, 20)].join(' '), was = stirred;
    setTimeout(() => {
      if (a.cap ? a.leads ? visits.some(([at, p]) => p === a.leads && at > a.at) || stirred !== was : a.spent || stirred !== was || lab.now.deck.slots[a.cell - 1].token !== a.slot.token : a.clicked) return;
      bad(a.cap ? '누른 키가 듣지 않았다:' : '누른 단추가 듣지 않았다:', a.cap ? [a.cell + '번 칸', a.slot.actionId].join(' ') : seen, [a.kind, Math.round(a.x) + ',' + Math.round(a.y), Math.round((a.up ?? a.at) - a.at) + 'ms', '굴러간 거리 ' + Math.round(a.roll ?? 0), '바뀐 지 ' + Math.round(a.at - stirred) + 'ms', a.page, page(), a.cap ? [a.cap.dataset.phase, lab.now.route.phase, a.slot.double ? '두 번' : '', a.slot.hold?.kind ?? ''].join(' ') : '', document.querySelector('.toast:not([hidden])')?.textContent ?? '', lab.presses.slice(-2).map(p => p.label + ' ' + p.gesture + ' ' + Math.round(performance.now() - p.at) + 'ms 전')], hands(performance.now()), trail.filter(t => parseInt(t) > a.at - 420).join(' · '));
    }, 450);
  }
  on('contextmenu', e => { if (e.pointerType !== 'touch') act('key', e.target, e); });

  /** 손이 얹혀 있던 시간. 바쁜 PC에서는 사건이 늦게 닿으므로 사건에 적힌 시각으로 잰다. */
  const held = (a, now) => (a.up ?? (a.kind === 'key' ? a.at : now)) - a.at;

  // ── 내보내는 말 ──
  /** 사용자가 시키지 않아도 나가는 말 */
  const QUIET = new Set(['ready', 'drawn', 'feel', 'library.host']);
  const BY_HAND = /^(pointer|mouse|touch|key|click|input|change|contextmenu|blur|focus)/;
  function judge(i) {
    const s = lab.now, cause = window.event?.type ?? 'timer', now = performance.now();
    lab.tally[i.t] = (lab.tally[i.t] ?? 0) + 1; const order = i.t + ' ' + (i.t === 'pin.return' ? s.deck?.hostId : s.route?.target); lab.orders[order] = (lab.orders[order] ?? 0) + 1;
    if (i.t !== 'ready' && lab.preview()) bad('체험 중에 PC로 보냈다:', i);
    if (i.t === 'ready') stirred = now;
    if (QUIET.has(i.t) || i.t === 'notice.close' && cause === 'timer') return;
    if (i.t === 'press') return press(i, cause, now);
    if (i.t !== 'volume' && !BY_HAND.test(cause)) bad('사람이 시키지 않은 말이 나갔다:', cause, i);
    const by = cause === 'click' && click(i, window.event.target.closest?.('button'), now);
    if (i.t.startsWith('edit.') && i.t !== 'edit.begin' && !s.edit.active) bad('편집 중이 아닌데 고쳤다:', i);
    if (i.t === 'mode' && !s.deck.modes.some(m => m.id === i.id && m.open)) bad('지금 없는 모드로 넘겼다:', i);
    if (i.t === 'page' && !(i.page >= 0 && i.page < s.deck.pages)) bad('없는 쪽으로 넘겼다:', i, String(s.deck.pages));
    if (i.t === 'route.pick' && (s.edit.active || s.hosts.length < 2 ||
      !s.hosts.some(h => h.id === i.hostId && h.link === 'up' && h.control))) bad('고를 수 없는데 골랐다:', i);
    if (i.t === 'app.open') {
      if (!known.has(i.ref) || i.hostId !== s.route.target || s.route.phase !== 'controlling') bad('제어 중인 컴퓨터의 앱이 아니다:', i);
      lab.appRequests.push([i.hostId, 'host.open', i.ref]);
    }
    if (i.t === 'app.focus') {
      // 독에 보인 실행 중인 창만 전환한다. 앱 실행과 창 전환은 서로 대신할 수 없다.
      const dock = s.library.dock, app = dock?.apps.find(a => a.ref === i.ref);
      const button = by && window.event.target.closest?.('.app-dock button');
      if (!button || !app || button.title !== app.name || button.disabled || !s.prefs.dock || s.edit.active ||
          s.deck.pending || s.route.phase !== 'controlling' || s.route.target !== i.hostId ||
          by.route.target !== i.hostId || by.route.epoch !== i.epoch || s.route.epoch !== i.epoch ||
          dock.hostId !== i.hostId || s.deck.hostId !== i.hostId) bad('누른 독 아이콘과 전환할 창이 다르다:', i);
      lab.appRequests.push([i.hostId, 'host.focus', i.ref]);
    }
    const a = by || lab.acts.findLast(a => a.button), o = s.audio?.output;
    if (i.t === 'app.add' && !known.has(i.ref)) bad('모르는 앱을 더했다:', i);
    const same = () => a && a.audio.token === s.audio.token && a.route.target === s.route.target && held(a, now) < 1600;
    const seen = () => a ? [a.name, a.kind, Math.round(held(a, now)) + 'ms', a.route.target, a.audio.token, a.audio.output.muted] : '손이 없다';
    if (i.t === 'mute' && !(same() && i.token === s.audio.token && i.on === !o.muted && i.on === !a.audio.output.muted)) bad('본 것과 다르게 소리를 바꿨다:', i, seen(), [s.route.target, s.audio.token, o.muted]);
    if (i.t === 'mic') {
      const was = a?.audio.mics.find(m => m.token === i.token), is = s.audio.mics.find(m => m.token === i.token);
      // 그사이 소리가 나갈 곳이 바뀌어도 마이크는 그대로다. 제 표로 견준다.
      if (!a || a.route.target !== s.route.target || held(a, now) >= 1600 || !was || !is || i.live !== !was.live || i.live !== !is.live || is.hostId !== s.route.target) bad('본 것과 다르게 마이크를 바꿨다:', i, seen(), was, is);
    }
    if (i.t === 'capture' && !(a && a.route.target === s.route.target && held(a, now) < 1600)) bad('다른 컴퓨터를 캡처했다:', seen(), [s.route.target, s.audio.token]);
    const soon = early(a, i.t === 'mic' ? i.token : i.t);
    if (soon) bad('막 뒤집힌 단추를 눌렀다:', i, soon);
    if (i.t === 'volume') {
      const hand = lab.acts.findLast(a => a.button?.matches('.fader,.fader input') || a.kind === 'key');
      if (i.token !== s.audio.token) bad('지나간 소리를 조절했다:', i, s.audio.token);
      if (!hand && !BY_HAND.test(cause)) bad('손대지 않은 음량이 바뀌었다:', cause, i);
      const near = lab.acts.filter(a => a.drag === 'volume' && (a.up ?? Infinity) > now - 120);
      if (cause !== 'input' && near.length && near.every(a => a.tugged)) bad('자리를 미는 손이 음량을 바꿨다:', i, hands(now));
    }
  }
  /** el을 품은, 그 방향으로 넘쳐 흐르는 가장 가까운 상자. 거기서 그쪽으로 민 손가락은 상자를 민 것이다. */
  function flows(el, axis) {
    const [size, view, over] = axis === 'y' ? ['scrollHeight', 'clientHeight', 'overflowY'] : ['scrollWidth', 'clientWidth', 'overflowX'];
    for (let p = el; p; p = p.parentElement) if (p[size] > p[view] + 1 && (/auto|scroll/.test(getComputedStyle(p)[over]) || axis === 'x' && p.matches('input'))) return p;
    return null;
  }
  /** 마지막 손 셋: 무엇으로, 어디에, 무엇을, 얼마 전에 닿아 얼마나 머물렀나 */
  const hands = now => lab.acts.slice(-3).map(a => [a.kind, Math.round(a.x) + ',' + Math.round(a.y), a.cell ? a.cell + '번 칸' : a.name || a.where, ...(a.beside ?? []).map(b => '곁 ' + b.className), Math.round(now - a.at) + 'ms 전', Math.round(held(a, now)) + 'ms', a.lost ? '끊김' : a.left ? '벗어남' : a.used ? '씀' : ''].join(' '));
  /** 단추가 시킨 말. 그 단추에 닿았다가 벗어나지 않고 뗀 손이 있어야 하고, 그사이 단추가 가리키던 곳이 그대로여야 한다. */
  function click(i, button, now) {
    const s = lab.now, mine = lab.acts.filter(a => button && (a.button === button || a.cap === button || a.beside?.includes(button)) && held(a, now) <= 1700);
    const good = a => a.kind !== 'touch' || !a.lost && !(a.cap && a.gone) && !a.left?.has(button) && !(a.list && a.hauled);
    const a = mine.findLast(a => a.used === window.event) ?? mine.findLast(a => !a.used && good(a)) ?? mine.at(-1);
    if (!a) return bad('손대지 않은 단추가 일했다:', i, button?.className ?? '단추 없음', hands(now));
    if (a.used && a.used !== window.event) bad('한 번 누른 단추가 두 번 일했다:', i, a.name, hands(now));
    a.used = window.event;
    if (!good(a)) bad('벗어나거나 거둔 손의 단추가 일했다:', i, a.name, ['위아래 ' + Math.round(a.tall ?? 0), '옆 ' + Math.round(a.aside ?? 0), a.list ? '목록' : ''], hands(now), trail.filter(t => parseInt(t) > a.at - 200).join(' · '), (lab.moves ?? []).slice(-12).join(' · '));
    const seat = v => [v.route.target, v.deck?.hostId].join('/'), scene = v => [seat(v), v.deck?.app?.ref, !!v.deck?.home].join('/');
    if (button.closest('.app-header') || button.matches('.edit-button') ? scene(a) !== scene(s) : button.closest('.viewport') && seat(a) !== seat(s))
      bad('누르는 동안 바뀐 화면의 단추가 일했다:', i, a.name, scene(a), scene(s));
    return a;
  }
  function press(i, cause, now) {
    const s = lab.now, slot = s.deck.slots[i.cell - 1], what = [i.cell + '번 칸', slot.actionId ?? '빈 칸', i.gesture, cause].join(' ');
    if (slot.token !== i.token) bad('지나간 배열의 키를 보냈다:', what);
    if (s.route.phase !== 'controlling' || s.route.target !== s.deck.hostId) bad('제어하고 있지 않은데 보냈다:', what, s.route.phase);
    if (s.deck.blocked || s.deck.pending || s.edit.active || !s.deck.app) bad('잠긴 배열의 키를 보냈다:', what);
    if (slot.state !== 'ready') bad('잠긴 키를 보냈다:', what, slot.state);
    const may = { tap: slot.gesture === 'tap', hold: slot.gesture === 'hold' || slot.hold?.kind === 'secondary', double: !!slot.double, repeat: slot.hold?.kind === 'repeat' };
    if (!may[i.gesture]) bad('없는 손짓을 보냈다:', what);
    // 누른 손을 찾는다. 닿은 순간에도 같은 키였고, 그 이름이 적혀 있었어야 한다.
    // 두 번 누르기를 기다리던 첫 누름은 그사이 다시 짚었다가 벗어난 손보다 늦게 나간다.
    const own = lab.acts.filter(a => a.cell === i.cell && a.slot?.token === i.token && !a.spent && now - a.at < 11000), clean = a => (a.up || a.kind === 'key') && !a.left && !a.gone;
    // 한 키에 겹쳐 닿은 손가락 가운데 먼저 닿은 것이 일한다. 늦게 닿은 것은 처음부터 버려진다.
    const a = i.gesture === 'tap' && (own.findLast(a => a.ready && clean(a)) ?? own.findLast(clean)) || own.at(-1);
    if (!a) return bad('손댄 적 없는 키를 보냈다:', what);
    if (a.slot.state !== 'ready') bad('닿을 때 잠겨 있던 키를 보냈다:', what, a.slot.state);
    else if (a.face !== a.text) bad('적힌 이름과 다른 키를 보냈다:', what, a.face, a.text);
    if (early(a, i.cell)) bad('막 바뀐 키를 보냈다:', what, early(a, i.cell));
    if (a.novel?.get(a.cap)) bad('막 드러난 키를 보냈다:', what, a.novel.get(a.cap), hands(now), trail.filter(t => parseInt(t) > a.at - 500).join(' · '));
    if (a.echo === '둘째') bad('두 번 두드린 손의 둘째가 키를 보냈다:', what, hands(now), trail.filter(t => parseInt(t) > a.at - 500).join(' · '));
    a.fired = (a.fired ?? 0) + 1; worked(a, a.cap);
    if (own.every(a => a.left)) bad('칸을 벗어난 손의 키를 보냈다:', what);
    if (own.every(a => a.gone)) bad('거둔 손의 키를 보냈다:', what);
    // 화면 읽기 프로그램과 마우스는 오래 누르는 대신 4초 안에 두 번 눌러 확정할 수 있다.
    const twice = a.kind === 'mouse' && own.filter(a => now - a.at < 4200).length > 1;
    if (a.kind !== 'key' && i.gesture === 'hold' && !twice && own.every(a => (a.up ?? now) - a.at < 495)) bad('짧게 눌렀는데 길게 누른 것으로 보냈다:', what);
    if (i.gesture !== 'repeat') a.spent = true;
    if (a.run) lab.tally['run ' + a.run] = (lab.tally['run ' + a.run] ?? 0) + 1;
    if (i.gesture === 'double') { const first = own.at(-2); if (!first) bad('한 번 두드린 것을 두 번으로 보냈다:', what); else first.spent = true; }
    const steps = slot.steps?.map(a => a.id);
    lab.presses.push({ ref: i.ref, at: now, host: s.deck.hostId, gesture: i.gesture, label: tx(slot.label), steps, action: i.gesture === 'double' ? slot.double?.action : i.gesture === 'hold' && slot.hold?.kind === 'secondary' ? slot.hold.action : slot.actionId });
  }

  // ── 화면 ──
  /** 지금 만질 수 있는 것들. 가려졌거나 화면 밖인 것은 빠진다. */
  lab.spots = () => {
    const out = [];
    for (const e of document.querySelectorAll('button,select,input,.fader,.app-header,.notice,.step-grip')) {
      if (e.disabled || e.closest('[inert],[hidden],.departure')) continue;
      const r = e.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2;
      if (r.width < 4 || r.height < 4 || x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) continue;
      const top = document.elementFromPoint(x, y);
      if (!top || !(e.contains(top) || e.matches('.app-header,.fader'))) continue;
      const kind = e.matches('.cap') ? 'cap' : e.matches('.step-grip') ? 'grip' : e.matches('.fader') || e.closest('.fader') ? 'fader' : e.matches('.app-header') ? 'header' : e.closest('.scanner') ? 'scan' : e.closest('.sheet') ? 'sheet' : e.closest('.gate') ? 'gate' : e.closest('.rail') ? 'rail' : e.closest('.navigation') ? 'nav' : 'top';
      out.push({ kind, x: r.x, y: r.y, w: r.width, h: r.height, cell: e.matches('.cap') ? +e.dataset.cell : 0, run: e.dataset.run ?? '', steps: e.matches('.sequence'), flows: !e.closest('.sheet') && !!flows(e, 'y'), name: (e.getAttribute('aria-label') || e.textContent || e.className).trim().slice(0, 40), field: e.matches('input:not([type=range])') });
    }
    return out;
  };
  /** 손이 모두 떠난 뒤에도 남아 있는 누름의 흔적 */
  lab.leftovers = () => [...document.querySelectorAll('[data-pressed],[data-touch],.moving,.drop,.dragging,.step-drag,.step-drop,[data-held],.departure')].map(e => (e.className || e.localName) + ' ' + JSON.stringify(e.dataset));
  lab.settled = () => !document.querySelector('[data-phase=settling],.departure,.preparing,.crossing') && document.getAnimations().every(a => a.playState !== 'running' || a.timeline !== document.timeline || a.effect?.getTiming().iterations === Infinity);

  // 줄이 밀려 있는 자리는 지나온 길에 따라 다르다. 견주지 않고, 끝이 옳게 흐려졌는지와 지금 것이 보이는지만 본다.
  let slid = false, modes = '';
  for (const type of ['touchstart', 'wheel', 'focusin'])
    addEventListener(type, e => { if (e.target instanceof Element && e.target.closest('.tabs')) slid = true; }, { capture: true, passive: true });
  lab.strips = () => {
    const out = [];
    for (const e of document.querySelectorAll('.tabs,.app-context')) {
      if (!e.clientWidth) continue;
      const left = e.scrollLeft, right = e.scrollWidth - e.clientWidth - left, box = e.getBoundingClientRect(), now = e.querySelector('.tabs>[aria-current=true],.tabs>[aria-pressed=true]')?.getBoundingClientRect();
      if (e.classList.contains('fade-left') !== left > 1 || e.classList.contains('fade-right') !== right > 1) out.push(`${e.classList[0]} 줄의 끝이 잘못 흐려졌다: 왼쪽 ${left}, 오른쪽 ${right}, ${e.className}`);
      if (now && !slid && (now.left < box.left - 1 || now.right > box.right + 1)) out.push(`지금 모드가 줄 밖에 있다: ${Math.round(now.left - box.left)}, ${Math.round(box.right - now.right)}`);
    }
    return out;
  };
})();
