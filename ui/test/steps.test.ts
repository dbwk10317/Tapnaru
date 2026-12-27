import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { DeckIntent, Slot } from '../../contract/deck-ui.ts';
import { initial } from '../src/sim/fixtures.ts';
import { Editor } from '../src/sim/editor.ts';
import { incoming, RUN, samples } from '../src/sim/steps.ts';
import { obs } from '../src/sim/live.ts';

/** 편집 중인 체험 엔진. 바꿀 때마다 배열과 고를 수 있는 동작을 다시 만든다. */
function editing() {
  const s = initial(), ed = new Editor(), live = obs('', 'ko');
  ed.change(s, { t: 'edit.begin' }, () => { });
  ed.sync(s, live);
  const change = (intent: DeckIntent): Slot[] => {
    ed.change(s, intent, () => { });
    s.deck.slots = Object.values(ed.layouts)[0]!;
    ed.sync(s, live);
    return s.deck.slots;
  };
  return { s, change };
}

test('체험판에서 연속 동작을 만들고 고치고 비운다', () => {
  const { s, change } = editing(), cell = 12;
  const set = (steps: string[]) => change({ t: 'edit.steps', cell, steps })[cell - 1]!;
  const first = set(samples[0]!.steps);
  assert.equal(first.actionId, RUN);
  assert.deepEqual(first.steps!.map(k => k.id), samples[0]!.steps);
  assert.deepEqual([first.label.ko, first.icon, first.gesture, first.state], ['DaVinci Resolve 외 3개', 'sequence', 'tap', 'ready']);
  // 무거운 단계가 들어 있으면 길게 눌러야 시작한다.
  assert.equal(set(samples[1]!.steps).gesture, 'hold');
  // 이름은 단계를 고쳐도 남는다.
  change({ t: 'edit.style', cell, label: '마무리' });
  const named = set(['save']);
  assert.deepEqual([named.label.ko, named.own?.label?.ko], ['마무리', '마무리']);
  const plain = change({ t: 'edit.style', cell, label: '' })[cell - 1]!;
  assert.deepEqual([plain.label.ko, plain.own], ['저장', undefined]);
  // 고른 기호도 남고, 비우면 연속 동작의 기호로 돌아간다.
  change({ t: 'edit.style', cell, icon: 'star' });
  assert.equal(set(['undo']).icon, 'star');
  assert.equal(change({ t: 'edit.style', cell, icon: '' })[cell - 1]!.icon, 'sequence');
  // 여는 앱의 동작은 그 단계가 앞에 있을 때만 된다.
  set(['open:resolve']);
  assert.ok(s.edit.actions.some(a => a.id === 'resolve.marker' && a.only === 'step'));
  assert.equal(set(['open:resolve', 'resolve.marker']).reason, null);
  assert.equal(set(['resolve.marker', 'open:resolve']).reason?.code, 'step_order');
  // 모르는 단계와 열 개가 넘는 단계는 받지 않는다.
  const before = s.deck.slots[cell - 1]!.steps;
  assert.deepEqual(set(['nothing']).steps, before);
  assert.deepEqual(set(Array(11).fill('wait:500')).steps, before);
  change({ t: 'edit.style', cell, label: '끝', icon: 'star' });
  const empty = set([]);
  assert.deepEqual([empty.actionId, empty.state, empty.steps, empty.own], [null, 'empty', undefined, undefined]);
});

test('켜고 끄는 동작은 키에만, 정해 둔 쪽과 기다리기·소리는 단계에만 놓는다', () => {
  const { s, change } = editing();
  const only = (id: string) => s.edit.actions.find(a => a.id === id)?.only;
  assert.deepEqual(['obs.record', 'obs.record=on', 'obs.record=off', 'agent:claude', 'wait:3000', 'host.mic=on', 'host.output:USB DAC', 'save'].map(only),
    ['key', 'step', 'step', 'key', 'step', 'step', 'step', undefined]);
  assert.equal(new Set(s.edit.actions.map(a => a.id)).size, s.edit.actions.length);
  const [on, off] = ['obs.record=on', 'obs.record=off'].map(id => s.edit.actions.find(a => a.id === id)!);
  assert.notDeepEqual(on!.label, off!.label);
  assert.equal(off!.gesture, 'hold');
  // 다른 동작으로 바꾸면 단계가 남지 않는다.
  change({ t: 'edit.steps', cell: 3, steps: ['wait:500'] });
  assert.equal(change({ t: 'edit.assign', cell: 3, actionId: 'save' })[2]!.steps, undefined);
});

test('가져오기 미리보기는 달라지는 것과 넣을 수 없는 까닭을 함께 말한다', () => {
  const s = initial(), all = incoming('import', s);
  assert.equal(all.layouts.length, 3);
  for (const l of all.layouts) assert.ok(l.keys.length <= 12 && l.keys.length <= l.changed && s.hosts.some(h => h.id === l.hostId), l.id);
  assert.ok(all.left.every(l => l.reason.code));
  assert.deepEqual(incoming('import-none', s).layouts, []);
  assert.equal(incoming('import-same', s).same, 3);
});
