import { test } from 'node:test';
import assert from 'node:assert/strict';
import { matchesApp } from '../src/app-search.ts';

test('이름, 한글 표기와 약칭을 PC와 태블릿에서 함께 찾는다', () => {
  for (const [name, queries] of [
    ['Blender 5.3', ['Blender', 'blen', '블렌더', '블랜더']],
    ['DaVinci Resolve', ['다빈치', 'resolve']],
    ['OBS Studio', ['옵스', 'OBS']],
    ['Visual Studio Code', ['vscode', 'VS Code', 'visual studio']],
    ['가람 노트', ['가람', '가람노트', '가람 노트']],
    ['Spotify', ['스포티파이']], ['Google Chrome', ['크롬']],
  ] as const) for (const q of queries) assert.ok(matchesApp(name, q.normalize('NFD')), name + ' / ' + q);
  assert.equal(matchesApp('Jobs', '옵스'), false);
  assert.equal(matchesApp('Visual Studio', 'VS Code'), false);
});
