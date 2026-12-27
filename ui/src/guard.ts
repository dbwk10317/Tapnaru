/**
 * 접촉 판정기.
 *
 * 손가락이 닿은 순간의 대상과 뗀 순간의 대상이 같을 때만 실행을 허락한다.
 * DOM과 시계를 모르는 순수 상태 기계다. 화면 코드는 사건을 넘기고 돌려받은 결과만 그린다.
 *
 * 지키는 규칙
 *  1. 접촉이 시작된 뒤 그 칸의 token이 바뀌면 접촉은 끝까지 무효다. 새 배열의 같은 자리로 넘기지 않는다.
 *  2. 배열이 바뀌어 뜻(meaning)이 달라진 칸은 손이 쉰 뒤에 연다. 뗀 뒤 restMs가 지나고, 다음 연타가 왔어야 할
 *     시각도 넘겨야 한다. 두드리던 간격을 모르면 firstRestMs로 본다. 마지막 누름에서 maxRestMs가 지나면 언제나 연다.
 *     손이 쉬고 있었더라도 바뀐 직후 reactMs 동안의 접촉은 새 이름을 보고 누른 것일 수 없으므로 받지 않는다.
 *     시각은 손이 닿은 때로 센다. 칸을 연 뒤에 그보다 먼저 닿은 손이 늦게 전해지면 칸을 다시 닫고 받지 않는다.
 *     사용자가 태블릿에서 직접 넘긴 배열(asked)은 이 반응 시간을 기다리지 않는다.
 *  3. 뜻이 같은 칸은 배열이 바뀌어도 계속 열려 있다. (모든 모드에서 같은 자리에 둔 되돌리기)
 *  4. 키 영역에서 살아 있는 접촉은 한 번에 하나다. 둘째 손가락은 기다리지 않고 버린다.
 *  5. 칸 밖으로 나간 접촉은 돌아와도 무효다.
 *  6. 손바닥은 떼어도 실행하지 않고, 다른 접촉을 막지도 않는다. 크기로 알아본 것(palm.ts)과 palmMs 넘게 얹혀 있는 것이다.
 *  7. 길게 누르기와 되풀이는 그 순간 화면에 닿은 것이 그 손가락뿐일 때만 실행한다. 얹힌 손은 여러 점으로 나뉘어 닿는다.
 *     palmMs 넘게 얹혀 있는 손끝은 세지 않는다. 태블릿을 잡은 손가락일 수 있다. 크기로 알아본 손바닥은 언제나 센다.
 *  8. 두 번 누르기는 첫 누름을 뗀 뒤 doubleMs 안에 닿은 것이다. 닿을 때 이미 둘째이므로 늦게 떼어도 둘째다. 둘째가 누름이 되지
 *     못하면 첫 누름만 실행한다.
 *  9. 판정이 어긋나면 언제나 실행하지 않는 쪽을 고른다.
 */

export interface GuardSlot {
  cell: number;
  token: string;
  meaning: string;
  enabled: boolean;                       // state === 'ready'
  gesture: 'tap' | 'hold';
  hold: 'none' | 'secondary' | 'repeat';
  double: boolean;
}

export type GuardGesture = 'tap' | 'hold' | 'double' | 'repeat';

export type GuardEvent =
  | { kind: 'fire'; cell: number; token: string; gesture: GuardGesture }
  | { kind: 'cancel'; cell: number; why: CancelReason }
  | { kind: 'confirm'; cell: number }     // 길게 눌러야 하는 키를 키보드로 눌렀다. 한 번 더 누르면 실행한다
  | { kind: 'open'; cells: number[] }     // 기다리던 칸이 열렸다
  | { kind: 'shut'; cells: number[] };    // 열리기 전에 닿은 손이 늦게 전해져 다시 닫혔다

export type CancelReason =
  | 'disabled'    // 잠긴 칸을 눌렀다
  | 'settling'    // 뜻이 막 바뀐 칸을 눌렀다
  | 'pending'     // 새 배열을 준비하는 중
  | 'busy'        // 다른 손가락이 이미 누르고 있다
  | 'left'        // 칸 밖으로 나갔다
  | 'changed'     // 누르는 동안 대상이 바뀌었다
  | 'short'       // 길게 눌러야 하는 키를 짧게 눌렀다
  | 'long'        // 너무 오래 얹혀 있었다
  | 'palm'        // 누르는 동안 손바닥만큼 커졌다
  | 'crowd'       // 길게 누르는 동안 다른 곳에도 손이 닿았다
  | 'system';     // 운영체제가 접촉을 거뒀다

