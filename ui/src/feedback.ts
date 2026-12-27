import type { EngineMessage } from '../../contract/deck-ui.ts';
import { div, put, span, tool } from './dom.ts';
import { changing } from './fresh.ts';
import { tr, why } from './strings.ts';

type ResultMessage = Extract<EngineMessage, { m: 'result' }>;
export const silent = (m: Pick<ResultMessage, 'reason' | 'result'>) => m.result === 'cancelled' && !m.reason;

/** 첫 줄은 결과, 다음 줄은 까닭이나 남은 일. 읽어 줄 원문에도 줄바꿈을 남긴다. */
export function messageLines(text: string) {
  const at = text.indexOf('\n');
  return at < 0 ? span('grow', text) :
    span('grow', span('message-title', text.slice(0, at)), '\n', span('message-detail', text.slice(at + 1)));
}

/** 알림은 머리띠의 높이와 키의 자리를 바꾸지 않는다. 남는 폭에 온전히 드는 단위만 보인다. */
export function fitMessage(top: HTMLElement, notice: HTMLElement, toast: HTMLElement) {
  const context = top.querySelector<HTMLElement>('.app-context')!;
  const parts = [...context.children];
  const show = (hidden: (part: Element) => boolean) => {
    const turned = parts.filter(part => part.hasAttribute('data-obscured') !== hidden(part));
    if (turned.length) changing(() => { for (const part of turned) part.toggleAttribute('data-obscured'); });
  };
  function fit() {
    if (!top.getClientRects().length) return;                     // 판이 머리띠까지 덮는 작은 창. 돌아오면 다시 잰다
    const bar = toast.hidden ? notice : toast;
    if (!bar.firstChild) { show(() => false); return; }
    const bounds = context.getBoundingClientRect();
    const end = Math.min(bounds.right, bar.getBoundingClientRect().left - 8);
    const hidden = parts.map(part => {
      const box = part.getBoundingClientRect();
      return box.left < bounds.left || box.right > end;
    });
    show(part => hidden[parts.indexOf(part)]!);
  }
  const observer = new ResizeObserver(fit);
  // 쪽 단추가 사라지면 머리띠의 폭은 같아도 알림이 오른쪽으로 56px 옮겨 간다.
  for (const e of [top, ...top.children, context, ...parts, top.querySelector('.pages button')!]) observer.observe(e);
  context.addEventListener('scroll', fit, { passive: true });
}

export function feedback() {
  const live = div('sr');
  const close = tool('close', '', clear);
  const toast = div('toast', span('grow'), close);
  live.setAttribute('aria-live', 'assertive');
  live.setAttribute('aria-atomic', 'true');
  toast.hidden = true;
  let timeout = 0, speech = 0, last = 0;
  const failures = new Map<number, string>(), totals = new Map<string, number>();
  function clear() {
    clearTimeout(timeout); clearTimeout(speech); failures.clear(); totals.clear();
    put(live, ''); toast.hidden = true;
  }
  /** 닫으려던 손이 그 밑에서 드러난 단추를 누르지 않게 한다. */
  function reset() { if (toast.hidden) clear(); else changing(clear); }
  function display(text: string, urgent: boolean, spoken = text) {
    clearTimeout(timeout); clearTimeout(speech);
    toast.classList.toggle('command', urgent);
    const message = messageLines(text);
    message.title = spoken;
    changing(() => {
      toast.firstElementChild!.replaceWith(message);
      close.ariaLabel = close.title = tr('close');
      toast.hidden = false;
    });
    // 시각 피드백은 즉시 그린다. 연속 실패는 화면 읽기가 앞 문장을 끊지 않도록 한 번만 읽는다.
    if (urgent) speech = window.setTimeout(() => put(live, spoken), 120);
    else put(live, text);
    timeout = window.setTimeout(reset, urgent ? 6500 : 4200);
  }
  function hint(text: string) {
    if (!text && failures.size) return;
    if (!text) { reset(); return; }
    display(text, false);
  }
  function result(m: ResultMessage, command: string) {
    const summary = [command, tr(m.result), why(m.reason)].filter(Boolean).join(' · ');
    if (m.result === 'failed' || m.result === 'unknown' || m.result === 'cancelled' && m.reason) {
      const now = performance.now();
      if (now - last > 1600) { failures.clear(); totals.clear(); }
      last = now;
      if (!failures.has(m.ref)) {
        failures.set(m.ref, summary);
        totals.set(m.result, (totals.get(m.result) ?? 0) + 1);
        const items = [...failures.values()];
        const count = tr('recentIssues').replace('{n}', String(items.length));
        const statuses = [...totals].map(([key, n]) => tr(key) + ' ' + n).join(' · ');
        const spoken = items.length === 1 ? [command, tr(m.result), why(m.reason, true)].filter(Boolean).join(' · ') :
          [count, ...items.slice(-3), items.length > 3 && tr('moreIssues')].filter(Boolean).join('\n');
        const visible = items.length === 1 ? [command + ' · ' + tr(m.result), why(m.reason)].filter(Boolean).join('\n') : count + '\n' + statuses;
        display(visible, true, spoken);
      }
    }
    return summary;
  }
  return { live, toast, hint, result, reset };
}
