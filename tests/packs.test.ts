import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { isForbidden, isTyping, parseChord, type Pack, type PackAction } from '../contract/pack.ts';

const at = (p: string) => new URL(`../contract/${p}`, import.meta.url);
const read = (p: string) => JSON.parse(readFileSync(at(p), 'utf8'));
const icons = read('icons.json').icons as Record<string, unknown>;
const packs = readdirSync(at('packs/')).map((f) => ({ file: f, pack: read(`packs/${f}`) as Pack }));
const byId = new Map(packs.map(({ pack }) => [pack.id, pack]));
const full = (pack: Pack, name: string) => (name.includes('.') ? name : `${pack.id}.${name}`);
const find = (id: string) => { const [p, a] = id.split('.'); return byId.get(p!)?.actions[a!]; };
const words = (t: { ko: string; en: string }) => t.ko.trim() !== '' && t.en.trim() !== '';
/** 기본 덱에서 앱이 들어갈 자리. 어떤 앱이 올지는 컴퓨터마다 다르다. */
const program = (c: string | null) => c !== null && c.startsWith('program:');
/** 에이전트의 사용량이 놓일 자리. 'agent:claude|folder'에서 folder는 사용량을 읽을 컴퓨터가 없을 때 오는 동작이다. */
const agent = (c: string | null) => c !== null && c.startsWith('agent:');
/** 사용자가 앱에서 만든 것(장면)이 들어갈 자리. 'scene:1|studio'에서 studio는 그만큼 만들지 않았을 때 오는 동작이다. */
const choice = (c: string | null) => c !== null && /^[a-zA-Z0-9]+:\d+(\||$)/.test(c) && !program(c);
const spare = (c: string) => c.split('|')[1];
/** 팩에 적힌 칸들에 실제로 올 수 있는 동작의 이름 */
const real = (cells: (string | null)[]) => cells.flatMap((c) => (c === null ? [] : program(c) ? (spare(c) ? [spare(c)!] : []) : agent(c) ? [spare(c)!] : choice(c) ? [c.split(':')[0]!, ...(spare(c) ? [spare(c)!] : [])] : [c]));
/** 떨어져서 조종하는 동작 */
const live = (a: PackAction) => a.scope === 'host' && a.link === true;

test('파일 이름과 식별자, 이름과 기호가 갖춰져 있다', () => {
  for (const { file, pack } of packs) {
    assert.equal(file, `${pack.id}.json`);
    assert.match(pack.id, /^[a-z0-9]+$/);
    for (const [name, a] of Object.entries(pack.actions)) {
      const id = `${pack.id}.${name}`;
      assert.match(name, /^[a-zA-Z0-9]+$/, id);
      assert.ok(words(a.label), id);
      assert.ok(icons[a.icon], `${id}: 없는 기호 ${a.icon}`);
      assert.ok(pack.groups[a.group], `${id}: 없는 묶음 ${a.group}`);
      assert.ok(a.host || a.win || a.mac || a.link, `${id}: 실행 방법이 없다`);
      for (const m of a.modes ?? []) assert.ok(pack.modes.some((x) => x.id === m), `${id}: 없는 모드 ${m}`);
    }
  }
});

test('앱마다 색이 있고, 색은 하는 일의 갈래와 맞는다', () => {
  const palettes = ['amber', 'coral', 'rose', 'violet', 'blue', 'cyan', 'green', 'silver'];
  for (const { pack } of packs) {
    assert.ok(palettes.includes(pack.palette), pack.id);
    const tone = (c: string) => { const a = find(full(pack, c))!; return a.tone ?? byId.get(full(pack, c).split('.')[0]!)!.groups[a.group]!.tone; };
    for (const g of Object.values(pack.groups)) assert.ok([0, 1, 2, 3].includes(g.tone), pack.id);
    for (const [name, a] of Object.entries(pack.actions)) {
      assert.notEqual(a.tone, pack.groups[a.group]!.tone, `${pack.id}.${name}: 묶음과 같은 색을 또 적었다`);
      // 되돌리기, 다시 실행, 저장은 어느 앱에서나 은색이다. 공통 배열의 저장만 그 배열의 주된 일이다.
      if (['undo', 'redo'].includes(a.icon) || (a.icon === 'save' && pack.id !== 'common')) assert.equal(tone(name), 0, `${pack.id}.${name}`);
    }
    // 처음 보이는 쪽에는 그 앱의 색이 있어야 하고, 한 가지 색으로만 채우지 않는다.
    for (const mode of pack.modes) {
      const cells = mode.pages[0]!.cells, used = new Set(real(cells).map(tone));
      // 앱의 그림이 가득한 홈은 그림이 색을 낸다.
      if (!cells.some(program)) assert.ok(used.has(1) && used.size >= 3, `${pack.id}/${mode.id}: ${[...used]}`);
    }
  }
});

