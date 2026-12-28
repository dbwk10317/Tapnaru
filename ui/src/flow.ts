/**
 * 넘치는 상자를 손으로 민다. 목록은 위아래로, 모드 탭과 긴 이름은 옆으로 흐른다. 화면 전체에 하나다.
 *
 * 웹 엔진에 맡기지 않는다. 웹 엔진은 화면에 닿은 손가락이 하나일 때만 상자를 밀어서, 어디든 손이 얹혀 있으면 목록이 꼼짝하지 않는다.
 * 또 밀기 시작하면 닿아 있던 손의 누름을 모두 거두고, 손이 다 떠날 때까지 새 손가락을 알려 주지 않는다. 목록을 밀던 엄지가 화면에
 * 남아 있는 동안 다른 손으로 누른 키와 음량 막대가 죽는다. 그래서 손짓을 모두 막아 두고(deck.css) 여기서 손가락마다 따로 본다.
 *
 *  - 손끝이 구르는 정도(SLOP)를 넘으면, 더 많이 움직인 방향으로 넘치는 가장 가까운 상자가 따라간다.
 *  - 상자는 한 번에 한 손가락을 따른다. 얹혀만 있는 손가락은 세지 않는다. 밀던 손가락도 쉬면 움직이는 다른 손가락에게 내준다.
 *    두 손으로 번갈아 밀어도 이어지고, 떼었다는 소식을 놓친 손이 상자를 붙들고 있지도 않는다. 손바닥은 밀지 못한다.
 *  - 분명히(MEANT) 민 손가락으로는 아무것도 누르지 않는다. 그 손가락이 누르던 것을 거두게 알린다(whenPulled). 그보다 적게
 *    구른 손끝은 상자가 조금 따라왔어도 누른 것이고, 놓은 뒤에 상자가 미끄러지지도 않는다.
 *  - 놓을 때의 빠르기와 그 뒤에 미끄러지는 거리와 시간은 안드로이드의 목록과 같은 식으로 셈한다. 온 쪽으로만 미끄러진다.
 *  - 손이 닿으면 선다. 멈추려고 댄 그 손도 아무것도 누르지 않는다(stopping).
 *  - 무엇인가를 집어 옮기거나 옆으로 끄는 손가락은 상자를 밀지 않는다(seize). 집은 것을 상자 끝으로 가져가면 상자가 따라 흐른다(carry).
 */

import { flowing, under, type Axis, type Box } from './finger.ts';
import { isPalm, pointerOf } from './palm.ts';

export interface Sample { at: number; to: number }

export const SLOP = 8;
/** 이만큼 흐른 상자는 민 것이다. */
export const DRIFT = 12;
/** 이만큼 움직인 손가락은 누르려던 것이 아니라 밀려던 것이다. 누르는 손끝은 옆으로 더 크게 구른다. */
const MEANT = { x: SLOP + DRIFT, y: DRIFT };
const direction = (dx: number, dy: number): Axis => Math.abs(dy) > Math.abs(dx) ? 'y' : 'x';

/** 손이 목록 밖의 여백에서 출발해도 단추가 속한 목록을 기준으로 누름과 밀기를 가른다. */
export function drags(boxes: readonly Pick<Box, 'axis'>[], dx: number, dy: number): boolean {
  const axis = direction(dx, dy);
  return Math.max(Math.abs(dx), Math.abs(dy)) >= MEANT[axis] && boxes.some(b => b.axis === axis);
}

/** 빠르기는 마지막 이만큼(ms)의 움직임에서 잰다. 이만큼(ms) 동안 SLOW보다 느렸으면 멈춘 손이다. */
const TRAIL = 100, STILL = 40;
/** 이만큼(ms) 동안 이만큼(px)도 움직이지 않은 손가락은 쉬는 것이다. 얹힌 손끝도 조금씩은 떨린다. */
export const REST = 100, STIR = 4;
/** 이보다 느리면 놓은 자리에 선다. 아무리 빨라도 이보다 빠르지 않다(px/s). */
const SLOW = 50, FAST = 8000;
/** 멈추려고 댄 손은 DRIFT 넘게 흐른 상자에, 마지막으로 흐른 뒤 이만큼(ms) 안에 닿은 것이다. */
const FLING = 100;
/** 닿는 순간부터 제 손짓이 있는 것: 차례를 바꾸는 손잡이. 음량 막대는 처음 간 쪽으로 가른다(rail.ts). */
const OWN = '.step-grip,.drawer-edge,.drawer-veil';
/** 집은 것을 위아래 끝에서 이만큼(px) 안으로 가져가면 상자가 그쪽으로 흐른다. 끝에 가까울수록 빨라 이만큼(px/s)까지다. */
export const BRINK = 48;
const HASTE = 600;

