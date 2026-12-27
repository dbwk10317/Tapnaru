import { matchesApp } from './app-search.ts';
import type { AppLink, HostIntent, HostState, Shortcut } from '../../contract/host-ui.ts';
import { badge, bold, btn, div, el, field, heading, legend, named, note, put, row, select, span, stack } from './dom.ts';
import { refreshBody } from './focus.ts';
import { keyed } from './fresh.ts';
import { tr, tx } from './strings.ts';
import { keyNames } from './overlay.ts';

type Send = (intent: HostIntent) => void;
const actionNames = {
  install: 'install', update: 'addonUpdate', remove: 'uninstall', enable: 'enable', disable: 'disable', cancel: 'stop',
} satisfies Record<NonNullable<AppLink['action']>, string>;

function chord(item: Pick<Shortcut, 'legend'>) {
  const keys = item.legend && legend(item.legend);
  return keys ? el('kbd', '', ...keyNames(keys)) : span('unavailable', tr('unavailableKeys'));
}

function approvals(s: HostState, send: Send) {
  const section = stack();
  if (!s.approvals.length) return section;
  section.append(div('pair', heading(tr('approvals') + ' (' + s.approvals.length + ')'), row(
    btn(tr('denyAll'), () => send({ t: 'approval.all', allow: false })),
    btn(tr('allowAll'), () => send({ t: 'approval.all', allow: true })))), note(tr('approvalHelp')));
  for (const a of s.approvals) {
    const clash = s.shortcuts.filter(k => k.legend && (k.app === a.app || k.ref === null)
      && legend(k.legend) === legend(a.legend));
    const warning = clash.length ? span('collision', tr('usedBy') + ' ' + clash.map(k => k.label).join(', ')) : null;
    const item = named(div('line approval-row', div('grow', bold(a.label), note(a.app), warning), chord(a),
      btn(tr('deny'), () => send({ t: 'approval', id: a.id, allow: false })),
      btn(tr('allow'), () => send({ t: 'approval', id: a.id, allow: true }), '', 'solid')),
      [a.label, a.app, a.legend ? legend(a.legend) : tr('unavailableKeys')].join(', '));
    item.setAttribute('role', 'group');
    section.append(keyed(item, 'approval', a.id));
  }
  return section;
}

function links(s: HostState, send: Send) {
  const section = stack(heading(tr('links')));
  for (const { id, name, state, version, appVersion, steps, action } of s.links) {
    const button = action && btn(tr(actionNames[action]), () => send({ t: 'link', id, action }));
    const nameplate = div('link-name', bold(name), appVersion && span('', appVersion));
    const status = span('link-status', tr(state), version && span('module-version', version));
    status.dataset.state = state;
    const item = div('line integration', nameplate, status, button, steps && note(tx(steps)));
    item.tabIndex = -1;
    item.dataset.link = id;
    section.append(item);
  }
  return section;
}

