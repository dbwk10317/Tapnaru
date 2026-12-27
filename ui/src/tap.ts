/**
 * 앱 키가 아닌 단추와 글 상자의 손가락 입력. 머리띠와 오른쪽 조작부처럼 보지 않고 누르는 자리를 위해 있다. 컴퓨터 입력이 멈춘
 * 동안의 사용량 칸도 여느 단추다.
 *
 * 브라우저의 click은 손끝이 8px만 굴러도 사라지고, 반 초 넘게 머물러도 사라지며, 눌린 모습은 0.1초 늦게 나온다. 바로 앞의
 * 손짓이 무엇인가를 민 것이었으면, 흐른 것이 하나도 없어도 0.2초쯤 뒤까지의 누름을 '멈추려고 댄 손'으로 보고 버린다.
 * 그래서 누름은 모두 여기서 판정한다. 단추는 닿는 즉시 눌린 모습(data-touch)을 보이고, 벗어나지 않고 떼면 바로 click을 보낸다.
 *
 * 지키는 규칙은 guard.ts와 같다.
 *  - 누르는 단추는 닿는 순간에 정해진다(finger.ts의 meant). 떼는 자리에 무엇이 있든 다른 단추로 넘어가지 않는다.
 *  - 단추 밖으로 나간 접촉은 돌아와도 무효다.
 *  - 누르는 동안 사라지거나 잠긴 단추는 실행하지 않는다. 그 자리에 새로 온 단추로 넘기지도 않는다.
 *  - 누르는 동안 뜻이 달라진 단추도 실행하지 않는다. 언제 달라졌는지는 화면이 안다(돌려주는 함수).
 *  - 스스로 나타났거나 할 일이 뒤집힌 단추는 바로 받지 않는다(fresh.ts). 확실히 끄려고 두 번 두드린 마이크가 도로 켜지지 않는다.
 *    막 사라진 단추의 자리에 닿은 손을 그 곁의 단추가 받지도 않는다.
 *  - 두 번 두드린 손의 둘째는 첫 누름이 바꿔 놓은 화면을 누르지 않는다(echoes). '닫기'를 두드린 손이 판 밑의 키를 누르지 않는다.
 *  - 한 단추는 한 손가락의 것이다. 두 손가락으로 짚어도 한 번만 실행한다.
 *  - 손바닥(크기로 알아본 것과 오래 얹혀 있는 것)과 옆으로 미는 손짓은 누름이 아니다.
 * 흐르는 상자(판의 목록, 모드 띠) 안에서는 상자를 민 손가락의 누름과, 손가락 밑에서 상자가 흘러간 누름을 거둔다(flow.ts).
 * 끝에 닿아 흐르지 않았어도 밀려던 손이다. 목록의 눌린 모습은 밀려는 손이 아닌 것이 보인 다음에 그린다.
 * 글 상자와 고르는 상자는 되도록 브라우저가 연다. 그래야 누른 글자 사이에 커서가 간다. 브라우저가 누름으로 보지 않는 것만 연다:
 * 다른 손이 화면에 얹혀 있을 때와 테두리를 살짝 벗어났을 때. 위의 규칙으로 받지 않을 손은 닿을 때 브라우저에도 막아 둔다.
 * 길게 눌러 글자를 고른 손은 어디서 떼든 브라우저의 것이다. 고른 것을 지우지 않는다.
 * 마우스와 화면 읽기 프로그램은 브라우저에 맡긴다.
 */

import { flowing, meant, reaches, shown, under, type Area, type Field } from './finger.ts';
import { drags, DRIFT, picked, stopping, whenPulled } from './flow.ts';
import { landed, place, seen, vanished, whenFresh } from './fresh.ts';
import { GUARD_DEFAULTS } from './guard.ts';
import { isPalm, pointerOf } from './palm.ts';

/** 옆으로 이만큼(약 8mm) 움직이면 누름이 아니라 쪽을 넘기는 손짓이다. */
export const SWIPE = 46;
/** 목록의 단추는 이만큼(ms) 머문 뒤에 눌린 모습이 된다. 그보다 빨리 뗀 누름은 뗀 뒤에 이만큼 보인다. */
const LINGER = 90;

interface Spot { x: number; y: number }

/** 이 접촉을 아직 누름으로 볼 수 있는가 */
export const holds = (from: Spot, now: Spot, area: Area): boolean => Math.abs(now.x - from.x) < SWIPE && reaches(now.x, now.y, area);

/**
 * 마지막으로 누른 것. at은 뗀 때, state와 face는 그때의 모습이다. beside는 그때 손이 닿는 거리에 나란히 있던 것들의 모습과 자리다.
 * again은 그 자리를 또 두드린 손가락의 pointer 번호다.
 */
