import type { Deck, DeckState, Edit, Incoming, Legend, Reason, Result, Run, Slot, Step, Text } from '../../../contract/deck-ui.ts';
import { literal, reasonText } from '../strings.ts';
import { layoutId, pack, shortcut } from './layout.ts';
import { remote } from './live.ts';
import { tile } from './tiles.ts';

/** 연속 동작이 놓인 칸의 동작 이름 */
export const RUN = 'deck.steps';
const MOST = 10;
type Action = Edit['actions'][number];

const plain = { tone: 0, picture: null, gesture: 'tap', state: 'ready', reason: null, only: 'step' } as const;
const none: Legend = { kind: 'none' }, computer: Legend = { kind: 'host' };
const waits: Text = { ko: '기다리기', en: 'Wait' }, sound: Text = { ko: '소리', en: 'Sound' };

/** 켜고 끄는 동작은 단계에서 어느 쪽인지 정한다. 기다리기와 소리, 단계가 여는 앱의 동작도 여기서 나온다. engine의 stepActions와 같다. */
export function withSteps(list: Action[], s: DeckState): Action[] {
  const own = pack(s.deck.app?.ref ?? 'common'), mac = s.hosts.find(h => h.id === s.deck.hostId)?.os === 'macos';
  const sides: Action[] = [];
  const base = list.map((a): Action => {
    if (a.id.startsWith('agent:')) return { ...a, only: 'key' };
    const [source, name] = a.id.includes('.') ? a.id.split('.') as [string, string] : [own.id, a.id];
    const def = pack(source).actions[name];
    if (!def?.lit) return a;
    sides.push({ ...a, id: a.id + '=on', label: def.label, icon: def.icon, gesture: def.gesture ?? 'tap', only: 'step' },
      { ...a, id: a.id + '=off', label: def.lit.label, icon: def.lit.icon ?? def.icon, gesture: def.lit.gesture ?? def.gesture ?? 'tap', only: 'step' });
    return { ...a, only: 'key' };
  });
  const opened = new Set(s.deck.slots.flatMap(k => k.steps ?? []).filter(k => k.id.startsWith('open:')).map(k => k.id.slice(5)));
  const others = [...opened].map(pack).filter(p => p !== own && p.modes.length).flatMap(p => Object.entries(p.actions).filter(([, a]) => !remote(a) && !a.list).map(([name, a]): Action =>
    ({ ...plain, id: p.id + '.' + name, label: a.label, icon: a.icon, gesture: a.gesture ?? 'tap', legend: shortcut(a, mac, p.support === 'linked'), group: p.name }))).filter(a => a.legend.kind !== 'none');
  const wait = [500, 1000, 2000, 3000, 5000, 10_000, 20_000, 30_000, 60_000].map((ms): Action => ({
    ...plain, id: 'wait:' + ms, label: ms % 60_000 ? { ko: ms / 1000 + '초 기다리기', en: `Wait ${ms / 1000} s` } : { ko: ms / 60_000 + '분 기다리기', en: `Wait ${ms / 60_000} min` }, icon: 'timer', group: waits, legend: none,
  }));
  const set = (id: string, label: Text, icon: string): Action => ({ ...plain, id, label, icon, group: sound, legend: computer });
  const out = s.audio.output;
  return [...base, ...sides, ...others, ...wait,
    set('host.mic=on', { ko: '마이크 켜기', en: 'Mic On' }, 'mic'), set('host.mic=off', { ko: '마이크 끄기', en: 'Mic Off' }, 'mic-off'),
    set('host.mute=on', { ko: '소리 끄기', en: 'Mute' }, 'sound-off'), set('host.mute=off', { ko: '소리 켜기', en: 'Unmute' }, 'volume-up'),
    ...out.choices.map(c => set('host.output:' + c.name, out.switchable ? { ko: '소리 출력: ' + c.name, en: 'Sound to ' + c.name } : { ko: '소리 출력 확인: ' + c.name, en: 'Check Output: ' + c.name }, 'desktop-audio')),
    ...Array.from({ length: 11 }, (_, i) => set('host.volume:' + i * 10, { ko: '음량 ' + i * 10, en: 'Volume ' + i * 10 }, 'volume-up'))];
}

