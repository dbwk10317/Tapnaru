import './base.css';
import './deck.css';
import './surface.css';
import './agents.css';
import './fit.css';
import './dashboard.css';
import './shapes.css';
import './sequence.css';
import './incoming.css';
import './drawer.css';
import './dock.css';
import { createDock } from './dock.ts';
import { createDrawer } from './drawer.ts';
import { startGlass } from './glass/index.ts';
import { installGrid } from './grid.ts';
import './setup.css';
import type { DeckBridge, DeckState, EngineMessage, StatePatch } from '../../contract/deck-ui.ts';
import { connectDeck } from './bridge.ts';
import { Simulator } from './sim/deck.ts';
import { catalog, controls } from './sim/controls.ts';
import { btn, div, el, field, glass, named, put, span, tool } from './dom.ts';
import { feedback, fitMessage, messageLines, silent } from './feedback.ts';
import { darkMode, surface } from './presentation.ts';
import { setPalette } from './palette.ts';
import { aim, followFingers, touching, trigger } from './finger.ts';
import { cycleFocus, focusFirst, keepFieldVisible, reachable, refreshBody } from './focus.ts';
import { localize, tr, tx, why } from './strings.ts';
import { agentBar, agentsView } from './agents.ts';
import { createKeys } from './keys.ts';
import { createDashboard } from './dashboard.ts';
import { routeIndicator, gateView, lockedHost, spoken } from './route.ts';
import { createRail } from './rail.ts';
import { createRun } from './run.ts';
import { scanView, setupView } from './setup.ts';
import { aboutView, historyView, libraryView, monitorView, tickMonitor, outputView, settingsView } from './panels.ts';
import { editView, recordingView, versionsView } from './editor.ts';
import { importPreview } from './incoming.ts';
import { canOpenOutput, hasControl, type Session, type Sheet } from './session.ts';
import { flowByHand } from './flow.ts';
import { changing, fresh, keyed, watchClicks } from './fresh.ts';
import { watchContacts } from './palm.ts';
import { steadyTaps } from './tap.ts';

