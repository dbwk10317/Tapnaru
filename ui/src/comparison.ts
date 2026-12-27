import { btn, div, el, glass, named, note, setupCopy, span } from './dom.ts';
import { icon } from './icons.ts';
import { digits, tr } from './strings.ts';

// 번호와 거절 단추는 그대로 둔다. 승인 뒤 Enter를 다시 눌러도 거절하거나 재승인하지 않는다.
export function comparison(side: 'tablet' | 'computer', code: string | null, answer: (same: boolean) => void) {
  const tablet = side === 'tablet', valid = /^\d{6}$/.test(code ?? '');
  const label = valid ? code!.split('').join(' ') : tr('missingCode');
  const number = named(div('code', valid ? digits(code) : '—'), label);
  number.setAttribute('role', 'img');
  const title = tablet ? el('h2', 'setup-title') : el('h3');
  const help = tablet && valid ? note('') : null;
  const no = btn(tr('different'), () => answer(false), 'close');
  const yes = btn(tr('same'), () => answer(true), 'check', tablet ? 'primary' : 'solid expires');
  if (tablet) {
    glass(no, 'chip');
    glass(yes, 'chip');
  }
  yes.disabled = !valid;
  const confirmed = span('confirmed', icon('check'), tr('confirmedHere'));
  confirmed.tabIndex = -1;
  const choice = tablet ? span('compare-answer', yes) : yes;
  const actions = div(tablet ? 'setup-actions' : 'row', no, choice);
  let previous: boolean | undefined;
  function update(accepted = false) {
    if (accepted === previous) return;
    previous = accepted;
    const next = accepted ? confirmed : choice;
    const focused = actions.lastElementChild!.contains(document.activeElement);
    if (next !== actions.lastElementChild) actions.lastElementChild!.replaceWith(next);
    if (focused) (accepted ? confirmed : no).focus({ preventScroll: true });
    const instruction = tablet ? 'confirmOnComputer' : 'confirmOnTablet';
    title.replaceChildren(...setupCopy(tr(!valid ? 'missingCode' : accepted ? instruction : 'compare')));
    title.classList.toggle('other-device', accepted && valid);
    if (help) help.replaceChildren(...setupCopy(tr(accepted ? 'pairSafety' : 'pairCheck')));
  }
  return { number, title, help, actions, label, update };
}
