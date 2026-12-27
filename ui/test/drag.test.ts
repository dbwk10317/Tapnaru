import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DragValue, DRAG_CONFIRM_MS, DRAG_INTERVAL_MS } from '../src/drag.ts';

function rig() {
  const sent: [string, number, boolean][] = [];
  return { sent, d: new DragValue((token, value, final) => sent.push([token, value, final])) };
}

test('끄는 동안 33ms보다 자주 보내지 않고, 놓으면 마지막 값을 확정한다', () => {
  const { d, sent } = rig();
  d.sync('w#1', 64);
  assert.ok(d.begin());
  for (let t = 0; t <= 1000; t += 4) d.drag(64 - t / 25, 5000 + t);
  assert.ok(sent.length <= 1000 / DRAG_INTERVAL_MS + 1);
  d.end(6001);
  assert.deepEqual(sent.at(-1), ['w#1', 24, true]);
  assert.deepEqual(d.view(), { value: 24, dragging: false, settling: true });
  d.sync('w#1', 24);
  assert.deepEqual(d.view(), { value: 24, dragging: false, settling: false });
});

test('K07: 끄는 도중 컴퓨터가 바뀌면 취소하고 새 컴퓨터에는 아무것도 보내지 않는다', () => {
  const { d, sent } = rig();
  d.sync('windows#1', 64);
  d.begin();
  d.drag(50, 1000);
  const before = sent.length;
  assert.equal(d.sync('macbook#1', null), true);
  assert.equal(d.view().value, null);
  d.drag(10, 1100); d.flush(1200); d.end(1300);
  assert.equal(d.sync('macbook#1', 28), false);
  assert.equal(sent.length, before);
  assert.deepEqual(d.view(), { value: 28, dragging: false, settling: false });
});

test('K08: 이름이 같아도 연결 세대가 달라지면 취소한다', () => {
  const { d } = rig();
  d.sync('w/spk#1', 40);
  d.begin();
  assert.equal(d.sync('w/spk#2', 40), true);
  assert.equal(d.view().dragging, false);
});

test('읽은 값이 없으면 끌 수 없고, 건드리기만 하면 아무것도 보내지 않는다', () => {
  const { d, sent } = rig();
  assert.equal(d.begin(), false);
  d.sync('w#1', null);
  assert.equal(d.begin(), false);
  d.sync('w#1', 30);
  d.begin(); d.end(10);
  assert.equal(sent.length, 0);
});

test('살짝 움직였다 돌아오면 보낸 것이 있을 때만 확정한다', () => {
  const { d, sent } = rig();
  d.sync('w#1', 30);
  d.begin(); d.drag(30.4, 100); d.drag(30, 110); d.end(120);
  assert.deepEqual(sent, []);
  d.begin(); d.drag(35, 200); d.drag(30, 210); d.end(220);
  assert.deepEqual(sent, [['w#1', 35, false], ['w#1', 30, true]]);
});

test('잡고만 있는 동안 컴퓨터에서 바뀐 값을 되돌려 보내지 않는다. 엉뚱한 숫자는 버린다', () => {
  const { d, sent } = rig();
  d.sync('w#1', 30);
  d.begin(); d.sync('w#1', 55); d.drag(Number.NaN, 100); d.drag(Number.POSITIVE_INFINITY, 140); d.end(200);
  assert.deepEqual(sent, []);
  assert.deepEqual(d.view(), { value: 55, dragging: false, settling: false });
});

test('얹혀만 있는 손은 화면의 숫자를 붙잡지 않는다. 끌기 시작하면 그때 보이던 값에서 떠난다', () => {
  const { d, sent } = rig();
  d.sync('w#1', 30);
  d.begin(); d.sync('w#1', 55);
  assert.deepEqual(d.view(), { value: 55, dragging: true, settling: false });
  d.drag(55, 100); d.end(110);                             // 떨림만 넘고 제자리다
  assert.deepEqual(sent, []);
  d.begin(); d.drag(60, 200); d.sync('w#1', 20);
  assert.equal(d.view().value, 60);                        // 끄는 동안에는 손가락의 값이다
});

test('막 놓은 막대를 스치거나 얹힌 손에게서 넘겨받아도 놓은 값에서 떠난다', () => {
  const { d, sent } = rig();
  d.sync('w#1', 30);
  d.begin(); d.drag(80, 100); d.end(200);
  d.begin(); d.end(250);                                   // 스쳤다
  assert.deepEqual(d.view(), { value: 80, dragging: false, settling: true });
  d.begin(); d.begin();                                    // 얹힌 손이 있는데 다른 손이 잡았다
  assert.equal(d.view().value, 80);
  d.drag(80, 300); d.end(310);
  assert.equal(sent.length, 2);
  assert.equal(d.view().value, 80);
  assert.equal(d.nextDeadline(), 200 + DRAG_CONFIRM_MS);
});

test('끌던 접촉이 거둬지면 더 보내지 않고, 마지막으로 보낸 값을 확인이 올 때까지 보인다', () => {
  const { d, sent } = rig();
  d.sync('w#1', 30);
  d.begin(); d.drag(50, 100); d.drag(70, 110); d.cancel(120);
  assert.deepEqual(sent, [['w#1', 50, false]]);
  assert.deepEqual(d.view(), { value: 50, dragging: false, settling: true });
  d.sync('w#1', 50);
  assert.deepEqual(d.view(), { value: 50, dragging: false, settling: false });
  d.begin(); d.cancel(200);                                // 아무것도 보내지 않았으면 기다릴 것도 없다
  assert.deepEqual(d.view(), { value: 50, dragging: false, settling: false });
});

test('확인이 오지 않으면 마지막으로 읽은 값으로 돌아간다', () => {
  const { d } = rig();
  d.sync('w#1', 30);
  d.begin(); d.drag(80, 100); d.end(200);
  assert.equal(d.nextDeadline(), 200 + DRAG_CONFIRM_MS);
  d.flush(200 + DRAG_CONFIRM_MS);
  assert.deepEqual(d.view(), { value: 30, dragging: false, settling: false });
});

test('확인이 오기 전에 다시 잡으면 놓은 값에서 이어 간다', () => {
  const { d, sent } = rig();
  d.sync('w#1', 30);
  d.begin(); d.drag(80, 100); d.end(200);
  assert.ok(d.begin());
  assert.equal(d.view().value, 80);
  d.sync('w#1', 80); d.end(300);
  assert.deepEqual(sent.at(-1), ['w#1', 80, true]);
  assert.equal(sent.length, 2);
});

test('느린 응답으로 옛 값이 먼저 와도 놓은 값에서 튀지 않는다', () => {
  const { d } = rig();
  d.sync('w#1', 30);
  d.begin(); d.drag(80, 100); d.end(200);
  d.sync('w#1', 55);
  assert.equal(d.view().value, 80);
  d.sync('w#1', 80);
  assert.deepEqual(d.view(), { value: 80, dragging: false, settling: false });
});
