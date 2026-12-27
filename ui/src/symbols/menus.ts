import { behind, circle, edge, glass, line, mirror, poly, rect, sheen, shift, solid, type Family, type Model } from './form.ts';
import { arc, arrow, ball, brushHandle, brushTip, clipboard, cube, diamond, iso, littlePen, pieDots, triangle, turn } from './parts.ts';

const reset = mirror([line(turn(51,52,42,-37,61))]);
const bone = (x: number,y: number) => poly([[x-13,y-17],[x,y-36],[x+13,y-17],[x,y+30]],6);
const keyStep: Model = [glass(diamond(27,50,29)),solid(diamond(27,50,17) + triangle(62,50,39,52))];
const corners = circle(15,15,7)+circle(85,15,7)+circle(15,85,7)+circle(85,85,7);
const dots = solid(pieDots(7));
const mask = 'M46 21C31 24 21 34 21 50S31 76 46 79Z';

export const menus: Family = {
  usage: [
    glass(circle(50,50,43)),
    line(arc(50,50,32,141,129)),
    line('M66 26L69 22M76 41L81 39M78 58L83 60'),
    solid(circle(50,54,8)+rect(33,71,34,7,3.5)),
    line('M50 54L59 38'),
  ],
  'view-pie': [dots, ...iso(50,50,27).body],
  'mode-pie': [dots,solid(littlePen + 'M52 33L56 29L71 44L67 48Z')],
  'shading-pie': shift([
    glass(circle(50,50,44)),edge('M50 6V94M6 50H94M27 50Q27 22 50 6M6 50Q15 28 50 28'),
    solid('M55 7Q89 12 93 45H55Z' + 'M10 55H45V62H12ZM17 68H45V75H22ZM28 81H45V90Z'),
    sheen('M56 55H89Q84 84 56 89Z'),
    solid(circle(68,68,7)),
  ],-4,3),
  'persp-ortho': shift([
    glass(poly([[21,17],[42,12],[42,88],[3,82]],6) + rect(58,12,36,76,8)),
    edge('M17 35L41 33M11 63L41 67M32 17L23 84M76 13V87M59 35H93M59 65H93'),
    line('M50 6V94M14 49H36M65 49H87'),
  ],-3,-1),
  join: [
    glass(poly([[1,35],[28,19],[50,32],[72,19],[99,35],[99,66],[72,82],[50,69],[28,82],[1,66]],6)),
    edge('M3 35L28 50V80M97 35L72 50V80'),
    line('M28 50L50 37L72 50M50 37V66'),
  ],
  apply: [
    glass(rect(15,15,70,70,8)),solid(corners),
    line('M30 49L45 64L71 36'),
  ],
  origin: [
    ...cube.body, solid(circle(50,50,8)),
    line(arrow(33,51,0,14,13) + arrow(67,51,180,14,13)),
  ],
  'cursor-3d': [
    line([0,90,180,270].map(a=>arc(50,50,35,a+19,52)).join('')),
    line('M50 3V27M50 73V97M3 50H27M73 50H97'),solid(circle(50,50,6)),
  ],
  parent: [
    ...iso(34,31,32).body, ...iso(74,77,22).body,
    line('M34 70V77Q34 82 39 82H48M71 31H79Q84 31 84 36V47'),
  ],
  mirror: [
    line('M50 7V22M50 43V57M50 78V93'),
    glass(poly([[4,16],[36,49],[4,83]],6) + poly([[96,16],[64,49],[96,83]],6)),
    line('M6 24V76M94 24V76'),
  ],
  'key-next': keyStep, 'key-prev': mirror(keyStep),
  'paste-flipped': [
    ...clipboard(rect(21,28,86,72,17)),
    glass(rect(27,34,72,60,11)), line(arrow(83,53,0,40,13) + arrow(43,75,180,40,13)),
  ],
  'pose-breakdown': [
    glass(bone(16,51)+bone(84,51)), solid(bone(50,51) + circle(50,87,7)),
    glass(circle(16,87,6) + circle(84,87,6)),
  ],
  'clear-move': [
    ...reset,
    line(arrow(35,52,0,15,13) + arrow(65,52,180,15,13)),
    glass(rect(44,46,12,12,4)),
  ],
  'clear-rotate': [
    ...reset, glass('M58 31Q77 35 79 53L58 58Z'),
    line('M47 32V69'),solid(circle(47,68,9)),
  ],
  'clear-transform': [
    ...reset,
    line('M50 35V56L36 64M50 56L64 64'),
  ],
  bridge: [
    glass('M8 17C8 1 92 1 92 17S8 33 8 17ZM8 83C8 67 92 67 92 83S8 99 8 83Z'),
    line('M12 31V69M37 38V62M63 38V62M88 31V69'),
  ],
  'edge-loop': [
    glass('M12 20C12 -2 88 -2 88 20V80C88 102 12 102 12 80Z'),
    edge('M12 20C12 42 88 42 88 20'), line('M8 41C-2 66 102 66 92 41'),
  ],
  'delete-menu': shift([
    glass(rect(5,8,37,37,8) + rect(5,55,37,37,8) + rect(52,8,37,37,8)),
    line('M54 55H94M54 72H94M54 89H82'),
  ],-4,-4),
  'mask-edit': shift([
    ...ball(50,50,30),solid(mask),
    solid(circle(50,5,6)+circle(91,50,6)+circle(50,95,6)+circle(9,50,6)),
  ],7,0),
  'face-set': shift([
    glass(circle(50,50,45)),
    sheen('M47 7C15 7 0 39 11 69L47 48Z'),
    solid('M53 7C85 7 100 39 89 69L53 48Z'),
    edge('M50 6V50L11 72M50 50L89 72'),
  ],-8,5),
  automask: shift([
    ...behind('M-10 96L83 -20H120V120H-10Z',...ball(47,56,42)),
    solid(brushHandle + brushTip),
  ],0,3),
};
