/**
 * 문서의 배열표와 조합표는 contract/packs에서 뽑는다. 손으로 고친 표나 잊고 고치지 않은 표가 남지 않는다.
 * 팩을 고친 뒤에는 DECKS=write node --test tests/decks.test.ts 로 다시 쓴다.
 *
 * spec/Decks.md  <!-- 이름 --> 와 <!-- /이름 --> 사이만 쓴다. 나머지는 사람이 쓴 글이다.
 * spec/Keys.md   통째로 쓴다.
 */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { legendOf, type Pack, type PackAction } from '../contract/pack.ts';

const root = new URL('../', import.meta.url);
const text = (p: string) => readFileSync(new URL(p, root), 'utf8').replaceAll('\r\n', '\n');
const packs = new Map(readdirSync(new URL('contract/packs/', root)).map((f) => { const p = JSON.parse(text(`contract/packs/${f}`)) as Pack; return [p.id, p]; }));
const agents = new Map((JSON.parse(text('contract/agents.json')).agents as { id: string; name: string }[]).map((a) => [a.id, a.name]));
const writing = process.env.DECKS === 'write';

/** 문서에 나오는 차례. 배열이 있는 것을 앞에, 공통 조합만 아는 것을 뒤에 둔다. */
const ORDER = JSON.parse(text('contract/packs.json')) as string[];

