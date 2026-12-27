import { behind, circle, edge, glass, line, mirror, rect, solid, shift, type Family, type Model } from './form.ts';
import { arrow, badge, folder, pageBack, paper, paperGap, paperText, selection } from './parts.ts';

const undo: Model = [line(arrow(10,34,180,51) + 'M61 34Q88 34 88 56T61 78H32')];

export const general: Family = {
  undo, redo: mirror(undo),
  save: shift([
    glass('M18 5H66Q71 5 75 9L91 25Q95 29 95 35V82Q95 95 82 95H18Q5 95 5 82V18Q5 5 18 5Z'),
    solid('M25 5H66V29Q66 35 60 35H31Q25 35 25 29Z' + rect(50,12,7,16,3)),
    solid('M21 95V59Q21 51 29 51H71Q79 51 79 59V95Z' + rect(32,63,36,6,3) + rect(32,76,25,6,3)),
  ],1,-3),
  'select-all': [
    line(selection), glass(rect(19,19,62,62,9)), solid(paperText(32,34,36,13)),
  ],
  emoji: [
    glass(circle(50,50,46)), solid(circle(34,40,7) + circle(66,40,7)),
    line('M28 60Q50 85 72 60'),
  ],
  'new-window': [
    ...behind(circle(71,70,29),glass(rect(-2,3,84,72,15)),edge('M-1 27H81'),
      solid(circle(11,15,4)+circle(23,15,4)+circle(35,15,4))), badge(71,70,'plus'),
  ],
  copy: [
    ...behind(paperGap,pageBack), glass(paper), solid(paperText(43,41,34,15)),
  ],
  paste: [
    glass('M25 10V13Q25 26 38 26H62Q75 26 75 13V10Q89 10 89 24V83Q89 97 75 97H25Q11 97 11 83V24Q11 10 25 10Z'),
    solid(rect(31,1,38,19,7)), line(arrow(50,65,90,31)),
    solid(rect(29,78,42,6,3)),
  ],
  cut: [
    solid('M50 36L73 11Q78 6 86 3Q90 2 89 8Q88 20 77 29L58 45L77 64L70 70L50 52L30 70L23 64L42 45L23 29Q12 20 11 8Q10 2 14 3Q22 6 27 11Z' + circle(50,44,4)),
    line(circle(20,75,14) + circle(80,75,14)),
  ],
  'window-last': shift([
    ...behind(rect(-4,23,86,77,18),glass(rect(25,1,74,62,12)),solid(rect(35,10,26,6,3))),
    glass(rect(1,29,75,66,13)), line(arrow(20,62,180,37)),
  ],3,1),
  sequence: [
    glass(rect(-1,21,16,58,8) + rect(85,21,16,58,8) + rect(22,10,56,80,14)),
    solid('M39 33Q39 28 44 31L68 47Q72.5 50 68 53L44 69Q39 72 39 67Z'),
  ],
  timer: shift([
    line('M39 2H61M50 2V8M82 14L89 21'),
    glass(circle(50,59,41)),
    solid('M50 59V29C66.57 29 80 42.43 80 59Z'),
    line('M25 59H29M50 80V84'),
  ],-3,1),
  windows: shift([
    ...behind(rect(20,28,86,70,19),glass(rect(0,6,66,52,12)),solid(rect(10,15,32,8,4))),
    glass(rect(26,34,74,58,13)),
    solid('M25 47Q25 33 39 33H87Q101 33 101 47V56H25Z' + circle(38,45,3) + circle(48,45,3)),
  ],-3,3),
  folder: shift([
    ...folder, solid(rect(56,67,28,8,4)),
  ],2,2),
  lock: [
    line('M27 40V28Q27 3 50 3T73 28V40'), edge('M24 41V48Q24 52 27 52Q30 52 30 48V41M70 41V48Q70 52 73 52Q76 52 76 48V41'),
    glass(rect(12,42,76,56,15)), solid('M46 71C37 66 41 55 50 55C59 55 63 66 54 71V80Q54 84 50 84Q46 84 46 80Z'),
  ],
  export: [
    ...behind(rect(41,-1,18,69,9),glass(rect(8,34,84,59,14))),
    line(arrow(50,6,-90,53)),
  ],
};
