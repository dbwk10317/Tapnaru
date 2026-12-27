import { test } from 'node:test';
import assert from 'node:assert/strict';
import { EDGE } from '../src/finger.ts';
import { holds, SWIPE } from '../src/tap.ts';

const area = { left: 100, top: 10, right: 148, bottom: 58 }, center = { x: 124, y: 34 };
const at = (dx: number, dy = 0) => ({ x: center.x + dx, y: center.y + dy });

test('손끝이 단추 안에서 구르거나 테두리를 살짝 넘어도 누름이다', () => {
  for (const [dx, dy] of [[0, 0], [9, 0], [-20, 14], [24 + EDGE - 1, 0], [0, 24 + EDGE - 1], [-24 - EDGE, -24 - EDGE]] as const)
    assert.ok(holds(center, at(dx, dy), area), `${dx},${dy}`);
});
test('테두리에서 더 멀어지면 누름이 아니다', () => {
  for (const [dx, dy] of [[24 + EDGE, 0], [0, 24 + EDGE], [-24 - EDGE - 1, 0], [0, -24 - EDGE - 1], [NaN, 0]] as const)
    assert.ok(!holds(center, at(dx, dy), area), `${dx},${dy}`);
});
test('넓은 단추에서도 옆으로 밀면 쪽을 넘기는 손짓이다', () => {
  const wide = { left: 0, top: 0, right: 600, bottom: 60 };
  assert.ok(holds({ x: 300, y: 30 }, { x: 300 + SWIPE - 1, y: 30 }, wide));
  assert.ok(!holds({ x: 300, y: 30 }, { x: 300 + SWIPE, y: 30 }, wide));
  assert.ok(!holds({ x: 300, y: 30 }, { x: 300 - SWIPE, y: 30 }, wide));
  assert.ok(holds({ x: 300, y: 5 }, { x: 300, y: 58 }, wide));         // 위아래로 구른 것은 아직 누름이다
});
