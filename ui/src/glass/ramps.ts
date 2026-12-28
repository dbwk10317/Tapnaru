import type { Palette } from '../../../contract/deck-ui.ts';
import type { Theme } from './look.ts';

export type RGB = [number, number, number];
/** 빛의 값이 갈 수 있는 끝. 테와 반짝임은 1을 넘는다. */
export const TOP = 1.2;

// 그늘과 빛의 OKLCH 색상각, 어둠과 빛의 채도 기울기, 기호에 쓸 최대 채도 배율.
const pigments: Record<Palette, [number, number, number, number, number?]> = {
  amber: [48, 68, .195, .305],
  coral: [40, 33.5, .249, .377, 1.357],
  rose: [331, 352, .237, .331],
  violet: [281, 295, .289, .373],
  blue: [261, 239, .224, .320],
  cyan: [227, 210, .169, .385],
  green: [167, 165.4, .166, .367],
  silver: [231, 194, .128, .176, 1.168],
};
/** 상대 휘도 y인 색. 선형 RGB이고 어느 앱 색이든 휘도가 같다. */
export function color(palette: Palette, y: number): RGB {
  // 넓은 면에서는 채도를 낮춘다. 앱 색과 은빛을 섞어도 두 색의 상대 휘도는 같다.
  const [r, g, b] = pigment(palette, y, .32), [r0, g0, b0] = pigment('silver', y, .66);
  return [(r + r0) / 2, (g + g0) / 2, (b + b0) / 2];
}

function pigment(palette: Palette, y: number, saturation: number): RGB {
  if (y <= 0 || y >= 1) return y <= 0 ? [0, 0, 0] : [1, 1, 1];
  const [cold, warm, deep, pale] = pigments[palette];
  const lightness = Math.cbrt(y);
  const h = (cold + (warm - cold) * Math.min(1, Math.max(0, (lightness - .22) / .63))) * Math.PI / 180;
  const chroma = saturation * Math.min(deep * lightness, pale * (1 - lightness));
  const a = chroma * Math.cos(h), b = chroma * Math.sin(h);
  const l = .3963377774 * a + .2158037573 * b;
  const m = -.1055613458 * a - .0638541728 * b;
  const s = -.0894841775 * a - 1.291485548 * b;
  // 상대 휘도는 L의 3차식이므로 뉴턴법으로 같은 밝기에 맞춘다.
  let L = lightness;
  for (let i = 0; i < 3; i++) {
    const x = L + l, u = L + m, v = L + s;
    const p = -.04077454095832 * x * x, q = 1.112492184975 * u * u, r = -.07171764401668 * v * v;
    L -= (p * x + q * u + r * v - y) / (3 * (p + q + r));
  }
  const x = (L + l) ** 3, u = (L + m) ** 3, v = (L + s) ** 3;
  return [
    4.0767416621 * x - 3.3077115913 * u + .2309699292 * v,
    -1.2684380046 * x + 2.6097574011 * u - .3413193965 * v,
    -.0041960863 * x - .7034186147 * u + 1.707614701 * v,
  ];
}

/** 우윳빛 위의 기호와 밝은 화면의 강조 키. 색역 안에서만 채도를 더한다. */
export function accent(palette: Palette): string {
  const y = .071;
  let lo = 0, hi = pigments[palette][4] ?? 1.64;
  for (let i = 0; i < 12; i++) {
    const mid = .5 * (lo + hi);
    if (pigment(palette, y, mid).every(n => n >= 0 && n <= 1)) lo = mid;
    else hi = mid;
  }
  return '#' + pigment(palette, y, lo).map(v => {
    const channel = v <= .0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - .055;
    return Math.round(255 * channel).toString(16).padStart(2, '0');
  }).join('');
}

const curves: Record<Theme, [number, number][]> = {
  dark: [[0, .004], [.3, .014], [.56, .056], [.72, .089], [.86, .095], [.96, .195], [TOP, .60]],
  light: [[0, .378], [.17, .49], [.42, .65], [.70, .834], [1, .982], [TOP, 1]],
};
/** 빛의 값을 휘도로. 화면마다 하나뿐이라 앱 색이 바뀌어도 대비가 그대로다. */
export function luminance(theme: Theme, light: number): number {
  const stops = curves[theme];
  let i = 1;
  while (i < stops.length - 1 && light > stops[i]![0]) i++;
  const [a, ya] = stops[i - 1]!, [b, yb] = stops[i]!;
  return ya + (yb - ya) * Math.min(1, Math.max(0, (light - a) / (b - a)));
}