/** 고른 차례대로 단계를 만든다. 지금 고를 수 없는 것이라도 이미 있던 단계는 그대로 둔다. 모르는 단계가 있으면 null */
function steps(ids: string[], s: DeckState, old: Step[] = []): Step[] | null {
  const host = s.hosts.find(h => h.id === s.deck.hostId), known = withSteps(s.edit.actions.some(a => a.only) ? [] : s.edit.actions, s).concat(s.edit.actions);
  let here = s.deck.home ? null : s.deck.app?.ref ?? null;
  const made: Step[] = [];
  for (const id of ids) {
    const a = known.find(a => a.id === id && a.only !== 'key'), kept = old.find(k => k.id === id);
    if (!a && !kept) return null;
    // 앱의 동작은 그 앱이 앞에 있을 때만 된다. 여는 단계가 앞에 있어야 한다.
    const [source] = id.split('.'), wants = id.includes('.') && !['common', 'host', 'obs'].includes(source!) ? source! : null;
    const reason: Reason | null = wants && here !== wants ? { code: 'step_order', params: { app: pack(wants).name.en, host: host?.name ?? '' } } : null;
    const look = a ?? kept!;
    made.push({ id, label: id.startsWith('open:') && a ? { ko: a.label.ko + ' 열기', en: 'Open ' + a.label.en } : look.label, icon: look.icon, tone: look.tone, picture: look.picture, view: null, legend: look.legend, reason });
    if (id.startsWith('open:')) here = id.slice(5);
    if (id === 'common.folder') here = 'files';
  }
  return made;
}
/** 이름을 정하지 않은 연속 동작의 이름 */
export function title(list: Step[]): Text {
  const first = list[0]!, head = first.id.startsWith('open:') ? { ko: first.label.ko.replace(/ 열기$/, ''), en: first.label.en.replace(/^Open /, '') } : first.label;
  return list.length === 1 ? head : { ko: `${head.ko} 외 ${list.length - 1}개`, en: `${head.en} +${list.length - 1}` };
}
/** 칸을 연속 동작으로 바꾸거나 단계를 고친다. 이름과 기호는 남는다. 받아들일 수 없으면 그대로 둔다. */
export function setSteps(slot: Slot, ids: string[], s: DeckState): Slot {
  if (ids.length > MOST) return slot;
  const empty: Slot = { ...slot, actionId: null, label: literal(''), icon: 'key', tone: 0, picture: null, view: null, legend: none, emphasis: false, lit: null, gesture: 'tap', hold: null, double: null, state: 'empty', reason: null };
  delete empty.steps;
  const old = slot.actionId === RUN && ids.length ? slot : null;
  if (!old) delete empty.own;
  if (!ids.length) return empty;
  const list = steps(ids, s, old?.steps);
  if (!list) return slot;
  const reason = list.find(k => k.reason)?.reason ?? null;
  return {
    ...empty, actionId: RUN, label: old?.own?.label ?? title(list), icon: old?.icon ?? 'sequence', tone: 1, steps: list, state: reason ? 'unsupported' : 'ready', reason,
    gesture: ids.some(id => s.edit.actions.find(a => a.id === id)?.gesture === 'hold' || slot.steps?.some(k => k.id === id) && slot.gesture === 'hold') ? 'hold' : 'tap',
  };
}

/** 무엇이 몇 단계에서 왜 멈췄는지 알리는 말. 사용자가 멈췄으면 말하지 않는다. */
export function halted(r: Run, product: string): Text | null {
  if (r.state !== 'stopped' || !r.reason || r.reason.code === 'run_stopped') return null;
  return { ko: `‘${r.label.ko}’ ${r.step + 1}단계에서 멈췄습니다\n${reasonText(r.reason, 'ko', product)}`, en: `“${r.label.en}” stopped at step ${r.step + 1}\n${reasonText(r.reason, 'en', product)}` };
}

const BOUNCE = 600, LINGER = 1600;
interface Desk {
  state(): DeckState;
  /** 단계 하나를 한다. 앱을 여는 단계면 그 앱이 앞에 온다. */
  act(step: Step, label: Text): void;
  changed(): void;
  /** 저절로 멈췄다. 무엇이 왜 멈췄는지는 알림으로도 남는다. */
  halted(run: Run): void;
  result(ref: number, result: Result, reason: Reason | null): void;
}
/** 하고 있는 연속 동작. 컴퓨터로 가는 것은 없고 걸리는 시간만 흉내 낸다. */
export class Sequence {
  run: Run | null = null;
  private timer = 0;
  private seq = 0;
  private at = 0;
  private ref = 0;
  private cell = 0;
  private key = '';
  private readonly desk: Desk;
  constructor(desk: Desk) { this.desk = desk; }
  get live() { return this.run?.state === 'running'; }

