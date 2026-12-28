import { matchesApp } from './app-search.ts';
import type { LibraryApp, Prefs } from '../../contract/deck-ui.ts';
import { badge, bold, btn, check, chosen, confirmRow, div, el, field, heading, mark, named, note, portButton, put, row, segments, span, stack } from './dom.ts';
import { icon } from './icons.ts';
import { silent } from './feedback.ts';
import { keyed } from './fresh.ts';
import { ago, date, savedDate, tr, tx, why } from './strings.ts';
import { jobInfo } from './rail.ts';
import { amount, chart, memory } from './metrics.ts';
import { canOpenOutput, hasControl, type Session } from './session.ts';

/** 앱 연동의 상태를 부르는 말 */
const LINKS = { on: 'on', wait: 'installed', off: 'linkOff', setup: 'setup' } as const;

export function libraryView(ctx: Session, search = '') {
  const { state: s, send } = ctx, lib = s.library, id = lib.hostId;
  const owners = segments(tr('computers'), ...s.hosts.map(h => chosen(portButton(h, s.hosts, () => send({ t: 'library.host', hostId: h.id })), h.id === id)));
  const root = stack(s.hosts.length > 1 && owners);
  root.classList.add('app-catalog');
  if (!id) return root;
  const home = lib.home ?? [], names = new Map(lib.apps.map(a => [a.ref, a.name]));
  function placement(a: LibraryApp, from: number) {
    const box = div('home-options'), grid = div('home-grid'), preview = div('home-preview');
    const toggle = btn(tr(from ? 'homeMove' : 'putHome'), () => {
      grid.hidden = !grid.hidden;
      preview.replaceChildren();
      toggle.ariaExpanded = String(!grid.hidden);
    }, 'home');
    toggle.ariaExpanded = 'false';
    grid.hidden = true;
    for (const slot of home) {
      const before = slot.ref, name = slot.locked ? tr(before ? 'customSlot' : 'freeSlot') : names.get(before!) ?? '—';
      const pick = btn('', () => {
        if (!before) return;
        for (const b of grid.querySelectorAll('button')) chosen(b, b === pick);
        const apply = btn(tr('apply'), () => {
          if (before === a.ref) return;
          ctx.send({ t: 'app.place', hostId: id!, ref: a.ref, cell: slot.cell, before, from });
          grid.hidden = true; toggle.ariaExpanded = 'false'; preview.replaceChildren();
        }, 'check', 'solid');
        preview.replaceChildren(bold(name + (from ? ' ↔ ' : ' → ') + a.name), apply);
      });
      pick.append(span('', String(slot.cell)), bold(name));
      pick.disabled = slot.locked || !before || before === a.ref;
      grid.append(pick);
    }
    box.append(toggle, grid, preview);
    return box;
  }
  function entry(a: LibraryApp) {
    const action = (t: 'app.add' | 'app.exclude' | 'app.block' | 'app.restore' | 'app.purge') => send({ t, hostId: id!, ref: a.ref });
    const support = tr(a.support === 'keys' ? 'shortcuts' : a.linkState ? LINKS[a.linkState] : a.support);
    const status = [a.state === 'excluded' || a.state === 'blocked' ? tr(a.state) : support, a.running && a !== fg && tr('opened')].filter(Boolean).join(' · ');
    const line = div('line', badge(a.name, a.icon), div('grow', bold(a.name), note(status)));
    if (a.state === 'available') line.append(btn(tr('addApp'), () => action('app.add'), 'plus'));
    else {
      const options = div('advanced');
      if (a.state === 'active') {
        const open = btn(tr('openApp'), () => { send({ t: 'app.open', hostId: id!, ref: a.ref }); ctx.show(''); });
        open.disabled = !hasControl(s) || s.route.target !== id;
        line.append(open);
        const from = home.find(slot => slot.ref === a.ref);
        if (!from?.locked && home.some(slot => !slot.locked && slot.ref !== a.ref) && !a.ref.endsWith(':explorer') && !a.ref.endsWith(':finder'))
          options.append(placement(a, from?.cell ?? 0));
      }
      const details = [a.customKeys ? tr('custom') + ' ' + a.customKeys : '', a.savedAt ? savedDate(a.savedAt) : ''].filter(Boolean).join(' · ');
      const toggle = btn(tr('more'), () => {
        toggle.ariaExpanded = String(options.hidden);
        options.classList.toggle('open', !!options.hidden);
        options.hidden = !options.hidden;
      }, 'down');
      toggle.ariaExpanded = 'false';
      options.hidden = true;
      options.append(a.state === 'active' ? btn(tr('exclude'), () => action('app.exclude')) : btn(tr('restore'), () => action('app.restore'), 'undo'));
      if (a.state !== 'blocked') options.append(btn(tr('blocked'), () => action('app.block'), 'lock'));
      options.append(span('spacer'), btn(tr('purge'), () => confirmRow(options, tr('purgeConfirm'), () => action('app.purge')), '', 'danger'));
      if (details) options.append(note(details));
      line.append(toggle, options);
    }
    return keyed(line, 'library', id!, a.ref, a.state, String(hasControl(s) && s.route.target === id), JSON.stringify(home));
  }
  const query = search.trim().toLowerCase();
  const apps = query ? lib.apps.filter(a => matchesApp(a.name, query)) : lib.apps;
  const browse = btn(tr('browseDecks'), () => ctx.show('catalog'), 'grid', 'catalog-open');
  if (query && !apps.length) { root.append(note(tr('noAppMatches')), browse); return root; }
  root.append(browse);
  const fg = apps.find(a => a.ref === lib.foreground);
  if (fg) root.append(heading(tr('foreground')), entry(fg));
  // 전용 배열은 몇몇 앱에만 있다. 깔린 앱 수십 개 사이에 흩어지지 않게 따로 먼저 보인다.
  const groupOf = (a: LibraryApp) => a.state !== 'available' ? a.state : a.support === 'template' ? 'otherApps' : 'ownLayout';
  for (const group of ['active', 'excluded', 'blocked', 'ownLayout', 'otherApps']) {
    // 지금 열려 있는 앱부터 찾기 쉽게 위로 올린다. 나머지 차례는 컴퓨터가 정한 그대로다.
    const list = apps.filter(a => groupOf(a) === group && a !== fg).sort((a, b) => Number(b.running) - Number(a.running));
    if (list.length) root.append(heading(tr(group)), ...list.map(entry));
  }
  root.append(note(tr('excludeInfo')));
  return root;
}

