import type { Palette } from '../../../contract/deck-ui.ts';
import { KINDS, LEAN, LOOK, SPOTS, type Theme } from './look.ts';
import { color, luminance, TOP } from './ramps.ts';
import { box, clipper, colours, kindOf, values, watch, type Box, type Change, type Values } from './read.ts';
import { RAMP, ROWS, STRIDE, type Painter, type Scene } from './shader.ts';
import { Spring } from './spring.ts';

/** 지도는 1280×800 화면을 가로세로 1.16배로 덮는다. */
const FIELD = { w: 1280, h: 800, span: 1.16 };
const PILL = KINDS.indexOf('pill'), SLAB = KINDS.indexOf('slab'), WELL = '[data-glass=well]';
const SHRINK = .03;                  // 누르면 줄어드는 비율
const LATE = 120;                    // 관계 선택자로만 바뀐 모습을 거두는 마지막 확인(ms)
const FEEL = .3;                     // :active는 알림 없이 바뀌므로 손이 닿은 뒤 잠깐 지켜본다(초)
const PACE = 15;                     // 빛이 흐르는 동안 화면 전체를 다시 그리는 가장 짧은 사이(ms). 90Hz에서는 한 프레임씩 거른다.
const STUCK = 100;                   // 그래픽 칩이 마쳤다고 하지 않아도 이만큼 지나면 다시 그린다(ms)

interface Body {
  el: HTMLElement; kind: number; css: CSSStyleDeclaration; clip: HTMLElement | null;
  at: Box; want: Values;
  on: Spring; press: Spring; milk: Spring; level: Spring; live: Spring;
  /** 알약이 놓인 홈 */
  home: HTMLElement | null;
  /** 알약의 왼쪽과 오른쪽 끝. 따로 움직여 물방울처럼 늘어난다. 홈이 통째로 옮겨지거나 커져도 떨어지지 않게 홈 안에서 잰다. */
  left: Spring; right: Spring;
  charge: number; touch: [number, number]; spread: number;
  /** 스스로 움직이는 중이라 프레임마다 자리를 다시 읽는다. */
  follow: boolean; gone: boolean;
  /** 지난번에 화면에 있었는가 */
  lit: boolean;
}

export function curve(palette: Palette, theme: Theme): Float32Array {
  const out = new Float32Array(RAMP * 3);
  for (let i = 0; i < RAMP; i++) {
    const c = color(palette, luminance(theme, i / (RAMP - 1) * TOP));
    for (let k = 0; k < 3; k++) {
      const v = Math.min(1, Math.max(0, c[k]!));
      out[i * 3 + k] = v <= .0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - .055;
    }
  }
  return out;
}

/** 지도에서 화면이 보는 네모. 비율이 달라도 지도 밖을 보지 않는다. */
export function view(width: number, height: number, scale: number, dx: number, dy: number): [number, number, number, number] {
  const cover = Math.max(width / scale / FIELD.w, height / scale / FIELD.h);
  const w = FIELD.w * FIELD.span, h = FIELD.h * FIELD.span;
  const sx = 1 / (scale * cover * w), sy = 1 / (scale * cover * h);
  const edge = (span: number, size: number) => Math.max(0, (1 - span * size) / 2);
  const clamp = (n: number, room: number) => Math.min(room, Math.max(-room, n));
  return [sx, sy, .5 - sx * width / 2 + clamp(dx / w, edge(sx, width)), .5 - sy * height / 2 + clamp(dy / h, edge(sy, height))];
}

export class Engine {
  private painter: Painter;
  private canvas: HTMLCanvasElement;
  private root = document.documentElement;
  private rootCss = getComputedStyle(this.root);
  private bodies = new Map<HTMLElement, Body>();
  private order: Body[] = [];
  private change: Change = { all: true, under: new Set() };
  private data = new Float32Array(STRIDE * 48);
  private sent = new Float32Array(STRIDE * 48);
  /** 마지막에 그린 판의 수. -1이면 화면 전체를 새로 그린다. */
  private count = -1;
  private state = '';
  private raf = 0;
  private late = 0;
  private final = false;
  private started = false;
  private last = 0;
  /** 빛을 마지막으로 옮겨 그린 때 */
  private shone = 0;
  private scale = 1;
  private theme: Theme = 'dark';
  private skin?: string;
  private palette: Palette | null = null;
  /** 앱의 색들. 맨 뒤가 가장 새것이다. 앞의 것은 새 색의 물결이 아직 다 덮지 못한 색이고, flow는 앞의 색을 덮은 정도다. */
  private tints: { palette: Palette; ramp: Float32Array; flow: Spring }[] = [];
  private x = new Spring(0);
  private y = new Spring(0);
  private scene: Scene = { view: [0, 0, 0, 0], flow: [1, 1, 1], sky: new Float32Array(9), wash: 0, milk: [], pill: [], live: [], ink: [] };
  private paint = colours();
  private hands = new Map<number, { x: number; y: number; body: Body | undefined }>();
  private feeling = new Map<Body, number>();
  private calm = matchMedia('(prefers-reduced-motion: reduce)');
  private ends: (() => void)[] = [];
  private onfirst: (() => void) | null;
  private measure: () => void;

