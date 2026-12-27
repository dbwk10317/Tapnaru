import { behind, circle, cross, edge, glass, line, mirror, poly, rect, shift, solid, type Family, type Model } from './form.ts';
import { arrow, badge, clipboard, corner, folder, glassKey, pageBack, panel, paper, paperGap, paperText, thumb, triangle } from './parts.ts';

const half: Model = shift([glass(panel),solid(rect(14,21,34,58,7))],7,0);
const desk: Model = shift([
  glass(rect(1,11,44,43,10)+rect(55,11,44,43,10)),
  line(arrow(82,79,0,64)),
],-3,-1);
const track: Model = shift([solid(triangle(1,50,35,54) + triangle(41,50,35,54) + rect(85,21,10,58,5))],3,0);
const zoom: Model = [glass(circle(44,44,35)),line('M69 69L96 96')];
const type = 'M14 31V20H58V31M36 20V80M25 80H47';
export const common: Family = {
  key: shift([glass(glassKey),line('M29 55V66H71V55')],0,-2),
  open: shift([...folder,line('M24 74Q24 55 45 55H77' + arrow(77,55,0,0,13))],3,2),
  'zoom-in': [...zoom,line(cross(44,44,21))],
  'zoom-out': [...zoom,line('M23 44H65')],
  'zoom-reset': shift([
    line('M11 34L25 23V77M69 34L83 23V77'),solid(circle(49,39,6)+circle(49,61,6)),
  ],-1,3),
  app: shift([
    ...behind('M62 -2H105V38H81V32L46 67L33 54L68 19H62Z',glass(glassKey)),
    line(arrow(92,8,-45,65)),
  ],-5,6),
  star: shift([solid(poly([[50,0],[65,33],[101,38],[75,62],[82,99],[50,81],[18,99],[25,62],[-1,38],[35,33]],6))],0,-5),
  bolt: shift([solid(poly([[55,3],[83,3],[58,41],[88,41],[32,100],[43,57],[12,57]],5))],-2,7),
  heart: shift([
    glass('M50 93C43 91 2 63 2 34C2 4 37 3 50 23C63 3 98 4 98 34C98 63 57 91 50 93Z'),
    solid('M50 76C42 70 17 52 17 35C17 17 39 19 50 38C61 19 83 17 83 35C83 52 58 70 50 76Z'),
  ],0,5),
  flag: shift([
    line('M16 7V93'),
    glass('M25 17C48 1 69 33 93 15V65C69 83 48 51 25 67Z'),
    solid('M34 27Q50 24 63 30V52Q48 46 34 49Z'),
  ],7,6),
  grid: [glass(rect(6,6,38,38,10)+rect(56,6,38,38,10)+rect(6,56,38,38,10)+rect(56,56,38,38,10)),
    solid(circle(25,25,8)+circle(75,25,8)+circle(25,75,8)+circle(75,75,8))],
  list: shift([
    solid(circle(12,20,8)+circle(12,50,8)+circle(12,80,8)),line('M34 20H94M34 50H94M34 80H76'),
  ],3,2),
  text: shift([line(type+'M72 9H92M82 9V91M72 91H92')],-7,4),
  print: [
    solid(rect(22,5,56,20,5)),
    ...behind(rect(17,49,66,53,12),glass(rect(3,32,94,44,12)),solid(circle(82,43,5))),
    solid(rect(22,54,56,40,7) + rect(34,67,32,6,3) + rect(34,80,20,6,3)),
  ],
  record: [glass(circle(50,50,45)),solid(circle(50,50,26))],
  stop: [solid(rect(20,20,60,60,14))],
  'media-play': [solid(triangle(24,50,64,76))],
  'now-playing': [solid([36,68,96,56,32].map((h,i) => rect(5 + 20*i,50-h/2,11,h,5)).join(''))],
  pause: [solid(rect(22,14,17,72,8) + rect(61,14,17,72,8))],
  'window-left': half, 'window-right': mirror(half),
  'window-minimize': [
    glass(rect(6,9,88,58,12)),line(arrow(50,53,90,31) + 'M18 86H82'),
  ],
  'desktop-show': shift([
    ...behind(rect(-2,25,39,37,11) + rect(63,37,39,37,11),glass(rect(11,10,78,64,11)),edge('M50 74V90M30 90H70')),
    solid(rect(3,30,29,27,6)+rect(68,42,29,27,6)),
  ],0,5),
  'desktop-next': desk, 'desktop-prev': mirror(desk),
  clipboard: shift([
    ...clipboard(),glass('M36 86V46Q36 35 47 35H80V44H54Q45 44 45 53V86Z'),solid(rect(50,49,46,48,9)+paperText(60,59,26,11)),
  ],-4,-4),
  'paste-plain': shift([
    ...clipboard(),line('M40 54V43H90V54M65 43V90M54 90H76'),
  ],4,5),
  'screen-record': [
    line(corner),line(circle(50,50,21)),solid(circle(50,50,9)),
  ],
  'track-next': track,'track-prev': mirror(track),
  'folder-up': shift([...folder,line(arrow(52,47,-90,32))],3,2),
  'folder-new': shift([...folder,badge(52,63,'plus')],2,0),
  'copy-path': [
    ...behind(paperGap,pageBack),glass(paper),solid(rect(36,53,12,12,4)+rect(72,53,12,12,4)),line('M66 41L54 77'),
  ],
  info: [glass(circle(50,50,44)),solid(circle(50,27,7)),line('M41 46H50V73H59')],
  preview: shift([
    glass(thumb),line('M5 24H18M5 44H18M5 64H18'),
    solid(poly([[38,73],[53,47],[66,61],[76,52],[88,73]],5)+circle(48,33,7)),
  ],-3,-1),
};
