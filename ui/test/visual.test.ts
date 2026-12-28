import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import names from '../../contract/packs.json' with {type: 'json'};
import registry from '../../contract/icons.json' with {type: 'json'};
import { models } from '../src/symbols/index.ts';
import { closestPalette } from '../src/palette.ts';
import { actions, layout, library, pack, packs, shortcut, supports } from '../src/sim/layout.ts';
import { initial } from '../src/sim/fixtures.ts';
import { obs, press, standing } from '../src/sim/live.ts';
import { words, why } from '../src/strings.ts';

const css = readFileSync(new URL('../src/tokens.css', import.meta.url), 'utf8');
function luminance(hex: string) {
  const [r, g, b] = hex.slice(1).match(/../g)!.map(pair => {
    const v = parseInt(pair, 16) / 255;
    return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4;
  });
  return r! * .2126 + g! * .7152 + b! * .0722;
}
function contrast(a: string, b: string) {
  const [lo, hi] = [luminance(a), luminance(b)].sort((x, y) => x - y);
  return Math.floor(100 * (hi! + .05) / (lo! + .05)) / 100;
}
const colors = (block: string) => Object.fromEntries([...block.matchAll(/--([a-z0-9-]+):\s*(#[a-f0-9]{6})/gi)].map(m => [m[1], m[2]]));
for (const theme of ['light', 'dark']) {
  test(theme + ' · 본문과 상태 글자, 앱 8색, 슬라이더, 마이크의 대비', () => {
    const block = css.split('html[data-theme=' + theme + ']{')[1]!.split('}')[0]!;
    const palette = colors(block);
    const pairs: [string, string, number][] = [['on-live', 'live', 4.5], ['track', 'ink', 3], ['track', 'ink-2', 3]];
    for (const bg of ['fill', 'base', 'panel']) {
      for (const fg of ['ink', 'ink-2', 'good', 'warn', 'bad', 'busy']) pairs.push([fg, bg, 4.5]);
      pairs.push(['ink-3', bg, 3]);
    }
    const ratios = pairs.map(([a, b, min]) => ({pair: a + '/' + b, value: contrast(palette[a], palette[b]), min}));
    assert.deepEqual(ratios.filter(r => r.value < r.min), []);
    const variants = css.split('[data-theme=' + theme + '][data-palette=').slice(1);
    assert.equal(variants.length, 8);
    for (const variant of variants) {
      const hue = colors(variant.split('}')[0]!);
      assert.ok(contrast(hue['on-hue'], hue.hue) >= 4.5, variant);
      for (const bg of ['fill', 'base', 'panel']) {
        assert.ok(contrast(hue['hue-ink'], palette[bg]) >= 4.5, variant.split(']')[0] + '/' + bg);
      }
    }
  });
}
test('그림 사전에 빠진 이름이나 잘못된 대체 기호가 없다', () => {
  const forms = Object.keys(registry.icons).map(k => models[k]);
  for (const shape of forms) {
    assert.ok(shape?.length);
    for (const [, path] of shape) assert.match(path.trim(), /^[Mm]/);
  }
  assert.equal(new Set(forms.map(x => JSON.stringify(x))).size, forms.length);
});
test('배치와 강조는 팩을 따르고 같은 명령을 다시 그리면 의미만 유지된다', () => {
  const s = initial(), source = pack(s.deck.app!.ref);
  for (const m of source.modes) for (const [page, sheet] of m.pages.entries()) {
    const ctx = { host: s.hosts[0]!, library: s.library, pinned: null, home: false, editing: false, scene: '', mode: m.id, page, layouts: {}, revision: 2 };
    const next = layout(ctx, 'followed'), again = layout({...ctx, revision: 3}, 'asked');
    assert.deepEqual(next.slots.map(k => k.actionId), sheet.cells);
    assert.deepEqual(next.slots.filter(k => k.emphasis).map(k => k.cell), sheet.lead ? [sheet.lead] : []);
    for (const [i, k] of next.slots.entries()) {
      assert.equal(k.meaning, again.slots[i]!.meaning);
      assert.notEqual(k.token, again.slots[i]!.token);
    }
  }
  assert.equal(s.audio.output.volume, 64);
});
test('앱 그림의 초록색, 무채색, 투명 여백에서 나온 팔레트', () => {
  assert.equal(closestPalette(new Uint8ClampedArray([32,211,80,255,213,27,99,0])), 'green');
  assert.equal(closestPalette(new Uint8ClampedArray([12,12,12,255,255,255,255,255])), 'silver');
  assert.equal(closestPalette(new Uint8ClampedArray([255,134,0,255])), 'amber');
});
test('홈을 펼치면 복귀할 앱 이름을 남기고 보관함 초대 키를 편집 목록에서 뺀다', () => {
  const s = initial();
  const ctx = { host: s.hosts[0]!, library: s.library, pinned: null, home: true, editing: false, scene: '', mode: '', page: 0, layouts: {}, revision: 2 };
  const full = layout(ctx, 'asked');
  assert.equal(full.slots.filter(k => k.actionId?.startsWith('open:')).length, 8);
  assert.ok(full.slots.every(k => k.actionId !== 'deck.add'));
  ctx.library = { ...s.library, apps: s.library.apps.filter(a => a.running) };
  const home = layout(ctx, 'asked');
  assert.equal(home.home?.back, s.library.apps.find(a => a.ref === s.library.foreground)?.name);
  assert.ok(home.slots.some(k => k.actionId === 'deck.add' && k.state === 'ready'));
  assert.ok(layout({...ctx, editing: true}, 'asked').slots.every(k => k.actionId !== 'deck.add'));
});
test('새 팩이나 창 클래스만 있는 앱도 체험판과 전수 검사에 포함된다', () => {
  const files = readdirSync(new URL('../../contract/packs/', import.meta.url)).filter(f => f.endsWith('.json'));
  assert.deepEqual(packs.map(p => p.id), names);
  assert.equal(pack('no-such-id').id, 'common');
  assert.deepEqual(packs.map(p => p.id + '.json').sort(), files.sort());
  for (const p of packs) {
    if (p.match.window?.length) assert.ok(supports(p, 'windows'));
    if (p.id !== 'common' && !p.match.macos.length) assert.ok(!supports(p, 'macos'));
  }
});
test('기본 덱과 편집대가 앱별 공통 단축키 및 컴퓨터별 지원 여부를 따른다', () => {
  const live = obs('obs-off', 'ko');
  for (const host of initial().hosts) {
    const mac = host.os === 'macos';
    for (const p of packs.filter(p => p.support === 'template' && supports(p, host.os))) {
      const lib = library(host.id, p.id);
      const target = lib.apps.find(a => a.ref === p.id)!;
      assert.equal(target.state, 'available');
      const ctx = { host, library: lib, pinned: null, home: false, editing: false, scene: '', mode: '', page: 0, layouts: {}, revision: 3, live };
      const view = layout(ctx, 'followed');
      assert.equal(view.home?.back, null);
      assert.equal(view.app?.ref, p.id);
      assert.equal(view.modeId, pack('common').modes.find(m => m.link?.includes('app'))?.id);
      const menu = actions(view, host, lib, live);
      for (const [id, a] of Object.entries(pack('common').actions)) {
        const change = p.common?.[id];
        const expected = change === null ? { kind: 'none' } : shortcut({ ...a, ...change }, mac, false);
        const choice = menu.find(x => x.id === id)!;
        assert.deepEqual(choice.legend, expected, p.id + '/' + id);
        if (a.os && a.os !== host.os) assert.equal(choice.state, 'unsupported');
        const key = view.slots.find(s => s.actionId === id);
        if (key) assert.deepEqual(key.legend, expected);
        if (change === null) {
          assert.equal(choice.state, 'unsupported');
          assert.equal(choice.reason?.code, 'not_in_app');
          if (key) {
            assert.equal(key.state, 'unsupported');
            assert.equal(key.reason?.code, 'not_in_app');
          }
        }
        if (!mac && change?.win?.endsWith('+Insert')) {
          assert.deepEqual(choice.legend, { kind: 'keys', keys: change.win.split('+') });
        }
      }
      target.state = 'active';
      const enabled = layout(ctx, 'asked');
      assert.equal(enabled.home, null);
      assert.ok(actions(enabled, host, lib, live).some(a => a.id === 'open:' + p.id));
    }
  }
});
test('문구와 알 수 없는 이유에 안전한 대체 표시가 있다', () => {
  for (const [id, t] of Object.entries(words)) assert.ok(t.ko && t.en, id);
  assert.equal(why({ code: '__proto__' }), why({ code: 'unknown' }));
});

test('방송 장면은 자기 사진을 유지하고, 가상 카메라와 웹캠·마이크는 다른 기호를 쓴다', () => {
  const live = obs('obs-many', 'ko'), actions = pack('obs').actions;
  const views = () => live.list.map(c => standing(live, 'obs.scene:' + c.ref, actions.scene!));
  const initial = views();
  const photos = new Set(initial.map(item => item.view).filter(Boolean));
  assert.equal(photos.size, 6);
  for (const uri of photos) {
    assert.ok(uri?.startsWith('data:image/svg+xml,'));
    assert.doesNotMatch(decodeURIComponent(uri), /(?:<image|<script|<foreignObject|href="(?!#))/i);
  }
  assert.equal(initial[5]!.view, null);
  assert.equal(initial.at(-1)!.view, null);
  press(live, 'obs.scene:s6');
  assert.equal(views()[5]!.lit, 'on');
  assert.deepEqual(views().map(s => s.view), initial.map(s => s.view));
  for (const [item, off, on] of [
    ['virtualCamera', 'virtual-camera', 'virtual-camera'], ['muteMic', 'mic', 'mic-off'],
    ['hideCamera', 'webcam', 'webcam-off'],
  ] as const) {
    const id = 'obs.' + item;
    assert.equal(standing(live, id, actions[item]!).icon, off);
    press(live, id);
    const current = standing(live, id, actions[item]!);
    assert.equal(current.icon, on);
    assert.equal(current.lit, 'on');
  }
});
