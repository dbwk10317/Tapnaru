import { shift, behind, circle, cross, edge, glass, line, poly, rect, solid, type Family, type Model } from './form.ts';
import { arc, arrow, badge, brushHandle, brushTip, clipboard, corner, diamond, note, panel, selection, slash, slashGap, underPointer, underSlash } from './parts.ts';

const grips = (x:number,y:number,w:number,h:number) =>
  rect(x-7,y-7,14,14,4) + rect(x+w-7,y-7,14,14,4) +
  rect(x-7,y+h-7,14,14,4) + rect(x+w-7,y+h-7,14,14,4);
const layer = (x:number,y:number) => poly([[x-42,y],[x,y-23],[x+42,y],[x,y+23]],7);
const firstLayer = layer(43,31);
const arrowSlot = 'M41 7H59V33H76V52L54 74Q50 78 46 74L24 52V33H41Z';
const targetLayer = poly([[0,66],[50,39],[100,66],[50,93]],8);
const layers: Model = [glass(firstLayer),line('M6 49L43 69L80 49M6 65L43 85L80 65')];
const stack: Model = [
  glass(poly([[0,34],[28,18],[56,34],[28,50]],6)),
  line('M4 50L28 63L52 50M4 66L28 79L52 66'),
];
const box = rect(19,19,62,62,9);
const point = (x:number) => poly([[x-13,94],[x,73],[x+13,94]],4);

