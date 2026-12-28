import { KINDS, type Kind } from './look.ts';

/** CSS가 정한 값. 화면 코드는 규칙만 쓰고 엔진은 계산된 값만 읽는다. */
export interface Values {
  on: number; press: number; charge: number; milk: number; level: number; live: number;
  hold: number; z: number; held: boolean;
  /** 모서리. 0보다 작으면 짧은 변에 대한 비율이다. */
  corner: number;
}
export interface Box { x: number; y: number; w: number; h: number; r: number; /** 확대·축소 배율 */ s: number }

export const kindOf = (el: HTMLElement) => KINDS.indexOf(el.dataset.glass as Kind);

export function number(text: string, fallback: number): number {
  const n = parseFloat(text);
  return Number.isFinite(n) ? n : fallback;
}
/** '90ms'와 '.5s'를 초로 */
export function seconds(text: string, fallback: number): number {
  const n = parseFloat(text);
  return Number.isFinite(n) ? /ms\s*$/.test(text) ? n / 1000 : n : fallback;
}
const share = (n: number) => Math.min(1, Math.max(0, n));

export function values(css: CSSStyleDeclaration, el: HTMLElement): Values {
  const of = (name: string) => number(css.getPropertyValue(name), 0), corner = css.borderTopLeftRadius;
  return {
    on: css.visibility === 'hidden' ? 0 : share(number(css.getPropertyValue('--on'), 1)), press: share(of('--press')), charge: share(of('--charge')), milk: share(of('--milk')),
    level: share(of('--level')), live: share(of('--live')), hold: seconds(css.getPropertyValue('--hold-ms'), .5),
    z: number(css.zIndex, 0), held: el.hasAttribute('data-held'), corner: number(corner, 0) * (corner.includes('%') ? -.01 : 1),
  };
}

/** 화면에서 차지한 자리. 접혀 있으면 null. 모서리는 확대·축소까지 따라간다. */
export function box(el: HTMLElement, corner: number): Box | null {
  const b = el.getBoundingClientRect(), short = Math.min(b.width, b.height);
  if (short < 1) return null;
  const grown = el.offsetWidth ? b.width / el.offsetWidth : 1, s = Math.abs(grown - 1) < .01 ? 1 : grown;
  return { x: b.left, y: b.top, w: b.width, h: b.height, r: Math.min(short / 2, Math.max(1, corner < 0 ? -corner * short : corner * s)), s };
}

/** 넘친 내용을 스스로 자르는 가장 가까운 조상 */
export function clipper(el: HTMLElement): HTMLElement | null {
  for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
    const { overflowX, overflowY } = getComputedStyle(p);
    if (overflowX !== 'visible' || overflowY !== 'visible') return p;
  }
  return null;
}

const quiet = new Set(['aria-label', 'aria-valuenow', 'aria-valuetext', 'title', 'd', 'points']);
export interface Change { all: boolean; under: Set<Element> }

/**
 * 유리의 모습을 바꿀 수 있는 일을 모은다. 글자와 그림(SVG)의 변화, 읽어 주는 이름은 거른다.
 * 어느 요소 아래를 다시 읽을지만 알리고 계산은 다음 프레임에 한 번 한다.
 */
export function watch(root: Element, changed: (c: Change) => void): () => void {
  const seen = new MutationObserver(records => {
    const c: Change = { all: false, under: new Set() };
    for (const r of records) {
      const target = r.target as Element;
      if (target instanceof SVGElement || target.closest('.drawer,.drawer-edge')) continue;
      if (r.type === 'childList') {
        if (![...r.addedNodes, ...r.removedNodes].some(n => n instanceof HTMLElement)) continue;
      } else if (quiet.has(r.attributeName!)) continue;
      // 머리띠에서는 안내가 뜨면 그 옆의 모드가 가려진다. 바뀐 요소의 형제까지 본다.
      if (target === root) c.all = true; else c.under.add(target.closest('.top') ?? target);
    }
    if (c.all || c.under.size) changed(c);
  });
  seen.observe(root, { subtree: true, childList: true, attributes: true });
  return () => seen.disconnect();
}

/** CSS가 받는 어떤 표기든 화면의 0~1 색으로 읽는다. */
export function colours() {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 1;
  const c = canvas.getContext('2d', { willReadFrequently: true })!;
  return (text: string): number[] => {
    c.clearRect(0, 0, 1, 1);
    c.fillStyle = '#888';
    c.fillStyle = text.trim();
    c.fillRect(0, 0, 1, 1);
    return [...c.getImageData(0, 0, 1, 1).data.slice(0, 3)].map(n => n / 255);
  };
}
