import { mixerRow } from './mixer.ts';
import type { Audio, HostMetrics, HostView, Job } from '../../contract/deck-ui.ts';
import { flowing, under } from './finger.ts';
import { look } from './palm.ts';
import { DRIFT, seize, SLOP, stopping, whenPulled } from './flow.ts';
import { Slide } from './slide.ts';
import { DragValue } from './drag.ts';
import { bold, btn, div, el, mark, named, portPrefix, put, row, span } from './dom.ts';
import { keyed, seen } from './fresh.ts';
import { draw, icon } from './icons.ts';
import { ago, duration, tr, why } from './strings.ts';
import { canOpenOutput, hasControl, type Session } from './session.ts';

import { amount, chart, memory, plot } from './metrics.ts';

function identity() {
  const number = mark(), name = bold('');
  function update(h?: HostView) {
    const cls = 'mark m' + (h?.mark ?? 0);
    if (number.className !== cls) number.className = cls;
    put(number, String(h?.mark ?? '–'));
    put(name, h?.name ?? '—');
  }
  return { number, name, update };
}

const outputJob = (j: Job) => j.kind === 'record' || j.kind === 'stream';
/** 시간이 흐르는 작업. 방송은 서버와 끊겨 다시 붙는 동안에도 끝난 것이 아니다. */
const underway = (j: Job) => j.state === 'running' || j.state === 'reconnecting';
function elapsed(ctx: Session, j: Job) {
  return j.elapsedMs == null ? null : j.elapsedMs + (underway(j) ? ctx.age('jobs') : 0);
}

function createJob(ctx: Session) {
  const host = identity(), title = span('job-title'), readout = span('frames'), about = span('job-word'), clock = span(), time = span('job-time', about, clock);
  const value = bold(''), suffix = span('percent'), percent = span('percent-readout', value, suffix);
  const lines = div('job-text', row(host.number, host.name, icon('chevron')), title);
  const node = div('job', lines, percent, div('progress', span()), div('job-detail', readout, time));
  function update(j: Job) {
    host.update(ctx.host(j.hostId));
    const progress = j.total && j.done != null ? Math.floor(100 * j.done / j.total) : null;
    percent.hidden = progress === null;
    node.dataset.status = j.state;
    node.classList.toggle('indefinite', progress === null);
    if (progress === null) { node.style.removeProperty('--progress'); put(value, ''); }
    if (progress !== null) {
      const pct = String(progress);
      if (value.textContent !== pct) { node.style.setProperty('--progress', pct + '%'); put(value, pct); put(suffix, '%'); }
    }
    const titleParts = [j.app, tr(j.state === 'running' ? j.kind : j.state)];
    if (outputJob(j) && j.state !== 'running') titleParts.splice(1, 0, tr(j.kind));
    put(title, titleParts.join(' · '));
    const frames = j.unit === 'frame' && progress != null;
    readout.hidden = !frames;
    put(readout, frames ? j.done + ' / ' + j.total : '');
    const estimate = j.etaMs != null && j.state === 'running' && j.total !== null;
    const passed = elapsed(ctx, j);
    // 자리가 모자라면 앞의 말(약, 경과)부터 뺀다. 남은 시간에는 '남음'이 붙어 있어 뜻이 달라지지 않는다.
    put(about, estimate ? tr('eta') + ' ' : !frames && passed != null ? tr('elapsed') + ' ' : '');
    put(clock, estimate ? duration(j.etaMs) + ' ' + tr('remaining') : !frames && passed != null ? duration(passed) : '');
  }
  return { node, update };
}
// 길이를 모르는 출력은 막대 대신 두 시계를 같은 오른쪽 자리에 맞춘다.
// 상태나 호스트가 달라져도 단추와 두 행을 다시 만들지 않는다.
function outputClocks(ctx: Session, button: HTMLButtonElement) {
  const host = identity(), more = span('more-jobs');
  const head = div('metric-head', host.number, host.name, icon('chevron'), more);
  const rows = Array.from({ length: 2 }, () => {
    const device = identity(), kind = icon('dot'), title = span('clock-kind'), state = span('clock-state');
    const source = span('clock-host', device.number, device.name), time = bold('');
    const node = div('output-clock', source, kind, title, state, time);
    function update(j: Job | undefined, separate: boolean) {
      node.hidden = !j;
      if (!j) return;
      const h = ctx.host(j.hostId)!;
      source.hidden = !separate;
      if (separate) device.update(h);
      if (node.dataset.status !== j.state) node.dataset.status = j.state;
      draw(kind, j.kind === 'stream' ? 'broadcast' : 'dot');
      put(title, tr(j.kind));
      put(state, j.state === 'running' ? '' : tr(j.state));
      const clock = duration(elapsed(ctx, j));
      put(time, clock);
      node.classList.toggle('hours', clock.length > 5);
      return [portPrefix(h, ctx.state.hosts) + h.name, j.app, tr(j.kind), tr(j.state), tr('elapsed'), clock].join(', ');
    }
    return { node, update };
  });
  const node = div('output-clocks', head, ...rows.map(r => r.node));
  function update(list: Job[], total: number) {
    const first = list[0];
    node.hidden = !first;
    if (!first) {
      if (button.ariaLabel) button.ariaLabel = null;
      return;
    }
    const separate = !!list[1] && first.hostId !== list[1].hostId;
    const extras = total - Math.min(2, list.length);
    head.hidden = separate && !extras;
    host.number.hidden = host.name.hidden = separate;
    node.classList.toggle('separate', separate);
    node.classList.toggle('dual', list.length > 1);
    host.update(ctx.host(first.hostId));
    put(more, extras ? '+' + extras : '');
    const spoken = rows.map((r,i) => r.update(list[i], separate));
    const label = [tr('monitor'), ...spoken, more.textContent].filter(Boolean).join(', ');
    if (button.ariaLabel !== label) button.ariaLabel = label;
  }
  return { node, update };
}

