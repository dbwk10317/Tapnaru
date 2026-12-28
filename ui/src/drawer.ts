import { btn, div, el, named, put, span, tool } from './dom.ts';
import { aim, under } from './finger.ts';
import { seize, SLOP } from './flow.ts';
import { cycleFocus } from './focus.ts';
import { look } from './palm.ts';
import { tr } from './strings.ts';

type Swipe = {
  id: number; x: number; y: number; start: number; width: number; drag: boolean;
  outside: boolean; slop: number; previous: number; at: number; speed: number; open: boolean;
};

/** 손을 떼거나 애니메이션을 되돌릴 때도 같은 위치에서 이어 간다.
 * 덱은 첫 프레임부터 마지막 프레임까지 잠그고, 조작부는 완전히 열린 뒤에만 받는다. */
export function createDrawer(rail: HTMLElement, block: (active: boolean) => void, cancel: (closing: boolean) => void,
    reduced: () => boolean, reading: () => boolean) {
  const toggle = btn('', () => settle(true), '', 'tool drawer-toggle');
  toggle.append(span('menu-bars'));
  const edge = div('drawer-edge'), veil = div('drawer-veil'), title = el('h2');
  edge.ariaHidden = veil.ariaHidden = 'true';
  const close = tool('close', '', () => settle(false), 'drawer-close');
  const messages = div('drawer-messages');
  const panel = div('drawer-panel', div('drawer-head', title, close), messages, rail);
  const layer = div('drawer', veil, panel);
  layer.id = 'quick-controls';
  layer.hidden = true;
  layer.tabIndex = -1;
  layer.setAttribute('role', 'dialog');
  layer.ariaModal = 'true';
  toggle.ariaExpanded = 'false';
  toggle.setAttribute('aria-haspopup', 'dialog');
  toggle.setAttribute('aria-controls', layer.id);
  let swipe: Swipe | undefined, motion: Animation | undefined, fade: Animation | undefined;
  let target = false, fraction = 0;
  function sync(allowed: boolean) {
    const label = tr('railView');
    put(title, label); named(layer, label); named(toggle, label);
    toggle.title = label;
    named(close, tr('close')); close.title = tr('close');
    toggle.disabled = !allowed;
    edge.hidden = !allowed || reading();
    if (!allowed) reset();
  }
  function activate() {
    if (!layer.hidden) return;
    layer.hidden = false;
    rail.inert = true;
    block(true);
    rail.scrollTop = 0;
    layer.focus({ preventScroll: true });
  }
  function deactivate(restore: boolean) {
    if (layer.hidden) return;
    layer.hidden = true;
    rail.inert = true;
    block(false);
    if (restore && !toggle.disabled) aim(toggle);
  }
  const transform = (n: number) => 'translate3d(calc((100% + var(--off)) * ' + (1 - n) + '),0,0)';
  function paint(n: number) {
    fraction = Math.max(0, Math.min(1, n));
    panel.style.transform = transform(fraction);
    veil.style.opacity = String(fraction);
  }
  function interrupt() {
    if (!motion) return;
    const current = Number(getComputedStyle(veil).opacity);
    motion.cancel(); fade?.cancel(); motion = fade = undefined;
    paint(current);
  }
  function reset() {
    swipe = undefined;
    if (layer.hidden) return;
    motion?.cancel(); fade?.cancel(); motion = fade = undefined;
    target = false; toggle.ariaExpanded = 'false';
    cancel(true); paint(0); deactivate(false);
  }
  function settle(open: boolean, instant = false) {
    if (open && toggle.disabled || !open && layer.hidden) return;
    swipe = undefined;
    interrupt();
    if (open) activate();
    else cancel(true);
    target = open; toggle.ariaExpanded = String(open);
    rail.inert = true;
    const from = fraction, to = Number(open);
    paint(to);
    const done = () => {
      motion = fade = undefined;
      if (!open) { deactivate(true); return; }
      rail.inert = false;
      aim(close);
    };
    const distance = Math.abs(to - from);
    if (instant || reduced() || distance < .002) { done(); return; }
    const timing = { duration: 112 + (open ? 196 : 148) * Math.sqrt(distance), easing: 'cubic-bezier(.22,.8,.22,1)' };
    fade = veil.animate([{ opacity: from }, { opacity: to }], timing);
    motion = panel.animate([{ transform: transform(from) }, { transform: transform(to) }], timing);
    const slide = motion;
    slide.onfinish = () => { if (motion === slide) done(); };
  }
  function key(e: KeyboardEvent) {
    cycleFocus(layer, e);
    if (e.key === 'Escape' || e.key === 'BrowserBack') {
      e.preventDefault();
      if (!e.repeat) settle(false);
    }
  }
  // 접근성 서비스가 직전에 읽은 단추로 지연된 click을 보내도 가려진 명령을 실행하지 않는다.
  document.addEventListener('click', e => {
    const at = e.target as Element;
    if (!at.closest?.('button,input,select')) return;
    if (layer.hidden ? !layer.contains(at) : layer.contains(at) && !(rail.inert && rail.contains(at))) return;
    e.preventDefault(); e.stopImmediatePropagation();
  }, true);
  function abandon() {
    const s = swipe;
    swipe = undefined;
    if (s?.drag) settle(s.open);
  }
  document.addEventListener('pointerdown', e => {
    if (swipe) { abandon(); return; }
    if (toggle.disabled || !e.isPrimary || e.button || look(e) === 'palm') return;
    if (layer.hidden && e.clientX < innerWidth - 32) return;
    const hit = under(e), outside = hit === veil;
    if (layer.hidden ? hit !== edge : !outside && !panel.contains(hit)) return;
    // 음량·가로 스크롤·읽기 프로그램은 각자의 손짓을 우선한다.
    if (!outside && (reading() || hit?.closest('.fader,input,select,.output-name,.drawer-close'))) return;
    swipe = { id: e.pointerId, x: e.clientX, y: e.clientY, start: 0, width: 0, drag: false,
      outside, slop: hit?.closest('button') ? 32 : SLOP, previous: e.clientX, at: e.timeStamp, speed: 0, open: target };
  }, true);
  document.addEventListener('pointermove', e => {
    const s = swipe;
    if (!s || s.id !== e.pointerId) return;
    if (look(e) === 'palm') { abandon(); return; }
    const dx = e.clientX - s.x, dy = e.clientY - s.y;
    if (!s.drag) {
      if (Math.max(Math.abs(dx), Math.abs(dy)) < s.slop) return;
      if (reading() || Math.abs(dx) < Math.abs(dy) * 1.15 || !s.open && dx > 0 || s.open && dx < 0 && !motion) { abandon(); return; }
      s.drag = true;
      seize(s.id); interrupt(); activate(); cancel(false);
      rail.inert = true;
      layer.setPointerCapture(s.id);
      s.width = layer.clientWidth - panel.offsetLeft;
      s.start = fraction;
    }
    const dt = e.timeStamp - s.at;
    if (dt > 0) {
      const v = (e.clientX - s.previous) / dt;
      s.speed = dt > 64 ? v : s.speed * .35 + v * .65;
      s.at = e.timeStamp; s.previous = e.clientX;
    }
    paint(s.start - dx / s.width);
  }, true);
  document.addEventListener('pointerup', e => {
    const s = swipe;
    if (!s || s.id !== e.pointerId) return;
    if (look(e) === 'palm') { abandon(); return; }
    swipe = undefined;
    if (s.drag) {
      const flick = e.timeStamp - s.at < 80 && Math.abs(s.speed) > .48 && Math.abs(e.clientX - s.x) > 18;
      settle(flick ? s.speed < 0 : fraction >= .5);
    } else if (s.outside && under(e) === veil && Math.hypot(e.clientX - s.x, e.clientY - s.y) < SLOP) settle(false);
  }, true);
  document.addEventListener('pointercancel', e => { if (e.pointerId === swipe?.id) abandon(); }, true);
  layer.addEventListener('lostpointercapture', e => { if (e.target === layer && e.pointerId === swipe?.id) abandon(); });
  window.addEventListener('blur', abandon);
  window.addEventListener('resize', abandon);
  document.addEventListener('visibilitychange', () => { if (document.hidden) reset(); });
  return { layer, messages, toggle, edge, sync, key, reset, open: () => settle(true, true), get active() { return !layer.hidden; } };
}
