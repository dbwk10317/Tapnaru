import type { Edit } from '../../contract/deck-ui.ts';
import { badge, bold, btn, chosen, div, field, heading, legend, named, note, row, span, validIcon } from './dom.ts';
import { busy, refreshBody } from './focus.ts';
import { icon, symbol } from './icons.ts';
import { tr, tx, why } from './strings.ts';
import { parameter, type Choice } from './step-list.ts';

export function stepValues(options: Choice[], current: string, choose: (id: string) => void) {
  const group = div('step-values');
  for (const a of options) {
    const n = Number(a.id.split(':')[1]), wait = parameter(a.id) === 'waitStep';
    const unit = tr('secondsUnit'), seconds = n / 1000 + (unit === 's' ? ' ' : '') + unit;
    const short = wait ? n === 60000 ? tr('minuteUnit') : seconds : n + '%';
    const value = chosen(named(btn(short, () => choose(a.id)), tx(a.label)), current === a.id);
    value.disabled = a.state !== 'ready';
    value.dataset.value = a.id;
    group.append(value);
  }
  return group;
}

/** 값이 있는 동작은 한 줄에서 시작한다. 검색에는 개별 값과 영어 이름도 쓴다. */
export function stepPicker(edit: Edit, current: string, choose: (id: string) => void, cancel: () => void) {
  const search = field(tr('searchAction'), '', 60);
  search.placeholder = tr('searchStep');
  const back = btn(tr('previous'), cancel, 'back', 'previous');
  const shelf = div(), view = div('stack step-picker', row(back, search), shelf), opened = new Set<string>();
  function list() {
    const options = edit.actions.filter(a => a.only !== 'key'), results = div('actions');
    const values = new Map<string, Choice[]>();
    for (const a of options) {
      const key = parameter(a.id);
      if (key) {
        if (!values.has(key)) values.set(key, []);
        values.get(key)!.push(a);
      }
    }
    const query = search.value.trim().toLowerCase();
    const groups = new Map<string, HTMLElement>();
    const parameters = div('step-presets');
    for (const [kind, items] of values) {
      const label = tr(kind);
      if (![label, ...items.flatMap(a => [tx(a.label), a.label.en, tx(a.group)])].join(' ').toLowerCase().includes(query)) continue;
      const picks = stepValues(items, current, choose);
      picks.hidden = !opened.has(kind);
      const open = btn(label, () => {
        const expand = picks.hidden;
        picks.hidden = !expand;
        if (expand) opened.add(kind); else opened.delete(kind);
        open.ariaExpanded = String(expand);
        if (expand) picks.scrollIntoView({ block: 'nearest' });
      }, items[0]!.icon, 'step-set');
      open.ariaExpanded = String(!picks.hidden);
      open.append(span('spacer'), span('note', picks.firstElementChild!.textContent + ' – ' + picks.lastElementChild!.textContent), icon('down'));
      parameters.append(div('group', open, picks));
    }
    if (parameters.childElementCount) results.append(parameters);
    for (const a of options) {
      if (parameter(a.id)) continue;
      const label = tx(a.label), group = tx(a.group), chord = legend(a.legend);
      if (![label, group, chord, a.label.en, a.group.en].join(' ').toLowerCase().includes(query)) continue;
      if (!groups.has(group)) {
        const list = div('action-set');
        groups.set(group, list);
        results.append(heading(group), list);
      }
      const b = chosen(btn('', () => choose(a.id), '', 'action-pick'), current === a.id);
      b.dataset.tone = String(a.tone);
      b.dataset.action = a.id;
      b.disabled = a.state !== 'ready';
      const art = validIcon(a.picture) ? badge('', a.picture) : symbol(a.icon);
      const hint = [chord, a.gesture === 'hold' && tr('holdToRun')].filter(Boolean).join(' · ');
      b.append(span('preview', art), div('grow', bold(label), note(why(a.reason) || hint)));
      groups.get(group)!.append(b);
    }
    if (!results.childElementCount) results.append(note(tr('noActions')));
    return results;
  }
  const shown = () => JSON.stringify(edit.actions);
  let last = shown();
  shelf.append(list());
  search.oninput = () => { opened.clear(); shelf.replaceChildren(list()); };
  // 누르고 있는 손이 떨어진 뒤에 그린다. 그 손이 펼친 줄까지 담는다.
  const redraw = () => { if (!busy(shelf, redraw)) refreshBody(shelf, list(), false); };
  /** 고르는 사이에 고를 수 있는 것이 달라졌다. 찾던 글과 보던 자리는 그대로 둔다. */
  function update(next: Edit) {
    const before = last;
    edit = next;
    last = shown();
    if (last !== before) redraw();
  }
  return { view, update };
}
