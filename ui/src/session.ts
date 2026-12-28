import type { DeckIntent, DeckState, HostView, StatePatch } from '../../contract/deck-ui.ts';
import type { Simulator } from './sim/deck.ts';

export type Sheet = 'agents' | 'library' | 'catalog' | 'monitor' | 'history' | 'settings' | 'about' | 'edit' | 'versions' | 'output' | 'setup' | 'tools' | 'recording' | 'incoming' | '';
export interface Session {
  state: DeckState;
  demo?: Simulator;
  tryApp: (app: string) => void;
  send: (intent: DeckIntent) => void;
  host: (id: string | null) => HostView | undefined;
  age: (section: keyof StatePatch) => number;
  show: (sheet: Sheet, cell?: number) => void;
  hint: (message: string) => void;
}
export const hasControl = (s: DeckState) => !!s.route.target && s.route.phase === 'controlling';
/** 배열을 누를 수 있는가. 고정한 앱이 앞에 없을 때 어느 키가 잠기는지는 칸마다 엔진이 정한다. 재생이나 녹화처럼 앞의 앱과 상관없는 키는 그대로 듣는다. */
export const canUseKeys = (s: DeckState) => hasControl(s) && s.route.target === s.deck.hostId && !!s.deck.app && !s.deck.blocked;

export function canPin(s: DeckState) {
  const { deck, library } = s, ref = deck.app?.ref;
  // 제외한 앱은 공통 배열을 쓰면서도 자기 ref를 보낸다. 같은 컴퓨터의 등록 상태까지 확인한다.
  return canUseKeys(s) && !s.edit.active && !deck.pending && !deck.unregistered && !!ref && ref !== '*' && ref !== 'common' &&
    library.hostId === deck.hostId && library.foreground === ref && library.apps.some(app => app.ref === ref && app.state === 'active');
}

/** 고정한 앱이 앞에 없어도 풀 수 있어야 한다. 그러지 않으면 돌아갈 수 없는 앱의 잠긴 배열에 갇힌다. */
export const canUnpin = (s: DeckState) => s.deck.pinned && !s.edit.active && !s.deck.blocked && hasControl(s) && s.route.target === s.deck.hostId;

export function canOpenOutput(s: DeckState) {
  const { output } = s.audio;
  if (!hasControl(s) || s.route.target !== s.audio.hostId) return false;
  // 스피커 대기 중에도 다른 출력을 고를 수 있다. 음량·음소거의 잠금과 구별한다.
  if (output.state === 'locked' || output.state === 'unsupported') return false;
  return output.state === 'ready' || !output.switchable || output.choices.some(c => !c.current);
}
