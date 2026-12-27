import { test } from 'node:test';
import assert from 'node:assert/strict';
import { drags, reached, speedOf, thrown } from '../src/flow.ts';

test('목록 가장자리의 단추는 그 목록을 미는 방향과 거리에서만 누름을 취소한다', () => {
  const list = [{ axis: 'y' }] as const, strip = [{ axis: 'x' }] as const;
  assert.ok(drags(list, 18, -31));
  assert.ok(drags(list, -4, 12));
  assert.ok(!drags(list, 4, -11));
  assert.ok(!drags(list, 31, -18));
  assert.ok(drags(strip, -20, 6));
  assert.ok(!drags(strip, 19, 6));
  assert.ok(!drags([], 18, -31));
});

const near = (a: number, b: number, by: number, what = '') => assert.ok(Math.abs(a - b) <= by, `${what} ${a} ≠ ${b}`);
/** 90Hz로 온 자리들. 마지막 자리는 놓은 때(0ms)보다 late만큼 먼저 왔다. */
const trail = (n: number, to: (t: number) => number, late = 0) => Array.from({ length: n }, (_, i) => { const t = (i - n + 1) / 90; return { at: t * 1000 - late, to: to(t) }; });

test('놓는 순간의 빠르기: 고르게 가던 손, 빨라지던 손, 느려지던 손', () => {
  near(speedOf(trail(9, t => 300 + 1000 * t)), 1000, 1e-3);
  near(speedOf(trail(9, t => -700 * t)), -700, 1e-3);
  // 평균이 아니라 마지막의 기울기다.
  near(speedOf(trail(9, t => 1500 * t + 8000 * t * t)), 1500, 1e-3);
  near(speedOf(trail(9, t => 400 * t - 3000 * t * t)), 400, 1e-3);
});

test('놓는 순간의 빠르기: 자리가 둘이면 그 사이의 빠르기, 하나면 멈춘 것이다', () => {
  near(speedOf(trail(2, t => 900 * t)), 900, 1e-3);
  assert.equal(speedOf(trail(1, () => 40)), 0);
  assert.equal(speedOf([]), 0);
  // 같은 때에 온 둘로는 알 수 없다.
  assert.equal(speedOf([{ at: 10, to: 0 }, { at: 10, to: 50 }]), 0);
});

test('놓는 순간의 빠르기: 0.04초 동안 자리가 그대로면 멈춘 것이다', () => {
  near(speedOf(trail(9, t => 1000 * t, 39)), 1000, 1e-3);
  assert.equal(speedOf(trail(9, t => 1000 * t, 41)), 0);
  // 다른 손가락이 움직이는 동안에는 가만히 있는 손가락의 자리도 되풀이해 온다.
  const held = [...trail(9, t => 1000 * t, 60), ...[-50, -40, -30, -20, -10].map(at => ({ at, to: 0 }))];
  assert.equal(speedOf(held), 0);
  // 멈췄다가 다시 민 손은 다시 민 것만 잰다.
  near(speedOf([...trail(9, t => 300 + 5000 * t, 120), ...trail(5, t => 300 + 44.5 - 500 * t, 0)]), -500, 1e-3);
  // 멈추기 앞의 움직임이 마지막 0.1초 안에 있어도 그렇다.
  near(speedOf([...trail(9, t => 300 + 5000 * t, 88), ...trail(5, t => 300 + 44.5 - 500 * t, 0)]), -500, 1e-3);
});

