/**
 * 앱 키 12칸의 손가락 입력. guard.ts의 판정을 DOM에 잇는다.
 *
 * 화면 코드가 지킬 것
 *  - 칸 요소에 data-cell="1"~"12"를 붙인다. 요소의 테두리 상자가 곧 누르는 영역이다.
 *  - 배열을 그린 직후 같은 프레임에서 layout(deck)을 부른다. 칸의 크기나 위치가 바뀌면 measure()를 부른다. 누르고 있는 손가락 밑에서
 *    칸이 옮겨 갔으면 그 누름을 거둔다. 어느 칸에 닿았는지는 닿을 때마다 새로 잰다.
 *  - 눌린 모양은 data-pressed, 기다리는 모양은 data-phase로만 그린다. 이 두 속성은 여기서만 바꾼다.
 *  - meta.explore가 바뀌면 setExplored()를 부른다.
 *
 * data-pressed="tap" | "hold"            hold는 길게 누르기가 있는 칸. 진행 표시는 --hold-ms 동안 채운다.
 * data-phase="ready" | "settling" | "disabled"
 */

import type { Deck } from '../../contract/deck-ui.ts';
import { GUARD_DEFAULTS, TouchGuard, type CancelReason, type GuardEvent, type GuardGesture } from './guard.ts';
import { look } from './palm.ts';
import { reaches } from './finger.ts';
import { DRIFT, stopping, whenPulled } from './flow.ts';
import { readyAt, seen, whenFresh } from './fresh.ts';
import { echoes, pressed } from './tap.ts';

export interface KeyInputHandlers {
  /** 실행이 확정됐다. 이 안에서 press 의도를 보낸다. */
  fire(cell: number, token: string, gesture: GuardGesture): void;
  /** 접촉이 취소됐다. disabled면 잠긴 이유를 보여 줄 때다. */
  cancel(cell: number, why: CancelReason): void;
  /** 길게 눌러야 하는 키를 키보드나 화면 읽기 프로그램으로 눌렀다. '한 번 더 누르면 실행'을 알린다. */
  confirm(cell: number): void;
  /** 손가락이 유효한 칸에 닿았다. 진동·클릭음을 요청할 때다. */
  down(cell: number): void;
}

export class KeyInput {
  private readonly guard = new TouchGuard();
  private readonly stop = new AbortController();
  private cells = new Map<number, { el: HTMLElement; x: number; y: number; r: number; b: number }>();
  private timer = 0;
  private phaseTimer = 0;
  private shown: number | null = null;
  /** 살아 있는 접촉이 닿은 자리와 그때 칸이 있던 자리 */
  private from = { x: 0, y: 0, left: 0, top: 0 };
  private enabled = true;
  private explored = false;

  private readonly root: HTMLElement;
  private readonly on: KeyInputHandlers;

