import { test } from 'node:test';
import assert from 'node:assert/strict';
import { TouchGuard, GUARD_DEFAULTS as D, type GuardEvent, type GuardSlot } from '../src/guard.ts';

const slot = (cell: number, meaning: string, rev = 1, extra: Partial<GuardSlot> = {}): GuardSlot => ({
  cell, meaning, token: `${meaning}#${rev}`, enabled: true, gesture: 'tap', hold: 'none', double: false, ...extra,
});
const deck = (name: string, rev = 1, extra: Partial<GuardSlot> = {}) =>
  Array.from({ length: 12 }, (_, i) => slot(i + 1, `${name}.${i + 1}`, rev, extra));
const fires = (e: GuardEvent[]) => e.filter((x) => x.kind === 'fire');
const why = (e: GuardEvent[]) => e.filter((x) => x.kind === 'cancel').map((x) => x.why);

/** 배열을 깔고 모든 칸이 열린 상태로 만든다. */
function ready(slots = deck('a')): TouchGuard {
  const g = new TouchGuard();
  g.layout(slots, false, 0);
  g.tick(1000);
  return g;
}

test('같은 칸에서 떼면 한 번 실행한다', () => {
  const g = ready();
  assert.deepEqual(g.down(1, 3, 2000), []);
  assert.equal(g.pressed()?.cell, 3);
  assert.deepEqual(g.up(1, true, 2080), [{ kind: 'fire', cell: 3, token: 'a.3#1', gesture: 'tap' }]);
  assert.equal(g.pressed(), null);
  assert.deepEqual(g.up(1, true, 2090), []);
});

test('칸 밖으로 나가면 돌아와도 무효다', () => {
  const g = ready();
  g.down(1, 3, 2000);
  assert.deepEqual(why(g.move(1, false, 2020)), ['left']);
  assert.deepEqual(g.move(1, true, 2040), []);
  assert.deepEqual(g.up(1, true, 2060), []);
});

test('누르는 동안 token이 바뀌면 뜻이 같아도 그 접촉은 취소하고, 새 접촉은 바로 받는다', () => {
  const g = ready();
  g.down(1, 9, 2000);
  assert.deepEqual(why(g.layout(deck('a', 2), false, 2030)), ['changed']);
  assert.deepEqual(g.up(1, true, 2060), []);
  g.down(1, 9, 2120);
  assert.deepEqual(fires(g.up(1, true, 2180)), [{ kind: 'fire', cell: 9, token: 'a.9#2', gesture: 'tap' }]);
});

test('손이 닿아 있지 않으면 창을 오가도 새 배열이 늦게 열리지 않는다', () => {
  const g = ready();
  g.layout(deck('b'), false, 5000);
  assert.deepEqual(g.cancel(null, 5000 + D.reactMs - 10), []);
  g.cancel(77, 5000 + D.reactMs - 5);                              // 모르는 접촉
  g.tick(5000 + D.reactMs);
  assert.equal(g.phase(1), 'ready');
  // 얹혀 있던 손이 거둬지면 그때부터 다시 쉰다.
  g.down(1, 1, 6000); g.down(2, 2, 6010);
  g.layout(deck('c'), false, 6100);
  g.cancel(null, 6500); g.tick(6500 + D.restMs - 1);
  assert.equal(g.phase(1), 'settling');
  g.tick(6500 + D.restMs + D.firstRestMs);
  assert.equal(g.phase(1), 'ready');
});

test('창을 떠나면 한 번 더 누르기를 기다리던 확인도 거둔다', () => {
  const g = ready([slot(1, 'render', 1, { gesture: 'hold' })]);
  assert.deepEqual(g.activate(1, 2000).map((e) => e.kind), ['confirm']);
  g.cancel(null, 2100);
  assert.deepEqual(g.activate(1, 2200).map((e) => e.kind), ['confirm']);
  assert.deepEqual(g.activate(1, 2300).map((e) => e.kind), ['fire']);
});

test('누르고 있는 접촉이 누구의 것인지 알려 준다', () => {
  const g = ready();
  g.down(5, 3, 2000);
  g.down(6, 3, 2010);                                              // 같은 칸을 짚은 둘째 손가락
  assert.equal(g.pressed()?.id, 5);
});

test('새 배열을 준비하는 동안에는 새 접촉을 받지 않는다', () => {
  const g = ready();
  g.layout(deck('a'), true, 2000);
  assert.equal(g.phase(1), 'settling');
  assert.deepEqual(why(g.down(1, 1, 2010)), ['pending']);
  g.layout(deck('a'), false, 2050);
  assert.deepEqual(g.up(1, true, 2080), []);
  g.down(2, 1, 2100);
  assert.equal(fires(g.up(2, true, 2150)).length, 1);
});

