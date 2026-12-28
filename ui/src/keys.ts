import type { Slot, Result } from '../../contract/deck-ui.ts';
import { agentAt, agentFace, isAgent } from './agents.ts';
import { KeyInput } from './touch.ts';
import { badge, btn, chosen, div, el, glass, legend, named, put, span, tool, validIcon } from './dom.ts';
import { keySymbol, icon } from './icons.ts';
import { tr, tx, why } from './strings.ts';
import { canPin, canUnpin, canUseKeys, hasControl, type Session } from './session.ts';
import { modeStrip } from './modes.ts';
import { flowing, under } from './finger.ts';
import { keyed, seen } from './fresh.ts';
import { carry, DRIFT, REST, seize, STIR, stopping, whenPulled } from './flow.ts';
import { GUARD_DEFAULTS } from './guard.ts';
import { look } from './palm.ts';
import { echoes, pressed, SWIPE } from './tap.ts';
import { countSteps, stepName } from './run.ts';
import { appPicture } from './picture.ts';

function signal() {
  const text = span('signal');
  const frame = span('signal-frame', text, ' ');
  frame.ariaHidden = 'true';
  return { frame, text };
}

// 열두 칸의 순서는 고정한다. 쪽별로 칸 크기가 달라도 누를 때는 내용만 움직인다.
function keycap(cell: number) {
  const result = span('key-result'), light = signal();
  const cap = glass(el('button', 'cap', result, light.frame, span('key-lock', icon('lock'))), 'key');
  cap.dataset.cell = String(cell);
  // 최근 모드만 보관한다. 화면에 보이는 문구만 캐시하고 입력 토큰과 접근성 설명은 매번 갱신한다.
  const faces = new Map<string, HTMLSpanElement>();
  // 그림 주소와 불은 찾기 키에서 뺀다. 사진이 바뀌어도 글자와 누르는 자리는 그대로다.
  return { cap, result, faces, hasPhotos: false, signal: light,
    usage: null as ReturnType<typeof agentFace> | null, face: null as HTMLSpanElement | null, timer: 0, token: '', cls: '', extended: false, state: '', tone: -1, disabled: '', aria: '' };
}

// 같은 장면은 다음 한 장을 다 푼 뒤 한 번에 바꾼다. 컴퓨터나 장면이 바뀌면 먼저 걷는다.
// 뒤늦게 끝난 로드나 실패가 새 사진·다른 컴퓨터를 덮을 수 없다.
const photos = new WeakMap<HTMLSpanElement, { url: string; img: HTMLImageElement | null }>();
function snapshot(face: HTMLSpanElement, url: string) {
  const old = photos.get(face);
  if (old?.url === url) return;
  const entry = { url, img: old?.img ?? null };
  photos.set(face, entry);
  const img = el('img', 'still');
  img.alt = '';
  img.draggable = false;
  img.decoding = 'async';
  img.src = url;
  img.decode().then(() => {
    if (photos.get(face) !== entry) return;
    if (entry.img) entry.img.replaceWith(img);
    else {
      face.prepend(img);
      face.setAttribute('data-view', '');
    }
    entry.img = img;
  }, () => {
    if (photos.get(face) !== entry) return;
    entry.img?.remove();
    entry.img = null;
    face.removeAttribute('data-view');
  });
}

// 편집·잠김·일반 키로 돌아가면 이전 장면의 사진과 아직 풀리지 않은 요청을 모두 버린다.
function clearPhotos(k: ReturnType<typeof keycap>) {
  for (const face of k.faces.values()) {
    photos.get(face)?.img?.remove();
    photos.delete(face);
    face.removeAttribute('data-view');
  }
  k.hasPhotos = false;
}

// 사용자가 붙인 긴 이름을 허용한다. 보통 크기의 두 줄을 넘길 때만 배열 전체에 여백을 더 낸다.
function wide(text: string) {
  if (text.length <= 12) return false;
  return text.length > 20 || text.length + text.replace(/[\x00-\x7f]/g, '').length > 24;
}

