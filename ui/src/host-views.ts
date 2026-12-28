import { languages, skinChoices } from './presentation.ts';
import logo from '../design/windows-48.svg';
import { HOST_LIMITS, type HostIntent, type HostState, type HostView, type Permission, type Tablet } from '../../contract/host-ui.ts';
import { badge, bold, btn, check, confirmRow, div, el, field, heading, named, note, preference, put, row, select, span, stack } from './dom.ts';
import { refreshBody } from './focus.ts';
import { keyed } from './fresh.ts';
import { icon } from './icons.ts';
import { date, savedDate, tr, tx, why } from './strings.ts';
import { mountApps } from './host-apps.ts';
import { mountMonitor } from './host-monitor.ts';
import { logFile } from './host-log.ts';
import { match, qrCode } from './overlay.ts';

type Send = (intent: HostIntent) => void;
const textBlock = (title: string, description: string) => div('grow', bold(title), note(description));
const line = (...items: Arguments) => div('line', ...items);
type Arguments = Parameters<typeof row>;

// 접근 문제는 한 번에 하나만 안내한다. 다시 확인하면 네이티브가 남은 권한을 보내 준다.
function nextAction(s: HostState, send: Send) {
  const { network } = s.status;
  function problem(name: string, description: string, id?: Permission['id']) {
    const open = id && btn(tr(id === 'firewall' ? 'firewallAllow' : 'openSettings'), () => send({ t: 'permission.open', id }), '', 'solid');
    const recheck = btn(tr('refresh'), () => send({ t: 'permission.recheck' }), '', open ? '' : 'solid');
    return keyed(div('permission', row(icon('warning'), heading(name)), note(description), row(recheck, open)), 'problem', id ?? name);
  }
  if (network === 'offline') return problem(tr('offline'), tr('offlineGuide'));
  const blocked = network === 'blocked', firewall = s.permissions.find(p => p.id === 'firewall');
  if (blocked && !firewall) return problem(tr('firewall'), tr('firewallGuide'), 'firewall');
  const p = blocked ? firewall : s.permissions.find(p => p.required) ?? s.permissions[0];
  if (!p) return null;
  const title = tx(p.title) + ' · ' + tr(p.required ? 'required' : 'optional');
  return problem(title, tx(p.why) + (p.state === 'restart' ? ' ' + tr('restart') : ''), p.id);
}

function overview(s: HostState, send: Send, layouts: () => void) {
  const st = s.status, tablet = st.tablet, paused = st.control === 'paused';
  const fix = nextAction(s, send);
  const status = paused ? 'inputPaused' : st.control === 'none' ? 'noControl' :
    st.control === 'manual' ? 'manualHere' : st.control;
  // 알림 영역 메뉴의 '태블릿 등록'처럼 한 번에 QR까지 간다. 이미 보이는 QR과 숫자 비교는 새로 시작하지 않는다.
  const pair = () => {
    send({ t: 'view', view: 'tablets' });
    if (s.pairing.step !== 'open' && s.pairing.step !== 'compare') send({ t: 'pair.open' });
  };
  const action = tablet
    ? btn(tr(paused ? 'resumeInput' : 'pause'), () => send({ t: 'control.pause', on: !paused }), paused ? 'run' : 'pause', paused && !fix ? 'solid' : '')
    : btn(tr('pairTablet'), pair, 'plus', fix ? '' : 'solid');
  const intro = !tablet && !s.tablets.length && !fix;
  const state = div('host-status', div('grow', el('h2', '', tr(tablet ? status : 'hostWelcome')),
    span('source', tablet ? tablet.name + ' · ' + tr(tablet.link) : tr('setupPC').replace('{product}', () => s.meta.product))), action,
    st.reason && note(why(st.reason, true)), !tablet && s.tablets.length > 0 && note(tr('tabletLimit')));
  state.dataset.control = st.control;
  if (intro) {
    const brand = el('img', 'pair-brand');
    brand.alt = s.meta.product;
    brand.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(logo);
    state.prepend(brand);
    state.classList.add('pair-start');
    return stack(state);
  }
  if (!tablet) return stack(fix, state);
  state.classList.add('paired-pc');
  const enabled = s.apps.filter(a => a.state === 'active');
  const running = enabled.filter(a => a.running);
  const visible = running.length ? running : enabled;
  const sample = el('ul', 'app-preview');
  const limit = 4;
  for (const a of visible.slice(0, limit)) {
    sample.append(el('li', '', badge(a.name, a.icon), span('app-name', a.name)));
  }
  if (visible.length > limit) sample.append(el('li', 'extra-apps', '+' + (visible.length - limit)));
  const manage = btn(tr('manageApps'), layouts);
  const preview = div('line overview-apps',
    div('grow', bold(tr(running.length ? 'runningLayouts' : 'activeApps')), visible.length ? sample : note(tr('appsGuide'))), manage);
  const approvals = s.approvals.length && !fix ? div('line pending-keys',
    div('grow', bold(tr('approvals') + ' · ' + s.approvals.length), note([...new Set(s.approvals.map(a => a.app))].join(', '))),
    btn(tr('reviewKeys'), () => send({ t: 'view', view: 'apps' }))) : null;
  return stack(fix, state, approvals, preview);
}