export function monitorView(ctx: Session) {
  const s = ctx.state, jobs = s.jobs.filter(j => ctx.host(j.hostId));
  const machines = div('observations');
  for (const h of s.hosts) {
    const m = s.monitor.hosts[h.id];
    const pane = stack(div('pair', row(mark(h), heading(h.name)), note(tr(h.link))));
    if (m) {
      pane.dataset.age = String(m.ageMs ?? '');
      pane.append(chart(m));
      for (const [name, val] of [['CPU', amount(m.cpu)], ['GPU', amount(m.gpu)], ['RAM', memory(m.ramUsed, m.ramTotal)], ['VRAM', memory(m.vramUsed, m.vramTotal)], [tr('storage'), amount(m.diskUsed)], [tr('temperature'), amount(m.temp, ' °C')]] as const)
        pane.append(div('pair', name, bold(val)));
      pane.append(div('pair', tr('seen'), span('age')));
    }
    machines.append(pane);
  }
  const body = stack(machines, heading(tr('jobs')));
  if (!jobs.length) body.append(note(tr('noJobs')));
  for (const j of jobs) body.append(jobInfo(ctx, j));
  body.append(heading(tr('nodes')));
  if (!s.monitor.nodes.length) body.append(note(tr('none')));
  for (const n of s.monitor.nodes) {
    const row = div('line remote', bold(n.name), span('', tr(n.state)), span('', amount(n.storageUsed)), span('', tx(n.detail)), span('spacer'), span('lag', tr('stale')), span('age'));
    row.dataset.age = String(n.ageMs ?? '');
    body.append(row);
  }
  tickMonitor(ctx, body);
  return body;
}
export function tickMonitor(ctx: Session, body: HTMLElement) {
  const delta = ctx.age('monitor');
  for (const node of body.querySelectorAll<HTMLElement>('[data-age]')) {
    const age = node.dataset.age ? Number(node.dataset.age) + delta : null;
    const stale = age === null || age >= (node.classList.contains('remote') ? 45000 : 3000);
    node.classList.toggle('stale', stale);
    put(node.querySelector('.age')!, ago(age));
    const label = node.querySelector<HTMLElement>('.lag');
    if (label) label.hidden = !stale;
  }
}
export function outputView(ctx: Session) {
  const { output: o, token } = ctx.state.audio;
  const body = stack();
  body.classList.add('outputs');
  if (o.reason) body.append(note(why(o.reason, true)));
  if (!canOpenOutput(ctx.state)) return body;
  const h = ctx.host(ctx.state.audio.hostId);
  const source = div('source', h && row(mark(h), bold(h.name)));
  const routes = div('output-routes');
  const mixer = ctx.state.audio.mixer ?? [];
  if (mixer.length) body.append(heading(tr('appVolumes')));
  for (const c of mixer) {
    const copies = mixer.filter(x => x.name === c.name);
    const name = copies.length > 1 ? c.name + ' ' + (copies.indexOf(c) + 1) : c.name;
    const input = named(el('input'), name + ' · ' + tr('appVolumes')), value = span('mix-percent', amount(c.volume));
    input.type = 'range'; input.min = '0'; input.max = '100'; input.defaultValue = String(c.volume);
    input.onpointerdown = () => input.dataset.drag = 'true';
    input.onpointerup = input.onpointercancel = () => { delete input.dataset.drag; };
    const level = () => {
      put(value, amount(input.valueAsNumber));
      input.style.setProperty('--percent', input.value + '%');
    };
    level();
    input.oninput = level;
    input.onchange = () => ctx.send({ t: 'channel.volume', token, ref: c.ref, value: input.valueAsNumber });
    const mute = chosen(btn('', () => ctx.send({ t: 'channel.mute', token, ref: c.ref, on: !c.muted }), c.muted ? 'mute' : 'audio'), c.muted);
    named(mute, name + ' · ' + tr(c.muted ? 'unmute' : 'mute'));
    body.append(keyed(div('line mixer-row', div('grow', row(bold(name), span('spacer'), value), input), mute), 'channel', token, c.ref));
  }
  if (mixer.length) body.append(heading(tr('output')));
  body.append(div('signal-path', source, routes));
  const face = (kind: typeof o.kind, name: string, current: boolean) => [
    icon(kind === 'display' ? 'desktop' : kind === 'other' ? 'audio' : kind),
    div('grow', bold(name), note(tr(current ? 'outputActive' : kind === 'display' ? 'screenOutput' : kind === 'other' ? 'audioDevice' : kind))),
  ];
  if (o.switchable && o.choices.length) {
    for (const c of o.choices) {
      const b = chosen(btn('', () => { ctx.send({ t: 'output', token, ref: c.ref }); ctx.show(''); }), c.current);
      b.className = 'line';
      b.append(...face(c.kind, c.name, c.current));
      if (c.current) b.append(icon('check'));
      b.disabled = c.current;
      routes.append(b);
    }
  } else {
    // 여기서 바꿀 수 없는 컴퓨터에서도 지금 어디로 나가는지는 보인다.
    if (o.name) routes.append(div('line', ...face(o.kind, o.name, true)));
    routes.append(btn(tr('outputSettings'), () => ctx.send({ t: 'output.settings' }), 'settings'));
  }
  return body;
}
export function historyView(ctx: Session) {
  const body = stack();
  if (ctx.state.log.every(silent)) body.append(note(tr('noHistory')));
  for (const e of ctx.state.log) {
    if (silent(e)) continue;
    const h = ctx.host(e.hostId);
    const record = div('line log-line', mark(h),
      div('grow', bold(tx(e.label)), span('time', [h?.name, e.app, date(e.at)].filter(Boolean).join(' · '))),
      span('log-status', icon(e.result === 'done' ? 'check' : e.result === 'cancelled' ? 'close' :
        e.result === 'sent' ? 'bolt' : e.result === 'failed' ? 'warning' : 'clock'), tr(e.result)),
      e.reason && note(why(e.reason, true)));
    record.dataset.result = e.result;
    body.append(record);
  }
  return body;
}
export function settingsView(ctx: Session) {
  const { state: s, send, show } = ctx, p = s.prefs;
  const pref = (key: keyof Prefs, value: unknown) => send({ t: 'pref', key, value });
  const options = (key: keyof Prefs, values: [string | number, string][]) => div('line', bold(tr(key)), span('spacer'), segments(tr(key), ...values.map(([id, label]) => chosen(btn(label, () => pref(key, id)), (p[key] ?? 'auto') === id))));
  const body = stack(s.hosts.length < 2 && div('line pair-shortcut',
    bold(tr('computers')), span('spacer'), btn(tr('pair'), () => send({ t: 'pair.open' }), 'plus')),
    heading(tr('preferences')),
    options('lang', [['ko', tr('korean')], ['en', tr('english')]]),
    options('theme', [['auto', tr('auto')], ['light', tr('light')], ['dark', tr('dark')]]),
    options('skin', (['glass', 'frost', 'solid'] as const).map(id => [id, tr(id)])),
    options('keyLayout', [['auto', tr('byApp')], ['grid', tr('grid')]]),
    options('railView', [['auto', tr('auto')], ['performance', tr('performance')], ['tools', tr('mixerPanel')]]),
    options('textScale', [1, 1.15, 1.3, 1.5].map(n => [n, Math.round(n * 100) + '%'])),
    options('dimAfterMin', [0, 5, 15, 30].map(n => [n, n ? n + ' ' + tr('min') : tr('neverDim')])),
    div('line settings-actions', check(tr('legends'), p.legends, on => pref('legends', on))),
    heading(tr('applySettings')),
    div('line settings-actions', check(tr('motion'), p.motion === 'reduced', on => pref('motion', on ? 'reduced' : 'system'))),
    s.meta.hasVibrator && div('line settings-actions', check(tr('haptics'), p.haptics, on => pref('haptics', on))),
    div('line settings-actions', check(tr('clickSound'), p.clickSound, on => pref('clickSound', on))),
    heading(tr('computers')));
  for (const h of s.hosts) {
    const name = field(tr('name'), h.name);
    const line = div('line computer-line', mark(h), div('grow', bold(h.name), note('v' + (h.version ?? '—'))), name, btn(tr('rename'), () => { if (name.value.trim()) send({ t: 'host.rename', hostId: h.id, name: name.value.trim() }); }));
    if (h.outdated !== 'none') line.append(note(why({ code: 'update_' + h.outdated, params: { host: h.name } }, true)));
    line.append(btn(tr('forget'), () => confirmRow(line, h.name + ' · ' + tr('forgetConfirm'), () => send({ t: 'host.forget', hostId: h.id }))));
    body.append(keyed(line, 'computer', h.id));
  }
  body.classList.add('preferences');
  body.append(div('line', btn(tr('export'), () => send({ t: 'export' })), btn(tr('import'), () => send({ t: 'import' })), span('spacer'), btn(tr('about'), () => show('about'))));
  return body;
}
export function aboutView(ctx: Session) {
  const m = ctx.state.meta;
  return div('about stack', span('source-icon',icon('desktop')), heading(m.product + ' ' + m.version), note(m.device),
    heading(tr('font')), note('Pretendard · Regular · SemiBold · Bold'),
    note('Copyright © 2021 Kil Hyung-jin · SIL Open Font License 1.1'), btn(tr('previous'), () => ctx.show('settings'), 'back', 'previous'));
}
