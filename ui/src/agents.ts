import type { AgentLimit, AgentUsage, Slot } from '../../contract/deck-ui.ts';
import { bold, btn, div, group, heading, line, note, put, span, stack } from './dom.ts';
import { icon } from './icons.ts';
import { canUseKeys, type Session } from './session.ts';
import { age, usageCells } from './usage-strip.ts';
import { format, language, tr, tx } from './strings.ts';
import { appAgents, limitName, moment, usage } from './usage.ts';

const minute = 60_000;
const name = (limit: AgentLimit) => tx(limitName(limit));
export const isAgent = (slot: Slot) => !!slot.actionId?.startsWith('agent:');

function left(ms: number) {
  const n = Math.ceil(ms / minute), d = Math.floor(n / 1440), h = Math.floor(n % 1440 / 60), m = n % 60;
  const time = [d && format('daysShort', { n: d }), h && format('hoursShort', { n: h }),
    !d && m && format('minutesShort', { n: m })].filter(Boolean).join(' ');
  return format('timeLeft', { time: time || format('minutesShort', { n: 0 }) });
}

// moment는 일주일 뒤부터 날짜만 준다. 꽉 찬 칸과 상세 목록에서는 그날의 시각도 필요하다.
function resetTime(ms: number, now: number) {
  const short = moment(ms, now, language);
  if (/\d\d:\d\d$/.test(short)) return short;
  const date = new Date(Math.round((now + ms) / minute) * minute);
  const pad = (n: number) => String(n).padStart(2, '0');
  return short + ' ' + pad(date.getHours()) + ':' + pad(date.getMinutes());
}

function spoken(at: string) {
  return language === 'ko' ? at.replace(/(\d\d):(\d\d)/, (_, h, m) => format(+m ? 'sayMinute' : 'sayHour', { h: +h, m: +m })) : at;
}

// 이름과 큰 숫자 아래의 기준선은 세 칸이 공유한다. 시간 경과로 문구가 바뀌어도 입력과 초점은 유지한다.
export function agentFace() {
  const title = span('agent-name'), value = span('agent-value'), unit = span('agent-unit');
  const fill = span(), gauge = span('agent-gauge', fill);
  const cycle = span('agent-cycle'), secondary = span(), old = span('agent-age');
  const other = span('agent-other', secondary, ' ', old);
  const face = span('key-face agent-face', span('agent-top', title, icon('warning')), ' ', span('agent-reading', value, unit), gauge, ' ', cycle, ' ', other);
  face.ariaHidden = 'true';
  let previous = '';
  let lastAgent: AgentUsage | undefined, next = 0, lastLang = language;
  function update(agent: AgentUsage, passed: number) {
    if (lastAgent === agent && lastLang === language && passed < next) return;
    const { level, main, limits, stale, ageMs } = usage(agent, passed);
    lastAgent = agent;
    lastLang = language;
    const now = Date.now();
    // 한도의 만료·확인 나이·현지 자정 전에는 같은 시각 문자열을 다시 만들지 않는다.
    next = passed + Math.min(minute - now % minute, minute - (ageMs ?? 0) % minute,
      ...limits.map(l => l.leftMs ?? minute));
    const at = main?.leftMs == null ? '' : resetTime(main.leftMs, now);
    const expired = stale && ageMs !== null ? age(ageMs, true) : '';
    const signature = [language, agent.name, level, main?.minutes, main?.used, at, expired, ...limits.map(l => [l.minutes,l.model,l.used])].join('/');
    if (previous === signature) return;
    previous = signature;
    put(title, agent.name);
    face.dataset.level = level;
    face.classList.toggle('old', stale);
    if (!main || level === 'unknown') {
      put(value, tr('usageUnknown')); put(unit, ''); put(cycle, ''); put(secondary, ''); put(old, '');
      return agent.name + ', ' + tr('usageUnknown');
    }
    const full = level === 'full';
    const parts = at.match(/^(?:(.+) )?(\d\d:\d\d)$/);
    const date = parts?.[1], mainText = full ? parts?.[2] || at || tr('atLimit') : String(main.used);
    const short = main.leftMs === null ? '' : moment(main.leftMs, now, language);
    const reset = full ? (!at ? tr('resetUnknown') : date || tr('today')) : short ? format('resetAt', { time: short }) : '';
    const second = limits.find(l => l !== main && !l.model);
    put(value, mainText);
    put(unit, full ? at ? tr('resets') : '' : '%');
    fill.style.width = main.used + '%';
    put(cycle, [name(main), reset].filter(Boolean).join(' · '));
    put(secondary, second ? name(second) + ' ' + second.used + '%' : '');
    put(old, expired);
    const status = full ? tr('atLimit') : level === 'near' ? tr('nearLimit') : '';
    // 이름 다음에는 눈에 보이는 값과 두 번째 한도까지 같은 순서로 읽는다.
    return [agent.name, mainText + unit.textContent, cycle.textContent, secondary.textContent, expired, status,
      full && at && format('resetAt', { time: spoken(at) })].filter(Boolean).join(', ');
  }
  return { face, update };
}

