// 공통 벡터를 TS 구현과 키 표에 대조한다. 같은 벡터를 Kotlin, C#, Swift 시험도 읽는다.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { DELETING, FORBIDDEN, isComposing, isForbidden, isTyping, KEYS, legendOf, parseChord } from '../contract/pack.ts';

const json = (path: string) => JSON.parse(readFileSync(new URL(`../contract/${path}`, import.meta.url), 'utf8'));

test('단축키 벡터', () => {
  for (const c of json('vectors/chords.json').cases) {
    const at = `${c.os} ${c.text}`;
    assert.equal(parseChord(c.text, c.os) !== null, c.ok, at);
    assert.equal(isForbidden(c.text, c.os), c.blocked, at);
    if (c.blocked) continue;
    assert.equal(isTyping(c.text, c.os), c.typing, at);
    assert.equal(isComposing(c.text, c.os), c.ime, at);
    assert.deepEqual(legendOf(c.text, c.os), c.legend, at);
  }
});

test('모든 조합의 판정이 표와 같다', () => {
  const { keys, rows } = json('vectors/chords.json').table;
  assert.deepEqual([...keys].sort(), Object.keys(json('keys.json').keys).sort());
  for (const { os, mods, is } of rows) assert.equal(keys.map((k: string) => {
    const text = mods ? `${mods}+${k}` : k;
    return !parseChord(text, os) ? '-' : isForbidden(text, os) ? 'x' : isComposing(text, os) ? 'i' : isTyping(text, os) ? 't' : 'c';
  }).join(''), is, `${os} ${mods}`);
});

test('키 표는 모든 키를 한 번씩, 표기는 TS와 같다', () => {
  const table = json('keys.json');
  assert.deepEqual(Object.keys(table.keys).sort(), [...KEYS].sort());
  for (const column of [(k: any) => k[0], (k: any) => `${k[1]}/${k[2]}`, (k: any) => k[3]]) {
    const seen = Object.values(table.keys).map(column).filter((v) => v !== null);
    assert.equal(new Set(seen).size, seen.length);
  }
  for (const [name, k] of Object.entries<any>(table.keys)) {
    assert.deepEqual(legendOf(name, 'windows'), [k[4]], name);
    if (k[3] !== null) assert.deepEqual(legendOf(name, 'macos'), [k[5]], name);
    else assert.equal(parseChord(name, 'macos'), null, name);
  }
  assert.deepEqual({ keys: table.blocked.keys, windows: table.blocked.windows, macos: table.blocked.macos }, { keys: DELETING, ...FORBIDDEN });
  for (const [name, m] of Object.entries<any>(table.modifiers.macos)) assert.deepEqual(legendOf(`${name}+A`, 'macos'), [m[1], 'A']);
  for (const [name, m] of Object.entries<any>(table.modifiers.windows)) assert.deepEqual(legendOf(`${name}+A`, 'windows'), [m[3], 'A']);
});