/** 안드로이드에서 길게 누르기로 고칠 수 있는 가장 짧은 시간(ms)보다 짧게 잡는다. */
const PICK = 300;
/** 글 상자에서 골라 둔 글자의 자리. 없으면 빈 글이다. */
export const picked = (el: Element | null) => el instanceof HTMLInputElement && el === document.activeElement && el.selectionStart !== el.selectionEnd ? el.selectionStart + '-' + el.selectionEnd : '';

const flowed = new WeakMap<Element, { at: number; place: number; far: number }>();
/** at에 el에 닿은 손은 흐르던 상자를 멈추려고 댄 손인가 */
export function stopping(el: Element | null, at: number): boolean {
  for (let p = el; p; p = p.parentElement) {
    const f = flowed.get(p);
    if (f && at - f.at < FLING && f.far >= DRIFT) return true;
  }
  return false;
}

/**
 * 놓는 순간의 빠르기(px/s). 시각은 놓은 때가 0이다. 자리들을 지나는 2차 곡선의 마지막 기울기다(안드로이드 VelocityTracker의 LSQ2).
 * 곡선은 막 멈춘 손을 거꾸로 가던 것으로 보기도 한다. 떨림을 넘어 마지막으로 간 쪽과 반대로 나오면 멈춘 것이다.
 */
export function speedOf(spots: readonly Sample[]): number {
  // 다른 손가락이 움직이는 동안에는 가만히 있는 손가락의 자리도 되풀이해 온다. 그것도 조금씩 떨린다. 멈췄는지는 떨림을 넘어 움직인 때로 본다.
  let first = 0, moved = 0, end = 0;
  for (let i = 1; i < spots.length; i++) {
    if (spots[i]!.to !== spots[i - 1]!.to) end = i;
    if (Math.abs(spots[i]!.to - spots[moved]!.to) < SLOW * STILL / 1000) continue;
    if (spots[i]!.at - spots[moved]!.at > STILL) first = i;
    moved = i;
  }
  const last = spots[end];
  if (!last || -spots[moved]!.at > STILL) return 0;
  const trail = spots.slice(first, end + 1).filter((p, i, all) => last.at - p.at <= TRAIL && p.at !== all[i + 1]?.at), n = trail.length;
  const from = trail.findLast(p => Math.abs(last.to - p.to) >= STIR);
  if (!from) return 0;
  let t = 0, t2 = 0, t3 = 0, t4 = 0, x = 0, tx = 0, t2x = 0;
  for (const p of trail) {
    const at = (p.at - last.at) / 1000, to = p.to - last.to, at2 = at * at;
    t += at; t2 += at2; t3 += at2 * at; t4 += at2 * at2; x += to; tx += at * to; t2x += at2 * to;
  }
  const a = t2 - t * t / n, b = t3 - t * t2 / n, c = t4 - t2 * t2 / n, p = tx - t * x / n, q = t2x - t2 * x / n;
  const v = n > 2 ? (p * c - q * b) / (a * c - b * b) : p / a;
  return Number.isFinite(v) && v * (last.to - from.to) > 0 ? v : 0;
}

/**
 * 태블릿 앱이 적어 둔 손가락의 길. 앱에는 터치 칩이 보낸 좌표가 모두 온다(Trails.kt). 화면에는 프레임마다 하나만 오고, 거기 적힌 시각이
 * 자리보다 한 프레임까지 일러서, 그것으로 재면 같은 손짓에도 목록이 반만 흐르거나 더 흐른다. lasted는 머문 시간(ms), from은 닿은 자리다.
 */
function traced(finger: number, axis: Axis, lasted: number, from: { x: number; y: number }): Sample[] | undefined {
  const text = window.deckFast?.trail?.(finger, lasted, from.x * devicePixelRatio, from.y * devicePixelRatio);
  if (!text) return undefined;
  const n = text.split(' ').map(Number), out: Sample[] = [];
  for (let i = 0; i < n.length; i += 3) out.push({ at: n[i]!, to: n[i + (axis === 'x' ? 1 : 2)]! / devicePixelRatio });
  return out;
}

/** 안드로이드 OverScroller의 값. 1px은 1/160인치, 마찰은 0.015다. */
const RATE = Math.log(.78) / Math.log(.9), DRAG = .015 * 9.80665 * 39.37 * 160 * .84, BEND = .35, LEAVE = .5;
/** 이 빠르기로 놓은 상자가 미끄러지는 거리(px)와 시간(ms) */
export function thrown(speed: number): { far: number; ms: number } {
  const bend = Math.log(BEND * Math.abs(speed) / DRAG);
  return { far: Math.sign(speed) * DRAG * Math.exp(RATE / (RATE - 1) * bend), ms: 1000 * Math.exp(bend / (RATE - 1)) };
}
/** 그 시간의 이만큼(0~1)이 지났을 때 거리의 얼마만큼 와 있는가 */
export function reached(part: number): number {
  if (part >= 1) return 1;
  let low = 0, high = 1;
  for (let i = 0; i < 22; i++) {
    const x = (low + high) / 2;
    if (3 * x * (1 - x) * ((1 - x) * LEAVE * BEND + x * BEND) + x ** 3 < part) low = x; else high = x;
  }
  return 3 * low * (1 - low) * ((1 - low) * LEAVE + low) + low ** 3;
}

