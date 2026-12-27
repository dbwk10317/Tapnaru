import type { Session } from '../session.ts';
import { btn, div, heading, named, note, row, select, stack } from '../dom.ts';
import { tr, tx } from '../strings.ts';
import { packs, supports } from './layout.ts';
import { scenes } from './fixtures.ts';

export function controls(ctx: Session) {
  const { demo, state: s, show } = ctx;
  if (!demo) return div();
  const act = (fn: () => void) => { show(''); fn(); };
  const os = s.hosts.find(h => h.id === s.route.target)?.os;
  const available = packs.filter(p => !os || supports(p, os));
  const modes = available.find(p => p.id === s.library.foreground)?.modes ?? [];
  const app = select(tr('foreground'), available.map(p => [p.id, tx(p.name)]), s.library.foreground ?? '', id => act(() => demo.foreground(id)));
  const list = named(div('scene-list'), tr('scene'));
  for (const key of scenes) {
    const b = btn(tr(key === 'apps' ? 'desktopScene' : key), () => act(() => {
      demo.scenario(key);
      if (key === 'library' || key === 'settings' || key === 'monitor' || key === 'history') show(key);
    }));
    b.dataset.scene = key;
    list.append(b);
  }
  const route = btn(tr('switch'), () => act(() => demo.switch()), 'swap', 'solid');
  route.disabled = s.hosts.length < 2;
  const choices = modes.length > 1 ? modes.map(m => btn(tx(m.label), () => act(() => demo.follow(m.id)))) : [];
  return stack(note(tr('toolsHint')), route, heading(tr('foreground')), row(app, ...choices),
    heading(tr('scene')), list);
}
