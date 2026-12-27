import { bold, btn, div, el, glass, heading, mark, named, note, put, setupCopy, span } from './dom.ts';
import { comparison } from './comparison.ts';
import { busy } from './focus.ts';
import { keyed } from './fresh.ts';
import { draw, icon, symbol } from './icons.ts';
import type { Session } from './session.ts';
import { tr, why } from './strings.ts';

// 영상 위의 안내는 벽지의 밝기 상한을 쓸 수 없다. 글자와 단추 뒤만 불투명하게 둔다.
export function scanView(ctx: Session) {
  const info = div('scan-info');
  const frame = div('scan-frame', ...Array.from({ length: 4 }, () => span()));
  frame.ariaHidden = 'true';
  const back = span(), choose = span(), demo = span('scan-demo');
  const cancel = btn('', () => ctx.send({ t: 'pair.cancel' }));
  const nearby = btn('', () => ctx.send({ t: 'pair.open' }), '', 'solid');
  cancel.append(back); nearby.append(choose);
  const actions = div('scan-actions', cancel, nearby);
  const view = el('section', 'scanner', ctx.demo?.camera(), info, frame, div('scan-foot', actions, ctx.demo && demo));
  view.setAttribute('role', 'dialog'); view.setAttribute('aria-modal', 'true');
  info.id = 'scan-guide'; view.setAttribute('aria-describedby', info.id);
  function update() {
    named(view, tr('scan'));
    if (info.textContent !== tr('scanGuide')) info.replaceChildren(...setupCopy(tr('scanGuide')));
    put(back, tr('stop')); put(choose, tr('chooseNearby')); put(demo, tr('demo'));
  }
  update();
  return { view, update };
}

const title = (label: string) => el('h2', 'setup-title', ...setupCopy(label));
const action = (label: string, fn: () => void, glyph = '') => glass(btn(tr(label), fn, glyph, 'primary'), 'chip');
const actions = (...items: HTMLElement[]) => div('setup-actions', ...items);
const guide = (text: string) => el('p', 'note', ...setupCopy(text, true));
const computer = (os: string | null) => os === 'macos' ? 'laptop' : 'desktop';

const motion = () => document.documentElement.dataset.motion !== 'reduced' &&
  !matchMedia('(prefers-reduced-motion: reduce)').matches;
const capsule = (seats: HTMLElement[]) => glass(div('setup-ports', ...seats), 'well');

function finish(area: HTMLElement, end: () => void) {
  const origin = area.querySelector('.setup-ports')?.getBoundingClientRect();
  const root = area.closest('.deck');
  if (!root || !origin?.width || !motion()) { end(); return; }
  const observer = new MutationObserver(() => {
    if (root.classList.contains('setting-up')) return;
    observer.disconnect();
    const ports = root.querySelector<HTMLElement>('.top .ports');
    const to = ports?.getBoundingClientRect();
    if (!ports || !to?.width || !motion()) return;
    // 유리 엔진은 스스로 움직이는 요소를 프레임마다 따라간다. 여기서 매 프레임 고치면 알약이 한 프레임씩 뒤처진다.
    // 'add'는 그리는 스레드가 앞질러 가지 않게 하려는 것이다. 바탕에 다른 변형이 없어 모습은 같다.
    const steps = Array.from({ length: 25 }, (_, i) => {
      const p = i / 24, k = (1 - p) ** 3 * (1 + 3 * p);
      const x = (origin.x - to.x) * k, y = (origin.y - to.y) * k;
      const sx = 1 + (origin.width / to.width - 1) * k, sy = 1 + (origin.height / to.height - 1) * k;
      return { transformOrigin: '0 0', transform: 'translate(' + x + 'px,' + y + 'px) scale(' + sx + ',' + sy + ')' };
    });
    ports.animate(steps, { duration: 320, composite: 'add' });
  });
  observer.observe(root, { attributes: true, attributeFilter: ['class'] });
  setTimeout(() => observer.disconnect(), 2000);
  end();
}