  press(slot: Slot, ref: number) {
    if (this.live) {
      const same = this.key === layoutId(this.desk.state().deck) && this.cell === slot.cell;
      if (same && performance.now() - this.at >= BOUNCE) this.stop('run_stopped');
      this.desk.result(ref, 'cancelled', same ? null : { code: 'run_busy' });
      return;
    }
    this.begin(slot); this.ref = ref; this.step();
  }
  private begin(slot: Slot) {
    const { deck } = this.desk.state();
    clearTimeout(this.timer);
    this.key = layoutId(deck); this.cell = slot.cell; this.at = performance.now();
    this.run = { id: 'r' + ++this.seq, hostId: deck.hostId!, label: slot.label, icon: slot.icon, tone: slot.tone, picture: slot.picture, cell: slot.cell, steps: slot.steps!, step: 0, state: 'running', reason: null, leftMs: null };
  }
  private step() {
    const r = this.run!, step = r.steps[r.step];
    if (!step) return this.finish('done', null);
    const ms = step.id.startsWith('wait:') ? Number(step.id.slice(5)) : 0;
    r.leftMs = ms || null;
    this.desk.changed();
    this.timer = window.setTimeout(() => {
      if (this.run !== r || !this.live) return;
      if (!ms) this.desk.act(step, { ko: `${r.label.ko} · ${step.label.ko}`, en: `${r.label.en} · ${step.label.en}` });
      this.timer = window.setTimeout(() => { if (this.run === r && this.live) { r.step++; this.step(); } }, ms ? 0 : 320);
    }, ms || (step.id.startsWith('open:') ? 520 : 180));
  }
  stop(code: string) { if (this.live) this.finish('stopped', { code }); }
  private finish(state: 'done' | 'stopped', reason: Reason | null) {
    const r = this.run!;
    clearTimeout(this.timer);
    Object.assign(r, { state, reason, leftMs: null });
    this.desk.result(this.ref, state === 'done' ? 'sent' : 'cancelled', reason);
    this.desk.halted(r);
    this.desk.changed();
    this.timer = window.setTimeout(() => { if (this.run === r) { this.run = null; this.desk.changed(); } }, LINGER);
  }
  clear() { clearTimeout(this.timer); this.run = null; }
  /** 사진을 찍을 장면. 시간이 흘러도 그대로다. */
  freeze(slot: Slot, look: Partial<Run>) { this.begin(slot); Object.assign(this.run!, look); }
  /** 하는 중에는 누른 키가 멈추는 키가 된다. */
  place(deck: Deck, editing: boolean) {
    const r = this.run;
    if (!r) return;
    const here = !editing && this.key === layoutId(deck);
    r.cell = here ? this.cell : null;
    const slot = here && r.state === 'running' ? deck.slots[this.cell - 1] : undefined;
    if (slot) Object.assign(slot, { state: 'ready', reason: null, gesture: 'tap', token: slot.token + r.id, meaning: slot.meaning + r.id });
  }
}

/** 체험판이 보여 주는 연속 동작. 첫째는 계획서에 적은 그대로다. */
export const samples: { label?: Text; steps: string[] }[] = [
  { label: { ko: '편집 시작', en: 'Start Editing' }, steps: ['open:resolve', 'common.folder', 'host.output:USB DAC', 'common.last'] },
  { steps: ['save', 'wait:3000', 'render'] },
];

/** 가져오려고 고른 파일. 이름과 값은 모두 지어낸 것이다. */
export function incoming(kind: string, s: DeckState): Incoming {
  const [win, mac] = s.hosts, layouts: Incoming['layouts'] = [];
  const left: Incoming['left'] = [{ name: literal('Affinity'), os: 'windows', reason: { code: 'import_app' } }];
  const add = (id: string, hostId: string | undefined, names: string[], more: Partial<Incoming['layouts'][number]> = {}) => {
    const p = pack(id);
    if (hostId) layouts.push({
      id: hostId + '|' + id, hostId, name: p.name, icon: id === 'common' ? null : tile(id), palette: p.palette, changed: names.length, replaces: false, adds: false, shortcuts: [],
      keys: names.map(name => { const a = p.actions[name]!; return { label: a.label, icon: a.icon, tone: a.tone ?? p.groups[a.group]?.tone ?? 0, picture: null }; }), ...more,
    });
  };
  if (kind === 'import-none') return { layouts, same: 0, left: [...left, { name: pack('finalcut').name, os: 'macos', reason: { code: 'target_unreachable', params: { host: mac?.name ?? 'MacBook' } } }], prefs: {} };
  if (kind === 'import-same') return { layouts, same: 3, left: [], prefs: {} };
  add('blender', win?.id, ['move', 'rotate', 'scale', 'frame', 'undo'], { replaces: true, changed: 6 });
  add('chrome', win?.id, Object.keys(pack('chrome').actions).slice(0, 3), { shortcuts: [{ label: '번역', legend: { kind: 'keys', keys: ['Alt', 'T'] } }, { label: '읽기 목록', legend: { kind: 'keys', keys: ['Ctrl', 'Shift', 'Y'] } }] });
  add('finalcut', mac?.id, Object.keys(pack('finalcut').actions).slice(0, 12), { adds: true, changed: 17 });
  return { layouts, same: 1, left, prefs: { theme: 'dark', textScale: 1.15, haptics: false } };
}