const told = new Set<(pointer: number) => void>();
/** 손가락이 상자를 미는 것이 분명해지면 그 pointer 번호로 부른다. */
export const whenPulled = (tell: (pointer: number) => void) => { told.add(tell); };

/** 지금 흐르는 상자들. finger가 null이면 놓은 뒤에 미끄러지는 중이다. */
const runs = new Map<Element, { finger: number | null; rests(at: number): boolean; stop(): void }>();
/** 집은 것이 들어 있는 상자들. 상자가 흐르면 바로 알린다. 집은 것이 밖으로 나가면 상자가 그만큼 길어지므로 집기 전의 끝을 적어 둔다. */
const loaded = new Map<Element, { end: number; tell(): void }>();
const endOf = ({ el, axis }: Box) => axis === 'y' ? el.scrollHeight - el.clientHeight : el.scrollWidth - el.clientWidth;

/** 상자의 자리. 화면이 다른 까닭으로 옮겨 놓았으면(자판의 초점, 새 내용) 거기서 이어 간다. */
class Seat {
  private place: number;
  private shown: number;
  private readonly box: Box;
  constructor(box: Box) { this.box = box; this.place = this.shown = this.now(); }
  private now() { return this.box.axis === 'y' ? this.box.el.scrollTop : this.box.el.scrollLeft; }
  get moved() { return Math.abs(this.now() - this.shown) > 1; }
  /** by만큼 옮긴다. 끝에 닿았으면 false */
  slide(by: number): boolean {
    const { el, axis } = this.box, load = loaded.get(el), end = Math.min(endOf(this.box), load?.end ?? Infinity);
    const want = (this.moved ? this.now() : this.place) + by;
    this.place = Math.max(0, Math.min(end, want));
    if (axis === 'y') el.scrollTop = this.place; else el.scrollLeft = this.place;
    this.shown = this.now();
    load?.tell();
    return this.place === want;
  }
}

function glide(box: Box, seat: Seat, speed: number, from: number) {
  const { far, ms } = thrown(Math.max(-FAST, Math.min(FAST, speed)));
  let frame = 0, gone = 0;
  const run = { finger: null, rests: () => true, stop() { cancelAnimationFrame(frame); if (runs.get(box.el) === run) runs.delete(box.el); } };
  const step = (now: number) => {
    const part = Math.min(1, Math.max(0, now - from) / ms), to = far * reached(part);
    if (seat.moved || !seat.slide(gone - to) || part === 1) { run.stop(); return; }
    gone = to;
    frame = requestAnimationFrame(step);
  };
  runs.set(box.el, run);
  frame = requestAnimationFrame(step);
}

/**
 * 넘치는 상자 안에서 무엇인가를 집어 옮기는 동안. 끝으로 가져가면 상자가 스스로 흐르고, 그사이 다른 손으로 밀어도 된다.
 * 처음부터 끝에 있던 것은 그쪽으로 더 가져가거나 한 번 벗어났다 온 뒤에 흐른다. 집기만 했는데 엉뚱한 쪽으로 가지 않는다.
 * 상자가 흐를 때마다 tell을 부른다. 그때마다 다시 놓아야 집은 것이 손가락 밑에 남는다. thing이 문서에서 빠지면 그친다.
 */
export function carry(el: Element, thing: Element, start: number, tell: () => void): { to(y: number): void; end(): void } {
  const box: Box = { el, axis: 'y' }, seat = new Seat(box), over = new AbortController();
  let y = start, frame = 0, last = 0, free = false;
  const step = (now: number) => {
    const { top, bottom } = el.getBoundingClientRect(), down = y > (top + bottom) / 2, deep = BRINK + (down ? y - bottom : top - y), hand = runs.get(el);
    // 프레임에 적힌 때는 손가락의 소식보다 이를 수 있다.
    const by = HASTE * Math.min(1, deep / BRINK) ** 2 * Math.max(0, Math.min(32, now - last)) / 1000;
    last = now; frame = 0;
    free ||= deep <= 0 || (down ? y - start : start - y) >= SLOP;
    if (!free || !thing.isConnected || deep <= 0 || deep > 2 * BRINK) return;
    // 다른 손이 밀고 있으면 그 손에 맡긴다.
    if (hand && hand.finger !== null && !hand.rests(now) || seat.slide(down ? by : -by)) frame = requestAnimationFrame(step);
  };
  loaded.set(el, { end: endOf(box), tell });
  el.addEventListener('scroll', tell, { passive: true, signal: over.signal });
  return {
    to(at) { y = at; if (!frame) { last = performance.now(); frame = requestAnimationFrame(step); } },
    end() { cancelAnimationFrame(frame); over.abort(); loaded.delete(el); },
  };
}

