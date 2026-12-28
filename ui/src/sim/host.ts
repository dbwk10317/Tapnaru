import { HOST_LIMITS, webAddress, type AppLink, type HostBridge, type HostIntent, type HostState, type HostView, type Shortcut, type Tablet } from '../../../contract/host-ui.ts';
import native from '../../../contract/native-text.json' with { type: 'json' };
import product from '../../../contract/product.json' with { type: 'json' };
import { isForbidden } from '../../../contract/pack.ts';
import { darkMode, isSkin, languageOf, textOf } from '../presentation.ts';
import type { Lang } from '../../../contract/deck-ui.ts';
import { literal, translated, word, words } from '../strings.ts';
import { agents } from './usage.ts';
import { tile } from './tiles.ts';
import { qr } from './qr.ts';
import { confirmation, otherDeviceDelay } from './confirmation.ts';

export const scenes = ['overview', 'permissions', 'chosenApps', 'firewall', 'firewallPartly', 'offline', 'paused', 'elsewhere', 'unpaired', 'newVersion', 'oneTablet', 'tablets', 'pairFailed', 'shortcutConflict', 'qr', 'pair-compare', 'pair-matched', 'apps', 'approvals', 'links', 'linkSetup', 'linkFailed', 'linkMissing', 'linkWaiting', 'installing', 'manyApps', 'myShortcuts', 'manyShortcuts', 'monitor', 'webAdd', 'fullMonitor', 'settings', 'log', 'logPreview', 'confirm', 'recorder', 'captured', 'rejected', 'compare', 'matched'];

