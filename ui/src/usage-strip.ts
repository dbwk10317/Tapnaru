import './usage-strip.css';
import type { AgentUsage } from '../../contract/deck-ui.ts';
import { bold, span } from './dom.ts';
import { icon } from './icons.ts';
import { ago, format, language, tr, tx } from './strings.ts';
import { limitName, moment, usage } from './usage.ts';

const minute = 60_000;
export function age(ms: number, tile = false) {
  const n = Math.floor(ms / minute);
  if (n < 1) return tr('justChecked');
  const when = ago(ms);
  return tile ? when : format('checkedAgo', { time: when });
}

// 태블릿과 컴퓨터 양쪽에서 같은 주기와 비율, 지난 값 표식을 쓴다.
export function usageCells(list: AgentUsage[], passed: number) {
  const now = Date.now(), multi = list.length > 1;
  let due = minute - now % minute;
  const items = list.map(agent => {
    const { main, limits, ageMs, level, stale } = usage(agent, passed);
    const cell = span('agent-stat', bold(agent.name), ' ');
    cell.dataset.level = level;
    if (!main || ageMs === null) {
      cell.append(span('agent-missing', tr('usageUnknown')));
      return cell;
    }
    due = Math.min(due, minute - ageMs % minute, ...limits.map(l => l.leftMs ?? minute));
    const fill = span();
    fill.style.width = main.used + '%';
    const cycle = span('usage-period', tx(limitName(main)));
    const reset = main.leftMs === null ? '' : format('resetAt', { time: moment(main.leftMs, now, language) });
    cell.append(cycle, ' ', span('agent-percent', stale && multi && icon('clock'), main.used + '%'), span('agent-meter', fill));
    if (reset && !stale) cell.title = reset;
    if (stale) {
      cell.dataset.stale = '';
      const past = span('agent-past', age(ageMs, true));
      // 여러 명을 좁은 폭에 나란히 표시해 시계만 보일 때도 확인 시각을 읽어 준다.
      past.ariaHidden = 'true';
      cell.append(' ', past, span('sr', age(ageMs)));
    } else if (reset) cell.append(' ', span('agent-when', reset));
    const other = !multi && limits.find(l => l !== main && !l.model);
    if (other) cell.append(' ', span('agent-extra', tx(limitName(other)) + ' ' + other.used + '%'));
    return cell;
  });
  return { items, due, multi };
}
