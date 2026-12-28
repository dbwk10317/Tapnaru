/**
 * 방금 나타났거나 자리를 옮겼거나 할 일이 바뀐 단추. 사람은 새로 본 것을 0.28초(reactMs) 안에 누를 수 없다. 그 안에 닿은 손은 앞의
 * 화면을 보고 뻗은 손이므로 받지 않는다. 컴퓨터의 소식은 언제든 온다. 스스로 닫힌 판 밑의 키나 막 뜬 물음의 단추가 하필 그 손 밑에 놓인다.
 *
 * 화면이 스스로 바뀌는 곳은 changing으로 감싼다. 앞뒤의 단추를 견주어 새로 온 것을 찾으므로, 무엇이 나타나고 걷히고 밀려나는지
 * 곳곳에서 따로 적지 않는다. 자리와 이름이 그대로인데 뜻만 바뀐 것은 견주어도 모른다. 그것은 바꾸는 곳에서 fresh로 알린다.
 * 키의 뜻이 바뀐 것은 guard.ts가 칸마다 따로 본다.
 *
 * 사용자가 눌러서 바꾼 화면은 감싸지 않는다. 두 손으로 빠르게 쓰는 사람을 기다리게 하지 않는다. 그때는 같은 자리를 두 번 두드린
 * 손의 둘째만 거른다(tap.ts의 echoes).
 */

import { EDGE, reaches, shown, type Area } from './finger.ts';
import { GUARD_DEFAULTS } from './guard.ts';

const since = new WeakMap<Element, number>();
const told = new Set<(part: Element) => void>();
/** part와 그 안의 것이 방금 나타났거나 바뀌었다. 그 안에서 하던 누름은 앞의 화면에서 누른 것이므로 거둔다. */
export function fresh(part: Element): void {
  since.set(part, performance.now());
  for (const tell of told) tell(part);
}
export function whenFresh(tell: (part: Element) => void, signal?: AbortSignal): void {
  told.add(tell);
  signal?.addEventListener('abort', () => told.delete(tell), { once: true });
}

/** 이 단추나 단추가 있는 판이 움직인 뒤 다시 터치를 받을 수 있는 시각. */
export function readyAt(el: Element | null): number {
  let latest = -Infinity;
  for (; el; el = el.parentElement) latest = Math.max(latest, since.get(el) ?? -Infinity);
  return latest + GUARD_DEFAULTS.reactMs;
}

export const seen = (el: Element | null, at: number) => at >= readyAt(el);

const identities = new WeakMap<Element, string>();
/** 목록의 어느 줄인지 적는다. '더 보기'처럼 줄마다 같은 이름도 어느 줄의 것인지로 가른다. */
export function keyed<T extends HTMLElement>(element: T, ...id: string[]): T {
  identities.set(element, JSON.stringify(id));
  return element;
}
export const identity = (element: Element | undefined) => element && identities.get(element);
/** 이 단추가 놓인 가장 가까운 줄이나 판의 표 */
export function place(element: Element): string | undefined {
  let row: Element | null = element;
  while (row && !identities.has(row)) row = row.parentElement;
  return row ? identities.get(row) : undefined;
}

/** 손이 닿을 수 있는 것 하나. what은 어느 줄의 것이고 켜져 있는지다. 다시 그린 것은 이름까지 같아야 같은 것이다. 제 표를 단 단추는 표로 안다. */
interface Seat { el: Element; what: string; name: string | null; box: Area; locked: boolean }
let kinds: Iterable<Element>[] | undefined;
let dialogs: Iterable<HTMLDialogElement> | undefined;
function seats(): Map<Element, Seat> {
  // 문서에는 도형의 선까지 천 개가 넘는 요소가 있다. 소식마다 뒤지지 않도록 웹 엔진이 들고 있는 목록을 쓴다.
  kinds ??= [...['button', 'input', 'select', 'textarea'].map(tag => document.getElementsByTagName(tag)), document.getElementsByClassName('step-grip')];
  dialogs ??= document.getElementsByTagName('dialog');
  const all = new Map<Element, Seat>(), known = new Map<Element, Area>(), modal = [...dialogs].find(d => d.matches(':modal'));
  for (const kind of kinds) for (const el of kind) {
    // 대화상자가 떠 있는 동안 그 밑의 것에는 손이 닿지 않는다. 저절로 걷히면 새로 드러난 것이다.
    if (modal && !modal.contains(el)) continue;
    // 판에 덮인 것은 모두 감춰져 있다. 칸을 보이는 채로 덮는 것은 고치는 판뿐이고, 그것은 고치기가 끝날 때만 저절로 닫힌다(deck.ts의 fresh).
    if (!(el as HTMLElement).offsetWidth || getComputedStyle(el).visibility !== 'visible') continue;
    // 목록의 끝에 잘린 단추는 보이는 데만 있는 것이다. 목록 밑의 알림이 걷혀 목록이 늘어나면 나머지가 새로 드러난다.
    all.set(el, { el, what: [place(el), el.ariaChecked].join('\n'), name: identities.has(el) ? null : el.ariaLabel ?? el.textContent, box: shown(el, known), locked: !!el.closest('[inert]') });
  }
  return all;
}
/** 막 사라졌거나 옮겨 갔거나 잠긴 것들이 있던 자리 */
let gone: { box: Area; at: number }[] = [];
/** at에 여기 닿은 손은 거기 있던 것을 누르려던 손일 수 있는가 */
export const vanished = (x: number, y: number, at: number) => gone.some(g => at - g.at < GUARD_DEFAULTS.reactMs && reaches(x, y, g.box));

/** 앞에 있던 자리(a)를 벗어나지 않았는가. 손끝이 테두리를 넘는 정도는 같은 자리다. */
const stays = (a: Area, b: Area) => b.left > a.left - EDGE && b.top > a.top - EDGE && b.right < a.right + EDGE && b.bottom < a.bottom + EDGE;

/** 화면이 스스로 바뀐다. spare 안의 것은 사용자가 눌러서 바뀌었다. */
export function changing(change: () => void, ...spare: Element[]): void {
  const before = seats(), left = new Set(before.values());
  change();
  for (const now of seats().values()) {
    const same = before.get(now.el), like = (old: Seat) => old.what === now.what && stays(old.box, now.box);
    const old = same ? like(same) && same : [...before.values()].find(old => old.name === now.name && like(old));
    if (old && (old.locked || !now.locked)) left.delete(old);
    if (spare.some(part => part.contains(now.el))) continue;
    if (!old) fresh(now.el);
    // 다시 그린 것은 앞의 것이 나타난 때를 물려받는다.
    else if (old.el !== now.el && since.has(old.el)) since.set(now.el, since.get(old.el)!);
  }
  const at = performance.now();
  gone = gone.filter(g => at - g.at < GUARD_DEFAULTS.reactMs).concat([...left].map(({ box }) => ({ box, at })));
}

const began = new WeakMap<Event, number>();
let down = 0;
/** 이 click을 낸 손가락이 닿은 때를 적는다. */
export const landed = (click: Event, at: number) => { began.set(click, at); };

/** 화면에 한 번 건다. 마우스의 누름도 여기서 거른다. 자판의 누름(detail 0)은 초점이 가 있던 그 단추의 것이다. */
export function watchClicks(): void {
  window.addEventListener('pointerdown', e => { if (e.pointerType !== 'touch') down = e.timeStamp; }, { capture: true, passive: true });
  window.addEventListener('click', e => {
    const button = (e.target as Element).closest('button');
    if (!e.detail || !button || seen(button, began.get(e) ?? down)) return;
    e.preventDefault(); e.stopImmediatePropagation();
  }, true);
}