let last: { x: number; y: number; at: number; button: Element; state: string; face: string; beside: { face: string; box: DOMRect }[]; again?: number } | undefined;
const state = (b: Element) => [b.ariaPressed, b.ariaChecked, b.ariaExpanded].join();
const face = (b: Element) => [place(b), b.className, state(b), b.ariaLabel ?? b.textContent].join('/');
/** (x, y)에 닿았던 손가락이 at에 떨어져 button을 눌렀다. 그 일을 시키기 전에 부른다. */
export function pressed(button: Element, { x, y }: Spot, at: number) {
  const beside: NonNullable<typeof last>['beside'] = [];
  for (const b of button.parentElement!.children) {
    const box = b.getBoundingClientRect();
    if (b !== button && box.left < x + SWIPE && box.right > x - SWIPE && box.top < y + SWIPE && box.bottom > y - SWIPE) beside.push({ face: face(b), box });
  }
  last = { x, y, at, button, state: state(button), face: face(button), beside };
}
/**
 * 막 닿은 이 손가락(pointer)은 두 번 두드린 손의 둘째이고, 첫 누름이 화면을 바꿔 놓았는가. 첫 단추가 사라졌거나 켜짐이 뒤집혔다.
 * 그대로 남아 있으면(되돌리기, 다음 쪽) 거듭 누른 것이다. 다시 그려졌어도 모습이 같으면 그대로다.
 * 곁의 단추를 똑바로 짚었고 그 모습의 단추가 첫 누름 앞에도 거기 있었으면, 두드린 것이 아니라 빗나간 누름을 바로잡은 손이다.
 */
export const echoes = (pointer: number) => last?.again === pointer;
function listen() {
  const opt = { capture: true, passive: true };
  // 무엇에 닿았든, 다른 까닭으로 거를 누름이든 닿는 순간에 정해 둔다.
  window.addEventListener('pointerdown', e => {
    if (!last || e.pointerType === 'mouse' || e.timeStamp - last.at >= GUARD_DEFAULTS.reactMs || Math.hypot(e.x - last.x, e.y - last.y) >= SWIPE) return;
    const now = meant(last.x, last.y);
    if (now && (now === last.button ? state(now) === last.state : face(now) === last.face)) return;
    const beside = last.beside.find(({ box }) => e.x >= box.left && e.x < box.right && e.y >= box.top && e.y < box.bottom);
    let hit = beside ? under(e) : null;
    while (hit && face(hit) !== beside!.face) hit = hit.parentElement;
    if (!hit) last.again = e.pointerId;
  }, opt);
  // 세 번, 네 번 두드리는 손도 있다. 거른 손이 떨어진 때부터 다시 센다.
  window.addEventListener('pointerup', e => { if (last?.again === e.pointerId) last.at = e.timeStamp; }, opt);
}

/** 무효가 된 누름도 손가락을 뗄 때까지 맡는다. 놓아 버리면 브라우저가 제 click을 보낸다. alone은 그동안 다른 손이 없었는지다. */
interface Press { button: HTMLButtonElement | Field; pointer: number; valid: boolean; alone: boolean; end: AbortController }
const live = new Map<number, Press>();
const drop = (p: Press) => { if (p.valid) { p.valid = false; delete p.button.dataset.touch; } };
whenFresh(part => { for (const p of live.values()) if (part.contains(p.button)) drop(p); });

const alive = (b: HTMLButtonElement | Field) => b.isConnected && !b.disabled && !b.closest('[inert]');
function push(button: HTMLButtonElement, at: number, { x, y }: Spot) {
  const click = new MouseEvent('click', { bubbles: true, cancelable: true, composed: true, view: window, detail: 1, clientX: x, clientY: y });
  landed(click, at);
  button.dispatchEvent(click);
}
/** 자판이나 고르는 목록을 연다. 커서는 글 끝에 둔다. */
function open(field: Field) {
  field.focus({ preventScroll: true });
  if (field instanceof HTMLSelectElement) field.showPicker(); else field.setSelectionRange(field.value.length, field.value.length);
}

/**
 * 화면 전체에 한 번 건다. native가 참을 돌려주는 동안에는 아무것도 하지 않는다.
 * 돌려주는 함수는 고른 단추들의 누름을 무효로 한다. 떼어도 실행되지 않는다.
 */
