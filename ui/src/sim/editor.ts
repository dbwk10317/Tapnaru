import type { DeckIntent, DeckState, Slot } from '../../../contract/deck-ui.ts';
import { literal, words } from '../strings.ts';
import type { Live } from '../../../contract/protocol.ts';
import { actions, layoutId, type Layouts, pack, preset } from './layout.ts';
import { RUN, setSteps, title, withSteps } from './steps.ts';

export class Editor {
  layouts: Layouts = {};
  private snapshots = new Map<string, Layouts>([['0', {}]]);
  private before: Layouts = {};
  private undo: Layouts[] = [];
  private redo: Layouts[] = [];
  private timer = 0;
  sync(s: DeckState, live: Live) {
    const { edit: e, deck: d } = s;
    e.canUndo = !!this.undo.length;
    e.canRedo = !!this.redo.length;
    e.dirty = e.canUndo;
    e.actions = e.active ? withSteps(actions(d, s.hosts.find(h => h.id === d.hostId)!, s.library, live, s.agents.map(a => a.id)), s) : [];
  }
  change(s: DeckState, intent: DeckIntent, notify: () => void) {
    const { deck: d, edit: e } = s;
    const i = intent, key = layoutId(d);
    if (i.t === 'edit.begin') {
      this.before = structuredClone(this.layouts);
      this.undo = []; this.redo = []; e.active = true;
    } else if (!e.active) return;
    else if (i.t === 'edit.commit' || i.t === 'edit.discard') {
      if (i.t === 'edit.discard') this.layouts = this.before;
      else if (e.dirty) {
        const id = String(Date.now());
        for (const version of e.versions) version.current = false;
        e.versions.unshift({ id, at: Date.now(), summary: words.editVersion!, current: true });
        if (e.versions.length > 10) this.snapshots.delete(e.versions.pop()!.id);
        this.snapshots.set(id, structuredClone(this.layouts));
      }
      clearTimeout(this.timer);
      e.active = false; e.recording = null;
    } else if (i.t === 'edit.undo' || i.t === 'edit.redo') {
      const undo = i.t === 'edit.undo';
      const next = (undo ? this.undo : this.redo).pop();
      if (next) { (undo ? this.redo : this.undo).push(this.layouts); this.layouts = next; }
    } else if (i.t === 'edit.record.cancel') {
      clearTimeout(this.timer); e.recording = null;
    } else if (i.t === 'edit.record') {
      clearTimeout(this.timer);
      const recording = e.recording = { cell: i.cell, hostId: d.hostId!, state: 'waiting', legend: null, reason: null };
      this.timer = window.setTimeout(() => {
        if (e.recording !== recording || !e.active || key !== layoutId(s.deck)) return;
        this.snapshot();
        const slots = this.layouts[key] = structuredClone(s.deck.slots);
        const legend = { kind: 'keys' as const, keys: [d.hostId === 'mac' ? '⌘' : 'Ctrl', 'J'] };
        Object.assign(slots[i.cell - 1]!, { actionId: 'recorded', label: literal(i.label), icon: 'key', tone: 1, picture: null, state: 'ready', reason: null, legend, lit: null, view: null, gesture: 'tap', hold: null, double: null });
        delete slots[i.cell - 1]!.steps;
        delete slots[i.cell - 1]!.own;
        e.recording = { ...recording, state: 'done', legend }; notify();
      }, 2300);
    } else {
      this.snapshot();
      const slots = this.layouts[key] = structuredClone(d.slots);
      const get = (cell: number) => slots[cell - 1]!;
      const action = (id: string | null) => e.actions.find(a => a.id === id);
      if (i.t === 'edit.reset') delete this.layouts[key];
      if (i.t === 'edit.restore') this.layouts = structuredClone(this.snapshots.get(i.version) ?? this.layouts);
      if (i.t === 'edit.swap') [slots[i.a - 1], slots[i.b - 1]] = [get(i.b), get(i.a)];
      if (i.t === 'edit.style') {
        const slot = get(i.cell), a = action(slot.actionId), own = { ...slot.own };
        if (i.label !== undefined) {
          slot.label = i.label ? literal(i.label) : slot.actionId === RUN ? title(slot.steps!) : a?.label ?? slot.label;
          if (i.label) own.label = slot.label; else delete own.label;
        }
        if (i.icon !== undefined) {
          slot.icon = i.icon || (slot.actionId === RUN ? 'sequence' : a?.icon ?? slot.icon);
          slot.picture = i.icon ? null : a?.picture ?? null;
          if (i.icon) own.icon = i.icon; else delete own.icon;
        }
        if (own.label || own.icon) slot.own = own; else delete slot.own;
      }
      if (i.t === 'edit.assign') {
        const a = action(i.actionId), slot = get(i.cell);
        const source = pack(i.actionId?.startsWith('common.') ? 'common' : d.app!.ref);
        const def = source.actions[i.actionId?.split('.').at(-1) ?? ''];
        const next: Slot = {
          ...slot, actionId: i.actionId, icon: a?.icon ?? 'key', tone: a?.tone ?? 0, picture: a?.picture ?? null, label: a?.label ?? literal(''), legend: a?.legend ?? { kind: 'none' },
          reason: a?.reason ?? null, state: a?.state ?? 'empty', lit: null, view: null, gesture: a?.gesture ?? 'tap', double: null, hold: def && a?.gesture !== 'hold' ? preset(source, i.actionId!.split('.').at(-1)!) : null
        };
        delete next.steps;
        delete next.own;
        slots[i.cell - 1] = next;
      }
      if (i.t === 'edit.steps') slots[i.cell - 1] = setSteps(get(i.cell), i.steps, s);
      if (i.t === 'edit.gesture') {
        const slot = get(i.cell), h = action(i.hold), dbl = action(i.double);
        if (slot.gesture === 'hold' || slot.actionId === RUN) return;
        slot.hold = i.hold === 'repeat' ? { kind: 'repeat' } : h ? { kind: 'secondary', action: h.id, label: h.label } : null;
        slot.double = dbl ? { action: dbl.id, label: dbl.label } : null;
      }
    }
  }
  private snapshot() {
    this.undo.push(structuredClone(this.layouts));
    this.redo = [];
  }
}