export function jobInfo(ctx: Session, j: Job) {
  const job = createJob(ctx);
  job.update(j);
  return job.node;
}

function volume(ctx: Session) {
  // 막대의 채운 부분과 빈 부분에서 대비를 각각 지킨다. 입력 영역은 하나다.
  const value = span('volume-number'), reverse = span('volume-reverse');
  const speaker = icon('audio'), inverse = icon('audio');
  const readout = span('volume-readout', speaker, value);
  const poured = span('volume-readout poured', inverse, reverse);
  readout.ariaHidden = poured.ariaHidden = 'true';
  const input = el('input');
  input.type = 'range'; input.min = '0'; input.max = '100'; input.step = '1';
  const fill = span('level'), marker = span('actual');
  const bar = div('bar', fill, readout, poured, marker);
  const slider = div('fader', bar, input);
  let id: number | null = null, timer = 0, actual: number | null = null, length = 1;
  /** 막대가 위아래로 흐르는 자리 안에 있을 때(작은 창), 손이 닿은 곳과 그때 막대가 있던 높이 */
  let from: { x: number; y: number; top: number } | null = null;
  const slide = new Slide();
  const drag = new DragValue((token, v, final) => ctx.send({ t: 'volume', token, value: v, final }));
  function render() {
    const v = drag.view().value;
    const label = amount(v);
    put(value, label); put(reverse, label);
    const level = String((v ?? 0) / 100);
    if (bar.style.getPropertyValue('--level') !== level) bar.style.setProperty('--level', level);
    bar.toggleAttribute('data-held', id !== null);
    fill.hidden = v === null;
    fill.style.transform = 'translateX(' + ((v ?? 0) - 100) + '%)';
    const give = slide.stretch;
    bar.style.transformOrigin = give < 0 ? 'right' : 'left';
    bar.style.transform = give ? 'scaleX(' + (1 + Math.abs(give) / length) + ')' : '';
    slider.classList.toggle('dragging', id !== null);
    marker.hidden = actual === v || actual == null || v == null;
    marker.style.left = (actual ?? 0) + '%';
    slider.classList.toggle('missing', v === null);
    slider.classList.toggle('fixed', input.disabled);
    input.valueAsNumber = v ?? 0;
    input.setAttribute('aria-valuetext', v === null ? tr('unreadable') : amount(v));
    clearTimeout(timer);
    const due = drag.nextDeadline();
    if (due !== null) timer = window.setTimeout(() => { drag.flush(performance.now()); render(); }, Math.max(1, due - performance.now()));
  }
  function move(e: PointerEvent) {
    if (look(e) === 'palm') { cancel(); return; }
    // 흐르는 자리 안의 막대는 처음 간 쪽으로 가른다. 위아래로 가면 자리를 미는 것이고, 옆으로 가면 음량이다.
    if (from && !slide.moving) {
      const far = Math.abs(e.clientX - from.x);
      if (far < SLOP || far <= Math.abs(e.clientY - from.y)) return;
      if (Math.abs(slider.getBoundingClientRect().top - from.top) >= DRIFT) { cancel(); return; }      // 다른 손이 자리를 밀어 막대가 떠났다
      seize(e.pointerId);
    }
    const v = slide.move(e.clientX, drag.view().value!);
    if (v != null) { drag.drag(v, performance.now()); render(); }
  }
  function cancel() {
    id = null; slide.end(); drag.cancel(performance.now()); render();
  }
  // 막대의 위아래 끝에 닿은 굵은 손가락은 옆 단추의 사건으로 온다. 문서에서 듣고 가운데가 막대인지 본다.
  // 얹혀만 있던 손은 나중에 닿은 손가락에게 막대를 내준다. 끌고 있는 손의 것은 빼앗지 않는다.
  document.addEventListener('pointerdown', e => {
    const at = under(e);
    if (!slider.contains(at) || at === input || id !== null && slide.moving || input.disabled || e.button !== 0 || look(e) === 'palm' || stopping(slider, e.timeStamp) || !seen(input, e.timeStamp) || !drag.begin()) return;
    id = e.pointerId; slider.setPointerCapture(id);
    const seat = slider.getBoundingClientRect();
    length = seat.width;
    from = flowing(slider).some(box => box.axis === 'y') ? { x: e.clientX, y: e.clientY, top: seat.top } : null;
    slide.begin(e.clientX, length);
    render();
  });
  slider.onpointermove = e => { if (id === e.pointerId) move(e); };
  slider.onpointerup = e => {
    if (id !== e.pointerId) return;
    move(e);
    if (id !== null) { id = null; slide.end(); drag.end(performance.now()); render(); }
  };
  slider.onlostpointercapture = slider.onpointercancel = e => { if (id === e.pointerId) cancel(); };
  whenPulled(pointer => { if (pointer === id) cancel(); });
  window.addEventListener('blur', cancel);
  document.addEventListener('visibilitychange', () => { if (document.hidden) cancel(); });
  // TalkBack의 두 번 두드리기는 막대 중앙의 마우스 누름으로 온다. 값 조절은 별도의 input 사건이다.
  input.onmousedown = e => e.preventDefault();
  // Chrome의 range는 탐색용 pointerdown을 거둔 뒤에도 touchstart의 기본 동작으로 값을 바꾼다.
  input.addEventListener('touchstart', e => { if (ctx.state.meta.explore) e.preventDefault(); }, { passive: false });
  input.oninput = () => {
    // 막대에 얹혀만 있던 손은 자판에 자리를 내준다.
    if (!input.disabled && !slide.moving && !input.closest('[inert],[hidden]')) {
      const value = input.valueAsNumber;
      if (id !== null) cancel();
      if (drag.begin()) { drag.drag(value, performance.now()); drag.end(performance.now()); }
    }
    render();
  };
  function sync(a: Audio, control: boolean) {
    named(input, tr('volume'));
    input.classList.toggle('explore', !!ctx.state.meta.explore);
    input.disabled = !control || a.output.state !== 'ready' || !a.output.canVolume || a.output.volume === null;
    keyed(slider, a.token);
    if (input.disabled && id !== null) cancel();
    actual = control ? a.output.volume : null;
    const glyph = control && a.output.muted ? 'mute' : 'audio';
    draw(speaker, glyph); draw(inverse, glyph);
    if (drag.sync(a.token, actual)) { id = null; slide.end(); }
    render();
  }
  return { slider, sync, cancel };
}

