import { aim, meant, touching } from './finger.ts';
import { changing, identity } from './fresh.ts';
import { GUARD_DEFAULTS } from './guard.ts';

const selector = 'button:not(:disabled),input:not(:disabled),select:not(:disabled),[tabindex="0"]';
/** 지금 초점을 받을 수 있는가. 접히거나 잠기거나 가려진 요소에 초점을 주면 초점이 문서 밖으로 사라진다. */
export const reachable = (el: Element | null): el is HTMLElement => el instanceof HTMLElement && el !== document.body &&
  !el.closest('[hidden],[inert]') && el.getClientRects().length > 0 && getComputedStyle(el).visibility === 'visible';

document.addEventListener('keydown', e => {
  if (e.key !== 'Escape' && !e.metaKey && !e.ctrlKey && !e.altKey) document.documentElement.classList.add('keyboard');
  // 누르고 있는 Enter는 단추를 거듭 누른다. 두 번 눌러 확인하는 키와 승인 목록이 한 번에 넘어가지 않게 한다.
  if (e.repeat && e.key === 'Enter' && (e.target as Element).closest?.('button')) e.preventDefault();
}, true);
document.addEventListener('pointerdown', () => document.documentElement.classList.remove('keyboard'), true);

// Android는 자판이 나타날 때 초점을 옮기지 않고 WebView 높이만 줄인다.
export function keepFieldVisible(body: HTMLElement) {
  const EDGE = 24;       // 목록의 끝이 흐려지는 너비. sheets.css의 --melt-*와 같다.
  function reveal() {
    const field = document.activeElement;
    if (!(field instanceof HTMLInputElement) || !body.contains(field)) return;
    const pane = body.getBoundingClientRect(), box = field.getBoundingClientRect();
    // 공간이 있으면 키 번호나 '컴퓨터' 제목도 잘리지 않게 함께 올린다.
    if (innerHeight <= 540) {
      let context = field.closest('.line');
      while (context?.previousElementSibling && !context.matches('h3')) context = context.previousElementSibling;
      const top = context?.getBoundingClientRect().top;
      if (top !== undefined && box.bottom - top + EDGE * 2 <= pane.height) {
        body.scrollTop += top - pane.top - EDGE;
        return;
      }
    }
    if (box.top < pane.top + EDGE || box.bottom > pane.bottom - EDGE)
      body.scrollTop += (box.top + box.bottom - pane.top - pane.bottom) / 2;
  }
  body.addEventListener('focusin', reveal);
  new ResizeObserver(reveal).observe(body);
}

export function focusFirst(parent: HTMLElement) {
  const first = touching() ? undefined : [...parent.querySelectorAll<HTMLElement>(selector)].find(reachable);
  (first ?? parent).focus({ preventScroll: true });
}
export function cycleFocus(parent: HTMLElement, e: KeyboardEvent) {
  if (e.key !== 'Tab') return;
  const items = [...parent.querySelectorAll<HTMLElement>(selector)].filter(reachable);
  const first = items[0], last = items.at(-1);
  if (!first || !last) { e.preventDefault(); parent.focus(); return; }
  if (!items.includes(document.activeElement as HTMLElement) || document.activeElement === (e.shiftKey ? first : last)) {
    e.preventDefault(); (e.shiftKey ? last : first).focus();
  }
}

// 이름 편집과 확인은 같은 대상에만 유지한다. 한글 조합 중에는 input을 문서에서 떼지도 않는다.
function pendingRow(element: Element) {
  const input = element.querySelector('input');
  if (input?.type === 'range') return input.dataset.drag === 'true';
  return element.matches('.confirming') || element.querySelector('.confirming,.advanced.open') ||
    input && (input === document.activeElement || input.value !== input.defaultValue);
}