function welcome(ctx: Session, trial: () => void) {
  const keys = ['move', 'rotate', 'scale', 'duplicate', 'extrude', 'hide', 'frame', 'camera', 'undo', 'save', 'play-pause', 'render'];
  const demo = btn('', trial, '', 'sample-keys');
  const preview = span('sample-layout', ...keys.map(key => glass(span('sample-key', symbol(key)), 'key')));
  preview.ariaHidden = 'true';
  demo.append(preview, span('sample-label', tr('trial'), icon('chevron')));
  const text = tr('pairGuide').replace('{product}', () => ctx.state.meta.product);
  return div('welcome', demo, div('welcome-copy', title(tr('firstKeys')), guide(text),
    actions(action('scan', () => ctx.send({ t: 'pair.scan' }), 'scanCode'),
      glass(btn(tr('findNearby'), () => ctx.send({ t: 'pair.open' }), '', 'nearby-action'), 'chip'))));
}

// 같은 이름이 두 번 와도 등록 순서와 요청 대상은 엔진이 준 식별자로만 결정한다.
function position(ctx: Session) {
  const { hosts, setup } = ctx.state;
  const known = hosts.find(h => h.id === setup.pairing.hostId);
  if (known) return mark(known);
  const free = [1, 2].find(n => !hosts.some(h => h.mark === n));
  return free ? span('mark m' + free, String(free)) : null;
}

function discovery(ctx: Session, area: HTMLElement) {
  const scan = action('scan', () => ctx.send({ t: 'pair.scan' }), 'scanCode');
  const list = named(div('nearby-list'), tr('nearby')), empty = note(tr('pairNetwork'));
  empty.classList.add('searching');
  const group = div('nearby', heading(tr('nearby')), list, empty);
  const prompt = div('position-prompt', position(ctx), title(tr(ctx.state.hosts.length ? 'nextHost' : 'pair')));
  area.append(div('choose', prompt, guide(tr('pairScanHelp')), actions(scan), group));
  const rows = new Map<string, HTMLButtonElement>();
  function update() {
    // 누르고 있는 동안에는 사라진 컴퓨터의 자리도 비우지 않는다.
    if (busy(list, update)) return;
    const nearby = ctx.state.setup.pairing.nearby, keys = new Set(nearby.map(h => h.key));
    const y = list.scrollTop;
    for (const [key, item] of rows) {
      if (keys.has(key)) continue;
      if (item === document.activeElement) scan.focus({ preventScroll: true });
      item.remove(); rows.delete(key);
    }
    for (const h of nearby) {
      let item = rows.get(h.key);
      if (!item) {
        const key = h.key;
        item = glass(btn('', () => {
          if (ctx.state.setup.pairing.nearby.some(v => v.key === key)) ctx.send({ t: 'pair.nearby', key });
        }, computer(h.os), 'nearby-host'), 'key');
        item.append(span());
        keyed(item, key);
        rows.set(key, item); list.append(item);         // 찾은 차례대로 덧붙인다
      }
      draw(item.querySelector('svg')!, computer(h.os));
      put(item.children[1]!, h.name);
    }
    empty.hidden = rows.size > 0;
    list.hidden = !empty.hidden;
    list.scrollTop = y;
    return rows.size ? tr('nearby') + ' ' + rows.size : tr('pairSearch');
  }
  return update;
}