test('단축키 표기가 바르고, 위험한 조합이 없다', () => {
  for (const { pack } of packs) for (const [name, a] of Object.entries(pack.actions)) {
    for (const [chord, os] of [[a.win, 'windows'], [a.mac, 'macos']] as const) {
      if (!chord) continue;
      assert.ok(parseChord(chord, os), `${pack.id}.${name}: ${chord}`);
      assert.ok(!isForbidden(chord, os), `${pack.id}.${name}: 금지한 조합 ${chord}`);
      // 명령 표시는 표시가 없으면 글자 칸에서 막힐 조합에만 뜻이 있다.
      if (os === 'macos' && a.command) assert.ok(isTyping(chord, os), `${pack.id}.${name}: 쓸모없는 명령 표시`);
    }
  }
});

test('배열은 12칸이고, 있는 동작만 가리키며, 그 모드에서 뜻이 있다', () => {
  for (const { pack } of packs) for (const mode of pack.modes) {
    assert.ok(mode.pages.length >= 1 && mode.pages.length <= 3);
    for (const page of mode.pages) {
      if (page.shape) assert.ok(['player', 'scenes', 'navigation', 'list', 'timeline', 'focus'].includes(page.shape), pack.id);
      if (page.shape === 'player') assert.equal(pack.id, 'spotify');
      if (page.shape === 'scenes') assert.equal(pack.id, 'obs');
      assert.equal(page.cells.length, 12, `${pack.id}/${mode.id}`);
      const used = page.cells.filter((c) => c !== null);
      assert.equal(new Set(used).size, used.length, `${pack.id}/${mode.id}: 같은 쪽에 같은 동작`);
      for (const c of real(used)) {
        const a = find(full(pack, c));
        assert.ok(a, `${pack.id}/${mode.id}: 없는 동작 ${c}`);
        assert.ok(!a.modes || a.modes.includes(mode.id), `${pack.id}/${mode.id}: ${c}는 이 모드의 동작이 아니다`);
      }
      if (page.lead !== null) assert.ok(page.cells[page.lead - 1], `${pack.id}/${mode.id}: 빈 칸을 강조했다`);
    }
  }
});

test('같은 동작은 모든 모드와 쪽에서 같은 자리에 있다. 되돌리기는 모든 앱에서 9번이다', () => {
  for (const { pack } of packs) {
    const home = new Map<string, number>();
    for (const mode of pack.modes) for (const page of mode.pages) page.cells.forEach((name, i) => {
      if (name === null) return;
      const cell = i + 1, c = agent(name) || choice(name) ? spare(name) ?? name : name;
      assert.equal(home.get(c) ?? cell, cell, `${pack.id}.${c}: ${home.get(c)}번과 ${cell}번`);
      home.set(c, cell);
      if (!program(c) && !choice(c) && find(full(pack, c))!.icon === 'undo') assert.equal(cell, 9, `${pack.id}.${c}`);
    });
  }
});

test('리뷰 P0-4: 연타하는 칸에 길게 누르기 없이 무거운 동작이 오지 않는다', () => {
  const heavy = new Set(['blender.render', 'blender.remesh', 'resolve.autoColor']);
  for (const id of heavy) assert.equal(find(id)!.gesture, 'hold', id);
  for (const { pack } of packs) {
    const rapid = new Set<number>([9]);
    for (const mode of pack.modes) for (const page of mode.pages) page.cells.forEach((c, i) => {
      if (real([c]).some((x) => find(full(pack, x))!.repeat)) rapid.add(i + 1);
    });
    for (const mode of pack.modes) for (const page of mode.pages) page.cells.forEach((c, i) => {
      if (c && heavy.has(full(pack, c))) assert.ok(!rapid.has(i + 1), `${pack.id}/${mode.id}: ${c}가 연타 칸에 있다`);
    });
  }
});