const tablet = 'Galaxy Tab A11+';
/** 네이티브가 채우는 문구. 제품 이름은 가장 흔한 길이로 둔다. */
const named = (id: keyof typeof native.text) => translated(lang => textOf(native.text[id], lang).replace('{product}', product.name));
const registered = (name: string, role: Tablet['role']): Tablet => ({ id: name, name, role, link: 'up', pairedAt: Date.now() - 86400000, lastSeenAt: Date.now() });
function integrationScene(scene: string) {
  const blender: AppLink = { id: 'blender', name: 'Blender', state: 'connected', version: '1.0', appVersion: '5.3', steps: null, action: 'remove' };
  const resolve: AppLink = { id: 'resolve', name: 'DaVinci Resolve', state: 'off', version: null, appVersion: '21', steps: null, action: 'enable' };
  const obs: AppLink = { id: 'obs', name: 'OBS Studio', state: 'connected', version: null, appVersion: '33.0.3', steps: null, action: 'disable' };
  const copy = native.text;
  switch (scene) {
    case 'links':
      Object.assign(blender, { state: 'outdated', version: '0.9', action: 'update' });
      Object.assign(resolve, { state: 'installed', action: 'disable', steps: copy.resolveScript });
      Object.assign(obs, { state: 'installed', steps: copy.obsServer }); break;
    case 'linkSetup':
      Object.assign(blender, { state: 'not_installed', version: null, action: 'install' });
      Object.assign(obs, { state: 'off', steps: copy.obsWhat, action: 'enable' }); break;
    case 'linkFailed':
      Object.assign(blender, { state: 'failed', version: null, action: 'install', steps: copy.blenderFailed });
      Object.assign(resolve, { state: 'failed', action: 'disable', steps: copy.resolveScript });
      Object.assign(obs, { state: 'failed', steps: copy.obsPassword }); break;
    case 'linkMissing':
      Object.assign(blender, { state: 'not_found', appVersion: null, version: null, action: null });
      Object.assign(resolve, { state: 'not_found', appVersion: null, action: null });
      Object.assign(obs, { state: 'not_found', appVersion: null, action: null }); break;
    case 'linkWaiting': Object.assign(blender, { action: 'cancel', steps: copy.blenderCloseRemove }); break;
    case 'installing': Object.assign(blender, { state: 'not_installed', version: null, action: null, steps: copy.blenderInstalling }); break;
  }
  return [blender, resolve, obs];
}
function shortcuts(scene: string, lang: Lang, mac: boolean): Shortcut[] {
  if (scene === 'linkSetup') return [];
  const ctrl = mac ? '⌘' : 'Ctrl', shift = mac ? '⇧' : 'Shift';
  const samples: [string | null, string, string, string[] | null][] = [
    [null, word('allApps', lang), 'sampleSpace', [ctrl, shift, '1']],
    ['0', 'Blender', 'sampleRender', ['F12']],
    ['0', 'Blender', 'sampleSave', [ctrl, shift, 'S']],
    ['0', 'Blender', 'sampleMarker', null],
    ['1', 'DaVinci Resolve', 'sampleCut', [ctrl, 'B']],
    ['1', 'DaVinci Resolve', 'sampleMarker', ['M']],
    ['2', 'Chrome', 'sampleTab', [ctrl, shift, 'T']],
    ['3', 'Affinity', 'sampleSize', [ctrl, mac ? '⌥' : 'Alt', 'I']],
  ];
  const many = scene === 'manyShortcuts';
  return Array.from({ length: many ? 200 : samples.length }, (_, i) => {
    const [ref, app, label, keys] = samples[i % samples.length]!;
    return { ref, app, id: 'key-' + i, label: word(label, lang) + (many ? ' ' + (i + 1) : ''),
      legend: keys ? { kind: 'keys', keys } : null };
  });
}
export function initial(id: string, params = new URLSearchParams(location.search)): HostState {
  const overlay = ['confirm', 'recorder', 'captured', 'rejected', 'compare', 'matched'].includes(id);
  const view = ['tablets', 'apps', 'monitor', 'settings', 'log'].includes(id) ? id as HostView : ['oneTablet', 'pairFailed', 'qr', 'pair-compare', 'pair-matched'].includes(id) ? 'tablets' :
    ['shortcutConflict', 'links', 'linkSetup', 'linkFailed', 'linkMissing', 'linkWaiting', 'installing', 'approvals', 'manyApps', 'myShortcuts', 'manyShortcuts'].includes(id) ? 'apps' :
    ['webAdd', 'fullMonitor'].includes(id) ? 'monitor' : id === 'logPreview' ? 'log' : 'overview';
  const mac = params.get('os') === 'macos' || id === 'permissions' || id === 'chosenApps';
  const theme = params.get('theme');
  const matched = id === 'matched' || id === 'pair-matched';
  const code = matched || id === 'compare' || id === 'pair-compare' ? '482913' : null;
  const pairOpen = id === 'qr';
  const missing = id === 'unpaired' || code !== null;
  const lang = languageOf(params.get('lang'), 'ko');
  const custom = shortcuts(id, lang, mac);
  const skin = params.get('skin');
  const dark = theme ? theme === 'dark' : isSkin(skin) ? darkMode(skin, 'preset', false) : matchMedia('(prefers-color-scheme: dark)').matches;
  const chord = { kind: 'keys' as const, keys: id === 'shortcutConflict' ? ['F12'] : mac ? ['⇧', '⌘', 'F'] : ['Ctrl', 'Shift', 'F'] };
  return {
    meta: {
      product: params.get('product') === 'Tapnaru Studio' ? 'Tapnaru Studio' : product.name, version: product.version, os: mac ? 'macos' : 'windows', lang, view, window: overlay ? 'overlay' : 'main', dark,
      skin: isSkin(skin) ? skin : dark ? 'space' : 'silver', synced: false,
      contrast: (typeof matchMedia === 'function' && matchMedia('(prefers-contrast: more)').matches),
      material: params.get('material') === '1', motion: 'full'
    },
    status: {
      computer: mac ? 'MacBook' : 'Windows', control: missing || id === 'firewall' || id === 'firewallPartly' || id === 'permissions' || id === 'offline' ? 'none' :
        id === 'paused' ? 'paused' : id === 'elsewhere' ? 'elsewhere' : 'here', reason: null,
      tablet: missing ? null : { name: tablet, link: id === 'offline' || id === 'firewallPartly' ? 'down' : 'up' },
      network: id === 'firewall' ? 'blocked' : id === 'offline' ? 'offline' : 'ready'
    },
    // macOS 27.3부터 보이는 가장 긴 안내. 아무것도 허용하지 않았을 때와 일부 앱만 골랐을 때
    permissions: id === 'permissions' ? [{ id: 'accessibility', state: 'missing', title: named('overrideTitle'), why: named('overrideWhy'), required: true }]
      : id === 'chosenApps' ? [{ id: 'accessibility', state: 'missing', title: named('overrideTitle'), why: named('overrideSome'), required: false }]
      : id === 'firewallPartly' ? [{ id: 'firewall', state: 'missing', title: named('firewallTitle'), why: named('firewallPartly'), required: false }] : [],
    pairing: { step: id === 'pairFailed' ? 'failed' : pairOpen ? 'open' : code ? 'compare' : 'closed', qr: pairOpen ? qr : null, expiresInMs: pairOpen ? 120000 : code ? 60000 : null, tablet: code ? tablet : null, code, matched, reason: id === 'pairFailed' ? { code: 'pair_expired' } : null },
    tablets: missing ? [] : id === 'oneTablet' ? [registered(tablet, 'control')] : [registered(tablet, 'control'), { ...registered('iPad mini', 'observe'), link: 'down', lastSeenAt: Date.now() - 8200000 }],
    apps: (id === 'manyApps' ? Array.from({ length: 200 }, (_, i) => word('app', lang) + ' ' + (i + 1))
      : ['Blender', 'DaVinci Resolve', 'Chrome', 'Affinity', ...(id === 'apps' ? ['Visual Studio Code', 'Edge'] : [])]).map((name, i) => ({
      ref: String(i), name, icon: id === 'manyApps' ? null : tile(['blender', 'resolve', 'chrome', 'affinity', 'vscode'][i] ?? ''),
      state: i >= 4 && id === 'apps' ? 'available' : i === 3 ? 'excluded' : 'active', running: i < 3, support: i < 2 ? 'linked' : 'keys', customKeys: custom.filter(k => k.ref === String(i)).length
    })),
    links: integrationScene(id), shortcuts: custom,
    approvals: missing || view === 'apps' && id !== 'approvals' && id !== 'apps' && id !== 'shortcutConflict' ? [] : [{ id: 'a', app: 'Blender', label: word('sampleAction', lang), legend: chord }, { id: 'b', app: 'Chrome', label: word('sampleFind', lang), legend: { kind: 'keys', keys: mac ? ['⌘', 'F'] : ['Ctrl', 'F'] } }]
      .map((a, i) => ({ ...a, label: word(i ? 'sampleFind' : 'sampleAction', lang), legend: a.legend as typeof chord })),
    recorder: ['recorder', 'captured', 'rejected'].includes(id) ? {
      app: 'Blender', label: word('sampleFind', lang), state: id === 'recorder' ? 'waiting' : id === 'captured' ? 'captured' : 'rejected',
      legend: id === 'recorder' ? null : id === 'captured' ? chord : { kind: 'keys', keys: ['Alt', 'Tab'] }, reason: id === 'rejected' ? { code: 'rec_os_combo' } : null, expiresInMs: 45000
    } : null,
    confirm: id === 'confirm' ? { tablet, shared: params.get('shared') !== '0', ...confirmation, key: params.get('key') === 'F13' ? 'F13' : confirmation.key } : null,
    agents: missing ? [] : agents(params.get('agents')).map(({ id, ageMs, limits }) => ({ id, ageMs, limits })),
    monitor: { metrics: true, nodes: id === 'fullMonitor'
      ? Array.from({ length: HOST_LIMITS.nodes }, (_, n) => ({ name: 'NAS ' + (n + 1), id: 'nas-' + n, kind: 'web', state: 'ok' }))
      : [{ name: 'NAS', id: 'nas', kind: 'folder', state: 'ok' }] },
    settings: { autostart: true, lang: 'system', skin: isSkin(skin) ? skin : 'tablet', appearance: isSkin(skin) ? 'preset' : 'system', showInTray: true, workFolder: 'Studio', firewall: id === 'firewall' ? 'blocked' : id === 'firewallPartly' ? 'partly' : 'open' },
    log: [{ id: 'c', kind: 'command', at: Date.now(), text: words.sampleUndo!, result: 'done', reason: null },
    { id: 'd', kind: 'command', at: Date.now() - 6000, text: words.sampleRender!, result: 'failed', reason: { code: 'app_refused', params: { app: 'Blender' } } },
    { id: 'b', kind: 'control', at: Date.now() - 16000, text: words.hostControl!, result: null, reason: null },
    { id: 'a', kind: 'link', at: Date.now() - 45000, text: words.hostLogLink!, result: null, reason: null }],
    notice: id === 'newVersion' ? { id: 'update', tone: 'info', text: words.availableVersion! } : null,
  };
}