function pairing(ctx: Session, area: HTMLElement, trial: () => void) {
  const { send, state: s } = ctx, p = s.setup.pairing;
  const cancel = () => send({ t: 'pair.cancel' });
  switch (p.step) {
    case 'idle': area.append(welcome(ctx, trial)); break;
    case 'choose': return discovery(ctx, area);
    case 'compare': {
      const check = comparison('tablet', p.code, same => same ? send({ t: 'pair.accept' }) : cancel());
      area.append(div('comparison', p.hostName && div('pair-host', icon(computer(p.hostOs)), bold(p.hostName)),
        check.number, check.title, check.help, check.actions));
      return () => {
        check.update(s.setup.pairing.accepted);
        return [p.hostName, check.label].filter(Boolean).join(' ');
      };
    }
    case 'connecting':
      area.append(div('connecting', div('connection-line', icon(computer(p.hostOs))),
        title(tr('connecting')), p.hostName && bold(p.hostName), note(why(p.reason, true) || tr('pairSearching'))));
      break;
    case 'done': {
      const one = s.hosts.length < 2;
      const reason = p.reason ?? (s.route.reason?.code === 'observe_only' ? s.route.reason : null);
      const observer = reason?.code === 'observe_only' ? ctx.host(p.hostId) : undefined;
      const help = observer ? tr('observeGuide').replace('{product}', () => s.meta.product) :
        why(reason, true) || tr(one ? 'onePaired' : 'twoPaired');
      const machines = capsule(s.hosts.map(h => div('paired-host', mark(h),
        div('paired-name', bold(h.name), h === observer && span('', tr('observe'))))));
      if (!s.hosts.length && p.hostName) machines.append(div('paired-host', bold(p.hostName)));
      area.append(div('paired', title(tr('paired')), guide(help), machines,
        actions(action('finish', () => finish(area, cancel)))));
      return () => [s.hosts.map(h => h.name).join(', '), observer ? tr('observe') : why(reason)].join('. ');
    }
    case 'failed': {
      const code = p.reason?.code;
      const camera = code === 'camera_denied', stop = code === 'pair_untrusted' || code === 'pair_limit';
      const label = why(p.reason) || tr('failed');
      const help = why(p.reason, true).slice(label.length).replace(/^\. /, '') ||
        (code === 'qr_invalid' ? tr('pairScanHelp') : code === 'pair_denied' ? tr('pairAgain') : '');
      const retry = stop ? action('close', cancel) :
        action(camera ? 'chooseNearby' : 'retry', () => send({ t: 'pair.open' }), camera ? 'signal' : 'reload');
      const options = actions(retry);
      if (camera) options.append(glass(btn(tr('retryCamera'), () => send({ t: 'pair.scan' })), 'chip'));
      area.append(div('pair-failure', icon(camera ? 'cameraOff' : 'warning', 'failure-icon'),
        title(label), guide(help), options, camera && el('p', 'camera-help', tr('retryCameraHelp'))));
      return () => help;
    }
  }
  return () => '';
}

export function setupView(ctx: Session, body: HTMLElement, trial: () => void, leave?: () => void) {
  const s = ctx.state;
  const wizard = div('wizard'), bar = div('setup-bar'), area = div('setup-area'), demo = div('setup-demo');
  const status = div('sr');
  status.setAttribute('role', 'status'); status.setAttribute('aria-live', 'polite'); status.setAttribute('aria-atomic', 'true');
  wizard.append(bar, area, status);
  body.replaceChildren(wizard);
  let previous = '', refresh: () => string | undefined;
  return () => {
    const p = s.setup.pairing, step = p.step;
    const key = JSON.stringify([s.prefs.lang, s.meta.product, s.meta.mode, step,
      s.hosts.map(h => [h.id, h.form, h.mark, h.name]),
      [p.hostId, p.hostName, p.hostOs, p.code, p.reason, p.step === 'done' && s.route.reason?.code === 'observe_only' && s.route.reason]]);
    const label = tr(s.hosts.length === 1 && p.step !== 'done' ? 'nextHost' : 'pair');
    if (previous !== key) {
      previous = key;
      wizard.dataset.step = step;
      bar.replaceChildren();
      const blocked = p.step === 'failed' && ['pair_limit', 'pair_untrusted'].includes(p.reason?.code ?? '');
      if (!blocked && !['idle', 'compare', 'done'].includes(p.step))
        bar.append(btn(tr('cancel'), () => ctx.send({ t: 'pair.cancel' })));
      area.className = 'setup-area';
      area.replaceChildren(); demo.replaceChildren();
      if (s.meta.mode === 'demo') {
        demo.append(span('', tr('demo')));
        if (leave) demo.append(btn(tr('finishDemo'), leave));
        bar.append(demo);
      }
      refresh = pairing(ctx, area, trial);
      body.scrollTop = 0;
      keyed(wizard, key);                 // 단계마다 같은 자리에 같은 이름의 단추가 와도 다른 일을 한다
    }
    const detail = refresh();
    if (detail !== undefined) put(status, [label, area.querySelector('h2')?.textContent, detail].filter(Boolean).join('. '));
    return label;
  };
}
