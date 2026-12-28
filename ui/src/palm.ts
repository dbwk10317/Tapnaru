/**
 * 손바닥 가리기. 화면에 닿은 것의 크기로 손가락과 손바닥을 나눈다. 화면 전체에 하나다.
 *
 *  - 긴 쪽이 25mm를 넘으면 손바닥이다. 윈도우의 정밀 터치패드가 의도하지 않은 접촉으로 보는 크기와 같다.
 *  - 기기마다 크기를 재는 단위가 다르다. 짧게 눌렀다 뗀 접촉에서 이 기기의 손가락 크기를 배운다. 평소부터 크게 알려 주는
 *    기기에서는 기준을 그만큼 올린다. 배우기 전에는 누름을 버리지 않는다. 잘못 버리면 아무 키도 눌리지 않는 기기가 생긴다.
 *  - 마이크·음량을 조작하는 공통 도구에서는 학습 전에도 25mm 이상인 접촉을 받지 않는다. 짧은 접촉의 학습은 계속한다.
 *  - 실제보다 작게 알려 주는 기기에서는 평소의 세 배를 넘는 접촉을 수상하게(doubt) 본다. 짧은 누름은 받고 길게 누르기로는 보지 않는다.
 *  - 터치 칩이 손바닥이라고 알려 온 접촉은 앱이 화면보다 크게 키워 보낸다(MainActivity). 배우기 전에도 손바닥이다.
 *  - 한 번 손바닥이던 접촉은 뗄 때까지 손바닥이다.
 */

export type Look = 'finger' | 'doubt' | 'palm';

/** 25mm. 이 태블릿에서 1px은 약 0.185mm다. */
export const PALM = 135;
/** 어떤 손도 이만큼 크지 않다. 앱이 손바닥이라고 알려 준 접촉이다. */
export const SURE = 2000;
/** 손끝이 이보다 작을 수는 없다(5mm). 평소가 이보다 작으면 실제보다 작게 알려 주는 기기다. */
const SMALL = 27;
/** 이보다 작은 숫자(1.5mm)는 크기를 재지 않는 기기의 것이다. */
const NONE = 8;
/** 이보다 짧게 머문 접촉(ms)에서 배운다. 얹힌 손바닥은 더 오래 머문다. */
const BRIEF = 350;
/** 최근 것 가운데 이만큼째로 작은 것을 평소의 크기로 본다. 스친 손바닥이 많이 섞여도 손가락의 크기가 남는다. */
const RECENT = 15, LEAST = 3;

export class Sizes {
  private readonly seen: number[] = [];
  private usual = 0;

  /** 접촉이 끝났다. size는 머무는 동안 가장 컸던 크기(px), ms는 머문 시간 */
  learn(size: number, ms: number): void {
    if (!(size >= NONE && size < SURE) || !(ms <= BRIEF)) return;
    this.seen.push(size);
    if (this.seen.length > RECENT) this.seen.shift();
    this.usual = [...this.seen].sort((a, b) => a - b)[LEAST - 1] ?? 0;
  }

  judge(size: number): Look {
    const u = this.usual;
    if (size >= SURE) return 'palm';
    if (size >= Math.max(PALM, u * 1.8)) return u ? 'palm' : 'doubt';
    return u && u < SMALL && size >= u * 3 ? 'doubt' : 'finger';
  }
}

interface Contact { at: number; size: number; palm: boolean; up: boolean; controls: boolean }

const sizes = new Sizes(), contacts = new Map<number, Contact>();

function judge(c: Contact): Look {
  const seen = sizes.judge(c.size);
  if (seen === 'palm' || c.controls && seen === 'doubt' && c.size >= PALM) c.palm = true;
  return c.palm ? 'palm' : seen;
}

/** 이 접촉은 지금까지 무엇으로 보였는가. 마우스와 펜은 언제나 finger다. */
export function look(e: PointerEvent): Look {
  const c = contacts.get(e.pointerId);
  return c ? judge(c) : 'finger';
}

/** 이 번호의 접촉은 손바닥인가 */
export function isPalm(id: number): boolean {
  const c = contacts.get(id);
  return !!c && judge(c) === 'palm';
}

const pointers = new Map<number, number>();
/** 이 터치의 pointer 번호 */
export const pointerOf = (touch: Touch) => pointers.get(touch.identifier) ?? -1;

/** 화면에 한 번 건다. 다른 처리보다 먼저 듣는다. */
export function watchContacts(): void {
  const opt = { capture: true, passive: true };
  // 웹 엔진은 손가락과 펜마다 pointerdown을 먼저 보내고 같은 자리의 touchstart를 보낸다. 두 번호를 자리로 잇는다.
  let told: PointerEvent[] = [];
  window.addEventListener('pointerdown', e => { if (e.isTrusted && e.pointerType !== 'mouse') told.push(e); }, opt);
  window.addEventListener('touchstart', e => {
    for (const t of e.changedTouches) {
      const pair = told.findLast(p => Math.abs(p.clientX - t.clientX) < 1 && Math.abs(p.clientY - t.clientY) < 1);
      if (pair) pointers.set(t.identifier, pair.pointerId); else pointers.delete(t.identifier);
    }
    told = [];
  }, opt);
  window.addEventListener('pointerdown', e => {
    if (e.pointerType !== 'touch') return;
    // 끝난 접촉은 뒤이어 오는 touchend가 알아볼 수 있게 다음 접촉까지 둔다.
    for (const [id, c] of contacts) if (c.up) contacts.delete(id);
    const controls = !!(e.target as Element).closest?.('.drawer,.drawer-edge,.drawer-toggle,.player-mix,.mixer-row');
    const c = { at: e.timeStamp, size: Math.max(e.width, e.height), palm: false, up: false, controls };
    contacts.set(e.pointerId, c);
    judge(c);
  }, opt);
  window.addEventListener('pointermove', e => {
    const c = contacts.get(e.pointerId);
    if (c && !c.up) { c.size = Math.max(c.size, e.width, e.height); judge(c); }
  }, opt);
  // 떼는 사건에는 크기가 없다(1×1). 머무는 동안의 크기로 배운다.
  window.addEventListener('pointerup', e => {
    const c = contacts.get(e.pointerId);
    if (!c || c.up) return;
    c.up = true;
    sizes.learn(c.size, e.timeStamp - c.at);
  }, opt);
  window.addEventListener('pointercancel', e => { contacts.delete(e.pointerId); }, opt);
}