export function steadyTaps(native: () => boolean): (which?: (button: HTMLElement) => boolean) => void {
  const release = (which: (button: HTMLElement) => boolean = () => true) => { for (const p of live.values()) if (which(p.button)) drop(p); };
  document.addEventListener('touchstart', e => {
    if (native()) return;
    if (e.touches.length > 1) for (const p of live.values()) p.alone = false;
    for (const touch of e.changedTouches) begin(touch, e);
  }, { passive: false });
  whenPulled(id => { for (const p of live.values()) if (p.pointer === id) drop(p); });
  listen();
  window.addEventListener('blur', () => release());
  document.addEventListener('visibilitychange', () => { if (document.hidden) release(); });

  // 브라우저가 손가락에서 만든 click은 받지 않는다. 여기서 이미 보냈거나 버린 누름이고, 빈 데에 닿은 굵은 손가락을 옆 단추로 옮긴
  // 것이기도 하다.
  window.addEventListener('click', e => {
    if (!e.isTrusted || (e as PointerEvent).pointerType !== 'touch' || native() || !(e.target as Element).closest('button')) return;
    e.preventDefault(); e.stopImmediatePropagation();
  }, true);
  return release;

  function begin(touch: Touch, start: TouchEvent) {
    const from = { x: touch.clientX, y: touch.clientY }, at = start.timeStamp, button = meant(from.x, from.y);
    if (!button || button.disabled || button.matches('.cap') && !button.matches('.local>.cap')) return;
    const boxes = flowing(button), list = boxes.some(b => b.axis === 'y'), id = touch.identifier;
    live.get(id)?.end.abort();
    const pointer = pointerOf(touch), palm = () => isPalm(pointer);
    const valid = !stopping(button, at) && !palm() && seen(button, at) && !echoes(pointer) && (button.contains(under(touch)) || !vanished(from.x, from.y, at)) &&
      ![...live.values()].some(p => p.valid && p.button === button);
    const field = button instanceof HTMLButtonElement ? null : button, letters = picked(field);
    if (field && !valid && start.cancelable) start.preventDefault();
    const press: Press = { button, pointer, valid, alone: start.touches.length === 1, end: new AbortController() };
    live.set(id, press);
    const show = () => { if (press.valid) button.dataset.touch = ''; };
    const showing = list ? window.setTimeout(show, LINGER) : 0;
    if (!list) show();
    // 이만큼 얹혀 있으면 누름이 아니다. 뗄 때까지 눌린 모습으로 두지 않는다.
    const resting = window.setTimeout(drop, GUARD_DEFAULTS.palmMs, press);
    press.end.signal.addEventListener('abort', () => { clearTimeout(showing); clearTimeout(resting); drop(press); if (live.get(id) === press) live.delete(id); });
    const mine = (e: TouchEvent) => [...e.changedTouches].find(t => t.identifier === id);
    // 가장자리를 보정해 잡은 단추는 실제로 닿은 곳과 다른 상자에 있을 수 있다.
    const inside = (t: Touch) => !drags(boxes, t.clientX - from.x, t.clientY - from.y) &&
      holds(from, { x: t.clientX, y: t.clientY }, shown(button));
    // 접촉의 사건은 처음 닿은 요소로만 온다. 그 요소가 문서에서 빠져도 놓치지 않게 요소에 직접 건다.
    const opt = { signal: press.end.signal, passive: true };
    for (const { el } of boxes) {
      const { scrollLeft: x, scrollTop: y } = el;
      el.addEventListener('scroll', () => { if (Math.max(Math.abs(el.scrollLeft - x), Math.abs(el.scrollTop - y)) >= DRIFT) drop(press); }, opt);
    }
    touch.target.addEventListener('touchmove', e => {
      const t = mine(e as TouchEvent);
      if (t && press.valid && (!inside(t) || palm())) drop(press);
    }, opt);
    touch.target.addEventListener('touchcancel', e => { if (mine(e as TouchEvent)) press.end.abort(); }, opt);
    touch.target.addEventListener('touchend', e => {
      const t = mine(e as TouchEvent);
      if (!t) return;
      const run = press.valid && inside(t) && !palm() && alive(button) && e.timeStamp - at < GUARD_DEFAULTS.palmMs;
      const unseen = run && button.dataset.touch === undefined;
      press.end.abort();
      // 혼자 제대로 짚은 글 상자는 브라우저의 것이다. 나머지는 브라우저가 뒤이어 만드는 click을 막고, 실행할지는 여기서만 정한다.
      if (field && (run && press.alone && field === under(t) || !['', letters].includes(picked(field)))) return;
      if (e.cancelable) e.preventDefault();
      if (field) { if (run) open(field); return; }
      if (unseen) { button.dataset.touch = ''; window.setTimeout(() => { if (![...live.values()].some(p => p.valid && p.button === button)) delete button.dataset.touch; }, LINGER); }
      if (run) { pressed(button, from, e.timeStamp); push(button as HTMLButtonElement, at, { x: t.clientX, y: t.clientY }); }
    }, { ...opt, passive: false });
  }
}
