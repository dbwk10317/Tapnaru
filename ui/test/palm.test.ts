import { test } from 'node:test';
import assert from 'node:assert/strict';
import { PALM, Sizes, SURE } from '../src/palm.ts';

/** 짧은 누름 몇 번으로 이 기기의 손가락 크기를 익힌 상태 */
function used(...sizes: number[]): Sizes {
  const s = new Sizes();
  for (const size of sizes) s.learn(size, 80);
  return s;
}

test('실제 크기를 알려 주는 기기에서는 25mm부터 손바닥이다', () => {
  // 손끝 8mm(43px), 엄지 14mm(76px)를 쓰는 사람
  for (const usual of [43, 60, 75]) {
    const s = used(usual, usual, usual);
    assert.equal(s.judge(usual * 1.7), 'finger', String(usual));
    assert.equal(s.judge(PALM - 1) === 'palm', false, String(usual));
    assert.equal(s.judge(PALM), 'palm', String(usual));
  }
  // 엄지를 눕혀도(24mm) 손가락이다.
  assert.equal(used(43, 45, 48).judge(130), 'finger');
});

test('배우기 전에는 누름을 버리지 않는다. 길게 누르기로만 보지 않는다', () => {
  const s = used(40, 42);
  assert.equal(s.judge(PALM - 1), 'finger');
  assert.equal(s.judge(PALM), 'doubt');
  assert.equal(s.judge(SURE - 1), 'doubt');
  assert.equal(s.judge(SURE), 'palm', '앱이 손바닥이라고 알려 준 접촉');
});

test('평소부터 크게 알려 주는 기기에서도 키가 눌린다', () => {
  const s = new Sizes();
  for (let i = 0; i < 3; i++) { assert.notEqual(s.judge(200), 'palm'); s.learn(200, 90); }
  assert.equal(s.judge(200), 'finger');
  assert.equal(s.judge(359), 'finger');
  assert.equal(s.judge(360), 'palm');
});

test('작게 알려 주는 기기에서는 평소의 세 배가 넘으면 수상하게 본다', () => {
  const s = used(20, 22, 21);
  assert.equal(s.judge(65), 'finger');
  assert.equal(s.judge(66), 'doubt');
  assert.equal(s.judge(PALM - 1), 'doubt');
  assert.equal(s.judge(PALM), 'palm');
});

test('얹힌 손바닥과 크기를 모르는 접촉에서는 배우지 않는다', () => {
  const s = used(44, 44, 44);
  for (let i = 0; i < 20; i++) { s.learn(170, 900); s.learn(1, 60); s.learn(0, 60); s.learn(SURE, 60); s.learn(NaN, 60); s.learn(50, NaN); }
  assert.equal(s.judge(PALM), 'palm');
  assert.equal(s.judge(70), 'finger');
  // 스친 손바닥이 거듭되어도 손가락의 크기를 잊지 않는다. 다섯에 한 번만 손가락이면 된다.
  for (let i = 0; i < 100; i++) { s.learn(i % 5 ? 150 + i : 44, 100); assert.equal(s.judge(PALM), 'palm', String(i)); }
  // 크기를 알려 주지 않는 기기(언제나 1×1)는 배우지도 가리지도 않는다.
  const none = used(1, 1, 1, 1);
  assert.equal(none.judge(1), 'finger');
});
