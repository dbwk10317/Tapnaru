import { behind, circle, glass, line, poly, rect, shift, solid, type Family, type Model } from './form.ts';
import { arc, corner, slash, slashGap } from './parts.ts';

const voice: Model = [
  solid(rect(33,3,34,56,17)),
  line('M16 45C16 87 84 87 84 45M50 77V96M33 96H67'),
];
// 탁상 카메라는 넓은 몸체 아래 받침이 있고, 가상 카메라의 신호는 프레임 밖으로 나간다.
const webcam: Model = [
  glass(rect(2,12,96,59,21)),
  solid(circle(50,41.5,21)+circle(50,41.5,11.5)+circle(83,31,4.5)),
  line('M50 72V86M30 87H70'),
];
const mic = shift([
  glass(rect(28,3,44,59,21)),
  solid(rect(36,15,28,7,3.5)+rect(36,29,28,7,3.5)+rect(36,43,28,7,3.5)),
  line('M16 38V42C16 87 84 87 84 42V38M50 76V94M34 94H66'),
],0,-3);
const cone = solid(poly([[8,32],[25,32],[52,10],[52,90],[25,68],[8,68]], [7,4,7,7,4,7]));
const volume: Model = [cone,line(arc(45,50,28,-37,74) + arc(45,50,48,-45,90))];
const pen = poly([[79,2],[98,21],[49,70],[25,75],[30,51]], [7,7,3,4,3]);

export const controls: Family = {
  'volume-up': volume,
  webcam, 'webcam-off': [...behind(slashGap,...webcam),line(slash)],
  'virtual-camera': shift([
    glass(rect(2,18,65,64,15)),
    solid(circle(26,50,15)+circle(26,50,7)),
    line('M50 50H95M78 33L95 50L78 67'),
  ],3,0),
  mic, 'mic-off': [...behind(slashGap,...mic),line(slash)],
  dictation: shift([
    glass(rect(14,8,26,45,13)),
    line('M5 44C5 76 49 76 49 44M27 68V85M15 85H39M60 21H95M63 41H95M63 61H86'),
  ],3,0),
  'volume-down': shift([cone,line(arc(41,50,26,-43,86)),solid(rect(77,44,20,12,6))],7,0),
  'sound-off': [...behind(slashGap,...volume),line(slash)],
  clock: [glass(circle(50,50,39)),line('M50 27V51L68 62' + arc(50,50,39,90,90) + arc(50,50,39,270,90))],
  capture: [line(corner), glass(circle(50,50,25)), solid(circle(50,50,13))],
};

// 도구 id는 키의 이름과 독립적이다. 같은 물건은 같은 원본을 가리킨다.
export const auxiliary: Family = {
  railMic: voice,
  library: [
    solid(rect(7,7,36,36,11) + rect(57,57,36,36,11)),
    glass(rect(58,8,34,34,10) + rect(8,58,34,34,10)),
  ],
  edit: shift([
    ...behind(poly([[79,-6],[106,21],[52,75],[18,82],[25,48]], [10,10,6,7,6]), glass(rect(4,12,84,84,19))),
    solid(pen + 'M68 13L72 9L91 28L87 32Z'),
  ],-1,1),
  settings: [
    ...behind(circle(66,26,21) + circle(34,74,21),glass(rect(1,19,98,14,7) + rect(1,67,98,14,7))),
    solid(circle(66,26,16) + circle(34,74,16)),
  ],
  micOff: [...behind('M-12 -12L112 112L112 88L12 -12Z',...voice),line('M22 10L94 82')],
  micUnknown: [
    solid(rect(23,9,28,52,14) + circle(83,75,6)),
    line('M8 50C8 84 66 84 66 50M37 77V99M23 99H51M68 32C68 13 98 13 98 32C98 47 83 44 83 57'),
  ],
};