const find = (pack: Pack, name: string): PackAction => { const [p, a] = name.includes('.') ? name.split('.') : [pack.id, name]; return packs.get(p!)!.actions[a!]!; };
const chord = (c: string | null | undefined, os: 'windows' | 'macos') => (c ? `\`${legendOf(c, os).join(os === 'macos' ? '' : '+').replace('`', '백쿼트')}\`` : '–');
const table = (head: string[], rows: string[][]) => [`| ${head.join(' | ')} |`, `|${head.map(() => '---').join('|')}|`, ...rows.map((r) => `| ${r.join(' | ')} |`)].join('\n');

/** 사용자가 앱에서 만든 것이 들어갈 자리. 'scene:1|studio' */
const choice = (name: string) => /^([a-zA-Z0-9]+):(\d+)(?:\|(.+))?$/.exec(name);
const live = (a: PackAction) => a.scope === 'host' && a.link === true;

/** 칸 하나. ◇는 길게 눌렀을 때의 짝, ↻는 누르고 있으면 되풀이, (길게)는 길게 눌러야만 실행한다. →는 켜져 있을 때의 이름이다. */
function cell(pack: Pack, name: string | null, n: number, lead: boolean): string {
  const said = () => {
    if (name === null) return '–';
    if (name.startsWith('program:')) {
      const [index, fallback] = name.slice(8).split('|');
      return '앱 ' + index + (fallback ? ' (기본 ' + find(pack, fallback).label.ko + ')' : '');
    }
    if (name.startsWith('agent:')) { const [id, other] = name.slice(6).split('|'); return `${agents.get(id!)} 사용량 (없으면 ${find(pack, other!).label.ko})`; }
    const made = choice(name);
    if (made) return `${find(pack, made[1]!).label.ko} ${made[2]}${made[3] ? ` (없으면 ${find(pack, made[3]).label.ko})` : ''}`;
    const a = find(pack, name), long = (g: string | undefined) => (g === 'hold' ? ' (길게)' : '');
    return `${a.label.ko}${long(a.gesture)}${a.repeat ? ' ↻' : ''}${a.lit ? ` → ${a.lit.label.ko}${long(a.lit.gesture ?? a.gesture)}` : ''}`;
  };
  const pair = name && !name.includes(':') && find(pack, name).pair;
  return `${lead ? '**' : ''}${n} ${said()}${lead ? '**' : ''}${pair ? ` ◇ ${find(pack, pair).label.ko}` : ''}`;
}

const layout = (pack: Pack) => pack.modes.map((m) => m.pages.map((p, i) => {
  const cells = p.cells.map((c, n) => cell(pack, c, n + 1, p.lead === n + 1));
  const name = m.pages.length > 1 ? `**${m.label.ko}** ${i + 1}쪽` : `**${m.label.ko}**`;
  return table([name, '', '', ''], [0, 4, 8].map((n) => cells.slice(n, n + 4)));
}).join('\n\n')).join('\n\n');

const ways = { linked: '연동. 끊기면 단축키', keys: '단축키', template: '–' };
const summary = () => table(['앱', '모드 · 쪽', '동작', '실행', '대조한 기준'], ORDER.map((id) => packs.get(id)!).filter((p) => p.modes.length).map((p) => [
  p.name.ko, `${p.modes.length} · ${p.modes.reduce((n, m) => n + m.pages.length, 0)}`, `${Object.keys(p.actions).length}`, p.id === 'common' ? '컴퓨터가 직접, 단축키' : Object.values(p.actions).some(live) ? '진행은 연동, 구성은 단축키' : ways[p.support],
  [...new Set([p.checked.windows, p.checked.macos].filter((c) => c !== null))].join(' / '),
]));

/** 뜻은 같은데 그 앱에서만 다른 조합, 그 앱에 없는 동작 */
const exceptions = () => table(['앱', '다르게 보내는 조합', '보내지 않는 동작'], ORDER.map((id) => packs.get(id)!).filter((p) => p.common).map((p) => {
  const own = Object.entries(p.common!), name = (k: string) => packs.get('common')!.actions[k]!.label.ko;
  const both = p.match.windows.length + (p.match.window?.length ?? 0) > 0 && p.match.macos.length > 0;
  const said = (c: { win?: string; mac?: string }) => [...new Set([c.win && `${chord(c.win, 'windows')}${both && !c.mac ? ' (Windows)' : ''}`, c.mac && `${chord(c.mac, 'macos')}${both && !c.win ? ' (macOS)' : ''}`])].filter(Boolean).join(' · ');
  return [p.name.ko + (p.id === 'outlookmac' ? ' (macOS)' : ''), own.filter(([, c]) => c).map(([k, c]) => `${name(k)} ${said(c!)}`).join(', ') || '–', own.filter(([, c]) => !c).map(([k]) => name(k)).join(', ') || '–'];
}));

// 앱별 표를 한 구역으로 생성하면 새 팩이나 삭제한 팩의 제목도 함께 바뀐다.
const layouts = () => ORDER.map(id => packs.get(id)!).filter(p => p.modes.length)
  .map(p => {
    const windows = p.id === 'common' || p.match.windows.length || p.match.window?.length;
    return '## ' + p.name.ko + (windows ? '' : ' · macOS 보관본') + '\n\n' + layout(p);
  }).join('\n\n');

const parts = new Map([['앱', summary], ['배열', layouts], ['공통 조합', exceptions]]);

/** 앱마다 모든 동작과 보내는 키 */
function keys(): string {
  const out = ['# ' + JSON.parse(text('contract/product.json')).name + ' · 동작과 단축키', '', '[덱의 배열과 근거](Decks.md) · `contract/packs`에서 뽑은 표다. 손으로 고치지 않는다.', '',
    '키가 `–`인 칸은 그 운영체제에서 단축키로는 되지 않는다. **연동**은 앱 안의 애드온이 직접 실행할 수 있는 동작이고, **목록**은 기본 배열에는 없지만 편집에서 골라 넣을 수 있는 동작이다. 설정의 "단축키 표시"를 켜면 같은 조합이 키에 보인다.'];
  for (const p of ORDER.map((id) => packs.get(id)!).filter((x) => Object.keys(x.actions).length)) {
    const used = new Set(p.modes.flatMap((m) => m.pages.flatMap((q) => q.cells)).filter((c) => c !== null && !c.startsWith('program:')).flatMap((c) => (c!.includes(':') ? [choice(c!)?.[1], c!.split('|')[1]] : [c!])).filter((c) => c !== undefined));
    const pairs = new Set([...used].map((c) => find(p, c).pair).filter(Boolean));
    out.push('', `## ${p.name.ko}`, '');
    const now = [p.checked.windows && `Windows ${p.checked.windows.replace(/^Windows (?=\d)/, '')}`, p.checked.macos && `macOS ${p.checked.macos.replace(/^macOS (?=\d)/, '')}`].filter(Boolean).join(', ');
    out.push(`대조한 기준: ${now}`, '', table(['동작', 'Windows', 'macOS', ''], Object.entries(p.actions).map(([id, a]) => {
      const notes = [a.host && '컴퓨터가 직접', a.link && (live(a) ? '연동으로만, 다른 앱을 쓰는 동안에도' : '연동'), a.gesture === 'hold' && '길게 눌러야 실행', a.lit && `켜져 있으면: ${a.lit.label.ko}${a.lit.gesture ? ' (길게)' : ''}`, a.list && '만든 것마다 하나씩', a.repeat && '되풀이', a.pair && `길게: ${find(p, a.pair).label.ko}`, a.os && (a.os === 'windows' ? 'Windows만' : 'macOS만'),
        !used.has(id) && !used.has(`${p.id}.${id}`) && (pairs.has(id) ? '짝으로만' : '목록')].filter(Boolean);
      return [a.label.ko, chord(a.win, 'windows'), chord(a.mac, 'macos'), notes.join(' · ')];
    })));
  }
  return `${out.join('\n')}\n`;
}

test('문서의 배열표와 조합표가 팩과 같다', () => {
  assert.deepEqual([...packs.keys()].sort(), [...ORDER].sort(), '문서에 나오는 차례에 빠진 팩이 있다');
  let doc = text('spec/Decks.md');
  for (const [name, make] of parts) {
    const [open, shut] = [`<!-- ${name} -->`, `<!-- /${name} -->`], a = doc.indexOf(open), b = doc.indexOf(shut);
    assert.ok(a >= 0 && b > a && doc.indexOf(open, a + 1) < 0, `spec/Decks.md에 '${open} … ${shut}'가 한 번 있어야 한다`);
    const now = `${open}\n\n${make()}\n\n${shut}`;
    if (writing) doc = doc.slice(0, a) + now + doc.slice(b + shut.length);
    else assert.equal(doc.slice(a, b + shut.length), now, `spec/Decks.md의 '${name}'이 팩과 다르다. DECKS=write로 다시 쓴다`);
  }
  for (const [, name] of doc.matchAll(/<!-- (?!\/)(.+?) -->/g)) assert.ok(parts.has(name!), `spec/Decks.md: 모르는 자리 ${name}`);
  if (writing) { writeFileSync(new URL('spec/Decks.md', root), doc); writeFileSync(new URL('spec/Keys.md', root), keys()); }
  else assert.equal(text('spec/Keys.md'), keys(), 'spec/Keys.md가 팩과 다르다. DECKS=write로 다시 쓴다');
});