function content(k: ReturnType<typeof keycap>, slot: Slot, label: string, detail: string, alternate: string, chord: string, compact: boolean, scene: boolean, owner: string) {
  const id = slot.state === 'empty' ? 'plus' : slot.icon;
  const picture = id !== 'plus' && validIcon(slot.picture) ? slot.picture : '';
  const program = id === 'app' && !!slot.actionId?.startsWith('open:');
  k.extended = wide(label) || chord.length > 14;
  const hash = JSON.stringify([id, label, detail, alternate, chord, picture, program, compact, scene, owner]);
  let face = k.faces.get(hash);
  if (face && face === k.face) return;
  if (k.face) k.face.style.opacity = '0';
  if (!face) {
    const glyph = keySymbol();
    glyph.update(id);
    const art = span('key-art', glyph.node);
    const fallback = () => art.replaceChildren(program ? badge(label, null) : glyph.node);
    if (picture) art.replaceChildren(appPicture('picture', picture, fallback));
    else if (program) fallback();
    // 길게·두 번 표시는 이름과 함께 저장한다. 키 전체의 상속 스타일을 바꾸면 숨겨 둔 아이콘도 다시 계산된다.
    const hint = span('detail', detail);
    if (alternate) hint.dataset.alternate = alternate;
    const words = [span('label', label), ' ', hint];
    face = span('key-face' + (compact ? ' long-reason' : ''), art,
      ...(scene ? [span('caption', ...words)] : words), ' ', span('chord', chord));
    if (k.extended) face.classList.add('extended');
    face.ariaHidden = 'true';
    k.cap.append(face);
    if (k.faces.size === 3) {
      const first = k.faces.keys().next().value!;
      photos.delete(k.faces.get(first)!);
      k.faces.get(first)!.remove();
      k.faces.delete(first);
    }
  } else {
    k.faces.delete(hash);
    face.style.opacity = '';
  }
  k.faces.set(hash, face);
  k.face = face;
}

function refreshAgent(k: ReturnType<typeof keycap>, slot: Slot, ctx: Session) {
  const label = k.usage?.update(agentAt(ctx, slot), ctx.age('agents'));
  if (label) k.cap.ariaLabel = k.aria = label;
}

// 고른 칸과 끌고 있는 칸이라는 표시는 다른 곳에서 붙인다. 칸의 모습이 달라져도 그 표시는 남긴다.
const MARKS = ['selected', 'moving', 'drop'];
function dress(k: ReturnType<typeof keycap>, cls: string) {
  if (k.cls === cls) return;
  k.cls = cls;
  k.cap.className = [cls, ...MARKS.filter(c => k.cap.classList.contains(c))].join(' ');
}

function paintKey(ctx: Session, k: ReturnType<typeof keycap>, slot: Slot, host: string, edit: boolean, shared: boolean) {
  if (k.token !== slot.token) {
    if (k.result.firstChild) k.result.replaceChildren();
    k.token = slot.token;
  }
  if (k.state !== slot.state) k.cap.dataset.state = k.state = slot.state;
  if (k.tone !== slot.tone) k.cap.dataset.tone = String(k.tone = slot.tone);
  const view = !edit && slot.state === 'ready' && slot.view;
  if (!view && k.hasPhotos) clearPhotos(k);
  if ((!slot.lit || edit) && k.signal.frame.dataset.lit) delete k.signal.frame.dataset.lit;
  if (isAgent(slot)) {
    if (!k.usage) {
      if (k.face) k.face.style.opacity = '0';
      k.extended = false;
      k.usage = agentFace();
      k.cap.append(k.face = k.usage.face);
      dress(k, 'cap agent');
      k.cap.ariaDisabled = k.disabled = 'false';
      k.cap.ariaHasPopup = 'dialog';
    }
    refreshAgent(k, slot, ctx);
    return;
  }
  if (k.usage) {
    k.usage.face.remove();
    k.usage = k.face = null;
    k.cap.ariaHasPopup = null;
  }
  const empty = slot.state === 'empty';
  const label = empty ? (edit ? tr('add') : '') : tx(slot.label);
  const locked = !empty && slot.state !== 'ready';
  const secondary = slot.hold?.kind === 'secondary' ? tx(slot.hold.label) : '';
  const hint = slot.gesture === 'hold' ? tr('holdToRun') : secondary || tx(slot.double?.label);
  const problem = slot.steps?.findIndex(a => a.reason) ?? -1;
  const reason = locked && !edit ? problem >= 0 ? stepName(problem) + ' · ' + why(slot.reason) : why(slot.reason) : '';
  const detail = empty || shared ? '' : locked && !edit ? reason || tr(slot.state) : hint;
  const extra = !locked && !edit && slot.gesture !== 'hold' && (secondary || slot.double);
  const alternate = extra ? tr(secondary ? 'hold' : 'double') : '';
  const compact = reason.length > 24 && /[a-z]/i.test(reason) || reason.length > 14 && /[가-힣]/.test(reason);
  const chord = empty ? '' : slot.steps ? countSteps(slot.steps.length) : legend(slot.legend);
  const scene = slot.icon === 'scene' || !!slot.view;
  const lit = !edit && slot.lit;
  // 출력 중단과 송출 기호에만 마이크의 경고색을 함께 쓴다.
  const output = lit === 'on' && !scene && (slot.icon === 'stop' || slot.icon === 'broadcast');
  // 불이 들어온 소거 키의 '켜짐'은 마이크가 열렸다는 뜻으로 읽힐 수 있다.
  const status = !lit ? '' : lit === 'next' ? tr('litNext') : scene ? tr('litCurrent') :
    slot.icon === 'mic-off' || slot.icon === 'sound-off' ? tr('muted') :
    slot.icon === 'webcam-off' ? tr('litHidden') : slot.icon === 'record' ? tr('paused') : tr('litOn');
  if (lit) {
    if (k.signal.frame.dataset.lit !== lit) k.signal.frame.dataset.lit = lit;
    put(k.signal.text, status);
  }
  const cls = 'cap' + (slot.actionId === 'deck.add' ? ' invitation' : slot.icon === 'app' ? ' program' : '') +
    (empty ? ' vacant' : locked ? ' unavailable' : slot.emphasis && !edit && !lit ? ' lead' : '') +
    (slot.steps ? ' sequence' : '') + (scene ? ' scene' : '') + (output ? ' output-on' : !scene && lit === 'on' ? ' powered' : '');
  dress(k, cls);
  const printed = (slot.legend.kind === 'keys' || slot.legend.kind === 'linked') && chord.includes('+') ?
    slot.legend.keys?.join(' ') ?? '' : chord;
  // meaning은 같은 장면에서도 켜짐에 따라 달라질 수 있다. 사진과 이름을 한 번에 넘긴다.
  content(k, slot, label, detail, alternate, printed, compact, scene, scene ? ctx.state.deck.hostId + '\0' + slot.actionId : '');
  if (view) {
    k.hasPhotos = true;
    snapshot(k.face!, view);
  }
  // 화면에 보이는 순서와 같은 말로 시작한다. 부가 동작의 사용법과 대상은 그 뒤에 읽는다.
  const gesture = slot.gesture === 'hold' ? tr('holdToRun') : slot.hold ? tr(slot.hold.kind === 'secondary' ? 'hold' : 'repeat') : '';
  const double = tx(slot.double?.label);
  const aria = [status, label || tr('empty'), detail, chord, host, slot.steps && tr('symbol.sequence'),
    slot.legend.kind === 'linked' && tr('linked'), gesture !== detail && gesture, secondary !== detail && secondary,
    problem >= 0 && tx(slot.steps?.[problem]?.label), slot.double && tr('doubleAction'), double !== detail && double,
    locked && tr(slot.state) !== detail && tr(slot.state), why(slot.reason, true)].filter(Boolean).join(', ');
  if (aria !== k.aria) k.cap.ariaLabel = k.aria = aria;
  const disabled = String(!edit && slot.state !== 'ready');
  if (k.disabled !== disabled) k.cap.ariaDisabled = k.disabled = disabled;
}

