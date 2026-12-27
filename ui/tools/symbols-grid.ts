import { glyphs } from '../src/paths.ts';
import { shared, tools } from '../src/symbols/index.ts';

export const toolbar = [...new Set([
  'library', 'clock', 'edit', 'settings', 'windows', 'capture',
  ...Object.keys(shared), ...Object.keys(tools), ...Object.keys(glyphs),
])];

// 가로선의 y, 세로선의 x가 반 칸만 빗나가도 양쪽 픽셀에 걸린다.
// 열린 선의 끝도 검사한다. 곡선의 제어점과 사선에는 정수 제한이 없다.
export function offGrid(d: string, stroke: boolean) {
  const edges: string[] = [];
  for (const path of d.match(/M[^M]+/g) ?? []) {
    const ops = path.match(/[A-Z][^A-Z]*/g)!;
    const open = stroke && !path.endsWith('Z');
    let x = 0, y = 0, ox = 0, oy = 0;
    for (const [i, part] of ops.entries()) {
      const op = part[0]!;
      const args = part.slice(1).trim().split(/ +/).map(Number);
      const u = op === 'Z' ? ox : op === 'V' ? x : args.at(op === 'H' ? -1 : -2)!;
      const v = op === 'Z' ? oy : op === 'H' ? y : args.at(-1)!;
      if (op === 'M') { ox = u; oy = v; }
      if ('LHVZ'.includes(op) && (x !== u || y !== v) && (x === u || y === v)) {
        const checks = [x === u ? x : y];
        if (open && i === 1) checks.push(x, y);
        if (open && i === ops.length - 1) checks.push(u, v);
        if (!checks.every(Number.isInteger)) edges.push('M' + x + ' ' + y + part);
      }
      x = u;
      y = v;
    }
  }
  return edges;
}
