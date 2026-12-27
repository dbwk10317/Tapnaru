import { behind, circle, edge, glass, line, mirror, poly, rect, sheen, shift, solid, type Family, type Model } from './form.ts';
import { arrow, cube, iso } from './parts.ts';

// 정면과 측면은 같은 상자를 거울에 비춘다. 윗면의 빛은 양쪽에서 같다.
const box = iso(57,46,40);
const front: Model = [...box.body, solid(box.left)];
const above = iso(50,58,40);
const plane = (y: number, r: number) => poly([[50,y-r/2],[50+r*.866,y],[50,y+r/2],[50-r*.866,y]],8);
const tri = poly([[50,5],[99,87],[1,87]],8);
const quad = circle(50,11,9) + circle(91,50,9) + circle(50,89,9) + circle(9,50,9);

export const mesh: Family = {
  'view-front': front, 'view-right': mirror(front), 'view-top': [...above.body, solid(above.top)],
  inset: shift([
    ...cube.body, edge('M50 7V16M13 28H27M50 49V40M88 28H73'),
    solid(plane(28,27)),
  ],0,4),
  bevel: shift([
    glass(poly([[50,6],[88,28],[88,72],[60,88],[40,88],[12,72],[12,28]],8)),
    sheen(poly([[50,6],[88,28],[60,44],[40,44],[12,28]],5)),
    edge('M13 28L40 44M87 28L60 44'), solid(rect(40,44,20,44,5)),
  ],0,-4),
  'loop-cut': [
    ...behind('M0 26L50 55L100 26V46L50 75L0 46Z',...cube.body),
    line('M11 43L46 63Q50 65 54 63L89 43'),
  ],
  knife: shift([
    ...behind('M21 78L35 42L86 -8L110 16L58 66Z', glass(plane(59,54))),
    solid('M33 66L41 45L59 27L73 41L55 59ZM63 23L79 7Q83 3 87 7L93 13Q97 17 93 21L77 37Z'),
  ],-11,8),
  merge: [
    edge('M19 19L81 81M81 19L19 81'),
    glass(circle(19,19,11) + circle(81,19,11) + circle(19,81,11) + circle(81,81,11)),
    solid(circle(50,50,19)),
  ],
  fill: [glass(quad), solid(poly([[50,20],[81,50],[50,80],[19,50]],6))],
  vertex: [glass(tri), solid(circle(50,18,13))],
  edge: shift([glass(tri), line('M50 10L8 82')],6,-6),
  face: shift([glass(tri), solid(poly([[50,27],[78,75],[22,75]],5))],0,-9),
  separate: [
    glass(poly([[0,24],[42,6],[33,40],[45,55],[27,94],[0,78]],6)),
    glass(poly([[73,6],[100,22],[100,76],[58,94],[67,60],[55,45]],6)),
    line(arrow(10,51,180,19,13) + arrow(90,49,0,19,13)),
  ],
  normals: shift([
    ...behind(rect(41,0,18,69,9),glass(plane(63,54))),
    line(arrow(50,4,-90,56)),
  ],0,7),
  remesh: [
    glass(rect(8,8,84,84,13)),
    line('M37 17V83M63 17V83M17 37H83M17 63H83'),
  ],
};