test('리뷰 P0-4: 되돌리기 연타가 렌더링으로 이어지지 않는다', () => {
  // 12번 칸이 조각 모드에서는 되돌리기, 오브젝트 모드에서는 렌더링이던 설계 01의 배열
  const g = ready(deck('sculpt'));
  const fired: string[] = [];
  const run = (e: GuardEvent[]) => fires(e).forEach((f) => fired.push(f.token));
  let t = 2000;
  for (let i = 0; i < 3; i++, t += 130) { run(g.down(1, 12, t)); run(g.up(1, true, t + 60)); }
  run(g.layout(deck('object'), false, t));
  for (let i = 0; i < 6; i++) { t += 130; run(g.down(1, 12, t)); run(g.up(1, true, t + 60)); }
  assert.deepEqual([...new Set(fired)], ['sculpt.12#1']);
  // 손을 멈추면 열리고, 의도한 첫 누름은 실행된다.
  t += 600;
  assert.equal(g.phase(12), 'settling');
  g.tick(t);
  assert.equal(g.phase(12), 'ready');
  run(g.down(1, 12, t + 1)); run(g.up(1, true, t + 70));
  assert.equal(fired.at(-1), 'object.12#1');
});

test('손이 쉬고 있었어도 바뀐 직후의 접촉은 받지 않는다', () => {
  const g = ready();
  g.layout(deck('b'), false, 5000);
  assert.deepEqual(why(g.down(1, 4, 5000 + D.reactMs - 1)), ['settling']);
  const h = ready();
  h.layout(deck('b'), false, 5000);
  assert.deepEqual(why(h.down(1, 4, 5000 + D.reactMs)), []);
});

test('칸이 열린 뒤에 그보다 먼저 닿은 손이 늦게 전해지면 다시 닫고 받지 않는다', () => {
  const all = Array.from({ length: 12 }, (_, i) => i + 1), g = ready();
  g.layout(deck('b'), false, 5000);
  assert.deepEqual(g.tick(5281), [{ kind: 'open', cells: all }]);
  assert.deepEqual(g.down(1, 4, 5270), [{ kind: 'shut', cells: all }, { kind: 'cancel', cell: 4, why: 'settling' }]);
  assert.equal(g.phase(9), 'settling');
  // 두드리던 손이다. 제때 전해졌을 때와 똑같이 손이 쉰 뒤에 열린다.
  g.up(1, true, 5320); g.tick(5330);
  assert.deepEqual(why(g.down(2, 4, 5420)), ['settling']);
  g.up(2, true, 5470);
  g.tick(5470 + D.restMs);
  g.down(3, 4, 5780);
  assert.equal(fires(g.up(3, true, 5840)).length, 1);
  // 직접 넘긴 배열도 그것이 보이기 전에 닿은 손은 받지 않는다.
  const h = ready();
  h.layout(deck('b'), false, 5000, true); h.tick(5000);
  assert.deepEqual(why(h.down(1, 4, 4990)), ['settling']);
});

test('늦게 전해진 손은 그 뒤에 또 바뀐 칸을 앞당겨 열지 않는다', () => {
  const g = ready();
  g.layout(deck('b'), false, 5000); g.tick(5280);
  g.layout(deck('c'), false, 6000);
  assert.deepEqual(why(g.down(1, 4, 5270)), ['settling']);
  g.up(1, true, 5330); g.tick(6001);
  assert.equal(g.phase(4), 'settling');
  assert.deepEqual(why(g.down(2, 4, 6010)), ['settling']);
});

test('직접 넘긴 배열은 반응 시간을 기다리지 않는다. 연타 중이었다면 그래도 쉬어야 한다', () => {
  const g = ready();
  g.layout(deck('b'), false, 5000, true);
  g.down(1, 4, 5016);
  assert.equal(fires(g.up(1, true, 5080)).length, 1);
  g.layout(deck('c'), false, 5100, true);
  assert.deepEqual(why(g.down(1, 4, 5200)), ['settling']);
});

test('처음 그리는 배열은 직접 넘긴 것으로 적혀 와도 방금 나타난 것이다', () => {
  const g = new TouchGuard();
  g.layout(deck('a'), false, 1000, true);
  assert.equal(g.phase(1), 'settling');
  assert.deepEqual(why(g.down(1, 1, 1000 + D.reactMs - 1)), ['settling']);
  g.up(1, true, 1000 + D.reactMs);
  g.tick(1000 + D.reactMs + D.maxRestMs);
  g.down(2, 1, 3000);
  assert.equal(fires(g.up(2, true, 3060)).length, 1);
});

test('마지막 누름에서 600ms가 지나면 언제나 열려 있다', () => {
  const r = rng(3);
  for (let run = 0; run < 20_000; run++) {
    const g = ready();
    let t = 2000, down = 0;
    for (let i = 0; i < 1 + r() * 6; i++) { t += 60 + r() * 700; down = t; g.down(1, 5, t); t += 20 + r() * 80; g.up(1, true, t); }
    g.layout(deck('b'), false, down + 100 + r() * 200);
    g.tick(down + D.maxRestMs);
    assert.equal(g.phase(5), 'ready');
  }
});

