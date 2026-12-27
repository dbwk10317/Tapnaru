import { circle as c, rect as r } from './symbols/form.ts';
// 기기, 머리띠, 편집대의 24 격자. 첫 자리에는 굵기 2의 선, 둘째 자리에는 채울 윤곽을 둔다.
export type Glyph = readonly [stroke: string, fill?: string];
const ring = c(12, 12, 9.25);
const check = 'M4 12L9.25 17.25L20.5 6';
const frame = 'M3 8V5Q3 3 5 3H8M16 3H19Q21 3 21 5V8M21 16V19Q21 21 19 21H16M8 21H5Q3 21 3 19V16';
const screen = r(2, 3, 20, 14, 2.5);
const foot = 'M12 17V21M8 21H16';
const slots = (y: number) => [5.5, 8.75, 12, 15.25, 18.5].map(x => c(x, y, .95)).join('');
const slash = 'M3 3L21 21';
export const glyphs: Record<string, Glyph> = {
  home: ['M2 11L10.5 3.5Q12 2.2 13.5 3.5L22 11M5 9V19Q5 21 7 21H10V15H14V21H17Q19 21 19 19V9'],
  pin: ['M8 4V10L5 14Q4 16 6 16H18Q20 16 19 14L16 10V4M6 3H18M12 16V22'],
  link: ['M8 9L5 12C-1 18 6 25 12 19L15 16M9 8L12 5C18 -1 25 6 19 12L16 15M9 15L15 9'],
  plus: ['M4 12H20M12 4V20'],
  close: ['M5.5 5.5L18.5 18.5M18.5 5.5L5.5 18.5'],
  chevron: ['M9 6L15 12L9 18'],
  down: ['M6 9L12 15L18 9'],
  check: [check],
  checked: [r(3, 3, 18, 18, 4) + 'M7.5 12L10.5 15L16.5 9'],
  unchecked: [r(3, 3, 18, 18, 4)],
  more: ['', c(5, 12, 1.8) + c(12, 12, 1.8) + c(19, 12, 1.8)],
  back: ['M21 12H3M10 5L3 12L10 19'],
  forward: ['M3 12H21M14 5L21 12L14 19'],
  swap: ['M3 8H20L15.5 3.5M21 16H4L8.5 20.5'],
  expand: ['M14 3H21V10M21 3L13.5 10.5M10 21H3V14M3 21L10.5 13.5'],
  drag: ['M4 7H20M4 12H20M4 17H20'],
  hold: [c(12, 13.5, 8) + 'M9 2H15M12 2V5M12 10V14M18 7L20 5'],
  warning: ['M10.2 4.4Q12 1.2 13.8 4.4L21.2 18Q22.8 21 19.5 21H4.5Q1.2 21 2.8 18ZM12 9V13', c(12, 17, 1.15)],
  ring: [ring],
  run: ['', 'M6 5Q6 2.2 8 3.7L20 10.5Q22.6 12 20 13.5L8 20.3Q6 21.8 6 19Z'],
  eject: ['M3 20H21', 'M10.5 4Q12 2 13.5 4L21 14Q22 16 20 16H4Q2 16 3 14Z'],
  power: ['M12 2V11M6.75 5C-.25 10 3 21.5 12 21.5C21 21.5 24.25 10 17.25 5'],
  headphones: ['M3 15V11.5C3 .2 21 .2 21 11.5V15', r(2, 11, 6, 10, 2.5) + r(16, 11, 6, 10, 2.5)],
  speaker: [r(5, 2, 14, 20, 3) + c(12, 14.5, 3.4), c(12, 6.8, 1.3)],
  signal: ['', r(3, 15, 4, 6, 1.5) + r(10, 9, 4, 12, 1.5) + r(17, 3, 4, 18, 1.5)],
  scanCode: [frame, r(6, 6, 5, 5, 1) + r(13, 6, 5, 5, 1) + r(6, 13, 5, 5, 1) + 'M13 13H18V18H16V15H13Z' + c(13.5, 17.5, 1)],
  cameraOff: [slash + 'M8 4L9 3H15L17.5 6H20Q22 6 22 8V17M3 7Q2 7.5 2 9V17Q2 20 5 20H15M8 12Q8 16 12 16M12 8Q16 8 16 12'],
  desktop: [screen + foot],
  laptop: ['M4 16V6Q4 4 6 4H18Q20 4 20 6V16', 'M1 16H23Q23 20 19 20H5Q1 20 1 16Z'],
  monitorSwitch: [screen + foot + 'M7 8H16L14 6M17 13H8L10 14.5'],
  tablet: [r(4, 2, 16, 20, 3) + 'M10 19H14'],
  mouse: [r(5, 2, 14, 20, 7) + 'M12 6V10'],
  cable: ['M2 12H6M18 12H22M9 10H12M9 14H12', r(5, 7, 4, 10, 1.5) + r(15, 7, 4, 10, 1.5)],
  keyboard: [r(2, 5, 20, 14, 2.5) + 'M8 16H16', slots(8.5) + slots(12)],
  key: [r(3, 4, 18, 16, 3.5) + 'M8 15H16'],
  inspector: ['M2 5H22M2 12H22M2 19H22', c(7.5,5,3) + c(16.5,12,3) + c(7.5,19,3)],
  grid: [r(3, 3, 7, 7, 2) + r(14, 3, 7, 7, 2) + r(3, 14, 7, 7, 2) + r(14, 14, 7, 7, 2)],
  dashboard: [r(3, 3, 7, 10, 1.8) + r(14, 3, 7, 5, 1.8) + r(3, 17, 7, 4, 1.8) + r(14, 12, 7, 9, 1.8)],
};