function createMetrics(ctx: Session) {
  const button = btn('', () => ctx.show('monitor'), '', 'metrics'), title = span('sr');
  const host = identity(), delay = span('stale-time'), graph = chart();
  const range = span('range-label');
  const head = div('metric-head', host.number, host.name, icon('chevron'), span('spacer'), range, delay);
  const value = bold(''), unit = span('unit'), type = span('metric-name'), temp = span('temp');
  const meter = div('meter', type, value, unit, span('spacer'), temp);
  const other = span(), memoryText = span(), foot = div('metric-bottom', other, memoryText);
  const empty = div('no-sample', icon('scopes'), span());
  const comparisons = [0, 1].map(() => {
    const host = identity(), value = bold(''), age = span('stale-time'), graph = chart();
    const node = div('comparison', div('metric-head', span('clock-host', host.number, host.name), value, age), graph);
    return { host, value, age, graph, node };
  });
  const both = div('comparisons', ...comparisons.map(c => c.node));
  // 버튼 이름에는 화면에 표시한 모든 수치와 마지막 갱신 시간이 순서대로 들어간다.
  for (const chart of [graph, ...comparisons.map(c => c.graph)]) chart.ariaHidden = 'true';
  button.append(title, head, meter, graph, foot, empty, both);
  const ageOf = (m?: HostMetrics) => m?.ageMs == null ? null : m.ageMs + ctx.age('monitor');
  const stale = (node: HTMLElement, label: HTMLElement, m?: HostMetrics) => {
    const age = ageOf(m), late = age !== null && age >= 3000;
    if (node.classList.contains('stale') !== late) node.classList.toggle('stale', late);
    const value = late ? ago(age) : '';
    if (label.textContent !== value) put(label, value);
  };
  function tick() {
    const s = ctx.state, id = s.route.target ?? s.route.expected;
    if (id) {
      stale(button, delay, s.monitor.hosts[id]);
      put(range, delay.textContent ? '' : tr('lastMinute'));
    }
    else comparisons.forEach((c, i) => stale(c.node, c.age, s.monitor.hosts[s.hosts[i]?.id ?? '']));
  }
  function update() {
    const s = ctx.state, id = s.route.target ?? s.route.expected;
    const m = id ? s.monitor.hosts[id] : undefined, h = ctx.host(id);
    const blank = !m || m.ageMs === null;
    head.hidden = !id;
    meter.hidden = foot.hidden = blank;
    graph.toggleAttribute('hidden', blank);
    empty.hidden = !blank || !id && s.hosts.length > 0;
    put(empty.lastElementChild!, tr('noSample'));
    both.hidden = !!id || !s.hosts.length;
    put(title, tr('monitor'));
    if (id) {
      host.update(h);
    } else {
      button.classList.remove('stale');
      comparisons.forEach((c, i) => {
        const host = s.hosts[i];
        c.node.hidden = !host;
        if (!host) return;
        const reading = s.monitor.hosts[host.id];
        c.host.update(host);
        put(c.value, reading && reading.ageMs != null ? reading.lead.toUpperCase() + ' ' + amount(reading[reading.lead]) : '—');
        c.graph.toggleAttribute('hidden', reading?.ageMs == null);
        if (reading) plot(c.graph, reading.history[reading.lead]);
      });
    }
    tick();
    if (blank) return;
    const secondary = m.lead === 'gpu' ? 'cpu' : 'gpu';
    put(value, amount(m[m.lead], ''));
    put(unit, m[m.lead] === null ? '' : '%');
    put(type, m.lead.toUpperCase());
    put(temp, amount(m.temp, ' °C'));
    put(other, secondary.toUpperCase() + ' ' + amount(m[secondary]));
    put(memoryText, m.vramUsed === null ? 'RAM ' + memory(m.ramUsed, m.ramTotal) : 'VRAM ' + memory(m.vramUsed, m.vramTotal));
    plot(graph, m.history[m.lead]);
  }
  return { button, update, tick };
}

