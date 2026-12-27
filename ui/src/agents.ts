import type { AgentLimit, AgentUsage, Slot } from '../../contract/deck-ui.ts';
import { bold, div, group, heading, line, note, put, span, stack } from './dom.ts';
import { icon } from './icons.ts';
import type { Session } from './session.ts';
import { language, tr, tx } from './strings.ts';
import { limitName, moment, usage } from './usage.ts';

const minute = 60_000;
const say = (ko: string, en: string) => language === 'ko' ? ko : en;
const name = (limit: AgentLimit) => tx(limitName(limit));
export const isAgent = (slot: Slot) => !!slot.actionId?.startsWith('agent:');

function age(ms: number, tile = false) {
  const n = Math.floor(ms / minute);
  if (n < 1) return say('방금 확인', 'Just checked');
  const h = Math.floor(n / 60);
  const when = h ? say(h + '시간 전', h + 'h ago') : say(n + '분 전', n + 'm ago');
  return tile ? say(when + ' 값', when) : say(when + ' 확인', 'Checked ' + when);
}

function left(ms: number) {
  const n = Math.ceil(ms / minute), d = Math.floor(n / 1440), h = Math.floor(n % 1440 / 60), m = n % 60;
  const text = [d && say(d + '일', d + 'd'), h && say(h + '시간', h + 'h'), !d && m && say(m + '분', m + 'm')].filter(Boolean).join(' ');
  return say(text + ' 남음', text + ' left');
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
  return language === 'ko' ? at.replace(/(\d\d):(\d\d)/, (_, h, m) => Number(h) + '시' + (Number(m) ? ' ' + Number(m) + '분' : '')) : at;
}

// 이름과 큰 숫자 아래의 기준선은 세 칸이 공유한다. 시간 경과로 문구가 바뀌어도 입력과 초점은 유지한다.
export function agentFace() {
  const title = span('agent-name'), value = span('agent-value'), unit = span('agent-unit');
  const fill = span(), gauge = span('agent-gauge', fill);
  const cycle = span('agent-cycle'), secondary = span(), old = span('agent-age');
  const other = span('agent-other', secondary, old);
  const face = span('key-face agent-face', span('agent-top', title, icon('warning')), span('agent-reading', value, unit), gauge, cycle, other);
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
    const reset = full ? (!at ? tr('resetUnknown') : date || tr('today')) : short ? say(short + '에 초기화', 'Resets ' + short) : '';
    const second = limits.find(l => l !== main && !l.model);
    put(value, mainText);
    put(unit, full ? at ? say('에 풀림', 'Resets') : '' : '%');
    fill.style.width = main.used + '%';
    put(cycle, [name(main), reset].filter(Boolean).join(' · '));
    put(secondary, second ? name(second) + ' ' + second.used + '%' : '');
    put(old, expired);
    const status = full ? tr('atLimit') : level === 'near' ? tr('nearLimit') : '';
    return [agent.name, say(name(main) + ' 한도 ' + main.used + '% 사용', name(main) + ' limit ' + main.used + '% used'),
      status, at && say(spoken(at) + '에 초기화', 'Resets ' + at), expired].filter(Boolean).join(', ');
  }
  return { face, update };
}

export function agentAt(ctx: Session, slot: Slot): AgentUsage {
  const id = slot.actionId!.slice(6);
  return ctx.state.agents?.find(a => a.id === id) ?? { id, name: tx(slot.label), ageMs: null, limits: [] };
}

// 컴퓨터가 달라져도 같은 계정이다. 모델별 한도는 이 목록에만 싣는다.
export function agentsView(ctx: Session) {
  const list = stack();
  list.classList.add('agent-list');
  const now = Date.now(), passed = ctx.age('agents');
  // 마지막 확인과 남은 시간이 분 단위로 달라지는 순간에만 상세 목록을 다시 만든다.
  let due = minute - now % minute;
  for (const agent of ctx.state.agents ?? []) {
    const { limits, ageMs, stale } = usage(agent, passed);
    if (ageMs !== null) due = Math.min(due, minute - ageMs % minute);
    const header = div('agent-heading', heading(agent.name), ageMs !== null && note(age(ageMs, stale)));
    const rows = group();
    if (!limits.length || ageMs === null) rows.append(line(note(tr('usageUnknown'))));
    else for (const limit of limits) {
      const at = limit.leftMs === null ? '' : resetTime(limit.leftMs, now);
      if (limit.leftMs !== null) due = Math.min(due, limit.leftMs % minute || minute);
      const until = limit.leftMs === null ? tr('resetUnknown') : left(limit.leftMs);
      const reset = at && say(at + '에 초기화', 'Resets ' + at);
      const percent = bold(limit.used + '%');
      const row = line(span('agent-period', name(limit)), percent, span('agent-reset', reset), span('note', until));
      if (limit.used >= 100) row.classList.add('at-limit');
      rows.append(row);
    }
    list.append(header, rows);
  }
  if (!list.childElementCount) list.append(note(tr('usageUnknown')));
  return { list, next: passed + due };
}