test('앱이 들어갈 자리는 기본 덱에만 있고 차례대로 이어진다', () => {
  for (const { pack } of packs) {
    const all = pack.modes.flatMap((m) => m.pages.flatMap((p) => p.cells.filter(program)));
    assert.deepEqual(all.map(c => c!.split('|')[0]), all.map((_, i) => `program:${i + 1}`), pack.id);
    assert.equal(all.length > 0, pack.id === 'common', pack.id);
  }
});

test('앱의 사용량 행은 등록한 팩과 에이전트만 한 번씩 참조한다', () => {
  const table = read('agents.json') as { agents: {id: string}[]; decks: Record<string, string[]> };
  const ids = new Set(table.agents.map(a => a.id));
  for (const [app, list] of Object.entries(table.decks)) {
    assert.ok(byId.has(app), app);
    assert.ok(Array.isArray(list) && list.length > 0 && list.length <= 3, app);
    assert.equal(new Set(list).size, list.length, app);
    for (const agent of list) assert.ok(ids.has(agent), app + '/' + agent);
  }
});

test('에이전트의 자리는 기본 덱의 첫 쪽에 한 번씩만 있고, 읽을 수 없을 때 올 동작이 있다', () => {
  const { agents, limits } = read('agents.json') as { agents: { id: string; name: string; from: string[] }[]; limits: { from: string; model: string | null }[] };
  assert.deepEqual(agents.map((a) => a.id), ['claude', 'codex', 'gemini']);
  for (const a of agents) assert.ok(/^[a-z]+$/.test(a.id) && a.name && a.from.length, a.id);
  assert.deepEqual(limits.map((l) => l.model !== null), limits.map((l) => l.model !== null).sort(), '모델 하나에만 걸리는 한도는 뒤에 온다');
  for (const { pack } of packs) {
    const all = pack.modes.flatMap((m, i) => m.pages.flatMap((p, j) => p.cells.filter(agent).map((c) => ({ c: c!, first: i === 0 && j === 0 }))));
    assert.deepEqual(all.map(({ c }) => c.split('|')[0]), pack.id === 'common' ? agents.map((a) => `agent:${a.id}`) : [], pack.id);
    for (const { c, first } of all) {
      assert.ok(first, c);
      const spare = c.split('|');
      assert.equal(spare.length, 2, c);
      assert.ok(find(full(pack, spare[1]!)), c);
    }
  }
});

test('기본 배열의 키는 그 앱이 있는 모든 컴퓨터에서 된다', () => {
  for (const { pack } of packs) for (const [os, chord] of [['windows', 'win'], ['macos', 'mac']] as const) {
    if (!pack.match[os].length && pack.id !== 'common') continue;
    for (const mode of pack.modes) for (const page of mode.pages) for (const c of real(page.cells)) {
      const a = find(full(pack, c))!;
      assert.ok(a.os === undefined ? a.host || a[chord] || a.link : a.os === os, `${pack.id}/${mode.id}: ${c}는 ${os}에서 되지 않는다`);
    }
  }
  for (const { pack } of packs) for (const [name, a] of Object.entries(pack.actions)) if (a.os) assert.ok(a.host, `${pack.id}.${name}: 단축키는 win과 mac으로 나눈다`);
});

test('길게 누르기의 짝은 앞의 동작이 되는 곳이면 어디서나 되고, 반복이나 무거운 동작과 섞이지 않는다', () => {
  for (const { pack } of packs) for (const [name, a] of Object.entries(pack.actions)) {
    if (a.pair === undefined) continue;
    const id = `${pack.id}.${name}`, b = find(full(pack, a.pair))!;
    assert.notEqual(pack.id, 'common', `${id}: 기본 덱의 키는 어느 앱에서나 같아야 해서 짝을 두지 않는다`);
    assert.ok(b && full(pack, a.pair) !== id, `${id}: 없는 짝 ${a.pair}`);
    assert.ok(!a.repeat && a.gesture !== 'hold' && b.gesture !== 'hold', `${id}: ${a.pair}`);
    for (const m of a.modes ?? pack.modes.map((x) => x.id)) assert.ok(!b.modes || b.modes.includes(m) || !a.modes, `${id}: ${a.pair}는 ${m}의 동작이 아니다`);
    for (const [os, chord] of [['windows', 'win'], ['macos', 'mac']] as const)
      if (pack.match[os].length && (a[chord] || a.link)) assert.ok(b[chord] || b.link || b.host, `${id}: ${a.pair}는 ${os}에서 되지 않는다`);
  }
});