test('얹었다가 뗀 손바닥은 실행하지 않고, 얹힌 동안 다른 손가락을 막지 않는다', () => {
  const g = ready();
  g.down(1, 3, 2000);
  assert.equal(g.nextDeadline(), 2000 + D.palmMs);
  assert.deepEqual(why(g.tick(2000 + D.palmMs)), ['long']);
  assert.equal(g.pressed(), null);
  g.down(2, 8, 4000);
  assert.equal(fires(g.up(2, true, 4060)).length, 1);
  assert.deepEqual(g.up(1, true, 9000), []);
});

test('둘째 손가락은 버리고, 첫 접촉은 영향을 받지 않는다', () => {
  const g = ready();
  g.down(1, 1, 2000);
  assert.deepEqual(why(g.down(2, 2, 2010)), ['busy']);
  assert.deepEqual(g.up(2, true, 2030), []);
  assert.equal(fires(g.up(1, true, 2050)).length, 1);
});

test('길게 누르는 키는 짧게 누르면 실행하지 않고, 500ms에 한 번만 실행한다', () => {
  const g = ready(deck('a', 1, { gesture: 'hold' }));
  g.down(1, 12, 2000);
  assert.deepEqual(why(g.up(1, true, 2499)), ['short']);
  g.down(1, 12, 3000);
  assert.equal(g.nextDeadline(), 3500);
  assert.deepEqual(g.tick(3500), [{ kind: 'fire', cell: 12, token: 'a.12#1', gesture: 'hold' }]);
  assert.deepEqual(g.tick(4000), []);
  assert.deepEqual(g.up(1, true, 4100), []);
});

test('연속 반복은 밀린 만큼 몰아서 보내지 않고, 대상이 바뀌면 바로 멈춘다', () => {
  const g = ready(deck('a', 1, { hold: 'repeat' }));
  g.down(1, 10, 2000);
  assert.equal(fires(g.tick(2500)).length, 1);
  assert.equal(fires(g.tick(9000)).length, 1);
  assert.deepEqual(why(g.layout(deck('b', 1, { hold: 'repeat' }), false, 9010)), ['changed']);
  assert.deepEqual(fires(g.tick(9999)), []);
  assert.deepEqual(g.up(1, true, 10000), []);
  // 얹힌 채 끝없이 반복하지 않는다.
  const h = ready(deck('a', 1, { hold: 'repeat' }));
  h.down(1, 10, 2000);
  for (let t = 2500; t < 2000 + D.repeatMaxMs; t += 90) assert.equal(fires(h.tick(t)).length, 1);
  assert.deepEqual(why(h.tick(2000 + D.repeatMaxMs)), ['long']);
  assert.deepEqual(h.tick(20_000), []);
});

test('두 번 누르기는 지정한 키만 기다리고, 한 번이면 시간이 지난 뒤 한 번 누른 것으로 본다', () => {
  const g = ready(deck('a', 1, { double: true }));
  g.down(1, 5, 2000); assert.deepEqual(g.up(1, true, 2050), []);
  g.down(1, 5, 2150);
  assert.deepEqual(fires(g.up(1, true, 2200)), [{ kind: 'fire', cell: 5, token: 'a.5#1', gesture: 'double' }]);
  g.down(1, 5, 3000); g.up(1, true, 3050);
  assert.equal(g.nextDeadline(), 3050 + D.doubleMs + 1);
  assert.deepEqual(fires(g.tick(3400)), [{ kind: 'fire', cell: 5, token: 'a.5#1', gesture: 'tap' }]);
  // 기다리는 동안 배열이 바뀌면 첫 누름도 버린다.
  g.down(1, 5, 4000); g.up(1, true, 4050);
  assert.deepEqual(why(g.layout(deck('b', 1, { double: true }), false, 4100)), ['changed']);
  assert.deepEqual(fires(g.tick(5000)), []);
});

test('두 번 누르기는 둘째가 닿은 때로 본다. 늦게 떼어도 둘째다', () => {
  const g = ready(deck('a', 1, { double: true }));
  g.down(1, 5, 2000); g.up(1, true, 2050);
  assert.deepEqual(g.down(1, 5, 2050 + D.doubleMs), []);
  assert.deepEqual(g.tick(2050 + D.doubleMs + 1), [], '둘째가 닿아 있는 동안 첫 누름을 내보내지 않는다');
  assert.deepEqual(fires(g.up(1, true, 2600)), [{ kind: 'fire', cell: 5, token: 'a.5#1', gesture: 'double' }]);
  assert.deepEqual(fires(g.tick(9000)), []);
  g.down(1, 5, 10_000); g.up(1, true, 10_050);
  assert.deepEqual(fires(g.down(1, 5, 10_051 + D.doubleMs)).map((e) => e.gesture), ['tap'], '늦게 닿은 것은 새 누름이다');
});

