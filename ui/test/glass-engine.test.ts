import { test } from 'node:test';
import assert from 'node:assert/strict';
import { stale, view } from '../src/glass/engine.ts';
import { unpack } from '../src/glass/map.ts';
import { box, number, seconds } from '../src/glass/read.ts';
import { STRIDE } from '../src/glass/shader.ts';
import { Spring } from '../src/glass/spring.ts';

const near = (a: number, b: number, gap = 1e-6) => assert.ok(Math.abs(a - b) <= gap, `${a} ≠ ${b}`);

test('용수철은 프레임을 어떻게 나눠도 같은 자리를 지난다', () => {
  for (const damping of [.6, .82, 1]) for (const response of [.12, .36, .8]) {
    const once = new Spring(0), often = new Spring(0);
    once.to = often.to = 1;
    once.step(.1, response, damping, 0);
    for (let i = 0; i < 40; i++) often.step(.0025, response, damping, 0);
    near(once.x, often.x); near(once.v, often.v, 1e-4);
  }
});
test('감쇠가 1이면 넘치지 않고, 화면이 쓰는 감쇠에서는 2% 안쪽으로만 넘친다', () => {
  for (const [damping, limit] of [[1, 1], [.82, 1.02], [.86, 1.02]] as const) {
    const s = new Spring(0);
    let peak = 0;
    s.to = 1;
    for (let i = 0; i < 2000 && s.step(1 / 480, .36, damping); i++) peak = Math.max(peak, s.x);
    assert.ok(peak <= limit, `${damping} ${peak}`);
    assert.equal(s.x, 1); assert.equal(s.v, 0);
  }
});
test('멈춘 용수철은 일하지 않고, 오래 멈춰 있다 돌아와도 바로 제자리다', () => {
  const s = new Spring(3);
  assert.equal(s.step(.016, .3, 1), false);
  s.to = 7;
  assert.equal(s.step(30, .3, .82), false);
  assert.equal(s.x, 7);
  s.to = 0;
  assert.equal(s.step(0, .3, .82), true);            // 시간이 흐르지 않았으면 그대로다
  assert.equal(s.x, 7);
});
test('가는 도중에 목적지가 바뀌어도 자리와 빠르기가 이어진다', () => {
  const s = new Spring(0);
  s.to = 1;
  for (let i = 0; i < 6; i++) s.step(1 / 90, .3, .82);
  const { x, v } = s;
  s.to = -2;
  s.step(1e-6, .3, .82);
  near(s.x, x, 1e-4); near(s.v, v, .01);
});

const image = (w: number, h: number, light: (x: number, y: number) => number) => {
  const out = new Uint8ClampedArray(w * h * 4);
  for (let y = 0, p = 0; y < h; y++) for (let x = 0; x < w; x++, p += 4) {
    const v = Math.round(light(x, y) * 65535);
    out.set([v >> 8, v & 255, 0, 255], p);
  }
  return out;
};
test('빛의 지도를 16비트 그대로 읽고, 어떤 크기에서도 축소판의 끝까지 만든다', () => {
  for (const [w, h] of [[1, 1], [2, 1], [1, 7], [5, 3], [8, 8], [13, 6]] as const) {
    const m = unpack(image(w, h, (x, y) => (x + y * w) / (w * h)), w, h);
    near(m.levels[0]![w * h - 1]!, (w * h - 1) / (w * h), 1 / 65535);
    assert.equal(m.levels.at(-1)!.length, 1);
    assert.equal(m.levels.length, 1 + Math.floor(Math.log2(Math.max(w, h))));
    assert.ok(m.levels.every(level => level.every(v => v >= 0 && v <= 1)), `${w}×${h}`);
  }
  // 짝수로 나누어떨어지는 크기에서는 평균 밝기가 그대로다.
  const m = unpack(image(8, 8, (x, y) => (x * 3 + y * 5 & 7) / 7), 8, 8), mean = m.levels[0]!.reduce((a, b) => a + b) / 64;
  near(m.levels.at(-1)![0]!, mean, 1e-6);
});
test('색 관리나 손실 압축을 거친 지도는 쓰지 않는다', () => {
  const rgba = image(4, 4, () => .5);
  rgba[4 * 7 + 2] = 1;
  assert.throws(() => unpack(rgba, 4, 4), /altered/);
});