type Mic = Audio['mics'][number];
const micStatus = (m?: Mic) => m?.live == null ? 'unreadable' : m.live ? 'live' : 'off';
function micLine(node: HTMLElement) {
  const symbol = icon('micUnknown'), host = identity(), text = span();
  const title = div('mic-title', host.number, host.name);
  if (!(node instanceof HTMLButtonElement)) node.setAttribute('role', 'img');
  node.append(symbol, div('mic-name', title, text));
  let previous = '';
  function update(h: HostView | undefined, m: Mic | undefined, allowed: boolean, hosts: HostView[], separate = false) {
    const label = tr(separate ? 'systemMic' : 'mic');
    const status = micStatus(m);
    const spoken = h ? portPrefix(h, hosts) + h.name : '';
    const sig = [hosts.length, h?.mark, spoken, status, allowed, label, document.documentElement.lang, m?.reason?.code].join('/');
    if (sig === previous) return;
    previous = sig;
    node.dataset.status = status;
    draw(symbol, status === 'unreadable' ? 'micUnknown' : status === 'live' ? 'railMic' : 'micOff');
    host.update(h);
    title.hidden = hosts.length < 2;
    text.replaceChildren(span('mic-word', label + ' '), tr(status));
    node.title = spoken;
    named(node, [spoken, label, tr(status), why(m?.reason)].filter(Boolean).join(' '));
    if (node instanceof HTMLButtonElement) node.disabled = !allowed || status === 'unreadable';
  }
  return { node, update };
}

