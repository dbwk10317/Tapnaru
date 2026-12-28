import { isSkin, languageOf, textOf } from '../presentation.ts';
import type { DeckBridge, DeckIntent, DeckState, HostView, Library, Phase, Prefs, Result, Text } from '../../../contract/deck-ui.ts';
import { words } from '../strings.ts';
import { div } from '../dom.ts';
import { qrCode } from '../overlay.ts';
import { qr } from './qr.ts';
import { canOpenOutput, canPin } from '../session.ts';
import { Editor } from './editor.ts';
import { otherDeviceDelay } from './confirmation.ts';
import { agents } from './usage.ts';
import { audioFor, initial, machines, processor, route, sample, setup, setupScene } from './fixtures.ts';
import { jobs, obs, press } from './live.ts';
import { tile } from './tiles.ts';
import { layout, layoutId, library, pack } from './layout.ts';
import { halted, incoming, samples, Sequence, setSteps } from './steps.ts';

export class Simulator implements DeckBridge {
  onmessage: DeckBridge['onmessage'] = null;
  private s = initial();
  private revision = 1;
  private scene = 'controlling';
  private host = this.s.hosts[0]!;
  private libs: Record<string, Library> = { win: this.s.library, mac: library('mac', 'finalcut') };
  private levels: Record<string, number> = { win: 64, mac: 28 };
  private playing = true;
  private song = 0;
  private elapsedSec = 76;
  private readonly songs = ['Morning Train', 'Late Summer', 'Rain on Glass'];
  private readonly channels = [
    { ref: 'c1', name: 'Google Chrome', volume: 32, muted: false },
    { ref: 'c2', name: 'Spotify', volume: 68, muted: false },
    { ref: 'c3', name: 'Discord', volume: 50, muted: true },
  ];
  private muted: Record<string, boolean> = { win: false, mac: false };
  private live: Record<string, boolean> = { win: false, mac: true };
  private outputs: Record<string, string> = { win: 'usb', mac: 'usb' };
  private mode = 'object';
  private page = 0;
  private pin: string | null = null;
  /** 기본 덱을 펼쳐 두었으면 접었을 때 돌아갈 자리 */
  private home: { mode: string; page: number } | null = null;
  private peek: string | null = null;
  private editor = new Editor();
  private obs = obs('', 'ko');
  private restore: (() => void) | null = null;
  private sequence = new Sequence({
    state: () => this.s,
    act: (step, label) => {
      this.log(label, 'sent');
      const lib = this.lib(), before = lib.foreground ?? 'common';
      const ref = step.id.startsWith('open:') ? step.id.slice(5) : step.id === 'common.folder' ? 'files' : step.id === 'common.last' ? this.back : null;
      if (ref) { this.back = before; this.foreground(ref); }
    },
    changed: () => { this.s.run = this.sequence.run; this.change(); this.emit('run'); },
    halted: run => { const text = halted(run, this.s.meta.product); if (text) this.message(text); },
    result: (ref, result, reason) => this.onmessage?.({ m: 'result', ref, result, reason }),
  });
  /** 직전에 앞에 있던 앱 */
  private back = 'common';
  private seq = 0;
  private timeout = 0;
  private tick = 0;
  private interval = 0;
  private readonly scheme = matchMedia('(prefers-color-scheme: dark)');
  private changeAppearance = () => {
    this.s.meta.dark = this.scheme.matches;
    this.emit('meta');
  };
  dispose() {
    this.scheme.removeEventListener('change', this.changeAppearance);
    clearInterval(this.interval); clearTimeout(this.timeout); this.sequence.clear();
    if (this.s.edit.active) this.editor.change(this.s, { t: 'edit.discard' }, () => { });
    this.onmessage = null;
  }
  private readonly params = new URLSearchParams(location.search);
  private readonly preview?: { app: string; prefs: Prefs };
  constructor(preview?: { app: string; prefs: Prefs }) {
    this.preview = preview;
    if (preview) this.params.set('single', '1');
  }
  tryApp(app: string) {
    this.params.delete('host');
    this.scenario(app);
  }
  camera() {
    const scene = div('sample-camera');
    scene.setAttribute('aria-hidden', 'true');
    const light = this.params.get('camera');
    if (light === 'dark' || light === 'light') scene.dataset.light = light;
    else scene.append(div('sample-monitor', qrCode(qr)));
    return scene;
  }
  private readonly lib = () => this.libs[this.host.id]!;
  private emit(...sections: (keyof DeckState)[]) {
    if (!sections.length || sections.includes('library')) {
      const { apps, foreground } = this.lib(), hostId = this.s.route.target;
      this.s.library.dock = !hostId ? null : {
        hostId, foreground, apps: apps.filter(a => a.state === 'active' && (a.running || a.ref === foreground))
          .map(({ ref, name, icon }) => ({ ref, name, icon }))
      };
    }
    const patch = sections.length ? Object.fromEntries(sections.map(k => [k, this.s[k]])) : this.s;
    this.onmessage?.({ m: 'state', patch: structuredClone(patch) });
  }
  private message(text: Text, restore: (() => void) | null = null) {
    this.restore = restore;
    this.s.notice = { id: String(++this.seq), text, action: restore ? { id: 'undo', label: words.undo! } : null, tone: 'info', ttlMs: 6000 };
    this.emit('notice');
  }
  private sound(offline = false) {
    const s = this.s;
    const a = s.audio = audioFor(s.hosts, s.route, this.levels, this.live, ++this.seq, offline);
    if (!a.hostId) return;
    const id = a.hostId, out = a.output;
    if (offline) {
      out.choices = this.scene === 'blank' ? [] : out.choices.filter(c => c.ref !== 'usb');
      return;
    }
    if (id === 'win' && ['chrome', 'spotify'].includes(this.lib().foreground ?? '')) {
      a.mixer = this.channels;
      if (this.lib().foreground === 'spotify') {
        a.spotify = { gen: 1, title: this.songs[this.song]!, artist: 'Tapnaru Radio', elapsedSec: this.elapsedSec, durationSec: 237, playing: this.playing, previous: true, toggle: true, next: true };
      }
    }
    out.muted = this.muted[id]!;
    for (const c of out.choices) {
      c.current = c.ref === this.outputs[id];
      if (c.current) { out.name = c.name; out.kind = c.kind; out.shared = c.ref === 'usb'; }
    }
  }
  private rebuild(asked = false) {
    const s = this.s;
    s.deck = layout({
      host: this.host, library: this.lib(), mode: this.mode, peek: this.peek, page: this.page, scene: this.scene,
      pinned: this.pin, home: !!this.home, editing: s.edit.active, revision: ++this.revision, layouts: this.editor.layouts,
      agents: s.agents.map(a => a.id), live: this.obs
    }, asked ? 'asked' : 'followed');
    this.sequence.place(s.deck, s.edit.active);
    if (s.edit.active) this.editor.sync(s, this.obs);
  }
  private change(asked = false) {
    this.rebuild(asked);
    this.emit('deck', ...(this.s.edit.active ? ['edit'] as const : []));
  }
  private setHost(h: HostView, phase: Phase = 'controlling') {
    this.host = h; this.mode = ''; this.peek = null; this.page = 0; this.pin = null; this.home = null;
    if (this.s.edit.active) this.editor.change(this.s, { t: 'edit.discard' }, () => { });
    this.s.route = route(phase, h, ++this.revision);
    this.s.library = this.lib(); this.s.edit.active = false;
    this.sound(); this.rebuild();
  }
  scenario(id: string) {
    clearTimeout(this.timeout); this.sequence.clear();
    if (this.s.edit.active) this.editor.change(this.s, { t: 'edit.discard' }, () => { });
    if (id === 'switch') { this.switch(); return; }
    const prefs = this.s.prefs;
    const s = this.s = initial();
    s.agents = agents(this.params.get('agents'));
    s.prefs = prefs;
    if (this.params.get('product') === 'Tapnaru Studio') s.meta.product = 'Tapnaru Studio';
    if (id === 'volume-explore') s.meta.explore = true;
    this.scene = id;
    if (this.scene !== 'blocked') for (const lib of Object.values(this.libs)) {
      const app = lib.apps.find(a => a.ref === 'chrome'); if (app?.state === 'blocked') app.state = 'active';
    }
    this.libs.win!.foreground = 'blender'; this.libs.mac!.foreground = 'finalcut';
    const phase = ({ lock: 'waiting' } as Record<string, Phase>)[id] ??
      (['observing', 'waiting', 'delayed', 'switching', 'unpaired'].includes(id) ? id as Phase : 'controlling');
    this.setHost(s.hosts[id === 'finalcut' || id === 'lock' || this.params.get('host') === 'mac' ? 1 : 0]!, phase);
    if (id === 'switching') s.route = route(phase, s.hosts[1]!, s.route.epoch);
    if (id === 'disconnected') { s.hosts[1]!.link = 'down'; s.monitor.hosts.mac!.ageMs = 15000; }
    if (id === 'away') { this.lib().foreground = 'chrome'; this.pin = 'blender'; }
    if (id === 'apps') this.lib().foreground = 'common';
    if (id === 'home' || id === 'agents') this.home = { mode: 'object', page: 0 };
    if (this.lib().apps.some(a => a.ref === id)) this.lib().foreground = id;
    if (id === 'unregistered') { const l = this.lib(); l.foreground = 'obs'; l.apps.find(a => a.ref === 'obs')!.state = 'available'; }
    if (id === 'blocked') { this.lib().foreground = 'chrome'; this.lib().apps.find(a => a.ref === 'chrome')!.state = 'blocked'; }
    if (id === 'mesh' || id === 'sculpt') this.mode = id;
    if (id === 'resolve' || id === 'long') { this.lib().foreground = 'resolve'; this.mode = 'color'; }
    if (id === 'long') this.page = 1;
    if (id === 'chrome' || id === 'spotify') { this.lib().foreground = id; s.jobs = []; }
    this.obs = obs(id, s.prefs.lang);
    if (id === 'obs' || id.startsWith('obs-')) {
      const lib = this.lib();
      lib.foreground = id === 'obs-behind' ? 'chrome' : 'obs'; lib.apps.find(a => a.ref === 'obs')!.state = 'active';
      if (id === 'obs-behind') this.pin = 'obs';
      this.mode = ''; s.jobs = jobs(this.obs, this.host.id, []);
      if (id === 'obs-retry') for (const j of s.jobs) if (j.kind === 'stream') j.state = 'reconnecting';
    }
    if (id === 'stale') { s.monitor.hosts.win!.ageMs = 8500; s.monitor.hosts.win!.history.gpu.fill(null, 19, 31); }
    if (id === 'blank') {
      s.jobs = []; s.monitor.nodes = [];
      for (const m of Object.values(s.monitor.hosts)) {
        m.history.cpu.fill(null); m.history.gpu.fill(null);
        m.ageMs = m.temp = m.cpu = m.gpu = m.vramTotal = m.vramUsed = m.ramTotal = m.ramUsed = m.diskUsed = null;
      }
    }
    if (id === 'sequence' || id.startsWith('sequence-')) this.sequences(id);
    if (id.startsWith('import')) s.incoming = incoming(id, s);
    if (['edit', 'key-options', 'versions'].includes(id)) this.editor.change(s, { t: 'edit.begin' }, () => { });
    if (id === 'both') this.live.win = true;
    setupScene(s, id, this.revision);
    if (this.params.has('single') && (s.route.target ?? s.route.expected) === 'win' && s.setup.pairing.step === 'idle') {
      s.hosts = s.hosts.filter(h => h.id === 'win');
      s.jobs = s.jobs.filter(j => j.hostId === 'win');
    }
    this.sound(id === 'late' || id === 'blank');
    if (id === 'blank') for (const mic of s.audio.mics) { mic.live = null; mic.controllable = false; }
    this.rebuild();
    if (id === 'history') {
      const results: Result[] = ['done', 'sent', 'unknown', 'cancelled', 'failed', 'pending'];
      s.log = results.map((result, index) => ({
        id: String(index), at: Date.now() - 7000 * index,
        hostId: index % 2 ? 'mac' : 'win', app: 'Blender', label: s.deck.slots[index]!.label, result,
        reason: result === 'failed' ? { code: 'app_refused', params: { app: 'Blender' } } : result === 'unknown' ? { code: 'no_answer' } :
          result === 'cancelled' ? { code: 'focus_changed' } : null
      }));
    }
    this.emit();
    if (id === 'late') this.timeout = window.setTimeout(() => { this.sound(); this.emit('audio'); }, 4500);
  }
  /** 연속 동작 두 개를 놓은 배열. 뒤에 붙은 이름에 따라 하는 중이거나 끝난 순간, 고치는 순간을 만든다. */
  private sequences(id: string) {
    const s = this.s, kind = id.slice(9);
    this.rebuild();
    s.edit.active = true; this.editor.sync(s, this.obs); s.edit.active = false;
    const slots = this.editor.layouts[layoutId(s.deck)] = structuredClone(s.deck.slots);
    samples.forEach((v, i) => {
      const slot = slots[10 + i] = setSteps(slots[10 + i]!, v.steps, s);
      if (v.label) Object.assign(slot, { label: v.label, own: { label: v.label } });
    });
    if (kind === 'long') slots[10] = { ...setSteps(slots[10]!, ['open:resolve', 'common.folder', 'wait:2000', 'common.last', 'obs.scene:s2', 'obs.record=on', 'host.mic=on', 'host.volume:40', 'wait:60000', 'obs.record=off'], s) };
    if (kind === 'locked') { const k = slots[10]!; k.steps![0]!.reason = k.reason = { code: 'app_absent', params: { host: this.host.name, app: 'DaVinci Resolve' } }; k.state = 'unsupported'; }
    if (kind === 'edit' || kind === 'new') { this.editor.change(s, { t: 'edit.begin' }, () => { }); if (kind === 'new') slots[9] = setSteps(slots[9]!, [], s); }
    const [first, second] = [slots[10]!, slots[11]!];
    if (kind === 'run') this.sequence.freeze(second, { step: 1, leftMs: 2400 });
    if (kind === 'done') this.sequence.freeze(second, { step: 3, state: 'done' });
    if (kind === 'stopped') this.sequence.freeze(second, { step: 2, state: 'stopped', reason: { code: 'run_window' } });
    if (kind === 'elsewhere' || kind === 'elsewhere-stopped' || kind === 'elsewhere-done') {
      this.sequence.freeze(first, kind === 'elsewhere' ? { step: 1 } : kind === 'elsewhere-done' ? { step: 4, state: 'done' } : { step: 1, state: 'stopped', reason: { code: 'run_late', params: { app: 'DaVinci Resolve', host: this.host.name } } });
      this.lib().foreground = 'resolve'; this.mode = 'edit';
    }
    s.run = this.sequence.run;
    const text = s.run && halted(s.run, s.meta.product);
    if (text) s.notice = { id: String(++this.seq), text, action: null, tone: 'info', ttlMs: 0 };
  }
  foreground(ref: string) {
    const lib = this.lib();
    if (ref !== 'common' && !lib.apps.some(a => a.ref === ref)) {
      const source = pack(ref);
      lib.apps.push({
        ref, name: source.name.en, icon: tile(ref), running: true, state: 'active', support: source.support,
        linkState: source.support === 'linked' ? 'on' : null, customKeys: 0, modes: source.modes.length, savedAt: null
      });
    }
    const opened = lib.apps.find(a => a.ref === ref); if (opened) opened.running = true;
    lib.foreground = ref; this.mode = ''; this.peek = null; this.page = 0; this.home = null;
    this.s.library = this.lib();
    this.sound(); this.rebuild(); this.emit('deck', 'library', 'edit', 'prefs', 'audio');
  }
  follow(id: string) {
    this.mode = id; this.peek = null; this.page = 0; this.change();
  }
  switch() {
    const other = this.s.hosts.find(h => h.id !== this.s.route.target && h.link === 'up' && h.control);
    if (other) this.pick(other.id);
  }
  private pick(hostId: string) {
    const host = this.s.hosts.find(h => h.id === hostId);
    if (!host || !host.control || host.link !== 'up' || this.s.edit.active || host.id === this.s.route.target) return;
    clearTimeout(this.timeout);
    this.sequence.stop('route_lost');
    this.scene = 'controlling';
    this.setHost(host);
    this.emit();
  }
  private update() {
    const s = this.s;
    this.tick++;
    const track = s.audio.spotify;
    if (track?.playing && track.durationSec) {
      if (++this.elapsedSec >= track.durationSec) {
        this.elapsedSec = 0;
        this.song = (this.song + 1) % this.songs.length;
        track.title = this.songs[this.song]!;
      }
      track.elapsedSec = this.elapsedSec;
    }
    if (s.route.phase === 'unpaired' || s.setup.pairing.step === 'scanning') return;
    for (const [id, m] of Object.entries(s.monitor.hosts)) {
      if (m.ageMs === null || m.ageMs >= 3000) continue;
      m.cpu = processor(this.tick + 27);
      m.gpu = id === 'mac' ? null : sample(this.tick + 27);
      for (const sensor of ['cpu', 'gpu'] as const) {
        m.history[sensor].shift(); m.history[sensor].push(m[sensor]);
      }
    }
    for (const j of s.jobs) if (j.state === 'running' || j.state === 'reconnecting') {
      j.elapsedMs = (j.elapsedMs ?? 0) + 1000;
      if (j.total === null) continue;
      if (this.tick % 2 === 0) j.done!++;
      j.etaMs = (j.total! - j.done!) * 2000;
      if (j.done === j.total) j.state = 'done';
    }
    if (this.scene === 'stale') s.monitor.hosts.win!.ageMs! += 1000;
    this.emit('monitor', 'jobs', 'audio');
  }
  private log(label: Text, result: Result) {
    const s = this.s;
    s.log.unshift({ id: String(++this.seq), at: Date.now(), hostId: this.host.id, app: textOf(s.deck.app?.name, s.prefs.lang) || null, label, result, reason: null });
    s.log.length = Math.min(50, s.log.length); this.emit('log');
  }
  post(i: DeckIntent) {
    const s = this.s, r = s.route, a = s.audio, out = a.output, pair = s.setup.pairing;
    switch (i.t) {
      case 'ready': {
        this.scheme.addEventListener('change', this.changeAppearance);
        const p = this.params;
        const scale = Number(p.get('scale'));
        if ([1, 1.15, 1.3, 1.5].includes(scale)) s.prefs.textScale = scale as Prefs['textScale'];
        s.prefs.lang = languageOf(p.get('lang'), 'ko');
        const skin = p.get('skin');
        if (isSkin(skin)) s.prefs.skin = skin;
        s.prefs.dock = p.get('dock') !== '0';
        s.prefs.keyLayout = p.get('layout') === 'grid' ? 'grid' : 'auto';
        const theme = p.get('theme');
        if (theme === 'light' || theme === 'dark' || theme === 'auto') s.prefs.theme = theme;
        s.prefs.legends = p.get('legends') === '1';
        if (this.preview) {
          this.s.prefs = { ...this.preview.prefs };
          this.tryApp(this.preview.app);
        } else this.scenario(p.get('scene') ?? 'controlling');
        clearInterval(this.interval);
        this.interval = window.setInterval(() => this.update(), 1000);
        return;
      }
      case 'feel': case 'drawn': return;
      case 'press': {
        const slot = s.deck.slots[i.cell - 1];
        if (!slot || slot.token !== i.token || slot.state !== 'ready' || s.edit.active || !r.target || slot.actionId === 'deck.add' || slot.actionId?.startsWith('agent:')) return;
        if (slot.steps) { this.sequence.press(slot, i.ref); return; }
        const result = slot.legend.kind === 'linked' ? 'done' : 'sent';
        this.log((i.gesture === 'double' ? slot.double?.label : i.gesture === 'hold' && slot.hold?.kind === 'secondary' ? slot.hold.label : null) ?? slot.label, result);
        this.onmessage?.({ m: 'result', ref: i.ref, result, reason: null });
        if (slot.actionId?.startsWith('open:')) {
          // 앱이 앞으로 나오면 배열이 그 앱을 따라간다. 처음 여는 앱은 이때 등록된다.
          const ref = slot.actionId.slice(5), app = this.lib().apps.find(a => a.ref === ref);
          clearTimeout(this.timeout);
          this.timeout = window.setTimeout(() => { if (app?.state === 'available') app.state = 'active'; this.foreground(ref); }, 420);
        }
        if (slot.legend.kind === 'linked' && s.deck.app?.ref === 'obs') {
          press(this.obs, slot.actionId!); s.jobs = jobs(this.obs, this.host.id, [...s.jobs, ...jobs(this.obs, '', [])]); this.change(); this.emit('jobs');
        }
        if (slot.icon === 'render') {
          s.jobs.unshift({ id: String(++this.seq), hostId: this.host.id, app: 'Blender', kind: 'render', done: 0, total: 240, unit: 'frame', elapsedMs: 0, ageMs: 0, etaMs: null, state: 'running' });
          this.emit('jobs');
        }
        return;
      }
      case 'run.stop': this.sequence.stop('run_stopped'); return;
      case 'capture': if (r.target) this.log(words.capture!, 'sent'); return;
      case 'page': if (!r.target && !s.edit.active) return; this.page = i.page; this.change(true); return;
      case 'mode':
        if (!s.deck.modes.some(m => m.id === i.id && m.open) || (!r.target && !s.edit.active)) return;
        // 펼친 탭을 다시 누르거나 앱의 지금 상태를 누르면 접힌다. 펼칠 수 없는 모드는 layout이 걸러 낸다.
        if (s.deck.app?.link === 'linked') this.peek = i.id === s.deck.modeId ? null : i.id; else this.mode = i.id;
        this.page = 0; this.change(true); return;
      case 'home':
        if (!r.target || s.edit.active || (s.deck.home && s.deck.home.back === null)) return;
        if (i.on) { this.home ??= { mode: this.mode, page: this.page }; this.mode = ''; this.page = 0; }
        else if (this.home) { this.mode = this.home.mode; this.page = this.home.page; this.home = null; }
        this.change(true); return;
      case 'pin':
        if (!canPin(s)) return;
        this.pin = i.on ? s.deck.app!.ref : null; this.change(true); return;
      case 'pin.return': if (this.pin) this.foreground(this.pin); return;
      case 'route.pick': this.pick(i.hostId); return;
      case 'route.refresh':
        this.setHost(this.host); this.emit(); return;
      case 'mic': {
        const mic = a.mics.find(m => m.token === i.token && m.controllable && m.hostId === r.target);
        if (mic) { this.live[mic.hostId] = mic.live = i.live; this.emit('audio'); } return;
      }
      case 'output':
        if (!r.target || a.token !== i.token || !canOpenOutput(s) || !out.switchable ||
          !out.choices.some(c => c.ref === i.ref && !c.current)) return;
        this.outputs[r.target] = i.ref; this.sound(); this.emit('audio'); return;
      case 'channel.volume': case 'channel.mute': {
        const channel = a.mixer?.find(c => c.ref === i.ref);
        if (!r.target || a.token !== i.token || !channel) return;
        if (i.t === 'channel.volume') channel.volume = i.value;
        else channel.muted = i.on;
        this.emit('audio'); return;
      }
      case 'spotify': {
        if (!r.target || a.token !== i.token || !a.spotify || a.spotify.gen !== i.gen) return;
        if (i.command === 'play') this.playing = i.on ?? !this.playing;
        else this.song = (this.song + (i.command === 'next' ? 1 : -1) + this.songs.length) % this.songs.length;
        if (i.command !== 'play') a.spotify.elapsedSec = this.elapsedSec = 0;
        a.spotify.playing = this.playing;
        a.spotify.title = this.songs[this.song]!;
        this.emit('audio'); return;
      }
      case 'volume': case 'mute':
        if (!r.target || a.token !== i.token || out.state !== 'ready') return;
        if (i.t === 'volume') this.levels[r.target] = out.volume = i.value;
        if (i.t === 'mute') this.muted[r.target] = out.muted = i.on;
        this.emit('audio'); return;
      case 'output.settings': case 'export': this.message(words.demoOnly!); return;
      case 'import': s.incoming = incoming('import', s); this.emit('incoming'); return;
      case 'import.apply': s.incoming = null; this.emit('incoming'); this.message(words.demoOnly!); return;
      case 'import.cancel': s.incoming = null; this.emit('incoming'); return;
      case 'library.host': s.library = this.libs[i.hostId]!; this.emit('library'); return;
      case 'app.focus':
        if (s.prefs.dock && !s.edit.active && r.target === i.hostId && r.epoch === i.epoch &&
            s.library.dock?.apps.some(a => a.ref === i.ref)) {
          this.pin = null; this.foreground(i.ref);
        }
        return;
      case 'app.open':
        if (r.target === i.hostId && this.lib().apps.some(x => x.ref === i.ref && x.state === 'active')) this.foreground(i.ref);
        return;
      case 'app.exclude': case 'app.add': case 'app.restore': case 'app.block': case 'app.purge': {
        const app = this.libs[i.hostId]?.apps.find(v => v.ref === i.ref); if (!app) return;
        const prior = app.state;
        app.state = i.t === 'app.block' ? 'blocked' : i.t === 'app.exclude' ? 'excluded' : i.t === 'app.purge' ? 'available' : 'active';
        if (i.t === 'app.purge') {
          app.customKeys = 0;
          for (const key of Object.keys(this.editor.layouts)) if (key.startsWith(i.hostId + '/' + i.ref + '/')) delete this.editor.layouts[key];
        }
        if (this.pin === i.ref) this.pin = null;
        this.change(true); this.emit('library');
        if (i.t === 'app.exclude') this.message(words.archived!, () => { app.state = prior; this.change(true); this.emit('library'); });
        return;
      }
      case 'notice.action': case 'notice.close':
        if (i.id === s.notice?.id || i.id === s.notice?.action?.id) { s.notice = null; if (i.t === 'notice.action') this.restore?.(); this.emit('notice'); } return;
      case 'pref':
        Object.assign(s.prefs, { [i.key]: i.value });
        if (i.key === 'skin') s.prefs.theme = 'preset';
        this.emit('prefs'); return;
      case 'host.rename': {
        const h = s.hosts.find(h => h.id === i.hostId); if (h) h.name = i.name; this.emit('hosts'); return;
      }
      case 'host.forget':
        s.hosts = s.hosts.filter(h => h.id !== i.hostId);
        if (!s.hosts.length) this.scenario('unpaired');
        else { this.setHost(s.hosts[0]!); this.emit(); } return;
      case 'pair.open':
        clearTimeout(this.timeout);
        pair.reason = pair.code = pair.hostId = pair.hostName = pair.hostOs = null; pair.accepted = false;
        pair.step = 'choose'; pair.nearby = setup().pairing.nearby.filter(h => !s.hosts.some(v => v.id === h.key)); break;
      case 'pair.scan': {
        clearTimeout(this.timeout);
        pair.step = 'scanning';
        const next = setup().pairing.nearby.find(h => !s.hosts.some(v => v.id === h.key));
        if (next) this.timeout = window.setTimeout(() => {
          if (pair.step === 'scanning') this.post({ t: 'pair.nearby', key: next.key });
        }, 4500);
        break;
      }
      case 'pair.nearby': {
        const h = machines.find(h => h.id === i.key);
        if (!h) return;
        clearTimeout(this.timeout);
        pair.step = 'connecting'; pair.reason = null; pair.hostId = h.id; pair.hostName = h.name; pair.hostOs = h.os; pair.accepted = false;
        this.timeout = window.setTimeout(() => {
          pair.step = 'compare'; pair.code = '482913'; this.emit('setup');
        }, 600);
        break;
      }
      case 'pair.accept': {
        const h = machines.find(h => h.id === pair.hostId);
        if (!h || pair.step !== 'compare' || pair.accepted) return;
        pair.accepted = true;
        this.timeout = window.setTimeout(() => {
          if (!s.hosts.some(v => v.id === h.id)) s.hosts.push(structuredClone(h));
          pair.step = 'done'; pair.accepted = false; this.emit('hosts', 'setup');
        }, otherDeviceDelay);
        break;
      }
      case 'pair.cancel':
        clearTimeout(this.timeout); pair.step = 'idle'; pair.accepted = false;
        if (s.hosts.length && r.phase === 'unpaired') { this.setHost(s.hosts[0]!); this.emit(); return; } break;
      default: {
        const notify = () => { this.rebuild(true); this.editor.sync(s, this.obs); this.emit('deck', 'edit'); };
        this.editor.change(s, i, notify); notify(); return;
      }
    }
    this.emit('setup');
  }
}
