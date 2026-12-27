import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { curve } from '../src/glass/engine.ts';
import { LEAN, LOOK, SPOTS, type Theme } from '../src/glass/look.ts';
import { accent, color, luminance, TOP } from '../src/glass/ramps.ts';
import { RAMP } from '../src/glass/shader.ts';

const palettes = ['amber', 'coral', 'rose', 'violet', 'blue', 'cyan', 'green', 'silver'] as const;
const css = readFileSync(new URL('../src/tokens.css', import.meta.url), 'utf8');
const linear = (x: number) => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4;
const y = ([r, g, b]: number[]) => .2126 * r! + .7152 * g! + .0722 * b!;
const srgbY = (rgb: number[]) => y(rgb.map(linear));
const rgb = (hex: string) => hex.match(/[a-f0-9]{2}/gi)!.map(pair => parseInt(pair, 16) / 255);
function token(theme: Theme, name: string) {
  const rules = [...css.matchAll(new RegExp('html(?:\\.glass)?\\[data-theme=' + theme + '\\]\\s*\\{([^}]+)\\}', 'gi'))];
  const hex = rules.flatMap(r => [...r[1]!.matchAll(new RegExp('--' + name + ':\\s*(#[a-f0-9]{6})\\b', 'gi'))]).at(-1)?.[1];
  assert.ok(hex, theme + ' --' + name);
  return rgb(hex);
}

function contrast(text: number[], bg: number[], goal: number, label: string) {
  const a = srgbY(text) + .05, b = srgbY(bg) + .05;
  const ratio = Math.max(a / b, b / a);
  assert.ok(ratio >= goal, label + ' ' + ratio.toFixed(4) + ' < ' + goal);
}

// 셰이더의 RGBA16F 보간과 반 단계의 디더링, 마지막 8비트 반올림에서 불리한 쪽을 택한다.
function sample(row: Float32Array, light: number, bright: boolean) {
  const t = Math.max(0, Math.min(1, light / TOP)) * (RAMP - 1), i = Math.min(Math.floor(t), RAMP - 2);
  return [0, 1, 2].map(k => {
    const v = (n: number) => Math.f16round(row[n * 3 + k]!);
    const c = v(i) + (v(i + 1) - v(i)) * (t - i);
    return (bright ? Math.ceil(255 * c) : Math.floor(255 * c)) / 255;
  });
}

test('두 컴퓨터의 여덟 자리가 지도의 여백 안에 있다', () => {
  for (const key of palettes) {
    const [x, y] = SPOTS[key];
    assert.ok(Math.abs(x) + LEAN <= 60 && Math.abs(y) <= 45, key);
  }
});

test('우윳빛 위의 기호와 밝은 강조 키가 같은 안료를 쓴다', () => {
  for (const key of palettes) {
    const rule = new RegExp('\\[data-palette=' + key + '\\]\\s*\\{[^}]*--accent-ink:\\s*(#[a-f0-9]{6})', 'i');
    assert.equal(css.match(rule)?.[1]?.toLowerCase(), accent(key), key);
    assert.ok(Math.abs(srgbY(rgb(accent(key))) - .071) < .001);
  }
});

for (const theme of ['dark', 'light'] as const) {
  const { tone, glass, milk, charge, press, empty } = LOOK[theme];
  const dark = theme === 'dark';
  test(theme + ' · 색역과 상대 휘도, 엔진이 쓰는 256단계', () => {
    const rows = palettes.map(key => curve(key, theme));
    let last = -1;
    for (let i = 0; i < RAMP; i++) {
      const target = luminance(theme, i / (RAMP - 1) * TOP);
      assert.ok(target >= last && target <= 1);
      last = target;
      for (const [n, key] of palettes.entries()) {
        const c = color(key, target);
        assert.ok(c.every(v => v >= 0 && v <= 1), key + ' 색역 밖');
        assert.ok(Math.abs(y(c) - target) < 1e-10, key + ' 상대 휘도');
        const encoded = [...rows[n]!.subarray(i * 3, i * 3 + 3)];
        assert.ok(Math.abs(srgbY(encoded) - target) < 1e-7, key + ' 엔진 사다리');
      }
    }
  });

  test(theme + ' · 벽지와 맑은 유리의 양 끝, 누름과 길게 누르기', () => {
    const ink = token(theme, 'ink'), second = token(theme, 'ink-2'), line = token(theme, 'ink-3');
    const g = glass.key;
    // 테에서 20px 이상 떨어진 키 안쪽. 안개는 빛을 정면으로 받는 쪽을 쓴다.
    const low = Math.min(tone[0] * g.mul + g.add, .86 * g.cap);
    const high = g.cap + g.haze * Math.exp(-20 / g.depth);
    const push = press.glow + press.whole + charge.light;
    const ends = [tone[0], tone[1], low, high, low + push, high + push];
    for (const key of palettes) {
      const row = curve(key, theme);
      for (const end of ends) {
        const base = sample(row, end, dark);
        contrast(ink, base, 7, key + ' 기본');
        contrast(second, base, 4.5, key + ' 둘째 줄');
        contrast(line, base, 3, key + ' 기호');
      }
      const track = sample(row, (dark ? glass.slab.cap : 0) + empty, dark);
      contrast(ink, track, 7, key + ' 음량 숫자');
    }
  });

  test(theme + ' · 강조 키 위아래의 기호와 이름, 길게 누르는 끝까지', () => {
    const name = token(theme, 'milk-ink');
    for (const key of palettes) {
      const hue = rgb(accent(key));
      const fill = dark ? token(theme, 'milk-fill') : hue;
      const end = dark ? hue : token(theme, 'ink');
      for (const amount of milk) for (const down of [0, 1]) for (const poured of [0, 1]) {
        // 아래 유리를 완전한 검정 또는 흰색으로 두어 실제보다 불리하게 잡는다.
        const base = fill.map((v, i) => {
          const c = (v + (end[i]! - v) * charge.milk * poured) * (1 - down * 1.5 * press.milk);
          const mixed = c * amount + (dark ? 0 : 1 - amount);
          return (dark ? Math.floor(255 * mixed) : Math.ceil(255 * mixed)) / 255;
        });
        contrast(name, base, 7, key + ' 강조 이름');
        contrast(dark ? hue : name, base, 3, key + ' 강조 기호');
      }
    }
  });
}