test('둘째가 누름이 되지 못하면 첫 누름만 한 번 실행한다', () => {
  const start = (hold: GuardSlot['hold'] = 'none') => {
    const g = ready(deck('a', 1, { double: true, hold }));
    g.touch(1, 2000); g.down(1, 5, 2000); g.up(1, true, 2050); g.touch(1, 2150); g.down(1, 5, 2150);
    return g;
  };
  const ends: [string, (g: TouchGuard) => GuardEvent[], string[]][] = [
    ['밖으로 나감', (g) => g.move(1, false, 2200), ['tap', 'left']],
    ['밖에서 뗌', (g) => g.up(1, false, 2200), ['tap', 'left']],
    ['오래 얹힘', (g) => g.tick(2150 + D.palmMs), ['tap', 'long']],
    ['손바닥이 됨', (g) => g.palm(1, 2200), ['tap', 'palm']],
    ['상자를 밂', (g) => g.cancel(1, 2200), ['tap', 'system']],
    ['판이 열림', (g) => [...g.settle(), ...g.cancel(null, 2200)], ['tap', 'system']],
    ['배열이 바뀜', (g) => g.layout(deck('b'), false, 2200), ['changed']],
    ['창을 떠남', (g) => g.cancel(null, 2200), ['system']],
  ];
  const told = (e: GuardEvent[]) => e.map((x) => x.kind === 'fire' ? x.gesture : x.kind === 'cancel' ? x.why : x.kind);
  for (const [name, end, expected] of ends) {
    const g = start();
    assert.deepEqual(told(end(g)), expected, name);
    g.up(1, true, 2300);
    assert.deepEqual(fires(g.tick(9000)), [], name);
  }
  assert.deepEqual(told(start('secondary').tick(2150 + D.holdMs)), ['tap', 'hold'], '누르고 있음');
  const g = start('secondary'); g.touch(2, 2300);
  assert.deepEqual(told(g.tick(2150 + D.holdMs)), ['tap', 'crowd'], '다른 손이 얹힘');
});

test('한 손가락으로 아무렇게나 두드려도 깨끗한 누름은 한 번씩만 센다: 100,000번', () => {
  const r = rng(11), g = ready(deck('a', 1, { double: true, hold: 'secondary' }));
  let t = 5000, clean = 0, long = 0, lifted = -Infinity, chance = 0;
  const got = { tap: 0, double: 0, hold: 0, repeat: 0 };
  const take = (events: GuardEvent[]) => { for (const e of events) if (e.kind === 'fire') got[e.gesture]++; };
  /** 화면의 타이머처럼 제때 깨운다. */
  const until = (now: number) => { for (let at = g.nextDeadline(); at !== null && at <= now; at = g.nextDeadline()) { take(g.tick(at)); } t = now; };
  for (let i = 0; i < 100_000; i++) {
    until(t + 20 + r() * 500);
    if (t - lifted <= D.doubleMs) chance++;
    take(g.down(1, 5, t));
    until(t + 20 + r() * (r() < .1 ? 1200 : 300));
    const held = got.hold > long, inside = r() < .95;
    if (held) long++;
    take(g.up(1, inside, t));
    if (!held && inside) clean++;
    lifted = !held && inside ? t : -Infinity;
  }
  until(t + 5000);
  assert.equal(got.tap + 2 * got.double, clean);
  assert.equal(got.hold, long);
  assert.ok(got.double > 10_000 && got.double <= chance, `${got.double} / ${chance}`);
});

test('판이 열려 키를 끌 때 이미 뗀 누름은 확정하고 기다리던 것은 남기지 않는다', () => {
  const g = ready(deck('a', 1, { double: true }));
  assert.deepEqual(g.settle(), []);
  g.down(1, 5, 2000); g.up(1, true, 2050);
  assert.deepEqual(fires(g.settle()), [{ kind: 'fire', cell: 5, token: 'a.5#1', gesture: 'tap' }]);
  assert.deepEqual(g.settle(), []); assert.deepEqual(fires(g.tick(5000)), []);
  // 아직 떼지 않은 손가락은 확정할 것이 없다.
  g.down(1, 5, 6000);
  assert.deepEqual(g.settle(), []); assert.deepEqual(why(g.cancel(null, 6100)), ['system']);
});

test('떼었다는 소식을 놓친 손은 다음 첫 손가락이 닿을 때 잊는다', () => {
  const g = ready();
  g.touch(1, 2000); g.down(1, 3, 2000); g.move(1, false, 2010);        // 미끄러져 무효가 된 채 소식이 끊겼다
  g.lifted();
  g.touch(2, 2500); g.down(2, 3, 2500);
  assert.equal(fires(g.up(2, true, 2560)).length, 1);
  g.layout(deck('b'), false, 2600);
  g.tick(2500 + D.firstRestMs + D.restMs);
  assert.equal(g.phase(3), 'ready', '없는 손을 기다리지 않는다');
});

test('얹혀 있는 손바닥은 다른 키를 막지 않고, 새 배열이 열리는 것도 막지 않는다', () => {
  const g = ready();
  g.down(1, 3, 2000);
  g.move(1, false, 2010);                         // 미끄러져 무효가 된 채 얹혀 있음
  g.down(2, 7, 2600);
  assert.equal(fires(g.up(2, true, 2650)).length, 1);
  g.layout(deck('b'), false, 3000);
  g.tick(2010 + D.palmMs + D.maxRestMs);
  assert.equal(g.phase(7), 'ready');
});