export class HostSimulator implements HostBridge {
  onmessage: HostBridge['onmessage'] = null;
  readonly start = new URLSearchParams(location.search).get('scene') ?? 'overview';
  private s = initial(this.start);
  private timer = 0;
  private pairTimer = 0;
  private deadline = 0;
  private expiry = 0;
  private seq = 1;
  constructor() {
    window.addEventListener('keydown', e => {
      const { recorder, confirm, meta } = this.s;
      if (e.repeat || meta.window !== 'overlay' || (this.deadline && performance.now() >= this.deadline)) return;
      if (confirm && e.key === confirm.key) { e.preventDefault(); this.exit('hostControl'); return; }
      if (!recorder || recorder.state !== 'waiting' || ['Control', 'Shift', 'Alt', 'Meta', 'Tab'].includes(e.key)) return;
      e.preventDefault();
      const mac = meta.os === 'macos';
      const modifiers = [e.ctrlKey ? 'Ctrl' : '', e.altKey ? (mac ? 'Opt' : 'Alt') : '', e.shiftKey ? 'Shift' : '', e.metaKey ? 'Cmd' : ''].filter(Boolean);
      const key = e.code.replace(/^Key|^Digit|^Arrow/, '').replace(/^Escape$/, 'Esc');
      const keys = [...modifiers, key];
      const bad = isForbidden(keys.join('+'), meta.os);
      const symbols: Record<string, string> = { Ctrl: '⌃', Opt: '⌥', Shift: '⇧', Cmd: '⌘' };
      recorder.legend = { kind: 'keys', keys: mac ? keys.map(k => symbols[k] ?? k) : keys };
      recorder.state = bad ? 'rejected' : 'captured';
      recorder.reason = bad ? { code: 'rec_os_combo' } : null;
      this.emit();
    });
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', e => {
      if ((!this.s.settings.appearance || this.s.settings.appearance === 'system') && !new URLSearchParams(location.search).has('theme')) { this.s.meta.dark = e.matches; this.emit(); }
    });
  }
  private emit() {
    const expires = this.s.confirm ?? this.s.recorder ?? this.s.pairing;
    if (expires.expiresInMs !== null) {
      if (!this.deadline) this.deadline = performance.now() + expires.expiresInMs;
      expires.expiresInMs = Math.max(0, this.deadline - performance.now());
    } else this.deadline = 0;
    clearTimeout(this.expiry);
    if (expires.expiresInMs !== null) this.expiry = window.setTimeout(() => this.expire(), expires.expiresInMs);
    this.onmessage?.({ m: 'state', patch: structuredClone(this.s) });
  }
  scene(id: string) { clearTimeout(this.timer); clearTimeout(this.pairTimer); this.deadline = 0; this.s = initial(id); this.emit(); }
  compare() {
    this.deadline = 0;
    const name = this.s.tablets.some(t => t.name === tablet) ? 'Galaxy Tab S10' : tablet;
    Object.assign(this.s.pairing, { step: 'compare', qr: null, code: '482913', tablet: name, expiresInMs: 60000 }); this.emit();
  }
  /** 진짜 프로그램처럼 시간이 다하면 창을 닫고 까닭을 남긴다. */
  private expire() {
    const p = this.s.pairing;
    if (this.s.meta.window === 'overlay') { this.exit('expiry'); return; }
    clearTimeout(this.pairTimer);
    Object.assign(p, { step: 'failed', qr: null, code: null, matched: false, reason: { code: 'pair_expired' }, expiresInMs: null });
    this.emit();
  }
  private exit(key: string) {
    this.s.meta.window = 'main'; this.s.recorder = null; this.s.confirm = null;
    this.s.pairing.step = 'closed'; this.s.pairing.matched = false; this.s.pairing.expiresInMs = null; this.s.pairing.code = null;
    this.s.notice = { id: String(++this.seq), text: words[key] ?? literal(key), tone: 'info' }; this.emit();
  }
  post(i: HostIntent) {
    const s = this.s;
    switch (i.t) {
      case 'ready': break;
      case 'view': s.meta.view = i.view; break;
      case 'computer.rename': s.status.computer = i.name; break;
      case 'control.pause': s.status.control = i.on ? 'paused' : this.start === 'elsewhere' ? 'elsewhere' : 'here'; break;
      case 'permission.open': {
        s.permissions = s.permissions.filter(p => p.id !== i.id);
        if (i.id === 'firewall') { s.status.network = 'ready'; s.settings.firewall = 'open'; }
        if (!s.permissions.length && s.status.network === 'ready') s.status.control = 'here'; break;
      }
      case 'permission.recheck':
        s.permissions = []; s.status.network = 'ready'; s.status.control = 'here'; s.settings.firewall = 'open'; break;
      case 'pair.open': this.deadline = 0; s.pairing = { step: 'open', qr, expiresInMs: 120000, tablet: null, code: null, matched: false, reason: null }; break;
      case 'pair.close': s.pairing = initial('overview').pairing; break;
      case 'pair.match': {
        const p = s.pairing;
        if (p.step !== 'compare') return;
        if (!i.same) {
          clearTimeout(this.pairTimer);
          if (s.meta.window === 'overlay') { this.exit('denied'); return; }
          Object.assign(p, { step: 'failed', matched: false, reason: { code: 'pair_denied' }, expiresInMs: null });
          break;
        }
        if (p.matched) return;
        p.matched = true;
        this.pairTimer = window.setTimeout(() => {
          if (s.pairing !== p || !p.matched) return;
          const name = p.tablet;
          if (name && !s.tablets.some(t => t.name === name)) {
            s.tablets.unshift(registered(name, s.tablets.length ? 'observe' : 'control'));
            this.syncTablet();
          }
          if (s.meta.window === 'overlay') { this.exit('paired'); return; }
          Object.assign(p, { step: 'done', matched: false, reason: null, expiresInMs: null });
          this.emit();
        }, otherDeviceDelay);
        break;
      }
      case 'tablet.role':
        for (const t of s.tablets) if (t.id === i.id) t.role = i.role; else if (i.role === 'control') t.role = 'observe';
        this.syncTablet(); break;
      case 'tablet.remove': s.tablets = s.tablets.filter(t => t.id !== i.id); this.syncTablet(); break;
      case 'app.state': s.apps.find(a => a.ref === i.ref)!.state = i.state; break;
      case 'link': {
        const link = s.links.find(l => l.id === i.id);
        if (!link || link.action !== i.action) return;
        if (i.action === 'enable' || i.action === 'disable') {
          const on = i.action === 'enable';
          link.action = on ? 'disable' : 'enable';
          link.steps = i.id === 'obs' ? on ? null : native.text.obsWhat : on ? native.text.resolveScript : null;
          link.state = on ? 'installed' : 'off';
        } else if (i.action === 'cancel') {
          link.action = 'remove'; link.steps = null;
        } else {
          const remove = i.action === 'remove';
          link.action = null;
          link.steps = remove ? native.text.blenderRemoving : native.text.blenderInstalling;
          this.timer = window.setTimeout(() => {
            link.state = remove ? 'not_installed' : 'installed'; link.version = remove ? null : '1.0';
            link.action = remove ? 'install' : 'remove'; link.steps = remove ? null : native.text.blenderOff;
            this.emit();
          }, 2300);
        }
        break;
      }
      case 'approval': case 'approval.all': {
        const picked = s.approvals.filter(a => i.t === 'approval.all' || a.id === i.id);
        if (i.allow) for (const a of picked) this.remember(a.app, a.label, a.legend);
        s.approvals = s.approvals.filter(a => !picked.includes(a)); break;
      }
      case 'shortcut.remove':
        s.shortcuts = s.shortcuts.filter(k => k.id !== i.id);
        for (const app of s.apps) app.customKeys = s.shortcuts.filter(k => k.ref === app.ref).length;
        break;
      case 'recorder.accept':
        if (s.recorder?.state === 'captured') this.remember(s.recorder.app, s.recorder.label, s.recorder.legend);
        this.exit('recordSuccess'); return;
      case 'recorder.retry': if (s.recorder) Object.assign(s.recorder, { state: 'waiting', legend: null, reason: null }); break;
      case 'recorder.cancel': case 'confirm.deny': this.exit('cancelled'); return;
      case 'monitor.metrics': s.monitor.metrics = i.on; break;
      case 'node.add': {
        if (s.monitor.nodes.length >= HOST_LIMITS.nodes) return;
        const url = i.kind === 'web' ? webAddress(i.url) : null;
        if (i.kind === 'web' && !url) return;
        const name = url ? new URL(url).host.slice(0, HOST_LIMITS.name) : word('sampleNode', s.meta.lang) + ' ' + this.seq;
        s.monitor.nodes.push({ name, id: String(++this.seq), kind: i.kind, state: 'ok' });
        break;
      }
      case 'node.remove': s.monitor.nodes = s.monitor.nodes.filter(n => n.id !== i.id); break;
      case 'node.rename': s.monitor.nodes.find(n => n.id === i.id)!.name = i.name; break;
      case 'setting':
        Object.assign(s.settings, { [i.key]: i.value });
        if (i.key === 'lang') s.meta.lang = s.settings.lang === 'system' ? languageOf(navigator.language) : s.settings.lang;
        if (i.key === 'skin') s.settings.appearance = i.value === 'tablet' ? 'system' : 'preset';
        if (i.key === 'appearance' || i.key === 'skin') {
          const theme = new URLSearchParams(location.search).get('theme');
          const dark = theme ? theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
          s.meta.skin = isSkin(s.settings.skin) ? s.settings.skin : dark ? 'space' : 'silver';
          if (!s.meta.contrast) s.meta.dark = darkMode(s.meta.skin, s.settings.appearance ?? 'system', dark);
        }
        break;
      case 'folder.choose': s.settings.workFolder = 'Studio'; break;
      case 'folder.clear': s.settings.workFolder = null; break;
      case 'notice.close': s.notice = null; break;
      case 'log.export': {
        if (!i.text || i.text.length > HOST_LIMITS.log) return;
        const notice = words.previewDemo!;
        s.notice = { id: String(++this.seq), tone: 'info', text: translated(lang => i.name + ' — ' + textOf(notice, lang)) };
        break;
      }
      case 'quit': case 'close': this.exit('demoOnly'); return;
    }
    this.emit();
  }
  private remember(app: string, label: string, legend: Shortcut['legend']) {
    const target = this.s.apps.find(a => a.name === app);
    if (target) target.customKeys++;
    this.s.shortcuts.push({ id: 'saved-' + ++this.seq, app, ref: target?.ref ?? null, label, legend });
  }
  private syncTablet() {
    const t = this.s.tablets.find(t => t.role === 'control');
    this.s.status.tablet = t ? { name: t.name, link: t.link } : null;
    this.s.status.control = t?.link === 'up' ? 'here' : 'none';
  }
}
