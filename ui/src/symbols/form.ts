// 72 CSS px × 1.5. 태블릿의 실제 한 픽셀을 1로 둔다.
export const board = '-4 -4 108 108';
export const inks = ['light', 'pane', 'edge', 'sheen'] as const;
export type Part = readonly [ink: typeof inks[number], d: string, width?: number, cut?: string];
export type Model = readonly Part[];
export type Family = Record<string, Model>;
export type Point = readonly [number, number];

export const solid = (d: string): Part => ['light', d];
export const line = (d: string): Part => ['light', d, 8];
export const glass = (d: string): Part => ['pane', d];
export const edge = (d: string): Part => ['edge', d];
export const sheen = (d: string): Part => ['sheen', d];

// 뒤쪽 조각만 자른다. 잘린 자리에는 유리 테가 생기지 않는다.
export const behind = (hole: string, ...parts: Part[]): Model =>
  parts.map(([ink, d, width]) => [ink, d, width, hole]);

export const round = (x: number) => Math.round(x * 100) / 100;
export const point = (x: number, y: number) => `${round(x)} ${round(y)}`;
export function rect(x: number, y: number, w: number, h: number, r: number) {
  const a = x + w, b = y + h, t = round(r * .447715);
  return `M${x+r} ${y}H${a-r}C${round(a-t)} ${y} ${a} ${round(y+t)} ${a} ${y+r}V${b-r}C${a} ${round(b-t)} ${round(a-t)} ${b} ${a-r} ${b}H${x+r}C${round(x+t)} ${b} ${x} ${round(b-t)} ${x} ${b-r}V${y+r}C${x} ${round(y+t)} ${round(x+t)} ${y} ${x+r} ${y}Z`;
}
export function circle(x: number, y: number, r: number) {
  const t = round(r * .552285);
  return `M${x-r} ${y}C${x-r} ${round(y-t)} ${round(x-t)} ${y-r} ${x} ${y-r}S${x+r} ${round(y-t)} ${x+r} ${y}S${round(x+t)} ${y+r} ${x} ${y+r}S${x-r} ${round(y+t)} ${x-r} ${y}Z`;
}
export const cross = (x: number, y: number, r: number) => `M${x-r} ${y}H${x+r}M${x} ${y-r}V${y+r}`;

// 각의 양쪽에서 같은 길이만큼 물러난 두 접점을 잇는다.
export function poly(points: Point[], radius: number | readonly number[] = 8) {
  const n = points.length;
  return points.map(([x, y], i) => {
    const [ax, ay] = points[(i+n-1)%n]!, [bx, by] = points[(i+1)%n]!;
    const a = Math.hypot(ax-x, ay-y), b = Math.hypot(bx-x, by-y);
    const cos = ((ax-x)*(bx-x) + (ay-y)*(by-y))/(a*b);
    const r = typeof radius === 'number' ? radius : radius[i]!;
    const t = Math.min(a*.48, b*.48, r * Math.sqrt((1+cos)/(1-cos)));
    return (i ? 'L' : 'M') + point(x+(ax-x)*t/a, y+(ay-y)*t/a) + 'Q' + point(x,y) + ' ' +
      point(x+(bx-x)*t/b, y+(by-y)*t/b);
  }).join('') + 'Z';
}

// 좌표를 한 번만 옮겨 원본을 만든다. SVG 인스턴스에는 변환이 없다.
function project(model: Model, fx: (v: number) => number, fy: (v: number) => number): Model {
  function path(d: string) {
    let op = '', i = 0;
    return d.replace(/[A-Z]|-?\d+(?:\.\d+)?/g, v => {
      if (/[A-Z]/.test(v)) { op = v; i = 0; return v; }
      const x = op === 'H' || (op !== 'V' && i++ % 2 === 0);
      return String(round((x ? fx : fy)(Number(v))));
    });
  }
  return model.map(([ink, d, w, cut]) => [ink, path(d), w, cut && path(cut)]);
}
export const mirror = (model: Model) => project(model, x => 100-x, y => y);
export const shift = (model: Model, dx: number, dy: number) => project(model, x => x+dx, y => y+dy);
