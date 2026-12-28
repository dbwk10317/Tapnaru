import type { AppDock } from '../../contract/deck-ui.ts';
import { badge, btn, el, named } from './dom.ts';
import { fresh, keyed } from './fresh.ts';
import { format, tr } from './strings.ts';
import { hasControl, type Session } from './session.ts';

export function createDock({ state, send }: Session) {
  const bar = el('nav', 'app-dock');
  bar.hidden = true;
  let seat = '', order: string[] = [], current: string | null = null;
  const items = new Map<string, { button: HTMLButtonElement; icon: string | null; name: string }>();

  // 포커스가 바뀌어도 아이콘의 자리를 지킨다. 새로 실행한 앱은 끝에 붙인다.
  function sync(dock: AppDock) {
    const { hostId, foreground, apps } = dock, { epoch } = state.route;
    const key = JSON.stringify([hostId, epoch]);
    const changed = seat !== key;
    if (changed) { order = []; items.clear(); bar.replaceChildren(); seat = key; }
    const incoming = new Map(apps.map(a => [a.ref, a]));
    const keep = order.filter(ref => incoming.has(ref));
    const added = apps.filter(app => !items.has(app.ref));
    const moved = changed || keep.length !== order.length || !!added.length;
    if (moved) {
      for (const [ref, item] of items) if (!incoming.has(ref)) { item.button.remove(); items.delete(ref); }
      order = keep;
      for (const { ref, icon, name } of added) {
        const button = keyed(btn('', () => send({ t: 'app.focus', hostId, epoch, ref })), 'dock', key, ref);
        button.append(badge(name, icon));
        items.set(ref, { button, icon, name }); order.push(ref); bar.append(button);
      }
      fresh(bar);
    }
    for (const ref of order) {
      const app = incoming.get(ref)!, item = items.get(ref)!, { button } = item;
      if (app.icon !== item.icon || app.name !== item.name) {
        button.replaceChildren(badge(app.name, app.icon));
        item.icon = app.icon; item.name = app.name;
      }
      const front = foreground === ref;
      if (front) button.setAttribute('aria-current', 'true');
      else button.removeAttribute('aria-current');
      named(button, format(front ? 'dockFront' : 'dockSwitch', { app: app.name }));
      if (button.title !== app.name) button.title = app.name;
      button.disabled = state.deck.pending || state.run?.state === 'running';
    }
    if (changed) bar.scrollLeft = 0;
    // 독을 직접 훑어보는 중에는 원래 위치로 당기지 않는다. 앱이 바뀐 순간에만 따라간다.
    if (changed || current !== foreground || added.some(a => a.ref === foreground)) {
      current = foreground;
      const button = foreground && items.get(foreground)?.button;
      if (button) {
        const left = button.offsetLeft - 8, right = left + button.offsetWidth + 16;
        if (left < bar.scrollLeft) bar.scrollLeft = left;
        else if (right > bar.scrollLeft + bar.clientWidth) bar.scrollLeft = right - bar.clientWidth;
      }
    }
  }

  function paint() {
    const s = state, dock = s.library.dock;
    if (!s.prefs.dock || s.edit.active || !hasControl(s) || !dock?.apps.length ||
        dock.hostId !== s.route.target || dock.hostId !== s.deck.hostId) {
      if (!bar.hidden) { bar.hidden = true; bar.replaceChildren(); items.clear(); order = []; seat = ''; }
      return;
    }
    named(bar, tr('dockApps')); bar.hidden = false;
    sync(dock);
  }
  return { bar, paint };
}