test('연동 중에 펼치는 모드에는 앱의 상태와 무관한 동작만 있고, 옮겨 갈 상태는 연동이 알려 주는 이름이다', () => {
  for (const { pack } of packs) {
    const states = new Set(pack.modes.flatMap((m) => m.link ?? []));
    for (const m of pack.modes) if (m.open) {
      assert.equal(pack.support, 'linked', pack.id);
      for (const c of m.pages.flatMap((p) => real(p.cells))) assert.equal(find(full(pack, c))!.modes, undefined, `${pack.id}/${m.id}: ${c}`);
    }
    for (const [name, a] of Object.entries(pack.actions)) if (a.to !== undefined) assert.ok(states.has(a.to), `${pack.id}.${name}: ${a.to}`);
  }
});

test('떨어져서 조종하는 동작은 단축키 없이 연동으로만 하고, 그 모드에는 그런 동작만 있다', () => {
  const seen: string[] = [];
  for (const { pack } of packs) {
    for (const [name, a] of Object.entries(pack.actions)) {
      const id = `${pack.id}.${name}`;
      if (a.lit || a.list) assert.ok(live(a), id);
      if (!live(a)) continue;
      assert.equal(pack.support, 'linked', id);
      // 앞에 무엇이 있든 뜻이 같아야 한다.
      for (const k of ['win', 'mac', 'modes', 'pair', 'repeat', 'to', 'host', 'os']) assert.ok(!(k in a), `${id}: ${k}`);
      if (a.list) assert.ok(!a.lit && !a.gesture, id);
      if (a.lit) {
        assert.ok(words(a.lit.label) && a.lit.label.ko !== a.label.ko && a.lit.label.en !== a.label.en, id);
        assert.ok(a.lit.icon === undefined || (icons[a.lit.icon] && a.lit.icon !== a.icon), id);
        assert.ok(!(a.gesture && a.lit.gesture), `${id}: 꺼져 있을 때와 같은 것을 또 적었다`);
      }
    }
    const lists = Object.entries(pack.actions).filter(([, a]) => a.list).map(([name]) => name);
    assert.ok(lists.length <= 1, pack.id);
    pack.modes.forEach((m, i) => {
      const cells = m.pages.flatMap((p) => p.cells), acts = real(cells).map((c) => find(full(pack, c))!), places = cells.filter(choice) as string[];
      if (!acts.some(live)) { assert.equal(places.length, 0, `${pack.id}/${m.id}`); return; }
      assert.ok(acts.every(live) && !m.link && !m.open && i === 0, `${pack.id}/${m.id}`);
      assert.deepEqual(places.map((c) => c.split('|')[0]), places.map((_, n) => `${lists[0]}:${n + 1}`), `${pack.id}/${m.id}`);
      // 자리가 비었을 때 오는 동작은 제 쪽이 따로 있다. 장면이 많아도 잃는 키가 없다.
      for (const c of places) if (spare(c)) assert.ok(m.pages.some((p) => p.cells.includes(spare(c)!)), `${pack.id}/${m.id}: ${c}`);
      seen.push(`${pack.id}.${m.id}`);
    });
  }
  assert.deepEqual(seen, ['obs.live']);
});

test('끝내면 되돌릴 수 없는 녹화와 방송은 길게 눌러야 끝난다. 방송은 시작할 때도 그렇다', () => {
  for (const id of ['obs.record', 'obs.stream', 'obs.replay', 'obs.virtualCamera']) { const a = find(id)!; assert.equal(a.lit!.gesture ?? a.gesture, 'hold', id); }
  assert.equal(find('obs.stream')!.gesture, 'hold');
});

