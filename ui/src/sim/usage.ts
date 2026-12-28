import type { AgentUsage } from '../../../contract/deck-ui.ts';

const HOUR = 3_600_000, WEEK = 10_080;
/** 주소의 agents=로 고른 사용량. 값은 모두 지어낸 것이다. */
export function agents(kind: string | null): AgentUsage[] {
  const limit = (minutes: number, used: number, hours: number | null, model: string | null = null) => ({ minutes, used, model, leftMs: hours === null ? null : Math.round(hours * HOUR) });
  const claude = { id: 'claude', name: 'Claude', ageMs: 40_000, limits: [limit(300, 36, 3.6), limit(WEEK, 5, 9.7), limit(WEEK, 0, null, 'Fable')] };
  const codex = { id: 'codex', name: 'Codex', ageMs: 40_000, limits: [limit(WEEK, 62, 166)] };
  const gemini = { id: 'gemini', name: 'Gemini', ageMs: 540_000, limits: [limit(300, 84, 2.2), limit(WEEK, 4, 165)] };
  if (kind === 'off') return [];
  if (kind === 'two') return [claude, codex];
  if (kind === 'full') return [{ ...claude, limits: [limit(300, 100, 1.4), limit(WEEK, 41, 60)] }, { ...codex, limits: [limit(WEEK, 100, 166)] }, gemini];
  if (kind === 'stale') return [claude, codex, gemini].map(a => ({ ...a, ageMs: 2.4 * HOUR }));
  if (kind === 'unknown') return [claude, { ...codex, ageMs: null, limits: [] }, { ...gemini, limits: [limit(300, 0, null), limit(WEEK, 0, null)] }];
  return [claude, codex, gemini];
}
