import type { IncomingLayout, Prefs } from '../../contract/deck-ui.ts';
import { badge, bold, btn, div, el, group, heading, legend, mark, named, note, portPrefix, put, span, stack, validIcon } from './dom.ts';
import { keyed } from './fresh.ts';
import { draw, icon, symbol } from './icons.ts';
import type { Session } from './session.ts';
import { skinChoices } from './presentation.ts';
import { language, tr, tx, why } from './strings.ts';

const preferenceKeys = ['theme', 'skin', 'textScale', 'legends', 'motion', 'haptics', 'clickSound', 'dimAfterMin', 'railView', 'keyLayout', 'dock'] as const;
type Setting = typeof preferenceKeys[number];

function value(key: Setting, raw: Prefs[Setting]) {
  if (key === 'keyLayout') return tr(raw === 'grid' ? 'grid' : 'byApp');
  if (key === 'railView' && raw === 'tools') return tr('mixerPanel');
  if (key === 'skin') return skinChoices(language).find(([id]) => id === raw)?.[1] ?? '—';
  if (key === 'theme' || key === 'railView') return tr(String(raw));
  if (key === 'textScale') return Math.round(Number(raw) * 100) + '%';
  if (key === 'dimAfterMin') return raw ? raw + ' ' + tr('min') : tr('neverDim');
  return tr((key === 'motion' ? raw === 'reduced' : raw) ? 'litOn' : 'off');
}

function option(checked: boolean, toggle: (on: boolean) => void) {
  const box = icon(checked ? 'checked' : 'unchecked');
  const control = btn('', () => {
    const on = control.ariaChecked !== 'true';
    control.ariaChecked = String(on);
    draw(box, on ? 'checked' : 'unchecked');
    toggle(on);
  }, '', 'import-option');
  control.setAttribute('role', 'checkbox');
  control.ariaChecked = String(checked);
  control.append(box);
  return control;
}

function layoutCard(ctx: Session, layout: IncomingLayout, check: HTMLButtonElement) {
  const { name, changed, keys, replaces, adds, shortcuts } = layout;
  const host = ctx.host(layout.hostId), computer = host?.name ?? '—';
  const count = tr(changed === 1 ? 'importOne' : 'importChange').replace('{n}', String(changed));
  check.append(layout.icon ? badge(tx(name), layout.icon) : icon('home', 'layout-home'),
    span('grow', bold(tx(name)), span('import-host', mark(host), span('', computer))), span('import-count', count));
  named(check, [tx(name), (host ? portPrefix(host, ctx.state.hosts) : '') + computer, count].join(', '));
  const card = group(check);
  card.classList.add('import-layout');
  const details = div('import-details');
  const approval = tr('importShortcuts').replace('{host}', () => computer);
  const warning = [replaces && tr('importReplace'), adds && tr('importAdd'), shortcuts.length && approval].filter(Boolean).join(' ');
  if (warning) check.ariaDescription = warning;
  if (replaces) details.append(div('import-replace', icon('warning'), span('', tr('importReplace'))));
  if (adds) details.append(div('import-add', icon('plus'), span('', tr('importAdd'))));
  const list = el('ul', 'import-keys');
  for (const key of keys) {
    const art = validIcon(key.picture) ? badge('', key.picture) : symbol(key.icon);
    list.append(el('li', '', art, span('', tx(key.label))));
  }
  if (changed > keys.length) list.append(el('li', 'import-rest', tr('importRest').replace('{n}', String(changed - keys.length))));
  if (list.childElementCount) details.append(list);
  if (shortcuts.length) {
    const labels = div('import-shortcuts', bold(approval));
    for (const key of shortcuts) labels.append(span('', key.label, bold(legend(key.legend))));
    details.append(labels);
  }
  if (details.childElementCount) card.append(details);
  return keyed(card, 'layout', layout.id);
}

function preferenceCard(ctx: Session, keys: Setting[], check: HTMLButtonElement) {
  const { prefs, incoming } = ctx.state;
  check.append(bold(tr('settings')));
  const card = group(check);
  card.classList.add('import-settings');
  for (const key of keys) {
    const before = value(key, prefs[key]), after = value(key, incoming!.prefs[key]!);
    const pair = before === after ? span('preference-pair', bold(after), span('', '· ' + tr('importUnchanged'))) :
      span('preference-pair', span('sr', tr('importFrom')), span('', before), icon('forward'), span('sr', tr('importTo')), bold(after));
    card.append(div('preference-change', span('', tr(key)), pair));
  }
  return card;
}

/** 연결에 따라 미리보기가 바뀐다. 사용자가 건드린 항목만 기억하고 넣을 때는 새 목록의 ID만 보낸다. */
export function importPreview(ctx: Session) {
  const decisions = new Map<string, boolean>();
  let settings = true;
  const selected = (layout: IncomingLayout) => decisions.get(layout.id) ?? !layout.replaces;
  function selection() {
    const incoming = ctx.state.incoming!;
    const layouts = incoming.layouts.filter(selected).map(v => v.id);
    const prefs = settings && preferenceKeys.some(key => incoming.prefs[key] !== undefined);
    return { layouts, prefs };
  }
  const apply = btn('', () => {
    if (!ctx.state.incoming) return;
    const payload = selection();
    if (payload.layouts.length || payload.prefs) ctx.send({ t: 'import.apply', ...payload });
  }, 'check', 'solid import-apply');
  const caption = span();
  apply.append(caption);
  function count() {
    const { layouts, prefs } = selection();
    const n = layouts.length + Number(prefs);
    apply.disabled = !n;
    put(caption, tr('importChosen').replace('{n}', String(n)));
  }
  function view() {
    const { layouts, prefs, left, same } = ctx.state.incoming!;
    const keys = preferenceKeys.filter(key => prefs[key] !== undefined);
    const possible = layouts.length || keys.length;
    const body = div('import-preview');
    const side = stack();
    side.classList.add('import-summary');
    count();
    apply.hidden = !possible;
    if (!possible) {
      body.classList.add('nothing');
      side.append(el('h3', 'empty-import', tr('importEmpty')));
    }
    for (const layout of layouts) {
      const check = option(selected(layout), on => { decisions.set(layout.id, on); count(); });
      body.append(layoutCard(ctx, layout, check));
    }
    if (keys.length) side.append(preferenceCard(ctx, keys, option(settings, on => { settings = on; count(); })));
    if (left.length) {
      side.append(heading(tr('importLeft')));
      for (const app of left) {
        const os = app.os === 'windows' ? 'Windows' : 'macOS';
        side.append(div('line import-left', bold(tx(app.name) + ' · ' + os), note(why(app.reason, true))));
      }
    }
    if (same) side.append(note(tr(same === 1 ? 'importMatch' : 'importSame').replace('{n}', String(same))));
    if (side.childElementCount) {
      if (layouts.length) side.style.gridRow = '1 / span ' + layouts.length;
      body.append(keyed(side, 'settings'));
    }
    return body;
  }
  function reset() { decisions.clear(); settings = true; }
  return { view, apply, reset };
}
