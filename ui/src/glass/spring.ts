/**
 * 감쇠 진동을 닫힌 식으로 푼다. 프레임 사이가 고르지 않거나 길게 비어도 같은 자리에 닿는다.
 * response는 한 번 흔들리는 데 걸리는 초, damping 1은 넘침이 없다.
 */
export class Spring {
  x: number;
  v = 0;
  to: number;
  constructor(x: number) { this.x = this.to = x; }

  snap(x = this.to) { this.x = this.to = x; this.v = 0; }

  /** 아직 움직이고 있으면 true. rest는 멈췄다고 볼 거리다. */
  step(dt: number, response: number, damping: number, rest = .002): boolean {
    const d = this.x - this.to;
    if (d === 0 && this.v === 0) return false;
    const w = 2 * Math.PI / response;
    if (damping < 1) {
      const z = damping * w, q = w * Math.sqrt(1 - damping * damping);
      const e = Math.exp(-z * dt), c = Math.cos(q * dt), s = Math.sin(q * dt) / q;
      this.x = this.to + e * (d * c + (this.v + z * d) * s);
      this.v = e * (this.v * c - (z * this.v + w * w * d) * s);
    } else {
      const e = Math.exp(-w * dt), k = this.v + w * d;
      this.x = this.to + e * (d + k * dt);
      this.v = e * (this.v - w * k * dt);
    }
    if (Math.abs(this.x - this.to) > rest || Math.abs(this.v) > rest * 12) return true;
    this.snap();
    return false;
  }
}