export interface GuardOptions {
  restMs: number;       // 뗀 뒤 쉬어야 하는 최소 시간
  firstRestMs: number;  // 두드리던 간격을 모를 때(직전에 한 번만 눌렀을 때) 누른 시각부터 기다리는 시간
  maxRestMs: number;    // 느린 연타에 맞춰 늘어나는 상한. 누른 시각부터 센다.
  reactMs: number;      // 배열이 바뀐 직후 사람이 새 이름에 반응할 수 없는 시간
  palmMs: number;
  holdMs: number;
  doubleMs: number;
  repeatEveryMs: number;
  repeatMaxMs: number;  // 반복은 여기서 멈춘다. 더 하려면 다시 누른다.
  confirmMs: number;    // 키보드로 길게 누르기를 대신할 때 두 번째 누름을 기다리는 시간
}

export const GUARD_DEFAULTS: Readonly<GuardOptions> = {
  restMs: 300, firstRestMs: 450, maxRestMs: 600, reactMs: 280, palmMs: 1500,
  holdMs: 500, doubleMs: 280, repeatEveryMs: 90, repeatMaxMs: 10_000, confirmMs: 4000,
};

const CADENCE = 1.5;    // 두드리던 간격의 이만큼 비면 멈춘 것으로 본다

export type CellPhase = 'ready' | 'settling' | 'disabled';

interface Contact {
  id: number;
  cell: number;
  token: string;
  downAt: number;
  gesture: 'tap' | 'hold';
  hold: 'none' | 'secondary' | 'repeat';
  doubt: boolean;                 // 길게 누르기로 보기에는 크다
  fired: boolean;                 // 길게 누르기나 반복이 이미 실행됐다
  second: boolean;                // 두 번 누르기의 둘째다. 첫 누름은 이 접촉이 끝날 때 함께 정한다
  nextRepeatAt: number | null;
}

interface FirstTap { cell: number; token: string; expiresAt: number }

export class TouchGuard {
  private readonly opt: GuardOptions;
  private slots = new Map<number, GuardSlot>();
  private settling = new Map<number, number>();   // cell → 이 시각 전에는 열지 않는다
  private opened = new Map<number, number>();     // cell → 열린 시각
  private pending = false;
  private live: Contact | null = null;            // 실행될 수 있는 유일한 접촉
  private idle = new Map<number, number>();       // 무효가 된 채 남아 있는 접촉 → 무효가 된 시각
  private beside = new Map<number, number>();     // 키가 아닌 곳에 닿아 있는 접촉 → 닿은 시각
  private palms = new Set<number>();              // 크기로 알아본 손바닥
  private lastTouchAt = Number.NEGATIVE_INFINITY;
  private lastDownAt = Number.NEGATIVE_INFINITY;
  private interval = Number.POSITIVE_INFINITY;    // 마지막 두 접촉 사이의 간격
  private firstTap: FirstTap | null = null;
  private armed: { token: string; until: number } | null = null;

  constructor(options: Partial<GuardOptions> = {}) {
    this.opt = { ...GUARD_DEFAULTS, ...options };
  }

  /**
   * 새 배열을 한 번에 적용한다. pending이면 키는 새 접촉을 받지 않는다.
   * asked는 사용자가 태블릿에서 모드나 쪽을 넘겨 생긴 배열인지(Deck.cause === 'asked'). 처음 그리는 배열은 언제 넘긴 것이든 방금 나타났다.
   */
  layout(next: readonly GuardSlot[], pending: boolean, now: number, asked = false): GuardEvent[] {
    const out: GuardEvent[] = [];
    const incoming = new Map(next.map((s) => [s.cell, s])), mine = asked && this.slots.size > 0;
    for (const [cell, slot] of incoming) {
      // 처음 나타난 칸도 뜻이 바뀐 칸이다. 빈 화면에 배열이 뜨는 순간의 접촉을 막는다.
      if (this.slots.get(cell)?.meaning === slot.meaning) continue;
      this.settling.set(cell, mine ? now : now + this.opt.reactMs);
      this.opened.delete(cell);                       // 앞의 뜻으로 열린 때다. 늦게 전해진 손이 이것으로 새 칸을 앞당겨 열지 않는다
    }
    this.slots = incoming;
    this.pending = pending;

    const c = this.live;
    if (c && !this.stillValid(c.cell, c.token)) this.drop(c, 'changed', now, out);
    const f = this.firstTap;
    if (f && !this.stillValid(f.cell, f.token)) {
      this.firstTap = null;
      out.push({ kind: 'cancel', cell: f.cell, why: 'changed' });
    }
    return out;
  }