// 음악·믹서와 성능 중 위쪽에 보여 줄 것만 바꾼다. 진행 중인 작업과 공통 조작의 위치는 그대로 둔다.
function contextPanel(ctx: Session, area: HTMLElement) {
  const title = bold(''), artist = span('artist'), badge = span('service', 'Spotify');
  function transport(command: 'previous' | 'play' | 'next', glyph: string) {
    return btn('', () => {
      const a = ctx.state.audio, p = a.spotify;
      if (!p || a.hostId !== ctx.state.route.target || !hasControl(ctx.state)) return;
      ctx.send({ t: 'spotify', token: a.token, gen: p.gen, command, ...(command === 'play' ? { on: !p.playing } : {}) });
    }, glyph);
  }
  const prev = transport('previous', 'track-prev'), next = transport('next', 'track-next'), play = transport('play', 'media-play');
  const disc = div('record', span('record-label'));
  const cover = div('cover', disc);
  cover.ariaHidden = 'true';
  const channel = div('player-mix');
  let own: ReturnType<typeof mixerRow> | undefined, source = '';
  const music = div('now-playing', cover, badge, title, artist, div('transport', prev, play, next), channel);
  const mix = btn('', () => ctx.show('output'), '', 'mix-card');
  const label = bold(''), rows = [0, 1].map(() => {
    const name = span(), level = span(), bar = div('mix-line', span());
    return { node: div('mix-item', row(name, level), bar), name, level, bar };
  });
  mix.append(row(label, span('spacer'), icon('chevron')), ...rows.map(r => r.node));
  const panel = div('context-panel', music, mix);
  // 재생 단추를 복제하지 않는다. 위치를 옮겨도 한 세션과 같은 입력 토큰만 쓴다.
  let main = false;
  function placePlayer(on: boolean) {
    if (on === main) return;
    main = on;
    (main ? area : panel).prepend(music);
  }
  const summary = btn('', () => ctx.show('monitor'), '', 'summary');
  const head = bold(''), readings = span();
  summary.append(div('', head, readings), icon('chevron'));
  function update() {
    const s = ctx.state, a = s.audio, ref = s.deck.app?.ref, view = s.prefs.railView;
    const can = hasControl(s) && a.hostId === s.route.target;
    const p = can ? a.spotify : null;
    const channels = can ? a.mixer ?? [] : [];
    // Windows가 보고한 Spotify 세션이 한 개일 때만 전용 음량을 둔다. 동명이면 믹서에서 선택한다.
    const matches = main ? channels.filter(c => c.name.toLowerCase() === 'spotify') : [];
    const track = matches.length === 1 ? matches[0] : undefined;
    const identity = track && a.token ? JSON.stringify([s.prefs.lang, a.token, track.ref]) : '';
    if (source !== identity) {
      source = identity;
      own = track && a.token ? mixerRow(ctx, a.token, track, 'Spotify') : undefined;
      channel.replaceChildren(...(own ? [own.node] : []));
    } else if (track) own?.update(track);
    const studio = /^(windows:|macos:)?(blender|resolve|obs64|obs|affinity)$/.test(ref ?? '');
    const focused = s.deck.shape === 'player' || ref === 'windows:spotify' || ref === 'spotify';
    const player = !main && can && (focused || !!p && (view === 'tools' || p.playing && !studio));
    const show = can && view !== 'performance' && (view === 'tools' || !studio) && (player || channels.length > 0);
    panel.hidden = !show;
    summary.hidden = !show || s.jobs.some(j => ctx.host(j.hostId));
    music.hidden = !main && (!show || !player);
    music.classList.toggle('playing', !!p?.playing && !music.hidden);
    mix.hidden = !show || player;
    badge.hidden = main && !p;
    const elapsed = p?.elapsedSec, length = p?.durationSec;
    const timed = main && elapsed != null && length != null && length > 0 && elapsed >= 0 && elapsed <= length;
    const status = focused && p ? tr(p.playing ? 'trackPlaying' : 'paused') : 'Spotify';
    put(badge, timed ? status + '　' + duration(elapsed * 1000) + ' / ' + duration(length * 1000) : status);
    cover.classList.toggle('timed', timed);
    if (timed) cover.style.setProperty('--played', (elapsed / length) + 'turn');
    else cover.style.removeProperty('--played');
    put(title, (player || main) && p ? p.title || 'Spotify' : main ? 'Spotify' : '');
    title.title = p?.title || '';
    put(artist, (player || main) && p ? p.artist : tr('chooseTrack'));
    if (main || player && show) {
      named(prev, tr('trackPrevious')); named(next, tr('trackNext')); named(play, tr(p?.playing ? 'trackPause' : 'trackPlay'));
      draw(play.querySelector('svg.icon')!, p?.playing ? 'pause' : 'media-play');
      prev.disabled = !p?.previous; next.disabled = !p?.next; play.disabled = !p?.toggle;
      for (const b of [prev, play, next]) keyed(b, a.token, String(p?.gen), b.ariaLabel!);
    }
    if (!show) return false;
    if (!player) {
      put(label, tr('appVolumes') + ' · ' + channels.length);
      rows.forEach((r, i) => {
        const c = channels[i];
        r.node.hidden = !c;
        if (!c) return;
        put(r.name, c.name); put(r.level, c.muted ? tr('mute') : amount(c.volume));
        r.bar.style.setProperty('--level', (c.muted ? 0 : c.volume) + '%');
      });
    }
    const m = s.monitor.hosts[s.route.target ?? ''];
    put(head, tr('monitor'));
    put(readings, m?.ageMs == null || m.ageMs + ctx.age('monitor') >= 3000 ? '' : 'CPU\u00A0' + amount(m.cpu) + '  ·  GPU\u00A0' + amount(m.gpu));
    return true;
  }
  return { panel, summary, placePlayer, update };
}

