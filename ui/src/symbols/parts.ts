import { behind, circle, edge, glass, line, point, poly, rect, sheen, solid, type Model, type Point } from './form.ts';

const rad = (degrees: number) => degrees * Math.PI / 180;
export function arrow(x: number, y: number, angle: number, length: number, head: 13 | 21 = 21) {
  const back = (a: number, r: number) => point(x-r*Math.cos(rad(a)), y-r*Math.sin(rad(a)));
  const end = point(x,y);
  return (length ? `M${back(angle,length)}L${end}` : '') +
    `M${back(angle+45,head)}L${end}L${back(angle-45,head)}`;
}

// 원을 90도 이하의 조각으로 자르면 각 조각을 세제곱 베지에로 적을 수 있다.
export function arc(x: number, y: number, r: number, start: number, span: number) {
  const n = Math.ceil(Math.abs(span)/90), step = rad(span)/n, k = 4*r/3*Math.tan(step/4);
  const p = (a: number, t = 0) => point(x+r*Math.cos(a)-t*Math.sin(a), y+r*Math.sin(a)+t*Math.cos(a));
  const a = rad(start);
  let d = 'M' + p(a);
  for (let i=0; i<n; i++) {
    const b = a + i*step;
    d += `C${p(b,k)} ${p(b+step,-k)} ${p(b+step)}`;
  }
  return d;
}
export function turn(x: number, y: number, r: number, angle = -38, gap = 52) {
  return arc(x,y,r,angle+gap,360-gap) + arrow(x+r*Math.cos(rad(angle)),y+r*Math.sin(rad(angle)),angle+90-17,0);
}

export const corner = 'M7 32V20Q7 7 20 7H32M68 7H80Q93 7 93 20V32M93 68V80Q93 93 80 93H68M32 93H20Q7 93 7 80V68';
export const slash = 'M12 12L88 88';
export const slashGap = 'M0 -12L112 100L100 112L-12 0Z';
export const clip = (x: number, y: number, w: number, h: number) => rect(x,y,w,h,9);
export const triangle = (x: number, y: number, w: number, h: number) =>
  poly([[x,y-h/2],[x+w,y],[x,y+h/2]], 7);
export const playhead = poly([[36,6],[64,6],[64,18],[54,29],[54,101],[46,101],[46,29],[36,18]], [6,6,4,3,4,4,3,4]);
export const ruler = (y: number, h: number): Model => [
  glass(clip(1,y,98,h)),
  edge([13,25,37,63,75,87].map((x,i) => `M${x} ${y+h-1}V${y+h-(i%3===1?15:10)}`).join('')),
];
export const tabWindow = (active: 'left' | 'right' | 'one' = 'one'): Model => {
  const left = rect(15,20,32,10,5), right = rect(53,20,32,10,5);
  return [glass(rect(2,12,96,76,16)), edge('M3 38H97'),
    solid(active === 'right' ? right : left),
    ...(active === 'one' ? [] : [edge(active === 'left' ? rect(56,22,26,6,3) : rect(18,22,26,6,3))])];
};
export const paperText = (x: number, y: number, w: number, step = 14) =>
  rect(x,y,w,6,3) + rect(x,y+step,w,6,3) + rect(x,y+step*2,w-12,6,3);
export const paper = rect(29,23,62,72,13);
export const paperGap = rect(23,17,74,84,19);
const board = rect(4,10,68,84,13);
const handle = rect(22,0,32,20,7);
const handleGap = rect(16,-6,44,32,13);
export const note = rect(35,34,58,64,12);
const noteGap = rect(29,28,70,76,18);
export const clipboard = (gap = noteGap): Model => [
  ...behind(handleGap + gap, glass(board)), solid(handle),
];
export const badge = (x: number, y: number, kind: 'plus' | 'minus' | 'check') => {
  const mark = kind === 'check' ? poly([[x-15,y],[x-10,y-5],[x-3,y+2],[x+10,y-11],[x+15,y-6],[x-3,y+12]],3)
    : kind === 'minus' ? rect(x-14,y-3,28,6,3)
    : poly([[x-3,y-15],[x+3,y-15],[x+3,y-3],[x+15,y-3],[x+15,y+3],[x+3,y+3],[x+3,y+15],[x-3,y+15],[x-3,y+3],[x-15,y+3],[x-15,y-3],[x-3,y-3]], [3,3,1,3,3,1,3,3,1,3,3,1]);
  return solid(circle(x,y,24) + mark);
};
export const returnArrow = (x: number, y: number) => arrow(x,y,180,19,13) +
  `M${x+19} ${y}Q${x+30} ${y} ${x+30} ${y+10}T${x+19} ${y+20}H${x+13}`;