const live = new Map<number, { pointer: number; leave(): void }>();
/** 이 손가락은 이제 상자를 밀지 않는다. 집은 것을 옮긴다. */
export const seize = (pointer: number) => { for (const l of live.values()) if (l.pointer === pointer) l.leave(); };

function begin(touch: Touch, at: number) {
  const el = under(touch), boxes = flowing(el), id = touch.identifier;
  live.get(id)?.leave();
  for (const { el } of boxes) if (runs.get(el)?.finger === null) runs.get(el)!.stop();
  if (!boxes.length || el!.closest(OWN)) return;
  const from = { x: touch.clientX, y: touch.clientY }, end = new AbortController(), opt = { passive: true, signal: end.signal };
  const mine = (e: Event) => [...(e as TouchEvent).changedTouches].find(t => t.identifier === id);
  const trail = [{ at, ...from }];
  let box: Box | undefined, seat: Seat | undefined, pulled = false, stirred = trail[0]!;
  const rests = (now: number) => now - stirred.at > REST;
  const me = { pointer: pointerOf(touch), leave() { end.abort(); if (box) runs.delete(box.el); box = undefined; live.delete(id); } };
  live.set(id, me);
  // 터치 사건은 처음 닿은 요소로만 온다. 그 요소가 문서에서 빠져도 놓치지 않게 요소에 직접 건다.
  touch.target.addEventListener('touchmove', e => {
    const t = mine(e);
    if (!t) return;
    const was = trail[trail.length - 1]!, now = { at: e.timeStamp, x: t.clientX, y: t.clientY };
    trail.push(now);
    while (now.at - trail[0]!.at > TRAIL + STILL) trail.shift();
    if (isPalm(me.pointer)) { me.leave(); return; }
    const dx = now.x - from.x, dy = now.y - from.y, axis = box?.axis ?? direction(dx, dy);
    const far = Math.abs(axis === 'y' ? dy : dx), step = was[axis] - now[axis];
    // 글 상자를 오래 눌러 글자를 고른 손이다. 끌면 고른 데가 늘어난다. 글을 밀지 않는다.
    if (!box && now.at - at > PICK && picked(el)) { me.leave(); return; }
    if (Math.abs(now[axis] - stirred[axis]) >= STIR) stirred = now;
    const found = box ?? (far < SLOP ? undefined : boxes.find(b => b.axis === axis)), held = found && runs.get(found.el);
    if (!found) return;
    if (box) seat!.slide(step);
    else if (!held || held.finger === null || held.rests(now.at) && !rests(now.at)) {
      held?.stop();
      runs.set(found.el, { finger: id, rests, stop() { box = undefined; } });
      box = found; seat = new Seat(found);
      // 구르는 정도를 뺀 나머지만 따라간다. 비스듬히 오던 손가락에도 상자가 튀지 않는다.
      seat.slide(Math.sign(step) * Math.min(Math.abs(step), far - SLOP));
    }
    // 상자가 다른 손을 따르는 중이어도 민 것은 민 것이다.
    if (pulled || far < MEANT[axis]) return;
    pulled = true;
    for (const tell of told) tell(me.pointer);
  }, opt);
  for (const type of ['touchend', 'touchcancel']) touch.target.addEventListener(type, e => {
    if (!mine(e)) return;
    const went = box;
    me.leave();
    if (!went || !pulled || type === 'touchcancel') return;
    const { axis } = went, speed = speedOf(traced(id, axis, e.timeStamp - at, from) ?? trail.map(p => ({ at: p.at - e.timeStamp, to: p[axis] })));
    if (Math.abs(speed) >= SLOW) glide(went, seat!, speed, Math.max(e.timeStamp, performance.now() - 34));
  }, opt);
}

/** 화면에 한 번 건다. */
export function flowByHand(): void {
  document.addEventListener('touchstart', e => { for (const touch of e.changedTouches) begin(touch, e.timeStamp); }, { passive: true });
  // 내용이 바뀔 때도 이 사건이 온다. 정말로 흐른 것만, 잇달아 흐른 거리와 함께 적는다.
  document.addEventListener('scroll', ({ target: el, timeStamp: at }) => {
    if (!(el instanceof Element)) return;
    const place = el.scrollTop + el.scrollLeft, was = flowed.get(el), gone = Math.abs(place - (was?.place ?? 0));
    if (gone >= 1) flowed.set(el, { at, place, far: gone + (was && at - was.at < FLING ? was.far : 0) });
  }, { passive: true, capture: true });
}