  constructor(canvas: HTMLCanvasElement, painter: Painter, onfirst: () => void) {
    this.canvas = canvas;
    this.painter = painter;
    this.onfirst = onfirst;
    this.ends.push(watch(this.root, c => this.touch(c)));
    const size = new ResizeObserver(entries => this.resize(entries[0]!));
    size.observe(canvas);
    this.ends.push(() => size.disconnect());
    this.measure = () => { size.unobserve(canvas); size.observe(canvas); };
    // 크기는 그대로이고 화면 배율만 바뀌면 크기 관찰은 조용하다. 이 알림도 빠질 수 있어 그릴 때마다 한 번 더 견준다.
    let ratio: MediaQueryList;
    const turned = () => {
      ratio?.removeEventListener('change', turned);
      ratio = matchMedia(`(resolution: ${devicePixelRatio}dppx)`);
      ratio.addEventListener('change', turned);
      this.measure();
    };
    turned();
    this.ends.push(() => ratio.removeEventListener('change', turned));
    const hear = (name: string, target: EventTarget, fn: (e: Event) => void, options = {}) => {
      target.addEventListener(name, fn, { passive: true, ...options });
      this.ends.push(() => target.removeEventListener(name, fn, options));
    };
    hear('pointerdown', window, e => this.hand(e as PointerEvent, true), { capture: true });
    hear('pointermove', window, e => this.slip(e as PointerEvent), { capture: true });
    for (const name of ['pointerup', 'pointercancel']) hear(name, window, e => this.hand(e as PointerEvent, false), { capture: true });
    hear('scroll', document, () => this.touch(), { capture: true });
    // 보이지 않는 동안 화면이 거둬 간 그림이 있을 수 있다.
    hear('visibilitychange', document, () => { this.count = -1; this.touch(); });
    hear('change', this.calm, () => this.touch());
    this.touch();
  }

  /** 속성이 바뀌지 않고 배치만 달라졌을 때 부른다. */
  touch(c: Change = { all: true, under: new Set() }) {
    if (c.all) this.change.all = true;
    else for (const e of c.under) this.change.under.add(e);
    this.wake();
  }

  stop() {
    cancelAnimationFrame(this.raf);
    clearTimeout(this.late);
    for (const end of this.ends) end();
    this.ends = [];
    this.raf = -1;
  }

  private wake() {
    if (!this.raf) this.raf = requestAnimationFrame(now => this.frame(now));
  }

  private resize(entry: ResizeObserverEntry) {
    // 배율이 1.25처럼 어중간하면 반올림이 한 픽셀 어긋날 수 있어, 화면에 실제로 놓인 픽셀 수를 쓴다.
    const real = entry.devicePixelContentBoxSize?.[0], ratio = devicePixelRatio;
    const whole = (size: number | undefined, css: number) => size && Math.abs(size - css * ratio) < 2 ? size : Math.round(css * ratio);
    const w = whole(real?.inlineSize, this.canvas.clientWidth), h = whole(real?.blockSize, this.canvas.clientHeight);
    if (!w || !h || this.canvas.width === w && this.canvas.height === h && this.scale === ratio) return;
    this.canvas.width = w;
    this.canvas.height = h;
    this.scale = ratio;
    this.painter.size(w, h);
    this.count = -1;
    this.change.all = true;
    // 크기를 바꾸면 캔버스가 비므로 같은 프레임 안에서 다시 그린다.
    if (this.raf >= 0) { cancelAnimationFrame(this.raf); this.frame(performance.now()); }
  }

