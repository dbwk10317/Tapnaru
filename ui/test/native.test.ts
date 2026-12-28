import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { curve } from '../src/glass/engine.ts';
import { surface } from '../src/presentation.ts';
import { LOOK } from '../src/glass/look.ts';
import { TOP } from '../src/glass/ramps.ts';

// 앱이 켜지는 동안과 자판이 오르내릴 때는 네이티브가 칠한 바탕이 먼저 보인다. 벽지로 넘어갈 때 튀지 않아야 한다.
const read = (path: string) => readFileSync(new URL(path, import.meta.url), 'utf8');
const css = read('../src/tokens.css');
const block = (selector: string, from = css) => from.split(selector + '{')[1]!.split('}')[0]!;
const token = (where: string, name: string, from = css) => block(where, from).match(new RegExp('--' + name + ':\\s*(#[a-f0-9]{6})', 'i'))![1]!.toUpperCase();

for (const [theme, folder] of [['light', 'values'], ['dark', 'values-night']] as const) {
  test(theme + ' · 안드로이드가 먼저 칠하는 색은 은빛 벽지와 같은 색이다', () => {
    const xml = read(`../../android/app/src/main/res/${folder}/colors.xml`);
    const colour = (name: string) => xml.match(new RegExp(`name="${name}">(#[A-F0-9]{6})<`))![1]!;
    const ground = colour('ground').slice(1).match(/../g)!.map(v => parseInt(v, 16)), ramp = curve('silver', theme);
    // 셰이더가 조도 50%에 쓰는 실제 중간색을 비교한다.
    const [low, high, power] = LOOK[theme].tone;
    const middle = (low + (high - low) * .5 ** power) / TOP;
    const index = Math.round(middle * (ramp.length / 3 - 1));
    const gap = Math.max(...ground.map((v, k) => Math.abs(v - ramp[index * 3 + k]! * 255)));
    assert.ok(gap <= 4, `벽지와 ${gap.toFixed(1)}/255만큼 다르다`);
    assert.equal(colour('ink'), token(`html[data-theme=${theme}]`, 'ink'));
    assert.equal(colour('accent'), theme === 'dark' ? token('html[data-theme=dark]', 'milk-fill') : token('\n[data-palette=silver]', 'accent-ink'));
  });
}

test('두 컴퓨터와 태블릿의 첫 화면은 테마 목록에서 같은 바탕색을 읽는다', () => {
  const { skins } = JSON.parse(read('../../contract/presentation.json'));
  for (const id of Object.keys(skins)) for (const mode of ['light','dark']) {
    const expected = skins[id].paper[mode];
    assert.match(expected, /^#[0-9a-f]{6}$/i);
    const props = new Map<string, string>();
    const state = {dataset:{}, style:{ setProperty(key: string, value: string) { props.set(key, value); } }};
    surface(state as unknown as HTMLElement, id as Parameters<typeof surface>[1], mode === 'dark');
    assert.deepEqual(state.dataset, {theme:mode, skin:id});
    assert.equal(props.get('--paper-' + mode), expected);
    assert.ok(block('html[data-skin=' + id + '][data-theme=' + mode + ']', read('../src/themes.css')).includes('--sky-left:'));
    assert.match(block('html[data-skin][data-theme=' + mode + ']', read('../src/themes.css')), new RegExp('--base:var\\(--paper-' + mode + '\\)'));
  }
  assert.match(read('../../windows/Deck.App/Theme.cs'), /Presentation\.Paper/);
  assert.match(read('../../windows/Deck.App/View.cs'), /FromArgb\(theme\.Paper/);
  assert.match(read('../../macos/Sources/DeckHost/Center.swift'), /Presentation\.skins\[style\]\?\["paper"\]/);
  assert.match(read('../../macos/Sources/Deck/Window.swift'), /color\(theme\.paper/);
  assert.match(read('../../android/app/src/main/kotlin/deck/app/MainActivity.kt'), /Presentation\.paper/);
});
