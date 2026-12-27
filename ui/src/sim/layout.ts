import type { Deck, Edit, HostView, Legend, Library, Reason, Slot, Tone } from '../../../contract/deck-ui.ts';
import { legendOf, type Pack, type PackAction } from '../../../contract/pack.ts';
import blender from '../../../contract/packs/blender.json' with {type: 'json'};
import resolve from '../../../contract/packs/resolve.json' with {type: 'json'};
import common from '../../../contract/packs/common.json' with {type: 'json'};
import affinity from '../../../contract/packs/affinity.json' with {type: 'json'};
import spotify from '../../../contract/packs/spotify.json' with {type: 'json'};
import chrome from '../../../contract/packs/chrome.json' with {type: 'json'};
import finalcut from '../../../contract/packs/finalcut.json' with {type: 'json'};
import safari from '../../../contract/packs/safari.json' with {type: 'json'};
import vscode from '../../../contract/packs/vscode.json' with {type: 'json'};
import obs from '../../../contract/packs/obs.json' with {type: 'json'};
import files from '../../../contract/packs/files.json' with {type: 'json'};
import hwp from '../../../contract/packs/hwp.json' with {type: 'json'};
import outlook from '../../../contract/packs/outlook.json' with {type: 'json'};
import olk from '../../../contract/packs/olk.json' with {type: 'json'};
import outlookmac from '../../../contract/packs/outlookmac.json' with {type: 'json'};
import word from '../../../contract/packs/word.json' with {type: 'json'};
import excel from '../../../contract/packs/excel.json' with {type: 'json'};
import powerpoint from '../../../contract/packs/powerpoint.json' with {type: 'json'};
import krita from '../../../contract/packs/krita.json' with {type: 'json'};
import hancell from '../../../contract/packs/hancell.json' with {type: 'json'};
import terminal from '../../../contract/packs/terminal.json' with {type: 'json'};
import consolePack from '../../../contract/packs/console.json' with {type: 'json'};
import chromium from '../../../contract/packs/chromium.json' with {type: 'json'};
import table from '../../../contract/agents.json' with {type: 'json'};
import { distant, distantMode, place, remote, standing } from './live.ts';
import type { Live } from '../../../contract/protocol.ts';
import { tile } from './tiles.ts';
import { literal, words } from '../strings.ts';

