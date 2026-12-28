import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { curve } from '../src/glass/engine.ts';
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

test('Windows 창이 먼저 칠하는 색은 화면의 바탕과 같다', () => {
  const [dark, light] = [...read('../../windows/Deck.App/View.cs').match(/Color Paper =>.*/)![0].matchAll(/FromArgb\(0x(..), 0x(..), 0x(..)\)/g)].map(m => '#' + m[1] + m[2] + m[3]);
  const host = read('../src/host.css');
  assert.equal(dark, token('html[data-theme=dark][data-palette=silver]', 'base', host));
  assert.equal(light, token('html[data-theme=light][data-palette=silver]', 'base', host));
});

test('맥 창이 먼저 칠하는 색도 화면의 바탕과 같다', () => {
  const colours = [...read('../../macos/Sources/Deck/Window.swift').match(/let paper = .*/)![0].matchAll(/color\((?:0x)?(\w+), (?:0x)?(\w+), (?:0x)?(\w+)\)/g)].map(m => '#' + [m[1], m[2], m[3]].map(v => v!.padStart(2, '0')).join(''));
  const host = read('../src/host.css');
  assert.deepEqual(colours, ['#000000', '#FFFFFF', token('html[data-theme=dark][data-palette=silver]', 'base', host), token('html[data-theme=light][data-palette=silver]', 'base', host)]);
});