test('앱마다 다른 공통 조합은 공통 배열에 있는 동작만 고치고, 앱이 스스로 가진 같은 이름의 동작과 어긋나지 않는다', () => {
  const common = byId.get('common')!.actions;
  for (const { pack } of packs) {
    for (const [name, own] of Object.entries(pack.common ?? {})) {
      const id = `${pack.id}: common.${name}`, base = common[name]!;
      assert.ok(base && !base.host, id);
      if (own === null) continue;
      assert.ok(own.win || own.mac, id);
      for (const [chord, os, was] of [[own.win, 'windows', base.win], [own.mac, 'macos', base.mac]] as const) if (chord !== undefined) {
        assert.ok(parseChord(chord, os) && !isForbidden(chord, os), `${id}: ${chord}`);
        assert.notEqual(chord, was, `${id}: 공통 조합과 같은 것을 또 적었다`);
      }
    }
    if (pack.support === 'template') assert.ok(!pack.modes.length && !Object.keys(pack.actions).length && pack.common, `${pack.id}: 배열이 없는 팩은 조합만 알려 준다`);
    for (const c of pack.modes.flatMap((m) => m.pages.flatMap((p) => real(p.cells)))) if (c.startsWith('common.'))
      assert.notEqual(pack.common?.[c.slice(7)], null, `${pack.id}: 이 앱에 없는 ${c}를 칸에 두었다`);
    if (pack.id !== 'common') for (const [name, a] of Object.entries(pack.actions)) {
      const base = common[name], own = pack.common?.[name];
      if (!base || base.host || a.link) continue;
      for (const [os, chord] of [['windows', 'win'], ['macos', 'mac']] as const)
        if (pack.match[os].length && a[chord] && own !== null) assert.equal(own?.[chord] ?? base[chord], a[chord], `${pack.id}.${name}: 공통 동작과 조합이 다르다`);
    }
    if (pack.match.window) assert.ok(pack.support === 'template' && pack.match.window.length, pack.id);
  }
});

test('공통 조합이 다른 일을 하는 앱에는 그 조합을 보내지 않는다. 만든 곳의 단축키 표에서 확인한 것들이다', () => {
  // [팩, 동작, 운영체제, 보낼 조합]. null이면 그 앱에서는 잠긴다. 옆은 공통 조합을 그대로 보냈을 때 벌어지는 일이다.
  const rows: [string, string, 'win' | 'mac', string | null][] = [
    ['krita', 'find', 'win', null],               // 필터 다시 적용
    ['krita', 'pastePlain', 'win', null],         // 지금 레이어에 붙여넣기
    ['outlook', 'find', 'win', 'F3'],             // 메일 전달
    ['outlook', 'redo', 'win', null],             // 다른 폴더로 이동
    ['outlook', 'pastePlain', 'win', null],       // 메일을 다른 폴더로 옮기기
    ['olk', 'find', 'win', 'Ctrl+E'],             // 메일 전달
    ['olk', 'redo', 'win', null],                 // 폴더 창으로 이동
    ['outlookmac', 'redo', 'mac', 'Cmd+Y'],
    ['word', 'redo', 'mac', 'Cmd+Y'],
    ['word', 'pastePlain', 'mac', 'Shift+Cmd+V'],
    ['excel', 'redo', 'mac', 'Cmd+Y'],
    ['excel', 'pastePlain', 'mac', null],         // 공식 표에 없다
    ['powerpoint', 'redo', 'mac', 'Cmd+Y'],
    ['powerpoint', 'pastePlain', 'win', null],    // 서식 붙여넣기
    ['powerpoint', 'pastePlain', 'mac', null],    // 애니메이션 붙여넣기
    ['hwp', 'pastePlain', 'win', null],           // 표의 세로 합계
    ['hancell', 'pastePlain', 'win', null],       // 오려낸 셀 삽입
    ['terminal', 'save', 'mac', null],            // 화면의 글 내보내기
    ['terminal', 'new', 'mac', 'Cmd+T'],
    ['vscode', 'pastePlain', 'win', null],        // 마크다운 미리 보기
    ['files', 'pastePlain', 'mac', null],         // 소유자와 권한까지 그대로 붙여넣기
  ];
  const common = byId.get('common')!.actions;
  for (const [id, name, os, chord] of rows) {
    const own = byId.get(id)!.common?.[name];
    assert.equal(own === null ? null : own?.[os] ?? common[name]![os], chord, `${id}: common.${name} ${os}`);
  }
});

test('길게 누르기의 짝에는 원본의 구조를 없애는 동작이 없다', () => {
  const lossy = new Set(['affinity.toCurves', 'affinity.mergeDown', 'resolve.rippleCut', 'blender.remesh', 'blender.apply']);
  for (const id of lossy) assert.ok(find(id), id);
  for (const { pack } of packs) for (const [name, a] of Object.entries(pack.actions)) if (a.pair) assert.ok(!lossy.has(full(pack, a.pair)), `${pack.id}.${name}`);
});