  /** 화면 어딘가에 닿았다. 키에 닿은 것이면 뒤이어 down을 부른다. */
  touch(id: number, now: number): void {
    if (this.live?.id !== id && !this.idle.has(id) && !this.palms.has(id)) this.beside.set(id, now);
  }

  /** 크기가 손바닥이다. 뗄 때까지 없는 것으로 친다. 길게 누르기만 막는다. */
  palm(id: number, now: number): GuardEvent[] {
    const out: GuardEvent[] = [], c = this.live;
    if (c?.id === id) this.drop(c, 'palm', now, out);
    this.idle.delete(id); this.beside.delete(id);
    this.palms.add(id);
    out.push(...this.tick(now));
    return out;
  }

  /** 화면에서 떠났다. */
  leave(id: number): void { this.beside.delete(id); this.palms.delete(id); }

  /** 화면에 닿은 손이 하나도 없다. 떼었다는 소식을 놓친 접촉이 남아 길게 누르기나 새 배열을 막지 않게 한다. */
  lifted(): void { for (const all of [this.idle, this.beside, this.palms]) all.clear(); }

  /** doubt는 손가락치고는 큰 접촉인지. 짧은 누름은 받고 길게 누르기로는 보지 않는다. */
  down(id: number, cell: number, now: number, doubt = false): GuardEvent[] {
    const out = this.tick(now);
    if (this.live?.id === id || this.idle.has(id) || this.palms.has(id)) return out;     // 같은 접촉의 중복 통지와 손바닥
    this.shut(now, out);
    this.beside.delete(id);
    this.interval = now - this.lastDownAt;
    this.lastDownAt = now;
    this.lastTouchAt = now;
    this.disarm(cell);

    const why = this.live ? 'busy' : this.refusal(cell);
    if (why) {
      this.idle.set(id, now);
      out.push({ kind: 'cancel', cell, why });
      return out;
    }
    // 두 번 누르기를 기다리던 다른 키는 한 번 누른 것으로 확정한다.
    const second = this.firstTap?.cell === cell;
    if (second) this.firstTap = null; else if (this.firstTap) this.settleFirstTap(out);
    const slot = this.slots.get(cell)!;
    this.live = {
      id, cell, token: slot.token, downAt: now,
      gesture: slot.gesture, hold: slot.hold, doubt, fired: false, second, nextRepeatAt: null,
    };
    return out;
  }

  /** 손가락이 칸 안에 있는지 알린다. 한 번 나가면 돌아와도 무효다. */
  move(id: number, inside: boolean, now: number, doubt = false): GuardEvent[] {
    if (doubt && this.live?.id === id) this.live.doubt = true;
    const out = this.tick(now);
    if (this.live?.id === id && !inside) this.drop(this.live, 'left', now, out);
    return out;
  }

  up(id: number, inside: boolean, now: number): GuardEvent[] {
    const out = this.tick(now);
    this.leave(id);
    const idleSince = this.idle.get(id);
    if (idleSince !== undefined) {
      this.idle.delete(id);
      if (now - idleSince < this.opt.palmMs) this.lastTouchAt = now;
      return out;
    }
    const c = this.live;
    if (!c || c.id !== id) return out;
    this.live = null;
    this.lastTouchAt = now;
    if (c.fired) return out;
    if (!inside) { this.settleSecond(c, out); out.push({ kind: 'cancel', cell: c.cell, why: 'left' }); return out; }
    if (!this.stillValid(c.cell, c.token)) { out.push({ kind: 'cancel', cell: c.cell, why: 'changed' }); return out; }
    if (c.gesture === 'hold') { out.push({ kind: 'cancel', cell: c.cell, why: 'short' }); return out; }

    if (!c.second && this.slots.get(c.cell)!.double) this.firstTap = { cell: c.cell, token: c.token, expiresAt: now + this.opt.doubleMs };
    else out.push({ kind: 'fire', cell: c.cell, token: c.token, gesture: c.second ? 'double' : 'tap' });
    return out;
  }

