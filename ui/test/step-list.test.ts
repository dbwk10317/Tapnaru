import { test } from 'node:test';
import assert from 'node:assert/strict';
import { firstAction, parameter, reorder } from '../src/step-list.ts';

test('보통 키는 첫 단계로 이어지고 켜고 끄는 키는 켜기부터 시작한다', () => {
  const options = [{ id: 'save' }, { id: 'mic', only: 'key' }, { id: 'mic=off', only: 'step' },
    { id: 'mic=on', only: 'step' }, { id: 'agent:quota', only: 'key' }] as const;
  assert.equal(firstAction(options, 'save'), 'save');
  assert.equal(firstAction(options, 'mic'), 'mic=on');
  for (const id of ['', 'deck.steps', 'agent:quota', 'unknown']) assert.equal(firstAction(options, id), undefined);
});

test('같은 단계가 두 번 있어도 끌어 옮긴 줄만 이동한다', () => {
  const ids = ['save', 'wait:500', 'save', 'host.volume:0'];
  const list = ids.map(id => ({ id }));
  assert.deepEqual(reorder(list, 2, 3), ['save', 'wait:500', 'host.volume:0', 'save']);
  assert.deepEqual(reorder(list, 3, 0), ['host.volume:0', 'save', 'wait:500', 'save']);
  assert.deepEqual(list.map(item => item.id), ids);
});

test('기다리기와 음량만 값으로 묶고 출력 장치는 구별한다', () => {
  assert.equal(parameter('wait:60000'), 'waitStep');
  assert.equal(parameter('host.volume:0'), 'stepVolume');
  assert.equal(parameter('host.output:USB DAC'), undefined);
  assert.equal(parameter('host.volume'), undefined);
});