let demo: Simulator | undefined;
const native = connectDeck(() => demo = new Simulator());
let bridge: DeckBridge = native;
const received: Record<string, number> = {};
const state = {} as DeckState;
const ctx: Session = { state, demo, tryApp, send: i => bridge.post(i), host: id => state.hosts.find(h => h.id === id), age: k => performance.now() - (received[k] ?? performance.now()), show, hint };
const { send } = ctx;
const root = el('main', 'deck'), target = div('target-holder'), tools = div('tools');
installGrid(root);
const top = el('header', 'top', target, tools);
watchContacts();
watchClicks();
flowByHand();
const keys = createKeys(ctx), rail = createRail(ctx, keys.area);
// 화면 너비와 높이를 기준으로 배치한다. 큰 글씨를 쓰는 태블릿도 앱별 배열을 유지한다.
const wideKeys = matchMedia('(orientation: landscape) and (min-width: 960px) and (min-height: 580px)');
function arrange() {
  const { deck: d, prefs: p } = state;
  const shape = wideKeys.matches && p.keyLayout !== 'grid' && !state.edit.active &&
    !d.home && !d.blocked && !d.away && !d.slots.some(s => s.actionId?.startsWith('agent:')) &&
    (d.shape !== 'player' || hasControl(state) && d.hostId === state.route.target) ? d.shape : undefined;
  // 발표·선별에서는 빈 네 칸을 빼고 넓힌다. 편집한 키는 하나라도 있으면 모두 복귀한다.
  keys.area.classList.toggle('eight', shape === 'focus' && d.slots.slice(8).every(k => k.state === 'empty'));
  if (keys.area.dataset.shape === shape) return;
  if (shape) keys.area.dataset.shape = shape;
  else delete keys.area.dataset.shape;
  rail.placePlayer(shape === 'player');
}
wideKeys.addEventListener('change', () => {
  if (!initialized) return;
  arrange(); rail.paintContext(); keys.measure();
});
const dashboard = createDashboard(ctx), dock = createDock(ctx);
top.insertBefore(keys.header, tools);
top.insertBefore(dashboard.header, tools);
const stage = div('stage', keys.area);
const usage = agentBar(ctx);
const main = div('viewport', usage.button, stage, dashboard.panel);
// 작은 창에서 머리띠의 줄 수가 달라지면 칸의 크기는 그대로인 채 키 자리가 통째로 오르내린다.
new ResizeObserver(keys.measure).observe(main);
const live = div('sr'), alerts = feedback();
live.setAttribute('aria-live', 'polite'); live.setAttribute('aria-atomic', 'true');
const footer = el('footer', 'bottom'), sheetNotice = div('sheet-notice'), notice = div('notice');
top.append(notice, alerts.toast);
fitMessage(top, notice, alerts.toast);
const sheet = glass(el('section', 'sheet'), 'sheet'), sheetBody = div('sheet-body'), sheetHead = div('sheet-header');
sheet.id = 'deck-panel';
sheet.setAttribute('role', 'dialog'); sheet.setAttribute('aria-modal', 'true');
sheet.hidden = true;
sheet.tabIndex = -1;
sheet.append(sheetHead, sheetBody, sheetNotice);
keepFieldVisible(sheetBody);
const reader = () => !!state.meta?.explore;
followFingers(reader);
const dropPresses = steadyTaps(reader);
const drawer = createDrawer(rail.rail, active => {
  dropPresses();
  main.inert = top.inert = footer.inert = dock.bar.inert = active;
  keys.enable(active);
  // 여는 동안의 입력은 rail.inert가 막는다. 사용자가 직접 돌아온 도구에 추가 지연을 주지 않는다.
  (active ? drawer.messages : top).append(notice, alerts.toast);
}, closing => {
  dropPresses(); rail.cancel();
  // 닫기 시작부터 뒤에 있던 곳만 보호한다. 새로 연 세부 창은 바로 누를 수 있다.
  if (closing) { fresh(top); fresh(main); fresh(footer); fresh(dock.bar); }
}, reduced, reader);
function syncDrawer() {
  const s = state;
  drawer.sync(!page && !s.edit.active && !!s.hosts.length && !lockedHost(s) && s.run?.state !== 'running' &&
    !s.incoming && s.setup.pairing.step === 'idle' && s.route.phase !== 'unpaired');
}
const run = createRun(ctx, keys.grid, top, keys.keyLabel, button => dropPresses(b => b === button));
root.append(top, main, dock.bar, footer, sheet, live, alerts.live, run.live, drawer.edge, drawer.layer);
document.body.append(root);
const glassLayer = startGlass(() => send({ t: 'drawn' }));
void document.fonts.ready.then(glassLayer.refresh);
let page: Sheet = '', cell = 1, focus: HTMLElement | null = null, noticeTimer = 0;
let scan: ReturnType<typeof scanView> | undefined;
let updateSetup: ReturnType<typeof setupView> | undefined;
let bridgeStart = 0, activeRef = 0, resultText = '', initialized = false;
let priorRoute = '', heading: string | null = null, priorEdit = false, priorFooter = '', priorTools = '';
function hint(text: string) { alerts.hint(text); }
function tryApp(app: string) {
  if (page !== 'catalog' || state.edit.active || state.incoming) return;
  if (ctx.demo) { show(''); ctx.demo.tryApp(app); }
  else trial(true, app);
}
function trial(on: boolean, app?: string) {
  // 체험 중 실제 엔진의 패치를 축적하거나 재생하지 않는다. 복귀할 때 전체 상태부터 읽는다.
  show('');
  keys.enable(true);
  root.inert = true;
  rail.cancel();
  clearTimeout(noticeTimer);
  alerts.reset(); keys.reset(); bridgeStart = keys.lastRef(); resultText = '';
  if (on) native.onmessage = () => { };
  else ctx.demo?.dispose();
  ctx.demo = on ? new Simulator(app ? { app, prefs: state.prefs } : undefined) : undefined;
  bridge = ctx.demo ?? native;
  initialized = false;
  bridge.onmessage = receive;
  send({ t: 'ready' });
}
let nextReading = 0, editor: ReturnType<typeof editView> | undefined;
const preview = importPreview(ctx);
function agentPanel() {
  const { list, next } = agentsView(ctx);
  nextReading = next;
  return list;
}
// 앱 목록과 아이콘이 도착해도 검색 칸과 조합 중인 한글은 그대로 둔다.
const findApp = field('', '', 128);
findApp.type = 'search';
findApp.oninput = () => {
  if (page !== 'library' && page !== 'catalog') return;
  sheetBody.scrollTop = 0;
  refreshBody(sheetBody, sheets[page](ctx), false);
};
const sheets: Record<Exclude<Sheet, '' | 'setup'>, (ctx: Session) => HTMLElement> = {
  agents: agentPanel, catalog: ctx => catalog(ctx, findApp.value), library: ctx => libraryView(ctx, findApp.value), settings: settingsView, about: aboutView, incoming: preview.view,
  history: historyView, monitor: monitorView, output: outputView,
  edit: ctx => (editor = editView(ctx, cell)).body, versions: versionsView, recording: recordingView, tools: controls,
};