export function iso(x: number, y: number, r: number) {
  const k = Math.round(r*Math.sqrt(3)/2);
  const t: Point = [x,y-r], a: Point = [x+k,y-r/2], b: Point = [x+k,y+r/2], z: Point = [x,y+r];
  const d: Point = [x-k,y+r/2], e: Point = [x-k,y-r/2], c: Point = [x,y];
  const face = (p: Point[], dx = 0, dy = 0) =>
    poly(p.map(([u,v]) => [u+dx,v+dy]), p.map(q => q === c ? 2 : 6));
  const wall = (q: Point) => 'M' + point(x,y) + 'L' + point(x+(q[0]-x)*.94, x===q[0] ? Math.round(y+(q[1]-y)*.94) : y+(q[1]-y)*.94);
  const hex = poly([t,a,b,z,d,e], 7);
  const top = face([t,a,c,e]), left = face([e,c,z,d]), right = face([c,a,b,z]);
  const splitFaces = face([t,a,c,e],0,-3) + face([e,c,z,d],-2,1.5) + face([c,a,b,z],2,1.5);
  const body: Model = [glass(hex), sheen(top), edge(wall(e)+wall(a)+wall(z))];
  return { t,a,b,z,d,e,c, hex, top,left,right, splitFaces,body,
    dots: [t,a,b,z,d,e,c].map(([u,v]) => circle(Math.round(u),Math.round(v),7)).join('') };
}
export const cube = iso(50,50,44);
export const ball = (x: number, y: number, r: number): Model => [
  glass(circle(x,y,r)), sheen(poly([[x-r*.79,y],[x-r*.59,Math.round(y-r*.8)],[x+r*.26,Math.round(y-r*.8)],[x-r*.14,y-r*.40]], r*.35)),
];

export const diamond = (x: number,y: number,r: number) => poly([[x,y-r],[x+r,y],[x,y+r],[x-r,y]],6);
export const pieDots = (radius: number) =>
  [[50,6],[81,19],[94,50],[81,81],[50,94],[19,81],[6,50],[19,19]].map(([x,y])=>circle(x!,y!,radius)).join('');
export const brushTip = 'M25 73C25 66 35 55 42 58L51 67C56 77 43 89 16 88Q24 83 25 73Z';
export const brushHandle = 'M46 53L79 10C87 0 99 11 90 20L56 63Z';
export const littlePen = poly([[60,25],[75,40],[44,71],[25,75],[29,56]], [6,6,3,4,3]);
export const panel = rect(5,12,90,76,14);

export const eye = 'M0 50Q21 17 50 17T100 50Q79 83 50 83T0 50Z';
export const iris = circle(50,50,21) + circle(50,50,12);
export const sparkle = (x: number,y: number,r: number) => {
  const t = Math.round(r*.16);
  return `M${x} ${y-r}Q${x+t} ${y-t} ${x+r} ${y}Q${x+t} ${y+t} ${x} ${y+r}Q${x-t} ${y+t} ${x-r} ${y}Q${x-t} ${y-t} ${x} ${y-r}Z`;
};
export const movie = glass(rect(2,21,60,58,13));
export const hood = solid(poly([[68,37],[98,18],[98,82],[68,63]],6));

export const filmHoles = (y:number) => [14,32,50,68,86].map(x=>rect(x-5,y,10,7,2)).join('');
export const film = glass(rect(2,11,96,78,12) + filmHoles(18) + filmHoles(75));
export const pointer = poly([[13,2],[97,53],[59,60],[76,88],[59,98],[42,70],[21,92]], [8,7,3,5,5,3,7]);
export const tray = 'M7 61V76Q7 89 20 89H80Q93 89 93 76V61';
export const power = (x:number,y:number,r:number) =>
  arc(x,y,r,-51,282) + `M${x} ${y-r-5}V${y}`;
export const wave = 'M18 50H27L35 35L47 68L60 32L69 50H82';

export const node = (x:number,y:number,size:number) => rect(x,y,size,size,Math.round(size*.23));
export const photo = rect(12,5,76,90,13);
export const landscape = poly([[23,66],[40,42],[56,58],[66,49],[77,62],[77,71],[23,71]],4) + circle(33,29,7);

export const lens = (x:number,y:number,r:number) => {
  const d=Math.round(r*.7), k=Math.round(r*1.52);
  return circle(x,y,r) + `M${x+d} ${y+d}L${x+k} ${y+k}`;
};
export const brace = 'M82 9Q68 9 68 21V37Q68 50 55 50Q68 50 68 63V79Q68 91 82 91';
export const bubble = 'M5 27Q5 11 21 11H79Q95 11 95 27V58Q95 74 79 74H51L29 91Q23 96 23 89V74H21Q5 74 5 58Z';
export const lines = (x:number,y:number,w:number) =>
  `M${x} ${y}H${x+w}M${x} ${y+19}H${x+w}M${x} ${y+38}H${x+w-12}`;

export const magnifier: Model = [glass(circle(46,46,33)),line(lens(46,46,34))];
// 선택 영역의 모서리는 작은 크기에서 잘려 남지 않도록 통째로 덜어 낸다.
const dashes = [
  'M5 17Q5 5 17 5','M32 5H43M57 5H68','M83 5Q95 5 95 17','M95 32V43','M95 57V68',
  'M95 83Q95 95 83 95','M68 95H57','M43 95H32','M17 95Q5 95 5 83','M5 68V57M5 43V32',
];
export const selection = dashes.join('');
export const underPointer = dashes.filter((_,i)=>i < 4 || i > 6).join('');
export const underSlash = dashes.filter((_,i)=>i !== 0 && i !== 5).join('');
export const folderLip = 'M2 24Q2 12 14 12H32Q36 12 39 15L45 21H86Q98 21 98 32Q98 35 94 33Q91 31 85 31H15Q10 31 6 33Q2 35 2 31Z';
export const folderFront = rect(1,36,98,54,13);
export const folder: Model = [solid(folderLip),glass(folderFront)];
export const pageBack = glass(rect(3,0,60,74,13));
export const thumb = rect(29,14,68,72,11);
export const glassKey = rect(8,9,84,82,18);