  constructor(root: HTMLElement, on: KeyInputHandlers) {
    this.root = root;
    this.on = on;
    root.style.setProperty('--hold-ms', `${GUARD_DEFAULTS.holdMs}ms`);
    const opt = { signal: this.stop.signal };
    // 독처럼 늦게 도착한 내용이 키를 밀면 배열은 같아도 손은 잠시 거른다.
    // 한 번에 여러 칸이 움직이므로 그리기가 끝난 뒤 묶어서 표시한다.
    let queued = false;
    whenFresh(part => {
      if (queued || !(root.contains(part) || part.contains(root))) return;
      queued = true;
      queueMicrotask(() => {
        queued = false;
        if (!opt.signal.aborted) this.paintPhases();
      });
    }, opt.signal);
    // 길게 누르기는 화면에 닿은 것이 그 손가락뿐일 때만 실행한다. 키가 아닌 곳에 닿은 손도 알아야 한다.
    const first = { capture: true, passive: true, ...opt };
    const judge = (e: PointerEvent) => { if (look(e) === 'palm') this.apply(this.guard.palm(e.pointerId, e.timeStamp)); };
    window.addEventListener('pointerdown', (e) => {
      if (e.pointerType !== 'touch') return;
      if (e.isPrimary) this.guard.lifted();             // 첫 손가락이다. 남아 있는 것은 떼었다는 소식을 놓친 손이다
      this.guard.touch(e.pointerId, e.timeStamp); judge(e);
    }, first);
    window.addEventListener('pointermove', judge, first);
    window.addEventListener('pointerup', (e) => { this.guard.leave(e.pointerId); }, first);
    window.addEventListener('pointercancel', (e) => { this.apply(this.guard.cancel(e.pointerId, e.timeStamp)); this.guard.leave(e.pointerId); }, first);
    // 상자를 미느라 누름을 거둔 손도 뗄 때까지는 화면에 있다.
    whenPulled((id) => this.apply(this.guard.cancel(id, performance.now())));
    root.addEventListener('pointerdown', (e) => this.down(e), opt);
    root.addEventListener('pointermove', (e) => this.move(e), opt);
    root.addEventListener('pointerup', (e) => this.up(e), opt);
    // 메뉴 키와 화면 읽기 프로그램의 '길게 누르기'는 이 사건으로 온다. 손가락과 펜, 마우스 오른쪽 단추의 것은 버린다.
    root.addEventListener('contextmenu', (e) => {
      e.preventDefault();
      if (!/touch|pen/.test((e as PointerEvent).pointerType) && e.button !== 2) this.activate(e, true);
    }, opt);
    // 손가락의 누름은 여기서 끝낸다. 웹 엔진이 뒤이어 만드는 마우스 사건과 click은 답이 오는 길만 막는다.
    root.addEventListener('touchend', (e) => { if (this.enabled && !this.explored && e.cancelable) e.preventDefault(); }, { passive: false, ...opt });
    // 키보드와 화면 읽기 프로그램은 click만 보낸다. 손가락의 click(detail > 0)은 이미 처리했다.
    root.addEventListener('click', (e) => { if (e.detail === 0) this.activate(e); }, opt);
    // 화면 읽기 프로그램은 누를 수 없는 것에 초점이 있으면 그 한가운데를 대신 짚는다. 그 접촉은 어디에도 전하지 않고
    // 초점도 옮기지 않는다. 사용자가 고른 것은 마우스의 누름으로 온다. 두 손가락으로 미는 스크롤은 그대로 된다.
    const swallow = (e: Event) => {
      if (this.explored && (e as PointerEvent).pointerType === 'touch') { e.preventDefault(); e.stopImmediatePropagation(); }
    };
    for (const kind of ['pointerdown', 'click']) document.addEventListener(kind, swallow, { capture: true, ...opt });
    const release = () => this.apply(this.guard.cancel(null, performance.now()));
    window.addEventListener('blur', release, opt);
    document.addEventListener('visibilitychange', () => { if (document.hidden) release(); }, opt);
    window.addEventListener('resize', () => this.measure(), opt);
  }

  layout(deck: Pick<Deck, 'slots' | 'pending' | 'cause'>): void {
    this.measure();
    const now = performance.now(), asked = deck.cause === 'asked';
    const idle = asked && this.guard.nextDeadline() === null;
    const events = this.guard.layout(
      deck.slots.map((s) => ({
        cell: s.cell, token: s.token, meaning: s.meaning, enabled: s.state === 'ready',
        gesture: s.gesture, hold: s.hold?.kind ?? 'none', double: s.double !== null,
      })),
      deck.pending, now, asked,
    );
    // 직접 넘긴 배열에서 지금 열릴 칸은 처음부터 그대로 그린다. 0ms 뒤 다시 그리며
    // 사진 열두 장을 잠깐 흐리지 않는다. 기존 누름의 시계와 손을 뗀 뒤의 대기는 guard에 맡긴다.
    if (idle) events.push(...this.guard.tick(now));
    this.apply(events);
    this.paintPhases();
  }

  /** 편집하거나 판을 여는 동안에는 끈다. 아직 떼지 않은 접촉은 모두 거두고, 이미 뗀 누름은 그 전에 확정한다. */
  setEnabled(on: boolean): void {
    if (on === this.enabled) return;
    this.enabled = on;
    if (!on) this.apply([...this.guard.settle(), ...this.guard.cancel(null, performance.now())]);
  }

  /** 화면 읽기 프로그램으로 짚어 가며 듣는 중인가. 켜지는 순간 눌려 있던 것은 거둔다. */
  setExplored(on: boolean): void {
    if (on === this.explored) return;
    this.explored = on;
    if (on) this.apply(this.guard.cancel(null, performance.now()));
  }

  measure(): void {
    this.cells.clear();
    for (const el of this.root.querySelectorAll<HTMLElement>('[data-cell]')) {
      const box = el.getBoundingClientRect();
      this.cells.set(Number(el.dataset.cell), { el, x: box.left, y: box.top, r: box.right, b: box.bottom });
    }
    // 가만히 누르고 있는 손가락 밑에서 칸이 흘러갔다. 손가락은 이제 다른 칸 위에 있다.
    const p = this.guard.pressed(), c = p && this.cells.get(p.cell);
    if (c && Math.hypot(c.x - this.from.left, c.y - this.from.top) >= DRIFT) this.apply(this.guard.cancel(p.id, performance.now()));
  }

  dispose(): void { this.stop.abort(); clearTimeout(this.timer); clearTimeout(this.phaseTimer); }

