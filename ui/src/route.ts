import { btn, div, el, glass, mark, note, portPrefix, row, span, stack, bold } from './dom.ts';
import { refreshBody } from './focus.ts';
import { icon } from './icons.ts';
import type { Session } from './session.ts';
import { tr, tx, why } from './strings.ts';

// 실제로 잠긴 컴퓨터를 알 때만 표시한다. 입력 차단, 대기, 통신 지연은 각각 원래의 안내를 쓴다.
export function lockedHost(s: Session['state']) {
  const r = s.route;
  return !s.edit.active && r.phase === 'waiting' && r.reason?.code === 'host_locked' ? r.expected : null;
}

export function routeIndicator(ctx: Session, previous: HTMLElement) {
  const s = ctx.state, r = s.route;
  const content = div('target');
  const moving = r.phase === 'switching' || r.phase === 'delayed';
  const active = r.target && ctx.host(r.target);
  // 이동 전후 같은 판을 유지해야 엔진이 어느 알약에서 출발하는지 안다.
  const ports = previous.querySelector<HTMLElement>('.ports') ?? glass(div('ports'), 'well');
  const end = r.expected;
  const nodes = s.hosts.map(h => {
    const here = r.target === h.id, locked = lockedHost(s) === h.id;
    const status = locked ? 'locked' : here ? 'controlling'
      : h.link === 'down' ? 'offlineDevice' : !active && moving && end === h.id ? (r.phase === 'switching' ? 'switching' : 'lag')
      : (!active && (!end || !moving && end === h.id) || h.link === 'connecting') ? 'checking' : 'up';
    const prefix = portPrefix(h, s.hosts);
    const name = bold(h.name);
    name.title = prefix + h.name;
    if (prefix) name.prepend(span('sr', prefix));
    const detail = span(here || locked || status === 'up' ? 'sr control' : 'control', locked ? tr('lockedKeys') : tr(status));
    const label = div('host-label', name, detail);
    if (s.hosts.length === 1) return div('host' + (here ? ' active' : ''), mark(h, true), label);
    const tab = el('button', 'host' + (here ? ' active' : locked ? ' viewing' : ''), mark(h, true), label);
    tab.type = 'button';
    tab.ariaPressed = String(here);
    tab.ariaLabel = prefix + h.name + " · " + (locked ? tr('lockedKeys') : tr(status));
    tab.disabled = s.edit.active || h.link !== 'up' || !h.control;
    tab.onclick = () => { if (!here) ctx.send({ t: 'route.pick', hostId: h.id }); };
    return tab;
  });
  if (nodes.length) {
    const pill = ports.querySelector<HTMLElement>('.pill') ?? glass(span('pill'), 'pill');
    pill.ariaHidden = 'true';
    pill.hidden = !active && !(moving && end);
    ports.classList.toggle('dual', nodes.length > 1);
    ports.classList.toggle('crossing', moving);
    ports.classList.toggle('right', (moving ? end : r.target) === s.hosts[1]?.id && nodes.length > 1);
    ports.replaceChildren(pill, ...nodes);
    content.append(ports);
  }
  if (!nodes.length) content.append(bold(tr(r.phase)));
  if (!active && r.reason) content.append(span('sr reason', why(r.reason)));
  return content;
}
/** 읽어 주는 말. 화면에서는 떨어져 있는 이름과 상태를 띄어 읽는다. */
export const spoken = (indicator: HTMLElement) =>
  [...indicator.querySelectorAll('.host-label'), ...indicator.querySelectorAll('.reason')].map(part => [...part.childNodes].map(n => n.textContent).join(' ')).join(', ') || indicator.textContent;
const gateContents = new WeakMap<HTMLElement, string>();
export function gateView(ctx: Session, gate: HTMLElement) {
  const { state: s, send } = ctx, r = s.route;
  const hidden = !!lockedHost(s) || r.phase !== 'waiting' && !s.deck.blocked;
  if (hidden === gate.hidden && hidden) return;
  if (hidden) {
    gate.hidden = true; gate.replaceChildren(); gateContents.delete(gate);
    return;
  }
  // 시간만 바뀐 패치는 누르고 있는 단추와 화면 읽기 초점을 보존한다.
  const signature = JSON.stringify([s.prefs.lang, !!s.agents?.length, r.phase, r.expected, r.reason,
    s.deck.blocked, s.deck.unregistered?.name, tx(s.deck.app?.name)]);
  if (gateContents.get(gate) === signature) return;
  gateContents.set(gate, signature);
  const body = stack(), asks = s.deck.blocked ? 'blocked' : r.phase, moved = !!gate.hidden || gate.dataset.state !== asks;
  gate.hidden = false;
  gate.dataset.state = asks;
  const title = (t: string) => el('h2', '', t);
  const explain = (label: string, full: string) => {
    body.append(title(label));
    const detail = full.slice(label.length).replace(/^\. /, '').trim();
    if (detail) body.append(note(detail));
  };
  if (s.deck.blocked && r.phase !== 'waiting') {
    body.append(icon('lock', 'gate-glyph'), title(s.deck.unregistered?.name || tx(s.deck.app?.name) || tr('blocked')), note(tr('switchBlocked')), row(btn(tr('library'), () => ctx.show('library'), 'library')));
  } else {
    if (r.phase === 'waiting') body.append(icon(r.reason?.code === 'host_locked' ? 'lock' : 'clock', 'gate-glyph'));
    explain(why(r.reason) || tr(r.phase), why(r.reason, true));
    const controls = row(btn(tr('refresh'), () => send({ t: 'route.refresh' }), 'reload'));
    if (s.agents?.length) controls.append(btn(tr('agents'), () => ctx.show('agents'), 'usage'));
    body.append(controls);
  }
  refreshBody(gate, body, moved);
}