function mountLayouts(body: HTMLElement, s: HostState, send: Send) {
  const title = heading(''), find = field('', '', 128), guide = note(''), empty = note('');
  const list = div('layout-list'), header = div('pair', title);
  const more = div('layout-list catalog'), extra = el('h4', 'catalog-title');
  body.append(header, guide, list, extra, more, empty);
  find.type = 'search';
  function filter() {
    const text = find.value.trim().toLowerCase();
    let count = 0;
    for (const item of body.querySelectorAll<HTMLElement>('.layout-list .line')) {
      item.hidden = !matchesApp(item.querySelector('strong')!.textContent, text);
      if (!item.hidden) count++;
    }
    extra.hidden = more.hidden = !more.querySelector('.line:not([hidden])');
    list.hidden = !list.querySelector('.line:not([hidden])');
    put(empty, count ? '' : tr(text ? 'noAppMatches' : 'none'));
  }
  find.oninput = filter;
  return () => {
    put(title, tr('activeApps')); put(guide, tr('layoutGuide'));
    if ((s.apps.length >= 8 || s.apps.some(a => a.state === 'available')) && !find.isConnected) header.append(find);
    if (!s.apps.length) { find.remove(); find.value = ''; }
    find.placeholder = tr('findApp');
    named(find, find.placeholder);
    const old = body.contains(document.activeElement) ? (document.activeElement as HTMLElement).dataset.ref : null;
    const items: HTMLElement[] = [], available: HTMLElement[] = [];
    for (const a of s.apps) {
      if (a.state === 'available') {
        const add = btn(tr('add'), () => send({ t: 'app.state', ref: a.ref, state: 'active' }), 'plus');
        add.dataset.ref = a.ref;
        named(add, tr('add') + ' · ' + a.name);
        available.push(div('line', badge(a.name, a.icon), bold(a.name), span('support', tr(a.support === 'template' ? 'template' : 'dedicated')), add));
        continue;
      }
      const state = select(a.name, (['active', 'excluded', 'blocked'] as const).map(id => [id, tr(id)]),
        a.state, value => send({ t: 'app.state', ref: a.ref, state: value as 'active' | 'excluded' | 'blocked' }));
      state.dataset.ref = a.ref;
      const name = div('grow', bold(a.name));
      if (a.conflicts?.length) name.append(div('key-conflicts', tr('keyConflicts'), ...a.conflicts.map(c => row(span('', tx(c.label)), el('kbd', '', c.chord)))));
      items.push(div('line', badge(a.name, a.icon), name, span('support', [tr(a.support === 'keys' ? 'shortcuts' : a.support), a.customKeys ? tr('custom') + ' ' + a.customKeys : ''].filter(Boolean).join(' · ')), state));
    }
    put(extra, tr('addable') + ' (' + available.length + ')');
    more.replaceChildren(...available);
    list.replaceChildren(...items);
    filter();
    if (old) {
      const fields = [...list.querySelectorAll<HTMLSelectElement>('.line:not([hidden]) select')];
      const kept = fields.find(f => f.dataset.ref === old) ?? [...more.querySelectorAll<HTMLButtonElement>('.line:not([hidden]) button')].find(f => f.dataset.ref === old);
      (kept ?? fields[0] ?? find).focus({ preventScroll: true });
      if (kept?.tagName === 'SELECT') kept.scrollIntoView({ block: 'nearest' });
    }
  };
}

function mountShortcuts(body: HTMLElement, s: HostState, send: Send) {
  const title = heading(''), find = field('', '', 128), empty = note('');
  title.tabIndex = -1;
  find.type = 'search';
  const groups = div('shortcut-groups'), header = div('pair', title);
  const confirm = el('dialog', 'host-dialog remove-shortcut');
  const question = el('h2'), target = div('shortcut-target'), warning = note('');
  target.id = 'shortcut-target'; warning.id = 'shortcut-warning';
  confirm.setAttribute('aria-describedby', target.id + ' ' + warning.id);
  const cancel = btn('', dismiss);
  let selected: Shortcut | undefined;
  const erase = btn('', () => {
    if (!selected || !confirm.open) return;
    const { id } = selected;
    dismiss();
    send({ t: 'shortcut.remove', id });
  }, '', 'danger');
  confirm.append(question, target, warning, row(cancel, erase));
  body.append(header, groups, empty, confirm);
  function describe(item: Shortcut) {
    selected = item;
    target.replaceChildren(div('grow', bold(item.label), note(item.app)), chord(item));
  }
  function ask(item: Shortcut) {
    describe(item);
    confirm.showModal();
    cancel.focus();
  }
  const visible = () => [...groups.querySelectorAll<HTMLButtonElement>('.shortcut:not([hidden]) button')];
  function dismiss() {
    confirm.close();
    const previous = visible().find(b => b.dataset.id === selected?.id);
    (previous ?? title).focus({ preventScroll: true });
    selected = undefined;
  }
  confirm.oncancel = event => { event.preventDefault(); dismiss(); };

  let rows: { section: HTMLElement; count: HTMLElement; items: { node: HTMLElement; text: string }[] }[] = [];
  function filter() {
    const query = find.value.trim().toLowerCase();
    let matched = false;
    for (const group of rows) {
      let count = 0;
      for (const item of group.items) {
        item.node.hidden = !item.text.includes(query) && !matchesApp(item.text, query);
        if (!item.node.hidden) count++;
      }
      group.section.hidden = !count;
      put(group.count, String(count));
      if (count) matched = true;
    }
    put(empty, matched ? '' : tr(rows.length ? 'noMatches' : 'noShortcuts'));
  }
  find.oninput = filter;
  return () => {
    put(title, tr('myShortcuts'));
    if (s.shortcuts.length >= 8 && !find.isConnected) header.append(find);
    if (!s.shortcuts.length) { find.remove(); find.value = ''; }
    find.placeholder = tr('findShortcut');
    named(find, find.placeholder);
    put(question, tr('removeShortcut')); named(confirm, tr('removeShortcut'));
    put(warning, tr('shortcutWarning')); put(cancel, tr('cancel')); put(erase, tr('erase'));
    if (confirm.open) {
      const current = s.shortcuts.find(item => item.id === selected?.id);
      if (current) describe(current); else dismiss();
    }

    const byApp = new Map<Shortcut['ref'], Shortcut[]>();
    for (const item of s.shortcuts) {
      if (!byApp.has(item.ref)) byApp.set(item.ref, []);
      byApp.get(item.ref)!.push(item);
    }
    const active = document.activeElement as HTMLButtonElement;
    const index = groups.contains(active) ? visible().indexOf(active) : -1;
    rows = [...byApp.values()].map(entries => {
      const app = entries[0]!.app;
      const count = span();
      const section = el('section', 'shortcut-group', el('h4', '', app, count));
      const items = entries.map(item => {
        const remove = named(btn(tr('erase'), () => ask(item)), [tr('erase'), item.label, app].join(', '));
        remove.dataset.id = item.id;
        const node = div('line shortcut', bold(item.label), chord(item), remove);
        section.append(node);
        return { node, text: [app, item.label, item.legend && legend(item.legend)].join(' ').toLowerCase() };
      });
      return { section, count, items };
    });
    groups.replaceChildren(...rows.map(group => group.section));
    filter();
    if (index >= 0) {
      const available = visible();
      const next = available.find(b => b.dataset.id === active.dataset.id) ?? available[Math.min(index, available.length - 1)];
      (next ?? title).focus({ preventScroll: true });
    }
  };
}

