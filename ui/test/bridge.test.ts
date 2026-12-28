import { beforeEach, test } from 'node:test';
import assert from 'node:assert/strict';
import type { DeckBridge } from '../../contract/deck-ui.ts';

type Page = { deckNative?: { postMessage(text: string): void; onmessage: ((e: { data: unknown }) => void) | null }; deckFast?: { postMessage(text: string): void } };
const page: Page = {};
Object.assign(globalThis, { window: page, __DEV__: false });
const { connectDeck } = await import('../src/bridge.ts');

const never = (): DeckBridge => { throw new Error('체험 엔진을 만들 까닭이 없다'); };
let said: string[] = [];
beforeEach(() => {
  said = [];
  page.deckNative = { postMessage: (text) => { said.push('native ' + text); }, onmessage: null };
  page.deckFast = { postMessage(text) { assert.equal(this, page.deckFast, '넣어 준 객체의 함수로 불러야 한다'); said.push('fast ' + text); } };
});
const answer = (value: unknown) => page.deckNative!.onmessage!({ data: JSON.stringify(value) });

test('앱의 첫 답을 받기 전에는 앱이 화면을 알게 되는 길로만 말한다', () => {
  const bridge = connectDeck(never);
  bridge.onmessage = () => {};
  bridge.post({ t: 'ready' });
  bridge.post({ t: 'ready' });
  assert.deepEqual(said, ['native {"t":"ready"}', 'native {"t":"ready"}']);
});

test('첫 답 이후에도 명령은 출처가 확인되는 경로로만 보낸다', () => {
  const bridge = connectDeck(never), heard: unknown[] = [];
  bridge.onmessage = (m) => { heard.push(m); bridge.post({ t: 'drawn' }); };
  bridge.post({ t: 'ready' });
  answer({ m: 'state', patch: {} });
  bridge.post({ t: 'ready' });
  assert.deepEqual(said, ['native {"t":"ready"}', 'native {"t":"drawn"}', 'native {"t":"ready"}']);
  assert.deepEqual(heard, [{ m: 'state', patch: {} }]);
});

test('스크롤 보정이 없어도 명령의 순서는 같다', () => {
  delete page.deckFast;
  const bridge = connectDeck(never);
  bridge.onmessage = () => {};
  bridge.post({ t: 'ready' });
  answer({ m: 'state', patch: {} });
  bridge.post({ t: 'drawn' });
  assert.deepEqual(said, ['native {"t":"ready"}', 'native {"t":"drawn"}']);
});
