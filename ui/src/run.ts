import type { Run } from '../../contract/deck-ui.ts';
import { badge, bold, btn, div, named, put, span, validIcon } from './dom.ts';
import { aim } from './finger.ts';
import { icon, symbol } from './icons.ts';
import type { Session } from './session.ts';
import { tr, tx, why } from './strings.ts';

export const countSteps = (n: number) => tr(n === 1 ? 'oneStep' : 'stepCount').replace('{n}', String(n));
export const stepName = (i: number) => tr('stepAt').replace('{n}', String(i + 1));
const complete = (n: number) => tr(n === 0 ? 'runNone' : n === 1 ? 'runOne' : 'runCompleted').replace('{n}', String(n));

/** 키와 조작부는 같은 차례표를 쓴다. 동작 중에 멈춤 단추와 키의 접촉 영역을 갈아 끼우지 않는다. */
export function createRun(ctx: Session, grid: HTMLElement, rail: HTMLElement, top: HTMLElement,
  label: (cell: number) => string, drop: (button: HTMLElement) => void) {
  const live = div('sr');
  live.setAttribute('role', 'status');
  live.setAttribute('aria-atomic', 'true');
  const ticks = span('run-ticks'), count = bold(''), name = span('run-name');
  const number = bold(''), unit = span(), time = span('run-time', number, unit);
  const art = span('run-art'), title = bold(''), detail = span('run-detail');
  const note = span('run-caption', title, detail);
  const sign = span('run-command', icon('stop'), span());
  const progress = span('run-head', name, ticks, count);
  const reading = span(), remaining = span();
  const describe = span('', reading, remaining);
  describe.id = 'run-description';
  describe.hidden = true;
  const panel = span('run-panel', progress, span('run-body', art, time, note), sign, describe);
  panel.ariaHidden = 'true';
  const face = span('key-face run-face');
  face.ariaHidden = 'true';
  // 결과 문구가 바로 이 자리에 나온다. 단추가 사라질 때 유리의 잔상이 남지 않게 시트의 채운 단추를 쓴다.
  const stop = btn('', () => {
    const r = ctx.state.run;
    if (r?.state === 'running' && r.id === id && r.cell === null) ctx.send({ t: 'run.stop' });
  }, 'stop', 'run-stop solid');
  stop.append(span());
  stop.setAttribute('aria-describedby', describe.id);
  const dock = div('run-dock', stop);
  dock.hidden = true;
  // 조작부가 스크롤 아래로 내려가는 작은 창에서는 이미 높이가 잡힌 앱 머리띠를 빌린다.
  const small = matchMedia('(max-width:670px),(max-width:959px) and (max-height:900px)');
  const locate = () => {
    if (small.matches) top.append(dock);
    else rail.prepend(dock);
  };
  locate();
  small.addEventListener('change', locate);
  let owner: HTMLElement | undefined, id = '', announced = '', timer = 0;
  function release() {
    if (!owner) return;
    owner.removeAttribute('data-run');
    owner.removeAttribute('aria-describedby');
    named(owner, label(Number(owner.dataset.cell)));
    owner = undefined;
    face.remove();
  }
  // 만료 시 다음 단계로 넘기는 것은 엔진만 한다. 남은 시간이 보일 때만 0.1초 경계에 맞춰 깨어난다.
  function tick(r: Run) {
    const left = Math.max(0, r.leftMs! - ctx.age('run'));
    const tenths = Math.ceil(left / 100);
    const seconds = (tenths / 10).toFixed(1);
    put(number, seconds);
    put(remaining, ', ' + tr('secondsLeft').replace('{n}', seconds));
    if (tenths > 0) timer = window.setTimeout(() => tick(r), left - (tenths - 1) * 100 + 1);
  }
  function update() {
    clearTimeout(timer);
    const { run: r, deck, edit } = ctx.state;
    const here = r?.cell && !edit.active && deck.slots[r.cell - 1]?.steps ? grid.children[r.cell - 1] as HTMLElement : undefined;
    const doing = r?.state === 'running';
    const follow = doing && r.id === id && (owner ? document.activeElement === owner : document.activeElement === stop);
    if (owner !== here) release();
    if (r?.id !== id || !doing || here) drop(stop);
    id = r?.id ?? '';
    top.toggleAttribute('data-sequence', !!r);
    dock.hidden = !r || !!here;
    stop.hidden = !doing;
    if (!r) { announced = ''; put(live, ''); return; }
    const total = r.steps.length, i = Math.min(r.step + 1, total);
    const step = r.steps[r.step], wait = doing && r.leftMs != null;
    const text = tx(r.label), state = tr(doing ? 'runStarted' : r.state === 'done' ? 'done' : 'runStopped');
    const position = tr('stepOf').replace('{n}', String(i)).replace('{total}', String(total));
    const message = doing ? why(r.reason) || tx(step?.label) : state;
    // 창을 기다리는 동안은 까닭에 이미 앱 이름이 있다. 좁은 키에서 같은 이름을 두 번 쓰지 않는다.
    const extra = doing ? '' : r.state === 'done' ? here ? text : '' : complete(r.step);
    const summary = [doing ? position : '', message, extra].filter(Boolean).join(', ');
    put(reading, summary);
    if (here) {
      owner = here;
      if (face.parentElement !== here) here.append(face);
      if (panel.parentElement !== face) face.append(panel);
      here.dataset.run = r.state;
      named(here, doing ? [ctx.host(r.hostId)?.name, text, tr('runStop')].filter(Boolean).join(', ') : label(r.cell!));
      here.setAttribute('aria-describedby', describe.id);
    } else {
      if (panel.parentElement !== dock) dock.prepend(panel);
      dock.dataset.run = r.state;
      dock.setAttribute('role', 'group');
      named(dock, [ctx.host(r.hostId)?.name, text, !doing && summary].filter(Boolean).join(', '));
      named(stop, tr('runStop') + ' · ' + text);
      put(stop.lastElementChild!, tr('runStop'));
    }
    put(name, text);
    put(count, i + ' / ' + total);
    if (ticks.childElementCount !== total) ticks.replaceChildren(...r.steps.map(() => span()));
    for (const [n, tick] of [...ticks.children].entries()) {
      tick.className = n < r.step ? 'past' : n === r.step ? 'now' : '';
    }
    title.className = 'run-title';
    put(title, message);
    put(detail, extra);
    time.hidden = !wait;
    if (!wait) put(remaining, '');
    art.hidden = wait || !!(here && doing && r.reason);
    if (wait) {
      put(unit, tr('secondsUnit'));
      tick(r);
    } else if (!doing) art.replaceChildren(icon(r.state === 'done' ? 'check' : 'stop'));
    else if (!art.hidden && step) art.replaceChildren(validIcon(step.picture) ? badge('', step.picture) : symbol(step.icon));
    sign.hidden = !doing || !here;
    put(sign.lastElementChild!, tr('tapStop'));
    if (follow && document.activeElement !== (here || stop)) aim(here || stop);
    // 이름과 멈추는 위치, 마지막 결과만 알린다. 차례와 초는 원할 때 단추에서 읽는다.
    const change = [id, r.state, !!here].join('/');
    if (announced !== change) {
      announced = change;
      const cause = r.state === 'stopped' && r.reason?.code !== 'run_stopped' && why(r.reason);
      put(live, [text, state, doing ? tr(here ? 'tapStop' : 'runAway') : extra, cause].filter(Boolean).join(', '));
    }
  }
  return { live, update };
}
