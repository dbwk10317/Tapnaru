import type { HostIntent, HostState } from '../../contract/host-ui.ts';
import { comparison } from './comparison.ts';
import { btn, div, el, heading, legend, named, note, row, span, svg } from './dom.ts';
import { changing, keyed } from './fresh.ts';
import { icon } from './icons.ts';
import { countdown, tr, why } from './strings.ts';

type Send = (i: HostIntent) => void;
export function qrCode(grid: { size: number; cells: string }) {
  const { size, cells } = grid;
  const code = named(svg('svg'), tr('qr'));
  code.setAttribute('viewBox', '-4 -4 ' + (size + 8) + ' ' + (size + 8));
  code.setAttribute('role', 'img');
  code.setAttribute('shape-rendering', 'crispEdges');
  code.classList.add('qr');
  const ink = svg('path');
  let path = '';
  for (let y = 0; y < size; y++)for (let x = 0; x < size; x++)if (cells[y * size + x] === '1') path += 'M' + x + ' ' + y + 'h1v1h-1Z';
  ink.setAttribute('d', path); ink.setAttribute('fill', '#000');
  code.append(ink);
  return code;
}
// 줄을 바꿀 때도 각 키의 이름은 통째로 읽힌다. 복사하거나 읽어 주는 문자열은 그대로다.
export function keyNames(keys: string) {
  return keys.split('+').flatMap((key, i) => i ? ['+', el('wbr'), key] : [key]);
}
function header(device: string, glyph: string) {
  return div('prompt-header', icon(glyph), span('device', device), span('spacer'), div('deadline'));
}
// 남은 시간이나 등록 목록이 다시 와도 두 창 모두 같은 요청의 초점과 누름을 유지한다. 요청이 바뀌면 이름과 자리가 같은 단추도 다른
// 것이다(keyed). 앞의 물음에 답하던 마우스가 막 뜬 물음에 답하지 않는다.
export function match(s: HostState, send: Send) {
  let previous = '', view: HTMLElement, check: ReturnType<typeof comparison>;
  return () => {
    const p = s.pairing, key = JSON.stringify([p.tablet, p.code, s.meta.lang]);
    if (previous !== key || !view?.isConnected) {
      previous = key;
      check = comparison('computer', p.code, same => send({ t: 'pair.match', same }));
      view = keyed(div('compare', header(p.tablet ?? tr('tablet'), 'tablet'),
        div('prompt-main', check.number, check.title), check.actions), key);
    }
    check.update(p.matched);
    return view;
  };
}
export function overlay(s: HostState, send: Send) {
  const confirm = s.confirm, rec = s.recorder;
  if (confirm) {
    const [before, after] = tr(confirm.shared ? 'hostConfirm' : 'hostConfirmLocal').split('{key}');
    const key = el('kbd', 'confirm-key', confirm.key);
    key.setAttribute('aria-hidden', 'true');
    return keyed(div('prompt', header(confirm.tablet, 'tablet'),
      div('prompt-main', key, el('h1', 'instruction', before, el('strong', '', confirm.key), after)),
      row(btn(tr('deny'), () => send({ t: 'confirm.deny' }), 'close'))), confirm.tablet, confirm.key);
  }
  if (rec) {
    const keys = rec.legend && legend(rec.legend);
    const accept = keyed(btn(tr('save'), () => send({ t: 'recorder.accept' }), 'check', 'solid expires'), rec.app, rec.label, keys || '');     // 저장하려는 순간 조합이 바뀔 수 있다
    accept.disabled = rec.state !== 'captured';
    const chord = keys ? div(keys.length > 15 ? 'combination long' : 'combination', ...keyNames(keys)) : icon('keyboard');
    return keyed(div('prompt', header(rec.app + ' · ' + rec.label, 'keyboard'),
      div('prompt-main', chord, heading(tr(rec.state === 'waiting' ? 'pressKeys' : rec.state)), rec.reason && note(why(rec.reason))),
      row(btn(tr('cancel'), () => send({ t: 'recorder.cancel' })), btn(tr('again'), () => send({ t: 'recorder.retry' })), accept)), rec.app, rec.label);
  }
  return div('prompt', div('prompt-main', heading(tr(s.pairing.step === 'done' ? 'paired' : 'pairingClosed')), note(why(s.pairing.reason, true))),
    row(btn(tr('close'), () => send({ t: 'close' }))));
}

// 각 창이 받은 유효 시간은 별개다. 같은 요청을 다시 받아도 만료를 늦추지 않는다.
// 키 기록만은 같은 키를 새로 시작하면 이름까지 같다. 끝나는 때가 뚜렷이 늦으면 새 기록으로 본다.
const RENEWED = 1500;
export function countdowns() {
  const timers = new Map<string, { id: string; end: number }>();
  function sync(section: string, id: string, ms?: number | null, renewed = Infinity) {
    if (ms == null) { timers.delete(section); return; }
    const old = timers.get(section), due = performance.now() + ms;
    timers.set(section, { id, end: old?.id === id && due - old.end < renewed ? Math.min(old.end, due) : due });
  }
  return (s: HostState, p: Partial<HostState>) => {
    if (p.confirm !== undefined) sync('confirm', JSON.stringify([p.confirm?.tablet, p.confirm?.key]), p.confirm?.expiresInMs);
    if (p.recorder !== undefined) sync('recorder', JSON.stringify([p.recorder?.app, p.recorder?.label]), p.recorder?.expiresInMs, RENEWED);
    if (p.pairing) sync('pairing', JSON.stringify([p.pairing.step, p.pairing.qr?.cells, p.pairing.tablet, p.pairing.code]), p.pairing.expiresInMs);
    const active = s.meta.window === 'overlay' && (s.confirm ? 'confirm' : s.recorder ? 'recorder' : null);
    return timers.get(active || 'pairing')?.end ?? null;
  };
}
export function updateTime(deadline: number | null) {
  const remaining = deadline === null ? null : deadline - performance.now();
  const text = remaining === null ? '' : remaining > 0 ? countdown(remaining) + ' ' + tr('remaining') : tr('expiry');
  for (const box of document.querySelectorAll('.deadline')) if (box.textContent !== text) box.textContent = text;
  if (remaining === null || remaining > 0) return;
  const late = document.querySelectorAll<HTMLButtonElement>('button.expires:enabled'), code = document.querySelector('.qr');
  // 그림이 걷히면 곁의 단추와 아래의 목록이 그 자리로 밀려온다.
  if (late.length || code) changing(() => { for (const b of late) b.disabled = true; code?.remove(); });
}