test('화면이 어떤 크기이고 빛이 얼마나 기울어도 지도 밖을 보지 않는다', () => {
  for (const [w, h] of [[1280, 800], [800, 1280], [390, 844], [1920, 1200], [2560, 1080], [320, 320]] as const)
    for (const scale of [1, 1.25, 1.5, 3]) for (const dx of [-400, -60, 0, 24, 60, 400]) for (const dy of [-400, -45, 0, 45, 400]) {
      const [sx, sy, ox, oy] = view(w * scale, h * scale, scale, dx, dy), slip = 1e-9;
      const where = `${w}×${h} ×${scale} ${dx},${dy}`;
      assert.ok(ox >= -slip && ox + sx * w * scale <= 1 + slip, where);
      assert.ok(oy >= -slip && oy + sy * h * scale <= 1 + slip, where);
      near(sx * 1120 / 700, sy, 1e-3 * sy);          // 그림이 늘어나지 않는다. 지도는 8:5다.
    }
});

test('달라진 판이 있던 자리와 있는 자리만 다시 그린다', () => {
  const at = (...boxes: number[][]) => {
    const out = new Float32Array(STRIDE * 4);
    boxes.forEach(([x, y, w, h, spread], i) => { out.set([x!, y!, w!, h!], i * STRIDE); out[i * STRIDE + 15] = spread!; });
    return out;
  };
  const then = at([10, 10, 100, 50, 4], [200, 10, 100, 50, 4], [400, 300, 80, 80, 9]);
  const [l, t, r, b] = stale(then.slice(), then, 3);
  assert.ok(l > r && t > b);                         // 달라진 것이 없으면 빈 네모다
  assert.deepEqual(stale(at([10, 10, 100, 50, 4], [230, 12, 100, 50, 4], [400, 300, 80, 80, 9]), then, 3), [195, 5, 335, 67]);
  // 수가 줄어든 뒤의 자리는 보지 않는다. 그때는 전체를 다시 그린다.
  assert.deepEqual(stale(at([10, 10, 100, 50, 4], [200, 10, 100, 50, 4], [0, 0, 1, 1, 0]), then, 2), [1e6, 1e6, -1e6, -1e6]);
});

test('CSS가 준 글자를 숫자로 읽고, 읽지 못하면 정한 값을 쓴다', () => {
  assert.equal(number(' .5 ', 1), .5); assert.equal(number('', 1), 1); assert.equal(number('auto', 0), 0); assert.equal(number('0', 1), 0);
  assert.equal(seconds('500ms', 1), .5); assert.equal(seconds('.36s', 1), .36); assert.equal(seconds(' 90ms ', 1), .09); assert.equal(seconds('', .5), .5);
});
test('자리와 모서리는 눌려서 작아진 모습까지 따라간다', () => {
  const node = (w: number, h: number, scale = 1) =>
    ({ offsetWidth: w, getBoundingClientRect: () => ({ left: 5, top: 7, width: w * scale, height: h * scale }) }) as unknown as HTMLElement;
  assert.deepEqual(box(node(226, 226), 40), { x: 5, y: 7, w: 226, h: 226, r: 40, s: 1 });
  assert.deepEqual([box(node(226, 226, .5), 40)!.r, box(node(226, 226, .5), 40)!.s], [20, .5]);
  assert.equal(box(node(200, 48), 999)!.r, 24);       // 캡슐은 짧은 변의 절반까지
  assert.equal(box(node(200, 48), -.5)!.r, 24);       // 50%
  assert.equal(box(node(0, 0), 10), null);
});