// 누르고 있는 것을 갈아 끼우면 그 누름이 사라진다. 떼어 실행될 때까지 새 모습을 들고 있다가 바꾼다. 얹혀 있는 손은 누르는 손이 아니다.
interface Hand { button: Element; at: number; up: boolean }
const hands = new Map<number, Hand>();
const waiting = new Map<Element, () => void>();
const pressed = (parent: Element) => [...hands.values()].some(h => parent.contains(h.button) && performance.now() - h.at < GUARD_DEFAULTS.palmMs);
/** parent 안의 단추를 누르고 있으면 true. 그때는 떼어 할 일을 다 한 다음에 change를 한 번 부른다. */
export function busy(parent: Element, change: () => void): boolean {
  waiting.delete(parent);
  if (!pressed(parent)) return false;
  waiting.set(parent, change);
  return true;
}
function catchUp() {
  for (const [parent, change] of [...waiting]) if (!busy(parent, change)) changing(change);
}
function letGo(id: number, hand: Hand) {
  if (hands.get(id) === hand) hands.delete(id);
  catchUp();
}
document.addEventListener('pointerdown', e => {
  const button = e.pointerType === 'touch' ? meant(e.clientX, e.clientY) : (e.target as Element).closest('button');
  if (!button) return;
  hands.set(e.pointerId, { button, at: performance.now(), up: false });
  window.setTimeout(catchUp, GUARD_DEFAULTS.palmMs + 20);
}, true);
// 창이 가려지면 떼었다는 소식이 오지 않는다.
window.addEventListener('blur', () => { hands.clear(); catchUp(); });
for (const type of ['pointerup', 'pointercancel']) document.addEventListener(type, e => {
  const id = (e as PointerEvent).pointerId, hand = hands.get(id);
  if (!hand) return;
  hand.up = true;
  // click이 오지 않는 누름(밖에서 떼거나 끊긴 접촉)은 여기서 끝난다. 손가락의 click은 바쁠 때 늦게 올 수 있다.
  window.setTimeout(letGo, 300, id, hand);
}, true);
// 단추가 할 일을 다 한 다음이다.
window.addEventListener('click', () => { for (const [id, hand] of [...hands]) if (hand.up) letGo(id, hand); });

export function refreshBody(parent: HTMLElement, next: HTMLElement, moved: boolean) {
  const current = parent.firstElementChild, y = parent.scrollTop;
  if (moved || !current || current.className !== next.className) {
    parent.replaceChildren(next); parent.scrollTop = 0; return;
  }
  if (busy(parent, () => { if (parent.firstElementChild === current) refreshBody(parent, next, false); })) return;
  const active = document.activeElement!, index = [...current.querySelectorAll(selector)].indexOf(active);
  const seat = [...current.children].findIndex(item => item.contains(active)), home = current.children[seat];
  const id = home && identity(home), inner = id ? [...home.querySelectorAll(selector)].indexOf(active) : -1;
  const rows = new Map<string, Element>();
  const incoming = new Map([...next.children].map(row => [identity(row), row]));
  for (const old of [...current.children]) {
    const key = identity(old);
    const replacement = key && incoming.get(key);
    if (replacement && pendingRow(old)) {
      rows.set(key!, old);
      const input = old.querySelector('input'), name = replacement.querySelector('input')?.value;
      if (input && input.value === name) input.defaultValue = name;
      const reading = old.querySelector('.reading');
      if (reading) reading.textContent = replacement.querySelector('.reading')?.textContent ?? '';
    } else old.remove();
  }
  let cursor = current.firstElementChild;
  for (const item of [...next.children]) {
    const keep = rows.get(identity(item) ?? '');
    if (!keep) current.insertBefore(item, cursor);
    else {
      if (cursor !== keep) current.insertBefore(keep, cursor);
      cursor = keep.nextElementSibling;
    }
  }
  parent.scrollTop = y;
  if (index < 0 || active.isConnected) return;
  const items = [...current.children] as HTMLElement[], same = id && items.find(item => identity(item) === id);
  // 줄이 사라졌으면 그 자리에 온 줄에 초점을 둔다. 단추에 두면 잇달아 누른 한 번이 읽지 않은 줄에 닿는다.
  const beside = id && !same ? items.slice(seat).find(identity) ?? items.findLast(identity) ?? items[0] : undefined;
  if (beside) beside.tabIndex = -1;
  const buttons = (same || current).querySelectorAll<HTMLElement>(selector);
  aim(beside ?? buttons[Math.min(same ? inner : index, buttons.length - 1)] ?? parent);
}
