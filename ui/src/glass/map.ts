/** 빛의 지도: 빨강이 윗자리, 초록이 아랫자리인 그림을 0~1의 빛과 그 축소판들로 푼다. */
export interface LightMap { w: number; h: number; levels: Float32Array<ArrayBuffer>[] }

/** 한 바이트라도 색 관리나 손실 압축을 거치면 파랑이 0이 아니게 된다. 그런 그림은 쓰지 않는다. */
export function unpack(rgba: Uint8ClampedArray, w: number, h: number): LightMap {
  const base = new Float32Array(w * h);
  let stain = 0;
  for (let i = 0, p = 0; i < base.length; i++, p += 4) {
    base[i] = (rgba[p]! * 256 + rgba[p + 1]!) / 65535;
    stain |= rgba[p + 2]!;
  }
  if (stain) throw new Error('light map was altered');
  const levels = [base];
  for (let pw = w, ph = h, from = base; pw > 1 || ph > 1;) {
    const nw = Math.max(1, pw >> 1), nh = Math.max(1, ph >> 1), to = new Float32Array(nw * nh);
    const right = pw > 1 ? 1 : 0, down = ph > 1 ? pw : 0;
    for (let y = 0; y < nh; y++) {
      let s = y * (ph > 1 ? 2 : 1) * pw;
      for (let x = 0, d = y * nw; x < nw; x++, s += right + 1)
        to[d + x] = (from[s]! + from[s + right]! + from[s + down]! + from[s + down + right]!) * .25;
    }
    levels.push(to);
    pw = nw; ph = nh; from = to;
  }
  return { w, h, levels };
}

export async function loadMap(): Promise<LightMap> {
  const img = new Image();
  img.src = 'glass/light.webp';
  await img.decode();
  const canvas = document.createElement('canvas');
  const w = canvas.width = img.naturalWidth, h = canvas.height = img.naturalHeight;
  const c = canvas.getContext('2d', { willReadFrequently: true })!;
  c.drawImage(img, 0, 0);
  return unpack(c.getImageData(0, 0, w, h).data, w, h);
}
