import type { HostMetrics } from '../../contract/deck-ui.ts';
import { named, svg } from './dom.ts';
import { tr } from './strings.ts';

export const amount = (n: number | null | undefined, unit = '%') => n == null ? '—' : n + unit;
export const memory = (used: number | null, total: number | null) => used == null ? '—' : used + (total === null ? '' : ' / ' + total) + ' GB';

export function chart(m?: HostMetrics) {
  const graph = svg('svg');
  graph.classList.add('graph'); graph.setAttribute('viewBox', '0 0 260 66'); graph.setAttribute('preserveAspectRatio', 'none');
  graph.setAttribute('role', 'img'); named(graph, tr('charts'));
  const path = svg('path'), base = svg('path');
  graph.append(base, path);
  if (m) plot(graph, m.history[m.lead]);
  return graph;
}
export function plot(graph: SVGSVGElement, samples: (number | null)[]) {
  const path = graph.lastElementChild!, base = graph.firstElementChild!;
  let d = '', area = '', origin = '', x = 0;
  for (let i = 0; i <= samples.length; i++) {
    const v = samples[i];
    if (v == null) {
      if (origin) area += 'L' + x + ' 66H' + origin + 'Z';
      origin = ''; continue;
    }
    x = +(258 * (i + 60 - samples.length) / 59 + 1).toFixed(1);
    const point = (origin ? 'L' : 'M') + x + ' ' + (64 - v * .62).toFixed(1);
    d += point; area += point;
    if (!origin) origin = String(x);
  }
  if (path.getAttribute('d') !== d) {
    path.setAttribute('d', d);
    base.setAttribute('d', area);
  }
}
