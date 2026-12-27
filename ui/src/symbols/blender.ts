import { behind, cross, edge, glass, line, poly, rect, sheen, shift, solid, type Family } from './form.ts';
import { arrow, ball, corner, cube, eye, iris, iso, slash, slashGap, turn } from './parts.ts';

const target = glass(rect(35,35,30,30,8));
const rise = iso(50,65,39);

export const blender: Family = {
  move: [
    target, line(arrow(50,3,-90,19,13) + arrow(50,97,90,19,13) + arrow(3,50,180,19,13) + arrow(97,50,0,19,13)),
  ],
  rotate: [glass(rect(34,39,30,30,8)), line(turn(51,53,43,-42,54))],
  scale: [
    glass(rect(3,49,48,48,12)), edge('M3 37V17Q3 3 17 3H43M63 97H83Q97 97 97 83V57'),
    line(arrow(88,12,-45,46)), sheen('M7 77V66Q7 57 16 57H36Z'),
  ],
  duplicate: shift([
    ...behind(iso(43,57,39).hex,...iso(67,34,32).body), solid(iso(43,57,31).splitFaces),
  ],2,-2),
  add: shift([
    ...iso(34,64,37).body, line(cross(80,20,19)),
  ],0,1),
  hide: [
    ...behind(slashGap,glass(eye),solid(iris)),
    line(slash),
  ],
  frame: [line(corner), ...iso(50,50,24).body],
  'frame-all': [line(corner), ...ball(34,39,12), ...ball(66,39,12), ...ball(50,65,12)],
  'edit-mode': [...cube.body, solid(cube.dots)],
  extrude: [
    ...behind(poly([[6,19],[94,19],[94,50],[50,76],[6,50]],3),glass(rise.hex), edge('M50 68V101')),
    solid('M41 29V47C41 59 59 59 59 47V29L86 44Q91 47 86 50L54 68Q50 70 46 68L14 50Q9 47 14 44Z'),
    line(arrow(50,7,-90,38)),
  ],
};