test('크기로 알아본 손바닥은 없는 것으로 친다', () => {
  const g = ready();
  // 처음부터 손바닥이면 누름이 아니고, 두드리던 박자에도 들지 않는다. 다른 손가락은 그대로 누른다.
  g.touch(1, 2000);
  assert.deepEqual(g.palm(1, 2000), []);
  assert.deepEqual(g.down(1, 3, 2000), []);
  assert.equal(g.pressed(), null);
  g.down(2, 5, 2100);
  assert.deepEqual(fires(g.up(2, true, 2150)), [{ kind: 'fire', cell: 5, token: 'a.5#1', gesture: 'tap' }]);
  g.layout(deck('b'), false, 4000);
  g.tick(4000 + D.reactMs);
  assert.equal(g.phase(5), 'ready');
  assert.deepEqual(g.up(1, true, 9000), []);
  // 누르는 동안 커지면 그 자리에서 거둔다. 작아져도 돌아오지 않는다.
  g.down(3, 4, 10_000);
  assert.deepEqual(why(g.palm(3, 10_030)), ['palm']);
  assert.equal(g.pressed(), null);
  assert.deepEqual([...g.palm(3, 10_040), ...g.move(3, true, 10_050), ...g.up(3, true, 10_080)], []);
  // 손가락을 막고 있던 손바닥이 드러나면 다음 손가락부터 받는다.
  g.down(4, 4, 11_000);
  assert.deepEqual(why(g.down(5, 6, 11_010)), ['busy']);
  g.palm(4, 11_020); g.up(5, true, 11_060);
  g.down(6, 6, 11_200);
  assert.equal(fires(g.up(6, true, 11_250)).length, 1);
});

test('얹힌 손은 길게 누르기와 되풀이를 실행하지 않는다', () => {
  const holds = { copy: { hold: 'secondary' }, zoom: { hold: 'repeat' }, render: { gesture: 'hold' } } as const;
  for (const [name, extra] of Object.entries(holds)) {
    const start = () => { const g = ready(deck(name, 1, extra)); g.touch(1, 2000); g.down(1, 3, 2000); return g; };
    const due = 2000 + D.holdMs, gesture = name === 'zoom' ? 'repeat' : 'hold';
    // 손가락 하나뿐이면 실행한다. 그 사이 다른 손가락이 짧게 다녀가도 같다.
    let g = start();
    assert.deepEqual(fires(g.tick(due)).map((e) => e.gesture), [gesture], name);
    g = start(); g.touch(2, 2200); g.down(2, 7, 2200); g.up(2, true, 2260); g.touch(3, 2300); g.leave(3);
    assert.equal(fires(g.tick(due)).length, 1, name);
    // 다른 키, 키가 아닌 곳, 크기로 알아본 손바닥이 함께 닿아 있으면 거둔다. 떼어도 짧은 누름이 되지 않는다.
    const others: ((g: TouchGuard) => void)[] = [
      (x) => { x.touch(2, 2100); x.down(2, 7, 2100); },
      (x) => { x.touch(2, 2100); },
      (x) => { x.touch(2, 2100); x.palm(2, 2110); },
    ];
    for (const other of others) {
      g = start(); other(g);
      assert.deepEqual(g.tick(due), [{ kind: 'cancel', cell: 3, why: 'crowd' }], name);
      assert.deepEqual(g.up(1, true, due + 50), [], name);
    }
    // 손가락치고는 큰 접촉도 짧은 누름으로만 받는다.
    g = start(); g.move(1, true, 2100, true);
    assert.deepEqual(why(g.tick(due)), ['palm'], name);
    g = ready(deck(name, 1, extra)); g.down(1, 3, 2000, true);
    assert.deepEqual(fires(g.up(1, true, 2100)).map((e) => e.gesture), name === 'render' ? [] : ['tap'], name);
  }
});

test('태블릿을 잡은 손가락은 길게 누르기를 막지 않고, 되풀이는 다른 손이 닿으면 멈춘다', () => {
  const g = ready(deck('a', 1, { hold: 'repeat' }));
  g.touch(1, 2000);                                                // 테두리를 잡은 엄지
  g.touch(2, 2000 + D.palmMs); g.down(2, 3, 2000 + D.palmMs);
  let t = 2000 + D.palmMs + D.holdMs;
  assert.equal(fires(g.tick(t)).length, 1);
  assert.equal(fires(g.tick(t += D.repeatEveryMs)).length, 1);
  g.touch(3, t + 10);
  assert.deepEqual(g.tick(t += D.repeatEveryMs), [{ kind: 'cancel', cell: 3, why: 'crowd' }]);
  assert.deepEqual(g.tick(t + 1000), []);
  // 떼었다는 소식을 놓친 손바닥이 길게 누르기를 영영 막지 않는다.
  const h = ready(deck('a', 1, { hold: 'secondary' }));
  h.touch(1, 2000); h.palm(1, 2010);
  h.lifted();
  h.touch(2, 3000); h.down(2, 3, 3000);
  assert.equal(fires(h.tick(3000 + D.holdMs)).length, 1);
  h.up(2, true, 4000); h.touch(3, 4100); h.palm(3, 4110);
  h.cancel(null, 4200);
  h.touch(4, 5000); h.down(4, 3, 5000);
  assert.equal(fires(h.tick(5000 + D.holdMs)).length, 1);
});

