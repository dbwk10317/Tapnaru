import { behind, circle, cross, edge, glass, line, mirror, poly, rect, sheen, shift, solid, type Family } from './form.ts';
import { arc, brushHandle, brushTip, selection } from './parts.ts';

// 같은 붓으로 선택 영역과 잔머리를 훑는다. 붓 끝과 자루 사이의 틈도 함께 비운다.
const brush = solid(brushHandle + brushTip);
const brushGap = 'M4 95Q16 80 19 70Q19 58 34 52L73 3Q82 -7 94 2Q108 11 96 25L60 70Q58 96 4 95Z';
const trace = [146,182,218,254,289,22,59]
  .map(a=>arc(42,46,41,a-10,20)).join('');
const drop = (x:number, y:number) =>
  `M${x} ${y-17}C${x+2} ${y-13} ${x+10} ${y-6} ${x+10} ${y+1}C${x+10} ${y+15} ${x-10} ${y+15} ${x-10} ${y+1}C${x-10} ${y-6} ${x-2} ${y-13} ${x} ${y-17}Z`;
const specks = (count:number, r:number, size:number) =>
  Array.from({length:count},(_,i)=>{
    const a = 2*Math.PI*i/count;
    return circle(Math.round(50+r*Math.cos(a)),Math.round(50+r*Math.sin(a)),size);
  }).join('');
const boundary = 'M6 50H9M91 50H94M50 6V9M50 91V94';

const taper = solid('M19 20Q37 20 87 30C94 31 94 37 87 38Q37 48 19 48C1 48 1 20 19 20Z');

export const affinity: Family = {
  gradient: [
    glass(rect(7,7,86,86,14)),
    sheen('M9 21Q9 9 21 9H76L9 76Z'),
    solid(circle(29,71,12)+circle(71,29,12)+circle(71,29,5)),
    line('M36 64L64 36'),
  ],
  'dodge-burn': shift([
    glass(circle(44,56,37)),
    solid('M48 19C92 24 92 88 48 93Z'),
    line('M44 2V7M71 6L67 13M91 27L84 31M94 56H98'),
  ], -5, -1),
  'select-brush': shift([
    ...behind(brushGap,glass(circle(42,46,28)),line(trace)),
    brush,
  ], 4, 4),
  'refine-edge': shift([
    line('M5 46C33 47 20 17 44 11M6 28Q12 27 16 14M5 65C31 64 30 33 47 28'),
    glass('M47 96C76 90 69 61 93 59Q98 59 97 64C91 90 76 99 47 96Z'),
    brush,
  ], 4, 3),
  marquee: [line(selection)],
  eyedropper: shift([
    glass('M20 67L25 52L43 34L66 57L48 75L31 80Z'),
    solid('M40 21Q44 17 48 21L60 9C75 -6 103 19 86 36L74 48Q78 52 74 56Q70 60 66 56L40 30Q36 26 40 21Z'),
    solid(poly([[27,65],[40,52],[57,52],[42,68],[32,73]],3)+drop(11,86)),
  ], -3, 5),
  'paint-bucket': shift([
    ...behind('M44 -10H64V35C64 48 44 48 44 35Z',
      glass(poly([[1,53],[40,14],[79,53],[40,92]],8)),
      solid('M4 52H89Q94 52 94 56Q94 60 89 60H72L47 85Q40 92 33 85L5 57Z')),
    line('M16 23V21C16 0 54 0 54 21V35'),
    solid(drop(86,84)),
  ], 3, -5),
  'brush-softer': [
    glass(circle(50,50,23)),
    solid(circle(50,50,16)+specks(12,32,4)+specks(16,45,3)),
  ],
  'brush-harder': [
    solid(circle(50,50,31)),line(boundary),
  ],
  'path-node': shift([
    edge('M17 31H83'),glass(circle(9,31,8)+circle(91,31,8)),
    line('M6 84Q16 31 50 31T94 84'),solid(rect(40,21,20,20,4)),
  ], 0, 3),
  pen: shift([
    glass(poly([[58,14],[70,2],[98,30],[86,42]],5)),
    solid('M11 79L26 34Q27 30 32 28L52 19L81 48L72 68Q70 73 66 74L21 89Q15 91 19 85L43 61C55 66 65 51 56 43C46 34 33 44 38 56L15 79Q9 85 11 79Z'),
    line('M34 96C54 96 65 81 80 84'),
  ], 0, -6),
  pencil: shift([
    solid(poly([[33,51],[63,13],[85,35],[47,65]],3) + poly([[68,8],[79,-3],[101,19],[90,30]],[3,7,7,3])),
    glass(poly([[28,55],[43,70],[14,84]],3)),
    line('M13 95Q27 83 52 91T91 89'),
  ], -10, -1),
  shapes: shift([
    ...behind(circle(64,64,33),glass(rect(6,6,62,62,13))),
    solid(circle(64,64,28)),
  ], -6, -6),
  'shape-builder': shift([
    glass(circle(32,34,30)),glass(circle(68,34,30)),
    solid('M50 10C66 22 66 46 50 58C34 46 34 22 50 10Z'),
    solid(poly([[48,71],[80,81],[67,85],[63,98]],[4,3,2,3])),
    line(cross(28,84,11)),
  ], 2, 4),
  'corner-round': shift([
    glass('M8 17Q8 8 17 8H40Q92 8 92 60V83Q92 92 83 92H17Q8 92 8 83Z'),
    line('M28 8H40Q92 8 92 60V72'),solid(circle(60,40,9)),
  ], -4, 4),
  'stroke-thinner': shift([taper,line('M36 72H78')], 5, 8),
  'stroke-thicker': shift([...mirror([taper]),line(cross(44,73,16))], -4, 6),
};