  private hand(e: PointerEvent, down: boolean) {
    const el = down && (e.target as Element | null)?.closest?.<HTMLElement>('[data-glass]');
    // 어디에서 떼든 처음 누른 판의 눌림을 거둔다.
    const body = el ? this.bodies.get(el) : this.hands.get(e.pointerId)?.body;
    if (down) this.hands.set(e.pointerId, { x: e.clientX, y: e.clientY, body }); else this.hands.delete(e.pointerId);
    if (!body) return;
    if (down) this.aim(body, e.clientX, e.clientY);
    this.feel(body);
  }
  /** 손가락이 많이 미끄러지면 브라우저가 떼기 전에 :active를 거둔다. */
  private slip(e: PointerEvent) {
    const body = this.hands.get(e.pointerId)?.body;
    if (body?.want.press) this.feel(body);
  }
  private feel(body: Body) {
    this.feeling.set(body, FEEL);
    this.wake();
  }
  private aim(b: Body, x: number, y: number) {
    b.touch = [x - b.at.x - b.at.w / 2, y - b.at.y - b.at.h / 2];
  }

  private frame(now: number) {
    this.raf = 0;
    if (this.started && this.scale !== devicePixelRatio) this.measure();
    // 쉬다 깨어난 첫 프레임도 한 걸음은 움직인다.
    const dt = this.last ? Math.min(.1, Math.max(.001, (now - this.last) / 1000)) : 1 / 90;
    const still = this.root.dataset.motion === 'reduced' || this.calm.matches;
    const { change } = this, changed = change.all || change.under.size > 0;
    this.change = { all: false, under: new Set() };
    if (changed) this.read(change);
    const check = changed && !this.final;
    this.final = false;
    for (const [b, left] of this.feeling) {
      this.values(b);
      if (left > dt) this.feeling.set(b, left - dt); else this.feeling.delete(b);
    }
    for (const b of this.order) if (b.follow || b.home && this.bodies.get(b.home)?.follow) this.place(b);
    const flowing = this.ambience(changed, dt, still);
    let moving = flowing;
    for (const b of this.order) moving = this.advance(b, dt, still) || moving;
    if (this.order.some(b => b.gone && b.on.x === 0)) this.sweep();
    this.show(now, flowing);
    if (moving || this.feeling.size || this.order.some(b => b.follow)) {
      this.last = now;
      this.wake();
    } else {
      this.last = 0;
    }
    if (check) {
      clearTimeout(this.late);
      this.late = window.setTimeout(() => { this.final = true; this.touch(); }, LATE);
    }
  }

  /** 바뀐 요소 아래의 유리만 값을 다시 읽고, 자리는 모두 다시 읽는다. */
  private read(change: Change) {
    const nodes = document.querySelectorAll<HTMLElement>('[data-glass]'), live = new Set(nodes);
    for (const b of this.order) if (!live.has(b.el) && !b.gone) { b.gone = true; b.want = { ...b.want, on: 0, press: 0, charge: 0 }; b.follow = false; }
    const clips = new Map<HTMLElement | null, HTMLElement | null>();
    for (const el of nodes) {
      const kind = kindOf(el);
      if (kind < 0) continue;
      let b = this.bodies.get(el);
      // 떼어 냈던 요소가 녹는 중에 돌아왔다.
      const back = !!b?.gone;
      if (back) b!.gone = false;
      if (b && b.kind !== kind) { this.bodies.delete(el); b = undefined; }
      if (b && !back && !change.all && !touched(el, change.under)) continue;
      b ??= this.adopt(el, kind);
      this.values(b);
      // 자르는 조상은 화면 너비나 조상의 상태에 따라 달라진다. 한 판의 키는 부모가 같아 한 번만 찾는다.
      const home = el.parentElement;
      if (!clips.has(home)) clips.set(home, clipper(el));
      b.clip = clips.get(home)!;
    }
    for (const b of this.order) if (!b.gone) this.place(b);
    // 바닥, 키, 알약, 시트 차례로 겹친다. 끌고 있는 키는 다른 키보다 위다.
    this.order.sort((a, b) => a.kind - b.kind || a.want.z - b.want.z);
  }

