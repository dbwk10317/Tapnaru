import type { HostMetrics } from '../../contract/deck-ui.ts';
import { bold, div, el, named, put, span } from './dom.ts';
import { icon } from './icons.ts';
import { amount, chart, memory, plot } from './metrics.ts';
import { lockedHost } from './route.ts';
import type { Session } from './session.ts';
import { ago, tr } from './strings.ts';

// 부하는 같은 범위와 시간축에 놓는다. 그래프와 눈금은 값이 없는 초를 당겨 붙이지 않는다.
function trend(sensor: 'cpu' | 'gpu') {
  const label = sensor.toUpperCase();
  const value = bold(''), unit = span('percent'), heat = span('heat');
  const stats = div('trend-stats', span(), span());
  const graph = chart(), point = span('endpoint');
  const axis = div('axis', span('', '100'), span('', '50'), span('', '0'));
  const start = span(), end = span();
  const time = div('time-axis', start, end);
  axis.ariaHidden = time.ariaHidden = point.ariaHidden = 'true';
  const frame = div('trace', axis, div('trace-plot', graph, point), time);
  const head = div('trend-head', el('h2', '', label), heat);
  const node = el('section', 'instrument trend ' + sensor, head, div('trend-data', div('reading', value, unit), stats), frame);
  function update(m: HostMetrics) {
    const series = m.history[sensor], now = m[sensor];
    const valid = series.filter((v): v is number => v != null);
    node.hidden = now == null && !valid.length;
    if (node.hidden) return;
    const avg = valid.length ? Math.round(valid.reduce((a, b) => a + b) / valid.length) : null;
    put(value, amount(now, ''));
    put(unit, now == null ? '' : '%');
    heat.hidden = sensor !== 'gpu' || m.temp == null;
    if (!heat.hidden) put(heat, amount(m.temp, ' °C'));
    put(stats.firstElementChild!, tr('loadAverage') + ' ' + amount(avg));
    put(stats.lastElementChild!, tr('loadPeak') + ' ' + amount(valid.length ? Math.max(...valid) : null));
    named(graph, label + ' · ' + tr('charts'));
    plot(graph, series);
    const last = series.at(-1);
    point.hidden = last == null;
    if (last != null) point.style.top = (100 - last) + '%';
    put(start, tr('lastMinute'));
  }
  return { node, end, update };
}

function capacity(kind: 'ram' | 'vram' | 'disk') {
  const title = el('h2'), detail = span('capacity-detail'), value = bold('');
  const dial = div('dial', value);
  const node = el('section', 'instrument capacity ' + kind, div('capacity-data', title, detail), dial);
  function update(used: number | null, total: number | null) {
    node.hidden = used == null;
    if (node.hidden) return;
    const pct = used != null && total != null && total > 0 ? Math.min(100, Math.max(0, Math.round(used / total * 100))) : null;
    put(title, kind === 'disk' ? tr('storage') : kind.toUpperCase());
    put(detail, kind === 'disk' ? tr('spaceFree').replace('{n}', String(100 - pct!)) : memory(used, total));
    put(value, amount(pct));
    dial.style.setProperty('--used', (pct ?? 0) + '%');
  }
  return { node, update };
}

/** 잠긴 컴퓨터 한 대의 측정값만 쓴다. 이전 앱·작업·재생 정보나 입력 동작을 가져오지 않는다. */
export function createDashboard(ctx: Session) {
  const status = span(), age = span('reading-age');
  const header = div('lock-status', icon('lock'), status, age);
  const cpu = trend('cpu'), gpu = trend('gpu');
  const ram = capacity('ram'), vram = capacity('vram'), disk = capacity('disk');
  const trends = div('trends', cpu.node, gpu.node);
  const capacities = div('capacities', ram.node, vram.node, disk.node);
  const empty = div('instrument no-readings', icon('scopes'), bold(''), span());
  const panel = el('section', 'dashboard', trends, capacities, empty);
  panel.hidden = header.hidden = true;
  function tick() {
    const id = lockedHost(ctx.state);
    if (!id || panel.hidden) return;
    const measured = ctx.state.monitor.hosts[id]?.ageMs;
    const delay = measured == null ? 0 : measured + ctx.age('monitor');
    const stale = delay >= 3000 && !!empty.hidden;
    panel.classList.toggle('stale', stale);
    put(age, stale ? tr('stale') + ' · ' + ago(delay) : '');
    for (const t of [cpu, gpu]) put(t.end, tr(stale ? 'chartLast' : 'chartNow'));
  }
  function paint() {
    const id = lockedHost(ctx.state);
    header.hidden = panel.hidden = !id;
    if (!id) return;
    put(status, tr('lockStatus'));
    named(panel, tr('monitor'));
    const m = ctx.state.monitor.hosts[id];
    if (m?.ageMs != null) {
      cpu.update(m); gpu.update(m);
      ram.update(m.ramUsed, m.ramTotal); vram.update(m.vramUsed, m.vramTotal); disk.update(m.diskUsed, 100);
    }
    trends.hidden = m?.ageMs == null || cpu.node.hidden && gpu.node.hidden;
    capacities.hidden = m?.ageMs == null || ram.node.hidden && vram.node.hidden && disk.node.hidden;
    empty.hidden = !trends.hidden || !capacities.hidden;
    if (!empty.hidden) {
      put(empty.children[1]!, tr('noSample'));
      put(empty.lastElementChild!, tr('shareReadings'));
    }
    tick();
  }
  return { header, panel, paint, tick };
}
