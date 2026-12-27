import { behind, circle, edge, glass, line, mirror, poly, rect, shift, solid, type Family } from './form.ts';
import { arc, arrow, bubble, clip, panel, playhead, triangle, wave } from './parts.ts';

const tracks = (y:number) => rect(7,y,86,16,8);
const speech = 'M23 43V47M36 35V55M50 24V66M64 31V59M77 40V50';
const pair = glass(rect(1,12,43,52,10)+rect(56,12,43,52,10));
const mark = (x:number) => `M${x} 42L${x+9} 51L${x} 60`;
const scene = (x:number) => rect(x,16,43,68,10);
const hill = solid(poly([[8,61],[19,41],[29,56],[37,49],[37,75],[8,75]],4));

export const editing: Family = {
  extend: shift([
    glass(clip(2,29,74,46)),
    solid(clip(10,36,23,32)),line(arrow(65,52,0,22,13)),
    ...shift([solid(playhead)],36,-3),
  ], -5, 3),
  gap: [
    glass(clip(1,25,20,50)+clip(79,25,20,50)),
    line('M32 19V81M68 19V81M46 25H54M46 75H54'),
  ],
  'range-select': [
    ...behind(rect(17,5,18,90,9)+rect(65,5,18,90,9),
      glass(clip(1,26,98,48)),solid(rect(36,35,28,30,6))),
    line('M38 14H26V86H38M62 14H74V86H62'),
  ],
  'speed-blade': shift([
    ...behind('M49 3H69L51 97H31Z',glass(clip(1,23,98,56)),line(mark(19)+mark(67)+mark(82))),
    line('M58 8L42 92'),
  ], -2, -1),
  retime: shift([
    glass(clip(4,67,92,26)),
    solid(rect(13,76,36,8,4)+rect(55,76,13,8,4)+rect(74,76,9,8,4)),
    line(arc(50,49,37,180,180)+'M50 49L65 33'),solid(circle(50,49,8)),
  ], 0, -3),
  subtitles: shift([
    glass(panel),
    line('M23 52H77M19 70H41M55 70H81'),
  ], 0, -3),
  'color-match': shift([
    ...behind(circle(50,34,18),glass(scene(1)+scene(56)),
      hill,...mirror([hill])),
    solid(circle(50,34,13)),
  ], 0, -2),
  solo: [
    glass(tracks(7)+tracks(77)),
    line('M5 50H26L37 36L48 66L60 31L71 50H95'),
  ],
  'audio-expand': shift([
    glass(clip(3,8,64,38)),
    solid(triangle(26,27,22,23)),
    line('M8 70V78M21 61V87M34 54V94M47 63V85M60 68V80'+arrow(85,76,90,54,13)),
  ], 3, -3),
  crossfade: [
    glass(rect(6,32,10,36,5)+rect(22,40,10,20,5)+rect(68,40,10,20,5)+rect(84,32,10,36,5)),
    line('M6 17C46 17 54 83 94 83M6 83C46 83 54 17 94 17'),
  ],
  dialogue: shift([glass(bubble),line(speech)], 0, 5),
  'studio-mode': shift([
    pair, edge('M2 28H43M57 28H98'),
    solid(circle(68,20,5)+triangle(16,45,17,20)+rect(66,36,23,19,4)),
    line(arrow(72,86,0,44,13)),
  ], -4, 0),
  'desktop-audio': [
    glass(rect(2,9,96,68,12)),
    line(wave + 'M50 85V93M30 93H70'),
  ],
};
