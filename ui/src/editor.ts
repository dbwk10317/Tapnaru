import icons from '../../contract/icons.json' with {type: 'json'};
import { badge, bold, btn, chosen, div, editField, field, heading, legend, mark, note, put, row, select, span, stack, validIcon } from './dom.ts';
import { seatMenu, sequenceEditor } from './steps.ts';
import { symbol as artwork } from './icons.ts';
import { symbolName } from './words/symbols.ts';
import { aim } from './finger.ts';
import { focusFirst, refreshBody } from './focus.ts';
import { keyed } from './fresh.ts';
import { date, language, tr, tx, why } from './strings.ts';
import type { Session } from './session.ts';
import type { Choice } from './step-list.ts';

function keyArt(id: string, picture?: string | null) {
  return validIcon(picture ?? null) && id === 'app' ? badge('', picture!) : artwork(id);
}

/** 한 단계 앞으로. Esc도 이 단추를 찾아 누른다(deck.ts). */
const previous = (back: () => void) => btn(tr('previous'), back, 'back', 'previous');

/** 고른 기호가 빈 글자면 동작이 정한 그림이다. standard는 그 그림이고, 모르면 고를 수 없다. */
function iconPicker(body: HTMLElement, glyph: HTMLButtonElement, symbol: string, set: (id: string) => void, apply: HTMLButtonElement, standard?: Element) {
  const panel = body.closest<HTMLElement>('.sheet-body');
  const original = [...body.childNodes], scroll = panel?.scrollTop ?? 0;
  function back() {
    body.replaceChildren(...original);
    apply.hidden = false;
    panel?.scrollTo(0, scroll);
    aim(glyph);
  }
  apply.hidden = true;
  const head = keyed(row(previous(back)), 'icons');     // 이 판을 연 데에도 같은 자리에 '이전'이 있을 수 있다
  if (standard) {
    const plain = chosen(btn(tr('defaultIcon'), () => { set(''); back(); }, '', 'standard'), !symbol);
    plain.prepend(standard);
    head.append(span('spacer'), plain);
  }
  body.replaceChildren(head);
  for (const [id, g] of Object.entries(icons.groups)) {
    const grid = div('glyphs');
    for (const [key, item] of Object.entries(icons.icons)) {
      if (item.group !== id) continue;
      const choice = chosen(btn('', () => { set(key); back(); }), symbol === key);
      choice.dataset.tone = glyph.dataset.tone ?? '0';
      choice.ariaLabel = choice.title = symbolName(key, language);
      choice.append(artwork(key));
      grid.append(choice);
    }
    body.append(heading(tx(g)), grid);
  }
  panel?.scrollTo(0, 0);
  focusFirst(body);
}

export function editView(ctx: Session, cell: number) {
  return sequenceEditor(ctx, cell, apply => singleView(ctx, cell, apply),
    (id, picture) => validIcon(picture ?? null) ? badge('', picture!) : artwork(id), iconPicker);
}

