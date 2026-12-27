import type { Edit, Step } from '../../contract/deck-ui.ts';

export type Choice = Edit['actions'][number];
export const maxSteps = 10;

export function firstAction(actions: readonly Pick<Choice, 'id' | 'only'>[], key: string) {
  if (!key || key === 'deck.steps') return;
  const available = actions.filter(a => a.only !== 'key');
  return available.find(a => a.id === key)?.id ?? available.find(a => a.id === key + '=on')?.id;
}

export function parameter(id: string) {
  if (id.startsWith('wait:')) return 'waitStep';
  if (id.startsWith('host.volume:')) return 'stepVolume';
}

export function reorder(steps: readonly Pick<Step, 'id'>[], from: number, to: number) {
  const ids = steps.map(a => a.id);
  ids.splice(to, 0, ...ids.splice(from, 1));
  return ids;
}
