import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import { buildSync } from 'esbuild';
import { initial } from '../src/sim/fixtures.ts';
import { validIcon } from '../src/dom.ts';
import { Editor } from '../src/sim/editor.ts';
import { obs } from '../src/sim/live.ts';
import { savedDate, why } from '../src/strings.ts';
import { countdowns } from '../src/overlay.ts';
import { initial as host } from '../src/sim/host.ts';

test('Chrome에서 밝고 어두운 화면의 잠금·비활성·편집·전환 표면과 실제 글자, 경계를 합성해 검사한다', () => {
  // dist를 읽으면 빌드 전 시험에서 지난번 화면을 검사하게 된다.
  const ui = fileURLToPath(new URL('../', import.meta.url));
  const installed = fileURLToPath(new URL('../../../tools/python/.venv/Scripts/python.exe', import.meta.url));
  const python = process.env.PLAYWRIGHT_PYTHON ?? (existsSync(installed) ? installed : 'python');
  const { outputFiles } = buildSync({
    absWorkingDir: ui, entryPoints: ['src/deck.ts'], format: 'esm', write: false, outdir: '.', bundle: true,
    target: 'chrome120', define: { __DEV__: 'false' }, external: ['*.otf', '*.webp'],
  });
  const files = (ext: string) => outputFiles.find(f => f.path.endsWith(ext))!.text;
  const result = spawnSync(python, ['-X', 'utf8', 'test/composed.py'], {
    cwd: ui, encoding: 'utf8', input: JSON.stringify({ js: files('.js'), css: files('.css') }), timeout: 240000,
  });
  assert.equal(result.status, 0, result.error?.message || result.stderr || result.stdout);
  assert.equal(JSON.parse(result.stdout).surfaces, 48);
});

test('보조 동작은 이름 대신 고유 ID로 저장되고 기본 이름은 두 언어를 되살린다', () => {
  const s = initial(), ed = new Editor();
  ed.change(s, { t: 'edit.begin' }, () => {});
  ed.sync(s, obs('', 'ko'));
  const longPress = s.edit.actions.find(a => a.gesture === 'hold');
  const main = s.deck.slots.find(a => a.state === 'ready' && a.gesture === 'tap');
  const common = s.edit.actions.find(a => a.id.startsWith('common.') && a.state === 'ready' && a.gesture === 'tap');
  const extra = s.edit.actions.find(a => !a.id.startsWith('common.') && a.state === 'ready' && a.gesture === 'tap' && a.id !== main?.actionId);
  assert.ok(main && common && extra && longPress);
  const cell = main.cell;
  const apply = (intent: Parameters<Editor['change']>[1]) => {
    ed.change(s, intent, () => {});
    s.deck.slots = Object.values(ed.layouts)[0]!;
    return s.deck.slots[cell - 1]!;
  };
  const original = s.deck.slots[cell - 1]!.label;
  const extras = apply({ t: 'edit.gesture', hold: common.id, double: extra.id, cell });
  assert.equal(extras.hold?.kind === 'secondary' && extras.hold.action, common.id);
  assert.equal(extras.double?.action, extra.id);
  apply({ t: 'edit.style', cell, label: '내 키' });
  assert.deepEqual(apply({ t: 'edit.style', cell, label: '' }).label, original);
  const heavy = apply({ t: 'edit.assign', cell, actionId: longPress.id });
  assert.deepEqual([heavy.gesture, heavy.double, heavy.hold], ['hold', null, null]);
});

