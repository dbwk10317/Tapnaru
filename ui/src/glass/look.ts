import type { Palette } from '../../../contract/deck-ui.ts';

export type Theme = 'dark' | 'light';
export const KINDS = ['well', 'key', 'chip', 'slab', 'pill', 'sheet'] as const;
export type Kind = typeof KINDS[number];

/** 유리 한 종류의 수치. 길이는 CSS 픽셀, 밝기는 빛의 값(0 ~ TOP)이다. */
export interface Glass {
  /** 휘는 띠의 너비와 가장자리에서 밀리는 거리, 안쪽을 가운데로 당겨 보는 비율 */
  bevel: number; lens: number; zoom: number;
  /** 뒤를 흐리는 정도. 지도의 축소판 번호(0 = 그대로, 1 = 2px 안팎, 4 = 서리) */
  blur: number;
  /** 안쪽 빛 = 뒤의 빛 × mul + add, cap에서 부드럽게 막는다 */
  mul: number; add: number; cap: number;
  /** 테 안쪽에 도는 안개의 세기와 깊이 */
  haze: number; depth: number;
  /** 테의 굵기와 빛: 어디서나, 빛을 보는 쪽, 되비치는 쪽 */
  line: number; rim: [number, number, number];
  /** 바깥에 닿는 그늘의 세기와 번짐, 옅어지는 모양(1 = 길게 끌린다, 2 = 테 가까이에 모인다) */
  shade: number; spread: number; fall: number;
}
export interface Look {
  /** 지도의 0~1을 벽지의 빛으로: 가장 어두운 값, 가장 밝은 값, 굽음 */
  tone: [number, number, number];
  /** 누르면 닿은 자리에서 번지는 빛, 판 전체의 빛, 번지는 반지름, 우윳빛이 어두워지는 비율 */
  press: { glow: number; whole: number; radius: number; milk: number };
  /** 길게 누르는 동안 차오르는 빛과, 우윳빛 위에서 기호 색이 비치는 비율 */
  charge: { light: number; milk: number };
  /** 우윳빛의 진하기: 위, 아래 */
  milk: [number, number];
  /** 음량 막대에서 아직 차지 않은 쪽의 빛 */
  empty: number;
  glass: Record<Kind, Glass>;
}

/** 빛이 오는 쪽 */
export const SUN: [number, number] = [-.45, -.9];
/** 모서리의 굽음. 2는 원, 클수록 넓고 고르게 돈다. */
export const CORNER = 2.4;
/** 앱마다 지도에서 보는 자리(px). 지도의 여유는 가로 102, 세로 64다. */
export const SPOTS: Record<Palette, [number, number]> = {
  amber: [27, -18], coral: [-34, 16], rose: [19, 24], violet: [-16, -25],
  blue: [36, 10], cyan: [-9, 21], green: [-35, -10], silver: [0, 0],
};
/** 두 컴퓨터가 서로 다른 쪽의 빛을 본다(px). */
export const LEAN = 24;

// 테의 번쩍임과 두께는 밝은 방과 어두운 방에서 각각 다르게 보인다.
const dark: Glass = {
  bevel: 22, lens: 32, zoom: .06, blur: 1.15,
  mul: .85, add: .046, cap: .645, haze: .146, depth: 8.5,
  line: 1.26, rim: [.254, .41, .30], shade: .258, spread: 1.75, fall: 1,
};
const light: Glass = {
  bevel: 21, lens: 28, zoom: .05, blur: 1.3,
  mul: .75, add: .192, cap: 1.04, haze: .134, depth: 9,
  line: 1.23, rim: [.30, .46, .33], shade: .157, spread: 4.42, fall: 3.85,
};

export const LOOK: Record<Theme, Look> = {
  dark: {
    tone: [.165, .428, 1.04],
    press: { glow: .082, whole: .046, radius: 142, milk: .085 },
    charge: { light: .101, milk: .175 },
    milk: [.984, .912], empty: 0,
    glass: {
      key: { ...dark, bevel: 16, lens: 16, blur: 3.2, mul: .48, add: .245, cap: .564, haze: .057, depth: 5, line: 1.15, rim: [.141, .218, .16], shade: .18, spread: 3.5 },
      chip: { ...dark, bevel: 12, lens: 12, depth: 5 },
      slab: dark,
      well: { ...dark, bevel: 10, lens: 6, zoom: .02, mul: .86, add: .085, haze: .05, depth: 5, rim: [.12, .12, .28], shade: 0 },
      pill: { ...dark, bevel: 10, lens: 6, zoom: 0, haze: 0, rim: [0, 0, 0], shade: .18, spread: 5 },
      sheet: { ...dark, bevel: 30, lens: 34, zoom: .03, blur: 4.6, mul: .40, add: .11, haze: .08, depth: 12, shade: .30, spread: 10 },
    },
  },
  light: {
    tone: [.437, .78, .93],
    press: { glow: -.136, whole: -.078, radius: 142, milk: .125 },
    charge: { light: -.121, milk: .42 },
    milk: [.998, .953], empty: -.89,
    glass: {
      key: { ...light, bevel: 16, lens: 15, blur: 2.6, mul: .33, add: .687, haze: .082, line: 1.06, rim: [.17, .24, .16], shade: .136 },
      chip: { ...light, bevel: 12, lens: 10, depth: 5, shade: .145, spread: 2.7, fall: 2 },
      slab: { ...light, mul: .48, add: .32, shade: .14, spread: 2.5, fall: 2 },
      well: { ...light, bevel: 10, lens: 6, zoom: .02, mul: .70, add: .18, haze: 0, rim: [.06, .04, .30], shade: 0 },
      pill: { ...light, bevel: 10, lens: 6, zoom: 0, haze: 0, rim: [0, 0, 0], shade: .12, spread: 5, fall: 2 },
      sheet: { ...light, bevel: 30, lens: 30, zoom: .03, blur: 4.6, mul: .31, add: .65, haze: .06, depth: 12, shade: .12, spread: 10, fall: 1.8 },
    },
  },
};
