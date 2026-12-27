import { behind, circle, glass, line, mirror, rect, solid, type Family, type Model } from './form.ts';
import { arrow, magnifier, returnArrow, tabWindow, turn } from './parts.ts';

const back: Model = [
  glass(circle(52,50,37)),
  line(arrow(26,50,180,52)),
];

export const web: Family = {
  back, forward: mirror(back),
  reload: [line(turn(51,53,42))],
  'new-tab': [...tabWindow(), line('M50 47V79M34 63H66')],
  'close-tab': [...tabWindow(), line('M38 51L62 75M62 51L38 75')],
  'prev-tab': [...tabWindow('left'), line(arrow(32,63,180,36,13))],
  'next-tab': [...tabWindow('right'), line(arrow(68,63,0,36,13))],
  'reopen-tab': [...tabWindow(), line(returnArrow(35,53))],
  address: [
    ...behind(rect(52,8,18,84,8),glass(rect(-2,28,104,44,22)),solid(rect(10,46,35,8,4))),
    line('M61 20V80M50 12Q61 12 61 22Q61 12 72 12M50 88Q61 88 61 78Q61 88 72 88'),
  ],
  find: [
    ...magnifier,
    solid('M22 42Q24 25 42 22C46 21 47 26 43 27Q30 29 27 43C26 47 21 46 22 42Z'),
  ],
};