export function createKeys(ctx: Session) {
  const spring = getComputedStyle(document.documentElement).getPropertyValue('--spring').trim() || 'ease-out';
  const cells = Array.from({ length: 12 }, (_, i) => keycap(i + 1));
  const grid = div('keys', ...cells.map(k => k.cap));
  const title = el('h1'), commands = div('app-actions'), tabs = div('tabs'), dots = div('pages');
  const app = div('app-id'), identity = div('app-title', title);
  const home = tool('home', '', () => {
    const { deck: d, edit } = ctx.state;
    if (onDeck() && !edit.active && (!d.home || d.home.back)) send({ t: 'home', on: !d.home });
  }, 'home-button');
  const homeMark = span('home-mark', icon('home'));
  homeMark.setAttribute('role', 'img');
  const lock = div('lock-reason', icon('lock'), span());
  lock.setAttribute('role', 'status');
  const context = div('app-context', app, homeMark, home, commands);
  const nav = div('navigation', div('mode-window', tabs), dots);
  const followMode = modeStrip(tabs, context);
  const indicator = glass(span('tab-pill'), 'pill');
  const header = div('app-header', context, nav, lock);
  const gate = glass(div('gate'), 'sheet');
  const area = div('key-area', grid, gate);
  const { send, show, hint } = ctx;
  const commandsByRef = new Map<number, { name: string; cell: number; token: string; sequence: boolean }>();
  function result(ref: number, outcome: Result) {
    const item = commandsByRef.get(ref);
    if (!item || outcome === 'pending') return;
    const k = cells[item.cell - 1]!;
    if (k.token !== item.token) return;
    clearTimeout(k.timer);
    if (outcome === 'sent') { k.result.replaceChildren(); return; }
    k.result.dataset.outcome = outcome;
    k.result.replaceChildren(icon(({ done: 'check', failed: 'warning', cancelled: 'close', unknown: 'clock' })[outcome]));
    k.timer = window.setTimeout(() => k.result.replaceChildren(), outcome === 'done' ? 410 : 1500);
  }
  let lastTabs: string[] = [], lastList = '', ref = 0, timer = 0, lastCommands = '', lastPage = -1, lastCount = -1;
  const input = new KeyInput(grid, {
    fire(cell, token, gesture) {
      const s = ctx.state;
      if (s.edit.active) return;
      const slot = s.deck.slots[cell - 1]!;
      if (isAgent(slot)) { show('agents', cell); return; }
      if (!canUseKeys(s)) return;
      if (slot.actionId === 'deck.add') {
        send({ t: 'feel', kind: 'fire' });
        show('library');
        return;
      }
      const action = gesture === 'double' ? slot.double?.label : gesture === 'hold' && slot.hold?.kind === 'secondary' ? slot.hold.label : slot.label;
      commandsByRef.set(ref + 1, { cell, token, sequence: !!slot.steps, name: [ctx.host(s.deck.hostId)?.name, tx(action)].filter(Boolean).join(' · ') });
      commandsByRef.delete(ref - 256);
      hint('');
      send({ t: 'feel', kind: 'fire' });
      send({ t: 'press', ref: ++ref, cell, token, gesture });
    },
    cancel(cell, reason) {
      if (reason === 'busy' || reason === 'system') return;
      const s = ctx.state;
      const explanation = reason === 'disabled' ? why(s.deck.slots[cell - 1]?.reason, true) || tr('empty')
        : reason === 'short' ? tr('short') : reason === 'settling' || reason === 'pending' ? why({ code: 'settling' })
        : reason === 'palm' || reason === 'crowd' ? tr(reason) : tr('cancelled');
      hint(explanation);
      if (reason === 'short' || reason === 'disabled') send({ t: 'feel', kind: 'deny' });
    },
    confirm() { hint(tr('confirmAgain')); },
    down(cell) { if (!isAgent(ctx.state.deck.slots[cell - 1]!)) send({ t: 'feel', kind: 'down' }); },
  });
  const marks = span('page-marks', span(), span(), span());
  const next = btn('', () => {
    const d = ctx.state.deck;
    if (canNavigate() && d.pages > 1) send({ t: 'page', page: (d.page + 1) % d.pages });
  });
  next.append(marks); dots.append(next);
  let previousMode: string | null | undefined, previousScale = 0;
  let artwork: string | null | undefined;
  function appHead() {
    const d = ctx.state.deck, pinnable = d.pinned ? canUnpin(ctx.state) : canPin(ctx.state);
    const titleText = d.unregistered?.name ?? tx(d.app?.name);
    put(title, titleText);
    if (title.title !== titleText) title.title = titleText;
    if (title.classList.contains('long-name') !== (titleText.length > 12)) title.classList.toggle('long-name', titleText.length > 12);
    const hash = [titleText, d.home?.back, !!d.home, ctx.state.edit.active, d.blocked, d.hostId, d.app?.ref, d.app?.link, d.pinned, d.away?.name, d.away?.canReturn, d.unregistered?.appRef, pinnable, document.documentElement.lang].join('/');
    if (hash !== lastCommands || artwork !== d.app?.icon) {
      lastCommands = hash;
      artwork = d.app?.icon;
      home.hidden = d.home?.back === null || !d.app;
      const showBadge = !!artwork || !d.home || !!d.unregistered;
      homeMark.hidden = !home.hidden || showBadge || !d.app;
      named(homeMark, tr('home'));
      chosen(home, !!d.home?.back);
      named(home, home.title = d.home?.back ? tr('returnHome').replace('{app}', () => d.home!.back!) : tr('openHome'));
      app.replaceChildren();
      if (titleText) {
        const flag = d.blocked ? 'blockHere' : d.away ? 'away' : d.app?.link === 'linked' ? 'connectedApp' : d.app?.link ?? 'keys';
        if (flag === 'connectedApp') identity.replaceChildren(title, span('linked', icon('link'), span('sr', tr(flag))));
        else if (flag === 'keys') identity.replaceChildren(title, span('sr', tr(flag)));
        else identity.replaceChildren(title, span('flag', d.away?.name && flag === 'away' ? tr('inFront') + ' · ' + d.away.name : tr(flag)));
        if (showBadge) app.append(badge(titleText, artwork ?? null));
        app.append(identity);
      }
      commands.replaceChildren();
      if (d.unregistered && d.hostId) commands.append(named(btn(tr('addApp'), () => send({ t: 'app.add', hostId: d.hostId!, ref: d.unregistered!.appRef }), 'plus', 'solid'), tr('addApp')));
      else if (d.app) {
        const pin = () => {
          const now = ctx.state;
          if (now.deck.pinned === d.pinned && now.deck.app?.ref === d.app?.ref && (d.pinned ? canUnpin(now) : canPin(now))) send({ t: 'pin', on: !d.pinned });
        };
        if (pinnable) commands.append(d.away ? btn(tr('unpin'), pin, 'pin') : chosen(tool('pin', tr(d.pinned ? 'unpin' : 'pin'), pin), d.pinned));
        if (d.away?.canReturn) commands.append(named(btn(tr('backApp'), () => send({ t: 'pin.return' }), 'back', 'solid'), tr('backApp')));
        else if (d.away) commands.append(span('flag', why({ code: 'away', params: { app: titleText } })));
      }
    }
    const linked = d.modes.some(m => !m.open);
    if (!linked && d.modes.length) {
      if (!tabs.dataset.glass) glass(tabs, 'well');
    } else if (tabs.dataset.glass) delete tabs.dataset.glass;
    tabs.classList.toggle('segments', !linked && !!d.modes.length);
    if (tabs.classList.contains('readings') !== linked) tabs.classList.toggle('readings', linked);
    const signs = d.modes.map(m => [m.id, m.open, tx(m.label)].join('/')), list = d.modes.map(m => m.id).join('/');
    // 바뀐 탭만 갈아 끼운다. 모두 다시 만들면 방금 누른 탭이 초점을 잃는다.
    d.modes.forEach((m, i) => {
      const old = tabs.children[i];
      if (old && lastTabs[i] === signs[i]) return;
      const made = m.open ? btn(tx(m.label), () => { if (canNavigate()) send({ t: 'mode', id: m.id }); }) : span('mode-name', tx(m.label));
      if (old) old.replaceWith(made); else tabs.append(made);
    });
    while (tabs.children.length > d.modes.length) tabs.lastElementChild!.remove();
    const changed = signs.length !== lastTabs.length || signs.some((sign, i) => lastTabs[i] !== sign);
    const scale = ctx.state.prefs.textScale;
    if (previousMode !== d.modeId || changed || previousScale !== scale)
      followMode(list !== lastList, !changed && previousScale === scale);
    previousScale = scale;
    lastTabs = signs;
    lastList = list;
    previousMode = d.modeId;
    const seat = [d.hostId, d.app?.ref, !!d.home].join('/');
    d.modes.forEach((m, i) => {
      const b = tabs.children[i] as HTMLElement;
      const current = String(d.modeId === m.id);
      keyed(b, seat, m.id);       // 지금 모드는 머리띠의 표에만 든다(deck.ts). 어느 모드에 있든 탭이 하는 일은 같다
      if (m.open) {
        if (b.ariaPressed !== current) b.ariaPressed = current;
        if (linked) {
          if (!b.dataset.glass) glass(b,'chip');
          if (indicator.parentElement === b) indicator.remove();
        } else {
          if (b.dataset.glass) delete b.dataset.glass;
          if (current === 'true' && indicator.parentElement !== b) b.prepend(indicator);
        }
      } else if (b.ariaCurrent !== current) b.ariaCurrent = current;
    });
    if (!d.modes.some(m => m.id === d.modeId && m.open)) indicator.remove();
    const count = d.app && d.pages > 1 ? d.pages : 0;
    if (lastCount !== count || lastPage !== d.page || dots.lang !== document.documentElement.lang) {
      if (dots.lang !== document.documentElement.lang) dots.lang = document.documentElement.lang;
      // 한 앱 안에서 쪽 수가 달라져도 모드 이름과 키의 위치는 그대로 둔다.
      if (next.hidden !== !count) next.hidden = !count;
      if (count) {
        named(next, tr('page') + ' ' + (d.page + 1) + ' / ' + count + ', ' + tr('nextPage'));
        for (let i = 0; i < 3; i++) {
          const dot = marks.children[i] as HTMLElement;
          if (dot.hidden !== (i >= count)) dot.hidden = i >= count;
          dot.classList.toggle('current', i === d.page);
        }
      }
      lastCount = count;
      lastPage = d.page;
    }
  }
  function onDeck() {
    const s = ctx.state;
    return !s.deck.blocked && (s.edit.active || hasControl(s) && s.deck.hostId === s.route.target);
  }
  /** 고정한 앱이 앞에 없으면 넘겨 볼 까닭이 없다. 그 자리는 푸는 단추와 돌아가는 단추가 쓴다. */
  const canNavigate = () => onDeck() && !ctx.state.deck.away;
  function enable(blocked: boolean) {
    const s = ctx.state, covered = s.deck.blocked || s.route.phase === 'waiting';
    const inactive = blocked || covered;
    input.setEnabled(canUseKeys(s) && !s.edit.active && !inactive);
    const paused = !s.edit.active && !canUseKeys(s);
    const local = paused && s.deck.slots.some(isAgent);
    const gridLocked = inactive || (paused && !local), headLocked = inactive || !onDeck();
    if (local || grid.classList.contains('local')) {
      grid.classList.toggle('local', local);
      for (const [i, k] of cells.entries()) k.cap.inert = local && !isAgent(s.deck.slots[i]!);
    }
    if (grid.inert !== gridLocked) grid.inert = gridLocked;
    if (header.inert !== headLocked) header.inert = headLocked;
    grid.classList.toggle('paused', paused);
    const homeLocked = headLocked || s.edit.active || !hasControl(s);
    if (home.disabled !== homeLocked) home.disabled = homeLocked;
    const pinLocked = headLocked || !hasControl(s) || s.deck.hostId !== s.route.target;
    if (commands.inert !== pinLocked) commands.inert = pinLocked;
    if (covered !== area.classList.contains('covered')) area.classList.toggle('covered', covered);
    if (headLocked) swipe = null;
    if (gridLocked && start) clear();
  }
  let lastLayout: { mode: string | null; page: number; app?: string } | undefined;
  function layout() {
    const s = ctx.state, d = s.deck;
    if (start && (!s.edit.active || d.slots[start.cell - 1]?.token !== start.token)) clear();
    input.layout(d);
    appHead();
    const host = ctx.host(d.hostId)?.name ?? '';
    const locked = d.slots.filter(k => k.state !== 'empty' && k.state !== 'ready');
    const first = locked[0];
    const partial = d.slots.some(k => k.state === 'ready');
    const shared = !s.edit.active && !d.away && !!d.app && !!first?.reason && (!partial || locked.length >= 3) &&
      locked.every(k => k.reason?.code === first.reason!.code && why(k.reason) === why(first.reason));
    lock.classList.toggle('partial', shared && partial);
    grid.classList.toggle('all-locked', shared && !partial);
    if (lock.hidden === shared) lock.hidden = !shared;
    put(lock.lastElementChild!, shared ? why(first!.reason) : '');
    const still = shared && !partial || !d.app || !!d.away;
    if (nav.hidden !== still) nav.hidden = still;
    grid.classList.toggle('unknown-app', !d.app);
    const old = lastLayout, app = d.app?.ref;
    const step = old && old.app === app && d.cause === 'asked' ?
      old.mode === d.modeId ? d.page - old.page : d.modes.findIndex(m => m.id === d.modeId) - d.modes.findIndex(m => m.id === old.mode) : 0;
    const wave = old && old.app !== app && d.cause === 'followed';
    const motion = (wave || step) && s.prefs.motion !== 'reduced' && !matchMedia('(prefers-reduced-motion: reduce)').matches;
    for (let i = 0; i < cells.length; i++) {
      const key = cells[i]!;
      paintKey(ctx, key, d.slots[i]!, host, s.edit.active, shared && d.slots[i]!.state !== 'ready' || !!d.away || d.blocked);
      if (motion && wave) {
        key.face!.animate([{ scale: '.94' }, { scale: '1' }],
          { duration: 200, delay: (i % 4 + Math.floor(i / 4)) * 15, easing: spring, fill: 'backwards' });
      } else if (motion && step) {
        key.face!.animate([{ translate: 'calc(' + Math.sign(step) + ' * var(--shift))' }, { translate: 'none' }], { duration: 220, easing: spring });
      }
    }
    grid.classList.toggle('roomy', cells.some(k => k.extended));
    lastLayout = { mode: d.modeId, page: d.page, app };
    if (d.pending && !grid.classList.contains('preparing')) {
      grid.classList.add('preparing');
      timer = window.setTimeout(() => grid.classList.add('pending'), 101);
    } else if (!d.pending && grid.classList.contains('preparing')) {
      clearTimeout(timer);
      grid.classList.remove('preparing', 'pending');
    }
  }
  const measure = () => { input.measure(); if (start && lifted(start)) trail(start); };
  new ResizeObserver(measure).observe(grid);
  document.addEventListener('scroll', measure, { capture: true, passive: true });
  // 넘기는 동안 켜진 모양이나 장면 그림만 달라졌으면 보던 배열 그대로다.
  const place = () => { const d = ctx.state.deck; return [d.hostId, d.app?.ref, !!d.home, d.modeId, d.page].join(' '); };
  /** 머리띠에 닿은 손가락. 마지막으로 움직인 자리(last)와 때(moved)를 적는다. */
  let swipe: { id: number; x: number; last: number; moved: number; place: string } | null = null;
  // 머리띠의 빈 자리에 닿은 굵은 손가락은 옆 단추의 사건으로 온다. 문서에서 듣고 가운데가 머리띠인지 본다.
  document.addEventListener('pointerdown', e => {
    const at = under(e), item = at?.closest('button');
    if (!header.contains(at) || e.button !== 0 || look(e) === 'palm' || !canNavigate() || at!.closest('.fade-left,.fade-right')) return;
    if (item && !nav.contains(item)) return;
    // 머리띠에 얹힌 손이 있어도 나중에 닿은 손가락으로 넘긴다. 넘기고 있는 손의 것은 빼앗지 않는다.
    if (swipe && e.timeStamp - swipe.moved <= REST) return;
    swipe = { id: e.pointerId, x: e.clientX, last: e.clientX, moved: -Infinity, place: place() };
    if (!item) header.setPointerCapture(e.pointerId);
  });
  // 모드 탭을 옆으로 민 손가락은 쪽을 넘기지 않는다. 칸 자리를 위아래로 민 손가락은 칸을 집거나 고르지 않는다.
  whenPulled(id => { if (swipe?.id === id) swipe = null; if (start?.id === id) clear(); });
  header.addEventListener('pointermove', e => {
    if (swipe?.id !== e.pointerId) return;
    if (Math.abs(swipe.last - e.clientX) >= STIR) { swipe.last = e.clientX; swipe.moved = e.timeStamp; }
    // 손끝이 구르는 정도로는 단추의 누름을 빼앗지 않는다. tap.ts도 같은 거리에서 누름을 버린다.
    if (Math.abs(swipe.x - e.clientX) >= SWIPE) header.setPointerCapture(e.pointerId);
  });
  header.addEventListener('pointerup', e => {
    if (swipe?.id !== e.pointerId) return;
    const { x, place: from } = swipe, d = ctx.state.deck;
    swipe = null;
    if (from !== place() || Math.abs(x - e.clientX) < SWIPE || !canNavigate() || look(e) === 'palm') return;
    const next = d.page + Math.sign(x - e.clientX);
    if (next >= 0 && next < d.pages) send({ t: 'page', page: next });
  });
  header.onpointercancel = header.onlostpointercapture = e => { if (e.target === header && swipe?.id === e.pointerId) swipe = null; };
  /** 고치는 칸에 닿은 손가락. held면 칸을 집을 수 있다. ride는 집은 뒤에 칸 자리가 흐르는 것을 맡고, top은 닿은 때 칸 자리의 위다. */
  interface Hand { id: number; type: string; cell: number; x: number; y: number; at: number; token: string; home: DOMRect; spot: { clientX: number; clientY: number };
    box: Element | undefined; top: number; held: boolean; timer: number; ride: ReturnType<typeof carry> | null; away: boolean }
  let start: Hand | null = null;
  const lifted = (d: Hand) => cells[d.cell - 1]!.cap.classList.contains('moving');
  /** 닿은 뒤로 칸 자리가 위로 올라간 거리. 흐른 만큼에, 머리띠의 줄 수가 달라져 밀린 만큼을 더한 것이다. */
  const gone = (d: Hand) => d.top - grid.getBoundingClientRect().top;
  /** 좁은 화면에서는 칸 자리가 흐른다. 위아래로 민 손은 칸 자리를 민다. 이만큼(ms) 누르고 있거나 옆으로 끌면 칸이 집힌다. */
  const LIFT = 300;
  const cellOf = (el: Element | null) => Number(el?.closest<HTMLElement>('[data-cell]')?.dataset.cell);
  /** 손가락이 놓을 칸. 집은 칸은 손가락에 붙어 있으므로 그 빈자리는 따로 본다. 머리띠에 가린 데는 칸 자리가 아니다. */
  const cellAt = (d: Hand) => {
    const { clientX: x, clientY } = d.spot, hit = under(d.spot), y = clientY + gone(d), h = d.home;
    return cellOf(hit) || (grid.contains(hit) && x >= h.left && x < h.right && y >= h.top && y < h.bottom ? d.cell : 0);
  };
  const clear = () => {
    if (start) {
      const cap = cells[start.cell - 1]!.cap;
      clearTimeout(start.timer); start.ride?.end();
      cap.classList.remove('moving');
      cap.style.removeProperty('--dx'); cap.style.removeProperty('--dy');
    }
    grid.querySelector('.drop')?.classList.remove('drop');
    start = null;
  };
  /** 집은 칸을 손가락 밑에 두고, 놓으면 바뀔 칸을 보인다. */
  const trail = (d: Hand) => {
    const { cap } = cells[d.cell - 1]!, b = cellAt(d), next = b && b !== d.cell ? cells[b - 1]!.cap : null, old = grid.querySelector('.drop');
    const dx = d.spot.clientX - d.x, dy = d.spot.clientY - d.y;
    cap.classList.add('moving');
    cap.style.setProperty('--dx', dx + 'px');
    cap.style.setProperty('--dy', dy + gone(d) + 'px');
    d.away ||= !!next || Math.hypot(dx, dy) >= SWIPE;
    if (old !== next) { old?.classList.remove('drop'); next?.classList.add('drop'); }
  };
  /** 닿은 뒤로 다른 손이 칸 자리를 밀었으면 손가락 밑에는 이제 다른 칸이 있다. */
  const flowedAway = (d: Hand) => Math.abs(gone(d)) >= DRIFT;
  const pick = (d: Hand) => {
    if (flowedAway(d)) { clear(); return; }
    clearTimeout(d.timer);
    d.held = true;
    if (d.type !== 'mouse') send({ t: 'feel', kind: 'down' });
    if (d.box) { seize(d.id); d.ride = carry(d.box, grid, d.spot.clientY, () => trail(d)); }
    trail(d);
  };
  grid.addEventListener('pointerdown', e => {
    if (!ctx.state.edit.active || e.button !== 0 || look(e) === 'palm') return;
    // 같은 종류의 첫 손가락이 닿았으면 앞의 손은 떼었다는 소식을 놓친 것이다. 끌고 있는 칸이 있으면 다른 손은 받지 않는다.
    if (start && e.isPrimary && e.pointerType === start.type) clear();
    if (start && lifted(start)) return;
    const cell = cellOf(under(e)), type = e.pointerType, box = flowing(grid).find(b => b.axis === 'y')?.el;
    if (!cell || !seen(cells[cell - 1]!.cap, e.timeStamp) || type !== 'mouse' && (stopping(grid, e.timeStamp) || echoes(e.pointerId))) return;
    // 얹혀만 있던 손은 다른 칸을 제대로 짚은 손에게만 물러난다. 틈을 스친 손끝이 집으려던 칸을 놓치게 하지 않는다.
    clear();
    grid.setPointerCapture(e.pointerId);
    const d: Hand = start = { id: e.pointerId, type, cell, home: cells[cell - 1]!.cap.getBoundingClientRect(), x: e.clientX, y: e.clientY, at: e.timeStamp, token: ctx.state.deck.slots[cell - 1]!.token,
      spot: e, box, top: grid.getBoundingClientRect().top, held: !box || type === 'mouse', timer: 0, ride: null, away: false };
    if (!d.held) d.timer = window.setTimeout(() => pick(d), LIFT);
  });
  grid.addEventListener('pointermove', e => {
    if (start?.id !== e.pointerId) return;
    if (look(e) === 'palm') { clear(); return; }
    const d = start, dx = Math.abs(e.clientX - d.x), dy = Math.abs(e.clientY - d.y);
    d.spot = e;
    if (lifted(d)) trail(d);
    else if (Math.hypot(dx, dy) > 10 && (d.held || dx > dy)) pick(d);
    d.ride?.to(e.clientY);
  });
  grid.addEventListener('pointerup', e => {
    if (start?.id !== e.pointerId) return;
    start.spot = e;
    const { cell, token, away, at, x, y, type } = start, b = cellAt(start), brief = e.timeStamp - at < GUARD_DEFAULTS.palmMs && look(e) !== 'palm';
    const { cap } = cells[cell - 1]!, moved = lifted(start), slid = !moved && flowedAway(start);
    clear();
    if (!b || !ctx.state.edit.active || ctx.state.deck.slots[cell - 1]?.token !== token) return;
    if (cell !== b) { if (moved) send({ t: 'edit.swap', a: cell, b }); }
    // 다른 칸까지 갔거나 멀리 끌었다가 제자리로 돌아온 칸은 도로 놓은 것이다. 오래 얹혀 있던 손도 누른 것이 아니다.
    else if (!away && brief && !slid) {
      if (type !== 'mouse') pressed(cap, { x, y }, e.timeStamp);
      show('edit', cell);
    }
  });
  grid.onpointercancel = grid.onlostpointercapture = e => { if (start?.id === e.pointerId) clear(); };
  window.addEventListener('blur', clear);
  grid.addEventListener('click', e => {
    const cell = Number((e.target as Element).closest<HTMLElement>('[data-cell]')?.dataset.cell);
    if (!cell || grid.inert) return;
    if (ctx.state.edit.active && e.detail === 0) show('edit', cell);
    // 컴퓨터 입력이 멈춘 동안에는 계정 정보만 일반 단추로 남긴다.
    else if (grid.classList.contains('local') && isAgent(ctx.state.deck.slots[cell - 1]!)) show('agents', cell);
  });
  function tickAgents() {
    cells.forEach((k, i) => { if (k.usage) refreshAgent(k, ctx.state.deck.slots[i]!, ctx); });
  }
  return { area, grid, header, gate, layout, tickAgents, appHead, enable, measure, setExplored: (on: boolean) => input.setExplored(on),
    keyLabel: (cell: number) => cells[cell - 1]!.aria,
    lastRef: () => ref, result, command: (id: number) => commandsByRef.get(id), reset: () => commandsByRef.clear() };
}
