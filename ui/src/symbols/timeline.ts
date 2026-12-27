import { behind, circle, cross, edge, glass, line, mirror, rect, shift, solid, type Family, type Model } from './form.ts';
import { arc, arrow, clip, film, panel, pointer, power, ruler, triangle, turn } from './parts.ts';

const next: Model = [film,solid(triangle(36,50,44,46))];
const ripple: Model = [
  glass(clip(3,33,25,39)), line('M38 10V90'),
  glass(clip(48,33,49,39)), line(arrow(58,52,180,28,13)),
  edge('M10 47L21 58M21 47L10 58'),
];
const push: Model = shift([glass(clip(1,15,48,36)), line(arrow(95,33,0,34)),...ruler(62,24)],-3,1);
const side = clip(2,52,23,34) + clip(75,52,23,34);
const play = solid(triangle(36,50,37,42));
const socket = (x:number,y:number) => circle(x,y,11);
const dial = socket(31,20) + socket(69,50) + socket(31,80);

export const timeline: Family = {
  loop: [
    line('M9 43V38Q9 24 24 24H87M91 57V62Q91 76 76 76H13' +
      arrow(87,24,0,0) + arrow(13,76,180,0)),
  ],
  fit: [
    glass(rect(3,13,12,74,6) + rect(85,13,12,74,6)),
    line(arrow(25,50,180,25)+arrow(75,50,0,25)),
  ],
  select: shift([solid(pointer)],6,-1),
  trim: [
    line('M25 14H40V86H25M75 14H60V86H75'),
    line(arrow(6,50,180,20,13)+arrow(94,50,0,20,13)),
  ],
  blade: [
    solid('M5 57L57 5Q60 2 63 5L72 14C63 23 77 37 86 28L95 37Q98 40 95 43L43 95Q40 98 37 95L28 86C37 77 23 63 14 72L5 63Q2 60 5 57ZM29 65L39 55Q35 38 55 39L65 29L71 35L61 45Q65 62 45 61L35 71Z'),
  ],
  snap: shift([
    glass(rect(12,12,22,18,5) + rect(66,12,22,18,5)),
    solid('M12 36H34V52C34 73 66 73 66 52V36H88V52C88 103 12 103 12 52Z'),
  ],0,-9),
  insert: shift([
    glass(side), solid(clip(30,9,40,25)), line(arrow(50,80,90,36)),
  ],0,4),
  overwrite: [
    ...behind(rect(21,33,58,50,13),glass(clip(1,43,98,37))),
    solid(clip(26,38,48,32)),line(arrow(50,29,90,28,13)),
  ],
  append: shift([glass(clip(2,28,43,44)), line('M56 14V86'+cross(81,50,15))],-2,0),
  connect: shift([
    glass(clip(1,59,98,28)),line('M50 39V54'),solid(clip(24,13,52,28)),
  ],0,5),
  'clip-toggle': [
    glass(clip(3,22,94,56)),edge('M50 23V37M50 67V77'),
    line(power(50,51,17)),
  ],
  transition: [
    glass(clip(3,17,94,66)),
    line('M14 28H24L76 72H86M14 72H24L76 28H86'),
  ],
  inspector: shift([
    ...behind(circle(31,20,16)+circle(69,50,16)+circle(31,80,16),
      glass(rect(4,14,92,12,6)+rect(4,44,92,12,6)+rect(4,74,92,12,6))),
    solid(dial),
  ],2,0),
  'frame-forward': next, 'frame-back': mirror(next),
  'ripple-start': ripple, 'ripple-end': mirror(ripple),
  'nudge-right': push, 'nudge-left': mirror(push),
  'play-around': shift([
    line('M50 9V15M50 68V89M19 81V89H81V81'),
    solid(triangle(31,42,55,49)),
  ],0,-6),
  'source-timeline': shift([
    glass(rect(3,13,59,42,9) + clip(3,65,23,23)+clip(32,65,29,23)),
    line(arrow(84,19,-90,31,13) + arrow(84,81,90,31,13)),
  ],-5,0),
  scene: shift([
    glass(panel),edge('M63 13V87M63 50H94'),solid(rect(15,24,38,52,6)+rect(23,34,22,32,4)),
  ],4,0),
  replay: [line(turn(51,53,42)),play],
  'replay-save': shift([
    line(turn(50,39,28,-38,64)),
    glass(clip(7,76,86,18)),solid(rect(16,82,22,6,3)),
  ],2,1),
  broadcast: [
    line(arc(50,50,45,-41,82)+arc(50,50,45,139,82)+arc(50,50,28,-42,84)+arc(50,50,28,138,84)),
    solid(circle(50,50,12)),
  ],
};
