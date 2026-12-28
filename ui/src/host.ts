import './base.css';
import './host.css';
import { usageCells } from './usage-strip.ts';
import { namedAgents } from './usage.ts';
import type { HostIntent, HostPatch, HostState, HostView } from '../../contract/host-ui.ts';
import { isSkin, surface } from './presentation.ts';
import { connectHost } from './bridge.ts';
import { HostSimulator, scenes } from './sim/host.ts';
import { btn, chosen, div, el, named, put, row, select, span, tool } from './dom.ts';
import { icon } from './icons.ts';
import { localize, tr, tx } from './strings.ts';
import { mountHostView, views } from './host-views.ts';
import { cycleFocus, focusFirst } from './focus.ts';
import { changing, keyed, watchClicks } from './fresh.ts';
import { countdowns, match, overlay, updateTime } from './overlay.ts';

let demo: HostSimulator | undefined;
const bridge = connectHost(() => demo = new HostSimulator());
const send = (i: HostIntent) => bridge.post(i);
const s = {} as HostState, doc = document.documentElement;
if (demo) {
  doc.classList.add('preview');
  const scale = Number(new URLSearchParams(location.search).get('scale'));
  if ([1.15, 1.3, 1.5].includes(scale)) doc.style.setProperty('--scale', String(scale));
}
watchClicks();
const root = el('main', 'host');
const nav = el('nav'), content = div('host-pane'), banner = div('host-notice'), live = div('sr');
live.setAttribute('aria-live', 'polite');
live.setAttribute('aria-atomic', 'true');
document.body.append(root, live);
let ticker: number | undefined;
let jumpToLayouts = false;
function openLayouts() {
  jumpToLayouts = true;
  send({ t: 'view', view: 'apps' });
}
function tick(end: number | null) {
  window.clearTimeout(ticker);
  const remaining = end === null ? 0 : end - performance.now();
  updateTime(end);
  if (remaining > 0) ticker = window.setTimeout(() => tick(end), remaining % 1000 + 1);
}
let switchingScene = false, asked: HostView | undefined;
let updateView: () => void;
const clock = countdowns(), body = div('host-view'), heading = el('h1'), info = span('connection');
const compare = match(s, send);
function announceComparison(notice?: string) {
  put(live, [s.pairing.tablet, root.querySelector('.compare h3')?.textContent,
    root.querySelector('.compare .code')?.getAttribute('aria-label'), notice].filter(Boolean).join('. '));
}
const titleBar = div('host-title', heading);
// 태블릿에 보내는 값만 그린다. 이 창을 열어도 별도의 사용량 조회가 생기지 않는다.
const readings = div('host-usage');
readings.setAttribute('role', 'group');
readings.hidden = true;
let received = 0, usageTimer = 0;
function updateUsage() {
  window.clearTimeout(usageTimer);
  const visible = s.meta.window === 'main' && s.meta.view === 'overview' && s.monitor.metrics && s.status.tablet?.link === 'up';
  const list = visible ? namedAgents(s.agents ?? []) : [];
  readings.hidden = !list.length;
  if (!list.length) { readings.replaceChildren(); return; }
  const { items, due } = usageCells(list, performance.now() - received);
  named(readings, tr('agents'));
  readings.replaceChildren(...items);
  usageTimer = window.setTimeout(updateUsage, Math.ceil(due) + 1);
}
content.append(titleBar, readings, body);
banner.hidden = true;
const cancel = () => {
  if (s.confirm) send({ t: 'confirm.deny' });
  else if (s.recorder) send({ t: 'recorder.cancel' });
  else if (s.pairing.step === 'compare') send({ t: 'pair.match', same: false });
  else send({ t: 'close' });
};
document.addEventListener('keydown', e => {
  if (s.meta?.window !== 'overlay') return;
  if (e.key === 'Escape') {
    e.preventDefault(); e.stopPropagation();
    if (!e.repeat) cancel();
  } else if (s.confirm && e.key === s.confirm.key) {
    // 확인 키는 네이티브가 받는다. 초점이 있는 버튼이 함께 작동하지 않게 한다.
    e.preventDefault();
  } else cycleFocus(root, e);
}, true);
const title = (key: string) => tr(key === 'monitor' ? 'monitorSettings' : key === 'apps' ? 'hostApps' : key);
function showScene(id: string) {
  if (id === 'webAdd') body.querySelector<HTMLButtonElement>('.web-add')?.click();
  if (id === 'logPreview') body.querySelector<HTMLButtonElement>('.log-toolbar button')?.click();
  if (id === 'manyApps') body.querySelector('.layouts')?.scrollIntoView();
  if (id === 'myShortcuts' || id === 'manyShortcuts') body.querySelector('.shortcuts')?.scrollIntoView();
}
function navigation() {
  const m = s.meta;
  named(nav, tr('hostMenu'));
  const head = div('computer', icon(m.os === 'windows' ? 'desktop' : 'laptop'), div('', el('strong', '', s.status.computer), info));
  nav.replaceChildren(head);
  for (const id of Object.keys(views) as HostView[]) {
    const b = chosen(keyed(btn(title(id), () => {
      if (id === s.meta.view) content.scrollTop = 0; else asked = id;
      send({ t: 'view', view: id });
    }, views[id]), 'menu', id), m.view === id);
    if (id === m.view) b.ariaCurrent = 'page';
    if (id === 'apps' && s.approvals.length) {
      const count = span('count', String(s.approvals.length));
      count.title = tr('approvals') + ' · ' + s.approvals.length;
      named(b, [title(id), String(s.approvals.length), tr('approvals')].join(' · '));
      b.append(' ', count);
    }
    if (id === 'overview' && (s.permissions.some(p => p.required) || s.status.network !== 'ready')) b.append(icon('warning'));
    nav.append(b);
  }
  if (demo) {
    const picker = select(tr('hostScene'), [['', tr('demo')], ...scenes.map((k): [string, string] => [k, title(k)])], '', value => {
      if (!value) return;
      switchingScene = true;
      demo!.scene(value);
      switchingScene = false;
      content.scrollTop = 0;
      showScene(value);
    });
    picker.classList.add('host-demo'); nav.append(picker);
  }
}
function render(p: HostPatch) {
  if (!s.meta && (!p.meta || !p.status || !p.permissions || !p.pairing || !p.tablets || !p.apps ||
    !p.links || !p.approvals || !p.shortcuts || !p.monitor || !p.settings || !p.log)) return;
  const old = s.meta, oldName = s.status?.computer, oldNetwork = s.status?.network;
  const oldPrompt = s.confirm ? 'confirm' : s.recorder ? 'recorder' : s.pairing?.step;
  Object.assign(s, p);
  const m = s.meta, moved = switchingScene || old?.view !== m.view || old?.window !== m.window;
  const language = old?.lang !== m.lang, textChanged = language || old?.product !== m.product;
  if (p.meta) {
    localize(m.lang, m.product);
    doc.dataset.palette = 'silver';
    surface(doc, isSkin(m.skin) ? m.skin : m.dark ? 'space' : 'silver', m.dark);
    doc.dataset.os = m.os;
    doc.classList.toggle('material', m.material && !m.contrast);
    doc.classList.toggle('contrast', m.contrast);
    doc.dataset.motion = m.motion === 'reduced' ? 'reduced' : 'system';
    document.title = m.product;
  }
  const deadline = clock(s, p);
  // 공유를 다시 켤 때 방금 지운 수치가 다음 측정 전까지 되살아나지 않게 한다.
  if (!s.monitor.metrics) s.agents = [];
  if (p.agents) received = performance.now();
  if (p.agents || p.monitor || p.status || moved || textChanged) updateUsage();
  const active = document.activeElement, inNav = active && nav.contains(active);
  if (m.window === 'overlay') {
    const kind = s.confirm ? 'confirm' : s.recorder ? 'recorder' : s.pairing.step;
    if (moved || textChanged || oldPrompt !== kind || (s.confirm ? p.confirm : s.recorder ? p.recorder : p.pairing)) {
      const at = [...root.querySelectorAll('button')].indexOf(active as HTMLButtonElement);
      root.className = 'overlay';
      const prompt = kind === 'compare' ? compare() : overlay(s, send);
      root.setAttribute('role', 'dialog');
      root.setAttribute('aria-modal', 'true');
      named(root, tr(kind === 'confirm' ? 'controlRequest' : kind === 'recorder' ? 'newKey' : 'compareCode'));
      if (root.firstChild !== prompt) {
        root.replaceChildren(prompt);
        const focus = !moved && kind !== 'compare' && kind === oldPrompt && at >= 0 && root.querySelectorAll('button')[at];
        if (focus && !focus.disabled) focus.focus({ preventScroll: true }); else focusFirst(root);
      }
      if (kind === 'compare') announceComparison();
      else put(live, [prompt.querySelector('.device')?.textContent, prompt.querySelector('.instruction')?.textContent ?? prompt.querySelector('.prompt-main')?.textContent].filter(Boolean).join(' · '));
    }
    tick(deadline);
    return;
  }
  if (root.firstChild !== nav) {
    root.removeAttribute('role'); root.removeAttribute('aria-modal'); root.removeAttribute('aria-label');
    root.className = 'host';
    root.replaceChildren(nav, div('content', banner, content));
  }
  if (moved || language || p.approvals || p.permissions || oldName !== s.status.computer || oldNetwork !== s.status.network) {
    const at = [...nav.querySelectorAll('button,select')].indexOf(active!);
    navigation();
    if (inNav) nav.querySelectorAll<HTMLElement>('button,select')[at]?.focus({ preventScroll: true });
  }
  put(heading, title(m.view));
  const network = s.status.network;
  put(info, tr(network === 'blocked' ? 'networkBlocked' : network === 'offline' ? 'offline' : 'networkReady'));
  const dirty = textChanged || moved || ({
    overview: p.status || p.apps || p.permissions || p.tablets || p.approvals, tablets: p.tablets || p.pairing,
    apps: p.apps || p.links || p.approvals || p.shortcuts, monitor: p.monitor, settings: p.settings || old?.synced !== m.synced || oldName !== s.status.computer, log: p.log,
  })[m.view];
  if (dirty) {
    const y = content.scrollTop;
    if (moved) {
      body.dataset.view = m.view;
      keyed(body, m.view);      // 두 화면의 같은 자리에 같은 이름의 단추가 있어도 다른 것이다
      updateView = mountHostView(body, s, send, openLayouts, demo ? () => demo!.compare() : undefined);
    }
    updateView();
    content.scrollTop = moved ? 0 : y;
    if (moved && jumpToLayouts) {
      jumpToLayouts = false;
      const section = m.view === 'apps' ? body.querySelector<HTMLElement>('.layouts') : null;
      section?.scrollIntoView({ block: 'start' });
      section?.querySelector<HTMLInputElement>('input[type=search]')?.focus({ preventScroll: true });
    }
  }
  if (old?.window === 'overlay') nav.querySelector<HTMLElement>('[aria-current=page]')?.focus();
  const comparing = m.view === 'tablets' && s.pairing.step === 'compare';
  if (comparing) announceComparison(tx(s.notice?.text));
  else if (p.status) put(live, [s.status.computer, tr(s.status.control), tr(s.status.network)].join(' · '));
  if (p.notice !== undefined || language || old?.window === 'overlay') {
    const n = s.notice;
    banner.hidden = !n;
    if (n) {
      banner.replaceChildren(row(span('grow', tx(n.text)), tool('close', tr('close'), () => send({ t: 'notice.close', id: n.id }))));
      if (!comparing) put(live, tx(n.text));
    }
  }
  tick(deadline);
}
bridge.onmessage = message => {
  if (message.m !== 'state') return;
  // 메뉴에서 고른 화면은 사용자가 바꾼 것이다. 마우스는 아직 메뉴에 있으므로 두 번 누른 손이 새 화면을 누르지도 않는다.
  const mine = asked && message.patch.meta?.view === asked;
  if (mine) asked = undefined;
  changing(() => render(message.patch), ...(mine ? [content] : []));
};
send({ t: 'ready' });
if (demo) showScene(demo.start);
