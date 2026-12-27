import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import registry from '../../contract/icons.json' with { type: 'json' };
import { offGrid, toolbar as tools } from '../tools/symbols-grid.ts';
import { glyphs } from '../src/paths.ts';
import { inks } from '../src/symbols/form.ts';
import { models, shared, tools as auxiliary } from '../src/symbols/index.ts';
import { symbols, symbolName } from '../src/words/symbols.ts';

const ids = Object.keys(registry.icons);
const shapes = { ...models, ...auxiliary };

test('계약의 모든 기호와 한국어·영어 이름이 한 벌이다', () => {
  const required = ids.toSorted();
  assert.ok(required.length >= 289);
  assert.deepEqual(Object.keys(models).sort(), required);
  assert.deepEqual(Object.keys(symbols).sort(), required.map(id => 'symbol.' + id));
  for (const id of required) {
    for (const lang of ['ko', 'en'] as const) assert.ok(symbolName(id, lang)?.trim(), id + ' ' + lang);
  }
});

const commands = /^M[QTSCLMHVZ0-9 .-]+$/;
test('빛과 유리만 쓰며 색·외부 참조·중복 모양이 없다', () => {
  assert.deepEqual(inks, ['light', 'pane', 'edge', 'sheen']);
  for (const ref of Object.values(shared)) assert.ok(Object.hasOwn(models,ref), ref);
  const seen = new Map<string,string>();
  for (const [id, model] of Object.entries(shapes)) {
    const holes = new Set(model.map(p => p[3]).filter(Boolean));
    assert.ok(holes.size <= 1 && model.length + holes.size*2 <= 10, id + ' 요소 수');
    assert.ok(model.some(([ink]) => ink === 'light'), id);
    for (const part of model) {
      const [ink, d, w, cut] = part;
      assert.ok(inks.includes(ink), id + ' ' + ink);
      assert.ok(part.length <= 4 && (w === undefined || (w === 8 && ink === 'light')), id);
      assert.match(d, commands, id + ' ' + d);
      if (!w && ink !== 'edge') assert.ok(d.split('M').slice(1).every(path => path.endsWith('Z')), id + ' 열린 면');
      if (cut) {
        assert.match(cut, commands, id);
        assert.ok(cut.split('M').slice(1).every(path => path.endsWith('Z')), id);
      }
    }
    const shape = JSON.stringify(model.map(([ink,d,w,cut]) =>
      [ink, d.replace(/ +/g, ' '), w, cut]).sort());
    assert.equal(seen.get(shape), undefined, id + ' 중복 ' + seen.get(shape));
    seen.set(shape,id);
  }
});

// 제어점이 경계 밖에 있을 때만 곡선을 반으로 나눠 실제로 넘어가는지 확인한다.
function bounded(points: number[], low: number, high: number, depth = 0): boolean {
  if (points.every(v => v >= low - 1e-7 && v <= high + 1e-7)) return true;
  if (depth > 20 || points[0]! < low || points[0]! > high || points.at(-1)! < low || points.at(-1)! > high) return false;
  const a = [points[0]!], z = [points.at(-1)!];
  while (points.length > 1) {
    points = points.slice(1).map((v, i) => (v + points[i]!) / 2);
    a.push(points[0]!);
    z.unshift(points.at(-1)!);
  }
  return bounded(a, low, high, depth + 1) && bounded(z, low, high, depth + 1);
}

function inside(d: string, width: number, side: number, origin = 0) {
  const tokens = d.match(/[A-Z]|-?\d*\.?\d+/g)!;
  let i = 0, ox = 0, oy = 0, x = 0, y = 0, hx = 0, hy = 0, prev = '';
  const num = () => Number(tokens[i++]);
  const fits = (points: number[]) => points.every(Number.isFinite) && bounded(points, origin + width/2, origin + side - width/2);
  while (i < tokens.length) {
    const op = tokens[i++]!;
    if (!/^[MLHVZCSQT]$/.test(op)) return false;
    const xs = [x], ys = [y];
    if (op === 'S' || op === 'T') {
      const reflect = (op === 'S' ? 'CS' : 'QT').includes(prev);
      xs.push(reflect ? 2*x - hx : x);
      ys.push(reflect ? 2*y - hy : y);
    }
    if (op === 'C') { xs.push(num()); ys.push(num()); }
    if ('CSQ'.includes(op)) { xs.push(num()); ys.push(num()); }
    if (op === 'Z') { x = ox; y = oy; }
    else {
      if (op !== 'V') x = num();
      if (op !== 'H') y = num();
      if (op === 'M') {
        if (!fits([x]) || !fits([y])) return false;
        ox = x;
        oy = y;
        prev = op;
        continue;
      }
    }
    hx = xs.at(-1)!;
    hy = ys.at(-1)!;
    prev = op;
    if (!fits([...xs, x]) || !fits([...ys, y])) return false;
  }
  return true;
}