test('끊긴 손도 화면을 떠날 때까지는 얹힌 손이다', () => {
  // 다른 손이 목록을 밀어 접촉이 끊겼다(pointercancel). 떠난 것은 따로 온다.
  const start = (id: number) => {
    const g = ready(deck('copy', 1, { hold: 'secondary' }));
    g.touch(1, 2000); g.down(1, 3, 2000);
    if (id === 1) assert.deepEqual(why(g.cancel(1, 2050)), ['system']);
    else { g.touch(2, 2010); g.palm(2, 2020); g.cancel(2, 2050); g.up(1, true, 2060); }
    g.touch(3, 2100);
    return g;
  };
  for (const id of [1, 2]) {
    let g = start(id); g.down(3, 3, 2100);
    assert.deepEqual(why(g.tick(2100 + D.holdMs)), ['crowd']);
    g = start(id); g.leave(id); g.down(3, 3, 2100);
    assert.equal(fires(g.tick(2100 + D.holdMs)).length, 1);
    // 뗐다는 소식을 놓쳤어도 손끝은 오래 막지 않는다.
    g = start(id); g.up(3, true, 2200); g.touch(4, 2050 + D.palmMs - D.holdMs); g.down(4, 3, 2050 + D.palmMs - D.holdMs);
    assert.deepEqual(why(g.tick(2050 + D.palmMs)), id === 1 ? [] : ['crowd']);
  }
});

test('운영체제가 접촉을 거두면 실행하지 않는다', () => {
  const g = ready();
  g.down(1, 3, 2000);
  assert.deepEqual(why(g.cancel(null, 2010)), ['system']);
  assert.deepEqual(g.up(1, true, 2020), []);
});

test('잠긴 칸은 실행되지 않고, 누르는 도중 잠겨도 실행되지 않는다', () => {
  const g = ready();
  g.down(1, 3, 2000);
  g.layout(deck('a', 1, { enabled: false }), false, 2010);
  assert.deepEqual(fires(g.up(1, true, 2020)), []);
  assert.deepEqual(why(g.down(1, 3, 3000)), ['disabled']);
});

// ── 대량 재생 ──

