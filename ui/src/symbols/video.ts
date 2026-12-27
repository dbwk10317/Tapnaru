import { behind, glass, line, mirror, poly, rect, solid, type Family, type Model } from './form.ts';
import { arrow, clip, corner, playhead, ruler, triangle } from './parts.ts';

const play = triangle(8,50,50,64);
const next: Model = [solid(triangle(17,50,56,68) + rect(82,19,10,62,5))];
const forward: Model = [solid(triangle(8,50,47,62) + triangle(58,50,47,62))];
const mark: Model = [
  line('M36 14H25Q16 14 16 23V77Q16 86 25 86H36'),
  glass(clip(38,29,64,42)), line(arrow(83,50,0,26,13)),
];
const tag = poly([[31,11],[69,11],[69,44],[50,65],[31,44]], [9,9,7,5,7]);
const tagGap = poly([[27,7],[73,7],[73,45],[50,72],[27,45]], [13,13,10,9,10]);

export const video: Family = {
  'next-cut': next, 'prev-cut': mirror(next),
  'play-forward': forward, 'play-reverse': mirror(forward),
  'play-stop': [solid(play + rect(62,31,38,38,8))],
  'play-pause': [solid(play + rect(65,20,10,60,5) + rect(86,20,10,60,5))],
  'mark-in': mark, 'mark-out': mirror(mark),
  marker: [...behind(tagGap,...ruler(60,31)), solid(tag)],
  split: [glass(clip(0,36,40,46) + clip(60,36,40,46)), solid(playhead)],
  'ripple-cut': [
    solid(clip(31,5,38,30)), glass(clip(-2,47,42,40) + clip(60,47,42,40)),
    line(arrow(30,67,0,22,13) + arrow(70,67,180,22,13)),
  ],
  fullscreen: [line(corner)],
};