test('한 모드 안에서 서로 다른 일이 같은 조합을 쓰지 않는다', () => {
  // 파이널 컷의 위아래 화살표는 타임라인에서는 컷, 브라우저에서는 항목을 옮긴다. 앞에 있는 창이 정한다.
  const same = new Set(['finalcut:prev,itemPrev', 'finalcut:next,itemNext']);
  for (const { pack } of packs) for (const mode of pack.modes) for (const chord of ['win', 'mac'] as const) {
    const seen = new Map<string, string>();
    for (const [name, a] of Object.entries(pack.actions)) {
      if (!a[chord] || (a.modes && !a.modes.includes(mode.id))) continue;
      const first = seen.get(a[chord]!);
      assert.ok(!first || same.has(`${pack.id}:${first},${name}`), `${pack.id}/${mode.id}: ${first}, ${name}이 모두 ${a[chord]}`);
      seen.set(a[chord]!, name);
    }
  }
});

test('한 앱은 한 팩에만 걸리고, 연동 상태는 한 모드에만 걸린다', () => {
  for (const os of ['windows', 'macos'] as const) {
    const seen = new Set<string>();
    for (const { pack } of packs) for (const m of pack.match[os]) {
      assert.ok(!seen.has(m), m); seen.add(m);
      if (os === 'windows') assert.equal(m, m.toLowerCase());
    }
  }
  for (const { pack } of packs) {
    const states = pack.modes.flatMap((m) => m.link ?? []);
    assert.equal(new Set(states).size, states.length, pack.id);
    if (pack.support === 'linked' && !Object.values(pack.actions).some(live)) assert.ok(pack.modes.every((m) => m.link?.length), pack.id);
    if (pack.blank) assert.ok(pack.support === 'linked' && pack.modes.every((m) => m.link?.length), `${pack.id}: 모드를 알려 주는 앱에만 쓴다`);
  }
});

test('이유 문구는 두 언어를 갖추고 짧은 문구가 한 줄에 들어간다', () => {
  const { codes } = read('reasons.json') as { codes: Record<string, { short: { ko: string; en: string }; long: { ko: string; en: string } | null }> };
  assert.ok(codes.unknown);
  for (const [code, r] of Object.entries(codes)) {
    assert.match(code, /^[a-z_]+$/);
    assert.ok(words(r.short) && (r.long === null || words(r.long)), code);
    assert.ok(r.short.ko.length <= 34 && r.short.en.length <= 56, `${code}: 길다`);
    const vars = (s: string) => [...new Set(s.match(/\{\w+\}/g) ?? [])].sort().join();
    assert.equal(vars(r.short.ko), vars(r.short.en), code);
  }
});

test('AI 앱 배열은 전용 창에서 사용하며 전송, 확인, 삭제, 터미널 붙여넣기를 기본 키로 두지 않는다', () => {
  const names = new Map([['orca', 'orca'], ['chatgpt', 'chatgpt'], ['claude', 'claude'], ['antigravity', 'antigravity'],
    ['gemini', 'gemini'], ['cursor', 'cursor'], ['lmstudio', 'lm studio']]);
  for (const [id, file] of names) {
    const p = byId.get(id)!;
    assert.deepEqual(p.match.windows, [file + '.exe']);
    assert.equal(p.match.window, undefined);
    assert.ok(p.modes.length);
    for (const a of Object.values(p.actions)) {
      assert.equal(a.scope ?? 'app', 'app');
      assert.ok(!a.host && !a.link && !a.repeat && !a.command);
      for (const key of [a.win, a.mac].filter(Boolean)) {
        // Gemini의 Mac 창 전환 키만 Option + Space를 쓴다. 텍스트 입력 보호는 그대로 둔다.
        if (id === 'gemini' && key === a.mac) assert.match(key!, /^Opt\+(Shift\+)?Space$/);
        else assert.doesNotMatch(key!, /(?:^|\+)(?:Enter|Delete|Backspace|Esc|Space)$/);
      }
    }
    if (['orca', 'antigravity', 'cursor'].includes(id)) {
      for (const m of p.modes) for (const page of m.pages) for (const action of page.cells)
        assert.ok(!action?.startsWith('common.paste'));
    }
  }
});

test('Store 실행 도우미는 전체 앱 ID로 한 팩에만 연결한다', () => {
  const used = new Set<string>();
  for (const { pack } of packs) for (const id of pack.match.store ?? []) {
    assert.match(id, /^[A-Za-z0-9.-]+_[a-z0-9]{13}![a-zA-Z0-9.-]+$/);
    assert.ok(pack.match.windows.length);
    assert.ok(!used.has(id.toLowerCase()), id);
    used.add(id.toLowerCase());
  }
});