export const image: Family = {
  brush: shift([
    glass('M40 91C61 84 65 69 79 72Q94 75 95 88Q93 93 82 90Q65 87 50 95Q42 99 40 91Z'),
    solid(brushHandle+brushTip),
  ],-7,-4),
  eraser: shift([
    glass(poly([[32,33],[63,2],[98,37],[67,68]],[3,10,10,3])),
    line('M54 25L72 43'),
    solid(poly([[27,37],[63,73],[47,89],[28,89],[1,63]],[3,3,4,4,8])),
    line('M62 89H94'),
  ],3,-8),
  lasso: shift([
    glass('M18 29C37 9 82 9 82 33C82 52 53 60 29 53Q6 46 18 29Z'),
    line('M25 62C-14 41 14 7 55 7C105 7 114 58 55 63'+circle(40,65,14)+'M51 75Q65 96 87 86'),
  ],-1,6),
  'object-select': shift([
    ...behind(poly([[35,32],[111,69],[81,77],[100,97],[72,114],[57,89],[40,104]],6),line(underPointer),glass(circle(42,42,23))),
    solid(poly([[42,42],[95,68],[72,73],[87,93],[75,101],[61,81],[48,93]],[6,5,2,4,4,2,5])),
  ],0,-2),
  crop: [
    glass(rect(32,32,36,36,6)),
    line('M22 6V70Q22 78 30 78H94M6 22H10M34 22H70Q78 22 78 30V66M78 90V94'),
  ],
  heal: [
    glass('M9 56L56 9C78 -13 113 22 91 44L44 91C22 113 -13 78 9 56Z'+
      circle(69,20,4)+circle(80,31,4)+circle(20,69,4)+circle(31,80,4)),
    solid(diamond(50,50,24)),
  ],
  stamp: [
    solid('M26 56Q41 50 32 35C11 -5 89 -5 68 35Q59 50 74 56Z'+circle(50,25,7)),
    glass(rect(9,62,82,16,6)),line('M21 89H79'),
  ],
  transform: [
    glass(poly([[23,9],[91,23],[77,91],[9,77]],5)),
    solid(rect(15,1,16,16,4)+rect(83,15,16,16,4)+rect(69,83,16,16,4)+rect(1,69,16,16,4)),
    line(cross(50,50,10)),
  ],
  'layer-copy': shift([
    ...behind(rect(48,44,58,58,12),...layers),
    glass('M54 82V58Q54 50 62 50H84V61H70Q65 61 65 66V82Z'),
    solid(rect(71,67,27,29,6)),
  ],-2,-11),
  'layer-new': shift([...behind(circle(76,71,29),...layers),badge(76,71,'plus')],-5,-10),
  'layer-up': shift([...stack,line(arrow(82,16,-90,65))],1,0),
  'layer-down': shift([...stack,line(arrow(82,84,90,65))],1,-7),
  deselect: [
    ...behind(slashGap,line(underSlash),glass(box)),line(slash),
  ],
  'select-invert': [
    line(selection),glass(box),
    solid('M50 25V75C36 75 25 64 25 50S36 25 50 25Z' + circle(50,50,10)),
  ],
  levels: [
    glass(rect(3,8,94,58,11)),
    solid(point(14)+point(50)+point(86)),
    solid([14,29,43,24,35,19].map((h,i)=>rect(13+i*13,59-h,9,h,4)).join('')),
  ],
  curves: [
    glass(rect(6,6,88,88,13)),edge('M7 50H93M50 7V93'),
    line('M18 81C70 81 30 19 82 19'),solid(circle(41,71,8)+circle(59,29,8)),
  ],
  hue: [
    glass(circle(50,50,46)+circle(50,50,27)),
    line(arc(50,50,36,-83,72)+arc(50,50,36,37,72)+arc(50,50,36,157,72)),
    solid('M50 30C56 42 66 48 66 56C66 75 34 75 34 56C34 48 44 42 50 30Z'),
  ],
  'swap-colors': shift([
    solid(rect(9,9,37,37,9)),glass(rect(54,54,37,37,9)),solid(circle(73,73,11)),
    line('M61 12Q86 12 86 37'+arrow(86,37,90,0,13)+'M39 88Q14 88 14 63'+arrow(14,63,-90,0,13)),
  ],4,4),
  center: [
    glass(panel),edge('M50 13V87M6 50H94'),
    solid(rect(34,34,32,32,7)),
  ],
  'transform-copy': [
    ...behind(rect(26,26,77,77,13),glass(rect(10,10,50,50,8)),solid(grips(10,10,50,50))),
    glass(rect(39,39,50,50,8)),solid(grips(39,39,50,50)),
  ],
  'transform-paste': [
    ...clipboard(),glass(note),
    solid(grips(47,46,34,40)),edge('M47 46H81V86H47Z'),
  ],
  'colors-default': shift([
    ...behind(rect(2,2,65,65,16),glass(rect(39,39,58,58,11))),
    solid(rect(7,7,55,55,11)),
  ], 6, 6),
  'layer-clip': shift([
    ...behind(arrowSlot,glass(targetLayer)),
    line('M9 15H35Q50 15 50 30V61' + arrow(50,61,90,0)),
  ], 5, 3),
  'layer-unclip': shift([
    ...behind(rect(41,25,18,51,9),glass(targetLayer)),
    line('M50 66V36Q50 21 65 21H83' + arrow(83,21,0,0)),
  ], -8, 4),
  'layer-merge': [
    ...behind(rect(41,-10,18,60,9),glass(layer(50,20))),
    line(arrow(50,61,90,55)),
    line('M8 65L45 85Q50 88 55 85L92 65'),
  ],
  'layer-flatten': shift([
    solid(layer(50,29)),
    glass('M5 43L45 65Q50 68 55 65L95 43V54L55 76Q50 79 45 76L5 54Z'),
    line('M8 72L45 92Q50 95 55 92L92 72'),
  ], 0, 3),
  group: [
    glass(rect(9,11,82,78,13)),solid(grips(9,11,82,78)),
    solid(circle(34,50,13)+rect(54,37,26,26,5)),
  ],
  ungroup: [
    glass(rect(1,9,44,44,9)+rect(55,47,44,44,9)),
    solid(circle(23,31,13)+rect(64,56,26,26,5)),
    line('M64 14H89V35M11 65V86H36'),
  ],
  'fit-screen': [
    line(corner),glass(rect(21,23,58,54,9)),
    solid(poly([[27,69],[43,45],[53,57],[61,49],[74,69]],4)+circle(37,37,6)),
  ],
};
