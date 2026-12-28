import type { Audio } from '../../contract/deck-ui.ts';
import { bold, btn, chosen, div, el, named, put, row, span } from './dom.ts';
import { draw } from './icons.ts';
import { keyed } from './fresh.ts';
import { amount } from './metrics.ts';
import { look } from './palm.ts';
import { hasControl, type Session } from './session.ts';
import { tr } from './strings.ts';

type Channel = NonNullable<Audio['mixer']>[number];

/** 출력 목록과 플레이어가 같은 세션 식별자와 음량 규칙을 쓴다. */
export function mixerRow(ctx: Session, token: string, channel: Channel, name: string) {
  const { ref } = channel;
  const input = named(el('input'), name + ' · ' + tr('appVolumes')), value = span('mix-percent');
  input.type = 'range'; input.min = '0'; input.max = '100';
  const mute = btn('', () => {
    const current = live();
    if (current && current.muted === (mute.ariaPressed === 'true'))
      ctx.send({ t: 'channel.mute', token, ref, on: !current.muted });
  }, 'audio');
  const node = keyed(div('line mixer-row', div('grow', row(bold(name), span('spacer'), value), input), mute), 'channel', token, ref);
  function live() {
    const { audio, route } = ctx.state;
    if (!node.isConnected || node.closest('[hidden],[inert]') || audio.token !== token ||
      !hasControl(ctx.state) || audio.hostId !== route.target) return;
    return audio.mixer?.find(c => c.ref === ref);
  }
  function level() {
    put(value, amount(input.valueAsNumber));
    input.style.setProperty('--percent', input.value + '%');
  }
  function update(c: Channel) {
    if (!input.dataset.drag && input.value !== String(c.volume)) { input.valueAsNumber = c.volume; level(); }
    if (mute.ariaPressed !== String(c.muted)) {
      chosen(mute, c.muted);
      draw(mute.querySelector('svg.icon')!, c.muted ? 'mute' : 'audio');
      named(mute, name + ' · ' + tr(c.muted ? 'unmute' : 'mute'));
    }
  }
  input.defaultValue = String(channel.volume);
  input.onpointerdown = e => {
    if (look(e) === 'palm' || !live()) { e.preventDefault(); return; }
    input.dataset.drag = 'true';
  };
  input.onpointerup = input.onpointercancel = () => { delete input.dataset.drag; };
  input.oninput = level;
  input.onchange = () => {
    if (live()) ctx.send({ t: 'channel.volume', token, ref, value: input.valueAsNumber });
  };
  level(); update(channel);
  return { node, update };
}
