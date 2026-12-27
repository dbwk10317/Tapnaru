// 시험에서 실제로 오간 말과 화면 상태(contract/vectors/messages.json)를 TypeScript 규약의 형식에 대조한다.
// 규약에 없는 필드, 빠진 필드, 정해지지 않은 값이 있으면 컴파일이 실패한다. 화면과 네이티브 쪽이 서로 다른 규약을 말하지 못하게 한다.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url)).replaceAll('\\', '/');
const read = (path: string) => readFileSync(join(root, path), 'utf8');

test('실제로 오간 말과 화면 상태는 규약의 형식과 맞는다', () => {
  const all = JSON.parse(read('contract/vectors/messages.json'));
  const list = (name: string, type: string, items: unknown[]) => `export const ${name}: ${type}[] = [\n${items.map((m) => JSON.stringify(m)).join(',\n')}\n];\n`;
  const folder = mkdtempSync(join(tmpdir(), 'deck-types-'));
  try {
    const file = join(folder, 'messages.ts');
    writeFileSync(file, `import type { FromHost, FromTablet, Sent } from '${root}contract/protocol.ts';\nimport type { EngineMessage } from '${root}contract/deck-ui.ts';\nimport type { HostPatch } from '${root}contract/host-ui.ts';\n`
      + list('host', 'Sent<FromHost>', all.host) + list('tablet', 'Sent<FromTablet>', all.tablet) + list('screen', 'EngineMessage', all.screen) + list('window', 'HostPatch', all.window));
    const options = ['--ignoreConfig', '--noEmit', '--strict', '--target', 'ES2023', '--module', 'ESNext', '--moduleResolution', 'Bundler', '--allowImportingTsExtensions', '--types', ''];
    let output = '';
    try { execFileSync(process.execPath, [join(root, 'ui/node_modules/typescript/bin/tsc'), ...options, file], { encoding: 'utf8', stdio: 'pipe' }); }
    catch (e: any) { output = `${e.stdout ?? ''}${e.stderr ?? ''}` || String(e); }
    assert.equal(output.split('\n').slice(0, 20).join('\n'), '');
    // 검사가 실제로 일하는지 본다. 없는 필드 하나를 넣으면 실패해야 한다.
    writeFileSync(file, `import type { FromTablet } from '${root}contract/protocol.ts';\nexport const bad: FromTablet[] = [{ "t": "beat", "extra": 1 }];\n`);
    assert.throws(() => execFileSync(process.execPath, [join(root, 'ui/node_modules/typescript/bin/tsc'), ...options, file], { stdio: 'pipe' }));
  } finally { rmSync(folder, { recursive: true, force: true }); }
});

/** 한 갈래 형식에 적힌 t의 값 */
const kinds = (source: string, type: string) => {
  const body = source.slice(source.indexOf(`export type ${type} =`)).split(/\n\n(?:export|\/\/|\/\*\*)/)[0];
  return [...new Set([...body.matchAll(/\{ t: '([a-z.]+)'/g)].map((m) => m[1]))];
};

test('화면이 보낼 수 있는 뜻은 모두 네이티브 쪽이 안다', () => {
  const deck = kinds(read('contract/deck-ui.ts'), 'DeckIntent');
  const known = read('android/core/src/main/kotlin/deck/core/Ui.kt');
  assert.ok(deck.length > 50, `${deck.length}`);
  assert.deepEqual(deck.filter((t) => !known.includes(`"${t}"`)), []);
});