export const packs = [blender, resolve, affinity, finalcut, chrome, spotify, safari, vscode, obs, files, hwp, word, excel, powerpoint, outlook, olk, outlookmac, krita, hancell, terminal, consolePack, chromium, common] as Pack[];
export const pack = (id: string) => packs.find(p => p.id === id) ?? packs.at(-1)!;
export function supports(p: Pack, os: HostView['os']) {
  return p.id === 'common' || p.match[os].length > 0 || (os === 'windows' && !!p.match.window?.length);
}
export function library(id: string, foreground: string): Library {
  return {
    hostId: id, foreground, apps: packs.filter(p => p.id !== 'common' && supports(p, id === 'mac' ? 'macos' : 'windows')).map(p => ({
      ref: p.id, name: p.name.en, icon: tile(p.id), running: ['blender', 'chrome', foreground].includes(p.id),
      state: p.support === 'template' ? 'available' : p.id === 'obs' ? 'excluded' : 'active', support: p.support,
      linkState: p.support === 'linked' ? ['blender', foreground].includes(p.id) ? 'on' : 'wait' : null, customKeys: p.id === 'obs' ? 3 : 0,
      modes: p.modes.length, savedAt: p.support === 'template' ? null : Date.now() - 60000,
    }))
  };
}
export function shortcut(a: PackAction, mac: boolean, linked: boolean): Legend {
  const os = mac ? 'macos' : 'windows';
  if (a.os && a.os !== os) return { kind: 'none' };
  if (a.host) return { kind: 'host' };
  if (remote(a)) return { kind: 'linked' };
  const text = mac ? a.mac : a.win, chord = text ? legendOf(text, os) : [];
  if (linked && a.link) return { kind: 'linked', keys: chord.length ? chord : undefined };
  return chord.length ? { kind: 'keys', keys: chord } : { kind: 'none' };
}
// 전용 배열이 없어도 공통 명령의 조합은 앞에 있는 프로그램의 방식을 따른다.
function override(id: string, layout: Pack, front: Pack) {
  const key = id.startsWith('common.') ? id.slice(7) : layout.id === 'common' ? id : '';
  return key ? front.common?.[key] : undefined;
}
function legendFor(a: PackAction, id: string, layout: Pack, front: Pack, host: HostView, linked: boolean): Legend {
  const replacement = override(id, layout, front);
  if (replacement === null) return { kind: 'none' };
  return shortcut(replacement ? { ...a, ...replacement } : a, host.os === 'macos', linked);
}
function unavailable(id: string, layout: Pack, front: Pack, host: HostView): Reason {
  return override(id, layout, front) === null
    ? { code: 'not_in_app', params: { app: front.name.en } }
    : { code: 'unsupported_os', params: { host: host.name } };
}
export type Layouts = Record<string, Slot[]>;
export interface Context {
  host: HostView;
  library: Library;
  mode: string;
  /** 연동 중에 앱의 상태 대신 펼친 모드. 앱의 상태가 바뀌면 비운다. */
  peek: string | null;
  page: number;
  scene: string;
  pinned: string | null;
  /** 앱의 배열 대신 기본 덱을 펼쳤다. */
  home: boolean;
  /** 사용량을 아는 에이전트. 없으면 그 자리에 팩이 정한 키가 온다. */
  agents?: readonly string[];
  /** 떨어져서 조종하는 앱의 지금 */
  live: Live;
  editing: boolean;
  revision: number;
  layouts: Layouts;
}
export const layoutId = (d: Deck) => [d.hostId, d.home ? 'common' : d.app?.ref, d.modeId, d.page].join('/');
export function layout(ctx: Context, cause: Deck['cause']): Deck {
  const { host, library, revision, scene } = ctx;
  const pinned = ctx.home ? null : ctx.pinned;
  const behind = library.apps.find(a => a.ref === (ctx.pinned || library.foreground));
  const app = ctx.home ? undefined : behind;
  const named = app?.state === 'active';
  const source = pack(app?.ref ?? 'common');
  const front = pack(library.foreground ?? 'common');
  const p = named && source.modes.length ? source : pack('common');
  // 기본 덱은 앞에 앱이 있는지에 따라 처음 보이는 모드가 다르다.
  const actual = p.modes.find(m => m.id === ctx.mode) ?? p.modes.find(m => m.link?.includes(app && app.state !== 'blocked' ? 'app' : 'none')) ?? p.modes[0]!;
  // 떨어져서 조종하는 앱은 앞에 없어도 된다. 그때는 그 모드만 보인다.
  const live = distant(p) ? ctx.live : null, behindLive = !!live && live.link !== 'none' && !!pinned && pinned !== library.foreground;
  const linked = live ? live.link === 'on' : p.support === 'linked' && scene !== 'manualTabs' && scene !== 'lost' && (!pinned || pinned === library.foreground);
  const spread = linked && !live ? p.modes.find(m => m.open && m.id === ctx.peek) : undefined;
  const first = live && (behindLive || !p.modes.some(m => m.id === ctx.mode)) ? p.modes.find(m => distantMode(p, m) === (live.link !== 'none')) : undefined;
  const mode = spread ?? first ?? actual;
  // 장면만 놓일 쪽은 들어갈 장면이 없으면 보이지 않는다.
  const sheets = mode.pages.map(s => ({ lead: s.lead, cells: s.cells.map(c => place(live, c)) })).filter(s => s.cells.some(c => c !== null));
  const page = Math.min(ctx.page, sheets.length - 1);
  const sheet = sheets[page]!;
  const d: Deck = {
    hostId: host.id, revision, cause, pending: scene === 'pending', pinned: !!pinned, blocked: app?.state === 'blocked',
    app: scene === 'observing' ? null : { ref: source.id, name: source.name, link: live?.link === 'lost' || scene === 'lost' ? 'lost' : linked ? 'linked' : 'keys', icon: app?.icon ?? null, palette: source.palette },
    away: pinned && pinned !== library.foreground && !behindLive ? { name: pack(library.foreground!).name.en, canReturn: true } : null,
    home: named ? null : { back: ctx.home ? behind?.name ?? null : null },
    unregistered: app?.state === 'available' ? { appRef: app.ref, name: app.name } : null,
    modes: p.modes.length > 1 && !behindLive ? p.modes.map(m => ({ id: m.id, label: m.label, open: !linked || !!live || !!m.open || !!spread && m === actual })) : [], modeId: mode.id, page, pages: sheets.length, slots: [],
  };
  const params = { host: host.name, app: source.name.en };
  const saved = ctx.layouts[layoutId(d)];
  /** 연동이 있어야 하는 짝은 이어져 있을 때만 보인다. engine의 Compose.slot과 같다. */
  const able = (hold: Slot['hold']) => hold?.kind === 'secondary' && !ctx.editing && scene !== 'lost' && legendFor(resolveAction(p, hold.action)!, hold.action, p, front, host, linked).kind === 'none' ? null : hold;
  const programs = launchers(library);
  if (!ctx.editing) programs.push({ id: 'deck.add', label: { ko: '프로그램 추가', en: 'Add Program' }, icon: 'add', picture: null, group: words.app!, gesture: 'tap', tone: 0, legend: { kind: 'none' }, state: 'ready', reason: null });
  d.slots = sheet.cells.map((entry, i): Slot => {
    const cell = i + 1;
    // 'agent:claude|folder'는 사용량을 알면 앞의 칸, 모르면 뒤의 동작이다.
    const [seat, spare] = entry?.startsWith('agent:') ? entry.split('|') as [string, string] : [null, entry];
    const agent = seat ? agentActions(ctx.agents).find(a => a.id === seat) : undefined;
    const name = agent ? null : spare;
    const appSeat = name?.startsWith('program:') ? name.slice(8).split('|') : null;
    const program = appSeat ? programs[Number(appSeat[0]) - 1] : undefined;
    const id = appSeat ? (program ? null : appSeat[1] ?? null) : name;
    const a = id ? resolveAction(p, id) : undefined;
    const key = saved?.[i];
    const result: Slot = key ? structuredClone(key) : {
      cell, token: '', meaning: '', actionId: a ? id : null, label: a?.label ?? literal(''), icon: a?.icon ?? 'key', tone: a ? tone(p, id!) : 0, picture: null,
      legend: a ? legendFor(a, id!, p, front, host, linked) : { kind: 'none' },
      emphasis: sheet.lead === cell, lit: null, view: null, gesture: a?.gesture ?? 'tap', hold: a ? able(preset(p, id!)) : null, double: null,
      state: a ? 'ready' : 'empty', reason: null,
    };
    const placed = program ?? agent;
    if (!key && placed) {
      const { id: actionId, group: _, ...look } = placed;
      Object.assign(result, { ...look, actionId });
    }
    const agentCell = !!result.actionId?.startsWith('agent:');
    if (key && result.actionId && !result.actionId.startsWith('open:')) {
      const savedAction = resolveAction(p, result.actionId);
      if (savedAction) result.legend = legendFor(savedAction, result.actionId, p, front, host, linked);
    }
    result.cell = cell;
    result.token = [host.id, revision, cell].join(':');
    if (key && result.actionId && !result.steps && (result.state === 'locked' || result.state === 'unsupported')) { result.state = 'ready'; result.reason = null; }
    result.meaning = [host.id, source.id, front.id, result.actionId, result.hold?.kind, result.hold?.kind === 'secondary' && result.hold.action, result.double?.action].join('/');
    const reason = (code: string): Reason => ({ code, params });
    if (result.actionId && result.actionId !== 'deck.add' && !result.steps && !agentCell && result.legend.kind === 'none') { result.state = 'unsupported'; result.reason = unavailable(result.actionId, p, front, host); }
    const lock = d.blocked ? 'app_blocked' : d.away ? 'away' : scene === 'lockedKeys' ? 'host_locked' : scene === 'typing' ? 'text_input' : scene === 'lost' && a?.modes ? 'link_lost' : '';
    // 앱을 열거나 컴퓨터가 직접 하는 동작은 앞에 무엇이 있든 할 수 있다. 연속 동작은 첫 단계가 그런 것일 때다.
    const begin = result.steps ? result.steps[0]!.id : result.actionId ?? '';
    const free = (begin.startsWith('open:') || !result.steps && resolveAction(p, begin)?.scope === 'host') && (lock === 'away' || lock === 'text_input' || lock === 'link_lost');
    if (lock && result.actionId && !agentCell && !free) { result.state = 'locked'; result.reason = reason(lock); }
    // 떨어져서 조종하는 동작은 이름과 기호, 누르는 방법까지 앱의 지금을 따른다.
    const far = result.actionId ? resolveAction(p, result.actionId) : undefined;
    if (far && remote(far) && result.actionId) {
      const { code, ...look } = standing(ctx.live, result.actionId, far);
      Object.assign(result, look, { legend: { kind: 'linked' }, meaning: result.meaning + look.lit });
      if (key?.own?.label) result.label = key.own.label;
      if (key?.own?.icon) Object.assign(result, { icon: key.own.icon, view: null });
      if (code && !ctx.editing) Object.assign(result, { state: code === 'link_off' ? 'unsupported' : 'locked', reason: { code, params: { host: host.name, app: 'OBS Studio' } } });
    }
    if (scene === 'states') {
      if (i === 0) Object.assign(result, { state: 'locked', reason: reason('wrong_area') });
      if (i === 1) Object.assign(result, { state: 'unsupported', reason: reason('unsupported_version') });
      if (i === 2) Object.assign(result, { state: 'approval', reason: reason('not_approved') });
      if (i === 3) Object.assign(result, { actionId: null, state: 'empty', label: literal(''), legend: { kind: 'none' } });
      if (i === 4) result.double = { action: 'common.undo', label: pack('common').actions.undo!.label };
      if (i === 5) result.hold = { kind: 'secondary', action: 'common.undo', label: pack('common').actions.undo!.label };
      if (i === 6) result.hold = { kind: 'repeat' };
    }
    if (!ctx.editing) delete result.own;
    return result;
  });
  return d;
}
/** 칸에 놓을 때부터 길게 누르기에 붙는 것. 반복이거나 짝 동작이다. */
export function preset(p: Pack, id: string): Slot['hold'] {
  const a = resolveAction(p, id);
  if (a?.repeat) return { kind: 'repeat' };
  const pair = a?.pair && resolveAction(p, a.pair);
  return pair ? { kind: 'secondary', action: a!.pair!, label: pair.label } : null;
}
/** 공통 동작은 앱의 배열에 섞이면 어디서나 은색이다. engine의 Compose.describe와 같다. */
function tone(p: Pack, id: string): Tone {
  const a = resolveAction(p, id);
  return id.startsWith('common.') || !a ? 0 : a.tone ?? p.groups[a.group]?.tone ?? 0;
}
function resolveAction(p: Pack, id: string) {
  const [app, action] = id.split(':')[0]!.split('.');
  return action ? pack(app!).actions[action] : p.actions[app!];
}
export function actions(d: Deck, host: HostView, library: Library, live: Live, agents?: readonly string[]): Edit['actions'] {
  const sourcePack = pack(d.app?.ref ?? 'common'), front = pack(library.foreground ?? 'common');
  const p = d.home || !sourcePack.modes.length ? pack('common') : sourcePack;
  const list = [p, ...(p.id === 'common' ? [] : [pack('common')])].flatMap(source => Object.entries(source.actions)
    // 앱에 같은 이름의 동작이 있으면 그것만 보인다.
    .filter(([id, a]) => (source === p || !Object.hasOwn(p.actions, id)) && !remote(a) && (!a.modes || a.modes.includes(d.modeId!)))
    .map(([id, a]): Edit['actions'][number] => {
      const name = source === p ? id : 'common.' + id;
      const legend = legendFor(a, name, p, front, host, d.app?.link === 'linked');
      const missing = legend.kind === 'none';
      return {
        id: name, label: a.label, icon: a.icon, tone: tone(p, name), picture: null,
        group: source.groups[a.group] ?? words.action!, gesture: a.gesture ?? 'tap', legend,
        state: missing ? 'unsupported' : 'ready', reason: missing ? unavailable(name, p, front, host) : null,
      };
    }));
  return [...distantActions(p, live), ...list, ...agentActions(agents), ...launchers(library)];
}
/** 떨어져서 조종하는 동작은 어느 덱에나 놓을 수 있다. 장면은 하나씩 따로 나온다. */
function distantActions(p: Pack, live: Live): Edit['actions'] {
  return packs.filter(source => distant(source) && (source === p || live.link !== 'none')).flatMap(source => Object.entries(source.actions).filter(([, a]) => remote(a)).flatMap(([name, a]) => {
    const id = (source === p ? '' : source.id + '.') + name;
    return (a.list ? live.list.map(c => ({ id: id + ':' + c.ref, label: literal(c.name) })) : [{ id, label: a.label }]).map((one): Edit['actions'][number] => ({
      ...one, icon: a.icon, tone: tone(p, id), picture: null, group: source === p ? source.groups[a.group]! : source.name, gesture: a.gesture ?? 'tap', legend: { kind: 'linked' }, state: 'ready', reason: null,
    }));
  }));
}
/** 에이전트의 사용량을 보이는 칸. 컴퓨터로 보내는 것이 없다. */
function agentActions(known: readonly string[] = table.agents.map(a => a.id)): Edit['actions'] {
  return table.agents.filter(a => known.includes(a.id)).map(a => ({
    id: 'agent:' + a.id, label: literal(a.name), icon: 'usage', picture: null, group: { ko: '에이전트', en: 'Agents' }, gesture: 'tap',
    tone: 0, legend: { kind: 'none' }, state: 'ready', reason: null
  }));
}
/** 쓰기로 했거나 배열이 준비된 앱을 여는 키. 기본 덱에는 이 차례로 놓인다. */
function launchers(library: Library): Edit['actions'] {
  return library.apps.filter(a => (a.state === 'active' || a.state === 'available' && pack(a.ref).modes.length > 0) && a.ref !== 'files').map(a => ({
    id: 'open:' + a.ref, label: literal(a.name), icon: 'app', picture: a.icon, group: words.app!, gesture: 'tap',
    tone: 0, legend: { kind: 'host' }, state: 'ready', reason: null
  }));
}