  /**
   * 키보드나 화면 읽기 프로그램의 실행. 손가락과 같은 조건을 지난다.
   * 길게 누를 수 없으므로 hold 키는 두 번 눌러 확인한다. 두 번 누르기 보조 동작은 기다리지 않는다.
   * held는 메뉴 키나 화면 읽기 프로그램의 '길게 누르기'다. 길게 누르는 보조 동작이 있을 때만 그것을 실행한다.
   */
  activate(cell: number, now: number, held = false): GuardEvent[] {
    const out = this.tick(now);
    if (held && this.slots.get(cell)?.hold !== 'secondary') return out;
    this.interval = now - this.lastDownAt;
    this.lastDownAt = this.lastTouchAt = now;
    this.disarm(cell);
    const why = this.live ? 'busy' : this.refusal(cell);
    if (why) { out.push({ kind: 'cancel', cell, why }); return out; }
    const { token, gesture } = this.slots.get(cell)!;
    if (held) { this.armed = null; out.push({ kind: 'fire', cell, token, gesture: 'hold' }); return out; }
    const confirmed = this.armed?.token === token && now <= this.armed.until;
    this.armed = gesture === 'hold' && !confirmed ? { token, until: now + this.opt.confirmMs } : null;
    out.push(this.armed ? { kind: 'confirm', cell } : { kind: 'fire', cell, token, gesture });
    return out;
  }

  /**
   * 화면 숨김, 창 포커스 상실(id가 null)이면 모든 접촉과 기다리던 확인을 거둔다.
   * id가 있으면 그 접촉만 거둔다. 상자를 밀기 시작한 손(flow.ts)은 아직 화면에 있다. 떠나면 leave가 온다.
   */
  cancel(id: number | null, now: number): GuardEvent[] {
    const out: GuardEvent[] = [], c = this.live;
    const resting = id === null ? this.idle.size > 0 : this.idle.has(id);
    const held = c !== null && (id === null || c.id === id);
    if (id === null) {
      for (const all of [this.idle, this.beside, this.palms]) all.clear();
      this.firstTap = null; this.armed = null;
    } else if (resting || held) { this.idle.delete(id); this.beside.set(id, now); }
    // 닿아 있던 손이 있을 때만 '방금 만졌다'고 본다. 아니면 창만 오가도 새 배열이 늦게 열린다.
    if (resting || held) this.lastTouchAt = now;
    if (held) {
      this.live = null;
      if (id !== null) this.settleSecond(c, out);
      if (!c.fired || c.nextRepeatAt !== null) out.push({ kind: 'cancel', cell: c.cell, why: 'system' });
    }
    return out;
  }

  /** 두 번 누르기를 기다리던 키를 한 번 누른 것으로 확정한다. 이미 끝난 누름이 뒤이어 여는 판과 함께 사라지지 않게 한다. */
  settle(): GuardEvent[] {
    const out: GuardEvent[] = [];
    if (this.firstTap) this.settleFirstTap(out);
    if (this.live) this.settleSecond(this.live, out);
    return out;
  }

  /** 시간이 흘러 생기는 일을 처리한다. nextDeadline()에 맞춰 부른다. 늦게 불러도 결과는 안전한 쪽이다. */
  tick(now: number): GuardEvent[] {
    const out: GuardEvent[] = [];
    const c = this.live;
    if (c && now >= this.restingAt(c)) {
      this.drop(c, 'long', now, out);
    } else if (c) {
      const wantsHold = c.gesture === 'hold' || c.hold !== 'none';
      const due = c.fired ? c.nextRepeatAt : wantsHold ? c.downAt + this.opt.holdMs : null;
      if (due !== null && now >= due) {
        if (c.doubt || this.crowded(now)) this.drop(c, c.doubt ? 'palm' : 'crowd', now, out);
        else {
          const repeat = c.gesture === 'tap' && c.hold === 'repeat';
          c.fired = true;
          this.armed = null;                           // 손가락으로 끝까지 눌렀다. 자판으로 한 번 더 누르기를 기다리지 않는다
          this.settleSecond(c, out);
          out.push({ kind: 'fire', cell: c.cell, token: c.token, gesture: repeat ? 'repeat' : 'hold' });
          // 밀린 만큼 몰아서 보내지 않는다. 한 번만 보내고 지금부터 다시 센다.
          if (repeat) c.nextRepeatAt = now + this.opt.repeatEveryMs;
        }
      }
    }
    if (this.firstTap && now > this.firstTap.expiresAt) this.settleFirstTap(out);

    if (this.settling.size > 0) {
      const quietAt = this.quietAt();
      const opened: number[] = [];
      for (const [cell, notBefore] of this.settling) {
        if (now >= notBefore && now >= quietAt) { this.settling.delete(cell); this.opened.set(cell, Math.max(notBefore, quietAt)); opened.push(cell); }
      }
      if (opened.length > 0) out.push({ kind: 'open', cells: opened });
    }
    return out;
  }

