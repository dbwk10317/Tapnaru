import { shift, behind, circle, edge, glass, line, poly, rect, sheen, solid, type Family } from './form.ts';
import { arc, arrow, badge, ball, diamond, eye, iris, hood, movie, panel, sparkle } from './parts.ts';

const surface = glass('M3 78Q3 73 11 73H89Q97 73 97 78V83Q97 91 89 91H11Q3 91 3 83Z');
const radius = Array.from({length:12},(_,i) => arc(50,50,43,i*30-6,12)).join('');
const smaller = Array.from({length:8},(_,i) => arc(50,50,30,i*45-9,18)).join('');
const half = 'M47 15C28 17 15 31 15 50S28 83 47 85Z';

export const sculpt: Family = {
  reveal: [glass(eye),solid(iris + circle(50,50,6))],
  camera: shift([movie,hood,line(circle(29,50,16)),solid(circle(13,31,4))],-5,0),
  isolate: [
    edge('M26 26Q1 50 26 74M74 26Q99 50 74 74'),
    glass(circle(10,50,8) + circle(90,50,8)),solid(rect(28,28,44,44,10)),
  ],
  wireframe: [
    glass(circle(50,50,44)),
    edge('M6 50C6 27 94 27 94 50S6 73 6 50Z'),
    line('M50 6C24 6 24 94 50 94S76 6 50 6ZM6 50C6 73 94 73 94 50'),
  ],
  xray: [
    glass(rect(4,4,61,61,11)),glass(rect(35,35,61,61,11)),
    solid(rect(35,35,30,30,6)),
  ],
  maximize: shift([
    glass(panel),edge('M28 13V87M6 46H28M29 35H94'),line(arrow(80,47,-45,41)),
  ],-3,-2),
  keyframe: [
    line('M3 50H17M83 50H97'),
    solid(diamond(50,50,37)),
  ],
  render: shift([
    ...behind(circle(75,23,30),...ball(44,49,40),solid('M4 49C14 82 74 82 84 49C84 102 4 102 4 49Z')),
    solid(sparkle(75,23,25)),
  ],1,-2),
  'brush-draw': shift([
    surface, solid('M19 66C14 51 23 38 43 31Q62 24 65 10C84 25 83 44 69 55Q54 67 19 66Z'),
  ],0,-2),
  'brush-clay': shift([
    glass(poly([[6,91],[18,71],[94,71],[82,91]],5) + poly([[6,64],[18,44],[94,44],[82,64]],5)),
    solid(poly([[6,37],[18,17],[94,17],[82,37]],5)),
  ],0,7),
  'brush-grab': shift([
    glass('M4 78Q28 69 31 53Q33 47 38 55Q57 75 96 79V82Q96 90 88 90H12Q4 90 4 82Z'),
    line('M16 43L36 20Q42 13 54 15L74 19L83 10M92 32L83 41Q79 45 71 45H61L54 52Q46 57 45 48L56 34'),
  ],-3,3),
  'brush-smooth': [
    glass('M5 55L18 30L31 49L45 31Q58 46 70 41T95 41V76Q95 85 86 85H14Q5 85 5 76Z'),
    line('M8 21Q50 10 92 21M20 68H80'),
  ],
  'brush-inflate': [
    surface,solid('M18 65C25 65 18 30 50 30S75 65 82 65Z'),
    line(arrow(8,15,-135,18,13) + arrow(92,15,-45,18,13)),
  ],
  'brush-crease': shift([
    glass('M6 36H23L43 91H16Q6 91 6 81ZM94 36H77L57 91H84Q94 91 94 81Z'),
    line('M31 12L50 68L69 12'),
  ],0,-2),
  'brush-snake': shift([
    surface, solid('M15 65C42 60 22 21 51 11C81 0 94 40 62 44Q76 22 59 26C47 30 61 60 76 65Z'),
  ],-1,1),
  'brush-pinch': [
    surface,solid('M16 65Q39 57 47 17Q50 6 53 17Q61 57 84 65Z'),
    line(arrow(29,32,0,21,13)+arrow(71,32,180,21,13)),
  ],
  'brush-scrape': shift([
    glass(poly([[3,84],[23,56],[77,56],[97,84]],7)),
    solid(poly([[10,48],[45,13],[94,13],[62,48]],6)),
  ],-2,8),
  'brush-smaller': [line(radius),badge(50,50,'minus')],
  'brush-larger': [glass(circle(50,50,45)),edge(smaller),badge(50,50,'plus')],
  strength: [glass(circle(50,50,45)),sheen(circle(50,50,30)),edge(circle(50,50,30)),solid(circle(50,50,16))],
  mask: shift([...ball(50,50,36),solid(half)],8,0),
  'mask-invert': [
    glass(circle(46,50,24)),
    solid('M49 28C59 29 68 39 68 50S59 71 49 72Z'),
    line(arrow(75,12,0,50,13) + arrow(25,88,180,50,13)),
  ],
  'mask-clear': shift([
    ...behind('M43 86L43 64L82 25L113 56L74 95H52Z', ...ball(45,46,40)),
    solid(poly([[48,69],[82,35],[103,56],[70,89],[58,89],[48,79]],5)+'M68 49L72 45L93 66L89 70Z'),
    edge('M76 89H98'),
  ],-8,-4),
};