test('놓는 순간의 빠르기: 쉬는 손끝의 떨림은 움직임이 아니다', () => {
  // 빠르게 밀고 0.05초를 쉰 다음 살살 되민 손. 쉬는 동안의 떨림 때문에 앞의 빠른 움직임까지 한 손짓으로 재면 두 배가 넘게 나온다.
  const pull = trail(9, t => 300 + 3000 * t, 90), rest = (shake: number) => [-80, -70, -60, -50, -40].map((at, i) => ({ at, to: 300 + (i % 2 ? -shake : shake) }));
  for (const shake of [.05, .3, .9]) {
    near(speedOf([...pull, ...rest(shake), ...[-30, -20, -10, 0].map(at => ({ at, to: 300 - .6 * (at + 40) }))]), -600, 1e-3, `떨림 ${shake}`);
    // 떼면서 조금 밀린 손끝은 되민 것이 아니다.
    assert.equal(speedOf([...pull, ...rest(shake), { at: -30, to: 300 }, { at: 0, to: 294 }]), 0, `떼면서 밀린 손끝 ${shake}`);
  }
  // 아주 느리게 끌려간 손끝도 쉬는 것이다.
  assert.equal(speedOf(trail(11, t => 40 * t)), 0);
});

test('놓는 순간의 빠르기: 멈춘 손이 온 쪽과 반대로 튀지 않는다', () => {
  // 세게 밀다가 30ms 앞에서 딱 멈춘 손. 곡선만 보면 거꾸로 가던 손이다. 떨림도 방향으로 보지 않는다.
  for (const tremble of [0, .3, -.7, 3]) {
    const stopped = trail(11, t => t < -.03 ? 1800 * (t + .03) : t === 0 ? tremble : 0);
    assert.ok(speedOf(stopped) >= 0, `${tremble}: ${speedOf(stopped)}`);
  }
  // 멈추지는 않았지만 거의 다 멎은 손. 곡선으로는 이미 돌아서 가고 있다.
  assert.equal(speedOf([0, 60, 90, 100, 104].map((to, i) => ({ at: (i - 4) * 8, to }))), 0);
  // 정말로 되돌아온 손은 되돌아온 쪽으로 간다.
  assert.ok(speedOf(trail(11, t => t < -.05 ? 1500 * t : -150 - 1500 * t)) < -1000);
  // 떨기만 한 손
  assert.equal(speedOf(trail(9, t => 1.5 * Math.sin(200 * t))), 0);
});

test('놓는 순간의 빠르기: 같은 때의 자리가 겹쳐 와도 튀지 않는다', () => {
  const twice = trail(6, t => 800 * t).flatMap(p => [p, { ...p }]);
  near(speedOf(twice), 800, 1e-3);
  near(speedOf([{ at: -16, to: 0 }, { at: -8, to: 3 }, { at: -8, to: 8 }, { at: 0, to: 16 }]), 1000, 1e-3);
});

test('미끄러지는 거리와 시간은 안드로이드의 목록과 같다', () => {
  // android.widget.OverScroller의 getSplineFlingDistance와 getSplineFlingDuration(density 1)을 손으로 셈한 값
  for (const [speed, far, ms] of [[1000, 194.3, 555], [3000, 1309, 1247], [8000, 7186, 2567]] as const) {
    const out = thrown(speed);
    near(out.far, far, far * .01, `${speed}px/s의 거리`); near(out.ms, ms, ms * .01, `${speed}px/s의 시간`);
    near(thrown(-speed).far, -out.far, 1e-9); near(thrown(-speed).ms, out.ms, 1e-9);
  }
});

test('미끄러지는 동안 자리가 거꾸로 가거나 튀지 않고, 놓은 빠르기로 떠난다', () => {
  assert.equal(reached(1), 1); assert.equal(reached(1.4), 1);
  near(reached(0), 0, 1e-6);
  let last = 0, step = Infinity;
  for (let i = 1; i <= 200; i++) {
    const at = reached(i / 200), now = at - last;
    assert.ok(now >= -1e-6, `${i}: 거꾸로 간다`);
    if (i > 20) assert.ok(now <= step + 2e-4, `${i}: 다시 빨라진다 ${now} > ${step}`);
    last = at; step = now;
  }
  // 첫 한 프레임에 간 거리를 빠르기로 되돌리면 손의 빠르기와 비슷하다.
  for (const speed of [600, 2000, 5000]) { const { far, ms } = thrown(speed), first = far * reached(11.1 / ms) / .0111; near(first / speed, 1, .12, `${speed}`); }
});
