/**
 * 음량처럼 끌어서 정하는 값.
 *
 *  - 화면에는 끄는 동안 손가락의 값을, 그 밖에는 컴퓨터에서 읽은 값만 보여 준다. 얹혀만 있는 손은 아직 끄는 것이 아니다.
 *    그동안 컴퓨터에서 바뀐 값을 그대로 보이고, 움직이기 시작하면 그때 보이던 값에서 떠난다.
 *  - 보내는 간격은 33ms 이상이고 언제나 가장 최근 값만 보낸다. 손을 떼면 마지막 값을 final로 보낸다.
 *  - 손이 닿아 있는 동안 대상(token)이 바뀌면 그 자리에서 취소한다. 새 대상에는 아무것도 보내지 않는다.
 *  - 읽은 값이 없으면(null) 끌 수 없다. 이전 숫자를 남기지 않는다.
 */

export interface DragView {
  value: number | null;
  dragging: boolean;
  /** 손을 뗀 뒤 컴퓨터의 확인을 기다리는 중 */
  settling: boolean;
}

export const DRAG_INTERVAL_MS = 33;
export const DRAG_CONFIRM_MS = 600;   // 이 안에 확인이 없으면 마지막으로 읽은 값으로 돌아간다

export class DragValue {
  private token: string | null = null;
  private actual: number | null = null;
  /** 닿아 있는 손. value는 끌기 시작하기 전에는 null이다. start는 떠난 값, sent는 컴퓨터가 알고 있는 값, told는 한 번이라도 보냈는지 */
  private held: { token: string; value: number | null; start: number; sent: number; sentAt: number; told: boolean } | null = null;
  private waiting: { token: string; value: number; until: number } | null = null;

  private readonly send: (token: string, value: number, final: boolean) => void;

  constructor(send: (token: string, value: number, final: boolean) => void) { this.send = send; }

  /** 엔진이 보낸 상태. 끄는 도중 대상이 바뀌면 true를 돌려준다(취소됨). */
  sync(token: string, actual: number | null): boolean {
    const cancelled = this.held !== null && (this.held.token !== token || actual === null);
    if (cancelled) this.held = null;
    if (this.waiting && (this.waiting.token !== token || actual === null || actual === this.waiting.value)) this.waiting = null;
    this.token = token;
    this.actual = actual;
    return cancelled;
  }

  /** 손이 닿았다. 끌 수 없으면 false */
  begin(): boolean {
    if (this.token === null || this.actual === null) return false;
    this.held = { token: this.token, value: null, start: 0, sent: 0, sentAt: Number.NEGATIVE_INFINITY, told: false };
    return true;
  }

  drag(value: number, now: number): void {
    const h = this.held;
    if (!h || !Number.isFinite(value)) return;
    // 방금 놓은 값의 확인이 오기 전에 다시 끌어도 그 값에서 이어 간다.
    if (h.value === null) h.start = h.sent = this.view().value!;
    h.value = Math.round(Math.min(100, Math.max(0, value)));
    this.flush(now);
  }

  /** 밀린 값을 보낸다. nextDeadline()에 맞춰 부른다. 손을 뗀 뒤 확인이 없으면 기다림을 끝낸다. */
  flush(now: number): void {
    const h = this.held;
    if (h && h.value !== null && h.value !== h.sent && now >= h.sentAt + DRAG_INTERVAL_MS) {
      h.sent = h.value;
      h.sentAt = now;
      h.told = true;
      this.send(h.token, h.value, false);
    }
    if (this.waiting && now >= this.waiting.until) this.waiting = null;
  }

  /** 손을 뗐다. 아무것도 보내지 않았고 처음 값 그대로면 보낼 것이 없다. 그 사이 컴퓨터에서 바뀐 값도 건드리지 않는다. */
  end(now: number): void {
    const h = this.held;
    this.held = null;
    if (!h || h.value === null || (!h.told && h.value === h.start)) return;
    this.send(h.token, h.value, true);
    this.waiting = { token: h.token, value: h.value, until: now + DRAG_CONFIRM_MS };
  }

  /** 운영체제가 접촉을 거뒀다. 마지막으로 보낸 값이 그대로 남는다. 더 보내지 않는다. */
  cancel(now: number): void {
    const h = this.held;
    this.held = null;
    if (h?.told) this.waiting = { token: h.token, value: h.sent, until: now + DRAG_CONFIRM_MS };
  }

  nextDeadline(): number | null {
    const h = this.held;
    if (h && h.value !== null && h.value !== h.sent) return h.sentAt + DRAG_INTERVAL_MS;
    return this.waiting?.until ?? null;
  }

  view(): DragView {
    const dragging = this.held !== null, moved = this.held?.value ?? null;
    if (moved !== null) return { value: moved, dragging, settling: false };
    return { value: this.waiting?.value ?? this.actual, dragging, settling: this.waiting !== null };
  }
}