function rng(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

test('연타 중 배열이 바뀌는 상황 10,000회: 의도와 다른 동작 0건', () => {
  const r = rng(20261224);
  let wrong = 0, blocked = 0, intended = 0, refused = 0;
  for (let run = 0; run < 10_000; run++) {
    const g = ready(deck('old'));
    const interval = 120 + r() * 230;              // 120~350ms 간격
    const changeAt = 2000 + r() * 900;
    const noticeAt = changeAt + 300 + r() * 400;    // 사람이 알아차리고 멈추는 시각
    const cell = 1 + Math.floor(r() * 12);
    let changed = false;
    const step = (t: number) => {
      if (!changed && t >= changeAt) { changed = true; return g.layout(deck('new'), false, changeAt); }
      return [];
    };
    for (let t = 2000; t < noticeAt; t += interval * (0.9 + r() * 0.2)) {
      const up = t + 40 + r() * 60;
      const events = [...step(t), ...g.down(1, cell, t), ...step(up), ...g.up(1, true, up)];
      for (const f of fires(events)) if (!f.token.startsWith('old')) wrong++;
      if (changed && fires(events).length === 0) blocked++;
    }
    step(noticeAt + 1);
    // 멈춘 뒤 새 이름을 읽고 누른다. 알아차린 뒤 0.5~1.2초로 둔다.
    const t = noticeAt + 500 + r() * 700;
    intended++;
    const events = [...g.down(1, cell, t), ...g.up(1, true, t + 60)];
    if (fires(events).length !== 1 || !fires(events)[0]!.token.startsWith('new')) refused++;
  }
  assert.equal(wrong, 0);
  assert.ok(blocked > 0);
  const rate = refused / intended * 100;
  console.log(`막은 연타 ${blocked}회, 의도한 첫 누름 거부율 ${rate.toFixed(2)}%`);
  assert.ok(rate < 1, `의도한 첫 누름 거부율 ${rate.toFixed(2)}%`);
});

test('접촉이 늦게 전해져도 실행되는 것은 손이 닿은 순간 그 칸에 적혀 있던 것이다: 200,000번', () => {
  const r = rng(27), g = new TouchGuard();
  let t = 0, rev = 0, fired = 0, late = 0, touched = 0;
  // 칸마다 언제부터 무엇이 적혀 있었나. asked는 사용자가 직접 넘긴 배열이다.
  const shown = Array.from({ length: 13 }, () => [{ from: 0, meaning: '', asked: false }]);
  const judge = (events: GuardEvent[]) => {
    for (const f of fires(events)) {
      fired++;
      const said = shown[f.cell]!.filter((x) => x.from <= touched).at(-1)!;
      assert.equal(f.token.split('#')[0], said.meaning, '손이 닿을 때 적혀 있지 않던 것이 실행됐다');
      assert.ok(said.asked || touched - said.from >= D.reactMs, `바뀐 지 ${touched - said.from}ms에 닿은 손이 실행됐다`);
    }
  };
  /** 화면이 바쁘면 그동안 온 접촉보다 타이머가 먼저 돈다. */
  const wait = (until: number) => {
    for (let at = g.nextDeadline(); at !== null && at <= until; at = g.nextDeadline()) { t = Math.max(t, at); judge(g.tick(t)); }
    t = Math.max(t, until);
  };
  const change = () => {
    const asked = r() < 0.3;
    const next = Array.from({ length: 12 }, (_, i) => slot(i + 1, r() < 0.4 && shown[i + 1]!.at(-1)!.meaning || `m${++rev}`, ++rev));
    for (const s of next) if (shown[s.cell]!.at(-1)!.meaning !== s.meaning) shown[s.cell] = [...shown[s.cell]!.slice(-3), { from: t, meaning: s.meaning, asked }];
    judge(g.layout(next, false, t, asked));
  };
  for (let i = 0; i < 200_000; i++) {
    wait(t + (r() < 0.8 ? r() * 200 : r() * 900));
    if (r() < 0.3) change();
    // 손가락이 닿고 떨어진 때와 그것이 전해진 때는 다르다. 그사이에 배열이 바뀌기도 한다.
    const at = t + r() * 400, up = at + 20 + r() * 120, cell = 1 + Math.floor(r() * 12);
    wait(at + r() * 5);
    if (r() < 0.1) { wait(t + r() * (r() < 0.2 ? 900 : 30)); change(); late++; }
    if (r() < 0.3) wait(t + r() * 160);
    touched = at; judge(g.down(1, cell, at));
    if (r() < 0.05) change();
    wait(Math.max(t, up + r() * 20)); judge(g.up(1, true, up));
  }
  assert.ok(fired > 50_000 && late > 10_000, `${fired}번 실행, 전해지기 전에 바뀐 것 ${late}번`);
});

test('무작위 사건 1,000,000개: 불변식이 깨지지 않는다', () => {
  const r = rng(7);
  const g = new TouchGuard();
  let t = 0, rev = 0, held = 0;
  let current = new Map<number, GuardSlot>();
  let pending = false;
  const born = new Map<number, { cell: number; token: string; at: number }>();
  const near = new Map<number, number>(), palms = new Set<number>(), big = new Set<number>();   // 화면에 닿아 있는 접촉 → 닿은 시각
  const cut = new Set<number>();                                                                // 끊겼지만 아직 화면에 있는 접촉
  const names = ['a', 'b', 'c'];
  for (let i = 0; i < 1_000_000; i++) {
    t += r() < 0.8 ? r() * 60 : r() * 900;
    const id = 1 + Math.floor(r() * 3);
    const cell = 1 + Math.floor(r() * 12);
    let out: GuardEvent[];
    const k = r();
    if (k < 0.30) {
      if (cut.has(id)) continue;                                   // 끊긴 접촉은 다시 닿지 않는다
      const fresh = !near.has(id), look = r();
      if (fresh) { near.set(id, t); g.touch(id, t); if (look < 0.1) palms.add(id); else if (look < 0.2) big.add(id); }
      out = fresh && look < 0.1 ? g.palm(id, t) : [];
      if (r() < 0.8) {
        out.push(...g.down(id, cell, t, big.has(id)));
        if (!born.has(id)) born.set(id, { cell, token: current.get(cell)?.token ?? '', at: t });
      }
    }
    else if (k < 0.58) {
      if (cut.delete(id)) { g.leave(id); out = []; } else out = g.up(id, r() < 0.9, t);
      near.delete(id); palms.delete(id); big.delete(id);
    }
    else if (k < 0.70) {
      if (near.has(id) && r() < 0.1) { palms.add(id); out = g.palm(id, t); }
      else out = g.move(id, r() < 0.8, t, big.has(id));
    }
    else if (k < 0.73) {
      const all = r() < 0.3;
      out = g.cancel(all ? null : id, t);
      if (all) for (const each of [near, palms, big, cut]) each.clear();
      else if (near.has(id)) cut.add(id);
    }
    else if (k < 0.93) { out = g.tick(t); }
    else {
      const name = names[Math.floor(r() * 3)]!;
      pending = r() < 0.2;
      const slots = deck(name, ++rev).map((s) => ({
        ...s, enabled: r() < 0.9,
        gesture: (r() < 0.1 ? 'hold' : 'tap') as 'hold' | 'tap',
        hold: (['none', 'none', 'secondary', 'repeat'] as const)[Math.floor(r() * 4)]!,
        double: r() < 0.1,
      }));
      current = new Map(slots.map((s) => [s.cell, s]));
      out = g.layout(slots, pending, t);
    }
    for (const f of fires(out)) {
      const s = current.get(f.cell)!;
      assert.equal(f.token, s.token, '지난 배열의 동작이 실행됐다');
      assert.ok(s.enabled && !pending, '잠긴 칸이 실행됐다');
      // 길게 누르기와 되풀이는 손가락 하나만 닿아 있을 때다. 무엇이 눌렀는지는 판정기만 안다(누른 것 하나는 뺀다).
      if (f.gesture === 'hold' || f.gesture === 'repeat') {
        held++;
        assert.equal(palms.size, 0, '손바닥이 얹힌 동안 길게 누르기가 실행됐다');
        const who = g.pressed();
        if (who) {
          assert.ok(!big.has(who.id), '큰 접촉이 길게 누르기를 실행했다');
          for (const [other, at] of near) assert.ok(other === who.id || t - at >= D.palmMs, '다른 손이 닿은 동안 길게 누르기가 실행됐다');
        }
      }
    }
    if (k >= 0.30 && k < 0.58) born.delete(id);
    const next = g.nextDeadline();
    assert.ok(next === null || Number.isFinite(next));
    const p = g.pressed();
    if (p) { assert.equal(current.get(p.cell)!.enabled, true); assert.ok(!palms.has(p.id), '손바닥이 눌린 모습으로 남았다'); }
  }
  assert.ok(held > 1000, `길게 누르기 ${held}회`);
});

test('키보드와 화면 읽기 프로그램도 같은 조건을 지나고, 길게 누르는 키는 두 번 눌러 확인한다', () => {
  const g = ready([...deck('a').slice(0, 11), slot(12, 'a.render', 1, { gesture: 'hold' })]);
  assert.deepEqual(g.activate(1, 2000), [{ kind: 'fire', cell: 1, token: 'a.1#1', gesture: 'tap' }]);
  assert.deepEqual(g.activate(12, 3000), [{ kind: 'confirm', cell: 12 }]);
  assert.deepEqual(g.activate(12, 4000), [{ kind: 'fire', cell: 12, token: 'a.render#1', gesture: 'hold' }]);
  assert.deepEqual(g.activate(12, 9000), [{ kind: 'confirm', cell: 12 }]);
  assert.deepEqual(g.activate(12, 9000 + D.confirmMs + 1), [{ kind: 'confirm', cell: 12 }]);
  g.layout(deck('b'), false, 20_000);
  assert.deepEqual(why(g.activate(1, 20_010)), ['settling']);
});

test('확인을 기다리는 동안 다른 키에 손대면 처음부터 다시 확인한다', () => {
  const render = slot(12, 'a.render', 1, { gesture: 'hold' }), slots = [...deck('a').slice(0, 11), render];
  const touch = (g: TouchGuard, cell: number, now: number) => { g.down(1, cell, now); return g.up(1, true, now + 60); };
  const between: ((g: TouchGuard) => void)[] = [
    (g) => { touch(g, 3, 2100); },
    (g) => { g.activate(3, 2100); },
    (g) => { g.down(1, 3, 2100); g.move(1, false, 2110); g.up(1, false, 2120); },      // 실행되지 않은 접촉도 손댄 것이다
  ];
  for (const other of between) {
    const g = ready(slots);
    assert.deepEqual(g.activate(12, 2000).map((e) => e.kind), ['confirm']);
    other(g);
    assert.deepEqual(g.activate(12, 2900).map((e) => e.kind), ['confirm']);
    assert.deepEqual(g.activate(12, 3000).map((e) => e.kind), ['fire']);
  }
  // 같은 키를 만진 것은 확인을 이어 간다.
  const g = ready(slots);
  g.activate(12, 2000);
  assert.deepEqual(why(touch(g, 12, 2100)), ['short']);
  assert.deepEqual(g.activate(12, 2900).map((e) => e.kind), ['fire']);
  // 손가락으로 끝까지 눌러 실행했으면 남은 확인이 없다. 자판으로 한 번 눌러 또 실행하지 않는다.
  g.activate(12, 10_000);
  g.down(1, 12, 10_100);
  assert.deepEqual(fires(g.tick(10_100 + D.holdMs)).map((e) => e.gesture), ['hold']);
  g.up(1, true, 10_700);
  assert.deepEqual(g.activate(12, 10_900).map((e) => e.kind), ['confirm']);
});

test('메뉴 키는 길게 누르는 보조 동작이 있을 때만 그것을 실행한다', () => {
  const g = ready([slot(1, 'copy', 1, { hold: 'secondary' }), slot(2, 'undo', 1, { hold: 'repeat' }), slot(3, 'render', 1, { gesture: 'hold' }),
    slot(4, 'paste', 1, { hold: 'secondary', enabled: false }), slot(5, 'cut')]);
  assert.deepEqual(g.activate(1, 2000, true), [{ kind: 'fire', cell: 1, token: 'copy#1', gesture: 'hold' }]);
  for (const cell of [2, 3, 5, 9]) assert.deepEqual(g.activate(cell, 3000 + cell, true), [], String(cell));
  assert.deepEqual(why(g.activate(4, 4000, true)), ['disabled']);
  assert.deepEqual(g.activate(3, 5000).map((e) => e.kind), ['confirm']);
  assert.deepEqual(g.activate(3, 5100, true), []);                                       // 확인을 건너뛰는 길이 되지 않는다
  assert.deepEqual(g.activate(3, 5200).map((e) => e.kind), ['fire']);
});
