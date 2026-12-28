import type { HostView, Legend } from '../../contract/deck-ui.ts';
import { aim, trigger } from './finger.ts';
import { fresh } from './fresh.ts';
import { icon } from './icons.ts';
import { appPicture, monogram } from './picture.ts';
import { setupPhrases, tr } from './strings.ts';

export type Child = Node | string | false | null | undefined;
export function el<K extends keyof HTMLElementTagNameMap>(tag: K, cls = '', ...children: Child[]) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  for (const item of children) if (item) node.append(item);
  return node;
}
export const div = (cls = '', ...kids: Child[]) => el('div', cls, ...kids);
export const span = (cls = '', ...kids: Child[]) => el('span', cls, ...kids);
export const row = (...kids: Child[]) => div('row', ...kids);
export const stack = (...kids: Child[]) => div('stack', ...kids);
export const note = (text: string) => el('p', 'note', text);
export const heading = (text: string) => el('h3', '', text);
export const bold = (text: string) => el('strong', '', text);
// 공백과 원문은 그대로 두어 읽기·검색·복사에 쓰는 문장도 유지한다.
export function setupCopy(text: string, emphasize = false) {
  const action = tr('pairTablet');
  return text.split(setupPhrases).map((part, i) => {
    if (!(i % 2)) return part;
    const pos = emphasize ? part.indexOf(action) : -1;
    return pos < 0 ? span('phrase', part) :
      span('phrase', part.slice(0, pos), bold(action), part.slice(pos + action.length));
  });
}
export function put(node: Node, value: string) {
  if (node.textContent === value) return;
  if (node.firstChild instanceof Text && node.childNodes.length === 1) node.firstChild.data = value;
  else node.textContent = value;
}
export function named<T extends Element>(node: T, label: string) {
  if (node.getAttribute('aria-label') !== label) node.setAttribute('aria-label', label);
  return node;
}
export function btn(label: string, fn: () => void, glyph = '', cls = '') {
  const node = el('button', cls, glyph && icon(glyph), label && span('', label));
  node.type = 'button';
  node.onclick = fn;
  return node;
}
export const tool = (name: string, label: string, fn: () => void, cls = '') => {
  const b = named(btn('', fn, name, 'tool ' + cls), label);
  b.title = label;
  return b;
};
export function chosen<T extends HTMLButtonElement>(b: T, on: boolean) {
  b.setAttribute('aria-pressed', String(on));
  return b;
}
export function select(label: string, items: [string, string][], value: string, change?: (v: string) => void) {
  const s = named(el('select'), label);
  for (const [id, text] of items) s.append(new Option(text, id, false, id === value));
  if (change) s.onchange = () => change(s.value);
  return s;
}
// 안드로이드의 목록과 키보드 조작은 select에 맡기고 닫힌 칸의 화살표만 맞춘다.
export const menuField = (menu: HTMLSelectElement) => span('menu-field', menu, icon('down'));
// 기본 선택 목록을 사용해 터치, 키보드, 화면 읽기 동작을 운영체제에 맡긴다.
export function preference(key: 'lang' | 'skin' | 'theme', items: [string, string][], value: string, change: (id: string) => void, detail = '') {
  const label = tr(key), menu = select(label, items, value, change);
  menu.dataset.pref = key;
  const control = menuField(menu);
  if (key === 'skin') {
    const sample = span('skin-sample');
    sample.ariaHidden = 'true';
    control.prepend(sample);
  }
  const copy = detail ? div('grow', bold(label), note(detail)) : bold(label);
  return div('line preference', copy, span('spacer'), control);
}
export const editField = (label: string, control: HTMLInputElement | HTMLSelectElement, ...after: Child[]) =>
  div('line edit-field', bold(tr(label)), div('field-value', control instanceof HTMLSelectElement ? menuField(control) : control, ...after));
export function field(label: string, value: string, max = 32) {
  const input = named(el('input'), label);
  input.defaultValue = value;
  input.maxLength = max;
  input.placeholder = label;
  return input;
}
// 스크롤하는 목록 안에는 적용하지 않는다. 움직이지 않는 판만 엔진의 대상이다.
export function glass<T extends HTMLElement>(node: T, kind: 'key' | 'chip' | 'well' | 'pill' | 'slab' | 'sheet') {
  node.dataset.glass = kind;
  return node;
}
export function mark(host?: HostView, shapeOnly = false) {
  const node = span('mark m' + (host?.mark ?? 0), shapeOnly ? '' : host ? String(host.mark) : '–');
  node.ariaHidden = 'true';           // 옆에 언제나 이름이 있다
  return node;
}
// 같은 이름을 쓸 수 있으므로 모양을 볼 수 없을 때는 포트 번호도 읽는다.
export function portPrefix(h: HostView, hosts: HostView[]) {
  return hosts.some(other => other.id !== h.id && other.name === h.name)
    ? tr('portNumber').replace('{n}', String(h.mark)) + ', ' : '';
}
export function portButton(h: HostView, hosts: HostView[], act: () => void, prefix = '') {
  const b = btn(prefix + h.name, act);
  b.prepend(mark(h));
  return named(b, prefix + portPrefix(h, hosts) + h.name);
}
export function validIcon(uri: string | null): uri is string {
  return !!uri && (/^data:image\/png;base64,[a-zA-Z0-9+/]+={0,2}$/.test(uri)
    || /^icon\/[\p{L}\p{N}_-][\p{L}\p{N}_. -]*\.png$/u.test(uri));
}
export function badge(name: string, uri: string | null) {
  const fallback = () => {
    const { letters, tone } = monogram(name);
    const mark = span('badge monogram', span(/^[A-Z0-9]{2}$/.test(letters) ? 'two' : '', letters));
    mark.dataset.tone = String(tone);
    mark.ariaHidden = 'true';
    return mark;
  };
  if (!validIcon(uri)) return fallback();
  const img: HTMLImageElement = appPicture('badge', uri, () => img.replaceWith(fallback()));
  return img;
}
export function legend(l: Legend) {
  if (l.kind === 'host' || l.kind === 'none') return '';
  return l.keys?.join(l.keys.some(k => /[⌘⌥⌃⇧]/.test(k)) ? '' : '+') ?? '';
}
export function check(label: string, value: boolean, fn: (v: boolean) => void) {
  const node = btn(label, () => fn(!value), '', 'check');
  node.setAttribute('role', 'switch');
  node.ariaChecked = String(value);
  node.append(span('switch'));
  return node;
}
export function segments(label: string, ...choices: HTMLButtonElement[]) {
  const control = named(div('segments', ...choices), label);
  control.setAttribute('role', 'group');
  return control;
}
export const group = (...items: Child[]) => div('group', ...items);
export const line = (...items: Child[]) => div('line', ...items);
export const panel = (...items: Child[]) => div('panel', ...items);
export function confirmRow(target: HTMLElement, question: string, run: () => void) {
  const opener = trigger();
  const cancel = btn(tr('cancel'), () => {
    target.replaceChildren(...original);
    target.classList.remove('confirming');
    const back = opener?.isConnected ? opener : target.querySelector('button');
    if (back) aim(back);
  });
  target.classList.add('confirming');
  const original = [...target.childNodes];
  target.replaceChildren(bold(question), row(cancel, btn(tr('yes'), () => { target.classList.remove('confirming'); run(); }, '', 'danger')));
  // 두 번 두드린 손이나 마우스가 묻자마자 '예'를 누르지 않게 한다.
  fresh(target);
  aim(cancel);
}
export const svg = <K extends keyof SVGElementTagNameMap>(tag: K) =>
  document.createElementNS('http://www.w3.org/2000/svg', tag);
