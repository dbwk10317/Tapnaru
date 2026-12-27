import { shift, behind, circle, cross, edge, glass, line, mirror, poly, rect, sheen, solid, type Family, type Model } from './form.ts';
import { arrow, clip, landscape, node, panel, photo, power, sparkle, wave } from './parts.ts';

const fold: Model = [
  glass('M5 25Q5 13 17 13H65L95 43V75Q95 87 83 87H17Q5 87 5 75Z'),
  sheen('M65 13L95 43H73Q65 43 65 35Z'),edge('M65 13V35Q65 43 73 43H95'),
];
const serial: Model = [glass(node(2,29,42)+node(56,29,42)),edge('M45 50H55')];
const next: Model = shift([...serial,line(arrow(87,50,0,20,13)),solid(circle(23,50,8))],-2,0);
const portal = glass(panel);
const side = (x:number,n=5) => [14,30,46,62,78].slice(0,n).map(y=>rect(x,y,7,8,2)).join('');
const corner = rect(27,33,69,57,10);

export const resolve: Family = {
  still: shift([
    ...fold, solid(poly([[16,71],[37,43],[56,62],[66,52],[84,74],[16,74]],4) + circle(27,31,7)),
  ],3,-4),
  'still-prev': shift([...fold,line(arrow(27,60,180,46,13))],3,-3),
  'still-next': shift([...fold,line(arrow(73,60,0,46,13))],0,-3),
  compare: shift([
    glass(clip(2,16,38,68)+clip(60,16,38,68)),
    edge('M10 65L23 46L36 62'),solid(poly([[66,63],[76,44],[91,65],[91,74],[66,74]],5)),
    line('M50 5V95'),
  ],-4,-1),
  'node-add': shift([...serial, line(cross(77,50,12)),solid(circle(23,50,8))],-3,0),
  'node-prev': mirror(next), 'node-next': next,
  'node-toggle': [glass(node(13,13,74)),line(power(50,51,21))],
  'node-parallel': [
    line('M4 50Q18 50 18 37Q18 23 32 23M4 50Q18 50 18 63Q18 77 32 77M68 23Q82 23 82 37Q82 50 96 50Q82 50 82 63Q82 77 68 77'),
    glass(node(32,5,36)+node(32,59,36)),
  ],
  'node-layer': shift([
    glass(node(3,9,32)+node(3,59,32)+node(61,32,36)),
    line('M35 25Q49 25 49 38Q49 50 61 50M35 75Q49 75 49 62Q49 50 61 50'),
    solid(rect(70,43,18,5,2.5)+rect(70,53,18,5,2.5)),
  ],3,0),
  'node-outside': [
    glass(node(15,15,70)),solid(node(23,23,54)+circle(50,50,20)),line('M3 50H12M88 50H97'),
  ],
  'nodes-all': [
    glass(node(2,64,26)+node(37,64,26)+node(72,64,26)),
    line(power(50,31,19)),edge('M28 77H37M63 77H72'),
  ],
  bypass: shift([
    glass(node(29,41,42)),line('M19 62H7V42Q7 20 29 20H71Q93 20 93 42V62H81'),
  ],0,6),
  scopes: [portal,line(wave)],
  highlight: [glass(panel+circle(50,50,27)),solid(circle(50,50,21))],
  'auto-color': [
    ...behind(circle(76,24,27),glass(circle(44,55,42)),edge('M10 79L44 55L18 24M44 55L75 82M44 55L78 18'),solid(circle(44,55,11))),
    solid(sparkle(76,24,22)),
  ],
  'page-media': shift([
    ...behind(rect(21,27,81,69,16),glass(rect(3,8,74,68,11)+side(10,4))),
    glass(corner),solid(poly([[36,80],[50,60],[62,72],[74,61],[87,80]],5)+circle(44,49,6)),
  ],-2,-4),
  'page-photo': shift([glass(photo),edge('M13 77H87'),solid(landscape+rect(37,83,26,5,2.5))],1,-3),
  'page-cut': [
    ...behind('M57 -10H77L43 110H23Z',glass(rect(4,8,92,84,11)+side(11)+side(82))),
    line('M63 4L37 96'),
  ],
  'page-edit': [
    glass(clip(2,12,58,20)+clip(68,12,30,20)+clip(2,68,74,20)),
    solid(clip(2,40,30,20)+clip(40,40,58,20)),
  ],
  'page-fusion': [
    edge('M15 50L50 15L85 50L50 85Z'),solid(node(2,37,26)+node(72,37,26)+node(37,2,26)+node(37,72,26)),
  ],
  'page-color': [
    glass(circle(29,64,25)),glass(circle(71,64,25)),line(circle(50,33,25)),
  ],
  'page-audio': shift([
    line('M8 44V56M21 29V71M34 17V83M47 37V63'),
    solid('M71 19Q71 14 76 13L90 9Q96 8 96 13V28L81 32V70C81 90 52 93 52 75C52 66 60 61 71 61Z'),
  ],-3,0),
  'page-deliver': shift([
    glass(poly([[3,50],[50,72],[97,50],[97,75],[50,97],[3,75]],6)),edge('M50 72V96'),
    line('M27 51Q27 24 54 24H83' + arrow(83,24,0,0)),
  ],-4,1),
  projects: shift([
    glass(poly([[13,44],[50,13],[87,44],[87,90],[13,90]],9)),
    line('M5 46L45 13Q50 9 55 13L95 46'),
    solid(rect(35,53,30,37,6)),
  ],0,-3),
};
