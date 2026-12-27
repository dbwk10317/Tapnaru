import type { DeckApp, Palette } from '../../contract/deck-ui.ts';
import { validIcon } from './dom.ts';
import { dots } from './picture.ts';

const hues: [number, Palette][] = [[11, 'coral'], [37, 'amber'], [141, 'green'], [187, 'cyan'], [219, 'blue'], [265, 'violet'], [334, 'rose']];
/** 흰 바탕과 투명한 테를 빼고 채도와 넓이의 합이 가장 큰 갈래를 쓴다. */
export function closestPalette(rgba: Uint8ClampedArray): Palette {
  const weights = hues.map(() => 0);
  let coverage = 0;
  for (let i = 0; i < rgba.length; i += 4) {
    const r = rgba[i]!, g = rgba[i + 1]!, b = rgba[i + 2]!, a = rgba[i + 3]! / 255;
    coverage += a;
    const max = Math.max(r, g, b), delta = max - Math.min(r, g, b);
    if (!a || delta < 27) continue;
    const h = ((max === r ? (g - b) / delta : max === g ? 2 + (b - r) / delta : 4 + (r - g) / delta) * 60 + 360) % 360;
    let score = Infinity, bucket = 0;
    hues.forEach(([d], j) => {
      const arc = Math.abs(h - d), dist = Math.min(arc, 360 - arc);
      if (dist < score) { score = dist; bucket = j; }
    });
    weights[bucket]! += delta * a;
  }
  const peak = Math.max(...weights);
  return peak > coverage * 5 ? hues[weights.indexOf(peak)]![1] : 'silver';
}

const cache = new Map<string, Promise<Palette>>();
let current: string | null = null;
export function setPalette(app: DeckApp | null) {
  const target = document.documentElement.dataset;
  const apply = (p: Palette) => {
    if (target.palette === p) return;
    target.palette = p;
  };
  current = null;
  if (app?.palette) return apply(app.palette);
  if (!app || !validIcon(app.icon)) return apply('silver');
  const src = current = app.icon;
  if (!cache.has(src)) {
    const img = new Image();
    img.src = src;
    cache.set(src, img.decode().then(() => closestPalette(dots(img))).catch((): Palette => 'silver'));
  }
  void cache.get(src)!.then(p => { if (current === src) apply(p); });
}