test('둥근 끝과 굵기까지 키는 108, 도구는 24 격자 안에 든다', () => {
  for (const [id, model] of Object.entries(shapes)) {
    for (const [ink,d,w] of model) {
      const width = ink==='pane' || ink==='edge' ? 2 : w ?? 0;
      assert.ok(inside(d,width,108,-4), id + ' ' + d);
    }
  }
  for (const [id, spec] of Object.entries(glyphs)) {
    assert.ok(spec.some(Boolean) && spec.length <= 2, id);
    for (const [i, d] of spec.entries()) if (d) {
      assert.match(d, commands, id + ' ' + d);
      assert.ok(inside(d, i === 0 ? 2 : 0, 24), id + ' ' + d);
    }
  }
});

test('가로세로 획과 면의 경계가 정수 격자에 맞는다', () => {
  for (const [id, model] of Object.entries(shapes)) {
    for (const [ink, d, w] of model) assert.deepEqual(offGrid(d, !!w || ink === 'edge'), [], id);
  }
  for (const [id, spec] of Object.entries(glyphs)) {
    for (const [i,d] of spec.entries()) if (d) assert.deepEqual(offGrid(d, i === 0), [], id);
  }
});

const ui = fileURLToPath(new URL('../', import.meta.url));
function python() {
  if (process.env.PLAYWRIGHT_PYTHON) return process.env.PLAYWRIGHT_PYTHON;
  // 원본과 작업 사본, 합쳐서 빌드하는 경로의 깊이가 다르다.
  for (let dir = ui; dirname(dir) !== dir; dir = dirname(dir)) {
    const candidate = join(dir, 'tools/python/.venv/Scripts/python.exe');
    if (existsSync(candidate)) return candidate;
  }
  return 'python';
}

// 빈 여백은 분모에서 빼고, 두 면의 농도를 유지한 채 픽셀별 차이를 구한다.
function difference(a: Uint8Array, b: Uint8Array) {
  let delta = 0, total = 0;
  for (let p = 0; p < a.length; p++) {
    delta += Math.abs(a[p]! - b[p]!);
    total += Math.max(a[p]!, b[p]!);
  }
  return delta / total;
}

test('Chrome에서 28px로 겹쳐 그려도 서로 다른 기호가 구별된다', () => {
  const result = spawnSync(python(), ['-X', 'utf8', 'tools/symbols.py', '--masks'], {
    cwd: ui, env: { ...process.env, SYMBOLS_NODE: process.execPath }, timeout: 30000, windowsHide: true,
  });
  assert.equal(result.status, 0, result.error?.message || result.stderr?.toString());
  const pixels = 28 * 28 * 2;
  assert.equal(result.stdout.length, (ids.length + tools.length) * pixels);
  let offset = 0;
  for (const [group, minimum] of [[ids, .18], [tools, .15]] as const) {
    const samples = group.map((_, i) => result.stdout.subarray(offset + i*pixels, offset + (i+1)*pixels));
    offset += group.length * pixels;
    const similar: string[] = [];
    let closest = 1, names = '';
    for (const [i, a] of samples.entries()) {
      assert.ok(a.some(v => v > 230), group[i] + '에 온전한 주획이 없다');
      for (let j = 0; j < i; j++) {
        const b = samples[j]!;
        // 유리 대상이 같은 탭·창은 불투명한 동작만 따로 비교하고 두 값 모두 기록한다.
        const whole = difference(a.subarray(0,pixels/2),b.subarray(0,pixels/2));
        const action = difference(a.subarray(pixels/2),b.subarray(pixels/2));
        if (whole < closest) { closest = whole; names = group[i] + ' / ' + group[j]; }
        if (whole < .10 || (whole < minimum && action < minimum)) {
          similar.push(group[i] + ' / ' + group[j] + ' ' + whole.toFixed(3) + ' ' + action.toFixed(3));
        }
      }
    }
    if (process.env.SYMBOLS_REVIEW) console.log(group.length, names, closest.toFixed(4));
    assert.deepEqual(similar, []);
  }
});