function singleView(ctx: Session, cell: number, apply: HTMLButtonElement) {
  const { send, state: s } = ctx, slot = s.deck.slots[cell - 1]!, placed = slot.actionId ?? '';
  const held = slot.hold?.kind === 'repeat' ? 'repeat' : slot.hold?.action ?? 'none';
  const dbl = slot.double?.action ?? 'none';
  const action = select(tr('action'), [], ''), hold = select(tr('holdAction'), [], ''), double = select(tr('doubleAction'), [], '');
  let actions: Choice[] = [], offered = '';
  /** 고를 수 있는 동작을 채운다. 판을 열어 둔 사이에도 OBS의 장면이 늘거나 앱이 이어져 목록이 달라진다. 고르던 것은 그대로 둔다. */
  function offer() {
    const all = ctx.state.edit.actions, gone = (id: string) => !all.some(a => a.id === id);
    const counts = new Map<string, number>();
    actions = all.filter(a => a.only !== 'step');
    offered = JSON.stringify(all);
    for (const a of actions) counts.set(tx(a.label), (counts.get(tx(a.label)) ?? 0) + 1);
    const choices = actions.map((a): [string, string] => {
      const label = tx(a.label);
      const group = counts.get(label)! > 1 ? '· ' + tx(a.group) : '';
      return [a.id, [label, group, legend(a.legend), a.gesture === 'hold' ? tr('hold') : '', why(a.reason)].filter(Boolean).join('  ')];
    });
    // 연속 동작이 놓인 칸에서는 동작 하나를 새로 골라야 한다. 고르기 전의 자리는 다시 고를 수 없다.
    if (slot.steps) choices.unshift([placed, tr('browseActions')]);
    else if (placed && gone(placed)) choices.unshift([placed, tx(slot.label)]);
    const sub = choices.filter(([id]) => !id.startsWith('agent:') && actions.find(a => a.id === id)?.gesture === 'tap');
    if (slot.hold?.kind === 'secondary' && gone(held)) sub.push([held, tx(slot.hold.label)]);
    if (slot.double && gone(dbl)) sub.push([dbl, tx(slot.double.label)]);
    const empty: [string, string] = ['', tr('empty')], none: [string, string] = ['none', tr('none')];
    fill(action, slot.steps ? [choices[0]!, empty, ...choices.slice(1)] : [empty, ...choices], placed);
    fill(hold, [none, ['repeat', tr('repeat')], ...sub], held);
    fill(double, [none, ...sub], dbl);
  }
  /** 고르던 것이 없어졌으면 이 칸에 놓인 것으로 돌아간다. */
  function fill(menu: HTMLSelectElement, items: [string, string][], base: string) {
    const was = menu.options.length ? menu.value : base;
    menu.replaceChildren(...items.map(([id, text]) => {
      const opt = new Option(text, id), def = actions.find(a => a.id === id);
      opt.disabled = !!slot.steps && id === placed || !!def && def.state !== 'ready';
      return opt;
    }));
    menu.value = items.some(([id]) => id === was) ? was : base;
  }
  offer();
  const name = field(tr('name'), tx(slot.label), 24);
  const glyph = btn(tr('icon'), () => iconPicker(body, glyph, symbol, setIcon, apply, selection() && standardArt()), 'key');
  const preview = span('preview'), previewLabel = bold(''), shortcut = span('short');
  /** 동작이 정한 그림. 앱을 여는 키면 그 앱의 그림이다. */
  function standardArt() {
    const a = selection() ?? standard();
    return keyArt(a?.icon ?? 'key', a?.picture);
  }
  function setIcon(id: string) {
    symbol = id;
    const art = () => id ? artwork(id) : standardArt(), a = standard();
    glyph.replaceChildren(art(), span('', tr('icon')));
    preview.dataset.tone = glyph.dataset.tone = String(a?.tone ?? 0);
    preview.replaceChildren(art());
    title();
    shortcut.textContent = a ? legend(a.legend) : '';
  }
  /** 이름을 비우면 동작의 이름으로 돌아간다. 미리보기도 그 이름을 보인다. */
  const title = () => put(previewLabel, name.value.trim() || tx(selection()?.label) || (action.value ? tx(slot.label) : tr('empty')));
  const selection = () => actions.find(a => a.id === action.value);
  const same = () => action.value === placed;
  const isHold = () => (selection()?.gesture ?? (same() ? slot.gesture : 'tap')) === 'hold';
  const standard = () => same() ? slot : selection();
  const own = slot.own?.icon ?? '';
  let symbol = own;
  setIcon(own);
  const reset = btn(tr('defaultName'), () => { name.value = tx(selection()?.label); useDefault = true; setIcon(symbol); });
  let useDefault = false;
  name.oninput = () => { useDefault = false; title(); };
  const options = stack(editField('holdAction', hold), editField('doubleAction', double)), warning = note(tr('editHold'));
  const nameRow = editField('name', name), iconRow = div('line', glyph, span('spacer'), reset);
  const info = note(tr('agentDetails'));
  const local = () => action.value.startsWith('agent:');
  options.classList.add('gestures');
  function sync() {
    const unpicked = !!slot.steps && same();
    apply.disabled = unpicked;
    // 사용량 칸은 서비스 이름과 눈금이 고정이고, 눌러도 컴퓨터에 보낼 동작이 없다.
    info.hidden = !local();
    nameRow.hidden = iconRow.hidden = unpicked || local();
    options.hidden = unpicked || !action.value || isHold() || local();
    warning.hidden = unpicked || !isHold();
    reset.disabled = !selection();
    glyph.disabled = !action.value;
  }
  action.onchange = () => {
    useDefault = false;
    name.value = tx(standard()?.label);
    setIcon(same() ? own : '');
    hold.value = same() ? held : 'none';
    double.value = same() ? dbl : 'none';
    sync();
  };
  sync();
  apply.onclick = () => {
    const changed = !same(), edited = standard(), allowsExtras = !isHold();
    ctx.show('');
    if (changed) send({ t: 'edit.assign', cell, actionId: action.value || null });
    if (!action.value || local()) return;
    const label = name.value.trim();
    const style: { label?: string; icon?: string } = {};
    if (useDefault && !changed || label !== tx(edited?.label)) style.label = useDefault ? '' : label;
    if (symbol !== (changed ? '' : own)) style.icon = symbol;
    if (Object.keys(style).length) send({ t: 'edit.style', cell, ...style });
    if (allowsExtras && (hold.value !== (changed ? 'none' : held) || double.value !== (changed ? 'none' : dbl)))
      send({ t: 'edit.gesture', cell, hold: hold.value, double: double.value === 'none' ? null : double.value });
  };
  const seats = seatMenu(ctx, cell);
  const swap = btn(tr('swap'), () => { ctx.show(''); send({ t: 'edit.swap', a: cell, b: seats.to() }); }, 'swap');
  const browse = btn(tr('browseActions'), () => pickAction(), 'library', 'browse');
  const body = stack(div('edit-preview', preview, div('grow', heading(String(cell).padStart(2, '0')), previewLabel, shortcut), browse),
    editField('action', action), nameRow, iconRow, warning, options, info,
    editField('destination', seats.menu, swap),
    div('row form-actions', btn(tr('newKey'), () => send({ t: 'edit.record', cell, label: name.value.trim() || tr('newKey') }), 'keyboard'),
      btn(tr('clear'), () => { ctx.show(''); send({ t: 'edit.assign', cell, actionId: null }); })));
  body.classList.add('key-options');
  let relist: (() => void) | undefined;
  function pickAction() {
    const original = [...body.childNodes], search = field(tr('searchAction'), '', 60), shelf = div();
    function back() { relist = undefined; body.replaceChildren(...original); apply.hidden = false; aim(browse); }
    function list() {
      const query = search.value.trim().toLowerCase();
      const groups = new Map<string, HTMLElement>(), list = div('actions');
      for (const a of actions) {
        const label = tx(a.label), group = tx(a.group), chord = legend(a.legend);
        if (![label, group, chord, a.label.en].join(' ').toLowerCase().includes(query)) continue;
        if (!groups.has(group)) {
          const groupKeys = div('action-set');
          groups.set(group, groupKeys);
          list.append(heading(group), groupKeys);
        }
        const choice = chosen(btn('', () => {
          action.value = a.id;
          action.dispatchEvent(new Event('change'));
          back();
        }, '', 'action-pick'), a.id === action.value);
        choice.dataset.tone = String(a.tone);
        choice.disabled = a.state !== 'ready';
        choice.append(span('preview', keyArt(a.icon, a.picture)), div('grow', bold(label), note(why(a.reason) || chord || (a.gesture === 'hold' ? tr('hold') : ''))));
        groups.get(group)!.append(choice);
      }
      return list;
    }
    search.oninput = () => shelf.replaceChildren(list());
    relist = () => refreshBody(shelf, list(), false);
    apply.hidden = true;
    shelf.append(list());
    body.replaceChildren(row(previous(back), search), shelf);
    body.closest('.sheet-body')?.scrollTo(0, 0);
    focusFirst(body);
  }
  function update() {
    seats.update();
    if (offered === JSON.stringify(ctx.state.edit.actions)) return;
    const was = action.value;
    offer();
    if (action.value !== was) action.dispatchEvent(new Event('change'));
    else { setIcon(symbol); sync(); }
    relist?.();
  }
  return { body, selected: () => action.value, update };
}
export function versionsView(ctx: Session) {
  const { send, state: s } = ctx;
  const d = s.deck, mode = d.modes.find(m => m.id === d.modeId);
  // 계약에는 이전 버전의 그림이 없다. 미리보기는 지금 편집 중인 배열에만 붙인다.
  const miniature = div('layout-mini', ...d.slots.map(k => {
    const key = span('preview', k.state !== 'empty' && keyArt(k.icon, k.picture));
    key.dataset.tone = String(k.tone);
    return key;
  }));
  miniature.ariaHidden = 'true';
  const headingText = [tx(d.app?.name), tx(mode?.label), d.pages > 1 && (d.page + 1) + ' / ' + d.pages].filter(Boolean).join(' · ');
  const draft = div('draft-view', heading(tr('draftView')), bold(headingText), miniature);
  const entries = s.edit.versions.slice(0, 10).map(v => div('version-entry',
    div('grow', bold(date(v.at)), note(tx(v.summary))),
    v.current ? span('version-active', tr('current')) : btn(tr('restore'), () => {
      ctx.show(''); send({ t: 'edit.restore', version: v.id });
    }, 'undo')));
  const starters = (s.edit.starters ?? []).map(starter => {
    const items = starter.changes.map(change => {
      const action = s.edit.actions.find(a => a.id === change.action);
      return change.cell + ' · ' + (action ? tx(action.label) : change.action);
    });
    return div('version-entry', div('grow', bold(tr(starter.id === 'documents' ? 'starterDocs' : 'starterCompare')), ...items.map(note)),
      btn(tr('apply'), () => { ctx.show(''); send({ t: 'edit.starter', starter }); }, 'check'));
  });
  return div('versions', draft, div('version-list', ...(starters.length ? [heading(tr('starterTitle')), note(tr('starterHelp')), ...starters, heading(tr('versions'))] : []), ...entries,
    btn(tr('reset'), () => { ctx.show(''); send({ t: 'edit.reset' }); }, 'reload')));
}
export function recordingView(ctx: Session) {
  const r = ctx.state.edit.recording;
  if (!r) return div();
  const waiting = r.state === 'opening' || r.state === 'waiting', h = ctx.host(r.hostId);
  // 무엇을 할지는 판의 제목이 이미 말한다.
  return stack(row(mark(h), bold(h?.name ?? '—')), waiting ? note(tr('recordHint')) : bold(tr(r.state)), r.legend && div('code', legend(r.legend)),
    note(why(r.reason, true)), btn(tr(waiting ? 'cancel' : 'close'), () => ctx.send({ t: 'edit.record.cancel' })));
}