// OBS가 지금 내보내는 장면에 그 컴퓨터의 녹화·방송 시간만 붙인다. 중단된 시계는 흐르지 않는다.
function sceneTimers(ctx: Session, area: HTMLElement) {
  const timers = (['record', 'stream'] as const).map(kind => {
    const symbol = icon('dot'), clock = span();
    return { kind, symbol, clock, chip: span('scene-clock', symbol, clock) };
  });
  const strip = span('scene-clocks', ...timers.map(t => t.chip));
  return () => {
    const s = ctx.state;
    const frame = area.dataset.shape === 'scenes' && hasControl(s) && s.deck.hostId === s.route.target
      ? area.querySelector('.cap.scene .signal-frame[data-lit=on]') : null;
    if (!frame) { strip.remove(); return; }
    for (const t of timers) {
      const j = s.jobs.find(j => j.hostId === s.deck.hostId && j.kind === t.kind && (underway(j) || j.state === 'paused'));
      if (!j) {
        if (!t.chip.hidden) t.chip.hidden = true;
        continue;
      }
      if (t.chip.hidden) t.chip.hidden = false;
      const active = j.state === 'running';
      const state = active ? j.kind : j.state;
      if (t.chip.dataset.state !== state) t.chip.dataset.state = state;
      draw(t.symbol, !active ? j.state === 'paused' ? 'pause' : 'reload' : j.kind === 'stream' ? 'broadcast' : 'dot');
      const ms = elapsed(ctx, j);
      // 전체 시간과 상태는 작업 패널에서 읽는다. 장면 키의 이름은 매초 바뀌지 않게 한다.
      const time = ms === null ? tr(active ? j.kind : j.state) : duration(ms);
      if (t.clock.dataset.time !== time) t.clock.dataset.time = time;
    }
    if (timers.every(t => t.chip.hidden)) strip.remove();
    else if (strip.parentElement !== frame) frame.append(strip);
  };
}

