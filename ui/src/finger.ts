/**
 * 손가락으로 쓰는 동안에는 단추에 초점을 주지 않는다. 초점은 자판과 화면 읽기 프로그램을 쓸 때만 뜻이 있다.
 * Android의 웹 엔진은 단추가 초점을 받을 때마다 '다음 입력 칸'을 찾느라 문서를 앞뒤로 훑는다. 누를 때마다 화면이 수십 ms씩 멈춘다.
 */
import { look } from './palm.ts';

const FIELD = 'input,textarea,select';
/** 손끝이 구르며 테두리를 살짝 넘는 정도(약 2mm)는 안쪽으로 본다. 보지 않고 누를 때 가장 흔한 헛누름이다. */
export const EDGE = 12;
export interface Area { left: number; top: number; right: number; bottom: number }
export const reaches = (x: number, y: number, a: Area) => x >= a.left - EDGE && x < a.right + EDGE && y >= a.top - EDGE && y < a.bottom + EDGE;

/**
 * 손가락 가운데에 있는 것. 웹 엔진은 손가락의 굵기를 보고 사건의 target을 옆 단추로 옮긴다. 가운데가 단추에서 20px 떨어졌거나
 * 음량 막대 안에 있어도 그렇다. 어디에 닿았는지는 target이 아니라 이것으로 정한다.
 * 키의 둥근 모서리 밖은 웹 엔진에게는 빈 데지만 그 키의 자리다. 키는 네모로 재어 누른다(touch.ts의 at). 집혀 떠 있는 칸은 밑을 가리지 않는다.
 */
export function under({ clientX: x, clientY: y }: { clientX: number; clientY: number }): Element | null {
  const hit = document.elementFromPoint(x, y);
  if (hit?.matches('.keys')) for (const key of hit.children) {
    const r = key.getBoundingClientRect();
    if (x >= r.left && x < r.right && y >= r.top && y < r.bottom && !key.matches('.moving')) return key;
  }
  return hit;
}

export type Axis = 'x' | 'y';
export interface Box { el: Element; axis: Axis }
/** el이 넘쳐 흐르는 방향 */
function axes(el: Element): Axis[] {
  const tall = el.scrollHeight > el.clientHeight + 1, wide = el.scrollWidth > el.clientWidth + 1;
  if (!tall && !wide) return [];
  const css = getComputedStyle(el), out: Axis[] = [];
  if (tall && /auto|scroll/.test(css.overflowY)) out.push('y');
  if (wide && (/auto|scroll/.test(css.overflowX) || el.matches('input'))) out.push('x');   // 글 상자의 긴 글
  return out;
}
/** el을 품은 흐르는 상자들. 가까운 것부터다. */
export function flowing(el: Element | null): Box[] {
  const out: Box[] = [];
  for (let p = el; p; p = p.parentElement) for (const axis of axes(p)) out.push({ el: p, axis });
  return out;
}
const cut = (a: Area, b: Area): Area => ({ left: Math.max(a.left, b.left), top: Math.max(a.top, b.top), right: Math.min(a.right, b.right), bottom: Math.min(a.bottom, b.bottom) });
/** el에 담긴 것이 보일 수 있는 데 */
function room(el: Element | null, known: Map<Element, Area>): Area {
  if (!el) return { left: -Infinity, top: -Infinity, right: Infinity, bottom: Infinity };
  let area = known.get(el);
  if (!area) { area = room(el.parentElement, known); if (axes(el).length) area = cut(area, el.getBoundingClientRect()); known.set(el, area); }
  return area;
}
/**
 * 흐르는 상자에 잘리지 않고 보이는 데. 머리띠 밑으로 반쯤 들어간 단추는 남은 데까지가 그 단추다. 모두 들어갔으면 뒤집힌 네모다.
 * 한꺼번에 여럿을 잴 때는 known을 함께 쓴다. 품은 상자를 한 번씩만 잰다.
 */
export const shown = (el: Element, known = new Map<Element, Area>()): Area => cut(el.getBoundingClientRect(), room(el.parentElement, known));

export type Field = HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement;
/**
 * 이 자리에 닿은 손가락이 뜻한 단추나 글 상자. 사이의 틈에 닿았으면 EDGE 안에서 가장 가까운 것이다. 키 사이의 틈은 키가 아니다.
 * 브라우저도 가까운 것을 골라 주지만 손을 뗀 자리에서, 그때의 화면으로 고른다. 닿을 때 정해야 본 것이 눌린다.
 */
export function meant(x: number, y: number): HTMLButtonElement | Field | null {
  const surface = under({ clientX: x, clientY: y });
  if (surface?.matches('.drawer-veil,.drawer-edge,.drawer')) return null;
  const hit = surface?.closest('button,.keys,.fader,' + FIELD);
  let best: Element | null = hit ?? null, least = Infinity;
  if (!hit) for (const el of document.querySelectorAll('button,.fader,' + FIELD)) {
    if (!reaches(x, y, el.getBoundingClientRect())) continue;
    const r = shown(el);
    if (r.right <= r.left || r.bottom <= r.top || !reaches(x, y, r)) continue;
    const far = Math.max(r.left - x, x - r.right, 0) ** 2 + Math.max(r.top - y, y - r.bottom, 0) ** 2;
    // 판에 덮였거나 잠긴 자리에 있는 것은 눌리지 않는다.
    if (far < least && el.contains(document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2))) { best = el; least = far; }
  }
  return best?.matches((hit ? '.keys' : '.cap') + ',.fader,[type=range]') ? null : best as HTMLButtonElement | Field | null;
}
let finger: { button: HTMLElement | null } | null = null;
let reading = () => false;
export const touching = () => finger !== null && !reading();
/** 지금 일을 시킨 것. 판은 여기서 자라나고, 닫으면 초점이 여기로 돌아온다. */
export const trigger = () => touching() ? finger!.button : document.activeElement as HTMLElement | null;
export function aim(el: HTMLElement) { if (!touching()) el.focus({ preventScroll: true }); }

/** 화면에 한 번 건다. reader가 참인 동안(화면 읽기 프로그램)에는 초점을 웹 엔진에 맡긴다. */
export function followFingers(reader: () => boolean): void {
  reading = reader;
  document.addEventListener('keydown', () => { finger = null; }, true);
  document.addEventListener('pointerdown', e => {
    if (e.pointerType !== 'touch' || reader()) { finger = null; return; }
    const it = meant(e.clientX, e.clientY), button = it instanceof HTMLButtonElement ? it : null;
    finger = { button };
    // 뒤따를 마우스 누름을 막으면 웹 엔진도 초점을 옮기지 않는다. 글자를 적는 칸은 그대로 맡긴다. 손바닥은 칸도 열지 않는다.
    if (!it || button || look(e) === 'palm') e.preventDefault();
  }, { capture: true, passive: false });
  // 글자 칸은 다른 것을 누르면 떠난다. 적던 이름은 이때 저장되므로 단추가 일하기 전이어야 한다.
  window.addEventListener('click', e => {
    const field = document.activeElement;
    if (touching() && field instanceof HTMLElement && field.matches(FIELD) && field !== e.target) field.blur();
  }, true);
}