export function mountApps(body: HTMLElement, s: HostState, send: Send) {
  const pending = div('approvals'), integrations = div('integrations'), apps = div('layouts'), shortcuts = div('shortcuts');
  const jumps = div('row jumps');
  body.append(jumps, pending, integrations, apps, shortcuts);
  const land = (section: HTMLElement) => {
    const target = section.querySelector('h3');
    if (target) { target.tabIndex = -1; target.focus({ preventScroll: true }); }
  };
  const go = (section: HTMLElement) => { land(section); section.scrollIntoView({ block: 'start' }); };
  const updateLayouts = mountLayouts(apps, s, send);
  const updateShortcuts = mountShortcuts(shortcuts, s, send);
  // 네이티브가 같은 목록을 통째로 보내도 관련 없는 단추, 검색, 스크롤은 손대지 않는다.
  const signatures = new Map<HTMLElement, string>();
  function changed(section: HTMLElement, data: unknown) {
    const next = JSON.stringify([s.meta.lang, data]);
    if (signatures.get(section) === next) return false;
    signatures.set(section, next);
    return true;
  }
  return () => {
    const reading = pending.contains(document.activeElement);
    if (changed(jumps, !!s.approvals.length)) {
      jumps.replaceChildren();
      if (s.approvals.length) jumps.append(btn(tr('approvals'), () => go(pending)));
      jumps.append(btn(tr('links'), () => go(integrations)), btn(tr('activeApps'), () => go(apps)),
        btn(tr('myShortcuts'), () => go(shortcuts)));
    }
    if (changed(pending, [s.approvals, s.shortcuts])) {
      pending.hidden = !s.approvals.length;
      refreshBody(pending, approvals(s, send), false);
    }
    if (changed(integrations, s.links)) {
      const id = document.activeElement?.closest<HTMLElement>('.integration')?.dataset.link;
      integrations.replaceChildren(links(s, send));
      if (id) {
        const item = [...integrations.querySelectorAll<HTMLElement>('.integration')].find(el => el.dataset.link === id);
        (item?.querySelector('button') ?? item)?.focus({ preventScroll: true });
      }
    }
    if (changed(apps, s.apps)) updateLayouts();
    if (changed(shortcuts, s.shortcuts)) updateShortcuts();
    if (reading && pending.hidden) land(integrations);      // 마지막 승인까지 끝났다
  };
}