let shownNotice = '';
function noticeBar() {
  const n = state.notice, bar = page ? sheetNotice : notice, sign = n ? JSON.stringify([!!page, state.prefs.lang, n]) : '';
  // 다른 소식이 와도 누르고 있는 단추는 그대로 둔다.
  if (sign === shownNotice) return;
  shownNotice = sign;
  notice.replaceChildren();
  sheetNotice.replaceChildren();
  if (!n) return;
  keyed(bar, n.id).dataset.tone = n.tone;
  bar.append(messageLines(tx(n.text)));
  if (n.action) bar.append(btn(tx(n.action.label), () => send({ t: 'notice.action', id: n.action!.id }), 'undo', 'solid'));
  bar.append(tool('close', tr('close'), () => send({ t: 'notice.close', id: n.id })));
}

// 보관함에서 다른 컴퓨터를 보고 나와도 고정 여부는 제어 대상의 등록 목록으로 판단한다.
function followLibrary() {
  const hostId = state.route.target;
  if (hostId && state.library.hostId !== hostId) send({ t: 'library.host', hostId });
}

function reduced() {
  return state.prefs?.motion === 'reduced' || matchMedia('(prefers-reduced-motion: reduce)').matches;
}
const spring = getComputedStyle(document.documentElement).getPropertyValue('--spring').trim() || 'ease-out';
let sheetOrigin = '50% 0%';
let opening: Animation | undefined, contents: Animation | undefined, returning: Animation | undefined;
const modalSheet = (name: Sheet) => name === 'setup' || name === 'catalog' || name === 'recording' || name === 'edit' || name === 'incoming';
function show(next: Sheet, which?: number) {
  const left = page;
  if (left === 'incoming' && state.incoming && next !== left) {
    send({ t: 'import.cancel' });
    return;
  }
  turn(next, which);
  if (left === 'library' && page !== left) followLibrary();
}
let returnToDrawer = false;
function turn(next: Sheet, which?: number) {
  const from = trigger();
  const drawerSeat = drawer.active ? from?.getBoundingClientRect() : null;
  if (drawer.active || next && next !== page) {
    returnToDrawer = drawer.active && (next === 'output' || next === 'monitor');
    drawer.reset();
  }
  // 판을 넘길 때 유리와 닫기 단추는 남긴다. 돌아갈 초점은 마지막에 누른 도구다.
  const moved = page !== next;
  const turning = moved && page && next && !modalSheet(page) && !modalSheet(next);
  const departingNow = moved && !next && page !== 'setup' && !lockedHost(state) && !reduced();
  // 열리자마자 닫아도 첫 프레임에 글자가 갑자기 진해지지 않는다.
  const opacity = departingNow && opening?.playState === 'running' ? Number(getComputedStyle(sheet).opacity)
    : departingNow && contents?.playState === 'running' ? Number(getComputedStyle(sheetBody).opacity) : 1;
  if (moved) {
    root.querySelector('.departure')?.remove();
    opening?.cancel();
    returning?.cancel();
    contents?.cancel();
  }
  if (moved && next && !sheet.contains(from) && from?.isConnected !== false) focus = from;
  if (which) cell = which;
  if (next === 'agents' && which) focus = root.querySelector('[data-cell="' + which + '"]');
  if (departingNow) {
    // 논리 상태와 초점은 즉시 돌려주고, 닫히던 판만 입력 없이 잠깐 더 그린다.
    const scroll = sheetBody.scrollTop;
    const departing = div('departure', sheetHead.cloneNode(true), div('sheet-body', ...sheetBody.children));
    departing.inert = true;
    departing.dataset.page = page;
    departing.classList.toggle('near', sheet.classList.contains('near'));
    departing.classList.toggle('narrow', sheet.classList.contains('narrow'));
    root.append(departing);
    departing.lastElementChild!.scrollTop = scroll;
    departing.style.transformOrigin = sheetOrigin;
    const fade = 100;
    const motion = departing.animate([{ opacity }, { opacity: 0, transform: 'scale(.955)' }],
      { duration: fade, easing: 'ease-out', fill: 'forwards' });
    motion.onfinish = motion.oncancel = () => departing.remove();
    // 입력은 바로 돌아오지만 키의 그림은 닫히는 판의 글과 겹치지 않게 뒤이어 떠오른다.
    if (page !== 'edit') returning = keys.area.animate([{ opacity: 0 }, { opacity: 1 }],
      { delay: fade, duration: 120, fill: 'backwards', easing: 'ease-out' });
  }
  const keepSearch = page === 'library' && next === 'catalog';
  page = next;
  if (moved) {
    findApp.remove();
    if (!keepSearch) findApp.value = '';
    editor = undefined;
    if (page !== 'incoming') preview.reset();
    root.classList.toggle('setting-up', page === 'setup');
    if (page === 'setup') delete sheet.dataset.glass;
    else if (!sheet.dataset.glass) glass(sheet, 'sheet');
    if (updateSetup) {
      updateSetup = undefined;
      put(live, spoken(target) || '');
    }
    if (state.notice) bottom();
  }
  sheet.hidden = !page;
  const modal = modalSheet(page);
  sheet.setAttribute('aria-modal', String(modal));
  root.classList.toggle('open', !!page);
  sheet.classList.toggle('near', page === 'edit' && cell % 4 === 0);
  sheet.classList.toggle('narrow', page === 'edit' && cell % 4 === 3);
  if (moved) {
    root.querySelector('.cap.selected')?.classList.remove('selected');
    if (page === 'edit') root.querySelector('[data-cell="' + cell + '"]')?.classList.add('selected');
  }
  main.inert = top.inert = alerts.toast.inert = !!page && modal;
  syncDrawer();
  paintTools();
  keys.area.inert = footer.inert = dock.bar.inert = usage.button.inert = !!page;
  keys.enable(!!page);
  if (!page) {
    sheetBody.replaceChildren(); sheetHead.replaceChildren();
    // 판을 열어 둔 채 밖의 조작부를 쓰고 있었으면 초점은 거기 그대로 둔다.
    if (moved && !reachable(document.activeElement)) {
      if (reachable(focus)) aim(focus);
      else if (document.documentElement.classList.contains('keyboard')) focusFirst(top);
    }
    keys.measure();
    if (returnToDrawer) {
      returnToDrawer = false; drawer.open();
      if (reachable(focus) && drawer.layer.contains(focus)) aim(focus);
    }
    return;
  }
  if (moved) {
    keyed(sheet, page).dataset.page = page;         // 어느 판에나 같은 자리에 '닫기'가 있지만 하는 일은 판마다 다르다
    if (root.scrollHeight > root.clientHeight) root.scrollTop = 0;
  }
  if (page === 'setup') {
    if (!updateSetup) {
      put(live, '');
      sheetHead.replaceChildren();
      updateSetup = setupView(ctx, sheetBody, () => ctx.demo ? ctx.demo.scenario('controlling') : trial(true),
        native !== bridge ? () => trial(false) : undefined);
    }
    named(sheet, updateSetup());
    if (!sheet.contains(document.activeElement)) {
      // 번호가 다를 때 실수로 승인하지 않도록 비교 단계는 '다릅니다'부터 읽는다.
      const primary = state.setup.pairing.step !== 'compare' && sheetBody.querySelector<HTMLButtonElement>('.setup-area .primary');
      if (primary && !touching()) primary.focus({ preventScroll: true });
      else focusFirst(sheet);
    }
    return;
  }
  const content = sheets[page](ctx);
  const label = tr(page);
  named(sheet, label);
  // 부하 패치가 와도 누르고 있는 닫기 버튼과 초점은 그대로 둔다.
  if (turning && sheetHead.firstElementChild) put(sheetHead.firstElementChild, label);
  else if (moved || sheetHead.firstElementChild?.textContent !== label) {
    sheetHead.replaceChildren(el('h2', 'grow', label));
    if (page === 'incoming') sheetHead.append(preview.apply);
    if (page === 'edit') sheetHead.append(editor!.apply);
    if (page !== 'recording') sheetHead.append(tool('close', tr('close'), () => show('')));
  }
  if (page === 'library' || page === 'catalog') {
    named(findApp, findApp.placeholder = tr('findApp'));
    if (!findApp.isConnected) sheetHead.insertBefore(findApp, sheetHead.lastElementChild);
  }
  refreshBody(sheetBody, content, moved);
  if (moved && !reduced()) {
    const control = page === 'edit' ? root.querySelector('.cap.selected') : focus;
    const seat = drawerSeat ?? control?.getBoundingClientRect(), to = sheet.getBoundingClientRect();
    const at = (n: number, size: number) => Math.max(0, Math.min(size, n)) + 'px';
    sheetOrigin = seat && seat.width ? at(seat.x + seat.width / 2 - to.x, to.width) + ' ' +
      at(seat.y + seat.height / 2 - to.y, to.height) : '50% 0%';
    sheet.style.transformOrigin = sheetOrigin;
    if (turning) {
      contents = sheetBody.animate([{ opacity: .35 }, { opacity: 1 }], { duration: 140, easing: 'ease-out' });
    } else {
      opening = sheet.animate([{ opacity: 0, transform: 'scale(.89)' }, { opacity: 1, transform: 'none' }],
        { duration: 300, easing: spring });
    }
  }
  // 판은 열어 둔 채 밖의 조작부를 쓸 수 있다. 내용이 새로 와도 거기 있는 초점을 빼앗지 않는다.
  const kept = sheet.contains(document.activeElement) || !modal && reachable(document.activeElement);
  if (moved || !kept) {
    if (page === 'incoming' || page === 'edit') aim(sheetHead.querySelector<HTMLButtonElement>('.tool')!);
    else focusFirst(sheet);
  }
}
// 자판이 뜨고 지거나 창의 크기가 달라지면 모두 자리를 옮긴다.
window.addEventListener('resize', () => fresh(root));
document.addEventListener('keydown', e => {
  if (scan) {
    cycleFocus(scan.view, e);
    if (e.key === 'Escape' && !e.repeat) { e.preventDefault(); send({ t: 'pair.cancel' }); }
    return;
  }
  if (drawer.active) { drawer.key(e); return; }
  // 손가락으로 고치다가 자판을 잡으면 초점이 아무 데도 없을 수 있다. 그때도 열린 창 안에서 시작한다.
  if (page && sheet.ariaModal === 'true' && (document.activeElement === document.body || sheet.contains(document.activeElement)))
    cycleFocus(sheet, e);
  if ((e.key === 'Escape' || page === 'incoming' && e.key === 'BrowserBack') && page && !e.repeat) {
    e.preventDefault();
    const previous = sheetBody.querySelector<HTMLButtonElement>('.previous');
    if (previous) previous.click();       // 판 안에서 한 단계 들어가 있으면 그 단계만 물린다
    else if (page === 'setup') send({ t: 'pair.cancel' });
    else if (page === 'recording') send({ t: 'edit.record.cancel' });
    else show('');
  }
});
// 누르는 동안 앱이나 컴퓨터가 바뀌면 그 누름은 지나간 화면의 것이다. 같은 단추가 남아 있어도 실행하지 않는다.
let pressSeat = '', pressScene = '', pressMode: string | null = null;
function dropStalePresses() {
  const { route: r, deck: d } = state;
  const seat = [r.target, d.hostId].join('/'), scene = [seat, d.app?.ref ?? d.unregistered?.appRef, !!d.home].join('/');
  const led = d.modeId !== pressMode && d.cause === 'followed';
  if (seat !== pressSeat || scene !== pressScene || led) {
    dropPresses(b => keys.header.contains(b) || b.classList.contains('edit-button') || seat !== pressSeat && main.contains(b));
  }
  pressSeat = seat; pressScene = scene; pressMode = d.modeId;
  keyed(keys.header, scene, d.modeId ?? '');
}
let lastIndicator = '', outcome = '';
/** 도구의 이름은 여는 판의 이름과 같다. 다시 누르면 닫히는 패널은 열림 상태로 알린다. */
function opener(glyph: string, name: Sheet, cls = name as string) {
  const run = () => show(page === name ? '' : name);
  const b = glyph ? tool(glyph, tr(name), run, cls) : btn(tr('demo'), run, '', cls);
  b.dataset.opens = name;
  b.setAttribute('aria-controls', sheet.id);
  return b;
}
function paintTools() {
  for (const b of tools.querySelectorAll<HTMLElement>('[data-opens]')) b.ariaExpanded = String(b.dataset.opens === page);
}
function header() {
  const { route: r, prefs: p, meta, hosts, edit } = state;
  const id = [p.lang, r.target, r.expected, r.from, r.phase, why(r.reason), edit.active,
    ...hosts.flatMap(h => [h.id, h.name, h.mark, h.link, h.control])].join('/');
  if (id !== lastIndicator) {
    const side = hosts.findIndex(h => h.id === r.target);
    const lean = side < 0 ? '0' : side === 0 ? '-1' : '1';
    const html = document.documentElement.dataset;
    if (html.lean !== lean) html.lean = lean;
    const wasMoving = target.querySelector('.crossing');
    const indicator = routeIndicator(ctx, target);
    indicator.classList.toggle('arriving', !!wasMoving && !!r.target);
    lastIndicator = id;
    target.replaceChildren(indicator);
    target.classList.toggle('aliases', hosts.some(h => h.name.length > 8 || /[^\x00-\x7f]/.test(h.name) && h.name.length > 5));
    if (!updateSetup) put(live, spoken(indicator) || '');
  }
  const locked = !!lockedHost(state);
  const toolState = [p.lang, !!hosts.length, native !== bridge, meta.mode, edit.active, locked, locked && !!state.agents?.length].join('/');
  if (priorTools === toolState) return;
  priorTools = toolState;
  tools.replaceChildren();
  if (!hosts.length) return;
  if (meta.mode === 'demo') {
    const label = opener('', 'tools', 'demo');
    tools.append(ctx.demo && native !== bridge
      ? div('demo-group', label, tool('close', tr('finishDemo'), () => trial(false), 'exit-demo'))
      : label);
  }
  if (locked) {
    tools.append(tool('reload', tr('refresh'), () => send({ t: 'route.refresh' })), opener('scopes', 'monitor'));
    if (state.agents?.length) tools.append(opener('usage', 'agents'));
    tools.append(opener('settings', 'settings'));
    paintTools();
    return;
  }
  const history = opener('clock', 'history');
  history.append(span('sr result'));
  tools.append(div('workspace-tools', opener('library', 'library'), history,
    tool('edit', tr('edit'), () => { if (state.edit.active) return; show(''); send({ t: 'edit.begin' }); }, 'edit-button'),
    opener('settings', 'settings')));
  if (!edit.active) tools.append(drawer.toggle);
  paintTools();
}
let editBar: { lang: string; undo: HTMLButtonElement; redo: HTMLButtonElement } | null = null;
function bottom() {
  const { deck: d, route: r, edit: e, log, prefs: { lang } } = state;
  noticeBar();
  if (!e.active) { if (editBar) { editBar = null; footer.replaceChildren(); } }
  else {
    if (editBar?.lang !== lang) {
      const undo = tool('undo', tr('undo'), () => send({ t: 'edit.undo' })), redo = tool('redo', tr('redo'), () => send({ t: 'edit.redo' }));
      editBar = { lang, undo, redo };
      footer.replaceChildren(el('h2', 'edit-alert', tr('editMode')), span('safety', tr('editSafe')), span('note', tr('helpEdit')), div('row', undo, redo),
        btn(tr('versions'), () => show('versions'), 'clock', 'history-layout'), div('spacer'), btn(tr('discard'), () => send({ t: 'edit.discard' })),
        btn(tr('save'), () => send({ t: 'edit.commit' }), 'check', 'solid'));
    }
    const history = footer.querySelector('.history-layout span')!;
    put(history, tr(e.starters?.length ? 'starterHistory' : 'versions'));
    editBar.undo.disabled = !e.canUndo; editBar.redo.disabled = !e.canRedo;
  }
  const pencil = tools.querySelector<HTMLButtonElement>('.edit-button');
  if (pencil) pencil.disabled = e.active || !hasControl(state) || d.hostId !== r.target || !d.app || d.blocked || !!d.away;
  const history = tools.querySelector<HTMLButtonElement>('.history');
  if (history) {
    const last = log.find(entry => !silent(entry));
    const caption = resultText || (last ? [ctx.host(last.hostId)?.name, tx(last.label), tr(last.result), why(last.reason)].filter(Boolean).join(' · ') : '');
    put(history.querySelector('.result')!, caption);
    named(history, [tr('history'), caption].filter(Boolean).join(' · '));
    history.classList.toggle('message', ['failed', 'unknown'].includes(resultText ? outcome : last?.result ?? ''));
  }
}
function prefs() {
  const { prefs: p, meta } = state;
  localize(p.lang, meta.product);
  const doc = document.documentElement;
  surface(doc, p.skin, darkMode(p.skin, p.theme, meta.dark));
  doc.dataset.motion = p.motion;
  doc.classList.toggle('legends', p.legends);
  doc.classList.toggle('largest', p.textScale === 1.5);
  doc.classList.toggle('large', p.textScale >= 1.3); doc.classList.toggle('medium', p.textScale === 1.15);
  doc.style.setProperty('--scale', String(p.textScale));
  for (const [edge, px] of Object.entries(meta.insets)) doc.style.setProperty('--inset-' + edge, px + 'px');
}
function render(p: StatePatch) {
  const { route: r, edit: e, setup: u } = state;
  const locked = lockedHost(state);
  const routeId = [r.epoch, r.target, r.phase, locked].join('/');
  const changed = priorRoute !== routeId, editChanged = priorEdit !== e.active;
  // 다른 컴퓨터로 옮겨 가는 중이거나 옮겨 갔다. 같은 컴퓨터와의 연결이 깜빡인 것과 구별한다.
  const seat = r.expected ?? r.target ?? heading, away = changed && (r.phase === 'switching' || heading !== null && seat !== heading);
  const scanning = u.pairing.step === 'scanning';
  const all = !initialized || !!p.prefs || !!p.meta || (!!scan && !scanning);
  if (all) prefs();
  // 등록하고 확인하는 동안에는 방의 빛을 한 색으로 둔다. 끝나면 앞에 있는 앱의 색이 들어온다.
  const setup = r.phase === 'unpaired' || u.pairing.step !== 'idle';
  if (changed || editChanged || setup || locked) { returnToDrawer = false; drawer.reset(); }
  if (all || p.hosts || p.route || p.setup || p.run !== undefined || editChanged || p.incoming !== undefined) syncDrawer();
  if (all || p.deck || p.route) dropStalePresses();
  if (all || p.deck || p.setup || p.prefs || p.route) setPalette(setup || locked || state.prefs.skin === 'silver' ? null : state.deck.app);
  if (p.meta && native === bridge) keys.setExplored(!!p.meta.explore);
  if (!initialized) fresh(root);
  initialized = true;
  if (p.notice !== undefined) {
    clearTimeout(noticeTimer);
    const n = p.notice;
    if (n && state.run?.state === 'stopped') alerts.reset();
    if (n?.ttlMs) noticeTimer = window.setTimeout(() => send({ t: 'notice.close', id: n.id }), n.ttlMs);
  }
  if (scanning) {
    if (!scan) {
      rail.cancel(); keys.enable(true);
      root.inert = root.hidden = sheet.hidden = true;
      scan = scanView(ctx);
      document.body.append(scan.view);
      document.documentElement.classList.add('scanning');
      focusFirst(scan.view);
    } else if (all) scan.update();
    return;
  }
  // 영상을 가리는 바탕부터 복원하고 스캔 중 쌓인 최신 상태를 한 번에 그린다.
  if (scan) {
    document.documentElement.classList.remove('scanning');
    scan.view.remove(); scan = undefined;
    root.inert = root.hidden = false;
  }
  if (changed || editChanged || all) {
    root.classList.toggle('dashboard-mode', !!locked);
    if (changed && (locked || dashboard.panel.hidden === false)) main.scrollTop = 0;
    if (changed && locked) { root.querySelector('.departure')?.remove(); alerts.reset(); }
    root.dataset.route = r.phase; root.classList.toggle('editing', e.active);
    root.classList.toggle('skeleton', r.phase === 'observing' || r.phase === 'unpaired');
    root.classList.toggle('dimmed', !hasControl(state));
    if (changed) { resultText = ''; activeRef = keys.lastRef(); rail.cancel(); hint(''); }
    if (editChanged && e.active) put(live, tr('helpEdit'));
    if (editChanged && !e.active) fresh(keys.grid);         // 고칠 칸을 고르려던 손이 되살아난 키를 누르지 않게 한다
  }
  priorEdit = e.active; priorRoute = routeId; heading = seat;
  if (all || p.hosts || p.route || editChanged || locked && p.agents) header();
  if (all || p.hosts || p.route || editChanged || locked && p.monitor) dashboard.paint();
  if (all || p.library || p.route || p.deck || editChanged || p.run !== undefined) dock.paint();
  if (all || p.agents || p.route || p.deck || editChanged) usage.update();
  if (all || p.hosts || p.route || p.deck || editChanged) {
    arrange();
    keys.enable(!!page || drawer.active);
    if (all || p.hosts || p.deck || editChanged) keys.layout();
    else keys.appHead();
    if (all || p.hosts || p.route || p.deck) gateView(ctx, keys.gate);
  } else if (p.library) keys.appHead();
  if (p.run !== undefined || state.run && (all || p.deck || p.hosts || editChanged)) run.update();
  if (p.agents) {
    keys.tickAgents();
    if (!keys.gate.hidden) gateView(ctx, keys.gate);
  }
  if (all || p.hosts || p.monitor || p.route) rail.paintMetrics();
  if (all || p.hosts || p.jobs) rail.paintJob();
  if (all || p.prefs || p.route || p.hosts || p.jobs || p.audio || p.deck || p.monitor) rail.paintContext();
  if (all || p.hosts || p.audio || p.route) rail.paintSound();
  else if (p.deck) rail.paintMics();
  if (p.log && (!p.log[0] || !silent(p.log[0]))) resultText = '';
  const foot = [state.deck.pinned, !!state.deck.app, state.deck.blocked, !!state.deck.away].join('/');
  if (all || p.hosts || p.route || p.log || p.edit || p.notice !== undefined || foot !== priorFooter) bottom();
  priorFooter = foot;
  if (changed && page !== 'library') followLibrary();
  // 엔진이 부른 판은 부르는 동안 떠 있다. 겹치면 이 차례로 보이고, 앞의 것이 끝나면 다음 것이 돌아온다.
  const called = state.incoming ? 'incoming' : setup && (page !== 'tools' || !ctx.demo) ? 'setup' : e.recording ? 'recording' : '';
  const news = called === 'incoming' ? p.incoming : called === 'setup' ? p.setup || p.route : p.edit;
  if (called) { if (page !== called || all || p.hosts || news) show(called, called === 'recording' ? e.recording!.cell : undefined); }
  else if (page === 'incoming' || page === 'setup' || page === 'recording' || (page === 'edit' || page === 'versions') && !e.active) show('');
  // 컴퓨터를 바꿔도 편집 중인 내용과 사용량 상세는 유지한다. 출처와 순서는 새 대상과 앱에 맞춘다.
  else if (away && page && page !== 'agents' && !e.active) show('');
  // 같은 컴퓨터가 잠겨도 직전 앱이나 실행 기록이 대시보드 위에 남지 않는다.
  else if (locked && (page === 'library' || page === 'history' || page === 'output')) show('');
  else if (page === 'edit' && (p.deck || p.edit || p.prefs)) editor?.update();
  else if (page === 'output' && (p.audio || p.route) && !canOpenOutput(state)) show('');
  // 키 편집에는 아직 적용하지 않은 글이 있다. 적용하거나 닫을 때까지 다시 그리지 않는다.
  else if (page && ((all || p.hosts) && page !== 'edit' || ((p.library || p.route) && page === 'library') || (page === 'monitor' && (p.jobs || p.monitor)) ||
    (page === 'agents' && (p.agents || p.route || p.deck || editChanged)) || (page === 'versions' && (p.edit || p.deck)) || (page === 'history' && p.log) || (page === 'output' && p.audio))) show(page);
}
function receive(message: EngineMessage) {
  if (message.m === 'result') {
    if (!initialized || scan || silent(message)) return;
    if (message.ref <= bridgeStart || message.ref > keys.lastRef()) return;
    const command = keys.command(message.ref);
    // 연속 동작의 중단은 상태와 알림으로 온다. 다른 키의 거절(run_busy)은 그대로 알린다.
    if (command?.sequence && message.result === 'cancelled' && message.reason?.code !== 'run_busy' &&
      (message.reason?.code === 'run_stopped' || state.run?.cell === command.cell || state.run?.cell === null)) return;
    if (message.ref > activeRef) keys.result(message.ref, message.result);
    const summary = alerts.result(message, command?.name || tr('command'));
    if (message.ref > activeRef && message.ref === keys.lastRef()) { outcome = message.result; resultText = summary; bottom(); }
    return;
  }
  if (message.m !== 'state') return;
  const p = message.patch;
  if (!initialized && (!p.meta || !p.prefs || !p.hosts || !p.route || !p.deck || !p.audio || !p.monitor || !p.jobs || !p.library || !p.edit || !p.setup || !p.log)) return;
  const now = performance.now();
  for (const section of Object.keys(p)) received[section] = now;
  Object.assign(state, p);
  if (!initialized) root.inert = false;
  // 작은 창에서는 모드나 홈을 누르면 머리띠의 줄 수가 달라져 키 자리도 오르내린다.
  changing(() => render(p), ...(p.deck?.cause === 'asked' ? [keys.header, keys.grid] : []));
}
bridge.onmessage = receive;
send({ t: 'ready' });
if (demo) {
  const scene = new URLSearchParams(location.search).get('scene');
  if (scene === 'agents') show('agents');
  if (scene === 'settings' || scene === 'catalog' || scene === 'library' || scene === 'monitor' || scene === 'history' || scene === 'versions' || scene === 'output') show(scene);
  if (scene === 'key-options') show('edit', 6);
  if (scene === 'quick-controls' || scene === 'volume' || scene === 'volume-explore') drawer.open();
  if (scene === 'volume' || scene === 'volume-explore') document.querySelector<HTMLInputElement>('.fader input')?.focus();
}
window.setInterval(() => {
  if (!initialized || scan) return;
  if (lockedHost(state)) dashboard.tick();
  else rail.tick();
  keys.tickAgents(); usage.tick();
  if (page === 'agents' && ctx.age('agents') >= nextReading) {
    const body = agentPanel();
    if (body.textContent !== sheetBody.textContent) changing(() => refreshBody(sheetBody, body, false));
  }
  if (page === 'monitor') tickMonitor(ctx, sheetBody);
}, 500);
