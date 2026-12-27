import { shift, behind, circle, edge, glass, line, poly, rect, solid, type Family, type Model } from './form.ts';
import { arrow, brace, bubble, lens, lines, paperText, sparkle, tabWindow, tray, triangle } from './parts.ts';

const tab = (x:number,y:number) => rect(x,y,42,36,9);
const glasses = (y:number): Model => [
  glass(rect(3,y,39,33,14)+rect(58,y,39,33,14)),
  line('M6 '+(y+10)+'Q22 '+(y-6)+' 42 '+(y+11)+'Q50 '+(y+5)+' 58 '+(y+11)+'Q78 '+(y-6)+' 94 '+(y+10)),
];
const bookmark = (x:number,y:number,w:number,h:number) =>
  poly([[x,y],[x+w,y],[x+w,y+h],[x+w/2,y+h-w*.36],[x,y+h]], [7,7,3,3,3]);
const file = glass(rect(9,4,65,84,12));
const lensGap = 'M35 65C35 25 95 25 95 65Q95 73 92 79L111 98L98 111L79 92Q73 95 65 95Q35 95 35 65Z';
const zoom: Model = [glass(circle(65,65,21)),line(lens(65,65,21))];
const change: Model = [
  glass(rect(9,12,16,76,7)),line(lines(36,31,17)),
  line(arrow(82,81,90,62)),
];
const chat = glass(bubble);

export const code: Family = {
  'tab-overview': [
    glass(tab(3,9)+tab(55,9)+tab(3,55)+tab(55,55)),
    solid(rect(12,16,20,7,3.5)+rect(64,16,20,7,3.5)+rect(12,62,20,7,3.5)+rect(64,62,20,7,3.5)),
    edge('M4 29H44M56 29H96M4 75H44M56 75H96'),
  ],
  bookmark: shift([
    glass(bookmark(18,6,64,92)),solid(bookmark(32,19,36,52)),
  ],0,5),
  'bookmarks-bar': [
    glass(rect(3,10,94,16,8)),solid(bookmark(10,32,20,48)+bookmark(40,32,20,60)+bookmark(70,32,20,48)),
  ],
  'reading-list': [line('M3 55L12 23Q14 17 26 17M97 55L88 23Q86 17 74 17'),...glasses(49)],
  reader: shift([
    glass(rect(13,5,74,90,12)),edge('M27 24H55'),line(lines(27,40,46)),
  ],0,-2),
  downloads: shift([glass(rect(20,4,60,60,15)),line(arrow(50,51,90,34)),line(tray)],0,-5),
  private: shift([
    solid('M9 41Q9 37 13 37H21L28 19Q31 11 38 13L50 17L62 13Q69 11 72 19L79 37H87Q91 37 91 41Q91 45 87 45H13Q9 45 9 41Z'),
    ...glasses(55),
  ],0,3),
  command: [
    glass(rect(1,21,98,58,16)),line('M17 36L31 50L17 64M44 50H81'),
  ],
  'file-find': shift([
    ...behind(lensGap,file,solid(paperText(20,20,35))),
    ...zoom,
  ],-1,-3),
  'search-all': shift([
    ...behind(lensGap,glass('M15 79Q3 79 3 67V15Q3 4 15 4H58Q68 4 68 16H30Q15 16 15 31Z' + rect(21,22,63,73,10))),
    ...zoom,
  ],-3,-6),
  terminal: shift([...tabWindow(),line('M25 51L37 63L25 75M52 75H79')],1,0),
  sidebar: shift([...tabWindow(),solid(rect(11,47,25,32,6)+rect(53,50,31,6,3)+rect(53,64,22,6,3)),edge('M43 39V86')],3,0),
  comment: [line('M12 86L44 14M56 86L88 14')],
  format: [
    line('M7 13H92M32 38H85M32 62H73M7 87H92'),edge('M7 30V70M7 38H20M7 62H20'),
  ],
  definition: shift([line(brace + arrow(40,50,0,32))],-3,0),
  rename: shift([
    ...behind(rect(61,8,18,84,9),glass(rect(-2,28,104,44,22)),line('M12 62L26 38L40 62M18 54H34')),
    line('M70 20V80M59 12Q70 12 70 22Q70 12 81 12M59 88Q70 88 70 78Q70 88 81 88'),
  ],-1,0),
  'multi-cursor': [
    line('M12 9H40M26 9V91M12 91H40M60 9H88M74 9V91M60 91H88'),
    edge('M5 35H18M34 35H66M82 35H95M5 65H18M34 65H66M82 65H95'),
  ],
  'split-view': [
    glass(rect(2,14,37,72,10)+rect(61,14,37,72,10)),line('M50 10V90M12 30H26M71 30H85'),
  ],
  debug: shift([
    ...behind(rect(14,19,56,61,13),glass(triangle(7,50,91,92))),
    solid(rect(27,33,30,34,13) + rect(40,41,5,20,2.5)),
    line('M34 33L29 28M50 33L55 28M22 50H28M56 50H62M33 66L29 71M51 66L55 71'),
  ],10,0),
  breakpoint: shift([solid(circle(23,50,19)),line(lines(54,31,39))],4,1),
  'step-over': shift([
    line('M9 53C9 12 82 12 90 53' + arrow(90,53,75,0)),solid(circle(50,74,13)),
  ],-5,3),
  'step-into': [line(arrow(50,43,90,43)),glass(circle(50,74,21)),solid(circle(50,74,11))],
  'step-out': shift([line(arrow(50,0,-90,43)),glass(circle(50,74,21)),solid(circle(50,74,11))],0,4),
  code: [line('M31 25L6 50L31 75M69 25L94 50L69 75M60 10L40 90')],
  'quick-fix': [
    glass('M36 68C36 52 17 53 17 34C17 -6 83 -6 83 34C83 53 64 52 64 68Z'),
    line('M32 33L50 50L68 33M50 50V66M35 78H65M42 92H58'),
  ],
  references: [
    solid(circle(16,50,12)),line('M29 50H74M41 50V20H83M41 50V80H83' + arrow(74,50,0,0,13)),
    solid(circle(88,20,7)+circle(88,80,7)),
  ],
  'next-problem': shift([
    glass(poly([[34,10],[68,85],[0,85]],10)),line('M34 42V55' + arrow(84,76,90,54,13)),
    solid(circle(34,70,5)),
  ],-4,-7),
  'source-control': shift([
    line('M24 41V67M24 58C24 42 76 56 76 33'),
    glass(circle(24,16,16)),
    solid(circle(24,80,15)+circle(76,18,15)+circle(76,18,6)),
  ],6,4),
  'next-change': shift(change,-5,-2),
  'prev-change': shift([change[0]!,change[1]!,line(arrow(82,19,-90,62))],-5,4),
  chat: shift([chat,solid(sparkle(47,43,24)+sparkle(70,29,9))],1,6),
  'inline-chat': [
    glass(rect(11,28,78,44,12)),line('M7 13H61M39 87H93'),
    solid(circle(33,50,5)+circle(50,50,5)+circle(67,50,5)),
  ],
  'tab-search': shift([
    ...behind('M35 65C35 25 95 25 95 65H105V108H79V92Q73 95 65 95Q35 95 35 65Z',...tabWindow('left')),
    ...zoom,
  ],-2,-3),
};