  /** 새로 생긴 요소. 같은 구실을 하던 요소가 갈아 끼워진 것이면 그 모습에서 이어 간다. */
  private adopt(el: HTMLElement, kind: number): Body {
    const role = el.classList[0], css = getComputedStyle(el);
    const old = [...this.bodies.values()].find(b => b.gone && b.kind === kind && b.el.classList[0] === role);
    if (old) {
      this.bodies.delete(old.el);
      Object.assign(old, { el, css, home: home(el, kind), gone: false, follow: false });
      this.bodies.set(el, old);
      return old;
    }
    const zero = () => new Spring(0);
    const b: Body = {
      el, kind, css, home: home(el, kind), clip: null, at: { x: 0, y: 0, w: 0, h: 0, r: 1, s: 1 }, want: values(css, el),
      on: zero(), press: zero(), milk: zero(), level: zero(), live: zero(), left: zero(), right: zero(),
      charge: 0, touch: [0, 0], spread: 0, follow: false, gone: false, lit: false,
    };
    b.milk.snap(b.want.milk); b.level.snap(b.want.level);
    if (!this.started) { b.on.snap(b.want.on); b.live.snap(b.want.live); }
    this.bodies.set(el, b);
    this.order.push(b);
    return b;
  }

  private values(b: Body) {
    if (b.gone) return;
    const was = b.want.press;
    b.want = values(b.css, b.el);
    if (b.want.press && !was) {
      // 여러 손가락 가운데 이 판에 닿은 손가락을 찾는다. 키보드로 누르면 가운데다.
      b.touch = [0, 0];
      for (const h of this.hands.values()) {
        const { x, y, w, h: tall } = b.at;
        if (h.x >= x - 12 && h.x <= x + w + 12 && h.y >= y - 12 && h.y <= y + tall + 12) this.aim(b, h.x, h.y);
      }
    }
    b.follow = b.el.getAnimations().length > 0;
  }

  private place(b: Body) {
    const at = box(b.el, b.want.corner);
    if (b.follow) b.follow = b.el.getAnimations().length > 0;
    if (!at) { b.want.on = 0; b.lit = false; return; }      // 접히면 있던 자리에서 녹는다
    const fresh = b.on.x === 0 || b.at.w === 0, lit = b.want.on > 0;
    b.at = at;
    if (b.kind !== PILL) return;
    // 알약 위의 글자는 한순간에 나타난다. 알약도 그 프레임에 글자가 읽힐 만큼 와 있어야 한다.
    if (lit && !b.lit) b.on.snap(Math.max(b.on.x, b.want.on * .95));
    b.lit = lit;
    // 알약을 다른 단추로 옮겨 끼우면 홈은 그대로여도 새로 찾아야 한다.
    b.home = home(b.el, b.kind);
    const [x, s] = this.inner(b);
    b.left.to = (at.x - x) / s; b.right.to = (at.x + at.w - x) / s;
    if (fresh) { b.left.snap(); b.right.snap(); }
  }
  /** 알약이 놓인 홈의 왼쪽 끝과 배율 */
  private inner(b: Body): [number, number] {
    const at = b.home && this.bodies.get(b.home)?.at;
    return at && at.w ? [at.x, at.s] : [0, 1];
  }

  private sweep() {
    for (const b of this.order) if (b.gone && b.on.x === 0) this.bodies.delete(b.el);
    this.order = this.order.filter(b => !b.gone || b.on.x > 0);
  }

