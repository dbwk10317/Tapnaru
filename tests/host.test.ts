// 컴퓨터 창의 계약(contract/host-ui.ts)을 화면과 네이티브가 똑같이 아는지 본다.
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { HOST_LIMITS, webAddress } from '../contract/host-ui.ts';

const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');

test('사람이 적은 웹 주소를 다듬는다', () => {
  for (const [text, want] of [
    ['192.168.0.10', 'http://192.168.0.10/'], ['nas', 'http://nas/'], ['nas.local:5000/a?b=1', 'http://nas.local:5000/a?b=1'], ['  http://192.168.0.1  ', 'http://192.168.0.1/'],
    ['HTTPS://NAS.local/상태', 'https://nas.local/%EC%83%81%ED%83%9C'], ['localhost:3000', 'http://localhost:3000/'], ['[fe80::1]:80', 'http://[fe80::1]/'],
  ]) assert.equal(webAddress(text), want, text);
  for (const bad of ['', ' ', 'ftp://nas/', 'file:///C:/Windows', 'javascript:alert(1)', 'javascript://nas/%0aalert(1)', 'data:text/html,a', 'http://', 'http:// nas/', 'nas local', 'http://me@nas/', 'http://me:pass@nas/', 'me:pass@nas', '//', 'http://nas:99999/', `http://${'a'.repeat(HOST_LIMITS.url)}`])
    assert.equal(webAddress(bad), null, bad);
});

test('화면이 보낼 수 있는 뜻과 네이티브가 아는 뜻이 같다', () => {
  const contract = read('contract/host-ui.ts');
  const body = contract.slice(contract.indexOf('export type HostIntent =')).split(/\n\nexport /)[0];
  const intents = [...new Set([...body.matchAll(/\{ t: '([a-z.]+)'/g)].map((m) => m[1]))].sort();
  assert.ok(intents.length > 30, `${intents.length}`);
  const cases = (path: string) => [...read(path).matchAll(/^ *case ([^:]*?)(?: when [^:]*)?:/gm)].flatMap((m) => [...m[1].matchAll(/"([a-z.]+)"/g)].map((x) => x[1]));
  const shared = cases('windows/Deck.Core/HostScreen.cs');
  assert.deepEqual([...new Set([...shared, ...cases('windows/Deck.App/Center.cs')])].filter((t) => intents.includes(t) || t.includes('.')).sort(), intents);
  // 기준 구현이 아는 것과 C# 코어가 아는 것도 같다.
  const kotlin = read('android/host/src/main/kotlin/deck/host/HostScreen.kt');
  assert.deepEqual([...kotlin.slice(kotlin.indexOf('fun intent(')).matchAll(/^ +"([a-z.]+)" ->/gm)].map((m) => m[1]).sort(), [...shared].sort());
  // 맥도 같다. 코어가 아는 것과 창을 맡는 쪽이 아는 것을 나눠 본다.
  const swift = (path: string, from: string) => { const s = read(path); assert.ok(s.includes(from), path); return [...s.slice(s.indexOf(from)).matchAll(/^ *case ((?:"[a-zA-Z.]+"(?:, )?)+):/gm)].flatMap((m) => [...m[1].matchAll(/"([a-zA-Z.]+)"/g)].map((x) => x[1])); };
  const core = swift('macos/Sources/DeckCore/Screen.swift', 'func intent('), center = swift('macos/Sources/DeckHost/Center.swift', 'case "ready":');
  assert.deepEqual([...core].sort(), [...shared].sort());
  assert.deepEqual([...new Set([...core, ...center])].filter((t) => intents.includes(t) || t.includes('.')).sort(), intents);
});

test('네이티브가 찾는 문구는 모두 있고, 있는 문구는 어디에선가 쓴다', () => {
  const words = new Set(Object.keys(JSON.parse(read('contract/native-text.json')).text));
  const files = (folder: string): string[] => readdirSync(new URL(`../${folder}`, import.meta.url), { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? (e.name === 'bin' || e.name === 'obj' ? [] : files(`${folder}/${e.name}`)) : /\.(cs|swift)$/.test(e.name) ? [`${folder}/${e.name}`] : []);
  const all = [...files('windows/Deck.App'), ...files('windows/Deck.Core'), ...files('macos/Sources')], asked = new Set<string>(), quoted = new Set<string>();
  for (const f of all) {
    const text = read(f);
    for (const m of text.matchAll(f.endsWith('/Tray.swift') ? /\b(?:word|plain)\("([a-zA-Z]+)"/g : /\b(?:App\.[Ss]ay|say|Say|notify|Notice|S)\("([a-zA-Z]+)"/g)) asked.add(m[1]);
    for (const m of text.matchAll(/"([a-zA-Z]+)"/g)) quoted.add(m[1]);
  }
  for (const m of read('macos/build.sh').matchAll(/native-text\.json "text\.([a-zA-Z]+)\./g)) { asked.add(m[1]); quoted.add(m[1]); }
  assert.ok(asked.size > 25, `${asked.size}`);
  assert.deepEqual([...asked].filter((id) => !words.has(id)).sort(), []);
  assert.deepEqual([...words].filter((id) => !quoted.has(id)).sort(), []);
});

test('팩이 컴퓨터에 부탁하는 일을 네이티브가 모두 안다', () => {
  const asks = { windows: new Set<string>(), macos: new Set<string>() };
  for (const name of readdirSync(new URL('../contract/packs/', import.meta.url)))
    for (const a of Object.values(JSON.parse(read(`contract/packs/${name}`)).actions) as { host?: string; os?: string[] }[])
      for (const os of ['windows', 'macos'] as const) if (a.host && (a.os ?? [os]).includes(os)) asks[os].add(a.host);
  const knows = (path: string, from: string, asked: Set<string>) => {
    const s = read(path); assert.ok(asked.size > 15 && s.includes(from), path);
    for (const ask of asked) assert.ok(s.slice(s.indexOf(from)).includes(`case "${ask}"`), `${path} ${ask}`);
  };
  knows('windows/Deck.App/Desk.cs', 'private void Open(', asks.windows);
  knows('macos/Sources/DeckHost/MacDesk.swift', 'case "host.open"', asks.macos);
});
