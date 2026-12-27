import type { Step } from '../../contract/deck-ui.ts';
import { bold, btn, chosen, div, editField, el, field, heading, menuField, named, note, segments, select, span, stack, tool } from './dom.ts';
import { aim, under } from './finger.ts';
import { BRINK, carry, DRIFT } from './flow.ts';
import { focusFirst } from './focus.ts';
import { seen } from './fresh.ts';
import { icon } from './icons.ts';
import { look } from './palm.ts';
import { stepName } from './run.ts';
import type { Session } from './session.ts';
import { firstAction, maxSteps, parameter, reorder } from './step-list.ts';
import { stepPicker, stepValues } from './step-picker.ts';
import { tr, tx, why } from './strings.ts';

type Single = { body: HTMLElement; selected: () => string; update: () => void };
/** 자리를 바꿀 칸을 고른다. 판을 열어 둔 사이에 달라진 다른 칸의 이름도 따라 적는다. 고른 칸은 그대로 둔다. */
export function seatMenu(ctx: Session, cell: number) {
  const menu = select(tr('destination'), [], '');
  let shown = '';
  function update() {
    const seats = ctx.state.deck.slots.filter(v => v.cell !== cell).map(v => [String(v.cell), String(v.cell).padStart(2, '0') + ' · ' + (tx(v.label) || tr('empty'))] as const);
    const now = JSON.stringify(seats), was = menu.value;
    if (shown === now) return;
    shown = now;
    menu.replaceChildren(...seats.map(([id, text]) => new Option(text, id)));
    menu.value = was || seats[0]![0];
  }
  update();
  return { menu, update, to: () => Number(menu.value) };
}

type IconPicker = (body: HTMLElement, glyph: HTMLButtonElement, current: string, set: (id: string) => void, apply: HTMLButtonElement, standard?: Element) => void;

/** 지금 잡힌 손잡이. 둘을 함께 끌면 차례가 엉킨다. 얹혀만 있던 손은 나중에 닿은 손에게 내준다. */
let gripped: { grip: HTMLElement; type: string; moving(): boolean; finish(): void } | null = null;
/** 손잡이만 끌기를 맡는다. 글자 위에서 시작한 접촉은 긴 목록의 스크롤로 남는다. */
function grab(e: PointerEvent, grip: HTMLElement, from: number, move: (to: number) => void) {
  if (e.button !== 0 || look(e) === 'palm' || !seen(grip, e.timeStamp)) return;
  // 끌고 있는 손의 것은 빼앗지 않는다. 같은 종류의 첫 손가락이 닿았으면 끌던 손은 떼었다는 소식을 놓친 것이다.
  if (gripped?.grip.isConnected && gripped.moving() && !(e.isPrimary && e.pointerType === gripped.type)) return;
  gripped?.finish();
  grip.setPointerCapture(e.pointerId);
  gripped = { grip, type: e.pointerType, moving: () => dragging, finish };
  const scroll = grip.closest<HTMLElement>('.sheet-body')!, home = grip.closest<HTMLElement>('li')!, list = home.parentElement!;
  const items = [...list.children] as HTMLElement[];
  const rows = items.map(item => item.getBoundingClientRect()), last = rows.length - 1;
  const start = e.clientY, top = list.getBoundingClientRect().top, ride = carry(scroll, grip, start, () => { if (dragging) place(); });
  /** 닿은 뒤로 목록이 위로 올라간 거리 */
  const gone = () => top - list.getBoundingClientRect().top;
  let at = { x: e.clientX, y: start }, towards = from, dragging = false;
  function place() {
    const y = at.y + gone(), b = scroll.getBoundingClientRect();
    home.style.setProperty('--shift-step', y - start + 'px');
    // 목록이 따라 흐르는 데까지는 테두리 밖이어도 놓인다. 맨 끝으로 보내는 손은 흔히 거기서 뗀다. 더 나가면 제자리고, 놓일 자리도 보이지 않는다.
    const near = at.x > b.left - BRINK && at.x < b.right + BRINK && at.y > b.top - BRINK && at.y < b.bottom + BRINK;
    const next = !near ? from : y < rows[0]!.top ? 0 : y >= rows[last]!.bottom ? last : rows.findIndex(box => y < box.bottom && y >= box.top);
    if (next < 0 || towards === next) return;
    items[towards]!.classList.remove('step-drop');
    towards = next;
    items[next]!.classList.toggle('step-drop', next !== from);
  }
  function finish() {
    gripped = null;
    ride.end();
    items[towards]!.classList.remove('step-drop');
    home.classList.remove('step-drag');
    home.style.removeProperty('--shift-step');
    grip.onpointermove = grip.onpointerup = grip.onpointercancel = grip.onlostpointercapture = null;
    window.removeEventListener('blur', finish);
  }
  window.addEventListener('blur', finish);
  grip.onpointermove = ev => {
    if (ev.pointerId !== e.pointerId) return;
    // 집기 전에 다른 손이 목록을 밀었으면 손가락 밑에는 이제 다른 줄이 있다.
    if (look(ev) === 'palm' || !dragging && Math.abs(gone()) >= DRIFT) { finish(); return; }
    at = { x: ev.clientX, y: ev.clientY };
    if (!dragging && Math.abs(at.y - start) < 8) return;
    dragging = true;
    home.classList.add('step-drag');
    place(); ride.to(at.y);
  };
  grip.onpointerup = ev => {
    if (ev.pointerId !== e.pointerId) return;
    if (dragging) { at = { x: ev.clientX, y: ev.clientY }; place(); }
    finish();
    if (dragging && towards !== from && look(ev) !== 'palm') move(towards);
  };
  grip.onlostpointercapture = grip.onpointercancel = finish;
}

