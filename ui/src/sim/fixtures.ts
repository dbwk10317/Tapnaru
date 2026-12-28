import type { AgentUsage, Audio, DeckState, HostMetrics, HostView, Phase, Route, Setup } from '../../../contract/deck-ui.ts';
import { literal, words } from '../strings.ts';
import { layout, library } from './layout.ts';
import { obs } from './live.ts';
import product from '../../../contract/product.json' with { type: 'json' };

export const machines: HostView[] = [
  { id: 'win', name: 'Windows', mark: 1, os: 'windows', form: 'desktop', link: 'up', control: true, version: product.version, outdated: 'none' },
  { id: 'mac', name: 'MacBook', mark: 2, os: 'macos', form: 'laptop', link: 'up', control: true, version: product.version, outdated: 'none' },
];
export const scenes = ['controlling', 'switching', 'delayed', 'observing', 'waiting', 'unpaired', 'scan', 'lock', 'lockedKeys', 'disconnected', 'late', 'typing', 'lost', 'manualTabs', 'states', 'blank', 'stale', 'pending', 'away', 'unregistered', 'apps', 'home', 'files', 'sequence', 'blocked', 'both', 'long', 'mesh', 'sculpt', 'finalcut', 'chrome', 'spotify', 'resolve', 'obs', 'obs-studio', 'obs-paused', 'obs-retry', 'obs-idle', 'obs-one', 'obs-many', 'obs-behind', 'obs-closed', 'obs-off', 'edit', 'library', 'settings', 'monitor', 'history', 'compare'];
// 주소로 연 장면은 사진을 찍는 동안 유지한다. 체험 중에는 같은 상태를 실제 순서로 거친다.
export const setupScenes = [
  'first', 'pair-choose', 'pair-search', 'pair-second', 'scan', 'pair-connecting', 'pair-compare',
  'pair-connecting-mac', 'pair-compare-mac', 'pair-accepted', 'pair-done-one', 'pair-done', 'pair-view-only', 'pair-same-name',
  'pair-failed', 'pair-expired', 'pair-denied', 'pair-unreachable',
  'pair-limit', 'pair-untrusted', 'qr-invalid',
];
export function setupScene(s: DeckState, scene: string, epoch: number) {
  const aliases: Record<string, string> = { unpaired: 'first', compare: 'pair-compare' };
  const id = Object.hasOwn(aliases, scene) ? aliases[scene]! : scene;
  if (!setupScenes.includes(id)) return;
  const { pairing: p } = s.setup;
  const [win, mac] = machines as [HostView, HostView];
  const joining = (h: HostView) => { p.hostId = h.id; p.hostName = h.name; p.hostOs = h.os; };
  const paired = ['pair-done', 'pair-limit', 'pair-same-name'].includes(id) ? 2 :
    ['pair-done-one', 'pair-second', 'pair-view-only', 'pair-connecting-mac', 'pair-compare-mac', 'pair-accepted'].includes(id) ? 1 : 0;
  s.hosts.length = paired;
  if (!paired) s.route = route('unpaired', win, epoch);
  p.nearby = id === 'pair-search' ? [] : p.nearby.slice(paired);
  switch (id) {
    case 'first': break;
    case 'scan': p.step = 'scanning'; break;
    case 'pair-choose': case 'pair-search': case 'pair-second': p.step = 'choose'; break;
    case 'pair-connecting': case 'pair-connecting-mac': p.step = 'connecting'; joining(paired ? mac : win); break;
    case 'pair-compare': case 'pair-compare-mac': case 'pair-accepted':
      p.step = 'compare'; joining(paired ? mac : win); p.code = '482913'; p.accepted = id === 'pair-accepted'; break;
    case 'pair-view-only': case 'pair-same-name': case 'pair-done-one': case 'pair-done': {
      if (id === 'pair-same-name') s.hosts[0]!.name = s.hosts[1]!.name = 'Studio';
      const host = s.hosts[paired - 1]!;
      p.step = 'done'; joining(host);
      if (id === 'pair-view-only' || id === 'pair-same-name') {
        p.reason = { code: 'observe_only', params: { host: host.name } };
        s.route = { ...route('waiting', host, epoch), reason: p.reason };
      }
      break;
    }
    default:
      p.step = 'failed';
      p.reason = { code: id === 'pair-failed' ? 'camera_denied' : id.replaceAll('-', '_') };
  }
}
export function route(phase: Phase, host: HostView, epoch: number): Route {
  const target = phase === 'controlling' ? host.id : null;
  const code = ({ switching: 'prior_release', delayed: 'link_delayed', waiting: 'host_locked', observing: 'observing' } as Record<string, string>)[phase];
  return {
    phase, target, epoch, expected: ['switching', 'delayed', 'waiting'].includes(phase) ? host.id : null, from: target ?? machines.find(h => h.id !== host.id)?.id ?? null,
    reason: code ? { code, params: { host: host.name } } : null, elapsedMs: 0
  };
}
export function audioFor(hosts: HostView[], r: Route, volume: Record<string, number>, live: Record<string, boolean>, rev: number, offline = false): Audio {
  const token = r.epoch + '-' + rev;
  const id = r.target, ready = !!id && !offline;
  return {
    hostId: id, token, output: {
      state: ready ? 'ready' : offline ? 'connecting' : 'locked', reason: ready ? null : offline ? { code: 'speaker_connecting' } : r.reason,
      name: ready ? 'USB DAC' : null, kind: 'speaker', shared: true, volume: ready ? volume[id!]! : null, muted: ready ? false : null, canVolume: ready, canMute: ready,
      choices: [{ ref: 'usb', name: 'USB DAC', kind: 'speaker', current: true }, { ref: 'head', name: 'Studio Pro', kind: 'headphones', current: false }], switchable: true,
    }, mics: hosts.map(h => ({ hostId: h.id, name: 'USB Mic', token: token + h.id, live: h.link === 'down' ? null : live[h.id]!, controllable: h.id === id, reason: null }))
  };
}
export function sample(t: number) { return Math.round(64 + Math.sin(t * .35) * 8 + Math.cos(t * 1.24) * 6 + Math.cos(t * 2.4) * 4 + Math.sin(t * .08) * 12); }
export function processor(t: number) {
  return Math.round(31 + 9 * Math.sin(.52 * t) + 6 * Math.cos(.87 * t) + 5 * Math.sin(1.77 * t) + 25 * Math.pow(Math.max(0, Math.cos(.28 * t)), 6));
}
function metrics(mac: boolean): HostMetrics {
  const cpu = Array.from({ length: 60 }, (_, i) => processor(i - 32));
  const gpu = Array.from({ length: 60 }, (_, i) => mac ? null : sample(i - 32));
  return {
    ageMs: 0, lead: mac ? 'cpu' : 'gpu', cpu: cpu[59]!, gpu: gpu[59]!, ramUsed: mac ? 12 : 21, ramTotal: mac ? 24 : 64, vramUsed: mac ? null : 9.8,
    vramTotal: mac ? null : 16, temp: mac ? null : 64, diskUsed: 53, history: { cpu, gpu }
  };
}
const HOUR = 3_600_000, WEEK = 10_080;
/** 주소의 agents=로 고른 사용량. 값은 모두 지어낸 것이다. */
export function agents(kind: string | null): AgentUsage[] {
  const limit = (minutes: number, used: number, hours: number | null, model: string | null = null) => ({ minutes, used, model, leftMs: hours === null ? null : Math.round(hours * HOUR) });
  const claude = { id: 'claude', name: 'Claude', ageMs: 40_000, limits: [limit(300, 36, 3.6), limit(WEEK, 5, 9.7), limit(WEEK, 0, null, 'Fable')] };
  const codex = { id: 'codex', name: 'Codex', ageMs: 40_000, limits: [limit(WEEK, 62, 166)] };
  const gemini = { id: 'gemini', name: 'Gemini', ageMs: 540_000, limits: [limit(300, 84, 2.2), limit(WEEK, 4, 165)] };
  if (kind === 'off') return [];
  if (kind === 'two') return [claude, codex];
  if (kind === 'full') return [{ ...claude, limits: [limit(300, 100, 1.4), limit(WEEK, 41, 60)] }, { ...codex, limits: [limit(WEEK, 100, 166)] }, gemini];
  if (kind === 'stale') return [claude, codex, gemini].map(a => ({ ...a, ageMs: 2.4 * HOUR }));
  if (kind === 'unknown') return [claude, { ...codex, ageMs: null, limits: [] }, { ...gemini, limits: [limit(300, 0, null), limit(WEEK, 0, null)] }];
  return [claude, codex, gemini];
}
export function setup(): Setup {
  return {
    pairing: { step: 'idle', nearby: machines.map(h => ({ name: h.name, os: h.os, key: h.id })), hostId: null, hostName: null, hostOs: null, code: null, accepted: false, reason: null },
  };
}
export function initial(): DeckState {
  const hosts = structuredClone(machines), host = hosts[0]!, lib = library(host.id, 'blender'), r = route('controlling', host, 1);
  return {
    meta: { product: product.name, device: 'Galaxy Tab A11+', version: product.version, mode: 'demo', hasVibrator: true, insets: { top: 0, right: 0, bottom: 0, left: 0 },
      dark: typeof matchMedia !== 'function' || matchMedia('(prefers-color-scheme: dark)').matches },
    prefs: { theme: 'auto', skin: 'glass', railView: 'auto', keyLayout: 'auto', legends: false, lang: 'ko', textScale: 1, motion: 'system', haptics: true, clickSound: false, dimAfterMin: 0 },
    hosts, route: r, deck: layout({ host, library: lib, pinned: null, home: false, editing: false, revision: 1, page: 0, mode: 'object', peek: null, scene: '', layouts: {}, live: obs('', 'ko') }, 'followed'),
    monitor: { hosts: { win: metrics(false), mac: metrics(true) }, nodes: [{ id: 'nas', name: 'NAS', state: 'ok', storageUsed: 62, detail: literal('4.9 / 8 TB'), ageMs: 0 }] },
    jobs: [{ hostId: 'mac', app: 'Blender', id: '1', state: 'running', kind: 'render', done: 108, total: 240, unit: 'frame', elapsedMs: 194400, etaMs: 237600, ageMs: 0 }],
    agents: agents(null),
    audio: audioFor(hosts, r, { win: 64, mac: 28 }, { win: false, mac: true }, 1),
    library: lib, edit: { active: false, canUndo: false, canRedo: false, dirty: false, recording: null, actions: [], versions: [{ id: '0', at: Date.now(), summary: words.originalLayout!, current: true }] },
    setup: setup(), run: null, incoming: null, log: [], notice: null
  };
}
