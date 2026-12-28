import table from '../../contract/agents.json' with { type: 'json' };
import { format, translated, word } from './strings.ts';
import type { AgentLimit, AgentUsage, Lang, Text } from '../../contract/deck-ui.ts';

// 에이전트 사용량을 그리기 전에 시간을 반영한다. 무엇을 크게 보일지, 언제부터 급한지는 여기서만 정한다.

const NEAR = 80, STALE = 30 * 60_000, MINUTE = 60_000, DAY = 24 * 60 * MINUTE;

// 앱은 컴퓨터가 보고한 팩으로만 구별한다. 다른 컴퓨터의 한도를 현재 앱의 값으로 보여 주지 않는다.
export function appAgents(pack: string | null | undefined, hostId: string, agents: readonly AgentUsage[]): AgentUsage[] {
  if (!pack || !Object.hasOwn(table.decks, pack)) return [];
  return table.decks[pack as keyof typeof table.decks].map(id =>
    agents.find(a => a.id === id && (!a.hostId || a.hostId === hostId)) ??
    { id, name: table.agents.find(a => a.id === id)!.name, ageMs: null, limits: [] });
}

export function namedAgents(readings: readonly Omit<AgentUsage, 'hostId' | 'name'>[]): AgentUsage[] {
  return table.agents.flatMap(({ id, name }) => {
    const reading = readings.find(a => a.id === id);
    return reading ? [{ ...reading, name }] : [];
  });
}

export interface Usage {
  /** 큰 눈금에 놓을 한도. 가장 많이 쓴 것이고, 같으면 더 오래 기다려야 하는 쪽이다. 알 수 없으면 null */
  main: AgentLimit | null;
  limits: AgentLimit[];
  /** near는 80부터, full은 막힌 것이다. */
  level: 'calm' | 'near' | 'full' | 'unknown';
  /** 오래전에 읽은 값이다. 흐리게 두고 얼마나 지났는지 적는다. */
  stale: boolean;
  ageMs: number | null;
}

/** 상태를 받은 뒤 passedMs가 흐른 지금의 모습 */
export function usage(agent: AgentUsage, passedMs: number): Usage {
  const limits = agent.limits.map(l => l.leftMs === null ? l : l.leftMs > passedMs ? { ...l, leftMs: l.leftMs - passedMs } : { ...l, used: 0, leftMs: null });
  const wait = (l: AgentLimit) => l.leftMs ?? 0;
  const main = limits.filter(l => l.model === null).reduce<AgentLimit | null>((a, b) => !a || b.used > a.used || b.used === a.used && wait(b) > wait(a) ? b : a, null);
  const ageMs = agent.ageMs === null ? null : agent.ageMs + passedMs;
  return {
    main, limits, ageMs, stale: ageMs !== null && ageMs >= STALE,
    level: !main || ageMs === null ? 'unknown' : main.used >= 100 ? 'full' : main.used >= NEAR ? 'near' : 'calm',
  };
}

/** 한도의 이름. 다시 차는 주기로 부른다. */
export function limitName(l: AgentLimit): Text {
  const n = l.minutes, own = l.model ? l.model + ' ' : '';
  const [divisor, unit] = n % 43200 === 0 ? [43200, 'month'] : n % 10080 === 0 ? [10080, 'week']
    : n % 1440 === 0 ? [1440, 'day'] : n % 60 === 0 ? [60, 'hour'] : [1, 'minute'];
  const count = n / divisor, key = unit + (count === 1 && divisor > 1 ? 'Cycle' : 'sCycle');
  return translated(lang => own + format(key, { n: count }, lang));
}

/**
 * 다시 차는 때를 시계로 적는다. 오늘이면 시각만, 내일이면 '내일', 한 주 안이면 요일, 그 뒤면 날짜다.
 * 남은 시간은 보낼 때마다 조금씩 어긋나므로 가까운 분으로 맞춘다. 그러지 않으면 15:49와 15:50을 오간다.
 */
export function moment(leftMs: number, now: number, lang: Lang): string {
  const at = new Date(Math.round((now + leftMs) / MINUTE) * MINUTE), today = new Date(now);
  const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((midnight(at) - midnight(today)) / DAY);
  const clock = `${String(at.getHours()).padStart(2, '0')}:${String(at.getMinutes()).padStart(2, '0')}`;
  const say = (o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat(lang, o).format(at);
  return days <= 0 ? clock : days === 1 ? `${word('tomorrow', lang)} ${clock}` : days < 7 ? `${say({ weekday: 'short' })} ${clock}` : say({ month: lang === 'ko' ? 'long' : 'short', day: 'numeric' });
}