export function agentAt(ctx: Session, slot: Slot): AgentUsage {
  const id = slot.actionId!.slice(6);
  return ctx.state.agents?.find(a => a.id === id) ?? { id, name: tx(slot.label), ageMs: null, limits: [] };
}

function currentPack(s: Session['state']) {
  return canUseKeys(s) && !s.deck.home && !s.deck.away && !s.edit.active ? s.deck.app?.pack : null;
}

// 키와 독 사이의 공간을 건드리지 않도록 높이는 고정한다. 수치가 바뀌어도 버튼과 초점은 유지한다.
export function agentBar(ctx: Session) {
  const button = btn('', () => ctx.show('agents'), '', 'agent-bar');
  button.hidden = true;
  button.setAttribute('aria-haspopup', 'dialog');
  let next = Infinity;
  let last: { id: string; pack: string; lang: typeof language; agents: typeof ctx.state.agents } | undefined;

  function update() {
    const s = ctx.state, d = s.deck, id = s.route.target;
    const pack = currentPack(s);
    const passed = ctx.age('agents');
    button.disabled = d.pending;
    if (last && last.id === id && last.pack === pack && last.lang === language && last.agents === s.agents && passed < next) return;
    const list = pack && id ? appAgents(pack, id, s.agents ?? []) : [];
    last = pack && id ? { id, pack, lang: language, agents: s.agents } : undefined;
    if (!list.length) {
      if (!button.hidden) { button.hidden = true; button.replaceChildren(); }
      next = Infinity;
      return;
    }
    const { items, due, multi } = usageCells(list, passed);
    button.hidden = false;
    button.classList.toggle('multiple', multi);
    // 보이는 글이 그대로 단추 이름이다. 도움말은 이름과 따로 읽는다.
    button.ariaDescription = tr('agentDetails');
    button.replaceChildren(span('usage-label', tr('usageTitle')), ' ', ...items, icon('chevron'));
    next = passed + due;
  }
  return { button, update, tick() { if (!button.hidden && ctx.age('agents') >= next) update(); } };
}

// 다른 컴퓨터의 값을 참고하는 경우에는 출처를 함께 보여 준다.
export function agentsView(ctx: Session) {
  const list = stack();
  list.classList.add('agent-list');
  const now = Date.now(), passed = ctx.age('agents');
  // 마지막 확인과 남은 시간이 분 단위로 달라지는 순간에만 상세 목록을 다시 만든다.
  let due = minute - now % minute;
  const { agents = [], route } = ctx.state;
  const related = route.target ? appAgents(currentPack(ctx.state), route.target, agents) : [];
  const first = new Set(related.map(a => a.id));
  const sorted = [...agents].sort((a, b) => Number(first.has(b.id)) - Number(first.has(a.id)));
  if (related.length && related.every(a => a.ageMs === null)) list.append(note(tr('usageHelp')));
  for (const agent of sorted) {
    const { limits, ageMs, stale } = usage(agent, passed);
    if (ageMs !== null) due = Math.min(due, minute - ageMs % minute);
    const source = agent.hostId && agent.hostId !== route.target && ctx.host(agent.hostId);
    const header = div('agent-heading', heading(agent.name),
      source && note(format('usageSource', { host: source.name })), ageMs !== null && note(age(ageMs, stale)));
    const rows = group();
    if (!limits.length || ageMs === null) rows.append(line(note(tr('usageUnknown'))));
    else for (const limit of limits) {
      const at = limit.leftMs === null ? '' : resetTime(limit.leftMs, now);
      if (limit.leftMs !== null) due = Math.min(due, limit.leftMs % minute || minute);
      const until = limit.leftMs === null ? tr('resetUnknown') : left(limit.leftMs);
      const reset = at && format('resetAt', { time: at });
      const percent = bold(limit.used + '%');
      percent.title = format('usageSummary', { cycle: name(limit), n: limit.used });
      const row = line(span('agent-period', name(limit)), percent, span('agent-reset', reset), span('note', until));
      if (limit.used >= 100) row.classList.add('at-limit');
      rows.append(row);
    }
    list.append(header, rows);
  }
  if (!list.childElementCount) list.append(note(tr('usageUnknown')));
  return { list, next: passed + due };
}
