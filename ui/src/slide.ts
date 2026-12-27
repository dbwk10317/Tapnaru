/**
 * 한 방향으로 밀어 정하는 값. 손가락이 움직인 거리를 값의 변화로 바꾼다. DOM과 시계를 모른다.
 *
 *  - 잡는 것만으로는 값이 변하지 않는다. 움직인 만큼만 더하고 뺀다. 잘못 스친 손이 음량을 튀게 하지 않는다.
 *  - 막대의 길이만큼 밀면 0에서 100까지 간다. 채워진 끝이 손가락과 같은 거리를 움직인다.
 *  - 손끝이 떨리는 정도(slop)는 움직임으로 보지 않는다. 그만큼을 넘은 자리에서 새로 재므로 값이 건너뛰지 않는다. 떠나는 값도
 *    그때의 값(from)이다. 얹혀 있는 동안 바뀌었을 수 있다.
 *  - 끝에 닿은 뒤 더 민 만큼은 값에 쌓이지 않는다. 되돌리면 바로 움직인다.
 *  - 더 민 거리는 stretch로 알려 준다. 멀리 밀수록 덜 늘어난다. 끝이라는 사실이 손에 느껴지게 하는 데만 쓴다.
 */

export const SLIDE = {
  slop: 4,       // px
  give: 10,      // 늘어나는 거리는 이 값(px)에 가까워질 뿐 넘지 않는다
  soft: 0.55,    // 늘어나기 시작할 때 손가락을 따라가는 비율
  reach: 60,     // 이만큼(px) 넘친 뒤로는 더 늘어나지 않는다. 되돌릴 때도 이 거리 안에서 다 줄어든다
} as const;

export class Slide {
  private at = 0;
  private length = 1;
  private value = 0;
  private over = 0;
  private held = false;
  /** 떨림을 넘어 정말로 끌고 있는가 */
  moving = false;

  /** 손이 닿았다. at은 막대 방향의 자리(px), length는 0에서 100까지의 길이(px) */
  begin(at: number, length: number): void {
    this.at = at;
    this.length = Math.max(1, length);
    this.over = 0;
    this.held = Number.isFinite(at) && Number.isFinite(length);
    this.moving = false;
  }

  /** 손이 움직였다. 지금 값(0~100, 소수)을 돌려준다. 아직 떨림 안이거나 잡지 않았으면 null */
  move(to: number, from: number): number | null {
    if (!this.held || !Number.isFinite(to)) return null;
    if (!this.moving) {
      if (Math.abs(to - this.at) < SLIDE.slop) return null;
      this.moving = true;
      this.at = to;
      return this.value = from;
    }
    const step = to - this.at;
    this.at = to;
    // 넘친 거리는 되돌리는 만큼 줄어든다. 값은 그동안에도 함께 움직인다.
    if (this.over * step < 0) this.over = Math.sign(this.over) * Math.max(0, Math.abs(this.over) - Math.abs(step));
    const next = this.value + step / this.length * 100;
    this.value = Math.min(100, Math.max(0, next));
    this.over = Math.min(SLIDE.reach, Math.max(-SLIDE.reach, this.over + (next - this.value) * this.length / 100));
    return this.value;
  }

  end(): void {
    this.held = this.moving = false;
    this.over = 0;
  }

  /** 끝에서 막대를 늘려 보일 거리(px). 100쪽이면 양수, 0쪽이면 음수, 끝이 아니면 0 */
  get stretch(): number {
    const { give, soft } = SLIDE, d = Math.abs(this.over);
    return Math.sign(this.over) * give * (1 - 1 / (d * soft / give + 1));
  }
}