export function createRail(ctx: Session, area: HTMLElement) {
  const { send, show } = ctx, vol = volume(ctx), metrics = createMetrics(ctx);
  const job = btn('', () => show('monitor'), '', 'job-button'), progress = createJob(ctx);
  const idle = row(icon('clock'), span());
  const count = span('job-count'), clocks = outputClocks(ctx, job);
  job.append(progress.node, idle, count, clocks.node);
  const mute = btn('', () => { const a = ctx.state.audio; send({ t: 'mute', token: a.token, on: !a.output.muted }); }, '', 'mute');
  const muteText = span(); mute.append(muteText);
  const output = btn('', () => show('output'), '', 'output');
  const title = span('output-name'), muted = span('muted'), arrow = icon('down'), reason = span('output-reason');
  output.append(div('output-text', title, muted), arrow);
  const mic = micLine(btn('', () => {
    const m = ctx.state.audio.mics.find(m => m.hostId === ctx.state.route.target);
    if (m?.controllable && hasControl(ctx.state) && micStatus(m) !== 'unreadable') send({ t: 'mic', token: m.token, live: !m.live });
  }, '', 'mic'));
  const capture = btn('', () => send({ t: 'capture' }), 'capture', 'capture');
  const captureText = span(); capture.append(captureText);
  const extra = micLine(div('other-mic'));
  const observers = [micLine(div('observer')), micLine(div('observer'))];
  const pair = div('observed-mics', ...observers.map(m => m.node));
  const controls = div('audio-buttons', mic.node, extra.node, pair);
  const audio = div('audio', div('sound', div('sound-row', mute, output), reason, vol.slider), controls, capture);
  const context = contextPanel(ctx, area), sceneTime = sceneTimers(ctx, area);
  const rail = div('rail', metrics.button, context.panel, job, context.summary, audio);
  function paintContext() {
    sceneTime();
    const show = context.update();
    metrics.button.hidden = show;
    job.hidden = !jobs().length;
    rail.classList.toggle('wide-chart', !show && job.hidden);
  }
  // 등록을 푼 컴퓨터의 작업이 다음 패치까지 이름 없이 남지 않게 한다.
  const jobs = () => ctx.state.jobs.filter(j => ctx.host(j.hostId));
  function paintJob() {
    const all = jobs(), j = all[0];
    // 지난 녹화가 새 작업을 계속 가리지 않게 한다. 움직이는 두 시계를 먼저 놓는다.
    const ongoing = (j: Job) => underway(j) || j.state === 'paused';
    const active = all.filter(j => outputJob(j) && ongoing(j));
    const outputs = active.length || j && outputJob(j)
      ? [...active, ...all.filter(j => outputJob(j) && !ongoing(j))] : [];
    clocks.update(outputs, all.length);
    idle.hidden = !!j; progress.node.hidden = !j || !!outputs.length;
    put(count, !outputs.length && all.length > 1 ? '+' + (all.length - 1) : '');
    if (!j) put(idle.lastElementChild!, tr('noJobs'));
    else if (!outputs.length) progress.update(j);
  }
  function paintSound() {
    const s = ctx.state, a = s.audio, o = a.output;
    const control = hasControl(s) && a.hostId === s.route.target, ready = control && o.state === 'ready';
    vol.sync(a, ready);
    const audioBtn = o.muted === true && control ? 'unmute' : 'mute';
    put(muteText, tr(audioBtn));
    named(mute, tr(audioBtn)); mute.title = tr(audioBtn);
    mute.ariaPressed = control && o.muted != null ? String(o.muted) : null;
    mute.disabled = !ready || !o.canMute || o.muted === null;
    // 누르면 할 일이 상태에 따라 뒤집힌다. 어느 장치의 것인지(token)도 함께 적는다.
    keyed(mute, a.token, String(o.muted));
    keyed(capture, s.route.target ?? '');
    output.disabled = !canOpenOutput(s);
    const problem = control ? why(o.reason) : '';
    const alternative = !output.disabled && o.state === 'absent' ? tr(o.switchable ? 'switchOutput' : 'outputSettings') : '';
    const name = control ? o.name || alternative || problem || tr('output') : tr('output');
    put(title, name);
    title.classList.toggle('lengthy', name.length > 14);
    output.classList.toggle('has-details', !!problem && !!(o.name || alternative));
    output.classList.toggle('is-muted', control && !!o.muted);
    output.title = name;
    put(reason, o.name || alternative ? problem : '');
    reason.hidden = !reason.textContent;
    vol.slider.classList.toggle('muted-level', control && !!o.muted);
    put(muted, control && o.muted ? tr('muted') : '');
    named(output, [name, reason.textContent, muted.textContent].filter(Boolean).join(' · '));
    arrow.toggleAttribute('hidden', output.disabled);
    capture.disabled = !hasControl(s);
    put(captureText, tr('capture'));
    paintMics();
  }
  function paintMics() {
    const s = ctx.state, a = s.audio, id = s.route.target ?? s.route.expected;
    const setHidden = (el: HTMLElement, hide: boolean) => { if (el.hidden !== hide) el.hidden = hide; };
    // 반대편의 표시만 옮긴다. 누르는 단추는 패치 중에도 원래 DOM과 초점을 지킨다.
    const right = !!id && id === s.hosts[1]?.id;
    if (id && (controls.firstElementChild === extra.node) !== right)
      controls.insertBefore(extra.node, right ? mic.node : pair);
    setHidden(mic.node, !id); setHidden(pair, !!id);
    if (!id) {
      if (mic.node instanceof HTMLButtonElement) mic.node.disabled = true;
      mic.update(undefined, undefined, false, s.hosts);
      setHidden(extra.node, true);
      observers.forEach((line, i) => {
        const h = s.hosts[i]; setHidden(line.node, !h);
        line.update(h, a.mics.find(v => v.hostId === h?.id), false, s.hosts);
      });
      return;
    }
    const m = a.mics.find(v => v.hostId === id), other = s.hosts.find(h => h.id !== id);
    const separate = s.deck.slots.some(k => k.icon === 'mic' || k.icon === 'mic-off');
    mic.update(ctx.host(id), m, !!m?.controllable && hasControl(s) && id === s.route.target, s.hosts, separate);
    keyed(mic.node, id, m?.token ?? '', String(m?.live));
    setHidden(extra.node, !other);
    if (other) extra.update(other, a.mics.find(v => v.hostId === other.id), false, s.hosts);
  }
  function tick() {
    metrics.tick(); sceneTime();
    // 남은 시간을 모르면 지난 시간을 보인다. 그 숫자는 스스로 흐른다.
    if (ctx.state.jobs.some(j => underway(j) && (j.total === null || j.etaMs === null))) paintJob();
  }
  return { rail, placePlayer: context.placePlayer, paintContext, paintMetrics: metrics.update, paintJob, paintSound, paintMics, tick, cancel: vol.cancel };
}