  private at(e: PointerEvent): number | null {
    for (const [cell, c] of this.cells) if (e.clientX >= c.x && e.clientX < c.r && e.clientY >= c.y && e.clientY < c.b) return cell;
    return null;
  }

  private inside(cell: number, e: PointerEvent): boolean {
    const c = this.cells.get(cell);
    return !!c && reaches(e.clientX, e.clientY, { left: c.x, top: c.y, right: c.r, bottom: c.b });
  }

  private down(e: PointerEvent): void {
    if (!this.enabled || e.button !== 0) return;
    this.measure();
    const cell = this.at(e), c = cell !== null && this.cells.get(cell), { clientX: x, clientY: y, timeStamp: now } = e;
    // 좁은 화면에서는 키가 놓인 판이 흐른다. 흐르던 판을 멈추려고 댄 손은 그 자리의 키를 누르지 않는다. 판을 닫으려고 두 번
    // 두드린 손의 둘째도 그렇다.
    if (!c || e.pointerType !== 'mouse' && (stopping(c.el, now) || echoes(e.pointerId))) return;
    if (!seen(c.el, now)) { this.on.cancel(cell, 'settling'); return; }
    this.root.setPointerCapture(e.pointerId);
    this.apply(this.guard.down(e.pointerId, cell, now, look(e) === 'doubt'));
    if (this.guard.pressed()?.id !== e.pointerId) return;
    this.from = { x, y, left: c.x, top: c.y };
    this.on.down(cell);
  }

  private move(e: PointerEvent): void {
    const p = this.guard.pressed();
    if (!p || p.id !== e.pointerId) return;
    // 프레임 사이에 칸을 벗어났다가 돌아온 손은 마지막 좌표만 보면 누름으로 잘못 읽는다.
    const left = e.getCoalescedEvents?.().find((sample) => !this.inside(p.cell, sample));
    this.apply(this.guard.move(p.id, !left && this.inside(p.cell, e), left?.timeStamp ?? e.timeStamp, look(e) === 'doubt'));
  }

  private up(e: PointerEvent): void {
    const p = this.guard.pressed(), inside = p !== null && this.inside(p.cell, e);
    if (inside && p.id === e.pointerId && e.pointerType !== 'mouse') pressed(this.cells.get(p.cell)!.el, this.from, e.timeStamp);
    const out = this.guard.up(e.pointerId, inside, e.timeStamp);
    // 보조 기기는 마우스의 짧은 누름을 낸다. 길게 누를 수 없으므로 키보드처럼 두 번 눌러 확인한다.
    const short = e.pointerType === 'mouse' && out.find((x) => x.kind === 'cancel' && x.why === 'short');
    this.apply(short && short.kind === 'cancel' ? this.guard.activate(short.cell, e.timeStamp) : out);
  }

  private activate(e: Event, held = false): void {
    const el = (e.target as Element).closest<HTMLElement>('[data-cell]');
    if (this.enabled && el) this.apply(this.guard.activate(Number(el.dataset.cell), performance.now(), held));
  }

  private apply(events: GuardEvent[]): void {
    this.paint();
    for (const e of events) {
      if (e.kind === 'fire') this.on.fire(e.cell, e.token, e.gesture);
      else if (e.kind === 'cancel') this.on.cancel(e.cell, e.why);
      else if (e.kind === 'confirm') this.on.confirm(e.cell);
      else this.paintPhases();
    }
    clearTimeout(this.timer);
    const at = this.guard.nextDeadline();
    if (at !== null) {
      this.timer = window.setTimeout(() => this.apply(this.guard.tick(performance.now())), Math.max(0, at - performance.now()));
    }
  }

  private paint(): void {
    const p = this.guard.pressed();
    if (this.shown !== null && this.shown !== p?.cell) this.cells.get(this.shown)?.el.removeAttribute('data-pressed');
    this.shown = p?.cell ?? null;
    if (!p) return;
    const el = this.cells.get(p.cell)?.el;
    const mode = p.holding ? 'hold' : 'tap';
    if (el && el.dataset.pressed !== mode) el.dataset.pressed = mode;
  }

  private paintPhases(): void {
    const now = performance.now();
    let next = Infinity;
    for (const [cell, { el }] of this.cells) {
      let phase = this.guard.phase(cell);
      if (phase === 'ready') {
        const at = readyAt(el);
        if (now < at) { phase = 'settling'; next = Math.min(next, at); }
      }
      if (el.dataset.phase !== phase) el.dataset.phase = phase;
    }
    clearTimeout(this.phaseTimer);
    if (next < Infinity) this.phaseTimer = window.setTimeout(() => this.paintPhases(), Math.ceil(next - now));
  }
}