  /** 다음에 tick을 불러야 하는 시각. 기다릴 일이 없으면 null */
  nextDeadline(): number | null {
    let at = Number.POSITIVE_INFINITY;
    const c = this.live;
    if (c) {
      if ((c.gesture === 'hold' || c.hold !== 'none') && !c.fired) at = Math.min(at, c.downAt + this.opt.holdMs);
      if (c.nextRepeatAt !== null) at = Math.min(at, c.nextRepeatAt);
      at = Math.min(at, this.restingAt(c));
    }
    if (this.firstTap) at = Math.min(at, this.firstTap.expiresAt + 1);
    if (this.settling.size > 0) {
      const quietAt = this.quietAt();
      for (const notBefore of this.settling.values()) at = Math.min(at, Math.max(notBefore, quietAt));
    }
    return Number.isFinite(at) ? at : null;
  }

  phase(cell: number): CellPhase {
    if (!this.slots.get(cell)?.enabled) return 'disabled';
    return this.pending || this.settling.has(cell) ? 'settling' : 'ready';
  }

  /** 지금 유효하게 눌려 있는 칸. 눌린 모양은 이 값으로만 그린다. */
  pressed(): { id: number; cell: number; since: number; holding: boolean } | null {
    const c = this.live;
    return c && { id: c.id, cell: c.cell, since: c.downAt, holding: c.gesture === 'hold' || c.hold !== 'none' };
  }

  private stillValid(cell: number, token: string): boolean {
    const slot = this.slots.get(cell);
    return !this.pending && slot !== undefined && slot.enabled && slot.token === token;
  }

  private refusal(cell: number): CancelReason | null {
    if (!this.slots.get(cell)?.enabled) return 'disabled';
    if (this.pending) return 'pending';
    return this.settling.has(cell) ? 'settling' : null;
  }

  /** 이 손이 닿은 때에 아직 열리지 않았던 칸을 다시 닫는다. 화면이 바쁘면 타이머가 접촉보다 먼저 온다. */
  private shut(now: number, out: GuardEvent[]): void {
    const cells = [...this.opened.keys()].filter((cell) => now < this.opened.get(cell)!);
    for (const cell of cells) { this.settling.set(cell, this.opened.get(cell)!); this.opened.delete(cell); }
    if (cells.length > 0) out.push({ kind: 'shut', cells });
  }

  /** 한 번 더 누르기를 기다리던 키가 아닌 칸을 만지면 그 기다림을 거둔다. */
  private disarm(cell: number): void {
    if (this.armed && this.slots.get(cell)?.token !== this.armed.token) this.armed = null;
  }

  /** 그 손가락 말고도 닿아 있는 것이 있는가 */
  private crowded(now: number): boolean {
    if (this.palms.size > 0) return true;
    for (const all of [this.idle, this.beside]) for (const since of all.values()) if (now - since < this.opt.palmMs) return true;
    return false;
  }

  /** 이 시각까지 떼지 않으면 손바닥이다. */
  private restingAt(c: Contact): number {
    return c.downAt + (c.nextRepeatAt === null ? this.opt.palmMs : this.opt.repeatMaxMs);
  }

  /** 손이 쉬었다고 볼 수 있는 가장 이른 시각. 살아 있는 접촉이 있으면 알 수 없다(무한대). */
  private quietAt(): number {
    if (this.live) return Number.POSITIVE_INFINITY;
    const { restMs, firstRestMs, maxRestMs, palmMs } = this.opt;
    const beat = this.interval > maxRestMs ? firstRestMs : Math.min(this.interval * CADENCE, maxRestMs);
    let at = Math.max(this.lastTouchAt + restMs, this.lastDownAt + beat);
    for (const since of this.idle.values()) at = Math.max(at, since + palmMs);
    return at;
  }

  private drop(c: Contact, why: CancelReason, now: number, out: GuardEvent[]): void {
    this.live = null;
    this.idle.set(c.id, now);
    if (why !== 'changed') this.settleSecond(c, out);
    if (!c.fired || c.nextRepeatAt !== null) out.push({ kind: 'cancel', cell: c.cell, why });
  }

  /** 둘째가 누름이 되지 못했다. 이미 끝난 첫 누름은 한 번 누른 것이다. */
  private settleSecond(c: Contact, out: GuardEvent[]): void {
    if (!c.second) return;
    c.second = false;
    out.push({ kind: 'fire', cell: c.cell, token: c.token, gesture: 'tap' });
  }

  private settleFirstTap(out: GuardEvent[]): void {
    const f = this.firstTap!;
    this.firstTap = null;
    out.push({ kind: 'fire', cell: f.cell, token: f.token, gesture: 'tap' });
  }
}