test('기호를 비우면 앱을 여는 키는 그 앱의 그림으로, 다른 키는 동작의 기호로 돌아간다', () => {
  const s = initial(), ed = new Editor();
  ed.change(s, { t: 'edit.begin' }, () => {});
  ed.sync(s, obs('', 'ko'));
  const apply = (intent: Parameters<Editor['change']>[1]) => {
    ed.change(s, intent, () => {});
    s.deck.slots = Object.values(ed.layouts)[0]!;
    return s.deck.slots[4]!;
  };
  // 그림은 컴퓨터가 보낸다. 시험에는 없으므로 하나를 준다.
  s.edit.actions.find(a => a.id === 'open:chrome')!.picture = 'icon/chrome.png';
  for (const id of ['open:chrome', 'common.copy']) {
    const plain = apply({ t: 'edit.assign', cell: 5, actionId: id });
    assert.equal(!!plain.picture, id.startsWith('open:'), id);
    // 동작이 본래 쓰는 기호라도 직접 고르면 고른 것이다.
    for (const icon of ['star', plain.icon]) {
      const own = apply({ t: 'edit.style', cell: 5, icon });
      assert.deepEqual([own.icon, own.picture, own.label, own.own], [icon, null, plain.label, { icon }]);
      const back = apply({ t: 'edit.style', cell: 5, icon: '' });
      assert.deepEqual([back.icon, back.picture, back.label, back.own], [plain.icon, plain.picture, plain.label, undefined]);
    }
    // 동작을 새로 놓은 칸에는 앞의 기호가 남지 않는다.
    apply({ t: 'edit.style', cell: 5, icon: 'star' });
    assert.deepEqual(apply({ t: 'edit.assign', cell: 5, actionId: id }), plain);
  }
});

test('앱 그림은 PNG 데이터 또는 같은 출처의 icon 폴더 한 단계만 허용한다', () => {
  for (const uri of ['icon/그림 3.1.png', 'icon/photo-edit_2.png', 'data:image/png;base64,QUJDZA=='])
    assert.equal(validIcon(uri), true, uri);
  for (const uri of [null, '', '/icon/a.png', '//other/icon/a.png', 'icon/../a.png', 'icon/sub/a.png',
    'icon/..\\a.png', 'icon/%2fa.png', 'icon/a.png?b', 'data:image/svg+xml;base64,QUJDZA==', 'icon/text.html'])
    assert.equal(validIcon(uri), false, String(uri));
});

test('보관함은 자정과 연도를 넘길 때도 어제와 오늘을 구별한다', () => {
  const now = new Date(2026, 0, 1, 15);
  assert.equal(savedDate(new Date(2026, 0, 1, 14, 20, 15).getTime(), now), '오늘 14:20');
  assert.equal(savedDate(new Date(2025, 11, 31, 23, 59).getTime(), now), '어제');
  assert.match(savedDate(new Date(2025, 11, 3).getTime(), now), /12월 3일/);
  assert.match(why({ code: 'no_answer' }, true), /했습니다\. 실행됐을/);
});

test('만료 시간은 요청별로 독립적으로 줄어든다', () => {
  const s = host('qr', new URLSearchParams('theme=light'));
  const clock = countdowns(), first = clock(s, s)!;
  assert.equal(clock(s, { confirm: null, recorder: null }), first);
  assert.equal(clock(s, { pairing: s.pairing }), first);
  s.pairing.expiresInMs = 1000;
  const sooner = clock(s, { pairing: s.pairing })!;
  assert.ok(sooner < first);
  s.pairing.expiresInMs = 120000;
  assert.equal(clock(s, { pairing: s.pairing }), sooner);
  s.pairing.step = 'compare';
  assert.ok(clock(s, { pairing: s.pairing })! > sooner);
});
test('같은 키를 새로 기록하면 새 시간을 따르고, 늦게 도착한 같은 기록은 늘리지 않는다', () => {
  const s = host('recorder', new URLSearchParams('theme=light')), clock = countdowns();
  s.recorder!.expiresInMs = 3000;
  const first = clock(s, { recorder: s.recorder! })!;
  s.recorder!.expiresInMs = 4000;
  assert.equal(clock(s, { recorder: s.recorder! }), first);
  s.recorder!.expiresInMs = 20000;
  const renewed = clock(s, { recorder: s.recorder! })!;
  assert.ok(renewed - first > 16000);
  s.recorder!.expiresInMs = 500;
  assert.ok(clock(s, { recorder: s.recorder! })! < first);
});