  /** 방의 빛: 화면의 밝기, 앱의 색, 보는 자리 */
  private ambience(changed: boolean, dt: number, still: boolean): boolean {
    if (changed) {
      const { dataset } = this.root;
      // 첫 상태를 받기 전의 CSS도 밝은 화면이다. 어두운 화면으로 시작할 때 강조색을 꼭 다시 읽는다.
      const theme: Theme = dataset.theme === 'dark' ? 'dark' : 'light', palette = (dataset.palette ?? 'silver') as Palette;
      const first = !this.palette, themed = first || theme !== this.theme || dataset.skin !== this.skin;
      if (themed || palette !== this.palette) {
        if (themed) this.tints = [];
        this.theme = theme; this.palette = palette; this.skin = dataset.skin;
        const token = (name: string) => this.paint(this.rootCss.getPropertyValue(name) || '#888');
        if (themed) {
          this.scene.wash = Number(this.rootCss.getPropertyValue('--wash-strength')) || 0;
          if (this.scene.wash) this.scene.sky.set(['--sky-left', '--sky-right', '--sky-low'].flatMap(token));
        }
        // 우윳빛 위로 차오르는 색은 그 위에 놓인 기호와 반대쪽이라야 보인다. 밝은 화면의 우윳빛은 이미 앱의 색이다.
        const ink = token(theme === 'light' ? '--ink' : '--accent-ink');
        Object.assign(this.scene, { milk: token('--milk-fill'), pill: token('--pill-fill'), live: token('--live-fill'), ink });
        this.count = -1;
      }
      const spot = SPOTS[palette] ?? SPOTS.silver, lean = Math.sign(Number(dataset.lean) || 0) * LEAN;
      this.x.to = spot[0] + lean; this.y.to = spot[1];
      if (first) { this.x.snap(); this.y.snap(); }
    }
    const waiting = this.tint(this.palette!, still);
    if (still) { for (const s of [...this.tints.map(t => t.flow), this.x, this.y]) s.snap(); return false; }
    let moving = this.x.step(dt, 1.1, 1, .05) || waiting;
    moving = this.y.step(dt, 1.1, 1, .05) || moving;
    for (const { flow } of this.tints) moving = flow.step(dt, .8, 1) || moving;
    // 다 지나간 물결 밑의 색은 보이지 않는다.
    this.tints.splice(0, Math.max(0, this.tints.findLastIndex(t => t.flow.x === 1)));
    return moving;
  }
  /**
   * 지금 앱의 색이 아직 뜨지 않았으면 띄운다. 물결이 지나는 도중이면 앞의 것은 마저 가고 새 물결이 그 뒤를 따른다.
   * 물결 셋이 가고 있으면 하나가 다 지나갈 때까지 기다린다(true). 그래서 얼마나 빨리 바뀌어도 색이 건너뛰지 않는다.
   */
  private tint(palette: Palette, still: boolean): boolean {
    if (this.tints.at(-1)?.palette === palette) return false;
    if (!still && this.tints.length === ROWS) return true;
    const under = still ? [] : this.tints, flow = new Spring(under.length ? 0 : 1);
    flow.to = 1;
    this.tints = [...under, { palette, ramp: curve(palette in SPOTS ? palette : 'silver', this.theme), flow }];
    this.painter.ramps(this.tints.map(t => t.ramp));
    this.count = -1;
    return false;
  }

  private advance(b: Body, dt: number, still: boolean): boolean {
    const w = b.want;
    b.on.to = w.on; b.live.to = w.live; b.level.to = w.level; b.press.to = w.press;
    // 글자색은 한순간에 바뀐다. 우윳빛도 새 글자가 읽히는 데까지는 바로 가고 나머지만 부드럽게 잇는다.
    if (b.milk.to !== w.milk) { b.milk.snap(b.milk.x + (w.milk - b.milk.x) * .95); b.milk.to = w.milk; }
    if (still) {
      for (const s of [b.on, b.milk, b.live, b.level, b.press, b.left, b.right]) s.snap();
      b.charge = w.charge; b.spread = 1e4;
      return false;
    }
    // 들어갈 때는 다음 프레임, 나올 때는 용수철
    if (w.press > b.press.x) { b.press.snap(w.press); b.spread = .35; }
    if (w.held) b.level.snap();
    if (b.press.x) b.spread += (1 - b.spread) * (1 - Math.exp(-dt / .09));
    let moving = b.press.step(dt, .30, .82);
    // 알약은 글자가 걷히면 바로 비킨다. 그 자리에 다른 글이 온다.
    const pace = b.kind === PILL ? [.14, .10] : [w.milk ? .14 : .34, .24];
    moving = b.on.step(dt, w.on > b.on.x ? pace[0]! : pace[1]!, 1) || moving;
    moving = b.milk.step(dt, w.milk ? .12 : .20, 1) || moving;
    moving = b.live.step(dt, .24, 1) || moving;
    moving = b.level.step(dt, .20, 1, .0005) || moving;
    if (b.kind === PILL) {
      // 가는 쪽 끝이 먼저 닿고 뒤쪽 끝이 따라붙는다.
      const right = b.right.to + b.left.to > b.right.x + b.left.x;
      moving = b.left.step(dt, right ? .40 : .24, .86, .05) || moving;
      moving = b.right.step(dt, right ? .24 : .40, .86, .05) || moving;
    }
    if (w.charge) { b.charge = Math.min(1, b.charge + dt / Math.max(.05, w.hold)); moving ||= b.charge < 1; }
    else if (b.charge) { b.charge = b.charge < .01 ? 0 : b.charge * Math.exp(-dt / .05); moving = true; }
    return moving || w.press > 0 && b.spread < .99;
  }

