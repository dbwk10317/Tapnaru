/** 앱이 준 그림. 태블릿의 화면과 컴퓨터의 창이 함께 쓴다. */
export type Ink = 'black' | 'white' | '';

/** 앱 그림이 없을 때만 쓴다. 이름이 같으면 보관함과 홈에서 같은 글자와 색을 쓴다. */
export function monogram(name: string) {
  const text = name.normalize('NFC').trim();
  const words = text.match(/[\p{L}\p{N}]+/gu) ?? [];
  const initials = words.slice(0, 2).map(w => [...w][0]!).join('');
  const letters = /^[a-z0-9]{1,2}$/i.test(initials) ? initials.toUpperCase() : [...initials][0] ?? '·';
  let hue = 0;
  for (const c of text) hue = (hue * 31 + c.codePointAt(0)!) >>> 0;
  return { letters, tone: hue % 6 };
}

const SIDE = 24;
let board: CanvasRenderingContext2D | null = null;
/** 그림을 24×24로 줄여 읽는다. */
export function dots(img: HTMLImageElement) {
  board ??= Object.assign(document.createElement('canvas'), { width: SIDE, height: SIDE }).getContext('2d', { willReadFrequently: true })!;
  board.clearRect(0, 0, SIDE, SIDE);
  board.drawImage(img, 0, 0, SIDE, SIDE);
  return board.getImageData(0, 0, SIDE, SIDE).data;
}
/**
 * 검은 선이나 흰 선으로만 된 그림인가. 이런 그림은 어두운 유리나 밝은 유리에 묻힌다.
 * 실제 앱 81개에서 이런 그림은 다른 색이 0%였고, 검은 판에 그린 그림과 흰 종이 그림은 4%를 넘었다.
 */
export function inkOf(rgba: ArrayLike<number>): Ink {
  let all = 0, black = 0, white = 0;
  for (let i = 0; i < rgba.length; i += 4) {
    const r = rgba[i]!, g = rgba[i + 1]!, b = rgba[i + 2]!, a = rgba[i + 3]!;
    all += a;
    if (Math.max(r, g, b) <= 90) black += a;
    if (Math.min(r, g, b) >= 180) white += a;
  }
  return !all ? '' : black >= all * .98 ? 'black' : white >= all * .98 ? 'white' : '';
}

const inks = new Map<string, Ink>();
/** 어떤 그림인지는 처음 읽혔을 때 한 번만 본다. 묻히는 화면에서 밝기를 뒤집는 일은 base.css가 한다. */
export function appPicture(cls: string, uri: string, lost: () => void) {
  const img = document.createElement('img');
  img.className = cls;
  img.alt = '';
  img.onerror = lost;
  const known = inks.get(uri);
  if (known) img.dataset.ink = known;
  if (known === undefined) img.onload = () => {
    if (inks.size > 500) inks.clear();
    const ink = inkOf(dots(img));
    inks.set(uri, ink);
    if (ink) img.dataset.ink = ink;
  };
  img.src = uri;
  return img;
}
