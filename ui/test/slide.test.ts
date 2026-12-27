import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Slide, SLIDE } from '../src/slide.ts';

const L = 280;
function grab(value: number, at = 1000, length = L) {
  const s = new Slide();
  s.begin(at, length);
  return { move: (to: number, from = value) => s.move(to, from), end: () => s.end(), get stretch() { return s.stretch; } };
}
const near = (a: number | null, b: number, by = 1e-9) => assert.ok(a !== null && Math.abs(a - b) <= by, `${a} ≠ ${b}`);

test('잡거나 떨리는 것만으로는 변하지 않는다', () => {
  const s = grab(64);
  assert.equal(s.move(1000), null);
  assert.equal(s.move(1000 + SLIDE.slop - 0.5), null);
  assert.equal(s.move(1000 - SLIDE.slop + 0.5), null);
  assert.equal(s.move(1000 + SLIDE.slop), 64);          // 떨림을 넘은 자리가 새 시작점이다
  near(s.move(1000 + SLIDE.slop + 28), 74);
});

test('얹혀 있는 동안 값이 바뀌었으면 움직이기 시작한 때의 값에서 떠난다', () => {
  const s = grab(64);
  assert.equal(s.move(1001, 64), null);
  assert.equal(s.move(1000 + SLIDE.slop, 20), 20);
  near(s.move(1000 + SLIDE.slop + 28, 90), 30);         // 끄는 동안에는 손가락만 본다
});

test('막대의 길이만큼 밀면 0에서 100까지 간다. 손가락과 같은 거리를 움직인다', () => {
  for (const length of [120, L, 900]) {
    const s = grab(0, 0, length);
    s.move(10);
    near(s.move(10 + length / 2), 50);
    near(s.move(10 + length), 100);
    assert.equal(s.stretch, 0);
  }
});

test('어디를 잡아도 그 자리로 튀지 않는다', () => {
  for (const at of [0, 77, 5000]) {
    const s = grab(30, at);
    s.move(at - 6);
    near(s.move(at - 6 - 14), 25);
  }
});

test('끝에 닿은 뒤 더 민 만큼은 쌓이지 않는다. 되돌리면 바로 움직인다', () => {
  const s = grab(90, 0);
  s.move(5);
  assert.equal(s.move(400), 100);
  near(s.move(400 - 28), 90);
  const low = grab(3, 0);
  low.move(-5);
  assert.equal(low.move(-500), 0);
  near(low.move(-500 + 14), 5);
});

test('끝에서는 멀리 밀수록 덜 늘어나고, 되돌리면 줄어든다', () => {
  const s = grab(100, 0);
  s.move(5);
  let last = 0, step = Number.POSITIVE_INFINITY;
  for (let d = 5; d <= SLIDE.reach; d += 5) {
    s.move(5 + d);
    assert.ok(s.stretch > last && s.stretch - last < step && s.stretch < SLIDE.give, `${last} → ${s.stretch}`);
    step = s.stretch - last;
    last = s.stretch;
  }
  s.move(900);
  assert.equal(s.stretch, last);                           // 아무리 밀어도 여기까지다
  s.move(890);
  assert.ok(s.stretch < last && s.stretch > 0);
  s.move(900 - SLIDE.reach);
  assert.equal(s.stretch, 0);                              // 얼마나 넘쳤든 되돌리면 곧 사라진다
  const low = grab(0, 0);
  low.move(-5);
  low.move(-40);
  assert.ok(low.stretch < 0);
  low.end();
  assert.equal(low.stretch, 0);
});

test('끝에서 반대쪽 끝까지 한 번에 가도 셈이 맞는다', () => {
  const s = grab(50, 0);
  s.move(4);
  assert.equal(s.move(4 + 10 * L), 100);
  assert.equal(s.move(4 - 10 * L), 0);
  assert.ok(s.stretch < 0);
  near(s.move(4 - 10 * L + L / 4), 25);
});

test('놓은 뒤나 숫자가 아닌 자리는 받지 않는다', () => {
  const s = grab(50, 0);
  assert.equal(s.move(Number.NaN), null);
  s.move(8);
  assert.equal(s.move(Number.POSITIVE_INFINITY), null);
  near(s.move(8 + 28), 60);
  s.end();
  assert.equal(s.move(200), null);
  const none = new Slide();
  assert.equal(none.move(5, 50), null);
  none.begin(0, Number.NaN);
  assert.equal(none.move(50, 50), null);
  none.begin(0, 0);                                        // 길이를 아직 모르는 막대도 값이 숫자로 남는다
  none.move(5, 50);
  assert.equal(none.move(500, 50), 100);
});

test('되돌아오면 처음 값이다', () => {
  let seed = 11;
  const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
  for (let i = 0; i < 300; i++) {
    const from = rnd() * 1200, length = 100 + rnd() * 600, s = grab(50, from, length);
    s.move(from + 6);
    const span = (rnd() - 0.5) * length * 0.95;
    for (let k = 1; k <= 20; k++) s.move(from + 6 + span * k / 20);
    near(s.move(from + 6), 50, 1e-6);
  }
});