  private show(now: number, flowing: boolean) {
    if (this.root.classList.contains('scanning')) {       // 카메라 화면이 뒤에 있다
      this.canvas.style.visibility = 'hidden';
      this.count = -1;
      this.first();
      return;
    }
    if (this.canvas.style.visibility) this.canvas.style.visibility = '';
    const { scale, canvas, scene } = this, look = LOOK[this.theme], drawn = this.order.filter(b => b.on.x > 0 && b.at.w);
    if (drawn.length * STRIDE > this.data.length) { this.data = new Float32Array(drawn.length * STRIDE * 2); this.sent = new Float32Array(this.data.length); this.count = -1; }
    const clips = new Map<HTMLElement, DOMRect>();
    drawn.forEach((b, i) => {
      let { x, y, w, h, r } = b.at;
      if (b.kind === PILL) {
        const [from, s] = this.inner(b), wide = (b.right.x - b.left.x) * s, stretch = Math.max(0, wide / w - 1);
        x = from + b.left.x * s; w = Math.max(h * .7, wide);
        const thin = Math.min(.24, stretch * .3);
        y += h * thin / 2; h *= 1 - thin; r = Math.min(r, h / 2);
      }
      const small = b.kind === SLAB ? 1 : 1 - SHRINK * b.press.x;
      x += w * (1 - small) / 2; y += h * (1 - small) / 2; w *= small; h *= small;
      let clip: DOMRect | undefined;
      if (b.clip && !(clip = clips.get(b.clip))) clips.set(b.clip, clip = b.clip.getBoundingClientRect());
      this.data.set([x * scale, y * scale, w * scale, h * scale, r * small * scale, b.kind, b.on.x, b.press.x,
        b.charge, b.milk.x, b.level.x, b.live.x, b.touch[0] * scale, b.touch[1] * scale, Math.max(1, b.spread * look.press.radius * scale),
        Math.ceil((2 + 5 * look.glass[KINDS[b.kind]!].spread) * scale),
        clip ? clip.left * scale : -1, clip ? clip.top * scale : -1, clip ? clip.right * scale : 1e5, clip ? clip.bottom * scale : 1e5], i * STRIDE);
    });
    // 빛이 옮겨 가면 화면 전체를 다시 그려야 한다. 천천히 흐르는 것이라 자주 그리지 않고, 지난 그림이 아직 그려지는 중이면 기다린다.
    // 그 사이의 프레임에서는 움직이는 판만 지난 빛에 놓고 그린다. 칩이 느려도 누른 모습은 줄을 서지 않는다.
    const since = now - this.shone;
    if (!flowing || this.count !== drawn.length || since >= STUCK || since >= PACE && !this.painter.busy()) {
      scene.view = view(canvas.width, canvas.height, scale, this.x.x, this.y.x);
      scene.flow = [1, 2, 3].map(back => this.tints.at(-back)?.flow.x ?? 1) as Scene['flow'];
      this.shone = now;
    }
    const state = [...scene.view, ...scene.flow].join();
    const area = this.count === drawn.length && this.state === state ? stale(this.data, this.sent, drawn.length) : null;
    if (area && area[2] <= area[0]) return;
    this.painter.style(look, scale, TOP);
    this.painter.draw(scene, this.data, drawn.length, area);
    [this.data, this.sent] = [this.sent, this.data];
    this.count = drawn.length;
    this.state = state;
    this.started = true;
    this.first();
  }
  private first() {
    this.onfirst?.();
    this.onfirst = null;
  }
}

const home = (el: HTMLElement, kind: number) => kind === PILL ? el.closest<HTMLElement>(WELL) : null;

/** 지난번과 달라진 판들이 덮는 네모(왼쪽, 위, 오른쪽, 아래). 달라진 것이 없으면 빈 네모다. */
export function stale(now: Float32Array, then: Float32Array, count: number): [number, number, number, number] {
  const area: [number, number, number, number] = [1e6, 1e6, -1e6, -1e6];
  for (let i = 0; i < count * STRIDE; i += STRIDE) {
    let k = 0;
    while (k < STRIDE && now[i + k] === then[i + k]) k++;
    if (k === STRIDE) continue;
    for (const a of [now, then]) {
      const edge = a[i + 15]! + 1;
      area[0] = Math.min(area[0], a[i]! - edge); area[1] = Math.min(area[1], a[i + 1]! - edge);
      area[2] = Math.max(area[2], a[i]! + a[i + 2]! + edge); area[3] = Math.max(area[3], a[i + 1]! + a[i + 3]! + edge);
    }
  }
  return area;
}

function touched(el: Element, under: Set<Element>): boolean {
  for (let p: Element | null = el; p; p = p.parentElement) if (under.has(p)) return true;
  return false;
}