function mountTablets(body: HTMLElement, s: HostState, send: Send, simulate?: () => void) {
  const compare = match(s, send), registration = div('registration'), list = div('registered');
  body.append(registration, list);
  function step() {
    const p = s.pairing;
    if (p.step === 'compare') return compare();
    if (p.step === 'closed') return div('pair', span('grow', tr('tabletLimit')), btn(tr('pairTablet'), () => send({ t: 'pair.open' }), 'plus', 'solid'));
    if (p.step === 'open') return div('qr-layout', p.qr && qrCode(p.qr), stack(heading(tr('pairTablet')), note(tr('pairTabletGuide')), div('deadline'),
      row(btn(tr('cancel'), () => send({ t: 'pair.close' })), simulate && btn(tr('qrDemo'), simulate, '', 'expires'))));
    const close = btn(tr('close'), () => send({ t: 'pair.close' }));
    // 거절·신뢰·등록 수 문제는 먼저 원인을 확인한다. 시간만 지난 경우에만 새 코드를 권한다.
    if (p.step === 'failed' && p.reason?.code === 'pair_expired')
      return line(div('grow', bold(why(p.reason))), btn(tr('newQR'), () => send({ t: 'pair.open' }), 'reload', 'solid'), close);
    return line(textBlock(tr(p.step === 'done' ? 'paired' : 'failed'), why(p.reason, true)), close);
  }
  return () => {
    const next = step();
    if (registration.firstChild !== next) {
      const buttons = [...registration.querySelectorAll('button')];
      const at = buttons.indexOf(document.activeElement as HTMLButtonElement);
      registration.replaceChildren(next);
      if (at >= 0) (next.querySelectorAll('button')[s.pairing.step === 'compare' ? 0 : at] ?? next.querySelector('button'))?.focus({ preventScroll: true });
    }
    refreshBody(list, registered(s, send), false);
  };
}
function registered(s: HostState, send: Send) {
  const body = stack(heading(tr('registered')));
  if (!s.tablets.length) body.append(note(tr('noTablets')));
  for (const t of s.tablets) {
    const role = select(tr('role') + ' · ' + t.name, [['control', tr('control')], ['observe', tr('observe')]], t.role, value => send({ t: 'tablet.role', id: t.id, role: value as Tablet['role'] }));
    const info = tr(t.link) + (t.lastSeenAt === null ? '' : ' · ' + tr('seen') + ' ' + savedDate(t.lastSeenAt));
    const item = line(icon('tablet'), textBlock(t.name, info), role);
    item.title = tr('paired') + ' · ' + date(t.pairedAt);
    item.append(btn(tr('forget'), () => confirmRow(item, t.name + ' · ' + tr('forgetConfirm'), () => send({ t: 'tablet.remove', id: t.id }))));
    body.append(keyed(item, 'tablet', t.id));
  }
  return body;
}
function settings(s: HostState, send: Send) {
  const p = s.settings, name = field(tr('name'), s.status.computer, HOST_LIMITS.name);
  const firewall = { open: 'firewallOpen', partly: 'firewallPartly', blocked: 'firewallClosed' };
  const rename = () => { if (name.value.trim()) send({ t: 'computer.rename', name: name.value.trim() }); };
  name.onkeydown = e => { if (e.key === 'Enter' && !e.isComposing && e.keyCode !== 229) rename(); };
  const quit = row(btn(tr('quit'), () => confirmRow(quit, tr('quitCheck'), () => send({ t: 'quit' })), 'power'));
  return stack(keyed(line(bold(tr('name')), span('spacer'), name, btn(tr('rename'), rename)), 'computer'),
    preference('lang', [['system', tr('system')], ...languages], p.lang, value => send({ t: 'setting', key: 'lang', value })),
    p.skin && preference('skin', [['tablet', tr('syncSkin')], ...skinChoices(s.meta.lang)], p.skin, value => send({ t: 'setting', key: 'skin', value }),
      p.skin === 'tablet' ? tr(s.meta.synced ? 'syncActive' : 'syncWaiting') : ''),
    p.appearance && p.skin !== 'tablet' && preference('theme', ['preset', 'system', 'light', 'dark'].map(id => [id, tr(id)]),
      p.appearance, value => send({ t: 'setting', key: 'appearance', value })),
    line(check(tr('autostart'), p.autostart, value => send({ t: 'setting', key: 'autostart', value }))),
    line(check(tr(s.meta.os === 'macos' ? 'menuBar' : 'tray'), p.showInTray, value => send({ t: 'setting', key: 'showInTray', value }))),
    line(textBlock(tr('workFolder'), p.workFolder?.split(/[\\/]/).at(-1) || tr('none')), btn(tr('chooseFolder'), () => send({ t: 'folder.choose' })), p.workFolder && btn(tr('clear'), () => send({ t: 'folder.clear' }))),
    // 맥에서는 방화벽을 살피지 않는다. 켜 두었으면 맥이 스스로 묻는다.
    s.meta.os !== 'macos' && line(bold(tr('firewall')), span('spacer'), tr(p.firewall ? firewall[p.firewall] : 'unreadable')),
    note(s.meta.product + ' · ' + s.meta.version + ' · Pretendard · SIL OFL 1.1'), keyed(quit, 'quit'));
}
function mountLog(body: HTMLElement, s: HostState, send: Send) {
  const title = el('h2'), filename = bold(''), privacy = note('');
  const text = el('textarea');
  text.readOnly = true; text.spellcheck = false; text.autofocus = true;
  text.setAttribute('aria-describedby', 'log-privacy');
  privacy.id = 'log-privacy';
  const preview = el('dialog', 'host-dialog log-preview');
  const cancel = btn('', () => preview.close()), save = btn('', () => {
    if (!preview.open || !snapshot) return;
    preview.close();
    send({ t: 'log.export', ...snapshot });
  }, 'downloads', 'solid');
  const saveLabel = span();
  save.append(saveLabel);
  preview.append(title, filename, text, privacy, row(cancel, save));
  let snapshot: ReturnType<typeof logFile> | undefined;
  const exportLog = btn('', () => {
    snapshot = logFile(s);
    put(filename, snapshot.name);
    text.value = snapshot.text;
    text.setSelectionRange(0, 0);
    text.scrollTop = 0;
    preview.showModal();
  }, 'downloads');
  const label = span(), help = note(''), list = div('entries');
  exportLog.append(label);
  body.append(div('log-toolbar', help, exportLog), list, preview);
  return () => {
    put(help, tr('logHelp')); put(label, tr('exportLog'));
    put(title, tr('logPreview')); named(preview, tr('logPreview')); named(text, tr('logPreview'));
    put(privacy, tr('logHelp')); put(cancel, tr('cancel')); put(saveLabel, tr('save'));
    exportLog.disabled = !s.log.length;
    if (!s.log.length) list.replaceChildren(note(tr('noHistory')));
    else list.replaceChildren(...s.log.map(e => line(span('time', date(e.at)),
      textBlock(tx(e.text), [tr(e.kind), why(e.reason)].filter(Boolean).join(' — ')), e.result && bold(tr(e.result)))));
  };
}
export const views: Record<HostView, string> = { overview: 'dashboard', tablets: 'tablet', apps: 'grid', monitor: 'scopes', settings: 'settings', log: 'clock' };
export function mountHostView(body: HTMLElement, s: HostState, send: Send, layouts: () => void, simulate?: () => void) {
  body.replaceChildren();
  switch (s.meta.view) {
    case 'apps': return mountApps(body, s, send);
    case 'monitor': return mountMonitor(body, s, send);
    case 'log': return mountLog(body, s, send);
    case 'tablets': return mountTablets(body, s, send, simulate);
    case 'settings': return () => refreshBody(body, settings(s, send), false);
    default: return () => refreshBody(body, overview(s, send, layouts), false);
  }
}