export function sequenceEditor(ctx: Session, cell: number, makeSingle: (apply: HTMLButtonElement) => Single,
  art: (id: string, picture?: string | null) => Element, pickIcon: IconPicker) {
  const slot = () => ctx.state.deck.slots[cell - 1]!;
  const steps = () => slot().steps ?? [];
  const undo = tool('undo', tr('undo'), () => commit('edit.undo'));
  const redo = tool('redo', tr('redo'), () => commit('edit.redo'));
  const history = div('step-history', undo, redo);
  const one = btn(tr('singleAction'), () => switchTo(false));
  const many = btn(tr('symbol.sequence'), () => switchTo(true));
  const mode = div('edit-mode', segments(tr('actionType'), one, many), history);
  const apply = btn(tr('apply'), () => {}, 'check', 'solid edit-apply');
  const board = div('stack key-options sequence-options');
  // 손잡이 가장자리에 닿은 굵은 손가락은 옆 단추의 사건으로 온다. 가운데가 손잡이인지 본다.
  board.addEventListener('pointerdown', e => {
    const grip = under(e)?.closest<HTMLElement>('.step-grip'), from = Number(grip?.closest('li')?.dataset.index);
    if (grip) grab(e, grip, from, to => send(reorder(steps(), from, to), to));
  });
  const speech = span('sr');
  speech.setAttribute('role', 'status');
  const body = stack(mode, board, speech);
  body.classList.add('edit-content');
  let single: Single | undefined;
  let multiple = !!slot().steps, expanded = -1, pending = false, nested = false, picker: ReturnType<typeof stepPicker> | undefined;
  let backTo = '', scroll = 0, last = '';
  const seats = seatMenu(ctx, cell);
  const sheet = () => body.closest<HTMLElement>('.sheet-body');
  function focus(selector: string) {
    const control = board.querySelector<HTMLElement>(selector);
    if (!control) return;
    aim(control);
    control.scrollIntoView({ block: 'nearest' });
  }
  function switchTo(on: boolean) {
    if (multiple === on) return;
    multiple = on;
    const key = single?.selected() ?? slot().actionId;
    render();
    if (on && !slot().steps) {
      const first = firstAction(ctx.state.edit.actions, key || '');
      if (first) send([first], 0);
    }
  }
  function render() {
    chosen(one, !multiple);
    chosen(many, multiple);
    history.hidden = !multiple;
    apply.hidden = multiple;
    apply.disabled = false;
    if (!multiple) {
      single = makeSingle(apply);
      body.replaceChildren(mode, single.body, speech);
    } else {
      body.replaceChildren(mode, board, speech);
      populate();
    }
    sheet()?.scrollTo(0, 0);
  }
  function commit(t: 'edit.undo' | 'edit.redo') {
    pending = true;
    expanded = -1;
    ctx.send({ t });
  }
  // 편집 초안의 유일한 원본은 다음 deck 패치다. 응답 전에는 그려 놓은 목록에 덧붙이지 않는다.
  function send(ids: string[], next: number, keep = false) {
    pending = true;
    expanded = keep ? next : -1;
    backTo = next < 0 ? '.step-add' : '[data-index="' + next + '"] .step-edit';
    ctx.send({ t: 'edit.steps', cell, steps: ids });
  }
  function subpage(view: HTMLElement) {
    scroll = sheet()?.scrollTop ?? 0;
    nested = true;
    mode.hidden = true;
    board.replaceChildren(view);
    sheet()?.scrollTo(0, 0);
    focusFirst(view);
  }
  function back(target: string) {
    nested = mode.hidden = false;
    picker = undefined;
    populate();
    sheet()?.scrollTo(0, scroll);
    focus(target);
  }
  function choose(index: number) {
    const list = steps(), current = list[index]?.id ?? '';
    const cancel = () => back(current ? '[data-index="' + index + '"] .step-edit' : '.step-add');
    picker = stepPicker(ctx.state.edit, current, id => {
      if (current === id) { cancel(); return; }
      const ids = list.map(a => a.id);
      ids[index] = id;
      nested = mode.hidden = false;
      picker = undefined;
      send(ids, index);
    }, cancel);
    subpage(picker.view);
  }
  function appearance() {
    const key = slot(), name = field(tr('name'), tx(key.label), 24);
    const own = key.own?.icon ?? '';
    const glyph = btn('', () => pickIcon(board, glyph, symbol, setIcon, apply, art('sequence')));
    let symbol = own, reset = false;
    function setIcon(id: string) {
      symbol = id;
      glyph.replaceChildren(art(id || 'sequence'), span('', tr('icon')));
    }
    setIcon(symbol);
    name.oninput = () => { reset = false; };
    const standard = btn(tr('defaultName'), () => { reset = true; name.value = ''; name.placeholder = tr('automaticName'); });
    const done = () => { apply.hidden = true; back('.style-steps'); };
    apply.hidden = false;
    apply.onclick = () => {
      const label = reset ? '' : name.value.trim();
      const style = { ...((reset || label !== tx(key.label)) && { label }), ...(symbol !== own && { icon: symbol }) };
      done();
      if (Object.keys(style).length) ctx.send({ t: 'edit.style', cell, ...style });
    };
    subpage(stack(div('row', btn(tr('previous'), done, 'back', 'previous')),
      editField('name', name), div('line', glyph, span('spacer'), standard)));
  }
  function item(step: Step, i: number, list: Step[], heavy: boolean) {
    const id = (index: number) => '[data-index="' + index + '"] .step-edit';
    const summary = [stepName(i), tx(step.label), heavy && tr('holdToRun'), why(step.reason, true)].filter(Boolean).join(', ');
    const line = named(btn('', () => {
      expanded = expanded === i ? -1 : i;
      populate();
      focus(id(i));
      if (expanded === i) board.querySelector('.step-tools')?.scrollIntoView({ block: 'nearest' });
    }, '', 'step-edit'), summary);
    line.ariaExpanded = String(i === expanded);
    const label = span('step-label', bold(tx(step.label)), heavy && icon('hold'));
    line.append(span('order', String(i + 1)), span('preview', art(step.icon, step.picture)), label, icon('down'));
    const grip = span('step-grip', icon('drag'));
    grip.ariaHidden = 'true';
    const move = (to: number, keep = false) => send(reorder(list, i, to), to, keep);
    const row = el('li', 'step-item', div('step-row', line, grip));
    row.dataset.index = String(i);
    if (step.reason) row.append(div('step-issue', icon('warning'), span('', why(step.reason, true))));
    if (i === expanded) {
      const up = btn(tr('earlier'), () => move(i - 1, true), 'back', 'step-up');
      const down = btn(tr('later'), () => move(i + 1, true), 'forward', 'step-down');
      up.disabled = i === 0;
      down.disabled = i === list.length - 1;
      const remove = btn(tr('remove'), () => send(list.filter((_, j) => j !== i).map(a => a.id), Math.min(i, list.length - 2)), '', 'danger');
      const tools = div('step-tools', up, down, btn(tr('changeStep'), () => choose(i)), remove);
      const kind = parameter(step.id);
      if (kind) {
        const options = ctx.state.edit.actions.filter(a => a.only !== 'key' && parameter(a.id) === kind);
        const presets = stepValues(options, step.id, action => {
          if (action !== step.id) send(list.map((a, j) => i === j ? action : a.id), i);
        });
        row.append(presets);
      }
      row.append(tools);
    }
    return row;
  }
  function populate() {
    const { edit } = ctx.state, key = slot(), list = steps();
    undo.disabled = !edit.canUndo; redo.disabled = !edit.canRedo;
    const a = edit.actions, hold = list.map(step => a.some(v => v.id === step.id && v.gesture === 'hold'));
    const heavy = list[hold.indexOf(true)];
    const title = div('grow', heading(String(cell).padStart(2, '0')), bold(list.length ? tx(key.label) : tr('symbol.sequence')));
    const summary = div('edit-preview', span('preview', art(list.length ? key.icon : 'sequence')), title);
    if (list.length) summary.append(btn(tr('appearanceKey'), appearance, '', 'style-steps'));
    const ordered = el('ol', 'group step-list', ...list.map((step, i) => item(step, i, list, hold[i]!)));
    const full = list.length >= maxSteps;
    const add = btn(tr(full ? 'stepLimit' : list.length ? 'addStep' : 'firstStep'), () => choose(list.length), full ? 'check' : 'plus', 'step-add');
    add.append(span('spacer'), span('step-count', list.length + ' / ' + maxSteps));
    add.disabled = full;
    const reason = key.gesture === 'hold' && list.length ? heavy ? tr('holdStep').replace('{step}', () => tx(heavy.label)) : tr('editHold') : '';
    board.replaceChildren(summary);
    if (reason) board.append(div('step-caution', icon('hold'), note(reason)));
    if (list.length) board.append(ordered);
    board.append(add);
    if (list.length) {
      const swap = btn(tr('swap'), () => { ctx.show(''); ctx.send({ t: 'edit.swap', a: cell, b: seats.to() }); }, 'swap');
      const clear = btn(tr('clear'), () => send([], -1));
      board.append(div('line step-misc', menuField(seats.menu), div('row', swap, clear)));
    }
    last = JSON.stringify([key.label, key.icon, key.gesture, list, hold, edit.canUndo, edit.canRedo]);
  }
  function update() {
    if (!multiple) { single?.update(); return; }
    seats.update();
    if (nested) { picker?.update(ctx.state.edit); return; }
    const key = slot(), list = steps(), edit = ctx.state.edit;
    const hold = list.map(step => edit.actions.some(a => a.id === step.id && a.gesture === 'hold'));
    if (!pending && last === JSON.stringify([key.label, key.icon, key.gesture, list, hold, edit.canUndo, edit.canRedo])) return;
    const from = board.contains(document.activeElement);
    populate();
    if (backTo) {
      focus(backTo);
      if (!list.length) speech.textContent = tr('stepRemoved');
    } else if (from) focus('.step-add');
    pending = false;
    backTo = '';
  }
  render();
  return { body, apply, update };
}
